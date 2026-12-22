import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r7@mobile", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.locator("[id=\u0022btn-android\u0022]");
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found > 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    await expect(target).toHaveAttribute("href", "https://play.google.com/", { timeout: 2000 });
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "attribute_literal" });
});
