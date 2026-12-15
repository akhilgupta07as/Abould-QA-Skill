# scripts/

Python 3 standard library only. No third-party packages. No network except `qa_http.py`, and that only reaches hosts in its allow-list. Run with `python3 -I scripts/<name>.py` so a stray file in the current folder cannot shadow a module. Tested by `evals/run_script_tests.sh` (results in `evals/results.md`).

| File | What it does | Exit codes |
|---|---|---|
| `findings.schema.json` | T1 finding schema (draft-07 subset). Same text as `references/09-templates.md` T1. | n/a |
| `results.schema.json` | T2 case-result schema. | n/a |
| `merge_findings.py` | Merges per-packet `qa/findings/*.json` and `qa/results/*.json`. Key = finding `id` or `case_id`. Verifier-verified beats unverified, then newest `ts`. A different build is appended to `status_history`, never overwritten. A same-build `fail` to `pass` without evidence is refused. Writes a `conflicts` list and totals. `--summary` prints counts only (what the lead reads). `--strict` exits 2 on conflicts. Ignores its own earlier output. | 0 ok, 2 strict failure |
| `validate_findings.py` | Validates findings and results against the schemas without external packages. Extra rules: confirmed needs 2 passes and evidence, intermittent needs attempts > passes >= 1, `where` must name something, blocked needs a reason, deferred needs `retry_after`, waived needs the user's quote, duplicate `dedupe_key`, orphan case IDs (`--cases`), blocked-share warning, secret-looking values warning. | 0 ok, 1 errors, 2 usage |
| `check_cases.py` | Completeness gate and case lint for `qa/cases.csv` against `inventory.csv` and `requirements.csv`: uncovered inventory rows, uncovered requirements, orphan cases, duplicates, missing or vague expected, P0 without a negative case. Prints raw vs effective case counts. | 0 clean, 1 errors, 2 unreadable |
| `scrub.py` | Masks private keys, JWTs, Bearer/Basic tokens, AWS/Google/GitHub/Slack/Stripe/SendGrid key shapes, `password=`/`token:` pairs, URL credentials and secret query parameters, emails, phone numbers and card-like numbers (Luhn or 4-4-4-4). Walks JSON so values under secret-like keys are masked whatever they look like. `--check` changes nothing and exits 1 if anything is found (use it as the delivery gate); `--out DIR` writes masked copies; `--inplace` overwrites; `-` filters stdin to stdout. Idempotent. Keeps at most 4 leading characters of a secret. Binary evidence (PNG, HAR screenshots) is not scanned: review images by eye. | 0 clean or done, 1 `--check` found something |
| `qa_http.py` | The safe HTTP wrapper. Default deny: host must be in `allowed_hosts` in `qa/project.yaml` (`--allow` works for localhost only; a remote host can never be added from the command line). E3 and an E2 without a complete `environment_approval` are read only. Production hosts need `--read-only` and GET/HEAD. Fence list and the words dev/simulate/reset/trigger/cron/seed/debug/test in the path are refused on E1 to E3 unless named by `--approve-fenced`. E2/E3 writes must be on the allowed-writes list. Every state-changing call on E1 to E3 needs `--undo`. Shared pacing across agents (file lock), redirects never followed, first 5xx or 429 opens a circuit for that host for all agents (default 300 s, `Retry-After` honoured). Every attempt, allowed or blocked, appends a row with masked headers to `qa/ledger.jsonl`. `--dry-run` runs the checks and sends nothing. Config is a small YAML subset in `qa/project.yaml` (see the docstring). | 0 sent, 2 refused, 3 circuit open, 5 target said 5xx/429, 6 network error |
| `qa_browser_guard.js` | Browser-side twin of qa_http.py: `qaFetch(method,url,{undo})` with the same policy and ledger rows, plus `qaRouteGuard` for Playwright. Test: `evals/fixtures/browser_guard.test.js` (needs node). | n/a |
| `_compat.py` | Imported by validate and merge: accepts the short finding form (label, k_of_n, commit, issue, code-review IDs like H-03). Not run directly. | n/a |
| `build_report_skeleton.py` | Reads the merged file (and optional `coverage.json`, ledger) and writes the numbers the PDF builder needs: severity tiles, counts by label, per-type scorecard, score (start 100, minus 20/8/3/1, per-area cap 40, any Critical caps the grade at D), mechanical verdict (NOT READY / READY WITH CONDITIONS / READY / NOT ASSESSABLE), owner-sheet numbers, production-contacted count, residual state, seeded spot-check picks. | 0 |

## Typical sequence for the lead

```bash
python3 -I scripts/check_cases.py --cases qa/cases.csv --inventory qa/inventory.csv --requirements qa/requirements.csv
# per packet, by the tester:
python3 -I scripts/qa_http.py --config qa/project.yaml --agent tester-1 GET https://staging.example.test/api/health
python3 -I scripts/validate_findings.py qa/findings/P01.json qa/results/P01.json --cases qa/cases.csv
# by the lead after every packet:
python3 -I scripts/merge_findings.py --in qa/findings --in qa/results --out qa/merged.json --summary
# at the end:
python3 -I scripts/scrub.py qa --check
python3 -I scripts/build_report_skeleton.py --merged qa/merged.json --coverage qa/coverage.json --ledger qa/ledger.jsonl --out qa/report_data.json
```

## qa/project.yaml keys read by qa_http.py

```yaml
env_class: E1                # E0 | E1 | E2 | E3 (unknown or missing = E3)
allowed_hosts: [staging.example.test, "*.example.test", "127.0.0.1:8765"]
production_hosts: [app.example.test]
fence_list: [/billing/dev/simulate]
approved_fenced: []          # only what qa/APPROVAL.md names
allowed_writes: ["POST /api/orders"]
rate_limits:
  per_second: 2
```

## Known limits

- `qa_http.py` guards only the traffic that goes through it. Browser traffic goes through `qa_browser_guard.js` (`qaFetch` helper with the same policy, ledger rows in `window.__qaLedger`, plus a Playwright `qaRouteGuard`). Cases that cannot use either are marked blocked, reason `needs_guard`.
- `scrub.py` is pattern-based: it will miss secrets with no recognisable shape and no secret-like key. It is a gate, not proof; keep reviewing evidence by eye.
- Phone and card detection can over-mask long digit strings. Over-masking is accepted; under-masking is not.


## form_to_project.py
Converts the one-page project form (`references/PROJECT-FORM.txt`) to `qa/project.yaml`. Exit 0 ok, 1 blocking problems, 2 unreadable, 3 secret refused.

## qa_report_pdf.py
Builds the fixed-layout Abould PDF and optional xlsx workbook from `merged.json` and `report_data.json`. Needs reportlab (workbook: openpyxl, Pillow). Exit 4 scrub hit, 5 missing evidence (strict), 6 undrawable characters (strict).

## qa_login.py
Automatic sign-in with TEST accounts on E0/E1 only. Commands: store, check, login, header. Credentials live only in the environment or `qa/.auth/credentials.env` (0600). Exit 2 refused, 3 no credentials, 4 sign-in failed, 5 target error, 6 Playwright missing (browser style).

## qa_runner.py
Packet planning, claims, heartbeats, retries, resume, status and one-command finish (validate, merge, report data, PDF, workbook). Exit 7 session budget, 8 none free, 9 all done, 3/4 incomplete results.

## qa_typeplan.py and build_types_catalog.py

`qa_typeplan.py init|status|resolve` builds `qa/types.json` (181 testing types, planned/skipped/na/human/decide) from `qa/project.yaml` inputs, using `references/types-catalog.json` (rebuilt by `build_types_catalog.py` from the index). The stop gate refuses to pass while a planned type has no case (R8), the inventory has an uncovered row (R9), or there are fewer cases than planned types plus inventory rows (R10).

## qa_stopgate.py
The "may I stop now?" gate. Exit 0 DONE, 10 OWNER_ONLY (send one batched ask), 1 KEEP_WORKING (do the listed work, never ask permission). `--message FILE` rejects hand-back phrases ("if you want", "want me to", "should I"). `qa_runner.py finish` runs it first and refuses with exit 11 while work remains.

## gen_regression.py
Turns findings and passing results that carry a `regression` block into Python API tests, Playwright specs, Maestro flows and a GitHub Actions workflow.

## qa_web.py
Guarded Playwright runner helper: reads `qa/project.yaml`, enforces host allow-list, production read-only, fence list, and E3 read-only at `context.route`, injects `qa_browser_guard.js`, logs to `qa/ledger.jsonl`, executes optional multi-step `--steps` JSON flows, runs optional `--axe-js` WCAG checks, and captures screenshots, optional video, console/page/HTTP errors, and basic DOM/a11y checks as JSON. Exit 0 ok, 1 step assertion failed or usage, 2 refused by policy, 6 Playwright missing.

## qa_static.py
Runs installed static security/dependency scanners (`gitleaks`, `osv-scanner`) against a repo, masks secret hits via `scrub.mask`, saves tool evidence, and writes schema-valid T1 findings to `qa/findings/code-review.json`.
