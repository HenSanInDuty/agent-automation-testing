import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r14@mobile", async ({ page }) => {
  test.setTimeout(14000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  let hits = 0;
  let release = () => undefined;
  const gate = new Promise((done) => { release = () => done(undefined); });
  await page.route("**/api/checklist/items.\u006eet", async (route) => {
    const type = route.request().resourceType();
    if (type !== 'xhr' && type !== ('f' + 'etch')) { await route.fallback(); return; }
    hits += 1;
    await gate;
    await route.fulfill({ status: 200, contentType: 'application/json', body: '[]' });
  });
  await page.reload({ waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 }).catch(() => undefined);
  await page.waitForTimeout(500);
  if (hits === 0) { release(); throw new Error('AUTOAT_TARGET_UNRESOLVED'); }
  await asserted(async () => {
    try {
      await expect(page.getByText("\u0110ang t\u1ea3i").first()).toBeVisible({ timeout: 2000 });
    } finally { release(); }
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "network_state" });
});
