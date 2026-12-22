import { chromium } from "file:///D:/Person/CaoHoc/KhoaLuanTotNghiep/agent-at/auto-at-ui/workers/playwright/node_modules/playwright-core/index.mjs";
import { writeFileSync } from "node:fs";

const base = "http://localhost:3000";
const shots = "D:/Person/CaoHoc/KhoaLuanTotNghiep/agent-at/auto-at-ui/plan/20261129-0856-checklist-upload/qa/phase-11";
const out = [];
const log = (row) => { out.push(row); console.log(JSON.stringify(row)); };
const browser = await chromium.launch();
const doneId = "f0c37a0f-d4b3-450f-bc2c-4fc73a16f176"; // done, /checklist-broken
const resolvedId = "a24ba828-eade-419a-b5d8-d2c05dd2d9b0";

for (const [vp, size] of [["1280x720", { width: 1280, height: 720 }], ["390x844", { width: 390, height: 844 }]]) {
  const ctx = await browser.newContext({ viewport: size, extraHTTPHeaders: { "X-Tenant-Id": "demo-tenant", "X-Actor-Roles": "tenant_admin" } });
  await ctx.route("**/api/v1/auth/me", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ role: "tenant_admin", email: "fe-p11@local.test", tenant_id: "demo-tenant" }) }));
  await ctx.route("**/api/v1/auth/tenants", (r) => r.fulfill({ status: 200, contentType: "application/json", body: "[]" }));
  const page = await ctx.newPage();
  const mutations = [];
  page.on("request", (r) => { if (r.method() !== "GET" && r.url().includes("/api/")) mutations.push(`${r.method()} ${r.url()}`); });
  const measure = async (step, extra = {}) => {
    const { sw, iw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
    log({ vp, step, scrollWidth: sw, innerWidth: iw, ok: sw <= iw, ...extra });
    await page.screenshot({ path: `${shots}/${vp}-${step}.png` });
  };
  // results matrix (done)
  await page.goto(`${base}/checklists/${doneId}`);
  await page.getByRole("table").first().waitFor({ timeout: 30000 });
  await page.waitForTimeout(3000);
  const body = (await page.locator("main").innerText()).replace(/\s+/g, " ");
  await measure("7-results", { hasResultWords: /Passed|Failed|Not run|Error/i.test(body), head: body.slice(0, 260) });
  // approval dialog (resolved) - opened, never confirmed
  await page.goto(`${base}/checklists/${resolvedId}`);
  await page.getByRole("table").first().waitFor({ timeout: 30000 });
  await page.waitForTimeout(2500);
  await measure("8-resolved");
  await page.getByRole("button", { name: /Approve plan/ }).first().click();
  const dlg = page.getByRole("alertdialog").or(page.getByRole("dialog")).first();
  await dlg.waitFor({ timeout: 10000 });
  await page.waitForTimeout(500);
  await measure("9-approve-dialog", { dialog: (await dlg.innerText()).replace(/\s+/g, " ").slice(0, 400) });
  await page.keyboard.press("Escape");
  log({ vp, step: "mutations", list: mutations });
  await ctx.close();
}
await browser.close();
writeFileSync(`${shots}/live-b.json`, JSON.stringify(out, null, 1));
