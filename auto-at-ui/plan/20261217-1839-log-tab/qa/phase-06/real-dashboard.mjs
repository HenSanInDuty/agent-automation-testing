// QA phase 6, AC6 on the REAL dashboard (http://localhost:3000) and the REAL control-plane (local header auth).
// The browser has no login cookie, so: /auth/me and /auth/tenants are answered here, and every other /api/v1 request is
// passed through to the real API with the local-auth headers added. Read-only (GET). Writes screenshots + a JSON next to this file.
// Run (from auto-at-ui/workers/playwright): node ../../plan/20261217-1839-log-tab/qa/phase-06/real-dashboard.mjs <sessionId>
import { chromium } from "../../../../workers/playwright/node_modules/@playwright/test/index.mjs";
import { writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const sid = process.argv[2];
const dashboard = "http://localhost:3000";
const HEAD = { "X-Tenant-Id": "demo-tenant", "X-Actor-Id": "qa-p6-browser", "X-Actor-Roles": "tenant_admin" };
const out = { sid_prefix: sid.slice(0, 8), requests: [], logCalls: [], steps: [] };

const browser = await chromium.launch();
const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage();
await page.route("**/api/v1/**", async (route) => {
  const url = new URL(route.request().url());
  const p = url.pathname;
  if (p.endsWith("/auth/me")) {
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ email: "qa@example.test", role: "tenant_admin", tenant_id: "demo-tenant" }) });
  }
  if (p.endsWith("/auth/tenants")) {
    return route.fulfill({ status: 200, contentType: "application/json", body: "[]" });
  }
  if (route.request().method() !== "GET") return route.abort(); // read-only guard
  if (p.endsWith("/logs")) out.logCalls.push(url.pathname.replace(sid, "<sid>") + url.search);
  out.requests.push(p.replace(sid, "<sid>"));
  return route.continue({ headers: { ...route.request().headers(), ...HEAD } });
});
await page.goto(`${dashboard}/agent?vision=${sid}`, { waitUntil: "domcontentloaded" });
await page.waitForTimeout(6000);
out.steps.push({ step: "opened", logCallsBeforeTab: out.logCalls.length });
await page.screenshot({ path: path.join(here, "real-dashboard-1-opened.png"), fullPage: true });
await page.getByText("Technical details", { exact: true }).first().click();
await page.waitForTimeout(1500);
const tab = page.getByRole("tab", { name: /log/i }).first();
const tabCount = await page.getByRole("tab").count();
out.steps.push({ step: "tabs", tabCount, tabNames: await page.getByRole("tab").allInnerTexts() });
if (await tab.count()) {
  await tab.click();
  await page.waitForTimeout(5000);
  out.steps.push({ step: "after-click-log-tab", logCalls: out.logCalls.length, text: (await page.locator("main").innerText()).slice(0, 600) });
  await page.screenshot({ path: path.join(here, "real-dashboard-2-log-tab.png"), fullPage: true });
}
writeFileSync(path.join(here, "real-dashboard-result.json"), JSON.stringify({ ...out, requests: [...new Set(out.requests)] }, null, 1));
console.log(JSON.stringify({ ...out, requests: undefined }, null, 1));
await browser.close();
