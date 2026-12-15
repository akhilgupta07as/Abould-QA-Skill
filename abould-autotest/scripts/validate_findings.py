#!/usr/bin/env python3
"""validate_findings.py - validate finding and case-result JSON against the T1/T2 schemas. Standard library only.

Usage:
  validate_findings.py PATH [PATH...] [--schema findings.schema.json] [--results-schema results.schema.json]
                       [--cases qa/cases.csv] [--max-blocked-share 0.25] [--json]

PATH is a json file or a directory (searched recursively for *.json). A record with "id" is a finding,
a record with "case_id" and no "id" is a case result. A merged file (merge_findings.py output) is accepted.

Checks beyond the schema:
  * duplicate finding ids, duplicate dedupe_key under different ids, duplicate (case_id, build) results
  * confirmed requires repro.passes >= 2 and at least one evidence item
  * intermittent requires repro.intermittent true and attempts > passes >= 1
  * where must name at least one of url/screen/endpoint/file
  * blocked result requires blocked_reason; deferred requires retry_after; waived requires waiver_quote
  * fail result should name finding_id (warning)
  * --cases: result or finding case_ids must exist in cases.csv (orphans), blocked share cap
Exit code 0 = no errors (warnings allowed), 1 = errors, 2 = usage / unreadable input.
"""
import argparse, csv, json, os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _compat import normalize  # noqa: E402


# ---------- minimal JSON Schema (draft-07 subset) ----------
def _type_ok(v, t):
    if t == "string": return isinstance(v, str)
    if t == "integer": return isinstance(v, int) and not isinstance(v, bool)
    if t == "number": return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "boolean": return isinstance(v, bool)
    if t == "array": return isinstance(v, list)
    if t == "object": return isinstance(v, dict)
    if t == "null": return v is None
    return True


def check(v, s, path, errs):
    t = s.get("type")
    if t is not None:
        ts = t if isinstance(t, list) else [t]
        if not any(_type_ok(v, x) for x in ts):
            errs.append("%s: expected %s, got %s" % (path, "/".join(ts), type(v).__name__))
            return
    if "enum" in s and v not in s["enum"]:
        errs.append("%s: %r not in %s" % (path, v, s["enum"]))
    if isinstance(v, str):
        if "minLength" in s and len(v) < s["minLength"]:
            errs.append("%s: shorter than %d chars" % (path, s["minLength"]))
        if "pattern" in s and not re.search(s["pattern"], v):
            errs.append("%s: %r does not match %s" % (path, v, s["pattern"]))
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if "minimum" in s and v < s["minimum"]:
            errs.append("%s: %s < minimum %s" % (path, v, s["minimum"]))
        if "maximum" in s and v > s["maximum"]:
            errs.append("%s: %s > maximum %s" % (path, v, s["maximum"]))
    if isinstance(v, list):
        if "minItems" in s and len(v) < s["minItems"]:
            errs.append("%s: needs at least %d item(s)" % (path, s["minItems"]))
        if "items" in s:
            for i, x in enumerate(v):
                check(x, s["items"], "%s[%d]" % (path, i), errs)
    if isinstance(v, dict):
        for r in s.get("required", []):
            if r not in v:
                errs.append("%s: missing required field %r" % (path, r))
        props = s.get("properties", {})
        for k, sub in props.items():
            if k in v:
                check(v[k], sub, "%s.%s" % (path, k), errs)
        if s.get("additionalProperties") is False:
            for k in v:
                if k not in props:
                    errs.append("%s: unexpected field %r" % (path, k))


# ---------- loading ----------
def load(paths):
    recs, errs = [], []
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, _d, names in os.walk(p):
                files += [os.path.join(root, n) for n in sorted(names) if n.endswith(".json")]
        else:
            files.append(p)
    for f in files:
        try:
            data = json.load(open(f, encoding="utf-8"))
        except Exception as e:  # noqa
            errs.append("%s: unreadable (%s)" % (f, e))
            continue
        if isinstance(data, dict):
            if "findings" in data or "results" in data:
                data = list(data.get("findings", [])) + list(data.get("results", []))
            else:
                data = [data]
        if not isinstance(data, list):
            errs.append("%s: top level must be a list" % f)
            continue
        for i, r in enumerate(data):
            recs.append((os.path.basename(f), i, r))
    return recs, errs, files


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--schema", default=os.path.join(HERE, "findings.schema.json"))
    ap.add_argument("--results-schema", default=os.path.join(HERE, "results.schema.json"))
    ap.add_argument("--cases", help="qa/cases.csv for orphan checks")
    ap.add_argument("--max-blocked-share", type=float, default=0.25)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        with open(a.schema, encoding="utf-8") as fh:
            fs = json.load(fh)
        with open(a.results_schema, encoding="utf-8") as fh:
            rs = json.load(fh)
    except Exception as e:  # noqa
        print("cannot read schema: %s" % e, file=sys.stderr); return 2
    for p_ in a.paths:
        if not os.path.exists(p_):
            print("path not found: %s" % p_, file=sys.stderr); return 2
    recs, errors, files = load(a.paths)
    if not files:
        print("no json files found", file=sys.stderr); return 2
    warnings = []
    ids = {}; dks = collections.defaultdict(set); rkeys = {}
    nres = nblocked = 0
    case_ids = None
    if a.cases:
        try:
            with open(a.cases, newline="", encoding="utf-8") as fh:
                case_ids = {row["case_id"] for row in csv.DictReader(fh)}
        except Exception as e:  # noqa
            print("cannot read cases csv: %s" % e, file=sys.stderr); return 2
    for src, i, r in recs:
        loc = "%s[%d]" % (src, i)
        if not isinstance(r, dict):
            errors.append("%s: not an object" % loc); continue
        if "id" in r:
            r = normalize(r)
            static = r.pop("_static", False)
            check(r, fs, loc, errors)
            fid = r["id"]; loc = "%s(%s)" % (loc, fid)
            if fid in ids:
                if ids[fid] == src:
                    errors.append("%s: duplicate finding id inside one file" % loc)
                else:
                    warnings.append("%s: id also in %s (merge_findings.py will resolve it)" % (loc, ids[fid]))
            ids[fid] = src
            if r.get("dedupe_key"):
                dks[r["dedupe_key"]].add(fid)
            st = r.get("status"); rp = r.get("repro") or {}
            if st == "confirmed":
                if not static and (rp.get("passes") or 0) < 2:
                    errors.append("%s: confirmed needs repro.passes >= 2" % loc)
                if not r.get("evidence"):
                    errors.append("%s: confirmed needs at least one evidence item" % loc)
            if st == "intermittent":
                if not rp.get("intermittent"):
                    errors.append("%s: intermittent needs repro.intermittent = true" % loc)
                if not (rp.get("attempts", 0) > rp.get("passes", 0) >= 1):
                    errors.append("%s: intermittent needs attempts > passes >= 1" % loc)
            w = r.get("where") or {}
            if isinstance(w, dict) and not any(w.get(k) for k in ("url", "screen", "endpoint", "file")):
                errors.append("%s: where needs url, screen, endpoint or file" % loc)
            if r.get("retest_status") == "confirmed_fixed" and not (r.get("retest") or {}).get("run_id"):
                errors.append("%s: confirmed_fixed needs retest.run_id" % loc)
            if case_ids is not None:
                for c in r.get("case_ids", []) or []:
                    if c not in case_ids:
                        errors.append("%s: orphan case id %s not in cases csv" % (loc, c))
            if re.search(r"(?i)\b(password|passwd|secret|token|api[_-]?key)\b\s*[:=]\s*['\"]?[A-Za-z0-9/+_\-]{8,}", json.dumps(r)):
                warnings.append("%s: looks like a secret value inside the record, run scrub.py" % loc)
        elif "case_id" in r:
            nres += 1
            check(r, rs, loc, errors)
            k = (r.get("case_id"), r.get("build"), r.get("packet"))
            if k in rkeys and rkeys[k] == src:
                errors.append("%s: duplicate result for %s in same build and packet" % (loc, k[0]))
            rkeys[k] = src
            st = r.get("status")
            if st == "blocked":
                nblocked += 1
                if not r.get("blocked_reason"):
                    errors.append("%s: blocked needs blocked_reason" % loc)
            if st == "deferred" and not r.get("retry_after"):
                errors.append("%s: deferred needs retry_after" % loc)
            if st == "waived" and not r.get("waiver_quote"):
                errors.append("%s: waived needs waiver_quote (the user's words)" % loc)
            if st == "fail" and not r.get("finding_id"):
                warnings.append("%s: fail without finding_id" % loc)
            if st == "pass" and not r.get("evidence"):
                warnings.append("%s: pass without evidence" % loc)
            if case_ids is not None and r.get("case_id") not in case_ids:
                errors.append("%s: orphan case id %s" % (loc, r.get("case_id")))
        else:
            errors.append("%s: neither id nor case_id" % loc)
    for dk, s in dks.items():
        if len(s) > 1:
            errors.append("duplicate dedupe_key %r on ids %s (merge into one root cause)" % (dk, sorted(s)))
    if nres and nblocked / nres > a.max_blocked_share:
        warnings.append("blocked share %.0f%% exceeds %.0f%%: check that Blocked is not used to meet coverage"
                        % (100.0 * nblocked / nres, 100 * a.max_blocked_share))
    summary = {"files": len(files), "records": len(recs), "findings": len(ids), "results": nres,
               "errors": len(errors), "warnings": len(warnings)}
    if a.json:
        print(json.dumps({"summary": summary, "errors": errors, "warnings": warnings}, indent=2))
    else:
        for e in errors: print("ERROR  " + e)
        for w in warnings: print("WARN   " + w)
        print("%s: %d files, %d records (%d findings, %d results), %d errors, %d warnings" % (
            "FAIL" if errors else "OK", summary["files"], summary["records"], summary["findings"], nres, len(errors), len(warnings)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
