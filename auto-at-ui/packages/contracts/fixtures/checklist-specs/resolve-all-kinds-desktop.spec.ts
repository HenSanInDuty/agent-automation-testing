import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 1280, height: 720 } });
test("r1@desktop", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByText("T\u1ea3i \u1ee9ng d\u1ee5ng", { exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  const info = found === 1 ? await target.evaluate((node) => ({
    tag: node.tagName.toLowerCase(),
    name: (node.getAttribute('aria-label') || node.textContent || '').trim().slice(0, 120),
    html: node.outerHTML.slice(0, 300),
  })) : null;
  const record = { count: found, tag: info ? info.tag : null,
    name: info ? info.name : null, html_excerpt: info ? info.html : null };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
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
  const info = found === 1 ? await target.evaluate((node) => ({
    tag: node.tagName.toLowerCase(),
    name: (node.getAttribute('aria-label') || node.textContent || '').trim().slice(0, 120),
    html: node.outerHTML.slice(0, 300),
  })) : null;
  const record = { count: found, tag: info ? info.tag : null,
    name: info ? info.name : null, html_excerpt: info ? info.html : null };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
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
  const info = found === 1 ? await target.evaluate((node) => ({
    tag: node.tagName.toLowerCase(),
    name: (node.getAttribute('aria-label') || node.textContent || '').trim().slice(0, 120),
    html: node.outerHTML.slice(0, 300),
  })) : null;
  const record = { count: found, tag: info ? info.tag : null,
    name: info ? info.name : null, html_excerpt: info ? info.html : null };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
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
  const info = found === 1 ? await target.evaluate((node) => ({
    tag: node.tagName.toLowerCase(),
    name: (node.getAttribute('aria-label') || node.textContent || '').trim().slice(0, 120),
    html: node.outerHTML.slice(0, 300),
  })) : null;
  const record = { count: found, tag: info ? info.tag : null,
    name: info ? info.name : null, html_excerpt: info ? info.html : null };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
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
  const info = found === 1 ? await target.evaluate((node) => ({
    tag: node.tagName.toLowerCase(),
    name: (node.getAttribute('aria-label') || node.textContent || '').trim().slice(0, 120),
    html: node.outerHTML.slice(0, 300),
  })) : null;
  const record = { count: found, tag: info ? info.tag : null,
    name: info ? info.name : null, html_excerpt: info ? info.html : null };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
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
  const info = found === 1 ? await target.evaluate((node) => ({
    tag: node.tagName.toLowerCase(),
    name: (node.getAttribute('aria-label') || node.textContent || '').trim().slice(0, 120),
    html: node.outerHTML.slice(0, 300),
  })) : null;
  const record = { count: found, tag: info ? info.tag : null,
    name: info ? info.name : null, html_excerpt: info ? info.html : null };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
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
  const info = found === 1 ? await target.evaluate((node) => ({
    tag: node.tagName.toLowerCase(),
    name: (node.getAttribute('aria-label') || node.textContent || '').trim().slice(0, 120),
    html: node.outerHTML.slice(0, 300),
  })) : null;
  const record = { count: found, tag: info ? info.tag : null,
    name: info ? info.name : null, html_excerpt: info ? info.html : null };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
});
test("r8@desktop", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const title = (await page.title()).slice(0, 120);
  const record = { count: 1, tag: 'page', name: title, html_excerpt: '' };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
});
test("r9@desktop", async ({ page }) => {
  test.setTimeout(8000);
  await page.goto("http://task-target:7300/checklist", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const title = (await page.title()).slice(0, 120);
  const record = { count: 1, tag: 'page', name: title, html_excerpt: '' };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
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
  const info = found === 1 ? await target.evaluate((node) => ({
    tag: node.tagName.toLowerCase(),
    name: (node.getAttribute('aria-label') || node.textContent || '').trim().slice(0, 120),
    html: node.outerHTML.slice(0, 300),
  })) : null;
  const record = { count: found, tag: info ? info.tag : null,
    name: info ? info.name : null, html_excerpt: info ? info.html : null };
  test.info().annotations.push({
    type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });
});
