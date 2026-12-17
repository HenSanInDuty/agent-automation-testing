import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r11@mobile", async ({ page }) => {
  test.setTimeout(41000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByRole("region", { name: "Banner khuy\u1ebfn m\u00e3i", exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    const readSlides = () => target.evaluate((node) => {
      const box = node.getBoundingClientRect();
      const shown = (el) => {
        for (let up = el; up && up !== node.parentElement; up = up.parentElement) {
          const style = getComputedStyle(up);
          if (style.display === 'none' || style.visibility === 'hidden') return false;
          if (Number(style.opacity) < 0.1 || up.getAttribute('aria-hidden') === 'true') return false;
        }
        const r = el.getBoundingClientRect();
        const w = Math.min(r.right, box.right) - Math.max(r.left, box.left);
        const h = Math.min(r.bottom, box.bottom) - Math.max(r.top, box.top);
        return r.width > 0 && r.height > 0 && w > 0.5 * r.width && h > 0.5 * r.height;
      };
      const mark = '[aria-roledescription="slide"], [class*="slide" i]';
      const slides = Array.from(node.querySelectorAll(mark)).filter((el) => !el.querySelector(mark));
      const leaves = Array.from(node.querySelectorAll('*')).filter((el) => el.children.length === 0);
      const signature = leaves.filter(shown).map((el) => el.tagName + ':' + (
        el.getAttribute('src') || (el.textContent || '').trim().slice(0, 40))).join('|');
      return { count: slides.length, active: slides.findIndex(shown), signature };
    });
    await expect(target).toBeVisible({ timeout: 2000 });
    const first = await readSlides();
    if (!first.signature) throw new Error('no slide is visible');
    await page.waitForTimeout(4500);
    const second = await readSlides();
    if (first.signature === second.signature) throw new Error('slide did not change');
    await target.hover({ timeout: 2000 });
    const held = await readSlides();
    await page.waitForTimeout(4500);
    const later = await readSlides();
    if (held.signature !== later.signature) throw new Error('slide changed on hover');
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "carousel_autoplay" });
});
