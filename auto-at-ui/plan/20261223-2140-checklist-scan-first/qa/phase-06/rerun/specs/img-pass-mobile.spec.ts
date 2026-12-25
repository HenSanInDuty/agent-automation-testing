import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r1@mobile", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://127.0.0.1:7390/scan", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByAltText("\u1ea2nh b\u00eca c\u1eeda h\u00e0ng", { exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    const loaded = () => target.evaluate((node) => {
      const image = node.tagName === 'IMG' ? node : node.querySelector('img');
      return image !== null && image.complete && image.naturalWidth > 0;
    });
    if (!(await loaded())) {
      await target.scrollIntoViewIfNeeded({ timeout: 2000 }).catch(() => undefined);
      for (let waited = 0; waited < 3000 && !(await loaded()); waited += 250) {
        await page.waitForTimeout(250);
      }
    }
    if (!(await loaded())) throw new Error('image is not loaded');
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "image_loaded" });
});
