import assert from "node:assert/strict";
import test from "node:test";
import { ControlPlaneError, apiRequest } from "./api-client.ts";
import { checklistExportUrl, requestAnalysis, uploadChecklist } from "./checklist-api.ts";
import { checklistUploadMaxBytes, columnProblems, columnRoles, duplicateUploadId, duplicateView, emptyDraft, errorView, findWords, isTooLarge, listWords, originOf, problemText, suggestColumns, suggestedTarget, targetProblem, targetProblemText, toColumnMap, toastLong, toastPlace, tooLargeView, uploadForm, uploadWords } from "./checklist-model.ts";
import type { ChecklistState, ChecklistSummary } from "./checklist-types.ts";

const headers = ["STT", "Trang", "Khu vực", "Item", "Nội dung", "Label", "Kết quả desktop", "Kết quả mobile"];

test("headings suggest a column for every role, ignoring case and diacritics", () => {
  assert.deepEqual(suggestColumns(headers), { page: "1", area: "2", item: "3", content: "4", label: "5", result_desktop: "6", result_mobile: "7" });
  assert.deepEqual(suggestColumns(["PAGE", "AREA", "ITEM", "CONTENT", "LABEL", "Desktop", "Mobile"]), { page: "0", area: "1", item: "2", content: "3", label: "4", result_desktop: "5", result_mobile: "6" });
});

test("a heading that fits no role, or a role already taken, stays unmapped", () => {
  assert.deepEqual(suggestColumns(["Ghi chú", "Trạng thái", "Item", "Item (cũ)"]), { ...emptyDraft(), item: "2" });
  assert.deepEqual(suggestColumns([]), emptyDraft());
  // "Trạng thái desktop" is a result column, not the page column.
  assert.equal(suggestColumns(["Trạng thái desktop"]).result_desktop, "0");
  assert.equal(suggestColumns(["Trạng thái desktop"]).page, "");
});

test("the column map needs item, content and both result columns, each on its own column", () => {
  const draft = suggestColumns(headers);
  assert.deepEqual(columnProblems(draft), []);
  assert.deepEqual(columnProblems(emptyDraft()).map((p) => `${p.role}:${p.kind}`), ["item:missing", "content:missing", "result_desktop:missing", "result_mobile:missing"]);
  assert.deepEqual(columnProblems({ ...draft, label: "", page: "" }), []);
  const clash = columnProblems({ ...draft, content: "3" });
  assert.deepEqual(clash.map((p) => `${p.role}:${p.kind}`), ["item:duplicate", "content:duplicate"]);
  assert.equal(toColumnMap({ ...draft, content: "3" }, 1), null);
  assert.equal(toColumnMap({ ...draft, result_mobile: "" }, 1), null);
});

test("the request column map uses 0-based indexes, null for unmapped optional roles, and the previewed heading row", () => {
  assert.deepEqual(toColumnMap({ ...suggestColumns(headers), page: "", label: "" }, 2), { header_row: 2, page: null, area: 2, item: 3, content: 4, label: null, result_desktop: 6, result_mobile: 7 });
  assert.equal(toColumnMap(suggestColumns(headers), null), null, "an empty sheet has no heading row");
  assert.equal(toColumnMap({ ...suggestColumns(headers), item: "0" }, 1)?.item, 0, "column 0 is a real column");
});

test("the upload form has exactly the project and the file", () => {
  const file = new File(["a,b"], "checklist.csv", { type: "text/csv" });
  const form = uploadForm("project-1", file);
  assert.deepEqual([...form.keys()].sort(), ["file", "project_id"]);
  assert.equal(form.get("project_id"), "project-1");
  assert.equal((form.get("file") as File).name, "checklist.csv");
});

test("a file over the upload ceiling is refused in the browser; exactly the ceiling is not", () => {
  // Same number as the control plane's checklist_upload_max_bytes default (5 MiB).
  assert.equal(checklistUploadMaxBytes, 5 * 1024 * 1024);
  assert.equal(isTooLarge({ size: checklistUploadMaxBytes }), false);
  assert.equal(isTooLarge({ size: checklistUploadMaxBytes - 1 }), false);
  assert.equal(isTooLarge({ size: checklistUploadMaxBytes + 1 }), true);
  assert.equal(isTooLarge({ size: 0 }), false);
  assert.deepEqual(tooLargeView, { title: "File too large", message: "The file is larger than 5 MB. Keep only the checklist sheet and try again." });
  assert.equal(errorView(new ControlPlaneError(413, "x", undefined, { reject_reason: "too_large" })), tooLargeView);
});

test("control plane refusals become readable text, including the reject reason", () => {
  assert.match(errorView(new ControlPlaneError(422, "x", undefined, { reject_reason: "macro_workbook" })).message, /macros/);
  assert.equal(errorView(new ControlPlaneError(422, "x", undefined, { reject_reason: "brand_new_reason" })).message, "The file was refused (code: brand_new_reason). Give this code to an administrator.");
  assert.equal(errorView(new ControlPlaneError(413, "x", undefined, { reject_reason: "too_large" })).title, "File too large");
  assert.equal(errorView(new ControlPlaneError(404, "Checklist resource not found.")).title, "Not available");
  assert.match(errorView(new ControlPlaneError(409, "x", "duplicate_upload", { code: "duplicate_upload" })).message, /uploaded before/);
  assert.equal(errorView(new ControlPlaneError(409, "Raw server text", "unknown_code")).message, "Raw server text");
  assert.equal(errorView(new ControlPlaneError(503, "x")).title, "The server is not responding");
  assert.equal(errorView(new TypeError("Failed to fetch")).title, "Cannot reach the server");
});

async function capture(run: () => Promise<unknown>, reply: Response = new Response("{}", { status: 200 })) {
  const original = globalThis.fetch;
  let received: Request | undefined;
  globalThis.fetch = async (input, init) => { received = new Request(input, init); return reply; };
  try { await run(); } finally { globalThis.fetch = original; }
  return received!;
}

test("an upload request carries the boundary header the runtime writes, not a JSON content type", async () => {
  const received = await capture(() => uploadChecklist("http://cp", "project-1", new File(["x"], "c.csv", { type: "text/csv" })));
  assert.equal(received.method, "POST");
  assert.match(received.url, /\/api\/v1\/checklists\/uploads$/);
  assert.match(received.headers.get("content-type") ?? "", /^multipart\/form-data; boundary=/);
  assert.equal(received.headers.get("accept"), "application/json");
  assert.equal(received.headers.has("x-csrf-token"), true);
  const form = await received.formData();
  assert.equal(form.get("project_id"), "project-1");
});

test("a JSON request still gets application/json, and an explicit content type is kept", async () => {
  const json = await capture(() => apiRequest("http://cp", "/x", { method: "POST", body: JSON.stringify({ a: 1 }) }));
  assert.equal(json.headers.get("content-type"), "application/json");
  const explicit = await capture(() => apiRequest("http://cp", "/x", { method: "POST", body: "a", headers: { "Content-Type": "text/plain" } }));
  assert.equal(explicit.headers.get("content-type"), "text/plain");
});

test("an analysis request sends the JSON true, an explicit read_page and an idempotency key", async () => {
  const received = await capture(() => requestAnalysis("http://cp", "abc", true), new Response("{}", { status: 202 }));
  assert.match(received.url, /\/api\/v1\/checklists\/abc\/analysis$/);
  assert.deepEqual(await received.json(), { accept_text_transfer: true, read_page: true });
  assert.ok(received.headers.get("idempotency-key"));
});

test("the control plane's 409 code and 422 reject reason reach the thrown error; a 204 resolves empty", async () => {
  const original = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: { code: "plan_changed" } }), { status: 409 });
  try {
    const conflict = await apiRequest("http://cp", "/x").catch((e) => e) as ControlPlaneError;
    assert.equal(conflict.code, "plan_changed");
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: { reject_reason: "zip_encrypted" } }), { status: 422 });
    const error = await apiRequest("http://cp", "/x").catch((e) => e) as ControlPlaneError;
    assert.equal(error.status, 422);
    assert.equal(error.detail?.reject_reason, "zip_encrypted");
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: "plain text" }), { status: 404 });
    const plain = await apiRequest("http://cp", "/x").catch((e) => e) as ControlPlaneError;
    assert.equal(plain.detail, undefined);
    globalThis.fetch = async () => new Response(null, { status: 204 });
    assert.equal(await apiRequest("http://cp", "/x", { method: "DELETE" }), undefined);
  } finally { globalThis.fetch = original; }
});

test("the export is a plain link", () => {
  assert.equal(checklistExportUrl("http://cp", "abc"), "http://cp/api/v1/checklists/abc/export.xlsx");
});

test("the column labels and hints are the words of the glossary, and a clash says so", () => {
  assert.deepEqual(columnRoles.map((role) => role.label), ["Page", "Area", "Item", "What to check", "Text on the page", "Desktop result", "Mobile result"]);
  assert.ok(columnRoles.every((role) => !role.label.includes("(optional)")), "the component adds the word optional");
  assert.equal(columnRoles[3].hint, "The sentence that says what must be true");
  assert.equal(problemText({ role: "item", kind: "missing" }), "Choose a column.");
  assert.equal(problemText({ role: "item", kind: "duplicate" }), "This column is already used for another field.");
});

test("refusals of the file reader and the create request have their own titles", () => {
  const refused = (status: number, detail: Record<string, unknown>, code?: string) => errorView(new ControlPlaneError(status, "server text", code, detail));
  assert.deepEqual(refused(422, { reject_reason: "csv_not_utf8" }), { title: "This file cannot be used", message: "The .csv file uses a text format that cannot be read. Save it again as CSV UTF-8 (comma delimited) and try again." });
  assert.equal(refused(422, { reject_reason: "zip_corrupt" }).message, refused(422, { reject_reason: "zip_duplicate_entry" }).message);
  assert.equal(refused(422, { reject_reason: "no_check_rows" }).title, "No rows to check were found");
  assert.match(refused(422, { reject_reason: "no_check_rows" }).message, /type a dash \(-\)/);
  assert.deepEqual(refused(422, { reject_reason: "invalid_target_url" }), { title: "This page address cannot be used", message: "Enter a full web address that starts with http:// or https://." });
  assert.equal(refused(422, { reject_reason: "target_origin_not_allowed" }).title, "This page address cannot be used");
  assert.match(refused(422, { reject_reason: "target_origin_not_allowed" }).message, /Allowed origins\.$/);
  assert.equal(refused(422, { reject_reason: "too_many_rows" }).message, "This sheet has more than 500 rows to check. Split it into smaller sheets.");
  assert.equal(refused(422, { reject_reason: "sheet_not_found" }).message, "That sheet is no longer in the file.");
  assert.deepEqual(errorView(new ControlPlaneError(422, "Value error")), { title: "That did not work", message: "Value error" }, "a 422 with no reason and no code");
  assert.deepEqual(refused(409, { code: "duplicate_upload" }, "duplicate_upload"), { title: "This file is already in this project", message: "It was uploaded before." });
  assert.deepEqual(refused(409, {}, "source_deleted"), { title: "This cannot be done right now", message: "The uploaded file was deleted. Upload it again." });
  assert.deepEqual(refused(409, {}, "checklist_running"), { title: "This cannot be done right now", message: "The checks are still running. Try again when they finish." });
  assert.deepEqual(refused(409, {}, "other_code"), { title: "This cannot be done right now", message: "server text" });
  assert.deepEqual(errorView(new ControlPlaneError(503, "x")), { title: "The server is not responding", message: "Wait a moment and try again. Nothing was lost." });
  assert.deepEqual(errorView(new TypeError("Failed to fetch")), { title: "Cannot reach the server", message: "Check your internet connection and try again." });
  assert.equal(errorView(new ControlPlaneError(400, "Bad")).title, "That did not work");
  assert.equal(errorView(new ControlPlaneError(413, "x")).title, "File too large");
});

test("originOf keeps the origin of a web address and nothing else", () => {
  assert.equal(originOf("https://shop.test/a?b"), "https://shop.test");
  assert.equal(originOf("  http://shop.test:8080/x "), "http://shop.test:8080");
  assert.equal(originOf("shop"), null);
  assert.equal(originOf("ftp://x"), null);
  assert.equal(originOf(""), null);
  assert.equal(originOf("javascript:alert(1)"), null);
});

test("targetProblem and its words", () => {
  const a = ["https://a.test"];
  assert.equal(targetProblem("", a), "missing");
  assert.equal(targetProblem("   ", null), "missing");
  assert.equal(targetProblem("https://b.test/x", a), "not_allowed");
  assert.equal(targetProblem("https://a.test/any/path", a), null);
  assert.equal(targetProblem("a.test", null), "not_web");
  assert.equal(targetProblem("https://b.test", null), null, "unknown websites never block");
  assert.equal(targetProblem("https://b.test", ["*"]), null);
  assert.equal(targetProblem("https://a.test/x", ["https://a.test/"]), null, "only the origin is compared");
  assert.equal(targetProblem("https://b.test", []), "not_allowed");
  assert.equal(targetProblemText("missing", "", a), "Enter the address of the page to check.");
  assert.equal(targetProblemText("not_web", "a.test", a), "Enter a full web address that starts with http:// or https://.");
  assert.equal(targetProblemText("not_allowed", "https://b.test/x", ["https://a.test", "https://c.test"]), "This project is not allowed to test https://b.test. Allowed: https://a.test, https://c.test.");
});

test("suggestedTarget prefers the last address when its website is allowed", () => {
  assert.equal(suggestedTarget(["https://a.test"], null), "https://a.test/");
  assert.equal(suggestedTarget(["https://a.test", "https://b.test"], "https://b.test/p"), "https://b.test/p");
  assert.equal(suggestedTarget(["https://a.test", "https://b.test"], "https://c.test/p"), "");
  assert.equal(suggestedTarget(["https://a.test"], "https://c.test/p"), "https://a.test/");
  assert.equal(suggestedTarget(["*"], null), "");
  assert.equal(suggestedTarget(["*"], "https://c.test/p"), "https://c.test/p");
  assert.equal(suggestedTarget(null, "https://c.test/p"), "https://c.test/p");
  assert.equal(suggestedTarget(null, null), "");
  assert.equal(suggestedTarget([], null), "");
});

test("duplicateView tells the three cases apart", () => {
  const checklist = (id: string, upload_id: string, state: ChecklistState = "parsed"): ChecklistSummary => ({ id, upload_id, sheet_name: `Sheet ${id}`, target_url: "https://a.test/", state, created_by: "ann", created_at: "2026-12-01T00:00:00Z", row_count: 3 });
  const label = (state: ChecklistState) => state.toUpperCase();
  const used = duplicateView("u1", [checklist("c1", "u1", "done"), checklist("c2", "u2"), checklist("c3", "u1")], label);
  assert.equal(used.title, uploadWords.duplicateTitle);
  assert.equal(used.message, uploadWords.duplicateUsed);
  assert.deepEqual(used.links, [{ href: "/checklists/c1", label: "Open Sheet c1 (DONE)" }, { href: "/checklists/c3", label: "Open Sheet c3 (PARSED)" }]);
  assert.equal(used.canReuse, false);
  const unused = duplicateView("u9", [checklist("c1", "u1")], label);
  assert.deepEqual([unused.message, unused.links, unused.canReuse], ["It was uploaded before, but no checklist was made from it.", [], true]);
  assert.equal(duplicateView("u9", [], label).canReuse, true);
  for (const unknown of [duplicateView("u1", null, label), duplicateView(null, [checklist("c1", "u1")], label)]) assert.deepEqual([unknown.message, unknown.links, unknown.canReuse], ["It was uploaded before. Close this window and look for it in the list.", [], false]);
  assert.match(used.message, /^It was uploaded before\./);
});

test("duplicateUploadId reads the upload id of a 409 duplicate", () => {
  assert.equal(duplicateUploadId(new ControlPlaneError(409, "x", "duplicate_upload", { code: "duplicate_upload", upload_id: "u1" })), "u1");
  assert.equal(duplicateUploadId(new ControlPlaneError(409, "x", undefined, { code: "duplicate_upload", upload_id: "u1" })), "u1");
  assert.equal(duplicateUploadId(new ControlPlaneError(409, "x", "duplicate_upload", { code: "duplicate_upload" })), null);
  assert.equal(duplicateUploadId(new ControlPlaneError(409, "x", "source_deleted", { code: "source_deleted", upload_id: "u1" })), null);
  assert.equal(duplicateUploadId(new ControlPlaneError(422, "x", "duplicate_upload", { upload_id: "u1" })), null);
  assert.equal(duplicateUploadId(new TypeError("Failed to fetch")), null);
  assert.equal(duplicateUploadId(null), null);
});

test("the words of the upload dialog, the list and the find box", () => {
  assert.equal(uploadWords.sheetOption("Home", false, 196), "Home - 196 rows");
  assert.equal(uploadWords.sheetOption("Archive", true, 1), "Archive (hidden) - 1 row");
  assert.equal(uploadWords.project("Shop"), "Project: Shop");
  assert.equal(uploadWords.columnsMissing(["Item", "What to check"]), "We could not find a column for: Item, What to check. Choose them below.");
  assert.equal(uploadWords.columnOption(3, "Item"), "Column 3: Item");
  assert.equal(uploadWords.skippedRows(5, 9), "Read 5 of 9 rows of the sheet. Rows with both result cells empty, such as headings, were skipped.");
  assert.equal(uploadWords.planNowBlocked("Claude is not connected."), "Claude is not ready: Claude is not connected. You can still create the checklist.");
  assert.ok(uploadWords.planNowHint("claude-opus-5-5", true).startsWith("Sent to Claude (claude-opus-5-5), an AI model by Anthropic:"));
  assert.ok(uploadWords.planNowHint("m", true).endsWith(findWords.beforeApproval(true)));
  assert.equal(uploadWords.targetHint(["https://a.test", "https://b.test"]), "Every row of this sheet is checked on this one page. This project may test: https://a.test, https://b.test.");
  for (const none of [null, [], ["*"], ["https://a.test", "*"]]) assert.equal(uploadWords.targetHint(none), "Every row of this sheet is checked on this one page.");
  assert.equal(uploadWords.noSiteHref, "/agent?settings=project");
  assert.ok(findWords.boxHint("").startsWith("We open the page in a test browser and read it"));
  assert.ok(findWords.boxHint("https://a.test/").startsWith("We open https://a.test/ in a test browser"));
  assert.equal(findWords.beforeApproval(true), "No check runs until a second person approves the plan. Before that, the page is only opened and read, and only when you ask for it.");
  assert.deepEqual(listWords.columns, { checklist: "Checklist", status: "Status", next: "Next step", rows: "Rows", target: "Page to check", created: "Created" });
  assert.deepEqual([toastPlace, toastLong], [{ position: "top-center" }, { position: "top-center", duration: 10000 }]);
});
