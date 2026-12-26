# Security testing reference (types 20-37)

Global rules for every type below:
- Findings policy: report to developers only VERIFIED findings (reproduced twice, reachability traced from an attacker-controlled entry point, framework guarantees ruled out). Anything else is labelled `inferred` and kept out of the developer queue.
- Mask secrets in all output (first 4 and last 2 chars max, e.g. `AIza****Xy`). Never paste full tokens, keys or PII into reports.
- SKILL.md section 0 overrides anything below: offensive tools (sqlmap, nuclei active, ffuf, hydra, metasploit, Frida) run only against the user's own staging with explicit approval, never against third-party systems; any 'approved on production' wording means a human-led engagement, not an agent run.
- Writes/sends/brute-force only on local or staging with seeded test accounts. Production: read-only, passive probes only. No CAPTCHA bypass. Active exploitation beyond proof-of-concept needs explicit written owner approval.
- Reference standards: OWASP WSTG https://owasp.org/www-project-web-security-testing-guide/ ; ASVS 5.0 https://owasp.org/www-project-application-security-verification-standard/ ; API Security Top 10 2023 https://owasp.org/API-Security/editions/2023/en/0x00-header/ ; MASVS v2.x / MASTG https://mas.owasp.org/ ; Firebase rules https://firebase.google.com/docs/rules ; App Check https://firebase.google.com/docs/app-check/enable-enforcement
- Evidence format per finding: ID, title, severity, affected endpoint/file:line, exact request/response (masked), repro steps (twice), impact, fix, status (verified/inferred).

---

## 20 SAST (static application security testing)

**Goal:** Find insecure code patterns in source before runtime, and trace tainted data from sources to sinks.

**Preconditions:** Source access (repo/branch at known commit); language/framework known (Dart/Flutter, JS/TS, Kotlin/Java, Swift, Node, Python); build can be skipped for pattern tools but CodeQL needs a buildable DB for compiled languages.

**Checks:**
- [ ] Run Semgrep with `p/owasp-top-ten`, `p/security-audit`, `p/secrets` plus language packs; expected: zero unreviewed high/critical findings; every finding triaged as TP/FP with reasoning.
- [ ] Run CodeQL `security-extended` query suite for JS/TS, Java/Kotlin, Swift, Python; review taint-flow paths, not just alerts.
- [ ] SQL/NoSQL query built via string concatenation or template literal with request data (grep `query(` + `${`, `.raw(`, `$where`, `$regex` from user input).
- [ ] Command execution sinks reachable from input: `exec`, `spawn` with `shell:true`, `child_process`, `Runtime.exec`, `Process.run`, `eval`, `new Function`, `vm.runIn*`.
- [ ] Unsafe deserialization: `pickle.loads`, `yaml.load` (non-safe), Java `ObjectInputStream`, `node-serialize`, `JSON.parse` result used as object-merge target (prototype pollution via `merge`/`extend`/`Object.assign` deep).
- [ ] XSS sinks: `dangerouslySetInnerHTML`, `innerHTML`, `document.write`, `v-html`, `bypassSecurityTrust*`, Flutter WebView `loadHtmlString` with user data, `evaluateJavascript` with interpolated input.
- [ ] Server-side request forgery sinks: `fetch/axios/http.get` with user-supplied URL and no allowlist; check redirects followed and internal ranges (169.254.169.254, 10/8, 127/8) blocked.
- [ ] Path traversal: `path.join/File()` with user filename without normalising and prefix check; `res.sendFile`, `zip` extraction (zip-slip).
- [ ] Weak crypto: MD5/SHA1 for passwords, ECB mode, static IV, hardcoded keys, `Math.random()`/`Random()` for tokens/OTP (must be CSPRNG, e.g. `crypto.randomBytes`, `Random.secure()`); password hashing must be bcrypt/scrypt/argon2.
- [ ] TLS bypass in code: `rejectUnauthorized:false`, `badCertificateCallback => true` (Dart), `TrustManager` accepting all, `NODE_TLS_REJECT_UNAUTHORIZED=0`, `usesCleartextTraffic=true`.
- [ ] Auth/authz gaps by pattern: route handlers without auth middleware, Cloud Functions `onCall` not checking `context.auth`, `onRequest` without token verification, admin checks done client-side only.
- [ ] Mass assignment: handler spreads `req.body` into DB write/update (`{...req.body}`, `Model.create(req.body)`), no field allowlist.
- [ ] Logging of sensitive data: log statements containing password, token, otp, authorization header, full request body, card data.
- [ ] Debug/verbose flags enabled in prod config (`debug: true`, stack traces returned in error handler, `kDebugMode` gates missing).
- [ ] CORS config in code: `origin: '*'` combined with `credentials: true`, or reflecting the request Origin unvalidated.
- [ ] Regex DoS: nested quantifiers on user input (use `safe-regex`/Semgrep ReDoS rules).
- [ ] Flutter/mobile specifics: `SharedPreferences` storing tokens, `print()` of secrets, `WebView` JS enabled with `addJavaScriptInterface`/JS channels exposed to untrusted URLs, exported Android components without permission.
- [ ] Triage each finding: trace the source to confirm attacker control; check framework auto-escaping/parameterisation; dedupe; mark FP with reason.
- [ ] Baseline and diff: store SARIF; on PRs, fail only on NEW high/critical findings.

**Tools/commands:**
- `semgrep scan --config p/owasp-top-ten --config p/security-audit --config p/secrets --sarif -o semgrep.sarif .` (registry `p/...` packs download from semgrep.dev: if that host is blocked the scan fails, so state "registry rules not run" and fall back to a local rule file, `semgrep scan --config ./rules/r.yml --sarif -o semgrep.sarif --metrics=off .`, which ran OK [tested in sandbox 2026-12-13]; registry packs themselves were not run, and `--config auto` errors with `--metrics=off`)
- `codeql database create db --language=javascript-typescript --source-root .` then `codeql database analyze db codeql/javascript-queries:codeql-suites/javascript-security-extended.qls --format=sarif-latest -o codeql.sarif`
- `njsscan`, `bandit -r .` (ran OK [tested in sandbox 2026-12-13]), `gosec ./...`, `mobsfscan .` (mobile source), `dart analyze` + `dart_code_metrics`, `eslint-plugin-security`.
- `grep -rnE "(eval\(|dangerouslySetInnerHTML|rejectUnauthorized|badCertificateCallback)" src/`

**Pass criteria:** No verified critical/high; all findings triaged with documented disposition; scan reproducible in CI; no TLS-bypass or hardcoded-secret code in release path.

**Typical bugs found:** SQL/NoSQL injection via concatenation, unvalidated redirect, missing authorization in functions, weak random for OTP, TLS validation disabled "temporarily", mass assignment, secrets in source, `eval` on input.

**Severity guide:** Critical: unauthenticated RCE/SQLi sink reachable from internet. High: authz bypass in code, SSRF to metadata, stored XSS reachable. Medium: weak hash for non-password data, ReDoS on authenticated route. Low: debug flag off-path, informational lint. NOT a vulnerability: unreachable dead code with a pattern match, test fixtures, sanitized/parameterised sinks flagged by naive rules, Firebase client config keys.

**AI agent feasibility and limits:** F for running scanners, reading code, tracing taint and triaging FPs. Limits: cannot see runtime config, dynamic dispatch and generated code can hide flows; agent must prove reachability before labelling verified; do not trust scanner severity as-is.

**Safety and authorization:** Read-only on source. Do not run build/test scripts from untrusted repos outside a sandbox. Mask any secret the scan surfaces.

---

## 21 DAST (dynamic application security testing)

**Goal:** Find exploitable weaknesses in a running app by black/grey-box probing.

**Preconditions:** Staging URL (not production) with seeded test accounts for each role; written scope (hosts, paths, excluded endpoints like payment/email-sending); OpenAPI/Postman spec if available; WAF allowlisting for the scanner IP.

**Checks:**
- [ ] Confirm scope and environment is staging; confirm no outbound email/SMS/payment triggers are live (use sandbox providers).
- [ ] Spider/crawl authenticated as each role (anonymous, user, admin) using ZAP context + auth script; compare discovered URLs per role.
- [ ] ZAP baseline (passive) first: `zap-baseline.py`; expected: no high alerts; review medium alerts for missing headers, cookie flags.
- [ ] ZAP/Nuclei active scan on staging with API spec import (`zap-api-scan.py -f openapi`); expected: no SQLi/XSS/SSRF/path traversal alerts confirmed.
- [ ] Reflected XSS: inject unique canary (`"><svg onload=alert(1)>` and harmless `xss7f3a`) into every parameter/header; check unescaped reflection in HTML/JS/attribute contexts.
- [ ] Stored XSS: submit canary in profile/name/comment/filename; view as another user and as admin.
- [ ] SQL/NoSQL injection time/boolean probes (`' OR '1'='1`, `'; SELECT pg_sleep(0)--` harmless variants, `{"$ne":null}`); look for differential responses or errors.
- [ ] Open redirect: `?next=//evil.example`, `?redirect=https://evil.example`, `\/\/evil.example`; expected: rejected or same-origin only.
- [ ] Verbose error/stack trace: send malformed JSON, oversized fields, wrong types, unicode, null bytes; expected: generic error, no stack/SQL/paths/versions.
- [ ] Directory/file exposure: `/.git/config`, `/.env`, `/backup.zip`, `/swagger`, `/actuator/*`, `/debug`, `/admin`, `/server-status`, source maps `*.js.map`, `/.well-known/`; expected: 404/403.
- [ ] HTTP methods: `OPTIONS`, `TRACE`, `PUT`, `DELETE` on read-only resources; expected: 405.
- [ ] Forced browsing as lower role to admin URLs (links to 25/26).
- [ ] File upload probes: wrong extension, double extension (`a.php.jpg`), content-type mismatch, SVG with script, oversized file, polyglot, path in filename (`../../x`); expected: allowlist enforced server-side, stored with random name, served with `Content-Disposition`/non-executable type, scanned.
- [ ] Host header injection / password-reset poisoning: change `Host`/`X-Forwarded-Host`; expected: reset link uses configured base URL.
- [ ] Clickjacking: page frameable? expect `X-Frame-Options: DENY` or CSP `frame-ancestors`.
- [ ] Subresource/third-party script review: external scripts have SRI or are trusted.
- [ ] Re-run after fix with the same probe to confirm closure.

**Tools/commands:**
- `docker run -t ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t https://staging.example.com -r zap.html`
- `zap-api-scan.py -t openapi.json -f openapi -r api.html`
- `nuclei -u https://staging.example.com -severity medium,high,critical -rl 10`
- `ffuf -u https://staging.example.com/FUZZ -w common.txt -rate 10`, `curl -i`, Burp Community, `sqlmap --level=1 --risk=1` (staging, explicit approval).

**Pass criteria:** No verified high/critical; scanner alerts triaged; each confirmed bug reproduced twice with request/response.

**Typical bugs found:** Reflected/stored XSS, exposed `.env`/source maps, verbose errors, open redirects, missing frame protection, unrestricted upload, exposed Swagger/admin.

**Severity guide:** Critical: SQLi with data extraction, RCE, auth bypass. High: stored XSS in admin context, SSRF, exposed secrets. Medium: reflected XSS needing interaction, open redirect, verbose errors with internals. Low: missing non-critical headers, version banner. NOT a vulnerability: scanner "possible" alerts without proof, self-XSS only, Server header alone, public marketing-site cookies without sensitive data.

**AI agent feasibility and limits:** F/P. Agent can run baseline scans and manual curl probes and triage. Limits: scanners generate FPs; authenticated flows with MFA/CAPTCHA need human help; agent must not exceed scope or rate.

**Safety and authorization:** Staging only; scan rate capped (e.g. 5-10 req/s); exclude destructive endpoints (delete, payment, send); use test accounts; never run an active scan on production (production gets only passive, read-only baseline checks; an owner-approved production active scan is a human-led engagement, not an agent task).

---

## 22 Dependency / SCA (software composition analysis)

**Goal:** Identify vulnerable, malicious, abandoned or mis-licensed third-party packages and assess if they are reachable.

**Preconditions:** Lockfiles committed (`package-lock.json`, `yarn.lock`, `pubspec.lock`, `Podfile.lock`, `gradle.lockfile`, `requirements.txt`/`poetry.lock`); network access to advisory DBs.

**Checks:**
- [ ] Lockfile exists and is committed for every ecosystem; CI uses `npm ci`/`flutter pub get --enforce-lockfile`, not floating installs.
- [ ] Run `osv-scanner` on repo; list all CVE/GHSA with CVSS and fixed versions.
- [ ] Run ecosystem audit: `npm audit --omit=dev`, `yarn npm audit`, `pip-audit`, `dart pub outdated`, Gradle `dependencyCheck`.
- [ ] Separate prod vs dev dependencies; dev-only vulns are lower priority.
- [ ] Reachability: for each high/critical, check whether the vulnerable function is imported/called; mark `not reachable` with evidence.
- [ ] Transitive deps: identify which direct dependency pulls the vulnerable version; check for override/resolution fix (`overrides`, `resolutions`, `dependency_overrides`).
- [ ] Outdated/abandoned packages: last release > 2 years, archived repo, deprecated flag; flag for replacement.
- [ ] Typosquatting/malicious packages: compare names against intended (e.g. `reqeusts`); check install scripts (`preinstall`, `postinstall`) in new deps; check recent maintainer changes.
- [ ] Dependency confusion: internal/private package names are scoped or registry-pinned (`.npmrc` scope); no unscoped internal names resolvable on public registry.
- [ ] Pinned versions / integrity hashes present in lockfile; no `git+` or `http:` dependency sources, no `latest`/`*` ranges.
- [ ] Mobile native deps: Android Gradle libraries and iOS Pods scanned (OSV or MobSF) including SDKs bundled as binaries (ads, analytics).
- [ ] GitHub Actions / CI actions pinned to commit SHA, not mutable tags.
- [ ] Generate SBOM (CycloneDX/SPDX) and store with release.
- [ ] License check handled in type 131; note GPL/AGPL conflicts only if encountered.

**Tools/commands:**
- `osv-scanner scan source -L package-lock.json -L pubspec.lock` (or `osv-scanner scan source -r .`; V2 syntax, V1 used `--lockfile=`; not installable in sandbox, release downloads blocked)
- `npm audit --omit=dev --json` (exits 1 when vulns found, so do not treat the exit code as a tool failure), `pip-audit -r requirements.txt` (needs PyPI access; ran OK [tested in sandbox 2026-12-13]), `trivy fs .`, `grype .`, `syft . -o cyclonedx-json`
- `socket` / `npm view <pkg> time`, Dependabot/Renovate, `retire.js` for front-end bundles.

**Pass criteria:** No reachable critical/high with an available fix; unfixable ones have documented mitigation; lockfiles enforced; SBOM produced.

**Typical bugs found:** Outdated lodash/axios/jsonwebtoken/express with CVEs, abandoned Flutter plugins, unpinned GitHub Actions, postinstall scripts in obscure deps.

**Severity guide:** Critical: reachable RCE/auth bypass in prod dependency, known-malicious package. High: reachable high CVE (SSRF, prototype pollution on input path). Medium: vulnerable dev/build-only dependency, non-reachable high. Low: outdated with no CVE. NOT a vulnerability: CVE in code path never imported; `npm audit` noise on dev tools not shipped.

**AI agent feasibility and limits:** F for scanning and reachability tracing by grep/call graph; P for supply-chain intent judgement. Limits: advisory DBs lag; do not auto-upgrade majors without tests.

**Safety and authorization:** Read-only scans. Do not install unknown packages on a machine with credentials; analyse in a sandbox.

---

## 23 Secrets scanning

**Goal:** Ensure no live credential exists in source, git history, build artifacts (APK/IPA/JS bundle), CI logs or config.

**Preconditions:** Full git history clone (not shallow); built artifacts (APK/AAB/IPA/web bundle) if available.

**Checks:**
- [ ] Run gitleaks on working tree AND full history: `gitleaks dir .` (working tree, incl. uncommitted files) plus `gitleaks git .` (commit history); `gitleaks detect --source . --log-opts="--all"` is the pre-v8.19 form, deprecated but still works: https://github.com/gitleaks/gitleaks (not installable in sandbox, so not run); expected: zero live secrets.
- [ ] Run trufflehog with verification: `trufflehog git file://. --only-verified`; verified hits are Critical until revoked.
- [ ] Check for committed files: `.env`, `.env.*`, `*.pem`, `*.p12`, `*.keystore`, `*.jks`, `key.properties`, `google-services.json` (client config is OK), `GoogleService-Info.plist` (OK), service-account JSON (`"type": "service_account"` NOT OK), `firebase-adminsdk*.json`, `id_rsa`, `terraform.tfstate`, `.npmrc` with `_authToken`.
- [ ] Deleted-but-in-history secrets: confirm rotated, since removal from HEAD does not revoke.
- [ ] JS bundle / source maps: download the production bundle and `*.map`; grep for `sk_live`, `AKIA`, `-----BEGIN`, `secret`, `private_key`, `Bearer `, `mongodb+srv://`, `postgres://`, admin SDK credentials, third-party server keys (Stripe secret, Twilio auth token, SendGrid, OpenAI/Anthropic keys).
- [ ] APK/AAB: `apktool d`, `jadx -d out app.apk`; grep `res/values/strings.xml`, `assets/`, `BuildConfig`, `lib/*.so` strings, Flutter `libapp.so` (`strings`) for keys/URLs; check `AndroidManifest` meta-data.
- [ ] IPA: unzip, `strings` on binary and `Info.plist`, embedded `.plist`/`.json`, `Frameworks/App.framework` (Flutter).
- [ ] Flutter `--dart-define` values and `.env` assets bundled via `pubspec.yaml assets` are extractable: treat as public; any secret there is a finding.
- [ ] Classify keys: public-by-design (Firebase web/Android/iOS API key, Stripe publishable `pk_`, Google Maps key with restrictions, Sentry DSN) vs secret (Stripe `sk_`, service accounts, DB URLs with password, JWT signing secret, webhook secrets).
- [ ] Restricted-key check: public-by-design keys (Maps, Firebase) have API/app restrictions (package name + SHA-1, bundle ID, HTTP referrer) in Cloud console.
- [ ] CI/CD: secrets not echoed in logs; pipeline files (`.github/workflows`) use encrypted secrets, not literals; no secrets in Docker image layers (`docker history`, `trivy image --scanners secret`).
- [ ] Logs/crash reports/analytics events do not contain tokens (see 28/33).
- [ ] Pre-commit hook or CI gate present (`gitleaks git --staged` (`gitleaks protect --staged` is deprecated since v8.19.0)).
- [ ] For each confirmed live secret: verify validity safely (read-only identity call such as `sts get-caller-identity`) only with owner approval; otherwise report as `unverified` with entropy/pattern evidence.

**Tools/commands:**
- `gitleaks git --log-opts="--all" --redact -v .` (current CLI; `gitleaks detect --source . --log-opts="--all" --redact -v` is the deprecated pre-v8.19 form; not run in sandbox)
- `trufflehog git file://$PWD --only-verified --json` ; `trufflehog filesystem ./out`
- `jadx -d out app.apk && grep -rEi "(api[_-]?key|secret|token|passwd|AKIA|sk_live|BEGIN (RSA|PRIVATE))" out/ | head`
- `apktool d app.apk`, `strings libapp.so | grep -Ei "key|secret|http"`, `MobSF` secrets view, `semgrep p/secrets`, `detect-secrets`.

**Pass criteria:** No live private secrets in tree, history, or shipped artifacts; any past leak rotated and recorded; gate exists in CI.

**Typical bugs found:** Service-account JSON committed, Stripe secret key in app code, `.env` in assets, DB URL with password in Flutter code, source maps exposing keys, hardcoded admin tokens, OpenAI keys in mobile app.

**Severity guide:** Critical: verified live production secret with data/payment/cloud-admin access. High: live secret for limited service (SMTP, Twilio, maps unrestricted with billing). Medium: test/staging secret, expired-but-pattern-valid secret, unrestricted public key. Low: placeholder strings. NOT a vulnerability: Firebase client API keys and `google-services.json` values, Stripe `pk_` keys, Sentry DSN, test cards, example keys in docs.

**AI agent feasibility and limits:** F. Limits: entropy-based FPs; cannot always verify liveness without approval; must never print the full secret.

**Safety and authorization:** Redact output (`--redact`). Do not use a discovered credential beyond a minimal identity check, and only with owner approval. Recommend rotation, not just deletion.

---

## 24 Authentication

**Goal:** Verify identity proofing, credential handling and account lifecycle flows resist takeover and enumeration.

**Preconditions:** Staging with seeded test users (verified, unverified, locked, admin); test mailbox/SMS sandbox; list of auth methods (email+password, OTP, social, magic link, biometric).

**Checks:**
- [ ] Protected endpoints without credentials return 401 (not 200/500), including all API routes, WebSocket, Cloud Functions, storage URLs.
- [ ] Login with wrong password vs unknown user: identical message, status code, response body length and timing (compare 20 samples each; difference > ~100 ms consistent = timing enumeration).
- [ ] Registration, forgot-password and OTP-request endpoints do not reveal whether an email/phone exists (generic "if an account exists..." response).
- [ ] Password policy: min length >= 8 (ASVS suggests 8+; 12+ better), allows long passphrases (64+), no composition silliness, checks against breached list; very long password (10k chars) does not cause DoS.
- [ ] Passwords stored with bcrypt/scrypt/argon2 (code review); never returned by API or logged.
- [ ] Password reset: token single-use, random >= 128 bits, expires <= 1 h, invalidated after use and after password change, bound to account; old sessions revoked after reset.
- [ ] Reset link: host not attacker-controllable (Host header injection); token not leaked via Referer to third-party resources.
- [ ] Email verification required before sensitive actions; verification token single-use and expiring; changing email requires re-auth and confirmation on the new address (and notice to old).
- [ ] OTP: 6 digits expire <= 5-10 min, single-use, limited attempts (lockout after ~5), new OTP invalidates old, not returned in API response, not in logs; resend rate limited (see 34).
- [ ] OTP/magic-link bound to the requesting user/device; code cannot be reused across accounts.
- [ ] MFA: cannot be skipped by calling post-MFA endpoints directly or by changing a client flag; MFA step state is server-side; recovery codes single-use.
- [ ] Account lockout / throttling on repeated failures without enabling trivial DoS of victims (progressive delay or per-IP+account limits).
- [ ] Default/test credentials absent (`admin/admin`, `test@test.com/123456`) on staging-to-prod parity.
- [ ] Social login (OAuth/OIDC): `state` and `nonce` validated, redirect URI exact-match, ID token audience/issuer checked server-side, account linking requires verified email (no pre-account takeover).
- [ ] Sign-in via Firebase Auth: anonymous auth and email enumeration protection setting reviewed; email-link sign-in and phone auth abuse limits set; unused providers disabled.
- [ ] Change password requires current password; response does not reveal it; all other sessions invalidated.
- [ ] Account deletion and deactivation require re-auth and actually revoke access.
- [ ] Credentials never in URL query strings; login over POST; autocomplete attributes sensible; password field masked.
- [ ] Biometric/local unlock gates on-device access only, not server auth (see 32).
- [ ] Notification of security events (new login, password change) is sent.

**Tools/commands:** Burp/ZAP, `curl -w "%{time_total}"` loops for timing, `hydra`/`ffuf` (staging, capped), `jwt_tool`, Firebase Auth emulator, `mailhog`/`mailpit` for reset-mail capture, Playwright for flows.

**Pass criteria:** No enumeration, no token reuse, no auth bypass, reset/OTP flows bounded; all checks documented with request/response.

**Typical bugs found:** User enumeration by message/timing, OTP returned in API response, reusable reset tokens, no expiry, MFA skippable, reset-link host poisoning, OAuth account pre-hijack, unverified-email login.

**Severity guide:** Critical: authentication bypass, takeover via reset/OTP flaw. High: no OTP attempt limit, MFA bypass, reset token not expiring. Medium: user enumeration on sensitive app, weak password policy. Low: verbose auth error wording, missing login notifications. NOT a vulnerability: enumeration via signup of a public-directory product where existence is public; lockout absent if strong throttling exists.

**AI agent feasibility and limits:** F/P. Agent can script probes and timing comparisons; real SMS/email delivery, MFA devices and social-provider logins need human or sandbox. Timing tests are noisy; repeat and use medians.

**Safety and authorization:** Staging and seeded accounts only; never test real users' accounts; brute force capped (<= 50 attempts) and only on staging; no real SMS sends (cost, abuse).

---

## 25 Authorization / RBAC

**Goal:** Verify every function and data action is enforced server-side per role and permission.

**Preconditions:** Role matrix (anonymous, user A, user B, staff/moderator, admin, per-tenant roles); one seeded account per role; list of endpoints/actions from API spec or proxy history.

**Checks:**
- [ ] Build a role x endpoint x method matrix; replay every request captured as admin using lower-role and anonymous tokens; expected 401/403 for anything not allowed.
- [ ] Vertical privilege escalation: user token on `/admin/*`, role-management, user-listing, config, export endpoints (BFLA, API5:2023).
- [ ] Hidden admin functions: grep client bundle/APK for admin routes not shown in UI and call them with low-role token.
- [ ] Method switching: if `GET` forbidden try `POST/PUT/PATCH/DELETE`, `X-HTTP-Method-Override`.
- [ ] Self-promotion: user updates own profile with `role: "admin"`, `isAdmin:true`, `permissions`, `tenantId`; expected ignored/rejected (see mass assignment, 29).
- [ ] Role stored in client-controllable place (JWT claims unsigned, localStorage, request header, query param) is NOT trusted; tamper and replay.
- [ ] Authorization checked on every call, not just on UI navigation or first step of a workflow (call step 3 directly).
- [ ] Revoked/demoted user: after role downgrade, old tokens stop granting admin within defined TTL (ties to 28); removed user from team loses access immediately.
- [ ] Deleted/disabled account tokens rejected.
- [ ] Horizontal checks handled in 26; cross-tenant covered in 26 and 31.
- [ ] Least privilege on service accounts/API keys (read vs write scopes); scoped tokens cannot call out-of-scope endpoints.
- [ ] Admin panel exposure: separate host/IP restriction or strong MFA; not guessable/unauthenticated; directory listing off.
- [ ] Default-deny: newly added endpoints require auth by default (check framework-level guard, not per-route opt-in).
- [ ] File/static access: private files require auth (signed URL with expiry), not public bucket paths.
- [ ] GraphQL: field-level and mutation-level authorization; introspection disabled or non-sensitive in prod; batch/alias queries cannot bypass per-object checks.
- [ ] Error behaviour: 403 vs 404 consistent so existence of forbidden objects is not leaked (acceptable either way if documented).

**Tools/commands:** Burp Autorize/AuthMatrix extensions, ZAP Access Control Testing add-on, `curl -H "Authorization: Bearer $TOKEN_USER"` matrix script, Postman collections per role, Firebase emulator for rules.

**Pass criteria:** 100% of matrix cells behave as specified; no endpoint reachable above role; escalation attempts rejected.

**Typical bugs found:** Admin APIs without role check, UI-only hiding, role in JWT unsigned/trusted from body, delete/export endpoints open to all authenticated users, stale privileges after demotion.

**Severity guide:** Critical: any user can become admin or perform admin actions. High: access to privileged data/actions of other roles. Medium: limited feature access beyond plan/tier. Low: info exposure in role-listing with no sensitive data. NOT a vulnerability: an endpoint intentionally public (documented), admin-only action available to admin.

**AI agent feasibility and limits:** F. Agent can script matrix replay quickly. Limits: needs accurate role spec to know what "expected" is; ambiguous business rules need human confirmation.

**Safety and authorization:** Staging only; use destructive methods (DELETE) only against test-owned objects; never escalate real accounts.

---

## 26 IDOR / BOLA (broken object-level authorization)

**Goal:** Confirm users can only access/modify objects they own or are permitted to, across IDs, tenants and every channel.

**Preconditions:** Two same-role users (A, B) in different tenants/orgs, each with seeded objects (orders, messages, files, profiles, addresses, invoices); one admin; object ID list from traffic.

**Checks:**
- [ ] For every endpoint with an object ID (path, query, body, header, GraphQL arg), replay user A's request with user B's object ID; expected 403/404 and no data (API1:2023).
- [ ] Test all verbs: GET read, PUT/PATCH update, DELETE delete, POST action (cancel, refund, download, share).
- [ ] Test ID in body vs path mismatch (path = A's ID, body = B's ID); server must use the authenticated identity, not client-supplied `userId`/`ownerId`.
- [ ] Sequential/predictable IDs: increment/decrement numeric IDs; UUIDs do not excuse missing checks (leaked UUIDs from lists, emails, logs).
- [ ] Indirect references: filenames, storage paths (`/uploads/<uid>/file.pdf`), invoice numbers, share tokens, presigned URLs (expiry, scope).
- [ ] Nested objects: `/orgs/{org}/projects/{id}` with org from A and project from B.
- [ ] List/search/export endpoints filter by owner/tenant; no `?userId=` override; pagination cursors cannot cross tenants.
- [ ] Cloud Function / callable params: `uid` param ignored in favour of `context.auth.uid`.
- [ ] Firestore/RTDB/Storage paths: A reads `/users/B`, `/chats/{B's chat}`, `/orders/*` with client SDK/REST (see 31).
- [ ] WebSocket/real-time channels: subscribe to B's room/topic/channel ID; push-notification topic subscription limited.
- [ ] Soft-deleted and archived objects still protected.
- [ ] Parameter pollution / wrapping: `id=A&id=B`, `id[]=B`, JSON array of IDs, `{"id": {"$ne": null}}`, wildcard `id=*`, type juggling (`"1"` vs `1`).
- [ ] Unauthenticated access to objects (no token) denied.
- [ ] Response minimisation: object responses exclude other users' PII, internal fields, hashes (API3:2023 property-level).
- [ ] Verify with two runs and record the exact IDs, victim data returned (masked), expected vs actual.

**Tools/commands:** Burp Autorize, `curl` loops with two tokens, Postman collection-runner env A/B, `ffuf` over ID ranges (staging, capped), Firebase emulator `@firebase/rules-unit-testing` with `authenticatedContext('A')`/`('B')`.

**Pass criteria:** Every object endpoint denies cross-user/cross-tenant access across all verbs and channels.

**Typical bugs found:** Order/invoice/chat by ID readable by any user, update/delete by ID missing owner check, `userId` taken from body, public storage path guessable, cross-tenant list via filter override.

**Severity guide:** Critical: read/write of other tenants' sensitive data at scale (PII, payments, chats). High: read/write of other users' individual records. Medium: access to low-sensitivity objects or only IDs leak. Low: object existence disclosure by 403/404 difference. NOT a vulnerability: access to intentionally public objects; accessing own object by another ID alias.

**AI agent feasibility and limits:** F. Excellent for systematic replay. Limits: must identify ownership semantics (shared objects, team access) to avoid FPs.

**Safety and authorization:** Use only seeded test accounts and test objects; for write/delete, only objects created by the tester; no bulk enumeration of real users; cap enumeration (<= 100 IDs) on staging.

---

## 27 Injection

**Goal:** Verify untrusted input never alters the structure of queries, commands, templates, or markup.

**Preconditions:** Staging, input inventory (all params, headers, JSON fields, file names, GraphQL vars, deep-link params, WebView inputs); DB type known (SQL, MongoDB, Firestore, Elasticsearch).

**Checks:**
- [ ] SQLi: probe each parameter with `'`, `"`, `')`, `1 AND 1=1` vs `1 AND 1=2`, boolean/time-based; expected identical responses and no DB error text. Prefer harmless `sleep(0)`/boolean differentials; `sqlmap --level 1 --risk 1` only with approval.
- [ ] NoSQL/operator injection: JSON `{"$ne":null}`, `{"$gt":""}`, `{"$regex":".*"}`, `{"$where":...}` in login and search; query-string `user[$ne]=x`; expected rejection or literal treatment.
- [ ] Firestore/query injection: user-controlled field names or `where` clauses/`orderBy` fields passed through from client; verify server allowlist.
- [ ] Command injection: `;id`, `$(id)`, backticks, `|| ping -c1 oast` in filenames, hostnames, image URLs, PDF generators; use out-of-band canary (Interactsh) instead of destructive commands.
- [ ] XSS reflected/stored/DOM with canary payloads across HTML, attribute, JS, URL, CSS contexts; check output encoding, CSP effectiveness; test markdown renderers and rich-text.
- [ ] Template injection (SSTI): `{{7*7}}`, `${7*7}`, `<%= 7*7 %>`, `#{7*7}` in emails, PDFs, names reflected in templates; expected literal output, not `49`.
- [ ] LDAP/XPath/XML: XXE with DOCTYPE external entity in XML/SVG/DOCX/XLSX uploads (use benign entity or OAST); expected parser rejects DTD.
- [ ] SSRF via URL fields (webhooks, avatar URL, import-from-URL, PDF render): `http://127.0.0.1`, `http://169.254.169.254/`, `file://`, DNS rebinding, redirects to internal; expected blocked by allowlist.
- [ ] Header/CRLF injection: `%0d%0aX-Injected:1` in redirect params/headers; expected stripped.
- [ ] Email/SMTP header injection in contact forms: newline plus `Bcc:`; expected rejected.
- [ ] Path traversal / LFI: `../../etc/passwd`, `..%2f`, `%252e%252e`, absolute paths in file/download/template params.
- [ ] CSV/formula injection in exports: cell values starting with `= + - @` are escaped (prefix `'`).
- [ ] Prototype pollution: `{"__proto__":{"x":1}}`, `constructor.prototype` in JSON merge endpoints; check subsequent behaviour changes.
- [ ] Deep-link/WebView injection: params from deep link used in WebView `loadUrl`/JS (see 32).
- [ ] Log injection: newline in user fields forging log lines.
- [ ] Prompt injection for LLM features is covered in type 160; only note exposure here. Map LLM findings to OWASP Top 10 for LLM Applications by name and year (2025: LLM01 Prompt Injection ... LLM10 Unbounded Consumption; 2026 edition renumbered, e.g. Excessive Agency is 2026 LLM03, Improper Output Handling 2026 LLM10); full lists and 2025-to-2026 map in 05-ui-ux-accessibility-ai.md (type 158-171 preconditions), source https://genai.owasp.org/top-10-for-llm-applications-2026/.
- [ ] Verify ORM usage: parameterised queries/prepared statements everywhere (code review cross-check with 20).

**Tools/commands:** Burp Repeater/Intruder, ZAP active scan, `sqlmap` (approved), `nuclei -t http/vulnerabilities`, `dalfox` (XSS), `commix`, `ssrfmap`, Interactsh `interactsh-client` for OAST, `ffuf`.

**Pass criteria:** No payload alters query/command/template behaviour; encoded output in all contexts; internal addresses unreachable via user URLs.

**Typical bugs found:** NoSQL operator login bypass, concatenated SQL in search/sort, stored XSS in names/messages, SSRF in webhooks/URL import, XXE in uploads, CSV injection in exports, SSTI in email templates.

**Severity guide:** Critical: SQLi/NoSQLi data exfil or auth bypass, RCE, SSRF to cloud metadata creds. High: stored XSS (esp. admin), XXE file read. Medium: reflected XSS, CSV injection with real victim flow, blind SSRF to external only. Low: self-XSS, header injection without impact. NOT a vulnerability: payload reflected only in JSON response with correct content type and no HTML rendering; DB error with no data influence (still report as info disclosure Low).

**AI agent feasibility and limits:** F/P. Agent can fuzz and recognise differentials; exploitation depth (WAF bypass, blind exfil) is pentest-grade and needs owner approval. Avoid FPs: confirm by differential response or OAST callback, not by guess.

**Safety and authorization:** Staging only; no `DROP`/`UPDATE` payloads; time-based probes short (<= 3 s); OAST domains only for callbacks; no data dumping beyond proof (one row masked).

---

## 28 Session / JWT / cookie

**Goal:** Ensure session tokens are unpredictable, scoped, short-lived, revocable and safely stored and transmitted.

**Preconditions:** Staging account; ability to capture tokens from browser/app; knowledge of session model (cookie session, JWT access+refresh, Firebase ID token).

**Checks:**
- [ ] Cookie flags on session/auth cookies: `Secure`, `HttpOnly`, `SameSite=Lax` or `Strict` (`None` only with `Secure` and justification), narrow `Domain` and `Path`; `__Host-` prefix where possible.
- [ ] Session ID/token renewed on login (no session fixation): pre-login ID differs from post-login ID.
- [ ] Logout invalidates token server-side: replay old token after logout; expected 401. (Pure JWT without denylist/short TTL will still work: report as finding if TTL is long.)
- [ ] Access token TTL short (<= 15-60 min); refresh token TTL bounded; idle timeout and absolute timeout defined.
- [ ] Refresh token rotation: each refresh yields new refresh token; reusing the old one is rejected and ideally revokes the family.
- [ ] Password change / reset / role change / account disable revokes existing sessions and refresh tokens.
- [ ] JWT verification: reject `alg: none`; reject HS256 token signed with the RS256 public key (algorithm confusion); alg pinned server-side.
- [ ] JWT claims validated: `exp`, `nbf`, `iss`, `aud`, `sub`; expired token rejected; token for another audience/environment (staging vs prod) rejected.
- [ ] `kid`/`jku`/`x5u`/`jwk` header injection: server ignores attacker-supplied key URLs; `kid` not used in file/SQL lookup.
- [ ] Weak HS secret: attempt dictionary crack on staging token (`hashcat -m 16500`); secret must be >= 256-bit random.
- [ ] Tampering: change `sub`/`role`/`uid` in payload with original signature; expected rejection.
- [ ] No sensitive data (PII, passwords, secrets) in JWT payload (it is only base64).
- [ ] Token not in URL (query/fragment) and not leaked via Referer, logs, analytics, crash reports, browser history.
- [ ] Web storage: token in `localStorage` is XSS-stealable: prefer HttpOnly cookie; flag as Medium if XSS risk exists, otherwise note.
- [ ] Mobile storage: tokens in Keychain/Keystore (EncryptedSharedPreferences/`flutter_secure_storage`), not plain `SharedPreferences`/`UserDefaults`/SQLite/logs.
- [ ] CSRF: state-changing requests with cookie auth require anti-CSRF token or `SameSite` + custom header/Origin check; test cross-origin form POST.
- [ ] Concurrent sessions: policy defined; session list/revoke-all feature works.
- [ ] Cookie scope across subdomains: sibling subdomain cannot overwrite/read session cookies unexpectedly.
- [ ] Firebase ID tokens: 1 h expiry; server verifies via Admin SDK `verifyIdToken(token, checkRevoked=true)` for sensitive actions; custom claims not trusted from client.
- [ ] CORS interaction with credentials checked in 30.

**Tools/commands:** `jwt_tool`, `jwt.io` (offline only, never paste prod tokens), `hashcat`/`john` for HS secret, browser DevTools Application tab, Burp Sequencer (entropy), `curl -c -b` cookie jars, ZAP session management scripts, `adb shell run-as`/`objection` for mobile storage.

**Pass criteria:** Flags correct, logout and credential change revoke access, JWT strictly validated, tokens stored in secure storage.

**Typical bugs found:** Missing HttpOnly/Secure, no logout invalidation with 30-day JWT, `alg:none` or confusion accepted, tokens in localStorage/SharedPreferences, refresh token never rotating, token in URL/logs.

**Severity guide:** Critical: forgeable JWT (alg none, weak secret, key confusion). High: logout/pw-change does not revoke long-lived tokens, session fixation, CSRF on critical action. Medium: missing Secure/HttpOnly with XSS exposure, tokens in plaintext mobile storage. Low: SameSite default reliance, overly long idle timeout. NOT a vulnerability: Firebase ID token being decodable (public claims); JWT readable by client by design.

**AI agent feasibility and limits:** F for web/API probes; P for mobile storage (needs device/emulator). Limits: cracking secrets is heavy; do only on staging tokens.

**Safety and authorization:** Use only test-account tokens; never paste real/prod tokens into online decoders; mask tokens in reports; cracking only on tokens you own.

---

## 29 API security

**Goal:** Verify REST/GraphQL/gRPC APIs against the OWASP API Security Top 10 2023 and common contract abuses.

**Preconditions:** OpenAPI/Postman/GraphQL schema or captured traffic; staging base URL; tokens for each role; knowledge of API gateway and versions.

**Checks:**
- [ ] API1 BOLA: covered in 26; confirm run against every object endpoint.
- [ ] API2 Broken authentication: covered in 24/28; confirm no endpoint accepts missing/expired/foreign-audience tokens; no API keys in URL.
- [ ] API3 Broken object property level auth: sensitive fields (password hash, role, internal flags, other users' emails, internal fees/bank digits) absent from responses; excessive data exposure filtered server-side, not client (https://owasp.org/API-Security/editions/2023/en/0xa3-broken-object-property-level-authorization/).
- [ ] Mass assignment: send extra properties (`role`, `isAdmin`, `balance`, `price`, `commission`, `verified`, `tenantId`, `userId`, `createdAt`) in POST/PUT/PATCH; expected ignored or 400, and unchanged on re-read.
- [ ] API4 Unrestricted resource consumption: huge page sizes (`limit=100000`), deep nesting, large bodies, expensive filters, GraphQL depth/alias/batch abuse, file size limits; expected capped (max page size, body limit, timeouts) (see 34).
- [ ] API5 BFLA: covered in 25; low role calling admin methods.
- [ ] API6 Unrestricted access to sensitive business flows: bulk purchase, inventory/slot hoarding, coupon farming, automated signup, referral/ticketing abuse (https://owasp.org/API-Security/editions/2023/en/0xa6-unrestricted-access-to-sensitive-business-flows/; see 36).
- [ ] API7 SSRF: URL-accepting fields (see 27).
- [ ] API8 Security misconfiguration: CORS, verbose errors, stack traces, debug endpoints, default creds, missing TLS, unnecessary HTTP methods, missing security headers on API responses (see 30).
- [ ] API9 Improper inventory: old versions (`/v1`, `/beta`, `/internal`), undocumented/shadow endpoints, staging endpoints on prod host; old versions have same auth and fixes as current.
- [ ] API10 Unsafe consumption of third-party APIs: server validates and size-limits responses from third parties; no blind trust/redirect following.
- [ ] Input validation: type, length, range, enum, format for every field; negative numbers, zero, `NaN`, huge ints, unicode, emoji, null, arrays instead of scalars, duplicate JSON keys; expected 400 with generic error.
- [ ] Content-type enforcement: send XML to JSON endpoint, `text/plain`, multipart; expected 415; no content-type confusion (CSRF via text/plain).
- [ ] HTTP verb tampering and `X-HTTP-Method-Override` (see 25).
- [ ] Response headers on API: `Content-Type` correct, `Cache-Control: no-store` for sensitive data, `X-Content-Type-Options: nosniff`.
- [ ] Error format consistent and non-leaky (no SQL, stack, framework version, internal IPs).
- [ ] GraphQL: introspection off in prod (or acceptable), query depth/complexity limit, alias/batch limits, field suggestions disabled, per-resolver auth.
- [ ] Webhooks received by the API verify signature (HMAC) and timestamp to prevent replay (type 45 cross-ref).
- [ ] Pagination/sort/filter params cannot be used to access unauthorized data (`?filter[owner]=*`).
- [ ] Idempotency keys on payment-like POSTs; replaying same request does not duplicate (type 97).
- [ ] API keys: scoped, rotatable, not in client code, revoked ones rejected.
- [ ] Rate-limit headers and 429 behaviour (see 34).

**Tools/commands:** `schemathesis run openapi.json --checks all --url https://staging...` (`--url` per https://schemathesis.readthedocs.io/en/latest/reference/cli/; older v3 used `--base-url`, which v4 rejects with "No such option"; add `--max-examples 20` for a quick pass; ran against localhost FastAPI [tested in sandbox 2026-12-13]), ZAP API scan, `restler-fuzzer` (staging), Postman/Newman, `graphql-cop`, `inql`, `clairvoyance`, `nuclei -t http/exposures`, `kiterunner` (shadow endpoints), Burp.

**Pass criteria:** All API Top 10 categories checked with evidence; no verified high/critical; documented inventory matches deployed endpoints.

**Typical bugs found:** Mass assignment on profile update, excessive fields in user objects, undocumented admin endpoints, old API version without auth, unbounded `limit`, GraphQL introspection and unlimited depth, stack traces.

**Severity guide:** Critical: unauthenticated data access/modification, BOLA at scale. High: mass assignment to privilege/price, BFLA, SSRF. Medium: excessive data exposure of low-sensitivity fields, missing limits causing resource burn. Low: verbose version headers, introspection on non-sensitive schema. NOT a vulnerability: public documented endpoints; Swagger on staging only.

**AI agent feasibility and limits:** F. Strong at spec-driven fuzzing and replay. Limits: business semantics for property sensitivity needs human; fuzzers can be noisy and must be rate-capped.

**Safety and authorization:** Staging only for fuzzing and writes; use fixtures; cap RPS; exclude payment/email/SMS endpoints or point them at sandbox.

---

## 30 CORS / headers / TLS

**Goal:** Verify transport security, browser security headers and cross-origin policy are correctly set.

**Preconditions:** Hostnames of web app, API, CDN, admin; ability to send arbitrary Origin headers; production may be probed passively (single GET/OPTIONS).

**Checks:**
- [ ] CORS: send `Origin: https://evil.example`; expected no `Access-Control-Allow-Origin` echo, and never `*` with `Access-Control-Allow-Credentials: true`.
- [ ] CORS reflection: origins like `https://evil.example`, `null`, `https://app.example.com.evil.com`, `https://evilapp.example.com`, `http://app.example.com` (scheme downgrade); expected not allowed (exact allowlist match).
- [ ] CORS preflight: `Access-Control-Allow-Methods/Headers` minimal; `Access-Control-Max-Age` reasonable; `Vary: Origin` present when dynamic.
- [ ] `Strict-Transport-Security: max-age>=31536000; includeSubDomains` (preload optional) on HTTPS responses; HTTP redirects to HTTPS (301/308) and no mixed content.
- [ ] `Content-Security-Policy` present, no `unsafe-inline`/`unsafe-eval`/wildcard hosts for script-src where feasible; `frame-ancestors` set; `object-src 'none'`; `base-uri 'self'`; CSP report-only noted.
- [ ] `X-Content-Type-Options: nosniff`.
- [ ] Clickjacking: `X-Frame-Options: DENY|SAMEORIGIN` or CSP `frame-ancestors`.
- [ ] `Referrer-Policy: strict-origin-when-cross-origin` or stricter (`no-referrer` for sensitive pages).
- [ ] `Permissions-Policy` disables unneeded features (camera, mic, geolocation).
- [ ] `Cross-Origin-Opener-Policy` / `Cross-Origin-Resource-Policy` set where relevant.
- [ ] `Cache-Control: no-store` on authenticated/sensitive responses; no sensitive data cached by CDN (test with `Age`/`X-Cache` headers).
- [ ] Remove info-leaking headers: `Server` version, `X-Powered-By`, `X-AspNet-Version`.
- [ ] Cookies flags (see 28).
- [ ] TLS versions: TLS 1.2 and 1.3 only; SSLv3/TLS1.0/1.1 disabled; strong ciphers (AEAD, forward secrecy); no RC4/3DES/NULL/EXPORT.
- [ ] Certificate: valid chain, hostname matches (incl. SAN for subdomains), not expiring within 30 days, key >= 2048-bit RSA or P-256, SHA-256+ signature; OCSP stapling nice-to-have.
- [ ] No mixed content, no `http://` resources or API URLs in app/web config; Android `usesCleartextTraffic` false, iOS ATS not disabled (`NSAllowsArbitraryLoads`).
- [ ] CAA records and DNS: dangling CNAMEs (subdomain takeover), SPF/DKIM/DMARC for mail domains (DMARC `p=quarantine|reject`).
- [ ] `security.txt` present at `/.well-known/security.txt` (nice-to-have).
- [ ] HTTP/2 or 3 downgrade/smuggling probes limited to non-intrusive checks via scanner.
- [ ] Third-party scripts have SRI (`integrity=`) and are minimal.

**Tools/commands:** `curl -sI https://host`, `curl -s -H "Origin: https://evil.example" -I https://api/...`, `testssl.sh https://host`, `sslyze host`, `nmap --script ssl-enum-ciphers -p 443 host`, securityheaders.com / Mozilla Observatory, `nuclei -t http/misconfiguration`, `dig CAA/TXT`, `subjack`/`dnsx` for takeover.

**Pass criteria:** No credentialed wildcard/reflective CORS; HSTS and core headers present; TLS 1.2+ only with valid cert; no cleartext fallbacks.

**Typical bugs found:** Reflected Origin with credentials, `ACAO: *` on authenticated API, no CSP, missing HSTS, TLS 1.0 enabled, expiring cert, cleartext allowed in Android manifest, dangling subdomains.

**Severity guide:** Critical: credentialed CORS reflection on an API returning user data (account data theft). High: dangling subdomain takeover, TLS validation absent. Medium: missing CSP/HSTS on authenticated app, TLS 1.0/1.1 enabled. Low: missing Referrer-Policy/Permissions-Policy, version banners. NOT a vulnerability: `ACAO: *` on truly public, credential-less assets; missing headers on static marketing assets with no sensitive context; Firebase hosting default headers differing.

**AI agent feasibility and limits:** F. All passive/low-impact and scriptable. Limits: CSP quality judgement needs context; cipher scans are noisy behind CDNs.

**Safety and authorization:** Single-request probes are safe on production; TLS scans (`testssl.sh`) are connection-heavy: staging or with approval; no DNS takeover claims without registering nothing (verify only via dangling record evidence).

---

## 31 Firebase rules / App Check

**Goal:** Ensure Firestore, Realtime Database, Cloud Storage, Cloud Functions and Auth are locked to least privilege and abusive clients are blocked via App Check.

**Preconditions:** Firebase project IDs for dev/staging/prod; `firestore.rules`, `database.rules.json`, `storage.rules`, `firebase.json`; Firebase CLI + emulator; two test users in different tenants plus an admin; Firebase client config (public by design) extracted from app.

**Checks:**
- [ ] Rules not in test mode: no `allow read, write: if true;` and no `if request.time < timestamp.date(...)` open-until-date rule left in production (https://firebase.google.com/docs/firestore/security/get-started).
- [ ] Default deny: top-level `match /{document=**} { allow read, write: if false; }` fallback; every collection explicitly matched.
- [ ] Unauthenticated access: using REST (`https://firestore.googleapis.com/v1/projects/<id>/databases/(default)/documents/<col>`) and RTDB `https://<id>.firebaseio.com/.json`, read each collection with no token; expected 403 `PERMISSION_DENIED` (except intentionally public).
- [ ] Anonymous-auth abuse: if anonymous sign-in is enabled, rules still deny; rules using only `request.auth != null` are NOT sufficient for user data (any anonymous/self-registered user passes).
- [ ] Cross-tenant/cross-user reads: user A reads `/users/B`, `/orders/*`, `/chats/*`; list queries on collection without owner filter; collection-group queries (`collectionGroup`) rules `match /{path=**}/messages/{id}`; expected denied.
- [ ] Ownership enforced on write: `request.resource.data.userId == request.auth.uid` on create; on update ensure `resource.data.userId == request.auth.uid` and immutable fields unchanged.
- [ ] Self-promotion: user writes own doc with `role:'admin'`, `isAdmin:true`, `plan:'pro'`, `credits:999`, `verified:true`; expected denied via `request.resource.data.diff(resource.data).affectedKeys().hasOnly([...allowed])`.
- [ ] Role checks do not read from user-editable doc: admin determination via custom claims (`request.auth.token.admin == true`) or a locked `admins` collection, not `get(/users/$(uid)).data.role` that the user can edit.
- [ ] Custom claims set only server-side (Admin SDK); client cannot modify; claims refreshed after change.
- [ ] Field validation in rules: types, string length, enum values, timestamps equal `request.time`, numeric ranges, `keys().hasOnly()` to block extra fields.
- [ ] Delete rules: separate `delete` check; user cannot delete others' or protected docs; no `allow write` that unintentionally permits delete.
- [ ] Query-based rules: `allow list` limited (`request.query.limit <= 50`) to prevent bulk scraping; rules are not filters (client must filter, else query is rejected).
- [ ] `get()/exists()` calls in rules: cost and limit (10 per request single-doc, 20 for multi) understood; no rule logic depending on missing docs insecurely.
- [ ] Rules for subcollections: nested `match` does not cascade; each subcollection explicitly covered.
- [ ] Cloud Storage rules: no public read/write on `/{allPaths=**}`; path scoped `users/{uid}/**`; size (`request.resource.size < 5*1024*1024`) and `contentType.matches('image/.*')` constraints; no admin files under public paths; download tokens in URLs treated as secrets.
- [ ] Realtime Database: `.read`/`.write` not `true` at root; `.validate` rules; indexing; no `auth != null` only.
- [ ] Rules unit tests exist and pass in emulator with `@firebase/rules-unit-testing`: assertSucceeds for allowed, assertFails for denied (A->B, anon, role escalation).
- [ ] Cloud Functions: HTTP functions verify ID token; callable functions check `context.auth` and ownership; admin SDK bypasses rules so function logic must enforce authz; no `uid` accepted from payload.
- [ ] App Check registered for each app (Play Integrity for Android, App Attest/DeviceCheck for iOS, reCAPTCHA Enterprise/v3 for web); expected: enforcement ON for Firestore, RTDB, Storage, Auth(where supported), Cloud Functions (via `consumeAppCheckToken`/`enforceAppCheck:true`) after metrics show verified traffic (https://firebase.google.com/docs/app-check/enable-enforcement).
- [ ] Enforcement test: call Firestore/Storage REST with valid user ID token but WITHOUT `X-Firebase-AppCheck` header; expected 401/403 once enforced.
- [ ] App Check debug tokens: not shipped in release builds (`AndroidDebugAppCheckProviderFactory`, `kDebugMode` provider); debug tokens in console are limited and revoked periodically.
- [ ] Replay protection for sensitive functions (limited-use tokens) considered.
- [ ] Auth settings: unused sign-in providers disabled; email enumeration protection on; authorized domains list minimal; password policy set; multi-factor available; SMS region policy to limit SMS pumping.
- [ ] Firebase API key restrictions in Google Cloud Console: restricted to needed APIs and app (package+SHA-1, bundle ID, referrer); the key itself is NOT a secret.
- [ ] Hosting / Functions: no secret in `functions.config()`/env committed; service-account JSON not in repo or app (see 23).
- [ ] Budget alerts and quota caps set to limit abuse cost (Firestore reads, Functions, SMS).
- [ ] Remote Config / Dynamic Links / FCM: client cannot send FCM to arbitrary topics/users; server key (legacy) not in app.
- [ ] Extensions and Admin-only collections (payments, audit logs) not client-readable.

**Tools/commands:**
- `firebase emulators:start --only firestore,auth,storage` and `firebase emulators:exec "npm test"`
- `@firebase/rules-unit-testing`: `testEnv.authenticatedContext('alice')`, `assertFails(getDoc(...))`
- `curl "https://firestore.googleapis.com/v1/projects/PROJ/databases/(default)/documents/users" ` (no token; read-only GET)
- `curl https://PROJ-default-rtdb.firebaseio.com/.json?shallow=true`
- Identity Toolkit signup probe `POST https://identitytoolkit.googleapis.com/v1/accounts:signUp?key=KEY` (staging) to confirm open self-registration/anonymous.
- `firebase firestore:rules`/`gcloud firestore databases describe`, `firebase appcheck` console, jadx for `google-services.json`, FireBaseScanner-type tooling (use only on own project).

**Pass criteria:** Unauthenticated/cross-tenant/privilege-escalation operations all denied in emulator tests AND against staging; App Check enforced on all products after soak; no server credentials in clients.

**Typical bugs found:** Test-mode rules left open; `auth != null` as only check; user-editable role field; storage bucket public; collectionGroup rule leaks; App Check in monitor mode forever; debug provider in release; admin function trusting client `uid`; unrestricted API key with billing.

**Severity guide:** Critical: world-readable/writable Firestore/RTDB/Storage with user data, or self-promotion to admin. High: cross-tenant read/write for authenticated users, App Check unenforced on high-value backend with abuse path (SMS/AI costs), service account leak. Medium: missing field validation, unrestricted list queries scraping, anonymous auth open without need. Low: no budget alerts, verbose rule gaps on non-sensitive public data. NOT a vulnerability: Firebase client API key, `google-services.json`/`GoogleService-Info.plist` values, App ID and project ID in app; public-by-design collections (e.g. published catalog) read-only; App Check "monitor" mode during rollout (note only).

**AI agent feasibility and limits:** F for rules review, emulator tests and read-only REST probes; P for App Check (needs real device attestation, can only test absent-header calls). Limits: rules logic needs the data model; live write probes need staging project, not prod.

**Safety and authorization:** Run emulator first; staging project for live probes; production: unauthenticated GET only, no writes, no listing of large collections, stop at first confirmation of exposure and report (masked, no data copying); never use real user tokens; never enable/disable enforcement without owner.

---

## 32 Mobile security (MASVS)

**Goal:** Verify Android/iOS app against OWASP MASVS v2 control groups: STORAGE, CRYPTO, AUTH, NETWORK, PLATFORM, CODE, RESILIENCE, PRIVACY (https://mas.owasp.org/MASVS/).

**Preconditions:** Release-signed APK/AAB/IPA (the artifact actually shipped, with R8/obfuscation as in release); rooted/test Android emulator and/or non-prod iOS device; proxy CA install; backend staging.

**Checks:**
- [ ] STORAGE: after login and use, inspect app data: Android `/data/data/<pkg>/{shared_prefs,databases,files,cache}`, iOS container (`NSUserDefaults`, plist, SQLite, Realm); no tokens, passwords, PII, OTPs in plaintext; secrets in Keystore/Keychain; `flutter_secure_storage` for tokens.
- [ ] Backup: Android `allowBackup="false"` (or data extraction rules exclude sensitive); iOS files marked `NSURLIsExcludedFromBackupKey`/Data Protection class appropriate.
- [ ] Logs: `adb logcat` / Xcode console during flows contains no tokens, PII, OTP, request bodies; release build strips `print`/`debugPrint`/`Log.d`.
- [ ] Clipboard, screenshots, app-switcher: sensitive screens use `FLAG_SECURE` (Android) / blur on background (iOS); password fields excluded from autofill leaks and keyboard cache (`autocorrect`/`textInputType` appropriate).
- [ ] Hardcoded secrets in APK/IPA (see 23): jadx/strings search for keys, URLs to internal/staging, test credentials, feature flags.
- [ ] CRYPTO: no custom crypto; AES-GCM/ChaCha20, no ECB, random IV, keys from Keystore/Keychain not hardcoded; secure random used.
- [ ] AUTH: biometric gate uses crypto-bound keystore operations (`setUserAuthenticationRequired`, `.biometryCurrentSet`) not just a boolean callback bypassable with Frida; server re-validates for sensitive actions; session timeout on background.
- [ ] NETWORK: all traffic over TLS 1.2+; `network_security_config.xml` has `cleartextTrafficPermitted=false`, no user-CA trust in release (`<base-config>` without `user` anchors), no `trust-anchors` debug overrides; iOS ATS enabled (no `NSAllowsArbitraryLoads`).
- [ ] Proxy test: install Burp CA; app traffic visible? If pinning is claimed, expected failures; if no pinning, record as risk by app sensitivity (banking/health: pinning expected; general: optional).
- [ ] Certificate pinning (if present): pin set includes backup pin; pinning bypassed via Frida/objection `android sslpinning disable` is expected to be possible, so server must not rely on pinning alone; pin expiry/rotation plan.
- [ ] PLATFORM Android: exported components (`activity/service/receiver/provider`) intent-filters reviewed, `android:exported` explicit, permissions protected; ContentProvider SQLi/path traversal; `drozer`/`adb shell am start -n pkg/.Activity` to launch internals without auth.
- [ ] Deep links / App Links / Universal Links: verified (`assetlinks.json`, `apple-app-site-association`), parameters validated; `adb shell am start -a android.intent.action.VIEW -d "app://path?token=x&redirect=https://evil.example"`; expected no auth bypass, no open redirect, no WebView arbitrary URL load, no action execution without confirmation.
- [ ] Custom URL schemes hijackable by other apps (OAuth redirect interception): use PKCE and App Links/Universal Links for OAuth.
- [ ] WebView: `setJavaScriptEnabled` minimal, `addJavascriptInterface` not exposed to untrusted content, `setAllowFileAccess(false)`, `setAllowUniversalAccessFromFileURLs(false)`, URL allowlist, `setWebContentsDebuggingEnabled(false)` in release; iOS `WKWebView` only.
- [ ] Intents/pending intents: `PendingIntent` mutable flags avoided; sensitive extras not broadcast implicitly; iOS pasteboard use.
- [ ] Permissions: only needed ones declared (check `AndroidManifest` and `Info.plist` usage strings); no dangerous extras (`READ_SMS`, `MANAGE_EXTERNAL_STORAGE`) without need.
- [ ] CODE: `debuggable=false`, release signed with release key (not debug key; `apksigner verify --print-certs`), minSdk/targetSdk current, R8/ProGuard minify on, Flutter `--obfuscate --split-debug-info` used, no source maps/symbol files shipped, no test/dev endpoints or flags.
- [ ] Third-party SDKs: permissions and data collection reviewed; known vulnerable versions (22).
- [ ] RESILIENCE (only if app risk profile demands, e.g. fintech/health): root/jailbreak detection, emulator detection, debugger/Frida detection, tamper/integrity check (Play Integrity / App Attest); verify it exists and its bypassability is documented. Absence is not a vuln for low-risk apps.
- [ ] Obfuscation/anti-reverse: Flutter `libapp.so` is not source-hiding by default; business secrets must not be client-side.
- [ ] PRIVACY: data collected matches store privacy labels (Data safety/Privacy nutrition label); no PII sent to analytics/ads SDKs unintentionally (inspect traffic); consent before tracking; permission rationale; ATT prompt if tracking (see 33).
- [ ] Update/forced-upgrade mechanism lets you retire vulnerable app versions; old API versions still accepting vulnerable clients noted.
- [ ] Reverse-engineer the API from traffic and re-test with the app's tokens as attacker (ties to 25/26/29): mobile apps often call APIs lacking checks that UI hides.
- [ ] Test release-build-only behaviour: R8 stripping, signing-specific keys, flavors pointing to prod.

**Tools/commands:**
- MobSF: `docker run -p 8000:8000 opensecurity/mobile-security-framework-mobsf` then upload APK/IPA.
- `apktool d app.apk`, `jadx -d out app.apk`, `apksigner verify --print-certs app.apk`, `aapt dump badging app.apk`, `adb logcat`, `adb shell run-as <pkg> ls`.
- `frida`, `objection -g <pkg> explore`, `drozer`, `mitmproxy`/Burp, `reFlutter` (Flutter TLS interception), `semgrep --config p/mobsfscan` (unverified registry name)/`mobsfscan`.
- iOS: `otool -L`, `class-dump`, `objection`, `idb`, Xcode Instruments.

**Pass criteria:** MASVS-STORAGE/NETWORK/PLATFORM/CODE controls pass with evidence; RESILIENCE per declared profile; no secrets or cleartext data; deep links safe.

**Typical bugs found:** Tokens in SharedPreferences, cleartext traffic allowed, exported activities without auth, deep link auth/redirect bypass, API keys in APK, debug build/key shipped, logs with tokens, WebView JS bridge exposure, backup enabled, missing FLAG_SECURE on sensitive screens.

**Severity guide:** Critical: exported component/deep link bypassing authentication to account data; server secret in app. High: tokens/PII in plaintext storage on non-rooted access (backup), cleartext HTTP of credentials, TLS validation disabled. Medium: no pinning on sensitive app, logs with PII, allowBackup true. Low: missing obfuscation, missing root detection on low-risk app, extra permissions. NOT a vulnerability: Firebase config values, root-needed-only attacks for low-risk apps, missing pinning being bypassable (expected), debug logs in debug builds.

**AI agent feasibility and limits:** P. Static analysis (MobSF, jadx, manifest, secrets) is F. Dynamic analysis with Frida/rooted device/iOS jailbreak needs real devices/emulators and often a human. Limits: iOS IPA decryption needs device; agent must verify against the release artifact, not debug.

**Safety and authorization:** Only app builds the owner supplied; staging backend; test accounts; never attack store versions' production backends; do not distribute modified/repackaged APKs; Frida bypasses only on owned test devices.

---

## 33 Privacy / compliance

**Goal:** Verify the product handles personal data lawfully and minimally (GDPR, India DPDP Act 2023, CCPA/CPRA, store policies) and that technical controls match stated policy.

**Preconditions:** Data inventory (what PII is collected, where stored, which processors/SDKs); privacy policy and consent text; applicable jurisdictions (EU/UK users, India, US-CA, minors); staging account; this is a technical verification, not legal advice.

**Checks:**
- [ ] Data inventory matches reality: capture traffic and storage; list every field of PII sent to backend, analytics, crash and ad SDKs; compare to privacy policy and app store labels (Google Data safety, Apple privacy labels).
- [ ] Consent before non-essential tracking: on first launch/visit (before any accept), no analytics/ads/marketing SDK calls or non-essential cookies; "reject all" is as easy as accept; consent is recorded with timestamp/version and can be withdrawn (GDPR/ePrivacy; DPDP requires free, specific, informed, unambiguous consent with notice).
- [ ] Privacy notice reachable before collection and in-app; lists purposes, retention, processors, contact/grievance officer (DPDP) / DPO where required.
- [ ] Data minimisation: forms/APIs collect only necessary fields; permissions (location, contacts, camera) requested only when needed with rationale.
- [ ] Access/export: user can download their data (DSAR/portability); export contains the user's data only and is authenticated.
- [ ] Erasure: in-app account deletion exists (required by Apple and Google Play), re-auth required, deletes or anonymises data across DB, storage, search index, analytics, backups within stated period; verify via staging: create data, delete account, check Firestore/DB/Storage/third parties; documented exceptions (legal retention, invoices).
- [ ] Rectification: user can edit profile data; change propagates.
- [ ] Retention: TTL/cleanup jobs exist for logs, OTPs, sessions, deleted-account data, inactive accounts; stated retention equals implemented.
- [ ] PII in logs/crash reports/analytics events (names, emails, phone, tokens, location, health data): search logs and analytics payloads; expected none or hashed/masked.
- [ ] PII in URLs/query strings, referrer, and push-notification payloads (lock-screen exposure).
- [ ] Encryption in transit (TLS) and at rest for sensitive PII; sensitive fields (health, government IDs, financial) access-restricted and audit-logged.
- [ ] Third-party processors: DPAs exist (process check), data location/cross-border transfer noted (SCCs/DPDP restrictions), SDKs not sending data before consent.
- [ ] Children's data: age gate and parental consent where users may be minors (COPPA, GDPR-K, DPDP verifiable parental consent; no tracking/targeted ads for children).
- [ ] Marketing opt-in: email/SMS promos only with consent; unsubscribe link works and is honored; transactional vs marketing separated.
- [ ] Do-not-sell/share and global privacy control (GPC) honoured for California users, if applicable.
- [ ] Breach readiness: logging and alerting enough to detect; incident contact documented (GDPR Art. 33: controller notifies authority without undue delay and where feasible within 72 h of awareness, https://gdpr-info.eu/art-33-gdpr/; DPDP breach notice to Board and users; not legal advice, confirm with counsel) (process check).
- [ ] Cookie banner correctness on web: categories, no pre-ticked boxes, cookies listed with duration; verify cookies set pre-consent via DevTools.
- [ ] Test/seed data: production PII not copied into dev/staging.
- [ ] Mobile: permission strings (Info.plist) accurate; ATT prompt before cross-app tracking; Android advertising ID usage declared.
- [ ] Admin/internal access to PII is role-limited and audited (cross-ref 25, 153).

**Tools/commands:** Browser DevTools network/application tabs, mitmproxy/Burp for SDK traffic, `cookiebot`-style scanners, `Blacklight` (The Markup) for web trackers, MobSF privacy/tracker view, Exodus Privacy (Android tracker detection, https://exodus-privacy.eu.org/), `gitleaks`/grep for PII in logs, GDPR/DPDP checklists (https://gdpr.eu/checklist/; DPDP Act 2023 text at https://www.meity.gov.in).

**Pass criteria:** Technical behaviour equals policy: consent gating works, deletion/export work end-to-end, no PII leaks to logs/third parties without basis; gaps listed for legal review.

**Typical bugs found:** Trackers firing before consent, account deletion only soft-hides data, PII in analytics events or crash logs, no export, retention never enforced, unconsented marketing SMS, full phone numbers in push notifications.

**Severity guide:** Critical: large-scale exposure of sensitive PII or children's data to unauthorised parties. High: no working deletion/consent (store rejection and regulatory risk), sensitive data to third parties without consent. Medium: PII in logs/analytics, retention not enforced. Low: policy wording gaps, missing DPO contact. NOT a vulnerability: analytics of anonymous non-identifying technical events with valid basis; Firebase client keys; test emails like `test@example.com`.

**AI agent feasibility and limits:** P. Agent can inspect traffic, storage, logs, deletion flows and compare to policy text. Limits: legality, lawful basis, DPA and jurisdiction analysis are for a human/legal counsel; label legal conclusions as `inferred`.

**Safety and authorization:** Use synthetic PII only; staging only for deletion/export tests; never access real user data; mask any PII captured in evidence.

---

## 34 Rate-limit / brute-force / abuse

**Goal:** Verify abuse-prone endpoints are throttled and cannot be used for credential stuffing, enumeration, SMS/email pumping, scraping or resource exhaustion.

**Preconditions:** Staging with sandbox SMS/email provider (no real sends); documented expected limits; seeded accounts; approved test window and IP; monitoring owner informed.

**Checks:**
- [ ] Identify abuse-prone endpoints: login, signup, OTP send/verify, password reset, email/SMS send, search, export, coupon apply, payment attempt, contact form, file upload, AI/LLM calls, public GraphQL.
- [ ] Login throttling: send up to ~20-30 failed attempts for one account in a minute on staging; expected 429/lockout/progressive delay and `Retry-After`; correct password also blocked during lockout or CAPTCHA required (documented).
- [ ] Credential stuffing resistance: many accounts from one IP and one account from many IPs; per-IP and per-account limits both exist (test X-Forwarded-For spoofing: limiter must not trust client-supplied `X-Forwarded-For`/`X-Real-IP`).
- [ ] OTP verify attempts: 6-digit code limited to <= ~5 attempts per code/user/window; after limit, code invalidated; expected not brute-forceable (1M space).
- [ ] OTP/SMS send limits: per-phone, per-user, per-IP, per-device and global caps (e.g. 3-5/hour/phone); resend cooldown (30-60 s); country allowlist/geo-block for SMS pumping (IRSF); daily spend alert; verified against sandbox provider.
- [ ] Email sending abuse: signup/reset/contact/invite endpoints limited per target address and per IP; cannot be used to spam arbitrary addresses with attacker content.
- [ ] Enumeration scale: user-lookup/search endpoints limited; sequential ID scraping throttled; response consistent (24).
- [ ] Rate-limit bypass attempts: header variants (`X-Forwarded-For`, `X-Originating-IP`), case/trailing slash path variants (`/login/`, `/Login`), parameter noise, HTTP/2 multiplexing, rotating user agent, null-byte, different content types; expected same limit applies.
- [ ] Race condition on limit: send N parallel requests in a single burst (e.g. 10 concurrent) to coupon/OTP/redeem endpoint; expected no more than allowed (ties to 36, 98).
- [ ] Response headers: `Retry-After`, `RateLimit-*`/`X-RateLimit-*`; 429 not 500 on throttle; limiter fails closed/open decision documented.
- [ ] Resource limits: max request body size, JSON depth, array length, upload size, page size, query complexity, request timeout, connection limits; oversize returns 413/400 and does not crash.
- [ ] Slow request tolerance (slowloris-style) is a WAF/CDN concern: verify proxy timeouts configured, not by attacking.
- [ ] Cost-amplification endpoints: AI/LLM, PDF/report generation, image processing, push fan-out gated by auth + quotas per user.
- [ ] CAPTCHA/bot protection exists on signup/login/reset where risk warrants (verify presence and server-side verification of token; do NOT bypass or solve).
- [ ] Firebase specifics: Auth SMS quota/region policy, App Check on Auth/Functions, Cloud Functions `maxInstances`, Firestore listing caps, budget alerts (see 31).
- [ ] Scraping: public data endpoints not enumerable without limit; pagination cap enforced.
- [ ] Monitoring/alerting triggers on spikes (test that logs show 429 events) (see 150).
- [ ] Lockout DoS: attacker cannot lock out a victim indefinitely with minimal traffic (per-IP counters/progressive delays).

**Tools/commands:** `ab -n 100 -c 5 URL` / `hey -n 100 -c 5`, `k6 run` with small VUs, `ffuf -rate 5`, `wfuzz`, Burp Turbo Intruder (parallel race, staging), `curl` loops with `sleep`, `nuclei` rate options (`-rl`), Playwright for UI flows.

**Pass criteria:** Every listed endpoint enforces limits at the documented thresholds; bypass attempts fail; no cost-bearing action unbounded.

**Typical bugs found:** No OTP attempt cap, unlimited SMS send (pumping), limiter trusting `X-Forwarded-For`, per-IP only limits, race allows multiple redemptions, unbounded page size, no 429 handling, unlimited LLM calls per user.

**Severity guide:** Critical: SMS/LLM cost abuse unbounded with direct financial loss, OTP brute-forceable to account takeover. High: no login throttling, rate-limit bypass via header, mass enumeration of PII. Medium: weak limits (too generous) on reset/email send, race on coupon. Low: missing `Retry-After`, inconsistent 429 format. NOT a vulnerability: no rate-limit on endpoint serving small static public data; CDN-level limits handled upstream if verified.

**AI agent feasibility and limits:** P/F. Agent can run capped bursts and header-bypass variants. Limits: must stay low-volume (not a load test); production behind WAF may block IP; real SMS costs; CAPTCHAs cannot be bypassed.

**Safety and authorization:** Staging only; capped counts (e.g. <= 100 requests per test, <= 10 concurrent); never on production; sandbox SMS/email; no CAPTCHA bypass or solving; stop immediately on 5xx or degradation; notify owner before the run.

---

## 35 Penetration testing

**Goal:** Chain weaknesses like a real attacker to demonstrate business impact across web, API, mobile, cloud and social boundaries, within an agreed scope.

**Preconditions:** Signed scope and rules of engagement (targets, dates, allowed techniques, contact, emergency stop), written owner approval, staging/pre-prod mirror preferred, backups confirmed, test accounts, prior scan results (20-34) reviewed. PTES/OWASP WSTG methodology (https://owasp.org/www-project-web-security-testing-guide/, http://www.pentest-standard.org/).

**Checks:**
- [ ] Confirm written authorization, scope (IPs, domains, apps, APIs, cloud accounts), exclusions (prod DB writes, DoS, social engineering), testing window, and incident contact BEFORE any active test.
- [ ] Recon (passive): subdomains (`subfinder`, certificate transparency `crt.sh`), tech stack (`httpx`, `wappalyzer`), public repos/leaked creds (record them as findings; never use found credentials against live systems), mobile app store listings, DNS records, cloud buckets by naming.
- [ ] Attack-surface map: all hosts/ports (`nmap -sV` rate-limited), APIs, admin panels, third-party integrations, mobile backends, Firebase projects.
- [ ] Re-use outputs of 20-34 as leads; verify each candidate finding manually, not scanner-only.
- [ ] Authentication attacks: enumeration, weak reset, OTP bypass, session attacks (24, 28).
- [ ] Authorization attacks: horizontal/vertical escalation, BOLA/BFLA across tenants (25, 26, 31).
- [ ] Input attacks: injection, SSRF, XXE, deserialization, file upload to execution (27).
- [ ] Business-logic abuse and workflow bypass (36).
- [ ] Client-side: XSS to account takeover chains, CSRF, clickjacking, postMessage, open redirect + OAuth token theft.
- [ ] Mobile: repackaging resistance, Frida hooks of auth checks, deep-link abuse, local data theft, API replay from app (32).
- [ ] Cloud/infra pivots: SSRF to metadata -> IAM creds; exposed buckets; over-permissive service accounts; CI/CD secrets (37).
- [ ] Chain findings into a realistic attack path (e.g. IDOR -> PII -> reset-token leak -> admin takeover) and document each step with proof.
- [ ] Post-exploitation limited to proof (read one masked record, `id`/whoami output); no persistence, no lateral movement beyond scope, no data exfiltration of real data.
- [ ] Verify detection: did logging/alerting notice the attack (blue-team value)? (see 150).
- [ ] Retest after fixes (type 121): each fixed finding re-attempted with original and variant payloads.
- [ ] Cleanup: remove test data/accounts/uploaded webshell-like proof files, revoke tokens created, list artifacts left.
- [ ] Report: executive summary, scope, methodology, findings with CVSS v3.1/4.0 vector, evidence, repro, remediation, retest status, limitations/not-tested list.

**Tools/commands:** Burp Suite, ZAP, `nmap`, `subfinder`/`amass`, `httpx`, `ffuf`, `nuclei`, `sqlmap`, `jwt_tool`, `frida`/`objection`, MobSF, `metasploit` (only if scoped), `trufflehog`, `ScoutSuite`/`prowler` (cloud, read-only), `interactsh`.

**Pass criteria:** All in-scope areas covered per methodology; each finding verified with reproducible evidence and impact; no unresolved critical/high before release; retest confirms fixes.

**Typical bugs found:** Chained low-severity issues escalating to takeover (IDOR + enumeration + weak reset), exposed admin/staging hosts, SSRF-to-cloud creds, permissive Firebase rules, hardcoded secrets in mobile, business-logic fraud.

**Severity guide:** Use CVSS plus business impact. Critical: unauthenticated compromise of data/accounts or infrastructure. High: authenticated compromise of other users or admin functions. Medium: limited-impact exploit needing conditions. Low: hardening gaps. Informational: best-practice notes. NOT a vulnerability: theoretical issues without a demonstrated path, scanner noise, out-of-scope third-party issues, self-inflicted (self-XSS).

**AI agent feasibility and limits:** P. Agent can do recon, manual-style probing, chaining analysis and report writing for in-scope staging targets. Limits: creative exploitation, social engineering, physical, and anything beyond scope require explicit human owner approval; agent must not self-authorise.

**Safety and authorization:** Written approval from the asset owner is mandatory; staging/pre-prod by default; production is out of scope for agent runs (SKILL.md rules 0.1 and 0.11); a production pentest is a human-led engagement with its own written scope, stop-word and monitoring; no DoS, no data destruction, no real-user data access; mask secrets/PII; third-party services (payment gateways, Firebase backend itself, cloud provider) follow each provider's pentest policy (e.g. AWS/GCP permit testing of your own resources but forbid DoS).

---

## 36 Business-logic abuse

**Goal:** Find ways to use legitimate features in unintended sequences, quantities or states to gain money, access or data (OWASP WSTG BUSL, API6:2023).

**Preconditions:** Understanding of business rules (pricing, coupons, referral, wallet, subscription, inventory, booking, workflows/state machines); staging with sandbox payments (Stripe test mode, test cards); two accounts.

**Checks:**
- [ ] Map workflows and state machines (cart -> checkout -> pay -> fulfil; draft -> submit -> approve); list allowed transitions and who can trigger each.
- [ ] Step skipping: call final step (confirm/pay/approve/complete) directly without prior steps; expected rejected.
- [ ] State rollback/forbidden transitions: cancel after fulfil, refund after refund, edit approved record, reopen closed items.
- [ ] Price/amount tampering: modify `price`, `amount`, `total`, `currency`, `quantity`, `discount` in client request; expected server recomputes from catalogue.
- [ ] Negative/zero/fractional/huge quantities and amounts (`-1`, `0.001`, `1e9`, `2147483648`): no credit generation, no overflow, no free items; rounding abuse (many tiny transactions).
- [ ] Coupon/promo/referral abuse: reuse of single-use codes, stacking, applying after payment, applying to excluded items, self-referral, multiple accounts same device, expired codes; parallel redemption race (10 concurrent) must redeem once.
- [ ] Currency/locale tricks: change currency param to cheaper unit; amount in different units.
- [ ] Payment flow: tamper with success callbacks; mark order paid via client redirect/`success_url` param; server must confirm via signed webhook/PSP API; verify webhook signature and amount match; replayed webhook does not double-credit (type 45/97/136).
- [ ] Idempotency/double-spend: submit same transaction twice, double-click, network retry; expected once.
- [ ] Wallet/credits/points: transfer to self, negative transfer, race withdraw (two parallel withdrawals exceeding balance), refund loops.
- [ ] Trial/subscription abuse: re-trial with new email, downgrade-after-use, access after cancel/expiry (entitlement checked server-side with expiry), restored purchases on another account.
- [ ] Feature/plan limit bypass: exceed free-tier limits by direct API call; client-only enforcement of limits.
- [ ] Inventory/booking: reserve all stock/slots without paying (hoarding); reservation timeout enforced; overbooking with parallel requests.
- [ ] Ratings/reviews/votes: multiple votes per user, vote on own content, review without purchase.
- [ ] Time-based logic: device clock tampering for trials, expiry, scheduled offers; server time is source of truth; timezone/DST edge cases at midnight boundaries.
- [ ] Invitation/role flow: reuse invite links, join org without approval, remove last admin, accept invite for different email.
- [ ] Data integrity abuse: edit immutable records (invoices, audit logs), IDs reused after delete.
- [ ] Workflow race conditions: simultaneous approve/reject, cancel/ship; final state consistent.
- [ ] File/content abuse: unlimited uploads, storing malicious content in profile fields displayed to others, spam via invites/messages.
- [ ] Information abuse: error messages or search facets revealing other customers' data; export features dumping everything.
- [ ] Verify fixes with parallel/replay tooling and re-check accounting totals reconcile (type 137).

**Tools/commands:** Burp Repeater/Turbo Intruder (parallel), `curl` with `xargs -P` for bursts (staging), Postman, Stripe test clocks/CLI (`stripe trigger`, `stripe events resend` in test mode), Playwright for multi-step flows, ledger/DB queries on staging to confirm totals.

**Pass criteria:** Server enforces rules independent of client; each abuse attempt rejected or yields no gain; money/credit/stock totals reconcile after tests.

**Typical bugs found:** Client-controlled price, coupon reuse/race, skipping payment step, negative quantity credit, trial reset, entitlement not revoked, double-spend wallet race, unvalidated webhook.

**Severity guide:** Critical: free goods/money, forged payments, unlimited credit at scale. High: coupon/referral abuse repeatable, privilege via workflow skip, entitlement bypass. Medium: limited fraud with constraints, state inconsistencies. Low: cosmetic/rule inconsistencies without gain. NOT a vulnerability: behaviour matching documented business rules (e.g. intentional one-time grace refund); test cards/test-mode payments.

**AI agent feasibility and limits:** P. Agent can enumerate states, tamper parameters, run race bursts on staging. Limits: depends on understanding unwritten business rules; a human must confirm what is "intended"; financial effects must only occur in sandbox.

**Safety and authorization:** Sandbox payment mode only; never real cards or real money flows; staging data; cap parallel bursts (<= 10-20); never trigger real emails/SMS/shipments; clean up created orders/credits.

---

## 37 Infrastructure / cloud config

**Goal:** Verify hosting, cloud account, network, storage, CI/CD and server configuration are least-privilege, patched and not exposing internals.

**Preconditions:** Read-only audit access to cloud accounts/consoles (AWS/GCP/Azure/Firebase/Vercel/Cloudflare), IaC repo (Terraform/CloudFormation/Docker/K8s), CI config, DNS records; approval for external port scans of owned hosts.

**Checks:**
- [ ] Public exposure of storage: S3/GCS/Azure buckets and Firebase Storage not publicly listable/writable unless intended; test `curl https://bucket.s3.amazonaws.com/` (list) and unauthenticated GET/PUT on staging; check ACLs, bucket policies, "Block Public Access" on.
- [ ] Databases/caches not internet-exposed (Postgres 5432, MySQL 3306, MongoDB 27017, Redis 6379, Elasticsearch 9200, Memcached 11211, SSH 22 restricted); `nmap -Pn -p` on owned hosts; security groups/firewalls restrict by source; no `0.0.0.0/0` admin ports.
- [ ] Management interfaces not public: Kubernetes API/dashboard, Docker socket/2375, Jenkins, Grafana, Kibana, phpMyAdmin, Adminer, `/actuator`, `/metrics`, `/debug/pprof`, `/server-status`.
- [ ] IAM least privilege: no `*:*` policies; service accounts scoped; no long-lived root/owner keys; MFA on all human admins; unused users/keys removed; key rotation <= 90 days; Firebase/GCP service-account keys avoided (use workload identity).
- [ ] Secrets management: secrets in secret manager/CI secrets, not env files in repo, Docker layers, or function configs; logs do not echo secrets (see 23).
- [ ] Cloud metadata protection: IMDSv2 enforced (AWS), SSRF cannot reach 169.254.169.254; GCP metadata header requirement.
- [ ] Encryption: storage, DB snapshots, backups encrypted at rest (KMS); TLS in transit between services; managed DB requires SSL.
- [ ] Logging and monitoring enabled: CloudTrail/Cloud Audit Logs, access logs for buckets/LB, alerts on root login, IAM change, spike in spend; log retention set; logs protected from tampering.
- [ ] Backups: automated, tested restore, separate account/region, not publicly accessible (type 51).
- [ ] Patching: OS/images/runtime versions supported (Node LTS, Python, Java); container base images scanned (`trivy image`); no EOL software.
- [ ] Containers/K8s: non-root user, read-only root FS, no `privileged`, no hostPath/docker.sock mounts, resource limits, network policies, secrets not in env of pod spec plain text; `kube-bench` clean.
- [ ] IaC scan: `checkov -d .`, `tfsec`/`trivy config .`, `kics`; expected no high misconfigs (open SG, unencrypted volumes, public buckets).
- [ ] Cloud posture scan (read-only): `prowler`, `ScoutSuite`, `cloudsplaining`, GCP `gcloud asset` / Security Command Center; CIS benchmark deviations triaged.
- [ ] Serverless: functions have minimal IAM role, auth required on HTTP triggers (`--allow-unauthenticated` only if intended), timeout/memory/concurrency limits, env vars not holding secrets.
- [ ] Firebase/Google: unrestricted API keys, Storage and Firestore rules (31), Functions public invoker, Hosting rewrites exposing internals, authorized domains.
- [ ] DNS/subdomain hygiene: dangling CNAME to deleted services (takeover), forgotten staging/dev hosts publicly reachable; wildcard certs scope; SPF/DKIM/DMARC set; CAA record present.
- [ ] CDN/WAF: origin IP not directly reachable (origin accepts only CDN IP/mTLS); WAF in block mode for common rules; cache rules do not cache private content; cache key excludes auth poisoning.
- [ ] Staging/dev environments: not indexed, protected by auth/IP allowlist, no prod data, no prod credentials (type 117 parity).
- [ ] CI/CD security: protected branches and required reviews; pipeline permissions least privilege (`permissions:` in GitHub Actions); third-party actions pinned to SHA; `pull_request_target` misuse reviewed; self-hosted runners isolated; artifact signing; OIDC instead of long-lived cloud keys.
- [ ] Source/registry exposure: `.git` directory, package registry tokens, container registries (public images leaking secrets).
- [ ] Cost/abuse guardrails: budgets and quota alerts, per-service caps (see 34).
- [ ] Error pages/default pages: no default server pages, directory listing off, no stack traces; `robots.txt` not listing secrets.
- [ ] Time sync, NTP and server timezone UTC (cross-check type 140).

**Tools/commands:** `prowler aws|gcp|azure`, `ScoutSuite`, `checkov -d .`, `trivy image|fs|config`, `tfsec`, `kube-bench`, `kubescape`, `nmap -sV -Pn --top-ports 100 <owned host>` (rate-limited, approved), `testssl.sh`, `aws s3 ls s3://bucket --no-sign-request`, `gcloud storage ls gs://bucket`, `subfinder` + `dnsx` + `nuclei -t dns/`, `gh api` for repo/org settings, `shodan` (read-only host lookups on own IPs).

**Pass criteria:** No public data stores or admin ports, least-privilege IAM, logs/backups/encryption enabled, IaC clean of high findings, CI hardened.

**Typical bugs found:** Public buckets, open DB ports, over-permissive IAM roles, service-account keys in repos, exposed admin panels, dangling DNS, unpatched images, origin IP exposed bypassing WAF, unpinned Actions, staging with prod data.

**Severity guide:** Critical: publicly accessible database/bucket with user data, exposed root/admin credentials, unauthenticated admin panel. High: over-permissive IAM enabling privilege escalation, origin bypass of WAF, takeover-able subdomain, no MFA on admins. Medium: missing logging/encryption, EOL software without known exploit, unrestricted outbound. Low: missing CAA, minor hardening gaps. NOT a vulnerability: public static-asset buckets by design (read-only, no sensitive data), public GitHub repo intended open-source, Firebase client config.

**AI agent feasibility and limits:** P/F. Agent can run read-only posture scanners, review IaC, DNS and headers. Limits: needs credentials and scope approval; cloud audit credentials must be read-only; agent should not change configs; port scans need owner approval.

**Safety and authorization:** Read-only audit roles only (SecurityAudit/ViewOnly); no config changes, no writes to buckets, no probing of third-party hosts; port scans only on owned/approved hosts at low rate; never use discovered keys beyond a read-only identity check with owner approval; mask all secrets.

### 37.A Passive deployed-config probe on live or shared systems (reads only)
- [ ] With read-only requests (GET/HEAD, one per path, capped at about 30 total) check exposed items: `/swagger`, `/api-docs`, `/openapi.json`, `/graphql` introspection flag, `/.git/HEAD`, `/.env`, `/actuator`, `/debug`, `/server-status`, source maps (`*.js.map`), `robots.txt`/`sitemap.xml` leaks, directory listing, default pages.
- [ ] Response headers and TLS: `curl -sI`, `testssl.sh --fast` (unverified), CORS with an `Origin` header, cookie flags, `Server`/`X-Powered-By` versions.
- [ ] Bundle/config content: grep the shipped JS for secrets and environment names (JWT secrets, service keys, internal hosts, `localhost`, staging URLs, demo/seed credentials) and public pages for auto-seeded demo data (demo coupons, demo accounts present in production).
- [ ] Pass: no docs/debug/source maps/secrets exposed in production; demo seed data absent. A found secret is reported masked with a rotate line and never used.
**Safety**: read-only, no fuzzing and no login attempts on live; stay within the intake request cap and rate limit; mask every secret.

## 174 Jurisdiction compliance mapping (technical checks only)
**Goal**: Map the product to the legal regimes of its markets and test the technical controls; legal conclusions stay with counsel.
**Preconditions**: Intake `legal_regimes`, markets, data categories, payment flows; extends 33, 157; label every legal interpretation "needs legal sign-off".
**Checks**
- [ ] Build a regime table per market: GDPR/UK GDPR/PECR (EU, UK), POPIA (South Africa), DPDP (India), PIPL and ICP/network rules (China), CCPA/CPRA, COPPA/age rules, EAA accessibility (EU), app store policy per region.
- [ ] PCI DSS scope: card data never touches our servers (hosted fields/redirect, SAQ A) or does (SAQ D); check network traffic and logs for PAN/CVV, no card data in URLs/logs/analytics (see 136).
- [ ] Data subject rights: access/export, deletion (including backups policy), correction, consent withdrawal, objection; response time visible; identity verification step.
- [ ] Consent and cookies: nothing non-essential before consent (see 157), records of consent, age gate, marketing opt-in separate (PECR/POPIA direct marketing).
- [ ] Data location and transfers: where the database, storage, analytics and email provider are hosted; cross-border transfer notice; sub-processor list matches reality (network log vs privacy policy).
- [ ] Retention and breach readiness: retention periods enforced by job (see 54, 156), logs without PII (see 150), incident contact and breach process documented.
- [ ] Accessibility law: automated WCAG 2.2 AA results plus the honest coverage statement (see 59.A).
**Tools/commands**: Browser network inspection, `grep` for PAN patterns in logs (Luhn check script), privacy policy vs actual hosts (request log), cookie scanners, Lighthouse/axe, data export and delete flows with test users.
**Pass criteria and thresholds**: Each market has a table with technical controls Pass/Fail/Not tested and a "needs legal sign-off" tag; no card data in our systems when SAQ A is claimed; rights flows work end to end.
**Typical bugs found**: Trackers firing before consent; delete leaves data in search/analytics; privacy policy lists wrong processors; card number in logs; no age gate; export missing fields.
**Severity guide**: High for PAN in logs or tracking before consent in a regulated market; Medium for missing rights flow or wrong policy statements; Low for wording.
**AI agent feasibility and limits**: P. The agent verifies technical behaviour; legal interpretation is Inferred and goes to counsel.
**Safety**: Test accounts only; masked data; do not submit real data-subject requests; no legal advice in the report.
