import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r25@mobile", async ({ page }) => {
  test.setTimeout(14000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByRole("link", { name: "Xem ch\u00ednh s\u00e1ch", exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  const link = target.locator('xpath=ancestor-or-self::a[1]');
  const href = ((await link.getAttribute('href', { timeout: 2000 }).catch(() => null))
    || '').trim();
  const here = new URL(page.url());
  let dest: URL | null = null;
  try { dest = new URL(href, here); } catch (error) { dest = null; }
  const bare = (host: string) => host.replace(/^www\./, '');
  const web = dest !== null && (dest.protocol === 'http:' || dest.protocol === 'https:');
  const away = web && href !== '' && !href.startsWith('#')
    && bare(dest.host) !== bare(here.host);
  if (away) throw new Error('the link goes to another site, so it was not opened');
  await asserted(async () => {
    if (!href) throw new Error('link has no href');
    if (href === '#') throw new Error('link goes nowhere (#)');
    if (!web) throw new Error('link is not a web page');
    if (href.startsWith('#')) {
      const place = decodeURIComponent(href.slice(1));
      const there = await page.evaluate((id) => document.getElementById(id) !== null, place);
      if (!there) throw new Error('link points to a place that is not on the page');
    } else {
      const reply = await page.goto(dest.href,
        { waitUntil: 'domcontentloaded', timeout: 5000 }).catch(() => null);
      if (reply === null) throw new Error('link did not open');
      if (reply.status() >= 400) throw new Error('link answered ' + reply.status());
    }
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "link_ok" });
});
