#!/usr/bin/env python3
"""build_report_skeleton.py - turn merged findings into the numbers the PDF builder needs. Standard library only.

Usage:
  build_report_skeleton.py --merged qa/merged.json [--coverage qa/coverage.json] [--ledger qa/ledger.jsonl]
                           [--flows qa/flows.csv --cases qa/cases.csv] [--area-cap 40] [--out qa/report_data.json]

Reads merge_findings.py output. Writes JSON with: tiles, totals, per-area and per-type scorecards, score and grade,
verdict with the rule that produced it, owner-sheet numbers, residual state and production-contacted count.
Nothing is typed by hand: every number in the PDF comes from this file.

Counting rules (SKILL.md section 7 and 8):
  * Only status "confirmed" and classification "product_defect" count in tiles, score and verdict.
  * inferred -> appendix list only. intermittent -> separate count and listed under verdict "needs decision".
    dropped -> ignored. environment_fault and product_question -> separate counts, never in the score.
  * Open = retest_status not in (confirmed_fixed, wontfix).
Score: start 100, subtract 20/8/3/1 per open Critical/High/Medium/Low, deduction per area capped at --area-cap
(default 40). Any open Critical caps the grade at D. Grade: A>=90, B>=80, C>=70, D>=60, else F.
Verdict (G09, applied mechanically, needs coverage.json):
  NOT READY: open Critical; or open High in auth/authorization/tenant/money/payment/data areas; or P0 failed>0;
             or P0 tested < P0 total.
  READY WITH CONDITIONS: no Critical, P0 100% tested, P1 >= 90% tested, open High allowed (each needs owner and date).
  READY: none of the above and no open High.
  NOT ASSESSABLE: coverage.json missing (the findings-only verdict is still printed as verdict_findings_only).
coverage.json: {"p0":{"total":12,"tested":12,"failed":1},"p1":{"total":40,"tested":38},
                "types_run":["security","functional"],"not_tested":["..."],"skipped":[{"type":"code quality","reason":"needs_code","unlocks":"repo access","who":"developers"}],"cases":{"total":120,"pass":90,...}}
"""
import argparse, collections, csv, json, random, re, sys

W = {"critical": 20, "high": 8, "medium": 3, "low": 1}
SEV = ("critical", "high", "medium", "low")
CRIT_AREAS = ("auth", "authoriz", "tenant", "money", "payment", "billing", "data safety", "data loss", "privacy", "idor", "access control")
CLOSED = ("confirmed_fixed", "wontfix")


def grade(score, has_critical):
    g = "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 70 else "D" if score >= 60 else "F"
    if has_critical and g in ("A", "B", "C"):
        g = "D"
    return g


def pct(a, b):
    return 100.0 if not b else round(100.0 * a / b, 1)


def compute_flow_coverage(flows_path, case_paths, results):
    """Compute Major Flow Coverage table and not-assessed flows from flows.csv, cases.csv and results."""
    with open(flows_path, newline="", encoding="utf-8") as fh:
        flows = list(csv.DictReader(fh))
    cases = []
    for p in case_paths:
        with open(p, newline="", encoding="utf-8") as fh:
            cases.extend(csv.DictReader(fh))
    res_by_id = {r.get("case_id"): r for r in results if r.get("case_id")}
    by_flow = collections.defaultdict(list)
    for c in cases:
        for fr in [x.strip() for x in re.split(r"[;,|]", c.get("flow_ref") or "") if x.strip()]:
            by_flow[fr].append(c)
    table = []
    for f in flows:
        fid = (f.get("flow_id") or "").strip()
        cs = by_flow.get(fid, [])
        e2e = sum(1 for c in cs if (c.get("case_kind") or "").strip() == "e2e")
        toks = [t.strip() for t in (f.get("transitions") or "").split(";") if t.strip()]
        done = sum(
            1 for t in toks
            if any((c.get("transition") or "").strip() == t.lstrip("!").strip()
                   and (not t.startswith("!") or (c.get("case_kind") or "").strip() == "negative")
                   for c in cs)
        )
        passed = failed = blocked = 0
        asks = []
        for c in cs:
            cid = c.get("case_id")
            st = ((res_by_id.get(cid) or {}).get("status") or c.get("status") or "not_run").strip().lower()
            if st == "pass":
                passed += 1
            elif st == "fail":
                failed += 1
            elif st == "blocked":
                blocked += 1
                ask = (c.get("unblock_ask") or "").strip()
                if ask and ask not in asks:
                    asks.append(ask)
        run = passed + failed
        table.append({
            "flow_id": fid, "name": (f.get("name") or "").strip(), "priority": (f.get("priority") or "").strip(),
            "cases": len(cs), "e2e": e2e, "transitions_covered": done, "transitions_total": len(toks),
            "run": run, "passed": passed, "failed": failed, "planned_blocked": blocked,
            "not_assessed": len(cs) > 0 and run == 0, "unblock_ask": asks[0] if asks else "",
        })
    return table


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--merged", required=True); ap.add_argument("--coverage"); ap.add_argument("--ledger")
    ap.add_argument("--flows"); ap.add_argument("--cases", action="append", default=[])
    ap.add_argument("--area-cap", type=int, default=40); ap.add_argument("--out")
    a = ap.parse_args(argv)
    with open(a.merged, encoding="utf-8") as fh:
        m = json.load(fh)
    F = m.get("findings", [])
    live = [f for f in F if f.get("status") != "dropped"]
    pd = [f for f in live if f.get("classification", "product_defect") == "product_defect"]
    confirmed = [f for f in pd if f.get("status") == "confirmed"]
    is_open = lambda f: f.get("retest_status", "not_retested") not in CLOSED
    open_conf = [f for f in confirmed if is_open(f)]

    tiles = {s: sum(1 for f in open_conf if f.get("severity") == s) for s in SEV}
    tiles_all = {s: sum(1 for f in confirmed if f.get("severity") == s) for s in SEV}
    # per-area deduction with cap
    area_ded = collections.Counter()
    for f in open_conf:
        area_ded[f.get("area", "unknown")] += W.get(f.get("severity"), 0)
    capped = {k: min(v, a.area_cap) for k, v in area_ded.items()}
    score = max(0, 100 - sum(capped.values()))
    has_crit = tiles["critical"] > 0
    g = grade(score, has_crit)

    # scorecard by type
    cov = None
    if a.coverage:
        with open(a.coverage, encoding="utf-8") as fh:
            cov = json.load(fh)
    types_run = set((cov or {}).get("types_run", []))
    by_type = collections.defaultdict(list)
    for f in open_conf:
        by_type[f.get("type", "unknown")].append(f)
    scorecard = []
    for t in sorted(set(by_type) | types_run):
        fs = by_type.get(t, [])
        c = {s: sum(1 for f in fs if f.get("severity") == s) for s in SEV}
        if t not in types_run and not fs: st = "Not tested"
        elif c["critical"] or c["high"]: st = "Fail"
        elif c["medium"] or c["low"]: st = "Warn"
        else: st = "Pass"
        scorecard.append({"type": t, "status": st, "confirmed_open": c})

    reasons = []
    crit_high = [f for f in open_conf if f.get("severity") == "high" and any(k in (f.get("area", "") + " " + f.get("type", "")).lower() for k in CRIT_AREAS)]
    if tiles["critical"]: reasons.append("%d open confirmed Critical" % tiles["critical"])
    if crit_high: reasons.append("%d open confirmed High in a mandatory area: %s" % (len(crit_high), ", ".join(f["id"] for f in crit_high)))
    inter_hi = [f["id"] for f in pd if f.get("status") == "intermittent" and f.get("severity") in ("critical", "high") and is_open(f)]
    if inter_hi: reasons.append("intermittent High/Critical needs a decision: " + ", ".join(inter_hi))
    verdict_f = "NOT READY" if (tiles["critical"] or crit_high) else ("READY WITH CONDITIONS" if tiles["high"] else "READY")
    verdict, why = verdict_f, list(reasons)
    p0 = (cov or {}).get("p0"); p1 = (cov or {}).get("p1")
    if cov is None or p0 is None:
        verdict = "NOT ASSESSABLE"; why.append("no coverage.json with P0 numbers; coverage unknown")
    else:
        p0_pct = pct(p0.get("tested", 0), p0.get("total", 0))
        if p0.get("failed", 0):
            verdict = "NOT READY"; why.append("%d P0 flow(s) failing" % p0["failed"])
        if p0_pct < 100:
            verdict = "NOT READY"; why.append("P0 coverage %.1f%% (< 100%%)" % p0_pct)
        if verdict != "NOT READY" and p1:
            p1_pct = pct(p1.get("tested", 0), p1.get("total", 0))
            if p1_pct < 90:
                verdict = "READY WITH CONDITIONS"; why.append("P1 coverage %.1f%% (< 90%%)" % p1_pct)
    if verdict == "READY WITH CONDITIONS" and tiles["high"]: why.append("%d open High need an owner and date" % tiles["high"])

    # ledger
    prod_rows, residual = [], []
    if a.ledger:
        try:
            with open(a.ledger, encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip(): continue
                    r = json.loads(line)
                    if r.get("host_class") == "E3" and r.get("decision") in ("allowed", None) and r.get("status") is not None:
                        prod_rows.append(r)
                    if r.get("state_changing") and r.get("decision") == "allowed" and r.get("status") and r["status"] < 400 and not r.get("undone"):
                        residual.append({"request_id": r.get("request_id"), "method": r.get("method"), "url": r.get("url"),
                                         "created_id": r.get("created_id"), "undo": r.get("undo")})
        except OSError as e:
            print("cannot read ledger: %s" % e, file=sys.stderr)
    prod_state_changing = [r for r in prod_rows if r.get("state_changing")]

    res = m.get("results", [])
    flow_cov = compute_flow_coverage(a.flows, a.cases, res) if (a.flows and a.cases) else []
    not_assessed_flows = ["%s %s" % (x["flow_id"], x["name"]) for x in flow_cov if x["not_assessed"]]
    na_parts = ["%s (%s)" % (x.get("type", "?"), x.get("reason", "?")) for x in (cov or {}).get("skipped", [])]
    na_parts += ["%s (0 run cases)" % x for x in not_assessed_flows]
    rng = random.Random(",".join(sorted({f.get("run_id", "") for f in F if f.get("run_id")})) or "seed")
    conf_ids = sorted(f["id"] for f in confirmed)
    pass_ids = sorted(r["case_id"] for r in res if r.get("status") == "pass")
    spot = {"seed": "run id", "findings": rng.sample(conf_ids, min(5, len(conf_ids))), "passes": rng.sample(pass_ids, min(3, len(pass_ids)))}
    rc = collections.Counter(r.get("status") for r in res)
    top = sorted(open_conf, key=lambda f: (SEV.index(f.get("severity", "low")), f.get("id")))[:5]
    out = {
        "run_ids": sorted({f.get("run_id") for f in F if f.get("run_id")}),
        "tiles_open_confirmed": tiles, "tiles_all_confirmed": tiles_all,
        "counts": {"confirmed": len(confirmed), "confirmed_open": len(open_conf),
                   "inferred": sum(1 for f in pd if f.get("status") == "inferred"),
                   "intermittent": sum(1 for f in pd if f.get("status") == "intermittent"),
                   "dropped": sum(1 for f in F if f.get("status") == "dropped"),
                   "environment_fault": sum(1 for f in live if f.get("classification") == "environment_fault"),
                   "product_question": sum(1 for f in live if f.get("classification") == "product_question"),
                   "fixed_per_dev": sum(1 for f in confirmed if f.get("retest_status") == "fixed_per_dev"),
                   "confirmed_fixed": sum(1 for f in confirmed if f.get("retest_status") == "confirmed_fixed"),
                   "reopened": sum(1 for f in confirmed if f.get("retest_status") == "reopened")},
        "score": {"value": score, "grade": g, "formula": "start 100; minus 20/8/3/1 per open confirmed Critical/High/Medium/Low; per-area cap %d; any Critical caps grade at D" % a.area_cap,
                  "deduction_by_area_raw": dict(area_ded), "deduction_by_area_capped": capped, "critical_cap_applied": has_crit and grade(score, False) != g},
        "scorecard_by_type": scorecard,
        "open_confirmed_by_area": dict(collections.Counter(f.get("area", "unknown") for f in open_conf)),
        "verdict": verdict, "verdict_reasons": why, "verdict_findings_only": verdict_f,
        "coverage": cov,
        "case_results": dict(rc),
        "top_risks": [{"id": f["id"], "severity": f.get("severity"), "title": f.get("title"), "fix": f.get("fix")} for f in top],
        "owner_sheet_numbers": {
            "p0_tested_of_total": "%s of %s" % ((p0 or {}).get("tested", "?"), (p0 or {}).get("total", "?")),
            "confirmed_by_severity_open": tiles,
            "not_tested_p0": (p0 or {}).get("total", 0) - (p0 or {}).get("tested", 0) if p0 else None,
            "residual_test_data_rows": len(residual),
            "production_contacted": len(prod_rows),
            "production_state_changing": len(prod_state_changing)},
        "residual_state": residual,
        "production_contacted_rows": [{"request_id": r.get("request_id"), "method": r.get("method"), "url": r.get("url"), "status": r.get("status")} for r in prod_rows],
        "merge_conflicts": len(m.get("conflicts", [])),
        "spot_check": spot,
        "skipped_inputs": (cov or {}).get("skipped", []),
        "flow_coverage": flow_cov,
        "not_assessed_flows": not_assessed_flows,
        "not_assessed_line": ("Not assessed: " + "; ".join(na_parts)) if na_parts else "",
    }
    s = json.dumps(out, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(s + "\n")
        print("wrote %s (verdict %s, score %d %s)" % (a.out, verdict, score, g))
    else:
        print(s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
