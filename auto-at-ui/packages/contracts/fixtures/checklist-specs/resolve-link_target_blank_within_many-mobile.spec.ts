import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
test("r20@mobile", async ({ page }) => {
  test.setTimeout(13000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const targets = [
    page.getByRole("main").getByRole("link", { name: "APK", exact: true }),
    page.getByRole("link", { name: "APK", exact: true }).and(page.locator(":not(:is(main, [role=main], nav, [role=navigation], aside, [role=complementary], [role=banner], [role=contentinfo], header:not(:is(article, aside, main, nav, section, [role=article], [role=complementary], [role=main], [role=navigation], [role=region]) *), footer:not(:is(article, aside, main, nav, section, [role=article], [role=complementary], [role=main], [role=navigation], [role=region]) *)) *)")),
    page.getByRole("contentinfo").getByText("Fanpage", { exact: true }),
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
