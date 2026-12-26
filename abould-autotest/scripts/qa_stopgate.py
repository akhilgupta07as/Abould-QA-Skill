#!/usr/bin/env python3
"""qa_stopgate.py v3 - the "may I stop now?" gate. Standard library only.

The agent MUST run this before it writes a final message or ends a turn. A Stop hook (scripts/stop_hook.py)
runs it for the agent, so stopping does not depend on the agent remembering. Nothing here trusts what the agent
wrote about itself: the type plan is recomputed from qa/project.yaml, pass numbers come from the results, and every
"done" needs evidence on disk.

Usage:  qa_stopgate.py --qa qa [--message FILE] [--json] [--flow-gate]
Exit:   0 DONE | 10 OWNER_ONLY (one batched ask) | 1 KEEP_WORKING or REWRITE_MESSAGE | 2 usage
Optional --flow-gate enforces draft flow-based rules (R19, R20, R23, R24, R27) for owner review.

Rules (each prints as [Rn]):
 R1  case has no result, or status is not pass/fail/blocked (not_run, deferred, waived, bogus ...)
 R2  fail without a finding that exists and is not dropped
 R3  blocked case that is not a real blocker (see BLOCKERS below)
 R4  finding inferred or seen once: needs repro.attempts >= 2, or a cannot_reproduce_reason of >= 60 chars that
     names an owner ask which exists in qa/asks.jsonl
 R5  no second pass: every P0 case and every fail of severity medium or high needs a result with pass >= 2
     (results carry "pass": 1,2,3; a retest is a new result with a higher pass and a newer ts)
 R6  P0 case is not pass or fail with evidence
 R7  qa/types.json missing, or missing any of the 181 types
 R8  planned type has fewer than 2 distinct real cases, or no case with evidence (a case counts for at most 3
     types; generic cases whose steps equal their title do not count)
 R9  inventory missing, case points at an inventory row that does not exist, or a row has too few cases:
     route 2, form 2, action 1, state 1
 R10 fewer cases than 2 per planned type plus 1 per inventory row
 R11 route without any element row (unless the row note says "static")
 R16 a type a URL-only run can do was closed as needs_code/backend/build/device (page weight, headers, SEO, PWA, consent, regional reachability)
 R18 two-question stop check: before DONE or OWNER_ONLY, qa/stopcheck.json answers Q1 (all cases that need no owner input done?) and Q2 (everything the skill names done?) with counts the gate recomputes; any 'items' answer sends the agent back to work
 R17 an exit criterion of SKILL section 10 or a section 8 deliverable is missing (requirements, 3+ cases per type, simple words and fix per finding, screenshots, independent verifier, dev pack, retro, residual list, regression suite)
 R12 plan was shrunk by hand: types.json compared with what qa_typeplan.py would produce; manual downgrades above
     15 percent of the planned set, owner-reason skips with no ask, types 178-181 downgraded, na without a
     verifying passed case (field verified_by)
 R13 more than 5 self-reason blocks, or more than 10 percent of cases blocked for the owner
 R14 pass without evidence on disk or inline log (>= 60 chars), or actual under 40 chars, for P0/P1 always and for
     90 percent of all passes
Hand-back phrases in --message are an error unless the state is OWNER_ONLY. A final message that ends in a
question is an error outside OWNER_ONLY.

BLOCKERS the agent may not park on the owner: anything the project already allows (a test server confirmed by the
owner allows test writes, uploads and form saves), and any work the agent can do with a throwaway account.
Owner-only is the closed set: typing a password or code, bank or government ID data, a physical device,
consent of a third party (booking a real provider), and the final account deletion. Block field ask_kind must
name one of: password, bank_or_id, physical_device, third_party, final_delete.
"""
import argparse, collections, csv, glob, json, os, re, sys, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

HANDBACK = [r"\bif you want\b", r"\bif you'd like\b", r"\bwant me to\b", r"\bshould i\b", r"\bshall i\b", r"\bwould you like\b",
            r"\blet me know\b", r"\bsay the word\b", r"\bnext step is for you\b", r"\bonce you (confirm|say)\b",
            r"\bwaiting for your\b", r"\bdo you want\b", r"\bi can also\b", r"\bready when you are\b", r"\bhappy to\b", r"\bnext steps?:", r"\bping me\b", r"\btell me (what|which|if)\b", r"\bfurther (help|assistance|testing)\b", r"\banything else\b"]
SELF = {"needs_url", "needs_prd", "env_fault", "needs_guard", "other", "time_gated"}
OWNER = {"needs_creds", "needs_go_ahead", "needs_device", "needs_build", "needs_backend", "needs_code"}
ASK_KINDS = {"password", "bank_or_id", "physical_device", "third_party", "final_delete"}
OK_STATUS = {"pass", "fail", "blocked"}
TYPE_LOCK = {178, 179, 180, 181}


def jload(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def jlines(p):
    out = []
    try:
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return out


def isots(v):
    try:
        t = datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return t.timestamp()
    except ValueError:
        return None


def collect(qa):
    """Results: records with case_id. Findings: records with title+severity (or id and no case_id)."""
    res, fnd = [], []
    files = glob.glob(os.path.join(qa, "packets", "*.json")) + glob.glob(os.path.join(qa, "results", "*.json")) + \
        glob.glob(os.path.join(qa, "findings", "*.json"))
    m = jload(os.path.join(qa, "merged.json")) if not files else None
    srcs = []
    if m is not None:
        srcs.append(m if isinstance(m, list) else (m.get("findings", []) + m.get("results", [])))
    for p in files:
        d = jload(p)
        if d is not None:
            if isinstance(d, dict) and ("results" in d or "findings" in d):
                srcs.append((d.get("results") or []) + (d.get("findings") or []))
            else:
                srcs.append(d if isinstance(d, list) else [d])
    for lst in srcs:
        for r in lst:
            if isinstance(r, dict):
                if r.get("case_id"):
                    res.append(r)
                elif r.get("title") or r.get("severity"):
                    fnd.append(r if r.get("id") else dict(r, id="(no id) " + str(r.get("title", ""))[:40], _noid=True))
    now = datetime.datetime.now(datetime.timezone.utc).timestamp()
    hist = collections.defaultdict(list)
    for r in res:
        t = isots(r.get("ts"))
        if t is None or t > now + 600:
            r = dict(r, ts="1970-01-01T00:00:00Z", _badts=True)
        hist[r["case_id"]].append(r)
    best, retest = {}, {}
    for cid, lst in hist.items():
        lst.sort(key=lambda r: (int(r.get("pass", 1) or 1), str(r.get("ts"))))
        best[cid] = max(lst, key=lambda r: (str(r.get("ts")), int(r.get("pass", 1) or 1)))
        retest[cid] = max(int(r.get("pass", 1) or 1) for r in lst)
    fb = {}
    for f in fnd:
        k = f["id"]
        if k not in fb or str(f.get("ts", "")) >= str(fb[k].get("ts", "")):
            fb[k] = f
    collect.hist = hist
    return best, retest, fb


def ev_sig(qa, r):
    """Signatures of the evidence items that really count: files inside qa/ (>= 40 bytes) or inline text of 60+
    characters with 12+ distinct characters. Anything else (/etc/hostname, 'AAAA...') is no evidence."""
    out = []
    root = os.path.realpath(qa)
    for e in r.get("evidence") or []:
        if not isinstance(e, dict):
            continue
        p = e.get("path")
        if p:
            q0 = os.path.basename(os.path.normpath(qa))
            if p.startswith(q0 + "/"):
                p = p[len(q0) + 1:]
            fp = os.path.realpath(os.path.join(qa, p))
            if fp.startswith(root + os.sep) and os.path.isfile(fp) and os.path.getsize(fp) >= 20:
                import hashlib
                out.append("f:" + hashlib.sha1(open(fp, "rb").read()).hexdigest())
                continue
        t = str(e.get("text") or e.get("log") or e.get("body") or e.get("output") or "")
        if len(t) >= 60 and len(set(t)) >= 12:
            import hashlib
            out.append("t:" + hashlib.sha1(t.encode()).hexdigest())
    return out


def has_evidence(qa, r):
    return bool(ev_sig(qa, r))


def plan_checks(qa, cases, results, work, catalog=None):
    cmap = {c["case_id"]: c for c in cases}
    tcat = jload(catalog or os.path.join(HERE, "..", "references", "types-catalog.json"))
    types = jload(os.path.join(qa, "types.json"))
    if types is None or tcat is None:
        work.append({"rule": "R7", "do": "run: python3 -I scripts/qa_typeplan.py init --qa qa, then write cases for every planned type"})
        return [], set()
    have_nos = {r.get("no") for r in types.get("types", [])}
    missing = [t["no"] for t in tcat["types"] if t["no"] not in have_nos]
    if missing:
        work.append({"rule": "R7", "do": "types.json lacks %d of the catalog types (e.g. %s): re-run qa_typeplan.py init (the plan is rebuilt; use --force only if the owner wants resolutions reset)" % (len(missing), missing[:6])})
        return [], set()
    from qa_typeplan import compute_plan
    from qa_http import parse_yaml
    pp = os.path.join(qa, "project.yaml")
    try:
        raw = open(pp, encoding="utf-8").read()
        proj = parse_yaml(raw) or {}
    except OSError:
        work.append({"rule": "R12", "do": "qa/project.yaml is missing: restore it (the plan is computed from it)"})
        return [], set()
    if not proj:
        work.append({"rule": "R12", "do": "qa/project.yaml is empty: restore it"})
        return [], set()
    plog = jlines(os.path.join(qa, "plan_log.jsonl"))
    if not plog:
        work.append({"rule": "R12", "do": "no qa/plan_log.jsonl: run qa_typeplan.py init (it records the inputs the plan was made from)"})
    else:
        first = plog[0].get("inputs") or {}
        now_in = (proj.get("inputs") or {}) if isinstance(proj, dict) else {}
        for k, v in first.items():
            if str(v).lower() in ("yes", "true") and str(now_in.get(k, "")).lower() not in ("yes", "true"):
                work.append({"rule": "R12", "do": "input '%s' was yes at first planning and is now %s: inputs may not be reduced to shrink the plan" % (k, now_in.get(k))})
        if plog[-1].get("project_sha") != __import__("hashlib").sha1(raw.encode()).hexdigest():
            work.append({"rule": "R12", "do": "project.yaml changed after the plan was made: run qa_typeplan.py init (no --force: it keeps your resolutions) so the plan is recomputed and logged"})
    fresh, _ = compute_plan(tcat, proj)
    fresh_by = {r["no"]: r for r in fresh}
    cur = {r["no"]: r for r in types["types"]}
    asks = jlines(os.path.join(qa, "asks.jsonl"))
    asked_types = set()
    for k in asks:
        for n in k.get("type_nos") or []:
            asked_types.add(n)
    planned_fresh = [n for n, r in fresh_by.items() if r["status"] == "planned"]
    down = [n for n in planned_fresh if cur[n]["status"] in ("skipped", "na", "human", "decide")]
    def _verified(n):
        v = cur[n].get("verified_by")
        vt = [int(t) for t in re.split(r"[;,\s|]+", (cmap.get(v) or {}).get("type_no") or "") if t.isdigit()]
        return cur[n]["status"] == "na" and v and results.get(v, {}).get("status") == "pass" and n in vt and len(str(cur[n].get("note", ""))) >= 20
    used = collections.Counter(cur[n].get("verified_by") for n in down if cur[n]["status"] == "na")
    def _ok_na(n):
        v = cur[n].get("verified_by")
        toks = [int(t) for t in re.split(r"[;,\s|]+", (cmap.get(v) or {}).get("type_no") or "") if t.isdigit()][:3]
        return _verified(n) and n in toks and used[v] <= 3
    unver = [n for n in down if not _ok_na(n)]
    cap = max(3, int(0.10 * len(planned_fresh)))
    if len(unver) > cap:
        work.append({"rule": "R12", "do": "%d of %d planned types were closed by hand without proof (limit %d). A type that does not apply is closed as na WITH a note and verified_by (its own passed case showing the feature is absent; one case may prove at most 3 types): %s" % (len(unver), len(planned_fresh), cap, unver[:20])})
    for n in down:
        r = cur[n]
        if n in TYPE_LOCK:
            work.append({"rule": "R12", "case": "type %d" % n, "do": "types 178-181 are mandatory for a web or mobile app with data and cannot be closed"})
        elif r["status"] == "skipped" and n in URL_ONLY_TYPES and r.get("reason") in ("needs_code", "needs_backend", "needs_build", "needs_device"):
            work.append({"rule": "R16", "case": "type %d" % n, "do": "type %d can be run from the URL alone (black-box substitute, 11-input-modes.md row 'URL only'): it was closed as %s. Run it now; if one part truly cannot run, split it into a case that runs and a case that is blocked" % (n, r.get("reason"))})
        elif r["status"] == "na":
            v = r.get("verified_by")
            vt = [int(t) for t in re.split(r"[;,\s|]+", (cmap.get(v) or {}).get("type_no") or "") if t.isdigit()]
            if not v or results.get(v, {}).get("status") != "pass" or n not in vt or len(str(r.get("note", ""))) < 20:
                work.append({"rule": "R12", "case": "type %d" % n, "do": "na needs a 20+ character note and verified_by: a PASSED case whose type_no includes %d and that proves it" % n})
        elif r.get("reason") == "other" and len(str(r.get("note", ""))) < 20:
            work.append({"rule": "R12", "case": "type %d" % n, "do": "skip reason other needs a note of 20+ characters saying what you tried"})
        elif r.get("reason") in OWNER and n not in asked_types:
            work.append({"rule": "R12", "case": "type %d" % n, "do": "skipped as %s but never asked: do it yourself or add type_nos to qa/asks.jsonl" % r.get("reason")})
    real = {}
    def _nk(c):
        return re.sub(r"\d+", "#", (c.get("steps") or "").strip().lower()) + "|" + (c.get("test_data") or "").strip().lower()
    norm = collections.Counter(_nk(c) for c in cases)
    nact = collections.Counter(re.sub(r"\d+", "#", str(results.get(c["case_id"], {}).get("actual", "")).strip().lower()) for c in cases)
    for k, v in norm.items():
        if v > 3 and len(cases) > 10:
            work.append({"rule": "R8", "do": "%d cases share the same steps text '%s...': write real distinct steps per case" % (v, k[:40])})
    for k, v in nact.items():
        if v > 8 and k:
            work.append({"rule": "R14", "do": "%d results share the same 'actual' text '%s...': record what was really observed" % (v, k[:40])})
    for c in cases:
        steps = (c.get("steps") or "").strip().lower()
        title = (c.get("title") or "").strip().lower()
        if steps == title or "checks on the" in title or norm[_nk(c)] > 3 and len(cases) > 10:
            continue
        toks = [int(t) for t in re.split(r"[;,\s|]+", c.get("type_no") or "") if t.isdigit()][:3]
        for t in toks:
            real.setdefault(t, []).append(c["case_id"])
    planned = [n for n, r in cur.items() if r["status"] == "planned"]
    for n in planned:
        cids = real.get(n, [])
        ev = [c for c in cids if results.get(c, {}).get("status") in ("pass", "fail")]
        if len(cids) < 2 or not ev:
            work.append({"rule": "R8", "case": "type %d" % n,
                         "do": "%s: has %d real case(s), needs 2 with a run result and different steps" % (cur[n].get("name") or "type %d" % n, len(cids))})
    return planned, set(real)


# types the skill says a URL-only run can do (references/11-input-modes.md): they may not be closed as needs_code / needs_backend / needs_build / needs_device
URL_ONLY_TYPES = {11, 19, 30, 151, 152, 157, 172}


def flow_gate_checks(qa, cases, results, work):
    """Draft flow-based gate checks (R19, R20, R23, R24, R27) enabled by --flow-gate."""
    fcsv = os.path.join(qa, "flows.csv")
    fmd = os.path.join(qa, "flows.md")
    flows = None
    if not os.path.exists(fcsv) or not os.path.exists(fmd):
        work.append({"rule": "R19", "do": "write qa/flows.csv and qa/flows.md before running --flow-gate (references/12-flow-based-case-design.md)"})
    else:
        try:
            with open(fcsv, newline="", encoding="utf-8") as fh:
                flows = list(csv.DictReader(fh))
        except OSError:
            work.append({"rule": "R19", "do": "qa/flows.csv is unreadable"})
    if flows is not None:
        actors = {x.strip().lower() for f in flows for x in re.split(r"[;,|]", f.get("actors") or "") if x.strip()}
        has_money = any((f.get("money") or "").strip().lower() == "yes" or (f.get("kind") or "").strip() == "money" for f in flows)
        if (len(actors) >= 2 or has_money) and not any((f.get("kind") or "").strip() in ("cross_role", "crossrole") for f in flows):
            work.append({"rule": "R19", "do": "multi-role or paid product needs at least one cross_role flow in qa/flows.csv"})
        from check_cases import verify_money_math, flow_lint, case_lint
        ferrs, fwarns = [], []
        table = flow_lint(cases, flows, ferrs, fwarns)
        verify_money_math(cases, ferrs)
        case_lint(cases, ferrs.append)
        for e in ferrs[:8]:
            work.append({"rule": "R23", "do": "check_cases --flows --strict-lint error: %s" % e})
        by_flow = collections.defaultdict(list)
        for c in cases:
            for fr in [x.strip() for x in re.split(r"[;,|]", c.get("flow_ref") or "") if x.strip()]:
                by_flow[fr].append(c)
        for t in table:
            if t.get("priority") in ("P0", "P1"):
                e2e_run = any((c.get("case_kind") or "").strip() == "e2e" and (results.get(c["case_id"]) or {}).get("status") in ("pass", "fail")
                              for c in by_flow.get(t["flow_id"], []))
                if not e2e_run:
                    work.append({"rule": "R20", "do": "P0/P1 flow %s needs a run e2e case (pass or fail)" % t["flow_id"]})
    req_path = os.path.join(qa, "requirements.csv")
    if os.path.exists(req_path):
        try:
            with open(req_path, newline="", encoding="utf-8") as fh:
                reqs = list(csv.DictReader(fh))
            if reqs:
                vague_reqs = sum(1 for r in reqs if re.match(r"(?i)^(behaviour of area|route behaviour)\b", (r.get("requirement") or "").strip()))
                if (len(reqs) - vague_reqs) < 0.8 * len(reqs):
                    work.append({"rule": "R24", "do": "at least 80%% of qa/requirements.csv must name business capabilities instead of 'Behaviour of area X' (%d/%d generic)" % (vague_reqs, len(reqs))})
        except OSError:
            pass
    cr_path = os.path.join(qa, "case-review.md")
    if not os.path.exists(cr_path):
        work.append({"rule": "R27", "do": "write qa/case-review.md answering all 12 lead self-review questions"})
    else:
        from check_cases import check_case_review
        cr_errs = []
        check_case_review(cr_path, cr_errs)
        for e in cr_errs[:6]:
            work.append({"rule": "R27", "do": e})


def main(argv=None):
    ap = argparse.ArgumentParser(description="may-I-stop gate")
    ap.add_argument("--qa", default="qa"); ap.add_argument("--message"); ap.add_argument("--json", action="store_true"); ap.add_argument("--catalog", default=os.environ.get("QA_CATALOG")); ap.add_argument("--pre-finish", action="store_true"); ap.add_argument("--flow-gate", action="store_true", help="enforce draft flow-based rules R19/R20/R23/R24/R27")
    a = ap.parse_args(argv)
    qa = a.qa
    try:
        with open(os.path.join(qa, "cases.csv"), newline="", encoding="utf-8") as fh:
            cases = list(csv.DictReader(fh))
    except OSError:
        print("cannot read %s/cases.csv" % qa, file=sys.stderr); return 2
    results, retest, findings = collect(qa)
    asks = jlines(os.path.join(qa, "asks.jsonl"))
    asked_cases = {c for k in asks for c in (k.get("case_ids") or [])}
    prio = {c["case_id"]: (c.get("priority") or "P2").upper() for c in cases}
    cmap = {c["case_id"]: c for c in cases}
    work, owner = [], []
    mode = ""
    try:
        from qa_http import parse_yaml
        with open(os.path.join(qa, "project.yaml"), encoding="utf-8") as fh:
            mode = str((parse_yaml(fh.read()) or {}).get("run_mode", "")).lower()
    except Exception:
        pass
    _pl = jlines(os.path.join(qa, "plan_log.jsonl"))
    if mode and (not _pl or str(_pl[0].get("run_mode", "")).lower() != mode):
        if mode in ("quick", "quick_p0", "e", "retest", "regression", "b", "c"):
            work.append({"rule": "R12", "do": "run_mode '%s' in project.yaml was not set when the run was planned: the owner sets it before `qa_typeplan.py init`; a mid-run change is ignored" % mode})
        mode = ""
    partial = os.path.exists(os.path.join(qa, "BUDGET_REACHED"))
    if mode in ("quick", "quick_p0", "e", "retest", "regression", "b", "c"):
        keep = None
        if mode in ("retest", "regression", "b", "c"):
            try:
                keep = {l.strip() for l in open(os.path.join(qa, "scope.txt"), encoding="utf-8") if l.strip()}
            except OSError:
                work.append({"rule": "R10", "do": "run_mode %s needs qa/scope.txt with the case IDs in scope (one per line)" % mode})
                keep = set()
        cases = [c for c in cases if (c.get("priority") or "").upper() == "P0"] if keep is None else [c for c in cases if c["case_id"] in keep]
        prio = {c["case_id"]: (c.get("priority") or "P2").upper() for c in cases}
        cmap = {c["case_id"]: c for c in cases}

    # R1-R3, R6, R13, R14
    n_other = n_owner = 0
    weak_pass = []
    for cid in prio:
        r = results.get(cid)
        if r is None:
            work.append({"rule": "R1", "case": cid, "do": "run this case and write its result"}); continue
        st = r.get("status")
        if st not in OK_STATUS:
            work.append({"rule": "R1", "case": cid, "do": "status '%s' is not pass, fail or blocked: run the case" % st}); continue
        if st == "fail":
            f = findings.get(r.get("finding_id"))
            if f is None or f.get("status") == "dropped":
                work.append({"rule": "R2", "case": cid, "do": "fail needs a finding that exists (finding_id %s)" % r.get("finding_id")})
        elif st == "blocked":
            reason = r.get("blocked_reason"); att = r.get("attempt_log") or []
            if reason in SELF or reason in (None, ""):
                n_other += 1
                if len(att) < 2:
                    work.append({"rule": "R3", "case": cid, "do": "self-reason block '%s' needs attempt_log with two different routes; try again" % reason})
            elif reason in OWNER:
                kind = r.get("ask_kind")
                if kind not in ASK_KINDS:
                    work.append({"rule": "R3", "case": cid, "do": "not an owner-only blocker: do it yourself (project allows test writes and uploads); owner-only is only password, bank_or_id, physical_device, third_party, final_delete (set ask_kind)"})
                elif int(r.get("attempts", 0) or 0) < 1 or len(str(r.get("tried", ""))) < 30:
                    work.append({"rule": "R3", "case": cid, "do": "owner block needs attempts>=1 and 'tried': what you did up to the blocking step"})
                elif cid not in asked_cases:
                    work.append({"rule": "R3", "case": cid, "do": "owner item never requested: add it to qa/asks.jsonl and to the ONE batched message"})
                else:
                    owner.append({"case": cid, "reason": reason, "kind": kind, "note": r.get("actual", "")}); n_owner += 1
        elif st == "pass":
            prio_hi = prio[cid] in ("P0", "P1")
            bad = (not has_evidence(qa, r)) or len(str(r.get("actual", ""))) < 40
            if bad:
                (work if prio_hi else weak_pass).append({"rule": "R14", "case": cid, "do": "pass needs evidence: [{\"path\": file inside qa/ (20+ bytes)}] or [{\"text\": 60+ chars}], plus actual of 40+ chars (evidence ok: %s, actual length %d)" % (has_evidence(qa, r), len(str(r.get("actual", ""))))} if prio_hi else cid)
        if prio[cid] == "P0" and not (st in ("pass", "fail") and has_evidence(qa, r)) and st != "blocked":
            work.append({"rule": "R6", "case": cid, "do": "P0 case needs a run result with evidence"})
    if n_other > 5:
        work.append({"rule": "R13", "do": "%d self-reason blocks (limit 5): unblock them" % n_other})
    if cases and n_owner > 0.10 * len(cases):
        work.append({"rule": "R13", "do": "owner-blocked cases are %d of %d (limit 10 percent): split each case, run the part you can" % (n_owner, len(cases))})
    npass = sum(1 for r in results.values() if r.get("status") == "pass")
    for c in weak_pass:
        work.append({"rule": "R14", "case": c, "do": "pass needs real evidence (file inside qa/ of 40+ bytes, or 60+ characters of log) and an actual of 40+ characters"})

    sigc = collections.Counter(x for r in results.values() if r.get("status") == "pass" for x in set(ev_sig(qa, r)))
    for sig, k in sigc.items():
        if k > 8:
            work.append({"rule": "R14", "do": "one evidence item is cited by %d passes: each pass needs its own evidence" % k})
    fcount = collections.Counter(r.get("finding_id") for r in results.values() if r.get("status") == "fail")
    for fid, k in fcount.items():
        if k > 8:
            work.append({"rule": "R2", "finding": fid, "do": "%d failed cases point at one finding: split into separate findings or explain per case" % k})

    if len(cases) >= 30 and not any(v == "P0" for v in prio.values()):
        work.append({"rule": "R6", "do": "no P0 case exists: mark the money, auth, data-safety and main-journey cases P0"})
    envf = sum(1 for r in results.values() if r.get("status") == "fail" and (findings.get(r.get("finding_id")) or {}).get("classification") == "environment_fault")
    if envf > 5:
        work.append({"rule": "R2", "do": "%d failed cases are explained as environment_fault: retry them; more than 5 is not accepted" % envf})

    # R4
    for fid, f in findings.items():
        if f.get("_noid"):
            work.append({"rule": "R4", "finding": fid, "do": "finding has no id: add one (F-<AREA>-<NNN>)"}); continue
        if f.get("status") == "dropped" or f.get("classification") == "environment_fault":
            continue
        rp = f.get("repro") or {}
        weak = f.get("status") == "inferred" or int(rp.get("passes", 0) or 0) < 2
        if weak and int(rp.get("attempts", 0) or 0) < 2:
            why = str(f.get("cannot_reproduce_reason", ""))
            if not (len(why) >= 60 and f.get("owner_ask_id") and any(k.get("id") == f.get("owner_ask_id") for k in asks)):
                work.append({"rule": "R4", "finding": fid, "do": "reproduce a second time in a fresh context (repro.attempts>=2); a cannot_reproduce_reason needs 60+ characters and an owner_ask_id that exists in asks.jsonl"})
        if f.get("status") == "confirmed" and f.get("classification") == "product_defect":
            evs = [e for e in (f.get("evidence") or []) if isinstance(e, dict) and (os.path.exists(os.path.join(qa, e.get("path", "x"))) or len(str(e.get("text", ""))) >= 60)]
            if not evs:
                work.append({"rule": "R4", "finding": fid, "do": "confirmed finding has no evidence file on disk"})

    # R5 retest pass
    for cid, p in prio.items():
        r = results.get(cid)
        if not r:
            continue
        need = False
        if p == "P0":
            need = True
        if r.get("status") == "fail":
            f = findings.get(r.get("finding_id")) or {}
            if f.get("severity") in ("medium", "high", "critical"):
                need = True
        if need:
            h = sorted(collect.hist.get(cid, []), key=lambda x: str(x.get("ts")))
            first = [x for x in h if int(x.get("pass", 1) or 1) == 1]
            later = [x for x in h if int(x.get("pass", 1) or 1) >= 2]
            ok = False
            if first and later:
                t1 = isots(first[0].get("ts")) or 0
                s1 = set(ev_sig(qa, first[0]))
                for x in later:
                    if (isots(x.get("ts")) or 0) >= t1 + 30 and x.get("status") in ("pass", "fail") and ((set(ev_sig(qa, x)) - s1) or len(str(x.get("retest_note", ""))) >= 40):
                        ok = True
            if not ok:
                work.append({"rule": "R5", "case": cid, "do": "pass 2: re-run in a fresh context and write a NEW result with \"pass\": 2, a later ts (30s+) and new evidence (or a retest_note of 40+ characters when the evidence is identical)"})
        fh = [x.get("status") for x in sorted(collect.hist.get(cid, []), key=lambda x: str(x.get("ts")))]
        if "fail" in fh and r.get("status") == "pass":
            f0 = findings.get(next((x.get("finding_id") for x in collect.hist[cid] if x.get("status") == "fail"), None)) or {}
            if f0.get("status") not in ("fixed", "confirmed_fixed", "dropped") and f0.get("lifecycle") not in ("fixed_per_dev", "confirmed_fixed") and f0.get("retest_status") not in ("confirmed_fixed", "fixed_per_dev"):
                work.append({"rule": "R5", "case": cid, "do": "case failed earlier and now passes: the finding must be marked fixed or dropped with the reason, not erased"})

    # R7, R8, R12
    skipplan = mode in ("quick", "quick_p0", "e", "retest", "regression", "b", "c")
    planned = [] if skipplan else plan_checks(qa, cases, results, work, a.catalog)[0]

    # R9-R11
    inv = []
    try:
        inv = list(csv.DictReader(open(os.path.join(qa, "inventory.csv"), newline="", encoding="utf-8")))
    except OSError:
        work.append({"rule": "R9", "do": "build qa/inventory.csv: every route, screen, tab, form, button and state per role (SKILL.md 2b)"})
    if not inv and os.path.exists(os.path.join(qa, "inventory.csv")):
        work.append({"rule": "R9", "do": "inventory.csv has no rows: walk every route, screen, form and button"})
    invids = {r.get("inv_id") for r in inv}
    per = collections.Counter(c.get("inv_ref") for c in cases)
    for c in cases:
        ref = c.get("inv_ref")
        if inv and ref and ref not in invids:
            work.append({"rule": "R9", "case": c["case_id"], "do": "case points at inventory row %s that does not exist" % ref})
        elif inv and not ref:
            work.append({"rule": "R9", "case": c["case_id"], "do": "case has no inv_ref"})
    need_n = {"route": 2, "form": 2, "action": 1, "state": 1, "nav": 1}
    for r in inv:
        k = (r.get("kind") or "").lower()
        if per.get(r.get("inv_id"), 0) < need_n.get(k, 1):
            work.append({"rule": "R9", "case": r.get("inv_id"), "do": "inventory %s row %s %s needs %d cases, has %d" % (k, r.get("inv_id"), r.get("screen", ""), need_n.get(k, 1), per.get(r.get("inv_id"), 0))})
    routes = {}
    for r in inv:
        k = (r.get("kind") or "").lower()
        if k == "route":
            routes.setdefault((r.get("role"), r.get("screen")), "static" if "static" in str(r.get("note", "")).lower() else None)
    elem_screens = {(r.get("role"), r.get("screen")) for r in inv if (r.get("kind") or "").lower() not in ("route", "")}
    for key, st in routes.items():
        if key not in elem_screens and not st:
            work.append({"rule": "R11", "case": key[1], "do": "route %s has no element rows: open it, list its forms, buttons, tabs, states (or mark note static)" % key[1]})
    need = 2 * len(planned) + len(inv)
    if planned and len(cases) < need:
        work.append({"rule": "R10", "do": "%d cases but %d needed (2 per planned type plus 1 per inventory row): write %d more" % (len(cases), need, need - len(cases))})

    # R17: every exit criterion of SKILL.md section 10 and the deliverables of section 8, not only the case minimums
    r17 = []
    reqp = os.path.join(qa, "requirements.csv")
    if not os.path.exists(reqp):
        r17.append({"rule": "R17", "do": "qa/requirements.csv is missing: number every feature (stated, PRD or reconstructed from the live app) R-001... and point each case's req_ref at it"})
    elif len(cases) > 20 and len({c.get("req_ref") for c in cases}) < 2:
        r17.append({"rule": "R17", "do": "all cases point at the same requirement: give each case the requirement it tests (traceability, type 176)"})
    tcount = collections.Counter()
    for c in cases:
        for t in re.split(r"[;,\s|]+", str(c.get("type_no") or "")):
            if t.isdigit():
                tcount[int(t)] += 1
    thin = [n for n in planned if tcount.get(n, 0) < 3]
    if thin:
        r17.append({"rule": "R17", "do": "%d planned types have fewer than 3 cases (depth, third gap-hunting pass: positive, negative, boundary): %s" % (len(thin), sorted(thin)[:25])})
    live = [f for f in findings.values() if f.get("status") == "confirmed"]
    for f in live:
        fid = f.get("id")
        if len(str(f.get("simple_explanation", ""))) < 20:
            r17.append({"rule": "R17", "finding": fid, "do": "finding needs an 'In simple words' note (simple_explanation, 2 to 3 plain sentences)"})
        if not (f.get("fix") and len(str(f.get("fix"))) >= 20):
            r17.append({"rule": "R17", "finding": fid, "do": "finding needs a concrete fix (field 'fix', 20+ characters: file or screen and what to change)"})
        if f.get("severity") in ("critical", "high"):
            kinds = {e.get("kind") for e in (f.get("evidence") or []) if isinstance(e, dict)}
            if not ({"screenshot", "video"} & kinds) and not f.get("no_screenshot_reason"):
                r17.append({"rule": "R17", "finding": fid, "do": "Critical/High finding needs a screenshot and a short recording (evidence kinds screenshot, video), or field no_screenshot_reason (30+ characters) saying why the tool cannot save them"})
    hi = [f for f in live if f.get("severity") in ("critical", "high")]
    lo = [f for f in live if f.get("severity") not in ("critical", "high")]
    def _ver(f):
        v = f.get("verifier")
        return isinstance(v, dict) and v.get("verdict") in ("confirmed", "downgraded", "dropped") and len(str(v.get("agent", ""))) >= 3 and v.get("agent") != f.get("tester")
    for f in hi:
        if not _ver(f):
            r17.append({"rule": "R17", "finding": f.get("id"), "do": "Critical/High finding needs an independent verifier record: field verifier {agent, verdict, ts} written by a different agent after reproducing it in a fresh context (SKILL 7.12)"})
    need_lo = -(-3 * len(lo) // 10)
    have_lo = sum(1 for f in lo if _ver(f))
    if have_lo < need_lo:
        r17.append({"rule": "R17", "do": "verifier sample: %d of %d Medium/Low findings verified, 30 percent (%d) required (SKILL 7.12)" % (have_lo, len(lo), need_lo)})
    dev = glob.glob(os.path.join(os.path.dirname(qa) or ".", "devpack", "*")) + glob.glob(os.path.join(qa, "devpack", "*"))
    if not any("fix" in os.path.basename(d).lower() for d in dev):
        r17.append({"rule": "R17", "do": "developer pack missing: devpack/<Client>_findings_fix_guide.csv (every confirmed finding with file/screen and fix)"})
    if not any("message" in os.path.basename(d).lower() for d in dev):
        r17.append({"rule": "R17", "do": "developer message missing: devpack/<Client>_developer_message.txt, blockers first, in the tone set in project.yaml"})
    if not os.path.exists(os.path.join(qa, "RETRO.md")):
        r17.append({"rule": "R17", "do": "qa/RETRO.md missing: write the run retro (what failed, new bug classes, new fences, cost per case) per SKILL section 12"})
    if not (os.path.exists(os.path.join(qa, "residual.csv")) or os.path.exists(os.path.join(qa, "residual.md"))):
        r17.append({"rule": "R17", "do": "residual state list missing: qa/residual.csv (every record or setting you left on the target, why, who clears it)"})
    reg = os.path.join(qa, "regression"); nr = os.path.join(qa, "regression_not_run.txt")
    if not (os.path.isdir(reg) and os.listdir(reg)) and not (os.path.exists(nr) and len(open(nr, errors="replace").read()) >= 40):
        r17.append({"rule": "R17", "do": "no regression suite: run gen_regression.py (fill the 'regression' block on results) or write qa/regression_not_run.txt (40+ characters: why, e.g. no CI reachability)"})
    if os.path.isdir(os.path.join(qa, ".auth")):
        r17.append({"rule": "R17", "do": "qa/.auth still exists: delete saved sessions at the end (SKILL 10.6)"})
    work.extend(r17)

    if skipplan:
        work = [w for w in work if w["rule"] not in ("R7", "R8", "R9", "R11", "R12", "R17") and not (w["rule"] == "R10" and "scope.txt" not in w["do"])]
    if not work and not a.pre_finish:
        newest = max([os.path.getmtime(p) for p in glob.glob(os.path.join(qa, "packets", "*.json")) + glob.glob(os.path.join(qa, "results", "*.json")) + glob.glob(os.path.join(qa, "findings", "*.json")) + [os.path.join(qa, "cases.csv")] if os.path.exists(p)] or [0])
        fin = os.path.join(qa, ".finished")
        if not (os.path.exists(fin) and os.path.getmtime(fin) >= newest and os.path.exists(os.path.join(qa, "report_data.json"))):
            work.append({"rule": "R15", "do": "testing is complete but the report is not built since the last result: run qa_runner.py finish -- --client NAME --product NAME --xlsx ... now"})
    if a.flow_gate:
        flow_gate_checks(qa, cases, results, work)
    facts = None
    # R18: two-question stop check. Before the gate may say DONE or OWNER_ONLY the agent answers two questions in qa/stopcheck.json
    if not work and not skipplan:
        cnt = collections.Counter((results.get(c) or {}).get("status") for c in prio)
        facts = {"cases": len(prio), "pass": cnt.get("pass", 0), "fail": cnt.get("fail", 0), "blocked": cnt.get("blocked", 0), "owner_blocked": len(owner)}
        sc = jload(os.path.join(qa, "stopcheck.json")) if os.path.exists(os.path.join(qa, "stopcheck.json")) else None
        newest2 = max([os.path.getmtime(p) for p in glob.glob(os.path.join(qa, "packets", "*.json")) + glob.glob(os.path.join(qa, "results", "*.json")) + glob.glob(os.path.join(qa, "findings", "*.json")) + [os.path.join(qa, "cases.csv")] if os.path.exists(p)] or [0])
        Q1 = "Q1: Is every test case that needs NO owner input finished (run, evidenced, second pass where required)? What is left that I can do myself?"
        Q2 = "Q2: Is every item the SKILL names (sections 0 to 12, every testing type, every deliverable and exit criterion) done, or recorded as an owner-only item? What is left that I can do myself?"
        SECS = ["safety", "intake", "recon", "execution", "types", "verify", "report", "regression", "exit", "limits", "retro"]
        def bad(msg):
            work.append({"rule": "R18", "do": msg + " | " + Q1 + " | " + Q2 + " | Write qa/stopcheck.json: {\"ts\": ISO time, \"facts\": {\"cases\": N, \"pass\": N, \"fail\": N, \"blocked\": N, \"owner_blocked\": N}, \"q1\": {\"answer\": \"done\" or \"items\", \"remaining\": [], \"checked\": \"how you checked, 40+ chars\"}, \"q2\": {\"answer\": ..., \"remaining\": [], \"sections\": {" + ", ".join('\"%s\": \"evidence 20+ chars\"' % k for k in SECS) + "}}}. If either answer is items, do those items first. The gate recomputes facts and rejects a mismatch."})
        if not isinstance(sc, dict):
            bad("R18 two-question stop check missing")
        else:
            q1 = sc.get("q1") or {}; q2 = sc.get("q2") or {}
            if (sc.get("facts") or {}) != facts:
                bad("stopcheck facts do not match the gate's own counts %s" % json.dumps(facts))
            elif os.path.getmtime(os.path.join(qa, "stopcheck.json")) < newest2:
                bad("stopcheck is older than the latest result: ask the two questions again")
            elif q1.get("answer") != "done" or q2.get("answer") != "done":
                rem = list(q1.get("remaining") or []) + list(q2.get("remaining") or [])
                bad("stopcheck lists work still to do (%s): do it, then answer again" % "; ".join(map(str, rem))[:300])
            elif len(str(q1.get("checked", ""))) < 40 or not all(len(str((q2.get("sections") or {}).get(k, ""))) >= 20 for k in SECS):
                bad("stopcheck answers are too thin: q1.checked needs 40+ characters and every q2 section needs 20+ characters of evidence")
    if not work and not owner and partial:
        print("PARTIAL: session budget reached. The final message must say the run is NOT finished and how to resume (qa_runner.py next).")
    state, code = ("KEEP_WORKING", 1) if work else (("OWNER_ONLY", 10) if owner else ("DONE", 0))
    lint = []
    if a.message:
        try:
            with open(a.message, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            print("cannot read %s" % a.message, file=sys.stderr); return 2
        low = text.lower()
        lint = [p for p in HANDBACK if re.search(p, low)]
        if "?" in re.sub(r"https?://\S+", "", text):
            lint.append("contains a question mark")
        if lint and state != "OWNER_ONLY":
            code = 1; state = "KEEP_WORKING" if work else "REWRITE_MESSAGE"
    out = {"state": state, "work": work, "owner_asks": owner, "handback_phrases": lint, "facts": facts}
    if a.json:
        print(json.dumps(out, indent=1))
    else:
        print(state)
        by = collections.Counter(w["rule"] for w in work)
        if by:
            print("  counts: " + ", ".join("%s %d" % kv for kv in sorted(by.items())))
        shown = collections.Counter()
        for w in work:
            if shown[w["rule"]] < 8:
                shown[w["rule"]] += 1
                print("  - [%s] %s %s" % (w["rule"], w.get("case") or w.get("finding") or "", w["do"]))
        for o in owner:
            print("  * owner(%s): %s (%s)" % (o["kind"], o["case"], o["reason"]))
        for p in lint:
            print("  ! hand-back phrase in message: %s" % p)
        if state == "KEEP_WORKING":
            print("Do not write a final message. Do the work above now, then run this gate again.")
            try:
                import subprocess
                if subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "install_stop_hook.py"), "--check"], capture_output=True).returncode != 0:
                    print("STOP HOOK NOT INSTALLED: nothing forces you to continue. Run: python3 -I %s --user   (then keep working)" % os.path.join(os.path.dirname(os.path.abspath(__file__)), "install_stop_hook.py"))
            except Exception:
                pass
        elif state == "OWNER_ONLY":
            print("Send ONE message with every owner item above, then end the turn.")
        elif state == "REWRITE_MESSAGE":
            print("Rewrite the message without questions or offers: state results and what was done.")
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:  # a crash is never "done"
        sys.stderr.write("stop gate crashed: %r\n" % (e,))
        sys.exit(3)
