import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r5@mobile", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://qa5.fixture.test/fail-scan", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByRole("button", { name: "\u0110\u0103ng k\u00fd nh\u1eadn tin", exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    await expect(target).toBeVisible({ timeout: 2000 });
    await expect(target).toContainText("Ch\u1eef kh\u00f4ng h\u1ec1 c\u00f3 tr\u00ean trang", { timeout: 2000 });
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "text_present" });
});
