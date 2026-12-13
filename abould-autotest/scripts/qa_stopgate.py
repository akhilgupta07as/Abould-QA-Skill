#!/usr/bin/env python3
"""qa_stopgate.py - the "may I stop now?" gate. Standard library only.

The agent MUST run this before it writes its final message or ends its turn.
It exists so nobody has to type "continue" or "next step" between passes.

Usage:
  qa_stopgate.py --qa qa [--message final_message.txt] [--json]

Exit codes:
  0   DONE. All work the agent can do alone is finished. Send the final message.
  10  OWNER_ONLY. Everything left needs the owner (a password to type, a second account,
      a go-ahead). The agent sends ONE batched message listing every ask, then ends the turn.
  1   KEEP_WORKING. The printed list is the next work. Do it now; never ask permission first.
  2   usage or unreadable input.

Inputs (all optional except cases):
  qa/cases.csv                 case list (column case_id)
  qa/packets/*.json | qa/results/*.json | qa/findings/*.json | qa/merged.json
  qa/asks.jsonl                one line per request already sent to the owner:
                               {"need": "second account for chat", "reason": "needs_creds", "case_ids": [...]}
  qa/passes.jsonl              one line per finished pass: {"pass": 1, "cases_run": 40, "new_confirmed": 5}

What keeps the agent working (KEEP_WORKING):
  R1  a case has no result, or its result is not_run
  R2  a fail result has no finding_id
  R3  a case is blocked for a reason the agent can fix alone (needs_url, needs_prd, env_fault, needs_guard,
      other) and has fewer than 2 attempts, or is blocked for an owner reason that was never asked
  R4  a finding is only "inferred" (or confirmed with fewer than 2 reproductions) and nobody tried to reproduce it
      a second time (repro.attempts < 2), unless it carries "cannot_reproduce_reason"
  R5  fewer than 2 passes recorded, unless the last pass found fewer than 1 new confirmed finding per 50 cases,
      or 3 passes are done (SKILL.md section 10, rule 3)
  R6  a P0 case is untested and not owner-blocked
  R7  qa/types.json is missing (run qa_typeplan.py init), so nobody has planned the 181 testing types
  R8  an applicable testing type (status planned in qa/types.json) has no case naming it in type_no
  R9  qa/inventory.csv is missing, or a row in it has no case (inv_ref), so a screen or route is untested
  R11 the inventory is only routes: it must also list the forms, buttons and states on the screens (at least as many
      element rows as route rows), and every form row needs 2 cases (a positive and a negative)
  R12 more than 5 types are skipped by hand with reason "other": try them first (timers, frame callbacks, DevTools
      emulation, a second context) or ask the owner once
  R13 the pass log is not backed by results: passes.jsonl may not claim more cases than results exist, and a pass only
      counts if its cases_run matches results written after the previous pass
  R10 too few cases for the plan: fewer than 1 case per planned type plus 1 per inventory row

Hand-back phrases ("if you want", "want me to", "should I", ...) in --message are an error (exit 1)
unless the state is OWNER_ONLY, where they are allowed inside the one batched ask.
"""
import argparse, collections, csv, glob, json, os, re, sys

HANDBACK = [
    r"\bif you want\b", r"\bif you'd like\b", r"\bwant me to\b", r"\bshould i\b", r"\bshall i\b",
    r"\bwould you like\b", r"\blet me know if\b", r"\bsay the word\b", r"\bnext step is for you\b",
    r"\bonce you (confirm|say)\b", r"\bwaiting for your\b", r"\bdo you want\b",
]
# reasons the agent can resolve alone (retry with another route) versus reasons that need the owner
SELF = {"needs_url", "needs_prd", "env_fault", "needs_guard", "other", "time_gated", None, ""}
OWNER = {"needs_creds", "needs_go_ahead", "needs_device", "needs_build", "needs_backend", "needs_code"}


def jload(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def jlines(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
    except OSError:
        pass
    return out


def collect(qa):
    results, findings = [], []
    files = glob.glob(os.path.join(qa, "packets", "*.json")) + glob.glob(os.path.join(qa, "results", "*.json")) \
        + glob.glob(os.path.join(qa, "findings", "*.json"))
    # merged.json may be stale: read it AND the packet files, the newest timestamp per id wins
    m = jload(os.path.join(qa, "merged.json"))
    if m is not None:
        recs = m if isinstance(m, list) else (m.get("findings", []) + m.get("results", []))
        for r in recs:
            if isinstance(r, dict):
                (findings if "id" in r else results).append(r)
    for p in files:
        d = jload(p)
        if d is None:
            continue
        for r in (d if isinstance(d, list) else [d]):
            if isinstance(r, dict):
                (findings if "id" in r else results).append(r)
    # newest result per case wins
    best = {}
    for r in results:
        k = r.get("case_id")
        if k and (k not in best or str(r.get("ts", "")) >= str(best[k].get("ts", ""))):
            best[k] = r
    fbest = {}
    for f in findings:
        k = f.get("id")
        if k and (k not in fbest or str(f.get("ts", "")) >= str(fbest[k].get("ts", ""))):
            fbest[k] = f
    return best, fbest


def plan_work(qa, cases, work):
    """R7-R10: the case list itself must cover the testing types and the app inventory."""
    tpath = os.path.join(qa, "types.json")
    ipath = os.path.join(qa, "inventory.csv")
    have = {}
    for c in cases:
        for tok in re.split(r"[;,\s|]+", c.get("type_no") or ""):
            if tok.isdigit():
                have.setdefault(int(tok), []).append(c.get("case_id"))
    t = jload(tpath)
    planned = []
    if t is None:
        work.append({"rule": "R7", "do": "run: python3 -I scripts/qa_typeplan.py init --qa qa, then write cases for every planned type"})
    else:
        planned = [r for r in t.get("types", []) if r.get("status") == "planned"]
        missing = [r for r in planned if r["no"] not in have]
        for r in missing:
            work.append({"rule": "R8", "case": "type %d" % r["no"],
                         "do": "write and run cases for testing type %d %s (or resolve it with qa_typeplan.py resolve --status skipped|na and a reason)" % (r["no"], r.get("name", ""))})
    inv = []
    try:
        with open(ipath, newline="", encoding="utf-8") as f:
            inv = list(csv.DictReader(f))
    except OSError:
        work.append({"rule": "R9", "do": "build qa/inventory.csv: walk every route, screen, tab, form, button and state per role (SKILL.md 2b)"})
    refs = {c.get("inv_ref") for c in cases}
    for r in inv:
        if r.get("inv_id") and r["inv_id"] not in refs:
            work.append({"rule": "R9", "case": r["inv_id"], "do": "no case covers inventory row %s %s; write and run one" % (r["inv_id"], r.get("screen", ""))})
    kinds = collections.Counter((r.get("kind") or "").strip().lower() for r in inv)
    routes_n = kinds.get("route", 0)
    elems_n = sum(v for k, v in kinds.items() if k not in ("route", ""))
    if inv and elems_n < routes_n:
        work.append({"rule": "R11", "do": "inventory has %d route rows but only %d element rows: open each screen and list its forms, buttons, tabs, filters and states (kind form|action|state|nav), then write cases" % (routes_n, elems_n)})
    per_inv = collections.Counter(c.get("inv_ref") for c in cases)
    for r in inv:
        if (r.get("kind") or "").lower() in ("form",) and per_inv.get(r.get("inv_id"), 0) < 2:
            work.append({"rule": "R11", "case": r["inv_id"], "do": "form %s needs a positive and a negative case" % (r.get("element") or r.get("screen", ""))})
    if t is not None:
        hand = [r for r in t.get("types", []) if r.get("manual") and r.get("reason") == "other" and r.get("status") == "skipped"]
        if len(hand) > 5:
            work.append({"rule": "R12", "do": "%d types are skipped by hand as other (limit 5). Try them before closing: %s" % (len(hand), ", ".join(str(r["no"]) for r in hand))})
    need = len(planned) + len(inv)
    if t is not None and len(cases) < need:
        work.append({"rule": "R10", "do": "only %d cases for %d planned types and %d inventory rows; write at least %d more" % (len(cases), len(planned), len(inv), need - len(cases))})


def main(argv=None):
    ap = argparse.ArgumentParser(description="may-I-stop gate")
    ap.add_argument("--qa", default="qa")
    ap.add_argument("--message", help="file with the draft final message to lint")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    cases_path = os.path.join(a.qa, "cases.csv")
    try:
        with open(cases_path, newline="", encoding="utf-8") as f:
            cases = list(csv.DictReader(f))
    except OSError:
        print("cannot read %s" % cases_path, file=sys.stderr)
        return 2
    prio = {c["case_id"]: (c.get("priority") or "P2") for c in cases}
    results, findings = collect(a.qa)
    asks = jlines(os.path.join(a.qa, "asks.jsonl"))
    asked_cases = set()
    for k in asks:
        for c in k.get("case_ids") or []:
            asked_cases.add(c)
    passes = jlines(os.path.join(a.qa, "passes.jsonl"))
    total_res = len(results)
    claimed = 0
    for pz in passes:
        claimed += int(pz.get("cases_run", 0) or 0)

    work, owner = [], []
    plan_work(a.qa, cases, work)

    for cid in prio:
        r = results.get(cid)
        if r is None or r.get("status") == "not_run":
            work.append({"rule": "R1", "case": cid, "do": "run this case and write its result"})
            continue
        st = r.get("status")
        if st == "fail" and not r.get("finding_id"):
            work.append({"rule": "R2", "case": cid, "do": "write a finding for this failure (or mark the case pass with evidence)"})
        if st == "blocked":
            reason = r.get("blocked_reason")
            attempts = int(r.get("attempts", 1) or 1)
            if reason in OWNER:
                if cid in asked_cases:
                    owner.append({"case": cid, "reason": reason, "note": r.get("actual", "")})
                else:
                    work.append({"rule": "R3", "case": cid, "do": "owner item never requested: add it to qa/asks.jsonl and to the ONE batched message, then continue other work"})
            elif attempts < 2:
                work.append({"rule": "R3", "case": cid, "do": "blocked for '%s' which the agent can try another way; retry once by a different route" % reason})

    for fid, f in findings.items():
        if f.get("status") == "dropped" or f.get("classification") in ("environment_fault",):
            continue
        rp = f.get("repro") or {}
        weak = f.get("status") == "inferred" or int(rp.get("passes", 0) or 0) < 2
        if weak and int(rp.get("attempts", 0) or 0) < 2 and not f.get("cannot_reproduce_reason"):
            work.append({"rule": "R4", "finding": fid, "do": "reproduce a second time in a fresh context, then set repro.attempts/passes (or add cannot_reproduce_reason)"})

    if passes and claimed > total_res * 3:
        work.append({"rule": "R13", "do": "passes.jsonl claims %d cases run but only %d results exist; fix the log or run the cases" % (claimed, total_res)})
    n = len(passes)
    last = passes[-1] if passes else None
    if n < 3:
        if n < 2:
            quiet = False
            if last and int(last.get("cases_run", 0) or 0) > 0:
                quiet = (int(last.get("new_confirmed", 0)) * 50.0 / int(last["cases_run"])) < 1.0 and n >= 1
            # a pass that found almost nothing may end the loop, but never before 2 passes are on record
            work.append({"rule": "R5", "do": "run pass %d: re-open the coverage matrix, take untouched rows and the areas with most bugs%s"
                         % (n + 1, " (last pass was quiet, one more confirms it)" if quiet else "")})
        else:
            quiet = int(last.get("cases_run", 0) or 0) > 0 and (int(last.get("new_confirmed", 0)) * 50.0 / int(last["cases_run"])) < 1.0
            if not quiet:
                work.append({"rule": "R5", "do": "pass %d found %s new confirmed findings; run pass %d" % (n, last.get("new_confirmed"), n + 1)})

    for cid, p in prio.items():
        if p == "P0":
            r = results.get(cid)
            if r is None or r.get("status") in ("not_run",):
                if not any(w.get("case") == cid for w in work):
                    work.append({"rule": "R6", "case": cid, "do": "P0 case untested"})

    if work:
        state, code = "KEEP_WORKING", 1
    elif owner:
        state, code = "OWNER_ONLY", 10
    else:
        state, code = "DONE", 0

    lint = []
    if a.message:
        try:
            text = open(a.message, encoding="utf-8").read().lower()
        except OSError:
            print("cannot read %s" % a.message, file=sys.stderr)
            return 2
        for pat in HANDBACK:
            if re.search(pat, text):
                lint.append(pat)
        if lint and state != "OWNER_ONLY":
            code = 1
            state = "KEEP_WORKING" if state == "KEEP_WORKING" else "REWRITE_MESSAGE"

    out = {"state": state, "work": work, "owner_asks": owner, "handback_phrases": lint,
           "passes_recorded": n}
    if a.json:
        print(json.dumps(out, indent=1))
    else:
        print(state)
        for w in work[:25]:
            print("  - [%s] %s %s" % (w["rule"], w.get("case") or w.get("finding") or "", w["do"]))
        if len(work) > 25:
            print("  ... and %d more" % (len(work) - 25))
        for o in owner:
            print("  * owner: %s (%s)" % (o["case"], o["reason"]))
        for p in lint:
            print("  ! hand-back phrase in message: %s" % p)
        if state == "KEEP_WORKING":
            print("Do not write a final message. Do the work above now, then run this gate again.")
        elif state == "OWNER_ONLY":
            print("Send ONE message with every owner item above, then end the turn.")
        elif state == "REWRITE_MESSAGE":
            print("Rewrite the message without questions or offers: state results and what was done.")
    return code


if __name__ == "__main__":
    sys.exit(main())
