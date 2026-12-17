import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 1280, height: 720 } });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r4@desktop", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByRole("link", { name: "Trang ch\u1ee7", exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    await target.hover({ timeout: 2000 });
    await expect(target).toHaveCSS('cursor', "pointer", { timeout: 2000 });
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "cursor_on_hover" });
});
