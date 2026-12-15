# Websites
- `load_test.js` sends HTTP requests only. It does not run page JavaScript or fetch images and CSS unless they are listed.
- List the page and its main API calls (browser DevTools, Network tab).
- For real page timings, run `scripts/browser_test.js` (needs Chrome or Chromium) with a few users only, alongside the HTTP load:
  `k6 run -e URL=https://test.example.com -e CONFIRM_AUTHORIZED=yes scripts/browser_test.js`
- Exclude third-party hosts (analytics, payment, CDN you do not own). Permission does not cover them.
- A CDN or firewall may block the load generator. Ask the owner to allow its IP; do not try to evade it.
