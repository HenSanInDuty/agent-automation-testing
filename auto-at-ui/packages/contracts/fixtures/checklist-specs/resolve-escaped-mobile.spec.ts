import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
test("r10@mobile", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByText("\u006eet \u0066etch \u0070rocess \u0057orker \u0022quoted\u0022 \u005c back\u000aline 1 \u0069mport x from 'y' Vi\u1ec7t https://tpl-vn.atlassian.\u006eet/x", { exact: true });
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
