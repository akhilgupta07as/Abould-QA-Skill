---
name: load-testing
description: Plan, script, run and report load and performance tests with k6 for websites, APIs, mobile app (APK) backends and SAP (Fiori, OData, SOAP, REST). Use whenever the user asks for load, stress, spike, soak or performance testing, asks how many users a system can handle, shares k6 results to analyse, or wants a k6 script, even if they do not say "load testing".
---

# Load testing with k6

The reader of the output is a tester. Give numbers, the failing requests and the next check to make.

## 1. Collect inputs
Ask only for what is missing:
- Target type: website, API, APK, SAP. Read the matching file in `references/`.
- URLs or endpoints, and the user journeys that matter most
- Test environment, and how to log in (test accounts only)
- Expected concurrent users or requests per second, and test duration
- Pass/fail limits. If none are given, propose p95 under 2000 ms and errors under 1%, and label them as assumed in the report.

## 2. Safety gate
Load testing can take a system down, so before any run get a clear confirmation of:
- ownership or written permission for this exact target
- the environment (prefer non-production; production needs an agreed time window)
- the maximum number of users
- a contact who can stop the test

Without this, write the script but do not run it. Keep passwords and tokens in environment variables, never in the config, script or report. Requests that change data need `"allow_writes": true` and test data that can be thrown away.

## 3. Prepare
Copy `assets/config.example.json` and fill it in. `scripts/load_test.js` reads it, so most tests need no code changes. Edit a copy of the script only for flows it cannot express (chained IDs, file upload).

| Config field | Meaning |
|---|---|
| `base_url` | Target host |
| `requests[]` | `name`, `method`, `path`, optional `headers`, `body`, `expect_status`, `expect_text` |
| `login` | Optional: `path`, `body`, `token_field` (e.g. `data.token`) |
| `headers` | Sent on every request |
| `sap_csrf_path` | SAP only, see `references/sap.md` |
| `target_vus`, `max_vus` | Expected users, and the hard cap |
| `think_time_s` | Pause between actions |
| `p95_ms`, `error_rate` | Pass/fail limits |
| `allow_writes` | Must be true for any method other than GET, HEAD, OPTIONS |

`${NAME}` inside any string is replaced by the environment variable `NAME`.

## 4. Run
Check that k6 is installed (`k6 version`) and that the target is reachable from where you are. If not, give the user the files and commands to run on their machine or test server.

Always run smoke first. Move on only if it passes, because a broken script under load produces meaningless numbers.

```bash
k6 run -e CONFIG=./config.json -e PROFILE=smoke -e CONFIRM_AUTHORIZED=yes -e SUMMARY=smoke.json scripts/load_test.js
```

| Profile | Users | Use it for |
|---|---|---|
| smoke | 1 for 1 min | Script and environment work |
| load | ramps to target, holds 10 min | Expected traffic |
| stress | steps to 2x target | Finding the breaking point |
| spike | jumps to 3x target | Sudden surge |
| soak | target for 2 h | Leaks and slow degradation |

All are limited by `max_vus`. The run stops by itself if errors pass 10%.

`open()` in k6 resolves paths relative to the script, so pass `CONFIG` as an absolute path if unsure.

## 5. Report
```bash
python scripts/make_report.py load.json --out report.md
```
Then fill the two sections the script leaves open:
- **Findings**: what failed or slowed down, citing numbers from the report
- **Next checks**: what the tester should retest or ask the server team for

A k6 result shows symptoms, not causes. Name a bottleneck (database, CPU) only if server monitoring data supports it; otherwise list it as something to check. If the report shows the run was stopped early or a profile never reached its user target, say so first.
