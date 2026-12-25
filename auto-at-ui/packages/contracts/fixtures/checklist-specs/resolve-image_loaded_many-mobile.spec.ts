import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
test("r24@mobile", async ({ page }) => {
  test.setTimeout(13000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const targets = [
    page.getByAltText("\u1ea2nh th\u01b0 vi\u1ec7n m\u1ed9t", { exact: true }),
    page.getByAltText("\u1ea2nh th\u01b0 vi\u1ec7n hai", { exact: true }),
    page.getByAltText("\u1ea2nh th\u01b0 vi\u1ec7n ba", { exact: true }),
  ];
  await Promise.all(targets.map((item) => item.first()
    .waitFor({ state: 'attached', timeout: 3000 }).catch(() => undefined)));
  const parts = [];
  for (const target of targets) {
    const found = await target.count();
    const info = found === 1 ? await target.evaluate((node) => ({
      tag: node.tagName.toLowerCase(),
      name: (node.getAttribute('aria-label') || node.textContent || '')
        .trim().slice(0, 120),
      html: node.outerHTML.slice(0, 300),
    })) : null;
    parts.push({ count: found, tag: info ? info.tag : null,
      name: info ? info.name : null, html_excerpt: info ? info.html : null });
  }
  const shown = parts.find((part) => part.count !== 1) || parts[0];
  const record = { count: shown.count, tag: shown.tag, name: shown.name,
    html_excerpt: shown.html_excerpt, parts };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
});
