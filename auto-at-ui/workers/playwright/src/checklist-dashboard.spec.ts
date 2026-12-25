import { expect, test, type Locator, type Page } from "@playwright/test";
import type { ChecklistState } from "../../../apps/dashboard/app/checklist-types.js";
import { artifactId, checklistId, installChecklistApi, modelPlan, multiRows, newChecklistApiState, newKindRows, notAcceptedPolicy, pageMessage, problemRowNos, readyPolicy, readyProviders, resultRows, rowCount, runId, seedChecklist, sessionId, type ChecklistApiState, type PageOutcome, type Reply } from "./fixtures/checklist-api-mock.js";

// Needs a running dashboard; the control plane is replaced by fixtures/checklist-api-mock.ts.
const dashboard = process.env.VISION_DASHBOARD_URL;
test.skip(!dashboard, "Set VISION_DASHBOARD_URL to the local dashboard fixture server.");

const viewports = [{ width: 1280, height: 720 }, { width: 390, height: 844 }] as const;
const states: ChecklistState[] = ["parsed", "analyzed", "resolved", "approved", "done"];
const conflict = (code: string, extra: object = {}): Reply => ({ status: 409, body: { detail: { code, ...extra } } });
const scanBox = "Scan the page first";
/** The box of the old flow ("find the elements after planning") no longer exists; its words must appear nowhere. */
const goneBox = "When the plan is ready, also open the page and look for the buttons, links and texts the checks need";

/** Opens the review page of the fixture checklist. `setup` runs before the rows are built for `at`. */
async function open(page: Page, at: ChecklistState, setup: (state: ChecklistApiState) => void = () => {}, before: () => Promise<void> = async () => {}) {
  const state = newChecklistApiState();
  setup(state);
  seedChecklist(state, at);
  await installChecklistApi(page, dashboard!, state);
  await before();
  await page.goto(`${dashboard}/checklists/${checklistId}`);
  await expect(page.getByRole("heading", { name: "Home", exact: true, level: 1 })).toBeVisible();
  return state;
}

const noOverflow = async (page: Page) => {
  const { scrollWidth, innerWidth } = await page.evaluate(() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth }));
  expect(scrollWidth).toBeLessThanOrEqual(innerWidth);
  // The page rule alone passes over content that overflows inside a box (spec 3.15).
  expect(await page.evaluate(() => [...document.querySelectorAll("[data-slot=table-container]")].filter((element) => element.scrollWidth > element.clientWidth + 1).length), "table containers wider than their box").toBe(0);
};

const badge = (page: Page, label: string) => page.getByTestId("checklist-status").filter({ hasText: new RegExp(`^${label}$`) });
const classSelect = (page: Page, rowNo: number) => page.getByLabel(`How row ${rowNo} is checked`, { exact: true });
const card = (page: Page) => page.getByRole("region", { name: "Next step" });
const primary = (page: Page) => page.getByTestId("next-step-primary");
const planTab = (page: Page) => page.getByRole("tab", { name: `Plan (${rowCount})` });
const resultsTab = (page: Page) => page.getByRole("tab", { name: "Results", exact: true });
const rowOf = (page: Page, rowNo: number) => page.getByRole("row").filter({ has: page.getByRole("button", { name: `Open row ${rowNo}`, exact: true }) });
const expectedPlanHash = (state: ChecklistApiState) => state.detail.plan_hash!;
const settle = (page: Page) => page.waitForTimeout(2600);
const expectActive = (tab: Locator) => expect(tab).toHaveAttribute("aria-selected", "true");

/** Every `/api/v1/*` path the page asked for, so a spec can show what was (not) polled. */
function trackRequests(page: Page) {
  const paths: string[] = [];
  page.on("request", (request) => { const path = new URL(request.url()).pathname; if (path.includes("/api/v1/")) paths.push(`${request.method()} ${path.replace(/^.*\/api\/v1/, "")}`); });
  return paths;
}

/** The requests that change something on the server. */
const writes = (paths: string[]) => paths.filter((entry) => /^(POST|PUT|DELETE|PATCH) /.test(entry));
const resolvePost = `POST /checklists/${checklistId}/resolve`;
/** A tick the old build wrote ("search after planning"): nothing reads it any more, so it must start nothing. */
const oldTickKey = `auto-at.checklists.find-after-plan.${checklistId}`;
const seedOldTick = (page: Page, by: string) => page.addInitScript(({ key, who }) => { sessionStorage.setItem(key, JSON.stringify({ at: Date.now(), by: who })); }, { key: oldTickKey, who: by });
const readyPlanning = (state: ChecklistApiState) => { state.visionPolicy = { status: 200, body: readyPolicy }; state.visionProviders = { status: 200, body: readyProviders }; };
const sendPlan = async (page: Page) => {
  await primary(page).click();
  const dialog = page.getByRole("dialog", { name: "Send your checklist text to Claude?" });
  await dialog.getByRole("button", { name: "Send and plan the checks" }).click();
};

const counts = (state: ChecklistApiState) => {
  const all = { pass: 0, fail: 0, error: 0, na: 0, manual: 0, not_run: 0, agent_advisory: 0, total: 0, automatic: 0, automaticPass: 0 };
  for (const row of resultRows(state.rows, state.legacyRows)) {
    for (const item of Object.values(row.cells)) {
      all[item.status] += 1; all.total += 1;
      if (row.row_class === "check" && ["pass", "fail", "error", "not_run"].includes(item.status)) { all.automatic += 1; if (item.status === "pass") all.automaticPass += 1; }
    }
  }
  return all;
};

for (const viewport of viewports) {
  test.describe(`${viewport.width}x${viewport.height}`, () => {
    test.use({ viewport });

    test("every state shows its own next step and does not overflow", async ({ page }) => {
      const wanted: Record<string, string> = { parsed: "Plan the checks with Claude", analyzed: "Find the elements on the page", resolved: "Approve plan", approved: "Run on desktop and mobile", done: "Download the filled file" };
      const journeyKey: Record<string, string> = { parsed: "plan", analyzed: "review", resolved: "approve", approved: "run", done: "results" };
      const eyebrow: Record<string, string> = { parsed: "Step 2 of 6 · Your turn", analyzed: "Step 3 of 6 · Your turn", resolved: "Step 4 of 6 · Your turn", approved: "Step 5 of 6 · Your turn", done: "Step 6 of 6 · Finished" };
      const state = await open(page, "parsed");
      for (const at of states) {
        seedChecklist(state, at);
        await page.reload();
        await expect(primary(page)).toHaveText(wanted[at]);
        await expect(primary(page)).toBeVisible();
        if (at === "done") await expect(primary(page)).toHaveAttribute("href", new RegExp(`/api/v1/checklists/${checklistId}/export\\.xlsx$`));
        else await expect(page.getByRole("button", { name: wanted[at], exact: true }).first()).toBeVisible();
        await expect(page.getByTestId("next-step-eyebrow")).toHaveText(eyebrow[at]);
        await expect(page.getByTestId(`journey-step-${journeyKey[at]}`)).toHaveAttribute("data-status", "current");
        if (at === "parsed") await expect(page.getByRole("region", { name: "Rows read from your file" })).toBeVisible();
        else {
          if (at === "done") await planTab(page).click();
          await expect(page.getByTestId("rows-shown")).toHaveText(`Showing ${rowCount} of ${rowCount} rows`);
        }
        await noOverflow(page);
      }
    });

    test("plan: the confirmation names Claude, the model and the row count, then progress and the table follow", async ({ page }) => {
      const state = await open(page, "parsed", (next) => { next.visionPolicy = { status: 200, body: readyPolicy }; next.visionProviders = { status: 200, body: readyProviders }; next.secondPerson = "required"; });
      await expect(classSelect(page, 1)).toHaveCount(0);
      await expect(page.getByRole("region", { name: "Rows read from your file" })).toBeVisible();
      await primary(page).click();
      const dialog = page.getByRole("dialog", { name: "Send your checklist text to Claude?" });
      await expect(dialog).toContainText(`${rowCount} rows`);
      await expect(dialog).toContainText("Claude");
      await expect(dialog).toContainText("claude-opus-5-5");
      await expect(dialog).toContainText("the page address");
      await expect(dialog).toContainText("No check runs until a second person approves the plan");
      await expect(dialog).not.toContainText("Nothing runs");
      // One box only: "Scan the page first", ticked. The box of the old "find after planning" flow is gone.
      await expect(dialog.getByRole("checkbox")).toHaveCount(1);
      await expect(dialog.getByRole("checkbox", { name: scanBox, exact: true })).toBeChecked();
      await expect(dialog.getByRole("checkbox", { name: goneBox, exact: true })).toHaveCount(0);
      await noOverflow(page);
      await dialog.getByRole("button", { name: "Send and plan the checks" }).click();
      await expect.poll(() => state.analysisRequests.length).toBe(1);
      expect(state.analysisRequests[0].body).toEqual({ accept_text_transfer: true, read_page: true });
      expect(state.analysisRequests[0].key).toMatch(/.+/);
      await expect(page.getByRole("progressbar", { name: "Analysis progress" })).toBeVisible();
      await expect(page.getByTestId("next-step-progress")).toHaveText(`0 of ${rowCount} rows planned`);
      await noOverflow(page);
      await expect(badge(page, "Plan ready to review")).toBeVisible({ timeout: 8000 });
      await expect(page.getByLabel(/^How row \d+ is checked$/)).toHaveCount(rowCount);
      await expect(classSelect(page, 1)).toHaveValue("check");
      await expect(classSelect(page, 10)).toHaveValue("manual");
      await expect(classSelect(page, 17)).toHaveValue("agent");
      // Planning ending must not start a search.
      expect(state.resolveRequests).toEqual([]);
      // Polling stops at `analyzed`.
      const asked = state.gets.analysis;
      await settle(page);
      expect(state.gets.analysis).toBe(asked);
      expect(state.resolveRequests).toEqual([]);
      await noOverflow(page);
    });

    const pageBoxName = scanBox;
    const pageLine = (page: Page) => page.getByTestId("page-read-line");

    test("page scan: the box is ticked by default, says what planning does, sends true, and the line follows the answer", async ({ page }) => {
      const state = await open(page, "parsed", (next) => { readyPlanning(next); next.analysisPolls = 1; });
      await primary(page).click();
      const dialog = page.getByRole("dialog", { name: "Send your checklist text to Claude?" });
      await expect(dialog.getByRole("checkbox", { name: pageBoxName, exact: true })).toBeChecked();
      await expect(dialog).toContainText("Opens https://fixture.test/ once on desktop and mobile, read-only.");
      await expect(dialog).toContainText("Claude gets the names of the elements it finds (never a picture)");
      await expect(dialog).toContainText("Nothing on the page is clicked or changed.");
      await noOverflow(page);
      await dialog.getByRole("button", { name: "Send and plan the checks" }).click();
      await expect.poll(() => state.analysisRequests.length).toBe(1);
      expect(state.analysisRequests[0].body).toEqual({ accept_text_transfer: true, read_page: true });
      await expect(pageLine(page)).toHaveText("Reading the page…");
      await expect(badge(page, "Plan ready to review")).toBeVisible({ timeout: 10000 });
      await expect(pageLine(page)).toHaveText("Claude saw the page: element names come from the page as it first loads.");
      await noOverflow(page);
    });

    test("page scan: an unticked box sends false and (an older server) the line says the page was not read", async ({ page }) => {
      const state = await open(page, "parsed", readyPlanning);
      await primary(page).click();
      const dialog = page.getByRole("dialog", { name: "Send your checklist text to Claude?" });
      await dialog.getByRole("checkbox", { name: pageBoxName, exact: true }).uncheck();
      await dialog.getByRole("button", { name: "Send and plan the checks" }).click();
      await expect.poll(() => state.analysisRequests.length).toBe(1);
      expect(state.analysisRequests[0].body).toEqual({ accept_text_transfer: true, read_page: false });
      await expect(badge(page, "Plan ready to review")).toBeVisible({ timeout: 10000 });
      await expect(pageLine(page)).toHaveText("The page was not read (you chose not to).");
    });

    const pageOutcomes: [PageOutcome, string | null][] = [
      ["partial", "The page was read for 2 of 3 parts of this plan."],
      ["missing", "The page could not be read. This plan comes from the checklist text only; plan again to retry."],
      ["target_origin_not_allowed", "The page was not read: its address is not in this project's allowed origins."],
      ["disabled", "Page reading is turned off on this server."],
      ["source_rejected", "The page was not read."],
      ["old", null],
    ];
    for (const [outcome, line] of pageOutcomes) {
      test(`page reading: result line for ${outcome}`, async ({ page }) => {
        await open(page, "parsed", (next) => { readyPlanning(next); next.pageRead.outcome = outcome; });
        await sendPlan(page);
        await expect(badge(page, "Plan ready to review")).toBeVisible({ timeout: 10000 });
        if (line) await expect(pageLine(page)).toHaveText(line);
        else await expect(pageLine(page)).toHaveCount(0);
        await noOverflow(page);
      });
    }

    // ---- Page scan (plan 20261223-2140-checklist-scan-first, phase 7). The mock sends no `scan` unless a spec sets `scan.mode`, which is an older server.
    test.describe("page scan", () => {
      test.use({ timezoneId: "UTC" });
      const scanSetup = (mode: ChecklistApiState["scan"]["mode"], extra: Partial<ChecklistApiState["scan"]> = {}) => (next: ChecklistApiState) => { readyPlanning(next); next.scan = { mode, unmatched: [], unsure: [], reason: null, ...extra }; };
      const planned = async (page: Page, setup: (next: ChecklistApiState) => void, ready: "Plan ready to review" | "Waiting for approval" = "Plan ready to review") => {
        const state = await open(page, "parsed", setup);
        await sendPlan(page);
        await expect(badge(page, ready)).toBeVisible({ timeout: 10000 });
        return state;
      };

      test("the line says the scan is running while planning goes on", async ({ page }) => {
        await open(page, "analyzing", (next) => { scanSetup("done")(next); next.analysisPolls = 1000; });
        await expect(pageLine(page)).toHaveText("Scanning the page… desktop done, mobile in progress.");
        await noOverflow(page);
      });

      test("the line says what a finished scan found, with the time", async ({ page }) => {
        await planned(page, scanSetup("done", { unmatched: [3, 9] }));
        await expect(pageLine(page)).toHaveText("Scanned 412 elements and 38 data requests on desktop and mobile, 25 Dec 2026 21:40.");
        await noOverflow(page);
      });

      test("the line says when only one screen could be scanned", async ({ page }) => {
        await planned(page, scanSetup("partial", { unmatched: [3, 9] }));
        await expect(pageLine(page)).toHaveText("Scanned 412 elements and 38 data requests on desktop only, 25 Dec 2026 21:40. The mobile screen could not be scanned, so rows that need it stay unmatched.");
      });

      for (const [reason, why] of [["timeout", "it did not finish loading in time"], ["load_failed", "it could not be opened"], ["too_large", "it is too large to scan"]] as const) {
        test(`the line says the scan failed: ${reason}`, async ({ page }) => {
          await planned(page, scanSetup("failed", { reason }));
          await expect(pageLine(page)).toHaveText(`The page could not be scanned: ${why}. This plan comes from the checklist text only and every row is written by hand; plan again to retry.`);
          // Every row is still there to describe by hand, and the old way of finding elements is still offered.
          await expect(primary(page)).toHaveText("Find the elements on the page");
        });
      }

      test("the line says the site is not allowed", async ({ page }) => {
        await planned(page, (next) => { scanSetup("none")(next); next.pageRead.outcome = "target_origin_not_allowed"; });
        await expect(pageLine(page)).toHaveText("The page was not scanned: its address is not in this project's allowed origins.");
      });

      test("the line says scanning is turned off on the server", async ({ page }) => {
        await planned(page, (next) => { scanSetup("none")(next); next.pageRead.outcome = "disabled"; });
        await expect(pageLine(page)).toHaveText("Page scanning is turned off on this server.");
      });

      test("the line says the person chose not to scan", async ({ page }) => {
        const state = await open(page, "parsed", scanSetup("none"));
        await primary(page).click();
        const dialog = page.getByRole("dialog", { name: "Send your checklist text to Claude?" });
        await dialog.getByRole("checkbox", { name: scanBox, exact: true }).uncheck();
        await dialog.getByRole("button", { name: "Send and plan the checks" }).click();
        await expect(badge(page, "Plan ready to review")).toBeVisible({ timeout: 10000 });
        expect(state.analysisRequests[0].body).toEqual({ accept_text_transfer: true, read_page: false });
        await expect(pageLine(page)).toHaveText("The page was not scanned (you chose not to).");
      });

      test("the line says the scan found no element", async ({ page }) => {
        await planned(page, scanSetup("empty"));
        await expect(pageLine(page)).toHaveText("The scan found no elements. The page may render only after sign-in, or needs longer to load. Describe the elements yourself, or plan again.");
        await noOverflow(page);
      });

      test("every row matched: planning ends in Waiting for approval, the scan line stays, and the card is the approval", async ({ page }) => {
        const requests = trackRequests(page);
        const state = await planned(page, scanSetup("done"), "Waiting for approval");
        await expect(pageLine(page)).toHaveText("Scanned 412 elements and 38 data requests on desktop and mobile, 25 Dec 2026 21:40.");
        await expect(card(page).getByRole("heading", { name: "Approve the plan" })).toBeVisible();
        await expect(card(page)).toContainText("Claude matched");
        await expect(primary(page)).toHaveText("Approve the plan");
        await expect(page.getByTestId("next-step-eyebrow")).toHaveText("Step 4 of 6 · Your turn");
        await settle(page);
        expect(state.resolveRequests).toEqual([]);
        expect(writes(requests)).toEqual([`POST /checklists/${checklistId}/analysis`]);
        await noOverflow(page);
      });

      test("rows Claude was not sure about: the card counts them and offers them", async ({ page }) => {
        await open(page, "resolved", (next) => { scanSetup("done", { unsure: [4, 6] })(next); next.analysisPolls = 0; next.viewer = { is_author: false, can_edit: true, can_decide: true, can_run: true }; });
        await expect(card(page).getByRole("heading", { name: "Check the 2 uncertain rows, then approve" })).toBeVisible();
        await expect(card(page)).toContainText('Open the 2 rows marked "Needs a look" and pick the right element from the crops.');
        await expect(primary(page)).toHaveText("Approve the plan");
        await expect(card(page).getByRole("button", { name: "Show the 2 rows" })).toBeVisible();
        await card(page).getByRole("button", { name: "Show the 2 rows" }).click();
        await expect(page.getByRole("checkbox", { name: /Needs a look/ }).first()).toBeChecked();
        await noOverflow(page);
      });

      test("rows left to find: the button says how many and starts one search only when pressed", async ({ page }) => {
        const requests = trackRequests(page);
        const state = await planned(page, scanSetup("done", { unmatched: [3, 9] }));
        await expect(card(page).getByRole("heading", { name: "2 elements are not matched yet" })).toBeVisible();
        await expect(primary(page)).toHaveText("Find the other 2 elements");
        await settle(page);
        expect(state.resolveRequests).toEqual([]);
        await primary(page).click();
        await expect.poll(() => state.resolveRequests.length).toBe(1);
        expect(requests.filter((entry) => entry === resolvePost)).toHaveLength(1);
        await expect(badge(page, "Waiting for approval")).toBeVisible({ timeout: 10000 });
        await expect(page.getByRole("button", { name: /^Find the (other|elements)/ })).toHaveCount(0);
      });

      for (const mode of ["old", "none"] as const) {
        test(`a checklist without a map (${mode === "old" ? "older server" : "scan none"}) keeps its cards, buttons and words`, async ({ page }) => {
          await open(page, "analyzed", (next) => { next.scan.mode = mode; });
          await expect(card(page).getByRole("heading", { name: "Review the plan, then find the elements" })).toBeVisible();
          await expect(primary(page)).toHaveText("Find the elements on the page");
          await expect(card(page)).not.toContainText("not matched yet");
          await open(page, "resolved", (next) => { next.scan.mode = mode; next.viewer = { is_author: false, can_edit: true, can_decide: true, can_run: true }; });
          await expect(card(page).getByRole("heading", { name: "Check the plan and approve it" })).toBeVisible();
          await expect(primary(page)).toHaveText("Approve plan");
          await expect(card(page)).not.toContainText("Claude matched");
          await expect(pageLine(page)).toHaveCount(0);
          await noOverflow(page);
        });
      }

      test("150 rows with a map: the table, the card and the line fit the screen", async ({ page }) => {
        await open(page, "resolved", (next) => { scanSetup("done", { unsure: [4, 6, 8] })(next); next.rowTotal = 150; next.viewer = { is_author: false, can_edit: true, can_decide: true, can_run: true }; });
        await expect(page.getByRole("tab", { name: "Plan (150)" })).toBeVisible();
        await expect(card(page).getByRole("heading", { name: /^Check the \d+ uncertain rows, then approve$/ })).toBeVisible();
        await expect(pageLine(page)).toContainText("Scanned 412 elements");
        await noOverflow(page);
      });

      test("the page map is its own route: a map when there is one, 404 when there is none", async ({ page }) => {
        const state = await open(page, "analyzed", (next) => { next.scan.mode = "done"; });
        // The review page itself reads the map once (the picker and the pictures need it), and only because there is one.
        await expect.poll(() => state.pageMapGets).toBe(1);
        const ask = () => page.evaluate(async (id) => { const response = await fetch(`/api/v1/checklists/${id}/page-map`); return { status: response.status, body: response.ok ? await response.json() : null }; }, checklistId);
        const found = await ask();
        expect(found.status).toBe(200);
        expect(found.body.elements.length).toBeGreaterThan(0);
        expect(found.body.requests).toHaveLength(3);
        state.scan.mode = "old";
        expect((await ask()).status).toBe(404);
        expect(state.pageMapGets).toBe(3);
      });
    });

    test.describe("element pictures and the picker (phase 8)", () => {
      test.use({ timezoneId: "UTC" });
      const mapped = (extra: Partial<ChecklistApiState["scan"]> = {}, rows?: number) => (next: ChecklistApiState) => { next.scan = { mode: "done", unmatched: [], unsure: [], reason: null, ...extra }; if (rows) next.rowTotal = rows; };
      const shot = async (page: Page, name: string) => { if (process.env.CHECKLIST_SHOTS) await page.waitForTimeout(700); if (process.env.CHECKLIST_SHOTS) await page.screenshot({ path: `${process.env.CHECKLIST_SHOTS}/${name}-${viewport.width}.png` }); };
      const crops = (page: Page, rowNo: number) => page.getByTestId(`crops-${rowNo}`);
      const sheetOf = (page: Page, rowNo: number) => page.getByRole("dialog", { name: `Row ${rowNo}` });
      const openSheet = async (page: Page, rowNo: number) => { await page.getByRole("button", { name: `Open row ${rowNo}`, exact: true }).click(); const sheet = sheetOf(page, rowNo); await expect(sheet).toBeVisible(); return sheet; };
      const choice = (sheet: Locator, name: string) => sheet.getByRole("radio", { name: new RegExp(`^link "${name}"`) });

      test("every matched row shows a picture for each screen: lazy, with alt text, at the size of the design, and 150 rows fit the screen", async ({ page }) => {
        await open(page, "resolved", mapped({ unsure: [4, 6] }, 150));
        await expect(page.getByRole("tab", { name: "Plan (150)" })).toBeVisible();
        await expect(crops(page, 1)).toBeVisible();
        await expect(crops(page, 1).getByTestId("crop-desktop")).toContainText("Desktop");
        await expect(crops(page, 1).getByTestId("crop-mobile")).toContainText("Mobile");
        const images = await page.evaluate(() => [...document.querySelectorAll("table img")].map((image) => ({ alt: image.getAttribute("alt") ?? "", lazy: image.getAttribute("loading") })));
        expect(images.length).toBeGreaterThan(100);
        expect(images.filter((image) => image.alt.trim() === "" || image.lazy !== "lazy")).toEqual([]);
        expect(await crops(page, 1).locator("img").first().getAttribute("alt")).toBe('Picture of the link "Item 1" on desktop, row 1');
        const box = await crops(page, 1).locator("img").first().boundingBox();
        expect(Math.round(box!.width)).toBe(112);
        expect(Math.round(box!.height)).toBe(64);
        await crops(page, 1).scrollIntoViewIfNeeded();
        await shot(page, "review-table");
        await noOverflow(page);
      });

      test("a check that runs on desktop only shows one picture, and a row the scan did not match shows words only", async ({ page }) => {
        await open(page, "analyzed", mapped({ unmatched: [12] }));
        await expect(crops(page, multiRows.hover).getByTestId("crop-desktop")).toBeVisible();
        await expect(crops(page, multiRows.hover).getByTestId("crop-mobile")).toHaveCount(0);
        await expect(crops(page, 12)).toHaveCount(0);
        await expect(rowOf(page, 12)).toContainText("Written by hand");
        await expect(rowOf(page, 12)).toContainText("Not matched yet");
      });

      test("an element that is on one screen only has an empty, labelled box for the other", async ({ page }) => {
        await open(page, "resolved", mapped({ oneScreen: [2] }));
        await expect(crops(page, 2).getByTestId("crop-desktop").locator("img")).toBeVisible();
        await expect(crops(page, 2).getByTestId("crop-mobile").getByTestId("crop-blank")).toHaveText("Not on mobile");
        await noOverflow(page);
      });

      test("a picture that does not load becomes the name of the element", async ({ page }) => {
        await open(page, "resolved", mapped({ broken: [1] }));
        // Pictures load lazily: the row has to be on screen before the browser asks for them.
        await crops(page, 1).scrollIntoViewIfNeeded();
        await expect(crops(page, 1).getByTestId("crop-failed")).toHaveCount(2);
        await expect(crops(page, 1).getByTestId("crop-failed").first()).toHaveText('link "Item 1"');
        await expect(crops(page, 1).locator("img")).toHaveCount(0);
        await expect(crops(page, 2).locator("img")).toHaveCount(2);
        await noOverflow(page);
      });

      test("a checklist without a page map has no pictures and no new badges", async ({ page }) => {
        for (const mode of ["old", "none"] as const) {
          const state = await open(page, "resolved", (next) => { next.scan.mode = mode; });
          await expect(page.getByRole("button", { name: "Open row 1", exact: true })).toBeVisible();
          await expect(page.locator("[data-testid^=crops-]")).toHaveCount(0);
          await expect(page.locator("table img")).toHaveCount(0);
          await expect(page.getByText("Not matched yet")).toHaveCount(0);
          await expect(page.getByText("Written by hand")).toHaveCount(0);
          // Its sheet is the sheet it always was: no picker, the hand fields are the way to describe the element.
          const sheet = await openSheet(page, 2);
          await expect(sheet.getByTestId("picker-1")).toHaveCount(0);
          await expect(sheet.getByLabel("Find it by, row 2")).toBeVisible();
          await page.keyboard.press("Escape");
          expect(state.pageMapGets).toBe(0);
        }
      });

      test("Needs a look shows the rows Claude was unsure about and the rows with no element, and its number is the number of rows shown", async ({ page }) => {
        await open(page, "analyzed", mapped({ unsure: [4, 8], unmatched: [6, 12] }));
        await expect(rowOf(page, 4)).toContainText("Claude is unsure (50%)");
        await expect(rowOf(page, 6)).toContainText("Not matched yet");
        const card = page.getByRole("button", { name: /^Needs a look: / });
        const number = Number(/: (\d+)/.exec(await card.getAttribute("aria-label") ?? "")?.[1]);
        expect(number).toBeGreaterThanOrEqual(4);
        await page.getByRole("checkbox", { name: "Needs a look" }).check();
        await expect(page.getByTestId("rows-shown")).toHaveText(`Showing ${number} of ${rowCount} rows`);
        for (const rowNo of [4, 6, 8, 12]) await expect(rowOf(page, rowNo)).toBeVisible();
        // A row matched with confidence is not in it.
        await expect(page.getByRole("button", { name: "Open row 1", exact: true })).toHaveCount(0);
        await expect(page.getByRole("button", { name: "Open row 2", exact: true })).toHaveCount(0);
        await noOverflow(page);
      });

      test("the picker offers Claude's pick first with both pictures; choosing another element and saving makes no search and the checklist stays resolved", async ({ page }) => {
        const requests = trackRequests(page);
        const state = await open(page, "resolved", mapped());
        const sheet = await openSheet(page, 2);
        const picker = sheet.getByTestId("picker-1");
        await expect(sheet.getByRole("group", { name: "Choose from the page" })).toBeVisible();
        const radios = picker.getByRole("radio");
        await expect(radios).toHaveCount(3);
        await expect(choice(picker, "Item 2")).toBeChecked();
        await expect(picker.getByTestId("choice-e2")).toContainText("best guess");
        await expect(picker.getByTestId("choice-e2")).toContainText("Footer, desktop and mobile");
        await expect(picker.getByTestId("choice-e2").getByTestId("crop-desktop")).toContainText("Desktop");
        await expect(picker.getByTestId("choice-e2").getByTestId("crop-mobile")).toContainText("Mobile");
        const alts = await sheet.evaluate((element) => [...element.querySelectorAll("img")].map((image) => image.getAttribute("alt") ?? ""));
        expect(alts.length).toBeGreaterThan(4);
        expect(alts.filter((alt) => alt.trim() === "")).toEqual([]);
        await picker.scrollIntoViewIfNeeded();
        await shot(page, "row-picker");
        await choice(picker, "Item 3").check();
        await expect(sheet.getByText("Not saved yet.")).toBeVisible();
        await sheet.getByRole("button", { name: "Save all changes (1)" }).click();
        await expect.poll(() => state.edits.length).toBe(1);
        expect(state.edits[0].rows).toHaveLength(1);
        expect(state.edits[0].rows[0].row_no).toBe(2);
        expect(state.edits[0].rows[0].plan.target).toEqual({ element: "e3", role: "link", name: "Item 3", within: "contentinfo" });
        await expect(crops(page, 2).locator("img").first()).toHaveAttribute("src", /crop-e3-desktop/);
        await settle(page);
        expect(state.resolveRequests).toEqual([]);
        expect(requests.filter((entry) => entry === resolvePost)).toEqual([]);
        expect(state.detail.state).toBe("resolved");
        expect(writes(requests)).toEqual([`PUT /checklists/${checklistId}/rows`]);
        await expect(badge(page, "Waiting for approval")).toBeVisible();
        await noOverflow(page);
      });

      test("searching the page finds an element by part of its name, ignoring capitals", async ({ page }) => {
        const state = await open(page, "resolved", mapped());
        const sheet = await openSheet(page, 2);
        const picker = sheet.getByTestId("picker-1");
        await picker.getByLabel("Not these? Search the page").fill("ITEM 196");
        await expect(picker.getByRole("radio")).toHaveCount(1);
        await choice(picker, "Item 196").check();
        await picker.getByLabel("Not these? Search the page").fill("no such thing");
        await expect(picker.getByRole("radio")).toHaveCount(0);
        await expect(picker).toContainText('No element on the page has "no such thing" in its name.');
        await picker.getByLabel("Not these? Search the page").fill("");
        // The three of the saved plan, and the one chosen from the search after them.
        await expect(picker.getByRole("radio")).toHaveCount(4);
        await expect(choice(picker, "Item 196")).toBeChecked();
        await sheet.getByRole("button", { name: "Save all changes (1)" }).click();
        await expect.poll(() => state.edits.length).toBe(1);
        expect(state.edits[0].rows[0].plan.target?.element).toBe("e196");
      });

      test("typing in Describe it yourself drops the element, and the card then offers the search", async ({ page }) => {
        const state = await open(page, "resolved", mapped());
        const sheet = await openSheet(page, 2);
        await expect(sheet.getByTestId("hand-1")).not.toHaveAttribute("open", "");
        await sheet.getByTestId("hand-1").getByText("Describe it yourself").click();
        await expect(sheet.getByLabel("Find it by, row 2")).toBeVisible();
        await sheet.getByLabel("Find it by, row 2").selectOption({ label: "The exact text it shows" });
        await sheet.getByLabel("Text, row 2", { exact: true }).fill("Contact us");
        await sheet.getByRole("button", { name: "Save all changes (1)" }).click();
        await expect.poll(() => state.edits.length).toBe(1);
        expect(state.edits[0].rows[0].plan.target).toEqual({ text: "Contact us" });
        expect(state.edits[0].rows[0].plan.target?.element).toBeUndefined();
        await page.keyboard.press("Escape");
        await expect(card(page).getByRole("heading", { name: "1 element is not matched yet" })).toBeVisible();
        await expect(primary(page)).toHaveText(/^Find the other 1 element/);
        expect(state.resolveRequests).toEqual([]);
      });

      test("typing the words of an element taken from the map clears the pick, and picking again clears what was typed", async ({ page }) => {
        const state = await open(page, "resolved", mapped());
        const sheet = await openSheet(page, 2);
        await sheet.getByTestId("hand-1").getByText("Describe it yourself").click();
        const name = sheet.getByLabel("Words on it, row 2", { exact: true });
        await expect(name).toHaveValue("Item 2");
        await name.fill("Item 2 changed");
        await expect(choice(sheet.getByTestId("picker-1"), "Item 2")).not.toBeChecked();
        await choice(sheet.getByTestId("picker-1"), "Item 3").check();
        await expect(name).toHaveValue("Item 3");
        await sheet.getByRole("button", { name: "Save all changes (1)" }).click();
        await expect.poll(() => state.edits.length).toBe(1);
        expect(state.edits[0].rows[0].plan.target).toEqual({ element: "e3", role: "link", name: "Item 3", within: "contentinfo" });
      });

      test("a row with several elements has one picker for each, and a choice changes only its own element", async ({ page }) => {
        const state = await open(page, "resolved", mapped());
        const sheet = await openSheet(page, multiRows.visible);
        const total = modelPlan(multiRows.visible).targets!.length;
        for (let at = 1; at <= total; at += 1) await expect(sheet.getByTestId(`picker-${at}`).getByRole("radio").first()).toBeVisible();
        await expect(sheet.getByTestId("picker-2")).toContainText("Element 2 on the page");
        await expect(sheet.getByTestId(`picker-${total + 1}`)).toHaveCount(0);
        await choice(sheet.getByTestId("picker-1"), "Item 1").check();
        await sheet.getByRole("button", { name: "Save all changes (1)" }).click();
        await expect.poll(() => state.edits.length).toBe(1);
        const targets = state.edits[0].rows[0].plan.targets!;
        expect(targets).toHaveLength(total);
        expect(targets[0].element).toBe("e1");
        expect(targets[1].element).toBe(`e${multiRows.visible}-1`);
        expect(targets[2].element).toBe(`e${multiRows.visible}-2`);
        await noOverflow(page);
      });

      test("a person who may not edit sees the chosen element and its pictures, and cannot change them", async ({ page }) => {
        const state = await open(page, "resolved", (next) => { mapped()(next); next.viewer = { is_author: false, can_edit: false, can_decide: true, can_run: false }; });
        const sheet = await openSheet(page, 2);
        const picker = sheet.getByTestId("picker-1");
        await expect(picker.getByRole("radio")).toHaveCount(1);
        await expect(choice(picker, "Item 2")).toBeChecked();
        await expect(choice(picker, "Item 2")).toBeDisabled();
        await expect(picker.getByText("This row cannot be changed now.")).toBeVisible();
        await expect(picker.getByTestId("crop-desktop").locator("img")).toBeVisible();
        await expect(picker.getByLabel("Not these? Search the page")).toHaveCount(0);
        // The pictures can still be enlarged.
        await picker.getByRole("button", { name: /^Enlarge picture of the link "Item 2" on desktop/ }).click();
        await expect(page.getByRole("dialog", { name: /^The link "Item 2" on desktop/ })).toBeVisible();
        await page.keyboard.press("Escape");
        await picker.scrollIntoViewIfNeeded();
        await shot(page, "row-picker-locked");
        expect(state.edits).toEqual([]);
        await noOverflow(page);
      });

      test("an empty page map says so and opens the hand fields", async ({ page }) => {
        await open(page, "resolved", mapped({ emptyMap: true }));
        const sheet = await openSheet(page, 2);
        const picker = sheet.getByTestId("picker-1");
        await expect(picker).toContainText("No element to pick from");
        await expect(picker).toContainText("The element chosen is no longer in the page map.");
        await expect(picker.getByRole("radio")).toHaveCount(0);
        await expect(sheet.getByTestId("hand-1")).toHaveAttribute("open", "");
        await expect(sheet.getByLabel("Find it by, row 2")).toBeVisible();
      });

      test("the picker works with the keyboard alone: arrows change the choice, Space chooses, Tab leaves the group", async ({ page }) => {
        const state = await open(page, "resolved", mapped());
        await page.getByRole("button", { name: "Open row 2", exact: true }).focus();
        await page.keyboard.press("Enter");
        const sheet = sheetOf(page, 2);
        await expect(sheet).toBeVisible();
        const radios = sheet.getByTestId("picker-1").getByRole("radio");
        await radios.first().focus();
        await expect(radios.first()).toBeChecked();
        await page.keyboard.press("ArrowDown");
        await expect(radios.nth(1)).toBeChecked();
        await expect(radios.nth(1)).toBeFocused();
        await radios.nth(2).focus();
        await page.keyboard.press("Space");
        await expect(radios.nth(2)).toBeChecked();
        await page.keyboard.press("Tab");
        expect(await page.evaluate(() => (document.activeElement as HTMLInputElement | null)?.type)).not.toBe("radio");
        expect(await page.evaluate(() => !!document.activeElement?.closest("[role=dialog]"))).toBe(true);
        expect(state.edits).toEqual([]);
        await noOverflow(page);
      });

      test("the Results screen still shows its screenshots after the dialog was shared with the crops", async ({ page }) => {
        await open(page, "done");
        await expect(resultsTab(page)).toBeVisible();
        const enlarge = page.getByRole("button", { name: /^Enlarge screenshot of row 2 on desktop/ });
        await expect(enlarge).toBeVisible();
        await expect(enlarge.locator("img")).toHaveAttribute("alt", "Screenshot of row 2 on desktop");
        await enlarge.click();
        await expect(page.getByRole("dialog", { name: /^Row 2 on desktop \(1280x720\): / })).toBeVisible();
        await expect(page.getByRole("img", { name: "Large screenshot of row 2 on desktop" })).toBeVisible();
      });
    });

    // ---- Phase 9 of checklist-scan-first: data requests from the map, the four new kinds, the approval line, the "changed since the scan" sentence.
    test.describe("data requests, new checks and the scan in the approval (phase 9)", () => {
      test.use({ timezoneId: "UTC" });
      const mapped = (extra: Partial<ChecklistApiState["scan"]> = {}, more: (next: ChecklistApiState) => void = () => {}) => (next: ChecklistApiState) => { next.scan = { mode: "done", unmatched: [], unsure: [], reason: null, ...extra }; more(next); };
      const decider = { is_author: false, can_edit: true, can_decide: true, can_run: true };
      const openSheet = async (page: Page, rowNo: number) => { await page.getByRole("button", { name: `Open row ${rowNo}`, exact: true }).click(); const sheet = page.getByRole("dialog", { name: `Row ${rowNo}` }); await expect(sheet).toBeVisible(); return sheet; };
      const requestControl = (sheet: Locator, rowNo: number) => sheet.getByLabel(`Which data request holds the text, row ${rowNo}`);
      const fieldControl = (sheet: Locator, rowNo: number) => sheet.getByLabel(`Which field of its reply, row ${rowNo}`);
      const tag = (control: Locator) => control.evaluate((element) => element.tagName);
      const MARK = "LEAK-MARK-4f81c2";
      const bodyHtml = (page: Page) => page.locator("body").innerHTML();
      const resultRow = (page: Page, rowNo: number) => page.getByRole("row").filter({ has: page.getByRole("button", { name: `See the plan of row ${rowNo}` }) });

      test("a network check on a checklist with a map picks its request from the map before anything was looked for", async ({ page }) => {
        const state = await open(page, "analyzed", mapped({ unmatched: [5] }));
        const sheet = await openSheet(page, 5);
        const control = sheet.getByLabel("Which data request to delay or block, row 5");
        expect(await tag(control)).toBe("SELECT");
        expect(await control.locator("optgroup").evaluateAll((groups) => groups.map((group) => [group.getAttribute("label"), [...group.querySelectorAll("option")].map((option) => option.textContent)]))).toEqual([
          ["Answered normally", ["GET /api/items · 200 · json", "GET /api/news · 200 · json"]],
          ["Answered with an error", ["POST /api/cart · 500 · json"]],
        ]);
        // The sentence about the search is gone: the list does not wait for one. The address that was stored stays in the list as it is.
        await expect(sheet).not.toContainText("The list appears after the elements were looked for");
        await expect(sheet).toContainText("Pick one of the requests the page made.");
        await expect(control).toHaveValue("https://fixture.test/api/items");
        await control.selectOption("/api/news");
        await sheet.getByRole("button", { name: "Save all changes (1)" }).click();
        await expect.poll(() => state.edits.length).toBe(1);
        expect(state.edits[0].rows[0].plan.params).toEqual({ url_pattern: "/api/news", state: "loading", expect_text: "Loading" });
        expect(state.resolveRequests).toEqual([]);
        await noOverflow(page);
      });

      test("a text that must match the data: choose the request, then a field of its reply; another request clears the field", async ({ page }) => {
        const state = await open(page, "analyzed", mapped());
        const sheet = await openSheet(page, newKindRows.text);
        const request = requestControl(sheet, newKindRows.text);
        const field = fieldControl(sheet, newKindRows.text);
        await expect(request).toHaveValue("/api/items");
        expect(await tag(field)).toBe("SELECT");
        expect(await field.locator("option").allTextContents()).toEqual(["Not set", "items[].title", "items[].price"]);
        await field.selectOption("items[].price");
        await expect(sheet).toContainText('shows the text of the field "items[].price" in the reply of "/api/items"');
        if (process.env.CHECKLIST_SHOTS) { await request.scrollIntoViewIfNeeded(); await page.waitForTimeout(500); await page.screenshot({ path: `${process.env.CHECKLIST_SHOTS}/request-settings-${viewport.width}.png` }); }
        // Another request: the field belongs to the first one, so it is cleared and the row cannot be saved until a field is chosen.
        await request.selectOption("/api/news");
        await expect(field).toHaveValue("");
        expect(await field.locator("option").allTextContents()).toEqual(["Not set", "news[].headline"]);
        await expect(sheet.getByText("Fill in: Which field of its reply.", { exact: true })).toBeVisible();
        await expect(sheet.getByRole("button", { name: "Save all changes (1)" })).toBeDisabled();
        // A request whose reply was not read has no field names: the field is typed, and the sheet says why.
        await request.selectOption("/api/cart");
        expect(await tag(field)).toBe("INPUT");
        await expect(sheet).toContainText("No field names were read for this request.");
        await request.selectOption("/api/news");
        await field.selectOption("news[].headline");
        await sheet.getByRole("button", { name: "Save all changes (1)" }).click();
        await expect.poll(() => state.edits.length).toBe(1);
        expect(state.edits[0].rows[0].row_no).toBe(newKindRows.text);
        expect(state.edits[0].rows[0].plan.params).toEqual({ url_pattern: "/api/news", field: "news[].headline" });
        await noOverflow(page);
      });

      test("the four new kinds: the table says what each checks, the sheet offers them, and a missing setting blocks the save with its reason", async ({ page }) => {
        const state = await open(page, "analyzed");
        const sentences: [number, string][] = [
          [newKindRows.requestOk, 'Checks that no data request fails while the page loads. Only requests whose address holds "/api/" are watched.'],
          [newKindRows.image, `Checks that the image "Item ${newKindRows.image}" has loaded.`],
          [newKindRows.link, `Checks that the link "Item ${newKindRows.link}" opens a page that works.`],
          [newKindRows.text, `Checks that the heading "Item ${newKindRows.text}" shows the text of the field "items[].title" in the reply of "/api/items".`],
        ];
        for (const [rowNo, sentence] of sentences) await expect(page.getByTestId(`row-sentence-${rowNo}`)).toHaveText(sentence);
        const sheet = await openSheet(page, newKindRows.image);
        const kind = sheet.getByLabel(`What must be true?, row ${newKindRows.image}`);
        await expect(kind).toHaveValue("image_loaded");
        const labels = await kind.locator("option").allTextContents();
        for (const label of ["No request fails when the page loads", "The image has loaded", "The link opens a page that works", "The text matches the data from the server"]) expect(labels).toContain(label);
        await expect(sheet).toContainText("This check needs no settings.");
        await kind.selectOption("api_text_match");
        await expect(sheet.getByText("Fill in: Which data request holds the text.", { exact: true })).toBeVisible();
        await expect(sheet.getByRole("button", { name: "Save all changes (1)" })).toBeDisabled();
        // Typed here: this checklist has no page map, so there is no list; the field waits for the request.
        const request = requestControl(sheet, newKindRows.image);
        const field = fieldControl(sheet, newKindRows.image);
        expect(await tag(request)).toBe("INPUT");
        expect(await tag(field)).toBe("SELECT");
        await expect(field).toBeDisabled();
        await expect(field).toContainText("Choose the data request first");
        await request.fill("/api/items");
        expect(await tag(field)).toBe("INPUT");
        await field.fill("items[].title");
        await sheet.getByRole("button", { name: "Save all changes (1)" }).click();
        await expect.poll(() => state.edits.length).toBe(1);
        expect(state.edits[0].rows[0].plan.check_kind).toBe("api_text_match");
        expect(state.edits[0].rows[0].plan.params).toEqual({ url_pattern: "/api/items", field: "items[].title" });
        // The page-level check needs no element: the sheet says the whole page is looked at, and its pattern is optional.
        await page.keyboard.press("Escape");
        const page2 = await openSheet(page, newKindRows.requestOk);
        await expect(page2).toContainText("This check looks at the whole page");
        await expect(page2.getByLabel(`Only the requests whose address holds this, row ${newKindRows.requestOk}`)).toHaveValue("/api/");
        await noOverflow(page);
      });

      test("several images in one row are allowed, several links are not", async ({ page }) => {
        await open(page, "analyzed");
        const sheet = await openSheet(page, newKindRows.image);
        await expect(sheet.getByRole("button", { name: `Add another element to row ${newKindRows.image}` })).toBeVisible();
        await sheet.getByRole("button", { name: `Add another element to row ${newKindRows.image}` }).click();
        await expect(sheet.getByTestId("element-2")).toBeVisible();
        await page.keyboard.press("Escape");
        const links = await openSheet(page, newKindRows.link);
        await expect(links.getByRole("button", { name: `Add another element to row ${newKindRows.link}` })).toHaveCount(0);
      });

      test("a checklist found before the scan keeps its list from the search, and a request that is not in the list stays chosen", async ({ page }) => {
        await open(page, "resolved", (next) => { next.viewer = decider; });
        const sheet = await openSheet(page, 5);
        const control = sheet.getByLabel("Which data request to delay or block, row 5");
        expect(await control.locator("option").allTextContents()).toEqual(["Not set", "https://fixture.test/api/items", "https://fixture.test/api/news"]);
        expect(await control.locator("optgroup").count()).toBe(0);
        await expect(sheet).toContainText("The list appears after the elements were looked for.");
      });

      test("the approval says how many rows were matched against the scan and when; without a map it says nothing about a scan", async ({ page }) => {
        const state = await open(page, "resolved", mapped({}, (next) => { next.viewer = decider; }));
        const matchedRows = state.rows.filter((row) => row.plan?.row_class === "check" && Object.values(row.resolve ?? {}).some((entry) => entry?.source === "scan")).length;
        expect(matchedRows).toBeGreaterThan(100);
        await primary(page).click();
        const dialog = approveDialog(page);
        await expect(dialog.getByTestId("approve-lines")).toContainText(`${matchedRows} rows were matched against a scan of the page from 25 Dec 2026 21:40.`);
        await noOverflow(page);
        await open(page, "resolved", (next) => { next.viewer = decider; });
        await primary(page).click();
        await expect(approveDialog(page).getByTestId("approve-lines")).toBeVisible();
        await expect(approveDialog(page)).not.toContainText("scan of the page");
        await noOverflow(page);
      });

      test("results: a row matched to the scan says the element changed since the scan; a row described by hand keeps the old sentence", async ({ page }) => {
        await open(page, "done", mapped());
        await expect(resultRow(page, 4)).toContainText("The element on the page changed since the scan");
        await expect(resultRow(page, 4)).not.toContainText("The element was not found on the page, or was found more than once.");
        await expect(resultRow(page, 2)).not.toContainText("changed since the scan");
        await open(page, "done", mapped({ unmatched: [4] }));
        await expect(resultRow(page, 4)).toContainText("The element was not found on the page, or was found more than once.");
        await expect(resultRow(page, 4)).not.toContainText("changed since the scan");
        await open(page, "done");
        await expect(resultRow(page, 4)).toContainText("The element was not found on the page, or was found more than once.");
        await noOverflow(page);
      });

      test("nothing from the reply of a request is shown: a value the map should not carry appears in no table, sheet, approval or result", async ({ page }) => {
        const state = await open(page, "analyzed", mapped({ leak: MARK }));
        await expect.poll(() => state.pageMapGets).toBeGreaterThan(0);
        await expect(page.getByTestId(`row-sentence-${newKindRows.text}`)).toBeVisible();
        expect(await bodyHtml(page), "review table").not.toContain(MARK);
        for (const rowNo of [5, newKindRows.text, newKindRows.requestOk]) {
          const sheet = await openSheet(page, rowNo);
          expect(await bodyHtml(page), `sheet of row ${rowNo}`).not.toContain(MARK);
          await page.keyboard.press("Escape");
          await expect(sheet).toBeHidden();
        }
        const settled = await open(page, "resolved", mapped({ leak: MARK }, (next) => { next.viewer = decider; }));
        await expect.poll(() => settled.pageMapGets).toBeGreaterThan(0);
        await primary(page).click();
        await expect(approveDialog(page).getByTestId("approve-lines")).toBeVisible();
        expect(await bodyHtml(page), "approval").not.toContain(MARK);
        // A finished checklist does not read the map at all (phase 8), so its screens cannot show what the map carries; the check is that nothing leaks in through the rows.
        await open(page, "done", mapped({ leak: MARK }));
        await expect(resultRow(page, 4)).toBeVisible();
        expect(await bodyHtml(page), "results").not.toContain(MARK);
        await planTab(page).click();
        expect(await bodyHtml(page), "plan of a finished checklist").not.toContain(MARK);
      });
    });

    test("a refused analysis says which condition failed and where to turn it on", async ({ page }) => {
      const state = await open(page, "parsed", (next) => { next.replies.analysis = conflict("dom_transfer_not_accepted"); });
      await primary(page).click();
      await page.getByRole("dialog", { name: "Send your checklist text to Claude?" }).getByRole("button", { name: "Send and plan the checks" }).click();
      const alert = page.getByRole("alert").filter({ hasText: "Claude cannot plan the checks yet" });
      await expect(alert).toContainText("Nobody has allowed sending text to Claude for your organisation yet. A Tenant admin can allow it");
      await expect(alert.getByRole("link", { name: "Open Vision settings" })).toHaveAttribute("href", "/agent?settings=vision");
      await expect(primary(page)).toBeEnabled();
      expect(state.detail.state).toBe("parsed");
      await noOverflow(page);
    });

    test("editing a class answers within 200 ms, saves only the changed row and keeps unsaved edits through a poll", async ({ page }) => {
      const state = await open(page, "analyzed", (next) => { next.resolvePolls = 1; });
      await expect(classSelect(page, 12)).toHaveValue("check");
      const elapsed = await page.evaluate(async () => {
        const select = document.querySelector<HTMLSelectElement>('select[aria-label="How row 12 is checked"]')!;
        const start = performance.now();
        Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")!.set!.call(select, "manual");
        select.dispatchEvent(new Event("change", { bubbles: true }));
        while (!document.body.innerText.includes("1 unsaved change")) {
          if (performance.now() - start > 3000) return Infinity;
          await new Promise((resolve) => requestAnimationFrame(resolve));
        }
        return performance.now() - start;
      });
      expect(elapsed).toBeLessThan(200);
      await expect(page.getByRole("button", { name: "Save changes (1)" })).toBeEnabled();
      await expect(page.getByRole("button", { name: "Find the elements on the page" })).toHaveCount(0);
      await expect(primary(page)).toHaveCount(0);

      // Undoing the edit clears it; making it again and saving sends one row.
      await classSelect(page, 12).selectOption("check");
      await expect(page.getByText("unsaved change")).toHaveCount(0);
      await classSelect(page, 12).selectOption("manual");
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      await expect(page.getByText("unsaved change")).toHaveCount(0);
      await expect(page.getByRole("button", { name: /^Save changes/ })).toHaveCount(0);
      expect(state.edits).toHaveLength(1);
      expect(state.edits[0].rows).toHaveLength(1);
      expect(state.edits[0].rows[0]).toMatchObject({ row_no: 12, plan: { row_no: 12, row_class: "manual", manual_reason: "other" } });
      await expect(classSelect(page, 12)).toHaveValue("manual");
      expect(state.resolveRequests).toEqual([]);

      // An edit made while the page is being read survives the refresh when the result arrives.
      await page.getByRole("button", { name: "Find the elements on the page" }).click();
      await expect(page.getByRole("progressbar", { name: "Resolve progress" })).toBeVisible();
      await classSelect(page, 14).selectOption("manual");
      await expect(page.getByText("1 unsaved change")).toBeVisible();
      await expect(page.getByRole("button", { name: "Save changes (1)" })).toBeDisabled();
      await expect(page.getByRole("region", { name: "Unsaved changes" })).toContainText("The page is being read for the plan as it was.");
      await expect(badge(page, "Waiting for approval")).toBeVisible({ timeout: 10000 });
      await expect(classSelect(page, 14)).toHaveValue("manual");
      await expect(page.getByText("1 unsaved change")).toBeVisible();
      await expect(page.getByRole("button", { name: "Save changes (1)" })).toBeEnabled();
      await noOverflow(page);
    });

    test("matched elements are read, polled until done and labelled per row", async ({ page }) => {
      const state = await open(page, "analyzed");
      await page.getByRole("button", { name: "Find the elements on the page" }).click();
      await expect.poll(() => state.resolveRequests.length).toBe(1);
      expect(state.resolveRequests[0].key).toMatch(/.+/);
      await expect(badge(page, "Waiting for approval")).toBeVisible({ timeout: 8000 });
      await expect(page.getByText("Found on the page").first()).toBeVisible();
      await expect(rowOf(page, 5)).toContainText("Found on the page");
      // By-hand and AI rows carry no "On the page" tag: nothing is looked for there.
      await expect(rowOf(page, 10)).not.toContainText("Found on the page");
      const asked = state.gets.resolve;
      await settle(page);
      expect(state.gets.resolve).toBe(asked);
      await noOverflow(page);
    });

    test("an old row without an automatic check is labelled as such", async ({ page }) => {
      await open(page, "resolved", (next) => { next.legacyRows = [5]; });
      await expect(rowOf(page, 5)).toContainText("No automatic check yet");
      await primary(page).click();
      await expect(page.getByRole("dialog", { name: "Approve this plan?" }).getByTestId("approve-lines")).toContainText(/1 of the automatic rows (has|have) no automatic check yet; (it is|they are) also marked as to be checked by hand\./);
      await page.keyboard.press("Escape");
      await noOverflow(page);
    });

    test("rows needing a description fix are labelled and the filters narrow the table", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.problemRows = problemRowNos; });
      await expect(page.getByText(/2 elements match/).first()).toBeVisible();
      await page.getByRole("checkbox", { name: "Needs a look" }).click();
      const attention = await page.getByTestId("rows-shown").innerText();
      expect(Number(/Showing (\d+)/.exec(attention)![1])).toBeLessThan(rowCount);
      await expect(page.getByRole("button", { name: "Open row 3", exact: true })).toBeVisible();
      await page.getByRole("checkbox", { name: "Needs a look" }).click();
      await page.getByRole("combobox", { name: "Order", exact: true }).selectOption("file");
      await page.getByRole("combobox", { name: "How it is checked", exact: true }).selectOption("agent");
      await expect(page.getByTestId("rows-shown")).toHaveText(`Showing ${state.rows.filter((row) => row.plan?.row_class === "agent").length} of ${rowCount} rows`);
      await page.getByRole("combobox", { name: "How it is checked", exact: true }).selectOption("all");
      await page.getByRole("combobox", { name: "Area", exact: true }).selectOption("Footer");
      await expect(page.getByRole("button", { name: "Open row 6", exact: true })).toHaveCount(1);
      await expect(page.getByRole("button", { name: "Open row 3", exact: true })).toHaveCount(0);
      await noOverflow(page);
    });

    test("every select, input and button in a table names its row", async ({ page }) => {
      await open(page, "analyzed");
      const unnamed = () => page.evaluate(() => [...document.querySelectorAll("table select, table input, table button")].filter((element) => !/row \d+/i.test(element.getAttribute("aria-label") ?? "")).length);
      expect(await unnamed()).toBe(0);
      const state = await open(page, "done");
      expect(state.detail.state).toBe("done");
      await expect(page.getByRole("table", { name: "Result of every row on desktop and mobile" })).toBeVisible();
      expect(await unnamed()).toBe(0);
    });

    test("a row opens with its words, an editor built from its own keys, and the matched element as plain text", async ({ page }) => {
      const state = await open(page, "resolved");
      await page.getByRole("button", { name: "Open row 7", exact: true }).click();
      const sheet = page.getByRole("dialog", { name: "Row 7" });
      await expect(sheet).toBeVisible();
      await expect(sheet).toContainText("Content of item 7");
      await expect(sheet).toContainText("Label 7");
      const desktop = sheet.getByTestId("matched-desktop");
      await expect(desktop).toContainText("Found on the page");
      await desktop.locator("summary", { hasText: "Technical details" }).click();
      await expect(desktop).toContainText("<script>window.__pwned = true</script>");
      expect((await desktop.locator("code").innerText()).length).toBeLessThanOrEqual(200);
      expect(await page.evaluate(() => (window as unknown as { __pwned?: boolean }).__pwned)).toBeUndefined();
      await expect(sheet.locator("script")).toHaveCount(0);
      await noOverflow(page);

      // Fields come from the plan: this row has two settings and a way to find the element.
      const interval = sheet.getByLabel("Time between slides, in milliseconds, row 7");
      await expect(interval).toHaveValue("3000");
      await expect(sheet.getByLabel("Must it stop while the mouse is over it?, row 7")).toHaveValue("true");
      await expect(sheet.getByLabel("Words on it, row 7")).toHaveValue("Item 7");
      await interval.fill("4500");
      await sheet.getByLabel("Words on it, row 7").fill("Seven");
      await expect(sheet.getByText("Not saved yet.")).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(sheet).toBeHidden();
      await expect(page.getByText("1 unsaved change")).toBeVisible();
      // An unknown viewer is not locked and is not asked to confirm.
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      await expect(page.getByText("unsaved change")).toHaveCount(0);
      expect(state.edits[0].rows).toEqual([{ row_no: 7, plan: { ...modelPlan(7), params: { interval_ms: 4500, pause_on_hover: true }, target: { role: "link", name: "Seven" } } }]);
      expect(typeof state.edits[0].rows[0].plan.params?.interval_ms).toBe("number");
    });

    test("row sheet: a target can be narrowed to one part of the page (D21)", async ({ page }) => {
      const state = await open(page, "analyzed");
      await page.getByRole("button", { name: "Open row 7", exact: true }).click();
      const sheet = page.getByRole("dialog", { name: "Row 7" });
      const part = sheet.getByLabel("Part of the page, row 7");
      await expect(part).toHaveValue("");
      await expect(sheet.getByText('We will look for: the link "Item 7"', { exact: true })).toBeVisible();
      await part.selectOption("outside");
      await expect(sheet.getByText('We will look for: the link "Item 7" outside the header, menu, main content, side panel and footer', { exact: true })).toBeVisible();
      await part.selectOption("main");
      await expect(sheet.getByText('We will look for: the link "Item 7" in the main content', { exact: true })).toBeVisible();
      // Changing how the element is found keeps the part (the kind of element is asked again, as before).
      await sheet.getByLabel("Find it by, row 7").selectOption("text");
      await expect(part).toHaveValue("main");
      await sheet.getByLabel("Find it by, row 7").selectOption("role_name");
      await sheet.getByLabel("Kind of element, row 7").selectOption("link");
      await expect(part).toHaveValue("main");
      await part.scrollIntoViewIfNeeded();
      if (process.env.CHECKLIST_SHOTS) await page.screenshot({ path: `${process.env.CHECKLIST_SHOTS}/within-sheet-${page.viewportSize()?.width === 390 ? "mobile" : "desktop"}.png` });
      await noOverflow(page);
      await page.keyboard.press("Escape");
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      await expect(page.getByText("unsaved change")).toHaveCount(0);
      expect(state.edits[0].rows[0].plan.target).toEqual({ name: "Item 7", within: "main", role: "link" });
      // "Anywhere on the page" removes the field again.
      await page.getByRole("button", { name: "Open row 7", exact: true }).click();
      await sheet.getByLabel("Part of the page, row 7").selectOption("");
      await page.keyboard.press("Escape");
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      await expect(page.getByText("unsaved change")).toHaveCount(0);
      expect(state.edits[1].rows[0].plan.target).toEqual({ role: "link", name: "Item 7" });
    });

    test("approve: the dialog summarises the plan and the decision carries the plan hash", async ({ page }) => {
      const state = await open(page, "resolved");
      const hash = expectedPlanHash(state);
      await primary(page).click();
      const dialog = page.getByRole("dialog", { name: "Approve this plan?" });
      const checks = state.rows.filter((row) => row.plan?.row_class === "check").length;
      const agents = state.rows.filter((row) => row.plan?.row_class === "agent").length;
      const manuals = state.rows.filter((row) => row.plan?.row_class === "manual" && row.plan.manual_reason !== "no_question").length;
      const lines = dialog.getByTestId("approve-lines");
      await expect(lines).toContainText(`${checks} rows are checked automatically, on desktop and on mobile`);
      await expect(lines).toContainText(`${agents} rows are for the AI agent`);
      await expect(lines).toContainText(`${manuals} rows stay with a person`);
      await expect(dialog).toContainText("If anyone edits a row afterwards, this approval is cancelled.");
      await expect(dialog).not.toContainText("Plan id");
      await noOverflow(page);
      await dialog.getByRole("button", { name: "Approve only" }).click();
      await expect(badge(page, "Approved, ready to run")).toBeVisible();
      expect(state.decisions).toEqual([{ approved: true, reason: null, plan_hash: hash }]);
      await expect(page.getByRole("button", { name: "Run on desktop and mobile" })).toBeEnabled();
    });

    test("approval refused because the approver is an author (second person required)", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.reviewerIsAuthor = true; next.secondPerson = "required"; });
      await primary(page).click();
      await page.getByRole("dialog", { name: "Approve this plan?" }).getByRole("button", { name: "Approve only" }).click();
      const alert = page.getByTestId("checklist-notice");
      await expect(alert).toContainText("You cannot approve your own checklist");
      await expect(alert).toContainText("Send them this page.");
      await expect(page.getByRole("dialog")).toHaveCount(0);
      expect(state.decisions).toHaveLength(1);
      // The card no longer offers Approve: the refusal is remembered for this visit.
      await expect(card(page).getByRole("heading", { name: "Ask a second person to approve" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Approve plan" })).toHaveCount(0);
      await noOverflow(page);
    });

    test("approval refused because the plan changed offers a reload", async ({ page }) => {
      await open(page, "resolved", (next) => { next.replies.decision = conflict("plan_changed"); });
      await primary(page).click();
      await page.getByRole("dialog", { name: "Approve this plan?" }).getByRole("button", { name: "Approve only" }).click();
      const changed = page.getByTestId("checklist-notice");
      await expect(changed).toContainText("The plan changed while you were looking");
      await expect(changed.getByRole("button", { name: "Reload" })).toBeVisible();
      await expect(page.getByText("You cannot approve your own checklist")).toHaveCount(0);
      await noOverflow(page);
    });

    test("approval answered with 404 says the role does not allow it", async ({ page }) => {
      await open(page, "resolved", (next) => { next.replies.decision = { status: 404, body: { detail: "Checklist resource not found." } }; });
      await primary(page).click();
      await page.getByRole("dialog", { name: "Approve this plan?" }).getByRole("button", { name: "Approve only" }).click();
      await expect(page.getByTestId("checklist-notice")).toContainText("Your role does not allow this");
      await noOverflow(page);
    });

    test("rows not found are listed and can be run on purpose", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.problemRows = problemRowNos; });
      await primary(page).click();
      const dialog = page.getByRole("dialog", { name: "Approve this plan?" });
      const notFound = dialog.getByTestId("approve-not-found");
      await expect(notFound).toContainText("2 rows were not found on the page, or were found more than once");
      await expect(notFound.getByRole("button", { name: "See row 3" })).toBeVisible();
      await expect(notFound.getByRole("button", { name: "See row 9" })).toBeVisible();
      await expect(dialog.getByRole("button", { name: "Approve only" })).toBeDisabled();
      await expect(dialog.getByRole("button", { name: "Approve and run the checks" })).toBeDisabled();
      await noOverflow(page);
      await dialog.getByRole("checkbox", { name: "Run these 2 rows anyway" }).click();
      await dialog.getByRole("button", { name: "Approve only" }).click();
      await expect(badge(page, "Approved, ready to run")).toBeVisible();
      expect(state.decisions).toEqual([{ approved: true, reason: null, plan_hash: expectedPlanHash(state), accept_unresolved: [3, 9] }]);
    });

    test("run, follow the progress, read the matrix, filter it and run the failed batches again", async ({ page }) => {
      const requests = trackRequests(page);
      const state = await open(page, "approved");
      await page.getByRole("button", { name: "Run on desktop and mobile" }).click();
      await expect.poll(() => state.runRequests.length).toBe(1);
      expect(state.runRequests[0].body).toEqual({});
      expect(state.runRequests[0].key).toMatch(/.+/);
      await expect(page.getByRole("progressbar", { name: "Run progress" })).toBeVisible();
      await expect(page.getByTestId("next-step-progress")).toHaveText("0 of 10 parts done");
      await expectActive(resultsTab(page));
      await noOverflow(page);
      await expect(badge(page, "Finished")).toBeVisible({ timeout: 8000 });
      await expectActive(resultsTab(page));
      // The default filter is applied again when the run changes from running to done.
      await expect(page.getByRole("combobox", { name: "Show", exact: true })).toHaveValue("problems");
      await page.getByRole("combobox", { name: "Show", exact: true }).selectOption("all");

      const matrix = page.getByRole("table", { name: "Result of every row on desktop and mobile" });
      for (const status of ["pass", "fail", "error", "na", "manual", "not_run", "agent_advisory"]) await expect(matrix.locator(`[data-status="${status}"]`).first()).toBeAttached();
      const total = counts(state);
      await expect(page.getByTestId("passed-count")).toHaveText(`${total.automaticPass} of the ${total.automatic} results of automatic checks passed (each check has two results, desktop and mobile).`);
      await expect(page.getByRole("list", { name: "Result counts" })).toContainText(`AI suggestion: ${total.agent_advisory}`);
      await noOverflow(page);

      // Evidence: the run, the screenshot (inline artifact route), the agent session; page text stays text.
      await expect(matrix.getByRole("link", { name: "Run details of row 2 on desktop" })).toHaveAttribute("href", `/runs/${runId}`);
      const shot = matrix.getByAltText("Screenshot of row 2 on desktop");
      await expect(shot).toHaveAttribute("src", new RegExp(`/api/v1/runs/${runId}/artifacts/${artifactId}$`));
      await expect.poll(() => shot.evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth > 0)).toBe(true);
      await expect(matrix.getByRole("link", { name: "What the AI agent did for row 17" })).toHaveAttribute("href", `/agent?vision=${sessionId}`);
      await expect(matrix.locator('[data-status="agent_advisory"]').first()).toContainText("AI suggestion");
      await expect(matrix.locator('[data-status="agent_advisory"]').first()).toContainText("Advice only. Not counted as a pass.");
      await expect(matrix.getByText(pageMessage, { exact: false }).first()).toBeVisible();
      expect(await page.evaluate(() => (window as unknown as { __pwned?: boolean }).__pwned)).toBeUndefined();
      await expect(matrix.locator("script")).toHaveCount(0);

      // The export is a plain link; its dependency on the result columns is stated.
      await expect(card(page).getByRole("link", { name: "Download the filled file" })).toHaveAttribute("href", new RegExp(`/api/v1/checklists/${checklistId}/export\\.xlsx$`));
      await expect(card(page)).toContainText("What was in those columns is replaced.");

      await page.getByRole("combobox", { name: "Show", exact: true }).selectOption("problems");
      await expect(matrix.getByRole("row")).toHaveCount(1 + 2);
      await page.getByRole("combobox", { name: "Show", exact: true }).selectOption("all");

      // Polling stopped at `done`, and only the aggregate endpoint was polled (never a single run).
      const asked = state.gets.results;
      await settle(page);
      expect(state.gets.results).toBe(asked);
      expect(requests.filter((entry) => /^GET \/runs\/[^/]+$/.test(entry))).toEqual([]);

      await expect(page.getByTestId("retry-line")).toContainText("https://fixture.test/");
      await page.getByRole("button", { name: "Retry the checks that did not finish" }).click();
      await expect.poll(() => state.runRequests.length).toBe(2);
      expect(state.runRequests[1].body).toEqual({ only_failed_batches: true });
      await expect(badge(page, "Checks running")).toBeVisible();
      await expect(badge(page, "Finished")).toBeVisible({ timeout: 8000 });
      await noOverflow(page);
    });

    test("while running, rows cannot be edited and progress is shown", async ({ page }) => {
      await open(page, "running", (next) => { next.resultsPolls = 1000; });
      await expect(card(page).getByRole("progressbar", { name: "Run progress" })).toBeVisible();
      await expect(page.getByTestId("next-step-progress")).toHaveText("0 of 10 parts done");
      await expect(page.getByLabel(/^How row \d+ is checked$/)).toHaveCount(0);
      await expect(page.getByRole("button", { name: /^Save changes/ })).toHaveCount(0);
      await expect(card(page).getByRole("heading", { name: "The checks are running" })).toBeVisible();
      await noOverflow(page);
    });

    test("a refused run or edit is worded", async ({ page }) => {
      await open(page, "approved", (state) => { state.replies.runs = conflict("plan_changed"); state.replies.edit = { status: 422, body: { detail: { code: "plan_rejected", row_no: 12, reason: "target_missing" } } }; });
      await page.getByRole("button", { name: "Run on desktop and mobile" }).click();
      await expect(page.getByTestId("checklist-notice")).toContainText("The plan changed while you were looking");
      // The rows are locked in state approved; unlock them first.
      await page.getByTestId("plan-lock").getByRole("button", { name: "Edit the plan" }).click();
      await classSelect(page, 12).selectOption("manual");
      await classSelect(page, 12).selectOption("check");
      await classSelect(page, 11).selectOption("manual");
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      await page.getByRole("dialog", { name: "Save and cancel the approval?" }).getByRole("button", { name: "Save and cancel the approval" }).click();
      const alert = page.getByTestId("checklist-notice");
      await expect(alert).toContainText("Row 12 could not be saved");
      await expect(alert).toContainText("Say how to find the element on the page.");
      await expect(alert.getByRole("button", { name: "Fix row 12" })).toBeVisible();
      await expect(page.getByText("1 unsaved change")).toBeVisible();
    });

    test("loading, no access and server failure have words", async ({ page }) => {
      const state = newChecklistApiState();
      seedChecklist(state, "analyzed");
      await installChecklistApi(page, dashboard!, state);
      let release!: () => void;
      const gate = new Promise<void>((resolve) => { release = resolve; });
      await page.route(`**/api/v1/checklists/${checklistId}`, async (route) => { await gate; await route.fallback(); });
      await page.goto(`${dashboard}/checklists/${checklistId}`);
      await expect(page.getByRole("region", { name: "Loading state" })).toContainText("Loading checklist");
      await noOverflow(page);
      release();
      await expect(page.getByRole("heading", { name: "Home", exact: true, level: 1 })).toBeVisible();

      await page.unroute(`**/api/v1/checklists/${checklistId}`);
      state.replies.detail = { status: 404, body: { detail: "Checklist resource not found." } };
      await page.reload();
      const denied = page.getByRole("alert", { name: "Error state" });
      await expect(denied).toContainText("Not available");
      await expect(denied).toContainText("You do not have access to this, or it does not exist.");
      await expect(page.getByRole("link", { name: "Back to checklists" })).toHaveAttribute("href", "/checklists");
      await noOverflow(page);

      state.replies.detail = { status: 503, body: { detail: "down" } };
      await page.reload();
      await expect(page.getByRole("alert", { name: "Error state" })).toContainText("The server is not responding");
      await noOverflow(page);
    });

    // ---- Stage 2: the production-safety rules (spec 3.9). Nothing here may be loosened.
    test("safety: opening the page in any state sends no POST and no PUT", async ({ page }) => {
      const requests = trackRequests(page);
      const state = await open(page, "parsed");
      for (const at of ["parsed", "analyzing", "analyzed", "resolved", "approved", "running", "done"] as ChecklistState[]) {
        seedChecklist(state, at);
        state.analysisGets = 0;
        state.resolveStarted = false;
        const before = requests.length;
        await page.reload();
        await expect(page.getByRole("heading", { name: "Home", exact: true, level: 1 })).toBeVisible();
        await expect(page.getByTestId("checklist-status")).toBeVisible();
        await page.waitForTimeout(1500);
        expect(requests.slice(before).some((entry) => entry.startsWith("GET /checklists/")), `${at}: the page read the checklist`).toBe(true);
        expect(writes(requests.slice(before)), `writes on opening in ${at}`).toEqual([]);
      }
    });

    test("no search starts by itself: planning ends with one box and only the analysis request was sent", async ({ page }) => {
      const requests = trackRequests(page);
      const state = await open(page, "parsed", readyPlanning);
      await primary(page).click();
      const dialog = page.getByRole("dialog", { name: "Send your checklist text to Claude?" });
      await expect(dialog.getByRole("checkbox")).toHaveCount(1);
      await dialog.getByRole("button", { name: "Send and plan the checks" }).click();
      await expect(badge(page, "Plan ready to review")).toBeVisible({ timeout: 10000 });
      await settle(page);
      expect(requests.filter((entry) => entry === resolvePost)).toEqual([]);
      expect(state.resolveRequests).toEqual([]);
      expect(writes(requests)).toEqual([`POST /checklists/${checklistId}/analysis`]);
      await expect(primary(page)).toHaveText("Find the elements on the page");
    });

    test("no search starts by itself: opening the page in state analyzed starts nothing, even with a tick the old build wrote", async ({ page }) => {
      const requests = trackRequests(page);
      const state = await open(page, "analyzed", () => {}, () => seedOldTick(page, "uploader@fixture.test"));
      await expect(primary(page)).toHaveText("Find the elements on the page");
      await settle(page);
      expect(requests.filter((entry) => entry === resolvePost)).toEqual([]);
      expect(state.resolveRequests).toEqual([]);
      expect(writes(requests)).toEqual([]);
    });

    for (const at of ["analyzed", "resolved"] as const) {
      test(`safety: a save in state ${at} sends one PUT and no POST`, async ({ page }) => {
        const requests = trackRequests(page);
        const state = await open(page, at);
        await classSelect(page, 12).selectOption("manual");
        await page.getByRole("button", { name: "Save changes (1)" }).click();
        await expect(page.getByText("unsaved change")).toHaveCount(0);
        await settle(page);
        expect(state.edits).toHaveLength(1);
        expect(requests.filter((entry) => entry.startsWith("PUT "))).toEqual([`PUT /checklists/${checklistId}/rows`]);
        expect(requests.filter((entry) => entry.startsWith("POST "))).toEqual([]);
        expect(state.resolveRequests).toEqual([]);
        await expect(primary(page)).toHaveText("Find the elements on the page");
      });
    }

    test("no search starts by itself: the page open while planning ends starts nothing, even with a fresh tick of the right requester from the old build", async ({ page }) => {
      const requests = trackRequests(page);
      const state = await open(page, "analyzing", (next) => { next.analysisPolls = 1; }, () => seedOldTick(page, "uploader@fixture.test"));
      await expect(badge(page, "Plan ready to review")).toBeVisible({ timeout: 12000 });
      await settle(page);
      expect(requests.filter((entry) => entry === resolvePost)).toEqual([]);
      expect(state.resolveRequests).toEqual([]);
      await expect(primary(page)).toHaveText("Find the elements on the page");
      await expect(page.getByTestId("checklist-status").filter({ hasText: "Looking on the page" })).toHaveCount(0);
    });

    test("no search starts by itself: the planning card promises none", async ({ page }) => {
      await open(page, "analyzing", (next) => { next.analysisPolls = 1000; });
      await expect(card(page)).toContainText("Claude is planning the checks");
      await expect(card(page)).not.toContainText("still open");
      await expect(card(page)).not.toContainText("as you asked");
    });

    test("coming back: a search that finished while the person was away shows step 4 and sends no POST", async ({ page }) => {
      const requests = trackRequests(page);
      const state = await open(page, "analyzed", (next) => { next.resolveStarted = true; next.resolvePolls = 0; });
      await expect(card(page).getByRole("heading", { name: "Check the plan and approve it" })).toBeVisible({ timeout: 10000 });
      await expect(primary(page)).toHaveText("Approve plan");
      await expect(page.getByTestId("next-step-eyebrow")).toHaveText("Step 4 of 6 · Your turn");
      await expect(badge(page, "Waiting for approval")).toBeVisible();
      expect(requests.some((entry) => entry === `GET /checklists/${checklistId}/resolve`)).toBe(true);
      await settle(page);
      expect(writes(requests)).toEqual([]);
      expect(state.resolveRequests).toEqual([]);
    });

    // ---- Stage 3: roles, fallbacks, plan tab, bulk, sheet, results (spec 3.4 to 3.15).
    const author = { is_author: true, can_edit: true, can_decide: true, can_run: true };
    const approver = { is_author: false, can_edit: true, can_decide: true, can_run: true };
    const reviewer = { is_author: false, can_edit: false, can_decide: true, can_run: false };
    const classCount = (state: ChecklistApiState, rowClass: string) => state.rows.filter((row) => row.plan?.row_class === rowClass).length;
    const rowIds = (page: Page) => page.evaluate(() => [...document.querySelectorAll("tr[data-row-id]")].map((element) => element.getAttribute("data-row-id")!));
    const idOf = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
    const approveDialog = (page: Page) => page.getByRole("dialog", { name: "Approve this plan?" });
    const rowsShown = (page: Page) => page.getByTestId("rows-shown");

    test("author (second person required): cannot approve, is told to ask a second person, and can walk the rows that need a fix", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.viewer = author; next.problemRows = problemRowNos; next.secondPerson = "required"; });
      await expect(card(page).getByRole("heading", { name: "Ask a second person to approve" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Approve plan" })).toHaveCount(0);
      await expect(primary(page)).toHaveText("Copy link for the second person");
      await expect(card(page).getByRole("button", { name: "Review the 2 rows that need a fix" })).toBeVisible();
      expect(state.decisions).toEqual([]);
      await card(page).getByRole("button", { name: "Review the 2 rows that need a fix" }).click();
      const sheet3 = page.getByRole("dialog", { name: "Row 3" });
      await expect(sheet3).toBeVisible();
      await sheet3.getByRole("button", { name: "Next row" }).click();
      await expect(page.getByRole("dialog", { name: "Row 9" })).toBeVisible();
      expect(state.decisions).toEqual([]);
      await noOverflow(page);
    });

    test("approver who may edit (second person required): rows are locked until asked, the card offers the automatic checks, saving warns", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.viewer = approver; next.secondPerson = "required"; });
      await expect(card(page).getByRole("heading", { name: "Check the plan and approve it" })).toBeVisible();
      await expect(card(page)).toContainText("What to check:");
      await expect(classSelect(page, 1)).toHaveCount(0);
      await card(page).getByRole("button", { name: `Show the ${classCount(state, "check")} automatic checks` }).click();
      await expect(page.getByRole("combobox", { name: "How it is checked", exact: true })).toHaveValue("check");
      await page.getByTestId("plan-lock").getByRole("button", { name: "Edit the plan" }).click();
      await classSelect(page, 12).selectOption("manual");
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      const dialog = page.getByRole("dialog", { name: "Save and give up approving?" });
      await expect(dialog).toBeVisible();
      expect(state.edits).toHaveLength(0);
      await dialog.getByRole("button", { name: "Save anyway" }).click();
      await expect(page.getByText("unsaved change")).toHaveCount(0);
      expect(state.edits).toHaveLength(1);
    });

    test("roles: a person who cannot decide or run is not offered the step", async ({ page }) => {
      await open(page, "resolved", (next) => { next.viewer = { ...approver, can_decide: false }; });
      await expect(badge(page, "Waiting for approval")).toBeVisible();
      await expect(page.getByRole("button", { name: "Approve plan" })).toHaveCount(0);
      await open(page, "approved", (next) => { next.viewer = { ...approver, can_run: false }; });
      await expect(badge(page, "Approved, ready to run")).toBeVisible();
      await expect(page.getByRole("button", { name: "Run on desktop and mobile" })).toHaveCount(0);
      await open(page, "resolved", (next) => { next.viewer = { ...approver, can_run: false }; });
      await primary(page).click();
      const dialog = approveDialog(page);
      await expect(dialog.getByRole("button", { name: "Approve plan" })).toBeVisible();
      await expect(dialog.getByRole("button", { name: "Approve only" })).toHaveCount(0);
      await expect(dialog.getByRole("button", { name: "Approve and run the checks" })).toHaveCount(0);
    });

    for (const at of ["resolved", "approved", "done"] as const) {
      test(`role Reviewer in state ${at}: the rows are locked and there is no way to unlock them`, async ({ page }) => {
        await open(page, at, (next) => { next.viewer = reviewer; });
        await expect(page.getByTestId("checklist-status")).toBeVisible();
        if (at === "done") await planTab(page).click();
        await expect(page.getByTestId("plan-lock")).toContainText("Your role cannot change rows.");
        await expect(page.getByRole("button", { name: "Edit the plan" })).toHaveCount(0);
        await expect(page.getByLabel(/^How row \d+ is checked$/)).toHaveCount(0);
        if (at === "resolved") await expect(card(page)).not.toContainText("Do not change rows yourself");
        await noOverflow(page);
      });
    }

    test("approve and run: one decision, then one run with an empty body, and the Results tab", async ({ page }) => {
      const state = await open(page, "resolved");
      await primary(page).click();
      await approveDialog(page).getByRole("button", { name: "Approve and run the checks" }).click();
      await expect.poll(() => state.runRequests.length).toBe(1);
      expect(state.decisions).toHaveLength(1);
      expect(state.runRequests[0].body).toEqual({});
      await expectActive(resultsTab(page));
      await expect(badge(page, "Finished")).toBeVisible({ timeout: 10000 });
      expect(state.runRequests).toHaveLength(1);
    });

    test("approve fallback: a 409 with more rows makes the dialog list all of them and the next request carries all", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.problemRows = problemRowNos; next.decisionReplies = [conflict("unresolved_rows", { row_nos: [12] })]; });
      await primary(page).click();
      const dialog = approveDialog(page);
      await dialog.getByRole("checkbox", { name: "Run these 2 rows anyway" }).check();
      await dialog.getByRole("button", { name: "Approve only" }).click();
      await expect.poll(() => state.decisions.length).toBe(1);
      expect(state.decisions[0].accept_unresolved).toEqual([3, 9]);
      await expect(dialog).toBeVisible();
      for (const n of [3, 9, 12]) await expect(dialog.getByRole("button", { name: `See row ${n}` })).toBeVisible();
      await expect(dialog).toContainText("The rows changed while this was open.");
      await expect(dialog.getByRole("checkbox", { name: "Run these 3 rows anyway" })).not.toBeChecked();
      await expect(dialog.getByRole("button", { name: "Approve only" })).toBeDisabled();
      await dialog.getByRole("checkbox", { name: "Run these 3 rows anyway" }).check();
      await dialog.getByRole("button", { name: "Approve only" }).click();
      await expect(badge(page, "Approved, ready to run")).toBeVisible();
      expect(state.decisions).toHaveLength(2);
      expect(state.decisions[1].accept_unresolved).toEqual([3, 9, 12]);
    });

    test("approve fallback: a 422 drops the rows the server does not hold from the list", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.problemRows = problemRowNos; next.decisionReplies = [{ status: 422, body: { detail: { code: "accept_unresolved_invalid", row_nos: [9] } } }]; });
      await primary(page).click();
      const dialog = approveDialog(page);
      await dialog.getByRole("checkbox", { name: "Run these 2 rows anyway" }).check();
      await dialog.getByRole("button", { name: "Approve only" }).click();
      await expect.poll(() => state.decisions.length).toBe(1);
      await expect(dialog).toBeVisible();
      await expect(dialog.getByRole("button", { name: "See row 3" })).toBeVisible();
      await expect(dialog.getByRole("button", { name: "See row 9" })).toHaveCount(0);
      await expect(dialog).toContainText("The rows changed while this was open.");
      await dialog.getByRole("checkbox", { name: "Run this row anyway" }).check();
      await dialog.getByRole("button", { name: "Approve only" }).click();
      await expect.poll(() => state.decisions.length).toBeGreaterThanOrEqual(2);
      expect(state.decisions[1].accept_unresolved).toEqual([3]);
    });

    test("readiness: Claude not allowed to receive text blocks planning until it is fixed and checked again", async ({ page }) => {
      const state = await open(page, "parsed", (next) => { next.visionPolicy = { status: 200, body: notAcceptedPolicy }; next.visionProviders = { status: 200, body: readyProviders }; });
      await expect(card(page).getByRole("heading", { name: "Claude cannot plan the checks yet" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Plan the checks with Claude" })).toHaveCount(0);
      await expect(card(page).getByRole("link", { name: "Open Vision settings" })).toHaveAttribute("href", "/agent?settings=vision");
      expect(state.analysisRequests).toHaveLength(0);
      state.visionPolicy = { status: 200, body: readyPolicy };
      await card(page).getByRole("button", { name: "Check again" }).click();
      await expect(page.getByRole("button", { name: "Plan the checks with Claude" })).toBeVisible();
      expect(state.analysisRequests).toHaveLength(0);
    });

    test("failed planning is worded and offers Try again", async ({ page }) => {
      await open(page, "parsed", (next) => { readyPlanning(next); next.detail.failure_reason = "bridge_model_unavailable"; });
      await expect(card(page).getByRole("heading", { name: "Claude could not plan the checks" })).toBeVisible();
      await expect(card(page)).toContainText("The Claude model is not available for the account this platform uses. Ask the person who runs this platform to check the Claude sign-in, then try again.");
      await expect(primary(page)).toHaveText("Try again");
    });

    // ---- Plan again with Claude (plan 20261222-2110-checklist-replan, AC9).
    const replanButton = (page: Page) => page.getByRole("button", { name: "Plan again with Claude", exact: true });
    const replanDialog = (page: Page) => page.getByRole("dialog", { name: "Plan again with Claude?" });
    const ableToPlan = (next: ChecklistApiState) => { readyPlanning(next); next.viewer = author; };
    const confirmReplan = async (page: Page) => {
      await replanButton(page).click();
      await replanDialog(page).getByRole("button", { name: "Send and plan again" }).click();
    };

    test("replan: offered only in analyzed, resolved, approved and done, and only to someone who may edit", async ({ page }) => {
      for (const at of ["analyzed", "resolved", "approved", "done"] as ChecklistState[]) {
        await open(page, at, ableToPlan);
        await planTab(page).click();
        await expect(replanButton(page), at).toBeVisible();
        await expect(replanButton(page), at).toBeEnabled();
      }
      for (const at of ["parsed", "analyzing", "running"] as ChecklistState[]) {
        await open(page, at, ableToPlan);
        await expect(replanButton(page), at).toHaveCount(0);
      }
      await open(page, "analyzed", (next) => { readyPlanning(next); next.viewer = reviewer; });
      await expect(replanButton(page)).toHaveCount(0);
      await open(page, "analyzed", readyPlanning);
      await expect(replanButton(page), "viewer unknown").toHaveCount(0);
    });

    test("replan: unsaved changes switch the button off and say why", async ({ page }) => {
      const state = await open(page, "analyzed", ableToPlan);
      await expect(replanButton(page)).toBeEnabled();
      await classSelect(page, 12).selectOption("manual");
      await expect(replanButton(page)).toBeDisabled();
      await expect(page.getByTestId("replan-lock")).toContainText("Save or discard your unsaved changes first");
      await expect(replanButton(page)).toHaveAccessibleDescription(/Save or discard/);
      await noOverflow(page);
      await page.getByRole("button", { name: "Discard changes" }).click();
      await page.getByRole("dialog", { name: "Discard your changes?" }).getByRole("button", { name: "Discard changes" }).click();
      await expect(replanButton(page)).toBeEnabled();
      expect(state.analysisRequests).toHaveLength(0);
    });

    test("replan: the dialog explains it, counts rows, sends one POST with the acknowledgement and a fresh key, and progress follows", async ({ page }) => {
      const requests = trackRequests(page);
      const state = await open(page, "analyzed", ableToPlan);
      // Two rows were changed by a person: they are kept, the rest goes to Claude.
      for (const n of [2, 3]) Object.assign(state.rows[n - 1], { plan_source: "human" });
      await page.reload();
      await expect(replanButton(page)).toBeVisible();
      await replanButton(page).click();
      const dialog = replanDialog(page);
      await expect(dialog).toContainText(`${rowCount - 2} rows will be sent to Claude. 2 rows you changed are kept.`);
      await expect(dialog).toContainText("Rows you changed yourself are kept exactly as they are");
      await expect(dialog).toContainText("Rows Claude proposed before are proposed again");
      await expect(dialog).toContainText("approved again");
      await expect(dialog).toContainText("Results that were already produced are not deleted");
      await expect(dialog).toContainText("is sent to Claude");
      await expect(dialog.getByRole("checkbox")).toHaveCount(1);
      await expect(dialog.getByRole("checkbox", { name: scanBox, exact: true })).toBeChecked();
      await noOverflow(page);
      await dialog.getByRole("button", { name: "Cancel" }).click();
      expect(state.analysisRequests).toHaveLength(0);
      await confirmReplan(page);
      await expect.poll(() => state.analysisRequests.length).toBe(1);
      expect(state.analysisRequests[0].body).toEqual({ accept_text_transfer: true, read_page: true });
      expect(state.analysisRequests[0].key).toMatch(/.+/);
      await expect(page.getByRole("progressbar", { name: "Analysis progress" })).toBeVisible();
      // Only the rows sent are counted, so the total is smaller than the table.
      await expect(page.getByTestId("next-step-progress")).toHaveText(`0 of ${rowCount - 2} rows planned`);
      await expect(badge(page, "Plan ready to review")).toBeVisible({ timeout: 10000 });
      await settle(page);
      expect(writes(requests)).toEqual([`POST /checklists/${checklistId}/analysis`]);
      // The search is not started by planning again, and the failure notice is absent after a success.
      expect(state.resolveRequests).toEqual([]);
      await expect(page.getByTestId("replan-failed")).toHaveCount(0);
      await expect(classSelect(page, 2)).toBeVisible();
      // A second press is a second request with a different key.
      await confirmReplan(page);
      await expect.poll(() => state.analysisRequests.length).toBe(2);
      expect(state.analysisRequests[1].key).not.toBe(state.analysisRequests[0].key);
      await expect(badge(page, "Plan ready to review")).toBeVisible({ timeout: 10000 });
    });

    test("replan: 409 nothing_to_replan and checklist_running are worded", async ({ page }) => {
      const state = await open(page, "analyzed", ableToPlan);
      for (const row of state.rows) row.plan_source = "human";
      await page.reload();
      await expect(replanButton(page)).toBeVisible();
      await confirmReplan(page);
      const notice = page.getByTestId("checklist-notice");
      await expect(notice).toContainText("Nothing to plan again");
      await expect(notice).toContainText("Every row was changed by a person");
      expect(state.analysisRequests).toHaveLength(1);
      state.replies.analysis = conflict("checklist_running");
      await confirmReplan(page);
      await expect(notice).toContainText("The checks are still running");
      await noOverflow(page);
    });

    test("replan: a failed planning again says so with the reason and the earlier plan stays usable", async ({ page }) => {
      const requests = trackRequests(page);
      const state = await open(page, "analyzed", (next) => { ableToPlan(next); next.replan.failWith = "bridge_offline"; });
      // A failed planning starts no search.
      await confirmReplan(page);
      const failed = page.getByTestId("replan-failed");
      await expect(failed).toBeVisible({ timeout: 10000 });
      await expect(failed).toContainText("Planning again stopped part-way");
      await expect(failed).toContainText("Claude was not connected");
      await expect(failed).toContainText("Your earlier plan is still here and can be used");
      await expect(badge(page, "Plan ready to review")).toBeVisible();
      await expect(classSelect(page, 1)).toHaveValue("check");
      await expect(classSelect(page, 10)).toHaveValue("manual");
      await expect(replanButton(page)).toBeEnabled();
      // Planning ending in failure must not start the search, ticked or not.
      expect(state.resolveRequests).toEqual([]);
      await noOverflow(page);
      // The notice survives a reload: it is read from GET /analysis, not remembered by the page.
      await page.reload();
      await expect(page.getByTestId("replan-failed")).toBeVisible();
      await expect(classSelect(page, 1)).toHaveValue("check");
      await settle(page);
      expect(state.resolveRequests).toEqual([]);
      expect(requests.filter((entry) => entry === resolvePost)).toEqual([]);
    });

    test("replan: succeeding starts no search", async ({ page }) => {
      const requests = trackRequests(page);
      const state = await open(page, "analyzed", ableToPlan);
      await confirmReplan(page);
      await expect(badge(page, "Plan ready to review")).toBeVisible({ timeout: 10000 });
      await settle(page);
      expect(state.resolveRequests).toEqual([]);
      expect(requests.filter((entry) => entry === resolvePost)).toEqual([]);
    });

    test("replan: a failed first planning is still the card's, not the notice", async ({ page }) => {
      await open(page, "parsed", (next) => { readyPlanning(next); next.viewer = author; next.detail.failure_reason = "bridge_offline"; });
      await expect(page.getByTestId("replan-failed")).toHaveCount(0);
      await expect(card(page)).toContainText("Claude could not plan the checks");
    });

    test("plan tab: overview filters, sentences, search, order, notes and the page filter", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.problemRows = problemRowNos; });
      const agents = classCount(state, "agent");
      expect(agents).toBeGreaterThan(0);
      await page.getByRole("button", { name: `AI suggestion: ${agents} rows` }).click();
      await expect(rowsShown(page)).toHaveText(`Showing ${agents} of ${rowCount} rows`);
      await page.getByRole("button", { name: `AI suggestion: ${agents} rows` }).click();
      await expect(rowsShown(page)).toHaveText(`Showing ${rowCount} of ${rowCount} rows`);
      await expect(page.getByTestId("row-sentence-1")).toBeVisible();
      await expect(page.getByTestId("row-sentence-1")).not.toHaveText("");
      await page.getByRole("searchbox", { name: "Search rows" }).fill("item 12");
      await expect(page.getByRole("button", { name: "Open row 12", exact: true })).toBeVisible();
      const narrowed = Number(/Showing (\d+)/.exec(await rowsShown(page).innerText())![1]);
      expect(narrowed).toBeLessThan(rowCount);
      expect(narrowed).toBeGreaterThan(0);
      await page.getByRole("searchbox", { name: "Search rows" }).fill("");
      await page.getByRole("combobox", { name: "Order", exact: true }).selectOption("attention");
      const ids = await rowIds(page);
      expect(ids.slice(0, 2)).toEqual([idOf(3), idOf(9)]);
      await expect(page.getByTestId("by-hand-note")).toBeVisible();
      await expect(page.getByTestId("by-hand-note")).toContainText("to compare with the design");
      await expect(page.getByTestId("pages-note")).toHaveCount(0);
      await expect(page.getByRole("combobox", { name: "Page", exact: true })).toHaveCount(0);
    });

    test("plan tab: a file that names several pages shows the note and the page filter", async ({ page }) => {
      await open(page, "analyzed", (next) => { next.pages = ["Home", "About"]; });
      await expect(page.getByTestId("pages-note")).toBeVisible();
      const select = page.getByRole("combobox", { name: "Page", exact: true });
      await expect(select).toBeVisible();
      await select.selectOption("About");
      const shown = Number(/Showing (\d+)/.exec(await rowsShown(page).innerText())![1]);
      expect(shown).toBeLessThan(rowCount);
      expect(shown).toBe(rowCount / 2);
    });

    test("bulk: select the rows that need a look, change them to by hand and save at once", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.problemRows = problemRowNos; });
      await page.getByRole("checkbox", { name: "Needs a look" }).check();
      const total = Number(/Showing (\d+)/.exec(await rowsShown(page).innerText())![1]);
      expect(total).toBeGreaterThan(1);
      const shownNos = (await rowIds(page)).map((id) => Number(id.slice(-12)));
      await page.getByRole("checkbox", { name: `Select all ${total} rows shown` }).check();
      await page.getByRole("combobox", { name: "Change to", exact: true }).selectOption("manual");
      await page.getByRole("combobox", { name: "Reason", exact: true }).selectOption("needs_account");
      await page.getByRole("button", { name: `Apply to ${total} rows` }).click();
      const changed = state.rows.filter((row) => shownNos.includes(row.row_no) && !(row.plan?.row_class === "manual" && row.plan.manual_reason === "needs_account")).length;
      await expect(page.getByText(/rows? changed to .*Not saved yet/).first()).toBeVisible();
      await page.getByRole("button", { name: `Save changes (${changed})` }).click();
      await expect.poll(() => state.edits.length).toBe(1);
      const sent = state.edits[0].rows;
      expect(sent).toHaveLength(changed);
      for (const item of sent) { expect(item.plan.row_class).toBe("manual"); expect(item.plan.manual_reason).toBe("needs_account"); expect(shownNos).toContain(item.row_no); }
    });

    test("unsaved bar: discard, a row with a gap, and a row that stays where it is while it is edited", async ({ page }) => {
      const state = await open(page, "analyzed");
      await classSelect(page, 12).selectOption("manual");
      await expect(page.getByText("1 unsaved change")).toBeVisible();
      await page.getByRole("button", { name: "Discard changes" }).click();
      await page.getByRole("dialog", { name: "Discard your changes?" }).getByRole("button", { name: "Discard changes" }).click();
      await expect(page.getByText("unsaved change")).toHaveCount(0);
      await expect(classSelect(page, 12)).toHaveValue("check");

      const before = await rowIds(page);
      expect(before).toContain(idOf(150));
      await classSelect(page, 150).selectOption("agent");
      const bar = page.getByRole("region", { name: "Unsaved changes" });
      await expect(bar).toContainText("Row 150: Write what the AI agent should try.");
      await expect(bar.getByRole("button", { name: "Save changes (1)" })).toBeDisabled();
      expect(await rowIds(page)).toEqual(before);
      await bar.getByRole("button", { name: "Fix row 150" }).click();
      await expect(page.getByRole("dialog", { name: "Row 150" })).toBeVisible();
      expect(state.edits).toEqual([]);
    });

    test("rows keep every edit and every tick when other rows change", async ({ page }) => {
      // Fixture: rows 12, 13, 14, 15 are saved as automatic checks; row 20 is saved as by hand.
      const state = await open(page, "analyzed");
      const tick = (n: number) => page.getByRole("checkbox", { name: `Select row ${n}`, exact: true });
      const unsaved = (n: number) => page.getByTestId(`row-unsaved-${n}`);
      const selected = (n: number) => page.getByText(n === 1 ? "1 row selected" : `${n} rows selected`, { exact: true });
      await classSelect(page, 12).selectOption("manual");
      await classSelect(page, 13).selectOption("agent");
      await classSelect(page, 14).selectOption("manual");
      await expect(page.getByRole("button", { name: "Save changes (3)" })).toBeVisible();
      for (const n of [12, 13, 14]) await expect(unsaved(n)).toBeVisible();

      await classSelect(page, 13).selectOption("check");
      await expect(page.getByRole("button", { name: "Save changes (2)" })).toBeVisible();
      await expect(unsaved(13)).toHaveCount(0);
      await expect(unsaved(12)).toBeVisible();
      await expect(unsaved(14)).toBeVisible();

      for (const n of [12, 13, 20]) await tick(n).check();
      await expect(selected(3)).toBeVisible();
      await tick(13).uncheck();
      await expect(selected(2)).toBeVisible();
      await expect(tick(12)).toBeChecked();
      await expect(tick(20)).toBeChecked();
      await expect(tick(13)).not.toBeChecked();

      await classSelect(page, 15).selectOption("manual");
      await expect(page.getByRole("button", { name: "Save changes (3)" })).toBeVisible();
      await classSelect(page, 15).selectOption("check");
      await expect(page.getByRole("button", { name: "Save changes (2)" })).toBeVisible();
      await expect(unsaved(15)).toHaveCount(0);
      await expect(tick(12)).toBeChecked();
      await expect(tick(20)).toBeChecked();
      await expect(tick(13)).not.toBeChecked();
      await expect(selected(2)).toBeVisible();

      const search = page.getByRole("searchbox", { name: "Search rows" });
      await search.fill("item 12");
      await expect(rowsShown(page)).not.toHaveText(`Showing ${rowCount} of ${rowCount} rows`);
      await search.fill("");
      await expect(rowsShown(page)).toHaveText(`Showing ${rowCount} of ${rowCount} rows`);
      await expect(page.getByText("rows selected")).toHaveCount(0);
      await expect(page.getByRole("checkbox", { name: /^Select row \d+$/ }).and(page.locator(":checked"))).toHaveCount(0);
      await tick(12).check();
      await expect(selected(1)).toBeVisible();

      await page.getByRole("button", { name: "Discard changes" }).click();
      await page.getByRole("dialog", { name: "Discard your changes?" }).getByRole("button", { name: "Discard changes" }).click();
      await expect(page.getByText("unsaved change")).toHaveCount(0);
      await expect(page.getByTestId(/^row-unsaved-/)).toHaveCount(0);
      await expect(page.getByRole("checkbox", { name: /^Select row \d+$/ }).and(page.locator(":checked"))).toHaveCount(0);
      await expect(page.getByText("rows selected")).toHaveCount(0);
      await expect(page.getByText("1 row selected")).toHaveCount(0);
      expect(state.edits).toEqual([]);
    });

    test("row sheet: Next and Previous keep the edit, Save all sends it, and the exact text way sends only text", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.problemRows = problemRowNos; });
      await page.getByRole("checkbox", { name: "Needs a look" }).check();
      await page.getByRole("combobox", { name: "Order", exact: true }).selectOption("attention");
      await page.getByRole("button", { name: "Open row 3", exact: true }).click();
      const sheet3 = page.getByRole("dialog", { name: "Row 3" });
      await expect(sheet3.getByRole("button", { name: "Previous row" })).toBeDisabled();
      await sheet3.getByLabel("Find it by, row 3").selectOption({ label: "The exact text it shows" });
      await sheet3.getByLabel("Text, row 3", { exact: true }).fill("Contact us");
      await expect(sheet3.getByText("Not saved yet.")).toBeVisible();
      await sheet3.getByRole("button", { name: "Next row" }).click();
      const sheet9 = page.getByRole("dialog", { name: "Row 9" });
      await expect(sheet9).toBeVisible();
      await sheet9.getByRole("button", { name: "Previous row" }).click();
      await expect(page.getByRole("dialog", { name: "Row 3" }).getByLabel("Text, row 3", { exact: true })).toHaveValue("Contact us");
      await page.getByRole("dialog", { name: "Row 3" }).getByRole("button", { name: "Save all changes (1)" }).click();
      await expect.poll(() => state.edits.length).toBe(1);
      expect(state.edits[0].rows).toHaveLength(1);
      expect(state.edits[0].rows[0].row_no).toBe(3);
      expect(state.edits[0].rows[0].plan.target).toEqual({ text: "Contact us" });
    });

    test("row sheet: a network check picks the request from a list and keeps its other settings", async ({ page }) => {
      const state = await open(page, "resolved");
      await page.getByRole("button", { name: "Open row 5", exact: true }).click();
      const sheet = page.getByRole("dialog", { name: "Row 5" });
      const control = sheet.getByLabel("Which data request to delay or block, row 5");
      expect(await control.evaluate((element) => element.tagName)).toBe("SELECT");
      // A checklist without a page map: the list comes from the search, and the sheet still says so.
      await expect(sheet).toContainText("Pick one of the requests the page made. The list appears after the elements were looked for.");
      await control.selectOption("https://fixture.test/api/news");
      await sheet.getByRole("button", { name: "Save all changes (1)" }).click();
      await expect.poll(() => state.edits.length).toBe(1);
      const params = state.edits[0].rows[0].plan.params!;
      expect(state.edits[0].rows[0].row_no).toBe(5);
      expect(params.url_pattern).toBe("https://fixture.test/api/news");
      expect(params.state).toBe("loading");
      expect(params.expect_text).toBe("Loading");
    });

    test("results: run everything again asks first, then sends an empty body", async ({ page }) => {
      const state = await open(page, "done");
      await page.getByRole("button", { name: "Run everything again" }).click();
      const dialog = page.getByRole("dialog", { name: "Run all checks again?" });
      await expect(dialog).toContainText("https://fixture.test/");
      expect(state.runRequests).toHaveLength(0);
      await dialog.getByRole("button", { name: "Run everything again" }).click();
      await expect.poll(() => state.runRequests.length).toBe(1);
      expect(state.runRequests[0].body).toEqual({});
    });

    test("results: the enlarged screenshot, the plan of a row and a verdict that adds up", async ({ page }) => {
      await open(page, "done");
      const verdict = await page.getByTestId("results-verdict").innerText();
      const second = verdict.split("\n").map((line) => line.trim()).filter(Boolean).find((line) => line.includes("·")) ?? verdict.split("\n").pop()!;
      const sum = second.split("·").map((part) => Number(/^\s*(\d+)/.exec(part)?.[1] ?? 0)).reduce((a, b) => a + b, 0);
      expect(sum).toBe(rowCount);
      await page.getByRole("button", { name: "Enlarge screenshot of row 2 on desktop" }).click();
      const dialog = page.getByRole("dialog", { name: /^Row 2 on desktop \(1280x720\): / });
      await expect(dialog.getByAltText("Large screenshot of row 2 on desktop")).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
      await page.getByRole("button", { name: "See the plan of row 2" }).click();
      await expect(page.getByRole("dialog", { name: "Row 2" })).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog", { name: "Row 2" })).toBeHidden();
      await expectActive(resultsTab(page));
    });

    if (viewport.width === 390) {
      test("stacked layout: the first row and a result stay inside the screen", async ({ page }) => {
        await open(page, "analyzed");
        const inside = async (locator: Locator) => { const box = (await locator.boundingBox())!; expect(box.x).toBeGreaterThanOrEqual(0); expect(box.x + box.width).toBeLessThanOrEqual(viewport.width + 0.5); };
        await inside(page.getByRole("button", { name: "Open row 1", exact: true }));
        await inside(classSelect(page, 1));
        await open(page, "done");
        await inside(page.getByRole("link", { name: "Run details of row 2 on mobile" }));
        await noOverflow(page);
      });
    }

    test("page not read: listed apart, one box for both groups, the decision carries both", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.viewer = approver; next.notReadRows = [11]; next.problemRows = [3]; });
      await expect(card(page)).toContainText("The page could not be read for 1 of the");
      await primary(page).click();
      const dialog = approveDialog(page);
      await expect(dialog.getByTestId("approve-not-found")).toContainText("Row 3");
      await expect(dialog.getByTestId("approve-not-read")).toContainText("Row 11");
      await expect(dialog.getByTestId("approve-not-read")).toContainText("they are looked for again");
      await expect(dialog.getByRole("checkbox")).toHaveCount(1);
      await dialog.getByRole("checkbox", { name: "Run these 2 rows anyway" }).check();
      await dialog.getByRole("button", { name: "Approve only" }).click();
      await expect(badge(page, "Approved, ready to run")).toBeVisible();
      expect(state.decisions).toHaveLength(1);
      expect(state.decisions[0].accept_unresolved).toEqual([3, 11]);
    });

    test("page not read: the row says so and says nothing has to change", async ({ page }) => {
      await open(page, "resolved", (next) => { next.notReadRows = [11]; });
      await page.getByRole("button", { name: "Open row 11", exact: true }).click();
      const sheet = page.getByRole("dialog", { name: "Row 11" });
      await expect(sheet).toContainText("Page could not be read");
      await expect(sheet).toContainText("You do not need to change this row");
    });

    test("results hidden: after an edit from done the plan tab is active and no matrix is shown", async ({ page }) => {
      const state = await open(page, "done");
      await planTab(page).click();
      await page.getByTestId("plan-lock").getByRole("button", { name: "Edit the plan" }).click();
      await classSelect(page, 12).selectOption("manual");
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      await page.getByRole("dialog", { name: "Save and start a new review?" }).getByRole("button", { name: "Save and start a new review" }).click();
      await expect.poll(() => state.edits.length).toBe(1);
      await expect(badge(page, "Plan ready to review")).toBeVisible();
      await expectActive(planTab(page));
      await resultsTab(page).click();
      await expect(page.getByRole("region", { name: "Empty state" })).toContainText("Results are hidden");
      await expect(page.getByRole("table", { name: "Result of every row on desktop and mobile" })).toHaveCount(0);
      await expect(page.getByTestId("results-verdict")).toHaveCount(0);
    });

    test("AI limit: the approval says how many AI rows the server will take", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.visionPolicy = { status: 200, body: readyPolicy }; });
      const agents = classCount(state, "agent");
      expect(agents).toBeGreaterThan(5);
      await primary(page).click();
      await expect(approveDialog(page).getByTestId("approve-lines")).toContainText(`${agents} rows are for the AI agent. It takes 5 rows per run, so ${agents - 5} will stay Not run yet`);
      await page.keyboard.press("Escape");
      const off = await open(page, "resolved", (next) => { next.visionPolicy = { status: 200, body: { ...readyPolicy, agent_loop_enabled: false } }; });
      expect(classCount(off, "agent")).toBe(agents);
      await primary(page).click();
      await expect(approveDialog(page).getByTestId("approve-lines")).toContainText("The AI agent is not switched on for this server");
      await page.keyboard.press("Escape");
      // Step 5 says the same before the run starts.
      await open(page, "approved", (next) => { next.visionPolicy = { status: 200, body: readyPolicy }; });
      await expect(card(page)).toContainText(`${agents} rows are for the AI agent. It takes 5 rows per run`);
    });

    test("long file name, long platform reason and an incomplete row stay inside their boxes", async ({ page }) => {
      const longName = `${"Danh-sach-kiem-tra-giao-dien-trang-chu-rat-dai-".repeat(4)}.xlsx`;
      const state = await open(page, "analyzed", (next) => { next.filename = longName; });
      state.rows[12].plan = { row_no: 13, row_class: "manual", confidence: 0.5, manual_reason: "a_very_long_platform_reason_code_without_any_space_that_keeps_going_and_going_and_going" };
      state.rows[13].plan = { row_no: 14, row_class: "check", confidence: 0.9, check_kind: "text_present" };
      await page.reload();
      await expect(page.getByRole("button", { name: "Open row 14", exact: true })).toBeVisible();
      await noOverflow(page);
      const first = (await page.getByRole("button", { name: "Open row 1", exact: true }).boundingBox())!;
      expect(first.x).toBeGreaterThanOrEqual(0);
      expect(first.x + first.width).toBeLessThanOrEqual(viewport.width + 0.5);
      await page.getByRole("button", { name: "Open row 13", exact: true }).click();
      await expect(page.getByRole("dialog", { name: "Row 13" })).toBeVisible();
      const sheet = await page.getByRole("dialog", { name: "Row 13" }).evaluate((element) => element.scrollWidth - element.clientWidth);
      expect(sheet).toBeLessThanOrEqual(1);
      await noOverflow(page);
    });

    test("plan dialog (second person required): a person who may approve is told that planning makes them an author", async ({ page }) => {
      await open(page, "parsed", (next) => { readyPlanning(next); next.viewer = approver; next.secondPerson = "required"; });
      await primary(page).click();
      await expect(page.getByRole("dialog", { name: "Send your checklist text to Claude?" })).toContainText("If you start planning, you become an author of this plan");
    });

    // ---- D16 (2026-12-02): one person may approve their own plan. `secondPerson` of the mock: "not_required" (default), "required", "absent" (older server).
    const handOver = (page: Page) => card(page).getByRole("heading", { name: "Ask a second person to approve" });
    const approveHeading = (page: Page) => card(page).getByRole("heading", { name: "Check the plan and approve it" });
    const selfLine = "You prepared this plan yourself. Read it through once more: no check runs until you approve it.";
    const journeyStep4 = (page: Page) => page.getByText(/^(You or a reviewer|A second person)$/);

    test("D16 a: an author who may approve sees the approve card, not the hand-over", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.viewer = author; });
      await expect(approveHeading(page)).toBeVisible();
      await expect(card(page)).toContainText(selfLine);
      await expect(primary(page)).toHaveText("Approve plan");
      await expect(handOver(page)).toHaveCount(0);
      await expect(page.getByRole("button", { name: /Copy link/ })).toHaveCount(0);
      await expect(card(page)).not.toContainText("second person");
      await expect(card(page)).not.toContainText("Do not change rows yourself");
      expect(state.decisions).toEqual([]);
      await noOverflow(page);
    });

    test("D16 b1: the author approves with Approve only: one decision with the current plan hash, the page moves to step 5", async ({ page }) => {
      const requests = trackRequests(page);
      const state = await open(page, "resolved", (next) => { next.viewer = author; });
      await settle(page);
      expect(writes(requests)).toEqual([]);
      const hash = expectedPlanHash(state);
      await primary(page).click();
      const dialog = approveDialog(page);
      await expect(dialog).toBeVisible();
      await noOverflow(page);
      await dialog.getByRole("button", { name: "Approve only" }).click();
      await expect(badge(page, "Approved, ready to run")).toBeVisible();
      await expect(card(page)).toContainText("Step 5 of 6");
      expect(state.decisions).toEqual([{ approved: true, reason: null, plan_hash: hash }]);
      expect(state.runRequests).toEqual([]);
      expect(writes(requests)).toEqual([`POST /checklists/${checklistId}/decision`]);
      await expect(page.getByTestId("checklist-notice")).toHaveCount(0);
    });

    test("D16 b2: the author approves with Approve and run the checks: the decision, then exactly one run", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.viewer = author; });
      const hash = expectedPlanHash(state);
      await primary(page).click();
      await approveDialog(page).getByRole("button", { name: "Approve and run the checks" }).click();
      await expect.poll(() => state.runRequests.length).toBe(1);
      expect(state.decisions).toEqual([{ approved: true, reason: null, plan_hash: hash }]);
      expect(state.runRequests[0].body).toEqual({});
      await settle(page);
      expect(state.runRequests).toHaveLength(1);
      expect(state.decisions).toHaveLength(1);
    });

    test("D16 c: nobody is told about becoming an author, and the rows of state resolved are not locked for that reason", async ({ page }) => {
      for (const who of [approver, author]) {
        const state = await open(page, "resolved", (next) => { next.viewer = who; });
        await expect(page.getByTestId("plan-lock")).toHaveCount(0);
        await expect(card(page)).not.toContainText("Do not change rows yourself");
        await expect(classSelect(page, 12)).toBeVisible();
        await classSelect(page, 12).selectOption("manual");
        await expect(page.getByRole("button", { name: "Save changes (1)" })).toBeVisible();
        await expect(page.getByText(/become an author|no longer approve|give up approving/i)).toHaveCount(0);
        await page.getByRole("button", { name: "Save changes (1)" }).click();
        await expect(page.getByRole("dialog", { name: "Save and give up approving?" })).toHaveCount(0);
        await expect(page.getByText("unsaved change")).toHaveCount(0);
        expect(state.edits).toHaveLength(1);
      }
      await open(page, "parsed", (next) => { readyPlanning(next); next.viewer = approver; });
      await primary(page).click();
      const dialog = page.getByRole("dialog", { name: "Send your checklist text to Claude?" });
      await expect(dialog).toBeVisible();
      await expect(dialog).not.toContainText("become an author");
      await expect(dialog).not.toContainText("no longer approve");
    });

    test("D16 c2: an approved plan says the approval is cancelled without naming a second person", async ({ page }) => {
      await open(page, "approved", (next) => { next.viewer = author; });
      await page.getByTestId("plan-lock").getByRole("button", { name: "Edit the plan" }).click();
      await classSelect(page, 12).selectOption("manual");
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      const dialog = page.getByRole("dialog", { name: "Save and cancel the approval?" });
      await expect(dialog).toContainText("the plan must be approved again");
      await expect(dialog).not.toContainText(/second person/i);
      await expect(page.getByText(/second person/i)).toHaveCount(0);
    });

    test("D16 d: the wording of both modes", async ({ page }) => {
      // Default: the not-needed form.
      await open(page, "resolved", (next) => { next.viewer = author; });
      await expect(page.getByText("You or a reviewer", { exact: true }).first()).toHaveText("You or a reviewer"); // the caption is not drawn on the narrow screen
      await expect(page.getByText("A second person", { exact: true })).toHaveCount(0);
      await resultsTab(page).click();
      await expect(page.getByText("Results appear here after the plan is approved and the checks run.")).toBeVisible();
      await expect(page.getByText(/second person/i)).toHaveCount(0);
      await open(page, "parsed", (next) => { readyPlanning(next); next.viewer = author; });
      await primary(page).click();
      const plan = page.getByRole("dialog", { name: "Send your checklist text to Claude?" });
      await expect(plan).toContainText("No check runs until the plan is approved.");
      await expect(plan).not.toContainText("second person");
      // Strict: the second-person form.
      await open(page, "resolved", (next) => { next.viewer = author; next.secondPerson = "required"; });
      await expect(page.getByText("A second person", { exact: true }).first()).toHaveText("A second person");
      await expect(page.getByText("You or a reviewer", { exact: true })).toHaveCount(0);
      await resultsTab(page).click();
      await expect(page.getByText("Results appear here after a second person approves the plan and the checks run.")).toBeVisible();
      await open(page, "parsed", (next) => { readyPlanning(next); next.viewer = author; next.secondPerson = "required"; });
      await primary(page).click();
      await expect(page.getByRole("dialog", { name: "Send your checklist text to Claude?" })).toContainText("No check runs until a second person approves the plan");
    });

    test("D16 e: an older server (the fields left out) behaves as the strict mode", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.viewer = author; next.secondPerson = "absent"; });
      await expect(handOver(page)).toBeVisible();
      await expect(primary(page)).toHaveText("Copy link for the second person");
      await expect(page.getByRole("button", { name: "Approve plan" })).toHaveCount(0);
      await expect(journeyStep4(page).first()).toHaveText("A second person");
      expect(state.decisions).toEqual([]);
      await open(page, "resolved", (next) => { next.viewer = approver; next.secondPerson = "absent"; });
      await expect(page.getByTestId("plan-lock")).toBeVisible();
      await expect(approveHeading(page)).toBeVisible();
    });

    test("D16 e2: strict mode, the same checklist: the author gets the hand-over card", async ({ page }) => {
      await open(page, "resolved", (next) => { next.viewer = author; next.secondPerson = "required"; });
      await expect(handOver(page)).toBeVisible();
      await expect(page.getByRole("button", { name: "Approve plan" })).toHaveCount(0);
      await expect(page.getByRole("button", { name: "Copy link for the second person" })).toBeVisible();
    });

    test("D16 f: a role that cannot approve gets the waiting card in both modes", async ({ page }) => {
      const noApprove = { ...approver, can_decide: false };
      await open(page, "resolved", (next) => { next.viewer = noApprove; });
      await expect(card(page).getByRole("heading", { name: "Waiting for approval" })).toBeVisible();
      await expect(card(page)).toContainText("Your role cannot approve. Someone with the Reviewer, Project admin or Tenant admin role has to approve it.");
      await expect(card(page)).not.toContainText("who did not prepare this plan");
      await expect(page.getByRole("button", { name: "Approve plan" })).toHaveCount(0);
      await open(page, "resolved", (next) => { next.viewer = noApprove; next.secondPerson = "required"; });
      await expect(card(page).getByRole("heading", { name: "Waiting for approval" })).toBeVisible();
      await expect(card(page)).toContainText("who did not prepare this plan has to approve it.");
      await expect(page.getByRole("button", { name: "Approve plan" })).toHaveCount(0);
      await open(page, "resolved", (next) => { next.viewer = { ...author, can_decide: false }; });
      await expect(card(page).getByRole("heading", { name: "Waiting for approval" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Approve plan" })).toHaveCount(0);
    });

    test("D16 g: in the default mode the mock does not refuse an author (reviewerIsAuthor has no effect)", async ({ page }) => {
      const state = await open(page, "resolved", (next) => { next.viewer = author; next.reviewerIsAuthor = true; });
      await primary(page).click();
      await approveDialog(page).getByRole("button", { name: "Approve only" }).click();
      await expect(badge(page, "Approved, ready to run")).toBeVisible();
      expect(state.decisions).toHaveLength(1);
    });

    // ---- D17 (2026-12-02): rule 2 for AI-agent tasks. The mock refuses the fixture's refused tasks on PUT /rows (422 plan_rejected, agent_task_mutating).
    const whyBox = (page: Page) => page.getByRole("combobox", { name: "Why by hand", exact: true });
    const safetyReason = "agent_task_mutating";
    const safetyRows = [30, 60, 90, 120, 150, 180];
    const safetyOption = `where the AI task could ask for more than looking (${safetyRows.length})`;
    const taskBox = (sheet: Locator, n: number) => sheet.getByLabel(`What should the AI agent try?, row ${n}`, { exact: true });
    const gapSentence = (sheet: Locator, word: string) => sheet.getByRole("status").filter({ hasText: `The task contains "${word}", which can be read as asking the AI agent to do more than look` });
    const fixExample = 'for example: Check that the "Đăng Ký" button is shown.';

    test("D17 a: the Why by hand filter shows the rows of one reason, Clear filters resets it and a change clears the ticks", async ({ page }) => {
      const state = await open(page, "analyzed");
      const by = state.rows.filter((row) => row.plan?.row_class === "manual");
      const reasons = new Set(by.map((row) => row.plan?.manual_reason));
      expect(reasons.size).toBeGreaterThanOrEqual(3);
      expect(reasons.has(safetyReason)).toBe(true);
      expect(by.filter((row) => row.plan?.manual_reason === safetyReason).map((row) => row.row_no)).toEqual(safetyRows);
      await expect(whyBox(page)).toBeVisible();
      await expect(whyBox(page)).toHaveValue("");
      await expect(whyBox(page).locator("option").first()).toHaveText("Any reason");
      await expect(whyBox(page).locator("option", { hasText: safetyOption })).toHaveCount(1);
      await whyBox(page).selectOption(safetyReason);
      await expect(rowsShown(page)).toHaveText(`Showing ${safetyRows.length} of ${rowCount} rows`);
      expect((await rowIds(page)).map((id) => Number(id.slice(-12))).sort((a, b) => a - b)).toEqual(safetyRows);
      await page.getByRole("checkbox", { name: `Select all ${safetyRows.length} rows shown` }).check();
      await expect(page.getByText(`${safetyRows.length} rows selected`, { exact: true })).toBeVisible();
      await whyBox(page).selectOption("needs_account");
      await expect(rowsShown(page)).toHaveText(`Showing 3 of ${rowCount} rows`);
      await expect(page.getByText("rows selected")).toHaveCount(0);
      await expect(page.getByRole("checkbox", { name: /^Select row \d+$/ }).and(page.locator(":checked"))).toHaveCount(0);
      await page.getByRole("button", { name: "Clear filters" }).click();
      await expect(whyBox(page)).toHaveValue("");
      await expect(rowsShown(page)).toHaveText(`Showing ${rowCount} of ${rowCount} rows`);
      await expect(page.getByRole("button", { name: "Clear filters" })).toHaveCount(0);
      expect(state.edits).toEqual([]);
    });

    test("D17 a2: the Why by hand filter is not offered when no row is by hand", async ({ page }) => {
      const state = await open(page, "analyzed");
      for (const row of state.rows) if (row.plan?.row_class === "manual") row.plan = { ...modelPlan(1), row_no: row.row_no };
      await page.reload();
      await expect(rowsShown(page)).toHaveText(`Showing ${rowCount} of ${rowCount} rows`);
      await expect(page.getByRole("combobox", { name: "Area", exact: true })).toBeVisible();
      await expect(whyBox(page)).toHaveCount(0);
    });

    test("D17 b: bulk to AI suggestion writes the look-only task, leaves out a row that asks to press a refused button, and saves what the bar showed", async ({ page }) => {
      const state = await open(page, "analyzed");
      Object.assign(state.rows[59], { item: "Button Đăng Ký", content: "Nhấn nút Đăng Ký để mở trang đăng ký" });
      await page.reload();
      await expect(rowsShown(page)).toHaveText(`Showing ${rowCount} of ${rowCount} rows`);
      await whyBox(page).selectOption(safetyReason);
      await page.getByRole("checkbox", { name: `Select all ${safetyRows.length} rows shown` }).check();
      await page.getByRole("combobox", { name: "Change to", exact: true }).selectOption("agent");
      await page.getByRole("button", { name: `Apply to ${safetyRows.length} rows` }).click();
      await expect(page.getByText("1 row was left as it is: row 60. Its task can be read as asking the AI agent to do more than look (send, sign in, sign up, register, pay, delete or download). Keep it By hand, or open the row and reword its task.")).toBeVisible();
      const changed = safetyRows.filter((n) => n !== 60);
      await expect(page.getByRole("button", { name: `Save changes (${changed.length})` })).toBeVisible();
      await page.getByRole("button", { name: `Save changes (${changed.length})` }).click();
      await expect.poll(() => state.edits.length).toBe(1);
      const sent = state.edits[0].rows;
      expect(sent.map((item) => item.row_no)).toEqual(changed);
      for (const item of sent) {
        expect(item.plan.row_class).toBe("agent");
        expect(item.plan.agent_task).toBe(`Check on the page, at "Item ${item.row_no}": Content of item ${item.row_no}`);
      }
      expect(state.rows[59].plan?.row_class).toBe("manual");
    });

    test("D17 b2: a bulk task keeps its own double quotes out of the name", async ({ page }) => {
      const state = await open(page, "analyzed");
      Object.assign(state.rows[29], { item: 'The "big" one', content: "Open the menu." });
      await page.reload();
      await whyBox(page).selectOption(safetyReason);
      await page.getByRole("checkbox", { name: "Select row 30", exact: true }).check();
      await page.getByRole("combobox", { name: "Change to", exact: true }).selectOption("agent");
      await page.getByRole("button", { name: "Apply to 1 row" }).click();
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      await expect.poll(() => state.edits.length).toBe(1);
      expect(state.edits[0].rows[0].plan.agent_task).toBe(`Check on the page, at "The 'big' one": Open the menu.`);
    });

    test("D17 c: a refused task names the word and tells how to fix it, Save stays off until it looks only", async ({ page }) => {
      const state = await open(page, "analyzed");
      await page.getByRole("button", { name: "Open row 17", exact: true }).click();
      const sheet = page.getByRole("dialog", { name: "Row 17" });
      await expect(taskBox(sheet, 17)).toHaveValue("Open the menu and read the labels.");
      await taskBox(sheet, 17).fill("Register an account");
      await expect(gapSentence(sheet, "register")).toBeVisible();
      await expect(sheet).toContainText("Start the task with a looking verb such as Check");
      await expect(sheet).toContainText(fixExample);
      await expect(sheet).toContainText("Or keep this row By hand.");
      await expect(sheet.getByText("Row 17: The task contains \"register\"")).toBeVisible();
      await expect(sheet.getByRole("button", { name: "Save all changes (1)" })).toBeDisabled();
      await taskBox(sheet, 17).fill('Check that the "Đăng Ký" button is shown');
      await expect(sheet.getByText("The task contains")).toHaveCount(0);
      await expect(sheet.getByRole("button", { name: "Save all changes (1)" })).toBeEnabled();
      await sheet.getByRole("button", { name: "Save all changes (1)" }).click();
      await expect.poll(() => state.edits.length).toBe(1);
      expect(state.edits[0].rows).toHaveLength(1);
      expect(state.edits[0].rows[0].plan.agent_task).toBe('Check that the "Đăng Ký" button is shown');
    });

    test("D17 d: a task that names a button without quotes but starts with a looking verb is accepted in the sheet", async ({ page }) => {
      const state = await open(page, "analyzed");
      await page.getByRole("button", { name: "Open row 17", exact: true }).click();
      const sheet = page.getByRole("dialog", { name: "Row 17" });
      await taskBox(sheet, 17).fill("Check that the Đăng Ký button is shown in the header");
      await expect(sheet.getByText("The task contains")).toHaveCount(0);
      await expect(sheet.getByRole("button", { name: "Save all changes (1)" })).toBeEnabled();
      await taskBox(sheet, 17).fill("Click the Đăng Ký button and confirm the register page opens in a new tab.");
      await expect(gapSentence(sheet, "đăng ký")).toBeVisible();
      await expect(sheet.getByRole("button", { name: "Save all changes (1)" })).toBeDisabled();
      await taskBox(sheet, 17).fill("Kiểm tra đủ nhóm button tải game ở cả 2 giao diện");
      await expect(sheet.getByText("The task contains")).toHaveCount(0);
      await taskBox(sheet, 17).fill("Check that the Đăng Ký button is shown in the header");
      await sheet.getByRole("button", { name: "Save all changes (1)" }).click();
      await expect.poll(() => state.edits.length).toBe(1);
      expect(state.edits[0].rows[0].plan.agent_task).toBe("Check that the Đăng Ký button is shown in the header");
    });

    test("D17 d2: a credential assignment is refused even inside quotes", async ({ page }) => {
      await open(page, "analyzed");
      await page.getByRole("button", { name: "Open row 17", exact: true }).click();
      const sheet = page.getByRole("dialog", { name: "Row 17" });
      await taskBox(sheet, 17).fill('Check that the text "password=abc" is not shown');
      await expect(sheet.getByRole("status").filter({ hasText: 'The task contains "password=". "password=" is never allowed in a task, not even inside double quotes' })).toBeVisible();
      await expect(sheet.getByText("can be read as asking the AI agent")).toHaveCount(0);
      await expect(sheet.getByRole("button", { name: "Save all changes (1)" })).toBeDisabled();
    });

    test("D17 e: the new filter, the bar and the refusal do not make the page scroll sideways", async ({ page }) => {
      const state = await open(page, "analyzed");
      Object.assign(state.rows[59], { item: "Button Đăng Ký", content: "Nhấn nút Đăng Ký để mở trang đăng ký" });
      await page.reload();
      await expect(rowsShown(page)).toHaveText(`Showing ${rowCount} of ${rowCount} rows`);
      await noOverflow(page);
      await whyBox(page).selectOption(safetyReason);
      await expect(rowsShown(page)).toHaveText(`Showing ${safetyRows.length} of ${rowCount} rows`);
      await noOverflow(page);
      await page.getByRole("checkbox", { name: `Select all ${safetyRows.length} rows shown` }).check();
      await noOverflow(page);
      await page.getByRole("combobox", { name: "Change to", exact: true }).selectOption("agent");
      await page.getByRole("button", { name: `Apply to ${safetyRows.length} rows` }).click();
      await expect(page.getByText("1 row was left as it is: row 60.")).toBeVisible();
      await noOverflow(page);
      await page.getByRole("button", { name: "Clear filters" }).click();
      await page.getByRole("button", { name: "Open row 17", exact: true }).click();
      const sheet = page.getByRole("dialog", { name: "Row 17" });
      await taskBox(sheet, 17).fill("Register an account");
      await expect(gapSentence(sheet, "register")).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      expect(await sheet.evaluate((element) => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
    });

    test("D17 f: the mock refuses a refused task like the server (422 plan_rejected, agent_task_mutating) and the page words it", async ({ page }) => {
      const state = await open(page, "analyzed");
      Object.assign(state.rows[59], { item: "Button Đăng Ký", content: "x" });
      const body = { rows: [{ row_no: 60, plan: { row_no: 60, row_class: "agent", confidence: 0.5, agent_task: "Register an account" } }] };
      const answer = await page.evaluate(async ({ id, payload }) => { const response = await fetch(`/api/v1/checklists/${id}/rows`, { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) }); return { status: response.status, json: await response.json() }; }, { id: checklistId, payload: body });
      expect(answer.status).toBe(422);
      expect(answer.json.detail).toMatchObject({ code: "plan_rejected", row_no: 60, reason: "agent_task_mutating" });
    });

    // ---- Several elements in one row, and rows with nothing to check (prompt v4).
    const gapIn = (sheet: Locator, text: string | RegExp) => sheet.getByRole("status").filter({ hasText: text });
    const openSheet = async (page: Page, rowNo: number) => {
      await page.getByRole("button", { name: `Open row ${rowNo}`, exact: true }).click();
      const sheet = page.getByRole("dialog", { name: `Row ${rowNo}` });
      await expect(sheet).toBeVisible();
      return sheet;
    };

    test("several elements: the row reads in words and the sheet shows what each element matched", async ({ page }) => {
      const requests = trackRequests(page);
      await open(page, "resolved", (state) => { state.problemRows = [multiRows.visible]; });
      await expect(page.getByTestId(`row-sentence-${multiRows.hover}`)).toHaveText('Checks that the mouse pointer turns into a hand over each of the link "App Store", the link "Google Play" and the text "Giả Lập". Desktop only.');
      await expect(page.getByTestId(`row-sentence-${multiRows.visible}`)).toHaveText('Checks that each of the link "Zalo", the button "Messenger" and the text "Hotline" is visible on the page.');
      await expect(page.getByTestId(`row-sentence-${multiRows.hover}`)).not.toContainText(/getBy|role=|\[|\{/);

      let sheet = await openSheet(page, multiRows.hover);
      await expect(sheet.getByTestId("parts-desktop").getByRole("listitem")).toHaveCount(3);
      await expect(sheet.getByTestId("part-desktop-2")).toHaveText(/2\. the link "Google Play": found 1 link: "Google Play"/);
      for (const at of [1, 2, 3]) await expect(sheet.getByTestId(`part-desktop-${at}`)).toHaveAttribute("data-problem", "false");
      await expect(sheet.getByTestId("matched-desktop")).toContainText("all 3 elements were found, one match each");
      await noOverflow(page);
      await page.keyboard.press("Escape");

      sheet = await openSheet(page, multiRows.visible);
      await expect(sheet.getByTestId("matched-desktop")).toContainText("1 of 3 elements were not found, or were found more than once");
      await expect(sheet.getByTestId("part-desktop-1")).toHaveAttribute("data-problem", "false");
      await expect(sheet.getByTestId("part-desktop-2")).toHaveAttribute("data-problem", "true");
      await expect(sheet.getByTestId("part-desktop-2")).toContainText('2. the button "Messenger": nothing on the page matches');
      await expect(sheet.getByTestId("part-desktop-2")).toContainText("Not found on the page");
      await expect(sheet.getByTestId("part-desktop-3")).toHaveAttribute("data-problem", "false");
      await noOverflow(page);
      expect(await sheet.evaluate((element) => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
      await page.keyboard.press("Escape");
      await expect(sheet).toBeHidden();
      await expect(rowOf(page, multiRows.visible)).toContainText("Not found on the page");
      expect(writes(requests).filter((entry) => entry.startsWith("PUT") || entry === resolvePost)).toEqual([]);
    });

    test("several elements: add one, remove one, and two become one; the save sends targets, then target", async ({ page }) => {
      const state = await open(page, "analyzed");
      let sheet = await openSheet(page, multiRows.hover);
      for (const at of [1, 2, 3]) await expect(sheet.getByTestId(`element-${at}`)).toBeVisible();
      await expect(sheet.getByLabel("Words on it, element 2, row 191")).toHaveValue("Google Play");
      await expect(sheet.getByLabel("Text, element 3, row 191")).toHaveValue("Giả Lập");
      await noOverflow(page);

      // Change nothing but another field: the elements are kept.
      await sheet.getByLabel("Pointer to expect, row 191").fill("text");
      await sheet.getByRole("button", { name: "Remove element 3 of row 191" }).click();
      await expect(sheet.getByTestId("element-3")).toHaveCount(0);
      await sheet.getByRole("button", { name: "Add another element to row 191" }).click();
      await expect(sheet.getByTestId("element-3")).toBeVisible();
      await expect(gapIn(sheet, "Element 3: Say how to find the element on the page.")).toBeVisible();
      await sheet.getByLabel("Find it by, element 3, row 191").selectOption("text");
      await sheet.getByLabel("Text, element 3, row 191").fill("Hà Nội");
      await expect(gapIn(sheet, "Element 3: Say how to find the element on the page.")).toHaveCount(0);
      await page.keyboard.press("Escape");
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      await expect(page.getByText("unsaved change")).toHaveCount(0);
      expect(state.edits).toHaveLength(1);
      expect(state.edits[0].rows).toEqual([{ row_no: 191, plan: { row_no: 191, row_class: "check", confidence: 0.9, check_kind: "cursor_on_hover", target: null, targets: [{ role: "link", name: "App Store" }, { role: "link", name: "Google Play" }, { text: "Hà Nội" }], params: { cursor: "text" } } }]);

      // Down to one element: the plan is saved with `target` and no `targets`.
      sheet = await openSheet(page, multiRows.hover);
      await sheet.getByRole("button", { name: "Remove element 3 of row 191" }).click();
      await sheet.getByRole("button", { name: "Remove element 2 of row 191" }).click();
      await expect(sheet.getByTestId("element-1")).toHaveCount(0);
      await expect(sheet.getByLabel("Words on it, row 191")).toHaveValue("App Store");
      await expect(sheet.getByRole("button", { name: "Add another element to row 191" })).toBeVisible();
      await page.keyboard.press("Escape");
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      await expect(page.getByText("unsaved change")).toHaveCount(0);
      expect(state.edits).toHaveLength(2);
      const plan = state.edits[1].rows[0].plan;
      expect(plan.target).toEqual({ role: "link", name: "App Store" });
      expect("targets" in plan).toBe(false);
      await expect(page.getByTestId(`row-sentence-${multiRows.hover}`)).toContainText('over the link "App Store". Desktop only.');
    });

    test("several elements: a kind that takes one element blocks the save until the person keeps the first; at most 8", async ({ page }) => {
      const state = await open(page, "analyzed");
      const sheet = await openSheet(page, multiRows.hover);
      await sheet.getByLabel("What must be true?, row 191").selectOption("text_present");
      await expect(gapIn(sheet, /Several elements can only be used with/)).toBeVisible();
      await expect(sheet.getByTestId("element-3")).toBeVisible();
      await expect(sheet.getByRole("button", { name: "Add another element to row 191" })).toHaveCount(0);
      await page.keyboard.press("Escape");
      await expect(page.getByRole("button", { name: "Save changes (1)" })).toBeDisabled();
      expect(state.edits).toEqual([]);
      const reopened = await openSheet(page, multiRows.hover);
      await reopened.getByRole("button", { name: "Keep only the first element" }).click();
      await expect(gapIn(reopened, /Several elements can only be used with/)).toHaveCount(0);
      await expect(reopened.getByTestId("element-1")).toHaveCount(0);
      await page.keyboard.press("Escape");
      await expect(page.getByRole("button", { name: "Save changes (1)" })).toBeEnabled();
      await page.getByRole("button", { name: "Save changes (1)" }).click();
      await expect(page.getByText("unsaved change")).toHaveCount(0);
      expect(state.edits[0].rows[0].plan).toMatchObject({ check_kind: "text_present", target: { role: "link", name: "App Store" } });
      expect("targets" in state.edits[0].rows[0].plan).toBe(false);

      const again = await openSheet(page, multiRows.visible);
      await again.getByRole("button", { name: "Add another element to row 192" }).click();
      for (let at = 5; at <= 8; at += 1) await again.getByRole("button", { name: "Add another element to row 192" }).click();
      await expect(again.getByTestId("element-8")).toBeVisible();
      await expect(again.getByRole("button", { name: "Add another element to row 192" })).toHaveCount(0);
      await expect(again.getByText("At most 8 elements.")).toBeVisible();
      await expect(gapIn(again, "Element 4: Say how to find the element on the page.")).toBeVisible();
      await noOverflow(page);
    });

    test("no question: the row is counted on its own, not as a row to check by hand, and the reason filter finds it", async ({ page }) => {
      await open(page, "analyzed");
      await expect(page.getByTestId(`row-sentence-${multiRows.nothing}`)).toContainText("Nothing to check in this row");
      const note = page.getByTestId("no-question-note");
      await expect(note).toContainText("1 row has nothing to check");
      const handNote = page.getByTestId("by-hand-note");
      await expect(handNote).not.toContainText("nothing to check");
      const cardName = await page.getByRole("button", { name: /^By hand: \d+ rows$/ }).getAttribute("aria-label");
      const manual = Number(/(\d+)/.exec(cardName ?? "")?.[1]);
      await expect(handNote).toContainText(`${manual} rows are left for a person`);
      await expect(page.getByRole("button", { name: /^By hand: / })).toContainText("1 more row has nothing to check.");
      await page.getByRole("combobox", { name: "Why by hand", exact: true }).selectOption("no_question");
      await expect(page.getByTestId("rows-shown")).toHaveText(`Showing 1 of ${rowCount} rows`);
      await expect(page.getByRole("button", { name: `Open row ${multiRows.nothing}`, exact: true })).toBeVisible();
      await noOverflow(page);
      // A person can choose the reason for a row.
      await page.getByRole("button", { name: "Clear filters" }).click();
      await page.getByRole("button", { name: "Open row 10", exact: true }).click();
      const sheet = page.getByRole("dialog", { name: "Row 10" });
      await sheet.getByLabel("Why is this checked by hand?, row 10").selectOption("no_question");
      await page.keyboard.press("Escape");
      await expect(page.getByRole("button", { name: `By hand: ${manual - 1} rows` })).toBeVisible();
      await expect(note).toContainText("2 rows have nothing to check");
    });

    test("no question: the approve dialog and the next-step card report it apart from the rows with a person", async ({ page }) => {
      const state = await open(page, "resolved");
      const manuals = state.rows.filter((row) => row.plan?.row_class === "manual" && row.plan.manual_reason !== "no_question").length;
      await primary(page).click();
      const dialog = page.getByRole("dialog", { name: "Approve this plan?" });
      const lines = dialog.getByTestId("approve-lines");
      await expect(lines).toContainText(`${manuals} rows stay with a person`);
      await expect(lines).toContainText("1 row has nothing to check (a heading, a note or an empty row).");
      await noOverflow(page);
    });
  });
}

test("the page stops polling when the person leaves it", async ({ page }) => {
  const state = await open(page, "parsed", (next) => { next.analysisPolls = 1000; });
  await primary(page).click();
  await page.getByRole("dialog", { name: "Send your checklist text to Claude?" }).getByRole("button", { name: "Send and plan the checks" }).click();
  await expect.poll(() => state.gets.analysis, { timeout: 8000 }).toBeGreaterThan(0);
  await page.getByRole("link", { name: "Checklists", exact: true }).first().click();
  await expect(page).toHaveURL(/\/checklists$/);
  await page.waitForTimeout(300);
  const asked = state.gets.analysis;
  await settle(page);
  expect(state.gets.analysis).toBe(asked);
});

test.describe("settings link target", () => {
  test.use({ viewport: viewports[0] });
  for (const [target, summary] of [["vision", "Vision settings"], ["project", "Project settings"]] as const) {
    test(`/agent?settings=${target} opens the "${summary}" details`, async ({ page }) => {
      const requests = trackRequests(page);
      const state = newChecklistApiState();
      await installChecklistApi(page, dashboard!, state);
      await page.goto(`${dashboard}/agent?settings=${target}`);
      const details = page.locator("details").filter({ has: page.locator("summary", { hasText: new RegExp(`^${summary}`) }) }).first();
      await expect(details).toHaveJSProperty("open", true, { timeout: 15000 });
      expect(writes(requests)).toEqual([]);
      // Control: the other details stay closed, so the open state comes from the link and not from a default.
      const other = target === "vision" ? "Project settings" : "Vision settings";
      await expect(page.locator("details").filter({ has: page.locator("summary", { hasText: new RegExp(`^${other}`) }) }).first()).toHaveJSProperty("open", false);
    });
  }
});
