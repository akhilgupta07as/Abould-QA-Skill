# Recurring bug patterns from Abould's past runs (code-review copy)

Copied from the abould-autotest skill, `references/08-run-lessons-and-patterns.md` parts B and C. Each item is a check to make while reading code and running tools, not a finding: confirm it on the real project, with evidence, through the verification gate. In a code review, treat items about running requests as "Partly reviewed: needs a hands-on test" unless a safe test environment exists. The review's own rules (no secrets printed, no found credential used against a live service, no writes to production) win over anything here; request-sending checks run only on local or staging.

## B. Bug patterns to hunt on every project

These repeated across projects. Each is a check, not a finding: confirm on the real project.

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
C2. Limiter declared but not wired: count 429 responses under a controlled, capped burst on staging (inside the target's rate limit, stop at the first 429 or 5xx); if none, flag.
C3. Dev, simulate, reset and test endpoints and pages on staging and production (read-only discovery: Swagger, route list, JS bundle strings; never invoke state-changing ones; on a shared staging only a throwaway tenant or an explicit go-ahead permits it).
C4. A second tenant (second company) and a role with no existing account (for example "General") for isolation and matrix tests.
C5. Cross-product suites (a hub plus several apps): seat and billing consistency across apps, SSO launch, role propagation after deactivation, sync both ways and no-backfill behaviour.
C6. Retest tracking: every finding keeps status (open, fixed per dev, confirmed fixed, product question) across runs.
C7. Scheduled-job tests with a controllable clock.
C8. Idempotency and double-submit on every create (real UI double click, and API within one second).
C9. Report arithmetic: all totals computed from the findings JSON by script.

C10. Static equivalents of newer checks: diff the client payloads against server validators (date formats, null vs empty string, missing confirm fields); diff requirements/handbook against the UI inventory; find bulk operations whose default scope is everyone (empty body sync, apply-to-all); look for success messages with no request in the handler; check CI files for unpinned actions, write-all permissions and `pull_request_target`. All are read-only checks on the code.

## D. Code-review checks for caching, pagination, loading states and smoothness (autotest types 178-181)

D1. Unbounded reads: `findMany`/`find()`/`SELECT *`/whole-collection `.get()` with no `take`/`LIMIT`; page size taken from the client with no maximum; `page`/`limit` not validated (0, negative, huge).
D2. List ordering with no unique tie-breaker (order by `createdAt` without `id`), so pages repeat or skip rows; offset paging on tables that change during paging; count query ignoring filters or tenant.
D3. Cache keys without user id, tenant id, role or locale (server cache, React Query/SWR keys, memoised selectors); personalised responses without `Cache-Control: private` or `no-store`; CDN rules caching `/api/*`.
D4. Missing cache invalidation after create, update, delete, logout, role change and language change; persisted stores (localStorage, Hive, SQLite, query cache) not cleared on logout; no TTL on user-specific Redis keys; no versioning of cached shapes across deploys.
D5. Data screens with no loading, empty or error state; spinner only where a skeleton of the final layout is expected; no timeout or retry; no abort of in-flight requests on navigation or filter change; submit buttons not disabled during the request.
D6. Rebuild storms: `setState` at the root, `build()` doing work, context or provider changes re-rendering whole trees, missing keys, `shrinkWrap` or non-lazy lists with many items, `Opacity`/`ClipRRect` per item.
D7. Heavy work on the UI thread: large JSON parsing, sorting, crypto or image processing on the main isolate/thread; synchronous disk or DB reads in startup; full-size images decoded for thumbnails.
D8. N+1 queries per row in list endpoints; fields returned but never shown; images not downscaled or lazy-loaded.
D9. Flutter and React Native lists and caches (autotest 178.M-181.M): `ListView(children:)`/`shrinkWrap`/`.map` in a `ScrollView` for long data; `onEndReached` or scroll-edge triggers with no in-flight guard; `keyExtractor`/item keys missing, index-based or duplicated; FlashList/recycled rows holding local state; React Query/SWR/Apollo/Riverpod/Bloc/Hive/MMKV caches not keyed by user and not cleared on logout (`queryClient.clear()`, `clearStore()`, `persistor.purge()`, `box.clear()`); `cached_network_image`/FastImage private images not evicted; `forceCache` or `fallbackToDestructiveMigration` on user data; `console.log` and heavy JSON parsing on the JS thread or main isolate.
