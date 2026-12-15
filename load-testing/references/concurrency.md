# Concurrency and race conditions

Taken from `abould-autotest` (type 98). Use when many users hit the same record, stock or balance.
Set `"allow_writes": true` only on a staging build with throwaway data.

## 98 Concurrency/race
**Goal**: simultaneous operations produce consistent results.
**Preconditions**: staging; two or more clients/sessions.
**Checks**
- [ ] Two users edit the same record; last-write-wins vs conflict detection (ETag/version).
- [ ] N parallel requests to buy the last item/redeem one coupon/withdraw balance: exactly one succeeds.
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
