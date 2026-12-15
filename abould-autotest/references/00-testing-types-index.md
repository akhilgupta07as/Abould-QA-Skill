# Master list of testing types (186 = 171 base + 15 additions numbered 172-186), from the taxonomy agent

Feasibility key: F = AI agent can do fully, P = partly, N = needs a human.

1 Functional: 1 Feature/requirement; 2 Positive/negative path; 3 Boundary/equivalence; 4 Edge-case/error-state; 5 End-to-end/user-journey; 6 Form validation; 7 State/navigation; 8 Data-driven/combinatorial; 9 Business-rule/workflow; 10 Content/copy
2 Performance family: 11 Performance/benchmark; 12 Load; 13 Stress; 14 Spike; 15 Soak/endurance; 16 Scalability; 17 Capacity; 18 Volume; 19 Web performance (Core Web Vitals)
3 Security: 20 SAST; 21 DAST; 22 Dependency/SCA; 23 Secrets scanning; 24 Authentication; 25 Authorization/RBAC; 26 IDOR/BOLA; 27 Injection; 28 Session/JWT/cookie; 29 API security; 30 CORS/headers/TLS; 31 Firebase rules/App Check; 32 Mobile security (MASVS); 33 Privacy/compliance; 34 Rate-limit/brute-force/abuse; 35 Penetration testing; 36 Business-logic abuse; 37 Infrastructure/cloud config
4 API/contract: 38 API functional; 39 Schema/contract; 40 Consumer-driven contract; 41 API fuzzing/property-based; 42 API versioning/backward compatibility; 43 Pagination/filter/sort; 44 API rate-limit/quota; 45 Webhook
5 Database: 46 Schema/migration; 47 Integrity/constraints; 48 Transaction/isolation; 49 Data migration/ETL; 50 Index/slow query; 51 Backup/restore; 52 Seed/fixture; 53 Firestore modeling/cost; 54 Data retention/deletion
6 UI/UX: 55 Visual regression; 56 Layout/responsive; 57 Design-fidelity (Figma); 58 Usability/heuristic; 59 Accessibility (web); 60 Mobile accessibility; 61 Localization/i18n; 62 RTL; 63 Dark mode/theming; 64 Text scaling; 65 Empty/loading/error states; 66 Microcopy
7 Compatibility: 67 Browser; 68 OS version; 69 Device/OEM; 70 Screen size/density/foldable; 71 Orientation; 72 Network conditions; 73 Email-client compatibility
8 Mobile-specific: 74 Install/upgrade/uninstall; 75 Permissions; 76 Interruptions; 77 Background/foreground lifecycle; 78 Battery/thermal; 79 Memory/leaks; 80 Crash and ANR; 81 Offline/sync; 82 Deep links; 83 Push notifications; 84 App store compliance; 85 Release signing/build; 86 Gestures; 87 Biometric; 88 Camera/media/sensors; 89 In-app purchase/subscription; 90 OTA/force update; 91 App size
9 Reliability: 92 Crash/stability; 93 Recovery/failover; 94 Chaos; 95 Retry/timeout/backoff; 96 Error handling; 97 Idempotency; 98 Concurrency/race; 99 Data loss/durability; 100 Graceful degradation; 101 Disaster recovery drill
10 Smoothness: 102 FPS/jank; 103 Startup time; 104 Animation; 105 Scroll performance; 106 Shader/first-run jank
11 Process-level: 107 Smoke; 108 Sanity; 109 Regression; 110 Exploratory; 111 UAT; 112 Alpha/beta; 113 A/B experiment validation; 114 Release/deployment verification; 115 Rollback; 116 Config/feature-flag; 117 Environment parity; 118 CI/CD pipeline; 119 Test-data management; 120 Flaky test triage; 121 Confirmation/retest
12 Code-level: 122 Unit; 123 Component/widget; 124 Integration; 125 Snapshot; 126 Mutation; 127 Static analysis/lint/types; 128 Code quality/complexity; 129 Coverage; 130 Dependency health; 131 License compliance; 132 Architecture/code review; 133 Build reproducibility; 134 Dead code/bundle analysis; 135 Documentation accuracy
13 Specialized: 136 Payments; 137 Payment reconciliation; 138 OTP/SMS; 139 Email delivery; 140 Time zones/dates/DST; 141 Currency/tax/rounding; 142 File upload/download; 143 Search; 144 Maps/geolocation; 145 Real-time/WebSocket; 146 Multi-tenant isolation; 147 Roles/permissions matrix; 148 Export/import/reports; 149 Third-party integrations; 150 Observability/logging; 151 SEO; 152 PWA; 153 Admin panel/destructive-action safeguards; 154 Analytics/tracking; 155 Cache/search-index invalidation; 156 Scheduled jobs/queues; 157 Legal/consent flows
14 AI/LLM: 158 Accuracy/groundedness; 159 Hallucination; 160 Prompt injection; 161 Jailbreak/safety/toxicity; 162 PII/data leakage; 163 Bias/fairness; 164 Consistency; 165 Cost/latency; 166 Agent/tool-action; 167 RAG retrieval quality; 168 Prompt/model regression; 169 Fallback behavior; 170 Output schema validity; 171 Multilingual quality
15 Additions (172-186; full sections in the file named): 172 Regional reachability and market-profile (03): hosts blocked per market, regional probe, local devices/push; 173 Supply-chain and CI/CD pipeline hardening (04): pinned actions, workflow permissions, SBOM, signing, branch protection; 174 Jurisdiction compliance mapping (02): GDPR/POPIA/PIPL/DPDP/EAA/PCI scope as technical checks; 175 UI-to-server truth and state-propagation (01): four-rung oracle ladder and state x surface matrix; 176 Requirements traceability and test-case quality (01): requirement-case-defect links, case lint, effective vs raw counts; 177 Cross-product suite consistency (01): seats, billing, roles and sync across apps; 178 Caching (04): browser/HTTP/CDN/service-worker/server/mobile caches, invalidation, per-user keys, stale and leaked data; 179 Pagination and long lists (04): offset vs cursor, stable sort with tie-breaker, page limits, counts, deep links, load-more errors, virtualization; 180 Loading-state simulation and skeleton screens (03): deliberate throttling/delay/failure injection, skeleton/shimmer, CLS, section loading, optimistic UI, loading accessibility; 181 Perceived performance and smoothness under real conditions (03): frame budgets, p50/p95, jank tools, rebuild storms, low-end/CPU throttle, honest real-device vs emulator limits; 182 Build verification (01): build identity, launch, environment, sign-in and P0 flows, ACCEPT or REJECT before deeper testing; 183 Account lifecycle (01): sign up to deletion as one chain; 184 Multi-tab and multi-device session (01): sign-out, stale tabs, lost updates; 185 In-app notification (01): recipients, unread count, read state, tap target; 186 Broken-link and dead-end crawl (01): links, buttons and assets for every role.
Lettered sub-checks (for example 72.A, 98.A, 153.A) are appended under their numbered section; load them with the section.

Severity mapping (references use S1-S4, reports use words): S1 = Critical, S2 = High, S3 = Medium, S4 = Low. Use the report words in findings.

## Quick-pick: which sections to load for which task
Load only the listed sections (not whole files). Extract one section: `awk '/^## 98 /{f=1;next} /^## /{f=0} f' 03-performance-reliability-mobile.md` (unverified), then its `98.A` lettered sub-sections (they sit inside the same range as `### 98.A`). Files: 01 types 1-10, 107-121, 136-157, 175-177; 02 types 20-37, 174; 03 types 11-19, 67-106, 172, 180-181; 04 types 38-54, 122-135, 173, 178-179; 05 types 55-66, 158-171; 06 payment gateways; 07 stack sheets; 08 lessons.

| Task | Load these sections |
|---|---|
| URL only, no code, no accounts, no build or no database | `11-input-modes.md` (what runs, what is skipped, black-box substitutes, never-stuck rule) |
| Every web or app run | 178, 179, 180, 181 (always planned: caching, pagination for any list, loading states, smoothness) |
| Mobile app run | 178.M, 179.M, 180.M, 181.M (Flutter, React Native, native Android, native iOS groups inside each; plus the numbered body) |
| Web run | 178.W, 179.W, 180.W, 181.W (plus the numbered body of 178-181) |
| Lists, feeds and admin tables | 179 (+43, 105.A), 178, 180 |
| Slow network and loading behaviour | 180 (+65.A, 72), 178, 181 |
| New build or deployment (run first) | 182, 107 |
| App with sign-in | 183, 184, 24 |
| App with a notification centre or badge | 185, 83, 139 |
| Link and navigation check | 186, 7 |
| Quick smoke of a new web app | 107, 108, 1, 5, 6, 56, 59 |
| Security baseline (web + API) | 23, 24, 25, 26, 28, 29, 30, 34, 37 (+37.A), 146, 147 |
| Flutter/mobile release check | 74, 75, 77, 80, 81, 83, 84, 85, 32, 68 (+68.A), 69, 72 |
| Backend API and DB | 38, 39 (+39.A), 42, 43, 44, 46, 47, 48, 97, 98 (+98.A) |
| Payments | 136, 137, 97, 141 (+141.A), file 06, 89 if in-app |
| Performance | 11, 12, 13, 19, 103, 102; keep load on staging only |
| Multi-role admin panel | 146, 147, 153 (+153.A), 155, 175 |
| UI/UX and accessibility | 55-66 (+59.A, 61.A), 67 (+67.A) |
| AI feature | 158-171 (needs owner approval and a budget cap) |
| Pre-release / go-live | 114, 115, 116, 117, 150, 157, 174, 84, 85 |
| Retest after fixes | 121 (+121.A), 109, 176, file 08 A9, A10 |
| Global markets | 61, 62, 140, 141, 172, 174 |
| Code-level review | 122-135, 173; use the 16-area checklist in 04-api-database-code.md |

Commonly forgotten by agencies: upgrade/backward compatibility with old app versions; release-build-only behavior (R8, signing, flavors); process death and permission revocation; idempotency and races on payments/OTP; IDOR and tenant isolation; Firebase rules and App Check; secrets inside shipped APK/IPA/JS; migration and restore drills; time zone, DST and device-clock tampering; rounding and tax; network throttling and offline; text scaling, RTL, accessibility; rate limiting and SMS pumping; webhook replay and signatures; observability after launch; app store compliance incl. account deletion; rollback and feature flags; SEO and accessibility on marketing sites; LLM cost/latency/prompt injection and prompt regression; silent scheduled-job failures; test-data hygiene and flaky tests; dependency, license and supply-chain; environment parity.

Naming notes: smoke (broad build check) vs sanity (narrow post-fix check); load vs stress vs spike vs soak; pentest (human) vs DAST (automated) vs scan; Flutter integration_test is really E2E on device; WCAG 2.2 is current, WCAG 3.0 is a draft; OWASP LLM Top 10 has 2025 and 2026 versions (2026 published Aug 2026, renumbered; cite year with every ID); MASVS = requirements, MASTG = test guide.

Case design (v2.10): business flows, state transitions, decision tables, money invariants and a case library for marketplaces, payments and bookings are in `12-flow-based-case-design.md`; load it before writing cases for types 1-10, 97, 98, 136, 137, 141, 147, 175, 176.
