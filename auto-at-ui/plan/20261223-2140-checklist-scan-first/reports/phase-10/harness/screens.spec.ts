/*
 * Phase 10 screens of the real fixture scan (checklist e0131e76, /scan of the task-ui fixture).
 * Answers come from the JSON saved from the real API (../*.json). Crops are read from the real local API with GET.
 * Every other request is answered by checklist-api-mock.ts, and every other origin is aborted.
 */
import { mkdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type Page } from "../../../../../workers/playwright/node_modules/@playwright/test/index.mjs";
import * as mock from "../../../../../workers/playwright/src/fixtures/checklist-api-mock.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const saved = path.join(here, "..");
const out = path.resolve(here, "../../../screens");
const REAL = "e0131e76-d18b-4fd7-b35c-11c69791fcd6";
const read = (name: string) => readFileSync(path.join(saved, name), "utf8").split(REAL).join(mock.checklistId);
const PATCHED = process.env.PHASE10_PATCHED === "1";
const tag = PATCHED ? "patched" : "real";
const headers = { "X-Tenant-Id": "demo-tenant", "X-Actor-Id": "phase10-screens", "X-Actor-Roles": "tenant_admin" };

async function install(page: Page) {
  const state = mock.newChecklistApiState();
  await mock.installChecklistApi(page, "http://127.0.0.1:3108", state);
  const files: Record<string, string> = { "": "checklist.json", "/rows": "rows.json", "/analysis": "analysis-status.json", "/page-map": "page-map.json", "/results": "results-scan-fixture.json", "/resolve": "resolve-status.json" };
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const p = new URL(request.url()).pathname.replace(/^.*\/api\/v1/, "");
    if (request.method() !== "GET") return route.fallback();
    const found = /^\/checklists\/([^/]+)(\/.*)?$/.exec(p);
    if (found && found[1] === mock.checklistId && files[found[2] ?? ""]) {
      let body = read(files[found[2] ?? ""]);
      if (PATCHED && found[2] === "/rows") {
        // What the dashboard would get if the "found" document of a row carried `run_id` like the page map does.
        const runId = JSON.parse(read("page-map.json")).elements[0].crop.desktop.run_id as string;
        const rows = JSON.parse(body);
        for (const item of rows.items) for (const view of Object.values(item.resolve ?? {}) as { crop?: { artifact_id: string; run_id?: string } | null }[]) if (view?.crop) view.crop.run_id = runId;
        body = JSON.stringify(rows);
      }
      return route.fulfill({ status: 200, body, contentType: "application/json" });
    }
    if (/^\/runs\/[^/]+\/artifacts\/[^/]+$/.test(p)) {
      const real = await fetch(`http://localhost:7000/api/v1${p}`, { headers });
      return route.fulfill({ status: real.status, body: Buffer.from(await real.arrayBuffer()), contentType: "image/jpeg" });
    }
    return route.fallback();
  });
  await page.route(/^https?:\/\//, (route) => (new URL(route.request().url()).origin === "http://127.0.0.1:3108" ? route.fallback() : route.abort()));
}

for (const viewport of [{ width: 1280, height: 800 }, { width: 390, height: 844 }]) {
  test.describe(`${viewport.width}`, () => {
    test.use({ viewport });
    test(`real scan of the fixture ${viewport.width}`, async ({ page }) => {
      mkdirSync(out, { recursive: true });
      await install(page);
      page.on("response", (response) => { if (response.url().includes("/artifacts/")) console.log("ARTIFACT", response.status(), response.url().slice(-60)); });
      page.on("requestfailed", (request) => console.log("FAILED", request.url().slice(-80), request.failure()?.errorText));
      await page.goto(`/checklists/${mock.checklistId}`);
      await page.waitForLoadState("networkidle");
      await page.waitForTimeout(1500);
      const tabs = await page.getByRole("tab").allTextContents();
      console.log("TABS", JSON.stringify(tabs));
      await page.screenshot({ path: path.join(out, `phase10-${tag}-first-${viewport.width}.png`), fullPage: false });
      const open = page.getByRole("button", { name: "Open row 14", exact: true });
      if (await open.count()) {
        await open.click();
        await expect(page.getByRole("dialog", { name: "Row 14" })).toBeVisible();
        await page.waitForTimeout(1000);
        await page.screenshot({ path: path.join(out, `phase10-${tag}-row14-${viewport.width}.png`), fullPage: false });
        await page.keyboard.press("Escape");
      } else {
        console.log("NO Open row 14 button");
      }
      for (const name of tabs) {
        if (/result/i.test(name)) {
          await page.getByRole("tab", { name }).click();
          await page.waitForTimeout(1500);
          await page.screenshot({ path: path.join(out, `phase10-${tag}-results-${viewport.width}.png`), fullPage: false });
        }
      }
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      console.log("OVERFLOW", viewport.width, overflow);
    });
  });
}
