# Reference 01: Functional (1-10), Process-level (107-121), Specialized (136-157)

Conventions
- Sources fetched in this session: Stripe testing (https://docs.stripe.com/testing), Stripe Billing testing (https://docs.stripe.com/billing/testing), Stripe webhooks (https://docs.stripe.com/webhooks), Firebase Auth limits (https://firebase.google.com/docs/auth/limits), MDN installable PWAs (https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Installable_PWAs), web.dev PWA checklist (https://web.dev/articles/pwa-checklist). All other items come from established practice (ISTQB, OWASP, WCAG, Google Search Central, platform docs) and are labelled "(inferred/standard practice)" only where the claim is non-obvious. Re-verify version-specific numbers before quoting to a client.
- Findings policy: report as a finding only after reproducing it with evidence (request/response, screenshot, log, steps). Anything not reproduced is labelled "inferred".
- Precedence: SKILL.md section 0 wins. Wherever a section below mentions production actions 'with approval', those are human-run steps; an agent never writes to production or changes production config.
- Global safety (applies to every section): test/sandbox environments only; never production writes; never real cards, real OTPs, live keys, real customer PII; never bypass CAPTCHA or bot detection; never send mail/SMS/push to real people; tag all created test data so it can be cleaned.
- Severity scale used: S1 Blocker (data loss, money wrong, security breach, app unusable, no workaround); S2 Major (core feature broken, workaround exists or subset of users); S3 Minor (non-core defect, cosmetic with functional hint); S4 Trivial (cosmetic, copy).

## 175 UI-to-server truth and state-propagation testing
**Goal**: Prove that what the UI says happened really happened on the server and everywhere else the data appears.
**Preconditions**: Staging/local with two sessions or roles, network inspection and a way to read server state (API, read-only DB, email sink); extends 5, 9, 155.
**Checks**
- [ ] Oracle ladder for every state-changing UI action: (1) the network request was actually sent, (2) the server answered with success, (3) after reload and in a second session the change persists, (4) the downstream effect happened (login blocked, listing hidden, email in sink, push queued).
- [ ] Success messages without a request (toast "Email sent" but no call), optimistic updates that vanish on reload, client-side-only hiding (card removed from the list but server unchanged), buttons that do nothing.
- [ ] Propagation matrix: state change x every surface that shows or uses the entity (public pages, search, sitemap, feeds, cart, admin lists, exports, notifications, caches, mobile app) (see 9.A, 155).
- [ ] Suspend/restrict/withdraw/unverify actions: the affected user cannot log in or act, content leaves public surfaces, tokens/sessions revoked (see 28).
- [ ] Reverse and repeat: undo the change and check every surface again; do the action twice quickly (see 97).
- [ ] Record each action as a row: action, request seen Y/N, server state Y/N, second session Y/N, downstream Y/N.
**Tools/commands**: Playwright with `page.on("request")` and `page.waitForResponse`, Chrome DevTools network, API GET after the action, read-only DB query, Mailpit/Mailhog sink, two browser contexts.
**Pass criteria and thresholds**: Every state-changing action has all four rungs ticked; no surface keeps showing the old state after the change.
**Typical bugs found**: Admin Suspend does nothing server-side; "Email has been sent" without a request; suspended seller listings still public; consent withdrawal does not hide data; sold item still visible.
**Severity guide**: High when a safety/privacy/payment action is only cosmetic; Medium for stale surfaces; Low for delay under 1 minute within spec.
**AI agent feasibility and limits**: F on staging/local; live systems only with approved reversible tagged writes.
**Safety**: Tagged test entities, reverse each change, never act on real users; outward effects (email/SMS/push) go to a sink or test numbers only.

## 176 Requirements traceability and test-case quality
**Goal**: Make sure the test suite itself is complete, unique and meaningful, so counts are not inflated and nothing promised is missing.
**Preconditions**: Requirements/PRD/handbook, inventory of screens/routes/endpoints (see 1.A), the case list (`cases.csv`); a defined case ID scheme.
**Checks**
- [ ] Requirement to case to result to defect traceability: `requirements.csv`, `inventory.csv`, `cases.csv` with columns for requirement ID, module, role, priority P0-P3, oracle, status; a script reports uncovered requirements and orphan cases.
- [ ] Case lint by script: duplicate steps (hash), missing expected result, vague oracle words ("works", "correctly", "as expected"), missing requirement or invariant reference, missing priority, more than one assertion topic per case.
- [ ] Report effective cases (unique, with oracle) versus raw generated cases; generator-made cases are sampled (10%) and read by a verifier.
- [ ] Cap the Blocked/Not tested share per priority; every Blocked has a reason code (environment, credentials, missing data, time-gated, user ruled out) and an unblock action.
- [ ] Coverage matrix module x role x state with an inventory completeness check: every menu entry, route and endpoint in the inventory appears in at least one case.
- [ ] Defect to case link: every finding cites a case ID; every Fail has a finding or a documented waiver.
**Tools/commands**: A validation script (python csv/pandas, `sha1sum` of normalised steps), spreadsheet filters, `comm`/`diff` between inventory and case modules.
**Pass criteria and thresholds**: 0 requirements without a case at P0/P1; 0 cases without expected result; duplicate rate under 5%; Blocked share reported and explained.
**Typical bugs found**: Padded case counts (generators raising 451 to 1,603) hiding thin coverage; Blocked used to hit coverage targets; menu sections never tested; cases that cannot fail.
**Severity guide**: High if a P0 requirement has no case; Medium for lint failures and padding; Low for naming.
**AI agent feasibility and limits**: F. Scriptable; judging oracle quality needs a verifier pass.
**Safety**: Offline analysis of files; no target interaction.

## 177 Cross-product suite consistency
**Goal**: Verify that several apps of one product family (hub, web, mobile, admin) agree on shared facts and propagate changes.
**Preconditions**: Two or more apps/environments sharing identities or data (a hub plus child apps); test accounts in each; extends 146, 147, 149.
**Checks**
- [ ] Build a cross-product fact matrix: seats/licences, plan and billing status, user roles, company name, currency, feature flags, deactivated users, sync direction (one way/both), no-backfill rules; one row per fact, one column per product.
- [ ] Change a fact in one product (staging, test tenant) and verify every other product after the sync interval; record the delay.
- [ ] SSO launch between products: same identity, role carried over, expired/deactivated user blocked in all products, logout everywhere.
- [ ] Billing consistency: seat counts equal active users in each app; downgrade/cancel/past_due state shown identically; invoices match usage.
- [ ] Sync edge cases: both-way conflicts, duplicate users, deleted in one, large initial sync, retry after outage (see 156, 149).
- [ ] Permissions: a role in the hub maps to the same effective rights in each app (see 147).
**Tools/commands**: Two browser contexts, API GET per product, read-only DB queries, a spreadsheet matrix, logs of sync jobs.
**Pass criteria and thresholds**: Matrix has no disagreement after the documented sync delay; deactivation propagates within the stated time.
**Typical bugs found**: Seat count differs between apps; deactivated user still active in a child app; role escalation through sync; sync imports every user with an empty body (see 153.A).
**Severity guide**: High for billing/role mismatches and access after deactivation; Medium for stale display; Low for naming.
**AI agent feasibility and limits**: F on staging; needs one test tenant per product.
**Safety**: Throwaway tenant only; no billing actions on real accounts; tagged records; reverse changes.

---------------------------------------------------------------
# PART A: FUNCTIONAL (1-10)
---------------------------------------------------------------

## 1 Feature/requirement testing
**Goal**: Verify every documented requirement/acceptance criterion behaves exactly as specified, per role and platform.
**Preconditions**: Requirements/PRD/user stories with acceptance criteria; build installed or URL live; test accounts per role; seeded data; traceability sheet (req ID -> test ID).
**Checks**
- [ ] Build a requirement traceability matrix: every requirement/AC has at least one test; list requirements with no test and requirements that are ambiguous (raise as questions, not bugs).
- [ ] For each AC, run the exact Given/When/Then and record actual result with evidence (screenshot/response).
- [ ] Verify the happy path of each feature end to end in the UI AND via the API/DB (UI shows X, DB row/API returns X).
- [ ] Verify each feature for every role that should have it, and absence/blocked state for roles that should not.
- [ ] Verify each feature on each target platform (Android, iOS, web desktop, web mobile) and confirm parity of behavior.
- [ ] Check default values, pre-selected options, and initial empty state of every screen.
- [ ] Check every button/link/menu/tab/toggle on every screen does something (no dead controls, no placeholder "coming soon" in release).
- [ ] Check data persists after: save, navigate away and back, app restart, logout/login, and another device.
- [ ] Check data created in one place appears everywhere it should (list, detail, search, counters, dashboards, admin panel, notifications).
- [ ] Check edit and delete of each entity: fields update everywhere; delete removes (or soft-deletes) per spec and related records behave per spec (cascade/restrict).
- [ ] Check read-only vs editable fields; system-generated fields (IDs, timestamps, created-by) are not user-editable.
- [ ] Check counters/badges/totals match underlying data after each operation.
- [ ] Check sorting default order, and stable ordering for equal keys.
- [ ] Check feature behavior with 0, 1, many, and very many records.
- [ ] Check requirement changes: re-test features touched by a changed requirement; mark old tests obsolete.
- [ ] Check undocumented behavior: note any behavior not in requirements as "unspecified" and ask product owner (do not call it a bug without a spec).
- [ ] Check text/labels match the spec/Figma wording on each screen (see 10).
- [ ] Check all notifications/emails/SMS triggered by the feature fire once, with correct recipient and content.
- [ ] Check analytics events fire for the feature (see 154) and audit/log entries are written (see 150).
**Tools/commands**: TestRail/Xray/spreadsheet matrix; Postman/curl for API side; psql/Prisma Studio and Firebase console for data side (read-only on shared envs); Flutter `integration_test`, Playwright for web.
**Pass criteria and thresholds**: 100% of P0/P1 requirements have a passing test; 0 open S1/S2; every AC has recorded evidence; unmapped requirements = 0 or explicitly waived.
**Typical bugs found**: feature works only for the admin role; value saved but not shown in another screen; counter not decremented; stale default; dead button; feature works on Android but not iOS/web.
**Severity guide**: S1 core requirement unmet/blocking; S2 AC unmet with workaround; S3 non-core AC deviation; S4 wording.
**AI agent feasibility and limits**: Mostly F (web via Playwright; mobile via emulator or device farm). Needs human for ambiguous requirements and real-device-only behavior.
**Safety**: test env and test accounts only; do not trigger real outbound notifications to real users.

### 1.A Inventory-versus-requirements diff (absent functionality)
- [ ] Build two lists and diff them: (1) every requirement/handbook/PRD/Figma item as a row (`requirements.csv`: ID, text, source, page), (2) every screen, menu entry, button, route and API endpoint actually found (crawl nav and sitemap, `grep` router files, OpenAPI paths, DOM `a[href]`, `button`).
- [ ] Every requirement without a matching UI or route is a candidate "feature absent" finding; every UI element without a requirement is "undocumented, ask owner". Typical misses: handbook says 2FA but only text exists, "Add new project" button that does nothing, menu item with an empty page, seller panel missing a listed screen.
- [ ] Each requirement gets at least one case ID; script check: no requirement ID without a case and no case without a requirement or invariant (see 176).
- [ ] Pass: 100% of requirements mapped to Pass/Fail/Not tested with reason; inventory diff attached.
**Safety**: crawling is read-only and rate-limited (staging/local; on live, GET only, 1 request per second, no form submits).


## 2 Positive/negative path testing
**Goal**: Prove valid input/flows succeed and invalid/unauthorized/unexpected ones fail safely with clear messages and no side effects.
**Preconditions**: List of valid and invalid input classes per operation; role matrix; ability to inspect DB/API to confirm no side effects.
**Checks**
- [ ] For each operation run one happy path with typical valid data; confirm success message, state change, persistence.
- [ ] Run the same operation with each required field missing one at a time; expect validation error naming the field, no record created.
- [ ] Submit wrong data types (text in number, number in date, object in string via API); expect 400/422 not 500.
- [ ] Submit unauthorized (no token), expired token, wrong-role token; expect 401/403 and no data change.
- [ ] Attempt operations out of order (pay before cart, confirm before create, cancel completed); expect blocked with clear message.
- [ ] Attempt to repeat a one-time operation (double submit, replay); expect single effect or clear refusal.
- [ ] Attempt operations on non-existent/deleted IDs; expect 404, not crash or empty success.
- [ ] Attempt operations on another user's/tenant's record (see 146/147); expect 403/404.
- [ ] Enter special characters, emoji, quotes, `<script>`, SQL meta-chars, very long strings; expect safe handling and escaped display (negative path to security, report to security owner).
- [ ] Cancel mid-flow (back, close, kill app): expect no half-created records or locked state.
- [ ] Error messages: user-friendly, no stack traces, no SQL, no internal IDs/paths, no secrets.
- [ ] After every negative test, verify DB/API for no partial writes, no duplicate rows, no stray files.
- [ ] Verify error state is recoverable: user can correct and resubmit without reload loop.
- [ ] Verify the form retains entered values after a validation failure (except passwords).
- [ ] Verify HTTP status code mapping is consistent (400 vs 422, 401 vs 403, 404 vs 409).
**Tools/commands**: Postman/Newman, curl, Playwright, `jq`; schemathesis/fuzzers for API negatives (see API types).
**Pass criteria and thresholds**: 0 unhandled 5xx on invalid input; 100% of negative cases leave no side effects; every error message actionable.
**Typical bugs found**: 500 on null; record created despite validation error; error shown but data saved; stack trace shown; double-submit creates duplicates.
**Severity guide**: S1 data corruption/unauthorized success; S2 5xx on common invalid input; S3 unclear message; S4 punctuation.
**AI agent feasibility and limits**: F for web/API; P for mobile (emulator). Human judges message tone/clarity.
**Safety**: never run destructive negatives (mass delete, fuzz) against shared/prod environments.

## 3 Boundary/equivalence testing
**Goal**: Find defects at the edges of valid ranges and across equivalence classes with the minimum number of tests.
**Preconditions**: Documented or discovered limits per field/parameter (min, max, length, count, size, date range, quantity, price).
**Checks**
- [ ] Partition each input into valid and invalid equivalence classes; pick one representative per class plus all boundaries.
- [ ] Apply 3-value (or 2-value) boundary analysis: min-1, min, min+1, max-1, max, max+1 (ISTQB BVA).
- [ ] Text length: 0, 1, max-1, max, max+1, 10x max; verify truncation vs rejection matches spec and counters are right.
- [ ] Numeric: 0, -1, -0, 0.01, 0.001 (precision), max int32/int64, 2^31, 2^53+1 (JS safe integer), NaN/Infinity (API), decimal comma vs dot.
- [ ] Quantity/cart: 0, 1, max per order, max stock, stock+1, negative via API.
- [ ] Money: smallest unit, smallest charge allowed by gateway (Stripe minimum charge varies by currency; check docs), max amount, zero-amount order, 100% discount.
- [ ] Dates: today, yesterday, tomorrow, min/max allowed, leap day 29 Feb, 31 Dec to 1 Jan rollover, year 1900/2100, age exactly threshold (e.g. 18 today / tomorrow).
- [ ] Time: 00:00, 23:59, 24:00 invalid, DST gap/overlap hours (see 140).
- [ ] Collections: empty list, 1 item, page size, page size+1, last page, beyond last page, limit=0, limit=-1, limit=10000.
- [ ] File size/count: 0 byte, limit-1, limit, limit+1; zero files; max files+1 (see 142).
- [ ] Rate/quotas: Nth request and N+1th (see rate limit types).
- [ ] Password length min/max, bcrypt 72-byte truncation (inferred/standard practice), unicode multi-byte counted as bytes vs chars.
- [ ] Phone/email length limits (email local part 64, total 254 per RFC 5321; standard practice), unicode/IDN domains, plus-addressing, leading/trailing spaces.
- [ ] Verify UI limit equals API limit equals DB column limit (VARCHAR length, Firestore 1 MiB (1,048,576 bytes) doc [V https://firebase.google.com/docs/firestore/quotas], Postgres int overflow).
- [ ] Verify boundary behavior is consistent across platforms.
**Tools/commands**: Postman data files; Playwright parametrized tests; Hypothesis/fast-check for generated boundaries; pairwise tools (PICT).
**Pass criteria and thresholds**: every boundary behaves per spec; max+1 is rejected with a clear message; no truncation without notice; 0 5xx.
**Typical bugs found**: off-by-one on max length; UI allows more than DB column; int overflow; age check wrong on birthday; leap-day crash.
**Severity guide**: S1 overflow causing money/data error; S2 off-by-one on a business limit; S3 UI/API mismatch caught by server; S4 counter cosmetic.
**AI agent feasibility and limits**: F. Needs human only to confirm what the intended limit is when spec missing (label inferred).
**Safety**: use test gateway only for monetary boundaries; never push extreme sizes to prod storage.

## 4 Edge-case/error-state testing
**Goal**: Verify graceful behavior in unusual, extreme, and failure conditions.
**Preconditions**: Ability to simulate network failure, slow responses, server errors, empty data, large data; proxy such as Charles/mitmproxy, Playwright route mocking, Android network profiles.
**Checks**
- [ ] No network: every network screen shows an offline/error state with retry; no infinite spinner.
- [ ] Mid-request network drop (toggle airplane mode during submit): no duplicate submission on retry, user informed.
- [ ] Slow network (2G/3G profile) and high latency: loading indicators, timeouts shown, buttons disabled while pending.
- [ ] Server 500/502/503/504 and 429 responses: friendly message, retry/backoff, no crash.
- [ ] Malformed/partial JSON, empty body, unexpected null/missing fields in responses: app does not crash (mock via proxy).
- [ ] Empty states: no data, no search results, no notifications, first-run.
- [ ] Very large data: 10k list items, very long names, long unbroken strings, many images; scrolling stays responsive.
- [ ] Very small data: single char names, single item.
- [ ] Special data: emoji, RTL text, zero-width chars, combining accents, names with apostrophes/hyphens, 4-byte UTF-8 stored in Postgres/Firestore.
- [ ] Double-tap/rapid-tap on every submit button; back-button spam; rotate during load.
- [ ] Concurrent edits from two sessions: last-write-wins vs conflict message per spec.
- [ ] Session expiry mid-action: redirect to login and return to task, unsent data not silently lost.
- [ ] Permission denied/revoked at OS level (camera, location, notifications): graceful fallback and path to Settings.
- [ ] Low storage, low memory, background kill (process death) and restore of state.
- [ ] Clock skew: device date far in past/future; token and cert behavior (see 140).
- [ ] Interrupted upload/download; resume or clean failure (see 142).
- [ ] Third-party outage (maps, payments, SMS, email): degraded mode message (see 149).
- [ ] Deleted-while-viewing: another user deletes the record you are viewing, then you act on it.
- [ ] Error-state UI: error text visible, accessible, not clipped; stack traces not shown.
**Tools/commands**: Chrome DevTools throttling; Playwright `page.route`, `context.setOffline(true)`; mitmproxy; `adb shell svc wifi disable`, `adb shell am kill`; Android Studio network profiler; Flutter `flutter_driver` or integration_test with mocked clients.
**Pass criteria and thresholds**: 0 crashes/ANRs in the listed scenarios; every error has user-facing message and recovery action; no data loss.
**Typical bugs found**: infinite spinner, blank screen on empty list, crash on null field, lost form data on session expiry, duplicate submit after reconnect.
**Severity guide**: S1 crash/data loss; S2 stuck screen without recovery; S3 missing message; S4 text clipping.
**AI agent feasibility and limits**: F for web; P for mobile (emulator scripting); real-device interruptions and OEM battery killers need human/device.
**Safety**: failure injection only on test env; never kill/stress shared services.

## 5 End-to-end/user-journey testing
**Method for marketplaces, bookings and payments (v2.10): `12-flow-based-case-design.md`** (flow map, state-transition and decision-table cases, case library, money invariants). Use it before the checklist below.
**Goal**: Verify complete business journeys across UI, API, DB, third parties, and roles work as one.
**Preconditions**: Journey map per persona (e.g. sign-up -> verify -> browse -> order -> pay -> fulfil -> review); sandbox integrations; clean test data.
**Checks**
- [ ] Define critical journeys (revenue, sign-up/login, core value action, support/refund) and rank by risk.
- [ ] Run each journey fresh: new account, no cached state, from install/first launch.
- [ ] Run each journey as returning user with existing data.
- [ ] Multi-role journeys: user places order -> provider accepts -> admin sees -> payout; verify each handoff and notification at each step.
- [ ] Verify data consistency at every hop (UI, API response, DB row, third-party dashboard, email/push).
- [ ] Verify state at each hop is correct (status enum transitions, timestamps, owner).
- [ ] Journey with interruption: kill app / lose network at each step, resume, complete.
- [ ] Journey with back/forward/refresh/deep link entry in the middle.
- [ ] Journey cancel/refund/undo path, plus its notifications and accounting.
- [ ] Journey across devices (start on mobile, finish on web) and across platforms.
- [ ] Journey with failure injected at each external step (payment declined, SMS delayed, email bounced).
- [ ] Journey end condition: confirmation screen, receipt, email, order history entry, admin visibility.
- [ ] Time-based tails: reminders, expiry, scheduled jobs (see 156) fire later and correctly.
- [ ] Cleanup: journeys must be repeatable; verify teardown of test data.
- [ ] Record journey run time; flag steps with latency above threshold.
**Tools/commands**: Playwright (web), Flutter `integration_test`, Maestro/Appium (mobile), Detox (React Native), Firebase Test Lab for devices; Newman for API-level journeys.
**Pass criteria and thresholds**: 100% of critical journeys pass on release candidate on each supported platform; E2E suite flake rate < 2% (inferred/standard practice, see 120).
**Typical bugs found**: handoff between roles breaks; status stuck; webhook never advances order; push not delivered; data mismatch between apps sharing a backend.
**Severity guide**: S1 critical journey blocked; S2 journey completes with wrong data/state; S3 non-critical journey issue.
**AI agent feasibility and limits**: P: web fully; mobile via emulator; real payments/OTP/push on real devices need sandbox or human on device.
**Safety**: sandbox payment/SMS only; no real orders; no emails to real addresses (use catch-all mail sink).

## 6 Form validation testing
**Goal**: Verify every field validates correctly client-side AND server-side, with clear, accessible feedback.
**Preconditions**: List of forms, fields, rules (required, format, length, uniqueness, dependencies); API access to bypass UI.
**Checks**
- [ ] Required fields: empty, whitespace only, then valid; asterisk/label correct; error names the field.
- [ ] Email: valid, missing @, missing domain, double @, trailing dot, spaces, uppercase (case-insensitive uniqueness), plus tag, unicode/IDN, 255+ chars.
- [ ] Phone: with/without country code, spaces/dashes/brackets, letters, too short/long, per-country format (e.g. +976 Mongolia, +91 India, +27 South Africa), duplicate normalization (+91 98.. vs 0098..).
- [ ] Password: min length, max length, complexity per rule, common passwords if policy, spaces, unicode, confirm-password mismatch, paste allowed, show/hide toggle works, no truncation silently.
- [ ] Name fields: apostrophe, hyphen, single letter, non-Latin, emoji, leading/trailing spaces trimmed.
- [ ] Number/currency fields: negative, decimal separators, thousands separators, leading zeros, scientific notation `1e5`, paste with symbols.
- [ ] Date fields: invalid dates (31 Feb), format by locale, min/max, past/future rules, manual typing vs picker.
- [ ] Dropdown/radio/checkbox: nothing selected, default selected, "other" reveals extra field, dependent fields reset when parent changes.
- [ ] Uniqueness: duplicate email/username/phone; case and whitespace variants; race of two simultaneous sign-ups (DB unique constraint must hold).
- [ ] Server-side: send the same invalid payloads directly to the API; server must reject independent of client checks.
- [ ] Mass assignment: extra fields (role, isAdmin, price, id) in payload must be ignored/rejected.
- [ ] Error display: inline per field, summary at top, focus moves to first error, errors cleared when fixed, not only color.
- [ ] Validation timing: on blur vs on submit consistent; no error on untouched field before interaction (unless spec says).
- [ ] Keyboard: correct input type/keyboard (email, number, tel), autocomplete attributes, Enter submits, Tab order logical, IME composition not broken.
- [ ] Submit button: disabled while submitting, re-enabled on failure, no double submit.
- [ ] Autofill/password manager compatibility; browser autofill does not bypass validation.
- [ ] Trim/normalize: server stores normalized values (lowercase email, E.164 phone).
- [ ] Long text/textarea: counters, newline handling, HTML stripping/escaping stored vs displayed.
- [ ] Localized error messages in each supported language; RTL layout of errors.
- [ ] Accessibility: `aria-invalid`, `aria-describedby`, `role="alert"` for errors (WCAG 3.3.1/3.3.3).
**Tools/commands**: Playwright/Cypress data-driven; Postman for direct API; Flutter `testWidgets` with `Form` validators; zod/yup schema comparison (client schema vs server schema).
**Pass criteria and thresholds**: client and server rules identical; 0 invalid records accepted by the API; every rule has an error message in every locale.
**Typical bugs found**: validation only client-side; trailing space makes duplicate email; phone normalization mismatch; mass assignment; error message in wrong language; password truncated.
**Severity guide**: S1 server accepts invalid data causing corruption/security issue (e.g. role escalation); S2 duplicate accounts possible; S3 client-only gap; S4 message wording.
**AI agent feasibility and limits**: F. Human for locale-specific rule judgments.
**Safety**: use throwaway emails/phones from sandbox ranges; do not submit registration with real people's data.

## 7 State/navigation testing
**Goal**: Verify screens/entities move correctly between states and navigation never traps, loses, or corrupts state.
**Preconditions**: State diagram per entity (order, booking, subscription, user) and navigation map (routes, tabs, modals, deep links).
**Checks**
- [ ] For each entity, test every valid transition and confirm resulting state, side effects, and notifications.
- [ ] Test every INVALID transition (e.g. completed -> pending, cancelled -> paid); expect rejection by API, not only UI.
- [ ] Test terminal states cannot be left; test idempotent repeats of a transition.
- [ ] Back button/gesture on every screen: Android hardware back, iOS swipe-back, browser back; verify no trap and no loss of unsaved data without warning.
- [ ] Unsaved-changes prompt appears on leaving a dirty form and works on all exit routes.
- [ ] Deep link/URL into a mid-flow screen when logged out, logged in, wrong role; expect auth redirect then return to target.
- [ ] Refresh/hot-reload on a nested route keeps route and state (web) or restores (mobile).
- [ ] Tab/bottom-nav state: switching tabs preserves scroll and inputs per spec.
- [ ] Modal/dialog/bottom-sheet: back closes the top layer only; double-open prevented.
- [ ] Login/logout transitions: all state (caches, tokens, providers, push token) cleared; back after logout does not reveal data.
- [ ] Role switch/tenant switch: UI and data fully replaced; no stale cache from previous role.
- [ ] Process death and restore on each screen; state restoration or safe reset to home.
- [ ] Orientation change/resize mid-flow keeps state.
- [ ] Concurrent state change: entity changed by another actor while screen open; screen refreshes or action fails cleanly.
- [ ] Timeouts and expiry transitions (pending -> expired) at exact boundary time.
- [ ] Page titles/screen titles/breadcrumbs update with navigation.
- [ ] 404/unknown route handling and route guards.
- [ ] Memory: repeated navigation loops do not leak controllers/listeners (inferred: check via profiler).
**Tools/commands**: state-transition table tests (parametrized); Flutter `Navigator` observers in integration_test; Playwright `page.goBack()`; Android Studio/DevTools for restoration; `adb shell am kill`.
**Pass criteria and thresholds**: all valid transitions pass; all invalid transitions rejected at API; 0 navigation traps; 0 cross-session data leaks.
**Typical bugs found**: back loop; state not cleared after logout; invalid transition allowed via API; refresh loses cart; stale role data.
**Severity guide**: S1 invalid transition enabling fraud or data leak across sessions; S2 trap/lost data; S3 wrong title/tab state.
**AI agent feasibility and limits**: F web; P mobile (gestures and process death need emulator/device).
**Safety**: state tests that pay/refund only in sandbox.

## 8 Data-driven/combinatorial testing
**Goal**: Cover many input combinations efficiently with parametrized data and pairwise/n-wise selection.
**Preconditions**: Parameter model (parameters, values, constraints); test runner supporting data tables.
**Checks**
- [ ] Identify parameters (role, platform, language, currency, payment method, plan, device size, flag state) and their values.
- [ ] Generate pairwise (2-way) set; add 3-way for high-risk areas (pricing, permissions); list excluded invalid combos as constraints.
- [ ] Keep test data in external files (CSV/JSON), versioned; one row = one case with expected result column.
- [ ] Include boundary values (see 3) as rows, plus known past-bug rows.
- [ ] Include locale-specific rows (decimal comma, date formats, non-Latin names).
- [ ] Price/discount matrix: item x quantity x coupon x tax region x currency; expected totals computed by an independent oracle, not the app's formula.
- [ ] Role x action x resource matrix (see 147).
- [ ] Feature flag combinations that can co-exist (see 116).
- [ ] Verify test report lists each row result separately; one failing row does not hide others.
- [ ] Verify tests are deterministic (seeded random, fixed clock).
- [ ] Review combinations for impossible states and remove; document why.
- [ ] Re-run full matrix on release candidate; pairwise subset on each PR.
**Tools/commands**: PICT/allpairspy for pairwise; pytest `parametrize`, JUnit `@ParameterizedTest`, Playwright test loops over JSON, Newman data files (`-d data.csv`), Flutter loops in `testWidgets`; Hypothesis/fast-check for property tests.
**Pass criteria and thresholds**: 100% rows pass; pairwise coverage report shows all pairs covered; matrix expected values independently derived.
**Typical bugs found**: specific currency + coupon combination wrong; locale-specific parse failure; rare role/state combination allows action.
**Severity guide**: depends on the area; money/permission combos S1/S2.
**AI agent feasibility and limits**: F. Human validates expected-result oracle for business rules.
**Safety**: matrix runs against sandbox only; avoid mass-creating records on shared env without cleanup.

## 9 Business-rule/workflow testing
**Goal**: Verify domain rules (pricing, eligibility, approvals, limits, SLAs) and multi-step workflows are enforced consistently on the server.
**Preconditions**: Written business rules with examples; sample calculations from the client; approval hierarchy; ability to set time/data.
**Checks**
- [ ] List each rule as an explicit statement with an example input and expected output; get client confirmation for ambiguous ones.
- [ ] Verify each rule enforced server-side (API) not only in UI.
- [ ] Pricing: base price, discounts (percent, fixed, stacked, order of application), coupons (expiry, usage cap, per-user cap, min cart, excluded items), delivery fee, service fee, tips, tax; verify arithmetic against hand-calculated oracle.
- [ ] Eligibility: age, region, plan tier, verified status, KYC, blocked users.
- [ ] Approval workflow: request -> approve/reject -> escalate; approver cannot approve own request; skipped approvals impossible via API.
- [ ] Limits: daily/monthly caps, concurrent bookings, stock/inventory, seat counts; verify race at limit (two buyers for last item).
- [ ] Time rules: cancellation window, refund windows, expiry, grace periods, business hours, holidays, time zone of rule (see 140).
- [ ] Commission/payout split rules: platform %, provider share, rounding of splits (sum equals total).
- [ ] Subscription rules: trial, proration, upgrade/downgrade, cancel at period end, pause, dunning.
- [ ] Notification rules: who is notified for each event, once only, with correct language.
- [ ] Rule change: modify config (e.g. commission) and verify old records keep old value (snapshot) while new ones use new.
- [ ] Rule conflicts: two rules apply at once; priority per spec.
- [ ] Audit: sensitive workflow steps recorded with actor and time.
- [ ] Negative: attempt to violate each rule via API directly, replay old requests, tamper with prices/IDs.
- [ ] Verify reports/dashboards reflect the rule outcomes.
**Tools/commands**: spreadsheet oracle of rule examples; Postman/Newman scenarios; unit tests for rule engine; DB queries for verification; Stripe test clocks for time rules (https://docs.stripe.com/billing/testing).
**Pass criteria and thresholds**: 100% of rule examples match; 0 rule violations possible via API; money totals match to the smallest unit.
**Typical bugs found**: discount applied twice; rule only in UI; approval self-approve; limit race oversells; commission rounding drift; changed config alters historical records.
**Severity guide**: S1 financial/rule violation exploitable; S2 wrong calculation in common case; S3 rare case; S4 display only.
**AI agent feasibility and limits**: P. Agent can run examples and compare; human/client must confirm rule intent. Unconfirmed expectations = "inferred".
**Safety**: no real payouts/charges; do not alter production rule configs.

### 9.A State-change propagation (see also 175)
- [ ] For every entity state change (suspend/ban seller, withdraw consent, mark sold, unverify, unpublish, delete, role change, price change) list every surface that shows or uses the entity: public listing, search, sitemap, feeds, notifications, cart/checkout, admin lists, exports, cache, API, mobile app. After the change, check each surface in a second session and after reload; the entity must disappear or change everywhere.
- [ ] Pass: matrix state x surface fully ticked; any surface still showing the old state is a finding (usually High for suspended/withdrawn/unverified content that stays public).
**Safety**: tagged test entities on staging/local; reverse each change and verify the reverse too.

### 9.B Booking and reservation life cycle (see also 136.D, 140, 98)
The state machine and its case per arrow are in `12-flow-based-case-design.md` 6.10. These are the extra checks that real booking bugs come from.
- [ ] Slot hold during checkout: the slot is held for a stated time (example 10 min) while the client pays; a second client sees it taken; the hold expires on time and the slot returns; paying after the hold expired is refused or refunded, never double-booked.
- [ ] Last slot race: two clients book the same slot at the same moment (two sessions, parallel API calls): exactly one booking, the other gets a clear message and no charge (98).
- [ ] Capacity: a slot with capacity N accepts N and refuses N+1; group bookings count every seat; cancelling frees exactly the seats booked.
- [ ] Booking window: minimum notice (2 h: 1 h 59 min refused, 2 h 00 min accepted), furthest date allowed, buffer between jobs, job length rounding (90 min on a 60 min grid).
- [ ] Time zones: provider and client in different zones see the same instant; reminder sent at the right local time; a booking at a time that does not exist on a DST day (02:30 on spring-forward) is refused or moved as stated (140).
- [ ] Opening hours across midnight (22:00 to 02:00) and day off; a holiday blocks booking.
- [ ] Price snapshot: the price, commission rate and tax rate at booking time stay on that booking after the provider or admin changes them (9, rule change).
- [ ] Recurring bookings: weekly series; edit one or all; cancel one; series across a DST change keeps the local time; payment per occurrence or up front.
- [ ] External calendar sync (if present): an event in the provider's calendar blocks the slot; a deleted booking frees it.
- [ ] Charge timing vs card hold: authorising at booking and capturing at the job fails for bookings beyond the hold life (136.D).
- [ ] Completion: who confirms, auto-complete after X hours, and payout release tied to completion; complete before start refused (API too).
- [ ] Waitlist (if present): a freed slot goes to the first in line once.
- [ ] Every state change: both roles' lists, counts, notifications and the money effect agree (6.10, 6.11, 6.12 in file 12).
**Typical bugs**: double booking under concurrency; hold never released; booking shown at the wrong hour for the other role; minimum-notice rule only in the UI; recurring series shifts an hour after DST; price changed on existing bookings; auto-complete releases money for a job that was cancelled.
**Severity**: double booking or money released for an undelivered job = High; wrong displayed time = High when it causes a missed job, else Medium; copy = Low.
**Safety**: bookings only between the run's own test accounts; cancel or tag them for cleanup (residual state in the report).

### 9.C Notification matrix per business event (in-app, email, push, SMS)
Channel mechanics are in 83 (push) and 139 (email); this is what the business needs from them. Build one row per state change in the flow map: event, recipient, channel, text pattern, amount, link target. `12-flow-based-case-design.md` 6.12 has the case skeleton.
- [ ] Right recipient only: the other party, never the actor, never a third user. A notification about order A sent to the provider of order B is a data leak (Critical when it shows names, addresses or amounts).
- [ ] Same number everywhere: amount, date and time in the push, email, in-app entry and receipt equal the order detail (I6). Example: accepted booking shows 90.40 in all four.
- [ ] Recipient's language and time zone, not the actor's or the server's: a 10:00 booking made by a client in UTC+5:30 shows the provider's local time to the provider (140).
- [ ] Stale messages: a reminder ("your job starts in 1 hour") is not sent for a booking that was cancelled, rescheduled or completed; scheduled sends are cancelled with the state change (156).
- [ ] Exactly once per event and channel: retries, webhook replay and two servers do not send twice; one event does not send both "cancelled" and "refunded" with different amounts.
- [ ] Order: "refund issued" does not arrive before "booking cancelled"; out-of-order delivery is shown in the right order in the in-app list.
- [ ] Link target opens the right object for that user; a link opened by another account is refused (26), and a logged-out tap goes to sign-in, then the object (82).
- [ ] Preferences: marketing can be turned off; transactional messages (receipt, cancellation, refund, payout failed, security change) still arrive and say why; turned-off channels stay off after an app update.
- [ ] Unread counts: badge, tab count and list agree after read on another device; the count never goes negative.
- [ ] Money and security events always notify: payout sent, payout failed, bank details changed (to the old contact too), refund, dispute opened, sign-in from a new device.
- [ ] Content safety: user text inside a notification (service title, chat preview) is shown as text, not HTML; no full card number, password or one-time code beyond what is needed.
**Typical bugs**: reminder for a cancelled job; notification to the actor instead of the other side; amount in the email differs from the order; time in the server's zone; duplicate push on retry; opt-out also silences receipts; deep link opens another user's order.
**Severity**: wrong recipient with personal data = Critical; wrong amount or time that causes a missed job or a wrong payment = High; duplicates or stale reminders = Medium; wording = Low.
**Safety**: only the run's own test accounts, test inbox and test devices; never send to real users.

## 10 Content/copy testing
**Goal**: Verify all text, labels, images, legal copy, and translations are correct, consistent, and match approved copy.
**Preconditions**: Approved copy deck or Figma text; list of locales; glossary; brand guidelines.
**Checks**
- [ ] Compare every screen's visible text against approved copy/Figma; log differences.
- [ ] Spelling/grammar pass per language; consistent product names, capitalization, punctuation.
- [ ] No placeholder text ("Lorem ipsum", "TODO", "Test", "Button", "undefined", "null", `{{var}}`, `%s`, `NaN`).
- [ ] No debug/dev strings in release (staging URLs, "test user", internal codes).
- [ ] Variable interpolation correct: names, counts, plurals ("1 item" vs "2 items"), ordinals, gender where used.
- [ ] Dates, numbers, currency formatted per locale in text and emails.
- [ ] Tone/voice consistent across app, emails, push, SMS, error messages.
- [ ] Legal copy present and current: terms, privacy policy links, consent text, company name/address, copyright year.
- [ ] Contact details (email, phone, support URL) correct and working; social links open right pages.
- [ ] Images: correct, not placeholder, alt text present on web, no broken images, no copyrighted/stock watermark.
- [ ] Truncation/overflow of long copy and long translations (German, Russian, Mongolian).
- [ ] Emails/SMS/push templates: subject, preheader, body, footer, unsubscribe; correct sender name.
- [ ] Empty-state and error copy exists for every state.
- [ ] Store listing copy and screenshots match the actual app (see app store compliance).
- [ ] Hard-coded strings not in localization files (grep for literals) (see i18n types).
- [ ] Offensive/biased wording check; accessibility of language (plain, reading level) (inferred/standard).
**Tools/commands**: Figma compare (manual or MCP), `grep`/`rg` for literals and placeholders, LanguageTool/Grammarly, Flutter `gen-l10n` missing keys report, i18next-parser, pseudo-localization.
**Pass criteria and thresholds**: 0 placeholders/untranslated keys in release; 100% screens match approved copy or have approved deviation.
**Typical bugs found**: raw keys shown; `{name}` unreplaced; wrong plural; stale year; staging email in footer; truncated button.
**Severity guide**: S2 legal/pricing wording wrong; S3 untranslated string/typo in key flow; S4 typo elsewhere.
**AI agent feasibility and limits**: P: detection of placeholders/differences F; judging brand tone, translation quality in minor languages needs a native human.
**Safety**: do not send test content to real addresses; do not publish copy externally.

---------------------------------------------------------------
# PART B: PROCESS-LEVEL (107-121)
---------------------------------------------------------------

## 107 Smoke testing
**Goal**: Fast broad check (minutes) that a new build/deploy is stable enough for deeper testing.
**Preconditions**: Deployed build/URL; credentials; smoke suite list of 10-30 checks, automated if possible.
**Checks**
- [ ] Build installs/launches (APK/IPA/AAB signed correctly; web URL returns 200) with no crash on cold start.
- [ ] Correct version/build number shown and matches release ticket; correct environment (not pointing at prod from staging build or vice versa).
- [ ] Health endpoint(s) return 200 and dependencies (DB, cache, queue) report up.
- [ ] Sign-up/login with a test account works; logout works.
- [ ] Home/dashboard loads with data in under agreed time.
- [ ] One core read action per role (list, detail) succeeds.
- [ ] One core write action per role succeeds and persists (in test env).
- [ ] Payment sandbox checkout completes with test card (if payment in scope).
- [ ] Push/email/SMS test path delivers to sandbox sink.
- [ ] Admin panel login and one admin action work.
- [ ] No console errors/red screens/crash logs on the above paths; Crashlytics/Sentry shows 0 new crashes.
- [ ] DB migration state matches expected (no pending migrations).
- [ ] Static assets, fonts, icons, images load (no 404 in network tab).
- [ ] Third-party keys present for this env (maps, auth, analytics) and not blank.
- [ ] Decision logged: GO (continue) or NO-GO (reject build) with evidence.
**Tools/commands**: curl health checks; Playwright smoke tag (`@smoke`); Maestro flow; Firebase Test Lab Robo test; `adb install`, `adb shell am start -W` (cold start); CI gating job.
**Pass criteria and thresholds**: 100% of smoke checks pass; suite runtime under ~10 min (inferred/standard); any failure rejects the build.
**Typical bugs found**: wrong environment URL; missing config/secret; release-build-only crash (R8/ProGuard); broken signing; migration not run.
**Severity guide**: any smoke failure is S1 for build acceptance.
**AI agent feasibility and limits**: F for web/API; P for mobile (emulator); real-device install/signing checks need human or device farm.
**Safety**: read-mostly; create only tagged test data; never smoke-test payments with live keys.

## 108 Sanity testing
**Goal**: Narrow, quick check that a specific fix/change works and nearby behavior is not obviously broken.
**Preconditions**: Ticket with change description and repro steps; build containing the change.
**Checks**
- [ ] Reproduce the original bug on the old build first (or confirm repro steps from ticket).
- [ ] On the new build, run exact repro steps; bug no longer occurs.
- [ ] Test neighbors: same screen, same API, same component, same data type.
- [ ] Test the opposite/negative path of the fixed behavior.
- [ ] Test on each platform/role stated in the ticket.
- [ ] Check logs/console for new errors in that area.
- [ ] Confirm no new warnings in DB (migration applied OK).
- [ ] Check related requirement/AC still holds.
- [ ] Record pass/fail with evidence and build number; if fail, reopen with new evidence.
- [ ] Decide whether to expand to regression of the module (see 109).
**Tools/commands**: ticket repro, Postman, targeted Playwright test, git diff to identify touched modules.
**Pass criteria and thresholds**: fix verified, 0 new defects in adjacent area; time-box 15-60 min.
**Typical bugs found**: fix only on one platform; fix covers one role; fix moves bug elsewhere.
**Severity guide**: sanity fail on a hotfix = S1 for release; else follow original bug severity.
**AI agent feasibility and limits**: F when repro is reliable; P when it needs a specific device/data from the client.
**Safety**: same as repro environment; do not reproduce destructive bugs on shared data.

## 109 Regression testing
**Goal**: Confirm that existing functionality still works after changes.
**Preconditions**: Regression suite prioritized by risk; stable baseline results; change impact list.
**Checks**
- [ ] Select scope: full regression (release), risk-based subset (sprint), impact-based (PR), using git diff + dependency map.
- [ ] Always include P0 journeys (login, core flow, payments, permissions) in every cycle.
- [ ] Re-run all tests tied to bugs fixed in the last N releases (bug-derived regression tests).
- [ ] Compare results with previous baseline; new failures = regressions, investigate before classifying flaky.
- [ ] Visual regression on key screens (see 55) and API contract diff (see 39).
- [ ] Cross-platform/browser sweep on the changed areas.
- [ ] Old-app-version compatibility: previous published app versions against new API (see 42, 90).
- [ ] Upgrade path test: install previous release, create data, upgrade to new build; data intact.
- [ ] Migrations: run on a copy of prod-like data volume.
- [ ] Config/flag defaults unchanged unless intended.
- [ ] Add new regression tests for each fixed escaped defect; remove/repair obsolete ones.
- [ ] Track regression suite metrics: duration, pass rate, flake rate, defects found per cycle.
**Tools/commands**: CI (GitHub Actions/Codemagic/Bitrise); Playwright; Flutter integration_test; Newman; test-impact tools; Percy/Chromatic for visuals.
**Pass criteria and thresholds**: 0 failing P0 tests; <= agreed number of known/waived failures with tickets; pass rate >= 98% excluding quarantined flakes (inferred/standard practice).
**Typical bugs found**: shared component change breaks other screens; API field renamed breaks old app; migration alters defaults.
**Severity guide**: regression in P0 = S1; in core feature = S2.
**AI agent feasibility and limits**: F for automated; P for exploratory regression and device-specific.
**Safety**: run on staging/test; do not run destructive regression on shared data without isolation.

## 110 Exploratory testing
**Goal**: Simultaneous learning, design, and execution to find defects scripted tests miss.
**Preconditions**: Charters (mission, area, time-box 60-90 min); notes template; recording tool; test data.
**Checks**
- [ ] Write charter: "Explore [area] with [resource/data/role] to discover [risk]".
- [ ] Apply heuristics: SFDIPOT (Structure, Function, Data, Interfaces, Platform, Operations, Time), CRUD, boundaries, Goldilocks (too big/small/just right), interruptions.
- [ ] Tours: feature tour, money tour, back-alley tour (rarely used features), saboteur tour (try to break), landmark tour.
- [ ] Vary data: empty, huge, special chars, unicode, duplicates.
- [ ] Vary sequence: out of order, repeat, cancel, back, parallel sessions.
- [ ] Vary environment: network, orientation, locale, time zone, text scale, dark mode, low battery.
- [ ] Vary identity: each role, logged out, expired session, two accounts at once.
- [ ] Watch for oracles: consistency with spec, with similar features, with past behavior, with user expectations, with claims in marketing/legal text.
- [ ] Capture notes continuously: what was done, what was seen, questions, bugs, risks.
- [ ] For each suspected bug, reproduce 2+ times, minimize steps, capture evidence before filing; unverified suspicions labelled "inferred".
- [ ] Debrief: coverage achieved, bugs, issues, new test ideas, areas not covered.
- [ ] Convert valuable discoveries into scripted regression tests.
**Tools/commands**: screen recorder, session-based test management notes (Rapid Reporter, spreadsheet), browser DevTools, proxy, `adb logcat`.
**Pass criteria and thresholds**: no pass/fail by count; measure charters completed, bugs found per hour, areas covered; all verified bugs have repro.
**Typical bugs found**: odd state combos, UX dead ends, data-dependent crashes, cross-feature interactions.
**Severity guide**: standard bug severity.
**AI agent feasibility and limits**: P: an agent can run charter-driven exploration in web/emulator and log findings; human intuition, UX judgment, real-device and real-world context are limited for agents.
**Safety**: exploration only on test env; saboteur tour never on production or shared data.

## 111 UAT (User Acceptance Testing)
**Goal**: Client/business users confirm the system meets their needs and acceptance criteria before release.
**Preconditions**: Signed acceptance criteria; UAT environment mirroring prod; UAT scripts; trained testers; sign-off template.
**Checks**
- [ ] Entry criteria met: system test done, 0 open S1/S2, build frozen, UAT env stable, test data loaded.
- [ ] UAT scenarios mapped to business processes and acceptance criteria in the contract/SOW.
- [ ] Each scenario has steps, data, expected result, pass/fail field, tester name/date, evidence.
- [ ] Representative users per role execute scenarios (not only the PM).
- [ ] Defects triaged jointly: defect vs change request vs misunderstanding; labelled clearly.
- [ ] Re-test fixed defects and regression of affected scenarios.
- [ ] Verify reports/exports/invoices clients rely on match their expected numbers.
- [ ] Verify branding, content, legal text approved by client.
- [ ] Verify data migration results with client sample records.
- [ ] Exit criteria: all must-have scenarios pass; open defects accepted in writing; formal sign-off (email or form) recorded.
- [ ] Hand over release notes, known issues, user guide, credentials rotation plan.
**Tools/commands**: shared tracker (ClickUp/Jira/sheet), screen-record, UAT checklist PDF, TestFlight/Play internal track, staging URL.
**Pass criteria and thresholds**: 100% must-have scenarios pass; 0 open S1/S2; written sign-off; defined waiver list.
**Typical bugs found**: requirement misunderstanding; missing report columns; role permission mismatch to real org chart; copy/business term errors.
**Severity guide**: business-impact driven; S1 if client cannot run core process.
**AI agent feasibility and limits**: N/P: agent can prepare scripts, pre-run scenarios, track results; humans from client must accept. Agent cannot give sign-off.
**Safety**: UAT with masked/synthetic data; do not give UAT testers production credentials.

## 112 Alpha/beta testing
**Goal**: Gather real-user feedback and crash data from an internal (alpha) and limited external (beta) audience before general release.
**Preconditions**: Distribution channel (TestFlight, Play Internal/Closed/Open testing, Firebase App Distribution, staging URL); feedback channel; crash reporting; exit criteria.
**Checks**
- [ ] Define audience, size, devices/OS spread, duration, goals and exit criteria (crash-free rate, bug count, NPS/feedback).
- [ ] Build is release-signed (not debug) and uses production-like config but pointing at non-prod or controlled prod per plan.
- [ ] Crashlytics/Sentry, analytics and logging enabled; verify events arrive from a beta device.
- [ ] Install via invite/link works on iOS (TestFlight, expiry 90 days) and Android (Play tracks); verify minimum OS enforced.
- [ ] Onboarding of testers: instructions, known issues, how to report (in-app feedback link, form).
- [ ] Monitor crash-free sessions/users, ANR rate, funnel completion, support tickets daily.
- [ ] Triage beta feedback within a set SLA; dedupe; label verified vs reported.
- [ ] Verify update flow: tester updates beta to next build without data loss.
- [ ] Staged rollout (Play staged % / App Store phased release) with halt criteria.
- [ ] Privacy: beta data handling and consent for feedback/screenshots.
- [ ] Verify the beta does not send marketing/notifications to real customers by mistake.
- [ ] Close beta: summarize findings, fix list, go/no-go.
**Tools/commands**: TestFlight, Play Console, Firebase App Distribution, Crashlytics, Sentry, Google Forms.
**Pass criteria and thresholds**: crash-free users target e.g. >= 99.5% and ANR below Play bad-behavior thresholds (Android vitals thresholds should be checked in Play docs at the time); exit criteria met; 0 open S1.
**Typical bugs found**: device-specific crashes, OEM battery killers, locale issues, onboarding confusion, permissions rationale gaps.
**Severity guide**: crash on launch/core flow S1; others as standard.
**AI agent feasibility and limits**: P: agent can set up checklists, analyse crash data and feedback; real users and devices required.
**Safety**: do not invite real customers into a build that writes to production without explicit client approval; do not collect personal data without consent.

## 113 A/B experiment validation
**Goal**: Verify experiment assignment, exposure, event tracking, and variant behavior are correct so results are trustworthy.
**Preconditions**: Experiment spec (hypothesis, variants, allocation, metric, sample size, duration); experiment platform (Firebase Remote Config/A/B Testing, GrowthBook, Optimizely, Statsig).
**Checks**
- [ ] Each variant renders correctly and the control equals current production behavior.
- [ ] Assignment is sticky: same user sees same variant across sessions/devices (where identified) and after app restart.
- [ ] Allocation split matches spec within statistical tolerance (e.g. chi-square sample ratio mismatch test) on test traffic.
- [ ] Users outside targeting (country, version, platform) are not enrolled.
- [ ] Exposure event fires once at the moment of first exposure, not on assignment or page load unseen.
- [ ] Conversion/metric events fire in all variants with same schema and attribute to correct variant.
- [ ] No variant-specific crash or performance regression (check variant load time).
- [ ] Mutually exclusive experiments do not overlap; interaction between concurrent experiments checked.
- [ ] Kill switch: turning the experiment off restores control for everyone without app update.
- [ ] Cached config/offline: app with no network uses last known or default variant safely.
- [ ] Variant forcing for QA (override link/flag) works and is not available to public.
- [ ] Analytics tagged with experiment ID/variant in downstream tools (see 154).
- [ ] Legal/consent: experiment data covered by consent where needed.
- [ ] Sample ratio mismatch or flicker (visible swap from control to variant) not present.
**Tools/commands**: Firebase A/B Testing + Remote Config, GrowthBook SRM checker, analytics debug views (Firebase DebugView, GA4 DebugView), scripts to simulate N users.
**Pass criteria and thresholds**: SRM p-value above chosen alpha (e.g. > 0.01); 100% exposures logged; 0 variant defects; kill switch verified.
**Typical bugs found**: flicker; non-sticky assignment; events missing in variant B; wrong audience; exposure logged on assignment causing diluted metrics.
**Severity guide**: S2 invalidates experiment or breaks variant; S1 variant breaks checkout; S3 minor tracking gap.
**AI agent feasibility and limits**: P: verify variants and events via scripted sessions; statistical interpretation and business decisions need a human.
**Safety**: do not expose experiments to production users while testing; use QA overrides.

## 114 Release/deployment verification
**Goal**: Verify that what was deployed is the right artifact, configured correctly, and working in the target environment.
**Preconditions**: Release checklist, artifact IDs/hashes, environment config, rollback plan, release notes.
**Checks**
- [ ] Artifact identity: version/build/commit SHA matches release; checksums match CI output; signed with the release key (Android upload key vs Play app signing; iOS distribution certificate).
- [ ] Release-mode build verified (not debug): obfuscation/R8 on, debug banner off, logging level production, no dev menus.
- [ ] Environment variables/secrets exist for target env and none are default/dev values; no secrets inside the shipped bundle (see 23).
- [ ] DB migrations applied once, in order; schema version recorded; backward-compatible with previous app/API during rollout.
- [ ] Post-deploy smoke (107) passes against the target environment.
- [ ] Health checks, readiness probes, and monitoring dashboards green; alerts armed.
- [ ] Cache/CDN invalidated for new assets; old service worker replaced (see 155, 152).
- [ ] Domains, DNS, TLS certificates valid; redirects (http->https, www) correct.
- [ ] Third-party webhooks/callbacks point to correct URLs for this env (Stripe, payment gateways).
- [ ] Cron/queue workers started with new code version; old workers drained.
- [ ] Feature flags in expected state for launch (see 116).
- [ ] Store submission verified: metadata, privacy declarations, data safety form, screenshots, version code increment, target SDK level.
- [ ] Rollout strategy applied (staged %, canary, blue/green); halt thresholds defined.
- [ ] First hour monitoring: error rate, latency, crash-free, payment success, signup conversion vs baseline.
- [ ] Release notes and changelog accurate; stakeholders notified.
**Tools/commands**: `sha256sum`, `apksigner verify --print-certs`, `aapt dump badging`, `codesign -dv`, `kubectl rollout status` or platform equivalent, `prisma migrate status`, curl `/health`, Sentry release tracking.
**Pass criteria and thresholds**: version matches; migrations clean; smoke 100%; error rate within agreed delta of baseline (e.g. <= 1.5x) for first hour (inferred/standard).
**Typical bugs found**: wrong env vars; migration not run; stale CDN assets; debug build shipped; webhook URL pointing at staging; version code not incremented.
**Severity guide**: S1 wrong artifact/config in prod; S2 partial rollout mismatch.
**AI agent feasibility and limits**: P: read-only verification of endpoints and artifacts; deployment actions on production need human approval.
**Safety**: never deploy or change prod config without explicit human approval; verification must be read-only on prod; no test purchases on live keys.

## 115 Rollback testing
**Goal**: Prove that a bad release can be reverted quickly without data loss or inconsistency.
**Preconditions**: Rollback plan; previous artifact retained; staging with prod-like data; DB migration strategy (expand/contract).
**Checks**
- [ ] Rehearse rollback on staging: deploy N, create data, roll back to N-1; app functions.
- [ ] Migrations are backward compatible (expand then contract); old code runs against new schema; verify columns added are nullable/defaulted.
- [ ] Destructive migrations (drop/rename column) are deferred until after the release is considered stable.
- [ ] Data created by N is readable by N-1 (new enum values, new fields) or gracefully ignored.
- [ ] Mobile: users cannot roll back an installed app; verify server stays compatible with N and N-1 and that force-update / remote kill switch (see 90, 116) can disable bad features.
- [ ] Feature flags can disable new features instantly without redeploy.
- [ ] Queue messages enqueued by N processed correctly by N-1 (or drained first).
- [ ] Cached data/CDN/service worker rolled back or invalidated.
- [ ] Rollback time measured against target (RTO); steps documented and executable by on-call.
- [ ] Config/secrets rolled back too if changed.
- [ ] After rollback: smoke test, data integrity queries, reconcile payments created during bad window.
- [ ] Roll-forward alternative documented (when rollback is unsafe).
- [ ] Post-mortem checklist after real rollback.
**Tools/commands**: `prisma migrate` with shadow DB, down-migration scripts, blue/green or Cloud Run revision traffic split, Firebase Hosting rollback, Play staged rollout halt, feature-flag console.
**Pass criteria and thresholds**: rollback completes within target (e.g. < 15 min, inferred); 0 data loss; old version runs normally on post-N data.
**Typical bugs found**: irreversible migration; old code crashes on new enum; queue poison messages; cache serving new-format data to old code.
**Severity guide**: S1 rollback impossible or loses data; S2 slow/manual rollback.
**AI agent feasibility and limits**: P: can rehearse on staging; production rollback decisions are human.
**Safety**: rehearse only on staging copies with masked data; never roll back prod unprompted.

## 116 Config/feature-flag testing
**Goal**: Verify every flag/config value path works, defaults are safe, and flags can be toggled without breaking the app.
**Preconditions**: Flag inventory (name, owner, default, targeting, expiry); flag platform (Firebase Remote Config, LaunchDarkly, GrowthBook, env vars).
**Checks**
- [ ] Inventory every flag with default value and safe state; flag off = old behavior.
- [ ] Test each flag ON and OFF for affected flows; also high-risk pairs of flags together.
- [ ] Default when config fetch fails/offline/first launch/timeout: safe default, app does not block on fetch.
- [ ] Fetch throttling/caching (Remote Config minimum fetch interval) understood; verify update appears within expected time.
- [ ] Targeting rules: by user, role, country, app version, platform, percentage; verify with sample users.
- [ ] Rollout percentage monotonic: user in 10% remains in at 50%.
- [ ] Kill switch changes behavior in a running app without redeploy.
- [ ] Type/parse errors: wrong type or malformed JSON config value does not crash; app falls back.
- [ ] Config values validated (ranges, URLs, enums) before use; limits on server side not only flag.
- [ ] Per-environment config separate (dev/stage/prod); no prod key in staging config and vice versa.
- [ ] Secrets not stored in client-readable remote config.
- [ ] Stale flags removed after rollout; dead code paths removed (see 134).
- [ ] Flag change audit trail and permissions on who can flip.
- [ ] Old app versions behave sensibly with new flag values/unknown keys.
- [ ] Server and client agree on flag state for same user.
**Tools/commands**: Firebase Remote Config console + REST API; `flutter run --dart-define`; env var matrices in CI; unit tests that inject flag providers.
**Pass criteria and thresholds**: every flag has tested ON/OFF; safe default verified; kill switch takes effect within documented time.
**Typical bugs found**: app blocks on config fetch; flag only hides UI but API still open; stale flag shows half-built feature; wrong env config.
**Severity guide**: S1 flag exposes unfinished/unsafe feature or default unsafe; S2 kill switch ineffective.
**AI agent feasibility and limits**: F for toggling in test projects; humans needed for production flag changes.
**Safety**: never flip production flags during testing; use separate Firebase project/flag environment.

## 117 Environment parity
**Goal**: Ensure dev/staging/prod differences do not hide or create bugs.
**Preconditions**: Environment inventory; IaC or config diff tooling.
**Checks**
- [ ] Compare runtime versions (Node, Postgres major version, OS, Flutter/Dart, Gradle/Xcode) across envs.
- [ ] Compare DB schema (prisma migrate diff), indexes, extensions, collation, time zone setting.
- [ ] Compare config keys (names, types) across envs; only values differ intentionally and are documented.
- [ ] Compare infra: instance sizes, replicas, CDN, WAF, proxies, TLS termination, HTTP/2, upload size limits, timeouts.
- [ ] Compare third-party accounts: sandbox vs live parity of APIs (Stripe test vs live differences, SMS provider test behavior).
- [ ] Compare data shape: staging data resembles prod (volume, null patterns, unicode) via masked snapshot.
- [ ] Compare build flavors: debug vs release vs profile behavior; R8, obfuscation, tree-shaking, minification.
- [ ] Compare Firebase projects: security rules, indexes, App Check config, auth providers, authorized domains.
- [ ] Compare CORS, cookies (Secure, SameSite, domain), redirect URIs, OAuth client IDs.
- [ ] Compare time/clock/NTP and background job schedules.
- [ ] Compare email/SMS sinks: staging must not reach real recipients.
- [ ] Run same smoke/regression on staging and prod (read-only) and diff results.
- [ ] Document accepted differences; track drift via periodic diff job.
**Tools/commands**: `prisma migrate diff`, `pg_dump --schema-only` diff, `terraform plan`, `docker compose config`, `diff <(env)`, Firebase `firebase deploy --only firestore:rules --dry-run` style compare (inferred; check CLI), `flutter doctor -v`.
**Pass criteria and thresholds**: 0 undocumented differences in runtime/schema/config keys; documented differences each justified.
**Typical bugs found**: works on staging, fails on prod due to proxy body limit; different Postgres collation sorting; missing index; release-only R8 crash; missing rules deploy.
**Severity guide**: S1 prod misconfig causing outage/security; S2 drift causing test blindness.
**AI agent feasibility and limits**: F for diffs from provided config; prod access should be read-only and approved.
**Safety**: read-only against prod; do not copy unmasked prod data into non-prod.

## 118 CI/CD pipeline testing
**Goal**: Verify the pipeline builds, tests, scans, signs, and deploys correctly and fails when it should.
**Preconditions**: Pipeline definitions (GitHub Actions, Codemagic, Bitrise, Fastlane, Vercel); protected branches; secrets store.
**Checks**
- [ ] Clean-clone build succeeds with no local-only dependencies (build reproducibility, see 133).
- [ ] Pipeline fails on failing unit/integration tests, lint errors, type errors; verify by introducing a deliberate failure on a throwaway branch.
- [ ] Required status checks enforced on main; no force-push; reviews required.
- [ ] Secrets only available to intended jobs; not exposed to forked PRs; not printed in logs (masking works).
- [ ] Caching works and cache poisoning not possible across branches (inferred/standard practice).
- [ ] Security stages run: SAST, dependency scan, secrets scan, license check (see 20-23, 131).
- [ ] Artifacts: versioned, checksummed, retained; signing keys stored in secure store; release signing only on protected branch/tag.
- [ ] Build number auto-increments and is unique (versionCode/CFBundleVersion).
- [ ] Environment-specific builds (flavors) pick correct config.
- [ ] Deploy to staging automatic; production gated by manual approval; rollback job exists.
- [ ] DB migration job runs before/with deploy with lock and failure handling.
- [ ] Notifications on failure; flaky retry policy bounded.
- [ ] Pipeline time within budget; parallelization and test sharding work; no skipped tests silently.
- [ ] Pinned action/image versions (hash pins for third-party actions); least-privilege `GITHUB_TOKEN` permissions.
- [ ] Concurrency control: two deploys do not overlap.
- [ ] Failed deploy leaves previous version serving.
**Tools/commands**: `act` (local Actions), `actionlint`, `gh run list/view`, Fastlane lanes, Trivy, gitleaks, `gh api` for branch protection (read).
**Pass criteria and thresholds**: deliberate-failure tests make the pipeline red; prod deploy requires approval; no secrets in logs; pipeline reproducible.
**Typical bugs found**: tests skipped but green; secrets echoed; unpinned action; missing approval; deploy job overwriting newer build; version code collision.
**Severity guide**: S1 secrets leak or unreviewed prod deploy possible; S2 gates not enforced; S3 slow/noisy.
**AI agent feasibility and limits**: F for reading configs and logs; changes to pipelines/production need human review.
**Safety**: never run pipeline experiments on main/prod; use throwaway branches; do not print or exfiltrate secrets.

## 119 Test-data management
**Goal**: Ensure test data is realistic, isolated, repeatable, privacy-safe, and cleaned up.
**Preconditions**: Data model; seed scripts; masking tooling; environment policy.
**Checks**
- [ ] Seed scripts create deterministic baseline per role/tenant (admin, user, provider, empty tenant, large tenant).
- [ ] Seeds idempotent (re-run safe) and versioned with schema migrations.
- [ ] No production PII in non-prod; masked or synthetic; verify by scanning DB for real emails/phones.
- [ ] Test accounts clearly labelled (domain like @example.test); documented credentials stored in secret manager not in docs.
- [ ] Isolation: each test/run creates its own unique data (prefix/UUID) and does not rely on others.
- [ ] Cleanup: teardown deletes created data; orphan detector run after suites.
- [ ] Data variety: boundary, unicode, long, empty, historic dates, multiple currencies/time zones.
- [ ] Volume dataset for performance/pagination tests (10k-1M rows).
- [ ] Reset/refresh process for shared env with schedule and notification.
- [ ] Sandbox third-party test data documented (Stripe test cards, Firebase test phone numbers).
- [ ] Time-dependent data uses relative dates or frozen clock.
- [ ] External IDs/webhook payload fixtures stored and signed fixtures regenerated when secrets rotate.
- [ ] GDPR-like requests: test accounts deletable.
- [ ] Data states for each state-machine state available quickly (fixtures).
**Tools/commands**: Prisma `db seed`, Faker, Firebase emulator `--import/--export`, `pg_dump` + anonymizer (postgres-anonymizer, pgAnonymize), Testcontainers, factory libraries.
**Pass criteria and thresholds**: seed reproducible on clean DB; 0 real PII in non-prod; 0 orphaned test records after cleanup.
**Typical bugs found**: tests depend on leftover data; shared accounts locked by other tests; real emails in staging triggered real mail.
**Severity guide**: S1 real PII/real email exposure from test data; S2 tests unreliable due to data; S3 hygiene.
**AI agent feasibility and limits**: F for generating/seeding in test env.
**Safety**: never seed or clean production; never use real customers' data; do not store credentials in the reference or reports.

## 120 Flaky test triage
**Goal**: Identify, classify, and fix or quarantine tests that pass/fail non-deterministically.
**Preconditions**: CI history; ability to rerun; logs/traces/videos retained.
**Checks**
- [ ] Detect: rerun failing test N times (e.g. 20-50) on same commit; compute failure rate; any mix of pass/fail on same code = flaky.
- [ ] Differentiate real intermittent product bug (race, timing) from test flake: check app logs/traces at failure.
- [ ] Classify cause: async/wait/timeouts, shared state/order dependence, test data collision, time/date dependence, network/third-party, animation/rendering, resource limits (CPU), parallelism, randomness without seed.
- [ ] Run tests in random order and in isolation to expose order dependence.
- [ ] Run under CPU throttling/slow machine to expose timing assumptions.
- [ ] Replace sleeps with condition-based waits; use auto-waiting locators; avoid brittle selectors.
- [ ] Stub external services in non-E2E tests; control clock and random.
- [ ] Quarantine policy: flaky test tagged, moved out of blocking path, ticket with owner and deadline; do not silently ignore.
- [ ] Track flake rate per test and suite; trend dashboard.
- [ ] Retries: allow limited retry only as mitigation; report retried passes as flaky signal.
- [ ] Verify fix with repeated runs (e.g. 100 passes) before un-quarantine.
- [ ] Do not label a failure flaky until compared against prior baseline (could be real regression).
**Tools/commands**: Playwright `--repeat-each`, `--retries`, trace viewer; pytest `-p randomly`, `pytest-repeat`; Jest `--runInBand` vs parallel; GitHub Actions rerun analytics; Flutter `--test-randomize-ordering-seed`.
**Pass criteria and thresholds**: flake rate target < 1-2% per suite (inferred/standard practice); quarantined tests each have ticket and owner; 0 unexplained retries on P0.
**Typical bugs found**: race in product code revealed by flake; shared test account; timing waits; timezone-dependent assertions.
**Severity guide**: S2 flake hides real defects in P0 pipeline; S3 otherwise.
**AI agent feasibility and limits**: F for rerun/analysis; human for judgment on product race vs test race when ambiguous.
**Safety**: reruns on test env only; avoid hammering third-party sandboxes (Stripe test mode returns 429 on heavy load, see https://docs.stripe.com/testing).

## 121 Confirmation/retest
**Goal**: Verify a reported defect is truly fixed, using the original reproduction, before closing.
**Preconditions**: Original bug report with steps, data, build, evidence; fixed build.
**Checks**
- [ ] Re-run exact original steps with original data/role/device/OS/locale.
- [ ] Confirm expected behavior now holds; capture evidence and fixed build number.
- [ ] Run variations: different data, other roles, other platforms where the bug could also occur.
- [ ] Verify fix at root cause level (API/DB) not just UI masking.
- [ ] Check the fix did not alter documented behavior (quick regression of area, see 109).
- [ ] Verify related log errors gone and monitoring metric returned to normal.
- [ ] If reopened: add new evidence and what differs.
- [ ] Update regression suite with a test for this bug.
- [ ] Close only with evidence; if reproduction conditions cannot be recreated, mark "unable to verify" not "fixed".
- [ ] Verify fix on the release candidate and in the target environment, not only dev.
**Tools/commands**: original ticket, same device/emulator image, Postman collection, DB queries.
**Pass criteria and thresholds**: 100% of original steps now correct on target build; no new related defects.
**Typical bugs found**: partial fix; fix on one platform; regression nearby; fix only masks in UI.
**Severity guide**: reopen keeps original severity; failed retest of S1 blocks release.
**AI agent feasibility and limits**: F when repro is deterministic and environment available; P for device-specific.
**Safety**: same as original repro; do not retest on production data.

### 121.A Retest of earlier findings and partial fixes
- [ ] Input: previous `findings.json` with lifecycle states (open, fixed_per_dev, confirmed_fixed, product_question, wont_fix). Check out the build/commit named in the fix claim first (`git fetch && git log -1 --format=%h`); an old commit gives false "not fixed".
- [ ] For each item replay the original repro steps exactly, then three variants (other role, boundary value, other entry point such as API vs UI). A partial fix (UI hidden but API open, one endpoint of several) stays open with a note.
- [ ] Run the regression set for the touched module (see 109) and compare to the previous results by case ID: new failures are `regression`, not new findings.
- [ ] Update lifecycle only on evidence; keep "fixed per dev (not retested)" separate from "confirmed fixed" (08 A10).
- [ ] Pass: every previous Critical/High retested with evidence; counts per lifecycle by script.
**Safety**: same fences as the original run; no new write types without approval.


---------------------------------------------------------------
# PART C: SPECIALIZED (136-157)
---------------------------------------------------------------

## 136 Payments testing
**Goal**: Verify the entire payment lifecycle (authorize, capture, 3DS, fail, refund, dispute, subscription) is correct, idempotent, secure, and consistent between app, gateway, and DB.
**Preconditions**: Gateway sandbox/test mode keys (Stripe test keys; sandbox accounts for QPay, WeChat Pay, Alipay as available); webhook endpoint reachable (Stripe CLI/ngrok); test cards; DB access.
**Checks**
- [ ] Confirm environment uses test keys only (`sk_test_`/`pk_test_`); live keys absent from test builds; test keys cannot process live payments and vice versa (https://docs.stripe.com/testing).
- [ ] Success: 4242 4242 4242 4242, any future expiry, any 3-digit CVC; order becomes paid ONLY after server confirms (webhook or verified PaymentIntent), not after client redirect.
- [ ] Generic decline 4000 0000 0000 0002; insufficient funds 4000 0000 0000 9995; expired card 4000 0000 0000 0069; CVC fail 4000 0000 0000 0101 / 0127; processing error 4000 0000 0000 0119: each shows correct message, order stays unpaid, user can retry with another card (https://docs.stripe.com/testing).
- [ ] 3D Secure: 4000 0000 0000 3220 (authenticate succeeds), 4000 0084 0000 1629 (authentication then decline); cancel/close the 3DS dialog; failed auth leaves invoice/order unpaid (https://docs.stripe.com/testing, https://docs.stripe.com/billing/testing).
- [ ] Card that attaches but fails on later charge: 4000 0000 0000 0341 for subscription renewal failure (https://docs.stripe.com/billing/testing).
- [ ] Double-click Pay, back button during pay, refresh on result page, two tabs: exactly one charge; idempotency key used for create calls.
- [ ] Network drop after payment success but before client response: user lands in correct state after reopening; no second charge.
- [ ] App killed during 3DS/redirect/wallet sheet: return flow (deep link/return URL) completes or recovers.
- [ ] Amount integrity: server computes amount from server-side prices; tamper client amount/currency/quantity -> rejected; verify minor-unit conversion (cents), zero-decimal currencies (JPY), 3-decimal (KWD) (see 141).
- [ ] Currency mismatch, minimum amount below gateway minimum, maximum limits.
- [ ] Webhooks: signature verified with raw body; invalid/missing signature -> 400; stale timestamp rejected (library default tolerance 5 min); duplicate event IDs processed once; out-of-order events handled; respond 2xx quickly; processing async (https://docs.stripe.com/webhooks).
- [ ] Webhook delivery failures: endpoint down then recovered; Stripe retries (sandbox 3 times over a few hours; live up to 3 days); manual resend works; reconciliation catches missed ones (https://docs.stripe.com/webhooks).
- [ ] Refund: full, partial, multiple partials summing to > total (rejected), refund after dispute, async refund failure card 4000 0000 0000 5126 -> `refund.failed` handled (https://docs.stripe.com/testing).
- [ ] Dispute test card 4061 2199 4639 3810; evidence flow; DB status; balance impact (https://docs.stripe.com/testing).
- [ ] Subscriptions: trial start, trial_will_end event (3 days default), trial end, renewal, upgrade/downgrade proration, cancel at period end, immediate cancel, pause, past_due/unpaid dunning, reactivation; use test clocks (advance up to 2 intervals at a time; clock deletes objects when finished) (https://docs.stripe.com/billing/testing).
- [ ] Saved cards: attach, default, delete, expired saved card, SCA re-authentication for off-session charges; use `pm_card_visa` style test PaymentMethod IDs server-side rather than raw card numbers (https://docs.stripe.com/testing).
- [ ] Wallets: Apple Pay/Google Pay sheet in test mode on real device; cancel sheet; unavailable wallet fallback.
- [ ] Local gateways (QPay, WeChat Pay, Alipay): sandbox credentials; QR/redirect/app-switch; polling vs callback; expired QR; user pays after order timeout (late payment); partial/overpay; callback signature verification per provider docs; callback replay; callback IP allowlist; amount in callback matches order (inferred: provider-specific, verify in each provider's sandbox docs).
- [ ] Order state machine: pending -> paid -> fulfilled; payment after order cancelled/expired triggers refund or manual review; no fulfilment on `pending`.
- [ ] Receipts/invoices: amount, tax, currency, number sequence, email delivered, PDF correct.
- [ ] Payout/commission splits (Connect or manual): platform fee, provider share, refund reversal of fees; negative balances.
- [ ] Security: card data never touches your server (Stripe Elements/PaymentSheet); no card numbers/CVC in logs, analytics, crash reports; HTTPS only; API keys not in app bundle (secret key must never ship).
- [ ] Rate limits on payment endpoints and card-testing abuse protection (many small attempts) (inferred/standard practice; Stripe Radar rules).
- [ ] Error mapping: gateway decline codes -> user-safe messages, no raw gateway error leaking.
- [ ] Accessibility/UX: payment button disabled during processing, loading state, success/fail clarity, amounts shown with currency symbol correctly.
- [ ] Timeouts: gateway slow/timeouts; order not stuck pending forever (job reconciles, see 137, 156).
- [ ] Stripe test environment is not for load testing: expect 429 (https://docs.stripe.com/testing).
**Tools/commands**: Stripe CLI (`stripe listen --forward-to localhost:PORT/webhook`, `stripe trigger payment_intent.succeeded`, `stripe events resend <id>`), Stripe test clocks, Postman, stripe-mock (https://github.com/stripe/stripe-mock), ngrok, provider sandboxes.
**Pass criteria and thresholds**: 100% of lifecycle scenarios give correct order/DB/gateway state; exactly-once charge in all duplicate/retry cases; webhook handler returns 2xx fast and idempotent; 0 secrets/card data in client or logs.
**Typical bugs found**: order marked paid on client redirect; webhook not idempotent; raw body parsed (signature fails); amount taken from client; late payment ignored; refund not reflected; renewal failure not handled; secret key in app.
**Severity guide**: S1 double charge, wrong amount, paid without payment, secret key exposed; S2 failure state not handled/unreconciled; S3 poor error message; S4 receipt cosmetics.
**AI agent feasibility and limits**: P: API/web in sandbox F; native wallet sheets, real-device 3DS challenge in app, local-gateway app switching (WeChat/Alipay apps) need human/device. Agent must not use any real card.
**Safety**: test mode keys only; no real cards ever; no live keys in tools or chat; no CAPTCHA/3DS bypass of real issuers; do not create real subscriptions/charges; clean up test clocks.

### 136.A Marketplace split and commission (who gets which cent)
Example numbers used in 136.A to 136.E and 9.B (same as `12-flow-based-case-design.md` 6.1; replace with the product's rule and record it in the assumption register): 40.00/h x 2 h = subtotal 80.00, tax 13 percent = 10.40, total 90.40, commission 10 percent of subtotal = 8.00, provider share 72.00. Example gateway fee 2.9 percent + 0.30 and dispute fee 15.00 are placeholders, not a real price list.
- [ ] Write the charge model in `flows.md` before any money case: direct charge (provider is the merchant), destination charge or separate charge and transfer (platform is the merchant), or an in-house ledger. It decides who is debited on refund and dispute. On Stripe, refunds of destination charges debit the platform by default, and refunds of direct charges debit the connected account (https://docs.stripe.com/refunds).
- [ ] Commission base: on subtotal, on total including tax, or on total including fees. If unknown, test both readings and log an owner question. Tax on the commission itself (the platform's fee can carry its own VAT or GST) is a separate line.
- [ ] Parts add up for every order: `commission + provider_share = subtotal` and `total = subtotal + tax`, to the cent (I1, I2). Compute the share as `subtotal - commission`, never as its own rounded percentage. 33.33 x 3 h: subtotal 99.99, commission 10.00, share 89.99.
- [ ] Per-line vs per-order rounding when one payment covers several providers or lines: three lines of 0.05 at 10 percent give 0.01 + 0.01 + 0.01 = 0.03 per line, but 0.02 on the total (0.015 half up). State the policy and check that platform, provider and admin reports use the same one.
- [ ] Zero-decimal currencies (JPY and others, see 141): 999 at 10 percent gives commission 100 and share 899; no decimals stored or shown.
- [ ] Who funds a discount. Platform-funded coupon 10.00 on 80.00: client pays subtotal 70.00 + tax 9.10 = 79.10, commission still 8.00 on 80.00, provider share still 72.00 (the platform absorbs 10.00). Provider-funded coupon: subtotal 70.00, commission 7.00, share 63.00. A coupon that silently cuts the provider's share when the platform promised to fund it is a High finding.
- [ ] Who pays the gateway fee. On 90.40 the example fee is 0.029 x 90.40 + 0.30 = 2.92. If the provider bears it, the share is 72.00 - 2.92 = 69.08; if the platform bears it, the platform's net commission is 8.00 - 2.92 = 5.08. The provider's earnings preview, order detail and payout line must all show the same rule.
- [ ] Tips: commission on a tip (usually 0), 100 percent to the provider, tip added after completion, tip in a refund.
- [ ] Tiered or minimum commission: boundaries at each tier edge (volume or rating tier, first-order promo rate, minimum fee per order, fee cap). The rate used is the one in force when the order was created (snapshot), not today's (see 9, rule change).
- [ ] Cancellation fee and extra hours carry commission per the rule (see 136.D); extra hours added after acceptance recompute tax, commission and share with the same formula.
- [ ] Earnings preview before the provider accepts = credit after completion = line in the payout statement.
- [ ] Ledger view (when code or admin exists): every money movement has a debit and a credit, the ledger sums to zero, and each order's lines sum to its total.
**Typical bugs**: commission on the tax-inclusive total; share rounded on its own and a cent lost or created; platform coupon deducted from the provider; gateway fee charged twice (to platform and provider); old orders recomputed with a new commission rate; preview differs from the credit; zero-decimal currency multiplied by 100.
**Severity**: systematic wrong split or a provider underpaid = Critical; one-cent drift in edge rows = Medium; label or preview text only = Low.
**Safety**: test mode and test accounts only; never change live commission settings.

### 136.B Refunds (full, partial, failed, after payout)
- [ ] Full refund of 90.40: client gets 90.40, the order shows Refunded on both roles, commission 8.00 and share 72.00 reversed per policy, one refund record only.
- [ ] Partial refund 50 percent of subtotal: client gets 40.00 + 5.20 tax = 45.20; commission reverses 4.00; share reverses 36.00 (I3, I8). Then a second partial of the remaining 45.20 brings the total to 90.40; a third refund of 0.01 is refused. The gateway refuses refunds above the charge (https://docs.stripe.com/refunds); the app must refuse it too, before calling the gateway.
- [ ] Gateway fee on refund. Stripe does not return its processing fee on a refund (https://docs.stripe.com/refunds), so a full refund leaves the platform 2.92 short unless the policy charges it to someone. Check that the ledger shows this loss and that no one is credited it twice.
- [ ] Charge model effect. On a Stripe destination charge, the refund debits the platform unless the refund is made with `reverse_transfer=true`, and the application fee stays with the platform unless `refund_application_fee=true` (which needs `reverse_transfer` too) (https://docs.stripe.com/connect/destination-charges). Test: after a full refund, does the provider still hold 72.00 (platform loses it) and does the platform still hold 8.00 (client overcharged on the platform side)? Compare with the written policy.
- [ ] Refund after the provider was paid out: the provider balance goes negative or the amount is recovered from the next earnings. A connected account balance can go negative, and who covers it is a setting of the account (https://docs.stripe.com/connect/account-balances). Check what the app shows the provider and that payouts stop while the balance is negative.
- [ ] Refund failure: a refund can fail later (status failed, `refund.failed` event, funds back in the platform balance) (https://docs.stripe.com/refunds). Stripe test card 4000 0000 0000 5126 makes the refund fail (see 136). Expected: the order is not shown as refunded, the client is told, and another route (wallet credit, manual) is offered.
- [ ] Not captured yet: a refund of an authorised-only payment must be a void or cancel, so the hold is released, and no refund record or fee appears. A partial capture releases the rest of the hold automatically (https://docs.stripe.com/payments/place-a-hold-on-a-payment-method).
- [ ] Destination: original card, wallet credit, or a choice. Card removed or expired since payment. Wallet credit history line and balance (I5).
- [ ] Discounted order: partial refund is proportional to what the client paid (79.10 in the 136.A platform-funded example), not to the list price; coupon restored or burned per policy.
- [ ] Idempotency: double-click Refund, two admins, retry after a timeout, webhook replay: one refund (I7). Negative, zero, three-decimal and text amounts in the refund field and API are refused.
- [ ] Who may refund: admin only, or the provider for its own orders; IDOR on the refund endpoint (26); refund window boundary (day N and N+1).
- [ ] Refund notification, email and credit note show the same amount as the gateway (I6); reports count refunds once (137).
**Typical bugs**: provider keeps the share after a full refund; commission kept on a refund the policy says is fee-free; partial refunds exceed the charge in the app's own ledger; failed refund shown as done; void handled as a refund with fees; tax not reversed; refund not idempotent.
**Severity**: money lost or double refunded = Critical; refund shown done but failed = High; wrong proportion of tax or commission = High; message text = Low.
**Safety**: refunds only on test-mode charges made by the test accounts.

### 136.C Provider balance and payouts
- [ ] Balance states shown to the provider: pending (inside the hold period), available, in transit, paid, failed. The hold boundary moves funds at exactly day N, not N-1 or N+1 (use a test clock, 140).
- [ ] Payout amount = sum of available shares - payout fees - clawbacks. Example: shares 72.00 + 63.00 + 89.99 = 224.99; the 63.00 order is fully refunded = 161.99; a flat example payout fee 0.25 gives 161.74. The statement lists each included order and the lines add up to the payout.
- [ ] Minimum payout boundary: minimum - 0.01 (stays), minimum, minimum + 0.01. Manual withdrawal boundaries are in `12-flow-based-case-design.md` 6.5.
- [ ] Two withdrawals at the same time (two tabs, double tap, API) cannot exceed the available balance (98, 97).
- [ ] Failed payout: the bank returns the funds; the app shows Failed with a reason, puts the amount back in the balance and retries or asks for new details (https://docs.stripe.com/payouts). Nothing is paid twice.
- [ ] Payout method change: re-verification or a cooling-off delay, OTP or password for the change (138), notification to the old contact, and the next payout goes to the right account. Setting up a real bank account is owner-only (`real_bank`); use the gateway's published test bank numbers in test mode.
- [ ] Gates: KYC not approved, account under review, open dispute on an order, negative balance: payouts are held and the provider is told why.
- [ ] Schedule: daily, weekly or manual; cut-off time and time zone; weekend and holiday; DST day (140).
- [ ] Currency: payout currency vs charge currency, FX rate and fee shown.
- [ ] Earnings and tax statements: period totals equal the sum of payouts and of shares (137, 148).
**Typical bugs**: payout of funds still in the hold period; refund after payout not recovered; parallel withdrawals overdraw; failed payout lost or paid twice; changed bank details used without verification; statement total differs from the bank amount.
**Severity**: overpayment, double payout or payout to an unverified account = Critical; held funds not explained = Medium.
**Safety**: never trigger a real payout or enter real bank details; test mode only.

### 136.D Cancellation, no-show and reschedule (money side)
Decision table: who acts (client, provider, system, admin) x state (requested, accepted, started, completed) x time before start. Example policy (an assumption until the owner confirms): free until 24 h before; 50 percent fee from 24 h to 2 h; 100 percent under 2 h and for a client no-show.
- [ ] 50 percent fee on 80.00: fee 40.00 + tax 5.20 = 45.20 kept, client refunded 90.40 - 45.20 = 45.20; commission on the fee 4.00; provider credit 36.00. Write which of these the policy really says (tax on fees and commission on fees differ by market).
- [ ] Boundaries: exactly 24:00:00 before start, 1 second before and after; the time zone of the rule (provider, client or server); a booking across a DST change (140).
- [ ] Provider cancels: client refunded 90.40 in full; provider penalty if the policy has one; the slot opens again (9.B).
- [ ] System expiry (no provider answer in the window): hold voided or payment refunded in full; both sides told.
- [ ] No-show: who can report it, from when, evidence, the dispute window; both sides claim no-show; fee per policy.
- [ ] Reschedule: is it a cancel plus a new booking? Fee? Abuse: reschedule far ahead into the free window, then cancel free. Repeated cancel and rebook to dodge the fee (`12-flow-based-case-design.md` 6.15).
- [ ] Authorisation expiry: if the card is only authorised at booking and captured at the job, a booking more than about 7 days ahead outlives the authorisation (online card holds are usually valid 7 days: https://docs.stripe.com/payments/place-a-hold-on-a-payment-method). Expected: the app re-authorises or charges at booking; a capture failing on job day is a High finding.
- [ ] Cancel after the provider was paid out: recovery per 136.C.
- [ ] Coupon on a cancelled order: restored or burned per policy; free-cancel path does not leave a coupon used.
- [ ] Cancel racing accept or start (two sessions): one final state, the money matches that state.
**Typical bugs**: fee charged inside the free window (off by an hour from the time zone); provider cancel charges the client; no-show fee taken twice; expired authorisation fails silently; reschedule loophole; coupon lost.
**Severity**: client charged a wrong fee = High (Critical if systematic); loophole that avoids fees = Medium to High; message = Low.
**Safety**: test accounts and test mode; use a test clock rather than waiting on live time.

### 136.E Disputes and chargebacks
Two different things: an in-app dispute (the platform's own resolution, `12-flow-based-case-design.md` 6.7) and a card chargeback raised through the bank. Test both.
- [ ] Chargeback money: the gateway takes the disputed amount and one or more dispute fees from the merchant's balance (https://docs.stripe.com/disputes). On Stripe destination charges the platform is debited, and it can recover from the provider by a transfer reversal: at once if it accepts the dispute, only after losing if it challenges (https://docs.stripe.com/connect/destination-charges). Example, lost: platform -90.40 - 15.00 = -105.40; reversal recovers 72.00; platform net loss 33.40 (8.00 commission + 10.40 tax + 15.00 fee). Check the app records each step.
- [ ] Won: funds reinstated (`charge.dispute.funds_reinstated`), provider hold released, ledger back to the starting state apart from fees per the gateway rule.
- [ ] Webhooks handled once each and in any order: dispute created, funds withdrawn, funds reinstated, closed (check the gateway event list); replay does not double-debit (I7).
- [ ] Evidence: the app collects what the bank asks for (chat log, completion proof, terms accepted, receipt) and warns admins before the response deadline.
- [ ] Refund vs dispute: refunding a charge that is already disputed can lose the money twice; the app should block it or handle it. Dispute after a partial refund: only the remainder is at stake.
- [ ] Provider side: the order's share is held while open; recovered on loss (136.C); the provider sees the status and can add evidence.
- [ ] Test mode: use the gateway's dispute test cards (Stripe testing page, see 136); never fake a dispute on a live card.
- [ ] In-app dispute money: each resolution (full refund, partial with an amount, rejected) moves both balances with the 136.B numbers; one open dispute per order; window boundary; a provider cannot resolve its own dispute; admin decision logged with actor and time.
**Typical bugs**: dispute debits the platform but the provider is never recovered; won dispute leaves the provider held; refund issued on a disputed charge; webhook replay debits twice; no deadline alert.
**Severity**: money lost on every dispute = Critical; missing hold or recovery = High; missing alert = Medium.
**Safety**: test mode only; no contact with real banks or card networks.

### 136.F Provider memberships and plan-based commission
Gateway-side subscription checks (trial, renewal, dunning, proration, test clocks) are in 136 above; in-app store billing is 89. These are the marketplace rules on top. Example plans (an assumption): Free, commission 15 percent; Basic 9.00 per 30 days, 10 percent; Pro 29.00 per 30 days, 8 percent.
- [ ] Commission follows the plan: on an 80.00 order, Free takes 12.00 (share 68.00), Pro takes 6.40 (share 73.60). The rate used is the one the rule names (plan at order creation or at completion); test an order created on Free and completed after the upgrade to Pro.
- [ ] Upgrade mid-period with proration: Basic to Pro on day 15 of 30 gives credit 4.50 (9.00 x 15/30) and charge 14.50 (29.00 x 15/30), net 10.00 due now. Check the invoice, the card charge and the new commission rate from the stated moment.
- [ ] Downgrade: takes effect at period end unless the rule says now; orders in flight keep their rate; limits of the lower plan apply then (next item).
- [ ] Plan limits: listings, photos, featured slots: N allowed, N+1 refused; after a downgrade with more listings than allowed, which ones are hidden is stated and the provider is told.
- [ ] Failed renewal: grace period, then benefits removed (lower commission, boost, extra listings); restored once paid; orders created during the grace period use the rate the rule names.
- [ ] Cancel: benefits until period end; refund only if the policy says so; re-subscribe does not give a second free trial.
- [ ] Fee collection: charged to a card, or deducted from payouts (then it is a line in the payout statement, 136.C, and cannot drive the balance negative silently).
- [ ] Trial abuse: a new account with the same card, phone or tax ID does not get a new trial when the rule forbids it.
- [ ] Tax and invoices for the membership fee (business tax ID, reverse charge where it applies, 141).
**Typical bugs**: new commission rate applied to old orders; upgrade charged in full instead of prorated; benefits kept after a failed renewal; downgrade leaves too many listings live; membership fee deducted twice from a payout.
**Severity**: wrong commission on many orders or double fee = High to Critical; limits not enforced = Medium.
**Safety**: test mode, test clocks and test accounts only; cancel test subscriptions in cleanup.

## 137 Payment reconciliation testing
**Goal**: Verify internal payment records match gateway/bank records, and discrepancies are detected and resolved.
**Preconditions**: Gateway reports/API (Stripe balance transactions, payout reconciliation reports); internal ledger tables; test data set with known discrepancies.
**Checks**
- [ ] Define the matching key (payment intent/charge ID, order ID, reference) and confirm every internal payment stores gateway ID.
- [ ] Count and sum match for a period: internal paid orders = gateway successful charges (gross), per currency.
- [ ] Fees, refunds, disputes, and net amounts match gateway balance transactions; payout total equals sum of included transactions.
- [ ] Seed discrepancies in sandbox: gateway success without internal record (missed webhook), internal paid without gateway charge, amount mismatch, duplicate internal record, refund missing, dispute missing, currency mismatch; each is detected by reconciliation job and reported.
- [ ] Timing: cut-off/time zone of reports (UTC vs local) consistent; transactions at midnight boundary and month-end fall in the right period (see 140).
- [ ] Rounding differences across line items/tax/fees do not produce unexplained pennies; tolerance rule documented (see 141).
- [ ] Partial refunds, partial captures, multiple refunds per charge reconciled.
- [ ] Multi-currency and FX: settlement currency vs presentment currency, FX rates, FX fees.
- [ ] Pending/async methods (bank transfer, QPay/Alipay callbacks) reconciled when they settle later.
- [ ] Idempotent reconciliation: re-running the job does not duplicate adjustments.
- [ ] Reconciliation report export correct, with unmatched items list and age; accountants can trace each row.
- [ ] GST/VAT/tax report totals tie to payments (see 141); invoice numbers sequential, no gaps.
- [ ] Access control: only finance role can run/see reconciliation; audit log of manual adjustments.
- [ ] Large volume run: performance of reconciliation over month data (pagination of gateway API).
- [ ] Gateway API pagination/rate limits handled (no missed page).
**Tools/commands**: Stripe `balance_transactions` list/Sigma/reports in test mode, SQL joins, spreadsheet pivot, `stripe events list`; scripts with pagination; accounting export compare.
**Pass criteria and thresholds**: 100% of seeded discrepancy types detected; unexplained variance = 0 (or within documented tolerance); re-run idempotent.
**Typical bugs found**: missed-webhook payments never reconciled; time zone cut-off shift; refunds counted gross; rounding drift; currency mixed in sum; page 2 of gateway API not fetched.
**Severity guide**: S1 systematic money mismatch/unrecorded revenue; S2 detection gap; S3 report formatting.
**AI agent feasibility and limits**: P: can build comparisons on sandbox data and exports; real bank/payout data and accounting sign-off need finance humans.
**Safety**: read-only on live gateway reports unless approved; never adjust real ledgers; no production writes.

## 138 OTP/SMS testing
**Goal**: Verify OTP generation, delivery, verification, expiry, retry, and abuse protections.
**Preconditions**: SMS provider/Firebase Phone Auth in test mode; fictional test numbers configured; staging number sinks; rate limit settings.
**Checks**
- [ ] Use Firebase fictional test numbers with fixed codes instead of real SMS for automation (configured in console); verify sign-in works with them and does not send SMS (https://firebase.google.com/docs/auth/limits mentions test numbers to avoid quota; setup guide at https://firebase.google.com/docs/auth/flutter/phone-auth).
- [ ] Correct code logs in; wrong code shows error; error count increments; no account enumeration difference.
- [ ] Code format: length (4/6), digits only, leading zeros preserved, paste of full code, SMS autofill (Android SMS Retriever/User Consent, iOS one-time-code autofill).
- [ ] Expiry: code valid within window (e.g. 5 min) and rejected 1 second after; clock/timezone independent (server-side expiry).
- [ ] Resend: cooldown timer enforced server-side (not only UI countdown), new code invalidates old (or both rules per spec), max resend count.
- [ ] Attempt limits: after N wrong codes the code is invalidated or account/number temporarily locked; lock message; unlock after window.
- [ ] Reuse: a used code cannot be used again; replay of verification request fails.
- [ ] Binding: code only valid for the phone/session/device that requested it; code for number A cannot verify number B.
- [ ] Concurrent requests: two OTP requests in parallel produce consistent single valid state.
- [ ] Phone formats: E.164, local format, spaces, leading 0, country selector, invalid numbers, landlines, VoIP, unsupported countries (Mongolia, India DLT rules, South Africa), duplicates normalize to the same number.
- [ ] Provider limits: Firebase verification SMS quotas (900/min, 3,000/day on standard; 50/min and 500/hour per IP; 150 verification requests per IP per hour as listed on the limits page at the time of fetch) (https://firebase.google.com/docs/auth/limits); handle `too-many-requests` with a clear message.
- [ ] SMS pumping/toll fraud: rate limit by IP, device, number, and country; allow-list/deny-list countries; App Check/reCAPTCHA in place; alert on spikes (inferred/standard practice; verify provider settings).
- [ ] Delivery failure: SMS delayed/undelivered -> user can resend or use alternative; backend handles provider errors/timeouts without charging cost repeatedly.
- [ ] SMS content: sender ID, language, brand, app hash (Android), expiry note, "do not share"; no sensitive data beyond code.
- [ ] Logs: OTP code never logged in plaintext in production; stored hashed with short TTL if stored.
- [ ] Brute force: code space 10^6 with limited attempts; test that attempts across resends are cumulative per spec.
- [ ] Session after OTP: token issued once; device binding; "remember me" consistent.
- [ ] Number change/re-verification, account recovery by OTP, and OTP for sensitive actions (payout change).
- [ ] Test numbers disabled in production configuration; fixed codes are not accepted for real numbers.
- [ ] Offline/back/kill app on OTP screen: state restored, timer correct after resume (timer should use absolute expiry time).
- [ ] Accessibility: field announces length, supports paste, focus management between boxes, TalkBack/VoiceOver.
**Tools/commands**: Firebase console test phone numbers, Firebase Auth emulator (`firebase emulators:start --only auth`, emulator shows codes), Twilio test credentials/magic numbers (verify in provider docs), Postman, adb for SMS emulation on emulator (`adb emu sms send`).
**Pass criteria and thresholds**: expired/reused/wrong codes always rejected; resend and attempt limits enforced server-side; 0 real SMS sent in automated runs; abuse caps verified.
**Typical bugs found**: client-only cooldown; unlimited attempts; code valid forever; code not bound to number; timer resets on rotate; test-number backdoor in prod; real SMS costs from loops.
**Severity guide**: S1 OTP bypass/brute-forceable/test backdoor in prod; S2 no rate limit (cost abuse); S3 timer/UX bugs; S4 SMS wording.
**AI agent feasibility and limits**: P: with test numbers/emulator F; real SMS delivery, carrier behavior, autofill on real devices need human + device. Agent must never read real users' OTPs.
**Safety**: no real phone numbers of people; no real OTPs; do not hammer the SMS provider (cost/abuse); do not bypass CAPTCHA/App Check; keep test numbers only in test projects.

## 139 Email delivery testing
**Goal**: Verify transactional emails are sent, delivered (not spam), correctly rendered, authenticated, and safe.
**Preconditions**: Email provider (SES, SendGrid, Postmark, Firebase/Resend); staging mail sink (Mailpit/MailHog/Mailtrap); domain DNS access to view records.
**Checks**
- [ ] Each trigger sends exactly one email: sign-up verify, welcome, password reset, OTP, order receipt, status change, invite, reminders.
- [ ] Recipient, From name/address, Reply-To, Subject, preheader correct; locale matches user language.
- [ ] Links work: verification/reset links point to correct environment domain, HTTPS, deep link opens app on mobile, universal links.
- [ ] Token security: reset/verify tokens single-use, expire (e.g. 1h-24h), invalid after use, invalid after new request; not guessable; no email enumeration (same response for unknown email).
- [ ] Authentication: SPF pass, DKIM pass and aligned, DMARC policy set (p=none/quarantine/reject) and alignment; check via header `Authentication-Results`.
- [ ] Spam score check (SpamAssassin/mail-tester) and inbox vs spam placement on Gmail/Outlook/Yahoo; bulk sender requirements (one-click unsubscribe, spam rate) for marketing mail (inferred/standard; check Google/Yahoo sender guidelines).
- [ ] Unsubscribe/preferences: List-Unsubscribe header, link works, transactional vs marketing separation.
- [ ] Rendering on clients (Gmail web/app, Outlook desktop, Apple Mail, mobile): images blocked fallback, dark mode, width 600px, alt text, plain-text part present (see 73).
- [ ] Content: no placeholders, correct amounts/dates/time zones/currency formats, correct brand and legal footer, physical address if marketing.
- [ ] Attachments/invoice PDFs open and correct; size within limits.
- [ ] Bounce/complaint handling: hard bounce suppresses address; soft bounce retries; complaint stops sending; webhook from provider processed (SES/SendGrid events).
- [ ] Rate/bulk: queue sends, retries with backoff, no duplicates on retry; provider rate limits respected.
- [ ] Failure: provider down -> job retries, user informed on UI if critical (reset).
- [ ] Encoding: UTF-8 names/subjects (emoji, RTL, Mongolian Cyrillic) display correctly; long subjects; special characters in display name.
- [ ] Tracking pixels/links consent compliance; link tracking domain aligned (see 157).
- [ ] Staging safety: staging only sends to sink or allowlist; subject prefix [STAGING].
- [ ] Time: scheduled emails send at correct local time of recipient (see 140).
- [ ] Case-insensitive/plus addressing handled; email change flow verifies new address.
**Tools/commands**: Mailpit/MailHog/Mailtrap, `swaks` for SMTP tests, mail-tester.com, MXToolbox, `dig TXT _dmarc.domain`, Litmus/Email on Acid (paid), provider sandbox modes (SES sandbox).
**Pass criteria and thresholds**: SPF/DKIM/DMARC pass; 0 duplicates; links work; tokens single-use and expiring; bounce handling verified.
**Typical bugs found**: links to localhost/staging; duplicate sends on retry; reset token reusable; mail in spam due to DKIM; broken in Outlook; wrong language.
**Severity guide**: S1 reset-token flaw/account takeover or emails to wrong recipients; S2 emails not delivered/spam; S3 rendering; S4 copy.
**AI agent feasibility and limits**: P: sink-based checks F; inbox placement across real providers and client rendering need human/third-party tools.
**Safety**: never email real users from test; use sinks/allowlists; do not send bulk to real addresses; no real credentials in samples.

## 140 Time zones/dates/DST testing
**Goal**: Verify timestamps, schedules, and date logic are correct across time zones, DST changes, locales, and clock manipulation.
**Preconditions**: Know storage convention (UTC `timestamptz`), user/tenant time zone model, locales supported; ability to change device TZ/clock and server clock in test.
**Checks**
- [ ] Storage: all timestamps stored in UTC (Postgres `timestamptz`, Firestore `Timestamp`); no naive local strings in DB; API returns ISO 8601 with offset/Z.
- [ ] Display: convert to user's (or business's) time zone consistently across app, web, admin, emails, PDFs.
- [ ] Test device time zones: UTC, UTC+14 (Kiritimati), UTC-12, half-hour (India +5:30), 45-min (Nepal +5:45), Mongolia (Asia/Ulaanbaatar, UTC+8, no DST; Mongolia's cabinet abolished DST on 8 Feb 2017 after trialling it again from 2015, so it stays on standard time [V https://www.timeanddate.com/news/time/mongolia-removes-dst-2017.html; tz list thread https://mm.icann.org/pipermail/tz/2017-November/025461.html; system tzdata also shows UTC+8]; old tzdata/ICU builds may still apply +09 in summer, so test stale-tzdata devices), South Africa (+2 no DST).
- [ ] Travel: change device TZ while app is open and after restart; bookings stay at the same instant; display updates.
- [ ] DST spring-forward gap: schedule an event at nonexistent local time (e.g. 02:30 on gap day) -> behavior defined (shift forward/error); DST fall-back ambiguous hour (01:30 occurs twice) resolved deterministically.
- [ ] Recurring events across DST: weekly 09:00 stays 09:00 local; "every 24h" vs "every day" semantic differences.
- [ ] Day boundaries: 23:59:59 vs 00:00:00; end-of-day cutoffs; "today" in user TZ vs server TZ; reports grouped by local day.
- [ ] Month/year boundaries: 31 Jan + 1 month, 29 Feb, 31 Dec -> 1 Jan, ISO week numbers (week 53), week start (Sunday vs Monday per locale).
- [ ] Date-only fields (birthdays, due dates) stored as DATE, not shifted by TZ conversion (classic off-by-one-day bug).
- [ ] Expiry logic computed server-side with server clock: tokens, OTP, coupons, trials, subscriptions (see 136 test clocks).
- [ ] Device clock tampering: set device clock forward/back; app features relying on local time (trials, offline access, cert validation) behave safely; HTTPS cert errors on wrong date handled with message.
- [ ] Server clock: NTP sync; JWT `iat/exp/nbf` skew tolerance; webhook timestamp tolerance (Stripe default 5 min) (https://docs.stripe.com/webhooks).
- [ ] Locale formats: 12/24 hour, date order (DD/MM vs MM/DD), calendars (Buddhist/Hijri/Persian where relevant), month names in each language, first day of week.
- [ ] Relative times ("5 min ago") update, handle future timestamps (skew), and are localized.
- [ ] Sorting/filtering by date crosses TZ correctly; date range filters inclusive/exclusive end handled.
- [ ] Scheduled jobs (cron) in UTC vs local TZ; DST day runs once (not twice/zero) (see 156).
- [ ] Business hours/opening hours across TZ and midnight-crossing (22:00-02:00) shifts.
- [ ] Exports/CSV/PDF dates in agreed TZ and format with TZ label; Excel date parsing (see 148).
- [ ] 2038 problem: 32-bit timestamps not used; far-future dates (2100) accepted where relevant.
- [ ] Leap seconds not an issue in app logic (inferred); `Date` parsing differences across JS engines/Dart (`DateTime.parse` with/without offset).
- [ ] tzdata updates: server/OS/ICU and mobile OS tz database current (political changes).
**Tools/commands**: `TZ=Asia/Ulaanbaatar node -e`, `adb shell settings put global auto_time 0` / `adb shell cmd alarm set-timezone Europe/London`, `faketime`/libfaketime, Playwright `timezoneId` and `page.clock`, `psql -c "SET TIME ZONE ..."`, Flutter `clock` package, Stripe test clocks, `date -u`.
**Pass criteria and thresholds**: all stored instants equal expected UTC; 0 off-by-one-day errors across TZ matrix; DST edge cases deterministic and documented.
**Typical bugs found**: date-only shifts by a day; booking time wrong after traveling; cron runs twice on fall-back; month-end addition wrong; trial extends by changing device clock; 24h vs calendar day.
**Severity guide**: S1 wrong charge/booking time or exploit via clock change; S2 wrong displayed/scheduled times; S3 locale format; S4 relative text.
**AI agent feasibility and limits**: F for web/API with TZ emulation; P mobile (emulator TZ changes ok); real-device clock behaviors limited.
**Safety**: change clocks only on test devices/envs; never change prod server time; restore device auto time after tests.

## 141 Currency/tax/rounding testing
**Goal**: Verify monetary arithmetic, currency handling, tax rules, and rounding are exact, consistent, and legally correct.
**Preconditions**: Supported currencies and decimals, tax rules (GST/VAT/sales tax, inclusive vs exclusive), rounding policy, FX source, oracle calculations.
**Checks**
- [ ] Money stored as integer minor units or DECIMAL/NUMERIC (never float/double); verify DB column type and API number handling (no JS float math).
- [ ] Currency decimals: 0 (JPY, MNT displayed 0 in many contexts; verify ISO 4217 table), 2 (USD, INR), 3 (KWD/BHD); Stripe zero-decimal currency list (check Stripe docs) for amount passing.
- [ ] Rounding policy explicit (half-up vs bankers) and applied identically in app, API, DB, PDF, gateway; compare totals.
- [ ] Line vs invoice-level rounding: sum of rounded line taxes vs tax on subtotal; choose policy; show 3 items at 0.333 each.
- [ ] Tax inclusive vs exclusive pricing; tax on shipping/fees/tips/discounts; discount before or after tax; tax-exempt customers; zero-rated; reverse charge.
- [ ] India GST: CGST+SGST (intra-state) vs IGST (inter-state) determined by place of supply; GSTIN format validation; HSN/SAC codes; invoice numbering rules; rates 5/12/18/28 current slabs to be verified against current GST notifications (inferred; verify) (see 148 for reports).
- [ ] EU VAT/UK VAT and Stripe tax ID test values (000000000 verified, 111111111 failed, 222222222 pending) for Stripe tax IDs in sandbox (https://docs.stripe.com/billing/testing).
- [ ] Discount stacking and percent vs fixed; discount greater than item; negative totals prevented; 100% discount -> zero-amount payment path handled.
- [ ] Currency display: symbol position, separators (1,234.56 vs 1.234,56 vs 1 234,56), negative format, currency code when ambiguous ($ vs CAD/USD), RTL.
- [ ] FX: rate source/time, rate lock at order time, spread/fee, refund at original rate or current per policy, display vs settlement currency; stale rate handling when provider down.
- [ ] Multi-currency carts and per-tenant currency; mixed-currency add prevented.
- [ ] Large amounts (10^9+), many decimals input (1.005 -> 1.01 vs 1.00 JS floating error), scientific notation input, locale decimal comma input.
- [ ] Sum integrity: sum of parts equals total; split payments (commission 15% of 99.99) allocate remainders deterministically; no lost cent.
- [ ] Refund of tax/partial refund proportional tax, rounding of partial refunds.
- [ ] Invoice/receipt shows subtotal, tax lines by rate, total, currency, tax ID, and matches charge amount at gateway.
- [ ] Minimum chargeable amounts per currency and tiny fees (gateway minimum) handled.
- [ ] Round-trip: UI -> API -> DB -> gateway -> webhook -> report all same value.
- [ ] Locale-specific tax regimes for each country sold in; B2B vs B2C.
- [ ] Time-versioned tax rates: order placed before rate change keeps old rate; reports by effective date (see 140).
**Tools/commands**: independent oracle in Python `decimal` or spreadsheet; property tests (sum parts = total); SQL `SELECT SUM`; Intl.NumberFormat/ICU checks; Stripe test mode amounts.
**Pass criteria and thresholds**: 0 unit discrepancies between app, gateway, DB, invoice; all rounding examples match oracle exactly.
**Typical bugs found**: float arithmetic; double rounding; 0.30000000000000004 totals; wrong GST split; zero-decimal currency multiplied by 100; discount applied after tax incorrectly; locale decimal parse error.
**Severity guide**: S1 systematic wrong money/tax (legal exposure); S2 occasional cent errors in invoices; S3 display formatting; S4 symbol spacing.
**AI agent feasibility and limits**: F for calculation checks; legal tax correctness needs a qualified accountant (agent labels as inferred).
**Safety**: test gateway only; no real tax filings; do not rely on agent for tax advice.

### 141.A Independent oracle for computed values (pay, tax, points, rounding)
- [ ] Do not compare the system with itself. Build the oracle from the PRD/policy: a small script (`oracle.py`) or spreadsheet with the rules, and a golden table of 20-30 inputs with hand-checked outputs (include rounding .005, zero, max, negative, DST/leap day, part-period proration, rates changing mid-period, currency with 0 or 3 decimals).
- [ ] Run the same inputs through the product (UI or API, staging) and diff by script: any difference above 0.00 (money) is a finding with the input row.
- [ ] Property checks: totals equal the sum of lines, refund = original, sum of splits = whole, loyalty points never negative, idempotent recalculation.
- [ ] Pass: 0 differences on the golden table; every rule in the PRD has at least one row. If a rule is ambiguous, record a D-numbered open decision and test both readings.
**Safety**: staging/local calculation only; no real payroll/tax submissions; tag test employees/orders.

### 141.B Coupons, credits, referrals and gift cards (marketplace money)
Who funds each discount (platform or provider) changes the provider share: see 136.A. Example base 80.00, tax 13 percent on the price after discount (an assumption; some markets tax the list price).
- [ ] Percent with a cap: 20 percent capped at 10.00 on 80.00 gives 10.00 off (not 16.00); on 40.00 gives 8.00.
- [ ] Minimum order: minimum 50.00; subtotal 49.99 refused, 50.00 accepted; dropping below the minimum by editing hours after applying the coupon removes it or is refused.
- [ ] Order of stacking is a rule: 10 percent then 5.00 off gives 67.00; 5.00 off then 10 percent gives 67.50. Check the rule exists, is the same in quote, checkout, receipt and admin, and that non-stackable codes refuse a second code (also through the API).
- [ ] Discount larger than the price: total floors at 0.00 (or the gateway minimum path); never a negative total or a credit created.
- [ ] Limits under concurrency: per-user once, total uses N, expiry time: two parallel redeems of the last use give one success (98); the code expires at the stated instant in the stated time zone (140).
- [ ] Scope: category, provider, first order only, new users only; a code for provider A refused on provider B; a "first order" code refused on the second order and on a second account with the same card or phone when the rule says so.
- [ ] Refund and cancel: the coupon is restored or burned per policy; a partial refund is proportional to what was paid (136.B).
- [ ] Referral credit: referrer and new user credited once, after the qualifying event (for example a completed paid order), not at sign-up; self-referral with a second account is refused per policy; credit reversed if the qualifying order is refunded.
- [ ] Wallet credit and gift cards: balance used first or last per rule (20.00 credit + 70.40 card on 90.40); expiry; refund of a gift-card-paid order goes back to the gift card, not to a card (cash-out abuse); a gift card cannot buy a gift card if the rule says so.
- [ ] Code entry: case, spaces, unicode look-alikes; brute force of codes rate limited (34); codes not guessable in sequence.
**Typical bugs**: cap ignored; stacking order differs between quote and charge; coupon reused by parallel requests; negative total; referral paid on sign-up and abused; gift-card refund to a card; coupon lost on a free cancel.
**Severity**: unlimited or repeatable discount, negative totals, cash-out = Critical to High; wrong cap or rounding = High; message = Low.
**Safety**: create codes only on the test environment, tag them, delete them in cleanup.

### 141.C Multi-currency marketplace (client and provider in different currencies)
Example (tax left out to keep the arithmetic clear; the rates are made up): service priced 80.00 EUR by the provider, client pays in USD at a locked rate of 1.0850 USD per EUR = 86.80 USD; example conversion fee 1 percent = 0.87 USD.
- [ ] Name the three currencies for every order: price currency (provider), charge currency (client), payout currency (provider's bank). Write which conversions happen and at which moment in `flows.md`.
- [ ] Rate lock: the quote shows the rate and how long it holds; checkout after the lock expires re-quotes instead of charging the old number; the charge equals the quote to the cent.
- [ ] Where commission is computed: on 80.00 EUR it is 8.00 EUR (share 72.00 EUR). Computed on 86.80 USD it is 8.68 USD, and converted back at a later rate of 1.0900 it becomes 7.96 EUR: 0.04 drift. One currency must be the book currency for the split; check the provider statement uses it.
- [ ] Who pays the conversion fee (client, provider, platform) and that it is shown before payment and appears once.
- [ ] Refunds: which rate (original or current) and which currency. At the original rate a full refund is 86.80 USD; at a current rate of 1.1000 it would be 88.00 USD. The rule must be stated and applied the same way by the app, the gateway call and the receipt. The card issuer may convert again, which the app cannot control; the receipt should say so.
- [ ] Zero-decimal targets: 80.00 EUR at an example 162.37 JPY per EUR = 12,989.6 gives 12,990 JPY (no decimals sent to the gateway, see 141 and 136).
- [ ] Display: "about" or "approx." labels for converted amounts; the currency code shown when the symbol is ambiguous ($); the same amount in the client's quote, receipt and email (I6).
- [ ] Minimum charge per currency (gateway minimums differ); a price that is valid in one currency can fall under the minimum in another.
- [ ] Changing the display currency mid-checkout does not change the charge silently; a cart with items in two currencies is refused or converted once by rule.
- [ ] Payout in the provider's currency: the statement shows the rate and fee; a sum of shares in EUR equals the payout in EUR before the payout conversion.
**Typical bugs**: commission computed after conversion and drifting; rate lock not enforced; conversion fee charged twice; refund at a different rate than the policy; JPY sent with decimals; receipt in a different currency than the charge.
**Severity**: systematic wrong charge or payout = Critical; cent drift = Medium; label only = Low.
**Safety**: test mode only; no real FX trades or cross-border payouts.

## 142 File upload/download testing
**Goal**: Verify files upload/download reliably, securely, with correct limits, types, and storage behavior.
**Preconditions**: Storage (Firebase Storage/S3/local), upload endpoints, allowed types and size limits, test file set.
**Checks**
- [ ] Valid files per allowed type (jpg, png, webp, heic, pdf, docx, mp4) upload, display, and download identical (checksum match).
- [ ] Size boundaries: 0 byte, 1 byte, limit-1, limit, limit+1, 10x limit; error message shows limit; server enforces (not only client) and proxy limits (nginx `client_max_body_size`, Next.js body limits, Cloud Run/API gateway 32 MB limit where relevant to verify).
- [ ] Type validation by content (magic bytes), not extension or client MIME: rename .exe to .jpg, polyglot files, double extension `shell.php.jpg`, SVG with script, HTML upload, `.pdf` with JS.
- [ ] Filename handling: unicode, spaces, very long (255+), path traversal `../../x`, null byte, control chars, reserved names; stored with server-generated name.
- [ ] Storage access control: private files not readable by URL guessing; signed URLs expire; another tenant/user cannot fetch; deleted file no longer accessible (see 146).
- [ ] Firebase Storage rules: unauthenticated write denied, size/contentType rules, per-user path rules (see 31).
- [ ] Image processing: EXIF orientation, EXIF GPS stripped if privacy requirement, large dimension/decompression bomb handling, animated GIF, CMYK, transparent PNG, HEIC conversion.
- [ ] Multiple file upload, parallel uploads, drag and drop, camera capture, gallery picker, permission denied path.
- [ ] Progress indicator, cancel upload, pause/resume, retry on failure, network drop mid-upload; no orphaned partial files; resumable/chunked upload verified.
- [ ] Duplicate upload (same file twice): dedupe/overwrite behavior per spec.
- [ ] Replace/delete file updates all references; storage cleanup of orphans.
- [ ] Malware scanning (ClamAV or provider) for user-uploaded content if in scope; EICAR test string handled (safe test file).
- [ ] Download: correct Content-Type, Content-Disposition filename (unicode via RFC 5987/6266), large file streaming, range requests/resume, no timeout for large files.
- [ ] Download link expiry and auth; share links revoked; direct object URL not public.
- [ ] Mobile: save to Downloads/gallery permissions across Android scoped storage and iOS; open with external app; file provider.
- [ ] Offline: queued upload resumes when online.
- [ ] CDN caching of private files (no public cache of authenticated content).
- [ ] Virus/abuse: zip bombs, huge image pixel dimensions, upload rate limits per user.
- [ ] Metadata: content stored with owner ID, tenant ID, upload time; audit.
- [ ] Accessibility of file inputs; error messages announced.
**Tools/commands**: curl `-F` (use `--form-string` for untrusted values), `exiftool`, `file`, `sha256sum`, EICAR test file, Playwright `setInputFiles`, Burp/ZAP file upload tests, `dd if=/dev/zero of=big.bin bs=1M count=N`.
**Pass criteria and thresholds**: checksum equality 100%; type/size enforced server-side; 0 cross-tenant file access; 0 executable/script served inline from user content domain.
**Typical bugs found**: extension-only validation; public bucket; no size limit; EXIF GPS leak; orphaned files; filename traversal; signed URL never expires; iOS HEIC unsupported on web.
**Severity guide**: S1 RCE/unauthenticated read-write/cross-tenant access; S2 type/size bypass, data leak via EXIF; S3 UX/progress; S4 filename display.
**AI agent feasibility and limits**: F for web/API; P for mobile pickers/camera/permissions (device needed).
**Safety**: use only synthetic files; EICAR only in isolated test env; never upload real personal docs; no real malware.

### 142.A Marketplace uploads (listing photos, ID documents, dispute evidence, chat files)
Generic upload checks are in 142; these are the marketplace ones. Use synthetic files only; never a real identity document.
- [ ] Listing photos: minimum and maximum count (max, max + 1), order and cover photo kept after edit, photo removed from the listing and from search thumbnails after delete (155), photos of a paused or deleted listing not reachable by their URL.
- [ ] Moderation (if present): a new photo is hidden until approved; a rejected photo is not shown to clients; the provider sees why.
- [ ] Identity and verification documents: readable only by the owner and the admin role; not by another provider, a client, or a guessed or old signed URL (26, 146); files kept or deleted per the retention rule after rejection and after account deletion (54); EXIF location stripped (142).
- [ ] Dispute evidence: both parties and the admin can see it, nobody else; upload allowed only while the dispute is open and before the deadline (136.E); files cannot be replaced after submission without a log line.
- [ ] Chat attachments: visible to the two parties of that order only; the file link from one chat cannot be opened from another account; a blocked or deleted user's files follow the rule.
- [ ] Profile pictures: shown on public pages only as allowed; a replaced picture is not cached publicly for long (CDN, 142).
- [ ] Ownership on the server: the upload API refuses a listing ID, order ID or dispute ID the user does not own (IDOR on the parent object, not only on the file).
- [ ] Limits per user and per day stop storage abuse; a failed upload leaves no orphan file shown anywhere.
**Typical bugs**: ID documents in a public bucket; evidence visible to unrelated users; chat files open from any account; deleted listing photos still served; upload accepted for someone else's listing.
**Severity**: identity documents or evidence exposed = Critical; cross-user attachment access = High; stale photo = Low to Medium.
**Safety**: synthetic images and PDFs only (generated, no real person); delete them in cleanup. Sources: OWASP File Upload Cheat Sheet https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html

## 143 Search testing
**Goal**: Verify search returns relevant, complete, correctly ordered, fast, and safe results.
**Preconditions**: Known dataset with expected results; search stack (Postgres FTS/ILIKE, Algolia, Elasticsearch/Meilisearch/Typesense, Firestore workarounds).
**Checks**
- [ ] Exact match, partial/prefix, substring, multi-word (AND vs OR), phrase in quotes, reordered words.
- [ ] Case-insensitivity, diacritics/accents (e/é), Unicode normalization (NFC/NFD), ligatures, locale-specific (Turkish I, German ß).
- [ ] Non-Latin scripts: Cyrillic (Mongolian), Arabic RTL, CJK tokenization, Hindi; mixed scripts.
- [ ] Typos/fuzzy (1-2 edits), synonyms, plurals/stemming, stop words, abbreviations.
- [ ] Special characters: `%`, `_`, `\`, quotes, `&`, `+`, `*`, `(`, `)` with LIKE/regex/query syntax; injection attempts (SQL, Elasticsearch DSL) return safe results (security hand-off).
- [ ] Empty query, whitespace only, 1 char, very long (1000+), emoji; behavior per spec (no crash, no full-table dump).
- [ ] No-results state with helpful message/suggestions; results count accurate.
- [ ] Ranking: exact title > partial; boosts (recency, popularity, availability); stable order for ties; pinned/sponsored marked.
- [ ] Filters/facets combine with search; counts update; clearing filters; filter + sort + pagination consistency (see 43); deep page.
- [ ] Autocomplete/suggestions: debounce, latency, keyboard navigation, selection, stale responses out-of-order (older request overriding newer).
- [ ] Permissions: results only include records the user may see (tenant, role, private, soft-deleted, unpublished) (see 146/147).
- [ ] Freshness: new/updated/deleted items appear/disappear in search within SLA (see 155 index sync).
- [ ] Performance: p95 latency target (e.g. < 300 ms inferred) at expected data volume; behavior with 1M rows; no full scans (EXPLAIN).
- [ ] Search history/recent searches: privacy, clear, per-user.
- [ ] Highlighting of matches, escaped HTML (no XSS), snippet truncation.
- [ ] URL state: query in URL, shareable, back button; mobile keyboard search action.
- [ ] Geo/proximity search combined (see 144); sort by distance.
- [ ] Analytics: search terms tracked, zero-result queries logged (see 154).
- [ ] Rate limiting/abuse on search endpoints.
- [ ] Relevance evaluation with judged queries (precision@k, recall) for key queries.
**Tools/commands**: golden query set CSV; Postman; `EXPLAIN (ANALYZE)` in Postgres; Algolia/Elastic `_explain`; Playwright; k6 for latency.
**Pass criteria and thresholds**: golden queries return expected items in top-k (e.g. top 3) 100%; 0 unauthorized results; freshness within SLA; no 5xx on odd input.
**Typical bugs found**: LIKE wildcard `%` returns everything; case/diacritic misses; deleted items still searchable; leaks private records; autocomplete race; slow full scan.
**Severity guide**: S1 unauthorized data exposure/injection; S2 core queries fail or stale index; S3 ranking quality; S4 highlight cosmetic.
**AI agent feasibility and limits**: F for deterministic checks; relevance judgments subjective -> human sample review.
**Safety**: do not run heavy queries on prod; test injection payloads only in test env.

### 143.A Marketplace and listing search (providers, services, availability, price)
Generic search checks are in 143; these come from marketplace bugs.
- [ ] Hidden means hidden: paused, deleted, unpublished, unverified, suspended and blocked-by-the-client providers and services do not appear in results, autocomplete, category pages, "near you", sitemap or deep links, within the stated delay (9.A, 155).
- [ ] Availability filter: "available today" or a chosen date returns only providers with a free slot; a provider whose last slot was just booked drops out; a day off or holiday is respected (9.B).
- [ ] Price filter and sort use the price the client will pay under the stated rule (with or without tax and fees). Example: filter "up to 45.00 per hour" with a 40.00 base and 13 percent tax: is 45.20 inside or outside? The result must match the rule and the label.
- [ ] Price shown in the result card equals the price in the detail and in the quote (I6); a price change appears in search within the delay.
- [ ] Location: service radius against the client's address (inside, on the edge, outside); sort by distance correct; changing the address updates results.
- [ ] Rating sort and filter: a provider with one 5-star review vs many 4.8 reviews ranks by the stated rule; star filter uses the rounded average (6.13 in file 12).
- [ ] Category and subcategory: a service appears under every category it is listed in and nowhere else; moving it updates both.
- [ ] Booking from a result: the slot shown in the result is still bookable, or the client gets a clear message (stale results).
- [ ] Sponsored or boosted results are labelled and do not hide the filters (still respect availability and location).
- [ ] Counts: "23 results" matches the rows across all pages; filters combined with sort and pagination stay consistent (43).
**Typical bugs**: suspended provider still listed; price filter uses the base price while cards show the tax-inclusive price; available-today shows fully booked providers; deleted service reachable by deep link; result count wrong after filters.
**Severity**: suspended or unverified provider bookable = High; price filter or availability wrong = Medium to High; ranking taste = Low.
**Safety**: test listings and test accounts only; no load on production search.

## 144 Maps/geolocation testing
**Goal**: Verify maps, location permission, GPS accuracy handling, geocoding, routing, and geofencing behave correctly in all conditions.
**Preconditions**: Map SDK keys (restricted Google Maps/Mapbox keys for test), emulator location mocking, test coordinates, real device for field test.
**Checks**
- [ ] Permission flows: first ask (with rationale), allow while using, allow once, deny, deny permanently ("don't ask again"), approximate vs precise (Android 12+/iOS 14+), revoke while app running, background location (separate permission) only if needed.
- [ ] Location services off at OS level: prompt to enable, fallback to manual address entry.
- [ ] Marker/camera: correct initial position, zoom levels, bounds fitting multiple markers, marker tap info window, clustering at scale (1000 markers) performance.
- [ ] Coordinates: lat/lng not swapped (lat -90..90, lng -180..180); precision stored; antimeridian crossing (+/-180), poles, equator/prime meridian 0,0 treated as valid not null.
- [ ] Geocoding/reverse geocoding: valid address, ambiguous, non-existent, non-Latin, country-specific formats (Mongolia/India/South Africa addresses), PO boxes; failures handled.
- [ ] Autocomplete (Places) session tokens, debounce, billing impact, language/region bias.
- [ ] Routing/directions: distance/ETA plausibility, travel modes, waypoints, no route found, ferry/toll avoidance, units km/mi per locale, deep link to external navigation apps (Google Maps/Apple Maps/Waze).
- [ ] Distance calculations: haversine vs routing; radius filter "within 5 km" boundary exactly at 5.0 km; Postgres PostGIS `ST_DWithin` units (geography meters vs geometry degrees).
- [ ] Geofence enter/exit: boundary accuracy, GPS jitter/flapping debounce, background delivery limits (battery optimizations, iOS region limits ~20 regions, inferred; verify platform docs).
- [ ] Mock location/spoofing: app detects mock providers where fraud matters (rider check-in, attendance); server-side plausibility checks (impossible speed/teleport).
- [ ] GPS accuracy: low accuracy fix, stale last-known location, indoor, timeout; show accuracy radius; avoid using 10 km-old fix.
- [ ] Live tracking: update frequency vs battery, smoothing, marker animation, reconnect after drop, stale marker indicator, privacy (stop sharing when job ends).
- [ ] Offline maps/tiles: behavior with no network; cached tiles; error tile placeholders.
- [ ] Map key security: API key restricted by app signature/package/bundle ID/HTTP referrer; quota/billing alerts; key not usable from other apps.
- [ ] Map style/dark mode/RTL labels/language; accessibility alternatives (list view) for map content.
- [ ] Map in WebView/Flutter platform view: gestures conflict with scroll (map inside ListView), keyboard overlap, memory leaks on repeated open.
- [ ] Time zone derived from location (see 140); country restrictions (service area polygons) enforced server-side.
- [ ] Privacy: precise location minimized, disclosed in privacy policy and store forms; location not logged excessively (see 157).
- [ ] Battery/thermal impact of continuous GPS (see 78) (reference only).
**Tools/commands**: Android emulator extended controls/`adb emu geo fix <lng> <lat>`, GPX routes in Xcode/iOS Simulator, Playwright `geolocation` + permissions, Fused Location mock provider, PostGIS queries, Google Cloud console key restrictions check.
**Pass criteria and thresholds**: coordinates correct to expected tolerance (e.g. < 10 m for fixtures); permission paths never crash; boundary cases consistent between client and server; map key restricted.
**Typical bugs found**: lat/lng swap; (0,0) treated as null; deny-permanently dead end; ST_DWithin with degrees; geofence flapping; unrestricted API key; stale location used.
**Severity guide**: S1 wrong address/location used for dispatch/payment or unrestricted key causing cost abuse; S2 permission dead-end/routing wrong; S3 jitter; S4 map style.
**AI agent feasibility and limits**: P: web geolocation and emulator mocking F; real GPS drift, movement, background behavior, indoor accuracy need real device in the field.
**Safety**: never track real people; use mock coordinates; do not expose real home addresses; keys restricted and quota-capped.

## 145 Real-time/WebSocket testing
**Goal**: Verify persistent real-time channels (WebSocket, SSE, Firestore listeners, Socket.IO) deliver correct messages reliably under connect/disconnect/scale.
**Preconditions**: Real-time endpoint, auth model, message schema, two or more clients, network control.
**Checks**
- [ ] Connect/handshake: valid token connects; missing/expired/invalid token rejected (close code 4401/1008 style); wrong origin rejected (Origin check).
- [ ] Authorization per channel/room: user cannot subscribe to another tenant's/user's room; cannot publish to channels they only read (see 146/147).
- [ ] Message delivery: sender -> receiver latency (p95 target), ordering preserved per channel, no duplicates, no loss under normal load.
- [ ] Schema validation: malformed JSON, oversize messages, unknown event types, binary vs text; server does not crash; error event returned.
- [ ] Reconnect: drop connection (airplane mode, server restart, load balancer idle timeout); client reconnects with exponential backoff and jitter; resubscribes; missed messages recovered via sequence number/last-event-id/REST catch-up.
- [ ] Heartbeat/ping-pong: detects dead connections (half-open); idle timeout of proxies/LB (e.g. 60s) handled with keepalive.
- [ ] Multiple devices/tabs same user: each receives; presence correct; one logout closes sessions.
- [ ] App lifecycle: background (OS kills socket) -> foreground resync; push fallback when in background; no duplicate notifications (push + socket).
- [ ] Chat specifics: typing indicators expire, read receipts, delivery states (sent/delivered/read), message edit/delete propagation, order by server timestamp, offline send queue, attachments, unread counters.
- [ ] Presence/online status: timeout after crash (no clean close), multi-tab dedupe.
- [ ] Concurrency: 2 senders same time; race on shared state; idempotency of client-retried messages (client message ID).
- [ ] Scale: N concurrent connections (k6/Artillery), fan-out to M subscribers, memory per connection, CPU; sticky sessions or pub/sub adapter (Redis) across instances so a message reaches clients on other nodes.
- [ ] Backpressure: slow consumer does not block others; send buffer limits; disconnect abusive clients; rate limit messages/sec per connection.
- [ ] Security: wss only (TLS), no token in URL query logged (prefer header/first message), CSWSH protection, input sanitization (XSS in messages), message size caps.
- [ ] Firestore/Realtime Database listeners: listener detach on dispose (no leaks), listener count cost, security rules for listener queries, offline persistence conflicts (see 53, 81).
- [ ] Deploy behavior: rolling restart drains connections gracefully; clients reconnect without thundering herd.
- [ ] Time sync: client uses server time for ordering; clock skew handled (see 140).
- [ ] Observability: connection counts, disconnect reasons, message errors logged (see 150).
- [ ] Fallback: long-polling/SSE if WebSocket blocked by proxy; degrade gracefully.
**Tools/commands**: `wscat`, `websocat`, Postman WebSocket client, Playwright `page.on('websocket')`, k6 `k6/ws`, Artillery Socket.IO engine, Chrome DevTools WS frames, toxiproxy/`tc netem` for network faults, Firebase emulator.
**Pass criteria and thresholds**: 0 lost/duplicated messages in reconnect scenarios (with recovery); p95 latency under target (e.g. < 500 ms inferred); unauthorized subscribe 100% rejected; reconnect within backoff cap.
**Typical bugs found**: no auth on subscribe; message loss after reconnect; duplicates; zombie presence; listener leaks; multi-node messages not delivered; token in URL logged.
**Severity guide**: S1 cross-tenant message leak; S2 message loss/duplicates in core chat; S3 presence/typing glitches; S4 timing cosmetic.
**AI agent feasibility and limits**: F for protocol/API-level scripts; P for mobile background/lifecycle; large-scale load needs infra.
**Safety**: load tests only on dedicated test env; do not flood production sockets; test chat with synthetic users only.

## 146 Multi-tenant isolation testing
**Goal**: Prove that no tenant/organization can read, write, infer, or affect another tenant's data or resources.
**Preconditions**: At least 2-3 tenants with distinct seeded data, users per role in each, tenant model documented (tenant_id column, schema-per-tenant, Firebase project/collections, row-level security).
**Checks**
- [ ] Map every data store and access path (SQL tables, Firestore collections, storage buckets, caches, search indexes, queues, logs, exports, emails) and confirm each carries tenant scope.
- [ ] IDOR: as Tenant A user, request Tenant B IDs on every endpoint (GET/PUT/PATCH/DELETE); expect 403/404 and no data; test sequential, UUID, and guessed IDs; including nested resources (`/orgs/A/projects/B-id`).
- [ ] Tenant ID from token/session on the server, not from client-supplied header/body/query; tamper `tenantId`, `orgId`, `X-Tenant-ID`, subdomain; expect ignore/reject.
- [ ] List endpoints, search, filters, sort, pagination cursors, counts/aggregates, autocomplete: only own tenant data (counts must not leak).
- [ ] Bulk/batch operations and GraphQL queries/relations traversing to other tenants; joins via foreign keys (user -> org -> other org).
- [ ] Write isolation: create/update with foreign tenant relation IDs (assign Tenant B's customer to Tenant A's order) -> rejected.
- [ ] Postgres RLS (if used): policies enabled and forced on every tenant table; `SET app.tenant_id` set per request/transaction and reset in connection pool (no leakage across pooled connections); superuser/BYPASSRLS roles not used by the app.
- [ ] Prisma: every query includes tenant filter (middleware/extension); raw queries `$queryRaw` audited; unique constraints composite with tenant_id (e.g. slug unique per tenant).
- [ ] Firebase: security rules scoped by tenant claim/path; custom claims set server-side; collection group queries restricted; Storage paths scoped; test with emulator rules unit tests for allow and deny (see 31).
- [ ] Cache keys include tenant ID (Redis/CDN/HTTP cache); response with `Cache-Control` not shared; no cross-tenant cache hits (see 155).
- [ ] Search index and vector store filter by tenant; queue/job payloads carry tenant context; background jobs run in correct tenant context and cannot process other's data (see 156).
- [ ] Files/exports/reports/signed URLs: tenant-scoped paths; guessable paths denied (see 142, 148).
- [ ] Webhooks/notifications/emails go to the right tenant; templates and branding per tenant; no other tenant's data in logs visible to tenant admins.
- [ ] Admin/superadmin: impersonation audited; tenant admins cannot escalate to global admin; cross-tenant admin only by explicit role.
- [ ] User identity across tenants: same email in two tenants separate or linked per design; invite flows cannot hijack another tenant; switching tenants fully resets state (see 7).
- [ ] Noisy neighbor: one tenant heavy usage does not degrade others (rate limits/quotas per tenant) (see 44).
- [ ] Tenant deletion/offboarding: all data purged incl. backups policy, search, files; subsequent access denied.
- [ ] Subdomain/custom domain mapping: host header spoofing, wrong domain shows no other tenant data.
- [ ] Error messages/timing do not reveal existence of other tenants' resources (403 vs 404 consistent).
- [ ] Automated negative test generation: for each endpoint x each tenant pair, matrix-run authorization tests.
**Tools/commands**: Postman/Newman with two token sets, Burp Autorize/AuthMatrix, OWASP ZAP access control, custom Playwright multi-context, Firebase emulator rules unit testing (`@firebase/rules-unit-testing`), SQL checks (`SELECT count(*) FROM t WHERE tenant_id IS NULL`), pgTAP for RLS.
**Pass criteria and thresholds**: 0 cross-tenant read/write across the full endpoint x tenant matrix; every table has tenant scope or documented global status; 100% of leak attempts return 403/404.
**Typical bugs found**: missing tenant filter on one endpoint; counts leaking; ID from client body trusted; Redis cache shared; RLS not reset in pool; export without scope; Firestore rule using `request.auth != null` only.
**Severity guide**: S1 any cross-tenant data exposure/modification; S2 inference leaks (existence, counts) or noisy neighbor; S3 branding/template mix.
**AI agent feasibility and limits**: F for matrix attacks with provided tokens in test env; human reviews architecture-level gaps.
**Safety**: use only synthetic tenants in test env; never attempt cross-tenant access against real customers' tenants; no production destructive tests.

## 147 Roles/permissions matrix testing
**Goal**: Verify each role can do exactly what the matrix allows (and nothing else) in UI and API.
**Preconditions**: Documented role x resource x action matrix; test user per role (incl. no role, suspended, deleted); token sets.
**Checks**
- [ ] Build the matrix: roles (guest, user, provider, staff, manager, admin, superadmin) x resources x actions (create, read, update, delete, list, export, approve, impersonate).
- [ ] For each cell run API test: allowed -> success with correct data scope; denied -> 403 (or 404) and no side effects.
- [ ] Test unauthenticated, expired token, malformed token, token of deleted/suspended user, token of user whose role changed (stale JWT claims until refresh).
- [ ] Vertical escalation: low role calls admin endpoints directly, changes `role` field in profile update, mass assignment, role in JWT tampered (signature check), forged custom claims.
- [ ] Horizontal escalation: same-role other user's resources (see 146, 26).
- [ ] UI: menu items/buttons hidden for denied actions AND API still blocks when URL/API called directly (UI hiding is not security).
- [ ] Route guards: direct URL to admin pages as non-admin; deep links; back button after logout.
- [ ] Field-level permissions: some roles see/edit only some fields (salary, PII, price, status); read-only fields stay read-only on API.
- [ ] Record-level/ownership rules: own records only, team records, assigned records, status-dependent (cannot edit after approved).
- [ ] Role change: promote/demote user -> permissions effective after token refresh/at defined time; sessions revoked on demotion; cache invalidation (see 155).
- [ ] Role assignment rules: who can grant roles; cannot grant higher than own; last admin cannot be removed; cannot delete self if sole owner.
- [ ] Multiple roles per user and role precedence (deny vs allow), custom/dynamic roles, permission inheritance.
- [ ] Impersonation/"login as": audited, banner shown, restricted actions (no password change/payments), ends cleanly.
- [ ] Firebase: custom claims set server-side only; rules check claims; test rules with emulator for each role; Admin SDK usage not exposed to client.
- [ ] Multi-role apps (user app + provider app + admin) on shared backend: provider token cannot call user-only APIs and vice versa; same account in two roles.
- [ ] Time/state-bound permissions (trial expired, subscription lapsed -> feature access); feature entitlements by plan.
- [ ] Sensitive actions require re-auth/step-up or approval (delete account, payout change, export all data).
- [ ] Audit log records who did what (see 150); denied attempts logged.
- [ ] Documentation matches implementation: matrix diff vs observed.
- [ ] Error behavior: 403 vs 404 consistency; no role names/internal info leaked in error.
- [ ] Negative automated test per endpoint auto-generated from route list to catch endpoints with missing auth middleware (default-deny check).
**Tools/commands**: Burp AuthMatrix/Autorize, ZAP, Postman collection per role with environment variables, Playwright with multiple storage states, route enumeration script from Express router (`app._router.stack`/OpenAPI) to ensure every route has an auth guard test, Firebase rules emulator tests.
**Pass criteria and thresholds**: matrix 100% matches (allowed and denied cells); 0 endpoints lacking auth/authorization; 0 escalation paths.
**Typical bugs found**: UI-only hiding; missing middleware on newer routes; role claim stale; mass assignment sets role; admin endpoints reachable by providers; deleted user token still valid.
**Severity guide**: S1 privilege escalation or unauthorized data change; S2 unauthorized read of lower sensitivity/stale permission; S3 UI shows button that errors; S4 labels.
**AI agent feasibility and limits**: F for API matrix runs with provided tokens; human to confirm intended matrix when undocumented (label "inferred").
**Safety**: only test accounts; never escalate privileges on production accounts; do not exploit beyond proof (read one record, not exfiltrate).

## 148 Export/import/reports testing
**Goal**: Verify data exports, imports, and generated reports (CSV/XLSX/PDF) are correct, complete, secure, and robust at scale.
**Preconditions**: Known dataset with expected totals; sample import files (valid, invalid); report definitions; GST/finance format needs.
**Checks**
- [ ] Export row/column completeness equals UI/DB for the same filters; counts match; header names correct and localized; column order stable.
- [ ] Filters/date ranges/time zone honored in export (see 140); inclusive end date; empty result exports header-only file, not error.
- [ ] CSV: RFC 4180 quoting for commas, quotes, newlines in cells; UTF-8 with BOM for Excel; non-Latin text intact; delimiter by locale (; vs ,); leading zeros preserved (phone, IDs, ZIP); long numbers not rounded to scientific notation; negative numbers; decimals separators.
- [ ] CSV/Excel formula injection: cells starting with `=`, `+`, `-`, `@` are neutralized in exports of user-provided data (OWASP CSV injection).
- [ ] XLSX: opens in Excel/LibreOffice/Google Sheets without repair prompt; sheet names valid (<31 chars, no `[]:*?/\`); number/date cell types correct; formulas computed; row limit (1,048,576) handled.
- [ ] PDF: layout, page breaks, headers/footers, page numbers, fonts for all scripts (Cyrillic, Devanagari, Arabic), logo, currency formatting, totals, signature fields; print and screen.
- [ ] Reports totals: sums/averages/groupings match independent SQL; no double counting from joins; refunds/cancelled excluded or negative per spec; tax and rounding tie to invoices (see 141, 137).
- [ ] Permissions: only authorized roles export; tenant-scoped data only; PII columns restricted; audit log of exports (see 146/147/150).
- [ ] Large exports: 100k-1M rows streaming, memory, timeout; async export job with notification + expiring download link; cancellation; concurrent exports.
- [ ] Import: valid file imports fully; row-level validation errors reported with row numbers and reasons; partial failure policy (all-or-nothing vs skip-bad-rows) as spec; dry-run/preview mode.
- [ ] Import edge cases: empty file, header only, wrong header names/order, extra/missing columns, duplicate rows, duplicates vs existing data (upsert vs reject), BOM, different encodings (Windows-1252), CRLF vs LF, trailing commas, very long fields, unicode normalization, mixed date formats, numbers with thousands separators.
- [ ] Import size limits (rows, MB) enforced; progress and result summary (created/updated/skipped/failed) correct; error report downloadable.
- [ ] Idempotency: re-importing same file does not duplicate; transactional integrity; rollback on failure; no partial corrupt state.
- [ ] Import security: formula injection, zip bombs in xlsx, XXE in xlsx XML parsing, path traversal in zip entries, malicious macros (.xlsm rejected), SQL injection through cell values.
- [ ] Round trip: export then import yields identical data (no data loss/shift).
- [ ] Scheduled/recurring reports: time zone, delivery to correct recipients, content correct (see 156).
- [ ] Report filter combos, sorting, grouping, drill-down links; dashboard numbers equal export numbers.
- [ ] Accessibility/localization of report UI; file naming convention (date, tenant, report) and no PII in file name.
- [ ] GST/tax reports: Fiverr/Payoneer/PayPal transaction tabs, FX conversion, period cut-offs (inferred use case: verify columns against accountant template).
**Tools/commands**: `csvkit` (`csvstat`, `csvclean`), Python pandas/openpyxl for comparison, `iconv`, `file -i`, LibreOffice headless convert, `pdftotext`/`pdfinfo`, SQL oracle queries, Playwright download handling.
**Pass criteria and thresholds**: exported totals equal oracle 100%; round-trip lossless; invalid imports produce precise errors and no partial corruption; no formula execution in opened files.
**Typical bugs found**: leading zeros lost; encoding mojibake; totals double count; export ignores filters/TZ; no cap on rows leading to timeouts; formula injection; import creates duplicates; unauthorized export.
**Severity guide**: S1 wrong financial report/data leak/injection; S2 incomplete/incorrect export, import corrupts data; S3 formatting; S4 filename.
**AI agent feasibility and limits**: F for file-level verification; Excel/Sheets rendering fidelity and print layout need human or LibreOffice approximation.
**Safety**: synthetic data; never open untrusted files outside isolated dirs; do not import to production; handle downloaded files per safe-extraction (own empty dir).

## 149 Third-party integrations testing
**Goal**: Verify integrations with external services (payments, SMS, email, maps, auth, analytics, CRM, storage, AI APIs) work, fail safely, and are secure.
**Preconditions**: Inventory of integrations with sandbox/test accounts, API versions, keys, rate limits, SLAs, webhooks.
**Checks**
- [ ] Inventory each integration: purpose, owner, auth method, data shared, sandbox availability, API version pinned, rate limits, cost model.
- [ ] Happy path against sandbox; contract check of request/response shape vs provider docs/OpenAPI; save recorded fixtures.
- [ ] Error handling: 4xx (bad request, auth, not found), 429 with Retry-After, 5xx, timeouts, DNS failure, TLS error, malformed/partial JSON, unexpected fields, schema drift; app degrades gracefully (see 100).
- [ ] Timeouts configured (connect/read) and retries with exponential backoff + jitter, bounded; retries only for idempotent operations or with idempotency keys.
- [ ] Circuit breaker/fallback: provider outage -> user-facing message, queued retry, no data loss, no infinite loops.
- [ ] Webhooks inbound: signature verification, replay protection, idempotency, ordering, quick 2xx, dead-letter on failure; test with provider CLI/test events (see 45).
- [ ] Outbound webhooks/callbacks to client systems: retries, signing, dashboards.
- [ ] Credential handling: keys in server secrets, not in client bundle; scoped/least privilege; rotation tested (new key works, old revoked); different keys per env.
- [ ] API version/deprecation: pin versions; monitor sunset notices; test against next version in sandbox before upgrade (e.g. Stripe API versioning and webhook version tied to account setting) (https://docs.stripe.com/webhooks).
- [ ] Rate limit/quota budgets: usage under quotas at expected peak; alerts at 80%; cost cap (Maps, SMS, AI).
- [ ] Data mapping: field transformations, enums, date/time/currency formats, character encoding, null handling; round-trip fidelity.
- [ ] Sync integrations (CRM/accounting): create/update/delete propagate; conflict resolution; duplicate prevention; initial backfill; partial failure reconciliation.
- [ ] Social/SSO login (Google, Apple, Facebook): new user, existing email linking, revoked consent, cancelled flow, token refresh, Apple "hide my email", account deletion hooks (see 24, 84).
- [ ] SDK integrations: SDK initialization failure does not crash app; SDK version compatibility; consent-gated init (see 157); size impact.
- [ ] Privacy/data: only minimum data sent; DPA/consent; no PII in URL params to third parties; regional data residency.
- [ ] Sandbox vs live differences documented (e.g. behavior, limits, latency); smoke verification in prod with read-only calls only.
- [ ] Monitoring: integration-specific dashboards/alerts: error rate, latency, quota; status page subscription.
- [ ] Mock/stub strategy for CI: contract tests (Pact) or recorded fixtures; periodic live-sandbox run.
- [ ] Fallback provider/manual process for critical integrations (payment, SMS).
- [ ] Time zone/clock assumptions of provider (UTC timestamps) validated.
**Tools/commands**: provider CLIs (Stripe CLI), Postman mock servers, WireMock/MSW/Nock, toxiproxy for fault injection, Pact, `curl -v`, status pages.
**Pass criteria and thresholds**: every integration has tested success + at least 4 failure modes; no secret in client; retries bounded; alerts configured.
**Typical bugs found**: no timeout (hung requests); infinite retry; secret in app; provider error shown raw; webhook not verified; schema drift crash; quota exhausted silently.
**Severity guide**: S1 secret exposure/data corruption from integration; S2 outage cascades to whole app; S3 missing graceful message.
**AI agent feasibility and limits**: F with sandboxes/mocks; real-account/production integration verification needs human approval.
**Safety**: sandbox/test keys only; do not call live APIs that cost money or send messages; never paste real keys into reports.

## 150 Observability/logging testing
**Goal**: Verify logs, metrics, traces, errors, and alerts give enough, safe, and actionable visibility to detect and diagnose production issues.
**Preconditions**: Logging stack (Cloud Logging, Sentry, Crashlytics, Datadog, Grafana/Loki/Prometheus, OpenTelemetry), alert rules, log retention policy.
**Checks**
- [ ] Structured logs (JSON) with timestamp UTC, level, service, version/commit, environment, request ID/trace ID, user/tenant ID (pseudonymous).
- [ ] Request correlation: request ID generated at edge, returned in response header, propagated to downstream/queue/third-party calls and appears in all related logs; client error report includes it.
- [ ] Log levels sensible: debug off in production; errors logged once with stack; no log spam in hot paths; noisy logs sampled.
- [ ] Sensitive data not logged: passwords, tokens, OTPs, card data, full PII, auth headers, secrets; verify by grepping logs after test runs and error paths (see 162/33).
- [ ] Error tracking: force a handled and an unhandled error in each client/server; confirm it reaches Sentry/Crashlytics with symbolicated/deobfuscated stack (R8 mapping, dSYM/source maps uploaded), release/version, and breadcrumbs.
- [ ] Non-fatal vs fatal reporting; ANR reporting; offline error buffering and flush on reconnect.
- [ ] Metrics: request rate, error rate, latency percentiles, saturation (CPU/mem/DB connections), queue depth, job success/fail, payment success rate, signup funnel, business KPIs.
- [ ] Health endpoints: liveness vs readiness; dependency checks; do not leak internals publicly.
- [ ] Alerts: each critical alert has a test trigger (kill DB connection in staging, inject errors) and fires within SLA to the right channel/on-call; no alert storms; runbook link included.
- [ ] Dashboards load and match known test traffic (send N requests, count N).
- [ ] Tracing: spans across API -> DB -> third-party; sampling rate; slow span identification.
- [ ] Audit logs: security-relevant events (login, failed login, role change, data export, deletion, admin actions) with actor/time/IP; tamper-resistant; retained per policy (see 153).
- [ ] Log retention, access control (who can read logs), and PII retention/deletion compliance (see 157).
- [ ] Clock sync across services so time ordering of logs is valid.
- [ ] Release tagging: errors grouped per release; new-release regression detection; crash-free rate dashboards.
- [ ] Failure of logging pipeline does not break app (non-blocking, bounded buffer).
- [ ] Cost: log volume/cardinality control; metric label cardinality.
- [ ] Mobile: Crashlytics custom keys/user ID set without PII; log consent respects analytics opt-out (see 154, 157).
- [ ] Uptime monitoring/synthetic checks of key journeys from external location.
**Tools/commands**: Sentry `captureException` test, Crashlytics `FirebaseCrashlytics.instance.crash()` (test build only), OpenTelemetry collector, `jq` on JSON logs, `grep -E` for secrets patterns, Prometheus/Grafana, curl with `X-Request-ID`.
**Pass criteria and thresholds**: forced errors visible within ~1-2 min with readable stack; 0 secrets/PII found in logs; every critical alert proven by test; correlation ID found end to end.
**Typical bugs found**: stack traces obfuscated (missing mapping); tokens/PII in logs; no request ID; alerts never tested and silent; error logged at each layer (noise); crashes not reported in release.
**Severity guide**: S1 secrets/PII in logs or no visibility on payment/auth failures; S2 alerts missing/non-functional; S3 missing correlation; S4 log formatting.
**AI agent feasibility and limits**: F for log scanning and forced-error checks in test env; production monitoring access read-only with approval.
**Safety**: force crashes only in test builds; never include real PII in test logs; do not trigger production alerts/on-call pages without notice.

## 151 SEO testing
**Goal**: Verify the web site is crawlable, indexable, correctly structured, fast, and well-marked-up for search engines.
**Preconditions**: Public staging/production URL (staging must be noindex), sitemap, Search Console access, Next.js/React rendering mode known (SSR/SSG/CSR).
**Checks**
- [ ] Crawlability: `robots.txt` exists, valid, not blocking CSS/JS/images or key pages; staging blocked via auth or `noindex`, production NOT carrying staging `Disallow: /` or `noindex` (classic launch bug).
- [ ] Indexability: each important page returns 200, has `<meta name="robots">` allowing index (no stray `noindex`, `X-Robots-Tag`), canonical self-referencing absolute URL, no conflicting canonical, not blocked by login.
- [ ] Status codes: 404 for missing pages (not soft 404 with 200), 301 for permanent moves, no redirect chains/loops, http->https, www/non-www canonical consistent, trailing-slash consistency, 410 for removed content where appropriate.
- [ ] XML sitemap: valid, only canonical 200 indexable URLs, `lastmod` accurate, under 50k URLs/50MB, referenced in robots.txt, submitted to Search Console.
- [ ] Titles and descriptions: unique per page, within sensible length (~50-60 chars title, ~150-160 description as guidance), include target keyword naturally, no placeholders, dynamic pages populate from data.
- [ ] Headings: exactly one meaningful `<h1>`, logical h2/h3 hierarchy.
- [ ] Rendering: content visible in the initial HTML for SSR/SSG, or verify Googlebot-rendered HTML for CSR (URL Inspection "View crawled page"); important content/links not behind click/scroll-only JS; links are real `<a href>`.
- [ ] Internal linking: no orphan pages, no broken links (404/5xx), descriptive anchor text, nav/footer links, breadcrumbs.
- [ ] Structured data (JSON-LD): Organization, WebSite, BreadcrumbList, Product/Offer, Article, FAQ, LocalBusiness where applicable; validates in Rich Results Test and Schema Markup Validator; matches visible content.
- [ ] Open Graph/Twitter Card tags: og:title, og:description, og:image (1200x630, absolute URL, accessible), twitter:card; preview in link debuggers.
- [ ] International: `hreflang` reciprocal tags with self-reference, correct language-region codes, x-default; `lang` attribute on `<html>`; one canonical per language.
- [ ] Core Web Vitals (LCP, INP, CLS) pass in field/lab; mobile-first (see 19); no layout shift from images without dimensions.
- [ ] Mobile-friendly: viewport meta, responsive, tap targets, same content mobile and desktop.
- [ ] Images: descriptive filenames, `alt` text, modern formats (WebP/AVIF), lazy-loading below the fold only, `width/height` set.
- [ ] URLs: clean, lowercase, hyphenated, no session IDs; parameters/faceted navigation controlled (canonical/noindex/robots) to avoid duplicates.
- [ ] Duplicate content: www vs non-www, http vs https, trailing slash, query parameter variants, print pages -> canonicalized.
- [ ] Security/hygiene: HTTPS valid certificate, no mixed content, HSTS; no malware/spam injected.
- [ ] Pagination/infinite scroll provides crawlable paginated URLs.
- [ ] Error pages: custom 404 with navigation; server errors not indexed.
- [ ] Analytics/Search Console verified; Bing Webmaster optional; sitemaps processed with no errors.
- [ ] Favicon, manifest, schema logo; branded SERP elements.
- [ ] Redirect map tested after migration/redesign (old URL -> new URL one hop).
- [ ] Next.js specifics: `metadata` API/`generateMetadata`, `robots.ts`, `sitemap.ts`, dynamic OG images, ISR revalidation, `next/image` use, `notFound()` returns real 404 status.
- [ ] Page experience: no intrusive interstitials; cookie banner does not hide content from crawlers or hurt CLS (see 157).
- [ ] AI/LLM crawler policy intentional (robots rules for GPTBot etc. per business decision) (inferred).
**Tools/commands**: Google Search Console URL Inspection, Rich Results Test (https://search.google.com/test/rich-results), Schema.org validator, Lighthouse SEO, Screaming Frog (free to 500 URLs), `curl -I`, `curl -A "Googlebot" URL` (approximation only), `lighthouse URL --only-categories=seo`, `linkinator`/`broken-link-checker`, view-source vs rendered DOM diff via Playwright. Google Search Central docs: https://developers.google.com/search/docs
**Pass criteria and thresholds**: 0 noindex/robots mistakes on production; 0 broken internal links; 0 soft 404; sitemap URLs 100% 200 canonical; structured data 0 errors; Lighthouse SEO >= 90-100; CWV "good" at 75th percentile (LCP <= 2.5 s, INP <= 200 ms, CLS <= 0.1; per web.dev).
**Typical bugs found**: staging noindex pushed to prod; canonical pointing to homepage; CSR content not indexed; duplicate titles; missing hreflang reciprocity; soft 404; sitemap with redirected URLs; OG image relative URL.
**Severity guide**: S1 site blocked from indexing/wrong canonical site-wide; S2 key pages not indexable or rich result errors; S3 duplicate/missing meta; S4 alt text gaps.
**AI agent feasibility and limits**: F for technical audit via crawling; rankings/traffic/keyword strategy and Search Console data need human access; cannot guarantee ranking.
**Safety**: crawl respectfully (rate-limit); do not crawl third-party sites aggressively; do not modify production robots/sitemap without approval.

## 152 PWA testing
**Goal**: Verify the Progressive Web App is installable, works offline as designed, updates safely, and behaves across browsers.
**Preconditions**: HTTPS (or localhost), manifest, service worker (if offline/push), target browsers incl. Chrome/Edge, Safari iOS, Firefox.
**Checks**
- [ ] Manifest linked on every page and valid JSON: `name`/`short_name`, `icons` including 192px and 512px (plus maskable), `start_url`, `display`/`display_override`, `theme_color`, `background_color`, `id`, `scope`, `prefer_related_applications` not true (https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Installable_PWAs).
- [ ] Installable in Chromium: install prompt/`beforeinstallprompt` handled with custom UI, dismissal respected, post-install state (`appinstalled`), standalone display mode works; Lighthouse/DevTools Application > Manifest shows no errors.
- [ ] Service worker is NOT required for installability but is required for offline/push (https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Installable_PWAs); verify registration scope, status activated, no errors.
- [ ] Offline: custom offline page when network lost; previously visited pages/assets available per caching strategy; navigations fall back correctly; API failures show offline UI not blank (web.dev PWA checklist: custom offline page) (https://web.dev/articles/pwa-checklist).
- [ ] Caching strategies appropriate: precache app shell, runtime cache with versioning; cache-first for static, network-first/stale-while-revalidate for data; auth'd/private data not cached shared; cache size limits and eviction.
- [ ] Update flow: new deploy detected, new SW installs and waits; user prompted to refresh or auto `skipWaiting` with `clients.claim` consequences; no stuck old version; hard-refresh bug; cache cleanup of old versions on activate.
- [ ] Broken update recovery: bad SW deployed -> kill-switch/unregister path; service-worker file itself not cached long (`Cache-Control: no-cache` for sw.js).
- [ ] Push notifications (if used): permission prompt in context (not on load), subscribe/unsubscribe, delivery with app closed, click opens right URL, iOS requires installed-to-home-screen PWA (iOS 16.4+) (verify Apple docs).
- [ ] Background sync/periodic sync (Chromium only) with fallback.
- [ ] iOS Safari: Add to Home Screen via Share menu, apple-touch-icon, status bar style, splash images, storage eviction (7-day for non-installed, inferred; verify WebKit docs), no `beforeinstallprompt`.
- [ ] Firefox desktop does not install PWAs from manifest; Android Firefox adds shortcut (per MDN) - ensure graceful web experience.
- [ ] Responsive/any screen/orientation, safe-area insets (notch), viewport meta, no zoom disabled (accessibility).
- [ ] App-like behavior: standalone navigation, external links open in browser, back navigation within app, no browser chrome dependent flows (OAuth popups/redirects work in standalone).
- [ ] Deep links/`scope`: links within scope open in app (Chrome link capturing), `launch_handler`, `share_target`, shortcuts.
- [ ] Performance: fast start, Lighthouse PWA/performance audit, LCP/INP/CLS; works on slow 3G throttling (web.dev checklist "starts fast, stays fast").
- [ ] Storage: IndexedDB/localStorage quotas, persistent storage request, clear site data behavior, logout wipes caches with private data.
- [ ] Security: HTTPS only, CSP compatible with SW, no secrets in cache, scope limited (SW scope too wide can cache other app paths).
- [ ] Uninstall behavior and reinstall; data retained/cleared per spec.
- [ ] Accessibility parity with the web app; keyboard/screen reader (see 59).
- [ ] Cross-browser matrix: Chrome Android, Chrome/Edge desktop, Safari iOS, Samsung Internet.
**Tools/commands**: Chrome DevTools Application panel (Manifest, Service Workers, Cache Storage, offline checkbox, "Update on reload"), Lighthouse, Workbox (`workbox-cli`), `chrome://serviceworker-internals`, PWABuilder (https://www.pwabuilder.com), Playwright `context.setOffline`, BrowserStack/real iPhone.
**Pass criteria and thresholds**: Chromium installability criteria pass; offline page works; update applied within one reload cycle; Lighthouse PWA-related audits pass; no SW errors.
**Typical bugs found**: missing 512 icon; SW caches index.html forever (stuck old version); offline page missing; auth data cached; push not working on iOS non-installed; OAuth redirect breaks in standalone.
**Severity guide**: S1 SW serves stale/broken app that cannot recover or caches private data; S2 offline/install broken; S3 icon/splash cosmetics.
**AI agent feasibility and limits**: F for Chromium checks via Playwright/Lighthouse; iOS Safari install/push behavior needs a real iPhone and human.
**Safety**: test push with test subscriptions only; unregister test SWs after; do not cache real user data on shared devices.

## 153 Admin panel/destructive-action safeguards
**Goal**: Verify admin functions are tightly access-controlled, audited, and that destructive/bulk actions are confirmed, reversible where possible, and cannot be abused.
**Preconditions**: Admin panel URL, admin and non-admin test accounts, list of destructive actions (delete user, refund, bulk update, impersonate, config change, data purge).
**Checks**
- [ ] Authentication: admin login with strong password policy, MFA available/enforced, lockout/rate limit, session timeout, secure cookies, no default/seed credentials (admin/admin) in staging/prod.
- [ ] Access: admin panel not reachable by non-admins (direct URL, API); separate hostname/path/IP allowlist/VPN if specified; not indexed (noindex, robots) (see 151).
- [ ] Role granularity inside admin (support, finance, super admin); each admin function checked per role (see 147).
- [ ] Every destructive action (delete, deactivate, refund, payout, bulk delete, purge, reset password, revoke sessions) asks for explicit confirmation naming the target and impact; typed confirmation for irreversible (e.g. type DELETE or entity name).
- [ ] Soft delete/undo/trash with retention vs hard delete; verify restore works and restores relations; hard-delete requires higher role and extra confirmation (see 54).
- [ ] Bulk actions: selection count displayed, "select all" across pages explicit about total, max batch size, preview/dry-run, cancel during run, progress, partial failure report.
- [ ] Cascade effects: deleting a user/tenant/product shows impact; orphan handling; referential integrity; payments/ledger records preserved for compliance.
- [ ] Double-submit/click and CSRF protection on destructive endpoints (SameSite cookies, CSRF tokens, custom header); GET never mutates state; method checks.
- [ ] Audit trail: who, what, when, from where (IP), before/after values, reason field; immutable; admins cannot edit/delete audit logs.
- [ ] Impersonation: explicit banner, audit, time-limited, blocked from sensitive actions, notifies user if policy.
- [ ] Sensitive data in admin: masked PII by default, reveal logged; export restricted (see 148).
- [ ] Input handling in admin: XSS from user-generated content displayed in admin (stored XSS targeting admins), CSV injection in exports, markdown/HTML sanitization.
- [ ] Rate limits and anomaly alerts on admin actions (mass deletion triggers alert).
- [ ] Config changes (fees, feature flags, price) require confirmation, validation of ranges, change history, and effect preview; rollback available (see 116).
- [ ] Refund/payout actions: amount limits, two-person approval for large amounts (four-eyes), idempotency, gateway sync (see 136/137).
- [ ] Concurrency: two admins edit same record -> optimistic locking/version check or warning.
- [ ] UI safety: destructive buttons visually distinct and not adjacent to primary; keyboard focus not on delete by default; accessible dialogs.
- [ ] Environment banner (STAGING/PROD) visible so admins do not act in the wrong environment.
- [ ] Search/filter/pagination/sort correctness across large data; performance with 100k+ records (see 43).
- [ ] Admin accounts lifecycle: creation by invitation, forced password change, deactivation immediate revocation of tokens/sessions.
- [ ] Backup/restore awareness: verify a deleted record is recoverable per policy (see 51).
- [ ] Mobile/responsive admin usability for key tasks (optional per scope).
**Tools/commands**: Burp/ZAP with admin and user sessions, Playwright multi-role, DB checks for soft-delete flags and audit rows, `curl -X DELETE` direct-call tests with non-admin token, OWASP ASVS V4 access control checklist.
**Pass criteria and thresholds**: 100% destructive actions confirmed and audited; 0 admin endpoints accessible to non-admin; soft delete restore verified; no default credentials; MFA available.
**Typical bugs found**: delete endpoint callable by normal user; no confirmation; "select all" deletes all pages; no audit; GET-based delete (CSRF); admin sees raw PII; stored XSS in admin tables.
**Severity guide**: S1 unauthorized admin access/mass destructive action without safeguards or data loss; S2 missing audit/confirmation on destructive action; S3 UX safeguards; S4 styling.
**AI agent feasibility and limits**: P: can test in staging with test accounts; destructive confirmations must be exercised only on seeded data; human approves anything touching production.
**Safety**: never perform deletes/refunds/bulk actions on production or real customer data; run destructive tests only on disposable seeded data; no brute-forcing real admin logins; no CAPTCHA bypass.

### 153.A Broad or default-parameter dangerous operations
- [ ] Discovery is not only by name. From the route list, OpenAPI and admin menus, list every state-changing operation whose body is empty or optional (sync, import, recalculate, run, apply all, bulk update, reset) and whose default scope could be "everyone" (empty filter, empty id list, missing tenant).
- [ ] For each: read the code or docs for the default scope; call only on a throwaway tenant/test dataset with an explicit narrow scope; prove an undo path exists (second run restores, backup, or a dry-run flag). Without an undo test or dry run, do not call it; report "not executed, default scope unknown" and a Medium risk finding.
- [ ] Confirmation and preview: destructive/bulk action shows count and requires confirmation; empty selection is rejected, not treated as "all".
- [ ] Pass: no operation changes more than the selected records; empty/default input is rejected or previewed.
**Safety**: never call on shared staging or production with default parameters; one throwaway tenant, one call, then restore and verify; log every call in the ledger.


## 154 Analytics/tracking testing
**Goal**: Verify analytics events/properties are accurate, complete, consent-compliant, and PII-safe.
**Preconditions**: Tracking plan (event names, properties, triggers); analytics tools (Firebase/GA4, Mixpanel, Amplitude, Meta/TikTok pixels, Segment); debug views; consent model.
**Checks**
- [ ] Compare actual events against tracking plan: name, casing convention, required properties, types, allowed values; list missing/extra events.
- [ ] Each event fires exactly once per action (no duplicates from rebuilds, re-renders, double taps, retries); fires at the right moment (e.g. `purchase` after confirmed payment, not on button click).
- [ ] Verify with debug tools: Firebase DebugView (`adb shell setprop debug.firebase.analytics.app <package>`), GA4 DebugView, Mixpanel live view, browser Network tab and Tag Assistant/GTM preview.
- [ ] Screen/page views: correct names, SPA route changes tracked, no duplicate on back navigation; Flutter `FirebaseAnalyticsObserver` for named routes.
- [ ] User identification: user ID set on login and cleared on logout; no PII (email/phone/name) as user ID or property unless permitted; anonymous -> identified stitching.
- [ ] User properties/segments (role, plan, language, app version) set correctly and updated.
- [ ] E-commerce: item arrays, value, currency (ISO code), transaction_id unique and deduplicated, tax/shipping, refunds tracked; revenue equals backend/payment totals (see 137).
- [ ] Attribution/UTM/deep links: campaign params captured at install/first open; referrer; deferred deep links; Meta/Google ads conversion events and ATT (iOS) behavior.
- [ ] Consent: no analytics/ads events or identifiers sent before consent where required; opt-out stops events and resets IDs; consent mode signals (GA4 Consent Mode v2) set; ATT prompt respected; re-consent persistence (see 157).
- [ ] Offline: events queued and sent later with original timestamps; no loss on app kill; batching delays understood.
- [ ] Event volume/limits: custom parameter limits (e.g. GA4 event/parameter name and value length limits; verify current docs), 500 distinct event names for Firebase (verify), parameter cardinality.
- [ ] Data quality in dashboard: events appear within expected latency; funnels computed correctly; internal/test traffic filtered (test devices, staging data stream separate from prod).
- [ ] Debug/test builds do not pollute production property (separate streams/projects per env).
- [ ] Crash/performance SDK tied to analytics privacy (see 150).
- [ ] Server-side/Measurement Protocol events dedup with client events (event_id).
- [ ] Tag manager: tags fire on correct triggers only; no tags on pages where prohibited (checkout PII fields); data layer values correct.
- [ ] Cross-device/web+app stream linking works if designed.
- [ ] Ad blockers/ITP effects understood; first-party fallback if needed.
- [ ] A/B experiment exposure events consistent (see 113).
- [ ] Performance: analytics SDK init does not block startup; payload size small.
- [ ] Privacy review: data sent matches privacy policy and store data-safety/nutrition labels.
**Tools/commands**: Firebase DebugView, GA4 Realtime/DebugView, Tag Assistant, Charles/mitmproxy/DevTools Network (filter `collect`, `/g/collect`), Segment debugger, Playwright `page.on('request')` to assert events, BigQuery export queries for GA4/Firebase.
**Pass criteria and thresholds**: 100% of tracking-plan events verified; 0 duplicates in tested flows; 0 PII in event payloads; no events before consent; revenue reconciles within tolerance (ideally exact) with backend.
**Typical bugs found**: duplicate `purchase`; event on click not success; missing currency; PII in screen name/URL; events before consent; test traffic in prod; user ID not reset on logout.
**Severity guide**: S1 PII leakage/pre-consent tracking (legal); S2 wrong revenue/conversion data; S3 missing non-critical events; S4 naming inconsistencies.
**AI agent feasibility and limits**: F for web network assertions; P for mobile (emulator DebugView possible); dashboard verification requires access.
**Safety**: use debug/test property; do not fire fake purchase events into production analytics; no real user identifiers.

## 155 Cache/search-index invalidation testing
**Goal**: Verify caches and derived indexes (Redis, CDN, HTTP cache, client cache, search index, materialized views) update or expire correctly and never serve stale or cross-user data.
**Preconditions**: Cache map (layers, keys, TTLs, invalidation triggers), CDN config, search index sync mechanism.
**Checks**
- [ ] List all cache layers: browser/HTTP cache, service worker, CDN/edge, reverse proxy, app memory, Redis, ORM/query cache, Next.js data/ISR cache, mobile local cache, search index, materialized views; document TTL and invalidation for each.
- [ ] Write-then-read: create/update/delete entity then read via list/detail/search/CDN; new state appears within defined staleness SLA; deletion removes from all layers.
- [ ] Invalidation on related changes: updating a product invalidates product lists, category pages, search, recommendations, counters.
- [ ] TTL expiry: wait/advance time past TTL; entry refreshes; no thundering herd (stampede) on expiry for hot keys (locking/jittered TTL).
- [ ] Cache key correctness: includes tenant, user (for personalized), locale, currency, role, query params, API version; verify user A response never served to user B (cache poisoning/leak) (see 146).
- [ ] HTTP headers: `Cache-Control` (private for authenticated, no-store for sensitive), `Vary` (Accept-Language, Authorization, Cookie), `ETag`/`If-None-Match` 304 works, `Last-Modified`; CDN honors; `Set-Cookie` responses not cached.
- [ ] CDN purge: purge by URL/tag/prefix works globally; hashed asset filenames for immutable caching (`max-age=31536000, immutable`); index.html not long-cached; time to propagate measured.
- [ ] Service worker/PWA caches versioned and cleared on update (see 152).
- [ ] Next.js: ISR `revalidate`, `revalidatePath/Tag` triggers on mutation; on-demand revalidation endpoint authenticated; stale-while-revalidate behavior; build-time static data stale after DB update.
- [ ] Search index sync: create/update/delete reflected within SLA; failure of indexing job retried; reindex full rebuild works without downtime (alias swap); mapping changes; index vs DB count parity check; permission changes (private/unpublished) remove from index (see 143).
- [ ] Event-driven invalidation: lost message (queue failure) does not cause permanent stale data; periodic reconciliation fixes.
- [ ] Race: write during cache fill leads to stale value stored (read-through race); verify using concurrent write/read; use versioning or delete-after-write pattern.
- [ ] Cache failure: Redis down -> app falls back to DB without outage; reconnect; no error storm; cache cold start load tested.
- [ ] Negative caching: 404/empty results cached briefly not forever; error responses not cached.
- [ ] Mobile local cache (SQLite/Hive/Isar/Firestore offline persistence): refresh-on-open, pull-to-refresh, stale indicator, cache cleared on logout, schema migration of cache DB (see 81).
- [ ] Feature flags/config caches refresh timing (see 116).
- [ ] Permission changes reflect immediately in cached authorization data (see 147).
- [ ] Price/stock correctness: cached price never used for checkout; server revalidates (see 136).
- [ ] Monitoring: hit ratio, evictions, memory, stale-serving counters.
**Tools/commands**: `curl -I` for headers (`Age`, `X-Cache`, `CF-Cache-Status`), `redis-cli` (`TTL`, `KEYS` only in test, `MONITOR`), Chrome DevTools Network "Disable cache", CDN purge APIs, Playwright two contexts, Elasticsearch `_count` vs DB `COUNT(*)`, k6 for stampede.
**Pass criteria and thresholds**: staleness never exceeds documented SLA; 0 cross-user cache responses; deleted/private items never served after invalidation; index parity 100% after reconciliation.
**Typical bugs found**: stale price/stock; user data cached at CDN; missing Vary; index not updated on delete; ISR never revalidated; cache not cleared on logout; old SW serving old JS.
**Severity guide**: S1 cross-user/tenant data from cache or stale price used in charge; S2 stale core data beyond SLA; S3 minor staleness; S4 cache header hygiene.
**AI agent feasibility and limits**: F for HTTP/API/index checks; real CDN edge propagation and multi-region need provider access.
**Safety**: do not `FLUSHALL` shared Redis; do not purge production CDN broadly; test purge on staging/non-prod paths.

## 156 Scheduled jobs/queues testing
**Goal**: Verify cron jobs, background workers, and queues execute on time, exactly as intended, idempotently, and fail loudly not silently.
**Preconditions**: Job inventory (name, schedule, owner, expected effect); queue system (BullMQ/Redis, Cloud Tasks, Pub/Sub, SQS, Cloud Functions scheduler, pg-boss); ability to trigger manually and control clock in test.
**Checks**
- [ ] Inventory every job with schedule, time zone, expected duration, idempotency, concurrency policy, retry policy, owner, alert.
- [ ] Trigger manually/at scheduled time in test env; verify exact effect on data and notifications.
- [ ] Schedule correctness: cron expression in intended TZ (UTC vs local), DST days (job not run twice/skipped; see 140), month-end/leap day rules, first-run after deploy.
- [ ] No overlap: if the previous run is still going, next run is skipped or queued per spec; distributed lock so only one instance runs (multi-instance/Kubernetes replicas/Cloud Run).
- [ ] Idempotency: run the same job twice for the same window -> no duplicate emails/charges/records.
- [ ] Retry: transient failure retries with exponential backoff and max attempts; permanent failure goes to dead-letter queue (DLQ); poison message does not block the queue; DLQ monitored, replayable.
- [ ] Atomicity: job crash mid-way leaves consistent state (transaction or resumable checkpoint); partial batch processing resumes from checkpoint.
- [ ] At-least-once delivery handled (duplicates), ordering not assumed unless FIFO/partition key; visibility timeout > job duration (SQS) or ack deadline (Pub/Sub) so messages are not redelivered while running.
- [ ] Timeouts: job duration limit (Cloud Functions/Run time limit, Lambda 15 min) vs data volume growth; chunking/pagination; memory.
- [ ] Load: large backlog (100k messages) drains within target; concurrency/rate-limit against downstream (SMS/email provider limits); backpressure.
- [ ] Failure visibility: job failure triggers alert; "job did not run" detected by heartbeat/dead-man's-switch (e.g. Healthchecks.io style) since silent no-run is the most common failure.
- [ ] Time-based business logic: reminders, expiry (OTP, orders, coupons, trials), auto-cancel, auto-release stock, subscription renewals, report generation, cleanup/retention purge (see 54); run with clock advanced or shortened intervals.
- [ ] Tenant context: job iterates tenants correctly, one tenant failure does not stop others, no cross-tenant data (see 146).
- [ ] Deploy behavior: in-flight jobs on deploy/shutdown drain gracefully (SIGTERM handling); jobs re-enqueued; version skew between producers and consumers (payload schema changes backward compatible).
- [ ] Payload validation and size limits; sensitive data not stored in queue payloads/logs.
- [ ] Priorities and fairness: urgent vs bulk jobs; starvation.
- [ ] Manual/admin controls: pause, retry, cancel, view status; permissions on those controls (see 153).
- [ ] Observability: per-job success/failure counts, duration, last success time, queue depth, age of oldest message (see 150).
- [ ] Notification jobs respect user preferences, quiet hours, time zone, unsubscribe, and dedupe (see 139, 157).
- [ ] Environment safety: staging scheduler does not send real emails/charges; schedulers disabled where intended; duplicate schedulers across envs not both active.
- [ ] Clock skew/NTP and `now()` source (DB vs app server) consistent.
- [ ] Recovery after outage: missed runs executed/skipped per policy (catch-up vs skip) without flood.
**Tools/commands**: BullMQ Board/bull-board, Cloud Scheduler console "force run", `crontab.guru` for expressions, `faketime`, Redis `LLEN`, Cloud Tasks/PubSub console and emulators, pg-boss, Playwright admin pages, k6/script for enqueue load.
**Pass criteria and thresholds**: every job proven to run at expected time (with evidence), be idempotent, retry and DLQ; failures alert within SLA; backlog drains within target; 0 duplicate side effects.
**Typical bugs found**: job runs on every instance; silently never runs after deploy; DST double-run; no DLQ so poison message blocks queue; visibility timeout shorter than job -> duplicates; reminders in wrong time zone; unbounded retries spamming SMS.
**Severity guide**: S1 duplicate charges/messages at scale or critical job (billing/expiry) not running; S2 retries/DLQ missing, silent failures; S3 delays within tolerance; S4 log gaps.
**AI agent feasibility and limits**: F in test env with manual triggers and fake clock; production schedule verification via logs read-only; real-time waiting can be long.
**Safety**: disable external side effects in test (mail/SMS/payment sandboxed); never trigger production jobs manually without approval; do not flush real queues.

### 156.A Time-gated and deferred behaviour on systems without a fake clock
- [ ] Inventory time-dependent rules (start/end dates, expiry, trials, caps resetting at UTC midnight, jobs at fixed hours, ads that start on a date). Mark each case `deferred` with `retry_after` (date/time and time zone) when the clock cannot be moved.
- [ ] Time travel (`faketime`, device clock, DB clock) only on local/staging you own; never change the clock of a shared or live system. Test the boundary on both sides (minute before, exact, minute after) in the product's own time zone and in UTC.
- [ ] Create a scheduled retest (task or calendar entry) per deferred date and list them in the report as "Not yet testable" with the date.
- [ ] Pass: every time rule either tested with a controlled clock or listed as deferred with a retest date.
**Safety**: no clock changes on shared systems; scheduled retests follow the same fences as the original run.


## 157 Legal/consent flows testing
**Goal**: Verify consent, privacy, terms, age gating, and data-subject-rights flows work as promised and are honored technically.
**Preconditions**: Legal requirements per market (GDPR/ePrivacy, UK GDPR, CCPA/CPRA, India DPDP Act, South Africa POPIA, COPPA, app store policies); privacy policy/terms texts; list of SDKs/cookies/trackers; counsel's requirements. This is functional verification, not legal advice (mark as inferred where legal interpretation needed).
**Checks**
- [ ] First-visit/first-launch: consent banner/dialog appears before non-essential cookies/trackers/SDKs fire; options equal prominence for Accept and Reject; no pre-ticked boxes; granular categories (analytics, marketing, personalization).
- [ ] Verify with network inspection that NO analytics/ads/pixel/identifier requests are made before consent and after rejection; essential-only cookies set (inspect Application > Cookies and Network).
- [ ] Consent persistence: stored with version/timestamp/choices; returning user not re-prompted unnecessarily; re-prompt when policy/vendor list changes or after expiry (e.g. 6-12 months guidance varies); withdraw as easily as given (settings entry always reachable).
- [ ] Withdrawal: toggling off stops data collection immediately, clears non-essential cookies/IDs, and informs integrated vendors (consent mode signals).
- [ ] Mobile: ATT prompt (iOS) timing and pre-prompt, behavior when denied (no IDFA), Android consent for ads ID, notification permission rationale, Google UMP SDK flow; privacy manifest/nutrition labels and Play Data safety match actual SDK behavior.
- [ ] Terms/privacy acceptance at sign-up: link works, versioned acceptance stored (user, version, timestamp, IP/device); cannot proceed without required acceptance; not bundled with marketing consent; re-acceptance on new versions blocks until accepted.
- [ ] Marketing consent: separate, optional, unticked; double opt-in where required; unsubscribe link works, one-click, honored within days; suppression list respected by all senders (see 139).
- [ ] Age gating: min age (13/16/18 by region), DOB check boundaries (exactly 18 today), parental consent flow for minors if offered, neutral age screen, no data collected before gating; app store age rating consistent.
- [ ] Data subject rights: access/export my data (completeness, format, delivery security), correction, deletion, restriction, portability; request authenticated; fulfilled within legal window (e.g. 30 days GDPR; verify) with tracking (see 33, 54).
- [ ] Account deletion in-app (required by Apple and Google Play for apps with account creation): reachable in app, deletes/anonymizes data across DB, files, search index, caches, analytics IDs, third-party processors (Stripe customer, email lists), backups per retention policy; confirmation email; login afterwards impossible; legally retained records (invoices) minimized and documented; re-registering with same email works.
- [ ] Retention: auto-purge jobs run on schedule for expired data (see 156); logs retention aligned.
- [ ] Do Not Sell/Share (CCPA/CPRA) link and Global Privacy Control (GPC) signal honored for web (inferred from CPRA regs; verify).
- [ ] Cookie banner technical: banner not blocking content for crawlers/CLS; works with keyboard and screen reader; translated; mobile viewport; CMP config per region (geo-targeting EU vs other).
- [ ] Policies: privacy policy lists processors, purposes, retention, contact/DPO, rights; matches actual data flows (cross-check SDK list vs policy); last-updated date; accessible from login, footer, settings, store listing.
- [ ] Cross-border transfers: data location/processor regions documented; SCCs where required (informational check).
- [ ] Payment/consumer law: pricing/tax display, subscription terms before purchase, auto-renewal disclosure and easy cancellation (Apple/Google/FTC rules), refund policy shown, receipts.
- [ ] Permissions disclosures: purpose strings (Info.plist) clear and truthful; prominent disclosure for background location/SMS/contacts per Play policy.
- [ ] Sensitive data: health/biometric/children's data special handling; biometric consent; location precision justification.
- [ ] Third-party content licensing, attribution notices (open-source licenses screen) (see 131), user-generated content reporting/blocking/moderation (required by app stores for UGC apps).
- [ ] Accessibility statement/legal (EAA/ADA/WCAG) if applicable (see 59).
- [ ] Audit evidence: consent logs exportable for regulators; logs of rights requests.
- [ ] Email/SMS regulations: TCPA/DLT (India) opt-in records, sender registration, quiet hours (see 138).
**Tools/commands**: browser DevTools Network/Application, Playwright route assertions (fail test if request to `google-analytics.com`/`facebook.com/tr` before consent), cookie scanners (CookieYes/Cookiebot scanner, `blacklight` by The Markup), `adb shell dumpsys`/Charles for mobile traffic, Apple App Privacy report (iOS Settings > Privacy > App Privacy Report), Play Console Data safety review, EDPB/ICO guidance for reference.
**Pass criteria and thresholds**: 0 non-essential requests before consent/after rejection; consent records stored 100%; deletion removes data from all listed stores within retention policy; DSAR export complete; store declarations match behavior.
**Typical bugs found**: tracking fires before consent; Reject button hidden/harder; consent not persisted/forgotten after update; account deletion only deactivates; deleted data remains in analytics/search/Stripe; privacy policy missing SDKs; ATT bypass; terms version not stored.
**Severity guide**: S1 tracking without consent at scale/no account deletion (store rejection + legal exposure)/minor data collection; S2 withdrawal ineffective, DSAR incomplete; S3 missing links/wording; S4 banner styling.
**AI agent feasibility and limits**: P: network and flow verification F; legal adequacy, jurisdictional interpretation, and policy text correctness require a lawyer/DPO. Agent reports technical evidence only; unverified legal claims labelled "inferred".
**Safety**: use synthetic/test accounts; do not submit real data subject requests; never delete real customer data; do not bypass consent/CAPTCHA; do not give legal advice.

---------------------------------------------------------------
# Coverage index
Functional: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
Process-level: 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120, 121
Specialized: 136, 137, 138, 139, 140, 141, 142, 143, 144, 145, 146, 147, 148, 149, 150, 151, 152, 153, 154, 155, 156, 157
Additions: 172 (in 03), 173 (in 04), 174 (in 02), 175, 176, 177 (in this file)
