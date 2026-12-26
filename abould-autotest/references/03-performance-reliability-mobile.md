# Reference 03: Performance, Compatibility, Mobile-specific, Reliability, Smoothness (types 11-19, 67-106)

Safety precedence: SKILL.md section 0 applies. Production (E3) gets no load tests: single-user timing and at most 5 parallel read calls only. Ramps run on staging or local (E0/E1), stepwise with a stop on p95 or error-rate breach. Where any older text says otherwise, staging only applies. Research date 2026-12-13. Source tags: [V] verified from the cited page this session; [K] standard practice from prior knowledge, not re-fetched (treat as inferred until confirmed on the target project). Findings policy: only verified findings (reproduced, with evidence) go to developers; anything else is labelled "inferred".

Key sources:
- Core Web Vitals: https://web.dev/articles/vitals
- Lighthouse throttling: https://github.com/GoogleChrome/lighthouse/blob/main/docs/throttling.md
- Play vitals thresholds: https://support.google.com/googleplay/android-developer/answer/9844486 and https://developer.android.com/topic/performance/vitals
- Startup: https://developer.android.com/topic/performance/vitals/launch-time ; frames: https://developer.android.com/topic/performance/vitals/render ; ANR: https://developer.android.com/topic/performance/vitals/anr
- Macrobenchmark: https://developer.android.com/topic/performance/benchmarking/macrobenchmark-overview
- Flutter: https://docs.flutter.dev/perf/ui-performance , https://docs.flutter.dev/perf/impeller
- k6 test types: https://grafana.com/docs/k6/latest/testing-guides/test-types/
- 16 KB pages: https://developer.android.com/guide/practices/page-sizes ; target API: https://support.google.com/googleplay/android-developer/answer/11926878
- adb: https://developer.android.com/studio/command-line/adb

## Global rules for every type below
- Use your own AVD or a named real device; always target with `adb -s <serial>`; never `adb kill-server`, never touch other emulators; never use `adb shell am kill-all` / `pm clear` on devices you do not own.
- Measure release-like builds (Android: release/benchmark build type, non-debuggable; Flutter: `--profile` for diagnosis and `--release` for final numbers; iOS: Release on a real device). Debug numbers are only valid for relative A/B and leak hunting.
- Repeat runs (min 5 for startup/frames, 3 for Lighthouse, report median and p90, never a single run). Record device model, OS, build id, network profile, charge state, thermal state.
- Load/stress/chaos only on staging or local; read-only probes on production; never against third-party systems (payment, SMS, maps, Firebase prod quotas).

---

## 11 Performance/benchmark
**Goal**: establish repeatable baselines for the user-critical operations (API latency, screen load, DB query, key flows) and detect regressions per build.
**Preconditions**: staging env with production-like data volume; fixed seed data; release-like build; fixed device/network profile; defined SLOs (p50/p95/p99) per operation.
**Checks**
- [ ] Define the top 5-10 journeys and per-endpoint SLOs (inferred default: p95 < 500 ms API, < 2.5 s screen ready) and get them confirmed by the owner.
- [ ] Run a k6 smoke test first (1-5 VUs, 30-60 s) to prove the script and baseline are valid [V k6 docs recommend smoke before load].
- [ ] Capture p50/p90/p95/p99, error rate, throughput; not averages alone.
- [ ] Run the same scenario 3+ times and compare variance; discard the warm-up (first N seconds / first request cold cache).
- [ ] Cold cache vs warm cache vs CDN hit/miss measured separately.
- [ ] Client-side: screen "time to interactive" with release build on a mid/low-end real device.
- [ ] Compare against previous release baseline stored in CI (k6 thresholds / Lighthouse CI assertions); fail the build on regression > agreed % (inferred 10%).
- [ ] Check payload sizes (gzip/brotli on, image sizes, over-fetching fields, N+1 calls per screen count).
- [ ] DB: slow-query log / `EXPLAIN` for the top queries hit by the journey (see type 50).
- [ ] Record test machine limits: the load generator itself must not be the bottleneck (CPU < 70%).
**Tools/commands**: `k6 run script.js` (ran OK on localhost [tested in sandbox 2026-12-13]; set `K6_NO_USAGE_REPORT=true` where outbound hosts are restricted) with `thresholds: { http_req_duration: ['p(95)<500'], http_req_failed: ['rate<0.01'] }`; Artillery `artillery run`; Lighthouse CLI; `adb shell am start -W`; Flutter DevTools.
**Pass criteria and thresholds**: no regression vs baseline beyond agreed budget; SLOs met at p95; error rate < 1% (inferred). Frame budget 16 ms @60 fps, 8 ms @120 fps [V Android render page].
**Typical bugs found**: N+1 API calls per screen, missing indexes, unpaginated lists, uncompressed images, chatty polling.
**Severity guide**: Critical = core journey p95 > 3x SLO or timeouts; High = 1.5-3x SLO; Medium = regression 10-50% non-core; Low = small drift.
**AI agent feasibility and limits**: high for API/web (scripted, deterministic). Mobile numbers need a real device; emulator numbers are relative only. Cannot judge "feels slow" without device capture.
**Safety**: staging only; ramp from smoke; never point at production or third-party endpoints.

## 12 Load
**Goal**: verify the system meets SLOs at expected (average and peak) production concurrency.
**Preconditions**: staging scaled like prod (or documented scale factor); realistic data mix; test users pre-created; rate limiters/WAF allow-listed for the generator IP (or tested separately); monitoring on server/DB.
**Checks**
- [ ] Derive target load from analytics (peak RPS, concurrent users); model workload mix (e.g., 70% reads, 20% writes).
- [ ] Use the ramp-up, plateau, ramp-down shape; plateau 5-60 min [V k6 docs]; avoid rollercoaster patterns.
- [ ] Use `ramping-arrival-rate` (open model) for RPS targets; `constant-vus` models only closed systems.
- [ ] Include think time and realistic per-user data (no single shared token/user hammering one row).
- [ ] Assert thresholds: p95 latency, error rate, plus business checks (`check()` on response body, not just status 200).
- [ ] Watch server-side: CPU, memory, DB connections, pool exhaustion, queue depth, GC pauses, 5xx.
- [ ] Check autoscaling reaction time and cold-start (serverless/Cloud Functions) latency.
- [ ] Verify auth/token refresh and session handling under load (token expiry mid-test).
- [ ] Verify no data corruption/duplicates after the run (row counts, orders created = orders accepted).
- [ ] Test client-visible degradations (timeouts, spinner > N s) by running one UI journey during the load.
**Tools/commands**: `k6 run --out json=out.json load.js` (ran OK [tested in sandbox 2026-12-13]); `k6 cloud` optional; Artillery; Locust; JMeter. Scenario skeleton: stages [{duration:'2m',target:50},{duration:'10m',target:50},{duration:'2m',target:0}].
**Pass criteria and thresholds**: p95 within SLO and error rate under agreed limit (inferred < 1%) for the whole plateau; no resource trending to saturation.
**Typical bugs found**: connection pool exhaustion, lock contention, rate limiter false positives, memory growth, slow third-party calls blocking threads, cold-start spikes.
**Severity guide**: Critical = errors/timeouts at expected load; High = SLO breach at expected peak; Medium = breach only at 1.5x peak; Low = noisy metrics.
**AI agent feasibility and limits**: high for script and analysis; needs infra access for server metrics. Local generator limits cap achievable RPS.
**Safety**: staging only; notify the infra owner; start at 10% load and double; hard stop on error rate > 20%; never hit production, SMS/email/payment providers (mock or sandbox them).

## 13 Stress
**Goal**: find behaviour above capacity and the failure mode (graceful vs catastrophic), and recovery afterwards.
**Preconditions**: as load; backups or disposable staging data; kill-switch for the generator.
**Checks**
- [ ] Step load beyond expected peak (1.5x, 2x, 3x) holding each step 5-10 min [V k6: above-average load].
- [ ] Identify the first saturating resource (CPU, DB, network, thread/connection pool).
- [ ] Verify failures are fast, explicit 429/503 (not hangs or 500 stack traces).
- [ ] Verify recovery: return to normal load, SLOs return within agreed time with no manual restart.
- [ ] Verify no data corruption or half-written records after overload.
- [ ] Verify the app UI under 503/429 shows retry and error states (type 96).
- [ ] Breakpoint test (ramp until failure) run a few times to get a stable limit [V k6 docs].
**Tools/commands**: k6 `ramping-arrival-rate` with `abortOnFail` thresholds; Artillery phases.
**Pass criteria and thresholds**: degradation is graceful and bounded; full recovery without restart; no data loss.
**Typical bugs found**: infinite retry storms, queue growth without bound, deadlocks, crash on OOM, leaked connections.
**Severity guide**: Critical = data corruption or no recovery; High = crash/restart needed; Medium = slow recovery; Low = noisy logs.
**AI agent feasibility and limits**: script and analysis easy; results depend on staging parity. Cloud auto-billing risk.
**Safety**: staging only; budget cap on cloud autoscaling; abort thresholds; schedule outside shared test hours.

## 14 Spike
**Goal**: verify a sudden surge (campaign push, flash sale) does not break or stall the system.
**Preconditions**: baseline load stable; autoscaling config known.
**Checks**
- [ ] Jump from baseline to 5-10x within seconds-minutes, hold briefly, drop back [V k6: very high load for a few minutes].
- [ ] Measure error rate during the first 60 s separately (autoscale lag).
- [ ] Verify queues/backlog drain after the spike; time to normal latency.
- [ ] Push-notification-triggered spike: many devices opening at once hit the same endpoints (type 83).
- [ ] Verify rate limiting protects dependencies (DB, third-party) rather than failing open.
- [ ] Repeat a second spike right after recovery (rebound behaviour).
**Tools/commands**: k6 stages [{duration:'10s',target:10},{duration:'30s',target:500},{duration:'3m',target:500},{duration:'10s',target:10}].
**Pass criteria and thresholds**: error rate during spike within agreed limit (inferred < 5%); recovery < agreed minutes.
**Typical bugs found**: cold starts, thundering herd on cache expiry, token endpoint overload.
**Severity guide**: Critical = outage persists after spike; High = long recovery; Medium = transient errors; Low = latency blip.
**AI agent feasibility and limits**: easy to script; infra metrics access needed.
**Safety**: staging only; never spike third-party APIs or real push/SMS senders.

## 15 Soak/endurance
**Goal**: expose slow leaks and drift (memory, connections, disk, logs, tokens) over hours.
**Preconditions**: stable moderate load; monitoring with trend graphs; log rotation known.
**Checks**
- [ ] Run average load for 4-24 h [V k6: soak = hours at average load].
- [ ] Plot memory, heap, open file descriptors, DB connections, thread count over time; flag monotonic growth.
- [ ] Watch p95 latency drift in the final hour vs first hour.
- [ ] Check disk growth (logs, temp files, DB bloat), cron/job overlap.
- [ ] Check token/session expiry, certificate and credential rotation inside the window.
- [ ] Client soak: leave the app foregrounded 1-4 h on a real device with a realistic repeat flow; sample `dumpsys meminfo` hourly (see 79).
- [ ] Verify scheduled jobs and websocket reconnects continue (type 145/156).
**Tools/commands**: k6 constant-vus 8-12 h; Grafana/Prometheus; `adb shell dumpsys meminfo <pkg>` loop; `adb shell dumpsys batterystats`.
**Pass criteria and thresholds**: no monotonic resource growth; p95 drift < 10% (inferred).
**Typical bugs found**: connection leaks, cache without eviction, log disk-fill, timer/subscription leaks, session expiry crash.
**Severity guide**: Critical = crash/OOM within the window; High = leak that would fail within a week; Medium = drift; Low = log noise.
**AI agent feasibility and limits**: long wall-clock; agent needs background-run ability and the sandbox may stop it (state this limit); sample periodically and persist results.
**Safety**: staging; confirm cost; watch disk quotas; stop on alert.

## 16 Scalability
**Goal**: verify capacity grows with added resources (horizontal/vertical) and find non-linear bottlenecks.
**Preconditions**: ability to change instance count/size on staging.
**Checks**
- [ ] Run the same load at 1, 2, 4 instances; plot throughput vs instances; expect near-linear until a shared bottleneck.
- [ ] Verify stateless behaviour (session affinity, in-memory caches, local files).
- [ ] Verify DB scaling (read replicas, connection limits, hot partitions/hot documents in Firestore; per-document write rate depends on workload, contention and index count, no fixed published figure [V https://firebase.google.com/docs/firestore/best-practices]).
- [ ] Verify autoscaling policies trigger scale-out and scale-in without dropping in-flight requests.
- [ ] Verify scale-in drains connections (websockets, long uploads).
**Tools/commands**: k6; cloud console/CLI for instance count; Firestore key visualizer [K].
**Pass criteria and thresholds**: throughput scales >= 70% of linear (inferred) up to the target.
**Typical bugs found**: sticky sessions, single-writer bottleneck, hot keys, shared lock.
**Severity guide**: High = no scaling benefit; Medium = sublinear; Low = slow scale-in.
**AI agent feasibility and limits**: requires infra access; otherwise report as not tested.
**Safety**: staging; cost cap; revert instance counts.

## 17 Capacity
**Goal**: determine the max sustainable users/RPS within SLO and the headroom vs forecast.
**Preconditions**: results from load/stress; growth forecast.
**Checks**
- [ ] From breakpoint results compute max RPS at SLO; state headroom vs current peak and 12-month forecast.
- [ ] Record per-user resource cost (CPU, memory, DB IOPS, bandwidth) to project cost.
- [ ] Check quotas/limits (Firebase, API gateways, SMS, third-party rate limits, DB connection max, storage).
- [ ] Define alert thresholds at 60-70% capacity (inferred).
**Tools/commands**: k6 breakpoint; cloud quota pages.
**Pass criteria and thresholds**: headroom >= 2x current peak (inferred; confirm with owner).
**Typical bugs found**: unnoticed hard quotas, undersized DB tier.
**Severity guide**: High = headroom < 1.2x; Medium = < 2x.
**AI agent feasibility and limits**: analysis easy; forecasts need business input.
**Safety**: staging only.

## 18 Volume
**Goal**: verify behaviour with large data volumes (millions of rows/documents, large files, long lists).
**Preconditions**: seed script generating prod-scale data on staging.
**Checks**
- [ ] Seed 10x current data; re-run key journeys and list/search endpoints; compare latency.
- [ ] Pagination/cursor correctness at deep pages; `OFFSET` degradation.
- [ ] Mobile: list with 10k items, scroll memory and FPS (types 79, 105); large image/PDF upload and download.
- [ ] Reports/exports/imports with max rows; timeouts and memory (type 148).
- [ ] Index usage verified via `EXPLAIN`; migrations on large tables (lock time) (type 46).
- [ ] Single-record extremes: very long text, 1000 attachments, 100 MB file, deep nesting.
**Tools/commands**: SQL seed scripts; k6; `EXPLAIN ANALYZE`.
**Pass criteria and thresholds**: SLOs hold at projected volume; no OOM or timeouts.
**Typical bugs found**: full table scans, memory-loaded exports, UI freeze on big lists.
**Severity guide**: High = failure at projected volume; Medium = slow only at 10x.
**AI agent feasibility and limits**: seed generation easy; needs staging DB access.
**Safety**: never seed or bulk-delete production; label seed data for cleanup.

## 19 Web performance (Core Web Vitals)
**Goal**: pass Core Web Vitals at the 75th percentile for mobile and desktop and keep Lighthouse regressions out.
**Preconditions**: deployed URL (staging mirrors prod build and CDN); logged-out and logged-in states; field data (CrUX/RUM) if live.
**Checks**
- [ ] LCP <= 2.5 s, INP <= 200 ms, CLS <= 0.1 at p75, per mobile/desktop segment [V web.dev/articles/vitals].
- [ ] Field data first: PageSpeed Insights / CrUX / Search Console; lab data does not replace field data [V].
- [ ] Lighthouse mobile run, 3-5 runs, median: `lighthouse <url> --output json --output-path out.json --chrome-flags="--headless=new --no-sandbox"` (target must serve HTML, a JSON endpoint fails with "page provided is not HTML"; set `CHROME_PATH` if Chrome is not on PATH; `--no-sandbox` is needed as root/CI; [tested in sandbox 2026-12-13]) (default simulated throttling: 150 ms RTT, ~1.6 Mbps down, 4x CPU) [V throttling doc].
- [ ] Lighthouse navigation runs cannot measure INP (no input; web.dev says lab tools that only observe load do not report it, https://web.dev/articles/inp); use TBT as lab proxy and measure INP manually in DevTools Performance panel or with the `web-vitals` library [V].
- [ ] Re-run with `--throttling-method=devtools` and `--throttling.cpuSlowdownMultiplier=6` for low-end phones [V].
- [ ] LCP breakdown: TTFB, resource load delay, load time, render delay; check LCP image is not lazy-loaded, has `fetchpriority=high`, is preloaded [K].
- [ ] CLS: images/iframes/ads with width/height or aspect-ratio; web-font swap (`font-display`, size-adjust); late-injected banners (cookie bar) [K].
- [ ] INP: long tasks > 50 ms, heavy handlers, hydration cost, third-party scripts; interact with menus, forms, filters, not just first click [K].
- [ ] TTFB (inferred good < 800 ms), FCP (< 1.8 s), TBT (< 200 ms) as supporting metrics [K].
- [ ] Network waterfall: render-blocking CSS/JS, unused JS (coverage tab), bundle size per route, code splitting, image formats (AVIF/WebP), responsive `srcset`, compression, HTTP/2-3, cache headers, CDN.
- [ ] Test logged-in pages and SPA route transitions (soft navigations are not covered by a single Lighthouse load).
- [ ] Test with bfcache eligible (no `unload` handlers) and back/forward navigation.
- [ ] Set performance budgets in Lighthouse CI (`lhci autorun` with assertions) so regressions fail CI [K].
- [ ] Compare lab on throttled mobile vs real low-end Android over USB remote debugging.
**Tools/commands**: `npx lighthouse https://staging.example.com --preset=perf --form-factor=mobile --output=json,html --output-path=./lh --chrome-flags="--headless=new --no-sandbox"` (without `--output-path` multi-format output has no file name; [tested in sandbox 2026-12-13]); Chrome DevTools Performance and Lighthouse panels; PageSpeed Insights; `web-vitals` JS lib; WebPageTest; `@lhci/cli`.
**Pass criteria and thresholds**: LCP 2.5 s / INP 200 ms / CLS 0.1 at p75 [V]. Lighthouse score is advisory (inferred >= 90 mobile target).
**Typical bugs found**: unoptimized hero image, render-blocking fonts/scripts, layout shift from late banners, huge JS bundle, slow TTFB from cold server.
**Severity guide**: High = any CWV in "poor" on key landing/checkout; Medium = "needs improvement"; Low = Lighthouse audit hints only.
**AI agent feasibility and limits**: Lighthouse and DevTools traces are scriptable (high). Lab variance is real (use medians). Field p75 requires RUM/CrUX data, which the agent may not have (label lab-only results as such).
**Safety**: read-only, safe on production; respect robots/rate limits; do not run Lighthouse in a loop against third-party sites.

---

## 67 Browser compatibility
**Goal**: the web app works on supported browsers and versions.
**Preconditions**: support matrix (inferred default: last 2 versions of Chrome, Edge, Firefox, Safari; iOS Safari; Samsung Internet).
**Checks**
- [ ] Run the critical journeys on Chromium, Firefox, WebKit (Playwright projects) and real Safari/iOS Safari where possible.
- [ ] Safari-specific: date inputs, `100vh`, sticky/backdrop-filter, IndexedDB/ITP storage limits, autoplay, camera permissions, PWA install.
- [ ] Feature support: check APIs against browserslist/caniuse; polyfills; modern syntax transpile target.
- [ ] Cookies and third-party storage with blocked cookies; private mode.
- [ ] Print CSS and zoom 200%; extensions off.
- [ ] Console errors per browser (zero uncaught errors).
- [ ] Mobile browsers: address-bar resize, soft keyboard covering inputs, pull-to-refresh.
**Tools/commands**: `npx playwright test --project=chromium --project=firefox --project=webkit` (run `npx playwright install chromium` first; if the CDN is blocked or the pre-installed browser build differs from the Playwright version, set `launchOptions.executablePath` to the existing Chrome; chromium project ran OK [tested in sandbox 2026-12-13]); BrowserStack/Sauce for real devices.
**Pass criteria and thresholds**: all P0/P1 journeys pass on the supported matrix; no console errors.
**Typical bugs found**: WebKit layout/date input quirks, missing polyfill, CSS gap/flex differences.
**Severity guide**: High = journey blocked on a supported browser; Medium = visual break; Low = cosmetic.
**AI agent feasibility and limits**: Playwright WebKit is not real Safari; real iOS needs a device cloud. Say so in the report.
**Safety**: staging; test accounts.

### 67.A Cross-browser fallback when no local browsers exist
- [ ] If Safari, Firefox or Edge cannot run on the machine, use a Playwright matrix (`projects: chromium, firefox, webkit`) in a CI job (GitHub Actions `playwright install --with-deps`) or a hosted grid (BrowserStack/Sauce Local tunnel) pointed at staging. Playwright WebKit is a proxy for Safari, not Safari itself; real iOS Safari needs a real or hosted device.
- [ ] Minimum viable matrix: latest Chrome, Firefox, Safari (macOS + iOS), Edge, plus the market-dominant in-app browser. Run the P0 flows (login, main create/pay/submit flow, download/upload, date/number inputs, print/PDF) in every cell.
- [ ] Known divergences to check: date/time pickers, `100vh` mobile toolbars, `input type=file` capture, downloads (blob/anchor), cookies with `SameSite`/ITP, `position: sticky`, `backdrop-filter`, `Intl` formats, service workers on iOS.
- [ ] If a download of the browser build stalls or a tunnel is unavailable, report "not tested" per browser and keep the P0 flow list for the owner; never mark as Pass.
- [ ] Pass: P0 flows pass in every matrix cell with screenshots per cell. Severity High when a P0 flow fails in a mainstream browser.
**Safety**: staging only; the tunnel exposes staging to the vendor, so use test data and close the tunnel at the end.


## 68 OS version compatibility
**Goal**: the app works across supported OS versions (minSdk to latest; iOS min to latest, plus beta).
**Preconditions**: minSdk/targetSdk and iOS deployment target from build files; AVD images per API level.
**Checks**
- [ ] Test min supported, a middle, and latest OS; plus the latest preview/beta [K].
- [ ] Android 13+: notification runtime permission (POST_NOTIFICATIONS); 14: foreground service types, exact alarms; 15: edge-to-edge enforced for targetSdk 35; 16: predictive back [K, partially V on target API].
- [ ] Target API compliance: new apps and updates must target Android 16 (API 36) from 2026-08-31 [V Play target-API page].
- [ ] 16 KB page size support for apps using native libs (see 85) [V].
- [ ] iOS: new-OS UI changes, permission prompts, background limits.
- [ ] Deprecated API usage warnings in build logs; behaviour-change docs per target SDK.
- [ ] Install on API minSdk and verify no `NoSuchMethodError` / missing API crash.
**Tools/commands**: `sdkmanager "system-images;android-<N>;google_apis;x86_64"`; `avdmanager create avd -n <own_name> ...`; `adb -s <serial> shell getprop ro.build.version.sdk`.
**Pass criteria and thresholds**: all journeys pass on min, mid, latest.
**Typical bugs found**: edge-to-edge overlap, permission flow differences, crashes on old API.
**Severity guide**: Critical = crash on launch on a supported OS; High = flow blocked; Medium = layout.
**AI agent feasibility and limits**: Android emulators easy; iOS simulators need macOS host; real OEM behaviours need devices.
**Safety**: use own AVDs; explicit `-s`.

### 68.A Minimum OS and device matrix, and OS-specific behaviour
- [ ] Choose the matrix from intake `supported` and market share, record it in the plan, and report which cells ran: lowest supported OS, current-1, current; one low-RAM device (<=3 GB); one OEM with aggressive process killing (Xiaomi, Oppo/Vivo, Huawei, Samsung battery saver); one small and one large/foldable screen; a no-Google-services device when the market needs it.
- [ ] Behaviour that changes with OS version must be tested on the newest OS at least once: Android 15 app-freezer limiting background polling (a poll loop slowed to about 1 request per 20 s), Android 13+ notification permission, Android 14 foreground-service types and exact-alarm permission, iOS background refresh and low-power mode. Test the feature that depends on timers, polling, push or background work in the background for 10 minutes and compare to foreground.
- [ ] Emulator/simulator images count as "inferred" for OEM and battery behaviour; say so. `avdmanager list target`, `sdkmanager --list`, `xcrun simctl list runtimes` (unverified) to see what is installed.
- [ ] Pass: every cell in the matrix ran or is listed under Not tested with a reason; no crash or broken core flow on the lowest and newest OS.
**Safety**: own test devices/emulators only; do not install on a personal phone without consent.


## 69 Device/OEM compatibility
**Goal**: catch OEM-specific behaviour (Xiaomi, Samsung, Oppo, Vivo, Huawei, Pixel) and low-end hardware issues.
**Preconditions**: top devices from Play Console/Firebase Analytics by user share; device cloud (Firebase Test Lab, BrowserStack) or physical devices.
**Checks**
- [ ] Test top 5-10 devices by user share plus one low-RAM (2-3 GB) device and one older chipset.
- [ ] OEM background killers (MIUI, ColorOS, One UI battery optimization): background services, push delivery, alarms (see 77, 83).
- [ ] OEM keyboards, system fonts, gesture navigation vs 3-button, notches/cutouts.
- [ ] GPU/driver issues: render glitches with Impeller/Vulkan on specific GPUs (type 106).
- [ ] Camera/biometric hardware variations (88, 87).
- [ ] Per-device crash rate in Play vitals: threshold 8% of daily users on one phone model is "bad behaviour" [V Play vitals].
- [ ] Firebase Test Lab robo test across a device matrix (`gcloud firebase test android run --type robo --app app.apk --device model=...,version=...`) [K].
**Tools/commands**: `gcloud firebase test android models list`; `adb -s <serial> shell getprop ro.product.manufacturer`.
**Pass criteria and thresholds**: no crash/ANR on matrix; per-model crash < 8% [V].
**Typical bugs found**: killed background service, keyboard overlap, vendor-specific permission screens, GPU glitches.
**Severity guide**: High = blocked journey on a top-5 device; Medium = visual; Low = rare device.
**AI agent feasibility and limits**: needs real devices or paid cloud; emulators do not reproduce OEM behaviour.
**Safety**: use own/assigned devices; cloud runs cost money (ask first).

## 70 Screen size/density/foldable
**Goal**: layouts work on small phones to tablets, all densities, foldables and split-screen.
**Preconditions**: device list; `wm` commands usable on own AVD/device.
**Checks**
- [ ] Sizes: 320x568 dp class, typical 360x800, large phone, 7/10 inch tablet, foldable inner display.
- [ ] Density: `adb -s <s> shell wm density 320` / `wm size 1080x1920`; reset with `wm density reset` and `wm size reset` (always reset after).
- [ ] Font scale 1.3x and display size largest (type 64).
- [ ] Multi-window / split-screen / freeform; resizable activities; fold/unfold continuity (state kept).
- [ ] Android 16 ignores orientation/resizability restrictions on large screens for targetSdk 36 [K; verify in target-SDK behaviour changes].
- [ ] No clipped text, overflow bars (Flutter yellow-black), unreachable buttons, safe-area insets.
- [ ] Images use correct density assets (no blurry/oversized).
**Tools/commands**: `adb shell wm size`, `wm density`; Flutter `MediaQuery`/device preview; Android Studio resizable emulator.
**Pass criteria and thresholds**: no overflow or clipped content at any tested size; tap targets >= 48 dp [K].
**Typical bugs found**: RenderFlex overflow, fixed heights, tablet stretched layouts, state lost on fold.
**Severity guide**: High = control unreachable; Medium = overflow; Low = spacing.
**AI agent feasibility and limits**: good with emulators and screenshots; physical fold hinge needs a device.
**Safety**: reset wm overrides at the end, own device only.

## 71 Orientation
**Goal**: rotation does not lose state, crash, or break layouts (or locked orientation is intentional).
**Preconditions**: manifest `screenOrientation` known.
**Checks**
- [ ] Rotate on every key screen mid-input (typed text, selected item, playing video, open dialog).
- [ ] Verify state preserved; no re-fetch loop; no duplicate dialog.
- [ ] Locked-portrait apps: behaviour on tablets/foldables (may still rotate in large-screen mode).
- [ ] Rotate during loading and during permission dialog.
- [ ] Commands: `adb -s <s> shell settings put system accelerometer_rotation 0` then `settings put system user_rotation 1` (0-3); restore afterwards.
- [ ] Landscape keyboard covers fields; notch safe area.
**Tools/commands**: adb settings above; Maestro `setOrientation` [K].
**Pass criteria and thresholds**: zero state loss, zero crash.
**Typical bugs found**: Activity recreation resetting forms, ViewModel/state not retained, video restarts.
**Severity guide**: High = data lost or crash; Medium = layout; Low = glitch.
**AI agent feasibility and limits**: easy on emulators.
**Safety**: restore rotation settings.

## 72 Network conditions
**Goal**: the app/web behaves on slow, lossy, high-latency, switching and offline networks.
**Preconditions**: throttle tool; staging API.
**Checks**
- [ ] Profiles: Slow 3G/2G, 3G, 4G, high latency (500 ms), 5% packet loss, offline; web via DevTools throttling presets.
- [ ] Android emulator: `emulator -avd <own> -netspeed edge -netdelay gsm` or console `network speed`/`network delay`; real devices: Charles/Network Link Conditioner (iOS), proxy-based throttling.
- [ ] Wi-Fi to cellular switch mid-request; VPN on; captive portal; IPv6-only; DNS failure [K].
- [ ] Airplane mode toggle during upload and during login (see 81).
- [ ] Timeouts: every request has a timeout; user sees an error/retry (type 95/96).
- [ ] Large payloads under 3G: image sizes, pagination, lazy loading.
- [ ] Lie-fi (connected but no internet): app must not hang forever.
- [ ] Web: Lighthouse slow-4G simulation and DevTools "Offline" with service worker.
**Tools/commands**: DevTools Network throttling; `adb shell svc wifi disable|enable`, `svc data disable|enable` [K, not documented on developer.android.com/tools/adb]; `adb shell cmd connectivity airplane-mode enable|disable` (API 30+) [K, could not be confirmed from an official AOSP/developer.android.com page; fallback on emulator/older: `settings put global airplane_mode_on 1` plus broadcast is unreliable on modern Android, prefer Quick Settings or Maestro `setAirplaneMode`].
**Pass criteria and thresholds**: no hangs > timeout; clear error states; no data corruption.
**Typical bugs found**: infinite spinners, no timeout, crash on null response, duplicate submit on retry.
**Severity guide**: High = data loss/duplicate on flaky network; Medium = poor messaging.
**AI agent feasibility and limits**: emulator network shaping works; real radio behaviour (handover) needs a device.
**Safety**: restore network settings; own device.

### 72.A Regional reachability and third-party blocking (market profile)
- [ ] Take the target market(s) from intake (`markets`). If a market is behind a national filter or has weak links (mainland China, Russia, Iran, parts of the Gulf, rural India/Africa), list every third-party host the page or app loads: `playwright` request log, or `curl -s <url> | grep -oE 'https?://[^"'"'"' )]+' | sort -u` (unverified), plus hosts in the JS bundle.
- [ ] Flag hosts commonly blocked or slow in that market (for China: Google Fonts, Google Maps/Analytics/reCAPTCHA, YouTube, Unsplash, many CDNs, Firebase/FCM) and require a local alternative or a graceful fallback (system font, no blocking `<script>`/CSS).
- [ ] Reachability test from the market: only a probe run from inside it counts (hosted device/region tool such as BrowserStack Local, a regional runner, or a tester there). If the agent can only run from outside, write "not tested from region" and give the host list as an inferred High risk, never a pass.
- [ ] First paint, LCP and total blocking time measured under the market's network profile (throttle with Lighthouse `--throttling-method=devtools`, plus 3G/slow-4G profile) and with every flagged host blocked (Playwright `route.abort()` on those hosts): page must still render and be usable within the target.
- [ ] Mobile ecosystem: push works without Google services where needed (HMS/vendor push), in-app WebView browsers of that market (WeChat, Line, Facebook) render and login works.
- [ ] Pass: no blocking dependency on a host blocked in the market; first content within the intake NFR under the blocked-host simulation. Severity: High if a core page is blank or >5 s slower for the market, Medium for decorative assets.
**Safety**: read-only page loads and capped (1 page, few runs) requests against staging/local; no circumvention tools (VPN, proxy hopping, DNS tricks) at all (SKILL.md section 0, 10-market-profiles.md); if the region blocks the target, record "Not tested: region reachability" and use an in-region runner the owner provides.


## 73 Email-client compatibility
**Goal**: transactional/marketing emails render in major clients and pass deliverability basics.
**Preconditions**: templates; test inboxes; staging sender.
**Checks**
- [ ] Render in Gmail (web/app), Outlook (desktop uses Word engine), Apple Mail, Yahoo, dark mode.
- [ ] Table-based layout, inline CSS, no JS, images with alt text, fallback fonts, preheader text.
- [ ] Links, deep links from email to app (type 82), unsubscribe header, plain-text part.
- [ ] Width 320-600 px; images blocked state.
- [ ] SPF/DKIM/DMARC pass (type 139); size < 102 KB for Gmail clipping [K].
**Tools/commands**: Litmus/Email on Acid; Mailtrap; mail-tester.
**Pass criteria and thresholds**: no broken layout in top clients; links work.
**Typical bugs found**: Outlook spacing, dark-mode inverted logos, clipped email.
**Severity guide**: High = CTA/OTP unreadable; Medium = layout.
**AI agent feasibility and limits**: screenshots from paid tools; agent cannot render Outlook locally.
**Safety**: send only to own test inboxes; never to real customers.

---

## 74 Install/upgrade/uninstall
**Goal**: clean install, in-place upgrade with data, downgrade policy, and uninstall/reinstall behave correctly.
**Preconditions**: previous release APK/AAB(s) from store/CI; signing keys consistent.
**Checks**
- [ ] Fresh install of release APK/AAB-derived APKS: `adb -s <s> install app.apk`; `bundletool build-apks --connected-device` for AAB [K].
- [ ] First launch: onboarding, permissions asked in context, no crash, Crashlytics init.
- [ ] Upgrade over previous version WITH data: `adb -s <s> install -r new.apk` (keeps data) [V]; verify login stays, local DB migrates, preferences kept, no re-onboarding.
- [ ] Upgrade across 2+ versions (N-2 to N) and from oldest supported version.
- [ ] DB/schema migration with large existing data; migration failure fallback (no crash loop).
- [ ] Downgrade: `install -r -d` [V]; expected policy (blocked or wipe) defined.
- [ ] Signature mismatch: install with different key fails with `INSTALL_FAILED_UPDATE_INCOMPATIBLE`; verify Play App Signing key matches.
- [ ] Uninstall then reinstall: data cleared; Android Auto Backup restores only intended data (check `allowBackup`, `dataExtractionRules`); token not restored to a different device.
- [ ] Uninstall cleanup server-side: FCM token becomes stale (handled by backend).
- [ ] Install on low storage; install from Play internal testing track vs sideload.
- [ ] Split APK/dynamic feature install; ABI-specific install (arm64, armeabi-v7a).
- [ ] Update during active session; app updates while running -> restart state.
- [ ] iOS: TestFlight upgrade, keychain persistence after reinstall (tokens may survive).
**Tools/commands**: `adb -s <s> install -r`, `adb uninstall <pkg>`, `adb shell pm list packages -3`, `adb shell dumpsys package <pkg> | grep -E "versionName|versionCode"`.
**Pass criteria and thresholds**: upgrade preserves data; zero crash on first launch after upgrade.
**Typical bugs found**: migration crash, lost login, stale cache incompatible with new model, backup restoring stale tokens.
**Severity guide**: Critical = crash loop after upgrade or data loss; High = forced logout; Medium = lost settings.
**AI agent feasibility and limits**: excellent on emulator via adb. Needs older APKs; if unavailable, mark upgrade test as not performed.
**Safety**: own AVD; `adb uninstall` only the package under test.

## 75 Permissions
**Goal**: every runtime permission is requested in context, denial/revocation is handled gracefully, no excess permissions.
**Preconditions**: manifest permission list; Data safety form.
**Checks**
- [ ] List declared permissions: `aapt2 dump permissions app.apk` / `adb shell dumpsys package <pkg> | grep permission`; each justified; remove unused.
- [ ] Flow per permission: first request, Allow, "While using", Deny once, Deny twice ("don't ask again"), Settings revoke, Allow once.
- [ ] Denial: feature degrades with explanation and a "open settings" path; no crash.
- [ ] Revoke while app running: `adb -s <s> shell pm revoke <pkg> android.permission.CAMERA` [V pm grant/revoke]; app may be killed (expected); relaunch is clean.
- [ ] Grant via adb: `pm grant`; reset all: `adb shell pm reset-permissions` (own device) [K, not on the adb docs page].
- [ ] Notifications (Android 13+): POST_NOTIFICATIONS prompt timing; denied state still works.
- [ ] Location: precise vs approximate, background location separate flow; foreground service types.
- [ ] Photo picker/partial media access on Android 14+/iOS limited photos.
- [ ] Auto-reset of unused app permissions (Android 11+, app hibernation) after long idle [K].
- [ ] iOS: purpose strings present (Info.plist) otherwise rejection; ATT prompt if tracking.
**Tools/commands**: Maestro `launchApp: permissions: {all: deny}` [K]; `adb shell appops get <pkg>` [V exists: https://android.googlesource.com/platform/frameworks/base/+/master/core/java/android/app/AppOps.md]; set: `adb shell appops set <pkg> <OP> allow|ignore|deny|default [--user <id>]` [V mode names from AOSP AppOpsCommand.java; on modern Android `cmd appops set ...` is the equivalent form, K].
**Pass criteria and thresholds**: no crash on any permission state; no permission without visible user value.
**Typical bugs found**: crash on denied camera, permanent dead button after "don't ask again", missing rationale.
**Severity guide**: High = crash/blocked core flow; Medium = no explanation; Low = over-requested permission.
**AI agent feasibility and limits**: strong on emulators; OS permission dialogs need UI automation (UiAutomator/Maestro).
**Safety**: own device/AVD only.

## 76 Interruptions
**Goal**: calls, SMS, alarms, notifications, low battery, and other apps do not corrupt app state.
**Preconditions**: emulator with telephony, or real device.
**Checks**
- [ ] Incoming call during key flows: `adb -s <emulator-5554> emu gsm call 5551234567` / `gsm cancel` (emulator only) [V https://developer.android.com/studio/run/emulator-console; `adb emu <console command>` is the documented shortcut].
- [ ] SMS: `adb emu sms send 5551234567 "test"`.
- [ ] Alarm/timer, notification shade pull, Quick Settings, system dialogs, split-screen entry.
- [ ] Interruption during: payment, upload, recording, OTP entry, form fill, video playback.
- [ ] Audio focus: other media app starts; headset unplug; Bluetooth connect.
- [ ] Low-battery saver mode toggling; Do Not Disturb.
- [ ] Return to app: state and timers resume; no duplicate submission.
**Tools/commands**: emulator console `adb emu ...`; `adb shell input keyevent KEYCODE_HOME`.
**Pass criteria and thresholds**: state preserved, no crash, no double charge.
**Typical bugs found**: payment screen reset, video not resuming, recording lost.
**Severity guide**: High = data loss/duplicate payment; Medium = resume glitch.
**AI agent feasibility and limits**: emulator-only telephony; real calls need a real device.
**Safety**: emulator console only to own `emulator-NNNN` serial; never send real SMS.

## 77 Background/foreground lifecycle
**Goal**: state survives background, process death, and restore; background work is correct and compliant.
**Preconditions**: debug build for process-death trick; release for final.
**Checks**
- [ ] Home then return after 5 s, 5 min, 1 h; session valid/refreshed.
- [ ] Process death with state restore: open deep screen, `adb -s <s> shell am kill [--user <id>|all|current] <pkg>` (kills only background processes of the package; `am force-stop <pkg>` stops everything) [V https://developer.android.com/tools/adb and AOSP ActivityManagerShellCommand], then relaunch from recents; or enable "Don't keep activities"/"Background process limit: no background processes" in Developer options [K].
- [ ] Verify form text, scroll position, selected tab, in-flight order are restored; no blank screen/crash; Flutter `RestorationMixin` where relevant.
- [ ] Force stop: `am force-stop <pkg>` [V]; scheduled work/alarms/push behaviour after force stop (expected: not delivered until next launch).
- [ ] Background work: WorkManager/JobScheduler jobs run; foreground service has type + notification; `startForeground` within 5 s [V ANR doc].
- [ ] Doze/App Standby: `adb shell dumpsys deviceidle force-idle` then `unforce`; `adb shell am set-standby-bucket [--user <id>] <pkg> active|working_set|frequent|rare|restricted` and `am get-standby-bucket <pkg>` [V AOSP ActivityManagerShellCommand.java help text; developer.android.com/topic/performance/appstandby documents only get-standby-bucket]; also `am set-inactive <pkg> true|false` [V https://developer.android.com/training/monitoring-device-state/doze-standby].
- [ ] Background network/location restrictions; battery saver.
- [ ] Resume after long background: stale token, stale socket reconnect, refresh data.
- [ ] iOS: background modes, app suspension, BGTaskScheduler.
- [ ] Rapid background/foreground 20 times; no leaked listeners/duplicate timers.
**Tools/commands**: adb above; Android Studio Profiler; Maestro `stopApp`/`launchApp`.
**Pass criteria and thresholds**: restored state equals pre-kill state; no crash.
**Typical bugs found**: lost state after process death, blank screen from null args, duplicated listeners, socket never reconnects.
**Severity guide**: High = data loss or crash on resume; Medium = lost scroll/tab.
**AI agent feasibility and limits**: strong on emulator (adb).
**Safety**: own device; reset deviceidle after test (`dumpsys deviceidle unforce`).

## 78 Battery/thermal
**Goal**: no excessive battery drain, wakeups, wake locks, or thermal throttling.
**Preconditions**: real device (emulator battery data is not representative); unplugged device; known baseline.
**Checks**
- [ ] Reset stats: `adb -s <s> shell dumpsys batterystats --reset`; run scenario; `adb bugreport [path/]bugreport.zip` (Android 7.0+) then Battery Historian [V https://developer.android.com/topic/performance/power/setup-battery-historian].
- [ ] Per-app drain: `dumpsys batterystats <pkg>`; compare foreground 30 min and background 8 h idle.
- [ ] Wakeups: bad if > 10 wake-ups per hour [V Play vitals]; check `adb shell dumpsys alarm` [V].
- [ ] Stuck partial wake lock > 1 h is bad; partial wake locks > 5% of battery sessions flagged [V].
- [ ] Background Wi-Fi scans > 4/h and background network > 50 MB/day are flagged [V].
- [ ] GPS/location usage level; sensors left registered; polling intervals; keep-alive sockets.
- [ ] Thermal: `adb shell dumpsys thermalservice`; long camera/video/game session, observe throttling and FPS.
- [ ] Dark vs light, screen brightness and animation cost (OLED) [K].
- [ ] iOS: Xcode Energy gauge / MetricKit.
**Tools/commands**: Battery Historian, Perfetto, `dumpsys batterystats`, `dumpsys power | grep -i wake`.
**Pass criteria and thresholds**: thresholds above [V]; no wake lock held in idle.
**Typical bugs found**: unreleased wake locks, tight polling, location updates never removed, foreground service never stopped.
**Severity guide**: High = drain visible in system settings top list; Medium = elevated background network.
**AI agent feasibility and limits**: parse bugreport possible; reliable numbers need a real unplugged device over hours (limit).
**Safety**: own device; resetting batterystats alters the device stats.

## 79 Memory/leaks
**Goal**: stable memory over time and navigation; no leaks, OOM, or excessive heap.
**Preconditions**: profile/release build for numbers; debug for LeakCanary.
**Checks**
- [ ] Baseline: `adb -s <s> shell dumpsys meminfo <pkg>` (PSS, Java heap, native, graphics); record after launch.
- [ ] Repeat navigation: open and close the same screen 50 times; memory must plateau after GC (growth indicates leak).
- [ ] Long lists/images: scroll 5 min; check image cache bounds, bitmap size, decode at display size.
- [ ] Leak detection: LeakCanary (Android debug); Flutter DevTools Memory view snapshot diff and allocation tracing (dispose controllers, streams, listeners).
- [ ] Low-memory trigger: `adb shell am send-trim-memory [--user <id>] <pkg> RUNNING_CRITICAL` (levels: HIDDEN|RUNNING_MODERATE|BACKGROUND|RUNNING_LOW|MODERATE|RUNNING_CRITICAL|COMPLETE, or raw int) [V AOSP ActivityManagerShellCommand.java; not on developer.android.com]; app must not crash.
- [ ] Low-RAM device (2 GB) and big-image/video screens; `largeHeap` misuse.
- [ ] Native/GPU memory (maps, camera, WebView); WebView leaks.
- [ ] Check `onTrimMemory` handling and OOM crash reports in Crashlytics/Play vitals.
**Tools/commands**: Android Studio Memory Profiler, `dumpsys meminfo`, LeakCanary, Flutter DevTools Memory, Xcode Instruments Leaks/Allocations.
**Pass criteria and thresholds**: no monotonic growth over 50 cycles (inferred < 5-10% after GC); no OOM.
**Typical bugs found**: undisposed controllers/streams, static references to Context, unbounded image caches, retained WebViews.
**Severity guide**: High = OOM crash on mainstream device; Medium = visible growth; Low = small leak.
**AI agent feasibility and limits**: adb meminfo loop scriptable; heap analysis via profiler is manual. Debug numbers inflated.
**Safety**: own device.

## 80 Crash and ANR
**Goal**: crash-free and ANR-free operation; reports are symbolicated and actionable.
**Preconditions**: Crashlytics/Play vitals access; release (R8-minified) build with mapping files uploaded.
**Checks**
- [ ] Play vitals bad-behaviour: user-perceived crash rate >= 1.09% overall or >= 8% on one phone model; ANR >= 0.47% overall or >= 8% per model [V].
- [ ] Release-only crashes: R8/ProGuard stripping (reflection, JSON models, Gson, Retrofit, Firebase); test minified build with keep rules; verify mapping upload.
- [ ] Force a test crash and a non-fatal in release; confirm it appears symbolicated in Crashlytics (Flutter: obfuscation symbols uploaded) [K].
- [ ] Flutter global handlers: `FlutterError.onError`, `PlatformDispatcher.instance.onError` forwarded to Crashlytics [K].
- [ ] ANR triggers: input dispatch 5 s, broadcast 10 s foreground, service start/`startForeground` within 5 s [V]; find via StrictMode (main-thread I/O) and traces `adb pull /data/anr/` (rooted/debug) or `adb bugreport` [V].
- [ ] Monkey run: `adb -s <s> shell monkey -p <pkg> --throttle 100 -s 42 -v 5000` (seeded; save seed) [V flags https://developer.android.com/studio/test/other-testing-tools/monkey].
- [ ] Crash on: cold start, rotation, locale change, low memory, permission denial, empty/huge data, null API fields, malformed JSON, 401/500 responses.
- [ ] Native crashes (NDK): tombstones in logcat; 16 KB page size crashes on 16 KB devices [V].
- [ ] Logcat scan: `adb logcat -b crash -d` and `E AndroidRuntime` / `FATAL EXCEPTION`.
- [ ] Crash-free sessions/users targets stated per release; staged rollout halted on spike.
**Tools/commands**: Firebase Crashlytics, Play Console vitals, `adb logcat -b crash`, StrictMode, Perfetto, Monkey/Maestro.
**Pass criteria and thresholds**: below Play bad-behaviour thresholds [V]; target crash-free users >= 99.5% (inferred).
**Typical bugs found**: null deref on new API fields, R8 stripped class, main-thread network/disk, deadlocks, uncaught async errors.
**Severity guide**: Critical = crash on launch or core flow; High = frequent crash/ANR; Medium = rare crash; Low = non-fatal.
**AI agent feasibility and limits**: strong on emulator for repro; real-device only crashes (OEM, memory) cannot be reproduced.
**Safety**: own AVD; Monkey only on own device and package (`-p`) to avoid hitting other apps.

## 81 Offline/sync
**Goal**: offline use, queued writes, sync, and conflict handling are correct and lossless.
**Preconditions**: offline-capable features list; two test devices/accounts.
**Checks**
- [ ] Airplane mode on at: app launch, mid-load, mid-submit, mid-upload; verify behaviour each (see type 72).
- [ ] Offline reads cached data; writes queued with visible pending state; no silent loss.
- [ ] Reconnect: queue replays in order, once (idempotent, type 97); no duplicates.
- [ ] Conflict: edit same record on two devices offline, then sync; defined winner/merge, no overwrite surprise.
- [ ] Airplane toggle storm (on/off 10x) during sync; no corruption.
- [ ] Offline then app kill then relaunch: queue persisted; token expiry while offline then refresh.
- [ ] Clock skew/timezone change while offline (type 140).
- [ ] Storage-full while syncing; large offline backlog (1k items) performance.
- [ ] Firestore offline persistence/`snapshotListeners` behaviour; cache size limit [K].
- [ ] Logout while queue pending (data of previous user must not sync to next user).
**Tools/commands**: `adb shell cmd connectivity airplane-mode enable|disable`, `svc wifi`, `svc data`; Maestro `setAirplaneMode` [K, not confirmed on an official page].
**Pass criteria and thresholds**: zero lost or duplicated writes; clear UX.
**Typical bugs found**: lost queued actions, duplicate orders, infinite sync loop, stale data after reconnect, cross-user leakage.
**Severity guide**: Critical = data loss/duplicate payment; High = conflict overwrite; Medium = stale UI.
**AI agent feasibility and limits**: good on emulator; multi-device conflict needs 2 AVDs (own only).
**Safety**: staging backend; test accounts.

## 82 Deep links
**Goal**: app links, URI schemes, universal links, and deferred links route correctly in all app states and are safe.
**Preconditions**: intent filters/AASA and assetlinks.json deployed; route table.
**Checks**
- [ ] Open per state: cold (killed), warm (background), hot (foreground), logged-out (should go to login then target), logged-in.
- [ ] Command: `adb -s <s> shell am start -a android.intent.action.VIEW -d "https://example.com/path" <pkg>` [V am start].
- [ ] Verify app-link verification: `adb shell pm get-app-links <pkg>`; `assetlinks.json` valid with release signing SHA-256 (Play App Signing key too) [K].
- [ ] iOS: AASA file served without redirect, correct appID; test from Notes/Messages, not Safari typed URL.
- [ ] Invalid/unknown/malformed params, missing auth, expired links, special characters; no crash; fallback to home/web.
- [ ] Security: deep link params not trusted (no auto-login, no open redirect, no intent injection, validate IDs for IDOR).
- [ ] Back stack after deep link: back goes to sensible parent.
- [ ] Links from email, SMS, push, QR, browser (type 73/83); app not installed to store/web fallback; deferred deep link after install.
- [ ] Flutter: go_router/Navigator 2 handles initial link and stream link; duplicate navigation push.
**Tools/commands**: `adb shell am start -W -a android.intent.action.VIEW -d <uri>`; `xcrun simctl openurl booted <url>`.
**Pass criteria and thresholds**: correct screen in all states; no crash on bad input.
**Typical bugs found**: cold-start link dropped, wrong back stack, auth bypass, unverified app links opening browser chooser.
**Severity guide**: High = link opens wrong content or leaks data; Medium = back stack; Low = fallback.
**AI agent feasibility and limits**: strong on emulators; iOS requires macOS simulator; real universal link behaviour in other apps needs device.
**Safety**: staging links; no production user tokens in URLs.

## 83 Push notifications
**Goal**: tokens, delivery, display, and tap routing work in all states and OS versions.
**Preconditions**: FCM/APNs configured; staging project; test device with Play services.
**Checks**
- [ ] Permission: Android 13+ POST_NOTIFICATIONS and iOS prompt; denied state OK.
- [ ] Notification channels (Android 8+): created, importance correct, user-disabled channel respected.
- [ ] FCM token: obtained on first launch; refresh handled (`onNewToken`/`onTokenRefresh`) and sent to backend; token rotates on reinstall, clear data, restore; logout removes token server-side; stale tokens pruned.
- [ ] Delivery states: foreground (in-app handling), background, killed (notification message vs data message); Doze and OEM killers (type 69/77).
- [ ] Tap routing for each state: foreground, background, killed (cold start) lands on target screen with payload (type 82); logged-out tap goes to login then target.
- [ ] Payload edge cases: missing fields, huge payload (4 KB limit), unicode/emoji, unknown type, duplicate message IDs, out-of-order.
- [ ] Rich: image, actions, grouping, badge counts, clear on read, sound/vibration.
- [ ] Multi-device/account: logout/login as another user; notification for the previous user must not show.
- [ ] Send test: `curl` to FCM HTTP v1 with a test token from staging project, or Firebase console "Send test message" [K].
- [ ] Latency and delivery rate; priority high vs normal; TTL expiry while offline.
- [ ] Local notifications/scheduled alarms survive reboot (exact alarm permission Android 12+).
**Tools/commands**: Firebase console; FCM v1 API; `adb shell dumpsys notification --noredact`; `xcrun simctl push booted <bundle> payload.apns`.
**Pass criteria and thresholds**: delivered and routed correctly in 3 states; token refresh synced.
**Typical bugs found**: tap on killed state opens home, token never updated after reinstall, notifications to logged-out user, channel missing -> no notification on Android 8+.
**Severity guide**: High = no delivery or wrong routing/leak; Medium = missing badge/image.
**AI agent feasibility and limits**: emulator with Google APIs can receive FCM; iOS push needs real device (simulator can only inject payload).
**Safety**: staging FCM project and own test tokens only; never push to real user tokens.

## 84 App store compliance
**Goal**: the build meets Google Play / App Store policies before submission.
**Preconditions**: store console access; privacy policy URL.
**Checks**
- [ ] Target API: new apps/updates must target Android 16 (API 36) from 2026-08-31; existing apps >= API 35 to stay available to new users on newer OS [V].
- [ ] 16 KB page-size support for native libs (updates blocked from 2027-02-01 if unsupported) [V].
- [ ] Data safety form matches actual SDK data collection; privacy policy link in app and store.
- [ ] Account deletion: in-app and web deletion path (Play requirement) (type 54) [K].
- [ ] Permissions justification, sensitive permission declarations (SMS, call log, background location, `MANAGE_EXTERNAL_STORAGE`, `QUERY_ALL_PACKAGES`) [K].
- [ ] Foreground service type declarations; exact alarm use; full-screen intent justification.
- [ ] Payments policy: digital goods via Play Billing / Apple IAP (type 89); no external-payment links where prohibited (region rules vary).
- [ ] Ads/children policy (Families), content ratings, UGC moderation/report/block features.
- [ ] iOS: privacy manifest, required-reason APIs, ATT, Sign in with Apple or an equivalent privacy-focused login service when third-party login is the primary account (Guideline 4.8, https://developer.apple.com/app-store/review/guidelines/), no private APIs, App Privacy labels.
- [ ] Metadata: screenshots, no misleading claims, app name length; test credentials for reviewers.
- [ ] Pre-launch report in Play Console; new personal developer accounts (created after 13 Nov 2023) must run a closed test with at least 12 testers opted in continuously for at least 14 days before applying for production access [V https://support.google.com/googleplay/android-developer/answer/14151465; check the page for later changes].
- [ ] Open-source license notices present (type 131).
**Tools/commands**: Play Console pre-launch report; `aapt2 dump badging app.apk`; `bundletool`; Xcode privacy report.
**Pass criteria and thresholds**: no policy violations; targetSdk meets deadline.
**Typical bugs found**: stale targetSdk, undeclared SDK data collection, missing account deletion, forbidden permission.
**Severity guide**: Critical = rejection/removal risk; High = update blocked; Medium = metadata.
**AI agent feasibility and limits**: manifest/binary checks automatable; policy interpretation and console submission are human; policies change, re-verify.
**Safety**: read-only; do not submit or publish without owner approval.

## 85 Release signing/build
**Goal**: the shipped artifact is correctly signed, minified, non-debuggable, and equivalent to the tested build.
**Preconditions**: release pipeline and keystore owner; Play App Signing status.
**Checks**
- [ ] `debuggable=false`, no `android:usesCleartextTraffic=true` unintended, `allowBackup` intentional: `aapt2 dump badging` / `apkanalyzer manifest print`.
- [ ] Signature: `apksigner verify --verbose --print-certs app.apk`; certificate SHA-256 matches Play upload key; v2/v3 schemes.
- [ ] AAB vs APK: test the artifact users get (bundletool-generated APK set), not only the universal debug APK.
- [ ] R8/ProGuard: minify + shrinkResources on; run full smoke on the release build; mapping.txt archived per version; keep rules for reflection/serialization.
- [ ] versionCode strictly increasing; versionName matches; build number unique.
- [ ] Debug code removed: logs with PII, test endpoints, debug menus, feature flags default, API keys not hard-coded (type 23).
- [ ] Production vs staging config (flavor): correct base URL, Firebase project, keys; cannot point to staging in release.
- [ ] Native libs 16 KB aligned: `zipalign -v -c -P 16 4 app.apk`; `llvm-objdump -p lib.so | grep LOAD` shows `align 2**14` [V].
- [ ] ABI splits and bundle config; `bundletool dump config` shows `PAGE_ALIGNMENT_16K` [V].
- [ ] Reproducible build (type 133); CI secret handling; Flutter `--obfuscate --split-debug-info` with symbols saved.
- [ ] iOS: provisioning profile, entitlements (push, associated domains), bitcode n/a, archive validated in Xcode/TestFlight; dSYM uploaded.
- [ ] Sideload release APK to a clean AVD and run smoke (Crashlytics init, push, deep links, payments in sandbox).
**Tools/commands**: `apksigner`, `apkanalyzer`, `bundletool`, `aapt2`, `zipalign`, `flutter build appbundle --release`.
**Pass criteria and thresholds**: all above; release smoke passes.
**Typical bugs found**: debug signing on release, minify-only crashes, missing keep rules, wrong Firebase config, missing mapping upload.
**Severity guide**: Critical = wrong signature/debuggable/prod pointing to staging; High = minify crash.
**AI agent feasibility and limits**: highly automatable on artifacts; cannot access keystore (and should not); signing the store build is human.
**Safety**: never print or commit keystores/passwords; read-only artifact inspection.

## 86 Gestures
**Goal**: touch gestures work and have alternatives; no conflicts with system gestures.
**Preconditions**: gesture inventory.
**Checks**
- [ ] Tap, double-tap, long-press, swipe (all directions), drag/reorder, pinch/zoom, pull-to-refresh, edge swipes.
- [ ] System back gesture (predictive back) vs in-app swipe/drawer conflict; back button behaviour on every screen and in dialogs.
- [ ] Multi-touch accidents; rapid taps (double-submit guard); tap during animation/loading.
- [ ] Hit target >= 48x48 dp [K]; scrolling nested lists; horizontal pager inside vertical scroll.
- [ ] Accessibility alternatives to gestures (TalkBack custom actions) (type 60).
- [ ] Commands: `adb -s <s> shell input swipe x1 y1 x2 y2 duration`, `input tap`, `input keyevent KEYCODE_BACK`.
- [ ] Left-handed/RTL swipe direction (type 62); tablets with mouse/stylus.
**Tools/commands**: adb input, Maestro swipe/scroll, UiAutomator, Flutter integration_test `tester.drag`.
**Pass criteria and thresholds**: gesture recognised reliably (100% on 20 attempts) and no double action.
**Typical bugs found**: swipe-to-delete without confirmation, back gesture exits app, double-tap creates duplicates.
**Severity guide**: High = destructive action by accident; Medium = unreliable gesture.
**AI agent feasibility and limits**: good for simple gestures; multi-touch pinch is hard via adb (limit).
**Safety**: test data only.

## 87 Biometric
**Goal**: fingerprint/face auth works, falls back correctly, and is bound securely.
**Preconditions**: device with enrolled biometric or emulator enrolled fingerprint.
**Checks**
- [ ] Success, fail (wrong finger) x N, lockout (too many attempts), cancel, fallback to PIN/password.
- [ ] No biometrics enrolled; hardware absent; biometric newly enrolled invalidates key (if CryptoObject-bound).
- [ ] App background/foreground while prompt visible; rotation; interruptions.
- [ ] Emulator: `adb -s <emulator> emu finger touch <fingerprint-id>` (success) and a non-enrolled id for fail; `finger remove` ends the touch [V https://developer.android.com/studio/run/emulator-console].
- [ ] Prompt uses BiometricPrompt (strong class) for sensitive actions, not only UI-level check; server side still requires token (type 24/32).
- [ ] iOS: Face ID usage description, fallback passcode, simulator Features > Face ID enrolled/matching/non-matching.
- [ ] Logout/disable biometric clears stored keys; device with changed biometrics.
**Tools/commands**: `adb emu finger touch`, Xcode simulator biometric menu.
**Pass criteria and thresholds**: correct for all states; no auth bypass.
**Typical bugs found**: no fallback, crash when no biometric, bypass via cancel, key not invalidated.
**Severity guide**: Critical = bypass; High = user locked out; Medium = poor messaging.
**AI agent feasibility and limits**: emulator-simulated only; real sensor quality/liveness need a device.
**Safety**: test accounts only.

## 88 Camera/media/sensors
**Goal**: camera, gallery, audio/video, location, and sensors work across permission states and hardware.
**Preconditions**: permissions; real device for camera quality.
**Checks**
- [ ] Capture photo/video; gallery pick (photo picker); cancel; permission denied; camera in use by another app.
- [ ] Large media: 12-50 MP photos, 4K video; compression, upload size, memory (type 79), EXIF rotation, HEIC.
- [ ] Orientation of captured image; front/back camera; flash; QR/barcode scanning in low light.
- [ ] Audio record/playback; interruptions (76); headset/Bluetooth routing; background audio.
- [ ] Location: GPS off, mock location, indoor, accuracy; emulator `adb emu geo fix <lon> <lat>` (type 144).
- [ ] Sensors: accelerometer/gyro/proximity; emulator virtual sensors; unavailable sensor handling.
- [ ] Storage: scoped storage, file provider URIs, temp file cleanup.
- [ ] Video player: seek, buffering on slow network, DRM, fullscreen rotation.
- [ ] Media on low-RAM device (OOM).
**Tools/commands**: emulator extended controls (virtual scene camera); adb `emu geo fix`; `dumpsys media.camera`.
**Pass criteria and thresholds**: works or fails gracefully in all permission/hardware states.
**Typical bugs found**: rotated photos, OOM on large image, crash when camera busy, upload of full-size image.
**Severity guide**: High = crash/data loss; Medium = wrong orientation.
**AI agent feasibility and limits**: emulator virtual camera is not real optics; quality needs device.
**Safety**: no real personal media; test images only.

## 89 In-app purchase/subscription
**Goal**: purchase, restore, renewal, cancellation, refund, and entitlement are correct and server-validated.
**Preconditions**: Play Console license testers / App Store sandbox; test products; staging backend with receipt validation.
**Checks**
- [ ] Use sandbox/test cards only (Play license testers, Apple sandbox); never real payment instruments.
- [ ] Purchase success, cancel, pending (slow card), failure, already owned, item unavailable, no network mid-purchase.
- [ ] Acknowledge purchases within 3 days (Play) or auto-refund [K]; consume consumables.
- [ ] Server-side receipt/token validation; entitlement granted once (idempotent, type 97); duplicate webhook handling (RTDN/App Store Server Notifications).
- [ ] Restore purchases on new device/reinstall; cross-platform account linking.
- [ ] Subscription lifecycle: trial, renewal, grace period, account hold, pause, cancel, resubscribe, upgrade/downgrade proration, refund/revoke.
- [ ] App killed during purchase; app returns after payment app switch; process death.
- [ ] Price localization/currency display; tax; introductory offer eligibility.
- [ ] Entitlement revoked reflected in app within defined time; offline entitlement grace.
- [ ] Policy: digital goods use store billing (type 84); clear terms/cancel instructions visible.
**Tools/commands**: Play Billing Library test cards; StoreKit testing in Xcode; RevenueCat debugging if used.
**Pass criteria and thresholds**: entitlement state always equals store state; no double grant/charge.
**Typical bugs found**: unacknowledged purchase refunded, double-grant, restore broken, entitlement stuck after refund.
**Severity guide**: Critical = charged without entitlement or free premium bypass; High = restore/renew broken.
**AI agent feasibility and limits**: purchase UI on emulators with Play needs a configured account; Apple needs a device/sandbox. Do not enter real card data (prohibited).
**Safety**: sandbox only; never real payments; agent cannot enter payment credentials.

## 90 OTA/force update
**Goal**: in-app update, forced minimum version, and remote config gates work, and old clients tolerate new APIs.
**Preconditions**: two app versions; remote config/min-version endpoint; staging.
**Checks**
- [ ] Soft update prompt (flexible) vs forced (immediate): Play In-App Updates API behaviour; cannot dismiss forced.
- [ ] Min-version check from server/Remote Config: set min above installed version, verify blocking screen with store link; lower again, verify normal.
- [ ] Old app version vs new API: run N-1 and N-2 clients against current staging API; no crash; unknown fields tolerated; removed endpoints return clear status that triggers update prompt (type 42).
- [ ] New app with old API (rollback case).
- [ ] Offline at launch: version check fails open or closed as designed.
- [ ] Store link correct per platform; deep link to store.
- [ ] Code-push/OTA (Shorebird/CodePush) patches: rollback, integrity, applies on next launch, store-policy compliant (no feature changes that violate policy) [K].
- [ ] Staged rollout: halt rule, crash-free monitored.
- [ ] Update during active session/payment: defers safely.
**Tools/commands**: Play internal app sharing, `bundletool`, Firebase Remote Config console, `adb install -r`.
**Pass criteria and thresholds**: force-update blocks as designed; N-2 clients degrade safely.
**Typical bugs found**: force-update loop, blocking users on wrong store, old clients crash on new JSON, no kill-switch.
**Severity guide**: Critical = all users blocked wrongly or old clients crash; High = no kill-switch.
**AI agent feasibility and limits**: simulate with config changes on staging; real Play In-App Update needs Play-installed build (internal testing track).
**Safety**: staging config only; never flip production remote config.

## 91 App size
**Goal**: install size, download size, and runtime footprint within budget.
**Preconditions**: release AAB; baseline from previous release.
**Checks**
- [ ] Download size (compressed) and install size per device config: `bundletool get-size total --apks=app.apks`; Play Console size report.
- [ ] Android Studio APK Analyzer: biggest contributors (dex, assets, native libs, resources, fonts).
- [ ] Per-ABI split; drop unused ABIs/densities/languages; shrinkResources; R8 on.
- [ ] Images: WebP/AVIF, vector; fonts subset; remove unused assets/packages (type 134).
- [ ] Flutter: `flutter build apk --analyze-size` / `--target-platform android-arm64`; DevTools app size tool [K].
- [ ] Size regression gate in CI (fail if +5% vs previous, inferred).
- [ ] Runtime storage: cache and data growth; clear cache option; downloads cleanup.
- [ ] Play limits: base module 200 MB AAB compressed download guideline [K]; use asset packs for big content.
- [ ] Time to install and first launch on slow storage devices.
**Tools/commands**: `bundletool`, APK Analyzer, `apkanalyzer apk file-size`, `du -sh` on `/data/data/<pkg>` (debug).
**Pass criteria and thresholds**: within budget (inferred: aim < 50 MB download for typical app; owner decides).
**Typical bugs found**: uncompressed images, all ABIs bundled, unused libraries, debug symbols included.
**Severity guide**: Medium = >20% growth; Low = small.
**AI agent feasibility and limits**: fully automatable.
**Safety**: read-only.

---

## 92 Crash/stability
**Goal**: sustained stability under random and extended usage across builds and devices.
**Preconditions**: release build; seeded input.
**Checks**
- [ ] Monkey: `adb -s <s> shell monkey -p <pkg> --pct-syskeys 0 --throttle 150 -s <seed> 10000`; record seed and logs (0 crashes, 0 ANRs).
- [ ] Crashlytics stats for beta: crash-free users/sessions; top crash clusters; regression vs previous release.
- [ ] Firebase Test Lab Robo run on matrix [K].
- [ ] Stability on rapid navigation, rapid taps, rotation, backgrounding loop 100x.
- [ ] Soak with logcat monitored for `FATAL EXCEPTION`, `ANR in`, `StrictMode`.
- [ ] Uncaught async errors (Dart zones/isolates, coroutines) reported.
- [ ] Staged rollout monitoring thresholds (Play vitals) [V].
**Tools/commands**: Monkey, Maestro loops, Crashlytics, `adb logcat -b crash`.
**Pass criteria and thresholds**: 0 crashes in monkey run of N events (inferred N=10k); vitals below bad-behaviour thresholds [V].
**Typical bugs found**: null pointer on rare state, race on rapid taps, uncaught exceptions in streams.
**Severity guide**: Critical = reproducible crash in core flow.
**AI agent feasibility and limits**: strong; random tests are not exhaustive.
**Safety**: own device/package only.

## 93 Recovery/failover
**Goal**: services and the app recover from component failure (restart, DB failover, region/AZ loss) automatically.
**Preconditions**: staging with HA setup; runbook.
**Checks**
- [ ] Kill an app instance/pod during traffic; requests continue; no data loss.
- [ ] DB primary failover; connection pool reconnects; time to recover measured (RTO).
- [ ] Cache/Redis/queue restart; consumers resume; messages not lost/duplicated.
- [ ] Dependency down (third-party) -> circuit breaker opens, closes on recovery.
- [ ] Health checks and readiness probes correct; load balancer removes unhealthy nodes.
- [ ] Client: app reconnects websockets/streams after server restart without relaunch.
- [ ] Cloud Functions/job retries after crash; dead-letter queue.
**Tools/commands**: `kubectl delete pod`, cloud failover APIs on staging; toxiproxy.
**Pass criteria and thresholds**: RTO/RPO per agreed target; zero data loss.
**Typical bugs found**: stuck connections after failover, no reconnect, orphaned jobs.
**Severity guide**: Critical = data loss/no recovery; High = manual restart needed.
**AI agent feasibility and limits**: needs infra control; otherwise simulate with mocks and report limit.
**Safety**: staging only; announce window.

## 94 Chaos
**Goal**: validate resilience hypotheses by injecting controlled faults.
**Preconditions**: steady-state metrics defined; blast-radius limit; abort switch.
**Checks**
- [ ] Hypothesis written first ("with 500 ms added latency to payments mock, checkout success >= 99%").
- [ ] Inject latency, errors (5xx), timeouts, packet loss, DNS failure, CPU/memory pressure, disk full, clock skew.
- [ ] Client chaos: kill process randomly (`am kill`), toggle airplane mode, low memory trim, slow network.
- [ ] Observe alerts fire and dashboards show the fault.
- [ ] Remove fault; verify return to steady state.
- [ ] Start at smallest scope, expand gradually.
**Tools/commands**: toxiproxy, Chaos Mesh, Litmus, `tc netem` on staging nodes, adb for client faults.
**Pass criteria and thresholds**: steady-state hypothesis holds or failures are documented.
**Typical bugs found**: missing timeouts, retry storms, silent failures, no alerting.
**Severity guide**: High = fault causes data loss/outage.
**AI agent feasibility and limits**: can script client-side faults; infra faults need access and approval.
**Safety**: staging only, never production or third parties; blast radius and abort switch mandatory.

## 95 Retry/timeout/backoff
**Goal**: network calls have timeouts, bounded retries with backoff and jitter, and retries are safe.
**Preconditions**: HTTP client config; mock/proxy that can fail requests.
**Checks**
- [ ] Every request has connect/read/total timeout (inferred: 10-30 s) and UI feedback at timeout.
- [ ] Retry only idempotent or idempotency-keyed calls; no retry on 4xx (except 408/429).
- [ ] Exponential backoff with jitter and max attempts; honour `Retry-After`.
- [ ] Simulate 503 x2 then 200: succeeds; 500 forever: stops, shows error; no retry storm.
- [ ] Slow response (> timeout): single user action produces one effective write.
- [ ] Token-expiry 401 -> one refresh then retry; concurrent requests share one refresh (no loop).
- [ ] Background retries (WorkManager backoff) persisted across process death.
- [ ] Cancel in-flight request on screen leave.
**Tools/commands**: toxiproxy, mockserver/WireMock, Charles breakpoints, k6 for server-side.
**Pass criteria and thresholds**: bounded attempts, no duplicates, UI never hangs.
**Typical bugs found**: infinite retry, no timeout, duplicate writes on retry, refresh loop.
**Severity guide**: High = duplicate writes or storm; Medium = missing timeout.
**AI agent feasibility and limits**: strong with a mock proxy.
**Safety**: staging/mocks only.

## 96 Error handling
**Goal**: all failure paths show helpful errors and never crash or leak internals.
**Preconditions**: error catalogue; ability to force errors (mock/proxy).
**Checks**
- [ ] Force 400, 401, 403, 404, 409, 422, 429, 500, 503, malformed JSON, empty body, HTML error page, huge body.
- [ ] 401 triggers re-login/refresh; 403 shows permission message; 5xx shows retry.
- [ ] No stack traces, SQL, tokens or internal IDs shown to user or in API errors (type 29).
- [ ] Error messages specific, localized, actionable; error state with retry button (type 65).
- [ ] Validation errors map to fields; focus moves to first error.
- [ ] Errors logged with context, no PII; non-fatal reported to Crashlytics.
- [ ] Unexpected null/missing fields do not crash parsing.
- [ ] Global handlers exist (Flutter `runZonedGuarded`/`PlatformDispatcher.onError`; web error boundary).
**Tools/commands**: mock server, Charles/mitmproxy map-local.
**Pass criteria and thresholds**: zero crashes and zero raw errors shown.
**Typical bugs found**: blank screen on 500, "Exception: null", infinite loader.
**Severity guide**: High = crash/blank screen on common error; Medium = unclear message.
**AI agent feasibility and limits**: strong.
**Safety**: staging/mocks.

## 97 Idempotency
**Goal**: repeating the same request or action does not duplicate effects.
**Preconditions**: endpoints that create/charge/send; idempotency-key design.
**Checks**
- [ ] Double-tap submit button; UI disables button during request.
- [ ] Replay the same POST (same key) N times -> one record; different key -> new.
- [ ] Retry after timeout (response lost) does not create duplicates.
- [ ] Webhook duplicates and out-of-order delivery handled (type 45).
- [ ] Payment/charge, order, email/SMS, push, coupon redemption, wallet credit are idempotent.
- [ ] PUT/DELETE repeated are safe; DELETE on missing returns defined result.
- [ ] Offline queue replay (type 81).
- [ ] Job/queue redelivery (at-least-once) safe.
**Tools/commands**: curl/k6 repeating requests; parallel `xargs -P`.
**Pass criteria and thresholds**: exactly-once effect.
**Typical bugs found**: duplicate orders, double credit, repeated email.
**Severity guide**: Critical = money/data duplication; High = duplicate messages.
**AI agent feasibility and limits**: strong via API scripts.
**Safety**: staging; sandbox payments.

## 98 Concurrency/race
**Goal**: simultaneous operations produce consistent results.
**Preconditions**: staging; two or more clients/sessions.
**Checks**
- [ ] Two users edit the same record; last-write-wins vs conflict detection (ETag/version).
- [ ] N parallel requests to buy the last item/redeem one coupon/book the same slot/withdraw balance: exactly one succeeds (409/422 for conflicts), no duplicate DB rows.
- [ ] Overlapping booking ranges (10:00-12:00 vs 11:00-13:00) and cancel-vs-rebook races rejected or serialized atomically (unique constraint / `SELECT ... FOR UPDATE`).
- [ ] Hold/TTL expiry vs late payment webhook: if slot hold expires before payment webhook settles, auto-refund or alert instead of creating a double booking; stale search/UI cache reads rejected by DB source of truth.
- [ ] Parallel token refresh; parallel login; double submit (type 97).
- [ ] DB transaction isolation (type 48): lost update, dirty/phantom reads.
- [ ] Client: concurrent async calls updating state out of order (stale response overwrites newer); cancel previous search request.
- [ ] Rapid navigation while loading (setState after dispose / unmounted).
- [ ] Parallel uploads and sync jobs.
- [ ] Use `k6` with many VUs hitting one resource; verify invariants after.
**Tools/commands**: k6, `ab`, parallel curl, Playwright two contexts, Dart/Kotlin stress tests.
**Pass criteria and thresholds**: invariants hold (stock >= 0, balance correct).
**Typical bugs found**: oversell, lost update, stale UI overwrite, deadlock.
**Severity guide**: Critical = money/inventory inconsistency; High = lost update.
**AI agent feasibility and limits**: strong for API; races are probabilistic, repeat many times.
**Safety**: staging; test data only.

### 98.A Intermittent and probabilistic defects (k-of-n evidence)
- [ ] A result that fails only sometimes is still a finding. Never drop it because "it did not reproduce deterministically". Re-run the same case n=10 times (staging/local, sequential first, then at most 5 parallel callers, one thread each) and record k failures of n.
- [ ] Vary one factor at a time: parallelism (1, 5), warm vs cold start, data size, time of day, same vs different account. Note which factor moves k.
- [ ] Targets: parallel scans of one resource (double redemption, double scan), cap/limit bypass that appears only under N parallel requests, login or API 500 under agent load, cache races, stale reads after write.
- [ ] Label: `intermittent` with `k/n` and the factor in the finding; severity per worst consequence (a cap bypass at 3/10 is still High). If the cause is our own load on a shared staging, label `environment_fault` and lower our concurrency before concluding.
- [ ] Pass: 0/n failures for n>=10 on every state-changing endpoint at the capped parallelism; otherwise finding with k/n, the capture of the failing request (headers, body, timing, correlation ID) and a deterministic repro script when one can be built (`for i in $(seq 5); do curl ... & done; wait` (unverified)).
**Safety**: staging or local only; hard caps (n<=10 sequential, <=5 parallel, stop at first 429/5xx burst, honour the intake rate limit); tagged test records only.


## 99 Data loss/durability
**Goal**: committed user data survives crashes, kills, restarts, updates, and failures.
**Preconditions**: key data flows list; backups.
**Checks**
- [ ] Kill app (`am force-stop`) right after save/submit; reopen; data present or retried.
- [ ] Draft/autosave: forms, notes, messages survive process death.
- [ ] Server: kill service mid-transaction; no partial writes (atomicity).
- [ ] Upgrade migration keeps data (type 74).
- [ ] Reinstall/backup restore behaviour documented.
- [ ] Sync conflict never silently discards edits (type 81).
- [ ] Backup/restore test of DB (type 51), RPO measured.
- [ ] Delete semantics: soft delete, undo, accidental delete protection (type 153).
- [ ] Disk full / quota exceeded handling.
**Tools/commands**: adb force-stop, DB kill tests, backup restore drill.
**Pass criteria and thresholds**: zero acknowledged-then-lost writes.
**Typical bugs found**: "saved" UI before server ack, lost drafts, partial writes.
**Severity guide**: Critical = loss of committed data.
**AI agent feasibility and limits**: client side strong; server needs control of DB.
**Safety**: staging; never destructive on production.

## 100 Graceful degradation
**Goal**: when a dependency or feature fails, the core app keeps working with reduced functionality.
**Preconditions**: dependency map.
**Checks**
- [ ] Disable each dependency in turn (maps, analytics, push, search, payment, AI/LLM, CDN images, remote config); core flows still work.
- [ ] Analytics/Crashlytics outage never blocks the UI or startup.
- [ ] Remote Config fetch failure uses cached/default values.
- [ ] Image load failure shows placeholder; list still usable.
- [ ] Feature flags/kill switches turn off a broken feature without release.
- [ ] Partial API failure on a composite screen: other sections still render.
- [ ] Rate limited (429) shows friendly wait message.
- [ ] Permission denied/hardware absent fallbacks (types 75, 88).
**Tools/commands**: mock server/proxy blocklist, hosts-file blocking, Charles.
**Pass criteria and thresholds**: core journeys unaffected by non-core dependency failure.
**Typical bugs found**: startup blocked by analytics/remote config, whole screen fails if one call fails.
**Severity guide**: High = non-core failure blocks core flow.
**AI agent feasibility and limits**: strong.
**Safety**: block only in test environment/device proxy.

## 101 Disaster recovery drill
**Goal**: prove backups and runbooks restore the system within RTO/RPO.
**Preconditions**: DR plan, backups, separate restore target (never overwrite production).
**Checks**
- [ ] Restore latest backup to an isolated environment; verify row counts and integrity checks.
- [ ] Measure RTO and RPO versus targets.
- [ ] Verify backups include user uploads, secrets/config, Firestore/Storage, auth users.
- [ ] Point-in-time recovery drill; restore after accidental deletion.
- [ ] Region/AZ failure runbook walkthrough; DNS/failover.
- [ ] App behaviour after restore (IDs, tokens, FCM, store receipts).
- [ ] Backup encryption, retention, access control, alerts on backup failure.
- [ ] Time-boxed game day with runbook gaps recorded.
**Tools/commands**: cloud backup/restore CLIs (e.g., `gcloud firestore import`, `pg_restore`) against a sandbox project.
**Pass criteria and thresholds**: restore within RTO with data loss <= RPO.
**Typical bugs found**: untested backups, missing secrets in backup, restore takes days.
**Severity guide**: Critical = backups unusable.
**AI agent feasibility and limits**: can execute against sandbox if given access; otherwise review docs only (say so).
**Safety**: never restore over production; sandbox only.

---

## 102 FPS/jank
**Goal**: sustain the display frame budget (16.6 ms @60, 11 ms @90, 8.3 ms @120) with few slow/frozen frames.
**Preconditions**: real device (ideally slowest supported); release/profile build; stable thermal state; screen on, fixed brightness.
**Checks**
- [ ] Android definitions: slow frame > 16 ms; frozen frame > 700 ms [V render page]. Play: > 50% slow frames or > 0.1% frozen frames flagged [V].
- [ ] Flutter: run `flutter run --profile` on a physical device; never judge jank in debug or emulator [V Flutter docs].
- [ ] DevTools Performance view: red frames, UI vs raster thread; Performance Overlay (press `P`) [V].
- [ ] Identify cause: unnecessary rebuilds, `saveLayer` (opacity, clipping, shadows high in tree), uncached image decode, work on main isolate [V].
- [ ] Native: `adb -s <s> shell dumpsys gfxinfo <pkg> reset` then interact, then `dumpsys gfxinfo <pkg> framestats` (janky frame %, percentiles) [K].
- [ ] Macrobenchmark `FrameTimingMetric` with `StartupMode.WARM`, 5+ iterations, on a real device, benchmark build [V]; report `frameDurationCpuMs` and `frameOverrunMs` P50/P90/P99.
- [ ] Perfetto FrameTimeline / Android Studio Profiler for missed deadlines.
- [ ] Heavy screens: maps, charts, lists with images, video, animations, keyboard open.
- [ ] High refresh devices (90/120 Hz): budget halves; test with refresh rate fixed.
- [ ] Compare against previous release; budget gate in CI.
- [ ] Test under load: background sync running, low battery saver, thermally throttled.
**Tools/commands**: Flutter DevTools, `flutter run --profile`, Macrobenchmark, `dumpsys gfxinfo`, Perfetto, Xcode Instruments Animation Hitches.
**Pass criteria and thresholds**: <= ~5% janky frames per interaction (inferred), no frozen frames, P99 within budget on target low-end device; Play thresholds above [V].
**Typical bugs found**: build() doing heavy work, setState at root, un-cached images, expensive opacity/clip, JSON parsing on main isolate.
**Severity guide**: High = frozen frames/visible stutter in core flow; Medium = occasional jank; Low = rare.
**AI agent feasibility and limits**: can script Macrobenchmark/gfxinfo and parse; emulator numbers are unreliable (software GPU) so only real device results count; otherwise label inferred.
**Safety**: own device; no impact on others.

### 102.A Deeper smoothness: budgets, percentiles and honest measurement (see 181)
- [ ] Record refresh rate and compute the budget (16.7 ms at 60 Hz, 11.1 ms at 90 Hz, 8.3 ms at 120 Hz); report p50/p90/p95/p99 frame time and janky-frame share, not only average FPS.
- [ ] Add rebuild-storm, main-thread-blocking, large-JSON-on-UI-thread, 4x/6x CPU throttle, battery-saver and thermal runs from 181 to every jank pass; label emulator or headless numbers "Inferred, relative only".
- [ ] Compare the same flow cold-cache vs warm-cache and on throttled network (see 178, 180) to separate rendering jank from loading delay.

## 103 Startup time
**Goal**: fast, consistent cold/warm/hot starts, logged-out and logged-in.
**Preconditions**: release/benchmark build; real device; device idle and cool; app data state controlled.
**Checks**
- [ ] Cold start (process killed): `adb -s <s> shell am force-stop <pkg>`; `adb shell am start -S -W <pkg>/<activity>` read `TotalTime` and `WaitTime` [V]; 10 runs, median/p90.
- [ ] Warm and hot start measured separately; logcat `Displayed` = TTID; `Fully drawn` = TTFD only if `reportFullyDrawn()` is called [V].
- [ ] Play slow-start cutoffs: cold >= 5 s, warm >= 2 s, hot >= 1 s [V support page].
- [ ] Macrobenchmark `StartupTimingMetric` with `StartupMode.COLD/WARM/HOT`, `CompilationMode` None vs Partial (Baseline Profile); release-like build; iterations >= 5 [V].
- [ ] Baseline Profile present and effective (compare `CompilationMode.None` vs `Partial`) [V].
- [ ] Logged-out vs logged-in start; first launch after install vs after upgrade; first launch with empty cache vs big cache.
- [ ] Splash: no extra delay; Android 12 splash API; no blank/white flash.
- [ ] Startup work audit: Application.onCreate, SDK init (Firebase, analytics, ads), DB open, remote config blocking; defer non-critical.
- [ ] Flutter: time to first frame; `flutter run --profile --trace-startup` (flag exists in flutter_tools run.dart; not available together with hot reload/resident mode; writes `start_up_info.json` [K, file name not confirmed on docs.flutter.dev]); avoid heavy `main()` before `runApp`.
- [ ] Start after process death with saved state; start from notification/deep link (type 82/83).
- [ ] Slow network start: UI appears before network completes; skeletons.
- [ ] iOS: pre-main and first frame time; Instruments App Launch; MetricKit launch histograms.
- [ ] Device low-end/thermal-throttled start.
**Tools/commands**: `am start -S -W`, logcat `Displayed`, Macrobenchmark, Perfetto, `flutter run --profile --trace-startup`, Instruments.
**Pass criteria and thresholds**: below Play slow-start cutoffs [V]; project target (inferred): cold TTID < 2 s on mid-range device; no regression > 10%.
**Typical bugs found**: sync SDK init, large prefs/DB read on main thread, no baseline profile, blocking auth check before first frame.
**Severity guide**: High = cold start > 5 s; Medium = 2-5 s or regression; Low = <10% drift.
**AI agent feasibility and limits**: adb timing scriptable; emulator absolute times unreliable; use for relative comparison only and label.
**Safety**: own device; `force-stop` only own package.

## 104 Animation
**Goal**: animations are smooth, purposeful, interruptible, and respect accessibility settings.
**Preconditions**: profile/release on real device.
**Checks**
- [ ] No dropped frames during transitions (page, hero, bottom sheet, dialogs) via DevTools/gfxinfo.
- [ ] Duration norms (inferred 150-400 ms), easing consistent with design (type 57).
- [ ] Interrupt animation mid-way (tap/back/rotate); state consistent; no stuck overlay.
- [ ] Reduce motion/animations off: `adb shell settings put global animator_duration_scale 0` (and window/transition scale), restore to 1 afterwards; app still usable and no timing-dependent bugs; respect `MediaQuery.disableAnimations` / reduced motion (type 60).
- [ ] Slow animations (5x) via Flutter inspector to inspect glitches [V].
- [ ] Lottie/Rive/video animations CPU/GPU cost and memory; off-screen animations stopped.
- [ ] Infinite animations stop when backgrounded (battery, type 78).
- [ ] Controllers disposed; no ticker leak.
**Tools/commands**: DevTools Performance, Slow Animations button [V], `adb shell settings put global ...scale`.
**Pass criteria and thresholds**: within frame budget; no stuck states; reduced-motion honoured.
**Typical bugs found**: janky hero transition, animation continues off-screen, state bug when animation interrupted.
**Severity guide**: Medium = visual jank; High = stuck UI/blocked input.
**AI agent feasibility and limits**: can detect frame drops via metrics; subjective polish needs human/video review.
**Safety**: restore animator scales.

## 105 Scroll performance
**Goal**: smooth scrolling of long/heavy lists and pages at the display refresh rate.
**Preconditions**: realistic large lists (1k-10k) with images; real device; profile/release.
**Checks**
- [ ] Fling and slow scroll 10-30 s; measure frames (Macrobenchmark `FrameTimingMetric` with `fling`, Flutter DevTools) [V].
- [ ] Lazy builders (`ListView.builder`, `RecyclerView`, `LazyColumn`) used; no `shrinkWrap` on huge lists; item extent known; `const` widgets.
- [ ] Image loading: correct size (`cacheWidth`), placeholder, disk/memory cache, no decode on UI thread.
- [ ] No heavy work in item build; avoid nested scrolls, `Opacity`/`ClipRRect` on every item.
- [ ] Pagination/infinite scroll: next page loads before end; no jump; scroll position preserved on return.
- [ ] Scroll memory flat (type 79); scroll with slow network (images late).
- [ ] Web: scroll jank in DevTools, passive listeners, `content-visibility`, virtualization; INP while scrolling.
- [ ] High refresh devices and low-end devices.
- [ ] Sticky headers, pull-to-refresh, keyboard open during scroll.
**Tools/commands**: Macrobenchmark `fling`, DevTools, `gfxinfo`, Perfetto, Lighthouse/Performance panel for web.
**Pass criteria and thresholds**: janky frames minimal (inferred < 5%), no frozen frames, memory plateau.
**Typical bugs found**: eager lists, full-resolution thumbnails, per-item expensive builds, scroll position loss.
**Severity guide**: High = visible stutter in main feed; Medium = low-end only.
**AI agent feasibility and limits**: scriptable on device; emulator results not valid.
**Safety**: own device.

### 105.A Long lists with pagination, images and memory (see 179, 181)
- [ ] Scroll through at least 3 appended pages on a throttled network: no hitch or jump when a page appends, no duplicate rows, end loader and load-more error row do not break scrolling (checks in 179).
- [ ] Very long list (2k-5k rows with images): memory plateaus, widget/DOM count stays flat (virtualization), old images evicted from the image cache (see 178); real device only for absolute numbers.
- [ ] Scroll position and loaded pages restored after back navigation and after pull-to-refresh behave as designed (see 179).

## 106 Shader/first-run jank
**Goal**: no stutter the first time an animation/effect runs (shader compilation) or on first launch after install.
**Preconditions**: real device; fresh install (clear shader caches); profile build; know renderer (Impeller vs Skia).
**Checks**
- [ ] Verify renderer: Impeller is default on iOS and Android API 29+ (Vulkan; OpenGL fallback for older/unsupported) [V Impeller docs].
- [ ] First-run test: fresh install, clear data, run each animated screen once; first run frame times vs second run (compile hitch shows only on first).
- [ ] Impeller precompiles shaders at engine build time, removing most runtime shader jank [V]; on Skia (older Flutter, web, or Impeller disabled) test shader warm-up.
- [ ] Compare with Impeller disabled for regression analysis: `flutter run --no-enable-impeller` (Android) or manifest meta-data `EnableImpeller=false` [V].
- [ ] Custom fragment shaders/`ShaderMask`, blur (`BackdropFilter`), gradients, large clip paths: profile first appearance.
- [ ] Impeller bugs on specific GPUs/drivers: rendering glitches, missing blurs, crashes; test on varied OEM devices (type 69); file with `[Impeller]` prefix and trace [V].
- [ ] Native: first Compose/View render after install without Baseline Profile (JIT/dex compile jank): compare `CompilationMode.None` vs Partial [V].
- [ ] Web: first load jank from font/image decode, wasm/canvaskit download.
- [ ] iOS Metal: pipeline-state creation hitch in Instruments.
**Tools/commands**: `flutter run --profile` [V https://docs.flutter.dev/testing/build-modes; profile mode is disabled on emulator/simulator, use a real device], DevTools Performance, `--trace-skia` [K: flag present in flutter_tools source, behaviour not documented on docs.flutter.dev], Perfetto.
**Pass criteria and thresholds**: first-run frame times within budget (no frame > ~2x budget, inferred), no first-run hitch.
**Typical bugs found**: first-time page transition hitch, blur jank, Impeller-specific rendering artifacts on some GPUs.
**Severity guide**: Medium = first-run only hitch; High = persistent glitch/crash on a mainstream GPU.
**AI agent feasibility and limits**: needs real device GPU; emulator GPU path differs, so inferred only.
**Safety**: own device; fresh installs of own package only.

## 172 Regional reachability and market-profile testing
**Goal**: Verify the product works for users in each target market: reachable hosts, network blocks, local devices, languages, payment and push ecosystems.
**Preconditions**: Intake `markets`, `languages`, `legal_regimes`, supported devices/browsers; ability to probe from the region (hosted device, regional runner, or a tester there); see also 72.A, 67.A, 68.A, 61.A.
**Checks**
- [ ] Build the market profile table per country: network environment (filtered, slow mobile, data cost), dominant OS/browser/OEM/in-app browser, payment methods, push channel, languages and scripts, currency/number/date formats, public holidays and week start.
- [ ] Third-party host audit: list every external host the web page and app use; mark those blocked or slow in each market (see 72.A); require fallbacks.
- [ ] Probe from the market when possible and record where from; otherwise label "not tested from region" and keep the finding Inferred.
- [ ] Local ecosystem: push without GMS (HMS/vendor), WeChat/Line/Facebook in-app browsers, local payment methods (see 136, 06), local SMS sender rules, local address and phone formats, name order.
- [ ] Language and locale: right script fonts, RTL where needed (see 62), plural and date formats (see 61), formal/informal tone with a native reviewer.
- [ ] Data residency and local law pointers go to 174; here only record technical facts (where data is hosted, which region the CDN serves).
- [ ] Report per market: reachable Y/N/unknown, first paint, blocked hosts, devices covered.
**Tools/commands**: Playwright request log and `route.abort()` for blocked hosts, Lighthouse with throttling, BrowserStack/Sauce Local or a regional runner, `curl -w "%{time_total}"` from the region (unverified), `dig`/`traceroute` from the region.
**Pass criteria and thresholds**: Every target market has a profile and a reachability result; no core flow depends on a host blocked in that market; first content under the intake NFR with blocked hosts simulated.
**Typical bugs found**: Google Fonts/Maps/Analytics/reCAPTCHA blocked in China so pages hang; images from a blocked CDN; no push on Huawei; payment method not available locally; wrong date or name format; fonts missing for Cyrillic/CJK.
**Severity guide**: High if a core page or login is unusable in a target market; Medium if only assets or speed are affected; Low cosmetic.
**AI agent feasibility and limits**: P. The agent can simulate blocks and compute timings; real regional reachability needs a probe inside the region or a hosted device (otherwise Inferred).
**Safety**: Staging/local or read-only page loads, 1 page and a few runs; no circumvention tooling at all (SKILL.md section 0, 10-market-profiles.md); test data only.

## 180 Loading-state simulation and skeleton screens
**Platform coverage:** web = this section + 180.W; mobile apps = 180.M (simulation Part M-A, skeleton/test tooling Part M-B, app moments Part M-C); Flutter and React Native tooling = 180.M Part M-B; native Android = 180.M Parts M-A and M-B; native iOS = 180.M Parts M-A and M-B (Network Link Conditioner needs owner approval). Load the sub-sections that match the stack profile.
**Goal**: Prove that every slow, failing or partial data load looks and behaves well: realistic skeleton/shimmer placeholders (not just a spinner) that match the final layout, correct timing, section-level loading, safe retry and cancel, accessible announcements, and no blank or blocked screen. The agent reproduces loading conditions on purpose instead of waiting for bad luck.
**Preconditions**: Staging or local build; agent's own browser context, emulator or local proxy for throttling and fault injection; at least one list screen, one detail screen, one form with submit, one screen with several independent sections; theme, locale, RTL and text-scale switches available; extends 65 (empty/loading/error states), 72 (network conditions), 95 (retry/timeout), 100 (graceful degradation), 81 (offline).
**Checks**
Part A: how to simulate loading conditions (run these on purpose)
- [ ] Network throttling in the browser: Chrome DevTools Network presets (Slow 3G, Fast 3G, Offline) or custom profile with latency, download and upload; CDP `Network.emulateNetworkConditions` from Playwright (Chromium only) (unverified exact params); record the profile used in every result.
- [ ] Offline: DevTools Offline or Playwright `context.setOffline(true)` (unverified, API reference); toggle offline mid-load and mid-submit and restore online.
- [ ] Delayed response for one endpoint: Playwright `page.route('**/api/items*', async route => { await new Promise(r => setTimeout(r, 3000)); await route.continue(); })` (route handler API [V https://playwright.dev/docs/network]; the delay pattern itself is standard JS, verify on the project's Playwright version).
- [ ] Failed and malformed responses: `route.fulfill({status: 500 | 429 | 503, body})`, `route.abort('timedout' | 'connectionreset' | 'failed')`, empty body, invalid JSON, truncated JSON, wrong content-type, `{}`, `null`, extra/missing fields [V route.fulfill and route.abort https://playwright.dev/docs/network; abort error codes unverified].
- [ ] Real response edited: `route.fetch()` then modify and `route.fulfill({response, body})` to inject empty lists, huge lists, long strings or null fields [V https://playwright.dev/docs/network].
- [ ] Timeouts and hangs: never answer a request (handler that does nothing, or a very long delay) to test client timeout, spinner limit and retry; slow single endpoint while the rest load fast; first call slow, retry fast.
- [ ] Partial failure: fail exactly one section's endpoint (for example the "recent orders" widget) while profile, header and others succeed; failed section shows its own error + retry, the page stays usable.
- [ ] Proxy-based injection for apps and non-Chromium clients: mitmproxy (`--mode regular`, scripts/addons for delay and status) or Charles/Proxyman throttle and rewrite; local proxy only (unverified exact flags).
- [ ] Android emulator network profile: `emulator -avd <name> -netspeed edge -netdelay gsm` (netspeed values gsm, hscsd, gprs, edge, umts, hsdpa, lte, evdo, full; netdelay gsm, gprs, edge, umts, none) [V https://developer.android.com/studio/run/emulator-commandline]; also airplane mode via `adb -s emulator-NNNN shell cmd connectivity airplane-mode enable` (unverified) on the agent's own emulator only.
- [ ] iOS: Network Link Conditioner profiles (3G, Edge, 100% Loss, Very Bad Network) on a Mac or Xcode device settings Developer > Network Link Conditioner (unverified); needs a human on a real Mac/device, agent can only plan it.
- [ ] Packet loss and jitter: Linux `tc qdisc add dev <if> root netem delay 300ms 100ms loss 5%` inside the agent's own container or VM only (unverified); never on a shared host or the user's machine.
- [ ] CPU throttling for slow devices: Chrome DevTools Performance panel CPU throttle (relative to the host, cannot fully imitate a phone) [V https://developer.chrome.com/docs/devtools/performance/reference]; real low-end device preferred (see 181).
- [ ] Cold vs warm: run first load with cache disabled and empty storage, then repeat with warm cache; also first launch after install vs after upgrade.
- [ ] Clock and sequence control: use Playwright `page.clock` or fake timers for timeout/animation timing in unit tests (unverified for the used version); resolve requests in reversed order to test out-of-order responses.
Part B: what to verify when loading is slow or failing
- [ ] Skeleton or shimmer placeholders exist on lists, cards, detail pages, tables, charts and profile screens (not only a centered spinner), and mimic the real content shape.
- [ ] No layout shift: skeleton dimensions match final content (row height, image aspect ratio, font line-height); measure CLS during load with DevTools Performance/Lighthouse (good = 0.1 or less at the 75th percentile [V https://web.dev/articles/vitals]); lists do not jump when data arrives, headers do not collapse, and images reserve space with width/height or aspect-ratio.
- [ ] Timing: the placeholder appears quickly for loads that take a noticeable time, but a very fast load does not flash a skeleton for a few milliseconds (recommended: delay showing for roughly 150-300 ms and keep it visible at least about 300-500 ms once shown; numbers are a recommendation (inferred), not a standard); a slow load never leaves the placeholder forever.
- [ ] Time-out path: after the client timeout (for example 10-30 s, project value) the placeholder is replaced by an error with Retry; Retry works and does not duplicate side effects.
- [ ] Content never blank: at no moment between navigation and data is the screen an empty white/black frame; app shell, title and navigation render immediately, including during route transitions and after a cold start (see 103).
- [ ] Loading per section: header, filters and nav stay interactive while the list loads; widgets load independently; one slow widget does not block the page; loading never blocks the whole screen with a modal unless the action truly needs it.
- [ ] Progressive and streamed content: above-the-fold first, partial results render as they arrive (streaming SSR, Suspense boundaries, chunked lists), no jump when later parts arrive, and no content shown in a half-built state.
- [ ] Stale-while-loading: when refreshing or changing a filter, old content stays visible (dimmed or with a thin progress bar) instead of collapsing to a skeleton, and is marked as updating; stale content never looks final.
- [ ] First load vs cached load: first visit shows skeleton, repeat visit shows cached content instantly then updates quietly (see 178); the transition does not flicker.
- [ ] Buttons and forms: submit button shows a loading state and is disabled (or ignores taps) while the request runs; double-click and double-tap do not send two requests (verify with request count); on failure the button re-enables and input is kept (see 97, 6).
- [ ] Spinner-only cases: a spinner with no text for long operations is flagged; long-running tasks (export, upload, report) show progress, steps or an estimated state, can be cancelled or left safely, and survive navigation or background (see 142, 148).
- [ ] Optimistic UI: the change shows at once, then reconciles; on server failure it rolls back with a message and the correct previous value; no phantom item; a second quick action during pending does not corrupt state (see 178).
- [ ] Cancel and abort: leaving the screen or changing the filter aborts in-flight requests (`AbortController`, Dio `CancelToken`, query cancellation); no late response updates an unmounted screen or the wrong list; no "setState after dispose", no console error.
- [ ] Retry and recovery: automatic retry with backoff for idempotent reads, manual retry for failures, offline banner appears and disappears on reconnect, queued actions flush; no infinite spinner on 401 (redirect to login) or 403/404 (clear message) (see 95, 96, 65).
- [ ] Images: placeholders (blurhash/thumbhash/solid colour/low-res preview) with fixed aspect ratio, graceful failure image, lazy loading below the fold (`loading="lazy"`), priority hint for the hero image, no shift on decode.
- [ ] Pull-to-refresh: indicator shows and ends (also on error and offline), does not stack with a skeleton, keeps old data on failure.
- [ ] Lazy-loaded routes and code-split chunks show a loading fallback and handle chunk load failure with a retry or reload prompt.
- [ ] Slow device: with CPU 4x/6x throttle or a low-end device the skeleton animation does not itself cause jank and the screen stays responsive (see 181).
Part C: accessibility and appearance
- [ ] Accessibility: loading container has `aria-busy="true"` while loading and `false` after; a status region (`role="status"`/`aria-live="polite"`) announces "Loading" and "Loaded" or error once, without chatter; focus is not lost or trapped when content replaces the skeleton; skeleton blocks are hidden from the accessibility tree (decorative) [aria-busy/aria-live practices per WAI-ARIA, verify wording in the project's AT test]. Flutter: `Semantics(label: 'Loading')`, `liveRegion` (unverified).
- [ ] Reduced motion: with `prefers-reduced-motion: reduce` (Playwright `page.emulateMedia({reducedMotion: 'reduce'})`) or OS "Remove animations"/`MediaQuery.disableAnimations` the shimmer stops or becomes static, spinners still communicate loading.
- [ ] Dark mode, high contrast and theme variants: skeleton colour has enough difference from the background, no bright white flash in dark mode, brand colour correct (see 63).
- [ ] RTL: shimmer direction and skeleton layout mirror correctly (see 62).
- [ ] Text scaling 200% and long translated strings: skeleton does not clip or overlap; the final content fits the reserved height (see 64, 61).
- [ ] No console or log errors during load, abort and retry (unhandled promise rejection, "Can't perform a React state update on an unmounted component", Flutter exceptions, 4xx noise from aborted calls handled gracefully).
- [ ] Offline banner: shown on connection loss, not blocking, accessible, localized, disappears on recovery; cached content stays usable.
- [ ] Reusable skeleton components: one shared component per pattern, no per-screen hand-made placeholders that drift from the real layout (code review check).
**Tools/commands**: Chrome DevTools Network throttling and Performance panel (CPU throttle, Frames, Layout Shift track) [V https://developer.chrome.com/docs/devtools/performance/reference]; Playwright `page.route`, `route.fulfill`, `route.abort`, `route.continue`, `route.fetch`, `page.emulateMedia`, screenshots at fixed intervals during load [V https://playwright.dev/docs/network]; Lighthouse CLS/LCP; Android emulator `-netspeed/-netdelay` [V https://developer.android.com/studio/run/emulator-commandline]; mitmproxy, Charles, Proxyman; Network Link Conditioner (iOS/macOS) (unverified); `tc netem` in own container (unverified); Flutter widget tests with a `Completer` that never completes, `pump` with durations, golden tests of skeleton vs content; Flutter DevTools; Maestro flows with a slow mock server.
**Pass criteria and thresholds**: Every data screen shows an intentional placeholder (skeleton/shimmer or equivalent) and never a blank frame; CLS from loading <= 0.1 [V web.dev vitals]; no infinite loading (timeout leads to error plus retry); one failed section does not break the page; double-submit impossible; skeleton exposed correctly to assistive tech; reduced-motion honoured; no new console errors. Timing guidance (no flash below about 300 ms, minimum visible time) is a recommendation (inferred).
**Typical bugs found**: Skeleton taller or narrower than content so the page jumps; skeleton flashes for 50 ms on fast loads; infinite shimmer after a failed call; blank white screen between route change and data; one failed widget blanks the whole screen; submit button not disabled so orders duplicate; late response from the old filter replaces new results; spinner on 401 never ends; shimmer ignores reduced-motion and dark mode; skeleton read out by the screen reader 20 times; no error after timeout; image placeholders missing so text jumps.
**Severity guide**: High = infinite loading or blank screen in a core flow, double submit creating duplicates, whole-screen block by one failed call; Medium = layout shift, flashing skeleton, missing retry, late response corrupting list, missing section-level error; Low = shimmer polish, colour, wording, minor announcements.
**AI agent feasibility and limits**: F for route interception, delay/failure injection, offline toggles, screenshot sequences, CLS and console-error capture in the agent's own browser or emulator; P for iOS Network Link Conditioner, real-device slow-CPU behaviour, screen-reader announcements and the subjective "does it feel right" (needs human or real device; label Inferred).
**Safety**: Throttling and failure injection only on the agent's own browser context, own emulator or local proxy against staging or local builds; never throttle, block or reroute the user's own devices, network or browser profile, and never inject failures or delays into production traffic; `tc`/netem only inside the agent's own container; restore emulator network and animation settings afterwards; precedence line of SKILL.md section 0 applies.

### 180.M Mobile loading-state simulation (Android, iOS, Flutter, React Native, native)
**Use with** the 180 body above. Goal: reproduce slow, offline and failing loads on mobile on purpose, then verify skeletons, timeouts, retry and accessibility on the real app.
**Checks**
Part M-A: simulate the conditions (own emulator, simulator or local proxy only)
- [ ] Android emulator console throttle: `adb -s emulator-5554 emu network speed edge` and `adb -s emulator-5554 emu network delay gprs` (the `adb emu` prefix sends console commands); speed values `gsm, hscsd, gprs, edge, umts, hsdpa, lte, evdo, full` or `num`/`up:down` in kbps; delay `gprs` (150-550 ms), `edge` (80-400 ms), `umts` (35-200 ms), `none` or a number/range [V https://developer.android.com/studio/run/emulator-console].
- [ ] Confirm the throttle actually applies: run `adb -s emulator-5554 emu network status` and time a known download; the console page says `network` commands work only on Ethernet and cellular emulators, and from emulator 36.5 Wi-Fi traffic goes through netsim [V same page], so if the AVD uses Wi-Fi and the numbers do not change, throttle with a proxy instead (check 3 below).
- [ ] Extended controls panel (emulator "..." button): Cellular > Network type and Signal strength, Battery, and the console `gsm data off|on`, `gsm signal-profile 0-4` for data loss and weak signal [V console page for `gsm` commands]; start-up flags `emulator -avd <name> -netspeed edge -netdelay gsm` (existing 180 Part A).
- [ ] Airplane and data toggles as already described in Part A: `adb shell svc data disable|enable`, `adb shell svc wifi disable|enable`, airplane mode via `cmd connectivity airplane-mode` (unverified); toggle mid-request and mid-submit; restore both afterwards.
- [ ] Proxy throttling and failures: run mitmproxy/mitmdump with a small addon that sleeps or returns 500/429 for chosen paths, or Charles Throttle Settings; point the emulator at it (`adb shell settings put global http_proxy 10.0.2.2:8080`, undo with `adb shell settings put global http_proxy :0`) (unverified); the app must trust the proxy CA (debug builds with a network security config only); remove proxy and CA afterwards.
- [ ] iOS Simulator has no built-in throttle: use the Mac-wide Network Link Conditioner (Additional Tools for Xcode) or a local proxy; Network Link Conditioner throttles the whole Mac, so it needs the owner's explicit approval and must be switched off afterwards (unverified); the agent plans it and a human runs it.
- [ ] iOS real device: Settings > Developer > Network Link Conditioner, and Xcode Debug > Device Conditions / Environment Overrides (network profile, thermal state) while the device is attached (unverified; WWDC19 session 412 "Debugging in Xcode 11" introduced Device Conditions [V title-level: https://developer.apple.com/videos/play/wwdc2019/412]); real devices only with the owner's explicit approval, own test device, restore afterwards.
- [ ] Failure injection by endpoint: slow, 500, 503, 429 with `Retry-After`, 401 expired token, empty body, invalid JSON, truncated body, wrong content type, HTML error page instead of JSON, connection reset; verify each on one screen at a time with the proxy or a mock server (Mockoon, WireMock, MSW `msw/native`) (unverified tools).
- [ ] In-app fake repositories for deterministic UI states: loading forever, error, empty, partial, slow success; selected by a debug flag, not shipped in release.
- [ ] Cold vs warm: first launch after install (no cache), relaunch with cache, after upgrade, after `pm clear` on the emulator; record network profile with each result.
- [ ] Always restore: `adb emu network speed full`, `adb emu network delay none`, proxy cleared, `animator_duration_scale` back to 1; note this in the result.
Part M-B: skeletons and loading UI by stack
- [ ] Flutter `skeletonizer` (`Skeletonizer(enabled: loading, child: ...)`) or `shimmer`: skeleton generated from the real widget tree matches layout, `Skeleton.keep`/`ignore` used for headers and buttons, no overflow at text scale 200%; verify with golden tests of loading vs loaded (unverified, package docs).
- [ ] Flutter tests: a fake repository that returns `Future.delayed(const Duration(seconds: 2))` or a `Completer` that never completes; `await tester.pump(const Duration(seconds: 2))` moves time; infinite shimmer or an indeterminate `CircularProgressIndicator` makes `pumpAndSettle` never settle and throw at its timeout (documented default timeout is ten minutes, and the docs advise pumping a fixed number of frames) [V https://api.flutter.dev/flutter/flutter_test/WidgetTester/pumpAndSettle.html]; use `pump(Duration)` or disable shimmer animation in tests.
- [ ] Flutter state APIs: `FutureBuilder`/`StreamBuilder` handle `waiting`, `hasError`, `hasData`, and the "data then error on refresh" case; Riverpod `AsyncValue.when` keeps previous data during refresh (`skipLoadingOnRefresh`/`skipLoadingOnReload`, names unverified); Bloc has `Loading`, `Failure`, `Empty` states and no state is forgotten.
- [ ] Flutter integration_test on the emulator with the throttled network: wait for content with a bounded polling helper (pump in steps up to N seconds), never fixed `sleep`; assert skeleton present early and absent later.
- [ ] React Native skeleton libraries (react-native-skeleton-placeholder, Moti skeleton, others): check that the library is maintained and works with the project's Reanimated and New Architecture setting (unverified); skeleton uses native-driver or worklet animation so it does not load the JS thread.
- [ ] React Native tests: Jest `jest.useFakeTimers()` with `jest.advanceTimersByTime(3000)`, React Native Testing Library `findBy*`/`waitFor` for async content, MSW `delay()` for slow responses (unverified); no `act` warnings; unmounted component does not update state after abort.
- [ ] Detox: automatic synchronisation waits for network and animations, so an infinite shimmer loop or polling timer can make it hang; use `waitFor(element(by.id('list'))).toBeVisible().withTimeout(10000)` and, where needed, `device.disableSynchronization()` around the shimmer (unverified, Detox docs).
- [ ] Maestro flows: `assertVisible` on skeleton id, `extendedWaitUntil` with `visible` and `timeout` for content, `assertNotVisible` for skeleton after load, `takeScreenshot` at checkpoints, run against the throttled emulator (unverified, Maestro docs).
- [ ] Native placeholders: Android Compose `Modifier.placeholder`-style or Facebook Shimmer `ShimmerFrameLayout`, RecyclerView/Paging placeholder items; iOS SwiftUI `.redacted(reason: .placeholder)` or SkeletonView; placeholder rows match final row height (unverified, library docs).
- [ ] Skeleton versus content layout jump: capture screenshots every 100-200 ms during load on the throttled emulator and compare positions of the first row, header and bottom bar; any jump above a few dp/pt is a finding; text scale 200% and RTL also checked.
- [ ] Image placeholders: Flutter `cached_network_image` `placeholder`/`progressIndicatorBuilder`/`errorWidget`/`fadeInDuration`, blurhash packages; RN FastImage `onLoadStart/onLoad/onError`; Android Coil/Glide `placeholder`, `error`, `crossfade`; iOS Kingfisher/SDWebImage placeholder and `transition`; slow image with a 5 s delay shows placeholder, failed image shows error image and a retry path, row height is stable (unverified per library).
- [ ] Video and buffering: ExoPlayer/Media3 buffering state, Flutter `video_player` `value.isBuffering`, AVPlayer `timeControlStatus` waiting state (unverified API names); spinner appears only after a short stall threshold, stays out of the way of controls, recovers on resume, and a dead stream shows an error with retry; poster frame shown before first frame.
Part M-C: app moments that load
- [ ] Splash to first content: Android 12+ SplashScreen API (`setKeepOnScreenCondition` must not hold the splash forever), iOS launch screen, Flutter/RN native splash handover; no white or black flash and no double splash; time to first content recorded with `adb shell am start -S -W <pkg>/<activity>` and `reportFullyDrawn()` (unverified details; see 103).
- [ ] Cold start loading: first launch with an empty cache and a slow network shows the app shell plus skeleton quickly; token refresh, remote config and feature flags fetched with a timeout so the app opens in degraded mode instead of an infinite splash.
- [ ] App resume loading: return after 1 minute and after 30+ minutes; content refreshes without a full-screen blocking loader, shows a subtle updating cue, handles an expired token (re-login or silent refresh) and offline resume.
- [ ] Push-open loading: tap a notification with the app killed, backgrounded and foreground; target screen shows skeleton then content, auth gate and deep link parameters are handled, a failed fetch shows an error with retry and a way back (see 83, 82).
- [ ] Permission-prompt loading: location/camera/notification prompt appears while data loads; loading continues behind the dialog; deny and "don't ask again" end the spinner with an explanation and a settings shortcut (see 75).
- [ ] Interruptions during loading: rotate, background and return, incoming call, lock screen, low battery warning, process kill; the load resumes or restarts cleanly with no duplicate request side effects (see 76, 77).
- [ ] Timeouts and retry: set and test connect/read/write timeouts (Dio `connectTimeout`/`receiveTimeout`/`sendTimeout`, OkHttp `connectTimeout`/`readTimeout`/`callTimeout`, `URLSessionConfiguration.timeoutIntervalForRequest`, RN fetch has no built-in timeout so an `AbortController` timer is required (unverified)); defaults differ per client (unverified), so confirm numbers in code; automatic retry only for idempotent reads, with backoff and `Retry-After`; manual Retry never duplicates a write (see 95, 97).
- [ ] Cancellation: leaving a screen cancels its requests (Dio `CancelToken`, `AbortController`, OkHttp `Call.cancel()`, Kotlin coroutine cancellation, Swift `Task`/`URLSessionTask.cancel()`); no callback touches a disposed screen (Flutter "setState after dispose", RN unmounted warning, Android crash on null binding).
- [ ] Optimistic updates under slow network: action shows at once, then reconciles; failure rolls back with a message; a second action while pending is queued or blocked; no phantom item after retry.
- [ ] Reduced motion: Android Remove animations or `adb shell settings put global animator_duration_scale 0` (own emulator), iOS Reduce Motion, Flutter `MediaQuery.disableAnimations`, RN `AccessibilityInfo.isReduceMotionEnabled()`; shimmer stops or becomes static while a text or spinner cue remains.
- [ ] TalkBack and VoiceOver during loading: skeleton blocks hidden from the accessibility tree (Flutter `ExcludeSemantics`, RN `importantForAccessibility="no-hide-descendants"`/`accessibilityElementsHidden`, Android `importantForAccessibility=no`, iOS `isAccessibilityElement = false`); one announcement "Loading" and one "Loaded"/error via live region or announcement APIs (Flutter `Semantics(liveRegion: true)`, RN `accessibilityLiveRegion="polite"` and `AccessibilityInfo.announceForAccessibility`, iOS `UIAccessibility.post(notification: .announcement, ...)`) (unverified API details); busy state exposed where available (`accessibilityState={{busy: true}}`); focus not lost when content replaces the skeleton. Needs a human or a device with the screen reader on for final judgement.
- [ ] Offline banner and cached screens while loading: offline detection (connectivity plugin or NetInfo) can be wrong (connected but no internet): a real request failure also shows the offline/error state.
**Tools/commands**: `adb -s <serial> emu network speed|delay|status` [V emulator console page]; `emulator -avd <name> -netspeed <v> -netdelay <v>` [V existing Part A]; `adb shell svc data|wifi`; mitmproxy/mitmdump with addon, Charles, Proxyman; Mockoon/WireMock/MSW; Flutter `flutter test`, `integration_test`, golden tests; Jest, React Native Testing Library, Detox, Maestro; Android Studio Network Inspector; Xcode Instruments Network; Network Link Conditioner and Xcode Device Conditions (human, owner-approved).
**Pass criteria and thresholds**: On EDGE-like and 3G-like profiles every data screen shows a skeleton or equivalent within the project target (recommendation: first visual response under about 300 ms of navigation), never a blank frame; timeouts end with error plus Retry; layout shift from skeleton to content is negligible; cancel and retry work; reduced motion honoured; screen reader hears loading once; the emulator and proxy are restored.
**Safety**: Throttling and failure injection only on the agent's own emulator/simulator and local proxy against staging or local backends; Network Link Conditioner, Device Conditions, device Developer settings and any real device or the owner's Wi-Fi/network only with explicit approval; never production traffic; mask tokens in captures; remove proxy settings and CA certificates afterwards; restore network speed/delay, animator scales and settings; precedence line of SKILL.md section 0 applies.

### 180.W Web loading-state simulation (additions)
**Checks**
- [ ] Playwright route delay and failure patterns are available on the project's version: `page.route` with `await new Promise(r => setTimeout(r, N))` then `route.continue()`, `route.fulfill`, `route.abort` [V https://playwright.dev/docs/network]; add a helper per project so every test can inject delay, 500, 429, abort and invalid JSON.
- [ ] CDP network emulation (Chromium only): `const client = await context.newCDPSession(page); await client.send('Network.emulateNetworkConditions', {offline:false, latency:400, downloadThroughput:50*1024, uploadThroughput:20*1024})` (the CDP session pattern is documented [V https://playwright.dev/docs/api/class-cdpsession]; the exact parameter names and units are unverified, check the DevTools Protocol viewer); reset after the test.
- [ ] CPU throttle via CDP `Emulation.setCPUThrottlingRate` with `{rate: 4}` (unverified) or DevTools Performance panel; record rate with the result; use together with network throttle for a slow-phone proxy.
- [ ] SSR streaming and Suspense: with `curl -N <url>` or the Network panel check that the shell and fallback arrive first and slow parts stream later; the `<Suspense>` fallback is part of the static shell while the async part streams [V https://nextjs.org/docs/app/getting-started/caching]; a slow component does not block the whole page.
- [ ] Next.js `loading.tsx` (route-level fallback), `error.tsx` and `not-found.tsx` exist per data segment; navigation shows the fallback at once on a slow API, and the fallback matches the final layout (unverified file-convention details per version).
- [ ] Hydration mismatch and flashes: console shows no "Hydration failed" or text mismatch warnings; theme, locale and logged-in state do not flash the wrong version before hydration (inline script or cookie-based theme); `suppressHydrationWarning` is not hiding real bugs.
- [ ] CLS measurement during load: `PerformanceObserver({type:'layout-shift', buffered:true})` summing entries without recent input, or the `web-vitals` library `onCLS`, run under throttle; fonts (`font-display`, size-adjust), images (width/height) and late banners checked; threshold 0.1 at p75 [V https://web.dev/articles/vitals].
- [ ] Stale-while-loading on filter or page change: `useTransition`/`useDeferredValue`, TanStack `placeholderData`, or SWR `keepPreviousData` keep old results visible and dimmed instead of flashing a skeleton for every keystroke (unverified, React/library docs).
- [ ] Minimum-visible-time helper for skeletons (no flash under about 300 ms) is implemented once and reused; check with a 100 ms route delay and a 3 s delay.
- [ ] Network Information API and `Save-Data` header: reduced-data experience works when present (unverified; Chromium only), not required for correctness.
- [ ] Lighthouse throttling modes: simulated (default) vs DevTools applied throttling give different numbers; report which was used (unverified flags: `--throttling-method`).
- [ ] Error boundaries and chunk-load errors under a failed or slow chunk request show a retry, not a white screen (extends the lazy-route check).
**Tools/commands**: Playwright `page.route`, `context.newCDPSession`, `page.emulateMedia`, `page.clock` (unverified per version); `curl -N`; DevTools Network/Performance; web-vitals; Lighthouse.
**Pass criteria and thresholds**: No blank page, no flash of wrong state, CLS <= 0.1 during load, streamed fallbacks match final layout, slow section never blocks the rest.
**Safety**: Own browser context and local proxy against staging or local only; reset throttling after each test; never throttle or reroute the user's browser profile or network; precedence line of SKILL.md section 0 applies.

## 181 Perceived performance and smoothness under real conditions
**Platform coverage:** web = this section + 181.W; mobile apps = 181.M; Flutter = 181.M (Flutter group); React Native = 181.M (React Native group); native Android = 181.M (Native Android group); native iOS = 181.M (Native iOS group); device conditions = 181.M (Cross-cutting group). Load the sub-sections that match the stack profile.
**Goal**: End-to-end smoothness: frames stay within budget, interactions respond quickly, and the app feels fast on target low-end devices, slow networks and low-power states, not only on the developer's flagship phone. Deepens 102-106 and ties them to loading (180), lists (179), caches (178), memory (79), battery/thermal (78) and web vitals (19).
**Preconditions**: Release or profile build (never debug); real device for any number you report (ideally the slowest supported device, and a 90/120 Hz device); stable thermal state, fixed brightness; staging data with realistic volume; web: production-like build; agent knows its own limits (see feasibility).
**Checks**
Part A: frame budget, definitions and honest measurement
- [ ] Frame budget: 60 Hz = 16.7 ms per frame, 90 Hz = 11.1 ms, 120 Hz = 8.3 ms (1000 / Hz; derived, Flutter docs state about 16 ms for 60 fps [V https://docs.flutter.dev/perf/ui-performance]); record the device's refresh rate for every measurement.
- [ ] Jank definitions written into the report: Android slow frame > 16 ms and frozen frame > 700 ms (see 102); Flutter red frame in DevTools = missed budget on UI or raster thread [V Flutter docs above]; Chrome long task = over 50 ms, over-budget part shaded red [V https://developer.chrome.com/docs/devtools/performance/reference]; iOS hitch = frame displayed late (Instruments Animation Hitches) (unverified details).
- [ ] Measure p50, p90, p95 and p99 frame time (not only average FPS) and the share of janky and frozen frames per interaction; report the iteration count (at least 5 runs, Macrobenchmark default pattern uses 5) [V https://developer.android.com/topic/performance/benchmarking/macrobenchmark-overview].
- [ ] Thresholds are labelled as recommendations (inferred, not standards): janky frames <= 5% per interaction, p95 frame time within budget on the target low-end device, no frozen frame, no single frame > 2x budget on first run; project NFR overrides.
- [ ] Honesty rule in every result: emulator/simulator, headless browser and cloud VM numbers are not real-device numbers (software GPU, host CPU); Macrobenchmark itself errors or discourages emulators [V Macrobenchmark page]; Flutter says profile mode and perf debugging must be on a physical device [V Flutter docs]; label such results "Inferred, relative only" and never write pass/fail against absolute thresholds from them.
- [ ] Flutter: `flutter run --profile` on a physical device, never debug; DevTools Performance view (UI vs raster thread), Performance Overlay with `P`, check `saveLayer`, shader/first-run jank [V Flutter docs]; DevTools cannot attach to Flutter web in profile mode, use Chrome DevTools there [V Flutter docs].
- [ ] Android: `dumpsys gfxinfo <pkg> framestats`, Macrobenchmark `FrameTimingMetric` (report `frameDurationCpuMs` and `frameOverrunMs` percentiles), `StartupTimingMetric`, Perfetto/System Tracing FrameTimeline, Android Studio Profiler (unverified Perfetto UI details).
- [ ] iOS: Instruments Core Animation, Animation Hitches and Time Profiler on a real device (unverified); MetricKit hang/hitch reports; needs a Mac and a human unless a hosted device is available.
- [ ] Web: Chrome DevTools Performance panel (Frames, long tasks, Layout Shift track), Lighthouse, field data via web-vitals; React Profiler for re-renders; Next.js hydration time and hydration mismatch warnings; Web Vitals "good" at the 75th percentile: LCP <= 2.5 s, INP <= 200 ms, CLS <= 0.1 [V https://web.dev/articles/vitals; INP bands https://web.dev/articles/inp].
Part B: interaction smoothness
- [ ] Scroll smoothness for long lists with images: fling and slow scroll for 10-30 s on a list of 1k+ items with pagination appends; no hitch when the next page arrives, no jump, images appear without stutter (see 105, 179).
- [ ] Animations and transitions: page transitions, hero animations, bottom sheets, dialogs, tab switching, drawer, accordion, carousels and Lottie/Rive run within budget; interruptible; duration norms (inferred 150-400 ms) (see 104).
- [ ] Keyboard open/close and resize: no frame drops or layout jump when the keyboard opens in forms, chat and search; inputs stay visible; no full-screen rebuild per keystroke.
- [ ] Screen transition and tab switching: tapping a tab or route responds visually within about 100 ms (recommendation) and does not rebuild the whole tree; tab state kept (`IndexedStack`/keepAlive) as designed.
- [ ] Startup to first interaction: cold start time to first frame (TTID) and to first usable interaction (TTFD/"fully drawn"); measured cold, warm, hot with `am start -S -W`, logcat `Displayed`, Macrobenchmark `StartupTimingMetric` (see 103); first tap after startup is not swallowed by late initialisation.
- [ ] Input responsiveness: tap-to-visual-feedback, typing latency, button press ripple, drag and gesture response; web INP while interacting (menus, filters, add-to-cart) [V INP bands].
- [ ] Rebuild storms: Flutter widget rebuild counts (DevTools "Track widget rebuilds", `const` constructors, narrow `setState`/provider/bloc scopes, `RepaintBoundary` where proper), React re-renders (React Profiler "why did this render", memo/selectors, context churn), Compose recomposition counts, SwiftUI body re-evaluation (unverified tooling names).
- [ ] Main-thread blocking: no long tasks > 50 ms on web [V Chrome docs]; Android no disk/network on main thread (StrictMode) and no ANR; Flutter no heavy sync work in `build`.
- [ ] Large JSON, image processing, encryption, sorting and diffing run off the UI thread: Dart `Isolate.run`/`compute`, web Web Workers, Android coroutines on `Dispatchers.Default`, iOS background queues; verify with a 5-10 MB payload that the UI keeps animating while parsing (unverified API names per version).
- [ ] Image decode and size: images downscaled to display size (`cacheWidth`/`cacheHeight`, responsive `srcset`, WebP/AVIF), thumbnails for lists, no 4000 px photo decoded for a 80 px avatar, decode not on the UI thread, memory per image bounded.
- [ ] Web hydration and bundle: hydration does not freeze input, bundle split and lazy routes, third-party scripts deferred, fonts with `font-display`, no layout shift from late fonts or ads.
Part C: stress conditions
- [ ] Low-end device test: the slowest supported real device (for example 2-3 GB RAM Android Go class) for the top 5 journeys; compare with a mid-range and a flagship.
- [ ] CPU throttle for web: Chrome DevTools CPU throttling at 4x and 6x slowdown for LCP/INP checks (relative to the host, only a proxy for phones) [V Chrome docs for the panel; 4x/6x are common choices (unverified on that page)].
- [ ] Network under load: run the same interaction on throttled network (see 180) so loading, caching and rendering interact; skeleton animation and spinners must not become the jank source.
- [ ] Memory pressure: long session, large lists, many images; memory plateaus, no GC storms, no OOM kill; `onTrimMemory`/low-memory warnings handled; background app returns without reload loops (see 79, 77).
- [ ] Battery saver / Low Power Mode: animations may be reduced by the OS; app remains usable, no timing-dependent bug, no excess work in the background (see 78).
- [ ] Thermal throttling: after 5-10 min of heavy use (maps, camera, video) frame times degrade gracefully; compare cold-device vs hot-device runs; do not claim a thermal result from an emulator.
- [ ] 90/120 Hz displays: animations scale by time not frame count, no judder from frame pacing, budget halves; test with refresh rate pinned and in adaptive mode (see 102).
- [ ] Background work during interaction: sync, uploads, analytics batching and push handling do not cause visible hitches while scrolling.
- [ ] First-run vs steady-state: first run after install (shader/JIT compile, cache cold) vs second run; both recorded (see 106).
- [ ] Regression gate: store p50/p95 frame time, startup time, INP and bundle size per release; fail the check when a metric worsens by more than the agreed margin (recommendation: > 10%); compare same device and same build mode.
- [ ] Pull-to-refresh and refresh indicators stay smooth (no frame drop while the indicator animates and new data renders), and the list does not jump when refreshed content replaces old.
Part D: reporting
- [ ] Each result lists device model, OS, refresh rate, build mode (profile/release), network profile, CPU throttle, data volume, iteration count and tool; results without these are marked Inferred.
- [ ] Separate "measured on real device" from "estimated from emulator/headless/static review"; never mix them in one pass/fail number.
- [ ] Root-cause pointer for each failing metric (rebuilds, saveLayer, decode, long task, main-thread I/O, GC) with the trace or screenshot as evidence.
- [ ] Subjective feel (perceived smoothness, easing, polish) goes to a human reviewer with screen recordings; the agent records and flags, not judges.
**Tools/commands**: `flutter run --profile` + DevTools Performance and Memory, Performance Overlay `P` [V https://docs.flutter.dev/perf/ui-performance]; Macrobenchmark `FrameTimingMetric`/`StartupTimingMetric` [V https://developer.android.com/topic/performance/benchmarking/macrobenchmark-overview]; `adb -s <serial> shell dumpsys gfxinfo <pkg> reset` / `framestats`; `adb shell am start -S -W`; Perfetto (unverified); Xcode Instruments (unverified); Chrome DevTools Performance with CPU and network throttle [V https://developer.chrome.com/docs/devtools/performance/reference]; Lighthouse CLI (`npx lighthouse <url> --preset=perf --throttling-method=simulate` (unverified flags)); web-vitals library; React DevTools Profiler; Playwright tracing (`context.tracing`) and `page.evaluate` with PerformanceObserver (`longtask`, `layout-shift`, `event`) (unverified); Android Studio Profiler.
**Pass criteria and thresholds**: On the target low-end real device: janky frames <= 5% per core interaction, p95 frame time within the refresh budget, no frozen frames (> 700 ms), cold start under Play cutoffs (see 103); web at 75th percentile LCP <= 2.5 s, INP <= 200 ms, CLS <= 0.1 [V web.dev]; no long task > 200 ms in core flows (recommendation (inferred)); heavy parsing off the UI thread; memory flat. All figures except the web.dev vitals and Android/Flutter definitions are recommendations.
**Typical bugs found**: Whole screen rebuilds on every keystroke; JSON of several MB parsed on the main isolate freezing the UI; full-size images decoded in lists; hero animation drops frames; keyboard opening causes layout thrash; tab switch rebuilds and refetches; hydration blocks input for seconds; third-party script long tasks; scroll hitch when the next page appends; works at 60 Hz but judders at 120 Hz; smooth on flagship, unusable on low-end; memory growth leading to kills.
**Severity guide**: High = frozen frames or visible stutter in a core flow on a supported device, UI blocked for > 1 s, INP "poor" (> 500 ms) on core interaction [V web.dev INP bands]; Medium = jank on low-end only, first-run hitch, regressions above the agreed margin; Low = rare minor hitch, polish.
**AI agent feasibility and limits**: P overall. F for scripting Macrobenchmark, `gfxinfo`, `am start -S -W`, Lighthouse and Playwright tracing and for parsing the results; real-device frame numbers need a connected physical device (otherwise the agent can only do static review of rebuilds, main-thread work and image sizes, and must label results Inferred); emulator, simulator, headless Chrome and CI VM numbers are relative and not valid against absolute thresholds; thermal, battery-saver, 120 Hz feel and iOS Instruments need a human or a hosted real device.
**Safety**: Own or test devices only, release or profile builds of the project under test; do not run Macrobenchmark or load tools against production; throttle only the agent's own browser or emulator, never the user's devices or network; restore animator scales, refresh-rate and battery-saver settings after tests; no destructive actions during runs; precedence line of SKILL.md section 0 applies.

### 181.M Mobile smoothness (Flutter, React Native, native Android, native iOS, device conditions)
**Use with** the 181 body above (budgets, honest measurement, reporting). All numbers on a real device in profile or release mode; emulator/simulator numbers are relative only and labelled Inferred.
**Checks**
Flutter
- [ ] Measure with `flutter run --profile -d <real device>` only (never debug, never emulator for numbers); open DevTools Performance (UI and raster threads, frame chart, jank in red) and CPU Profiler; DevTools cannot attach to Flutter web in profile mode [V https://docs.flutter.dev/perf/ui-performance].
- [ ] Scripted frame metrics: `integration_test` with `binding.traceAction(() async {...}, reportKey: 'scrolling_timeline')`, a `test_driver` using `driver.TimelineSummary.summarize(...)` and `writeTimelineToFile(..., includeSummary: true)`; run `flutter drive --driver=test_driver/perf_driver.dart --target=integration_test/scrolling_test.dart --profile --no-dds` (add `--no-dds` on a phone); outputs `*.timeline_summary.json` (frame counts, average and worst build/raster times, missed budget count) and a `*.timeline.json` openable at `chrome://tracing` [V https://docs.flutter.dev/cookbook/testing/integration/profiling].
- [ ] Run the scripted scroll at least 5 times, report p50/p90/p99 and missed-frame share; compare against the previous release on the same device and build mode (regression gate, 10% margin recommendation).
- [ ] Startup: `flutter run --trace-startup --profile` and read the startup timing JSON written under `build/` (field names such as time to first frame: unverified); compare cold, warm and hot; first-frame time on the low-end device against the project target (see 103).
- [ ] Impeller vs Skia: record which renderer the build uses (default differs by platform and Flutter version: unverified; check docs for the project's version), then compare a build with the other renderer (`--enable-impeller` / `--no-enable-impeller`, flag availability unverified); focus on first-run animation and shader compile hitches; test first run after install against second run (see 106).
- [ ] Shader jank: first time a complex animation, page transition, gradient or `BackdropFilter` plays after install, frame times are within budget; if not, record the trace and the renderer (older Skia builds needed shader warm-up (unverified)).
- [ ] `RepaintBoundary`: placed around frequently animating subtrees and large static backgrounds, checked with DevTools "Highlight repaints" (unverified menu name) rather than sprinkled everywhere; `saveLayer` sources (`Opacity`, `ClipRRect`, `ShaderMask`, `BackdropFilter`) per list item are flagged.
- [ ] `const` constructors and narrow rebuild scope: `prefer_const_constructors` lint clean, `setState` in the smallest widget, `Consumer`/`select`/`BlocSelector` instead of rebuilding the page, "Track widget rebuilds" counts per interaction (unverified menu name); a keystroke or animation tick rebuilds only the field or the animated widget.
- [ ] Lists: `ListView.builder` with `itemExtent`/`prototypeItem` where heights are fixed, `cacheExtent` sensible, `cacheWidth` on images (see 179.M); no `shrinkWrap` on long lists.
- [ ] Isolates: JSON of several MB, sorting, crypto and image work run in `Isolate.run`/`compute`, not in `build` or a main-isolate `await` chain; verify the UI keeps animating while parsing a 5-10 MB fixture (unverified API versions).
- [ ] Animations use `AnimationController` with `vsync`, `AnimatedBuilder` with the `child` parameter, implicit animations for simple cases; no animation left running offscreen (`TickerMode`), no `Timer.periodic` rebuilding the tree.
- [ ] Keyboard, text input and tab switch: no frame drops when the keyboard opens; `IndexedStack`/keep-alive tabs do not rebuild all tabs on every switch.
React Native
- [ ] Release or profile-like build only: dev mode (`dev=true`) heavily hurts JS performance, so debug numbers are invalid; remove `console.*` in production bundles (for example Babel `transform-remove-console`) [V https://reactnative.dev/docs/performance].
- [ ] Two frame rates: open Dev Menu > Show Perf Monitor and record JS frame rate and UI frame rate separately; JS thread drops freeze JS-driven animations while native scrolling and native-stack transitions can continue [V https://reactnative.dev/docs/performance]; report both numbers.
- [ ] Hermes: confirm the engine in use (`global.HermesInternal` is defined when Hermes runs (unverified)); take a Hermes sampling profile (Dev Menu or `npx react-native profile-hermes` (unverified)) during a heavy interaction and read it in Chrome DevTools or the React Native DevTools profiler; Flipper's current status depends on the RN version (unverified), so use the tool the project's version ships.
- [ ] React Profiler (React DevTools): commit count and "why did this render" for the list screen and form screen; `React.memo`, stable callbacks, selectors for Redux/Zustand, context split so one value change does not re-render the tree; inline object/function props in list rows flagged.
- [ ] Reanimated/worklets: animations and gestures run on the UI thread (`useAnimatedStyle`, `withTiming`, gesture handler worklets) so they stay smooth while the JS thread is busy; test by blocking JS for 500 ms (busy loop in a debug-only button) during an animation; `Animated` with `useNativeDriver: true` where possible (unverified for each prop).
- [ ] Lists: FlatList tuning props measured on the low-end device [V defaults at https://reactnative.dev/docs/optimizing-flatlist-configuration]; FlashList versus FlatList comparison on the same data (unverified claims need measurement); `getItemLayout`, memoised rows, image sizes.
- [ ] Long JS tasks: large `JSON.parse`, sorting, crypto in JS block touches; move to native modules, background work or smaller chunks; `InteractionManager.runAfterInteractions` for post-transition work (unverified).
- [ ] New Architecture (Fabric/TurboModules) on or off recorded; compare startup and scroll on both when the project is migrating (unverified).
- [ ] Android native layer of an RN app still measured with `adb shell dumpsys gfxinfo <pkg> framestats` and Perfetto; iOS with Instruments; RN is not exempt from native checks below.
Native Android
- [ ] Macrobenchmark module: `FrameTimingMetric` for scroll/animation, `StartupTimingMetric` for cold/warm/hot start, `TraceSectionMetric` for custom sections; `iterations = 5` or more; `CompilationMode` set deliberately (default installs a Baseline Profile on Android 7+; `None` and `Full` for comparison); emulator and low-battery devices are discouraged or rejected by the tool [V https://developer.android.com/topic/performance/benchmarking/macrobenchmark-overview].
- [ ] Perfetto / System Tracing: record a trace of the janky interaction, open in the Perfetto UI, inspect the FrameTimeline track for slow and frozen frames and the main/RenderThread slices [V FrameTimeline mention https://developer.android.com/topic/performance/vitals/render; UI steps unverified].
- [ ] `adb shell dumpsys gfxinfo <pkg> reset`, perform the action, then `adb shell dumpsys gfxinfo <pkg> framestats` and compute janky percentage and percentiles from the frame rows (command from existing 181; column layout unverified); slow frame = over 16 ms at 60 Hz, 11 ms at 90 Hz, 8 ms at 120 Hz; frozen = over 700 ms [V render vitals page].
- [ ] JankStats in debug/internal builds: `JankStats.createAndTrack(window, listener)` from `androidx.metrics:metrics-performance`, read `FrameData.isJank` and `frameDurationUiNanos`, add UI state (screen name) via `PerformanceMetricsState`; listener runs on the FrameMetrics thread, so return quickly and copy the reused `FrameData` [V https://developer.android.com/topic/performance/jankstats].
- [ ] StrictMode in debug builds (`detectDiskReads`, `detectDiskWrites`, `detectNetwork`, `penaltyLog`) shows no violations on the main thread during startup and scrolling (unverified API details); ANR traces and Play Console vitals (frozen frames, ANR rate) reviewed when the app is live (see 80).
- [ ] Compose: recomposition counts in Layout Inspector, stable parameters, `remember`/`derivedStateOf`, `LazyColumn` keys, release build with R8 and Baseline Profile (debug Compose is much slower) (unverified tooling details).
- [ ] Low-end Android Go-class device (2 GB RAM or less (unverified definition)): top 5 journeys, startup, list scroll, image-heavy screens; compare mid-range and flagship; check `adb shell getprop ro.config.low_ram` on the device (unverified).
- [ ] Battery saver and thermal: `adb shell settings put global low_power 1` (unverified) on an approved test device or the emulator, restore with `0`; thermal states via `adb shell cmd thermalservice override-status <0-6>` and `adb shell cmd thermalservice reset` on an emulator (unverified); animations and background work degrade gracefully.
- [ ] 90/120 Hz: see current mode with `adb shell dumpsys display` (unverified fields), pin and unpin refresh rate in Developer options where the device offers it; animations are time-based; budget 11.1 ms / 8.3 ms [V render vitals page numbers].
- [ ] Memory pressure: `adb shell am send-trim-memory <pkg> RUNNING_CRITICAL` (unverified) and `onTrimMemory` handling; `adb shell dumpsys meminfo <pkg>` before and after a long session; app returns from background without a reload loop.
Native iOS
- [ ] Instruments: Animation Hitches template and Time Profiler on a real device with a Release-like configuration; hitch time ratio is the headline number (Apple's published bands are commonly quoted as under 5 ms/s good, over 10 ms/s critical: unverified, confirm in Apple docs); record device, iOS version, display refresh rate.
- [ ] MetricKit (`MXMetricManager` subscriber): collect `MXAnimationMetric` (scroll hitch ratio), `MXAppLaunchMetric`, hang diagnostics from TestFlight/internal builds; payload delivery timing is OS-controlled and not instant (unverified); Xcode Organizer > Metrics shows launch, hangs and hitches for released builds (unverified).
- [ ] XCTest performance tests: `measure(metrics: [XCTOSSignpostMetric.applicationLaunch, XCTClockMetric(), XCTCPUMetric(), XCTMemoryMetric()])` and scroll metric where available (unverified names); baselines stored per device; run on a real device.
- [ ] ProMotion: custom animations and `CADisplayLink` need `CADisableMinimumFrameDurationOnPhone` and `preferredFrameRateRange` to run above 60 Hz on iPhone (unverified); Low Power Mode may cap the rate (unverified); test both.
- [ ] SwiftUI/UIKit: no heavy work on the main thread (Main Thread Checker, Time Profiler), image decode off main (`preparingForDisplay()` (unverified)), `LazyVStack`/diffable data source for long lists, `Self._printChanges()` to find extra body evaluations (unverified).
- [ ] Thermal and memory: Xcode Device Conditions thermal state (Fair/Serious/Critical) on an approved attached device (unverified), Simulator Debug > Simulate Memory Warning for `didReceiveMemoryWarning` handling (unverified); simulator frame times are never valid numbers.
Cross-cutting
- [ ] Every mobile result states device model, OS, refresh rate, build mode, renderer/engine (Impeller/Skia, Hermes, ART), battery state, thermal state, network profile and iteration count; otherwise mark Inferred (see Part D above).
- [ ] Separate lab metric from field metric: Play Console vitals, Firebase Performance, Xcode Organizer/MetricKit show real users; lab runs explain them.
- [ ] Regression gate per release: p50/p95 frame time, janky frame share, cold start, memory after the scroll script; same device and build mode; fail above the agreed margin.
**Tools/commands**: Flutter DevTools, `flutter run --profile`, `flutter drive ... --profile --no-dds`, `flutter run --trace-startup --profile`; RN Perf Monitor, React DevTools, Hermes profiler; Android Macrobenchmark, Perfetto, `dumpsys gfxinfo`, JankStats, StrictMode, Android Studio Profiler; Xcode Instruments (Animation Hitches, Time Profiler, Allocations), MetricKit, XCTest metrics, Organizer.
**Pass criteria and thresholds**: On the target low-end real device and a 90/120 Hz device, in profile/release mode: janky frames <= 5% per core interaction (recommendation), p95 frame time within the refresh budget, no frozen frame (> 700 ms), no page-append hitch, startup within the intake target, memory flat; JS and UI frame rates both reported for React Native; results labelled real-device vs Inferred.
**Safety**: Own or test devices and the agent's own emulator only; battery saver, thermal override, refresh rate, trim-memory and developer settings changed only on the emulator or on a test device the owner approved, and restored afterwards; release/profile builds of the project under test; no benchmark or load against production; never change the owner's personal device settings or network; precedence line of SKILL.md section 0 applies.

### 181.W Web smoothness (additions)
**Checks**
- [ ] Chrome DevTools Performance panel recording of one interaction: Main thread flame chart, Frames, Interactions and Layout Shift tracks; long tasks (over 50 ms) marked red [V https://developer.chrome.com/docs/devtools/performance/reference]; save the trace with the result.
- [ ] INP with attribution: web-vitals `onINP` (attribution build) logs the slow interaction, its target element and phases (input delay, processing, presentation delay); p75 <= 200 ms good, > 500 ms poor [V https://web.dev/articles/inp].
- [ ] Long Animation Frames (LoAF): `PerformanceObserver` with `type: 'long-animation-frame'` lists frames over 50 ms with script attribution (Chromium only; details unverified) [V title-level https://developer.chrome.com/docs/web-platform/long-animation-frames]; use it to find the script that blocks a frame.
- [ ] Layout thrash: no loop that reads layout (`offsetHeight`, `getBoundingClientRect`) then writes styles; Performance panel shows no repeated "Forced reflow" purple blocks in scroll or resize handlers (unverified label).
- [ ] Event listeners: `touchstart`/`wheel`/`scroll` listeners on the main path use `{ passive: true }` unless they call `preventDefault`; scroll handlers throttled or replaced with IntersectionObserver/CSS (`scroll-snap`, `position: sticky`).
- [ ] Rendering hints: `content-visibility: auto` with `contain-intrinsic-size` on long off-screen sections (check no scroll-height jump), `will-change` only on elements that animate, animations on `transform`/`opacity` (compositor) rather than `top/left/width` (unverified browser details).
- [ ] Images: `decoding="async"`, `loading="lazy"` below the fold, `fetchpriority="high"` for the LCP image, correct `srcset`/`sizes`, no huge image decoded for a thumbnail; decode cost visible in the trace.
- [ ] Fonts: `font-display: swap` or `optional`, preload of the critical font, `size-adjust`/fallback metrics so the swap does not shift layout (CLS) [V CLS good <= 0.1 https://web.dev/articles/vitals].
- [ ] Hydration cost: Performance trace shows hydration task length; input during hydration is not lost; React Profiler commit times for the first interaction; selective hydration/Suspense and code splitting reduce it; third-party scripts deferred (`async`/`defer`, or loaded after interaction).
- [ ] Chunk splitting and bundle: route-level `import()`, no giant vendor chunk on first load; main-thread script evaluation time per bundle from the trace.
- [ ] Scheduling: heavy work split with `scheduler.yield()`/`setTimeout`/`requestIdleCallback` or moved to a Web Worker; `startTransition`/`useDeferredValue` for expensive renders (unverified browser support for `scheduler.yield`).
- [ ] Lighthouse CPU throttle: Lighthouse simulates mobile conditions with CPU slowdown (commonly 4x) and a throttled network; record `--throttling-method` and CPU multiplier flags used (unverified flag names); DevTools 4x/6x CPU throttle is relative to the host machine, a proxy for phones only [V Chrome panel reference above].
- [ ] Playwright tracing: `context.tracing.start({screenshots:true, snapshots:true})` and `browser.startTracing(page, {path})` (Chromium) for a performance trace (unverified method availability per version); `page.evaluate` PerformanceObserver for `longtask`, `layout-shift`, `event`.
- [ ] Scroll and animation smoothness in the browser: frames per second during a 10 s scroll on a throttled profile, no sticky/fixed element repaint storm; compare reduced-motion setting.
**Tools/commands**: Chrome DevTools Performance and Performance Monitor; Lighthouse CLI; web-vitals; React Profiler; Playwright tracing; Chrome Tracing; WebPageTest on staging (unverified).
**Pass criteria and thresholds**: At p75 LCP <= 2.5 s, INP <= 200 ms, CLS <= 0.1 [V https://web.dev/articles/vitals]; no long task > 200 ms in core flows (recommendation); no forced-reflow loops; hydration does not drop input.
**Safety**: Own browser context against staging or local; throttle only the agent's own browser; no load tools against production; precedence line of SKILL.md section 0 applies.
