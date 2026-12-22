import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 1280, height: 720 } });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r1@desktop", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByText("T\u1ea3i \u1ee9ng d\u1ee5ng", { exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    await expect(target).toBeVisible({ timeout: 2000 });
    await expect(target).toContainText("T\u1ea3i \u1ee9ng d\u1ee5ng", { timeout: 2000 });
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "text_present" });
});
test("r2@desktop", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByAltText("Logo", { exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    await expect(target).toBeVisible({ timeout: 2000 });
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "viewport_visible" });
});
test("r3@desktop", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByRole("link", { name: "Fanpage", exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    const link = target.locator('xpath=ancestor-or-self::a[1]');
    await expect(link).toHaveAttribute('target', '_blank', { timeout: 2000 });
    const href = (await link.getAttribute('href')) || '';
    if (!href) throw new Error('link has no href');
    if (!href.includes("facebook.com")) throw new Error('href text missing');
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "link_target_blank" });
});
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
test("r5@desktop", async ({ page }) => {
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
    const properties = ["color", "background-color", "border-color", "box-shadow", "opacity", "transform", "text-decoration-line", "outline-color"];
    const read = () => target.evaluate((node, names) => {
      const style = getComputedStyle(node);
      return names.map((name) => style.getPropertyValue(name));
    }, properties);
    const before = await read();
    await target.hover({ timeout: 2000 });
    await page.waitForTimeout(400);
    const after = await read();
    if (JSON.stringify(before) === JSON.stringify(after)) {
      throw new Error('style did not change on hover');
    }
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "style_on_hover" });
});
test("r6@desktop", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByLabel("Email", { exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    await expect(target).toHaveAttribute("type", "email", { timeout: 2000 });
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "attribute_literal" });
});
test("r7@desktop", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.locator("[id=\u0022btn-android\u0022]");
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found > 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await asserted(async () => {
    await expect(target).toHaveAttribute("href", "https://play.google.com/", { timeout: 2000 });
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "attribute_literal" });
});
test("r8@desktop", async ({ page }) => {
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
test("r9@desktop", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  await asserted(async () => {
    const path = new URL(page.url()).pathname;
    if (!path.includes("/checklist")) throw new Error('url lacks the slug');
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "url_slug" });
});
test("r10@desktop", async ({ page }) => {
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
