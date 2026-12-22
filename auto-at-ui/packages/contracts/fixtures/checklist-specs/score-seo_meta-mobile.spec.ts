import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r8@mobile", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  await asserted(async () => {
    const content = await page.evaluate((name) => {
      if (name === 'title') return document.title;
      const meta = Array.from(document.querySelectorAll('meta')).find(
        (item) => [item.getAttribute('name'), item.getAttribute('property')].includes(name));
      return meta ? meta.getAttribute('content') : null;
    }, "description");
    if (content === null || content.trim() !== "M\u00f4 t\u1ea3 trang") throw new Error('meta differs');
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "seo_meta" });
});
