import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r15@mobile", async ({ page }) => {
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
    await route.fulfill({ status: 500, contentType: 'application/json', body: '{}' });
  });
  await page.reload({ waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 }).catch(() => undefined);
  await page.waitForTimeout(500);
  if (hits === 0) { release(); throw new Error('AUTOAT_TARGET_UNRESOLVED'); }
  await asserted(async () => {
    try {
      await expect(page.getByText("Kh\u00f4ng t\u1ea3i \u0111\u01b0\u1ee3c").first()).toBeVisible({ timeout: 2000 });
    } finally { release(); }
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "network_state" });
});
