#!/usr/bin/env python3
"""qa_login.py - automatic sign-in with TEST accounts, so a run never waits for a person to type a password.

Allowed only when ALL hold (else it refuses and the lead falls back to guided login, SKILL.md 1d):
  - qa/project.yaml env_class is E0 (local) or E1 (staging confirmed by the owner); E2 and E3 are always refused
  - the login host is in allowed_hosts and not in production_hosts
  - the credentials belong to a test account of the app under test (SKILL.md section 0 rule 2). Real people's or production logins: never.
Credentials live ONLY in the process environment or in qa/.auth/credentials.env (owner-only, git-ignored, deleted at the end of the run).
Names: QA_<ROLE>_USER and QA_<ROLE>_PASS (ROLE upper-case, non-letters become _). Values are never printed, logged or put in the report.
Two-factor codes and CAPTCHA are not handled here: use a fixed test OTP configured for the project, or the case is marked blocked.

Commands:
  store  --role R             read QA_TMP_USER and QA_TMP_PASS from the environment and save them for role R (keeps values out of argv)
  check  [--config P]         list roles that have credentials, and whether login is allowed. No values shown
  login  --role R [--config P] sign in and save qa/.auth/<role>.json (owner-only). Prints only: role, status, masked token
  header --role R             print the ready-made auth header line from the saved session, for use as: qa_http.py --header "$(qa_login.py header --role R)" ...
login settings (in qa/project.yaml, key login:, written by form_to_project.py):
  style: json (default; POST a JSON body through qa_http.py, so the host guard and ledger apply) | browser (Playwright form fill, saves storage state)
  url, user_field (default email), pass_field (default password), token_path (default token, dots for nesting), token_header (default Authorization),
  token_prefix (default Bearer), user_selector, pass_selector, submit_selector (browser style)
Exit codes: 0 ok, 1 usage, 2 refused by policy, 3 no credentials for the role, 4 sign-in failed, 5 target error, 6 browser style needs Playwright.
Standard library only (Playwright only for style: browser).
"""
import argparse, json, os, re, stat, subprocess, sys, tempfile, time
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def var(role, kind):
    return "QA_%s_%s" % (re.sub(r"[^A-Za-z0-9]+", "_", role).upper().strip("_"), kind)


def load_cfg(path):
    try:
        from qa_http import parse_yaml
    except Exception as e:  # pragma: no cover
        sys.exit("cannot import qa_http.parse_yaml: %s" % e)
    if not os.path.exists(path):
        return {}
    return parse_yaml(open(path, encoding="utf-8").read())


def read_env_file(path):
    out = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            m = re.match(r"^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$", line)
            if m and not line.lstrip().startswith("#"):
                out[m.group(1)] = m.group(2).strip("'\"")
    return out


def creds(role, path):
    f = read_env_file(path)
    u = os.environ.get(var(role, "USER")) or f.get(var(role, "USER"))
    p = os.environ.get(var(role, "PASS")) or f.get(var(role, "PASS"))
    return u, p


def mask(v):
    v = str(v)
    return v[:4] + "…[masked]" if len(v) > 4 else "[masked]"


def gate(cfg, url):
    """Returns None when login is allowed, else the reason."""
    env = str(cfg.get("env_class") or "E3")
    if env not in ("E0", "E1"):
        return "env_class is %s: automatic login is allowed on E0 and E1 only" % env
    host = urlparse(url).netloc.lower()
    prod = [str(x).lower() for x in (cfg.get("production_hosts") or []) if x]
    if any(host == p or host.split(":")[0] == p.split(":")[0] for p in prod):
        return "%s is listed as a production host" % host
    allowed = [str(x).lower() for x in (cfg.get("allowed_hosts") or []) if x]
    ok = any(host == a or host.split(":")[0] == a or (a.startswith("*.") and host.split(":")[0].endswith(a[1:])) for a in allowed)
    return None if ok else "%s is not in allowed_hosts" % host


def login_url(cfg, lg):
    u = str(lg.get("url") or "")
    if re.match(r"^https?://", u):
        return u
    base = ""
    env = cfg.get("project") or {}
    tu = ((env.get("environments") or {}).get("target_urls")) if isinstance(env, dict) else None
    if tu:
        base = tu[0] if isinstance(tu, list) else str(tu)
    else:
        for h in cfg.get("allowed_hosts") or []:
            if h and not str(h).startswith("*") and str(h) not in (cfg.get("production_hosts") or []):
                base = ("http://" if re.match(r"^(127\.|localhost)", str(h)) else "https://") + str(h)
                break
    return base.rstrip("/") + "/" + u.lstrip("/") if u else ""


def dig(obj, path):
    for part in path.split("."):
        if isinstance(obj, dict) and part in obj:
            obj = obj[part]
        else:
            return None
    return obj


def restrict_owner_only(path):
    """Restrict file permissions to the current user (POSIX 0600 + Windows icacls)."""
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    if os.name == "nt":
        user = os.environ.get("USERNAME") or ""
        if user:
            subprocess.run(
                ["icacls", path, "/inheritance:r", "/grant:r", f"{user}:F"],
                capture_output=True, text=True, check=False,
            )


def secure_write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    restrict_owner_only(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("store", "check", "login", "header"))
    ap.add_argument("--role"); ap.add_argument("--config", default="qa/project.yaml")
    ap.add_argument("--creds", default="qa/.auth/credentials.env"); ap.add_argument("--auth-dir", default="qa/.auth")
    ap.add_argument("--ledger", default="qa/ledger.jsonl"); ap.add_argument("--agent", default=os.environ.get("QA_AGENT", "login"))
    a = ap.parse_args(argv)
    cfg = load_cfg(a.config)
    lg = cfg.get("login") if isinstance(cfg.get("login"), dict) else {}

    if a.cmd == "store":
        if not a.role:
            print("--role is required", file=sys.stderr); return 1
        u, p = os.environ.get("QA_TMP_USER"), os.environ.get("QA_TMP_PASS")
        if not u or not p:
            print("set QA_TMP_USER and QA_TMP_PASS in the environment of this one command", file=sys.stderr); return 1
        keep = [l for l in (open(a.creds, encoding="utf-8").read().splitlines() if os.path.exists(a.creds) else [])
                if not re.match(r"^(%s|%s)=" % (var(a.role, "USER"), var(a.role, "PASS")), l)]
        keep += ["%s=%s" % (var(a.role, "USER"), u), "%s=%s" % (var(a.role, "PASS"), p)]
        secure_write(a.creds, "# TEST accounts only. Owner-only file. Delete at the end of the run.\n" + "\n".join(l for l in keep if not l.startswith("# TEST")) + "\n")
        print("stored credentials for role %s in %s (values not shown)" % (a.role, a.creds)); return 0

    if a.cmd == "check":
        roles = sorted({re.match(r"QA_(.+)_(USER|PASS)$", k).group(1) for k in list(read_env_file(a.creds)) + list(os.environ)
                        if re.match(r"QA_(.+)_(USER|PASS)$", k) and not k.startswith("QA_TMP_")})
        why = gate(cfg, login_url(cfg, lg) or "http://unknown")
        print("env_class: %s | login allowed: %s" % (cfg.get("env_class", "unset"), "yes" if why is None else "no (%s)" % why))
        for r in roles:
            u, p = creds(r.lower(), a.creds)
            print("  role %s: %s" % (r.lower(), "credentials present" if (u and p) else "incomplete (needs _USER and _PASS)"))
        if not roles:
            print("  no stored credentials")
        return 0

    if not a.role:
        print("--role is required", file=sys.stderr); return 1
    sess_path = os.path.join(a.auth_dir, re.sub(r"[^A-Za-z0-9_-]+", "_", a.role) + ".json")

    if a.cmd == "header":
        try:
            s = json.load(open(sess_path, encoding="utf-8"))
        except (OSError, ValueError):
            print("no saved session for %s; run login first" % a.role, file=sys.stderr); return 3
        print("%s: %s" % (s["header_name"], s["header_value"])); return 0

    # login
    url = login_url(cfg, lg)
    if not url:
        print("login.url is not set in %s (set LOGIN_URL in the form)" % a.config, file=sys.stderr); return 1
    why = gate(cfg, url)
    if why:
        print("REFUSED: %s. Use guided login (SKILL.md 1d) or mark the role 'Not tested: needs credentials'." % why); return 2
    u, p = creds(a.role, a.creds)
    if not (u and p):
        print("no credentials for role %s (looked for %s and %s). Mark its cases blocked: needs_creds." % (a.role, var(a.role, "USER"), var(a.role, "PASS"))); return 3
    style = str(lg.get("style") or "json")
    if style == "browser":
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            print("style: browser needs Playwright (pip install playwright; playwright install chromium)", file=sys.stderr); return 6
        with sync_playwright() as pw:
            b = pw.chromium.launch(headless=True); ctx = b.new_context(); pg = ctx.new_page()
            pg.goto(url); pg.fill(lg.get("user_selector") or "input[type=email],input[name=email],input[name=username]", u)
            pg.fill(lg.get("pass_selector") or "input[type=password]", p)
            pg.click(lg.get("submit_selector") or "button[type=submit]"); pg.wait_for_load_state("networkidle")
            st = os.path.join(a.auth_dir, re.sub(r"[^A-Za-z0-9_-]+", "_", a.role) + "-state.json")
            os.makedirs(a.auth_dir, exist_ok=True); ctx.storage_state(path=st); restrict_owner_only(st); b.close()
        print("role %s: signed in (browser), storage state saved to %s" % (a.role, st)); return 0
    body = json.dumps({lg.get("user_field") or "email": u, lg.get("pass_field") or "password": p})
    tmp = tempfile.NamedTemporaryFile("w", delete=False, suffix=".json"); restrict_owner_only(tmp.name); tmp.write(body); tmp.close()
    out = tmp.name + ".out"
    try:
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "qa_http.py"), "--config", a.config, "--ledger", a.ledger, "--agent", a.agent,
                            "--undo", "session only; expires on its own, nothing to undo", "--header", "Content-Type: application/json",
                            "--data", "@" + tmp.name, "--out", out, "POST", url], capture_output=True, text=True)
        if r.returncode == 2:
            print("REFUSED by the request guard: %s" % (r.stdout + r.stderr).strip()[:200]); return 2
        if r.returncode in (3, 5, 6):
            print("target error (qa_http exit %d)" % r.returncode); return 5
        try:
            resp = json.load(open(out, encoding="utf-8"))
        except (OSError, ValueError):
            print("sign-in failed: the answer was not JSON (qa_http exit %d)" % r.returncode); return 4
        tok = dig(resp, lg.get("token_path") or "token")
        if not tok:
            print("sign-in failed for role %s: no token in the answer (wrong test credentials, or the account needs a second step)" % a.role); return 4
        prefix = lg.get("token_prefix") if lg.get("token_prefix") is not None else "Bearer"
        secure_write(sess_path, json.dumps({"role": a.role, "header_name": lg.get("token_header") or "Authorization",
                                            "header_value": ("%s %s" % (prefix, tok)).strip(), "obtained_at": int(time.time())}))
        print("role %s: signed in, token %s, saved to %s (owner-only)" % (a.role, mask(tok), sess_path)); return 0
    finally:
        for f in (tmp.name, out):
            try:
                os.remove(f)
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(main())
