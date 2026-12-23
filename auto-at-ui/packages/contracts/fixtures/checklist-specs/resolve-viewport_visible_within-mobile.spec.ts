import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
test("r19@mobile", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByRole("main").getByRole("link", { name: "N\u1ea1p th\u1ebb", exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  const info = found === 1 ? await target.evaluate((node) => ({
    tag: node.tagName.toLowerCase(),
    name: (node.getAttribute('aria-label') || node.textContent || '').trim().slice(0, 120),
    html: node.outerHTML.slice(0, 300),
  })) : null;
  const record = { count: found, tag: info ? info.tag : null,
    name: info ? info.name : null, html_excerpt: info ? info.html : null };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
});
