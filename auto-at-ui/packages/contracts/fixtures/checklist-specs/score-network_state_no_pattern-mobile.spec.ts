import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r16@mobile", async ({ page }) => {
  test.setTimeout(14000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    throw new Error('url_pattern is missing');
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "network_state" });
});
