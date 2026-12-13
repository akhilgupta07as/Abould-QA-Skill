#!/usr/bin/env python3
"""merge_findings.py - merge per-packet qa/findings/*.json (and qa/results/*.json) into one file.

Standard library only. No network.

Usage:
  merge_findings.py --in qa/findings [--in qa/results] --out qa/merged.json [--summary] [--strict]

Rules (same as references/09-templates.md, T2):
  * Finding key = "id". Result key = "case_id" (records with case_id and no id are case results).
  * Winner: a record with verified_by beats one without; then newest ts; then later file name.
  * A record from a different build is never discarded: it goes to status_history of the winner.
  * Result fail -> pass on the same build without evidence is refused (the fail is kept) and reported.
  * Every disagreement on severity/status/title/classification/retest_status is written to "conflicts".
  * Counts come only from the merged file. --summary prints counts, never rows.
"""
import argparse, json, os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _compat import normalize  # noqa: E402

KEY_FIELDS = ("severity", "status", "title", "classification", "retest_status")
SEV = ("critical", "high", "medium", "low")


def load_records(paths):
    recs, errors = [], []
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, _d, names in os.walk(p):
                for n in sorted(names):
                    if n.endswith(".json"):
                        files.append(os.path.join(root, n))
        elif os.path.isfile(p):
            files.append(p)
        else:
            errors.append("input not found: %s" % p)
    for f in sorted(files):
        try:
            with open(f, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as e:  # noqa
            errors.append("%s: cannot parse (%s)" % (f, e))
            continue
        if isinstance(data, dict):
            if data.get("merged_by") == "merge_findings.py":
                continue  # never re-ingest our own output
            lst = data.get("findings", []) + data.get("results", []) if ("findings" in data or "results" in data) else [data]
        else:
            lst = data
        if not isinstance(lst, list):
            errors.append("%s: expected a list of objects" % f)
            continue
        for i, r in enumerate(lst):
            if not isinstance(r, dict):
                errors.append("%s[%d]: not an object" % (f, i))
                continue
            r = normalize(r)
            r.pop("_static", None)
            r = dict(r)
            r["_source"] = os.path.basename(f)
            recs.append(r)
    return recs, errors


def rank(r):
    return (1 if r.get("verified_by") else 0, str(r.get("ts", "")), r.get("_source", ""))


def build_of(r):
    b = r.get("build")
    if isinstance(b, dict):
        return b.get("commit") or b.get("version") or ""
    return b or ""


def merge_group(key_name, key, group, conflicts):
    group = sorted(group, key=rank)
    win_rec = group[-1]
    if key_name == "case_id":
        wb = build_of(win_rec)
        prior_fail = [o for o in group[:-1] if build_of(o) == wb and o.get("status") == "fail"]
        if win_rec.get("status") == "pass" and prior_fail and not win_rec.get("evidence") and not win_rec.get("verified_by"):
            conflicts.append({"key": key, "kind": "fail_to_pass_without_evidence",
                              "sources": [o["_source"] for o in group], "kept": "fail"})
            win_rec = prior_fail[-1]
    winner = dict(win_rec)
    others = [o for o in group if o is not win_rec]
    if others:
        for f in KEY_FIELDS:
            vals = {}
            for r in group:
                if f in r:
                    vals.setdefault(json.dumps(r[f], sort_keys=True), []).append(r["_source"])
            if len(vals) > 1:
                conflicts.append({"key": key, "kind": "field_conflict", "field": f,
                                  "values": {k: v for k, v in vals.items()},
                                  "winner_value": winner.get(f), "winner_source": winner["_source"]})
        hist = list(winner.get("status_history", []))
        for o in others:
            hist.append({"source": o["_source"], "ts": o.get("ts"), "build": build_of(o),
                         "status": o.get("status"), "severity": o.get("severity"),
                         "lifecycle": o.get("retest_status")})
        winner["status_history"] = hist
    winner["_merged_from"] = len(group)
    return winner


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="inputs", action="append", required=True, help="dir or file; repeatable")
    ap.add_argument("--out", help="merged json output path")
    ap.add_argument("--summary", action="store_true", help="print counts only")
    ap.add_argument("--strict", action="store_true", help="exit 2 if there are conflicts or input errors")
    a = ap.parse_args(argv)

    recs, errors = load_records(a.inputs)
    fgroups, rgroups, bad = collections.OrderedDict(), collections.OrderedDict(), 0
    for r in recs:
        if "id" in r:
            fgroups.setdefault(r["id"], []).append(r)
        elif "case_id" in r:
            rgroups.setdefault(r["case_id"], []).append(r)
        else:
            bad += 1
            errors.append("%s: record has neither id nor case_id" % r.get("_source"))
    conflicts = []
    findings = [merge_group("id", k, g, conflicts) for k, g in fgroups.items()]
    results = [merge_group("case_id", k, g, conflicts) for k, g in rgroups.items()]

    # duplicate dedupe_key across different ids -> warning
    by_dk = collections.defaultdict(list)
    for f in findings:
        if f.get("dedupe_key"):
            by_dk[f["dedupe_key"]].append(f["id"])
    for dk, ids in by_dk.items():
        if len(ids) > 1:
            conflicts.append({"key": dk, "kind": "duplicate_dedupe_key", "ids": ids})

    live = [f for f in findings if f.get("status") != "dropped"]
    conf = [f for f in live if f.get("status") == "confirmed" and f.get("classification", "product_defect") == "product_defect"]
    totals = {
        "records_in": len(recs),
        "findings": len(findings),
        "results": len(results),
        "duplicates_merged": len(recs) - bad - len(findings) - len(results),
        "conflicts": len(conflicts),
        "input_errors": len(errors),
        "findings_by_status": dict(collections.Counter(f.get("status", "?") for f in findings)),
        "confirmed_by_severity": {s: sum(1 for f in conf if f.get("severity") == s) for s in SEV},
        "findings_by_classification": dict(collections.Counter(f.get("classification", "product_defect") for f in findings)),
        "findings_by_retest_status": dict(collections.Counter(f.get("retest_status", "?") for f in findings)),
        "confirmed_by_area": dict(collections.Counter(f.get("area", "?") for f in conf)),
        "results_by_status": dict(collections.Counter(r.get("status", "?") for r in results)),
    }
    merged = {"merged_by": "merge_findings.py", "totals": totals, "findings": findings,
              "results": results, "conflicts": conflicts, "input_errors": errors}
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(merged, fh, indent=2, sort_keys=False)
    if a.summary or not a.out:
        print(json.dumps(totals, indent=2))
    else:
        print("merged %d records -> %d findings, %d results, %d conflicts, %d input errors -> %s" % (
            len(recs), len(findings), len(results), len(conflicts), len(errors), a.out))
    if a.strict and (conflicts or errors):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
