import http from 'k6/http';
import { check, sleep, fail } from 'k6';

if (__ENV.CONFIRM_AUTHORIZED !== 'yes') {
  throw new Error('Set -e CONFIRM_AUTHORIZED=yes only if you have permission to load test this target.');
}

const fill = (s) => s.replace(/\$\{(\w+)\}/g, (_, n) => {
  if (__ENV[n] === undefined) throw new Error(`Environment variable ${n} is not set`);
  // escape so the value stays valid inside a JSON string
  return JSON.stringify(__ENV[n]).slice(1, -1);
});
const cfg = JSON.parse(fill(open(__ENV.CONFIG || './config.json')));

if (!['local', 'staging', 'test', 'qa'].includes(cfg.environment)) {
  throw new Error('Set "environment" to local, staging, test or qa. Load tests on production or unknown environments are not allowed.');
}

const SAFE = ['GET', 'HEAD', 'OPTIONS'];
for (const r of cfg.requests) {
  if (!SAFE.includes((r.method || 'GET').toUpperCase()) && cfg.allow_writes !== true) {
    throw new Error(`Request "${r.name}" changes data. Set "allow_writes": true to permit it.`);
  }
}

const profile = __ENV.PROFILE || 'smoke';
const target = cfg.target_vus || 10;
const max = cfg.max_vus || target;
const cap = (n) => Math.min(Math.ceil(n), max);
const stage = (duration, users) => ({ duration, target: cap(users) });
const profiles = {
  smoke: [stage('10s', 1), stage('50s', 1)],
  load: [stage('2m', target), stage('10m', target), stage('1m', 0)],
  stress: [stage('2m', target), stage('5m', target), stage('2m', target * 1.5), stage('5m', target * 1.5),
    stage('2m', target * 2), stage('5m', target * 2), stage('2m', target * 3), stage('5m', target * 3),
    stage('2m', target), stage('5m', target), stage('1m', 0)],
  spike: [stage('1m', target * 0.2), stage('10s', target * 5), stage('3m', target * 5),
    stage('10s', target * 0.2), stage('2m', target * 0.2), stage('10s', 0)],
  soak: [stage('5m', target), stage('4h', target), stage('5m', 0)],
  breakpoint: [stage('20m', max)],
};
if (!profiles[profile]) throw new Error(`Unknown PROFILE "${profile}"`);

const thresholds = {
  http_req_duration: [`p(95)<${cfg.p95_ms || 500}`],
  http_req_failed: [
    `rate<${cfg.error_rate ?? 0.01}`,
    { threshold: 'rate<0.10', abortOnFail: true, delayAbortEval: '30s' },
  ],
  checks: [`rate>${1 - (cfg.error_rate ?? 0.01)}`],
};
// per-request thresholds make k6 include a breakdown for each request
for (const r of cfg.requests) {
  thresholds[`http_req_duration{name:${r.name}}`] = [`p(95)<${cfg.p95_ms || 500}`];
  thresholds[`http_req_failed{name:${r.name}}`] = [`rate<${cfg.error_rate ?? 0.01}`];
}

if (profile === 'breakpoint') {
  thresholds.http_req_duration = [{ threshold: thresholds.http_req_duration[0], abortOnFail: true, delayAbortEval: '1m' }];
}

export const options = {
  scenarios: { main: { executor: 'ramping-vus', startVUs: 1, stages: profiles[profile], gracefulRampDown: '30s' } },
  thresholds,
  noCookiesReset: true,
  summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

// per virtual user
let token;
let csrf;

function login() {
  const l = cfg.login;
  const res = http.post(cfg.base_url + l.path, JSON.stringify(l.body), {
    headers: { 'Content-Type': 'application/json' }, tags: { name: 'login' },
  });
  let value;
  try { value = l.token_field.split('.').reduce((o, k) => o[k], res.json()); } catch (e) { value = undefined; }
  if (!value) { sleep(5); fail(`Login failed with status ${res.status}`); }
  return value;
}

export default function () {
  if (cfg.login && !token) token = login();
  if (cfg.sap_csrf_path && !csrf) {
    const res = http.get(cfg.base_url + cfg.sap_csrf_path, {
      headers: Object.assign({}, cfg.headers, { 'x-csrf-token': 'Fetch' }), tags: { name: 'csrf' },
    });
    csrf = res.headers['X-Csrf-Token'];
    if (!csrf) { sleep(5); fail(`No CSRF token, status ${res.status}`); }
  }

  for (const r of cfg.requests) {
    const method = (r.method || 'GET').toUpperCase();
    const headers = Object.assign({}, cfg.headers, r.headers);
    if (token) headers.Authorization = `Bearer ${token}`;
    if (csrf && !SAFE.includes(method)) headers['x-csrf-token'] = csrf;
    let body = r.body === undefined ? null : r.body;
    if (body !== null && typeof body !== 'string') {
      body = JSON.stringify(body);
      headers['Content-Type'] = headers['Content-Type'] || 'application/json';
    }
    const want = r.expect_status || 200;
    const res = http.request(method, cfg.base_url + r.path, body, {
      headers, tags: { name: r.name }, responseCallback: http.expectedStatuses(want),
    });
    const checks = { [`${r.name}: status ${want}`]: (x) => x.status === want };
    if (r.expect_text) checks[`${r.name}: has expected text`] = (x) => String(x.body).includes(r.expect_text);
    check(res, checks);
    // expired session: log in again next time
    if (res.status === 401) token = undefined;
    if (res.status === 403) csrf = undefined;
    sleep(cfg.think_time_s ?? 1);
  }
}

export function handleSummary(data) {
  data.run = { profile, base_url: cfg.base_url, max_vus_allowed: max, target_vus: target,
    planned_peak: Math.max(...profiles[profile].map((s) => s.target)),
    planned_seconds: profiles[profile].reduce((t, s) => t + parseInt(s.duration, 10) * { s: 1, m: 60, h: 3600 }[s.duration.slice(-1)], 0) };
  const out = __ENV.SUMMARY || 'summary.json';
  return { [out]: JSON.stringify(data, null, 2), stdout: `\nSummary written to ${out}\n` };
}
