#!/usr/bin/env python3
"""qa_web.py - guarded Playwright web runner helper.

Enforces qa/project.yaml host allow-list, production read-only, fence list,
and E3 read-only at the Playwright network layer (context.route) AND injects
qa_browser_guard.js (qaFetch) into every page. Captures screenshots, optional
video, console errors, uncaught page errors, HTTP >= 400 responses, and basic
DOM/a11y checks as JSON.

Usage:
  qa_web.py --url URL [--config qa/project.yaml] [--storage-state FILE]
            [--screenshot PATH] [--video-dir DIR] [--ledger qa/ledger.jsonl]
            [--agent tester-1] [--headed] [--timeout 20000] [--wait-ms 500]
            [--out report.json]

Exit codes: 0 ok | 1 usage | 2 refused by policy | 6 Playwright missing
"""
import argparse
import datetime
import json
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from qa_http import RISKY, SAFE, host_match, ledger_append, parse_yaml  # noqa: E402


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _check_url_policy(method, url, cfg, env_class):
    """Return None if allowed by project.yaml policy, or a refusal reason string."""
    u = urllib.parse.urlparse(url)
    if u.scheme in ("data", "blob", "about"):
        return None
    if u.scheme not in ("http", "https"):
        return "unsupported scheme %s" % u.scheme
    hostport = (u.netloc or "").lower()
    host = (u.hostname or "").lower()
    path = (u.path or "/") + (("?" + u.query) if u.query else "")
    allowed = cfg.get("allowed_hosts") or []
    prod = cfg.get("production_hosts") or []
    fence = [str(f).lower() for f in (cfg.get("fence_list") or []) if f]
    approved = [str(f).lower() for f in (cfg.get("approved_fenced") or []) if f]
    writes = cfg.get("allowed_writes") or []

    if not allowed or not host_match(hostport, host, allowed):
        return "host %s is not in allowed_hosts" % hostport
    is_prod = host_match(hostport, host, prod)
    m = method.upper()
    if is_prod and m not in SAFE:
        return "production host %s is read only" % hostport
    low = url.lower()
    if any(f in low for f in fence) and not any(a in low for a in approved):
        return "URL matches fence_list"
    if env_class != "E0" and RISKY.search(path) and not any(a in low for a in approved):
        return "path contains a risky word on %s" % env_class
    if m not in SAFE:
        if env_class == "E3":
            return "E3 is read only"
        if env_class == "E2":
            ok = any(
                str(w).split(" ", 1)[0].upper() == m and path.startswith((str(w).split(" ", 1) + [""])[1])
                for w in writes
            )
            if not ok:
                return "%s %s is not on allowed_writes" % (m, path)
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True)
    ap.add_argument("--config", default="qa/project.yaml")
    ap.add_argument("--storage-state")
    ap.add_argument("--screenshot")
    ap.add_argument("--video-dir")
    ap.add_argument("--ledger")
    ap.add_argument("--agent", default=os.environ.get("QA_AGENT", "web-agent"))
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--timeout", type=int, default=20000)
    ap.add_argument("--wait-ms", type=int, default=500)
    ap.add_argument("--viewport", default="1280x800")
    ap.add_argument("--out")
    a = ap.parse_args(argv)

    cfg = {}
    if a.config and os.path.exists(a.config):
        with open(a.config, encoding="utf-8") as fh:
            cfg = parse_yaml(fh.read()) or {}
    env_class = str(cfg.get("env_class") or "E3").upper()
    if env_class not in ("E0", "E1", "E2", "E3"):
        env_class = "E3"
    if env_class == "E2":
        ea = cfg.get("environment_approval")
        if not (isinstance(ea, dict) and ea.get("quote") and ea.get("date") and ea.get("no_real_users") is True):
            env_class = "E3"

    refuse = _check_url_policy("GET", a.url, cfg, env_class)
    if refuse:
        if a.ledger:
            ledger_append(a.ledger, {
                "ts": _now_iso(), "agent": a.agent, "method": "GET", "url": a.url,
                "env_class": env_class, "decision": "blocked", "reason": refuse,
            })
        print("REFUSED by policy: %s" % refuse, file=sys.stderr)
        return 2

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright missing: pip install playwright; playwright install chromium", file=sys.stderr)
        return 6

    w_s, _, h_s = a.viewport.lower().partition("x")
    vw, vh = (int(w_s), int(h_s)) if w_s.isdigit() and h_s.isdigit() else (1280, 800)

    console_errors, page_errors, failed_requests = [], [], []
    blocked_requests = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not a.headed)
        ctx_kw = {"viewport": {"width": vw, "height": vh}}
        if a.storage_state and os.path.exists(a.storage_state):
            ctx_kw["storage_state"] = a.storage_state
        if a.video_dir:
            os.makedirs(a.video_dir, exist_ok=True)
            ctx_kw["record_video_dir"] = a.video_dir
            ctx_kw["record_video_size"] = {"width": vw, "height": vh}
        ctx = browser.new_context(**ctx_kw)

        guard_js_path = os.path.join(HERE, "qa_browser_guard.js")
        guard_cfg = {
            "envClass": env_class,
            "allowedHosts": cfg.get("allowed_hosts") or [],
            "productionHosts": cfg.get("production_hosts") or [],
            "fence": cfg.get("fence_list") or [],
            "allowedWrites": cfg.get("allowed_writes") or [],
            "agent": a.agent,
            "perSecond": (cfg.get("rate_limits") or {}).get("per_second", 2) if isinstance(cfg.get("rate_limits"), dict) else 2,
        }
        if os.path.exists(guard_js_path):
            with open(guard_js_path, encoding="utf-8") as fh:
                guard_src = fh.read()
            ctx.add_init_script(f"window.QA_GUARD = {json.dumps(guard_cfg)};\n{guard_src}")

        def on_route(route):
            req = route.request
            why = _check_url_policy(req.method, req.url, cfg, env_class)
            if why:
                blocked_requests.append({"method": req.method, "url": req.url, "reason": why})
                if a.ledger:
                    ledger_append(a.ledger, {
                        "ts": _now_iso(), "agent": a.agent, "method": req.method,
                        "url": req.url.split("?")[0], "env_class": env_class,
                        "decision": "blocked", "reason": why,
                    })
                route.abort("blockedbyclient")
                return
            route.continue_()

        ctx.route("**/*", on_route)
        page = ctx.new_page()
        page.set_default_timeout(a.timeout)
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on("response", lambda res: failed_requests.append({"status": res.status, "url": res.url.split("?")[0]}) if res.status >= 400 else None)

        resp = page.goto(a.url, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=min(5000, a.timeout))
        except Exception:
            pass
        if a.wait_ms > 0:
            page.wait_for_timeout(a.wait_ms)

        dom_checks = page.evaluate("""() => {
            const imgs = Array.from(document.querySelectorAll('img'));
            const missingAlt = imgs.filter(i => !i.hasAttribute('alt')).length;
            const inputs = Array.from(document.querySelectorAll('input,select,textarea')).filter(e => e.type !== 'hidden');
            const unlabeled = inputs.filter(e => {
                if (e.getAttribute('aria-label') || e.getAttribute('aria-labelledby')) return false;
                if (e.id && document.querySelector('label[for="' + CSS.escape(e.id) + '"]')) return false;
                return !e.closest('label');
            }).length;
            const hOverflow = document.documentElement.scrollWidth > window.innerWidth;
            return { title: document.title || '', hOverflow, imgCount: imgs.length, missingAlt, inputCount: inputs.length, unlabeledInputs: unlabeled };
        }""")

        if a.screenshot:
            os.makedirs(os.path.dirname(os.path.abspath(a.screenshot)), exist_ok=True)
            page.screenshot(path=a.screenshot, full_page=True)

        if a.ledger:
            ledger_append(a.ledger, {
                "ts": _now_iso(), "agent": a.agent, "method": "GET",
                "url": a.url.split("?")[0], "env_class": env_class,
                "decision": "allowed", "status": resp.status if resp else None,
                "state_changing": False,
            })

        video_path = None
        if a.video_dir and page.video:
            page.close()
            video_path = page.video.path()
        ctx.close()
        browser.close()

    report = {
        "url": a.url,
        "status": resp.status if resp else None,
        "env_class": env_class,
        "dom": dom_checks,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "http_errors": failed_requests,
        "blocked_requests": blocked_requests,
        "screenshot": a.screenshot,
        "video": video_path,
    }
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
