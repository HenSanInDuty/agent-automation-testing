import { expect, test, type Page } from "@playwright/test";
import { checklistId, installChecklistApi, newChecklistApiState, projectId, projectPolicyOf, readyPolicy, readyProviders, summary, uploadId } from "./fixtures/checklist-api-mock.js";

// Needs a running dashboard; the control plane is replaced by fixtures/checklist-api-mock.ts.
const dashboard = process.env.VISION_DASHBOARD_URL;
test.skip(!dashboard, "Set VISION_DASHBOARD_URL to the local dashboard fixture server.");

const viewports = [{ width: 1280, height: 720 }, { width: 390, height: 844 }] as const;
const csv = { name: "checklist.csv", mimeType: "text/csv", buffer: Buffer.from("Item,Content\nLogo,Shows the logo\n") };

async function open(page: Page, setup: (state: ReturnType<typeof newChecklistApiState>) => void = () => {}, before: () => Promise<void> = async () => {}) {
  const state = newChecklistApiState();
  setup(state);
  await installChecklistApi(page, dashboard!, state);
  await before();
  await page.goto(`${dashboard}/checklists`);
  return state;
}

const noOverflow = async (page: Page) => {
  const { scrollWidth, innerWidth } = await page.evaluate(() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth }));
  expect(scrollWidth).toBeLessThanOrEqual(innerWidth);
  // Content that overflows inside a box does not show in the page rule (spec 3.15).
  expect(await page.evaluate(() => [...document.querySelectorAll("[data-slot=table-container], [data-slot=dialog-content]")].filter((element) => element.scrollWidth > element.clientWidth + 1).length), "boxes wider than themselves").toBe(0);
};

async function chooseFile(page: Page) {
  await page.getByRole("button", { name: "Upload checklist", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Upload a checklist" });
  await expect(dialog).toBeVisible();
  await dialog.getByLabel("Checklist file").setInputFiles(csv);
  return dialog;
}

type MockState = ReturnType<typeof newChecklistApiState>;
const planNow = "Send the text of these rows to Claude and start planning now";
const scanBox = "Scan the page first";
const goneBox = "When the plan is ready, also open the page and look for the buttons, links and texts the checks need";
const ready = (state: MockState) => { state.visionPolicy = { status: 200, body: readyPolicy }; state.visionProviders = { status: 200, body: readyProviders }; };
const writes = (paths: string[]) => paths.filter((entry) => /^(POST|PUT|DELETE|PATCH) /.test(entry));
const tickPrefix = "auto-at.checklists.find-after-plan.";
const tickKeys = (page: Page) => page.evaluate((prefix) => Object.keys(sessionStorage).filter((key) => key.startsWith(prefix)), tickPrefix);
function trackRequests(page: Page) {
  const paths: string[] = [];
  page.on("request", (request) => { const path = new URL(request.url()).pathname; if (path.includes("/api/v1/")) paths.push(`${request.method()} ${path.replace(/^.*\/api\/v1/, "")}`); });
  return paths;
}
const openDialog = async (page: Page) => {
  await page.getByRole("button", { name: "Upload checklist", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Upload a checklist" });
  await expect(dialog).toBeVisible();
  return dialog;
};

for (const viewport of viewports) {
  test.describe(`${viewport.width}x${viewport.height}`, () => {
    test.use({ viewport });

    test("empty list explains itself and does not overflow", async ({ page }) => {
      await open(page);
      await expect(page.getByRole("heading", { name: "Checklists", exact: true })).toBeVisible();
      await expect(page.getByRole("region", { name: "Empty state" })).toContainText("No checklists yet");
      await noOverflow(page);
    });

    test("existing checklists are listed with a link to each", async ({ page }) => {
      await open(page, (state) => { state.checklists = [summary, { ...summary, id: "00000000-0000-4000-8000-0000000000c2", sheet_name: "A sheet name that is long enough to need truncating in a narrow table cell", state: "running" }]; });
      const table = page.getByRole("table");
      await expect(table.getByRole("link", { name: "Home", exact: true })).toHaveAttribute("href", `/checklists/${checklistId}`);
      await expect(table).toContainText("196");
      await noOverflow(page);
    });

    test("upload, choose the sheet, adjust the column map and create", async ({ page }) => {
      const state = await open(page, (next) => { next.holdUpload = true; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByText("Reading the file...")).toBeVisible();
      await noOverflow(page);
      state.releaseUpload();

      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      // Suggested from the headings (0-based indexes).
      await expect(dialog.getByLabel("Page (optional)", { exact: true })).toHaveValue("1");
      await expect(dialog.getByLabel("Item", { exact: true })).toHaveValue("3");
      await expect(dialog.getByLabel("What to check", { exact: true })).toHaveValue("4");
      await expect(dialog.getByLabel("Desktop result", { exact: true })).toHaveValue("6");
      await expect(dialog.getByLabel("Mobile result", { exact: true })).toHaveValue("7");
      await noOverflow(page);

      expect(state.uploads).toHaveLength(1);
      expect(state.uploads[0]).toMatchObject({ projectId: "00000000-0000-4000-8000-0000000000a1", filename: "checklist.csv" });
      expect(state.uploads[0].contentType).toMatch(/^multipart\/form-data; boundary=/);

      // Every select has a name a screen reader can read.
      const selects = dialog.getByRole("combobox");
      expect(await selects.count()).toBe(8);
      for (let index = 0; index < 8; index += 1) await expect(selects.nth(index)).toHaveAccessibleName(/.+/);

      await dialog.getByLabel(/^Text on the page/).selectOption("");
      await dialog.getByLabel("Page to check", { exact: true }).fill("https://fixture.test/");
      await dialog.getByRole("button", { name: "Create checklist" }).click();
      await expect(page).toHaveURL(new RegExp(`/checklists/${checklistId}$`));
      expect(state.created).toEqual([{ upload_id: uploadId, sheet_name: "Home", target_url: "https://fixture.test/", column_map: { header_row: 2, page: 1, area: 2, item: 3, content: 4, label: null, result_desktop: 6, result_mobile: 7 } }]);
      expect(state.deletedUploads).toEqual([]);
    });

    test("a clashing or missing column and an empty URL stop the request and say why", async ({ page }) => {
      const state = await open(page);
      const dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await dialog.getByLabel("What to check", { exact: true }).selectOption("3");
      await expect(dialog.getByText("This column is already used for another field.")).toHaveCount(2);
      await dialog.getByLabel("Mobile result", { exact: true }).selectOption("");
      await dialog.getByRole("button", { name: "Create checklist" }).click();
      await expect(dialog.getByText("Choose a column.")).toBeVisible();
      await expect(dialog.getByText("Enter the address of the page to check.")).toBeVisible();
      expect(state.created).toEqual([]);
      await noOverflow(page);
    });

    test("an empty sheet cannot be submitted", async ({ page }) => {
      await open(page);
      const dialog = await chooseFile(page);
      await dialog.getByLabel("Sheet", { exact: true }).selectOption("Blank");
      await expect(dialog.getByRole("alert")).toContainText("This sheet is empty");
      await expect(dialog.getByRole("button", { name: "Create checklist" })).toBeDisabled();
    });

    test("focus stays inside the dialog and cancelling removes the stored file", async ({ page }) => {
      const state = await open(page);
      const dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      for (let press = 0; press < 25; press += 1) {
        await page.keyboard.press("Tab");
        expect(await page.evaluate(() => document.activeElement?.closest("[role=dialog]") !== null)).toBe(true);
      }
      await page.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
      await expect.poll(() => state.deletedUploads).toEqual([uploadId]);
    });

    test("the control plane's refusal of the file is shown with its reason", async ({ page }) => {
      await open(page, (state) => { state.uploadReply = { status: 422, body: { detail: { reject_reason: "macro_workbook" } } }; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByRole("alert")).toContainText("This file cannot be used");
      await expect(dialog.getByRole("alert")).toContainText("Files with macros are not accepted.");
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveCount(0);
      await noOverflow(page);
    });

    test("a file over the limit is reported as too large", async ({ page }) => {
      await open(page, (state) => { state.uploadReply = { status: 413, body: { detail: { reject_reason: "too_large" } } }; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByRole("alert")).toContainText("File too large");
    });

    test("no permission on upload reads as not available", async ({ page }) => {
      await open(page, (state) => { state.uploadReply = { status: 404, body: { detail: "Checklist resource not found." } }; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByRole("alert")).toContainText("Not available");
    });

    test("a refused create keeps the form and shows the reason", async ({ page }) => {
      await open(page, (state) => { state.createReply = { status: 422, body: { detail: { reject_reason: "no_check_rows" } } }; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await dialog.getByLabel("Page to check", { exact: true }).fill("https://fixture.test/");
      await dialog.getByRole("button", { name: "Create checklist" }).click();
      await expect(dialog.getByRole("alert")).toContainText("No rows to check were found");
      await expect(dialog.getByLabel("Page to check", { exact: true })).toHaveValue("https://fixture.test/");
      await expect(page).toHaveURL(/\/checklists$/);
    });

    test("loading, no access and server failure of the list are worded", async ({ page }) => {
      const state = await open(page, (next) => { next.holdList = true; });
      await expect(page.getByRole("region", { name: "Loading state" })).toContainText("Loading checklists");
      await noOverflow(page);
      state.listReply = { status: 404, body: { detail: "Checklist resource not found." } };
      state.releaseList();
      await expect(page.getByRole("alert", { name: "Error state" })).toContainText("Not available");
      await noOverflow(page);
      state.listReply = { status: 503, body: { detail: "down" } };
      await page.reload();
      await expect(page.getByRole("alert", { name: "Error state" })).toContainText("The server is not responding");
    });

    // ---- Checklist UX rebuild: list and upload dialog.
    test("the list (second person required) shows status, next step and file name, and keeps the chosen project after a reload", async ({ page }) => {
      const second = "00000000-0000-4000-8000-0000000000a2";
      await open(page, (state) => {
        state.checklists = [{ ...summary, state: "resolved" }, { ...summary, id: "00000000-0000-4000-8000-0000000000c2", sheet_name: "Second sheet", state: "running" }]; state.secondPerson = "required";
      }, () => page.route("**/api/v1/projects", (route) => (route.request().method() === "GET" ? route.fulfill({ status: 200, json: [{ id: projectId, name: "Fixture project", default_target: "web_ui" }, { id: second, name: "Other project", default_target: "web_ui" }] }) : route.fallback())));
      const table = page.getByRole("table", { name: "Checklists of the selected project" });
      const home = table.getByRole("row").filter({ has: page.getByRole("link", { name: "Home", exact: true }) });
      await expect(home).toContainText("Waiting for approval");
      await expect(home).toContainText("A second person approves");
      await expect(home.getByTestId("checklist-filename")).toHaveText("checklist.xlsx");
      const running = table.getByRole("row").filter({ has: page.getByRole("link", { name: "Second sheet", exact: true }) });
      await expect(running).toContainText("Open it to see progress and results");
      await page.getByRole("combobox", { name: "Project", exact: true }).selectOption(second);
      await expect(page.getByRole("combobox", { name: "Project", exact: true })).toHaveValue(second);
      await page.reload();
      await expect(page.getByRole("combobox", { name: "Project", exact: true })).toHaveValue(second);
      await noOverflow(page);
    });

    // ---- D16 (2026-12-02): one person may approve their own plan. The list answer carries `second_person_required`.
    const waiting = (state: MockState) => { state.checklists = [{ ...summary, state: "resolved" }]; };
    for (const mode of ["not_required", "required", "absent"] as const) {
      const strict = mode !== "not_required";
      test(`D16: list and upload dialog in the mode ${mode}`, async ({ page }) => {
        const state = await open(page, (next) => { waiting(next); next.secondPerson = mode; });
        const table = page.getByRole("table", { name: "Checklists of the selected project" });
        const home = table.getByRole("row").filter({ has: page.getByRole("link", { name: "Home", exact: true }) });
        await expect(home).toContainText("Waiting for approval");
        if (strict) { await expect(home).toContainText("A second person approves"); await expect(home).not.toContainText("Approve the plan"); }
        else { await expect(home).toContainText("Approve the plan"); await expect(home).not.toContainText("second person"); }
        const answered = state.listGets;
        expect(answered).toBeGreaterThan(0);
        const description = strict
          ? "Claude proposes how each row is checked, a second person approves, the checks run"
          : "you review and approve the plan, the checks run on desktop and on mobile";
        await expect(page.getByText(description, { exact: false }).first()).toBeVisible();
        const dialog = await openDialog(page);
        if (strict) await expect(dialog).toContainText("A second person has to approve the plan before the checks run.");
        else {
          await expect(dialog).toContainText("The plan has to be approved before the checks run.");
          await expect(dialog).not.toContainText("second person");
        }
        await noOverflow(page);
      });
    }

    test("D16: the empty list names a second person only when one is required", async ({ page }) => {
      await open(page, (state) => { state.secondPerson = "not_required"; });
      await expect(page.getByRole("region", { name: "Empty state" })).toContainText("you approve the plan, the checks run");
      await expect(page.getByRole("region", { name: "Empty state" })).not.toContainText("second person");
      await open(page, (state) => { state.secondPerson = "required"; });
      await expect(page.getByRole("region", { name: "Empty state" })).toContainText("second person");
      await open(page, (state) => { state.secondPerson = "absent"; });
      await expect(page.getByRole("region", { name: "Empty state" })).toContainText("second person");
    });

    test("before a file is chosen the dialog already says which rows are read and who approves (second person required)", async ({ page }) => {
      await open(page, (state) => { state.secondPerson = "required"; });
      const dialog = await openDialog(page);
      await expect(dialog).toContainText("Only rows that already have something in one of those cells are read");
      await expect(dialog).toContainText("A second person has to approve the plan before the checks run.");
      await expect(dialog.getByLabel("Page to check", { exact: true })).toBeVisible();
      await noOverflow(page);
    });

    test("one allowed website prefills the address, also when the answer comes late, and never over typed text", async ({ page }) => {
      const state = await open(page, (next) => { next.projectPolicy = { status: 200, body: projectPolicyOf("https://fixture.test") }; });
      let release!: () => void;
      const gate = new Promise<void>((resolve) => { release = resolve; });
      await page.route("**/api/v1/test-generations/projects/*/policy", async (route) => { await gate; await route.fallback(); });
      const dialog = await openDialog(page);
      const field = dialog.getByLabel("Page to check", { exact: true });
      await expect(field).toHaveValue("");
      release();
      await expect(field).toHaveValue(/^https:\/\/fixture\.test\/?$/);
      await expect(dialog).toContainText("This project may test: https://fixture.test");
      expect(state.created).toEqual([]);
      await dialog.getByRole("button", { name: "Cancel" }).click();

      // Typing first wins over a late answer.
      let release2!: () => void;
      const gate2 = new Promise<void>((resolve) => { release2 = resolve; });
      await page.unrouteAll({ behavior: "ignoreErrors" });
      await installChecklistApi(page, dashboard!, state);
      await page.route("**/api/v1/test-generations/projects/*/policy", async (route) => { await gate2; await route.fallback(); });
      const again = await openDialog(page);
      await again.getByLabel("Page to check", { exact: true }).fill("https://typed.example/");
      release2();
      await page.waitForTimeout(800);
      await expect(again.getByLabel("Page to check", { exact: true })).toHaveValue("https://typed.example/");
    });

    test("two websites give one button each that fills the address", async ({ page }) => {
      await open(page, (next) => { next.projectPolicy = { status: 200, body: projectPolicyOf("https://a.fixture.test", "https://b.fixture.test") }; });
      const dialog = await openDialog(page);
      await dialog.getByRole("button", { name: "Use https://b.fixture.test" }).click();
      await expect(dialog.getByLabel("Page to check", { exact: true })).toHaveValue("https://b.fixture.test/");
      await dialog.getByRole("button", { name: "Use https://a.fixture.test" }).click();
      await expect(dialog.getByLabel("Page to check", { exact: true })).toHaveValue("https://a.fixture.test/");
      await noOverflow(page);
    });

    test("a project with no website blocks the file and points to the project settings", async ({ page }) => {
      await open(page, (next) => { next.projectPolicy = { status: 200, body: projectPolicyOf() }; });
      const dialog = await openDialog(page);
      await expect(dialog.getByRole("alert")).toContainText("This project has no website it may test yet");
      await expect(dialog.getByRole("link", { name: "Open project settings" })).toHaveAttribute("href", "/agent?settings=project");
      await expect(dialog.getByLabel("Checklist file")).toBeDisabled();
      await noOverflow(page);
    });

    test("an address the project may not test stops before any create request", async ({ page }) => {
      const state = await open(page, (next) => { next.projectPolicy = { status: 200, body: projectPolicyOf("https://fixture.test") }; });
      const requests = trackRequests(page);
      const dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await dialog.getByLabel("Page to check", { exact: true }).fill("https://other.example/page");
      await dialog.getByRole("button", { name: "Create checklist" }).click();
      await expect(dialog).toContainText("This project is not allowed to test https://other.example");
      expect(state.created).toEqual([]);
      expect(requests.filter((entry) => entry === "POST /checklists")).toEqual([]);
      await expect(dialog).toBeVisible();
    });

    test("planning now: create, then ask Claude, then land on the checklist; the one scan box decides read_page and no search starts", async ({ page }) => {
      for (const scan of [true, false]) {
        const requests = trackRequests(page);
        const state = await open(page, ready);
        const dialog = await chooseFile(page);
        await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
        await dialog.getByLabel("Page to check", { exact: true }).fill("https://fixture.test/");
        await expect(dialog.getByRole("checkbox", { name: scanBox, exact: true })).toHaveCount(0);
        await dialog.getByRole("checkbox", { name: planNow, exact: true }).check();
        await expect(dialog.getByRole("checkbox", { name: scanBox, exact: true })).toBeChecked();
        await expect(dialog.getByRole("checkbox", { name: goneBox, exact: true })).toHaveCount(0);
        await expect(dialog.getByRole("checkbox")).toHaveCount(2);
        if (!scan) await dialog.getByRole("checkbox", { name: scanBox, exact: true }).uncheck();
        await dialog.getByRole("button", { name: "Create and plan with Claude" }).click();
        await expect(page).toHaveURL(new RegExp(`/checklists/${checklistId}$`));
        await expect.poll(() => state.analysisRequests.length).toBe(1);
        expect(state.analysisRequests[0].body).toEqual({ accept_text_transfer: true, read_page: scan });
        expect(state.created).toHaveLength(1);
        const order = writes(requests);
        expect(order.indexOf("POST /checklists")).toBeLessThan(order.indexOf(`POST /checklists/${checklistId}/analysis`));
        await expect(page.getByTestId("checklist-status").filter({ hasText: /^Plan ready to review$|^Waiting for approval$/ })).toBeVisible({ timeout: 15000 });
        await page.waitForTimeout(2600);
        expect(state.resolveRequests).toEqual([]);
        expect(requests.filter((entry) => entry === `POST /checklists/${checklistId}/resolve`)).toEqual([]);
        expect(await tickKeys(page)).toEqual([]);
        await page.unrouteAll({ behavior: "ignoreErrors" });
        await page.evaluate(() => sessionStorage.clear());
      }
    });

    test("a refused planning stores nothing and starts no search", async ({ page }) => {
      const state = await open(page, (next) => { ready(next); next.replies.analysis = { status: 409, body: { detail: { code: "dom_transfer_not_accepted" } } }; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await dialog.getByLabel("Page to check", { exact: true }).fill("https://fixture.test/");
      await dialog.getByRole("checkbox", { name: planNow, exact: true }).check();
      await dialog.getByRole("button", { name: "Create and plan with Claude" }).click();
      await expect(page.locator("[data-sonner-toast]").filter({ hasText: "planning did not start. Press Plan the checks with Claude" })).toBeVisible();
      await expect(page).toHaveURL(new RegExp(`/checklists/${checklistId}$`));
      expect(state.analysisRequests).toHaveLength(1);
      expect(await tickKeys(page)).toEqual([]);
      await page.waitForTimeout(2600);
      expect(state.resolveRequests).toEqual([]);
    });

    test("the planning box is unticked and the scan box is back to ticked after reopening the dialog and after choosing another sheet", async ({ page }) => {
      await open(page, ready);
      let dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await dialog.getByRole("checkbox", { name: planNow, exact: true }).check();
      await dialog.getByRole("checkbox", { name: scanBox, exact: true }).uncheck();
      await dialog.getByLabel("Sheet", { exact: true }).selectOption("Archive");
      await expect(dialog.getByRole("checkbox", { name: planNow, exact: true })).not.toBeChecked();
      await expect(dialog.getByRole("checkbox", { name: scanBox, exact: true })).toHaveCount(0);
      await dialog.getByRole("checkbox", { name: planNow, exact: true }).check();
      await expect(dialog.getByRole("checkbox", { name: scanBox, exact: true })).toBeChecked();
      await dialog.getByRole("checkbox", { name: scanBox, exact: true }).uncheck();
      await dialog.getByRole("button", { name: "Cancel" }).click();
      await expect(dialog).toBeHidden();
      dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await expect(dialog.getByRole("checkbox", { name: planNow, exact: true })).not.toBeChecked();
      await expect(dialog.getByRole("checkbox", { name: scanBox, exact: true })).toHaveCount(0);
      await dialog.getByRole("checkbox", { name: planNow, exact: true }).check();
      await expect(dialog.getByRole("checkbox", { name: scanBox, exact: true })).toBeChecked();
    });

    test("the hint of a box is its description, not its name", async ({ page }) => {
      await open(page, ready);
      const dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      const box = dialog.getByRole("checkbox", { name: planNow, exact: true });
      await expect(box).toHaveAccessibleDescription(/Sent to Claude/);
      await box.check();
      await expect(dialog.getByRole("checkbox", { name: scanBox, exact: true })).toHaveAccessibleDescription(/Nothing on the page is clicked or changed/);
    });

    test("the same file again: a listed checklist is opened, a copy of the file is suggested", async ({ page }) => {
      await open(page, (state) => {
        state.uploadReply = { status: 409, body: { detail: { code: "duplicate_upload", upload_id: uploadId } } };
        state.checklists = [{ ...summary, upload_id: uploadId, state: "resolved" }];
      });
      const dialog = await chooseFile(page);
      await expect(dialog.getByRole("alert")).toContainText("This file is already in this project");
      await expect(dialog.getByRole("alert")).toContainText("save a copy of the file");
      await expect(dialog.getByRole("link", { name: "Open Home (Waiting for approval)" })).toHaveAttribute("href", `/checklists/${checklistId}`);
      await expect(dialog.getByRole("button", { name: "Use this file again" })).toHaveCount(0);
    });

    test("the same file again with no checklist: the list is read again, then the upload is deleted and sent again", async ({ page }) => {
      const state = await open(page, (next) => { next.uploadReply = { status: 409, body: { detail: { code: "duplicate_upload", upload_id: uploadId } } }; });
      const requests = trackRequests(page);
      const dialog = await chooseFile(page);
      await expect(dialog.getByRole("alert")).toContainText("no checklist was made from it");
      const listed = state.listGets;
      state.uploadReply = null;
      const before = requests.length;
      await dialog.getByRole("button", { name: "Use this file again" }).click();
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      expect(state.listGets).toBe(listed + 1);
      expect(state.deletedUploads).toEqual([uploadId]);
      const sequence = requests.slice(before).filter((entry) => entry === "GET /checklists" || entry.startsWith("DELETE ") || entry === "POST /checklists/uploads");
      expect(sequence).toEqual(["GET /checklists", `DELETE /checklists/uploads/${uploadId}`, "POST /checklists/uploads"]);
    });

    test("the same file again, but the second read of the list now holds a checklist: nothing is deleted", async ({ page }) => {
      const state = await open(page, (next) => { next.uploadReply = { status: 409, body: { detail: { code: "duplicate_upload", upload_id: uploadId } } }; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByRole("button", { name: "Use this file again" })).toBeVisible();
      state.checklists = [{ ...summary, upload_id: uploadId }];
      await dialog.getByRole("button", { name: "Use this file again" }).click();
      await expect(dialog.getByRole("link", { name: /^Open Home \(/ })).toBeVisible();
      expect(state.deletedUploads).toEqual([]);
      expect(state.uploads).toHaveLength(1);
      await expect(dialog.getByRole("button", { name: "Use this file again" })).toHaveCount(0);
    });

    test("both footer buttons stay inside the screen with a mapped file", async ({ page }) => {
      await open(page, ready);
      const dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await dialog.getByRole("checkbox", { name: planNow, exact: true }).check();
      for (const name of ["Cancel", "Create and plan with Claude"]) {
        const box = (await dialog.getByRole("button", { name, exact: true }).boundingBox())!;
        expect(box.y).toBeGreaterThanOrEqual(0);
        expect(box.y + box.height).toBeLessThanOrEqual(viewport.height + 0.5);
        expect(box.x).toBeGreaterThanOrEqual(0);
        expect(box.x + box.width).toBeLessThanOrEqual(viewport.width + 0.5);
      }
      const overflow = await dialog.evaluate((element) => element.scrollWidth - element.clientWidth);
      expect(overflow).toBeLessThanOrEqual(1);
      // The last hint is not under the footer.
      const hintId = await dialog.getByRole("checkbox", { name: scanBox, exact: true }).getAttribute("aria-describedby");
      expect(hintId).toBeTruthy();
      // Scroll to the end of the dialog: a hint that is only partly behind the sticky footer counts as visible for scrollIntoViewIfNeeded.
      await dialog.evaluate((element) => { element.scrollTop = element.scrollHeight; });
      const covered = await page.evaluate((id) => { const hint = document.getElementById(id)!; const box = hint.getBoundingClientRect(); const top = document.elementFromPoint(box.left + 2, box.bottom - 2); return top !== null && hint.contains(top); }, hintId!);
      expect(covered, "the last hint is the element at its own bottom-left corner").toBe(true);
    });
  });
}

test("a file over 5 MB is refused in the browser, with no upload request sent", async ({ page }) => {
  const state = await open(page);
  const uploadRequests: string[] = [];
  page.on("request", (request) => { if (request.method() === "POST" && request.url().includes("/checklists/uploads")) uploadRequests.push(request.url()); });
  await page.getByRole("button", { name: "Upload checklist", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Upload a checklist" });
  await expect(dialog).toBeVisible();
  await dialog.getByLabel("Checklist file").setInputFiles({ name: "too-big.csv", mimeType: "text/csv", buffer: Buffer.alloc(5 * 1024 * 1024 + 1, "a") });
  await expect(dialog.getByRole("alert")).toContainText("File too large");
  await expect(dialog.getByRole("alert")).toContainText("The file is larger than 5 MB.");
  await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveCount(0);
  expect(state.uploads).toEqual([]);
  expect(uploadRequests).toEqual([]);
});

test("the sidebar links to the checklists page", async ({ page }) => {
  await open(page);
  await expect(page.getByRole("navigation", { name: "Primary navigation" }).getByRole("link", { name: "Checklists" })).toHaveAttribute("aria-current", "page");
});
