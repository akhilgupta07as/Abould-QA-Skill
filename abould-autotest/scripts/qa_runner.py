#!/usr/bin/env python3
"""qa_runner.py - the run's bookkeeping as a program, so a long run never depends on the model remembering where it was.
Standard library only. Works the same for any tool (Claude, Antigravity, Codex, ...): agents just call these commands.

  init   --cases qa/cases.csv [--max-cases 40] [--max-packets 12] [--stale-minutes 20]   split cases into packets, P0 first, same module together
  next   --agent NAME            claim the next free packet (prints it as JSON). Exit 0 got one | 7 session budget reached | 8 none free, others running | 9 all done
  heartbeat --packet P01         refresh the claim (agents do this every 5 minutes)
  done   --packet P01            check qa/results/P01.json covers every case of the packet. Exit 0 done | 3 incomplete, re-queued | 4 incomplete twice, needs lead
  fail   --packet P01 --reason T agent crashed or gave up: re-queue once, then mark needs lead and move on
  reap                           release claims with no heartbeat for stale-minutes (also done inside next)
  status                         6-line summary; also writes qa/PROGRESS.md and qa/STATE.md
  finish [-- extra args for qa_report_pdf.py]   runs qa_stopgate.py first (exit 11 unless the gate says DONE or OWNER_ONLY; there is no override), then validate, merge,
                                                build report data, build PDF + workbook (stops at the first failure)

State: qa/state.json (single source of truth; every change under a lock), claims in qa/claims/<packet>.json, testers write only
qa/findings/<packet>.json and qa/results/<packet>.json. The runner never reads findings text, only case ids.
"""
import argparse, csv, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
PRI = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


def now():
    return int(time.time())


class Lock:
    def __init__(self, qa):
        self.path = os.path.join(qa, ".state.lock")

    def __enter__(self):
        for _ in range(200):
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY); return self
            except FileExistsError:
                try:
                    if now() - os.path.getmtime(self.path) > 30:
                        os.remove(self.path)
                except OSError:
                    pass
                time.sleep(0.05)
        sys.exit("cannot get the state lock")

    def __exit__(self, *a):
        os.close(self.fd)
        try:
            os.remove(self.path)
        except OSError:
            pass


def load(qa):
    p = os.path.join(qa, "state.json")
    if not os.path.exists(p):
        sys.exit("no qa/state.json: run init first")
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def save(qa, st):
    p = os.path.join(qa, "state.json"); tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(st, fh, indent=1)
    os.replace(tmp, p)


def reap_state(qa, st):
    n = 0
    limit = st["budget"]["stale_minutes"] * 60
    for pid, p in st["packets"].items():
        if p["status"] == "claimed" and now() - p["heartbeat_at"] > limit:
            p["attempts"] += 1; p["agent"] = ""; n += 1
            p["status"] = "needs_lead" if p["attempts"] >= 2 else "pending"
            p["note"] = "stale claim released (no heartbeat for %d min)" % st["budget"]["stale_minutes"]
            try:
                os.remove(os.path.join(qa, "claims", pid + ".json"))
            except OSError:
                pass
    return n


def render(qa, st):
    ps = st["packets"]; by = {}
    for p in ps.values():
        by.setdefault(p["status"], []).append(p)
    cases = sum(len(p["cases"]) for p in ps.values()); done_c = sum(len(p["cases"]) for p in by.get("done", []))
    lines = ["%d of %d packets done (%d of %d cases)" % (len(by.get("done", [])), len(ps), done_c, cases),
             "running: %s" % (", ".join("%s (%s)" % (k, ps[k]["agent"]) for k in ps if ps[k]["status"] == "claimed") or "none"),
             "waiting: %d (next: %s)" % (len(by.get("pending", [])), ", ".join(k for k in ps if ps[k]["status"] == "pending")[:60] or "none"),
             "needs lead: %s" % (", ".join("%s (%s)" % (k, ps[k]["note"]) for k in ps if ps[k]["status"] == "needs_lead") or "none"),
             "session budget: %d of %d packets started" % (st["session_started"], st["budget"]["max_packets"]),
             "P0 packets left: %d" % sum(1 for p in ps.values() if p["priority"] == "P0" and p["status"] != "done")]
    with open(os.path.join(qa, "PROGRESS.md"), "w", encoding="utf-8") as fh:
        fh.write("# Progress\n\n" + "\n".join("- " + l for l in lines) + "\n")
    rows = ["| Packet | Priority | Module | Cases | Status | Agent | Attempts |", "|---|---|---|---|---|---|---|"]
    for k, p in ps.items():
        rows.append("| %s | %s | %s | %d | %s | %s | %d |" % (k, p["priority"], p["module"], len(p["cases"]), p["status"], p["agent"], p["attempts"]))
    with open(os.path.join(qa, "STATE.md"), "w", encoding="utf-8") as fh:
        fh.write("# State (generated from state.json)\n\nResume with: qa_runner.py next --agent NAME\n\n" + "\n".join(rows) + "\n")
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("init", "next", "heartbeat", "done", "fail", "reap", "status", "finish"))
    ap.add_argument("--qa", default="qa"); ap.add_argument("--cases"); ap.add_argument("--max-cases", type=int, default=40)
    ap.add_argument("--max-packets", type=int, default=12); ap.add_argument("--stale-minutes", type=int, default=20)
    ap.add_argument("--agent", default=os.environ.get("QA_AGENT", "agent")); ap.add_argument("--packet"); ap.add_argument("--reason", default="")
    ap.add_argument("rest", nargs="*")
    a, extra = ap.parse_known_args(argv)
    qa = a.qa
    os.makedirs(qa, exist_ok=True)

    if a.cmd == "init":
        path = a.cases or os.path.join(qa, "cases.csv")
        try:
            with open(path, encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
        except OSError as e:
            print("cannot read cases: %s" % e, file=sys.stderr); return 2
        rows = [r for r in rows if r.get("case_id")]
        if not rows:
            print("no cases in %s" % path, file=sys.stderr); return 2
        rows.sort(key=lambda r: (PRI.get((r.get("priority") or "P3").upper(), 9), r.get("module") or "", r.get("case_id")))
        packets = {}; cur = None
        for r in rows:
            pri = (r.get("priority") or "P3").upper(); mod = r.get("module") or "general"
            if cur is None or cur["priority"] != pri or cur["module"] != mod or len(cur["cases"]) >= a.max_cases:
                cur = {"priority": pri, "module": mod, "cases": [], "status": "pending", "attempts": 0, "agent": "", "claimed_at": 0, "heartbeat_at": 0, "note": ""}
                packets["P%02d" % (len(packets) + 1)] = cur
            cur["cases"].append(r["case_id"])
        st = {"created": now(), "budget": {"max_cases": a.max_cases, "max_packets": a.max_packets, "stale_minutes": a.stale_minutes},
              "session_started": 0, "packets": packets}
        with Lock(qa):
            if os.path.exists(os.path.join(qa, "state.json")):
                print("qa/state.json exists: not overwritten (delete it to re-plan)", file=sys.stderr); return 2
            save(qa, st)
        for d in ("claims", "findings", "results", "checkpoints"):
            os.makedirs(os.path.join(qa, d), exist_ok=True)
        render(qa, st)
        print("%d cases -> %d packets (P0 first). Next: qa_runner.py next --agent NAME" % (len(rows), len(packets))); return 0

    if a.cmd == "finish":
        py = [sys.executable, "-I"]
        gate = subprocess.run(py + [os.path.join(HERE, "qa_stopgate.py"), "--qa", qa, "--pre-finish"], capture_output=True, text=True)
        if gate.returncode not in (0, 10):
            print("stop gate: %s (exit %d). Finish refused (exit 11). There is no override. Do the work below, then run finish again." % ("KEEP_WORKING" if gate.returncode == 1 else "error", gate.returncode))
            print((gate.stdout + gate.stderr).strip()[-1500:]); return 11
        steps = [("validate", py + [os.path.join(HERE, "validate_findings.py"), os.path.join(qa, "findings"), os.path.join(qa, "results")] + (["--cases", os.path.join(qa, "cases.csv")] if os.path.exists(os.path.join(qa, "cases.csv")) else [])),
                 ("merge", py + [os.path.join(HERE, "merge_findings.py"), "--in", os.path.join(qa, "findings"), "--in", os.path.join(qa, "results"), "--out", os.path.join(qa, "merged.json")]),
                 ("report data", py + [os.path.join(HERE, "build_report_skeleton.py"), "--merged", os.path.join(qa, "merged.json")]
                  + (["--coverage", os.path.join(qa, "coverage.json")] if os.path.exists(os.path.join(qa, "coverage.json")) else [])
                  + (["--ledger", os.path.join(qa, "ledger.jsonl")] if os.path.exists(os.path.join(qa, "ledger.jsonl")) else [])
                  + (["--flows", os.path.join(qa, "flows.csv"), "--cases", os.path.join(qa, "cases.csv")]
                     if os.path.exists(os.path.join(qa, "flows.csv")) and os.path.exists(os.path.join(qa, "cases.csv")) else [])
                  + ["--out", os.path.join(qa, "report_data.json")]),
                 ("pdf and workbook", [sys.executable, os.path.join(HERE, "qa_report_pdf.py"), "--merged", os.path.join(qa, "merged.json"), "--data", os.path.join(qa, "report_data.json"), "--evidence-root", qa]
                  + (["--project", os.path.join(qa, "project.yaml")] if os.path.exists(os.path.join(qa, "project.yaml")) else []) + (["--cases", os.path.join(qa, "cases.csv")] if os.path.exists(os.path.join(qa, "cases.csv")) else []) + extra + a.rest)]
        for name, cmd in steps:
            r = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, QA_GATE_OK="1"))
            print("%-17s %s" % (name, "ok" if r.returncode == 0 else "FAILED (exit %d)" % r.returncode))
            if r.returncode != 0:
                print((r.stdout + r.stderr).strip()[-1200:]); return 1
        with open(os.path.join(qa, ".finished"), "w", encoding="utf-8") as fh:
            fh.write(str(now()) + "\n")
        return 0

    with Lock(qa):
        st = load(qa)
        ps = st["packets"]
        rc = 0
        if a.cmd in ("next", "reap", "status"):
            n = reap_state(qa, st)
        if a.cmd == "reap":
            print("released %d stale claim(s)" % n)
        elif a.cmd == "next":
            free = [k for k, p in ps.items() if p["status"] == "pending"]
            if free and st["session_started"] >= st["budget"]["max_packets"]:
                print("session budget reached (%d packets started). Run status, tell the owner how to resume, stop cleanly." % st["session_started"]); rc = 7
                with open(os.path.join(qa, "BUDGET_REACHED"), "w", encoding="utf-8") as fh:
                    fh.write("budget\n")
            elif free:
                [os.remove(os.path.join(qa, f)) for f in ("BUDGET_REACHED", ".budget_stop_given") if os.path.exists(os.path.join(qa, f))]; k = free[0]; p = ps[k]; p.update(status="claimed", agent=a.agent, claimed_at=now(), heartbeat_at=now()); st["session_started"] += 1
                os.makedirs(os.path.join(qa, "claims"), exist_ok=True)
                with open(os.path.join(qa, "claims", k + ".json"), "w", encoding="utf-8") as fh:
                    json.dump({"packet": k, "agent": a.agent, "claimed_at": p["claimed_at"], "heartbeat_at": p["heartbeat_at"]}, fh)
                print(json.dumps({"packet": k, "priority": p["priority"], "module": p["module"], "cases": p["cases"], "attempt": p["attempts"] + 1,
                                  "write_to": {"findings": "qa/findings/%s.json" % k, "results": "qa/results/%s.json" % k, "checkpoint": "qa/checkpoints/%s.md" % k}}))
            elif any(p["status"] == "claimed" for p in ps.values()):
                print("no free packet; %d running. Use the time for verification or the report, do not idle." % sum(1 for p in ps.values() if p["status"] == "claimed")); rc = 8
            else:
                print("all packets finished or parked (needs lead: %d). Run finish." % sum(1 for p in ps.values() if p["status"] == "needs_lead")); rc = 9
        elif a.cmd in ("heartbeat", "done", "fail"):
            if a.packet not in ps:
                print("unknown packet %r" % a.packet, file=sys.stderr); return 1
            p = ps[a.packet]
            if a.cmd == "heartbeat":
                p["heartbeat_at"] = now(); print("ok")
            elif a.cmd == "fail":
                p["attempts"] += 1; p["agent"] = ""; p["status"] = "needs_lead" if p["attempts"] >= 2 else "pending"; p["note"] = a.reason or "failed"
                print("%s -> %s" % (a.packet, p["status"])); rc = 0
            else:
                rp = os.path.join(qa, "results", a.packet + ".json")
                try:
                    with open(rp, encoding="utf-8") as fh:
                        data = json.load(fh)
                    data = data.get("results", data) if isinstance(data, dict) else data
                    have = {r.get("case_id") for r in data if isinstance(r, dict)}
                except (OSError, ValueError):
                    have = set()
                miss = [c for c in p["cases"] if c not in have]
                if not miss:
                    p.update(status="done", agent="", note=""); print("%s done: %d cases" % (a.packet, len(p["cases"]))); rc = 0
                else:
                    p["attempts"] += 1; p["agent"] = ""
                    p["status"] = "needs_lead" if p["attempts"] >= 2 else "pending"; p["note"] = "missing results for %d case(s): %s" % (len(miss), ", ".join(miss[:5]))
                    print("%s incomplete: %s -> %s" % (a.packet, p["note"], p["status"])); rc = 4 if p["status"] == "needs_lead" else 3
            try:
                if p["status"] in ("done", "pending", "needs_lead"):
                    os.remove(os.path.join(qa, "claims", a.packet + ".json"))
            except OSError:
                pass
        if a.cmd == "status":
            print("\n".join(render(qa, st)))
        elif a.cmd != "status":
            render(qa, st)
        save(qa, st)
        return rc


if __name__ == "__main__":
    sys.exit(main())
