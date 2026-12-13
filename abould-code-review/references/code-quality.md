# Code quality reference (code-level testing types 122-135 plus AI-code smells and the verification gate)

Source: research agent files of 13 Dec 2026; claims marked unverified or [K] were not re-fetched. Re-check before relying on them.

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
- [ ] Cognitive complexity (Sonar metric) <= 15 per function (Sonar rule default threshold 15, from memory, unfetched).
- [ ] Function length (policy): ~60 lines soft limit; Flutter `build()` ~150 lines before extracting widgets; files > ~500 lines flagged; nesting depth > 4; parameters > 5-7.
- [ ] Duplication via jscpd/Sonar: on new code <= 3% (verified Sonar way gate); overall <= 5% (policy); FlutterFlow export duplication grouped as one low finding.
- [ ] Sonar way gate conditions replicated if no SonarQube: no new issues, security hotspots reviewed 100%, new-code coverage >= 80%, new-code duplication <= 3% (all verified at the Sonar 2026.2 docs; note "no new issues" may be rating-based, rating A, in some configs).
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
