#!/usr/bin/env python3
"""stop_hook.py - Stop hook (Claude Code and any tool with a stop hook). Standard library only. FAILS CLOSED.

While a run is active (qa/.qa_active or qa/cases.csv or qa/project.yaml exists) it blocks the end of the turn (exit 2,
work list on stderr, which the tool feeds back to the agent) unless qa_stopgate.py says DONE or OWNER_ONLY. A gate
crash, a missing cases.csv, bad JSON: all block. After 40 blocks with no progress it lets the turn end but writes
qa/OWNER_HANDOFF.txt with the open items and tells the agent to put them in its final message.

Install once per project, in .claude/settings.json:
  {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 -I /path/to/abould-autotest/scripts/stop_hook.py"}]}]}}
Env: QA_DIR (default ./qa), QA_CATALOG (tests only).
"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    try:
        raw = sys.stdin.read()
    except Exception:
        raw = ""
    try:
        sin = json.loads(raw) if raw.strip() else {}
    except ValueError:
        sin = {}
    qa, marker = os.environ.get("QA_DIR"), False
    roots = [d for d in (sin.get("cwd"), os.environ.get("CLAUDE_PROJECT_DIR"), os.getcwd()) if d]
    if not qa:
        for d in roots:
            mk = os.path.join(d, ".qa_active")
            if os.path.exists(mk):
                marker = True
                try:
                    with open(mk, encoding="utf-8") as fh:
                        p = fh.read().strip()
                except OSError:
                    p = "qa"
                cand = p if os.path.isabs(p) else os.path.join(d, p)
                if os.path.isdir(cand):
                    qa = cand
                elif os.path.exists(os.path.join(d, "cases.csv")):
                    qa = d
                else:
                    qa = os.path.join(d, "qa")
                break
        if not qa:
            for d in roots:
                if os.path.exists(os.path.join(d, "qa", "cases.csv")):
                    qa = os.path.join(d, "qa"); break
                if os.path.basename(d) == "qa" and os.path.exists(os.path.join(d, "cases.csv")):
                    qa = d; break
    if not qa:
        return 0
    active = marker or any(os.path.exists(os.path.join(qa, f)) for f in (".qa_active", "cases.csv"))
    if not active:
        return 0
    if marker and not os.path.isdir(qa):
        sys.stderr.write("STOP GATE: the run's qa/ folder is missing. Restore it (or re-run qa_typeplan.py init) and keep testing. Do not end the turn.\n")
        return 2
    bud = os.path.join(qa, "BUDGET_REACHED"); bflag = os.path.join(qa, ".budget_stop_given")
    if os.path.exists(bud):
        if os.path.exists(bflag):
            for f in (bud, bflag):
                try:
                    os.remove(f)
                except OSError:
                    pass
            return 0
        try:
            with open(bflag, "w", encoding="utf-8") as fh:
                fh.write("1")
        except OSError:
            pass
        sys.stderr.write("STOP GATE: the session budget is reached. Write ONE final message: say plainly the run is NOT finished, what was done, and how to resume (qa_runner.py next --agent NAME). Then you may stop.\n")
        return 2
    cmd = [sys.executable, "-I", os.path.join(HERE, "qa_stopgate.py"), "--qa", qa, "--json"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode in (0, 10):
        for f in (".stophook_count", ".handoff_given"):
            try:
                os.remove(os.path.join(qa, f))
            except OSError:
                pass
        return 0
    try:
        d = json.loads(r.stdout)
        work = d.get("work", [])
    except ValueError:
        work = [{"rule": "GATE", "do": "the gate could not run (exit %d): %s. Fix qa/ (cases.csv, results, types.json must exist and be valid) and run qa_stopgate.py" % (r.returncode, (r.stderr or r.stdout).strip()[-300:])}]
    n = len(work)
    cp = os.path.join(qa, ".stophook_count")
    try:
        with open(cp, encoding="utf-8") as fh:
            last = json.load(fh)
    except (OSError, ValueError):
        last = {"blocks": 0, "best": n}
    if n < last.get("best", n):
        last = {"blocks": 0, "best": n}
    last["blocks"] = last.get("blocks", 0) + 1
    try:
        with open(cp, "w", encoding="utf-8") as fh:
            json.dump(last, fh)
    except OSError:
        pass
    lines = ["STOP GATE: %d items of testing work remain. Do not end the turn and do not ask the owner. Do these now:" % n]
    seen = {}
    for w in work:
        seen[w["rule"]] = seen.get(w["rule"], 0) + 1
        if seen[w["rule"]] <= 6:
            lines.append("- [%s] %s %s" % (w["rule"], w.get("case") or w.get("finding") or "", w["do"]))
    lines.append("counts by rule: " + ", ".join("%s %d" % kv for kv in sorted(seen.items())))
    if last["blocks"] > 40:
        flag = os.path.join(qa, ".handoff_given")
        try:
            with open(os.path.join(qa, "OWNER_HANDOFF.txt"), "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
        except OSError:
            pass
        if os.path.exists(flag):
            for f in (flag, cp):
                try:
                    os.remove(f)
                except OSError:
                    pass
            return 0
        try:
            with open(flag, "w", encoding="utf-8") as fh:
                fh.write("1")
        except OSError:
            pass
        sys.stderr.write("STOP GATE: 40 attempts without progress. Write ONE final message listing these %d open items, each with why it is stuck and what unblocks it (qa/OWNER_HANDOFF.txt). Say plainly that the run is NOT finished. Then you may stop.\n" % n)
        return 2
    sys.stderr.write("\n".join(lines) + "\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        sys.stderr.write("stop hook error, blocking: %r\n" % (e,))
        sys.exit(2)
