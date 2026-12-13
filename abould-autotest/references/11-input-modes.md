# 11 Input modes: adapt to what you were given

Use at intake and whenever an input turns out to be missing. Goal: run everything that CAN run with the inputs in hand, skip what cannot, say so once in the report, and never stall on a missing item.

## Contents
1. Detect the inputs
2. What runs with which input
3. Black-box substitutes for code-based checks
4. The never-stuck rule
5. URL-only specifics
6. Verdict and report when inputs are missing
7. If an input arrives later
8. Business flows with missing inputs

## 1. Detect the inputs
At intake write `inputs:` in `qa/project.yaml` (each `yes`, `no` or `unknown`): `url`, `code`, `mobile_build`, `prd`, `test_accounts`, `backend_access` (database, cloud console), `ci`, `devices`. Treat `unknown` as `no` for planning. Do not ask the owner for a missing input before starting. Put it on the "missing" list of the intake message (SKILL.md section 1) and carry on with the rest.

## 2. What runs with which input
Type numbers refer to `00-testing-types-index.md`. Safety rules of SKILL.md section 0 apply to every row; a URL that points at production (E3) is read-only.

| Input you have | Runs | Skipped (reason code) |
|---|---|---|
| **URL only** | Functional 1-10 on public pages and any open sign-up; UI/UX 55-66; accessibility 59; compatibility 67, 70, 72; web performance 11, 19 (single user on E3); smoothness 102-106; headers, TLS, cookies, CORS 30; security that works from outside 24-30, 34 (only with accounts or on staging), 21 on staging with approval; SEO 151; PWA 152; consent 157; regional reachability 172; caching 178, pagination 179, loading states 180, smoothness 181 (via network tab and throttling); exploratory 110; smoke 107 | Code-level 122-135 and 20, 173 (`needs_code`); database 46-54 (`needs_backend`); mobile types 74-91 (`needs_build`); role types 25, 26, 146, 147 beyond what accounts allow (`needs_creds`) |
| **Code only** | Static analysis (SKILL.md section 3), code review, dependency and secret scans, rules files; build and run locally if feasible, then treat it as E0 and run live types against that | Live-only types against a real site (`needs_url`); real-device types (`needs_device`) |
| **PRD only** | Rule matrix, case writing, traceability 176 | Everything that needs a running product (`needs_url` or `needs_build`) |
| **Mobile build only** | Mobile types 74-91 on an emulator, package checks, 32 static on the package, black-box API from the app's traffic | Server-side code types (`needs_code`) |
| **No test accounts** | Visitor flows, public pages, sign-up and forgot-password forms (no submit on E3), role-less security checks | Logged-in flows, roles, tenant isolation (`needs_creds`), listed per role |
| **No database or console access** | API-visible integrity, constraints through the API, pagination and cache behaviour through responses | Schema, migrations, indexes, backups (`needs_backend`) |
| **No PRD** | Reconstruct rules from the live app and label them "reconstructed"; write `qa/flows.csv` and `qa/flows.md` (flow map) from tabs, buttons, money screens, empty states, legal copy and network fields (12 section 3) and put every guessed rule in the assumption register | Nothing is skipped; findings that depend on intent become D-numbered decisions |

## 3. Black-box substitutes for code-based checks
Use these instead of skipping when a URL exists (all are read-only and in the target's own scope):

| Code-based check | Substitute without code | Label |
|---|---|---|
| Secret scan of the repo (23) | Scan served JS bundles, source maps, `.well-known`, public config files and API responses for keys, tokens and internal URLs | Confirmed if the value is visible and works as a secret; mask it |
| SAST (20) | Skip. Instead, injection and error-handling probes through forms and API calls on staging (27, 96) | Findings cite URL and request, not file and line |
| Dependency scan (22) | Fingerprint client libraries and versions from the bundle and page; check against public advisories | Inferred unless the vulnerable behaviour is reproduced |
| Rules or permissions (31) | With an approved test project only, probe unauthenticated reads and writes with the client config's own public API key | Staging or test project only |
| Bundle analysis (134) | Size, source-map exposure, unused code by coverage in DevTools | Confirmed (measured) |
| Architecture review (132) | Skip; note "code not reviewed" | n/a |
| Database integrity (47, 48) | Try duplicates, bad types, concurrent calls through the API; read the error shape | Confirmed if reproduced |

## 4. The never-stuck rule
1. A thread that hits a missing input, a login it may not complete, a CAPTCHA, a prompt it may not answer, or any step it cannot do safely stops that case at once: status `blocked` with the reason code (`needs_code`, `needs_build`, `needs_backend`, `needs_url`, `needs_creds`, `needs_device`, `needs_prd`, `needs_go_ahead`, `env_fault`, `other`), then it starts the next case.
2. Hard cap per case: 2 failed attempts or 10 minutes, whichever comes first, then `blocked` with the reason. No retry loops, no guessing credentials, no asking the owner in the middle of a packet.
3. A blocked case never holds up another. The lead groups all blockers by reason code and asks the owner once, in the owner sheet, with the exact thing that would unlock each group.
4. A whole type that cannot run gets one row in the "Skipped because of missing input" table (type, reason code, what would unlock it, who can provide it), not hundreds of blocked cases. Generate no cases for it.

## 5. URL-only specifics
- **Find the surface:** start at the URL, then read `robots.txt` and `sitemap.xml`, walk every nav link, collect routes and API calls from the network tab and the JS bundle. Build the inventory (SKILL.md 2b) from what you see.
- **Infer roles** from the UI (sign-up options, role names on screens, admin paths that answer 401 or 403). Do not guess credentials.
- **Findings** use URL, screen and request. No file or line. The fix hint says "likely cause" and is a guess unless proven.
- **What is an environment?** Unknown means E3. Most URL-only runs are E3 or unknown: read-only, no form submits that create data, single-user timing, at most 5 parallel read calls. Say which writes were skipped because of that.
- **Server-side problems you cannot prove** (needs logs or code) are Inferred, listed in the appendix, never in the score.

## 6. Verdict and report when inputs are missing
- P0 coverage is measured over rows that could be tested with the inputs given. Skipped types are listed, never counted as passed.
- The verdict line always ends with "Not assessed: <areas>" naming each skipped group and its missing input, for example "Not assessed: code quality and database (no code access)".
- READY is allowed for the tested surface only, and the owner sheet states that. If the skipped group holds P0 risk (money, auth, tenant isolation) the verdict is at best READY WITH CONDITIONS and the condition names the missing input.
- The report has a "Skipped because of missing input" table and the intake message already told the owner what to supply to unlock each row.

## 7. If an input arrives later
When code, accounts, a build or a PRD arrives mid-run or between runs, add packets for the skipped types (mode: resume, SKILL.md 1c), re-plan only those rows, and update the verdict. Do not redo finished work.

## 8. Business flows with missing inputs (v2.10)
A missing input never removes a business flow from the case set; it changes `env_need` and `status` only.
| Missing | What still happens | Case marking |
|---|---|---|
| No PRD | Flow map reconstructed from the live app; rules in the assumption register; owner questions on the sheet (commission, refund destination, cancellation windows, payout minimum) | Expected values carry `assumption` ids; a changed answer edits numbers, not structure |
| No second account | Cases for the other side are still written (provider accepts, client sees) | `env_need=two_accounts`, `blocked`, `needs_creds`, `unblock_ask` = the second guided sign-in (batched at intake) |
| No payment test mode or sandbox | Pay, decline, 3DS, refund, dispute, payout, wallet cases are written with numbers; only the payment step is parked | `env_need=test_payment_mode`, `needs_go_ahead`, ask = "gateway in test mode plus the test method"; every non-payment step of the flow still runs (booking, accept, chat, cancel before payment) |
| Owner-only bank step (payout set-up) | Withdrawal cases written; balance and Withdraw-disabled rules still checked | `env_need=real_bank`, `needs_go_ahead` with ask kind `bank_or_id` |
| No admin access | Dispute resolution, verification approval, rate change cases written | `env_need=admin_access`, `needs_creds`, ask = admin sign-in or an approval by the owner |
| No clock control | Window and expiry cases written with the boundary times | `env_need=clock`, `time_gated`, retest scheduled; test what a date picker allows (booking more than 24 h ahead) now |
| URL only on E3 (read only) | Write cases written and marked; read-only checks of the same flow run (price display, tabs, empty states, disabled buttons) | `env_need=writes`, `needs_go_ahead`; the owner can promote the environment (1a) to run them |
| Own tagged accounts on a confirmed test server (E1) | Create service, book, accept, chat, cancel, review between your own accounts RUN; they are not parked on the owner | Run them with tags and cleanup (SKILL.md 0 rules 9 and 16) |
The report's "Major flow coverage" table shows every flow with run and planned-blocked counts; the verdict says "Not assessed: <flow>" for a flow with no run case.
