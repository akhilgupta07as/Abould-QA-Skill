#!/usr/bin/env python3
"""qa_typeplan.py - build and track the testing-type plan (qa/types.json). Standard library only.

Why: the stop gate (qa_stopgate.py) refuses to stop while an applicable testing type has no case and no
recorded reason. This stops an agent from ending a run after a small self-written case list.

Usage:
  qa_typeplan.py init   --qa qa [--catalog references/types-catalog.json]   build qa/types.json from qa/project.yaml inputs
  qa_typeplan.py status --qa qa                                             what is left (types without cases or reasons)
  qa_typeplan.py resolve --qa qa --no 27 --status skipped --reason needs_code --note "no code given"
  qa_typeplan.py resolve --qa qa --no 55 --status na --note "single static page, nothing to compare" --verified-by CASE-ID

Each type ends in one of: planned (needs >=1 case whose type_no lists it), skipped (reason code), na (not
applicable to this product, with a note), human (needs a person), decide (needs an owner decision, batched).
Cases name their types in the type_no column, separated by ; or , or space.
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from qa_http import parse_yaml  # noqa: E402

REASONS = {"needs_code", "needs_build", "needs_backend", "needs_creds", "needs_device", "needs_go_ahead",
           "needs_prd", "needs_url", "time_gated", "needs_guard", "other"}
NEED_MAP = {"code": "needs_code", "mobile_build": "needs_build", "backend_access": "needs_backend",
            "ci": "needs_backend", "test_accounts": "needs_creds", "url": "needs_url", "ai_features": "na"}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path, d):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)


def compute_plan(cat, proj):
    """Pure function: the plan `init` would write for this catalog and project.yaml (no hand edits)."""
    if not isinstance(proj.get("project"), dict):
        proj = dict(proj, project={})
    inputs = proj.get("inputs") or {}
    env = proj.get("env_class") or "E3"
    pf = ((proj.get("project") or {}).get("platforms")) or []
    pf = [str(x).lower() for x in (pf if isinstance(pf, list) else [pf])]
    has = lambda k: str(inputs.get(k, "no")).lower() == "yes"
    af = proj.get("ai_features")
    ai = bool(af.get("used")) if isinstance(af, dict) and "used" in af else bool(af)
    if not isinstance(proj.get("project"), dict): proj = dict(proj, project={})
    mobile = any(p in ("android", "ios", "mobile", "flutter") for p in pf)
    out = []
    for t in cat["types"]:
        st, reason, note = "planned", "", ""
        needs = t["needs"][0]
        if t["mode"] == "human":
            st, reason, note = "human", "needs_device", "needs a person (%s)" % t["name"]
        elif t["platform"] == "mobile" and not mobile:
            st, note = "na", "no mobile app in scope"
        elif needs == "ai_features" and not ai:
            st, note = "na", "no AI feature declared"
        elif needs == "mobile_build" and not has("mobile_build"):
            st, reason = "skipped", "needs_build"
        elif needs == "code" and not has("code"):
            st, reason = "skipped", "needs_code"
        elif needs == "backend_access" and not has("backend_access"):
            st, reason = ("planned", "") if t.get("blackbox_substitute") else ("skipped", "needs_backend")
        elif needs == "ci" and not has("ci"):
            st, reason = "skipped", "needs_backend"
        elif needs == "prd_or_reconstructed":
            st = "planned"
        elif needs == "test_accounts" and not has("test_accounts"):
            st, reason = "skipped", "needs_creds"
        elif t.get("writes") and env in ("E2", "E3"):
            st, reason = "skipped", "needs_go_ahead"
        out.append({"no": t["no"], "name": t["name"], "group": t["group"], "status": st,
                    "reason": reason, "note": note})
    return out, env


def init(a):
    cat = load(a.catalog)
    proj = {}
    try:
        proj = parse_yaml(open(os.path.join(a.qa, "project.yaml"), encoding="utf-8").read()) or {}
    except OSError:
        pass
    out, env = compute_plan(cat, proj)
    if os.path.exists(a.out) and not a.force:
        old = {r["no"]: r for r in load(a.out).get("types", [])}
        for r in out:
            o = old.get(r["no"])
            if o and o.get("status") != "planned" and o.get("manual"):
                r.update({k: o[k] for k in ("status", "reason", "note", "manual", "verified_by") if k in o})
    os.makedirs(a.qa, exist_ok=True)
    save(a.out, {"version": 1, "env_class": env, "types": out})
    import hashlib, datetime
    try:
        raw = open(os.path.join(a.qa, "project.yaml"), encoding="utf-8").read()
    except OSError:
        raw = ""
    with open(os.path.join(a.qa, "plan_log.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(), "project_sha": hashlib.sha1(raw.encode()).hexdigest(),
                            "inputs": (proj.get("inputs") if isinstance(proj, dict) else {}) or {}, "forced": bool(a.force), "run_mode": str(proj.get("run_mode", "")) if isinstance(proj, dict) else ""}) + "\n")
    with open(".qa_active", "w", encoding="utf-8") as f:
        f.write(a.qa + "\n")
    with open(os.path.join(a.qa, ".qa_active"), "w", encoding="utf-8") as f:
        f.write("run active: the stop hook blocks ending a turn until qa_stopgate.py says DONE or OWNER_ONLY\n")
    c = {}
    for r in out:
        c[r["status"]] = c.get(r["status"], 0) + 1
    print("wrote %s: %s" % (a.out, ", ".join("%s %d" % kv for kv in sorted(c.items()))))
    return 0


def cases_types(qa):
    import csv, re
    have = {}
    try:
        with open(os.path.join(qa, "cases.csv"), newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                for tok in re.split(r"[;,\s|]+", r.get("type_no") or ""):
                    if tok.isdigit():
                        have.setdefault(int(tok), []).append(r["case_id"])
    except OSError:
        pass
    return have


def status(a):
    d = load(a.out)
    have = cases_types(a.qa)
    left = [r for r in d["types"] if r["status"] == "planned" and r["no"] not in have]
    print("types: %d, planned %d, without cases %d" % (len(d["types"]),
          sum(1 for r in d["types"] if r["status"] == "planned"), len(left)))
    for r in left:
        print("  - %d %s [%s]" % (r["no"], r["name"], r["group"]))
    return 0 if not left else 1


def resolve(a):
    d = load(a.out)
    for r in d["types"]:
        if r["no"] == a.no:
            if a.status in ("skipped", "human") and a.reason not in REASONS:
                print("reason must be one of %s" % sorted(REASONS), file=sys.stderr); return 2
            if a.status == "na" and len(a.note.strip()) < 20:
                print("na needs a note of at least 20 characters saying why", file=sys.stderr); return 2
            r.update({"status": a.status, "reason": a.reason or "", "note": a.note, "manual": True, **({"verified_by": a.verified_by} if a.verified_by else {})})
            save(a.out, d); print("type %d -> %s" % (a.no, a.status)); return 0
    print("no such type", file=sys.stderr); return 2


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["init", "status", "resolve"])
    ap.add_argument("--qa", default="qa")
    ap.add_argument("--catalog", default=os.path.join(HERE, "..", "references", "types-catalog.json"))
    ap.add_argument("--no", type=int); ap.add_argument("--status", choices=["planned", "skipped", "na", "human", "decide"])
    ap.add_argument("--reason", default=""); ap.add_argument("--note", default=""); ap.add_argument("--force", action="store_true"); ap.add_argument("--verified-by", default="")
    a = ap.parse_args(); a.out = os.path.join(a.qa, "types.json")
    return {"init": init, "status": status, "resolve": resolve}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
