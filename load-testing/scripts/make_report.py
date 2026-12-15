#!/usr/bin/env python3
"""Turn the summary JSON from load_test.js into a tester's Markdown report."""
import argparse, json, re

p = argparse.ArgumentParser()
p.add_argument("summary")
p.add_argument("--out", default="report.md")
a = p.parse_args()

with open(a.summary, encoding="utf-8") as f:
    d = json.load(f)
m, run = d["metrics"], d.get("run", {})

def val(metric, key, default=None):
    return m.get(metric, {}).get("values", {}).get(key, default)

def ms(x):
    return "-" if x is None else f"{x:.0f}"

def pct(x):
    return "-" if x is None else f"{x * 100:.2f}%"

failed = [f"{name}: {expr}" for name, met in m.items()
          for expr, t in met.get("thresholds", {}).items() if not t["ok"]]
planned = run.get("planned_peak")
reached = val("vus", "max")
secs = d.get("state", {}).get("testRunDurationMs", 0) / 1000
total = val("http_reqs", "count", 0)

L = ["# Load test report", "",
     f"**Result: {'FAIL' if failed or not total else 'PASS'}**", "",
     f"- Target: {run.get('base_url', '-')}",
     f"- Profile: {run.get('profile', '-')}",
     f"- Highest users seen: {ms(reached)} (planned {planned}, cap {run.get('max_vus_allowed', '-')})",
     f"- Duration: {secs:.0f} s", ""]
if not total:
    L += ["> No requests were sent. Treat this run as invalid.", ""]
if reached is not None and planned and reached < planned:
    L += ["> The run did not reach its planned users.", ""]
want = run.get("planned_seconds")
if want and secs < want * 0.95:
    L += [f"> The run was stopped early ({secs:.0f} s of {want} s). Results cover only that period.", ""]
L += ["## Overall", "",
      "| Requests | Req/s | Avg ms | p50 ms | p90 ms | p95 ms | p99 ms | Max ms | Errors | Checks passed |",
      "|---|---|---|---|---|---|---|---|---|---|",
      f"| {total} | {val('http_reqs', 'rate', 0):.1f} | " +
      " | ".join(ms(val("http_req_duration", k)) for k in ("avg", "med", "p(90)", "p(95)", "p(99)", "max")) +
      f" | {pct(val('http_req_failed', 'rate'))} | {pct(val('checks', 'rate'))} |", "",
      "## By request", "",
      "| Request | Avg ms | p95 ms | p99 ms | Max ms | Errors |", "|---|---|---|---|---|---|"]
for key in m:
    g = re.fullmatch(r"http_req_duration\{name:(.*)\}", key)
    if g:
        n = g.group(1)
        L.append(f"| {n} | " + " | ".join(ms(val(key, k)) for k in ("avg", "p(95)", "p(99)", "max")) +
                 f" | {pct(val(f'http_req_failed{{name:{n}}}', 'rate'))} |")

def checks_in(group):
    yield from group.get("checks", [])
    for sub in group.get("groups", []):
        yield from checks_in(sub)

bad = [c for c in checks_in(d.get("root_group", {})) if c.get("fails")]
if bad:
    L += ["", "## Failed checks", "", "| Check | Failed | Passed |", "|---|---|---|"]
    L += [f"| {c['name']} | {c['fails']} | {c['passes']} |" for c in bad]
L += ["", "## Limits not met", ""] + ([f"- `{x}`" for x in failed] or ["- None"])
L += ["", "## Findings", "", "_To be filled in._", "", "## Next checks", "", "_To be filled in._", ""]

with open(a.out, "w", encoding="utf-8") as f:
    f.write("\n".join(L))
print(f"Report written to {a.out}")
