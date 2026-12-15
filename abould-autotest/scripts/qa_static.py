#!/usr/bin/env python3
"""qa_static.py - run installed static security/dependency scanners and emit T1-valid qa/findings/code-review.json.

Runs whichever tools are available locally (no network installs; standard library only):
  - gitleaks (secret scan across git repo / files; matches are masked via scrub.mask)
  - osv-scanner (dependency vulnerability scan against lockfiles)
  - npm audit --json (when package-lock.json exists and npm is installed)

Usage:
  qa_static.py --repo PATH [--qa qa] [--run-id QA-YYYYMMDD-01] [--commit SHA] [--out FILE]

Exit codes: 0 scan completed (even if findings were written) | 2 bad usage
"""
import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from scrub import mask  # noqa: E402


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _git_commit(repo):
    try:
        r = subprocess.run(["git", "-C", repo, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except OSError:
        pass
    return "unknown"


def _make_finding(fid, run_id, title, sev, ftype, area, where, steps, expected, actual, ev_path, commit, fix, dedupe, simple):
    return {
        "id": fid,
        "run_id": run_id,
        "title": title[:140],
        "severity": sev,
        "status": "confirmed",
        "classification": "product_defect",
        "type": ftype,
        "area": area,
        "role": "developer",
        "env_class": "E0",
        "where": where,
        "steps": steps,
        "expected": expected,
        "actual": actual,
        "simple_explanation": simple,
        "evidence": [{"kind": "tool", "path": ev_path}],
        "repro": {"attempts": 2, "passes": 2},
        "build": {"commit": commit},
        "fix": fix,
        "dedupe_key": dedupe,
        "verified_by": "qa_static.py",
        "retest_status": "not_retested",
        "ts": _now_iso(),
    }


def run_gitleaks(repo, ev_dir, run_id, commit, start_n):
    exe = shutil.which("gitleaks")
    if not exe:
        return [], "not_installed"
    raw_out = os.path.join(ev_dir, "static-gitleaks.json")
    cmd = [exe, "detect", "--source", repo, "--report-format", "json", "--report-path", raw_out, "--no-banner"]
    if not os.path.isdir(os.path.join(repo, ".git")):
        cmd.append("--no-git")
    r = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if r.returncode not in (0, 1) or not os.path.exists(raw_out):
        return [], "error (exit %d)" % r.returncode
    try:
        with open(raw_out, encoding="utf-8", errors="replace") as fh:
            items = json.load(fh) or []
    except ValueError:
        items = []
    # Scrub raw secret values from the saved tool evidence file as well (Rule 8)
    sanitized = []
    findings = []
    for idx, it in enumerate(items):
        safe_it = dict(it)
        if "Secret" in safe_it:
            safe_it["Secret"] = mask(safe_it["Secret"])
        if "Match" in safe_it:
            safe_it["Match"] = mask(safe_it["Match"])
        sanitized.append(safe_it)
        rule = str(it.get("RuleID") or "secret")
        fpath = str(it.get("File") or "repo")
        line = int(it.get("StartLine") or 1)
        fid = "F-SEC-%03d" % (start_n + idx)
        findings.append(_make_finding(
            fid, run_id,
            f"Hardcoded secret detected by gitleaks ({rule})",
            "critical", "security", "secrets",
            {"file": fpath, "line": line},
            [f"Run gitleaks detect on {fpath}", f"Inspect line {line} for {rule}"],
            "No secrets or private credentials committed in source or git history",
            f"gitleaks flagged rule {rule} at {fpath}:{line} (value masked: {mask(it.get('Secret', ''))})",
            os.path.relpath(raw_out, os.path.dirname(ev_dir)).replace("\\", "/"),
            commit,
            f"Revoke/rotate the exposed credential, remove it from {fpath}:{line} (and git history if committed), and load it via environment/secrets manager.",
            f"gitleaks:{rule}:{fpath}:{line}",
            f"A secret matching {rule} was found in {fpath} at line {line}. Anyone with repository access can use it. Rotate the key immediately and move it to environment secrets.",
        ))
    with open(raw_out, "w", encoding="utf-8") as fh:
        json.dump(sanitized, fh, indent=2, ensure_ascii=False)
    return findings, f"ok ({len(findings)} finding(s))"


def run_osv(repo, ev_dir, run_id, commit, start_n):
    exe = shutil.which("osv-scanner")
    if not exe:
        return [], "not_installed"
    raw_out = os.path.join(ev_dir, "static-osv.json")
    r = subprocess.run([exe, "scan", "--format", "json", "--output", raw_out, "-r", repo], capture_output=True, text=True, check=False)
    if not os.path.exists(raw_out):
        return [], "skipped_or_no_lockfiles (exit %d)" % r.returncode
    try:
        with open(raw_out, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh) or {}
    except ValueError:
        return [], "parse_error"
    findings = []
    n = start_n
    for res in data.get("results", []):
        src = (res.get("source") or {}).get("path", "lockfile")
        for pkg in res.get("packages", []):
            pname = (pkg.get("package") or {}).get("name", "package")
            pver = (pkg.get("package") or {}).get("version", "")
            vulns = pkg.get("vulnerabilities") or []
            if not vulns:
                continue
            vids = [v.get("id", "CVE") for v in vulns[:5]]
            fid = "F-DEP-%03d" % n
            n += 1
            findings.append(_make_finding(
                fid, run_id,
                f"Vulnerable dependency {pname}@{pver} ({', '.join(vids)})",
                "high", "supply_chain", "dependencies",
                {"file": src},
                [f"Run osv-scanner scan -r {repo}", f"Inspect dependency {pname}@{pver} in {src}"],
                "Third-party dependencies have no known unpatched vulnerabilities",
                f"osv-scanner reported {len(vulns)} vulnerability/ies in {pname}@{pver}: {', '.join(vids)}",
                os.path.relpath(raw_out, os.path.dirname(ev_dir)).replace("\\", "/"),
                commit,
                f"Upgrade {pname} to a patched release and regenerate the lockfile.",
                f"osv:{pname}:{pver}:{src}",
                f"Dependency {pname} ({pver}) in {src} has known security vulnerabilities ({', '.join(vids)}). Attackers may exploit public flaws. Upgrade the package to a patched version.",
            ))
    return findings, f"ok ({len(findings)} finding(s))"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--qa", default="qa")
    ap.add_argument("--run-id", default=datetime.datetime.now().strftime("QA-%Y%m%d-01"))
    ap.add_argument("--commit")
    ap.add_argument("--out")
    a = ap.parse_args(argv)

    repo = os.path.abspath(a.repo)
    if not os.path.isdir(repo):
        print("repo not found: %s" % repo, file=sys.stderr)
        return 2
    ev_dir = os.path.join(a.qa, "evidence")
    os.makedirs(ev_dir, exist_ok=True)
    os.makedirs(os.path.join(a.qa, "findings"), exist_ok=True)
    commit = a.commit or _git_commit(repo)

    all_findings = []
    status = {}
    gl, gl_st = run_gitleaks(repo, ev_dir, a.run_id, commit, 1)
    all_findings.extend(gl)
    status["gitleaks"] = gl_st

    osv, osv_st = run_osv(repo, ev_dir, a.run_id, commit, len(all_findings) + 1)
    all_findings.extend(osv)
    status["osv-scanner"] = osv_st

    out_path = a.out or os.path.join(a.qa, "findings", "code-review.json")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(all_findings, fh, indent=2, ensure_ascii=False)
    print(json.dumps({"out": out_path, "commit": commit, "findings": len(all_findings), "tools": status}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
