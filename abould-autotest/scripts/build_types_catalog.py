#!/usr/bin/env python3
"""build_types_catalog.py - regenerate references/types-catalog.json from references/00-testing-types-index.md.
Maintainer tool. Standard library only. Needs per type are set below; edit the sets, then re-run.

Usage: python3 -I scripts/build_types_catalog.py [--index references/00-testing-types-index.md] [--out references/types-catalog.json]
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
R = lambda a, b: set(range(a, b + 1))

MOBILE = R(74, 91) | {60, 69, 71}
CODE = {20, 40, 122, 123, 124, 125, 126, 127, 128, 129, 130, 131, 132, 133, 135, 173}
CODE_WITH_BLACKBOX = {22, 23, 134}                  # a URL substitute exists (11-input-modes.md section 3)
BACKEND = {46, 49, 50, 51, 53, 54, 101, 150, 156}
CI = {115, 117, 118, 119, 120}
LOAD_WRITES = R(12, 18) | {41, 44, 94}              # volume or abuse: E0/E1 only, stepwise ramp
ACCOUNTS = {25, 26, 36, 146, 147, 153, 175, 24}
HUMAN = {35, 84, 101, 111, 112, 113}
AI = R(158, 171)
DECIDE = {31, 42, 45, 57, 62, 73, 113, 116, 121, 136, 137, 138, 139, 142, 143, 144, 145, 148, 149, 152, 154, 155, 157, 172, 174, 177, 89, 87, 88}
PRD = {57, 176}


def parse_index(path):
    groups, names = {}, {}
    for ln in open(path, encoding="utf-8"):
        m = re.match(r"^(\d+) ([^:]+): (.*)$", ln)
        if not m:
            continue
        grp = re.sub(r" \(.*$", "", m.group(2)).strip()
        for part in m.group(3).split(";"):
            mm = re.match(r"^(\d{1,3}) (.+?)(?: \(|:|$)", part.strip())
            if mm:
                n = int(mm.group(1)); names[n] = mm.group(2).strip(); groups[n] = grp
    return groups, names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default=os.path.join(HERE, "..", "references", "00-testing-types-index.md"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "references", "types-catalog.json"))
    a = ap.parse_args()
    groups, names = parse_index(a.index)
    missing = sorted(set(range(1, 182)) - set(names))
    if missing:
        print("index is missing types: %s" % missing, file=sys.stderr); return 1
    out = []
    for n in range(1, 182):
        needs = ["url"]; mode = "auto"; blackbox = False; platform = "any"; writes = n in LOAD_WRITES
        if n in MOBILE: needs = ["mobile_build"]; platform = "mobile"
        if n in CODE: needs = ["code"]
        if n in CODE_WITH_BLACKBOX: needs = ["url"]; blackbox = True
        if n in BACKEND: needs = ["backend_access"]
        if n in CI: needs = ["ci"]
        if n in ACCOUNTS: needs = ["url", "test_accounts"]
        if n in AI: needs = ["ai_features"]
        if n in PRD: needs = ["prd_or_reconstructed"]
        if n in HUMAN: mode = "human"; needs = ["human"]
        if n in DECIDE and mode == "auto": mode = "decide"
        out.append({"no": n, "name": names[n], "group": groups[n], "needs": needs, "mode": mode,
                    "blackbox_substitute": blackbox, "platform": platform, "writes": writes})
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump({"version": 1, "count": len(out), "types": out}, fh, indent=1, ensure_ascii=False)
    print("wrote %s (%d types)" % (a.out, len(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
