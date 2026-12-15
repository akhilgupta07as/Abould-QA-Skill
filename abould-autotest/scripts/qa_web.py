#!/usr/bin/env python3
"""qa_web.py - guarded Playwright web runner helper (single URL or multi-step flow + optional axe-core WCAG audit).

Enforces qa/project.yaml host allow-list, production read-only, fence list,
and E3 read-only at the Playwright network layer (context.route) AND injects
qa_browser_guard.js (qaFetch) into every page. Captures screenshots, optional
video, console errors, uncaught page errors, HTTP >= 400 responses, basic
DOM/a11y checks, and optional axe-core violations as JSON.

Usage:
  qa_web.py --url URL [--config qa/project.yaml] [--steps steps.json]
            [--storage-state FILE] [--screenshot PATH] [--video-dir DIR]
            [--axe-js PATH] [--ledger qa/ledger.jsonl] [--agent tester-1]
            [--headed] [--timeout 20000] [--wait-ms 500] [--out report.json]

Steps JSON format (optional list of actions):
  [{"do": "goto", "url": "/login"},
   {"do": "fill", "selector": "input[name=email]", "value": "alice"},
   {"do": "fill", "selector": "input[name=password]", "value_env": "QA_PASS"},
   {"do": "click", "selector": "button[type=submit]"},
   {"do": "press", "selector": "input[name=q]", "key": "Enter"},
   {"do": "wait", "ms": 300},
   {"do": "assert_text", "text": "Welcome"},
   {"do": "assert_not_text", "text": "Traceback"},
   {"do": "assert_url", "contains": "/dashboard"}]

Exit codes: 0 ok | 1 step assertion failed or usage | 2 refused by policy | 6 Playwright missing
"""
import argparse
import datetime
import json
import os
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


def _run_steps(page, base_url, steps, cfg, env_class):
    """Execute declarative flow steps; return (step_results, first_failure)."""
    results, failed = [], None
    for idx, st in enumerate(steps, 1):
        act = str(st.get("do") or "").lower()
        entry = {"step": idx, "do": act, "ok": True}
        try:
            if act == "goto":
                target = urllib.parse.urljoin(base_url, str(st["url"]))
                refuse = _check_url_policy("GET", target, cfg, env_class)
                if refuse:
                    raise RuntimeError("REFUSED: " + refuse)
                page.goto(target, wait_until="domcontentloaded")
                entry["url"] = page.url
            elif act == "fill":
                val = os.environ.get(st["value_env"], "") if st.get("value_env") else str(st.get("value", ""))
                page.fill(st["selector"], val)
            elif act == "click":
                page.click(st["selector"])
            elif act == "press":
                page.press(st["selector"], str(st.get("key", "Enter")))
            elif act == "wait":
                page.wait_for_timeout(int(st.get("ms", 300)))
            elif act == "assert_text":
                txt = str(st["text"])
                body = page.inner_text("body")
                if txt not in body:
                    raise AssertionError("text not found: %r" % txt)
            elif act == "assert_not_text":
                txt = str(st["text"])
                body = page.inner_text("body")
                if txt in body:
                    raise AssertionError("forbidden text present: %r" % txt)
            elif act == "assert_url":
                frag = str(st["contains"])
                if frag not in page.url:
                    raise AssertionError("url %r missing %r" % (page.url, frag))
            else:
                raise ValueError("unknown step action: %s" % act)
        except Exception as e:
            entry["ok"] = False
            entry["error"] = str(e)
            results.append(entry)
            failed = entry
            break
        results.append(entry)
    return results, failed


def _find_axe_js(explicit):
    if explicit and os.path.isfile(explicit):
        return explicit
    for cand in ("node_modules/axe-core/axe.min.js", os.path.join(HERE, "axe.min.js")):
        if os.path.isfile(cand):
            return cand
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True)
    ap.add_argument("--config", default="qa/project.yaml")
    ap.add_argument("--steps", help="JSON file of flow steps")
    ap.add_argument("--storage-state")
    ap.add_argument("--screenshot")
    ap.add_argument("--video-dir")
    ap.add_argument("--axe-js", help="optional path to local axe.min.js for WCAG checks")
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

    steps = []
    if a.steps:
        with open(a.steps, encoding="utf-8") as fh:
            steps = json.load(fh)
        if not isinstance(steps, list):
            print("steps file must contain a JSON array", file=sys.stderr)
            return 1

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
    axe_path = _find_axe_js(a.axe_js)
    axe_report = None
    step_results, step_failure = [], None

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
        if steps:
            step_results, step_failure = _run_steps(page, a.url, steps, cfg, env_class)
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

        if axe_path:
            try:
                page.add_script_tag(path=axe_path)
                raw_axe = page.evaluate("async () => await axe.run()")
                axe_report = {
                    "violations_count": len(raw_axe.get("violations", [])),
                    "violations": [
                        {"id": v.get("id"), "impact": v.get("impact"), "help": v.get("help"), "nodes": len(v.get("nodes", []))}
                        for v in raw_axe.get("violations", [])
                    ],
                }
            except Exception as e:
                axe_report = {"error": str(e)}

        if a.screenshot:
            os.makedirs(os.path.dirname(os.path.abspath(a.screenshot)), exist_ok=True)
            page.screenshot(path=a.screenshot, full_page=True)

        if a.ledger:
            ledger_append(a.ledger, {
                "ts": _now_iso(), "agent": a.agent, "method": "GET",
                "url": page.url.split("?")[0], "env_class": env_class,
                "decision": "allowed", "status": resp.status if resp else None,
                "state_changing": False,
            })

        video_path = None
        if a.video_dir and page.video:
            page.close()
            video_path = str(page.video.path())
        ctx.close()
        browser.close()

    report = {
        "url": a.url,
        "final_url": a.url if not steps else (step_results[-1].get("url") or a.url),
        "status": resp.status if resp else None,
        "env_class": env_class,
        "steps": step_results,
        "step_failure": step_failure,
        "dom": dom_checks,
        "axe": axe_report,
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
    return 1 if step_failure else 0


if __name__ == "__main__":
    sys.exit(main())
