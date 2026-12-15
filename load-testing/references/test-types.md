# Test types: goals, checks, pass limits

Taken from `abould-autotest` (reference 03, types 11-19). Read only the type you are running.
Type numbers not listed here (79, 83, 96 and so on) are in `abould-autotest`. Safety rules in SKILL.md come first.
Tags: [V] verified against the cited source, [K] standard practice to confirm on the project, "inferred" = assumed limit.

| Type | Script profile |
|---|---|
| 11 Benchmark | smoke, repeated 3+ times |
| 12 Load | load |
| 13 Stress | stress |
| 14 Spike | spike |
| 15 Soak | soak |
| 16 Scalability | load, repeated at 1, 2 and 4 instances |
| 17 Capacity | breakpoint |
| 18 Volume | load, after seeding large data |
| 19 Web performance | `scripts/browser_test.js` and Lighthouse |

## Measurement rules
- Use your own AVD or a named real device; always target with `adb -s <serial>`; never `adb kill-server`, never touch other emulators; never use `adb shell am kill-all` / `pm clear` on devices you do not own.
- Measure release-like builds (Android: release/benchmark build type, non-debuggable; Flutter: `--profile` for diagnosis and `--release` for final numbers; iOS: Release on a real device). Debug numbers are only valid for relative A/B and leak hunting.
- Repeat runs (min 5 for startup/frames, 3 for Lighthouse, report median and p90, never a single run). Record device model, OS, build id, network profile, charge state, thermal state.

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
**Safety**: staging only; notify the infra owner; start at 10% load and double; the script stops the run when errors pass 10%; never hit production, SMS/email/payment providers (mock or sandbox them).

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
