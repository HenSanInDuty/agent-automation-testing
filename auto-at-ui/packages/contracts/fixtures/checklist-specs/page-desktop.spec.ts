import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 1280, height: 720 } });
test("page@desktop", async ({ page }) => {
  test.setTimeout(20000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const outline = await page.locator('body')
    .ariaSnapshot({ timeout: 5000 });
  const record = { outline: outline.slice(0, 30000), chars: outline.length };
  test.info().annotations.push({
    type: 'AUTOAT_PAGE', description: JSON.stringify(record) });
});
