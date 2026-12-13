# Reference 04: API (38-45), Database (46-54), Code level (122-135)

Conventions. Verified = fetched this session (2026-12-13). Unfetched = from general knowledge, lower confidence. Findings policy: only findings with evidence (request/response, query plan, file:line, command output) reach developers as Confirmed; anything else is labelled Inferred and kept in a separate appendix, never scored. Redact secrets (keep first 4 chars). Severity scale used everywhere: Critical = exploitable now / data loss / money or privacy breach; High = likely user-visible failure or serious weakness; Medium = debt that will cause bugs; Low = style/nit. Downgrade one level for test-only or unreachable code.

Global safety (SKILL.md section 0 wins; 'without approval' wording below means a human decides, an agent never does it on production): all destructive DB and API write tests run against a local, staging or throwaway copy, never production. Mask tokens, connection strings and PII in logs and reports. Production-shaped data must be anonymised before it is copied.

Sources checked this session:
- Schemathesis checks reference: https://schemathesis.readthedocs.io/en/latest/reference/checks/
- Sonar quality gate (2026.2): https://docs.sonarsource.com/sonarqube-server/2026.2/quality-standards-administration/managing-quality-gates/introduction-to-quality-gates.md
- Stryker config defaults (stryker4s page): https://stryker-mutator.io/docs/stryker4s/configuration/
- Firestore billing: https://firebase.google.com/docs/firestore/pricing
- typescript-eslint configs: https://typescript-eslint.io/users/configs/
- Pact docs (not read in depth; search hits only): https://docs.pact.io/can_i_deploy , https://pact.io/pending
- OWASP API Top 10 2023 (redirected to https://api-security.owasp.org/editions/2023/en/0x11-t10/, not read; items cited from memory)

---

## 38 API functional testing

**Goal**: every endpoint does what its contract says for valid, invalid, unauthorised and edge inputs, with correct status codes and consistent error shapes.

**Preconditions**: running API on a test env with seeded data; OpenAPI/Postman spec or route list; test users for each role (at least two per role for ownership tests); base URL confirmed non-production.

**Checks**
- [ ] Enumerate all routes from spec AND from code/router; flag undocumented routes and documented-but-missing routes.
- [ ] Happy path per endpoint returns the documented status (200 read/update, 201 create with Location header, 204 delete with empty body).
- [ ] Unauthenticated request to every protected route returns 401; wrong-role returns 403; other user's object returns 403/404 (BOLA, OWASP API1:2023).
- [ ] Validation failure returns 400 or 422 (pick one, consistently) with field-level error detail; never 500.
- [ ] Not-found returns 404 with the standard error body, not an HTML page or empty 200.
- [ ] Error shape identical across all endpoints (same keys: code, message, details; ideally RFC 9457 problem+json); stack traces and SQL never leak.
- [ ] Wrong method returns 405 with Allow header; unknown route returns 404 JSON.
- [ ] Content-Type handling: wrong or missing Content-Type on POST returns 415 (not 500); response Content-Type matches body.
- [ ] Unknown fields in body: documented behaviour (rejected or ignored) and never mass-assigned (try role, isAdmin, price, userId, id).
- [ ] Null vs missing vs empty string vs 0 vs false are distinguished on create and PATCH; PATCH with null clears, missing leaves unchanged.
- [ ] Boundary values: max length, min/max numbers, negative, zero, huge integer (2^53), unicode, emoji, RTL, leading/trailing whitespace.
- [ ] Large payload (1 MB, 10 MB, over limit) returns 413 not a crash or timeout; deeply nested JSON handled.
- [ ] Malformed JSON returns 400; duplicate keys and trailing commas handled predictably.
- [ ] Idempotency: PUT and DELETE repeat safely; POST for payments/orders honours an Idempotency-Key (same key = same result, no double charge); concurrent identical POSTs create one record.
- [ ] Create-then-read round trip returns exactly the stored data; timestamps are ISO 8601 UTC; money fields are strings or integer minor units, never float.
- [ ] CORS: preflight OPTIONS works for allowed origin only; no wildcard with credentials.
- [ ] Response time sanity (p95 under agreed budget, e.g. 500 ms for simple reads) and no extra fields exposing internals (password hash, internal IDs, tokens).
- [ ] Headers: no Server/X-Powered-By version leak; cache headers sensible on authenticated data (no public caching).

**Tools/commands**: Postman/Newman (`newman run collection.json`), Bruno, REST Client, curl, `httpie`, pytest + requests/httpx, Supertest + Jest/Vitest (Node), Dart `test` + `http`; Schemathesis for spec-driven (see 41).

**Pass criteria and thresholds**: zero 5xx on any input in this suite; 100% of documented endpoints exercised with at least one positive and one negative case; error shape uniform on 100% of error responses.

**Typical bugs found**: 500 on null/missing field; 200 with error body; inconsistent 400 vs 422; mass assignment; stack trace in response; IDOR on GET /orders/:id; missing 404 vs 403 distinction; double POST creating duplicates; float prices.

**Severity guide**: Critical = auth bypass, BOLA, mass assignment of role, double charge. High = 5xx on ordinary input, data leak in error. Medium = inconsistent codes/shapes. Low = missing Location header, cosmetic naming.

**AI agent feasibility and limits**: F for generating and running cases from a spec or code. P for business-rule correctness (needs requirements). Cannot judge what the "right" status should be when the spec is silent; label Inferred.

**Safety**: use test accounts; do not run write/delete suites against production; throttle to avoid triggering real emails/SMS/payments (use sandbox keys).

---

## 39 API schema/contract testing

**Goal**: implementation, OpenAPI spec and real responses agree exactly.

**Preconditions**: OpenAPI 3.x (or GraphQL/protobuf schema) file that is current; spec valid; running API.

**Checks**
- [ ] Spec lints clean (`spectral lint openapi.yaml`, `redocly lint`) with no errors; operationIds unique; every response has a schema.
- [ ] Every response in a live run validates against the schema for its status code (Schemathesis `response_schema_conformance`, verified default-on).
- [ ] Documented status codes cover reality: undocumented status code is flagged (`status_code_conformance`).
- [ ] Content-Type of responses matches spec (`content_type_conformance`); response headers declared are present (`response_headers_conformance`).
- [ ] Required vs optional vs nullable matches behaviour (field documented required but sometimes absent = bug; `nullable` / `type: [string, "null"]` correct for the OpenAPI version).
- [ ] Enums: server never returns a value outside the enum; unknown enum on input rejected.
- [ ] Formats enforced: date-time, uuid, email, int32 vs int64 ranges, min/max, pattern.
- [ ] `additionalProperties` decision explicit; extra response fields flagged if spec is closed.
- [ ] Error schema documented for 4xx/5xx and matches live errors.
- [ ] Auth schemes in spec match enforced behaviour (documented-secured route actually rejects anonymous: `ignored_auth`, verified default-on).
- [ ] Spec-vs-code drift check in CI (generate spec from code and diff, or run schema tests on every PR).
- [ ] Examples in spec are valid against their own schemas.

**Tools/commands**: Schemathesis (`st run openapi.yaml --url http://localhost:3000`), Spectral, Redocly CLI, Dredd (older), openapi-diff, Prism mock, zod-to-openapi / FastAPI / NestJS swagger generation, `buf` for protobuf.

**Pass criteria and thresholds**: 0 schema conformance failures; 0 undocumented status codes; spec lint 0 errors.

**Typical bugs found**: spec says integer, API returns string; nullable field not marked; missing 401/404 in spec; dates in two formats; enum drift after adding a value; spec written once and never updated.

**Severity guide**: High = client-breaking type mismatch on a core endpoint (generated clients crash). Medium = undocumented codes/fields. Low = missing examples/descriptions.

**AI agent feasibility and limits**: F. Limit: if no spec exists the agent can infer one from code, but then it tests code against itself; label such results Inferred.

**Safety**: Schemathesis sends many writes; point it at a throwaway env and use `--include-method GET` first.

---

### 39.A Client payload versus server schema diff
- [ ] For each form/screen that writes data, capture what the client really sends (browser network tab or `grep` of the client code for `fetch/axios/dio/http` calls) and compare with the server validator (OpenAPI, zod/Joi/class-validator, Prisma schema, DTOs): field names, types, date formats (DD-MM-YYYY vs ISO), empty string vs null, missing confirm fields, enum values, decimal separators, max lengths.
- [ ] Script it: extract client payload samples to JSON and validate against the OpenAPI/JSON Schema (`ajv validate -s schema.json -d sample.json` (unverified)); every rejected sample is a candidate defect (the real screen cannot save).
- [ ] Reverse direction: server responses against the client models (null where the client expects a string, renamed field, number as string).
- [ ] Pass: all UI-generated payloads validate; documented exceptions only.
**Safety**: static diff plus staging/local requests with test data, one request per screen, tagged records.


## 40 Consumer-driven contract testing

**Goal**: providers do not break the exact fields and behaviours that real consumers (mobile app versions, web front end, partner services) rely on.

**Preconditions**: at least one consumer and one provider under your control; a Pact Broker/PactFlow or equivalent; CI for both.

**Checks**
- [ ] Each consumer (Flutter app, web app, partner) publishes a pact containing only what it actually uses.
- [ ] Provider verification runs in provider CI against every published pact version for deployed consumer versions (including the oldest supported app version).
- [ ] Provider states are implemented for every interaction (seed deterministic data per state; no shared mutable state).
- [ ] `can-i-deploy` gates both consumer and provider deployment (https://docs.pact.io/can_i_deploy).
- [ ] Pending/WIP pacts enabled so a new consumer expectation does not break the provider build before it is reviewed (https://pact.io/pending).
- [ ] Matchers are type/regex based, not exact values, for ids, timestamps, and generated data.
- [ ] Contracts cover error responses the consumer handles (401, 404, 422), not only 200.
- [ ] Contract version tagged with branch and environment (`record-deployment`); consumer version selectors include `deployedOrReleased`.
- [ ] Message pacts for async events/webhooks if used.
- [ ] If no broker: fall back to OpenAPI diff plus recorded-fixture tests of the consumer (state as weaker alternative).

**Tools/commands**: Pact (JS/Dart `pact_dart`/JVM/Python), Pact Broker CLI (`pact-broker can-i-deploy --pacticipant X --version Y --to-environment production`), PactFlow bi-directional contracts (OpenAPI + consumer mocks), Spring Cloud Contract.

**Pass criteria and thresholds**: 100% of consumer interactions verified; `can-i-deploy` green before release.

**Typical bugs found**: provider renamed or removed a field an old app version needs; provider state missing so verification passes vacuously; contracts that assert whole responses (brittle); consumer pacts never published.

**Severity guide**: Critical/High = broken contract for a deployed consumer version. Medium = missing provider states. Low = over-strict matchers.

**AI agent feasibility and limits**: P. Can write pact tests from client code and run verification, but requires broker and CI access; for small agency projects with one backend, usually degrade to type-checked clients plus OpenAPI diff and say so. Unfetched details: broker flags above are from memory.

**Safety**: provider verification should use a test DB with state setup; never point verification at production.

---

## 41 API fuzzing / property-based testing

**Goal**: find crashes, 5xx, leaks and schema violations with generated and mutated inputs beyond hand-written cases.

**Preconditions**: spec or Postman collection; isolated env with rate limits relaxed; valid auth token(s); logs/monitoring visible to correlate 5xx.

**Checks**
- [ ] Run Schemathesis in all modes (positive and negative data); `not_a_server_error` must be 0 (verified default).
- [ ] `negative_data_rejection`: invalid inputs are rejected with 4xx, not accepted (verified).
- [ ] `positive_data_acceptance`: valid inputs per schema are not rejected (verified).
- [ ] `missing_required_header`, `unsupported_method` (405), `allow_header_conformance` pass (verified, coverage phase).
- [ ] Stateful run with links: `use_after_free` (deleted resource still readable) and `ensure_resource_availability` (created resource returns 404) (verified; need links/stateful).
- [ ] Authorization: `ignored_auth`, and `object_level_authorization` with at least two peers configured (verified).
- [ ] Fuzz string fields with injection corpora (SQL, NoSQL `$ne`, template, path traversal, SSRF URLs, CRLF) and check for 5xx or reflected payloads.
- [ ] Fuzz numerics (NaN as string, -0, 1e309, int overflow), arrays (empty, 10k elements), nested depth, huge strings (1 MB), invalid UTF-8, null bytes.
- [ ] Mass assignment fuzz: add every known model field to each write body.
- [ ] Check server stays up after fuzzing (no crash loop, no memory growth, no hung connections).
- [ ] Replay each failure with the printed curl; minimise; dedupe by root cause.
- [ ] Set a seed and record it so the failure is reproducible (`--seed`).
- [ ] `max_response_time` enabled with a budget to find ReDoS/slow-path inputs (off by default, verified).

**Tools/commands**: `st run spec --checks all --max-examples 200 --workers 4 --seed 1 --report junit`; RESTler, EvoMaster, Dredd; Hypothesis (python), fast-check (JS), ffuf for route/param fuzzing; OWASP ZAP API scan (`zap-api-scan.py -t spec -f openapi`).

**Pass criteria and thresholds**: 0 server errors and 0 crashes across at least 1000 generated cases per operation (policy); every failure reproduced with seed.

**Typical bugs found**: 500 on unicode/emoji or oversized ints; unhandled JSON parse; Prisma error leaking (P2002 not mapped to 409); ReDoS; accepted invalid data (negative quantity); deleted resource still readable.

**Severity guide**: Critical = injection or auth bypass confirmed. High = 5xx reachable by unauthenticated user, crash/DoS. Medium = 5xx for authenticated odd input. Low = accepted invalid data with no impact.

**AI agent feasibility and limits**: F for running and triaging. Limits: false positives when spec is wrong (check spec first); cannot know whether accepted-invalid data is truly a bug without requirements, label Inferred.

**Safety**: fuzzing writes garbage; use throwaway DB; disable outbound email/SMS/payment hooks; keep request rate low on shared envs.

---

## 42 API versioning / backward compatibility

**Goal**: new backend releases do not break older clients, especially installed mobile app versions that cannot be force-updated instantly.

**Preconditions**: list of supported client versions with their specs/pacts or recorded requests; ability to diff spec between releases; staging with new backend.

**Checks**
- [ ] Diff old vs new OpenAPI (oasdiff/openapi-diff) and review every breaking change.
- [ ] No removed fields, renamed fields, type changes, narrowed enums, newly required request fields, or tighter validation on existing endpoints without a version bump.
- [ ] Added response enum values are tolerated by oldest client (does the Flutter model crash on unknown enum? test it).
- [ ] Replay recorded requests from oldest supported app version against the new backend; compare responses.
- [ ] Version scheme consistent (URL /v1, header, or date-based); old version still served for the documented deprecation window.
- [ ] Deprecation signalled (`Deprecation`, `Sunset` headers, release notes) with a date.
- [ ] Default values for new fields so old clients that omit them still work; old clients that send removed fields do not error.
- [ ] Force-update / minimum-version endpoint works and returns a clear contract.
- [ ] DB migrations are expand-contract (add nullable, backfill, switch, drop later) so old and new servers run simultaneously during rolling deploy.
- [ ] Webhook payload versions stable for subscribers.

**Tools/commands**: `oasdiff breaking old.yaml new.yaml`, openapi-diff, Optic, Pact `can-i-deploy`, recorded HAR replay (Newman), Firebase Remote Config min-version.

**Pass criteria and thresholds**: 0 undeclared breaking changes; oldest supported client passes its smoke journey on new backend.

**Typical bugs found**: field renamed camelCase to snake_case; enum added and old app crashes on parse; required field added to POST; old app version 500s; column dropped before clients updated.

**Severity guide**: Critical = old app unusable (login/payments). High = a feature broken for an older version. Medium = deprecations without notice. Low = missing Sunset header.

**AI agent feasibility and limits**: P-F. Diffing is automatic; running old app binaries needs devices/emulators; client behaviour on unknown enum needs reading client code (inferred unless run).

**Safety**: replay only against staging; strip auth tokens from recorded traffic before storing.

---

## 43 Pagination / filter / sort testing

**Goal**: list endpoints return complete, stable, correctly ordered, correctly bounded results.

**Preconditions**: dataset larger than several pages, including duplicates in sort keys, nulls, and records inserted/deleted mid-iteration.

**Checks**
- [ ] First page, middle page, last page, and past-last page (empty list, not 404/500) behave per contract.
- [ ] Off-by-one: page 1 vs 0 base documented; `limit=N` returns exactly N when more exist; union of all pages equals full set with no duplicates and no gaps.
- [ ] `limit=0`, negative, non-numeric, huge (`limit=100000`) -> clamped to documented max or 400; never unbounded.
- [ ] Total count correct and consistent with filtered set; count not computed with a slow full scan on huge tables.
- [ ] Sort determinism: sort by non-unique column adds a unique tiebreaker (id); repeating the same request returns identical order.
- [ ] Sort direction asc/desc correct; null ordering documented (nulls first/last); case-insensitive vs binary collation; numeric sort not lexicographic ("10" before "2").
- [ ] Invalid sort field returns 400, not 500 and not silently ignored; sort field whitelist prevents injection (`sort=password`).
- [ ] Cursor/keyset pagination stable under inserts and deletes during iteration (no skipped or repeated rows); cursor opaque and tamper-safe; expired/garbage cursor returns 400.
- [ ] Offset pagination on large offsets timing (offset 100000) and its drift warning noted.
- [ ] Filters: each filter alone, combined (AND semantics documented), empty result, unknown filter param (rejected or ignored, documented), multi-value, range inclusive/exclusive bounds, date filters in timezone terms (UTC day boundaries).
- [ ] Text search: case, accents, special characters (`%`, `_`, `\`, quotes) escaped; empty string; very long.
- [ ] Authorisation applies to lists: user sees only own/tenant rows including in counts and filter facets.
- [ ] Link/next headers or `nextCursor` null on last page; `hasMore` accurate.
- [ ] Soft-deleted rows excluded by default.
- [ ] Performance: each filter+sort combination uses an index (see 50).

**Tools/commands**: Newman/pytest loops walking all pages and asserting set equality; Schemathesis; EXPLAIN; for Firestore `startAfter` cursors with `orderBy` plus `__name__` tiebreak.

**Pass criteria and thresholds**: union of pages == full set exactly (0 dup, 0 missing) on static data; deterministic ordering over 3 repeated calls; max limit enforced.

**Typical bugs found**: duplicate/missing item on page boundary due to non-unique sort; page=0 crash; unbounded limit DoS; count ignores filter; sort by string "10" < "2"; soft-deleted rows appear; tenant leakage in counts.

**Severity guide**: High = unbounded limit on large table, tenant leak. Medium = missing/duplicated rows, wrong count. Low = null ordering undocumented.

**AI agent feasibility and limits**: F. Needs seeded larger dataset; concurrency-drift test needs a scripted inserter.

**Safety**: seed volumes only in test DB.

---

## 44 API rate-limit / quota testing

**Goal**: limits exist where needed (login, OTP, signup, search, expensive endpoints), are enforced per correct key, and fail safely.

**Preconditions**: documented limits (or proposal); test env with same limiter config as production; Redis/limiter reachable.

**Checks**
- [ ] Burst above the limit returns 429 (not 500/timeouts) with `Retry-After` and, if used, `RateLimit-*` headers.
- [ ] Limit resets after window; counters not stuck.
- [ ] Limit keyed correctly: per user/API key/IP as designed; bypass attempts (changing `X-Forwarded-For`, new session, case variants of email, trailing path slash, different HTTP method) do not reset it. Trust-proxy configured right.
- [ ] Auth endpoints (login, OTP request/verify, password reset) have strict limits and per-account lockout/backoff (OWASP API4 unrestricted resource consumption and API6 sensitive flows).
- [ ] OTP/SMS endpoint limited per phone, per IP, per day to prevent SMS pumping cost abuse; same for email sends.
- [ ] Expensive endpoints (export, search, AI calls, file upload) have lower limits, size caps and timeouts.
- [ ] Quota (monthly/plan) enforced exactly at the boundary (N allowed, N+1 rejected); concurrent requests cannot exceed quota (race).
- [ ] 429 body uses standard error shape; client app handles 429 with backoff, not retry storm.
- [ ] Limiter backend failure mode: fail-open vs fail-closed is deliberate and documented.
- [ ] Rate limit does not apply to health checks and does not lock out legitimate users behind shared NAT.
- [ ] Pagination `limit` caps and GraphQL depth/complexity limits exist.
- [ ] Webhook endpoints limited or queued.

**Tools/commands**: k6, autocannon (`autocannon -c 10 -d 3 http://127.0.0.1:PORT/path` ran OK [tested in sandbox 2026-12-13]), vegeta, `hey`, Locust; Burp Intruder/ffuf on staging; `express-rate-limit` / `rate-limiter-flexible` config review; cloud WAF rules.

**Pass criteria and thresholds**: first N+1 request in window returns 429 100% of the time; no bypass via header spoofing; login limit no looser than agreed (e.g. 5-10 attempts/min/account, policy).

**Typical bugs found**: limiter keyed on spoofable X-Forwarded-For; no limit on OTP send; limit per instance not shared across instances; counter race lets 2x through; 500 when Redis down.

**Severity guide**: Critical/High = unlimited OTP/SMS or login brute force (cost and account takeover). Medium = missing limits on expensive reads. Low = missing Retry-After.

**AI agent feasibility and limits**: F for burst tests; P for cost-abuse judgement. Do not run against real SMS gateways.

**Safety**: run only on staging with sandbox SMS/email providers; never hammer production or third-party APIs; keep load modest.

---

## 45 Webhook testing

**Goal**: inbound webhooks (Stripe, Razorpay, Twilio, etc.) are authenticated, idempotent, order-tolerant and durable; outbound webhooks are signed, retried and replay-safe.

**Preconditions**: provider sandbox/test mode and its CLI (e.g. `stripe listen`); public tunnel or staging URL; webhook secret in env (masked).

**Checks**
- [ ] Signature verification uses the raw body (not re-serialised JSON) and constant-time compare; invalid or missing signature returns 400/401 and has no side effects.
- [ ] Timestamp tolerance window enforced; old signed payload replayed is rejected.
- [ ] Idempotency: same event id delivered twice produces one effect (store processed event ids with unique constraint).
- [ ] Out-of-order delivery: `updated` before `created`, or `paid` before `order created`, handled without error or corruption.
- [ ] Handler returns 2xx fast (< a few seconds); heavy work queued; provider timeout does not trigger duplicate processing.
- [ ] Handler failure returns non-2xx so provider retries; verify retry/backoff behaviour and eventual consistency; poison messages go to a dead-letter queue/alert.
- [ ] Unknown event types ignored with 2xx (not 500) so provider does not disable the endpoint.
- [ ] Payload validated by schema; unexpected/missing fields do not crash.
- [ ] Endpoint not guessable and not behind login/CSRF/cookie middleware; excluded from body parsers that break raw body.
- [ ] Wrong environment secrets: test-mode events rejected in production and vice versa.
- [ ] Outbound webhooks: HMAC signature, event id, timestamp, retry with exponential backoff, delivery log, secret rotation, SSRF protection on customer URLs (block private IP ranges).
- [ ] Reconciliation job exists to catch missed webhooks (poll provider, compare, fix).
- [ ] Logs do not record secrets or full card/PII payloads.

**Tools/commands**: Stripe CLI `stripe trigger payment_intent.succeeded`, `stripe events resend`; ngrok/cloudflared; webhook.site; Postman; Hookdeck; curl with computed HMAC.

**Pass criteria and thresholds**: 100% of replayed/duplicate events yield exactly one side effect; invalid signatures 100% rejected.

**Typical bugs found**: signature check on parsed JSON fails or is skipped; no dedupe so double credit; 500 on unknown event; slow handler causes retries; test webhook secret in production.

**Severity guide**: Critical = unauthenticated webhook can mark orders paid or grant credit. High = duplicate processing, lost events. Medium = no reconciliation. Low = verbose logs.

**AI agent feasibility and limits**: P-F with provider sandbox access; cannot test real-money flows (stay in test mode).

**Safety**: test-mode keys only; never replay production events into production; mask secrets.

---

## 46 Database schema / migration testing

**Goal**: migrations apply cleanly forward (and back where supported), safely under production-sized data, with minimal locking.

**Preconditions**: migration files committed (Prisma `prisma/migrations`, Knex, Flyway, etc.); throwaway DB (Docker Postgres) restored from anonymised production-shaped data; same DB major version as production.

**Checks**
- [ ] Fresh database: all migrations apply from zero and schema equals the ORM schema (`prisma migrate diff --from-migrations ... --to-schema-datamodel ...` (Prisma <=6; Prisma 7 uses `--from-schema`/`--to-schema` and no `--shadow-database-url`, see https://www.prisma.io/docs/orm/reference/prisma-cli-reference) is empty; no drift).
- [ ] Production-shaped copy: migrate up from the current production schema state; record duration.
- [ ] Down/rollback (or documented forward-fix plan): run down migration, then up again; data survives.
- [ ] Lock analysis: ALTER TABLE operations that take ACCESS EXCLUSIVE locks or rewrite the table on large tables (add column with volatile default on old Postgres, change type, add NOT NULL without default, non-concurrent `CREATE INDEX`) are flagged; use `CREATE INDEX CONCURRENTLY`, `ADD CONSTRAINT ... NOT VALID` then `VALIDATE`.
- [ ] Set `lock_timeout`/`statement_timeout` in migrations; verify migration fails fast rather than blocking traffic.
- [ ] Expand-contract pattern for renames and drops: old app version still works against new schema (see 42).
- [ ] Prisma: `migrate status` clean; `migrate deploy` (not `migrate dev` or `db push`) used in deploy; no edited-after-applied migration (checksum mismatch).
- [ ] Destructive statements (DROP COLUMN/TABLE, type narrowing, TRUNCATE) require explicit review and backup confirmation.
- [ ] Defaults and NOT NULL backfill correct for existing rows; backfill done in batches not one huge UPDATE.
- [ ] Migration is idempotent or guarded (`IF NOT EXISTS`) where the tool requires; re-running does not corrupt.
- [ ] Enum changes, extension creation, and permissions (roles, grants, RLS) included in migrations, not applied by hand.
- [ ] Firestore/NoSQL: schema evolution handled by code with versioned documents and tolerant readers; backfill script tested on emulator.
- [ ] Two app versions run against new schema simultaneously during rolling deploy.

**Tools/commands**: `prisma migrate diff`, `prisma migrate status`, `prisma validate`; `pg_dump --schema-only` diff; Flyway/Liquibase validate; `squawk` (Postgres migration linter), `strong_migrations` (Rails), `pgroll`; Docker `postgres:<prod version>`; `psql \timing`; `pg_locks` monitoring during run.

**Pass criteria and thresholds**: 0 drift; migration time on production-shaped data within maintenance budget (policy: no lock held > a few seconds on hot tables); rollback/forward-fix verified.

**Typical bugs found**: NOT NULL added without default fails on existing rows; index build blocks writes; type change rewrites 50M-row table; migration edited after being applied; `db push` in deploy script wipes data; enum value removal breaks old app.

**Severity guide**: Critical = data loss, long production lock/outage. High = migration fails mid-way leaving partial state. Medium = drift, no rollback plan. Low = naming inconsistency.

**AI agent feasibility and limits**: F on local Docker DB; cannot know production data volume unless provided (label timings Inferred if the copy is small).

**Safety**: run only on throwaway/local copy; never `prisma migrate reset`, `db push --accept-data-loss`, or DROP on a shared DB; anonymise data copy.

---

## 47 Database integrity / constraint testing

**Goal**: the database itself prevents invalid state; existing data already satisfies the rules.

**Preconditions**: read access to a copy of data; schema (DDL) available.

**Checks**
- [ ] Every table has a primary key; types sensible (uuid/bigint vs int overflow risk).
- [ ] Foreign keys exist for every relationship; orphan query returns 0 (`LEFT JOIN ... WHERE parent.id IS NULL`).
- [ ] ON DELETE behaviour deliberate for each FK (CASCADE vs RESTRICT vs SET NULL) and tested by deleting a parent in a copy.
- [ ] UNIQUE constraints on natural keys (email case-insensitive via citext or lower() index, phone, external ids, order number); duplicate-insert test returns constraint error mapped to 409.
- [ ] NOT NULL on required columns; CHECK constraints for ranges (quantity > 0, price >= 0, status in set, end >= start).
- [ ] Money stored as `numeric(p,s)`/decimal or integer minor units, never float/double; currency code stored with amount.
- [ ] Timestamps are `timestamptz` (UTC), with created_at/updated_at; no text dates.
- [ ] Existing data audit: nulls in supposedly required fields, duplicates in unique-intended fields, out-of-range values, trailing whitespace/case variants, invalid enum strings.
- [ ] Soft vs hard delete: soft-deleted rows excluded by queries and by unique constraints (partial unique index `WHERE deleted_at IS NULL`).
- [ ] Derived/denormalised counters and totals equal recomputed values (order total = sum of lines; balance = sum of ledger).
- [ ] App-level validation mirrors DB constraints; DB error codes mapped to 4xx not 500.
- [ ] Multi-tenant: tenant_id on every tenant table and in composite FKs/unique keys; row-level security if used.
- [ ] Character set/collation consistent; emoji and non-Latin text round-trip.
- [ ] Sensitive columns (tokens, PII) encrypted/hashed as designed; passwords hashed with bcrypt/argon2.

**Tools/commands**: SQL audit scripts; `pg_constraint` / `information_schema` queries; Prisma `prisma validate`; schemaspy, `pgTAP`; Great Expectations/dbt tests for data audits; Firestore: custom audit script with Admin SDK on a copy/export.

**Pass criteria and thresholds**: 0 orphans, 0 duplicate violations, 0 float money columns, 0 tables without PK.

**Typical bugs found**: missing FK so orphans accumulate; float price rounding errors; duplicate emails differing by case; counters drift; cascade deletes wiping financial records; timestamps without timezone.

**Severity guide**: Critical = financial data in float or ledger imbalance, cascade deletes audit/financial rows. High = orphans/duplicates affecting users. Medium = missing CHECKs. Low = naming.

**AI agent feasibility and limits**: F for audits with read access. Never write fixes to a shared DB.

**Safety**: read-only role for audits; mask PII in outputs.

---

## 48 Database transaction / isolation testing

**Goal**: concurrent operations cannot corrupt data (double spend, oversell, lost update, deadlock).

**Preconditions**: test DB at production isolation level (Postgres default READ COMMITTED); ability to run parallel clients; code paths known for payments, inventory, wallet, bookings, counters.

**Checks**
- [ ] Multi-statement writes that must succeed together are in one transaction (`prisma.$transaction`, `BEGIN/COMMIT`); failure midway rolls back everything (inject error after step 1).
- [ ] Lost update: two concurrent read-modify-write on the same row (balance, stock, counter) -> final value correct; use atomic `UPDATE ... SET x = x - 1`, `SELECT ... FOR UPDATE`, optimistic version column, or SERIALIZABLE with retry.
- [ ] Oversell/double-spend: 50 parallel purchases of the last item or last wallet balance -> exactly one succeeds.
- [ ] Unique-claim races (username, coupon redemption, seat booking, OTP use) enforced by unique constraint, not check-then-insert.
- [ ] Idempotency key unique constraint makes retried payment POST safe.
- [ ] Deadlock: opposing lock-order scenario; app retries on deadlock/serialization failure (SQLSTATE 40001/40P01) with bounded backoff.
- [ ] Transactions are short: no network calls (payment gateway, email) inside an open DB transaction; no long idle-in-transaction.
- [ ] Isolation anomalies known for the chosen level (non-repeatable read, phantom, write skew) considered for reports and invariants (e.g. "at least one admin remains").
- [ ] Connection pool exhaustion behaviour: timeout error returns 503/retry, not hang; pool size vs DB max_connections vs serverless instances.
- [ ] Firestore: use transactions/`FieldValue.increment` for counters; transaction retried on contention; do not assume a fixed per-document write rate: the official best-practices page says the maximum rate for a single document "depends highly on the workload" (write rate, contention, number of affected indexes) and warns of contention, higher latency or errors at high rates; the old "1 write/sec" figure is not on the current page, so treat it as a conservative rule of thumb only (https://firebase.google.com/docs/firestore/best-practices) [V]. Other verified limits (https://firebase.google.com/docs/firestore/quotas): document 1 MiB; field value 1 MiB - 89 bytes; 40,000 index entries per document; index entry 7.5 KiB; sum of a document's index entries 8 MiB; indexed field value truncated at 1,500 bytes; field name 1,500 bytes; request 10 MiB; transaction 270 s (60 s idle); composite indexes 200 without billing / 1,000 with billing; no fixed writes-per-batch cap is stated on https://firebase.google.com/docs/firestore/manage-data/transactions (large batches can hit the 10 MiB request/transaction size limit); queries: `in` and `array-contains-any` up to 30 values, `not-in` up to 10, OR queries up to 30 disjunctions (Standard edition, https://firebase.google.com/docs/firestore/query-data/queries) [V]. Sequential index values (e.g. timestamps) in collections: 500 writes/s guidance on the best-practices page [V].
- [ ] Outbox pattern or equivalent for "DB write plus event/webhook" so they cannot diverge.
- [ ] Background job double-run: two workers picking same job -> `FOR UPDATE SKIP LOCKED` or lease.

**Tools/commands**: parallel scripts (k6, `pgbench -f`, Node `Promise.all`, pytest-xdist/threads); `pg_stat_activity`, `pg_locks`; `SET TRANSACTION ISOLATION LEVEL`; Jepsen-style invariants checkers; Firestore emulator.

**Pass criteria and thresholds**: invariant (sum of money, stock >= 0, unique claim) holds across at least 1000 concurrent trials; 0 deadlocks unhandled.

**Typical bugs found**: read-then-write balance races; stock negative; two coupons redeemed; payment call inside transaction holding locks; no retry on serialization failure.

**Severity guide**: Critical = money/stock invariant violations. High = duplicate bookings/claims. Medium = unretried deadlocks. Low = long transactions without contention.

**AI agent feasibility and limits**: P-F. Can script races and observe; non-deterministic, so run many iterations and label single failures Inferred until reproduced.

**Safety**: local/throwaway DB only; races can leave inconsistent data.

---

## 49 Data migration / ETL testing

**Goal**: data moved between systems (old DB to new, Firestore to Postgres, CSV import, FlutterFlow/Firebase backends) arrives complete, correct and reconcilable.

**Preconditions**: source snapshot, mapping document, target schema, throwaway target; anonymised sample plus full-size dry-run.

**Checks**
- [ ] Row/document counts per entity: source vs target, with explained differences (filtered/deleted).
- [ ] Checksums or hash of key columns per entity/batch match; sum of money columns equal to the cent.
- [ ] Field-by-field mapping verified on a random sample (at least 100 per entity) plus edge records (nulls, max length, unicode, oldest/newest).
- [ ] Data type conversions: dates/timezones (Firestore Timestamp to timestamptz), numbers (float to decimal), booleans as strings, enums, arrays/maps flattened.
- [ ] Referential integrity after load: 0 orphans; ID mapping table (old id -> new id) complete and one-to-one.
- [ ] Idempotent/re-runnable: running twice does not duplicate; resumable after a mid-run failure.
- [ ] Dirty data handling: invalid rows quarantined with a reason file, not silently dropped or coerced.
- [ ] Encoding: UTF-8 round trip, CSV delimiters/quotes/newlines, BOM, Excel date artefacts, leading zeros in phone/ZIP.
- [ ] Users/auth migration: password hashes or re-auth plan, email verified flags, duplicate accounts merged deliberately.
- [ ] Files/media references and storage URLs valid after migration (HEAD requests succeed).
- [ ] Performance: throughput and total time estimated from full-size dry run; batch sizes; source read cost (Firestore reads are billed).
- [ ] Cutover plan: freeze/delta sync, final reconciliation, rollback path, post-migration app smoke test.
- [ ] Sequences/auto-increment reset past max id after load.

**Tools/commands**: SQL count/checksum queries (`md5(string_agg(...))`), `pg_dump`/`COPY`, `csvkit`, pandas/DuckDB for diffs, Great Expectations/dbt tests, Firebase Admin SDK exports, `gcloud firestore export`, `datafold diff` style tools.

**Pass criteria and thresholds**: 100% count reconciliation (differences explained one by one); 0 monetary mismatch; 0 orphans; sample mismatch rate 0.

**Typical bugs found**: timezone shift by hours; truncated strings; float rounding; lost nested arrays; duplicated rows on rerun; ID mappings off; sequences not advanced so inserts fail.

**Severity guide**: Critical = money/user data lost or wrong. High = missing records, broken references. Medium = formatting changes. Low = ordering/whitespace.

**AI agent feasibility and limits**: F for reconciliation scripting; P overall since mapping intent needs the owner. Cannot know which dropped rows were intentional.

**Safety**: never write to production target during testing; use read-only source credentials; mask PII in samples.

---

## 50 Index / slow-query testing

**Goal**: queries meet latency budgets at production data volume and the schema has the right (and no useless) indexes.

**Preconditions**: DB copy with production-scale row counts and realistic distribution (statistics up to date: `ANALYZE`); list of hot queries (ORM logs, `pg_stat_statements`).

**Checks**
- [ ] Capture top queries by total time and by calls (`pg_stat_statements`; Prisma query logging; Firestore usage dashboard).
- [ ] `EXPLAIN (ANALYZE, BUFFERS)` each hot query on production-sized data: no Seq Scan on large tables for selective filters; no huge rows removed by filter; estimated vs actual rows within ~10x.
- [ ] Every foreign key column used in joins/filters has an index (Postgres does not auto-index FKs).
- [ ] Composite index column order matches equality-first then range/sort; covers WHERE + ORDER BY + LIMIT to avoid sort.
- [ ] N+1 detection: request count per endpoint vs rows returned; ORM `include`/join or batched `IN` used (Prisma loop calling `findUnique` = N+1).
- [ ] Unbounded queries: every list query has LIMIT; no `SELECT *` of wide/blob columns in lists.
- [ ] Pagination uses keyset on indexed columns for large tables (see 43).
- [ ] Unused/duplicate indexes found (`pg_stat_user_indexes idx_scan = 0`) and write overhead considered; do not drop on production without a retention period of stats.
- [ ] Functions in predicates (`lower(email)`, `date(created_at)`) have matching expression indexes; LIKE '%x%' uses pg_trgm or full-text.
- [ ] Locks/slow transactions: `pg_stat_activity` for idle in transaction, long-running queries; `log_min_duration_statement` set.
- [ ] Table/index bloat and autovacuum health on high-churn tables.
- [ ] Connection pooling (PgBouncer/Prisma Accelerate) for serverless; pool limits tested.
- [ ] Firestore: every composite query has an index (error link in logs); single-field exemptions for large text/array fields to cut index writes.
- [ ] Latency budget: p95 DB time per request recorded; regression threshold in CI for key queries.

**Tools/commands**: `EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)`, `pg_stat_statements`, `auto_explain`, pgBadger, `pganalyze`, `hypopg`, Prisma `log: ['query']`/OpenTelemetry, `django-debug-toolbar`-style counters, Firestore `firestore.indexes.json` and Cloud Monitoring.

**Pass criteria and thresholds**: hot-path query p95 under budget (policy, e.g. 50-100 ms DB time) at production-size data; 0 FK-join columns unindexed; 0 unbounded list queries.

**Typical bugs found**: Seq Scan on 5M rows; missing FK index; N+1 on list screens; OFFSET deep paging; unindexed LIKE; too many indexes slowing writes; ORM `include` loading huge graphs.

**Severity guide**: High = hot endpoint timing out at scale, DB saturation. Medium = slow admin/report queries, N+1 on moderate lists. Low = unused index.

**AI agent feasibility and limits**: F when given a scaled copy. A small dev DB makes planner choose Seq Scan legitimately; do not report plan problems from tiny data (label Inferred).

**Safety**: run EXPLAIN ANALYZE on write queries only inside a transaction that is rolled back, on a copy; never create/drop indexes on production without approval.

---

## 51 Backup / restore testing

**Goal**: a backup exists, is recent, and a restore into a fresh instance yields a working system within RPO/RTO.

**Preconditions**: backup config/credentials known; separate empty target instance or local container; RPO/RTO targets (ask owner if undefined).

**Checks**
- [ ] Backups are enabled and scheduled (managed automatic backups, PITR, or cron `pg_dump`); last successful backup timestamp is within RPO.
- [ ] Backups stored off the primary failure domain (different region/account/bucket) and access restricted; retention matches policy.
- [ ] Backups encrypted at rest; encryption keys recoverable separately.
- [ ] Restore into a fresh, empty instance (not over the original) completes without errors; record elapsed time (actual RTO).
- [ ] Restored data verified: row counts, checksums of key tables, latest-record timestamp equals backup point, constraints/indexes/sequences/extensions/roles present.
- [ ] Application boots against restored DB and passes smoke journey (login, read, write).
- [ ] Point-in-time recovery tested to a specific timestamp (before a simulated bad delete).
- [ ] Firebase: Firestore scheduled backups or exports configured (`gcloud firestore export`), Cloud Storage buckets versioned, Auth users exportable (`firebase auth:export`); restore to a separate project verified. Firestore PITR window noted (unfetched).
- [ ] Non-DB state included: uploaded files/storage buckets, secrets/config, infra-as-code, DNS/domain docs.
- [ ] Backup failure alerts exist (silent failures are the typical gap).
- [ ] Restore runbook written and executed by someone other than its author; time to find credentials included.
- [ ] Backups of deleted-user data respect retention/erasure rules (see 54).

**Tools/commands**: `pg_dump`/`pg_restore --list`, `pg_basebackup`, `pgbackrest`, cloud console PITR clone, `gcloud firestore export/import`, `mongodump`, checksum SQL, Docker restore container.

**Pass criteria and thresholds**: restore succeeds in a fresh instance; actual RPO and RTO <= agreed targets; verification checks pass 100%.

**Typical bugs found**: backups never enabled on free/default tier; backup exists but corrupt or incomplete (missing storage files); restore needs missing extension/role; sequences wrong after restore; nobody has permission to restore; backups in same account that gets compromised.

**Severity guide**: Critical = no usable backup for production data. High = untested restore, RTO unknown. Medium = backup in same region/account only. Low = runbook gaps.

**AI agent feasibility and limits**: P. Can restore a provided dump locally and verify; cannot verify cloud backup settings without console/CLI access; label as Inferred if only config files were read.

**Safety**: restore only to a new throwaway instance; never import over production; delete restored copies containing PII afterwards.

---

## 52 Seed / fixture testing

**Goal**: seed and fixture data is deterministic, realistic, safe and sufficient for tests, demos and CI.

**Preconditions**: seed scripts (`prisma/seed.ts`, SQL, Firebase emulator import), test env reset command.

**Checks**
- [ ] Seed runs from an empty DB to completion with one command, twice in a row (idempotent upsert) without errors or duplicates.
- [ ] Deterministic: fixed IDs/faker seed so tests are reproducible.
- [ ] Covers roles (admin, user, provider, banned, unverified), plans/tiers, empty states, and edge data (long names, unicode, null optionals, boundary amounts, expired items).
- [ ] Includes enough volume for pagination/perf tests (separate large-seed profile).
- [ ] Seeds pass all constraints (same migrations as production) and relationships are valid.
- [ ] No real PII or production credentials in seed/fixtures; no real emails/phones that could receive messages (use reserved domains like example.com / test numbers).
- [ ] Seed cannot run against production (env guard, refusal if DB host not local/staging).
- [ ] Test accounts have known passwords documented only in test env and are disabled or absent in production.
- [ ] Test isolation: each test creates/cleans its own data (transaction rollback, per-test schema, emulator clear) with no order dependence.
- [ ] Fixtures stay in sync with schema (fail CI when schema changes break seeds).
- [ ] Time-relative data (expiring offers) uses relative dates or frozen clock.
- [ ] Firebase emulator seed (auth users, Firestore docs, rules) reproducible with `--import`.

**Tools/commands**: `prisma db seed`, factory libs (fishery, @faker-js/faker with `faker.seed`), `firebase emulators:start --import=./seed --export-on-exit`, pg `TRUNCATE ... RESTART IDENTITY` in test DB, Testcontainers.

**Pass criteria and thresholds**: seed twice = same row counts; suite passes in random order; 0 real PII.

**Typical bugs found**: seed duplicates on second run; seed ran in production creating admin user with default password; tests depend on prior test data; fixtures stale after migration.

**Severity guide**: Critical = default-credential admin created in production by seed. High = real PII in fixtures. Medium = order-dependent tests. Low = unrealistic data.

**AI agent feasibility and limits**: F.

**Safety**: refuse to run seeds against non-local hosts without explicit confirmation; scrub PII.

---

## 53 Firestore data modeling / cost testing

**Goal**: collections, queries, rules and listeners are designed so reads, writes, storage and latency stay cheap and scalable.

**Preconditions**: access to Firestore rules, indexes file, client/server query code, usage dashboard or emulator; expected user counts.

**Checks**
- [ ] List each screen/endpoint and count Firestore reads per load (document reads plus index-entry batches; billing detail verified at https://firebase.google.com/docs/firestore/pricing).
- [ ] Listeners (`snapshots()`/`onSnapshot`) have `limit()` and are cancelled on dispose; a listener on a whole large collection is High (billed per doc added/changed to result set; deletes do not bill listeners, verified).
- [ ] Count/sum via aggregation queries (`count()`), not by reading all docs (count bills about 1 read per 1000 index entries, minimum 1, verified).
- [ ] No unbounded `get()` of collections in client code; pagination with `startAfter` cursor and stable `orderBy`.
- [ ] Reads per user session estimated x DAU = monthly bill; compare against free quota/budget; budget alert set in Cloud Billing.
- [ ] Data model: denormalise for read patterns, avoid N+1 fetch-by-id loops; duplicated fields have a defined update path (function or batched write) and a tested backfill.
- [ ] Document size and shape: stay far below 1 MiB, no unbounded arrays inside a doc (use subcollection), no hot doc written > ~1/sec sustained (use sharded counters / `FieldValue.increment` with distribution); limits from memory, unfetched.
- [ ] Hotspots: no monotonically increasing document IDs or indexed timestamps at very high write rates; ramp traffic gradually (500/50/5 guidance from memory, unfetched).
- [ ] Indexes: `firestore.indexes.json` committed; no missing-index runtime errors; single-field index exemptions on big text/array/map fields to lower write cost and storage; no collection-group query without matching index.
- [ ] Security rules cost: `get()`/`exists()` in rules bill reads and are limited per request (page truncated; verify in current docs).
- [ ] Rules unit tests: owner-only read/write, role claims from `request.auth.token`, field-level validation (`request.resource.data` types, no privilege fields), no `allow read, write: if true`, no unauthenticated access, query-shape rules (list vs get).
- [ ] Offline persistence and cache settings understood; `get(Source.cache)` used where fresh data is not needed.
- [ ] TTL policies for ephemeral data (sessions, logs, OTPs); TTL deletes need billing enabled (verified) and are billed as deletes.
- [ ] Batch/bulk writes: BulkWriter for backfills; 500-op batch limit respected; Cloud Functions triggers do not loop (a function writing the doc that triggers itself).
- [ ] Cloud Functions Firestore triggers are idempotent (at-least-once delivery) and log invocation counts.
- [ ] Storage rules and paths consistent with Firestore ownership model.
- [ ] Test on emulator with realistic volume and measure reads using the emulator UI or usage tab.

**Tools/commands**: Firebase Emulator Suite (`firebase emulators:exec --only firestore "npm test"`), `@firebase/rules-unit-testing`, Firebase console Usage tab, Cloud Monitoring `firestore.googleapis.com/document/read_count`, `firebase firestore:indexes`, `gcloud firestore indexes composite list`, Firebase Local Emulator rules coverage report.

**Pass criteria and thresholds**: 0 unbounded listeners/gets on growing collections; every screen's read count documented and within budget (policy, e.g. under 50 reads/screen load); rules tests cover allow and deny for every collection; 0 open rules.

**Typical bugs found**: listener on entire `messages` collection; refetching list on every rebuild; counting by reading all docs; array of thousands of items in one doc; missing composite index crashing in production; open rules; hot counter doc; function trigger loop causing bill spike.

**Severity guide**: Critical = open rules or any-user read of others' data; runaway loop/billing spike. High = unbounded read patterns at scale. Medium = missing exemptions/denormalisation sync gaps. Low = naming.

**AI agent feasibility and limits**: F for static review plus emulator tests; P for cost estimates (needs user volume assumptions, mark as Inferred). Firebase web API keys in client config are public by design: do not flag.

**Safety**: use emulator or a separate dev project; never run bulk write/delete scripts against production; mask project IDs/keys in reports when unnecessary.

---

## 54 Data retention / deletion testing

**Goal**: data is kept only as long as needed and deletion requests (account deletion, GDPR/CCPA/DPDP erasure, store requirements) remove all copies including downstream and backups on a defined schedule.

**Preconditions**: data inventory (tables, collections, buckets, analytics, logs, third parties); stated retention policy (ask owner if absent); test account with data in every feature.

**Checks**
- [ ] In-app account deletion path exists and is reachable (Apple and Google Play require it for apps with account creation) and a web deletion URL exists for Play.
- [ ] After deleting a test account, query every store: DB rows, Firestore docs/subcollections (subcollections are not deleted with parent), Storage files, Auth user, search index, cache, analytics user id, push tokens, email-provider lists, payment-provider customer: all removed or anonymised.
- [ ] Cascade correctness: deleting a user does not delete shared/legal/financial records that must be kept (invoices, audit logs); those are anonymised instead; and does not leave orphans (see 47).
- [ ] Soft vs hard delete: soft-deleted data purged after a stated grace period by a scheduled job; job exists, runs, is monitored.
- [ ] Re-registration with same email/phone after deletion works (unique constraints do not block) and does not resurrect old data.
- [ ] Deletion is authenticated, re-authenticated for sensitive accounts, confirmable and not CSRF-able; one user cannot delete another (IDOR).
- [ ] Deletion of in-flight items: active subscriptions cancelled, pending orders handled, sessions/tokens revoked immediately.
- [ ] Export (data portability) returns the user's data and only theirs.
- [ ] Retention jobs: logs, OTPs, sessions, temp uploads, soft-deleted rows expire as configured (TTL policy, cron); test with a backdated record.
- [ ] Backups: policy states how long deleted data persists in backups and re-deletion after restore is handled (deletion ledger replay).
- [ ] Logs and error trackers do not hold PII beyond retention; analytics supports user deletion.
- [ ] Deleted data not served by CDN/cache after deletion (cache invalidation).
- [ ] Audit trail records that deletion happened without keeping the deleted content.

**Tools/commands**: SQL/Firestore audit queries by user id after deletion, `firebase auth:export` check, Storage listing by prefix, Cloud Scheduler/cron review, Admin SDK `recursiveDelete`, Firebase "Delete User Data" extension review.

**Pass criteria and thresholds**: 0 residual personal records of the deleted test user in any store after the stated window (immediately for primary stores; policy for backups); retention jobs delete backdated test data.

**Typical bugs found**: Auth user deleted but Firestore subcollections and Storage files remain; soft-deleted rows forever; delete button only deactivates; analytics keeps user id; email unique constraint blocks re-signup; invoices deleted by cascade.

**Severity guide**: Critical = deletion not working (legal/store rejection) or deleting other users' data. High = residual PII in some stores. Medium = no retention job. Low = log retention too long.

**AI agent feasibility and limits**: P-F for test account lifecycle on a test env; legal retention periods need the owner/counsel (Inferred, not legal advice).

**Safety**: delete only test accounts you created, on non-production; do not hard-delete real user data.

---

## 122 Unit testing

**Goal**: pure logic (calculations, validators, mappers, state reducers, services) is verified fast and in isolation, with tests that actually fail when behaviour breaks.

**Preconditions**: runnable test command; code structured so logic is separable from I/O.

**Checks**
- [ ] Full unit suite runs from a clean checkout with one command and passes (`flutter test`, `npm test`/`vitest run`/`jest`); record counts and duration.
- [ ] Critical business logic (money, tax, discounts, permissions, date/time, validation, state machines) has direct tests, including boundaries and error paths.
- [ ] Tests assert behaviour/outputs, not just "does not throw"; reject tautological tests (asserting the mock returns the mocked value, `expect(true, true)`, empty tests, snapshot of nothing).
- [ ] Tests are deterministic: no real network, clock, randomness, or shared global state; clock injected; run in random order and 3 times without flake.
- [ ] Mocks only at boundaries (HTTP, DB, platform channels); over-mocking (mock of the unit under test) flagged.
- [ ] Naming/structure: arrange-act-assert, one behaviour per test, descriptive names.
- [ ] Test pyramid sanity: many unit, fewer integration/E2E; no unit suite that needs a running server.
- [ ] Skipped/disabled tests (`skip:`, `xit`, `.skip`, `@Skip`) counted and justified; focus markers (`.only`, `fit`, `solo_test`) absent.
- [ ] Errors paths: exception types and messages asserted; async rejections awaited.
- [ ] Flutter/Dart: `fake_async` for timers, `mocktail`/`mockito` correct use, `ProviderContainer` overrides for Riverpod, `bloc_test` for Bloc, golden/widget tests separated.
- [ ] TS: `vitest`/`jest` with `--coverage`, `jest.useFakeTimers`, MSW for HTTP boundary, no `any`-casted mocks hiding type drift.
- [ ] Node/Prisma: unit tests of services with Prisma mocked (`jest-mock-extended`) PLUS integration tests with real DB (see 124); mocked ORM alone cannot catch query bugs.
- [ ] AI-generated test smells: assertions copied from implementation output, tests written after seeing code that pass on bugs, duplicate near-identical tests, missing negative cases (verify with mutation, see 126).

**Tools/commands**: `flutter test --coverage --test-randomize-ordering-seed random`, `dart test`, `vitest run --coverage`, `jest --runInBand`/`--randomize`, `pytest -p randomly`.

**Pass criteria and thresholds**: suite green and deterministic over 3 runs; every critical function has positive, negative, boundary tests; 0 `.only`; skipped tests justified.

**Typical bugs found**: untested money rounding; tautological tests; flaky time-dependent tests; mocks that diverge from real API; tests green because assertions missing.

**Severity guide**: High = no tests on payment/auth logic; failing/suppressed tests in CI. Medium = flaky or tautological tests. Low = naming/style.

**AI agent feasibility and limits**: F to write and run. Limit: an agent writing tests for code it just read tends to encode current behaviour (including bugs); verify expected values against requirements, label Inferred when requirements are absent.

**Safety**: unit tests must not hit real services or production keys; mask env values.

---

## 123 Component / widget testing

**Goal**: individual UI components behave correctly (render states, handle input, emit events) without a full app or device.

**Preconditions**: widget/component tests runnable headless; dependencies injectable or overridable.

**Checks**
- [ ] Each reusable component/screen is tested in loading, empty, error, populated and long-content states.
- [ ] User interactions: tap, type, scroll, submit, back; callback called with correct args; validation messages displayed.
- [ ] Semantics/accessibility queried: Flutter `find.bySemanticsLabel`, `tester.ensureSemantics()`, `meetsGuideline(androidTapTargetGuideline / labeledTapTargetGuideline / textContrastGuideline)`; web `getByRole`/`getByLabelText` (Testing Library) rather than test-ids as a first choice.
- [ ] Text scale 2.0 and small/large surface sizes do not overflow (Flutter: no `RenderFlex overflowed` exceptions; `tester.view.physicalSize`).
- [ ] Locale/RTL variants render for at least one RTL locale.
- [ ] State management wired: providers/blocs overridden with fakes; async states `pump`/`pumpAndSettle` used correctly (avoid `pumpAndSettle` on infinite animations; assert with `await tester.pump(Duration)`).
- [ ] Forms: required, format, boundary, disabled submit while loading, double-tap prevention.
- [ ] No reliance on real network/timers; images/fonts stubbed.
- [ ] React: `@testing-library/react` + `user-event`; async via `findBy*`/`waitFor`; no assertions on implementation details (state, class names).
- [ ] Next.js: server vs client components tested appropriately; `next/navigation` mocked; server actions tested as functions.
- [ ] Disposed resources: tests fail on leaked controllers/timers (Flutter "A Timer is still pending"; React act() warnings treated as errors).
- [ ] Storybook interaction/test-runner stories for design-system components, if Storybook exists.
- [ ] Golden/snapshot tests only for visually stable widgets (see 125).

**Tools/commands**: `flutter test test/widgets`, `flutter_test`, `golden_toolkit`/`alchemist`, `patrol_finders`; Vitest/Jest + Testing Library, `jest-axe`, Storybook test-runner, Playwright component testing.

**Pass criteria and thresholds**: every screen has at least loading/error/success tests; 0 overflow exceptions at 2.0 text scale; 0 act()/pending timer warnings.

**Typical bugs found**: overflow on large text; missing loading/error state; button enabled during submit; stale state after rebuild; unlabeled icon buttons.

**Severity guide**: High = broken form/submit flow in a core screen. Medium = missing state handling/overflow. Low = cosmetic.

**AI agent feasibility and limits**: F. Cannot judge visual taste; real-device rendering differences need device tests.

**Safety**: stub network; no real credentials in test env files.

---

## 124 Integration testing (code level)

**Goal**: modules work together with real dependencies (DB, cache, queue, auth, storage), not mocks.

**Preconditions**: disposable dependencies via Docker/Testcontainers or Firebase emulators; migrations applicable.

**Checks**
- [ ] Tests run against a real DB of the production engine and version (not SQLite as a stand-in for Postgres) with real migrations applied.
- [ ] Each API route tested end to end through HTTP (Supertest) including auth middleware, validation, DB write, and response shape.
- [ ] Authorization matrix tested at integration level (user A cannot read/modify user B's data) for every resource.
- [ ] Firebase: Firestore/Auth/Storage emulators and rules tested with `@firebase/rules-unit-testing`; Cloud Functions tested with emulator triggers.
- [ ] Prisma: transactions, unique violations (P2002) and not-found (P2025) mapped to correct HTTP responses.
- [ ] Third-party integrations through sandbox or contract-recorded stubs (nock/MSW/WireMock); failure modes (timeout, 500, malformed) simulated.
- [ ] Queue/job handlers tested with real queue or in-memory equivalent: retries, idempotency, failure path.
- [ ] Test data isolated per test (transaction rollback, truncate, unique ids); suite parallel-safe.
- [ ] Config via env; tests fail if pointed at non-test DB (guard on host/name).
- [ ] CI runs integration tests on every PR; duration tracked (budget e.g. under 10 min).
- [ ] Flutter `integration_test` flagged as device-level E2E (see journey testing), not code-level integration; repository-layer tests with fake HTTP (`http_mock_adapter`, `dio` mock) at least for serialization.
- [ ] JSON serialization round trip for every API model, including unknown fields, nulls, and missing keys (Dart `fromJson` with missing keys must not crash).

**Tools/commands**: Testcontainers, `docker compose -f docker-compose.test.yml up -d`, Supertest, `firebase emulators:exec`, MSW/nock, `prisma migrate deploy` in test setup.

**Pass criteria and thresholds**: all integration tests green in CI; critical flows (auth, payment, core CRUD) covered with real DB; 0 tests pointing at shared/production resources.

**Typical bugs found**: query works in mock but fails on real DB; constraint violation unhandled -> 500; missing auth on a route; JSON parse crash on null field; migration not applied in test env.

**Severity guide**: High = no integration coverage on auth/payment; tests against shared DB. Medium = mocked-only DB layer. Low = slow suite.

**AI agent feasibility and limits**: F when Docker available; if not, state that integration tests were not runnable and label related findings Inferred.

**Safety**: throwaway containers; never set DATABASE_URL to production in test runs; guard it in setup.

---

## 125 Snapshot testing

**Goal**: unintended changes to rendered output or serialized structures are caught without snapshot noise that people rubber-stamp.

**Preconditions**: existing snapshot/golden files in repo, or decision to introduce them for stable components.

**Checks**
- [ ] Snapshots are small and targeted (a component, a serialized response), not whole pages with timestamps/ids.
- [ ] Non-deterministic content removed or normalised (dates, random ids, animations, fonts); goldens use consistent font loading and one pinned platform/renderer in CI.
- [ ] Snapshot updates reviewed in PRs; `-u`/`--update-goldens` not auto-run in CI; no obsolete snapshots (Jest `--ci` fails on unwritten snapshots).
- [ ] Snapshot diffs are meaningful: snapshot file size and churn per PR tracked; huge snapshots (> ~100 lines) flagged as low-value.
- [ ] Every snapshot test also has behavioural assertions where logic matters; snapshots are not the only test.
- [ ] Flutter goldens run on one OS (Linux in CI) to avoid platform pixel drift; tolerance comparator documented.
- [ ] Inline snapshots or explicit `toMatchObject` preferred for API shapes; contract tests (39/40) preferred over snapshots for APIs.
- [ ] Review existing snapshots for secrets, PII, absolute paths, or machine-specific data.
- [ ] Failing snapshot on clean main branch = flake source; confirm stable across 3 runs.

**Tools/commands**: Jest/Vitest `toMatchSnapshot`/`toMatchInlineSnapshot`, `jest --ci`, Flutter `matchesGoldenFile`, `flutter test --update-goldens` (only intentionally), alchemist, Storybook + Chromatic/Playwright screenshots.

**Pass criteria and thresholds**: 0 obsolete snapshots; stable across 3 runs; no snapshots containing secrets; changes reviewed.

**Typical bugs found**: snapshots auto-updated hiding regressions; goldens differing per OS; giant snapshots nobody reviews; snapshot contains timestamp so always updated.

**Severity guide**: Medium = rubber-stamped/auto-updated snapshots hiding regressions. Low = churn/size. High only if snapshot leaks secrets.

**AI agent feasibility and limits**: F to run/diff; judging whether a visual diff is intentional needs the design intent (P). Image diff of pixels: see UI visual regression types.

**Safety**: never commit snapshots containing real data.

---

## 126 Mutation testing

**Goal**: measure whether tests would detect real bugs by injecting small code changes (mutants) and checking tests fail.

**Preconditions**: fast, green, deterministic unit suite; scope limited to critical modules (full-repo mutation is slow).

**Checks**
- [ ] Baseline suite is green and takes less than a few minutes (mutation multiplies run time by hundreds).
- [ ] Scope mutation to critical logic (pricing, auth checks, validators, state machines), excluding generated code, config, UI glue, logging.
- [ ] Run Stryker with explicit thresholds: defaults are high 80, low 60, break null (verified https://stryker-mutator.io/docs/stryker-js/configuration/; null means the build never fails on score, so set `break` in CI).
- [ ] Mutation score on critical modules >= 80% (policy; the tool's "high" default is 80).
- [ ] Triage survived mutants: classify as (a) real test gap -> add test, (b) equivalent mutant (cannot change behaviour) -> ignore with justification, (c) untested code.
- [ ] Surviving mutants in boundary operators (`>` vs `>=`), arithmetic, conditionals, and removed statements prioritised (these map to off-by-one and missing check bugs).
- [ ] No-coverage mutants listed as coverage gaps (cross-check with 129).
- [ ] Timeouts treated as killed only if not caused by infinite loops from the mutation hiding flaky tests; check `timeoutMS`.
- [ ] Incremental mode in CI for changed files only (`--incremental`), full run nightly.
- [ ] Dart: use `mutation_test` package (community, limited maturity, unfetched) or manual targeted mutants on critical functions; state tool maturity in the report.
- [ ] Java/Kotlin backends (if any): PIT; Python: mutmut/cosmic-ray.
- [ ] Report AI-generated tests with high coverage but low mutation score as tautological.

**Tools/commands**: `npx stryker run` (`@stryker-mutator/core` with jest/vitest runner and typescript checker), `stryker run --incremental`, `dart pub global run mutation_test`, PIT `mvn org.pitest:pitest-maven:mutationCoverage`.

**Pass criteria and thresholds**: critical modules >= 80% score (policy); break threshold set (e.g. 60) in CI; survivors triaged.

**Typical bugs found**: tests that execute lines but assert nothing; boundary conditions not tested; negated conditions surviving; error branches unverified.

**Severity guide**: High = survivors in payment/auth logic. Medium = low score elsewhere. Low = survivors in logging/formatting.

**AI agent feasibility and limits**: F for TS (Stryker works unattended); P for Dart (weak tooling). Runs are long; run in background/on CI and never mutate a working tree without a copy.

**Safety**: Stryker mutates files in a sandbox copy; still run on a clean branch/copy and verify git status afterwards.

---

## 127 Static analysis / lint / type checking

**Goal**: compiler, type checker and linters report zero errors and an explainable, shrinking set of warnings, with suppressions controlled.

**Preconditions**: repo checks out and dependencies install; lint and analyzer configs found; pinned tool versions recorded.

**Checks**
- [ ] Record tool versions and configs found (analysis_options.yaml, tsconfig.json, .eslintrc/eslint.config.*, ruleset); missing config is itself a finding.
- [ ] Flutter/Dart: `dart pub get` then `flutter analyze` returns 0 errors and 0 warnings; infos counted and trended; `dart format --output=none --set-exit-if-changed .` clean.
- [ ] `analysis_options.yaml` includes `flutter_lints` (default) or stricter `very_good_analysis`; `strict-casts`, `strict-inference`, `strict-raw-types` enabled under `analyzer: language:`; null safety fully on (no legacy `// @dart=2.9`).
- [ ] Dart rules to confirm active: `use_build_context_synchronously`, `unawaited_futures`/`discarded_futures`, `avoid_print`, `cancel_subscriptions`, `close_sinks`, `prefer_const_constructors`, `always_declare_return_types`, `avoid_dynamic_calls`, `unnecessary_null_checks`, `avoid_catches_without_on_clauses`.
- [ ] Count suppressions: `// ignore:`, `// ignore_for_file:`, `// ignore_for_file: type=lint` (blanket, often in generated), `// @dart` overrides; report totals and top offenders; each in hand-written code needs reason.
- [ ] Count risky Dart idioms: `!` bang operators, `late` without guaranteed init, `dynamic`, `as` casts, empty `catch`, `print()` in lib/; trend rather than absolute fail.
- [ ] TypeScript: `tsc --noEmit` 0 errors with `strict: true` (also `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes` as stretch); count `any`, `as unknown as`, non-null `!`, `@ts-ignore`, `@ts-expect-error` (prefer expect-error with comment).
- [ ] ESLint with `typescript-eslint` `recommended-type-checked` at minimum and `strict-type-checked` for mature teams (verified: strict is not semver-stable, so pin version); confirm `@typescript-eslint/no-floating-promises`, `no-misused-promises`, `no-explicit-any`, `no-unsafe-*` are active (rule membership from memory, check config output with `eslint --print-config`).
- [ ] React: `eslint-plugin-react-hooks` (`rules-of-hooks` error, `exhaustive-deps` warn or error), `jsx-a11y`, `eslint-config-next` / `core-web-vitals`; Next.js `next lint` / eslint replacement per Next version used.
- [ ] Count eslint-disable comments (`eslint-disable`, `eslint-disable-next-line`, file-level) and `--max-warnings 0` in CI.
- [ ] Node/Express: `eslint-plugin-security`, `eslint-plugin-n`, `eslint-plugin-promise`; `no-console` in server code replaced by structured logger; unhandled rejection handler present.
- [ ] Prisma/DB: `prisma validate` and `prisma format --check`; generated client up to date (`prisma generate` in CI).
- [ ] Dead disables: rules turned off globally in config (`"off"`) reviewed; `skipLibCheck: true` noted; `noEmitOnError`.
- [ ] CI runs analyzers on every PR and fails on errors; pre-commit hook optional (husky/lefthook).
- [ ] Semgrep with project rules (`p/typescript`, `p/dart` limited, `p/owasp-top-ten`) for security-flavoured static findings; CodeQL free on public repos.
- [ ] Apply a verification gate (below) before reporting any analyzer finding: findings in generated code, tests, or behind feature flags are excluded or downgraded.

**Tools/commands**: `flutter analyze --no-pub`, `dart analyze --fatal-infos`, `dart fix --dry-run`, `dart format`, `tsc --noEmit -p .` (ran OK on TS 5.9 [tested in sandbox 2026-12-13]), `eslint . --max-warnings 0 --format json` (with typed `recommended-type-checked` config, `eslint .` also lints `eslint.config.mjs` and fails with a parsing error unless it is ignored or in `allowDefaultProject`, so lint `eslint src` instead; typescript-eslint did not support TypeScript 7.0 on 2026-12-13, so pin `typescript@5` or `@6` and `npm i --legacy-peer-deps` if the peer range conflicts; tested in sandbox 2026-12-13), `semgrep scan --config p/owasp-top-ten --json` (needs semgrep.dev access; `scan --config <local-rule.yml> --json` ran OK in sandbox 2026-12-13), `prisma validate`, `npx knip` (see 134), `very_good_analysis`, `riverpod_lint` (via custom_lint), `bloc_lint`, DCM (commercial) / `dart_code_linter` (community fork; low confidence).

**Pass criteria and thresholds**: 0 analyzer errors; 0 warnings on new code; infos trend down; suppression count reported and each non-generated one justified; `tsc` 0 errors under strict.

**Typical bugs found**: BuildContext used after await; unawaited futures swallowing errors; missing dispose; `any` leaking through API responses; exhaustive-deps violations causing stale closures; floating promises in Express handlers; blanket ignore_for_file hiding real issues.

**Severity guide**: High = analyzer errors, floating promises on payment/auth paths, BuildContext after await in crashy flows. Medium = warnings, suppression abuse, strictness off. Low = infos/format.

**AI agent feasibility and limits**: F. Limits: tool needs working dependency install; if analysis cannot run, report "not run" rather than guessing. Do not auto-apply `dart fix`/`eslint --fix` on client repos without being asked.

**Safety**: run analyzers read-only; do not commit autofixes; do not paste secrets found by Semgrep/gitleaks (redact).

---

## 128 Code quality / complexity

**Goal**: quantify maintainability with objective metrics, evidence-backed smells and thresholds, avoiding opinion-only findings.

**Preconditions**: source tree with generated files identified for exclusion (`*.g.dart`, `*.freezed.dart`, `generated/`, `.next`, `dist`, vendored, FlutterFlow generated boilerplate).

**Checks**
- [ ] Compute LOC by language excluding generated/vendored (`tokei`, `cloc`).
- [ ] Cyclomatic complexity per function: warn at 10, fail at 15 (policy; McCabe's classic limit is 10); list top 10 offenders with file:line.
- [ ] Cognitive complexity (Sonar metric) <= 15 per function (Sonar rule S3776 default threshold 15: NOT confirmed from an official Sonar page, rules.sonarsource.com blocked by robots; only a Sonar Community post shows 15 in SonarLint; treat as unverified).
- [ ] Function length (policy): ~60 lines soft limit; Flutter `build()` ~150 lines before extracting widgets; files > ~500 lines flagged; nesting depth > 4; parameters > 5-7.
- [ ] Duplication via jscpd/Sonar: on new code <= 3% (verified Sonar way gate); overall <= 5% (policy); FlutterFlow export duplication grouped as one low finding.
- [ ] Sonar way gate conditions replicated if no SonarQube: no new issues, security hotspots reviewed 100%, new-code coverage >= 80%, new-code duplication <= 3% (verified at https://docs.sonarsource.com/sonarqube-server/quality-standards-administration/managing-quality-gates/introduction-to-quality-gates: no new issues, all new Security Hotspots reviewed (100%), new-code coverage >= 80.0%, new-code duplication <= 3.0%; note "no new issues" may be rating-based, rating A, in some configs).
- [ ] Maintainability smells with evidence: God widget/class/service, long parameter lists, feature envy, primitive obsession, magic numbers/strings (hard-coded URLs, colors, durations), commented-out code blocks, TODO/FIXME/HACK count.
- [ ] Naming and consistency: mixed casing, unclear abbreviations, inconsistent folder structure; report only with concrete examples.
- [ ] Error handling quality: empty catch, catch-all swallowing, `print` instead of logger, generic error messages, no central handler.
- [ ] Flutter: build() doing work (network, parsing, sorting) or creating controllers/futures inline; setState-heavy giant State classes; business logic in widgets; nested ternary UI; deep widget trees without extraction; missing `const`; `MediaQuery.of` heavy rebuilds; `ListView(children:)` for long lists instead of `.builder`; images without caching/sizing.
- [ ] React/Next: components > ~250 lines; prop drilling > 3 levels; `useEffect` for derived state or data fetching without cleanup/abort; missing keys; inline object/function props in hot lists; unnecessary `"use client"` at top of tree; giant client bundles from server-only logic; `NEXT_PUBLIC_` used for secrets.
- [ ] Node/Express/Prisma: fat route handlers with business logic and queries inline; no layering; copy-pasted validation; `findMany` without `take`; Prisma in loops; no centralized error middleware; sync fs/crypto in request path.
- [ ] Firebase: Firestore calls scattered across widgets; listeners not disposed; repeated query logic; no repository layer.
- [ ] AI-generated-code smells (see section below) checked and counted.
- [ ] Report a metrics snapshot (LOC, avg/median complexity, top-10 functions, duplication %, comment ratio, test-to-code ratio) separate from judgments.
- [ ] Hotspot prioritisation: cross complexity with churn (`git log --since=6.months --name-only | sort | uniq -c`) so reported items are in actively changed code.

**Tools/commands**: `lizard -l dart -l javascript -l typescript -C 15 -L 60 src lib` (ran OK [tested in sandbox 2026-12-13]), `tokei`, `cloc`, `jscpd --min-lines 6 --threshold 3 src` (a path argument is required; exits non-zero above the threshold; tested in sandbox 2026-12-13), ESLint `complexity` (max 15), `sonarjs/cognitive-complexity`, `max-lines-per-function`, `max-depth`, `dart_code_linter metrics analyze lib` (community; DCM commercial alternative), SonarQube Community/SonarCloud, `madge`, `dependency-cruiser`, `radon` (Python), `git log` churn.

**Pass criteria and thresholds**: no function > 15 cyclomatic in new code; top offenders listed; duplication <= 3% new / <= 5% overall (policy); no god files > ~1000 lines without justification. Treat length numbers as heuristics, not defects on their own.

**Typical bugs found**: 800-line build(); 40-branch functions; copy-pasted screens (FlutterFlow); business rules duplicated client and server; hard-coded config; swallowed errors.

**Severity guide**: Medium = high-complexity functions in core logic, large duplication across features. Low = size/naming/style on its own. High only when the smell co-occurs with demonstrated defects (duplicated bug fix missing in one copy, untested complex payment function).

**AI agent feasibility and limits**: F for metrics; P for judgments. Disagreements: thresholds are conventions; Clean Code/SOLID complaints need concrete evidence; Dart metric tooling is in flux.

**Safety**: read-only; exclude secrets from snippets.

---

## 129 Coverage

**Goal**: know which code the tests execute, set realistic thresholds on new/critical code, and avoid coverage as a vanity metric.

**Preconditions**: runnable unit/widget/integration tests with coverage output.

**Checks**
- [ ] Generate coverage and record total line %, branch % (where available), and new-code coverage vs base branch (`diff-cover`).
- [ ] Thresholds (policy): new code >= 80% (Sonar way default, verified); critical modules (auth, payments, pricing) >= 90% lines with branches; UI-heavy apps may accept 60-70% overall; do not require 100%.
- [ ] Exclude generated code (`*.g.dart`, `*.freezed.dart`, `generated/`, mocks, main.dart bootstrap) from coverage via config, and state exclusions.
- [ ] Flutter: coverage only includes files imported by tests unless all files are force-imported (a file never imported is invisible: add an "all files" test or `coverage_helper`); report this blind spot.
- [ ] Per-file listing: files at 0% and critical files under threshold.
- [ ] Branch coverage on conditionals for validators and money logic (c8/istanbul `branches`; Dart `lcov` is line-only by default).
- [ ] Cross-check coverage quality with mutation score on critical modules (see 126); high coverage with low mutation = weak assertions.
- [ ] Coverage includes error and failure paths, not only happy path (look at uncovered `catch` and `else`).
- [ ] Coverage gate in CI fails on regression below baseline (ratchet), not only absolute value.
- [ ] Integration/E2E coverage tracked separately and not merged to inflate unit numbers silently.
- [ ] Coverage reports publishable (lcov.info, HTML) and uncovered critical lines listed in the findings with file:line.
- [ ] Detect coverage gaming: tests with no assertions, `// coverage:ignore-*` / `/* istanbul ignore */` / `// coverage:ignore-file` count and location.

**Tools/commands**: `flutter test --coverage` then `lcov --remove coverage/lcov.info '*.g.dart' '*.freezed.dart' -o coverage/lcov.info` and `genhtml`; `very_good test --coverage --min-coverage 80`; `vitest run --coverage` (v8/istanbul); `jest --coverage --coverageThreshold`; `c8`; `diff-cover coverage.xml --compare-branch=origin/main`; Codecov/Coveralls; SonarQube.

**Pass criteria and thresholds**: new-code >= 80%; critical modules >= 90%; no regression versus baseline; exclusions documented.

**Typical bugs found**: coverage report ignoring unimported files (shows 90% of 30% of code); coverage counted on generated code; ignore pragmas hiding untested code; high coverage yet no assertions.

**Severity guide**: High = critical module with 0 coverage. Medium = gate absent, inflated figures. Low = missing branch coverage.

**AI agent feasibility and limits**: F. Say which tests were run and which tool computed numbers; do not quote coverage from memory or README badges (verify by running).

**Safety**: coverage artefacts may include source paths; keep out of public uploads.

---

## 130 Dependency health

**Goal**: dependencies are current enough, maintained, free of reachable vulnerabilities, pinned and not hallucinated or typosquatted.

**Preconditions**: lockfiles (`pubspec.lock`, `package-lock.json`/`pnpm-lock.yaml`/`yarn.lock`); network access to registries and advisory DBs.

**Checks**
- [ ] Lockfile exists and is committed (apps); install is reproducible (`npm ci`, `flutter pub get --enforce-lockfile`).
- [ ] Vulnerability scan: `npm audit --omit=dev` / `osv-scanner` / `pnpm audit`; for each High/Critical, determine reachability (is the vulnerable function used? dev-only? transitive?) before reporting severity.
- [ ] Dart: `flutter pub outdated`, `dart pub deps`; check pub.dev for discontinued/unlisted packages and low pub points/maintenance (`dart pub outdated --mode=null-safety` obsolete); advisories via `dart pub audit` where available (verify availability for the SDK in use; unfetched).
- [ ] Outdated: major versions behind, SDK constraints (Flutter/Dart SDK, Node LTS status, Next.js and React major), end-of-life runtimes (Node versions out of maintenance, Android targetSdk requirements).
- [ ] Unmaintained packages: last release > 24 months, archived repos, abandoned forks; single-maintainer critical packages noted.
- [ ] Hallucinated/typosquatted packages (AI-code risk): every dependency exists in the registry, name matches intended package, publisher/age/downloads sane; compare names against well-known packages (e.g. `reqeusts`).
- [ ] Unused dependencies (`depcheck`, `knip`, `dart pub deps` + grep) and duplicates (multiple versions of same lib in lockfile; `npm ls`, `npm dedupe`).
- [ ] Dependencies from git URLs, local paths, `any`/`^0.0.x`/`latest` ranges, unpinned GitHub Actions (`uses: x@main` instead of SHA).
- [ ] Install scripts (`postinstall`) in dependencies reviewed; `--ignore-scripts` feasible; supply-chain tools (Socket, `npm audit signatures`).
- [ ] Renovate/Dependabot configured; update cadence documented.
- [ ] Flutter platform deps: Gradle plugin/AGP/Kotlin versions, CocoaPods lock, minSdk/targetSdk; Firebase SDK versions compatible (FlutterFire BoM).
- [ ] Heavy/duplicative dependencies (moment, lodash full, multiple HTTP clients, multiple state libs) flagged with bundle impact (see 134).
- [ ] Report counts: total direct/transitive, outdated majors, vulnerable (by reachable severity), unmaintained.

**Tools/commands**: `npm audit --json` (exit code 1 when vulns are found; tested in sandbox 2026-12-13), `npm outdated` (exit 1 when outdated packages exist; tested in sandbox 2026-12-13), `osv-scanner scan source -L package-lock.json -L pubspec.lock` (V2; V1 syntax was `osv-scanner --lockfile=package-lock.json`; not run in sandbox, https://google.github.io/osv-scanner/usage/), `flutter pub outdated`, `depcheck`, `npx knip`, `npm ls <pkg>`, Dependabot/Renovate, Snyk/Socket (account needed), `scorecard` (OpenSSF), `pip-audit`.

**Pass criteria and thresholds**: 0 reachable High/Critical vulnerabilities; 0 unmaintained packages on critical paths without a plan; lockfile present; no unpinned CI actions on deploy workflows.

**Typical bugs found**: vulnerable transitive package in prod path; discontinued Flutter plugin; EOL Node version; dependencies listed but unused; floating `^` ranges with no lockfile; hallucinated dependency.

**Severity guide**: Critical = reachable RCE/auth-bypass CVE in prod; malicious package. High = reachable High CVE, EOL runtime in production. Medium = outdated majors, unmaintained non-critical libs. Low = dev-only vulnerabilities, unused deps.

**AI agent feasibility and limits**: F for scans; reachability analysis P (needs reading call sites). Advisory databases evolve: record scan date.

**Safety**: do not run unknown install scripts from untrusted repos outside a sandbox; do not publish vulnerable-package details publicly.

---

## 131 License compliance

**Goal**: all dependencies and bundled assets have licenses compatible with how the product is distributed, with obligations met.

**Preconditions**: dependency list with licenses; knowledge of distribution model (closed-source mobile app, SaaS, open-source release, client-owned code handed over).

**Checks**
- [ ] Generate license inventory for all direct and transitive production dependencies (exclude dev-only separately).
- [ ] Flag strong copyleft (GPL, AGPL), network-copyleft (AGPL, SSPL), weak copyleft (LGPL, MPL) and "unknown/UNLICENSED/custom" licenses; AGPL/GPL in a distributed closed app or hand-over is High.
- [ ] LGPL on mobile (static linking) and Dart/Flutter static AOT compile implications noted (needs legal review: Inferred).
- [ ] Source-available/non-commercial licenses (BSL, CC-BY-NC, Elastic, "no commercial use") in a commercial product flagged.
- [ ] Attribution: apps display third-party notices (Flutter `LicenseRegistry`/`showLicensePage`, web NOTICE file, Android OSS licenses plugin) for MIT/BSD/Apache dependencies.
- [ ] Apache-2.0 NOTICE files preserved.
- [ ] Assets: fonts (Google Fonts OFL ok; commercial fonts need licence), icons (Material icons Apache; FontAwesome pro), images/stock/illustrations, Lottie, sounds, templates (CodeCanyon/Envato license scope), UI kits and Figma kits, FlutterFlow marketplace components.
- [ ] Code copied from Stack Overflow/GitHub/AI output with unclear licence (search for headers, `Copyright (c)` lines from other owners in source).
- [ ] SDK/API terms: Google Maps, Firebase, payment SDK terms allow the use; logos/brand marks used with permission.
- [ ] Project's own LICENSE/ownership statement is present and matches client contract (agency work-for-hire; no accidental open-source licence on client code).
- [ ] Generate SBOM (CycloneDX/SPDX) and store per release.

**Tools/commands**: `npx license-checker --production --summary` / `--failOn 'GPL;AGPL'` (both ran OK [tested in sandbox 2026-12-13]), `license-report`, `pnpm licenses list`, `flutter pub deps --json` + pub.dev license metadata, `dart pub global activate flutter_oss_licenses`, `scancode-toolkit`, `syft`/`cdxgen` SBOM, FOSSA/Snyk (accounts), `reuse lint`.

**Pass criteria and thresholds**: 0 disallowed-licence packages in production deps (allowlist: MIT, BSD, Apache-2.0, ISC, MPL where acceptable); 0 unknown licences unresolved; attributions shipped.

**Typical bugs found**: AGPL library in closed SaaS backend; GPL plugin in mobile app; missing attribution screen; commercial template used beyond licence seats; fonts with desktop-only licence embedded in app.

**Severity guide**: High = GPL/AGPL or non-commercial licence in distributed commercial product. Medium = unknown licence, missing attribution. Low = dev-only copyleft tooling.

**AI agent feasibility and limits**: P. Can inventory and flag; legal conclusions need a human/lawyer, so label as Inferred and say "not legal advice".

**Safety**: no uploading of client source to third-party SaaS scanners without the client's consent.

---

## 132 Architecture / code review

**Goal**: structure, boundaries and risky patterns are assessed against evidence, producing a prioritised, verified review.

**Preconditions**: full repo access, commit SHA, README/architecture docs if present; platform folders (flutter, web, server) identified.

**Checks**
- [ ] Map architecture: layers/modules, entry points, data flow, external services, auth model; produce a short diagram or list with file references.
- [ ] Layering and dependency direction: UI does not call DB/HTTP directly; domain does not import UI/framework; no import cycles (`madge --circular`, `dependency-cruiser`, Dart `import_sorter`/custom lint, `dart pub deps`).
- [ ] State management used consistently (one primary approach per app); no global mutable singletons for business state.
- [ ] Config/secrets: none in repo or git history (gitleaks/trufflehog), `.env.example` present, environment separation (dev/stage/prod Firebase projects, flavors).
- [ ] Security architecture: authn on every route, authz + ownership check on every object access, input validation (zod/joi/class-validator) on every route, CORS locked, helmet, rate limits; Firebase rules not open; Cloud Functions check `context.auth`; no client-trusted prices/roles (OWASP API Top 10 2023 categories mapped, list from memory).
- [ ] Data layer: migrations committed, transactions around multi-writes, no unbounded queries, N+1 (cross-ref 48, 50, 53).
- [ ] Error handling and observability: central error handler, structured logs without PII, crash reporting (Crashlytics/Sentry), health endpoint.
- [ ] Async/lifecycle correctness: dispose of AnimationController/TextEditingController/ScrollController/FocusNode/StreamSubscription/Timer; `mounted` check after await; cancellation of in-flight requests; Riverpod `ref.watch` inside build vs `ref.read` in callbacks; React effect cleanup.
- [ ] Offline/retry/timeouts: all HTTP calls have timeouts and error states; no infinite spinners.
- [ ] Testing and CI: tests exist for critical flows; CI runs lint/test/build; branch protection; pinned actions; release signing secrets managed.
- [ ] Scalability smells: sync work on main thread/isolate, large images, polling instead of push, per-request heavy computation, no pagination.
- [ ] Maintainability and docs: README run instructions work; architecture docs; consistent structure; bus-factor items (hard-coded values, scripts with no explanation).
- [ ] Review using a 12-14 area checklist (build, secrets, security, data rules, errors/logging, architecture, complexity, duplication/dead code, state/async, performance/cost, tests, dependencies, CI/CD, docs/accessibility), scoring per area with evidence.
- [ ] Google code-review lens per change: design, functionality, complexity, tests, naming, comments, style, consistency, docs, overall code health (from the prior research; Google engineering practices guide).
- [ ] For PR review: check that the change matches its description, has tests, migration/rollback notes, and no unrelated edits.
- [ ] AI-generated-code smells (see section below): hallucinated imports/APIs, tautological tests, over-abstraction, dead scaffolding, inconsistent patterns between files, copy-paste with subtle differences, missing error handling, security shortcuts.
- [ ] Generated-vs-handwritten separation respected; FlutterFlow exports treated as generated duplication, but custom code/actions reviewed fully.

**Tools/commands**: `gitleaks git` (`gitleaks detect` is deprecated since v8.19.0 but still works, https://github.com/gitleaks/gitleaks), `trufflehog git file://.`, `madge --circular --extensions ts,tsx src` (ran OK, exits 1 on cycles [tested in sandbox 2026-12-13]), `depcruise`, `semgrep`, `flutter analyze`, `git log --stat`, `git shortlog -sn`, `rg` for patterns (`allow read, write: if true`, `NEXT_PUBLIC_.*(KEY|SECRET)`, `eval(`, `dangerouslySetInnerHTML`, `rejectUnauthorized: false`, `TODO`), Firebase emulator rules tests.

**Pass criteria and thresholds**: 0 Critical Confirmed findings; all areas scored with evidence; no secrets in tree/history; no import cycles in core modules.

**Typical bugs found**: UI directly querying Firestore everywhere; secrets in git history; open rules; missing ownership checks; auth only in the client; no env separation; no dispose; god services; unpinned CI.

**Severity guide**: per global guide. severity = impact x likelihood x reachability. Score suggestion: 100 minus 20/8/3/1 per Critical/High/Medium/Low, cap per area, any Critical caps grade at D (policy, publish formula).

**AI agent feasibility and limits**: F for evidence gathering; P for judgments. Opinions without evidence (SOLID, "should use X") are dropped or marked Inferred.

**Safety**: read-only; redact secrets to 4 chars; never run the app with production credentials.

---

## 133 Build reproducibility

**Goal**: the same commit builds to the same (or functionally identical) artefact from a clean machine/CI, with pinned toolchains and no hidden local state.

**Preconditions**: clean checkout in a container/CI runner; documented build commands; signing materials NOT required for the check.

**Checks**
- [ ] Fresh clone builds with documented steps only: `flutter pub get && flutter build apk --release` / `npm ci && npm run build`; no manual hidden steps.
- [ ] Toolchain pinned and declared: Flutter via FVM/`.fvmrc` or `pubspec` `environment: flutter:`; Dart SDK constraint; Node via `.nvmrc`/`engines`/Volta; Java/Gradle wrapper (`gradle-wrapper.properties`), AGP/Kotlin versions; Xcode/CocoaPods versions noted.
- [ ] Lockfiles committed and honoured (`npm ci`, `pubspec.lock`, `Podfile.lock`, `gradle.lockfile` or dependency locking).
- [ ] Build twice on clean runners; compare artefacts: byte-identical where possible, else compare contents (file lists, hashes of dart AOT snapshot, JS bundle hashes); document sources of nondeterminism (timestamps, absolute paths, signing, build ids).
- [ ] Deterministic inputs: no `latest`/floating base images (Docker `FROM node:20` vs digest), no network fetches of unpinned scripts during build, no git-dependency on moving branch.
- [ ] Env/flavor config: build-time `--dart-define`/env vars documented, secrets injected at CI not committed; separate dev/staging/prod flavors build correctly.
- [ ] Release build behaviours: minify/R8/ProGuard rules, obfuscation with symbol upload (`--obfuscate --split-debug-info`), tree-shaking icons; release build smoke-tested (R8 can strip reflection-used classes; see mobile release testing).
- [ ] Build passes in CI from scratch with cache disabled once; cache cold vs warm times recorded.
- [ ] Version/build number automation (pubspec version+build, git-derived) does not depend on local state.
- [ ] Generated code (`build_runner`, Prisma client, OpenAPI client) either committed consistently or generated in CI with `--delete-conflicting-outputs`; no diff after regenerate.
- [ ] Build warnings count and deprecation warnings (Gradle, Xcode) tracked.
- [ ] Next.js: `next build` deterministic with fixed `NEXT_PUBLIC_*` at build time; no env-dependent build output surprises; standalone output works in container.
- [ ] Docker image builds reproducibly: multi-stage, non-root user, pinned base digest, `.dockerignore`, no secrets in layers (`docker history`).
- [ ] SBOM and provenance/attestation generated for releases where feasible (SLSA level mention as stretch).
- [ ] Artefact size recorded per build (see 134).

**Tools/commands**: `docker run --rm -v $PWD:/src ... flutter build`, `fvm flutter build`, `npm ci && npm run build`, `sha256sum` of artefacts, `diffoscope a.apk b.apk`, `reprotest`, `buildx --provenance`, `gradlew --write-verification-metadata`, GitHub Actions matrix on clean runner.

**Pass criteria and thresholds**: clean-clone build succeeds first try from README; two clean builds match (byte-identical or explained differences limited to signature/timestamps); toolchain versions pinned.

**Typical bugs found**: builds only on dev laptop; unpinned Flutter channel; missing `.env` breaks CI; generated files not committed and not generated; Docker latest tag drift; R8 crash only in release.

**Severity guide**: High = cannot rebuild release from source / release-only crash. Medium = unpinned toolchain, non-deterministic artefacts. Low = warnings.

**AI agent feasibility and limits**: P-F. Needs the SDK installed in the sandbox (Flutter/Android SDK often heavy); iOS builds need macOS. Report "not run" when toolchain unavailable, never guess.

**Safety**: do not use production signing keys or store credentials; use debug/test signing; keep build logs free of secrets.

---

## 134 Dead code / bundle analysis

**Goal**: remove unused code, assets and dependencies, and keep app/bundle size and load cost within budget.

**Preconditions**: build tooling runs; entry points known; generated/test/fixture code classified.

**Checks**
- [ ] Unused exports/files/dependencies detected (`knip`), then each candidate verified: not used via dynamic import, string reference, reflection, framework convention (Next.js pages/app routes, config files), Flutter route tables or generated code; test-only usage downgrades but is not "dead".
- [ ] TS: `ts-prune` or knip for unused exports; `noUnusedLocals`/`noUnusedParameters`; ESLint `no-unused-vars` (`@typescript-eslint/no-unused-vars`).
- [ ] Dart: analyzer `unused_element`, `unused_import`, `unused_field`, `unused_local_variable`, `dead_code`; check public API unused via grep per symbol; `dart pub deps` for unused packages; DCM `check-unused-code/files` (commercial) with lower confidence for community fork.
- [ ] Unused assets: images/fonts/lottie declared in `pubspec.yaml` but not referenced (script grepping filenames); oversized assets (> ~500 KB images, uncompressed PNGs, unused font weights); web `public/` unused files.
- [ ] Commented-out code blocks, unreachable branches behind permanently off flags, old screens not in routing; leftover scaffolding from AI generation (example files, unused providers, placeholder pages).
- [ ] Web bundle: analyze with `@next/bundle-analyzer`/`source-map-explorer`/`vite-bundle-visualizer`/`webpack-bundle-analyzer`; budgets (policy): initial JS <= ~170 KB gzip for key routes (common guidance, unfetched), no single route chunk > ~250 KB gz without reason.
- [ ] Heavy libs: moment, full lodash, charting/PDF/editor libs loaded eagerly; use dynamic import / `next/dynamic` / route splitting; tree-shaking blocked by CommonJS imports or side-effect barrel files.
- [ ] Server code leaking to client bundle; `"use client"` placed too high; large JSON data embedded in bundle; source maps public in production.
- [ ] Images: `next/image` with sizes, modern formats (WebP/AVIF), lazy loading; fonts subsetted.
- [ ] Flutter size: `flutter build apk --analyze-size` / `--target-platform android-arm64`, `appbundle`, DevTools app-size tool; check for unused plugins, large assets, multiple ABI fat APK, debug symbols; budgets: AAB download size policy (e.g. under 30-50 MB for ordinary apps; Play base APK limit 200 MB is a hard cap, from memory unfetched).
- [ ] Flutter web: renderer choice (CanvasKit vs wasm) and initial load size, deferred components (`deferred as`) for heavy screens.
- [ ] Dependencies unused but installed (cross-ref 130); duplicated libs serving same purpose.
- [ ] Verify removal safety: build + tests pass after removing candidate (in a scratch branch) before reporting as Confirmed; otherwise label Inferred.
- [ ] Track size over time (CI check comparing to baseline; `size-limit`, bundlewatch, `bundlesize`).

**Tools/commands**: `npx knip`, `npx ts-prune`, `npx depcheck`, `npx madge --orphans --extensions ts,tsx src` (knip, ts-prune, depcheck and madge all ran OK [tested in sandbox 2026-12-13]; knip lists the config file itself as unused, ignore it), `ANALYZE=true next build` with `@next/bundle-analyzer`, `npx source-map-explorer 'dist/**/*.js'`, `npx size-limit`, `flutter build apk --analyze-size`, `flutter build appbundle --release`, `bundletool`, `dart analyze`, Lighthouse CI, `du -ah assets | sort -h`.

**Pass criteria and thresholds**: 0 unused imports/locals; confirmed-unused files/deps listed (dead code < ~5% of files, policy); bundle/app size within agreed budget and not regressing > 5% per PR (policy).

**Typical bugs found**: unused packages inflating APK; moment.js in bundle; huge unoptimised PNGs; dead screens still compiled; server-only libs in client bundle; whole icon fonts shipped.

**Severity guide**: Medium = large avoidable size causing slow load or store size issues; Low = unused locals/imports/exports. Raise to High only if dead code holds secrets/insecure endpoints, or size breaches a store/performance threshold.

**AI agent feasibility and limits**: F for detection; verification is mandatory because dynamic references create false positives (the most common false-positive source in this type). Never delete code on a client repo without being asked.

**Safety**: experiments on a scratch branch/copy; do not publish source maps or bundle analysis containing secrets.

---

## 135 Documentation accuracy

**Goal**: README, setup docs, API docs, comments and inline examples match the code, so a new developer can run and use the project.

**Preconditions**: docs and code at the same commit; clean environment for following instructions.

**Checks**
- [ ] Follow README setup literally in a clean environment (container or fresh clone): every command works; versions/prerequisites listed are correct; record each step that fails.
- [ ] Env var list in docs equals env vars actually read in code (`rg 'process.env\.' ` / `String.fromEnvironment` vs `.env.example`); no secrets in docs.
- [ ] Documented commands/scripts exist (`package.json` scripts, Makefile, melos, fastlane lanes).
- [ ] API docs (OpenAPI/Swagger/Postman) match live behaviour: see 39 (conformance check results feed here).
- [ ] Documented features/routes/screens/roles exist; undocumented major features noted.
- [ ] Architecture docs/diagrams reflect current folder structure and dependencies; dead references to removed services.
- [ ] Code comments vs behaviour: spot check complex functions, TODO/FIXME, comments that contradict code; public API doc comments (`///` in Dart, TSDoc) present on exported symbols and accurate param names (`@param` for nonexistent params; ESLint `jsdoc/check-param-names`).
- [ ] Inline code examples in docs compile/run (doctest, extract and run snippets).
- [ ] Links in docs resolve (`lychee`, `markdown-link-check`); screenshots current.
- [ ] CHANGELOG/release notes match version and notable changes; versions in README/pubspec/package.json consistent.
- [ ] Deployment/runbook docs: steps match actual CI/CD and infra; backup/restore doc matches reality (see 51).
- [ ] Data model/ERD docs match schema (generate from Prisma/DDL and diff).
- [ ] Onboarding time check: time-to-first-run recorded; missing prerequisites listed.
- [ ] Accessibility/legal docs not in scope here; privacy-policy-vs-data-collection is separate (compliance types).
- [ ] AI-generated docs smells: confident descriptions of nonexistent functions/flags, boilerplate README with placeholder text, copied sections from another project, wrong package names.

**Tools/commands**: clean Docker container, `lychee README.md docs/`, `markdown-link-check`, `typedoc`/`dart doc` build with warnings, `eslint-plugin-jsdoc`, `redocly lint`, `rg` for env vars, `git log -1 --format=%cd -- README.md` (staleness vs code churn).

**Pass criteria and thresholds**: setup instructions reproduce a running app with 0 undocumented steps; 0 broken links; env-var doc coverage 100% of required vars; API docs pass conformance.

**Typical bugs found**: README commands outdated after refactor; missing env vars; Swagger describes fields API no longer returns; stale architecture diagram; dead links; wrong ports.

**Severity guide**: Medium = setup docs that block onboarding or API docs that mislead integrators. Low = typos, stale screenshots, cosmetic doc gaps. High only if wrong docs cause unsafe operation (e.g. runbook tells to drop production DB).

**AI agent feasibility and limits**: F for execution of documented steps and consistency checks; P for judging clarity. Cannot validate steps needing private credentials.

**Safety**: do not run documented destructive commands (reset, drop, deploy) against real environments; mask secrets in captured logs.

---

## Cross-cutting for 127, 128, 132, 134, 135: AI-generated-code smells and verification gate

AI-generated-code smells to scan for (each needs evidence):
- [ ] Hallucinated packages, imports, methods or config keys (compile/analyzer errors, registry lookup fails).
- [ ] Invented or outdated API usage (deprecated Flutter widgets such as `WillPopScope`, `RaisedButton`; old Firebase v8 web API in v9+ projects; Next.js pages/app-router mixing).
- [ ] Tautological or assertion-free tests; tests asserting mocks; snapshot-everything tests.
- [ ] Over-engineering: unnecessary abstractions, factories, interfaces with one implementation, wrapper layers that add nothing.
- [ ] Copy-paste near-duplicates across screens/routes with small drifting differences.
- [ ] Missing or generic error handling (`catch (e) { print(e); }`), swallowed promises, no timeouts.
- [ ] Security shortcuts: hard-coded keys, `cors({origin:'*'})`, `allow if true`, JWT without expiry, `rejectUnauthorized:false`, client-side-only authorisation, string-concatenated SQL/`$queryRawUnsafe`.
- [ ] Leftover scaffolding and TODO placeholders, mock data in production paths, `console.log`/`print` debugging.
- [ ] Inconsistent conventions across files (naming, state management approach, error style) from multiple generation sessions.
- [ ] Stale or fabricated comments/docs describing behaviour code lacks.
- Evidence note: the prior research cited arXiv 2603.28592 for AI-assisted-commit smell rates (89.3% of 484,366 issues were code smells; 7.5-14.8% of commits introduced an issue; 22.7% survived). I could not re-fetch it in this session; treat the figures as Unverified and do not repeat them in client reports without re-checking.

Verification gate (keeps false positives out); apply to every code-quality finding before it is Confirmed:
- [ ] 1 Evidence captured: file, line range, snippet, and the exact command/tool output (with tool version).
- [ ] 2 Re-read in surrounding context (full function, callers) to rule out misreading.
- [ ] 3 Reachability traced: is the code on a production path (route registered, screen navigable, function exported and used)?
- [ ] 4 Exclusion check: generated, vendored, test-only, fixture, example, behind a permanently-off flag, migration/legacy -> exclude or downgrade one level.
- [ ] 5 Framework guarantee check: React escapes JSX; Prisma parameterises (except `$queryRawUnsafe`/`$executeRawUnsafe`); Firebase client API keys are public by design; Express 5 handles async errors (Express 4 needs wrapper; check installed version); Dart null-safety makes some `!` provably safe.
- [ ] 6 Reproduce where cheap (run failing test, curl, emulator rule test, build); a reproduced finding is Confirmed, a read-only suspicion is Inferred.
- [ ] 7 Determinism: re-run the tool once; drop findings that vanish (flaky analysis).
- [ ] 8 Label: Confirmed / Inferred / Dropped. Inferred goes in a separate appendix, is never scored, and states what would confirm it.
- [ ] 9 Redact secrets (first 4 chars only); no PII in snippets.
- [ ] 10 Dedupe to one finding per root cause with a count of occurrences; group generated-code duplication as a single Low.
- [ ] 11 Severity = impact x likelihood x reachability; justify in one sentence.
- [ ] 12 Report what was not checked and which tools could not run.

## 173 Supply-chain and CI/CD pipeline hardening
**Goal**: Verify that the way the product is built, signed and shipped cannot easily be tampered with, and that provenance is known.
**Preconditions**: Repo and CI config readable (`.github/workflows`, `Dockerfile`, build scripts); lockfiles; release process description; extends 22, 85, 130, 133.
**Checks**
- [ ] Pinned versions: GitHub Actions pinned to a commit SHA (not `@main`/`@v1` tags for third-party actions), base images pinned by digest, lockfile committed and used (`npm ci`, `pip install --require-hashes`).
- [ ] Workflow permissions: `permissions:` set to least privilege (`contents: read`), no `pull_request_target` running untrusted PR code with secrets, no `${{ github.event.* }}` injected into `run:` shell, secrets only in CI secrets, not echoed.
- [ ] Install scripts and dependencies: `ignore-scripts` policy or reviewed, no packages from unknown registries or git URLs, typosquat and invented-package check on newly added package names (does it exist, age, downloads, maintainers).
- [ ] SBOM: generate (`syft dir:. -o cyclonedx-json` or `cdxgen`) (unverified) and scan it (`grype`, `osv-scanner`); keep SBOM with the release.
- [ ] Signing and provenance: release artifacts signed (cosign/sigstore, Play App Signing, Apple signing), build provenance (SLSA level noted), reproducible build check (see 133).
- [ ] Branch protection: required reviews and status checks, no direct push to release, force-push disabled, CODEOWNERS for CI files, 2FA for maintainers; release tokens scoped and rotated.
- [ ] Secrets in CI: gitleaks over history and workflow files; deploy keys read-only where possible; OIDC to cloud instead of long-lived keys.
**Tools/commands**: `gh api repos/<o>/<r>/branches/<b>/protection` (read-only), `actionlint`, `zizmor` (unverified), OpenSSF `scorecard` (unverified), `syft`, `grype`, `osv-scanner`, `npm audit signatures`, `gitleaks`.
**Pass criteria and thresholds**: No third-party action unpinned, no workflow with write-all permissions, branch protection on the release branch, SBOM produced, signing in place or listed as a finding.
**Typical bugs found**: `@main` actions; `pull_request_target` with checkout of PR head; secrets printed in logs; unpinned `latest` base images; build from a developer laptop; debug-signed release; missing lockfile.
**Severity guide**: Critical when untrusted code can read production secrets; High for unpinned actions on a release path or no branch protection; Medium for missing SBOM/provenance.
**AI agent feasibility and limits**: F for static review of config and read-only API; settings only visible to admins are Inferred.
**Safety**: Read-only; never run a workflow or push to the repo; do not run build scripts from untrusted repos outside a sandbox; no tokens in output.

## 178 Caching
**Platform coverage:** web = this section + 178.W; mobile apps = 178.M; Flutter = 178.M (Flutter group); React Native = 178.M (React Native group); native Android = 178.M (Native Android group); native iOS = 178.M (Native iOS group); Firebase offline = 178.M (Firebase group). Load the sub-sections that match the stack profile.
**Goal**: Every cache layer (browser, HTTP/CDN, service worker, server, mobile) serves fresh data when it must, stale data only when intended, never one user's or tenant's data to another, and clears correctly on logout, role, language and data changes.
**Preconditions**: Staging or local build with test accounts for at least two users, two tenants and two roles; access to response headers (DevTools, `curl -I`, proxy); server cache access (Redis/in-memory keys) on staging; a real or emulated mobile build for app caches; seed data you may change; see also 155 (invalidation of caches and search index), 81 (offline/sync), 146 (tenant isolation), 114 (deployment verification), 140 (clock/time zone).
**Checks**
Major (data exposure and wrong data)
- [ ] Authenticated and personalised pages and APIs send `Cache-Control: private` or `no-store`; none is `public` and none has only `max-age`. A cookie alone does not make a response private [V https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching].
- [ ] Shared cache (CDN, reverse proxy, API gateway) never stores a response that depends on `Authorization`, a cookie or a session; request the same URL as user A then user B (and anonymous) and compare bodies and the CDN `Age`/`X-Cache`/`CF-Cache-Status` header.
- [ ] Server cache keys include user id, tenant/company id, role, locale and any permission scope that changes the response (`feed:{tenant}:{user}:{lang}`); a key built only from URL or entity id is a finding.
- [ ] Role change, permission removal, suspension and tenant switch: the next request shows the new role's data and menus, with no old admin data left in client, CDN or server cache.
- [ ] Logout clears in-memory state, persisted stores (localStorage, IndexedDB, SQLite, Hive, SharedPreferences, secure storage as intended), image cache of private images, service-worker caches with private responses and any query cache (React Query `queryClient.clear()`, SWR cache, Apollo `clearStore`); then log in as another user and confirm no previous data flashes.
- [ ] Back button after logout does not show a protected page from the browser cache or bfcache; sensitive pages use `no-store` (note `no-store` can disable bfcache; confirm the trade-off was a choice) [V https://web.dev/articles/bfcache].
- [ ] Sensitive data (tokens, PII, invoices, health or payment data) is not in any shared cache, CDN, proxy log, public object storage or an unencrypted app cache file; check with a second account and by listing cache storage.
- [ ] Cache poisoning: `Host`, `X-Forwarded-Host`, `X-Forwarded-Proto`, `X-Original-URL` and unkeyed query/header values are not reflected into a cacheable response; the cache key matches everything that changes the response. Test only the own staging, with a unique cache-buster per probe so nothing real is poisoned.
- [ ] `Vary` is correct: response that differs by `Accept-Language`, `Accept-Encoding` or `Origin` carries it; no `Vary: User-Agent` or `Vary: Cookie` on a CDN-cached asset (fragments the cache) [V MDN page above]; `Vary: Origin` present when CORS origin is echoed.
Core behaviour
- [ ] Create, update and delete: the list, detail, counts, search and dashboards show the change immediately without manual refresh (UI-to-server truth, see 175); check each surface that shows the entity.
- [ ] After update, a hard reload and a second session both show the new value (the oracle ladder rung 3); the old value does not return after a background refresh.
- [ ] Language change: all cached strings, server-rendered pages, push text and API error text switch; cache key includes locale.
- [ ] Mutation then immediate read (read-your-writes): no stale read from a replica or cache for the author for at least the TTL window; document the staleness the product accepts.
- [ ] Optimistic cache update rolls back on error (see 180); a failed mutation leaves no phantom item in the cache.
- [ ] Deleted item: detail URL returns 404/empty state, not the cached page; deleted images no longer served from CDN after purge.
HTTP caching
- [ ] Static hashed assets (`app.3f9a1c.js`) use `Cache-Control: max-age=31536000, immutable`; HTML and API responses do not [V MDN: immutable prevents revalidation on reload].
- [ ] HTML entry point is `no-cache` (revalidate) or short `max-age`; after a deploy a normal reload loads the new bundle, not an old one (see 114).
- [ ] Every cacheable response sets `Cache-Control` explicitly; responses with none get heuristic caching (about 10% of time since `Last-Modified`) [V MDN]; flag them.
- [ ] `ETag` or `Last-Modified` present on cacheable resources; a conditional request (`If-None-Match`) returns `304 Not Modified` with no body, and `200` with the new body after change [V MDN]. Weak vs strong ETag behaviour with gzip/brotli and across servers behind a load balancer (same ETag on all nodes).
- [ ] `stale-while-revalidate` and `stale-if-error` (if used): stale body served inside the window, background refresh happens, the next load is fresh, and after the window the browser waits for network; the directive is paired with `max-age` [V https://web.dev/articles/stale-while-revalidate]; `stale-if-error` behaviour: unverified.
- [ ] `s-maxage` and CDN TTL differ intentionally from browser `max-age`; purge or surrogate-key invalidation after publish works and is measured (seconds until all edges serve new) (unverified, product specific).
- [ ] Compression and `Vary: Accept-Encoding`: no gzip body served to a client that did not ask for it.
- [ ] Range requests, redirects (301 are cached hard; 302/307 are not by default) and error responses (404/500 cached by CDN with a long TTL = finding).
- [ ] Cookie-setting responses are not cached publicly; `Set-Cookie` never appears on a CDN-cached response.
Browser, service worker, bfcache
- [ ] Service worker: versioned cache names, old caches deleted on `activate`, update flow (new worker waits or `skipWaiting` with user prompt), no stale shell after release; test with DevTools Application > Service Workers "Update on reload" off and a real deploy.
- [ ] Service worker never caches authenticated API responses by URL only, and POST/PUT/DELETE are not cached; offline fallback page works; cache storage size bounded.
- [ ] bfcache: DevTools Application > Back/forward cache "Run Test", and `pageshow` `event.persisted` check; page restored from bfcache refreshes stale data (token, cart count, notifications) and does not show a logged-out user's data [V https://web.dev/articles/bfcache].
- [ ] Browser back/forward and "reopen closed tab" show correct, current state for forms and lists; no stale form values for sensitive fields (`autocomplete` policy).
- [ ] Disabled-cache run (DevTools Network "Disable cache") and a clean profile both work; first visit vs repeat visit vs hard reload behave the same functionally.
Server cache
- [ ] TTL correctness: entry expires at the stated TTL (use a short test TTL on staging); TTL not extended on every read unless designed (sliding vs absolute); negative results (404/empty) cached for a short time only.
- [ ] Invalidation on write covers every key that includes the entity (list, detail, counts, search, per-tenant, per-language, per-role); write-through vs delete-on-write chosen and consistent; fails safe when Redis is down (falls back to DB, no 500 storm).
- [ ] Cache stampede: expire a hot key and fire a small parallel burst (staging, capped, at most 10-20 parallel); only one rebuild happens (lock, single-flight, jittered TTL, or stale-while-revalidate), DB load does not spike.
- [ ] Cache warming and cold start: first request after deploy or Redis flush is correct (just slower); warm-up job does not load private data into a shared key; cold-cache p95 measured.
- [ ] Eviction policy and memory: `maxmemory` and policy set, hit ratio observable, no unbounded key growth (user-specific keys with no TTL); big values capped.
- [ ] Database query cache or ORM second-level cache never returns rows across tenants and is invalidated on write in other processes (multi-instance setup).
- [ ] Serialization: cached object schema versions across a deploy (old cached shape read by new code) do not crash; cache key includes a version or is flushed on deploy.
Mobile and app caches
- [ ] HTTP client cache in the app (Dio cache interceptor, OkHttp cache, URLSession cache, Apollo/React Query/SWR) respects server `Cache-Control` and does not cache private data past logout [V concept; per library: unverified].
- [ ] React Query / SWR / Apollo: `staleTime`, `gcTime`/`cacheTime`, refetch on focus/reconnect, query keys include user and filters; after mutation `invalidateQueries` hits the right keys; persisted query cache has `maxAge` and a buster (unverified, library docs).
- [ ] Image cache (`cached_network_image`, Glide, Coil, SDWebImage, Kingfisher, FastImage): image URL changed on update gets new bitmap (versioned URL or cache key), private images are not shared between users, cache has a size cap and eviction (unverified, per library).
- [ ] Persisted offline cache (SQLite, Hive, Isar, Realm, WatermelonDB, Room): schema migration keeps or safely clears the cache after app update; corrupted DB recovers; data encrypted if sensitive; scoped per user.
- [ ] Offline-first: with network off the cached screens open instantly with a "last updated" cue; on reconnect they refresh without restart; offline writes queue and merge (see 81).
- [ ] Clear cache and clear storage (Android Settings > Storage, iOS offload/delete, in-app "clear cache"): app still starts, shows login or empty state, no crash from missing files or DB, no loop at splash.
- [ ] Cache size growth: after a long session and 500+ images, cache directory size stays under the cap and shrinks by policy; check `adb shell run-as <pkg> du -sh cache` on a debuggable build (unverified path details).
- [ ] Pull-to-refresh bypasses the cache and fetches fresh data; the refresh indicator ends; error on refresh keeps cached data visible with a message.
- [ ] Time-based expiry vs device clock: set device time forward/back by days (own emulator only); TTLs based on device time do not break (cache never expiring, or expiring at once, or token/cache confusion); server timestamps preferred for freshness (see 140).
- [ ] Deployment: after a release, old app versions with old cached shapes still work (see 42, 90); web users with an old tab get a "new version" prompt or a safe reload; chunk-load errors after deploy are handled (old `main.js` asking for deleted chunks).
- [ ] Deep link or push opens a screen from a stale cache: data is refetched and the right user context is used.
Minor and privacy
- [ ] Private data not left in OS-level caches: app switcher screenshot, keyboard autocomplete, clipboard, share-sheet previews, notification content (see 33, 32).
- [ ] Cache headers on error pages, 401/403 and login redirects are `no-store`; a cached 401 does not lock out a user after login.
- [ ] Cache observability: hit/miss/stale counters, `Age` header, logs show cache status; no cache key or personal data in logs.
- [ ] Feature flags and remote config caches refresh on the stated interval and after login/logout; an old flag value does not keep a removed feature on.
**Tools/commands**: `curl -sI <url>`; `curl -s -H 'If-None-Match: "<etag>"' -o /dev/null -w '%{http_code}\n' <url>` (expect 304); DevTools Network (Disable cache, Size column "(disk cache)/(memory cache)", Response Headers), Application panel (Cache Storage, Service Workers, Back/forward cache); `redis-cli --scan --pattern 'feed:*'`, `redis-cli TTL <key>`, `redis-cli INFO stats` (keyspace_hits/misses) (unverified); Playwright `page.route` to count requests and `context.clearCookies()`/new context per user [V https://playwright.dev/docs/network]; Lighthouse "Serve static assets with an efficient cache policy"; mitmproxy to inspect headers; `adb shell pm clear <pkg>` (own emulator only) to clear storage.
**Pass criteria and thresholds**: No personalised response is publicly cacheable; no cross-user/tenant leak in any layer; every create/update/delete/logout/role/language change visible on all surfaces within the stated staleness limit (default expectation: immediately for the actor, within the documented TTL for others); hashed assets immutable and HTML revalidated; cache size bounded; stampede test shows one rebuild. TTL numbers are product decisions: record them in intake.
**Typical bugs found**: CDN caching an authenticated API response (user B sees user A's data); cache key without tenant id; list not refreshed after create or delete; old bundle after release (white screen, chunk 404); service worker serving a stale shell forever; image not updating after avatar change; logout leaves previous user's data in the persisted store; token cached longer than its expiry; 404 cached for a day; Redis flush causing a DB meltdown; app crash after clearing storage; cache growing to GBs.
**Severity guide**: Critical = another user's or tenant's data served from any cache; High = stale or wrong data in a core or money flow, private data cached publicly, old bundle breaking the app after deploy; Medium = stale list after write, missing invalidation on a secondary screen, unbounded cache growth; Low = missing headers on non-sensitive assets, cosmetic stale image.
**AI agent feasibility and limits**: F for header checks, two-user leak tests, invalidation after CRUD, service worker and bfcache checks in the agent's own browser; P for server-cache internals (needs Redis/DB access on staging) and for CDN purge timing; CDN edge behaviour from several regions and real mobile OS cache eviction need a human or hosted devices (label Inferred).
**Safety**: Staging or local only for any state-changing or burst test; stampede bursts capped (at most 10-20 parallel) and never on production; read-only header checks are allowed on production; do not flush shared Redis or purge a shared CDN you do not own; poisoning probes only on the own staging with unique cache-buster keys; clear storage and shift the clock only on the agent's own emulator/browser context, never on the user's devices; no personal data in the report.

### 178.M Mobile app caching (Flutter, React Native, native Android, native iOS, Firebase)
**Use with** the 178 body above (headers, per-user keys, stampede still apply to the API the app calls). Run on the agent's own emulator/simulator or a test build; label every result with the library version, OS version and build mode.
**Checks**
Flutter
- [ ] `cached_network_image` / `flutter_cache_manager`: an image whose content changed (avatar, product photo) is shown fresh after the URL gets a version/`cacheKey` change; with the same URL and no key change the stale bitmap is a finding. Inspect which key is used (`cacheKey:` argument) (unverified, library docs).
- [ ] `flutter_cache_manager` limits: the cache manager in use has `stalePeriod` and `maxNrOfCacheObjects` set on purpose (defaults are library-specific: unverified); after 500+ images the cache folder stays bounded (`adb shell run-as <pkg> du -sh cache` on a debuggable build).
- [ ] Private images (chat media, invoices, KYC documents) use a separate cache manager or are cleared on logout (`DefaultCacheManager().emptyCache()` or the custom manager's `emptyCache()`) (unverified API detail); log in as user B and confirm user A's images never show, even for a frame.
- [ ] `dio_cache_interceptor`: `CacheOptions.policy` per endpoint is deliberate (`request` honours server headers; `forceCache`/`refreshForceCache` ignore them: flag on any private or fast-changing endpoint), `maxStale` is bounded, `keyBuilder` includes user id and locale, and the store is cleared on logout (`CacheStore.clean()`) (unverified, package docs).
- [ ] HTTP header handling in the app: a `304 Not Modified` is not treated as an error by Dio (`validateStatus`) and does not blank the screen; `ETag`/`If-None-Match` round trip works; `Cache-Control: no-store` responses are not written to the persisted store; `Vary: Accept-Language` respected after a language change (unverified for each client).
- [ ] The plain `http` package and `dart:io` `HttpClient` have no HTTP cache of their own (unverified): confirm which layer actually caches, so "the server sends max-age" is not assumed to be honoured.
- [ ] Hive / Isar / sqflite / drift: the cache is scoped per user (box name, `user_id` column, or one database file per user); logout deletes or clears it (`box.clear()`, `deleteBoxFromDisk`, delete the SQLite file, drift `delete(table).go()`); after logout the reactive streams emit empty, not the old rows.
- [ ] Sensitive cached data (tokens, PII, financial or health data) is not stored in plain Hive/SharedPreferences/SQLite: encrypted box (`HiveAesCipher` with a key kept in secure storage), SQLCipher, or not cached at all (unverified, library docs; see 32).
- [ ] Schema migration after app update: install the previous release build with real cached data, upgrade in place (`adb install -r`), open the app: Hive adapter `typeId`s unchanged, drift `schemaVersion` plus `MigrationStrategy`, sqflite `onUpgrade`, Isar schema change handled; no crash, no silent loss of unsynced offline writes (see 74).
- [ ] Corrupted or truncated cache file (replace the DB or box file with garbage on the own emulator via `adb shell run-as`): the app recovers by recreating the cache and refetching, not by crashing at splash.
- [ ] Riverpod: providers that hold user data are `autoDispose` or are invalidated (`ref.invalidate`, `ref.refresh`, container disposal) on logout and account switch; `family` providers are keyed by user id; a `keepAlive` provider never keeps user A's data for user B.
- [ ] Bloc/Cubit and singletons: blocs created above the auth boundary, `get_it` singletons, static fields, repositories with in-memory maps and `HydratedBloc` storage are reset on logout (`HydratedBloc.storage.clear()`) (unverified); grep for `static` caches.
- [ ] `SharedPreferences`: logout removes user keys but keeps intentional device settings (language, onboarding flag); no token or PII stored there.
- [ ] Pull-to-refresh and "retry" bypass the app cache (`forceRefresh`/`CachePolicy.refresh`) and update the persisted copy; a failed refresh keeps the cached data visible with a message.
React Native
- [ ] TanStack Query: query keys include user id and filters; `staleTime` and `gcTime` are deliberate; `queryClient.clear()` (or `removeQueries`) runs on logout and account switch; persisted cache: `maxAge` default is 24 h, a `buster` string is changed when the data shape changes, and `gcTime` is set at least equal to `maxAge` or the persisted cache is dropped early [V https://tanstack.com/query/latest/docs/framework/react/plugins/persistQueryClient].
- [ ] React Native has no browser window focus: `focusManager` is wired to `AppState` and `onlineManager` to NetInfo, so queries refetch on app resume and reconnect; check that a resume after 10 minutes refetches and a resume after 5 seconds does not storm (unverified, library docs).
- [ ] TanStack persister storage choice: `AsyncStorage` persister throttles writes (about 1 per second [V page above]); large query data is not written on every change; sensitive queries are excluded with `dehydrateOptions.shouldDehydrateQuery` [V page above for `dehydrateOptions`].
- [ ] SWR: cache keys include user id; logout clears the cache (`mutate(() => true, undefined, { revalidate: false })` or a fresh `SWRConfig` `provider`) (unverified); custom persisted provider has a size cap and version; `revalidateOnFocus`/`revalidateOnReconnect` wired to RN events.
- [ ] Apollo Client: `client.clearStore()` (no refetch) or `resetStore()` (refetch active queries) on logout, never left out; `fetchPolicy` per query is deliberate (`cache-first` default, `cache-and-network`, `network-only`); `typePolicies` `keyFields`/`merge` for paginated fields; `apollo3-cache-persist` has a size and a schema version (unverified, library docs).
- [ ] MMKV: separate instance id or `clearAll()` on logout for user data, encryption key stored in Keychain/Keystore (not hard-coded), synchronous read at cold start measured; AsyncStorage: values are strings (JSON parse errors handled), total size stays small (a roughly 6 MB default limit on Android (unverified)), only own keys removed on logout (`multiRemove`).
- [ ] `react-native-fast-image`: `source.cache` mode (`immutable`, `web`, `cacheOnly`) matches how the server versions images; `FastImage.clearMemoryCache()` and `clearDiskCache()` on logout for private images; a replaced image with the same URL is a finding under `immutable` (unverified, library docs). Plain `Image` caching differs per platform (unverified).
- [ ] Redux Persist and Zustand persist: `persistor.purge()` on logout, `version` plus `migrate` for shape changes, whitelist excludes tokens and sensitive slices, rehydration finishes before the first protected render (no flash of old user).
- [ ] OTA JS updates (CodePush, EAS Update): after a bundle update the persisted store, query cache and MMKV data still match the new code; a rollback to the old bundle reads data written by the newer one without crash (see 90).
- [ ] RN `fetch`/XHR use the platform HTTP stack: confirm whether Android (OkHttp) and iOS (NSURLSession/URLCache) cache responses for the app and clear that cache on logout (unverified; check native init code).
Native Android
- [ ] OkHttp `Cache(directory, maxSize)`: size set, directory is `cacheDir`; OkHttp is a private cache, so responses to authenticated requests can be stored when headers allow: logout calls `client.cache?.evictAll()` (run off the main thread); `CacheControl.FORCE_NETWORK` used for pull-to-refresh; a network interceptor that rewrites `Cache-Control` on private responses is a finding (unverified, OkHttp docs).
- [ ] Room: every schema bump has a `Migration`; `fallbackToDestructiveMigration()` in a release build is a finding unless the table is a pure cache; `exportSchema = true` and `MigrationTestHelper` tests exist; per-user rows or `clearAllTables()` on logout (not on the main thread) (unverified, Room docs).
- [ ] Coil / Glide: memory and disk cache sizes set; versioned `diskCacheKey`/`signature` so changed images refresh; logout clears (`imageLoader.memoryCache?.clear()`, `diskCache?.clear()`; Glide `clearMemory()` on main and `clearDiskCache()` on a background thread) (unverified, library docs).
- [ ] Data in `cacheDir` may be deleted by the OS or by "Clear cache" at any time: nothing essential (drafts, unsent orders, tokens) lives only there; app starts when `cacheDir` is empty.
- [ ] Auto Backup and device transfer: `android:allowBackup`, `android:fullBackupContent` or `dataExtractionRules` exclude databases, SharedPreferences and caches that hold tokens or PII; `EncryptedSharedPreferences`/Keystore-bound data restored to a new device throws a decrypt error (for example `AEADBadTagException`) that the app must catch and treat as logged out (unverified exception name; test with `adb shell bmgr` on the own emulator).
- [ ] Background refresh: WorkManager periodic work (minimum interval 15 minutes (unverified)) refreshes the cache with constraints (network, battery not low); data is current when the user opens the app; Doze and App Standby delays are accepted and the UI still refreshes on open.
- [ ] WebView in the app: `CookieManager.removeAllCookies`, `WebStorage.deleteAllData()` and `webView.clearCache(true)` on logout; a second user does not inherit the web session (unverified, Android docs).
Native iOS
- [ ] `URLCache`: capacity set in memory and on disk; `URLSessionConfiguration.requestCachePolicy` deliberate; private data uses `.ephemeral` configuration or `URLCache.shared.removeAllCachedResponses()` on logout; `Cache-Control: no-store` honoured; a response cached with `Authorization` is a finding (unverified, Apple docs).
- [ ] Core Data / SwiftData: lightweight or staged migration with model versions tested from the previous release; a failed store load recovers (delete and rebuild the cache store, keep unsynced writes); per-user store or a purge on logout (`destroyPersistentStore`); file protection class set on the store (unverified).
- [ ] Kingfisher / SDWebImage: memory and disk limits (`diskStorage.config.sizeLimit`, `SDImageCache` `config.maxDiskSize`), cache key or version for changed images, `clearCache()`/`clearMemory()`/`clearDisk()` on logout for private images (unverified, library docs).
- [ ] Keychain survives app deletion and reinstall on iOS by default (unverified; confirm per accessibility class): on first launch after install, a stale token from the previous install is detected (first-run flag in `UserDefaults`) and cleared or revalidated; accessibility class and iCloud sync flag chosen on purpose (`...ThisDeviceOnly` for tokens).
- [ ] iCloud/iTunes backup: databases and caches that must not be backed up use `isExcludedFromBackup` or live in `Library/Caches`; the OS may purge `Caches` under storage pressure, so the app tolerates a missing cache (unverified).
- [ ] App Group and extension caches (widgets, share extension, notification service extension) are cleared on logout too; a widget does not keep showing user A's data after logout.
- [ ] `WKWebView`: `WKWebsiteDataStore.default().removeData(ofTypes:modifiedSince:completionHandler:)` on logout, or a `nonPersistent()` store for sensitive sessions (unverified, Apple docs).
- [ ] Background App Refresh and silent push (`content-available`) are best-effort and throttled by the OS: the app never relies on them for correctness and refetches on foreground.
Firebase offline persistence
- [ ] Firestore persistence defaults: enabled on Android and Apple platforms, disabled on web unless `enablePersistence`/persistent cache is configured [V https://firebase.google.com/docs/firestore/manage-data/enable-offline]; record the setting in use and the cache size setting (`cacheSizeBytes`; the default threshold value is unverified).
- [ ] Cache vs server: screens show a "cached / offline" cue when `snapshot.metadata.isFromCache` is true; a `get()` with source `server` is used for pull-to-refresh and for money or permission-critical reads; a listener's first cache snapshot followed by the server snapshot does not flicker or briefly show deleted documents (unverified API names per SDK).
- [ ] Security rules protect the server, not the local cache: after user A logs out on the device, user B must not be able to read A's cached documents; confirm the app calls `terminate()` then `clearPersistence()` (names per SDK, unverified) or uses per-user instances, and test A to B on the same emulator.
- [ ] Queued offline writes at logout or account switch: pending writes of user A are not sent under user B and are not silently dropped without a warning; test with airplane mode, write, logout, login as B, reconnect.
- [ ] Realtime Database: `setPersistenceEnabled(true)` is called once before first use (unverified), `keepSynced` only on small paths, and the persisted data is cleared on logout.
- [ ] Remote Config and feature flags: fetch interval (the 12-hour default is unverified) lets a disabled feature stay on; after login/logout and on app update the config refreshes; `fetchAndActivate` result handled when offline.
Cross-cutting lifecycle and OS behaviour
- [ ] Stale data after app update: cached JSON and DB rows written by version N-1 are read by version N; cache keys carry a schema/app version; unknown or missing fields do not crash; an old cache is purged when it cannot be read (see 42, 90).
- [ ] After logout and after account switch (A to B and A to A on another tenant): lists, counts, avatars, search history, drafts, recent items, badge counts and push topics are all B's; no flash of A's data on the first frame; verify with two seeded accounts and screenshots at 100 ms intervals.
- [ ] After language change (in-app and OS): cached strings, server content keyed by locale, category names, push text, `Accept-Language` header, image text and persisted lists switch without a reinstall (see 61).
- [ ] After reinstall or restore: Android Auto Backup and iOS Keychain can bring back tokens or settings; the app handles restored but invalid state (expired token, missing files, different device id) by re-login or resync, not a crash or a loop (see 74).
- [ ] After device clock change (forward and back by days, own emulator only: `adb shell settings put global auto_time 0`, then set the date in Settings; the simulator follows the host clock, so use an app-level fake clock there) (unverified commands): TTL logic, token expiry and "last updated" labels stay correct; server time preferred (see 140).
- [ ] Push-triggered cache invalidation: a data push (for example `order_updated`) while the app is foreground, background and killed leads to a refetch of the affected cache entry on next open; the push payload itself is not trusted as the data; use the project's staging FCM/APNs and a test device token only.
- [ ] Cache size limits and a "Clear cache" option in settings: shows the size, asks to confirm, removes only caches (images, HTTP, temp files), keeps login and unsynced data, and the app works afterwards; automatic eviction keeps total size under the stated cap after a long session.
- [ ] Sensitive data in caches, backups and keychain: list every store with `adb shell run-as <pkg> ls -R` on a debug build or an iOS simulator data folder listing; grep for token, email, card patterns; app switcher snapshot is blurred on sensitive screens (see 32, 33).
- [ ] Cold start from cache: kill the app, relaunch offline and online; cached content is on screen at the first frame or within the project's target, then updates quietly with no flicker or scroll reset; an empty cache shows a skeleton, not a blank screen (see 103, 180).
- [ ] Offline mode: airplane mode (own emulator: `adb shell cmd connectivity airplane-mode enable` (unverified)) with warm cache shows cached screens with an offline cue; writes queue; on reconnect data refreshes without restart and the cue disappears (see 81).
- [ ] WebView-based screens (payment pages, help centre, embedded dashboards): HTTP cache, cookies, localStorage and IndexedDB are cleared at logout; `Cache-Control` of the embedded site is correct; offline shows a native error, not a browser error page.
- [ ] Process death with a warm cache: kill the process (`adb shell am kill <pkg>` while backgrounded (unverified)), return; state and data come from cache/saved state without a login loop.
**Tools/commands**: `adb shell run-as <pkg> ls -R /data/data/<pkg>` and `du -sh cache` (debug builds only); `adb install -r old.apk` then `adb install -r new.apk` for upgrade tests; `adb shell pm clear <pkg>` (own emulator only); Android Studio App Inspection (Database Inspector, Network Inspector); Flutter DevTools Network and Memory; Charles/mitmproxy for header and 304 checks; React Query DevTools and Flipper/React Native DevTools network (unverified); Xcode Instruments Network and file activity, `xcrun simctl get_app_container booted <bundle-id> data` (unverified) to list simulator files; Firebase Emulator Suite for Firestore tests.
**Pass criteria and thresholds**: No cross-user data after logout or account switch on any store; every persisted cache has a version, a size cap and a clear-on-logout rule; upgrade from the previous release keeps or safely clears data; changed images and data refresh; offline and cold start show cached data with a cue; sensitive data not in plain stores or backups. TTL and size numbers are product decisions from intake.
**Safety**: Own emulator/simulator and test builds only; clock changes, `pm clear`, airplane mode and file edits only on the agent's own emulator; real devices only with the owner's explicit approval and restored afterwards; staging or local backend and Firebase emulator; never clear or write production Firestore; send test pushes only to the agent's own test token; mask tokens in evidence; precedence line of SKILL.md section 0 applies.

### 178.W Web caching (additions: service worker details, CDN, bfcache, Next.js, TanStack/SWR, hashed assets)
**Checks**
- [ ] Service worker strategy per route: shell and static assets cache-first, API network-first or stale-while-revalidate, auth and payment routes network-only; Workbox (or hand-written) routes tested with DevTools Application > Service Workers and an offline reload; navigation preload enabled where used (unverified).
- [ ] Service worker update flow: new worker installs and waits, `skipWaiting`/`clients.claim` use is deliberate, the user sees a "new version" prompt, and two tabs on different versions do not corrupt each other's cache or IndexedDB schema; call `registration.update()` after a deploy and confirm the new shell loads.
- [ ] Cache Storage quota and cleanup: `navigator.storage.estimate()` shows growth bounded; `caches.keys()` after three releases lists only the current version; logout deletes private entries (`caches.delete`) and `localStorage`/`IndexedDB`; a second tab also drops its state (BroadcastChannel or `storage` event on logout).
- [ ] `Clear-Site-Data: "cache", "storage"` (or equivalent explicit clearing) on the logout response, or documented alternative; check browser support and that the header is only sent on logout (unverified, MDN).
- [ ] `no-cache` (revalidate before reuse) versus `no-store` (never store) used with the right meaning: personalised HTML is `private, no-store` or `private, no-cache`, never left with only `max-age` (extends the first Major check).
- [ ] CDN specifics: cache key includes only needed query params (strip tracking params like `utm_*`), cookies are not part of the key unless required, `Authorization` and `Set-Cookie` responses bypass the shared cache, `Age` and the vendor header (`CF-Cache-Status`, `X-Cache`, `Cache-Status`) show HIT/MISS as designed, tiered/shield cache and purge by tag or surrogate key verified on staging (unverified, vendor docs).
- [ ] Origin shield and error caching: a 5xx from origin is not cached for long (`stale-if-error` or short negative TTL), a deploy purges HTML but not hashed assets, and old hashed assets stay available for a few releases so open tabs do not 404.
- [ ] `fetch()` cache modes in client code (`cache: 'no-store' | 'reload' | 'force-cache'`) are deliberate; `force-cache` on a mutable API URL is a finding; HTTP cache and in-memory request de-duplication (React Query, SWR, RSC) are not confused.
- [ ] bfcache blockers: `unload` handlers, `Cache-Control: no-store` on the main document, open WebSocket/IndexedDB transactions listed by DevTools "Back/forward cache" test; restored page runs a `pageshow` handler (`event.persisted`) to refresh auth state and counters [V https://web.dev/articles/bfcache].
- [ ] Next.js (App Router) model check: identify whether the project uses the previous model (Data Cache, Full Route Cache, Router Cache; fetch caching defaults changed between major versions) or Cache Components (`use cache`, `cacheLife`, `cacheTag`) [V https://nextjs.org/docs/app/getting-started/caching]; record the Next.js version and which model before testing.
- [ ] Next.js personalisation leak: a cached function/component (`use cache`, `unstable_cache`, `fetch` with `revalidate`) that reads user data without the user id passed as an argument or key is a cross-user leak; arguments and captured values become part of the cache key [V page above]; runtime data (`cookies()`, `headers()`, `searchParams`) belongs behind Suspense and `use cache: private` or an extracted argument [V page above].
- [ ] Next.js in-memory cache is per instance and ephemeral on serverless; multi-instance or serverless self-hosting needs a shared cache handler or `use cache: remote`, or users get different data per instance [V page above].
- [ ] Next.js ISR / `revalidate`: time-based `revalidate` serves stale once then refreshes (check the second load), on-demand `revalidatePath`/`revalidateTag` after a mutation updates every page that shows the entity (list, detail, sitemap, related pages); a Server Action that mutates but does not revalidate leaves stale pages (unverified API names per version).
- [ ] Next.js Router Cache (client): after a mutation or logout, navigating back and forward does not show old RSC payloads; `router.refresh()` or revalidation clears it; prefetched dynamic pages do not show another user's data after account switch (unverified for the used version).
- [ ] TanStack Query / SWR on web: `staleTime` zero default refetches on mount and focus (check request counts); `placeholderData`/`keepPreviousData` do not show another user's rows; hydration (`HydrationBoundary`, SSR `dehydrate`) uses a per-request `QueryClient`, never a module-level singleton shared across users (unverified, library docs).
- [ ] Hashed assets: filename changes when content changes; HTML references the new hash after deploy; `immutable` is only on hashed names; source maps and `_next/static` follow the same rule; one asset without a hash and with `max-age` of a year is a finding.
- [ ] Speculation Rules / `<link rel=prefetch>` / prerender caches do not prefetch logout, delete or other state-changing GET URLs and do not prefetch personalised pages into a shared cache (unverified).
- [ ] Playwright cache test pattern: a fresh `browser.newContext()` per user; record `response.headers()` and `response.fromServiceWorker()`; repeat navigation with `page.reload()` and `page.goto` to compare `304`/disk cache; `context.clearCookies()` and storage clear between users [V https://playwright.dev/docs/network].
**Tools/commands**: DevTools Application (Service Workers, Cache Storage, Storage, Back/forward cache), Network (Disable cache, Size column); `curl -sI`; Workbox CLI/DevTools; `navigator.storage.estimate()` in `page.evaluate`; Next.js `next build` route table output (static vs dynamic markers) and response headers `x-nextjs-cache` (unverified); CDN vendor headers; Lighthouse cache policy audit.
**Pass criteria and thresholds**: No personalised response in any shared or persistent cache; a mutation, logout and deploy are reflected on every surface; service worker and Cache Storage stay versioned and bounded; Next.js cache keys contain user and locale where output differs.
**Safety**: Staging or local only for mutation, purge and revalidation tests; read-only header checks allowed on production; do not purge a CDN or revalidate production paths you do not own; use a unique cache-buster per probe; no personal data in evidence; precedence line of SKILL.md section 0 applies.

## 179 Pagination and long lists
**Platform coverage:** web = this section + 179.W; mobile apps = 179.M; Flutter = 179.M (Flutter group); React Native = 179.M (React Native group); native Android = 179.M (Native Android group); native iOS = 179.M (Native iOS group); cross-cutting mobile list checks = 179.M (Cross-cutting group). Load the sub-sections that match the stack profile.
**Goal**: Lists page correctly and cheaply: every row appears exactly once across pages, order is stable, counts and end states are right, filters and deep links work, and long lists stay fast and memory-safe on web and mobile.
**Preconditions**: Staging or local data set larger than 3 pages (seed 1k to 10k rows, including rows with identical sort values and a few deleted, hidden and other-tenant rows); API docs or code for the list endpoints (offset or cursor); a way to insert and delete rows during a test; extends 43 (pagination/filter/sort API) and 105 (scroll performance); see also 50 (slow query), 143 (search), 146 (tenant isolation), 65 (states).
**Checks**
Major (correctness)
- [ ] Stable sort with a unique tie-breaker: order by `created_at` (or any non-unique field) must add `id` as a final key; page through all pages and check that no row repeats and none is skipped (a real admin-list bug repeated and skipped rows across pages). Test with at least 20 rows sharing the same sort value.
- [ ] Walk every page to the end and compare the union of rows with a full database count or export: same count, same set, zero duplicates, zero gaps.
- [ ] Order by every sortable column, ascending and descending, with ties and with NULL values; NULL ordering is consistent across pages and databases (NULLS FIRST/LAST).
- [ ] Insert a row at the top while the user is on page 2, and delete a row on page 1: offset paging shifts rows (duplicate or skip); cursor/keyset paging does not. Record which strategy is used and whether the behaviour is accepted.
- [ ] Cursor/keyset: cursor is opaque, signed or validated, bound to the sort and filter, and a tampered, expired or foreign-user cursor returns a clean 400, not 500 or another tenant's data.
- [ ] Offset: `page=0`, `page=-1`, `page=abc`, `page=1.5`, `page=99999999`, `offset` beyond total, `limit=0`, `limit=-5`, `limit=100000`, missing params and repeated params each return a defined result (default or 400), never 500, never the full table.
- [ ] Page size default and maximum are enforced on the server (clamped or rejected); the client cannot request 100k rows; limit abuse and many parallel big pages are rate-limited (see 44).
- [ ] Unbounded queries: every list endpoint, export, dropdown and admin screen has a `take`/`LIMIT`; grep for `findMany`/`find()`/`SELECT *` without limit, `.get()` of a whole Firestore collection, "load all users" campaigns.
- [ ] Total count and has-next: `total`, `totalPages`, `hasNext` and `nextCursor` are correct on first, middle, last and empty page; total reflects the active filters and the caller's tenant; `hasNext` is false on the last page (fetch limit+1 trick or equivalent), with no extra empty page.
- [ ] Last page with a partial count (for example 41 rows at size 20) and an exact multiple (40 rows) both show the right rows and no phantom empty page.
- [ ] Empty result: first page with zero rows shows the empty state (see 65), not an error and not an endless loader; filter with zero hits shows "clear filters".
- [ ] Filters, search and sort combined with paging: changing a filter, search term or sort resets to page 1 (or cursor reset) and cancels in-flight requests; the page number never points beyond the new total; a late response from the old filter does not overwrite the new list (race).
- [ ] Authorization inside lists: every page applies the same tenant and role scope; a row the user may not see never appears on any page and does not change the count (see 26, 146).
- [ ] Soft-deleted, archived and hidden rows excluded consistently from rows and counts.
- [ ] UI list equals API: compare rendered rows and counts with the API response for each page (see 175); sorted order and labels match; no client-side re-sort that contradicts the server order.
Client behaviour
- [ ] Infinite scroll, "Load more" and numbered pages each work as designed; the chosen pattern fits the content (numbered or load-more for admin tables and anything users must locate again).
- [ ] No duplicate items on append: client dedupes by id or the server guarantees uniqueness; scroll to the end and check for repeated keys (also Flutter/React key warnings).
- [ ] Loader at the end shows while loading and disappears at the true end; "No more results" end-of-list indicator appears once; no repeated fetch loops at the end (hasNext false stops requests).
- [ ] Error during load-more: error row with Retry appears at the bottom, already loaded rows stay, retry loads the same page (not page+2), no skipped page; repeated failure does not spin infinitely.
- [ ] Fast scrolling or double tap on "Load more": requests are de-duplicated (one in-flight per page), no duplicate page append, no out-of-order append.
- [ ] Pull-to-refresh resets to first page, clears stale cursors and the "end reached" flag, keeps the list visible until new data arrives, and restores scroll to top.
- [ ] Back navigation restores the scroll position and the loaded pages (or the same page number) after opening a detail screen and returning; the data is refreshed or still consistent; browser back/forward with bfcache keeps position.
- [ ] Deep link or URL to page N and filters (`?page=3&sort=name&q=abc&status=open`): opens the right page, survives reload and share, invalid values fall back safely; URL updates on page, filter and sort change; browser back/forward steps through them sensibly.
- [ ] Changing page size (10/25/50/100) keeps the user near the same rows or resets cleanly; the choice persists as designed.
- [ ] Selection and bulk actions across pages: "select all" says whether it means this page or all matches; selection survives or clears predictably after paging; bulk delete never acts on unseen rows without a clear count (see 153).
- [ ] Edit or delete an item inside a page: the list updates in place (or refetches) without losing page or scroll; deleting the last item of the last page moves to the previous page, not an empty page.
- [ ] Real-time inserts (websocket/push) while paging: new items do not shift the user's view unexpectedly; a "new items" banner or controlled insert.
- [ ] Search-as-you-type with paging: debounce, cancel previous request, results match the final term, page resets.
Performance and scale
- [ ] Deep pages: page 1, 100 and last on a 1M-row table (staging) have comparable latency for cursor paging; OFFSET with huge values degrades linearly, record p95 and flag > 1 s as a finding (see 50).
- [ ] Query plan uses an index that matches filter + sort + tie-breaker; `EXPLAIN` shows no full scan/filesort for the main list (unverified, DB specific); count queries are not run on every page when expensive (estimate or cached count if designed).
- [ ] N+1: one page triggers a constant number of queries, not one per row (check query log or ORM debug; related data via join, include or batch loader).
- [ ] Payload per page is lean (only fields shown); images are thumbnails; page response size and time recorded for page sizes 10, 50, max.
- [ ] Firestore/NoSQL: `limit` plus `startAfter` cursor, composite indexes exist for filter+sort, read count per page is as expected (cost, see 53).
- [ ] Virtualization: web (react-window, TanStack Virtual, `content-visibility`) and mobile (`ListView.builder`, `RecyclerView`, `LazyColumn`, `FlatList`/FlashList) render only visible rows; DOM node or widget count stays roughly constant while scrolling 5k rows.
- [ ] Mobile memory growth over very long lists: scroll 2k to 5k items with images; memory plateaus (see 79); old pages and images evicted or recycled; no jank growth over time (see 105 and 181).
- [ ] `shrinkWrap: true`, non-lazy `Column` in `SingleChildScrollView`, `Array.map` of thousands of rows, or nested scrollables on a long list are flagged.
- [ ] Prefetch: next page starts loading before the user reaches the end (threshold), without loading all pages; images lazy-load.
- [ ] Offline and cache: cached pages keep order and page boundaries; offline "load more" shows a clear offline state and resumes when online (see 178, 81).
Accessibility and minor
- [ ] Pagination controls accessible: `<nav aria-label="Pagination">`, buttons/links with names ("Page 3", "Next page"), `aria-current="page"`, disabled state conveyed, focus order, keyboard operable, touch target size, visible focus (see 59, 60).
- [ ] Focus and announcements after paging: focus moves to the list heading or first row, screen reader hears "Page 3 of 12" or "20 more items loaded" via a polite live region; infinite scroll offers a keyboard-reachable "Load more" and a way to reach the footer.
- [ ] Numbered pager with many pages truncates sensibly (1 ... 4 5 6 ... 40), first/last and prev/next disabled at the ends; RTL order mirrored (see 62); localized numerals and "Showing 21-40 of 312" text pluralised (see 61).
- [ ] Sorting indicator and `aria-sort` on table headers; sort state kept across pages.
- [ ] Long strings, 0/1/99+/10,000+ counts, and very wide tables do not break the layout.
**Tools/commands**: Script that walks all pages and checks uniqueness (`curl -s '<url>?page=N&limit=20' | jq -r '.items[].id'` then `sort | uniq -d` and compare with a DB count); `psql`/`mysql` `EXPLAIN (ANALYZE)` (unverified); Prisma/ORM query logging; Playwright (`page.route` to fail or delay page N, `page.on('request')` to count calls) [V https://playwright.dev/docs/network]; Chrome DevTools Elements node count and Performance Monitor; Flutter DevTools memory and Performance views, `flutter run --profile` on a real device [V https://docs.flutter.dev/perf/ui-performance]; Lighthouse; k6 or `ab` only on staging at low rate; `rg 'findMany\(' --glob '!node_modules'` for unbounded queries.
**Pass criteria and thresholds**: Union of all pages equals the filtered full set with 0 duplicates and 0 gaps; stable order across 3 repeated walks; invalid page/limit inputs never return 500 or the whole table; server caps the page size; last, empty and error-on-load-more states all handled; deep page latency within the intake NFR (recommendation, not a standard: p95 under 1 s for a list API on staging); DOM/widget count and memory flat during long scroll.
**Typical bugs found**: Admin list repeating and skipping rows because the sort has no tie-breaker; `limit` accepted at any size; `page=0` returns 500 or everything; total count ignores filters; hasNext true on the last page so an empty page loads; duplicate rows after pull-to-refresh and load-more race; load-more error loses the page and skips it; scroll position lost on back; filter change keeps page 7 of the old result; N+1 per row; `findMany` with no `take`; list rebuilds all 5k items; memory grows until the OS kills the app.
**Severity guide**: High = repeated or missing rows in a core or admin list, unbounded or abusable query on a core endpoint, cross-tenant rows on any page; Medium = wrong totals, lost scroll position, slow deep pages, duplicate on append in a secondary list, missing load-more retry; Low = pager labels, end-of-list wording, cosmetic.
**AI agent feasibility and limits**: F for API page-walk checks, boundary values, UI walk-through and deep-link tests on staging; P for query plans and deep-page timings (needs DB access and realistic volume), and for memory over long lists (needs a real device for trustworthy numbers); concurrent insert/delete during paging needs a controlled staging dataset.
**Safety**: Page-walks are read-only and allowed in production at a low rate (at most 5 parallel read calls, one list at a time); insert/delete-during-paging, large-limit abuse and deep-page load tests on staging or local only with tagged test rows; never request huge limits against production; clean up test rows.

### 179.M Mobile pagination and lists (Flutter, React Native, native Android, native iOS)
**Use with** the 179 body above (API correctness, tie-breaker, counts, limits). Here: client list behaviour on devices. Use a seeded list of 1k+ rows, rows with identical sort values, and a way to insert rows during the test.
**Checks**
Flutter
- [ ] `ListView.builder` (or `SliverList` with a builder delegate) with `itemCount`; no `shrinkWrap: true` or `Column` inside `SingleChildScrollView` for long lists; `itemExtent` or `prototypeItem` set when row height is fixed; a `ListView` inside a `Column` without `Expanded` does not throw an unbounded-height error on any screen size [V https://docs.flutter.dev/perf/ui-performance for profile-mode measurement].
- [ ] Items have stable keys (`ValueKey(item.id)`) and `findChildIndexCallback` where items reorder; per-row state (checkbox, expanded) lives in the model, not in the row's `State`, so it does not jump to another row after scroll or insert.
- [ ] `infinite_scroll_pagination` (`PagingController`): `firstPageKey`, `appendPage` vs `appendLastPage`, `error` state, `retryLastFailedRequest()`, `refresh()`; API changed across major versions, so read the project's version (unverified); verify first page error, middle page error, empty list and last page each render the right builder (`firstPageErrorIndicatorBuilder`, `newPageErrorIndicatorBuilder`, `noItemsFoundIndicatorBuilder`).
- [ ] Hand-written `ScrollController` edge trigger: `position.pixels >= maxScrollExtent - threshold` fires on every frame near the end, so a guard (`isLoading`, `hasMore`) is required; list shorter than the viewport still loads page 2 (no scroll possible) or shows a button; fast fling and repeated near-end events produce exactly one request per page.
- [ ] Duplicate loads on fast scroll: record request count per page with a proxy or logs while flinging 10 times to the end; one request per page, no out-of-order append; with Bloc use a droppable/sequential event transformer, with Riverpod an in-flight flag or `AsyncValue` guard (unverified, package docs).
- [ ] `RefreshIndicator`/`pull_to_refresh`: `onRefresh` returns a `Future` that completes on success and on error; list with few items still pulls (`AlwaysScrollableScrollPhysics`); pull during an in-flight load-more cancels or ignores the older request; after refresh the cursor, `hasMore` and the end flag are reset.
- [ ] State kept across tabs and navigation: `AutomaticKeepAliveClientMixin` (memory cost watched), `PageStorageKey` for scroll offset, `RestorationMixin`/`restorationId` for restore after process death (unverified); back from detail restores offset and loaded pages.
- [ ] Image rows: `cacheWidth`/`cacheHeight` or `ResizeImage` so a 4000 px photo is not decoded for a 80 px thumbnail; memory plateaus over 2k rows (DevTools Memory in profile mode on a real device).
- [ ] Firestore/REST cursor in Flutter: `startAfterDocument` or opaque cursor stored in the controller; a refresh resets it; deleting the cursor document does not break the next page (unverified for each SDK).
React Native
- [ ] `FlatList` `onEndReached` double-fire: it can fire on first render when content is shorter than the viewport, again when content size changes, and repeatedly near the end; `onEndReachedThreshold` is deliberate (units are viewport lengths); a guard ref (`isFetching`, `hasNextPage`) prevents two requests for the same page (unverified for default threshold; check the project's RN version).
- [ ] Tuning props are intentional and tested on a low-end device: `windowSize` (default 21), `initialNumToRender` (10), `maxToRenderPerBatch` (10), `updateCellsBatchingPeriod` (50 ms), `removeClippedSubviews` (true on Android by default; can cause missing content, mainly on iOS), `getItemLayout` for fixed-height rows [V https://reactnative.dev/docs/optimizing-flatlist-configuration]; blank areas during fast scroll are measured, not guessed.
- [ ] `keyExtractor` returns a stable unique string; duplicate ids in two pages (realtime insert plus page fetch) trigger "same key" warnings and ghost or missing rows; index as key is a finding when rows reorder, insert or delete [V keyExtractor role: same page above].
- [ ] FlashList: `estimatedItemSize` set where the version needs it, `getItemType` for mixed rows, recycled rows reset their local state when the item changes (a recycled row showing the previous item's image, text or checkbox is a bug), `keyExtractor` still unique (unverified, FlashList docs and version).
- [ ] `renderItem` is memoised (`React.memo`, stable callbacks, `extraData` only when needed); no inline heavy work; a list of 2k rows keeps JS frame rate steady in Perf Monitor [V Perf Monitor https://reactnative.dev/docs/performance].
- [ ] `ScrollView` plus `.map` for long data, or a `FlatList` nested inside a vertical `ScrollView`, is flagged (virtualization lost, warning in dev logs).
- [ ] `RefreshControl`: `refreshing` is set back to false on success and on error, no stuck spinner, works with the first-page skeleton, and iOS content offset is right with a header.
- [ ] `ListFooterComponent` for load-more spinner and error-with-retry, `ListEmptyComponent` for first-page empty and error; end-of-list indicator shows once; a failed page retry requests the same page.
- [ ] TanStack `useInfiniteQuery`: `getNextPageParam` returns `undefined` at the end, `fetchNextPage` guarded by `isFetchingNextPage`/`hasNextPage`, `maxPages` where memory matters, refetch of all loaded pages after a mutation is acceptable in cost and does not reorder the visible list (unverified, library docs).
- [ ] Prepending rows (chat, realtime): `maintainVisibleContentPosition` keeps the viewport still (availability depends on RN version, unverified) or a "N new items" pill is used; inverted lists tested with keyboard open.
Native Android
- [ ] `RecyclerView` with `ListAdapter`/`DiffUtil` (stable `areItemsTheSame` by id) or `setHasStableIds(true)`; ViewHolder reuse does not leak state (stale image from the previous row, wrong checkbox, wrong click target); image loads are cancelled on recycle (Coil/Glide do this when used per-view).
- [ ] Paging 3: `PagingSource.load` returns `LoadResult.Page` with correct `prevKey`/`nextKey` (null at ends) and `getRefreshKey` keeps the anchor after refresh; `Pager` with `PagingConfig` (page size, prefetch distance, placeholders, `maxSize`) tested; `cachedIn(viewModelScope)` so rotation does not reload; the three pieces `PagingSource`, `Pager`, `RemoteMediator` are the documented model [V https://developer.android.com/topic/libraries/architecture/paging/v3-overview]; other API names unverified.
- [ ] Paging 3 `LoadState`: refresh, append and prepend states each drive UI (first-load skeleton, footer spinner, footer error with `retry()`, empty state when `itemCount == 0` after `NotLoading` with `endOfPaginationReached`); `refresh()` on pull-to-refresh keeps old items visible (unverified API names).
- [ ] `RemoteMediator` with Room: refresh clears or merges the cache transactionally together with the remote keys table; offline start shows cached pages in order; page boundaries survive process death (unverified).
- [ ] Compose `LazyColumn`: `key = { it.id }` (and `contentType`) provided so state follows the item [V keys in the Paging page example above]; `collectAsLazyPagingItems()` placeholders (`null` items) render as skeleton rows [V same page]; scroll position uses `rememberLazyListState` plus `rememberSaveable` where restore is needed.
- [ ] `onScrolled` listener edge triggers (hand-written pagination): guard against repeated calls, check `dy > 0`, use `findLastVisibleItemPosition` threshold; a list shorter than the screen still loads more.
Native iOS
- [ ] `UITableView`/`UICollectionView`: `prefetchDataSource` (`prefetchRowsAt`, `cancelPrefetchingForRowsAt`) starts page and image loads before the user arrives and cancels when scrolled away; `prepareForReuse` cancels image tasks and resets state; no wrong image in a reused cell (unverified, Apple docs).
- [ ] Diffable data sources: item identifiers are unique across appended pages; a duplicate identifier crashes at runtime with an exception, so dedupe before `apply(snapshot)`; apply on the main thread with animation off for large diffs (unverified).
- [ ] `scrollViewDidScroll`/`willDisplay` threshold triggers once per page (flag), `UIRefreshControl.endRefreshing()` on success and failure, end-of-list footer and error/retry footer views.
- [ ] SwiftUI `List`/`LazyVStack`: `.onAppear` on the last row may fire more than once or on initial layout; load-more guarded by state; stable `id`; `.refreshable` completes its async task; scroll position via `ScrollViewReader`/`scrollPosition` restored after back navigation (unverified for OS version).
Cross-cutting (all mobile stacks)
- [ ] Scroll position restore after rotation, back navigation, tab switch and process death: Android `ViewModel`/`SavedStateHandle`/`rememberSaveable`; turn on "Don't keep activities" (`adb shell settings put global always_finish_activities 1`, own emulator, set back to 0 after) (unverified) and rotate (`adb shell settings put system accelerometer_rotation 0` then `user_rotation 1`) (unverified); Flutter restoration; RN navigation state persistence; iOS state restoration; loaded pages or at least the same row are shown again.
- [ ] Process death during pagination: kill while page 3 is loading (`adb shell am kill <pkg>` when backgrounded (unverified)); relaunch shows a consistent first page or restored state, never a half page, duplicated header or endless spinner.
- [ ] Keyboard and list: opening the keyboard in a searchable list keeps the focused row visible (`windowSoftInputMode=adjustResize`, Flutter `resizeToAvoidBottomInset`, RN `KeyboardAvoidingView`), list does not reload or jump, dragging dismisses the keyboard as designed (`keyboardDismissMode`, `ScrollViewKeyboardDismissBehavior.onDrag`), taps on rows work while the keyboard is open (`keyboardShouldPersistTaps`).
- [ ] Offline paging: cached pages show in the same order; scrolling to the end offline shows an offline footer with retry, not an endless spinner; reconnect resumes at the right page with no duplicate; queued edits do not reorder the list unexpectedly (see 81, 178.M).
- [ ] List memory and image decode: scroll 2k to 5k rows with images, memory plateaus (Android `adb shell dumpsys meminfo <pkg>` before and after (unverified), Android Studio Profiler, Flutter DevTools Memory, Xcode Memory Graph); thumbnails are downsampled to view size on every stack; no growth per scroll cycle (see 79).
- [ ] Realtime inserts and deletes while paging: new item arrives while the user is on page 3 (inject through the staging backend or a mock socket); no duplicate when the same item also arrives in the next page, no scroll jump, count badge and list agree; deleted item disappears without shifting the user's anchor row.
- [ ] Empty, last, error and retry footers are all reachable: first page empty, first page error, middle page error, last page, exactly N x page size rows; each has a visible state and a working retry, and a screen reader can reach them.
- [ ] Accessibility of list loading: a loading-more footer is announced once (Android `accessibilityLiveRegion`/Compose `liveRegion`, iOS `UIAccessibility.post(notification: .announcement, ...)`, Flutter `Semantics(liveRegion: true)`, RN `AccessibilityInfo.announceForAccessibility`) (unverified API details); focus stays on the current row when new rows append (not reset to top); "Load more" button alternative for switch and keyboard users; list item count/position announced where the platform supports it (`CollectionInfo`, `accessibilityTraits`) (unverified).
- [ ] Section headers and grouped lists: a group split across a page boundary shows one header, not two; sticky header does not flicker on append.
- [ ] Deep link or notification to an item that is not in the loaded pages: the app fetches it by id (or loads around it) and does not scroll forever; back returns to the list at a sane position.
- [ ] Search, filter and sort change: list resets to the first page, in-flight older requests are cancelled or ignored (Dio `CancelToken`, `AbortController`, OkHttp `Call.cancel()`, `URLSessionTask.cancel()`), scroll goes to top, a late response never overwrites the new list.
- [ ] 120 Hz and low-end scrolling: record frame times while flinging the list on the lowest supported device and on a 90/120 Hz device (budget 8.3 ms at 120 Hz [V https://developer.android.com/topic/performance/vitals/render for 16/11/8 ms]); no hitch when a page appends; details in 181.M.
- [ ] Swipe actions, multi-select and drag reorder inside a paged list: select-all scope is clear, actions on a row that was just removed by refresh do nothing harmful, order changes persist to the server with the right ids.
**Tools/commands**: Flutter DevTools (Performance, Memory, Widget inspector, profile mode on a real device); RN Perf Monitor and React DevTools Profiler [V reactnative.dev/docs/performance]; Android Studio Layout Inspector and Profiler, `adb shell dumpsys gfxinfo <pkg> framestats` (unverified), Paging `paging-testing` library [V dependency named on the Paging page]; Xcode Instruments (Allocations, Time Profiler, Animation Hitches); Maestro/Detox/Appium scripted fling-to-end; Charles/mitmproxy to count page requests and inject a failure on page N (own proxy).
**Pass criteria and thresholds**: One request per page; no duplicate or missing row across the walk; no stuck spinner; position restored on rotation, back and process death; memory flat over 2k rows; page append causes no visible hitch on the target device; every footer state reachable and accessible. Frame-time targets from 181 (recommendations, real device only).
**Safety**: Staging or local data with tagged test rows; failure injection and fast-fling scripts only on the agent's own emulator/simulator and local proxy; rotation, "don't keep activities" and animation settings restored afterwards; real devices only with the owner's explicit approval; no huge page sizes against production; precedence line of SKILL.md section 0 applies.

### 179.W Web pagination (additions: URL state, SEO, back button, infinite scroll accessibility, virtualization, server vs client)
**Checks**
- [ ] Crawlable paging: pagination links are real `<a href>` with distinct URLs (`/items?page=2`), not click handlers only; each page has a self-referencing canonical (not all pointing to page 1) and a unique title/heading; filtered or sorted duplicates are `noindex` or canonicalised on purpose. Google no longer uses `rel="prev"/"next"` as an indexing signal, so absence is not a bug, but the links must still be crawlable [V https://searchengineland.com/google-no-longer-supports-relnext-prev-314319 (title only read)]; see 151.
- [ ] Infinite scroll with URL state: the URL updates (`history.replaceState`/`pushState` or `?page=`) as sections load, a shared URL opens the right position or page, and non-JS or crawler access has a paginated fallback.
- [ ] Back button and reload: after opening an item and pressing Back, the loaded pages and scroll position return (`history.scrollRestoration`, bfcache, saved query cache); reload on `?page=5` shows page 5, not page 1; Forward works.
- [ ] Footer reachability with infinite scroll: footer, legal links and contact are reachable by keyboard and mouse (a "Load more" button before the footer, or a sentinel that stops after N pages); IntersectionObserver `rootMargin` does not retrigger endlessly when the footer is in view.
- [ ] IntersectionObserver sentinel: fires once per page (observer disconnected or guarded while loading), works at zoom 200% and on a tall screen where page 1 does not fill the viewport.
- [ ] Keyboard and screen reader on infinite lists: Tab order does not trap inside a growing list; `role="feed"` with `aria-busy`, `aria-posinset`/`aria-setsize` where used (unverified, WAI-ARIA feed pattern); polite live region says "20 more results loaded"; focus is not moved to top on append.
- [ ] Virtualization libraries (react-window, TanStack Virtual, react-virtuoso, AG Grid): variable row heights do not jump while scrolling up, `aria-rowcount`/`aria-rowindex` on grids, find-in-page (Ctrl+F) and anchor links to off-screen rows work or the limitation is documented, row count stays constant in DevTools Elements while scrolling 5k rows (extends the Virtualization check).
- [ ] Server-side vs client-side paging: client-side paging of a fully loaded dataset is only acceptable for small sets (record payload size); tables with sort, filter and search over large data page on the server and reset to page 1 on change; the total reflects the server filter.
- [ ] SSR/hydration: first page rendered on the server matches the client first render (no flash or hydration warning); `searchParams` paging in Next.js is not served from a static or shared cache for the wrong page, and user-specific lists are not cached across users (see 178.W).
- [ ] TanStack Query / SWR page change: `placeholderData: keepPreviousData` (or equivalent) avoids a blank flash between pages; prefetching the next page does not fetch pages the user never sees at scale; `useInfiniteQuery` refetch of all pages after a mutation is checked for cost.
- [ ] Page size and density: changing 10/25/50/100 keeps filters and URL in sync; "Showing X-Y of N" correct after delete and on the last page; print/export of "all pages" is a separate async export (see 148), not a huge page request.
- [ ] Mobile web: touch targets of pager buttons, sticky pager not covering content, pull-to-refresh browser behaviour (`overscroll-behavior`) does not fight custom refresh.
- [ ] Playwright walk: `page.goto('?page=N')`, `page.mouse.wheel(0, 5000)` loops until no new request, count `request` events per page, assert unique ids across DOM rows, and assert the final state shows "no more results" once [V route/request events https://playwright.dev/docs/network].
**Tools/commands**: Playwright (`page.on('request')`, `page.mouse.wheel`, `route` to fail page N); DevTools Elements node count, Performance Monitor, Network; Lighthouse SEO and accessibility; axe-core; Search Console URL inspection on staging is not possible, use view-source and rendered HTML (`curl`, `page.content()`).
**Pass criteria and thresholds**: Every page reachable by URL and link; back/reload restores place; footer reachable; one request per page; DOM node count flat under virtualization; no console or hydration warnings.
**Safety**: Read-only on production at low rate (at most 5 parallel); scroll loops and failure injection on staging or local only; no huge `limit` abuse; precedence line of SKILL.md section 0 applies.
