import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r10@mobile", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByText("\u006eet \u0066etch \u0070rocess \u0057orker \u0022quoted\u0022 \u005c back\u000aline 1 \u0069mport x from 'y' Vi\u1ec7t https://tpl-vn.atlassian.\u006eet/x", { exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    await expect(target).toBeVisible({ timeout: 2000 });
    await expect(target).toContainText("\u006eet \u0066etch \u0070rocess \u0057orker \u0022quoted\u0022 \u005c back\u000aline 1 \u0069mport x from 'y' Vi\u1ec7t https://tpl-vn.atlassian.\u006eet/x", { timeout: 2000 });
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "text_present" });
});
