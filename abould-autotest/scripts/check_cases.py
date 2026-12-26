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

Flow-based rules (v2.10, references/12-flow-based-case-design.md). Optional case columns: flow_ref, case_kind
(e2e|transition|decision|boundary|negative|crossrole|money|recon|notification|state_view|ui), transition ("from>to"),
env_need, blocked_reason, unblock_ask, assumption. `--cases` may be given more than once (files are merged).
Money arithmetic & case-review checks:
  * `--verify-money` (also on automatically with `--flows`): recalculates explicit arithmetic equations (`a x b + c = total`)
    and labeled split invariants (`subtotal + tax = total`, `commission + share = subtotal`, and single-rate tax/commission)
    with Decimal ROUND_HALF_UP; any cent mismatch is an error.
  * `--case-review PATH`: checks qa/case-review.md answers all 12 self-review questions (min 15 chars, no TBD/TODO).
Always on (warnings; errors with --strict-lint):
  * title equals steps, empty steps
  * generic oracle ("meets the standard for this check", "matches the product rules", "positive: ... negative: ...")
  * P0/P1 expected with no observable token (no number, no quoted text, fewer than 4 words)
  * P0/P1 case without test_data or without preconditions
  * money case (title/steps/module mention pay, price, fee, commission, refund, payout, wallet, tax, ...) whose expected has no number
  * status blocked without a valid blocked_reason and an unblock_ask (error whenever those columns exist)
With --flows qa/flows.csv (columns: flow_id,name,kind,priority,actors,states,transitions,money,needs_write,assumptions,source),
these are ERRORS:
  * a P0/P1 flow has no case_kind=e2e case
  * a transition listed in a flow ("a>b;b>c") has no case with that transition; "!a>b" (invalid transition) needs a negative case
  * a case flow_ref points to a flow that does not exist; cases.csv has no flow_ref column
  * a case of a money flow (money=yes) of kind money/decision/boundary/recon/e2e has no number with 2 decimals or % in expected,
    or has no digit in test_data
  * a flow marked money=yes or kind=money has no decision/boundary case
It prints the major-flow coverage table (flow, cases, e2e, transitions covered, runnable, planned-blocked).
"""
import argparse, csv, hashlib, json, re, sys, collections
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

VAGUE = re.compile(r"^\s*(it\s+)?(works?|ok|okay|fine|correct(ly)?|as expected|success(ful)?|good|no error)\.?\s*$", re.I)
NEG = re.compile(r"(?i)negative|invalid|denied|without|unauthori[sz]ed|forbidden|wrong|empty|missing|reject|cannot|expired")
ID_RX = re.compile(r"^[A-Z0-9]{2,8}-[A-Z0-9]{2,8}-[0-9]{3,4}$")
GENERIC = re.compile(r"(?i)^(meets the standard for this check|matches the product rules( for this check)?|(works )?as the product rules say|page shows what the product rules say|"
                     r"positive:.*negative:.*|works as the product rules say|behaves as designed|is correct|no issues?|all good)\.?$")
MONEY_KW = re.compile(r"(?i)\b(pay(s|ment|ments|ed|out|outs)?|price|pricing|fee|fees|commission|refund(s|ed)?|wallet|withdraw(al)?|balance|earnings?|tax(es)?|invoice|receipt|charge[sd]?|checkout|escrow|split|rate|subtotal|total)\b")
NUM_MONEY = re.compile(r"\d+\.\d{2}|\d+(\.\d+)?\s?%")
BLOCK_CODES = {"needs_code", "needs_build", "needs_backend", "needs_url", "needs_creds", "needs_device", "needs_prd", "needs_go_ahead", "env_fault", "time_gated", "other"}
FLOW_MONEY_KINDS = {"money", "decision", "boundary", "recon", "e2e"}
OBS = re.compile(r"(?i)\d|['\"\u2018\u201c]|\b(4\d\d|5\d\d|2\d\d)\b")
EQ_RX = re.compile(r"(?<![A-Za-z0-9_.])(\d+(?:\.\d+)?(?:\s*(?:h|hr|hrs|hours?))?(?:\s*[x\u00d7*+\-]\s*\d+(?:\.\d+)?(?:\s*(?:h|hr|hrs|hours?))?)+)\s*=\s*(-?\d+\.\d{2})(?!\d)")
CENT = Decimal("0.01")


def _q2(val):
    return val.quantize(CENT, rounding=ROUND_HALF_UP)


def _eval_arith(expr):
    """Evaluate a simple + - * x expression with Decimal precedence."""
    cleaned = re.sub(r"(?i)\b(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hours?)\b", r"\1", expr)
    tokens = re.findall(r"\d+(?:\.\d+)?|[+\-*x\u00d7]", cleaned)
    if not tokens or "".join(tokens) != re.sub(r"\s+", "", cleaned):
        return None
    try:
        vals, ops = [Decimal(tokens[0])], []
        for i in range(1, len(tokens), 2):
            if i + 1 >= len(tokens):
                return None
            op, rhs = tokens[i], Decimal(tokens[i + 1])
            if op in ("*", "x", "\u00d7"):
                vals[-1] = vals[-1] * rhs
            elif op in ("+", "-"):
                ops.append(op); vals.append(rhs)
            else:
                return None
    except (InvalidOperation, IndexError):
        return None
    if not ops and len(vals) == 1 and not any(op in expr for op in ("*", "x", "\u00d7")):
        return None
    total = vals[0]
    for op, rhs in zip(ops, vals[1:]):
        total = total + rhs if op == "+" else total - rhs
    return total


def _first_money_label(text, pattern):
    hits = re.findall(pattern, text)
    if len(hits) != 1:
        return None
    try:
        return Decimal(hits[0])
    except InvalidOperation:
        return None


def verify_money_math(cases, errors):
    """Recalculate explicit money equations and subtotal/tax/total/commission/share invariants."""
    for c in cases:
        cid = c.get("case_id", "?")
        for field_name in ("test_data", "expected"):
            raw = c.get(field_name) or ""
            for m in EQ_RX.finditer(raw):
                prefix = raw[max(0, m.start() - 12):m.start()].lower()
                if re.search(r"\b(never|not)\s*$", prefix):
                    continue
                lhs = _eval_arith(m.group(1))
                if lhs is None:
                    continue
                expected_rhs = Decimal(m.group(2))
                if _q2(lhs) != expected_rhs:
                    errors.append("%s: money math mismatch in %s: %r computes to %s, wrote %s"
                                  % (cid, field_name, m.group(1).strip(), _q2(lhs), expected_rhs))
        exp = (c.get("expected") or "")
        pos_exp = re.split(r"(?i)\b(?:never|instead\s+of|known\s+defect)\b", exp, maxsplit=1)[0]
        sub = _first_money_label(pos_exp, r"(?i)\bsubtotal\s*(?:\([^)]*\)\s*)?(?:is|=|:)?\s*(\d+\.\d{2})\b")
        tax = _first_money_label(pos_exp, r"(?i)(?<!before\s)(?<!on\s)\btax\s*(?:\([^)]*\)\s*)?(?:is|=|:)?\s*(\d+\.\d{2})\b")
        tot = _first_money_label(pos_exp, r"(?i)\btotal\s*(?:\([^)]*\)\s*)?(?:is|=|:)?\s*(\d+\.\d{2})\b")
        comm = _first_money_label(pos_exp, r"(?i)\bcommission\s*(?:\([^)]*\)\s*)?(?:is|=|:)?\s*(\d+\.\d{2})\b")
        share = _first_money_label(pos_exp, r"(?i)\b(?:provider\s+)?share\s*(?:\([^)]*\)\s*)?(?:is|=|:)?\s*(\d+\.\d{2})\b")
        if sub is not None and tax is not None and tot is not None and sub + tax != tot:
            errors.append("%s: money invariant I1 mismatch: subtotal %s + tax %s = %s, wrote total %s"
                          % (cid, sub, tax, sub + tax, tot))
        if sub is not None and comm is not None and share is not None and comm + share != sub:
            errors.append("%s: money invariant I2 mismatch: commission %s + share %s = %s, wrote subtotal %s"
                          % (cid, comm, share, comm + share, sub))
        combined = (c.get("test_data") or "") + " ; " + pos_exp
        tax_rates = set(re.findall(r"(?i)\btax(?:\s+rate)?\s*\(?(\d+(?:\.\d+)?)\s*(?:%|percent)\b", combined))
        if sub is not None and tax is not None and len(tax_rates) == 1:
            calc_tax = _q2(sub * Decimal(next(iter(tax_rates))) / Decimal("100"))
            if calc_tax != tax:
                errors.append("%s: tax rate math mismatch: %s%% of %s = %s, wrote tax %s"
                              % (cid, next(iter(tax_rates)), sub, calc_tax, tax))
        comm_rates = set(re.findall(r"(?i)\bcommission(?:\s+rate)?\s*\(?(\d+(?:\.\d+)?)\s*(?:%|percent)\b", combined))
        if sub is not None and comm is not None and len(comm_rates) == 1:
            calc_comm = _q2(sub * Decimal(next(iter(comm_rates))) / Decimal("100"))
            if calc_comm != comm:
                errors.append("%s: commission rate math mismatch: %s%% of %s = %s, wrote commission %s"
                              % (cid, next(iter(comm_rates)), sub, calc_comm, comm))
        chg = _first_money_label(pos_exp, r"(?i)\bcharged\s*(?:is|=|:)?\s*(\d+\.\d{2})\b")
        ref = _first_money_label(pos_exp, r"(?i)\brefunded\s*(?:is|=|:)?\s*(\d+\.\d{2})\b")
        kept = _first_money_label(pos_exp, r"(?i)\bkept\s*(?:is|=|:)?\s*(\d+\.\d{2})\b")
        prov = _first_money_label(pos_exp, r"(?i)\bprovider\s*(?:is|=|:)?\s*(\d+\.\d{2})\b")
        if chg is not None and ref is not None and kept is not None and chg - ref != kept:
            errors.append("%s: ledger invariant mismatch: charged %s - refunded %s = %s, wrote kept %s"
                          % (cid, chg, ref, chg - ref, kept))
        if kept is not None and comm is not None and prov is not None and tax is not None and comm + prov + tax != kept:
            errors.append("%s: ledger split mismatch: commission %s + provider %s + tax %s = %s, wrote kept %s"
                          % (cid, comm, prov, tax, comm + prov + tax, kept))


def check_case_review(path, errors):
    """Verify qa/case-review.md exists and has substantive answers for questions 1..12."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    blocks = {}
    cur = None
    for line in text.splitlines():
        m = re.match(r"^\s*(?:#{1,4}\s*)?(?:Q\s*)?(\d{1,2})\s*[.):\-]\s*(.*)$", line)
        if m and 1 <= int(m.group(1)) <= 12:
            cur = int(m.group(1))
            blocks.setdefault(cur, [])
            if m.group(2).strip():
                blocks[cur].append(m.group(2).strip())
        elif cur is not None and line.strip():
            blocks[cur].append(line.strip())
    for qno in range(1, 13):
        if qno not in blocks:
            errors.append("case-review.md: missing self-review question %d (1..12 required)" % qno)
            continue
        ans = " ".join(blocks[qno]).strip()
        if len(ans) < 15 or re.search(r"(?i)^(tbd|todo|n/?a|pending|none|\.+)$", ans):
            errors.append("case-review.md: question %d has an empty or placeholder answer" % qno)


def rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def split(v):
    return [x.strip() for x in re.split(r"[;,|]", v or "") if x.strip()]


def case_lint(cases, bad):
    """Generic quality lint (warnings, or errors with --strict-lint). Returns counters."""
    n = collections.Counter()
    for c in cases:
        cid = c.get("case_id", "?")
        title, steps = (c.get("title") or "").strip(), (c.get("steps") or "").strip()
        exp, pri = (c.get("expected") or "").strip(), (c.get("priority") or "").strip()
        if not steps:
            bad("%s: empty steps" % cid); n["empty_steps"] += 1
        elif title.lower() == steps.lower():
            bad("%s: title equals steps (write numbered steps with exact data)" % cid); n["title_equals_steps"] += 1
        if exp and GENERIC.match(exp):
            bad("%s: generic oracle %r (state the exact value, text, status or number the tester must see)" % (cid, exp[:50])); n["generic_oracle"] += 1
        elif exp and pri in ("P0", "P1") and not OBS.search(exp) and len(exp.split()) < 4:
            bad("%s: expected %r has no observable token (a number, a quoted text, or at least 4 words)" % (cid, exp[:40])); n["unobservable"] += 1
        if pri in ("P0", "P1"):
            if not (c.get("test_data") or "").strip():
                bad("%s: P0/P1 case has no test_data (exact values)" % cid); n["no_test_data"] += 1
            if not (c.get("preconditions") or "").strip():
                bad("%s: P0/P1 case has no preconditions (account, state, balance)" % cid); n["no_preconditions"] += 1
        blob = " ".join((c.get(k) or "") for k in ("module", "sub_module", "title", "steps"))
        kind = (c.get("case_kind") or "").strip()
        if MONEY_KW.search(blob) and (not kind or kind in ("money", "decision", "recon")):
            n["money_cases"] += 1
            if exp and not NUM_MONEY.search(exp):
                bad("%s: money case without a number in expected (give amount with 2 decimals or a percent)" % cid); n["money_no_number"] += 1
    return n


def blocked_lint(cases, errors, warns):
    has_cols = bool(cases) and ("blocked_reason" in cases[0] or "unblock_ask" in cases[0])
    nb = 0
    for c in cases:
        if (c.get("status") or "").strip().lower() != "blocked":
            continue
        nb += 1
        if not has_cols:
            continue
        if (c.get("blocked_reason") or "").strip() not in BLOCK_CODES:
            errors.append("%s: blocked without a valid blocked_reason (%s)" % (c.get("case_id", "?"), "|".join(sorted(BLOCK_CODES))))
        if not (c.get("unblock_ask") or "").strip():
            errors.append("%s: blocked without unblock_ask (the exact thing the owner must give)" % c.get("case_id", "?"))
    if nb and not has_cols:
        warns.append("%d blocked cases but no blocked_reason/unblock_ask columns: add them (T8) so each blocked case names the exact owner ask" % nb)


def flow_lint(cases, flows, errors, warns):
    """Flow rules. Returns the coverage table (list of dicts)."""
    table = []
    if cases and not any("flow_ref" in c for c in cases):
        errors.append("cases file has no flow_ref column: every case must name the flow it tests (flows.csv flow_id)")
    fids = {f["flow_id"] for f in flows}
    by_flow = collections.defaultdict(list)
    for c in cases:
        for fr in split(c.get("flow_ref")):
            if fr not in fids:
                errors.append("%s: flow_ref %s not in flows.csv" % (c.get("case_id", "?"), fr))
            else:
                by_flow[fr].append(c)
    for f in flows:
        fid, cs = f["flow_id"], by_flow.get(f["flow_id"], [])
        pri = (f.get("priority") or "").strip()
        money = (f.get("money") or "").strip().lower() == "yes" or (f.get("kind") or "").strip() == "money"
        e2e = [c for c in cs if (c.get("case_kind") or "").strip() == "e2e"]
        if not e2e:
            (errors if pri in ("P0", "P1") else warns).append("flow %s (%s): no end-to-end case (case_kind=e2e)" % (fid, f.get("name", "")))
        toks = [t.strip() for t in (f.get("transitions") or "").split(";") if t.strip()]
        done = 0
        for t in toks:
            inv = t.startswith("!")
            tn = t.lstrip("!").strip()
            hit = [c for c in cs if (c.get("transition") or "").strip() == tn and (not inv or (c.get("case_kind") or "").strip() == "negative")]
            if hit: done += 1
            else: errors.append("flow %s: %s transition %s has no %scase" % (fid, "invalid" if inv else "state", tn, "negative " if inv else ""))
        if money:
            for c in cs:
                if (c.get("case_kind") or "").strip() in FLOW_MONEY_KINDS:
                    if not NUM_MONEY.search(c.get("expected") or ""):
                        errors.append("%s: money flow %s: expected has no amount with 2 decimals or percent" % (c.get("case_id", "?"), fid))
                    if not re.search(r"\d", c.get("test_data") or ""):
                        errors.append("%s: money flow %s: test_data has no numbers (price, rate, minutes, hours...)" % (c.get("case_id", "?"), fid))
            if not any((c.get("case_kind") or "").strip() in ("decision", "boundary") for c in cs):
                errors.append("flow %s: money flow has no decision-table or boundary case" % fid)
        run = [c for c in cs if (c.get("status") or "").strip().lower() != "blocked"]
        if cs and not run:
            warns.append("flow %s: every case is blocked; plan at least one runnable case (test mode, second account) or record why" % fid)
        table.append({"flow_id": fid, "name": f.get("name", ""), "priority": pri, "cases": len(cs), "e2e": len(e2e),
                      "transitions": "%d/%d" % (done, len(toks)), "runnable": len(run),
                      "planned_blocked": len(cs) - len(run)})
    return table


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", required=True, action="append"); ap.add_argument("--inventory"); ap.add_argument("--requirements")
    ap.add_argument("--flows", help="qa/flows.csv: enables the flow-based rules (errors)")
    ap.add_argument("--verify-money", action="store_true", help="recalculate explicit money equations and split invariants")
    ap.add_argument("--case-review", help="qa/case-review.md: verify all 12 lead self-review questions are answered")
    ap.add_argument("--strict-lint", action="store_true", help="make title=steps, generic oracle and missing-number lint errors")
    ap.add_argument("--max-blocked-share", type=float, default=0.25); ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        cases = [r for f in a.cases for r in rows(f)]
        flows = rows(a.flows) if a.flows else None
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
    lint_bad = (errors if a.strict_lint else warns).append
    lc = case_lint(cases, lint_bad)
    blocked_lint(cases, errors, warns)
    table = flow_lint(cases, flows, errors, warns) if flows is not None else None
    if a.verify_money or flows is not None:
        verify_money_math(cases, errors)
    if a.case_review:
        try:
            check_case_review(a.case_review, errors)
        except OSError as e:
            errors.append("case-review.md unreadable (%s)" % e)
    if flows is None and any(MONEY_KW.search((c.get("title") or "") + " " + (c.get("module") or "")) for c in cases):
        warns.append("money or booking cases exist but no --flows file: write qa/flows.csv first (references/12-flow-based-case-design.md)")
    if inv_ids is not None:
        for i in sorted(inv_ids - covered_inv): errors.append("coverage gap: inventory %s has no case" % i)
    if req_ids is not None:
        for r in sorted(req_ids - covered_req): errors.append("coverage gap: requirement %s has no case" % r)
    for r, cs in by_req.items():
        p0 = [c for c in cs if (c.get("priority") or "").strip() == "P0"]
        if p0 and not any(NEG.search(c.get("title") or "") for c in cs):
            warns.append("%s: P0 requirement has no negative case (title with negative/invalid/denied/without...)" % r)
    if cases and "status" in cases[0]:
        # blocked cases that carry a valid reason code AND an unblock_ask are planned-for-environment, not a way to reach coverage
        bl = sum(1 for c in cases if (c.get("status") or "").strip().lower() == "blocked"
                 and not ((c.get("blocked_reason") or "").strip() in BLOCK_CODES and (c.get("unblock_ask") or "").strip()))
        if bl / len(cases) > a.max_blocked_share:
            warns.append("blocked share %.0f%% above cap %.0f%%" % (100.0 * bl / len(cases), 100 * a.max_blocked_share))
    summary = {"raw_cases": len(cases), "effective_cases": effective, "duplicates": len(dups), "errors": len(errors), "warnings": len(warns),
               "inventory_covered": "%d/%d" % (len(covered_inv & inv_ids), len(inv_ids)) if inv_ids is not None else None,
               "requirements_covered": "%d/%d" % (len(covered_req & req_ids), len(req_ids)) if req_ids is not None else None,
               "lint": dict(lc), "planned_blocked": sum(1 for c in cases if (c.get("status") or "").strip().lower() == "blocked" and (c.get("unblock_ask") or "").strip())}
    if table is not None: summary["flows"] = len(table); summary["flows_without_e2e"] = sum(1 for t in table if t["e2e"] == 0)
    if a.json:
        print(json.dumps({"summary": summary, "errors": errors, "warnings": warns, "flow_coverage": table}, indent=2))
    else:
        for e in errors: print("ERROR " + e)
        for w in warns: print("WARN  " + w)
        if table:
            print("FLOW COVERAGE (flow | priority | cases | e2e | transitions | runnable | planned-blocked)")
            for t in table:
                print("  %-5s %-40s %-3s %4d %4d %7s %4d %4d" % (t["flow_id"], t["name"][:40], t["priority"], t["cases"], t["e2e"], t["transitions"], t["runnable"], t["planned_blocked"]))
        print("%s: %s" % ("FAIL" if errors else "OK", json.dumps(summary)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
