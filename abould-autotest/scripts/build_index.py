#!/usr/bin/env python3
"""build_index.py - write references/INDEX.tsv: file, heading number/title, start line, end line, so an agent can read one
section with `sed -n 'START,ENDp' file` instead of loading a whole reference file. Standard library only.

Usage: build_index.py [--refs references] [--out references/INDEX.tsv]
Columns: file<TAB>section<TAB>title<TAB>start<TAB>end   (section = the number in '## 98 ...', or A/B/T1 style letters)
Rerun after editing any reference file. Exit 0 ok, 2 refs folder missing.
"""
import argparse, glob, os, re, sys


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    here = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument("--refs", default=os.path.join(here, "..", "references"))
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.refs):
        print("references folder not found: %s" % a.refs, file=sys.stderr); return 2
    out = a.out or os.path.join(a.refs, "INDEX.tsv")
    rows = []
    for f in sorted(glob.glob(os.path.join(a.refs, "*.md"))):
        lines = open(f, encoding="utf-8").read().split("\n")
        heads = []
        for i, l in enumerate(lines, 1):
            m = re.match(r"^## (\S+?)[.:]?\s+(.*)$", l)
            if m:
                heads.append((i, m.group(1), m.group(2).strip()))
        for k, (start, sec, title) in enumerate(heads):
            end = heads[k + 1][0] - 1 if k + 1 < len(heads) else len(lines)
            rows.append((os.path.basename(f), sec, title, start, end))
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("file\tsection\ttitle\tstart\tend\n")
        for r in rows:
            fh.write("%s\t%s\t%s\t%d\t%d\n" % r)
    print("wrote %s with %d sections" % (out, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
