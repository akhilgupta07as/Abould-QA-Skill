# 08 Lessons from real runs and bug patterns (Gazar and Vatan, plus lessons from other client runs)

Safety precedence: `SKILL.md` section 0 wins over everything here. Everything below comes from Abould's own past runs, as summarised by the user from the project chats. It is experience, not an external standard, so treat thresholds as defaults and check each item against the real project.

Table of contents: A. Operating lessons (how runs go wrong) | B. Bug patterns to hunt on every project | C. Checks that were missing from earlier lists | D. Report and evidence rules | E. Environment items to demand at intake

## A. Operating lessons

A1. **The build can only reach production.** (a Flutter client app: the app hard-codes the production API and has no staging target.) Never test it as-is. Build a local-only variant: base URL through a compile-time define, local backend on localhost (Android emulator uses `10.0.2.2`, iOS simulator `localhost`), and keep the patch outside the user's branch (a `.patch` file; revert after because builds rewrite tracked files such as lock files). Add layered guards so a mistake cannot touch production: an in-app guard that refuses non-local hosts, emulator DNS sinkhole for the production domain, a proxy kill rule, and a connection monitor that must show 0 production connections at the end. Backend test scripts refuse to run unless the host is `localhost`. Report "production contacted: 0" with evidence from the ledger (`qa/ledger.jsonl`). If the owner has instead approved a live pre-launch environment (E2) in `qa/project.yaml` `environment_approval`, tagged reversible writes named in that approval are allowed there, but a local build is still preferred for risky or bulk cases.
A2. **Shared staging is also shared.** (a SaaS client: an unauthenticated dev "simulate billing cron" endpoint moved 9 real staging companies to past_due.) Before calling any endpoint, page or script whose name contains dev, simulate, reset, trigger, cron, seed, debug, test or admin-tools, classify it: read-only, or state-changing for other users. State-changing on a shared environment = needs the go-ahead list, or run it only against a throwaway company/tenant you created. Keep a **fence list** in `qa/project.yaml` of endpoints agents must never call, and give it to every agent. After an incident, add the endpoint to the fence list and tell the user at once.
A3. **Agents can take staging down.** (a SaaS client: login returned 500 for all inputs twice under concurrent agent load, blocking later tests.) Respect the target's real limits: read the rate limits first (for example auth 20 requests per 15 minutes per IP, shared by all agents), log in once per role and reuse tokens in a variable, stop that thread on the first 5xx or 429, back off, and tell the lead. No load on any live system, ever (SKILL.md rule 1): single-user timing and at most 5 parallel read calls on production (E3) and on a live pre-launch environment (E2) that the owner approved in `qa/project.yaml` `environment_approval`. Stepwise load ramps run only on E0 or E1, inside the intake rate limits, with a stop at the first 5xx/429 or the p95 limit. "Performance against the live API" is "Not tested: needs staging".
A4. **Browser sessions collide.** One session per origin and one tab per agent. Never swap tokens in localStorage between roles (rotating refresh tokens wipe the session). Re-define any helper (`window.api`) after every navigation. When the shell cannot reach staging (network allow-list), call the API from inside the browser with a `fetch` helper and keep tokens in JS variables, not files. Two agents sharing a tab forced 2FA re-enrolment of throwaway users: give each agent its own context.
A5. **Permission denials stall unattended runs.** (a Flutter client app: new Flutter SDK, writes to an official profile, a live-header request were refused; a SaaS client: DELETE calls, reading a PRD with test credentials.) At intake collect every approval in one message: toolchain first run, local writes, DELETE/cleanup on tagged records, reading the credential file. Agents never try to edit their own permission settings. Anything refused becomes "Not tested: needs approval X" with the exact action, not a retry.
A6. **Pin the toolchain.** Record SDK versions in the stack profile (Flutter/Dart, JDK, Node, Gradle, Xcode, simulator runtimes). one Flutter client needed Dart 3.13+ (three SDK swaps), a JDK 21 release build, a manually fetched Gradle, and `npm rebuild` because npm blocked install scripts. A committed lock file that does not reproduce is itself a finding. Keep pinned tools in the project's own tools folder; never touch the user's global SDKs.
A7. **Keep the computer awake.** Agents run on the user's Mac and stop when it sleeps or goes offline (a backend agent stopped overnight). Keep the host awake (macOS `caffeinate -dimsu`; Windows `powercfg /change standby-timeout-ac 0` or a keep-awake tool; Linux `systemd-inhibit --what=sleep <cmd>` (unverified)) for long runs, keep it online, write a checkpoint after every batch.
A8. **Checkpoint files per agent.** `CHECKPOINT-<area>.md` with the exact next step made resume work without restarting. Plans and results are saved in `qa/test-plans/` and `qa/results/` with one canonical copy; many timestamped copies caused inconsistent counts.
A9. **Verify the right code.** (a SaaS client: a static read of an old commit marked fixed items "not fixed" until the latest branches were pulled.) Before any fixed/not-fixed verdict: fetch and checkout the branch the dev named, record the commit hash, and prefer a live retest plus running the changed function from source. Label each item "confirmed by tester" or "dev notes only".
A10. **Developer fix claims need a split.** Keep three states: confirmed fixed (retested), fixed per dev (not retested), open/ruling needed. Do not merge them.
A11. **Open product decisions.** Testers assumed answers to unanswered questions (moderator permissions, whether Cancel Event should exist). Record each as D-numbered "open decision", state the assumption used, and list expected results that change if the answer changes. Never present an assumption as a defect.
A12. **Credentials pasted into chat.** If the user pastes a production login or passwords appear in chats, never use them, and add a report line "credentials appear in plain text in chat: rotate them". Do not copy them anywhere.
A13. **Side effects and cleanup.** Tag every created record with the run ID, keep a cleanup script (for example `cleanup-qa-<run>.sql`), and list what remains. Past runs left QA records, imported users and test emails behind. Cleanup that needs DELETE is requested through A5.
A14. **Seed once, reset with one script.** A script that creates QA accounts in every state (active x3, banned, soft-deleted, suspended, admin, moderator, deactivated admin) plus a README to rebuild the local environment from scratch made runs repeatable. Re-run it after tests that ban, delete or deactivate accounts. Repo seed users are often unverified and cannot log in; check this first. Setup order matters (for example `prisma db push` instead of drifting migrations; seed defaults before seeding data).
A15. **Scripted batches become the regression suite.** Node `.mjs` scripts per batch with `batch*-results.json`, refusing non-localhost targets, re-runnable after dev fixes. Keep them in `qa/tests/` and tell the user.
A16. **Worker plus verifier loop.** Require two reproductions per finding, and have a separate verifier re-run about 30 percent of rows. This caught overstated findings. Overstated severity is a defect in the report. Reconcile with SKILL.md section 7: Critical and High findings are always verified (100%), Medium and Low by a 30% seeded sample; an intermittent result is kept and labelled with k of n (see 98.A), never dropped for "not deterministic".
A17. **Local third-party stubs.** Cloudinary, FCM, Mailjet/SendGrid, Google sign-in, Stripe webhooks left unconfigured made uploads, push, email and Google sign-in untestable. Ask for sandbox keys, or stub them (mail catcher, local storage, mock server) and record "not tested with the real provider".
A18. **Do not stop at the first blocker.** Half of the Android and iOS plans never ran because testing was stopped mid-run. When time is short, compress to P0 only rather than stopping; state this in the report.
A19. **Where tests run.** Decide per target before the first packet: cloud shell (cannot reach private or region-blocked sites, proxy 403), the user's computer through the device tools (headless Playwright or Chromium there), the browser pane with a fetch helper (use when the shell cannot reach the target or the site needs the user's signed-in session), CI (matrix, scheduled). Probe reachability once (`curl -sI <url>` from the shell) and record the choice in STATE.md; if the shell cannot reach it, do not start with headless Playwright in the cloud. This replaces any older instruction to always use headless Chromium.
A20. **Environment fault versus product defect.** A provider outage (SMS, QPay, mail 503) or a login 500 under our own load is labelled `environment_fault`: retry later, check the ledger that our own load did not cause it, report separately from product defects. A real user would see the same outage on a live system, so still list it as a risk item. Never hide it as only Blocked.
A21. **Mid-run build drift.** Record build/commit with every result and re-check `/version`, bundle hash or `git rev-parse` at each packet start; if it changed, split the results by build and retest the touched items.

## B. Bug patterns to hunt on every project

These repeated across projects. Each is a check, not a finding: confirm on the real project. Any check that sends requests (fake tokens, oversized bodies, parallel requests, bursts) runs only on local or staging with test accounts and within the intake rate limits (SKILL.md section 0); on production, read only.

Authentication and sessions
- Social sign-in (Apple especially) accepted without server-side token verification: send a fake token carrying a test account's email (local or staging only).
- No rate limit on login, OTP or admin login even though a limiter exists in code (framework limiter configured but not applied globally; check whether any 429 ever occurs).
- OTP: unlimited live codes and unlimited guesses; older codes still valid; banned users able to use OTP login.
- Refresh tokens survive logout and password change; access tokens valid long after logout (30 days, 48 hours); refresh reuse not detected.
- A client-supplied flag that skips mandatory 2FA (for example `skip2FA`); client-side-only role checks.
- Deactivated or banned user keeps access for the cache lifetime (30 seconds): wait past it before judging.
- Moderator or manager role has the same powers as admin; permission matrix tested per role and per endpoint, including destructive ones (delete user, send campaign, edit rules).
- Reset or one-time tokens accepted as access tokens; sessions surviving password reset; reset links broken by a route rewrite that drops the query string.
- Hard-coded JWT fallback secrets, dev-mode bypass flags, demo passwords in seed/README/Postman/docs, `.env` files committed.
- SSO tokens in URLs (should be single-use codes); tokens in localStorage.

Data and logic
- Daily caps, limits and counters bypassed by parallel requests (30 parallel shares paid 30 awards against a cap of 20); parallel joins inflating counts; double submit creating duplicates (no idempotency key); no optimistic locking (stale PUT overwrites, expected 409).
- Rewards or points paid without the task; no upper bound on admin-set rule values.
- Locked or approved records changeable through "generate", "re-generate" or "re-import"; approvals lost on regenerate.
- Mass assignment: user rewriting own manager, employee numbers, role; employees creating leave for others.
- IDOR on 30+ routes is worth sweeping; also uploads into another user's post or vehicle (predictable public ids, no ownership check).
- Settings "turn off comments" not enforced; hidden/banned content still in feeds or search; suspended sellers' listings still public.
- Sequential display ids (`#UR_0001`) make enumeration trivial.
- Delete semantics: "Delete" that really cancels or soft-deletes, or an admin delete that hard-deletes and cascades.
- Numbers shown on two screens that disagree (MRR on two pages, seat counts across products); sync features that do not backfill.

API and input
- 500s from malformed input: null byte (`%00`) in ids, non-UUID ids, `page=0` or negative, huge numbers, latitude 999, over-long strings (a 15 MB caption saved), bodies of 100 MB, uploads of any type and size; leaked database error text and file paths in errors.
- `javascript:` / `blob:` URLs and scripted SVG accepted; script in display names stored; CSV formula injection in exports.
- CORS reflecting any origin with credentials; missing CSP, X-Frame-Options, nosniff, HSTS; Swagger exposed on production (check, read-only).
- Unauthenticated internal or push endpoints; trusted internal headers without a secret.
- Decimal comma truncating hours ("1,5" saved as 1); impossible dates accepted but still emailed; whitespace-only reasons; invalid email accepted and invite sent; sign-up and sign-in email validators that disagree (long TLDs, `+` aliases).
- Vulnerable dependencies: record `npm audit --omit=dev` counts and criticals; flag unmaintained packages (for example xlsx 0.18.5).
- Migrations that do not match the schema (`prisma migrate diff`); seed not re-runnable; admin lists repeating rows across pages (no id tie-break).

Mobile and store compliance
- Release build signed with the debug certificate; cleartext traffic allowed in release; unneeded permissions (microphone, calendar, storage); backup enabled; credential logging through `print()`.
- Missing push entitlement or remote-notification mode; missing privacy manifest; associated domains missing the API host; SceneDelegate not forwarding links; custom scheme opening internal screens while signed out.
- Block user and report user calling routes that do not exist while the UI shows success; no web account-deletion page; Sign in with Apple capability absent or field names mismatching the backend (`identityToken` vs `token`).
- QR or share links built differently in app and server (different domain and token format); display-code prefix mismatch (`RVT-` vs `RVV-`).
- Black screen until a permission prompt is answered; permission prompt repeated every launch or three times; first-run setup call never made (so rewards never paid, flag stays false).
- Create flows that make the record before uploading media (orphans on failure, duplicates on retry); admin create that publishes before media validation.

Admin panels
- Buttons without accessible names across most screens, labels, contrast, no dialog semantics, Esc not closing modals; filters sending the wrong case (lower-case status gives 500); search fields that send nothing (stale value in effect); the panel logging out on any 401 (even a wrong current password); bundle in a single chunk of 1 MB or more; 15 MB login video.
- Admin "Cancel" buttons calling routes that do not exist; reports resolved twice; campaigns with a past date sending immediately and with no validation.

Operations
- Rate-limit, auth and error behaviour differing between environments; scheduled jobs (nightly, 03:00, every 10 minutes) never exercised at their real times: fake the clock or trigger in a test environment and say so.
- Background polling every 2 to 5 seconds; unbounded `findMany` (no `take`); campaign loading all users.

## C. Checks that earlier lists were missing (add to the plan when the stack applies)

C1. Client-supplied security flags and role claims (A client field that disables 2FA, role in a request body or token that the server trusts).
C2. Limiter declared but not wired: count 429 responses under a controlled, capped burst on staging (stay inside the intake rate limit, for example a few dozen requests, one thread, stop at the first 429 or 5xx); if none, flag.
C3. Dev, simulate, reset and test endpoints and pages on staging and production (read-only discovery: Swagger, route list, JS bundle strings; never invoke state-changing ones, see A2).
C4. A second tenant (second company) and a role with no existing account (for example "General") for isolation and matrix tests.
C5. Cross-product suites (a hub plus several apps): seat and billing consistency across apps, SSO launch, role propagation after deactivation, sync both ways and no-backfill behaviour.
C6. Retest tracking: every finding keeps status (open, fixed per dev, confirmed fixed, product question) across runs.
C7. Scheduled-job tests with a controllable clock.
C8. Idempotency and double-submit on every create (real UI double click, and API within one second).
C9. Report arithmetic: all totals computed from the findings JSON by script.

C10. **Absent functionality.** Diff the requirements/handbook against the actual UI inventory (menus, routes, buttons); what is promised and missing is a finding (see 1.A, 176).
C11. **State-change propagation.** After suspend, withdraw, unverify, sold or delete, check every surface that shows the entity in a second session (see 9.A, 175).
C12. **UI truth.** A success toast is not proof: confirm the request was sent, the server changed and the effect happened (see 175).
C13. **Client payload against server schema.** Date formats, empty string vs null, missing confirm fields: validate real client payloads against the server schema (see 39.A).
C14. **Computed values with an independent oracle** (pay, tax, loyalty points): golden table plus script, not the system compared with itself (see 141.A).
C15. **Broad default-parameter operations** (sync with an empty body, "apply to all", recalculate): never call with defaults on shared systems; narrow scope on a throwaway tenant with an undo (see 153.A).
C16. **Regional reachability and OS-version behaviour:** blocked third-party hosts in the target market (72.A), Android 15 freezer and other newest-OS behaviour (68.A), cross-browser fallback matrix (67.A).
C17. **Intermittent defects:** keep k of n evidence, vary parallelism (98.A).
C18. **Time-gated behaviour:** mark deferred with a retest date, never Blocked forever (156.A).
C19. **Deployed-config probe on live (reads only):** docs endpoints, source maps, demo seed data, secrets in the bundle (37.A).

## D. Report and evidence rules

D1. Counts come from `qa/findings/*.json` by script; never retype. One client admin report disagreed with itself (193 vs 207 passed) because counts were typed.
D2. One severity scale across all areas, and a "fix first" order table.
D3. Per finding: ID, file:line (when code is known), repro steps, expected vs actual, impact, fix, status, run ID.
D4. A coverage section that lists what was planned, run, blocked and not run, per area, with the reason. One client's Android plan ran about half; the report said so.
D5. A "positive results" list (tenant isolation held, unsigned webhook rejected, 3-D Secure, rate-limit checks) so the client sees what was verified.
D6. Dev-facing messages are short and grouped by blockers. Keep the builder scripts for PDFs in `qa/tools/`, never only in a scratch folder.
D7. Quoted non-ASCII text (Cyrillic, CJK) must render in the PDF: register a Unicode font and check the extracted text (see 61.A).
D8. Accessibility lines say "automated coverage only" unless a human pass ran (see 59.A).
D9. Severity words in reports are Critical/High/Medium/Low; the reference S1-S4 map to them one to one.
D10. Evidence: a screenshot for every confirmed finding, a short recording for every Critical and High and for every UI step where the run got stuck, and an "In simple words" note (2 to 3 plain sentences) per finding and per Not tested row. Scrub them like any other output.
D11. Missing inputs (no code, accounts, build, database) are listed once in a "Skipped because of missing input" table and in the verdict line "Not assessed: ...". They are never counted as passed and never block the rest of the run (`11-input-modes.md`).

## E. Environment items to demand at intake (beyond section 1b of SKILL.md)

- A staging that is not shared with real users, or a statement that none exists (then local-only, see A1).
- Sandbox keys for every third party, or stubs agreed (A17).
- A second company or tenant, a user for every role including rare ones, a staging super admin, a test inbox.
- Fixed 2FA secret, fixed test OTP, backup codes, or 2FA off for test accounts, set by the user in the admin UI.
- The authenticated PRD or spec as a readable file in the project (one PRD with test accounts was not readable by agents).
- Rate limits of the target, and the fence list (A2).
- Device matrix: at least one real Android and one real iPhone, or a BrowserStack seat, plus older OS versions; browsers beyond Chromium.
- Toolchain pins (A6) and a note whether Docker, Redis and local databases can run on the machine.
- Repo access for the shell (some repos were visible only to one GitHub account) and the branch to test.

## F. Lessons from the Netly run (URL only, browser pane, one account with two roles)

F1. **Never stop while the gate says KEEP_WORKING.** Work until `qa_stopgate.py` prints DONE or OWNER_ONLY; every owner-only item goes into ONE batched ask at the very end. Stopping after a few cases made the owner retype "do next testing" many times.
F2. **Record only what you observed.** Never write a generic `tried` text, an `attempts` count or evidence you did not produce just to clear a gate. The auto-mode classifier blocks such bulk patches, and the report would be false.
F3. **Timestamps are real.** Result `ts` values come from the clock when the check ran. Future or invented ts values break pass-2 ordering (R5). If a ts was wrong, restamp from the packet file time, keep a backup and log it in `qa/CHANGES.md`; disclose it in the final message.
F4. **Probe false positives.** Count a control as named if it has text, aria-label, title or an image with alt text. A logo link with `<img alt>` is named. A scan that ignores alt text reports one "unnamed control" on every page. Visible button text is a name too: an accessibility-tree read that shows a ref without a name is not proof.
F5. **Hidden-iframe artifacts.** Same-origin hidden frames are good for reading DOM, but injected fetch failures wedge the frame (raw script text, stuck router). Run chaos and failure injection on the real top page, then judge. A finding seen only inside a hidden frame is dropped. Off-screen frames also throttle rAF and lazy images, so timing from frames is indicative only.
F6. **Check the interaction before claiming "accepted with no message".** Press Continue or Save and wait about 2 s; a validation message can appear late and vanish. Reading field values without pressing the button is not a test.
F7. **One finding, one case.** When a case fails for reason A and a different check fails for reason B, split them into two cases; do not tie one result to another case's finding. Re-recording a case with a newer ts replaces the older result, so recheck the best-result rule after bulk edits.
F8. **Slow load is not a stuck value.** A "..." placeholder that resolves in 4 to 6 s is a loading-state observation (Low, inferred), not a broken value; re-check twice before filing.
F9. **Role-switch apps.** One account may switch between client and provider. After pressing Switch wait about 4 s before navigating or the redirect lands on the old role. Provider-only tests change the account role: always switch back at the end.
F10. **Known limit of gate v3.** A P0 case that is blocked for an owner-only reason, or a failed case whose retest needs a new account, cannot get a pass-2 result, so R5 stays open. Do not fake pass 2. Put the case in the owner ask and report "open: needs owner input". The fix (accept an attempted, owner-blocked retest as a pass-2 record that never replaces a real pass or fail) needs the owner's approval to change `qa_stopgate.py`.
F11. **Pasted real credentials** (an admin panel on a live host) are never used. Reply once, ask for rotation, and offer to act only after the owner signs in himself.
F12. **Deliver a draft sheet when asked.** If the owner wants the data while the gate is open, export a clearly labelled DRAFT workbook (Summary, Findings, Cases, Owner asks, Dropped findings) without claiming a verdict; the signed report waits for the gate. Run `python3 -I scripts/export_draft_sheet.py --qa qa --out qa/<Client>_QA_Sheet.xlsx`: it copies the evidence TEXT into the cells (paths to files in the agent's workspace cannot be opened by the owner, and a click on one does nothing). Screenshots and videos still need a zip beside the sheet.

F13. **Why the run kept stopping (5 times) and the permanent fix.** (1) The Stop hook existed but was never installed in the owner's session, so the gate was advice and the agent ended turns with offers. Fix: `scripts/install_stop_hook.py --user` is the first action of every run and the gate warns loudly when the hook is missing. (2) Gate rule R16 now also refuses closing the URL-only types (11, 19, 30, 151, 152, 157, 172) as needs_code/backend/build/device. Note: in types.json the dict KEY is the type number minus one; always read the `no` field, never the key (an off-by-one read of the keys made a status report wrong once). (3) After a context compaction the agent ended with a list of things it "could" do. Fix: the SKILL first-action rule forbids offers while work is possible, and the hook blocks the turn end.

F14. **The gate now enforces every exit criterion (rule R17), not only the case minimums.** It stays KEEP_WORKING until: requirements.csv exists with real traceability, every planned type has 3+ cases, every confirmed finding has an "In simple words" note and a concrete fix, every Critical/High has a screenshot and recording (or a stated reason the tool cannot save them) and an independent verifier record (a different agent, field `verifier`), 30 percent of Medium/Low are verified the same way, the developer pack (fix guide CSV and message), qa/RETRO.md, the residual state list, and a regression suite (or a written reason) exist, and `.auth` is deleted. Do not argue with it: do the work.

**F15. Two-question stop check (owner idea, 2026-12-14).** A quiet gate is not a finished run. R18 makes the agent answer two questions (cases needing no owner input all done? everything the skill names done?) in qa/stopcheck.json with counts the gate recomputes; an 'items' answer sends the agent back to work.

**F16. Hand-typed money numbers and self-reviews need script checks (2026-12-14).** Even flow-based cases can contain arithmetic typos (`a + b = c`, tax rounding, or commission + share != subtotal) or stubbed `case-review.md` answers. `scripts/check_cases.py` (`--verify-money`, auto-enabled with `--flows`, and `--case-review`) now recalculates explicit equations, I1/I2 splits, and single-rate percentages with `ROUND_HALF_UP` and rejects empty or missing self-review answers.

**F17. `qa_http.py --out` must create missing parent dirs and sample-app needs business bugs (2026-12-26).** Running `qa_http.py --out qa/evidence/home.html` on a fresh run crashed with `FileNotFoundError` when `evidence/` did not exist yet; fixed in `qa_http.py` alongside `with open(...)` file-handle hygiene in `qa_http.py` and `qa_runner.py`. Added 3 business-logic seeded bugs (`SB-09` commission split mismatch, `SB-10` illegal booking transition, `SB-11` over-refund) to `evals/sample-app/` so skill evals test marketplace flows, not only auth/CRUD.

**F18. Flow coverage reporting, local payment simulator, and dev setup form (2026-12-26).** Added `--flows`/`--cases` flow coverage calculation to `build_report_skeleton.py` (wired into `qa_runner.py finish` and rendered as the Major Flow Coverage table + Not assessed flows in `qa_report_pdf.py`), added a standard-library localhost payment/split/refund/webhook simulator (`evals/mock_gateway.py`), added `references/ENV-SETUP-FORM.txt`, and added section 6.16 (subscriptions, proration, tips, FX) to `references/12-flow-based-case-design.md`.

**F19. Research-backed API, concurrency, payout reversal, and draft flow-gate checks (2026-12-26).** Researched Stripe Connect idempotency/payout reversals, OWASP API Top 10 2023 (API3 BOPLA, API6 sensitive business flows), and two-sided booking concurrency: added Idempotency-Key parameter-mismatch errors and payout reversals to `evals/mock_gateway.py`, added double-booking slot race `SB-12` to `evals/sample-app/`, updated references `02`, `03`, and `06` with source links, and drafted opt-in `--flow-gate` (`R19, R20, R23, R24, R27`) in `scripts/qa_stopgate.py`.
