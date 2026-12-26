#!/usr/bin/env python3
"""qa_report_pdf.py - build the Abould QA report (PDF) and optional workbook (xlsx) with a FIXED layout from the run's data files.

Needs: Python 3, reportlab (pip install reportlab). The workbook also needs openpyxl and Pillow. Everything else is standard library.

Usage:
  qa_report_pdf.py --merged qa/merged.json --data qa/report_data.json [--project qa/project.yaml] [--cases qa/cases.csv]
                   [--evidence-root qa] [--out qa/Client_Platform_QA_Report.pdf] [--xlsx qa/Client_QA_Workbook.xlsx]
                   [--client-safe] [--detail ch|all] [--client NAME] [--product NAME] [--logo logo.png] [--date YYYY-MM-DD]
                   [--keep-email-domain example.test] [--allow-masked] [--strict]

  merged.json      output of merge_findings.py          report_data.json   output of build_report_skeleton.py
  The layout never changes with the agent or the tool: same pages, same order, same colours. Every number comes from the two
  JSON files, never typed. Page order: cover, owner decision sheet (omitted with --client-safe), verdict, readiness and coverage,
  scorecard, findings at a glance, finding cards (Critical and High; all with --detail all), appendices.

Gates (SKILL.md 8b): every string is run through scrub.py. Any hit stops delivery (exit 4) unless --allow-masked (then the PDF
shows the masked text). --strict also fails (exit 5) when a screenshot named in a finding cannot be found, and (exit 6) when a
character cannot be drawn in any available font.
Exit codes: 0 ok, 2 bad input, 4 scrub hit, 5 missing evidence (strict), 6 glyph problem (strict).
Fonts: Helvetica always (identical everywhere). Only if the text holds characters Helvetica cannot draw (Cyrillic, Greek, ...) the
DejaVu Sans font is used for that run if installed; characters no font covers (for example CJK) are shown as [?] and counted.
"""
import argparse, collections, csv, datetime, json, os, re, sys
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PRI, SEC, TXT, MUTED, LINE, TINT = "#1C8A6A", "#DEA200", "#121212", "#737373", "#E3E3E3", "#EEF7F4"
SEVC = {"critical": "#B42318", "high": "#C4500A", "medium": "#9A7400", "low": "#4A6FA5"}
VERDC = {"NOT READY": "#B42318", "READY WITH CONDITIONS": "#9A7400", "READY": "#1C8A6A", "NOT ASSESSABLE": "#737373"}
SEVS = ("critical", "high", "medium", "low")
CLOSED = ("confirmed_fixed", "wontfix")
LIMITS = [
    "Not covered by agents: real-device battery and phone-brand quirks (unless a device was connected), screen-reader checks by a person "
    "(accessibility here means automated checks only, about 30 to 40 percent of the guidelines), usability tests with real users, UAT sign-off, "
    "store submission, legal and compliance sign-off, real-money payments, penetration testing of systems the client does not own, and browsers "
    "or devices that did not run.",
    "A passing result means the checks that ran passed. It is not a statement that the product has no other defects.",
]
FIX_ORDER = (("Today", "critical"), ("This week", "high"), ("This sprint", "medium"), ("Planned", "low"))
WINANSI_EXTRA = set("\u2018\u2019\u201c\u201d\u2013\u2014\u2026\u2022\u20ac\u2122")


def die(msg, code=2):
    print("qa_report_pdf: " + msg, file=sys.stderr)
    sys.exit(code)


def load_json(p, what):
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError) as e:
        die("cannot read %s %s: %s" % (what, p, e))


def read_project(path):
    out = {"name": "", "client": "", "env_class": "", "platforms": ""}
    if not path or not os.path.exists(path):
        return out
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^\s*(name|client|env_class|platforms):\s*(.*)$", line)
        if m and not out[m.group(1)]:
            out[m.group(1)] = re.sub(r"[\"'\[\]]", "", re.sub(r"\s+#.*$", "", m.group(2))).strip()
    return out


class Text:
    """Scrub, glyph-check and escape every string that goes into the report."""
    def __init__(self, keep_domains, allow_masked):
        from scrub import Scrubber  # same folder
        self.sc = Scrubber(keep_domains=keep_domains)
        self.hits0 = 0
        self.allow = allow_masked
        self.unicode_font = False
        self.bad_chars = collections.Counter()
        self.font_ok = None  # set later: callable(ch) -> bool for the active font
        self.raw_seen = []

    def clean(self, s):
        s = "" if s is None else str(s)
        before = sum(self.sc.counts.values())
        out = self.sc.text(s)
        if sum(self.sc.counts.values()) != before:
            self.hits0 += 1
        return out

    def needs_unicode(self, s):
        return any(ord(c) > 255 and c not in WINANSI_EXTRA for c in s)

    def glyphs(self, s):
        if self.font_ok is None:
            return s
        out = []
        for ch in s:
            if ch in "\n\t" or self.font_ok(ch):
                out.append(ch)
            else:
                self.bad_chars[ch] += 1
                out.append("[?]")
        return "".join(out)

    def t(self, s):
        return escape(self.glyphs(self.clean(s)))


def sev_word(s):
    return (s or "low").capitalize()


def resolve(root, rel):
    """Find an evidence file. Findings store paths relative to qa/; older packets include the 'qa/' prefix."""
    if not rel:
        return None
    cands = [os.path.join(root, rel), os.path.join(root, os.path.basename(rel)), os.path.join(os.path.dirname(root.rstrip("/")) or ".", rel)]
    if rel.startswith("qa/"):
        cands.append(os.path.join(root, rel[3:]))
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def status_label(f):
    r = f.get("retest_status", "not_retested")
    return {"not_retested": "Open", "fixed_per_dev": "Fixed (dev says)", "confirmed_fixed": "Confirmed fixed", "reopened": "Reopened", "wontfix": "Won't fix"}.get(r, "Open")


def evidence_of(f, kind, root):
    return [(e, resolve(root, e.get("path", ""))) for e in f.get("evidence", []) if e.get("kind") == kind]


def where_text(f):
    w = f.get("where") or {}
    if isinstance(w, str):
        return w
    parts = [w.get("url"), w.get("screen"), w.get("endpoint")]
    if w.get("file"):
        parts.append("%s:%s" % (w["file"], w.get("line", "")) if w.get("line") else w["file"])
    return " | ".join(p for p in parts if p) or "-"


def build_pdf(a, M, D, proj, T, root):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, NextPageTemplate, PageBreak, PageTemplate,
                                    Paragraph, Spacer, Table, TableStyle)

    C = lambda h: colors.HexColor(h)
    F, FB = "Helvetica", "Helvetica-Bold"
    allf = [f for f in M.get("findings", [])]
    live = [f for f in allf if f.get("status") != "dropped"]
    pdefects = [f for f in live if f.get("classification", "product_defect") == "product_defect"]
    confirmed = [f for f in pdefects if f.get("status") == "confirmed"]
    open_conf = sorted([f for f in confirmed if f.get("retest_status", "not_retested") not in CLOSED],
                       key=lambda f: (SEVS.index(f.get("severity", "low")), f.get("id", "")))
    inferred = [f for f in pdefects if f.get("status") == "inferred"]
    interm = [f for f in pdefects if f.get("status") == "intermittent"]
    questions = [f for f in live if f.get("classification") == "product_question"]
    envfaults = [f for f in live if f.get("classification") == "environment_fault"]
    cov = D.get("coverage") or {}
    skipped = D.get("skipped_inputs") or []
    client = a.client or proj["client"] or "Client"
    product = a.product or proj["name"] or "Product"
    run_ids = ", ".join(D.get("run_ids") or []) or "-"
    builds = sorted({(f.get("build") or {}).get("version") or (f.get("build") or {}).get("commit") or "" for f in allf} - {""})
    date = a.date or datetime.date.today().isoformat()
    verdict = D.get("verdict", "NOT ASSESSABLE")

    # ---- fonts: Helvetica unless the text needs more
    texts = json.dumps([M, D], ensure_ascii=False)
    if T.needs_unicode(texts):
        for cand in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/Library/Fonts/DejaVuSans.ttf", "C:/Windows/Fonts/DejaVuSans.ttf"):
            if os.path.exists(cand):
                bold = cand.replace("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")
                pdfmetrics.registerFont(TTFont("QA", cand))
                pdfmetrics.registerFont(TTFont("QA-Bold", bold if os.path.exists(bold) else cand))
                F, FB = "QA", "QA-Bold"; T.unicode_font = True
                cmap = pdfmetrics.getFont("QA").face.charToGlyph
                T.font_ok = lambda ch, cmap=cmap: ord(ch) in cmap
                break
    if T.font_ok is None:
        T.font_ok = lambda ch: ord(ch) < 256 or ch in WINANSI_EXTRA

    H1 = ParagraphStyle("H1", fontName=FB, fontSize=15, leading=19, textColor=C(PRI), spaceBefore=2, spaceAfter=6)
    H2 = ParagraphStyle("H2", fontName=FB, fontSize=10.5, leading=14, textColor=C(TXT), spaceBefore=8, spaceAfter=3)
    B = ParagraphStyle("B", fontName=F, fontSize=9, leading=12.6, textColor=C(TXT), spaceAfter=4)
    SM = ParagraphStyle("SM", parent=B, fontSize=7.8, leading=10.2, textColor=C(MUTED))
    CELL = ParagraphStyle("CELL", fontName=F, fontSize=8, leading=10.2, textColor=C(TXT))
    CELLB = ParagraphStyle("CELLB", parent=CELL, fontName=FB)
    CELLH = ParagraphStyle("CELLH", parent=CELL, fontName=FB, textColor=colors.white)
    COVT = ParagraphStyle("COVT", fontName=FB, fontSize=30, leading=35, textColor=colors.white)
    COVS = ParagraphStyle("COVS", fontName=F, fontSize=12, leading=17, textColor=colors.white)
    W = 174 * mm
    P = lambda s, st=B: Paragraph(s, st)
    tt = T.t

    def chip(sev):
        return Paragraph('<font color="%s"><b>%s</b></font>' % (SEVC.get(sev, MUTED), sev_word(sev)), CELL)

    def tbl(rows, widths, zebra=True):
        data = [[Paragraph(c, CELLH if i == 0 else CELL) if isinstance(c, str) else (Paragraph(str(c), CELL) if isinstance(c, (int, float)) else c) for c in r] for i, r in enumerate(rows)]
        t = Table(data, colWidths=widths, repeatRows=1)
        st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.4, C(LINE)), ("LEFTPADDING", (0, 0), (-1, -1), 5),
              ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
              ("BACKGROUND", (0, 0), (-1, 0), C(PRI))]
        if zebra:
            st += [("BACKGROUND", (0, i), (-1, i), C(TINT)) for i in range(2, len(data), 2)]
        t.setStyle(TableStyle(st))
        return t

    def callout(text, bg="#FFF6DB", bar=SEC):
        t = Table([[Paragraph(text, B)]], colWidths=[W])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C(bg)), ("LINEBEFORE", (0, 0), (0, -1), 3, C(bar)), ("LEFTPADDING", (0, 0), (-1, -1), 9),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        return t

    def tiles(vals):
        cells = [Paragraph('<font size="22" color="%s"><b>%s</b></font><br/><font size="8" color="%s">%s</font>' % (c, n, MUTED, l),
                           ParagraphStyle("t", fontName=F, alignment=1, leading=26)) for l, n, c in vals]
        t = Table([cells], colWidths=[W / len(vals)] * len(vals), rowHeights=[22 * mm])
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, C(LINE)), ("INNERGRID", (0, 0), (-1, -1), 0.5, C(LINE)), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        return t

    missing_evidence = []

    def card(f):
        sev = f.get("severity", "low")
        head = Table([[Paragraph('<font color="white"><b>%s  |  %s</b></font>' % (tt(f.get("id", "")), sev.upper()), CELL),
                       Paragraph('<font color="white"><b>%s</b></font>' % tt(f.get("title", "")), CELL)]], colWidths=[40 * mm, W - 40 * mm])
        head.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C(SEVC.get(sev, MUTED))), ("TOPPADDING", (0, 0), (-1, -1), 4),
                                  ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 6)]))
        r = f.get("repro") or {}
        b = f.get("build") or {}
        steps = "<br/>".join("%d. %s" % (i + 1, tt(s)) for i, s in enumerate(f.get("steps", [])))
        rows = [("Where", tt(where_text(f))), ("Steps to reproduce", steps), ("Expected", tt(f.get("expected"))), ("Actual", tt(f.get("actual")))]
        if f.get("simple_explanation"):
            rows.append(("In simple words", tt(f["simple_explanation"])))
        flow = []
        shots = evidence_of(f, "screenshot", root)
        vids = evidence_of(f, "video", root)
        other = [e for e in f.get("evidence", []) if e.get("kind") not in ("screenshot", "video")]
        ev = []
        for e, p in shots:
            if p is None:
                missing_evidence.append(e.get("path"))
                ev.append("Screenshot not found: %s" % tt(e.get("path")))
        for e, p in vids:
            if p is None:
                missing_evidence.append(e.get("path"))
            ev.append('Recording: <a href="%s" color="%s">%s</a>' % (escape(e.get("path", ""), {'"': "&quot;"}), PRI, tt(os.path.basename(e.get("path", "")))) + ("" if p else " (file not found)"))
        for e in other:
            ev.append("%s: %s" % (tt(e.get("kind")), tt(e.get("path"))))
        rows.append(("Evidence", "<br/>".join(ev) if ev else "-"))
        rows += [("Reproduced", "%s of %s attempts" % (r.get("passes", "?"), r.get("attempts", "?"))), ("Suggested fix", tt(f.get("fix"))),
                 ("Status / build", "%s  |  %s" % (tt(status_label(f)), tt(b.get("version") or b.get("commit") or "-")))]
        body = Table([[Paragraph(tt(k) if False else k, CELLB), Paragraph(v, CELL)] for k, v in rows], colWidths=[32 * mm, W - 32 * mm])
        body.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, C(LINE)), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (0, -1), C(TINT)),
                                  ("LEFTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6)]))
        parts = [head, body]
        for e, p in shots:
            if p and p.lower().endswith((".png", ".jpg", ".jpeg")):
                try:
                    from reportlab.lib.utils import ImageReader
                    iw, ih = ImageReader(p).getSize()
                    w = min(W, 110 * mm); h = w * ih / iw
                    if h > 62 * mm:
                        h = 62 * mm; w = h * iw / ih
                    parts += [Spacer(1, 3), Image(p, width=w, height=h)]
                except Exception:
                    missing_evidence.append(e.get("path"))
        parts.append(Spacer(1, 8))
        return KeepTogether(parts)

    # ---- page templates
    title_bar = "ABOULD  |  QA Test Report  |  " + T.glyphs(T.clean(product))

    def cover_bg(c, d):
        c.saveState(); c.setFillColor(C(PRI)); c.rect(0, 0, A4[0], A4[1], fill=1, stroke=0)
        c.setFillColor(C(SEC)); c.rect(0, A4[1] * 0.40, A4[0], 5, fill=1, stroke=0)
        if a.logo and os.path.isfile(a.logo):
            try:
                c.drawImage(a.logo, 18 * mm, A4[1] - 38 * mm, width=45 * mm, preserveAspectRatio=True, mask="auto")
            except Exception:
                pass
        else:
            c.setFillColor(colors.white); c.setFont(FB, 20); c.drawString(18 * mm, A4[1] - 28 * mm, "ABOULD")
        c.restoreState()

    def body_bg(c, d):
        c.saveState(); c.setFillColor(C(PRI)); c.rect(0, A4[1] - 9 * mm, A4[0], 9 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white); c.setFont(FB, 8.5); c.drawString(18 * mm, A4[1] - 6 * mm, title_bar[:90])
        c.setFont(F, 8.5); c.drawRightString(A4[0] - 18 * mm, A4[1] - 6 * mm, T.glyphs(run_ids[:40]))
        c.setFillColor(C(MUTED)); c.setFont(F, 8)
        c.drawString(18 * mm, 9 * mm, "Confidential. Prepared by Abould for %s." % T.glyphs(T.clean(client)))
        c.drawRightString(A4[0] - 18 * mm, 9 * mm, "Page %d" % (d.page - 1)); c.restoreState()

    out = a.out
    doc = BaseDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=16 * mm,
                          title="QA Test Report - " + T.glyphs(T.clean(product)), author="Abould")
    doc.addPageTemplates([PageTemplate("cover", [Frame(18 * mm, 30 * mm, W, A4[1] - 60 * mm)], onPage=cover_bg),
                          PageTemplate("body", [Frame(18 * mm, 16 * mm, W, A4[1] - 38 * mm)], onPage=body_bg)])
    S = [Spacer(1, 58 * mm), P("QA Test Report", COVT), Spacer(1, 6), P(tt(product), COVS), P(tt(client), COVS), Spacer(1, 48 * mm),
         P("Run: %s" % tt(run_ids), COVS), P("Build: %s  |  Environment class: %s" % (tt(", ".join(builds) or "-"), tt(proj["env_class"] or "-")), COVS),
         P(tt(date), COVS), P("Prepared by Abould", COVS), NextPageTemplate("body"), PageBreak()]

    tiles_o = D.get("tiles_open_confirmed") or {s: 0 for s in SEVS}
    sc = D.get("score") or {}
    p0 = cov.get("p0") or {}
    p1 = cov.get("p1") or {}
    n_ledger = (D.get("owner_sheet_numbers") or {})
    not_assessed = D.get("not_assessed_line") or ""

    # ---- owner decision sheet
    if not a.client_safe:
        S += [P("Owner Decision Sheet", H1),
              callout("<b>%s</b>  %s" % (tt(verdict), tt("; ".join(D.get("verdict_reasons") or []) or "No blocking rule fired.")),
                      "#FDECEA" if verdict == "NOT READY" else "#FFF6DB", VERDC.get(verdict, SEC)),
              Spacer(1, 4), P(tt(not_assessed), SM) if not_assessed else Spacer(1, 1), P("Five numbers", H2),
              tbl([["P0 flows tested of total", "Confirmed open defects", "P0 not tested", "Test data left behind", "Production contacted"],
                   [tt(n_ledger.get("p0_tested_of_total", "?")), tt(" / ".join("%s %s" % (tiles_o.get(s, 0), s[0].upper()) for s in SEVS) + "  (C/H/M/L)"),
                    tt(n_ledger.get("not_tested_p0", "?")), tt(n_ledger.get("residual_test_data_rows", "?")), tt(n_ledger.get("production_contacted", "?"))]],
                  [34 * mm, 48 * mm, 28 * mm, 34 * mm, 30 * mm], zebra=False), P("Decide now", H2)]
        decs = D.get("decisions") or [{"question": f.get("title"), "default": f.get("assumption") or "behaviour seen in the live product", "cost": f.get("impact") or ""} for f in questions]
        if decs:
            S.append(tbl([["No.", "Yes/No question", "Default used", "If the default is wrong"]] +
                         [["D%d" % (i + 1), tt(x.get("question")), tt(x.get("default")), tt(x.get("cost"))] for i, x in enumerate(decs[:5])], [12 * mm, 74 * mm, 44 * mm, 44 * mm]))
        else:
            S.append(P("No decisions are needed from you."))
        S.append(P("Fix first", H2))
        top = (D.get("top_risks") or [])[:3]
        S.append(tbl([["ID", "Severity", "Fix"]] + [[tt(x.get("id")), chip(x.get("severity")), tt(x.get("fix"))] for x in top], [26 * mm, 20 * mm, 128 * mm]) if top else P("No open confirmed defects."))
        S.append(P("Check my work in 10 minutes", H2))
        spot = D.get("spot_check") or {}
        byid = {f.get("id"): f for f in allf}
        rows = [["Item", "Do this", "You should see"]]
        for i in spot.get("findings", []):
            f = byid.get(i, {})
            rows.append([tt(i), tt("; ".join("%d. %s" % (k + 1, s) for k, s in enumerate((f.get("steps") or [])[:3]))), tt(f.get("actual"))])
        for cid in spot.get("passes", []):
            rows.append([tt(cid), "Open the workbook, Test Cases tab, find this ID and read the Actual column. Repeat the steps once.", "The Pass result and the Actual text match what you see"])
        S.append(tbl(rows, [26 * mm, 90 * mm, 58 * mm]) if len(rows) > 1 else P("Nothing to spot-check yet."))
        S.append(P("If a spot-check fails, tell us and the area is re-run.", SM))
        S.append(PageBreak())

    # ---- verdict page
    S += [P("1. Verdict", H1), callout("<b>%s</b>  %s" % (tt(verdict), tt("; ".join(D.get("verdict_reasons") or []) or "No blocking rule fired.")),
                                       "#FDECEA" if verdict == "NOT READY" else "#FFF6DB", VERDC.get(verdict, SEC)), Spacer(1, 6)]
    if not_assessed:
        S.append(P(tt(not_assessed), SM))
    S += [tiles([("Critical", tiles_o.get("critical", 0), SEVC["critical"]), ("High", tiles_o.get("high", 0), SEVC["high"]), ("Medium", tiles_o.get("medium", 0), SEVC["medium"]),
                 ("Low", tiles_o.get("low", 0), SEVC["low"]), ("Score / grade", "%s  %s" % (sc.get("value", "-"), sc.get("grade", "-")), TXT)]),
          Spacer(1, 3), P(tt("Open confirmed defects only. " + (sc.get("formula") or "")), SM), P("Top risks and fix order", H2)]
    fo = [["When", "Findings"]]
    for label, sev in FIX_ORDER:
        ids = [f.get("id") for f in open_conf if f.get("severity") == sev]
        fo.append([label, tt(", ".join(ids) or "none")])
    S += [tbl(fo, [30 * mm, 144 * mm])]
    S += [P("Counts", H2), tbl([["Item", "Count"]] + [[tt(k.replace("_", " ").capitalize()), tt(v)] for k, v in (D.get("counts") or {}).items()], [100 * mm, 74 * mm]), PageBreak()]

    # ---- readiness and coverage
    S += [P("2. Test environment and coverage", H1)]
    inputs_rows = [["Item", "Status", "Note"]] + [[tt(x.get("item")), tt(x.get("status")), tt(x.get("note"))] for x in (cov.get("readiness") or [])]
    S.append(tbl(inputs_rows, [60 * mm, 28 * mm, 86 * mm]) if len(inputs_rows) > 1 else P("Environment class: %s." % tt(proj["env_class"] or "not recorded")))
    cs = D.get("case_results") or {}
    S += [P("Coverage", H2), tbl([["Measure", "Result"],
                                  ["P0 cases", tt("%s of %s tested, %s failed" % (p0.get("tested", "?"), p0.get("total", "?"), p0.get("failed", "?")))],
                                  ["P1 cases", tt("%s of %s tested" % (p1.get("tested", "?"), p1.get("total", "?")))],
                                  ["All cases by status", tt(", ".join("%s %s" % (k, v) for k, v in cs.items()) or "-")]], [60 * mm, 114 * mm])]
    if skipped:
        S += [P("Skipped because of missing input", H2), tbl([["Type", "Reason", "What unlocks it", "Who"]] +
              [[tt(x.get("type")), tt(x.get("reason")), tt(x.get("unlocks")), tt(x.get("who"))] for x in skipped], [44 * mm, 30 * mm, 60 * mm, 40 * mm])]
    flow_cov = D.get("flow_coverage") or []
    if flow_cov:
        fc_rows = [["Flow", "Pri", "Cases", "E2E", "Transitions", "Run", "Pass", "Fail", "Blocked"]]
        for x in flow_cov:
            st_col = "#B42318" if x.get("not_assessed") else TXT
            fc_rows.append([
                Paragraph('<font color="%s">%s %s</font>' % (st_col, tt(x.get("flow_id")), tt(x.get("name"))), CELL),
                tt(x.get("priority")), x.get("cases", 0), x.get("e2e", 0),
                "%d/%d" % (x.get("transitions_covered", 0), x.get("transitions_total", 0)),
                x.get("run", 0), x.get("passed", 0), x.get("failed", 0), x.get("planned_blocked", 0),
            ])
        S += [P("Major flow coverage", H2), tbl(fc_rows, [56 * mm, 10 * mm, 13 * mm, 11 * mm, 22 * mm, 12 * mm, 13 * mm, 13 * mm, 24 * mm])]
        if D.get("not_assessed_flows"):
            S.append(callout("<b>Not assessed flows (0 run cases):</b> " + tt("; ".join(D["not_assessed_flows"])), "#FDECEA", "#B42318"))
    S.append(PageBreak())

    # ---- scorecard
    S += [P("3. Scorecard by testing type", H1)]
    stc = {"Pass": "#1C8A6A", "Warn": "#9A7400", "Fail": "#B42318", "Not tested": MUTED}
    sr = [["Type", "Result", "Open Critical", "High", "Medium", "Low"]]
    for x in D.get("scorecard_by_type") or []:
        c = x.get("confirmed_open") or {}
        sr.append([tt(x.get("type")), Paragraph('<font color="%s"><b>%s</b></font>' % (stc.get(x.get("status"), TXT), tt(x.get("status"))), CELL), c.get("critical", 0), c.get("high", 0), c.get("medium", 0), c.get("low", 0)])
    S += [tbl(sr, [56 * mm, 28 * mm, 28 * mm, 20 * mm, 22 * mm, 20 * mm]) if len(sr) > 1 else P("No types recorded."), PageBreak()]

    # ---- findings at a glance
    S += [P("4. Findings at a glance (open, confirmed)", H1)]
    gl = [["ID", "Severity", "Title", "Where", "Area"]] + [[tt(f.get("id")), chip(f.get("severity")), tt(f.get("title")), tt(where_text(f)), tt(f.get("area"))] for f in open_conf[:25]]
    S += [tbl(gl, [24 * mm, 17 * mm, 62 * mm, 47 * mm, 24 * mm]) if len(gl) > 1 else P("No open confirmed defects."),
          P("Top 25 shown. All findings are in the workbook and the developer pack." if len(open_conf) > 25 else "", SM)]
    mlow = [f for f in open_conf if a.detail != "all" and f.get("severity") in ("medium", "low")]
    if mlow:
        S += [P("Medium and Low: what to fix", H2), tbl([["ID", "Fix"]] + [[tt(f.get("id")), tt(f.get("fix"))] for f in mlow], [28 * mm, 146 * mm])]
    S.append(PageBreak())

    # ---- cards
    detail = [f for f in open_conf if a.detail == "all" or f.get("severity") in ("critical", "high")]
    S += [P("5. Finding details", H1), P("One card per root cause: exact steps, expected and actual result, evidence, how often it reproduced, and the fix. Every finding on a card was reproduced and then re-checked by a separate verifier.", SM)]
    S += [card(f) for f in detail] if detail else [P("No Critical or High findings.")]

    # ---- appendices
    S += [PageBreak(), P("6. Appendices", H1)]
    S += [P("A. Inferred findings (not counted in the score)", H2)]
    S += [tbl([["ID", "Severity", "Title", "Why not confirmed"]] + [[tt(f.get("id")), chip(f.get("severity")), tt(f.get("title")), tt(f.get("verification") or "needs a device, deployed config or a person")] for f in inferred], [24 * mm, 17 * mm, 72 * mm, 61 * mm])] if inferred else [P("None.")]
    S += [P("B. Intermittent findings (decision needed)", H2)]
    S += [tbl([["ID", "Severity", "Title", "Reproduced"]] + [[tt(f.get("id")), chip(f.get("severity")), tt(f.get("title")), tt("%s of %s" % ((f.get("repro") or {}).get("passes", "?"), (f.get("repro") or {}).get("attempts", "?")))] for f in interm], [24 * mm, 17 * mm, 99 * mm, 34 * mm])] if interm else [P("None.")]
    S += [P("C. Not tested and why", H2)]
    nt = []
    for x in cov.get("not_tested") or []:
        nt.append([tt(x if isinstance(x, str) else x.get("item")), tt("" if isinstance(x, str) else (x.get("reason") or ""))])
    S += [tbl([["Item", "Reason / who can unblock"]] + nt, [100 * mm, 74 * mm])] if nt else [P("Nothing recorded as not tested.")]
    if envfaults:
        S += [P("D. Environment faults (kept out of the score)", H2), tbl([["ID", "Title"]] + [[tt(f.get("id")), tt(f.get("title"))] for f in envfaults], [28 * mm, 146 * mm])]
    if not a.client_safe:
        res = D.get("residual_state") or []
        S += [P("E. Residual test data left in the target", H2)]
        S += [tbl([["Method", "URL", "Created", "Undo"]] + [[tt(r.get("method")), tt(r.get("url")), tt(r.get("created_id")), tt(r.get("undo"))] for r in res], [18 * mm, 80 * mm, 30 * mm, 46 * mm])] if res else [P("None recorded.")]
        S += [P("F. Production contacted", H2), P("Requests to live hosts: %s. %s" % (tt(n_ledger.get("production_contacted", "?")), "Listed in the run ledger." if n_ledger.get("production_contacted") else "None."))]
        S += [P("G. Decisions and assumptions", H2)]
        S += [tbl([["No.", "Question", "Default used"]] + [["D%d" % (i + 1), tt(f.get("title")), tt(f.get("assumption") or "behaviour seen in the product")] for i, f in enumerate(questions)], [14 * mm, 100 * mm, 60 * mm])] if questions else [P("None.")]
    S += [P("Limits of this report", H2)] + [P(tt(x)) for x in LIMITS]
    if T.bad_chars:
        S.append(P(tt("%d character(s) could not be drawn in this PDF and are shown as [?]. The original text is in the findings CSV." % sum(T.bad_chars.values())), SM))
    doc.build(S)
    return missing_evidence


def build_xlsx(a, M, D, proj, T, root):
    try:
        from openpyxl import Workbook
        from openpyxl.drawing.image import Image as XI
        from openpyxl.formatting.rule import CellIsRule
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter as L
        from openpyxl.worksheet.datavalidation import DataValidation
    except ImportError as e:
        die("workbook needs openpyxl and Pillow: %s" % e)
    thin = Side(style="thin", color=LINE.lstrip("#")); BD = Border(left=thin, right=thin, top=thin, bottom=thin)
    HF = Font(name="Arial", bold=True, color="FFFFFF", size=10); BF = Font(name="Arial", size=10)
    clean = T.clean
    wb = Workbook(); wsS = wb.active; wsS.title = "Summary"

    def sheet(name, headers, rows, widths):
        ws = wb.create_sheet(name); ws.append(headers)
        for r in rows:
            ws.append([clean(c) if isinstance(c, str) else c for c in r])
        for c in ws[1]:
            c.font = HF; c.fill = PatternFill("solid", fgColor=PRI.lstrip("#")); c.alignment = Alignment(wrap_text=True, vertical="center"); c.border = BD
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.font = BF; c.alignment = Alignment(wrap_text=True, vertical="top"); c.border = BD
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[L(i)].width = w
        ws.freeze_panes = "B2"; ws.row_dimensions[1].height = 30; ws.auto_filter.ref = ws.dimensions
        return ws

    live = [f for f in M.get("findings", []) if f.get("status") != "dropped"]
    conf = sorted([f for f in live if f.get("status") == "confirmed" and f.get("classification", "product_defect") == "product_defect"],
                  key=lambda f: (SEVS.index(f.get("severity", "low")), f.get("id", "")))
    # Bugs
    rows = []
    for f in conf:
        r = f.get("repro") or {}
        rows.append([f.get("id"), sev_word(f.get("severity")), f.get("area"), f.get("title"), "\n".join("%d. %s" % (i + 1, s) for i, s in enumerate(f.get("steps", []))),
                     f.get("impact") or "", f.get("fix"), "Confirmed", "%s/%s" % (r.get("passes", "?"), r.get("attempts", "?")), f.get("type"),
                     "\n".join(e.get("path", "") for e in f.get("evidence", [])), status_label(f), "", "Not retested", f.get("simple_explanation") or "", "", ""])
    wsb = sheet("Bugs", ["Bug ID", "Severity", "Module", "What is wrong", "How to reproduce", "Impact", "Root cause / fix hint", "Label", "Reproduced (k/n)", "Type", "Evidence files",
                         "Status", "Developer / date fixed", "Retest result", "In simple words", "Screenshot", "Video"], rows, [12, 11, 14, 34, 40, 30, 34, 12, 12, 18, 30, 16, 18, 16, 48, 40, 16])
    for i, f in enumerate(conf, 2):
        sev = f.get("severity", "low"); wsb.cell(i, 2).font = Font(name="Arial", bold=True, color=SEVC.get(sev, MUTED).lstrip("#"))
        shots = evidence_of(f, "screenshot", root); vids = evidence_of(f, "video", root)
        wsb.row_dimensions[i].height = 130 if shots and shots[0][1] else 60
        if shots and shots[0][1]:
            try:
                im = XI(shots[0][1]); ratio = im.height / im.width; im.width = 280; im.height = int(280 * ratio); wsb.add_image(im, "P%d" % i)
            except Exception:
                pass
        if vids:
            c = wsb.cell(i, 17); c.value = "Play recording"; c.hyperlink = vids[0][0].get("path"); c.font = Font(name="Arial", size=10, color="0563C1", underline="single")
    dv = DataValidation(type="list", formula1='"Open,Fixed (dev says),Confirmed fixed,Reopened,Won\'t fix"', allow_blank=True); wsb.add_data_validation(dv); dv.add("L2:L500")
    # Test cases
    cases = {}
    if a.cases and os.path.exists(a.cases):
        for r in csv.DictReader(open(a.cases, encoding="utf-8")):
            cases[r.get("case_id") or r.get("id")] = r
    results = {r.get("case_id"): r for r in M.get("results", [])}
    names = {"pass": "Pass", "fail": "Fail", "blocked": "Blocked", "not_run": "Not run"}
    tr = []
    for cid in sorted(set(cases) | set(results)):
        c = cases.get(cid, {}); r = results.get(cid, {})
        tr.append([cid, c.get("module"), c.get("sub_module"), c.get("role"), c.get("title"), c.get("preconditions"), c.get("steps"), c.get("test_data"), c.get("expected"), c.get("priority"),
                   c.get("type_no"), names.get(r.get("status") or c.get("status") or "not_run", str(r.get("status") or "").replace("_", " ").capitalize()), r.get("actual"), r.get("finding_id"),
                   (r.get("ts") or "")[:10], "", r.get("tester")])
    wst = sheet("Test Cases", ["ID", "Module", "Sub-module", "Role", "Title", "Preconditions", "Steps", "Test data", "Expected", "Priority", "Type", "Status", "Actual", "Bug ID", "Last run", "Code review", "Tester"],
                tr, [14, 11, 12, 11, 34, 24, 30, 16, 24, 9, 9, 10, 30, 12, 12, 24, 12])
    for k, fill, fc in (("Pass", "D9F2E7", "0F6B4F"), ("Fail", "FDECEA", "B42318"), ("Blocked", "FFF6DB", "9A7400"), ("Not run", "EFEFEF", "737373")):
        wst.conditional_formatting.add("L2:L5000", CellIsRule(operator="equal", formula=['"%s"' % k], fill=PatternFill("solid", bgColor=fill, fgColor=fill), font=Font(name="Arial", color=fc, bold=True)))
    # Coverage / not tested / auto runs
    cov = D.get("coverage") or {}
    sheet("Coverage", ["Measure", "Total", "Tested", "Failed"], [["P0 cases", (cov.get("p0") or {}).get("total"), (cov.get("p0") or {}).get("tested"), (cov.get("p0") or {}).get("failed")],
                                                                    ["P1 cases", (cov.get("p1") or {}).get("total"), (cov.get("p1") or {}).get("tested"), ""]], [20, 10, 10, 10])
    if D.get("flow_coverage"):
        sheet("Flow Coverage", ["Flow ID", "Name", "Priority", "Cases", "E2E", "Transitions", "Run", "Passed", "Failed", "Planned Blocked", "Not Assessed", "Unblock Ask"],
              [[x.get("flow_id"), x.get("name"), x.get("priority"), x.get("cases", 0), x.get("e2e", 0),
                "%d/%d" % (x.get("transitions_covered", 0), x.get("transitions_total", 0)),
                x.get("run", 0), x.get("passed", 0), x.get("failed", 0), x.get("planned_blocked", 0),
                "Yes" if x.get("not_assessed") else "No", x.get("unblock_ask") or ""] for x in D["flow_coverage"]],
              [10, 32, 9, 8, 8, 12, 8, 8, 8, 14, 12, 36])
    if cov.get("performance"):
        sheet("Performance Results", ["Flow", "Endpoint", "Load", "Median", "p95", "Error rate", "Result", "Note"], [list(map(str, p)) if isinstance(p, list) else [p.get(k, "") for k in ("flow", "endpoint", "load", "median", "p95", "error_rate", "result", "note")] for p in cov["performance"]], [16, 22, 20, 10, 10, 10, 10, 34])
    nt = [[x if isinstance(x, str) else x.get("item"), "Not tested", "" if isinstance(x, str) else x.get("reason", ""), "", "", ""] for x in cov.get("not_tested") or []]
    nt += [[x.get("type"), "Skipped", x.get("reason"), x.get("unlocks"), x.get("who"), x.get("simple") or ""] for x in D.get("skipped_inputs") or []]
    nt += [[f.get("id") + " " + (f.get("title") or ""), "Inferred", f.get("verification") or "", "", "", f.get("simple_explanation") or ""] for f in live if f.get("status") == "inferred"]
    sheet("Not Tested and Notes", ["Item", "Type", "Reason", "What is needed", "Owner", "In simple words"], nt, [40, 12, 30, 30, 12, 60])
    sheet("Auto Runs", ["Run ID", "Verdict", "Score", "Confirmed open", "Cases (pass/fail/blocked)", "Build"],
          [[", ".join(D.get("run_ids") or []), D.get("verdict"), (D.get("score") or {}).get("value"), (D.get("counts") or {}).get("confirmed_open"),
            "%s/%s/%s" % tuple((D.get("case_results") or {}).get(k, 0) for k in ("pass", "fail", "blocked")), ""]], [18, 18, 8, 14, 24, 14])
    # Summary with formulas (same as the approved sample)
    ws = wsS; ws.sheet_view.showGridLines = False
    ws["A1"] = clean("%s - QA Test Report" % (a.product or proj["name"] or "Product")); ws["A1"].font = Font(name="Arial", bold=True, size=16, color=PRI.lstrip("#"))
    ws["A2"] = clean("Run %s  |  Environment class %s  |  Prepared by Abould" % (", ".join(D.get("run_ids") or []), proj["env_class"] or "-")); ws["A2"].font = Font(name="Arial", size=9, color=MUTED.lstrip("#"))

    def hdr(r, t):
        ws.cell(r, 1, t).font = HF
        for col in range(1, 5):
            ws.cell(r, col).fill = PatternFill("solid", fgColor=PRI.lstrip("#"))

    def row(r, label, formula, note="", color=None, bold=False):
        a_, b_, n_ = ws.cell(r, 1, label), ws.cell(r, 2, formula), ws.cell(r, 3, note)
        for x in (a_, b_, n_):
            x.font = Font(name="Arial", size=10, bold=bold); x.border = BD
        if color:
            b_.font = Font(name="Arial", size=10, bold=True, color=color.lstrip("#"))
        b_.alignment = Alignment(horizontal="center"); n_.alignment = Alignment(wrap_text=True)
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=4)
    hdr(4, "Verdict (computed from the Bugs and Test Cases tabs)")
    row(5, "Verdict", '=IF(OR(B9>0,B12>0),"NOT READY",IF(B10>0,"READY WITH CONDITIONS","READY"))', "NOT READY when a Critical is open or a P0 case failed. The PDF verdict also applies coverage and area rules: the PDF wins.", None, True)
    row(6, "Score (0-100)", "=MAX(0,100-20*B9-8*B10-3*B11-1*B13)", "100 minus 20/8/3/1 per open Critical/High/Medium/Low. The per-area cap is applied in the PDF, not here.")
    row(7, "Grade", '=IF(B6>=90,IF(B9>0,"D","A"),IF(B6>=80,IF(B9>0,"D","B"),IF(B6>=70,IF(B9>0,"D","C"),IF(B6>=60,"D","F"))))', "Any open Critical caps the grade at D.")
    hdr(8, "Open confirmed bugs")
    for r_, w_, col in ((9, "Critical", SEVC["critical"]), (10, "High", SEVC["high"]), (11, "Medium", SEVC["medium"]), (13, "Low", SEVC["low"])):
        row(r_, w_, '=COUNTIFS(Bugs!B:B,"%s",Bugs!L:L,"Open")' % w_, "", col)
    row(12, "P0 cases failed", "=COUNTIFS('Test Cases'!J:J,\"P0\",'Test Cases'!L:L,\"Fail\")", "Any P0 failure means NOT READY.")
    hdr(15, "Test cases")
    row(16, "Total cases", "=COUNTA('Test Cases'!A:A)-1")
    for r_, w_, col in ((17, "Pass", "#0F6B4F"), (18, "Fail", "#B42318"), (19, "Blocked", "#9A7400"), (20, "Not run", None)):
        row(r_, w_, "=COUNTIF('Test Cases'!L:L,\"%s\")" % w_, "", col)
    row(21, "Pass rate (of cases run)", "=IFERROR(B17/(B17+B18),0)", "Pass divided by pass plus fail."); ws["B21"].number_format = "0%"
    hdr(23, "Bugs by status")
    for r_, w_ in ((24, "Open"), (25, "Fixed (dev says)"), (26, "Confirmed fixed"), (27, "Reopened")):
        row(r_, w_, '=COUNTIF(Bugs!L:L,"%s")' % w_)
    ws.column_dimensions["A"].width = 34; ws.column_dimensions["B"].width = 22; ws.column_dimensions["C"].width = 40; ws.column_dimensions["D"].width = 30
    wb._sheets = [wb["Summary"]] + [s for s in wb._sheets if s.title != "Summary"]
    wb.save(a.xlsx)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--merged", required=True); ap.add_argument("--data", required=True)
    ap.add_argument("--project"); ap.add_argument("--cases"); ap.add_argument("--evidence-root")
    ap.add_argument("--out"); ap.add_argument("--xlsx"); ap.add_argument("--client-safe", action="store_true")
    ap.add_argument("--detail", choices=("ch", "all"), default="ch"); ap.add_argument("--client", default=""); ap.add_argument("--product", default="")
    ap.add_argument("--logo"); ap.add_argument("--date"); ap.add_argument("--keep-email-domain", action="append", default=[])
    ap.add_argument("--allow-masked", action="store_true"); ap.add_argument("--strict", action="store_true")
    a = ap.parse_args(argv)
    if os.environ.get("QA_GATE_OK") != "1" and (a.cases or a.merged):
        import subprocess as _sp
        g = _sp.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "qa_stopgate.py"), "--qa", os.path.dirname(os.path.abspath(a.cases or a.merged)), "--pre-finish"], capture_output=True, text=True)
        if g.returncode not in (0, 10):
            print("Refused: the stop gate says work remains. Run qa_runner.py finish after qa_stopgate.py prints DONE.\n" + g.stdout[-800:], file=sys.stderr)
            return 11
    try:
        import reportlab  # noqa
    except ImportError:
        die("reportlab is required: pip install reportlab (add --break-system-packages on some systems)")
    M = load_json(a.merged, "merged file"); D = load_json(a.data, "report data")
    proj = read_project(a.project)
    root = a.evidence_root or os.path.dirname(os.path.abspath(a.merged))
    if not a.out:
        nm = re.sub(r"[^A-Za-z0-9._-]+", "_", "%s_%s_QA_Report" % (a.client or proj["client"] or "Client", a.product or proj["name"] or "Product"))
        a.out = os.path.join(root, nm + ".pdf")
    T = Text(a.keep_email_domain + ["example.test", "example.com"], a.allow_masked)
    # scrub gate on the raw data first, so a hit blocks delivery before any file is written
    probe = Text(a.keep_email_domain + ["example.test", "example.com"], True)
    probe.clean(json.dumps([M, D], ensure_ascii=False))
    if sum(probe.sc.counts.values()) and not a.allow_masked:
        print("BLOCKED by scrub: %s. Fix the source data (qa/findings) or run scripts/scrub.py, then rebuild. Use --allow-masked to produce a masked PDF." %
              ", ".join("%s x%d" % kv for kv in sorted(probe.sc.counts.items())), file=sys.stderr)
        return 4
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    missing = build_pdf(a, M, D, proj, T, root)
    print("wrote %s" % a.out)
    if a.xlsx:
        build_xlsx(a, M, D, proj, T, root)
        print("wrote %s" % a.xlsx)
    rc = 0
    if missing:
        print("evidence not found: %s" % ", ".join(sorted(set(str(m) for m in missing))), file=sys.stderr)
        if a.strict:
            rc = 5
    if T.bad_chars:
        print("characters not drawn: %s" % "".join(sorted(T.bad_chars)), file=sys.stderr)
        if a.strict and rc == 0:
            rc = 6
    return rc


if __name__ == "__main__":
    sys.exit(main())
