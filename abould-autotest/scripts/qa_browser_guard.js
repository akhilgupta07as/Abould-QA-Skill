/* qa_browser_guard.js - the browser-side equivalent of qa_http.py. Standard JavaScript, no dependencies.
 *
 * Use it where the only route to the target is a browser page (browser pane, Playwright context):
 *   1. Paste this file into the page (browser_evaluate / javascript tool), or load it in Playwright with
 *      context.addInitScript({path:'scripts/qa_browser_guard.js'}). Re-run it after every full navigation.
 *   2. Configure ONCE from qa/project.yaml (the lead copies the values; agents never edit them):
 *        window.QA_GUARD = {envClass:'E1', allowedHosts:['staging.example.com'], productionHosts:[],
 *                           fence:['/dev/','simulate','reset','/billing/dev'], allowedWrites:['POST /api/orders'],
 *                           agent:'tester-1', perSecond:2};
 *   3. Call the target ONLY with  await qaFetch(method, url, {body, headers, undo})  instead of fetch().
 *   4. Every attempt (allowed or blocked) is pushed to window.__qaLedger. At the end of each packet the agent
 *      reads JSON.stringify(window.__qaLedger) and the lead appends the rows to qa/ledger.jsonl (T10).
 * Policy (same order as qa_http.py): host allow-list (empty = refuse all) -> production hosts GET/HEAD only ->
 * fence list and risky words (dev|simulate|reset|trigger|cron|seed|debug|test) on E1-E3 -> E3 read only ->
 * E2 writes only if listed in allowedWrites -> every write needs an undo text on E1/E2 -> circuit breaker
 * (first 5xx or 429 pauses all calls to that host for 5 minutes) -> pacing. Redirects are not followed.
 * Limit: a script on the page can still call the real fetch. In Playwright also install the route guard
 * (require this file in Node and call qaRouteGuard(context, {allowedHosts, productionHosts})) so page traffic to non-allowed hosts is aborted. The agent must not bypass this file.
 */
(function (g) {
  var RISKY = /(^|[^a-z0-9])(dev|simulate|reset|trigger|cron|seed|debug|test)([^a-z0-9]|$)/i;
  var SAFE = ['GET', 'HEAD'];
  var realFetch = g.fetch ? g.fetch.bind(g) : null;
  g.__qaLedger = g.__qaLedger || [];
  var circuit = {}, last = {};
  function cfg() {
    var c = g.QA_GUARD || {};
    var cls = ['E0', 'E1', 'E2', 'E3'].indexOf(c.envClass) >= 0 ? c.envClass : 'E3'; // unknown = E3
    return { cls: cls, allowed: c.allowedHosts || [], prod: c.productionHosts || [], fence: (c.fence || []).map(function (x) { return String(x).toLowerCase(); }),
             writes: c.allowedWrites || [], agent: c.agent || 'agent', per: c.perSecond || 2 };
  }
  function hostMatch(h, list) {
    return list.some(function (p) { p = String(p).toLowerCase();
      if (p.indexOf('*.') === 0) return h.slice(-(p.length - 1)) === p.slice(1) || h === p.slice(2);
      return h === p || h.split(':')[0] === p; });
  }
  function rid() { return Math.random().toString(16).slice(2, 14); }
  function log(row) { g.__qaLedger.push(row); }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  g.qaFetch = async function (method, url, opt) {
    opt = opt || {};
    var c = cfg(), m = String(method).toUpperCase(), u = new URL(url, g.location ? g.location.href : undefined);
    var host = u.host.toLowerCase(), path = u.pathname + u.search;
    var row = { ts: new Date().toISOString(), agent: c.agent, request_id: rid(), method: m, url: u.origin + u.pathname, host: host,
                env_class: c.cls, undo: opt.undo || null, decision: 'allowed', reason: null, status: null, state_changing: SAFE.indexOf(m) < 0 };
    function refuse(why) { row.decision = 'blocked'; row.reason = why; log(row); throw new Error('BLOCKED by qa guard: ' + why); }
    if (!c.allowed.length) refuse('no allowedHosts configured (default deny)');
    if (!hostMatch(host, c.allowed)) refuse('host ' + host + ' is not allowed');
    var isProd = hostMatch(host, c.prod);
    if (isProd && SAFE.indexOf(m) < 0) refuse('production host is read only');
    var low = u.href.toLowerCase();
    if (c.fence.some(function (f) { return f && low.indexOf(f) >= 0; })) refuse('URL matches the fence list');
    if (c.cls !== 'E0' && RISKY.test(path)) refuse('path contains a risky word (dev, simulate, reset, trigger, cron, seed, debug, test)');
    if (SAFE.indexOf(m) < 0) {
      if (isProd || c.cls === 'E3') refuse('E3 is read only');
      if (c.cls === 'E2' && !c.writes.some(function (w) { var p = w.split(' '); return p[0].toUpperCase() === m && path.indexOf(p.slice(1).join(' ')) === 0; }))
        refuse(m + ' ' + path + ' is not on the allowed-writes list');
      if (c.cls !== 'E0' && !opt.undo) refuse('state-changing call needs an undo text (rule 16)');
    }
    if ((circuit[host] || 0) > Date.now()) refuse('circuit open after a 5xx/429 on ' + host);
    var wait = (last[host] || 0) + 1000 / c.per - Date.now(); if (wait > 0) await sleep(wait); last[host] = Date.now();
    var res = await realFetch(u.href, { method: m, headers: opt.headers || {}, body: opt.body, redirect: 'manual', credentials: 'same-origin' });
    row.status = res.status;
    if (res.status >= 500 || res.status === 429) circuit[host] = Date.now() + 300000;
    log(row);
    return res;
  };
  if (typeof module !== 'undefined') {
    module.exports.qaRouteGuard = async function (context, conf) { // Node/Playwright: abort every request to a non-allowed host
      var allowed = conf.allowedHosts || [];
      await context.route('**/*', function (route) {
        var h = new URL(route.request().url()).host.toLowerCase();
        var ok = h === 'localhost' || allowed.some(function (p) { p = p.toLowerCase(); return p.indexOf('*.') === 0 ? h.endsWith(p.slice(1)) : (h === p || h.split(':')[0] === p); });
        var m = route.request().method();
        if (!ok) return route.abort('blockedbyclient');
        if ((conf.productionHosts || []).indexOf(h) >= 0 && ['GET', 'HEAD'].indexOf(m) < 0) return route.abort('blockedbyclient');
        return route.continue();
      });
    };
  }
})(typeof window !== 'undefined' ? window : globalThis);
