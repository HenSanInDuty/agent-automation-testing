import { expect, test, type Page } from "@playwright/test";
import { checklistId, installChecklistApi, newChecklistApiState, uploadId } from "./fixtures/checklist-api-mock.js";

// QA additions for phase 4 (checklist upload). Same rules as checklist-upload.spec.ts: a real dashboard at
// VISION_DASHBOARD_URL, the control plane replaced by the shared mock. Covers the gaps of the dev spec:
// 409/403/5xx/network on upload and create, the exact 5 MiB ceiling, replacing a file, a late answer, the busy state.
const dashboard = process.env.VISION_DASHBOARD_URL;
test.skip(!dashboard, "Set VISION_DASHBOARD_URL to the local dashboard fixture server.");

const viewports = [{ width: 1280, height: 720 }, { width: 390, height: 844 }] as const;
const csv = { name: "checklist.csv", mimeType: "text/csv", buffer: Buffer.from("Item,Content\nLogo,Shows the logo\n") };
const MiB5 = 5 * 1024 * 1024;

async function open(page: Page, setup: (state: ReturnType<typeof newChecklistApiState>) => void = () => {}) {
  const state = newChecklistApiState();
  setup(state);
  await installChecklistApi(page, dashboard!, state);
  await page.goto(`${dashboard}/checklists`);
  return state;
}

const noOverflow = async (page: Page) => {
  const { scrollWidth, innerWidth } = await page.evaluate(() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth }));
  expect(scrollWidth).toBeLessThanOrEqual(innerWidth);
  expect(await page.evaluate(() => [...document.querySelectorAll("[data-slot=table-container], [data-slot=dialog-content]")].filter((element) => element.scrollWidth > element.clientWidth + 1).length), "boxes wider than themselves").toBe(0);
};

async function openDialog(page: Page) {
  await page.getByRole("button", { name: "Upload checklist", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Upload a checklist" });
  await expect(dialog).toBeVisible();
  return dialog;
}

async function chooseFile(page: Page, file: Parameters<ReturnType<Page["locator"]>["setInputFiles"]>[0] = csv) {
  const dialog = await openDialog(page);
  await dialog.getByLabel("Checklist file").setInputFiles(file);
  return dialog;
}

for (const viewport of viewports) {
  test.describe(`QA ${viewport.width}x${viewport.height}`, () => {
    test.use({ viewport });

    test("QA-409 duplicate_upload on upload shows the conflict in words", async ({ page }) => {
      await open(page, (state) => { state.uploadReply = { status: 409, body: { detail: { code: "duplicate_upload", upload_id: uploadId } } }; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByRole("alert")).toContainText("This file is already in this project");
      await expect(dialog.getByRole("alert")).toContainText("no checklist was made from it");
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveCount(0);
      await noOverflow(page);
    });

    test("QA-5xx on upload says the control plane is unavailable and a later file works", async ({ page }) => {
      const state = await open(page, (next) => { next.uploadReply = { status: 500, body: { detail: "Internal Server Error" } }; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByRole("alert")).toContainText("The server is not responding");
      state.uploadReply = null;
      await dialog.getByLabel("Checklist file").setInputFiles(csv);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await expect(dialog.getByText("The server is not responding")).toHaveCount(0);
    });

    test("QA-403 on upload shows the server message, not a blank", async ({ page }) => {
      await open(page, (state) => { state.uploadReply = { status: 403, body: { detail: "CSRF token missing." } }; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByRole("alert")).toContainText("That did not work");
      await expect(dialog.getByRole("alert")).toContainText("CSRF token missing.");
    });

    test("QA-net a dropped connection on upload says the control plane cannot be reached", async ({ page }) => {
      await open(page);
      await page.route("**/api/v1/checklists/uploads", (route) => (route.request().method() === "POST" ? route.abort("connectionrefused") : route.fallback()));
      const dialog = await chooseFile(page);
      await expect(dialog.getByRole("alert")).toContainText("Cannot reach the server");
      await expect(dialog.getByText("Reading the file...")).toHaveCount(0);
    });

    test("QA-create-409 and create-5xx keep the form with words", async ({ page }) => {
      const state = await open(page, (next) => { next.createReply = { status: 409, body: { detail: { code: "source_deleted" } } }; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await dialog.getByLabel("Page to check", { exact: true }).fill("https://fixture.test/");
      await dialog.getByRole("button", { name: "Create checklist" }).click();
      await expect(dialog.getByRole("alert")).toContainText("The uploaded file was deleted. Upload it again.");
      state.createReply = { status: 502, body: { detail: "bad gateway" } };
      await dialog.getByRole("button", { name: "Create checklist" }).click();
      await expect(dialog.getByRole("alert")).toContainText("The server is not responding");
      await expect(dialog.getByLabel("Page to check", { exact: true })).toHaveValue("https://fixture.test/");
      await expect(dialog.getByRole("button", { name: "Create checklist" })).toBeEnabled();
      await noOverflow(page);
    });

    test("QA-create-busy while creating the button is disabled and shows a spinner; one request only", async ({ page }) => {
      const state = await open(page);
      let release: () => void = () => {};
      const gate = new Promise<void>((resolve) => { release = resolve; });
      await page.route("**/api/v1/checklists", async (route) => {
        if (route.request().method() !== "POST") return route.fallback();
        await gate;
        return route.fallback();
      });
      const dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await dialog.getByLabel("Page to check", { exact: true }).fill("https://fixture.test/");
      const create = dialog.getByRole("button", { name: "Create checklist" });
      await create.click();
      await expect(create).toBeDisabled();
      await expect(dialog.getByRole("button", { name: "Cancel" })).toBeDisabled();
      await page.keyboard.press("Escape");
      await expect(dialog).toBeVisible(); // closing is refused while the create is in flight
      expect(state.created).toEqual([]);
      release();
      await expect(page).toHaveURL(new RegExp(`/checklists/${checklistId}$`));
      expect(state.created).toHaveLength(1);
    });

    test("QA-map-hint a sheet whose headings are not Vietnamese still suggests what it can", async ({ page }) => {
      await open(page);
      const dialog = await chooseFile(page);
      await dialog.getByLabel("Sheet", { exact: true }).selectOption("Archive"); // Item, Content, PC, Mobile
      await expect(dialog.getByLabel("Item", { exact: true })).toHaveValue("0");
      await expect(dialog.getByLabel("What to check", { exact: true })).toHaveValue("1");
      await expect(dialog.getByLabel("Desktop result", { exact: true })).toHaveValue("");
      await expect(dialog.getByLabel("Mobile result", { exact: true })).toHaveValue("3");
      await noOverflow(page);
    });

    test("QA-replace choosing a second file removes the first stored upload and shows the second", async ({ page }) => {
      const state = await open(page);
      const dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await dialog.getByLabel("Checklist file").setInputFiles({ name: "second.csv", mimeType: "text/csv", buffer: Buffer.from("Item,Content\nB,b\n") });
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      expect(state.uploads.map((entry) => entry.filename)).toEqual(["checklist.csv", "second.csv"]);
      await expect.poll(() => state.deletedUploads).toEqual([uploadId]);
    });

    test("QA-late an answer for a file that was replaced by a too-large one is dropped and its upload removed", async ({ page }) => {
      const state = await open(page, (next) => { next.holdUpload = true; });
      const dialog = await chooseFile(page);
      await expect(dialog.getByText("Reading the file...")).toBeVisible();
      // The input is disabled while reading; remove the gate the way a keyboard user cannot, to exercise the guard.
      await dialog.getByLabel("Checklist file").evaluate((input: HTMLInputElement) => { input.disabled = false; });
      await dialog.getByLabel("Checklist file").setInputFiles({ name: "big.csv", mimeType: "text/csv", buffer: Buffer.alloc(MiB5 + 1, "a") });
      await expect(dialog.getByRole("alert")).toContainText("File too large");
      state.releaseUpload();
      await expect.poll(() => state.deletedUploads).toEqual([uploadId]);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveCount(0);
      await expect(dialog.getByRole("alert")).toContainText("File too large");
    });

    test("QA-boundary exactly 5 MiB is sent; 5 MiB + 1 is not; the error clears when a valid file follows", async ({ page }) => {
      const state = await open(page);
      const dialog = await chooseFile(page, { name: "big.csv", mimeType: "text/csv", buffer: Buffer.alloc(MiB5 + 1, "a") });
      await expect(dialog.getByRole("alert")).toContainText("File too large");
      expect(state.uploads).toEqual([]);
      await dialog.getByLabel("Checklist file").setInputFiles({ name: "edge.csv", mimeType: "text/csv", buffer: Buffer.alloc(MiB5, "a") });
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      await expect(dialog.getByText("File too large")).toHaveCount(0);
      expect(state.uploads).toHaveLength(1);
      expect(state.uploads[0].filename).toBe("edge.csv");
      expect(state.uploads[0].bytes).toBeGreaterThanOrEqual(MiB5);
    });

    test("QA-unicode a long Vietnamese file name is sent intact and the dialog stays inside the viewport", async ({ page }) => {
      const state = await open(page, (next) => { next.holdUpload = false; });
      const name = `${"Danh sách kiểm tra giao diện trang chủ — Đạt/Không đạt ".repeat(4)}.csv`;
      const dialog = await chooseFile(page, { name, mimeType: "text/csv", buffer: csv.buffer });
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      expect(state.uploads[0].filename).toBe(Buffer.from(name, "utf8").toString("latin1"));
      await noOverflow(page);
      const box = await dialog.boundingBox();
      expect(box!.x + box!.width).toBeLessThanOrEqual(viewport.width + 1);
    });

    test("QA-focus opening the dialog moves focus inside it and reopening starts clean", async ({ page }) => {
      await open(page);
      const dialog = await chooseFile(page);
      await expect(dialog.getByLabel("Sheet", { exact: true })).toHaveValue("Home");
      expect(await page.evaluate(() => document.activeElement?.closest("[role=dialog]") !== null)).toBe(true);
      await dialog.getByLabel("Page to check", { exact: true }).fill("https://x.test/");
      await dialog.getByRole("button", { name: "Cancel" }).click();
      await expect(dialog).toBeHidden();
      const again = await openDialog(page);
      await expect(again.getByLabel("Sheet", { exact: true })).toHaveCount(0);
      await expect(again.getByRole("button", { name: "Create checklist" })).toBeDisabled();
    });

    test("QA-list-403 is worded, not blank", async ({ page }) => {
      await open(page, (state) => { state.listReply = { status: 403, body: { detail: "Forbidden." } }; });
      await expect(page.getByRole("alert", { name: "Error state" })).toContainText(/Request refused|That did not work|Forbidden/);
      await noOverflow(page);
    });
  });
}
