"""_compat.py - accept the compact finding form (code-review skill, or the short field names in T1 notes)
and turn it into the T1 form. Standard library only. Used by validate_findings.py and merge_findings.py.

Aliases handled (only when the T1 field is missing):
  label      Confirmed|Inferred|Intermittent|environment_fault|Dropped -> status (+ classification for environment_fault)
  k_of_n     "2/5" or [2,5] -> repro.passes / repro.attempts, repro.intermittent = true
  commit     -> build.commit
  issue      -> actual ; fix stays ; where "path/file.ext:42" -> where.file/line
  severity   Critical/High/... -> lowercase ; effort s/m/l -> S/M/L
  status     open|fixed_per_dev|confirmed_fixed|regression (code-review lifecycle) -> retest_status
  id         "H-03" (platform letter + number) -> "F-CRH-003" ; area 1..16 -> "CR-<n>"
Records made this way get type "code_review" when no type is given, and static findings are
exempt from the "confirmed needs passes >= 2" rule (their evidence is the code at file:line).
"""
import re

_LIFE = {"open": "not_retested", "fixed_per_dev": "fixed_per_dev", "confirmed_fixed": "confirmed_fixed",
         "regression": "reopened", "reopened": "reopened", "wontfix": "wontfix", "not_retested": "not_retested"}
_STATUS = {"confirmed", "inferred", "intermittent", "dropped"}


def normalize(r):
    if not isinstance(r, dict) or "id" not in r:
        return r
    r = dict(r)
    sev = r.get("severity")
    if isinstance(sev, str):
        r["severity"] = sev.lower()
    if isinstance(r.get("effort"), str):
        r["effort"] = r["effort"].strip().upper()[:1] or r["effort"]
    lab = r.get("label")
    st = r.get("status")
    if isinstance(st, str) and st.lower() in _LIFE and st.lower() not in _STATUS:
        r.setdefault("retest_status", _LIFE[st.lower()])
        del r["status"]
        st = None
    if isinstance(lab, str) and "status" not in r:
        l = lab.strip().lower()
        if l == "environment_fault":
            r["status"] = "confirmed"; r.setdefault("classification", "environment_fault")
        elif l == "product_question":
            r["status"] = "inferred"; r.setdefault("classification", "product_question")
        elif l in _STATUS:
            r["status"] = l
    if isinstance(r.get("where"), str):
        m = re.match(r"^(.*?):(\d+)(?:[-:]\d+)?$", r["where"])
        r["where"] = {"file": m.group(1), "line": int(m.group(2))} if m else {"file": r["where"]}
    k = r.get("k_of_n")
    if k is not None:
        try:
            a, b = (k if isinstance(k, (list, tuple)) else str(k).split("/"))[:2]
            rp = dict(r.get("repro") or {})
            rp.setdefault("passes", int(a)); rp.setdefault("attempts", int(b))
            rp.setdefault("intermittent", int(a) < int(b))
            r["repro"] = rp
        except Exception:  # leave as is; validator reports the missing repro
            pass
    if "commit" in r and not isinstance(r.get("build"), dict):
        r["build"] = {"commit": str(r["commit"])}
    if "actual" not in r and r.get("issue"):
        r["actual"] = r["issue"]
    rid = r.get("id")
    m = re.match(r"^([A-Z])-(\d{1,4})$", rid) if isinstance(rid, str) else None
    static = bool(m) or str(r.get("type", "")) == "code_review" or str(r.get("area", "")).startswith("CR")
    if m:
        r["id"] = "F-CR%s-%03d" % (m.group(1), int(m.group(2)))
    if isinstance(r.get("area"), int) or (isinstance(r.get("area"), str) and r["area"].isdigit()):
        r["area"] = "CR-%s" % r["area"]
    if static:
        r.setdefault("type", "code_review")
        r.setdefault("role", "n/a")
        r.setdefault("steps", ["Read the code at the location given in where"])
        r.setdefault("expected", "Code follows the project rule or secure practice")
        r.setdefault("retest_status", "not_retested")
        r.setdefault("repro", {"attempts": 1, "passes": 1})
        r["_static"] = True
    return r
