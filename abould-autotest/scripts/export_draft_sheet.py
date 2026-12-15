#!/usr/bin/env python3
"""export_draft_sheet.py - DRAFT workbook for Google Sheets import, usable while the stop gate is still open.
Tabs: Summary, Findings, Cases, Owner asks, Dropped findings. The evidence text is copied INTO the cells
(Cases and Findings, last column, 4000 characters max), so nothing depends on file paths the owner cannot open.
Usage: python3 -I export_draft_sheet.py --qa qa --out qa/<Client>_QA_Sheet.xlsx [--title "Client web QA"]
Needs openpyxl. It claims no verdict; the signed report still waits for the gate (qa_runner.py finish)."""
import argparse, csv, json, os
from collections import Counter
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qa", default="qa"); ap.add_argument("--out", required=True); ap.add_argument("--title", default="QA")
    a = ap.parse_args(); qa = a.qa
    with open(os.path.join(qa, "merged.json"), encoding="utf-8") as fh:
        m = json.load(fh)
    fnd = m["findings"]; res = m["results"]
    res = {r["case_id"]: r for r in res} if isinstance(res, list) else res
    with open(os.path.join(qa, "cases.csv"), encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    cases = rows[1:]
    ap_ = os.path.join(qa, "asks.jsonl")
    if os.path.exists(ap_):
        with open(ap_, encoding="utf-8") as fh:
            asks = [json.loads(l) for l in fh if l.strip()]
    else:
        asks = []
    G = PatternFill("solid", fgColor="1C8A6A"); W = Font(color="FFFFFF", bold=True)
    sevc = {"critical": "B42318", "high": "C4500A", "medium": "9A7400", "low": "4A6FA5"}
    wb = Workbook(); wb.remove(wb.active)

    import re as _re
    _ILLEGAL_XL = _re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
    _TEXT_EXT = {".txt", ".log", ".json", ".jsonl", ".md", ".csv", ".yaml", ".yml", ".har", ".html", ".xml"}

    def _xl(v):
        return _ILLEGAL_XL.sub("", str(v)) if isinstance(v, (str, list, dict)) else v

    def ev(path):
        p = os.path.join(qa, path) if path else ""
        if p and os.path.isfile(p) and os.path.splitext(p)[1].lower() in _TEXT_EXT:
            with open(p, encoding="utf-8", errors="replace") as fh:
                return _ILLEGAL_XL.sub("", fh.read()[:4000])
        return ""

    def sheet(name, head, data, widths):
        ws = wb.create_sheet(name); ws.append(head)
        for c in ws[1]: c.fill = G; c.font = W; c.alignment = Alignment(wrap_text=True, vertical="top")
        for r in data: ws.append([_xl(x) for x in r])
        for i, w in enumerate(widths): ws.column_dimensions[chr(65 + i)].width = w
        for row in ws.iter_rows(min_row=2):
            for c in row: c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "A2"; return ws

    live = [f for f in fnd if f.get("status") != "dropped"]
    live.sort(key=lambda f: ({"critical": 0, "high": 1, "medium": 2, "low": 3}.get(f.get("severity"), 9), f["id"]))
    cnt = Counter((f.get("severity"), f.get("status")) for f in live); st = Counter(r["status"] for r in res.values())
    sheet("Summary", ["Item", "Value"], [
        ["Report", a.title + " - DRAFT, no verdict"],
        ["Confirmed findings critical / high / medium / low", " / ".join(str(cnt[(x, "confirmed")]) for x in ("critical", "high", "medium", "low"))],
        ["Inferred findings (not scored)", sum(v for (s, t), v in cnt.items() if t == "inferred")],
        ["Case results", ", ".join("%s %d" % (k, v) for k, v in sorted(st.items()))],
        ["Open owner asks", len(asks)]], [44, 100])
    ws = sheet("Findings", ["ID", "Severity", "Status", "Title", "Where", "Steps", "Expected", "Actual", "In simple words", "Evidence (text)"],
               [[f["id"], f.get("severity"), f.get("status"), f.get("title"), (f.get("where") or {}).get("url", ""), " | ".join(f.get("steps") or []),
                 f.get("expected", ""), f.get("actual", ""), f.get("simple_explanation", ""),
                 ev("evidence/%s.txt" % f["id"]) or ev(((f.get("evidence") or [{}])[0]).get("path", ""))] for f in live],
               [12, 10, 11, 40, 38, 50, 36, 50, 50, 90])
    for row in ws.iter_rows(min_row=2):
        c = sevc.get(str(row[1].value))
        if c: row[1].font = Font(color=c, bold=True)
    cr = []
    for r in cases:
        x = res.get(r[0], {}); p = (x.get("evidence") or [{}])[0].get("path", "")
        cr.append([r[0], r[4], r[3], r[9], r[6], r[8], x.get("status", "not_run"), x.get("actual", ""), x.get("finding_id", ""), p, ev(p)])
    sheet("Cases", ["Case", "Title", "Role", "Priority", "Steps", "Expected", "Result", "Actual", "Finding", "Evidence file", "Evidence (text)"],
          cr, [18, 36, 8, 8, 44, 34, 10, 60, 14, 30, 90])
    sheet("Owner asks", ["Ask", "Kind", "Cases", "What is needed"],
          [[x.get("id", ""), x.get("ask_kind") or x.get("reason", ""), ", ".join(x.get("case_ids", [])), x.get("text") or x.get("need", "")] for x in asks], [8, 16, 50, 100])
    sheet("Dropped findings", ["ID", "Was", "Why dropped"],
          [[f["id"], f.get("severity"), f.get("dropped_reason", "")] for f in fnd if f.get("status") == "dropped"], [12, 10, 110])
    wb.save(a.out); print("wrote", a.out, len(live), "findings", len(cr), "cases")

if __name__ == "__main__":
    main()
