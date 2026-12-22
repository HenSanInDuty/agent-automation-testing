import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r3@mobile", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByRole("link", { name: "Fanpage", exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    const link = target.locator('xpath=ancestor-or-self::a[1]');
    await expect(link).toHaveAttribute('target', '_blank', { timeout: 2000 });
    const href = (await link.getAttribute('href')) || '';
    if (!href) throw new Error('link has no href');
    if (!href.includes("facebook.com")) throw new Error('href text missing');
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "link_target_blank" });
});
