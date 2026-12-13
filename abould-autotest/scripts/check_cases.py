#!/usr/bin/env python3
"""check_cases.py - completeness gate and case lint for qa/cases.csv (references/09-templates.md T8). Standard library only.

Usage:
  check_cases.py --cases qa/cases.csv [--inventory qa/inventory.csv] [--requirements qa/requirements.csv]
                 [--max-blocked-share 0.25] [--json]

Gate (errors, exit 1):
  * every inv_id in inventory.csv has >= 1 case (case.inv_ref)
  * every req_id in requirements.csv has >= 1 case (case.req_ref)
  * every case has inv_ref or req_ref, and every ref points to an existing row
  * case_id format <MODULE>-<ROLE>-<NNN>, unique
Lint (errors for duplicates and missing expected, warnings for the rest):
  * duplicate hash of module+role+title+steps (counted once as effective, rest are duplicates)
  * missing expected, or an expected that is only a vague word (works, ok, correct, as expected...)
  * P0 case that has no negative sibling (same req_ref with 'negative'/'invalid'/'denied'/'without' in title)
  * blocked share above the cap (needs a status column)
Prints raw cases vs effective cases. Exit 0 = clean, 1 = errors.
"""
import argparse, csv, hashlib, json, re, sys, collections

VAGUE = re.compile(r"^\s*(it\s+)?(works?|ok|okay|fine|correct(ly)?|as expected|success(ful)?|good|no error)\.?\s*$", re.I)
NEG = re.compile(r"(?i)negative|invalid|denied|without|unauthori[sz]ed|forbidden|wrong|empty|missing|reject|cannot|expired")
ID_RX = re.compile(r"^[A-Z0-9]{2,8}-[A-Z0-9]{2,8}-[0-9]{3,4}$")


def rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", required=True); ap.add_argument("--inventory"); ap.add_argument("--requirements")
    ap.add_argument("--max-blocked-share", type=float, default=0.25); ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        cases = rows(a.cases)
        inv = rows(a.inventory) if a.inventory else None
        req = rows(a.requirements) if a.requirements else None
    except OSError as e:
        print("cannot read input: %s" % e, file=sys.stderr); return 2
    errors, warns = [], []
    ids = collections.Counter(c.get("case_id", "") for c in cases)
    for cid, n in ids.items():
        if not ID_RX.match(cid): errors.append("%s: case_id does not match <MODULE>-<ROLE>-<NNN>" % (cid or "(empty)"))
        if n > 1: errors.append("%s: duplicate case_id (%d rows)" % (cid, n))
    inv_ids = {r["inv_id"] for r in inv} if inv else None
    req_ids = {r["req_id"] for r in req} if req else None
    covered_inv, covered_req = set(), set()
    seen, dups, effective = {}, [], 0
    by_req = collections.defaultdict(list)
    for c in cases:
        cid = c.get("case_id", "?")
        ir, rr = (c.get("inv_ref") or "").strip(), (c.get("req_ref") or "").strip()
        refs_i = [x.strip() for x in re.split(r"[;,|]", ir) if x.strip()]
        refs_r = [x.strip() for x in re.split(r"[;,|]", rr) if x.strip()]
        if not refs_i and not refs_r:
            errors.append("%s: orphan case (no inv_ref and no req_ref)" % cid)
        for x in refs_i:
            covered_inv.add(x)
            if inv_ids is not None and x not in inv_ids: errors.append("%s: inv_ref %s not in inventory" % (cid, x))
        for x in refs_r:
            covered_req.add(x); by_req[x].append(c)
            if req_ids is not None and x not in req_ids: errors.append("%s: req_ref %s not in requirements" % (cid, x))
        exp = (c.get("expected") or "").strip()
        if not exp: errors.append("%s: missing expected result" % cid)
        elif VAGUE.match(exp): warns.append("%s: vague oracle %r" % (cid, exp))
        h = hashlib.sha1("|".join((c.get(k) or "").strip().lower() for k in ("module", "role", "title", "steps")).encode()).hexdigest()
        if h in seen:
            dups.append(cid); errors.append("%s: duplicate of %s (same module, role, title, steps)" % (cid, seen[h]))
        else:
            seen[h] = cid
            if exp and not VAGUE.match(exp): effective += 1
    if inv_ids is not None:
        for i in sorted(inv_ids - covered_inv): errors.append("coverage gap: inventory %s has no case" % i)
    if req_ids is not None:
        for r in sorted(req_ids - covered_req): errors.append("coverage gap: requirement %s has no case" % r)
    for r, cs in by_req.items():
        p0 = [c for c in cs if (c.get("priority") or "").strip() == "P0"]
        if p0 and not any(NEG.search(c.get("title") or "") for c in cs):
            warns.append("%s: P0 requirement has no negative case (title with negative/invalid/denied/without...)" % r)
    if cases and "status" in cases[0]:
        bl = sum(1 for c in cases if (c.get("status") or "").strip().lower() == "blocked")
        if bl / len(cases) > a.max_blocked_share:
            warns.append("blocked share %.0f%% above cap %.0f%%" % (100.0 * bl / len(cases), 100 * a.max_blocked_share))
    summary = {"raw_cases": len(cases), "effective_cases": effective, "duplicates": len(dups), "errors": len(errors), "warnings": len(warns),
               "inventory_covered": "%d/%d" % (len(covered_inv & inv_ids), len(inv_ids)) if inv_ids is not None else None,
               "requirements_covered": "%d/%d" % (len(covered_req & req_ids), len(req_ids)) if req_ids is not None else None}
    if a.json:
        print(json.dumps({"summary": summary, "errors": errors, "warnings": warns}, indent=2))
    else:
        for e in errors: print("ERROR " + e)
        for w in warns: print("WARN  " + w)
        print("%s: %s" % ("FAIL" if errors else "OK", json.dumps(summary)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
