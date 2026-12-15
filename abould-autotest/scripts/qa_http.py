#!/usr/bin/env python3
"""qa_http.py - the only way agents call a target. Policy-enforcing HTTP wrapper. Standard library only.

Usage:
  qa_http.py [options] METHOD URL

Options:
  --config PATH        qa/project.yaml (simple YAML subset, see below). Default: qa/project.yaml if it exists
  --allow HOST         extra allowed host (loopback targets only; remote hosts come from the config file) ("host" = any port, "host:port" = that port, "*.suffix" wildcard). Repeatable
  --fence TEXT         extra fence substring that must never be called. Repeatable
  --env-class E0..E3   can only make the class stricter for a remote host. Unknown or missing = E3 (read only). E2 counts only with a complete environment_approval
  --read-only          required to touch a host listed in production_hosts (and then only GET/HEAD)
  --approve-fenced T   a fenced/risky URL substring that APPROVAL.md names; allows that one pattern. Repeatable
  --allowed-write "METHOD /path-prefix"  a state-changing call listed on the allowed-writes list. Repeatable
  --header "K: V"      request header, repeatable (values are masked in the ledger)
  --data TEXT|@FILE    request body
  --agent NAME         agent name for the ledger (default $QA_AGENT or "agent")
  --undo TEXT          undo step for a state-changing call (REQUIRED for non GET/HEAD on E1-E3)
  --ledger PATH        default qa/ledger.jsonl
  --rate N             max requests per second across all agents (default config rate_limits.per_second or 2)
  --backoff SECONDS    circuit-open time after a 5xx/429 (default 300; Retry-After is honoured if longer)
  --timeout SECONDS    default 20
  --out PATH           save the response body to PATH instead of printing it
  --max-bytes N        cap body kept in memory/printed (default 1000000)
  --dry-run            run every check, write the ledger row, send nothing

Exit codes: 0 sent, status < 500 and != 429 | 1 usage | 2 refused by policy | 3 circuit open |
            5 target answered 5xx or 429 (circuit now open) | 6 network error

Config keys (YAML subset: scalars, inline [a, b] lists, "- item" lists, one level of "key: value" maps):
  env_class: E1
  allowed_hosts: [localhost:8765]
  production_hosts: [app.example.com]
  fence_list: [/billing/dev/simulate]
  approved_fenced: []            # only what APPROVAL.md names
  allowed_writes: ["POST /api/orders"]
  rate_limits:
    per_second: 2

Policy order: (1) host allowlist (empty list = refuse everything) (2) production host: needs --read-only and GET/HEAD
(3) fence list and risky words dev|simulate|reset|trigger|cron|seed|debug|test in the path on E1-E3 (4) E2/E3 writes
only if on allowed_writes (5) undo text for any write (6) circuit breaker (7) shared pacing. Redirects are never followed.
Every attempt, allowed or blocked, appends one row to the ledger with masked headers.
"""
import argparse, json, os, re, sys, time, uuid, urllib.request, urllib.error, urllib.parse
try:
    import fcntl
except ImportError:  # windows
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None

SAFE = ("GET", "HEAD")
RISKY = re.compile(r"(?i)(?<![a-z0-9])(dev|simulate|reset|trigger|cron|seed|debug|test)(?![a-z0-9])")
SECRET_HDR = re.compile(r"(?i)(authorization|cookie|token|key|secret|session|password|signature)")
LOOPBACK = {"localhost", "127.0.0.1", "::1"}


# ---------- tiny YAML subset ----------
def _scalar(v):
    v = v.strip()
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        return [_scalar(x) for x in _split_csv(inner)] if inner else []
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    if re.fullmatch(r"-?\d+", v): return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v): return float(v)
    if v.lower() in ("true", "false"): return v.lower() == "true"
    if v in ("", "~", "null"): return None
    return v


def _split_csv(s):
    out, cur, q = [], "", None
    for ch in s:
        if q:
            cur += ch
            if ch == q: q = None
        elif ch in "\"'":
            q = ch; cur += ch
        elif ch == ",":
            out.append(cur); cur = ""
        else:
            cur += ch
    if cur.strip(): out.append(cur)
    return out


def parse_yaml(text):
    lines = []
    for raw in text.splitlines():
        s = re.sub(r"(^|\s)#.*$", "", raw).rstrip()
        if s.strip():
            lines.append((len(s) - len(s.lstrip()), s.strip()))

    def block(i, indent):
        if i < len(lines) and lines[i][1].startswith("- "):
            out = []
            while i < len(lines) and lines[i][0] == indent and lines[i][1].startswith("- "):
                out.append(_scalar(lines[i][1][2:])); i += 1
            return out, i
        out = {}
        while i < len(lines) and lines[i][0] == indent and not lines[i][1].startswith("- "):
            k, _, v = lines[i][1].partition(":")
            k = k.strip(); i += 1
            if v.strip():
                out[k] = _scalar(v)
            elif i < len(lines) and lines[i][0] > indent:
                out[k], i = block(i, lines[i][0])
            else:
                out[k] = None
        return out, i

    if not lines:
        return {}
    d, _ = block(0, lines[0][0])
    return d


# ---------- helpers ----------
def host_match(hostport, host, patterns):
    for p in patterns or []:
        p = str(p).lower()
        if p.startswith("*."):
            if host.endswith(p[1:]) or host == p[2:]: return True
        elif ":" in p:
            if hostport == p: return True
        elif host == p:
            return True
    return False


def mask_headers(h):
    out = {}
    for k, v in h.items():
        out[k] = (v[:4] + "[MASKED]") if SECRET_HDR.search(k) and len(v) > 6 else ("[MASKED]" if SECRET_HDR.search(k) else v)
    return out


def mask_url(u):
    return re.sub(r"(?i)([?&](?:token|access_token|api_key|apikey|key|secret|password|sig|signature|code)=)[^&]*", r"\1[MASKED]", u)


class Locked:
    """Cross-platform advisory file lock (fcntl on POSIX, msvcrt on Windows)."""

    def __init__(self, path):
        self.path = path; self.fh = None

    def __enter__(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self.fh = open(self.path + ".lock", "a+")
        if fcntl:
            fcntl.flock(self.fh, fcntl.LOCK_EX)
        elif msvcrt:
            deadline = time.monotonic() + 30.0
            while True:
                try:
                    self.fh.seek(0)
                    msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.02)
        return self

    def __exit__(self, *a):
        try:
            if fcntl:
                fcntl.flock(self.fh, fcntl.LOCK_UN)
            elif msvcrt:
                try:
                    self.fh.seek(0)
                    msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
        finally:
            self.fh.close()


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa
        return default


def ledger_append(path, row):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with Locked(path):
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("method"); ap.add_argument("url")
    ap.add_argument("--config"); ap.add_argument("--allow", action="append", default=[])
    ap.add_argument("--fence", action="append", default=[]); ap.add_argument("--env-class")
    ap.add_argument("--read-only", action="store_true"); ap.add_argument("--approve-fenced", action="append", default=[])
    ap.add_argument("--allowed-write", action="append", default=[]); ap.add_argument("--header", action="append", default=[])
    ap.add_argument("--data"); ap.add_argument("--agent", default=os.environ.get("QA_AGENT", "agent"))
    ap.add_argument("--undo", default=""); ap.add_argument("--ledger", default="qa/ledger.jsonl")
    ap.add_argument("--rate", type=float); ap.add_argument("--backoff", type=float, default=300.0)
    ap.add_argument("--timeout", type=float, default=20.0); ap.add_argument("--out")
    ap.add_argument("--max-bytes", type=int, default=1000000); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    cfg = {}
    cpath = a.config or ("qa/project.yaml" if os.path.exists("qa/project.yaml") else None)
    if cpath:
        try:
            cfg = parse_yaml(open(cpath, encoding="utf-8").read())
        except Exception as e:  # noqa
            print("cannot read config %s: %s" % (cpath, e), file=sys.stderr); return 1
    method = a.method.upper()
    u = urllib.parse.urlsplit(a.url)
    if u.scheme not in ("http", "https") or not u.hostname:
        print("only absolute http(s) URLs are allowed", file=sys.stderr); return 1
    host = u.hostname.lower()
    port = u.port or (443 if u.scheme == "https" else 80)
    hostport = "%s:%d" % (host, port)
    env_class = str(cfg.get("env_class") or "E3")
    if env_class not in ("E0", "E1", "E2", "E3"):
        env_class = "E3"
    cli_may_widen = host in LOOPBACK  # an agent cannot grant itself access to a remote host from the command line
    if a.env_class and a.env_class in ("E0", "E1", "E2", "E3"):
        if cli_may_widen or a.env_class > env_class:  # only a stricter class (higher number) is accepted for remote hosts
            env_class = a.env_class
    note = None
    if env_class == "E2":  # E2 exists only with the owner's written approval recorded in project.yaml
        ea = cfg.get("environment_approval") or {}
        ok = (isinstance(ea, dict) and ea.get("no_real_users") is True and ea.get("environment")
              and ea.get("approved_by") and ea.get("quote_and_date") and ea.get("allowed_actions")
              and str(ea["environment"]).lower().replace("https://", "").replace("http://", "").split("/")[0].split(":")[0] == host)
        if not ok:
            env_class = "E3"; note = "env_class E2 without a complete environment_approval for this host: treated as E3"
    allowed = list(cfg.get("allowed_hosts") or []) + (a.allow if cli_may_widen else [])
    prod = list(cfg.get("production_hosts") or [])
    fence = [str(x).lower() for x in (list(cfg.get("fence_list") or []) + a.fence)]
    approved = [str(x).lower() for x in (list(cfg.get("approved_fenced") or []) + (a.approve_fenced if cli_may_widen else []))]
    writes = list(cfg.get("allowed_writes") or []) + (a.allowed_write if cli_may_widen else [])
    rl = cfg.get("rate_limits")
    per_sec = a.rate or float((rl.get("per_second") if isinstance(rl, dict) else None) or 2)
    is_prod = host_match(hostport, host, prod)
    host_class = "E3" if is_prod else env_class
    headers = {}
    for h in a.header:
        k, _, v = h.partition(":"); headers[k.strip()] = v.strip()
    body = None
    if a.data is not None:
        body = open(a.data[1:], "rb").read() if a.data.startswith("@") else a.data.encode()

    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "agent": a.agent, "request_id": uuid.uuid4().hex[:12],
           "method": method, "url": mask_url(a.url), "host": hostport, "host_class": host_class, "env_class": env_class,
           "headers": mask_headers(headers), "body_bytes": len(body) if body else 0, "undo": a.undo or None,
           "decision": "allowed", "reason": None, "status": None, "created_id": None, "state_changing": method not in SAFE}

    if note:
        row["note"] = note

    def refuse(reason, code=2):
        row["decision"] = "blocked"; row["reason"] = reason
        ledger_append(a.ledger, row)
        print("BLOCKED by qa_http: " + reason, file=sys.stderr)
        return code

    path_q = (u.path or "/") + ("?" + u.query if u.query else "")
    if not allowed:
        return refuse("no allowed_hosts configured (default deny)")
    if not host_match(hostport, host, allowed):
        return refuse("host %s is not in allowed_hosts" % hostport)
    if is_prod:
        if not a.read_only:
            return refuse("production host %s needs --read-only" % hostport)
        if method not in SAFE:
            return refuse("production host is read only: %s refused" % method)
    low = a.url.lower()
    for f in fence:
        if f and f in low:
            return refuse("URL matches fence list entry %r" % f)
    if env_class != "E0" and RISKY.search(path_q):
        word = RISKY.search(path_q).group(1).lower()
        if not any(ap_ and ap_ in low for ap_ in approved):
            return refuse("path contains risky word %r and no approval names it (shared staging is shared)" % word)
    if method not in SAFE:
        if env_class == "E3":
            return refuse("E3 (real users or unknown) is read only: %s refused" % method)
        if env_class == "E2" and not any(
                w.split(None, 1)[0].upper() == method and path_q.startswith(w.split(None, 1)[1]) for w in writes if " " in w):
            return refuse("%s on %s is not on the allowed-writes list" % (method, env_class))
        if env_class != "E0" and not a.undo:
            return refuse("state-changing call needs --undo text (the undo test, SKILL.md rule 16)")

    state_dir = os.path.dirname(os.path.abspath(a.ledger))
    cpath_state = os.path.join(state_dir, "circuit.json")
    rpath_state = os.path.join(state_dir, "ratelimit.json")
    with Locked(cpath_state):
        circ = read_json(cpath_state, {})
    open_until = circ.get(hostport, 0)
    if open_until > time.time():
        return refuse("circuit open for %s for another %ds after a 5xx/429" % (hostport, int(open_until - time.time())), 3)

    if a.dry_run:
        row["decision"] = "dry_run"; ledger_append(a.ledger, row); print("dry run ok: would send"); return 0

    with Locked(rpath_state):  # shared token pacing for every agent
        st = read_json(rpath_state, {})
        gap = 1.0 / per_sec
        wait = max(0.0, st.get(hostport, 0) + gap - time.time())
        if wait: time.sleep(wait)
        st[hostport] = time.time()
        with open(rpath_state, "w", encoding="utf-8") as fh:
            json.dump(st, fh)

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kw): return None
    handlers = [NoRedirect()]
    if host in LOOPBACK:
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(a.url, data=body, method=method, headers=headers)
    status, rbody, rhdr = None, b"", {}
    try:
        with opener.open(req, timeout=a.timeout) as r:
            status, rhdr, rbody = r.status, dict(r.headers), r.read(a.max_bytes)
    except urllib.error.HTTPError as e:
        status, rhdr = e.code, dict(e.headers)
        try: rbody = e.read(a.max_bytes)
        except Exception: rbody = b""  # noqa
    except Exception as e:  # noqa
        row["decision"] = "error"; row["reason"] = "%s: %s" % (type(e).__name__, e)
        ledger_append(a.ledger, row)
        print("network error: %s" % row["reason"], file=sys.stderr); return 6
    row["status"] = status
    try:
        j = json.loads(rbody.decode("utf-8", "replace"))
        if isinstance(j, dict):
            for k in ("id", "_id", "uuid"):
                if k in j: row["created_id"] = str(j[k]); break
    except Exception:  # noqa
        pass
    ledger_append(a.ledger, row)
    code = 0
    if status >= 500 or status == 429:
        ra = rhdr.get("Retry-After", "")
        wait_s = max(a.backoff, float(ra) if ra.isdigit() else 0)
        with Locked(cpath_state):
            circ = read_json(cpath_state, {}); circ[hostport] = time.time() + wait_s
            with open(cpath_state, "w", encoding="utf-8") as fh:
                json.dump(circ, fh)
        print("STOP: %s answered %d. Circuit open for %ds for ALL agents. Tell the lead." % (hostport, status, wait_s), file=sys.stderr)
        code = 5
    if a.out:
        open(a.out, "wb").write(rbody)
        print("HTTP %d, %d bytes saved to %s" % (status, len(rbody), a.out))
    else:
        print("HTTP %d" % status)
        sys.stdout.write(rbody.decode("utf-8", "replace") + ("\n" if rbody and not rbody.endswith(b"\n") else ""))
    return code


if __name__ == "__main__":
    sys.exit(main())
