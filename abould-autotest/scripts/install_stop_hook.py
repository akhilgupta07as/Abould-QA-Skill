#!/usr/bin/env python3
"""install_stop_hook.py - install the Stop hook that REFUSES to end a turn while qa_stopgate.py says KEEP_WORKING.
Without it the gate is only advice and the agent can stop and ask 'shall I continue?' (the early-stop bug).
Usage: python3 -I install_stop_hook.py [--project DIR] [--user] [--check]
  --project DIR  write DIR/.claude/settings.json (default: current directory)
  --user         also write ~/.claude/settings.json (covers every project on this computer)
  --check        only report whether the hook is installed (exit 0 yes, 1 no)
Safe: keeps all other settings, never installs twice, makes a .bak copy first."""
import argparse, json, os, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__))
CMD = "python3 -I %s" % os.path.join(HERE, "stop_hook.py")

def has_hook(path):
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except Exception:
        return False
    for g in (d.get("hooks", {}) or {}).get("Stop", []) or []:
        for h in g.get("hooks", []) or []:
            if "stop_hook.py" in str(h.get("command", "")):
                return True
    return False

def install(path):
    d = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
        except Exception:
            print("cannot parse %s: fix it by hand first" % path); return False
        shutil.copy(path, path + ".bak")
    if has_hook(path):
        print("already installed: " + path); return True
    d.setdefault("hooks", {}).setdefault("Stop", []).append({"hooks": [{"type": "command", "command": CMD}]})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=2)
    print("installed: " + path); return True

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--project", default="."); ap.add_argument("--user", action="store_true"); ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    paths = [os.path.join(os.path.abspath(a.project), ".claude", "settings.json")]
    if a.user: paths.append(os.path.expanduser("~/.claude/settings.json"))
    allp = paths + [os.path.expanduser("~/.claude/settings.json")]
    if a.check:
        ok = any(has_hook(p) for p in allp); print("STOP HOOK: " + ("installed" if ok else "NOT INSTALLED (the gate is only advice)")); sys.exit(0 if ok else 1)
    ok = all([install(p) for p in paths])
    print("Restart the session or open /hooks once so the tool loads it. Check with --check.")
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
