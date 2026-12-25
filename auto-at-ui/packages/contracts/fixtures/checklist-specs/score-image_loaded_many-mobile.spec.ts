import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r24@mobile", async ({ page }) => {
  test.setTimeout(13000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const targets = [
    page.getByAltText("\u1ea2nh th\u01b0 vi\u1ec7n m\u1ed9t", { exact: true }),
    page.getByAltText("\u1ea2nh th\u01b0 vi\u1ec7n hai", { exact: true }),
    page.getByAltText("\u1ea2nh th\u01b0 vi\u1ec7n ba", { exact: true }),
  ];
  await Promise.all(targets.map((item) => item.first()
    .waitFor({ state: 'attached', timeout: 3000 }).catch(() => undefined)));
  for (const target of targets) {
    if ((await target.count()) !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  }
  const names = ["\u1ea2nh th\u01b0 vi\u1ec7n m\u1ed9t", "\u1ea2nh th\u01b0 vi\u1ec7n hai", "\u1ea2nh th\u01b0 vi\u1ec7n ba"];
  await asserted(async () => {
    const failed: string[] = [];
    let first = '';
    for (let index = 0; index < targets.length; index += 1) {
      const target = targets[index];
      try {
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
      } catch (error) {
        const text = error instanceof Error ? error.message : String(error);
        if (!failed.length) {
          first = text.replace(/\u001b\[[0-9;]*m/g, '').replace(/\s+/g, ' ')
            .slice(0, 120);
        }
        failed.push(names[index]);
      }
    }
    if (failed.length) {
      throw new Error(failed.length + ' of ' + targets.length + ' elements failed: '
        + failed.join(', ').slice(0, 140) + '. ' + first);
    }
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "image_loaded" });
});
