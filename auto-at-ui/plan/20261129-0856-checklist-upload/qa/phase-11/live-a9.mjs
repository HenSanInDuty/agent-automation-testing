import { chromium } from "file:///D:/Person/CaoHoc/KhoaLuanTotNghiep/agent-at/auto-at-ui/workers/playwright/node_modules/playwright-core/index.mjs";
import { writeFileSync } from "node:fs";

const base = "http://localhost:3000";
const shots = "D:/Person/CaoHoc/KhoaLuanTotNghiep/agent-at/auto-at-ui/plan/20261129-0856-checklist-upload/qa/phase-11";
const dir = "C:/Users/hen/AppData/Local/Temp/claude/920469b1ee901aec/7d25bfb7-77f6-4a43-b062-e19821b0b8c8/scratchpad/wb/";
const headers = (tenant) => ({ "X-Tenant-Id": tenant, "X-Actor-Roles": "tenant_admin" });
const out = [];
const log = (row) => { out.push(row); console.log(JSON.stringify(row)); };

const browser = await chromium.launch();
let createdId = process.env.CREATED_ID || null;

async function width(page) {
  return page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
}
async function check(page, vp, step, extra = {}) {
  const { sw, iw } = await width(page);
  log({ vp, step, scrollWidth: sw, innerWidth: iw, ok: sw <= iw, ...extra });
  await page.screenshot({ path: `${shots}/${vp}-${step}.png` });
}

for (const [vp, size] of [["1280x720", { width: 1280, height: 720 }], ["390x844", { width: 390, height: 844 }]]) {
  if (process.env.ONLY && process.env.ONLY !== vp) continue;
  const ctx = await browser.newContext({ viewport: size, extraHTTPHeaders: headers("demo-tenant") });
  await ctx.route("**/api/v1/auth/me", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ role: "tenant_admin", email: "fe-p11@local.test", tenant_id: "demo-tenant" }) }));
  await ctx.route("**/api/v1/auth/tenants", (r) => r.fulfill({ status: 200, contentType: "application/json", body: "[]" }));
  const page = await ctx.newPage();
  // 1 empty list
  await page.goto(`${base}/checklists`);
  await page.getByText("Project", { exact: true }).waitFor();
  await page.getByLabel("Project").selectOption({ label: vp === "1280x720" ? "Task UI e2edebt3" : "Task UI e2edebt2" });
  await page.getByText("No checklists yet").waitFor({ timeout: 15000 }).catch(async () => { console.log("DBG", (await page.locator("body").innerText()).slice(-400)); process.exit(1); });
  await check(page, vp, "1-empty", { text: "No checklists yet" });
  await page.getByLabel("Project").selectOption({ label: "Task UI fixture" });
  await page.waitForTimeout(1500);
  const xlsx = dir + (vp === "1280x720" ? "home196b.xlsx" : "home196c.xlsx");
  // 2 dialog (before file)
  await page.getByRole("button", { name: "Upload checklist", exact: true }).click();
  await page.getByRole("dialog", { name: "Upload a checklist" }).waitFor();
  await check(page, vp, "2-dialog");
  if (vp === "1280x720" || !createdId) {
    // 3 file chosen -> map columns
    await page.getByLabel("Checklist file").setInputFiles(xlsx);
    await page.getByText("Target URL").waitFor({ timeout: 20000 }).catch(async () => { console.log("DBG", (await page.getByRole("dialog").innerText()).slice(-600)); process.exit(1); });
    for (const [i, re] of [[0, /^Page/], [1, /^Area/], [2, /^Item/], [3, /^Content/], [4, /^Label/], [5, /^Desktop result/], [6, /^Mobile result/]]) await page.getByLabel(re).selectOption(String(i));
    await check(page, vp, "3-map-columns");
    await page.getByLabel("Target URL").fill("http://task-target:7300/checklist");
    await page.getByRole("button", { name: /create|continue|import/i }).last().click();
    page.on("response", (r) => { if (r.request().method() !== "GET") console.log("RESP", r.status(), r.url()); });
    await page.waitForURL(/\/checklists\/[0-9a-f-]{36}/, { timeout: 20000 }).catch(async () => { console.log("DBG", (await page.getByRole("dialog").innerText()).slice(-500)); process.exit(1); });
    createdId = page.url().split("/").pop();
    log({ vp, step: "created", id: createdId });
  } else {
    await page.getByLabel("Checklist file").setInputFiles(xlsx);
    await page.getByText("Target URL").waitFor({ timeout: 30000 });
    await check(page, vp, "3-map-columns");
    await page.keyboard.press("Escape");
  }
  // 4 table 196 rows
  await page.goto(`${base}/checklists/${createdId}`);
  await page.getByRole("table").first().waitFor({ timeout: 30000 });
  await page.waitForTimeout(1500);
  const rowCount = await page.locator("tbody tr").count();
  const stateText = (await page.locator("main").innerText()).slice(0, 300).replace(/\s+/g, " ");
  await check(page, vp, "4-table", { tbodyRows: rowCount, head: stateText });
  // 404 unknown id
  await page.goto(`${base}/checklists/00000000-0000-4000-8000-000000000000`);
  await page.waitForTimeout(2500);
  await check(page, vp, "5-404", { text: (await page.locator("main").innerText()).slice(0, 200).replace(/\s+/g, " ") });
  await ctx.close();
  // no permission: another tenant sees 404 for the real id
  const ctx2 = await browser.newContext({ viewport: size, extraHTTPHeaders: headers("other-tenant") });
  await ctx2.route("**/api/v1/auth/me", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ role: "tenant_admin", email: "fe-p11@local.test", tenant_id: "other-tenant" }) }));
  await ctx2.route("**/api/v1/auth/tenants", (r) => r.fulfill({ status: 200, contentType: "application/json", body: "[]" }));
  const p2 = await ctx2.newPage();
  await p2.goto(`${base}/checklists/${createdId}`);
  await p2.waitForTimeout(2500);
  await check(p2, vp, "6-other-tenant", { text: (await p2.locator("main").innerText()).slice(0, 200).replace(/\s+/g, " ") });
  await ctx2.close();
}
await browser.close();
writeFileSync(`${shots}/live-a9-${process.env.ONLY || "all"}.json`, JSON.stringify(out, null, 1));
