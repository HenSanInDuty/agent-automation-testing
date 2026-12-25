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
  const parts = "**/api/scan/search".split('*').filter((part) => part.length > 0);
  const matches = (address: string) => {
    let at = 0;
    const path = new URL(address).pathname;
    for (const part of parts) {
      const hit = path.indexOf(part, at);
      if (hit < 0) return false;
      at = hit + part.length;
    }
    return true;
  };
  const failed: string[] = [];
  page.on('response', (reply) => {
    try {
      if (reply.status() >= 400 && matches(reply.url())) {
        failed.push(reply.status() + ' ' + new URL(reply.url()).pathname.slice(0, 80));
      }
    } catch (error) { /* an address that is no URL is not a request of the page */ }
  });
  await page.goto("http://127.0.0.1:7390/scan", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  await page.waitForTimeout(500);
  await asserted(async () => {
    if (failed.length) {
      const shown = failed.slice(0, 3).join(', ');
      throw new Error(failed.length + ' request(s) failed: ' + shown);
    }
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "request_ok" });
});
