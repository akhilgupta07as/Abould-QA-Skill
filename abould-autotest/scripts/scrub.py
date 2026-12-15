#!/usr/bin/env python3
"""scrub.py - mask secrets, tokens, emails, phone numbers and card-like numbers in text and JSON. Standard library only.

Usage:
  scrub.py PATH [PATH...] [--out DIR | --inplace] [--check] [--keep-email-domain example.test ...] [--report]

  PATH      file or directory (text-like files: .json .jsonl .md .txt .csv .log .yaml .yml .har .html .xml)
  --out     write masked copies under DIR (mirrors relative names)
  --inplace overwrite (a .bak is NOT kept: scrub copies, not originals, in normal use)
  --check   change nothing; exit 1 if anything maskable is found (use as the pre-delivery gate)
  --report  print counts per kind and per file
  stdin:    with PATH "-" reads stdin and writes masked text to stdout

Masks: private keys, JWTs, Bearer/Basic tokens, cloud and API key shapes (AWS, Google, GitHub, Slack, Stripe, SendGrid),
key=value / "key": "value" pairs whose key looks secret, URL userinfo and secret query params, emails, phone numbers,
card-like numbers (Luhn valid, or 4-4-4-4 style groups). JSON is walked so values under secret-like keys are masked
whatever they look like. Masking keeps at most the first 4 characters of a secret (SKILL.md rule 8).
"""
import argparse, collections, json, os, re, shutil, subprocess, sys

SECRET_KEY = re.compile(r"(?i)(pass(word|wd)?|pwd|secret|token|api[_-]?key|apikey|auth(orization)?|cookie|set-cookie|"
                        r"private[_-]?key|client[_-]?secret|access[_-]?key|session(id)?|otp|pin|cvv|cvc|bearer)")
TEXT_EXT = {".json", ".jsonl", ".md", ".txt", ".csv", ".log", ".yaml", ".yml", ".har", ".html", ".xml", ".env", ".ini", ".cfg", ".sh", ".py", ".js", ".mjs", ".ts"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def mask(s, keep=4):
    s = str(s)
    if len(s) <= keep + 2:
        return "[MASKED]"
    return s[:keep] + "[MASKED]"


def luhn(digits):
    t, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9: d -= 9
        t += d; alt = not alt
    return t % 10 == 0


# (kind, regex, replacement-function)
PATTERNS = []

def add(kind, rx, fn):
    PATTERNS.append((kind, re.compile(rx), fn))

add("private_key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)", lambda m: "[MASKED PRIVATE KEY]")
add("jwt", r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}\b", lambda m: m.group(0)[:4] + "[MASKED JWT]")
add("bearer", r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}", lambda m: m.group(1) + " [MASKED]")
add("aws_key", r"\b(AKIA|ASIA)[0-9A-Z]{16}\b", lambda m: m.group(0)[:4] + "[MASKED]")
add("google_key", r"\bAIza[0-9A-Za-z_-]{30,}\b", lambda m: "AIza[MASKED]")
add("github_token", r"\b(ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}\b", lambda m: m.group(0)[:4] + "[MASKED]")
add("slack_token", r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b", lambda m: "xox[MASKED]")
add("stripe_key", r"\b(sk|rk|pk)_(live|test)_[A-Za-z0-9]{10,}\b", lambda m: m.group(0)[:8] + "[MASKED]")
add("sendgrid_key", r"\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\b", lambda m: "SG.[MASKED]")
add("url_userinfo", r"(?i)\b([a-z][a-z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@", lambda m: m.group(1) + m.group(2) + ":[MASKED]@")
add("url_secret_param", r"(?i)([?&](?:token|access_token|api_key|apikey|key|secret|password|sig|signature|code)=)([^&\s\"']+)",
    lambda m: m.group(1) + mask(m.group(2), 0))
add("kv_secret", r"(?i)(?P<k>[\"']?[A-Za-z0-9_.-]*(?:pass(?:word|wd)?|pwd|secret|token|api[_-]?key|apikey|private[_-]?key|authorization|cookie|session(?:id)?)[A-Za-z0-9_.-]*[\"']?\s*[:=]\s*)(?P<q>[\"']?)(?P<v>[^\s\"',;}&]{4,})(?P=q)",
    lambda m: m.group(0) if ("[MASKED" in m.group("v") or m.group("v").startswith("MASKED") or m.group("v") in ("Bearer", "Basic")) else m.group("k") + m.group("q") + mask(m.group("v")) + m.group("q"))
add("email", r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", None)  # handled specially for keep domains
add("card", r"\b(?:\d[ -]?){12,18}\d\b", None)  # luhn
add("phone", r"(?<![\w.])(?:\+|00)\d{1,3}[\s().-]?\d{1,4}(?:[\s().-]?\d{2,4}){2,4}\b|(?<![\w.])\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b", None)


class Scrubber:
    def __init__(self, keep_domains=()):
        self.keep = {d.lower() for d in keep_domains}
        self.counts = collections.Counter()

    def text(self, s):
        for kind, rx, fn in PATTERNS:
            if kind == "email":
                def f(m, kind=kind):
                    dom = m.group(0).split("@")[-1].lower()
                    if dom in self.keep: return m.group(0)
                    self.counts[kind] += 1
                    return "[MASKED EMAIL]"
                s = rx.sub(f, s)
            elif kind == "card":
                def f(m, kind=kind):
                    digits = re.sub(r"\D", "", m.group(0))
                    grouped = re.fullmatch(r"\d{4}([ -])\d{4}\1\d{4}\1\d{3,4}", m.group(0)) is not None
                    if 13 <= len(digits) <= 19 and (luhn(digits) or grouped):
                        self.counts[kind] += 1
                        return "[MASKED CARD ****" + digits[-4:] + "]"
                    return m.group(0)
                s = rx.sub(f, s)
            elif kind == "phone":
                def f(m, kind=kind):
                    digits = re.sub(r"\D", "", m.group(0))
                    if 9 <= len(digits) <= 15:
                        self.counts[kind] += 1
                        return "[MASKED PHONE]"
                    return m.group(0)
                s = rx.sub(f, s)
            else:
                def f(m, kind=kind, fn=fn):
                    out = fn(m)
                    if out != m.group(0):
                        self.counts[kind] += 1
                    return out
                s = rx.sub(f, s)
        return s

    def obj(self, o, key=None):
        if isinstance(o, dict):
            return {k: self.obj(v, k) for k, v in o.items()}
        if isinstance(o, list):
            return [self.obj(v, key) for v in o]
        if isinstance(o, str):
            if key and SECRET_KEY.search(key) and o not in ("", "[MASKED]") and "[MASKED" not in o:
                self.counts["json_secret_key"] += 1
                return mask(o)
            return self.text(o)
        return o


def iter_files(paths, exts=TEXT_EXT):
    for p in paths:
        if os.path.isdir(p):
            for root, _d, names in os.walk(p):
                for n in sorted(names):
                    if os.path.splitext(n)[1].lower() in exts:
                        yield os.path.join(root, n), os.path.relpath(os.path.join(root, n), p)
        elif os.path.isfile(p) and (exts is TEXT_EXT or os.path.splitext(p)[1].lower() in exts):
            yield p, os.path.basename(p)


def process_file(sc, path):
    raw = open(path, encoding="utf-8", errors="replace").read()
    if path.lower().endswith(".json"):
        try:
            return json.dumps(sc.obj(json.loads(raw)), indent=2, ensure_ascii=False) + "\n"
        except ValueError:
            pass
    if path.lower().endswith(".jsonl"):
        out = []
        for line in raw.splitlines():
            try:
                out.append(json.dumps(sc.obj(json.loads(line)), ensure_ascii=False))
            except ValueError:
                out.append(sc.text(line))
        return "\n".join(out) + "\n"
    return sc.text(raw)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out"); ap.add_argument("--inplace", action="store_true")
    ap.add_argument("--check", action="store_true"); ap.add_argument("--report", action="store_true")
    ap.add_argument("--keep-email-domain", action="append", default=[])
    ap.add_argument("--check-images", action="store_true", help="OCR-scan screenshots via tesseract if installed")
    ap.add_argument("--require-ocr", action="store_true", help="fail (exit 2) if --check-images is set and tesseract is missing")
    a = ap.parse_args(argv)
    sc = Scrubber(a.keep_email_domain)
    if a.paths == ["-"]:
        sys.stdout.write(sc.text(sys.stdin.read())); return 0
    if not (a.out or a.inplace or a.check):
        ap.error("choose --out DIR, --inplace or --check")
    per_file = {}
    for path, rel in iter_files(a.paths):
        before = sum(sc.counts.values())
        new = process_file(sc, path)
        n = sum(sc.counts.values()) - before
        if n: per_file[rel] = n
        if a.check: continue
        if a.inplace:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(new)
        else:
            dst = os.path.join(a.out, rel); os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write(new)
    ocr_status = "not_requested"
    if a.check_images:
        tess = shutil.which("tesseract")
        if not tess:
            ocr_status = "skipped (tesseract not installed)"
            if a.require_ocr:
                print("tesseract is required for --require-ocr", file=sys.stderr)
                return 2
        else:
            ocr_status = "ok"
            for path, rel in iter_files(a.paths, IMG_EXT):
                r = subprocess.run([tess, path, "stdout"], capture_output=True, text=True, check=False)
                if r.returncode == 0 and r.stdout:
                    before = sum(sc.counts.values())
                    sc.text(r.stdout)
                    n = sum(sc.counts.values()) - before
                    if n: per_file[rel + " (ocr)"] = n
    total = sum(sc.counts.values())
    if a.report or a.check:
        print(json.dumps({"total": total, "by_kind": dict(sc.counts), "by_file": per_file, "ocr": ocr_status}, indent=2))
    if a.check:
        return 1 if total else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
