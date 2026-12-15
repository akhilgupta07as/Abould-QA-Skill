import { browser } from 'k6/browser';
import { check } from 'k6';

if (__ENV.CONFIRM_AUTHORIZED !== 'yes') {
  throw new Error('Set -e CONFIRM_AUTHORIZED=yes only if you have permission to test this target.');
}

export const options = {
  scenarios: {
    ui: { executor: 'constant-vus', vus: Math.min(Number(__ENV.VUS || 1), 5), duration: __ENV.DURATION || '1m',
      options: { browser: { type: 'chromium' } } },
  },
  thresholds: { browser_web_vital_lcp: ['p(75)<2500'], checks: ['rate>0.99'] },
};

export default async function () {
  const page = await browser.newPage();
  try {
    const res = await page.goto(__ENV.URL, { waitUntil: 'networkidle' });
    check(res, { 'page loaded': (r) => r !== null && r.status() < 400 });
  } finally {
    await page.close();
  }
}
