#!/usr/bin/env python3
"""form_to_project.py - turn the one-page PROJECT-FORM.txt into qa/project.yaml and list what is missing. Standard library only.

Usage:
  form_to_project.py FORM [--out qa/project.yaml] [--check-only] [--report qa/form-check.txt]

Exit codes: 0 ok (the file may still list missing items), 1 form has problems that block writing (see output),
            2 usage or unreadable file, 3 the form contains something that looks like a password or secret (nothing is written).

Rules (SKILL.md section 0 and 1a):
  * A form with a password, token, card number or live key is refused and nothing is written. Only WHERE a login is kept belongs here.
  * ENVIRONMENT decides env_class: LOCAL=E0, STAGING=E1 (needs ENVIRONMENT_CONFIRMED_BY), LIVE_PRE_LAUNCH=E2 (needs a complete
    approval block, otherwise E3), LIVE_WITH_USERS and NOT_SURE and anything else = E3. Unknown means E3.
  * Hosts: every URL host goes to allowed_hosts. On LIVE_WITH_USERS/NOT_SURE (E3) the target hosts and LIVE_URL_READ_ONLY go to
    production_hosts (read only). On E2 the approved host is NOT in production_hosts (it is approved for the listed actions only).
  * ALLOWED_ACTION lines need "what | undo"; one without an undo step is dropped and reported (SKILL.md rule 16).
  * LOAD_TEST is honoured on LOCAL and STAGING only.
  * Writes the `inputs:` block (url, code, mobile_build, prd, test_accounts, ...) used by references/11-input-modes.md.
"""
import argparse, collections, os, re, sys
from urllib.parse import urlparse

SECRETISH = [
    (re.compile(r"(?i)\b(pass(word|wd)?|pwd)\b\s*[:=]\s*\S{3,}"), "a password value"),
    (re.compile(r"(?i)\b(token|secret|api[_ -]?key|bearer)\b\s*[:=]\s*[A-Za-z0-9_\-\.]{12,}"), "a token or key value"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\."), "a JWT"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "a private key"),
    (re.compile(r"\b(sk_live|rk_live|pk_live|AKIA|ghp_|gho_|xox[bap]-|AIza)[A-Za-z0-9_\-]{8,}"), "a live key"),
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "a card-like number"),
]
KEYS = {"PROJECT_NAME", "CLIENT", "PRODUCT_TYPE", "URL", "REPO_PATH_OR_URL", "REQUIREMENTS_LINK", "ANDROID_BUILD", "IOS_BUILD",
        "ENVIRONMENT", "ENVIRONMENT_CONFIRMED_BY", "LIVE_URL_READ_ONLY", "ACCOUNT", "TEST_OTP", "PAYMENT_TEST_KEYS", "TEST_INBOX",
        "CAPTCHA", "ROLES_WITHOUT_ACCOUNT", "ALLOWED_ACTION", "NEVER_CALL", "NO_REAL_USERS_CONFIRMED", "OWNER_NAME",
        "OWNER_APPROVAL_QUOTE", "APPROVAL_DATE", "LOAD_TEST", "MARKETS", "LANGUAGES", "BROWSERS", "ANDROID_MIN", "KNOWN_PROBLEMS",
        "RUN_MODE", "USAGE_STOP_PERCENT", "MAX_PARALLEL_TESTERS",
        "AUTO_LOGIN", "LOGIN_URL", "LOGIN_STYLE", "LOGIN_USER_FIELD", "LOGIN_PASS_FIELD", "LOGIN_TOKEN_PATH", "LOGIN_USER_SELECTOR", "LOGIN_PASS_SELECTOR", "LOGIN_SUBMIT_SELECTOR"}
ENVS = {"LOCAL": "E0", "STAGING": "E1", "LIVE_PRE_LAUNCH": "E2", "LIVE_WITH_USERS": "E3", "NOT_SURE": "E3"}
MODES = {"audit", "retest", "regression_on_diff", "resume", "quick_p0", "feature"}


def parse_form(text):
    d, bad = collections.defaultdict(list), []
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        k, sep, v = s.partition(":")
        k = k.strip().upper()
        if not sep or k not in KEYS:
            bad.append("line %d: not a known field: %r" % (n, s[:50]))
            continue
        v = re.sub(r"\s+#.*$", "", v).strip()  # trailing comment
        if v:
            d[k].append(v)
    return d, bad


def csv(v):
    return [x.strip() for x in re.split(r"[,;]", v) if x.strip()]


def host_of(u):
    u = u.strip()
    if "://" not in u:
        u = "https://" + u
    p = urlparse(u)
    h = (p.hostname or "").lower()
    return "%s:%d" % (h, p.port) if p.port and p.port not in (80, 443) else h


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def lst(items, ind="  "):
    return "\n".join("%s- %s" % (ind, q(i)) for i in items) if items else None


def build(d):
    f = lambda k: (d.get(k) or [""])[0]
    notes, missing, errors = [], [], []
    # secrets gate (whole text is checked by the caller; fields re-checked here for the report)
    env_word = f("ENVIRONMENT").upper().replace(" ", "_").replace("-", "_")
    env_class = ENVS.get(env_word, "E3")
    if not env_word:
        notes.append("ENVIRONMENT is empty: treated as LIVE_WITH_USERS (E3, read only).")
    elif env_word not in ENVS:
        notes.append("ENVIRONMENT %r is not one of LOCAL, STAGING, LIVE_PRE_LAUNCH, LIVE_WITH_USERS, NOT_SURE: treated as E3 (read only)." % f("ENVIRONMENT"))
    urls = d.get("URL", [])
    if not urls:
        missing.append(("no URL", "no live testing is possible; only code and requirements work can run", "needs_url"))
    hosts = [host_of(u) for u in urls if host_of(u)]
    confirmed = f("ENVIRONMENT_CONFIRMED_BY")
    if env_class == "E1" and not confirmed:
        env_class = "E3"; notes.append("STAGING needs ENVIRONMENT_CONFIRMED_BY: treated as E3 (read only) until a person confirms it.")
    # approvals
    actions, dropped = [], []
    for a in d.get("ALLOWED_ACTION", []):
        what, _, undo = a.partition("|")
        if what.strip() and undo.strip():
            actions.append("%s => undo: %s" % (what.strip(), undo.strip()))
        else:
            dropped.append(a)
    for a in dropped:
        notes.append("ALLOWED_ACTION without an undo step was dropped: %r. Write it as: what it may do | how to undo it." % a[:60])
    approval = {"environment": urls[0] if urls else "", "no_real_users": f("NO_REAL_USERS_CONFIRMED").lower() in ("yes", "y", "true"),
                "allowed_actions": actions, "approved_by": f("OWNER_NAME"), "quote_and_date": ("%s (%s)" % (f("OWNER_APPROVAL_QUOTE"), f("APPROVAL_DATE"))) if f("OWNER_APPROVAL_QUOTE") and f("APPROVAL_DATE") else ""}
    approval_ok = bool(approval["environment"] and approval["no_real_users"] and approval["allowed_actions"] and approval["approved_by"] and approval["quote_and_date"])
    if env_class == "E2" and not approval_ok:
        parts = [n for n, ok in (("an ALLOWED_ACTION with an undo step", bool(actions)), ("NO_REAL_USERS_CONFIRMED: yes", approval["no_real_users"]),
                                 ("OWNER_NAME", bool(approval["approved_by"])), ("OWNER_APPROVAL_QUOTE and APPROVAL_DATE", bool(approval["quote_and_date"]))) if not ok]
        env_class = "E3"
        notes.append("LIVE_PRE_LAUNCH needs the full approval block. Missing: %s. Treated as E3 (read only)." % ", ".join(parts))
    if env_class == "E2" and len(set(hosts)) > 1:
        notes.append("LIVE_PRE_LAUNCH: the approval names only the first URL (%s). Other URLs stay read only." % urls[0])
    # hosts
    ro = [host_of(x) for x in d.get("LIVE_URL_READ_ONLY", []) if host_of(x)]
    allowed_hosts = sorted(set(hosts) | set(ro))
    if env_class == "E3":
        production_hosts = sorted(set(hosts) | set(ro))
    elif env_class == "E2":
        production_hosts = sorted(set(ro) - set(hosts[:1]))
    else:
        production_hosts = sorted(set(ro))
    # accounts
    roles = []
    for a in d.get("ACCOUNT", []):
        parts = [x.strip() for x in a.split("|")]
        role, ref, nt = (parts + ["", "", ""])[:3]
        if not role or not ref:
            notes.append("ACCOUNT line needs a role and where the login is kept: %r (ignored)." % a[:60]); continue
        roles.append("{role: %s, login_ref: %s, notes: %s}" % (q(role), q(ref), q(nt)))
    # load test
    load = f("LOAD_TEST")
    load_ok = load.lower().startswith("yes") and env_class in ("E0", "E1")
    if load.lower().startswith("yes") and not load_ok:
        notes.append("LOAD_TEST yes ignored: load is allowed on LOCAL and confirmed STAGING only.")
    # inputs
    has = lambda k: bool(f(k))
    inputs = {"url": "yes" if urls else "no", "code": "yes" if has("REPO_PATH_OR_URL") else "no",
              "mobile_build": "yes" if (has("ANDROID_BUILD") or has("IOS_BUILD")) else "no", "prd": "yes" if has("REQUIREMENTS_LINK") else "no",
              "test_accounts": "yes" if roles else "no", "backend_access": "unknown", "ci": "unknown", "devices": "unknown"}
    mt = f("MAX_PARALLEL_TESTERS")
    try:
        par = min(5, max(1, int(mt))) if mt else 2
    except ValueError:
        par = 2; notes.append("MAX_PARALLEL_TESTERS must be a number from 1 to 5: used 2.")
    if mt and mt.isdigit() and int(mt) > 5:
        notes.append("MAX_PARALLEL_TESTERS above 5 is not allowed: used 5.")
    us = f("USAGE_STOP_PERCENT")
    stop = int(us) if us.isdigit() and 10 <= int(us) <= 100 else 80
    mode = f("RUN_MODE").lower() or "audit"
    if mode not in MODES:
        notes.append("RUN_MODE %r unknown: used audit." % mode); mode = "audit"
    # missing report: what each empty item costs
    types = [t.lower() for t in csv(f("PRODUCT_TYPE"))]
    if not inputs["code"] == "yes": missing.append(("no code", "code analysis, secret scan of the repo and code-quality checks are skipped; black-box substitutes run", "needs_code"))
    if not roles: missing.append(("no test accounts", "all logged-in flows, roles and tenant isolation are skipped; only visitor pages run", "needs_creds"))
    if ("android" in types or "ios" in types) and inputs["mobile_build"] == "no": missing.append(("no mobile build", "mobile app tests are skipped", "needs_build"))
    if not has("REQUIREMENTS_LINK"): missing.append(("no requirements link", "the rules are reconstructed from the live app and labelled 'reconstructed'", "needs_prd"))
    if roles and not has("TEST_OTP"): missing.append(("no test OTP", "sign-in flows that need an OTP are skipped", "needs_creds"))
    if not has("PAYMENT_TEST_KEYS"): missing.append(("no payment test keys", "payment flows are skipped (never done with real money)", "needs_creds"))
    if not has("TEST_INBOX"): missing.append(("no test inbox", "email and invite flows are skipped or only checked up to sending", "needs_creds"))
    if env_class in ("E3",) and urls: missing.append(("environment is live or unknown", "read-only mode: nothing is created, edited or deleted, no load tests", "needs_go_ahead"))
    if not f("PROJECT_NAME"): errors.append("PROJECT_NAME is empty")
    # yaml
    Y = []
    ya = Y.append
    ya("# qa/project.yaml - generated from PROJECT-FORM.txt by scripts/form_to_project.py. Edit the form, not this file.")
    ya("# NEVER write real passwords or keys here.")
    ya("project:\n  name: %s\n  client: %s\n  platforms: [%s]" % (q(f("PROJECT_NAME")), q(f("CLIENT")), ", ".join(q(t) for t in types)))
    ya("  environments:\n    target_urls:\n%s" % (lst(urls, "      ") or "      []"))
    ya("  builds:\n    android: %s\n    ios: %s" % (q(f("ANDROID_BUILD")), q(f("IOS_BUILD"))))
    ya("inputs:\n" + "\n".join("  %s: %s" % (k, v) for k, v in inputs.items()))
    ya("env_class: %s\nenvironment_declared: %s\nenvironment_confirmed_by: %s" % (q(env_class), q(env_word or "unset"), q(confirmed)))
    ya("allowed_hosts:\n%s" % (lst(allowed_hosts) or "  []"))
    ya("production_hosts:\n%s" % (lst(production_hosts) or "  []"))
    ya("fence_list:\n%s" % (lst([x for x in d.get("NEVER_CALL", [])]) or "  []"))
    if env_class == "E2":
        ya("environment_approval:\n  environment: %s\n  no_real_users: true\n  allowed_actions:\n%s\n  approved_by: %s\n  quote_and_date: %s" %
           (q(approval["environment"]), lst(actions, "    "), q(approval["approved_by"]), q(approval["quote_and_date"])))
    else:
        ya("environment_approval:\n  environment: \"\"\n  no_real_users: false\n  allowed_actions: []\n  approved_by: \"\"\n  quote_and_date: \"\"")
    ya("allowed_writes:\n%s" % (lst(actions) if env_class in ("E1", "E2", "E0") and actions else "  []"))
    ya("sources:\n  repos:\n%s\n  requirements:\n%s\n  local_folder: \"\"" % ((lst([f("REPO_PATH_OR_URL")], "    ") if has("REPO_PATH_OR_URL") else "    []"),
                                                                           (lst([f("REQUIREMENTS_LINK")], "    ") if has("REQUIREMENTS_LINK") else "    []")))
    ya("roles:\n%s" % ("\n".join("  - " + r for r in roles) if roles else "  []"))
    ya("rare_roles_without_account:\n%s" % (lst(csv(f("ROLES_WITHOUT_ACCOUNT"))) or "  []"))
    ya("test_access:\n  otp: %s\n  payments: %s\n  captcha: %s\n  email_sandbox: %s" % (q(f("TEST_OTP")), q(f("PAYMENT_TEST_KEYS")), q(f("CAPTCHA")), q(f("TEST_INBOX"))))
    ya("test_inbox: %s" % q(f("TEST_INBOX")))
    auto = f("AUTO_LOGIN").lower().startswith("yes") and env_class in ("E0", "E1") and has("LOGIN_URL")
    if f("AUTO_LOGIN").lower().startswith("yes") and not auto:
        notes.append("AUTO_LOGIN ignored: it needs LOCAL or confirmed STAGING and a LOGIN_URL. Real or live logins are never automated; guided login is used instead.")
    if auto:
        ya("login:\n  style: %s\n  url: %s\n  user_field: %s\n  pass_field: %s\n  token_path: %s\n  user_selector: %s\n  pass_selector: %s\n  submit_selector: %s" % (
            q(f("LOGIN_STYLE") or "json"), q(f("LOGIN_URL")), q(f("LOGIN_USER_FIELD") or "email"), q(f("LOGIN_PASS_FIELD") or "password"),
            q(f("LOGIN_TOKEN_PATH") or "token"), q(f("LOGIN_USER_SELECTOR")), q(f("LOGIN_PASS_SELECTOR")), q(f("LOGIN_SUBMIT_SELECTOR"))))
        notes.append("Automatic login is on: store each test account once with scripts/qa_login.py store (values never go in this form).")
    elif roles:
        missing.append(("automatic login is off", "the owner must type each login in a sign-in window, or those roles are skipped", "needs_creds"))
    ya("load_test_allowed: %s\nload_test_window: %s" % ("true" if load_ok else "false", q(load if load_ok else "")))
    ya("markets:\n%s\nlanguages:\n%s" % (lst(csv(f("MARKETS"))) or "  []", lst(csv(f("LANGUAGES"))) or "  []"))
    ya("supported:\n  browsers:\n%s\n  android_min: %s" % (lst(csv(f("BROWSERS")), "    ") or "    []", q(f("ANDROID_MIN"))))
    ya("known_problems:\n%s" % (lst(d.get("KNOWN_PROBLEMS", [])) or "  []"))
    ya("run_mode: %s\nbudget:\n  max_parallel_testers: %d\n  stop_at_session_percent: %d" % (q(mode), par, stop))
    ya("runners:\n  cloud_shell: unknown\n  user_computer_shell: unknown\n  browser_pane: unknown\n  ci_runner: unknown")
    ya("cleanup:\n  tag_prefix: \"QA-\"\n  delete_allowed: false")
    yml = re.sub(r"(?m)^( *)([A-Za-z_]+):\n\1 +\[\]$", r"\1\2: []", "\n".join(Y) + "\n")
    return yml, env_class, notes, missing, errors


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("form"); ap.add_argument("--out", default="qa/project.yaml")
    ap.add_argument("--check-only", action="store_true"); ap.add_argument("--report")
    a = ap.parse_args(argv)
    try:
        text = open(a.form, encoding="utf-8").read()
    except OSError as e:
        print("cannot read form: %s" % e, file=sys.stderr); return 2
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("#"):
            continue
        for rx, what in SECRETISH:
            if rx.search(line):
                hits.append((n, what))
    if hits:
        print("REFUSED: the form seems to contain %s. Nothing was written." % ", ".join(sorted({w for _, w in hits})))
        for n, w in hits:
            print("  line %d: %s (value not shown)" % (n, w))
        print("Write only WHERE the login is kept. Please rotate anything that was real.")
        return 3
    d, bad = parse_form(text)
    y, env_class, notes, missing, errors = build(d)
    out = ["PROJECT FORM CHECK", "Environment class: %s" % env_class]
    out += ["Ignored: " + b for b in bad]
    if notes:
        out.append("Notes:"); out += ["  - " + n for n in notes]
    if missing:
        out.append("Missing, and what the skill will do about it (it does not stop):")
        out += ["  - %s: %s [%s]" % m for m in missing]
    else:
        out.append("Nothing important is missing.")
    if errors:
        out.append("Problems that block writing:"); out += ["  - " + e for e in errors]
    rep = "\n".join(out) + "\n"
    print(rep, end="")
    if a.report:
        os.makedirs(os.path.dirname(os.path.abspath(a.report)), exist_ok=True); open(a.report, "w", encoding="utf-8").write(rep)
    if errors:
        return 1
    if not a.check_only:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        open(a.out, "w", encoding="utf-8").write(y)
        print("wrote %s" % a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
