import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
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
  for (const target of targets) {
    if ((await target.count()) !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  }
  const names = ["APK", "APK", "Fanpage"];
  await asserted(async () => {
    const failed: string[] = [];
    let first = '';
    for (let index = 0; index < targets.length; index += 1) {
      const target = targets[index];
      try {
        const link = target.locator('xpath=ancestor-or-self::a[1]');
        await expect(link).toHaveAttribute('target', '_blank', { timeout: 2000 });
        const href = (await link.getAttribute('href')) || '';
        if (!href) throw new Error('link has no href');
      } catch (error) {
        const text = error instanceof Error ? error.message : String(error);
        if (!failed.length) {
          first = text.replace(/\u001b\[[0-9;]*m/g, '').replace(/\s+/g, ' ')
            .slice(0, 120);
        }
        failed.push(names[index]);
      }
    }
    if (failed.length) {
      throw new Error(failed.length + ' of ' + targets.length + ' elements failed: '
        + failed.join(', ').slice(0, 140) + '. ' + first);
    }
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "link_target_blank" });
});
