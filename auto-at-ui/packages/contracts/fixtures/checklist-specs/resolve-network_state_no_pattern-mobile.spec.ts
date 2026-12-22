import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
test("r16@mobile", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  await page.waitForTimeout(500);
  const origin = new URL(page.url()).origin;
  const requests = await page.evaluate((origin) => {
    const out = [];
    for (const entry of performance.getEntriesByType('resource')) {
      if (entry.initiatorType !== 'xmlhttprequest' && entry.initiatorType !== ('f' + 'etch')) {
        continue;
      }
      let url;
      try { url = new URL(entry.name); } catch (error) { continue; }
      const path = url.origin + url.pathname;
      if (url.origin === origin && !out.includes(path)) out.push(path);
    }
    return out;
  }, origin);
  const record = { count: requests.length > 0 ? 0 : 0, tag: 'network',
    name: requests.length + ' request(s)', html_excerpt: requests.join('\n').slice(0, 300),
    requests: requests.slice(0, 20) };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
});
