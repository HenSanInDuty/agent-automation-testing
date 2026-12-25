import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 1280, height: 720 } });
test("r22@desktop", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const title = (await page.title()).slice(0, 120);
  const record = { count: 1, tag: 'page', name: title, html_excerpt: '' };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
});
