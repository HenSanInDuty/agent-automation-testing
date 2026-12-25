import assert from "node:assert/strict";
import test from "node:test";
import { cropUrl, getPageMap } from "./checklist-api.ts";
import { approvalLines, approvalSummary, approveWords, cellNote, checkKindSpec, codeSentence, guideFor, isScanned, joinResults, multiGapWords, multiTargetKinds, pageReadLine, planGap, planSentence, scanTimeText, scanWords, takesManyTargets, unknownAgentLimit, withRequest, type CheckKind, type GuideInput } from "./checklist-review-model.ts";
import { bindingOf, dataRequests, hasPageMap, mapCounts, mapGuide, requestFields, requestGroups, requestLabel, scanLine, scanTime } from "./checklist-scan-model.ts";
import type { AnalysisStatus, ChecklistResults, ChecklistRow, ResolveEntry, RowPlan, ScanRequest, ScanState, ScanStatus, TargetRef } from "./checklist-types.ts";

// The page scan, phase 7: the line about the scan, how a row relates to the map, the two guide cards, the new API helpers.

const scan = (over: Partial<ScanStatus> = {}): ScanStatus => ({ state: "done", scanned_at: "2026-12-25T21:40:00Z", elements: 412, requests: 38, viewports: { desktop: true, mobile: true }, truncated: false, reason: null, ...over });
const answer = (over: Partial<Pick<AnalysisStatus, "page" | "page_reason" | "batches" | "scan">> = {}) => ({ page: "read" as const, page_reason: null, batches: [], scan: scan(), ...over });
const line = (over: Parameters<typeof answer>[0] = {}) => scanLine(answer(over), "UTC");

test("every scan state has its own line", () => {
  assert.equal(line({ scan: scan({ state: "running", scanned_at: null, viewports: { desktop: true, mobile: false } }) }), "Scanning the page… desktop done, mobile in progress.");
  assert.equal(line({ scan: scan({ state: "running", scanned_at: null, viewports: { desktop: false, mobile: false } }) }), "Scanning the page…");
  assert.equal(line(), "Scanned 412 elements and 38 data requests on desktop and mobile, 25 Dec 2026 21:40.");
  assert.equal(line({ scan: scan({ elements: 1, requests: 1 }) }), "Scanned 1 element and 1 data request on desktop and mobile, 25 Dec 2026 21:40.");
  assert.equal(line({ scan: scan({ state: "partial", viewports: { desktop: true, mobile: false } }) }), "Scanned 412 elements and 38 data requests on desktop only, 25 Dec 2026 21:40. The mobile screen could not be scanned, so rows that need it stay unmatched.");
  assert.equal(line({ scan: scan({ truncated: true }) }), `${line()} ${scanWords.truncated}`);
  assert.equal(line({ scan: scan({ state: "done", elements: 0, requests: 0 }) }), scanWords.empty);
  assert.equal(line({ scan: scan({ state: "failed", elements: 0, requests: 0, reason: "nothing_scanned" }) }), scanWords.empty);
  assert.equal(line({ page: "off", page_reason: "target_origin_not_allowed", scan: scan({ state: "none", scanned_at: null }) }), "The page was not scanned: its address is not in this project's allowed origins.");
  assert.equal(line({ page: "off", page_reason: "disabled", scan: scan({ state: "none", scanned_at: null }) }), "Page scanning is turned off on this server.");
  assert.equal(line({ page: "off", page_reason: "not_asked", scan: scan({ state: "none", scanned_at: null }) }), "The page was not scanned (you chose not to).");
});

test("a failed scan names the reason, in the server's fixed codes and in the plan's words", () => {
  const failed = (reason: string | null) => line({ scan: scan({ state: "failed", elements: 0, requests: 0, reason }) });
  const tail = "This plan comes from the checklist text only and every row is written by hand; plan again to retry.";
  assert.equal(failed("timeout"), `The page could not be scanned: it did not finish loading in time. ${tail}`);
  assert.equal(failed("not_in_time"), failed("timeout"));
  assert.equal(failed("load_failed"), `The page could not be scanned: it could not be opened. ${tail}`);
  for (const code of ["run_failed", "run_missing", "map_invalid", "no_scan"]) assert.equal(failed(code), failed("load_failed"), code);
  assert.equal(failed("too_large"), `The page could not be scanned: it is too large to scan. ${tail}`);
  assert.equal(failed("something_new"), `The page could not be scanned. ${tail}`);
  assert.equal(failed(null), `The page could not be scanned. ${tail}`);
});

test("a scan that has not started yet (page pending) reads as scanning", () => {
  assert.equal(line({ page: "pending", scan: scan({ state: "none", scanned_at: null }) }), scanWords.running);
});

test("an older checklist or server gets exactly the line it got before", () => {
  const none = scan({ state: "none", scanned_at: null, elements: 0, requests: 0, viewports: {} });
  for (const base of [answer({ page: "read" }), answer({ page: "missing" }), answer({ page: "off", page_reason: "source_rejected" }), answer({ page: "partial", batches: [] })]) {
    const { page, page_reason, batches } = base;
    assert.equal(scanLine({ ...base, scan: none }, "UTC"), pageReadLine({ page, page_reason, batches }));
  }
  const older = { page: "read" as const, page_reason: null, batches: [] };
  assert.equal(scanLine(older), pageReadLine(older));
  assert.equal(scanLine(older), "Claude saw the page: element names come from the page as it first loads.");
  assert.equal(scanLine({ page: "off", page_reason: null, batches: [] }), null);
  assert.equal(scanLine(null), null);
});

test("every scan state is covered", () => {
  const states: ScanState[] = ["none", "running", "done", "partial", "failed"];
  for (const state of states) assert.doesNotThrow(() => scanLine(answer({ scan: scan({ state }) }), "UTC"), state);
});

test("the time is day, short month, year and 24-hour clock; an unreadable one is told as just now", () => {
  assert.equal(scanTime("2026-12-25T21:40:00Z", "UTC"), "25 Dec 2026 21:40");
  assert.equal(scanTime("2026-01-02T03:04:00Z", "UTC"), "2 Jan 2026 03:04");
  assert.equal(scanTime(null), "just now");
  assert.equal(scanTime("not a date"), "just now");
});

test("a checklist has a page map only when the scan finished on some screen", () => {
  assert.equal(hasPageMap(scan({ state: "done" })), true);
  assert.equal(hasPageMap(scan({ state: "partial" })), true);
  for (const state of ["none", "running", "failed"] as const) assert.equal(hasPageMap(scan({ state })), false, state);
  assert.equal(hasPageMap(undefined), false);
  assert.equal(hasPageMap(null), false);
});

// ---- rows ----------------------------------------------------------------------------------------------------------------

const entry = (over: Partial<ResolveEntry> = {}): ResolveEntry => ({ count: 1, tag: "a", name: "Cart", source: "scan", element: "e1", ...over });
const target = (over: TargetRef = {}): TargetRef => ({ role: "link", name: "Cart", ...over });
const row = (no: number, plan: Partial<RowPlan> | null, resolve: ChecklistRow["resolve"] = null): ChecklistRow => ({
  id: `r${no}`, row_no: no, page: "", area: "", item: "", content: "", label: "", orig_desktop: "", orig_mobile: "",
  plan: plan === null ? null : { row_no: no, row_class: "check", confidence: 0.9, check_kind: "viewport_visible", target: target({ element: "e1" }), ...plan },
  plan_source: null, edited_by: null, resolve,
});
const matched = row(1, {}, { desktop: entry(), mobile: entry() });
const unsure = row(2, { confidence: 0.5 }, { desktop: entry() });
const edge = row(3, { confidence: 0.6 }, { desktop: entry() });
const byHand = row(4, { target: target() });
const unbound = row(5, { target: null });
const emptyTarget = row(6, { target: target({ role: "", name: "" }) });
const namedButGone = row(7, { target: target({ element: "e9" }) });
const agent = row(8, { row_class: "agent", target: null, check_kind: null });
const manual = row(9, { row_class: "manual", target: null, check_kind: null });
const unplanned = row(10, null);
const pageLevel = row(11, { check_kind: "seo_meta", target: null });
const pageLevelScanned = row(12, { check_kind: "seo_meta", target: null }, { desktop: entry({ tag: "page", element: null }) });
const several = row(13, { target: null, targets: [target({ element: "e1" }), target({ element: "e2" })] }, { desktop: entry() });
const mixed = row(14, { target: null, targets: [target({ element: "e1" }), target()] });

test("a row is classed from its plan and its resolve", () => {
  const cases: [string, ChecklistRow, string][] = [
    ["sure match", matched, "matched"], ["unsure below 0.6", unsure, "unsure"], ["0.6 is sure", edge, "matched"], ["described by hand", byHand, "by_hand"],
    ["no target", unbound, "unbound"], ["empty target", emptyTarget, "unbound"], ["names an element the map cannot confirm", namedButGone, "unbound"],
    ["agent row", agent, "not_check"], ["manual row", manual, "not_check"], ["no plan", unplanned, "not_check"], ["page-level kind", pageLevel, "not_check"],
    ["page-level kind the scan resolved", pageLevelScanned, "matched"], ["several elements, all matched", several, "matched"], ["several elements, one described by hand", mixed, "by_hand"],
  ];
  for (const [name, item, expected] of cases) assert.equal(bindingOf(item), expected, name);
});

test("a resolve that the old search wrote (no source) never counts as matched by the scan", () => {
  assert.equal(bindingOf(row(1, { target: target() }, { desktop: entry({ source: undefined, element: undefined }) })), "by_hand");
});

test("the counts for the two cards", () => {
  const all = [matched, unsure, edge, byHand, unbound, emptyTarget, namedButGone, agent, manual, unplanned, pageLevel, pageLevelScanned, several, mixed];
  assert.deepEqual(mapCounts(all), { checks: 10, matched: 4, unsure: 1, byHand: 2, unbound: 3, uncertain: 4, unfound: 5 });
  assert.deepEqual(mapCounts([agent, manual]), { checks: 0, matched: 0, unsure: 0, byHand: 0, unbound: 0, uncertain: 0, unfound: 0 });
  assert.deepEqual(mapCounts([]), { checks: 0, matched: 0, unsure: 0, byHand: 0, unbound: 0, uncertain: 0, unfound: 0 });
});

test("mapGuide is null for a checklist without a page map", () => {
  const rows = [matched, unsure, byHand];
  assert.equal(mapGuide(undefined, rows), null);
  assert.equal(mapGuide(scan({ state: "none" }), rows), null);
  assert.equal(mapGuide(scan({ state: "failed" }), rows), null);
  assert.deepEqual(mapGuide(scan(), rows), { matched: 1, checks: 3, uncertain: 1, unfound: 1 }, "a row Claude was unsure about is counted as uncertain, not as matched");
});

// ---- the cards ---------------------------------------------------------------------------------------------------------

const author = { isAuthor: true, canEdit: true, canDecide: true, canRun: true, secondPersonRequired: null } as const;
const approver = { isAuthor: false, canEdit: true, canDecide: true, canRun: false, secondPersonRequired: null } as const;
const counts = { total: 20, check: 14, agent: 4, manual: 2, unplanned: 0, attention: 5, fix: 2, look: 3, analysisFailed: 0, byReason: {} };
const input = (over: Partial<GuideInput> = {}): GuideInput => ({
  state: "analyzed", looking: false, unsaved: 0, viewer: author, readiness: { ready: true }, rowCount: 20, counts, notFound: 0, notRead: 0, groups: 14, loads: 28, targetUrl: "https://shop.test/", analysis: null, stalled: false, search: null, run: null, agentWaiting: 0, agent: { perRun: 5, enabled: true }, failureReason: null, outcomes: null, exportUrl: "/export.xlsx", ...over,
});

test("resolved with a map: check the uncertain rows, then approve", () => {
  const guide = guideFor(input({ state: "resolved", map: { matched: 12, checks: 14, uncertain: 2, unfound: 0 }, viewer: approver }));
  assert.equal(guide.title, "Check the 2 uncertain rows, then approve");
  assert.ok(guide.lines.includes("Claude matched 12 of 14 rows to elements it saw on the page. Matched rows need nothing from you."));
  assert.ok(guide.lines.includes('Open the 2 rows marked "Needs a look" and pick the right element from the crops.'));
  assert.deepEqual(guide.primary, { action: "approve", label: "Approve the plan" });
  assert.deepEqual(guide.secondary[0], { action: "review_look", label: "Show the 2 rows" });
});

test("resolved with a map and nothing uncertain: only the approval is left", () => {
  const guide = guideFor(input({ state: "resolved", map: { matched: 14, checks: 14, uncertain: 0, unfound: 0 }, viewer: approver }));
  assert.equal(guide.title, "Approve the plan");
  assert.equal(guide.lines.some((text) => text.includes("Needs a look")), false);
  assert.deepEqual(guide.secondary, [{ action: "review_fix", label: "Review the 2 rows that need a fix" }], "no 'Show the rows' button when no row is uncertain; a row that needs a fix is still offered");
  assert.deepEqual(guide.primary, { action: "approve", label: "Approve the plan" });
  assert.equal(guideFor(input({ state: "resolved", map: { matched: 1, checks: 1, uncertain: 1, unfound: 0 }, viewer: approver })).title, "Check the 1 uncertain row, then approve");
});

test("resolved with a map, for the author who must hand it over: the same facts, the same hand-over", () => {
  const guide = guideFor(input({ state: "resolved", map: { matched: 12, checks: 14, uncertain: 2, unfound: 0 }, viewer: author }));
  assert.equal(guide.title, "Ask a second person to approve");
  assert.ok(guide.lines.includes("Claude matched 12 of 14 rows to elements it saw on the page. Matched rows need nothing from you."));
});

test("analyzed with a map and rows left to find: the button counts them", () => {
  const guide = guideFor(input({ map: { matched: 10, checks: 14, uncertain: 1, unfound: 4 } }));
  assert.equal(guide.title, "4 elements are not matched yet");
  assert.deepEqual(guide.primary, { action: "find", label: "Find the other 4 elements" });
  assert.equal(guideFor(input({ map: { matched: 13, checks: 14, uncertain: 1, unfound: 1 } })).primary?.label, "Find the other 1 element");
  assert.equal(guideFor(input({ map: { matched: 13, checks: 14, uncertain: 1, unfound: 1 } })).title, "1 element is not matched yet");
});

test("without a map the cards are exactly what they were before page scans", () => {
  for (const state of ["analyzed", "resolved"] as const) {
    for (const viewer of [author, approver]) {
      const before = guideFor(input({ state, viewer }));
      assert.deepEqual(guideFor(input({ state, viewer, map: null })), before, `${state} null`);
      assert.deepEqual(guideFor(input({ state, viewer, map: undefined })), before, `${state} undefined`);
    }
  }
  const analyzed = guideFor(input());
  assert.equal(analyzed.title, "Review the plan, then find the elements");
  assert.deepEqual(analyzed.primary, { action: "find", label: "Find the elements on the page" });
  const resolved = guideFor(input({ state: "resolved", viewer: approver }));
  assert.equal(resolved.title, "Check the plan and approve it");
  assert.deepEqual(resolved.primary, { action: "approve", label: "Approve plan" });
  assert.equal(guideFor(input({ map: { matched: 14, checks: 14, uncertain: 0, unfound: 0 } })).title, "Review the plan, then find the elements", "a map with nothing left to find keeps the card of the state");
});

test("the planning card no longer promises a search that starts by itself", () => {
  const guide = guideFor(input({ state: "analyzing", counts: null, analysis: { done: 3, total: 20 } }));
  assert.equal(guide.lines.some((text) => text.includes("still open") || text.includes("as you asked")), false);
});

// ---- words and API -------------------------------------------------------------------------------------------------------

test("the one box says Scan the page first and names the page", async () => {
  const { pageReadWords } = await import("./checklist-review-model.ts");
  assert.equal(pageReadWords.box, "Scan the page first");
  assert.equal(pageReadWords.boxHint("https://a.test/"), "Opens https://a.test/ once on desktop and mobile, read-only. Claude gets the names of the elements it finds (never a picture), so it can point at real elements; you see a picture of each when you review. Nothing on the page is clicked or changed.");
  assert.ok(pageReadWords.boxHint("  ").startsWith("Opens the page once"));
});

test("a data request is labelled by method, path, status and kind of reply, never a value", () => {
  assert.equal(requestLabel({ method: "GET", path: "/api/items", status: 200, content_type: "application/json; charset=utf-8" }), "GET /api/items · 200 · json");
  assert.equal(requestLabel({ method: "POST", path: "/cart", status: 500, content_type: null }), "POST /cart · 500");
});

test("the crop address is an artifact address, and the page map comes from its own route", async () => {
  assert.equal(cropUrl("http://cp", { run_id: "r1", artifact_id: "a1" }), "http://cp/api/v1/runs/r1/artifacts/a1");
  const original = globalThis.fetch;
  let seen = "";
  globalThis.fetch = (async (url: unknown) => { seen = String(url); return new Response(JSON.stringify({ scanned_at: "2026-12-25T21:40:00Z", truncated: false, viewports: {}, elements: [], requests: [] }), { status: 200 }); }) as typeof fetch;
  try {
    const map = await getPageMap("http://cp", "a b");
    assert.equal(seen, "http://cp/api/v1/checklists/a%20b/page-map");
    assert.deepEqual(map.elements, []);
  } finally { globalThis.fetch = original; }
});

// ---- phase 9: data requests, the four new kinds, the approval line, the result sentence ------------------------------------

const reqOf = (over: Partial<ScanRequest> = {}): ScanRequest => ({ id: "r1", method: "GET", path: "/api/items", status: 200, content_type: "application/json", kind: "xhr", screens: ["desktop"], fields: ["items[].title"], body_read: true, ...over });

/** A copy of the contract (`PARAM_RULES`, `PAGE_LEVEL_KINDS`, `MULTI_TARGET_KINDS`, `REQUIRED_PARAMS` in contracts checklist_analysis.py): the form must say the same. */
const contract = {
  params: { request_ok: ["url_pattern"], image_loaded: [], link_ok: [], api_text_match: ["url_pattern", "field"] } as Record<string, string[]>,
  required: { request_ok: [], image_loaded: [], link_ok: [], api_text_match: ["url_pattern", "field"] } as Record<string, string[]>,
  pageLevel: ["request_ok"],
  multi: ["image_loaded"],
};

test("the four new kinds are the contract's: parameters, required parameters, page level, several elements, never desktop only", () => {
  for (const kind of Object.keys(contract.params) as CheckKind[]) {
    const spec = checkKindSpec[kind];
    assert.deepEqual(spec.fields.map((field) => field.key), contract.params[kind], `${kind} parameters`);
    assert.deepEqual(spec.fields.filter((field) => field.required).map((field) => field.key), contract.required[kind], `${kind} required`);
    assert.equal(spec.needsElement, !contract.pageLevel.includes(kind), `${kind} needs an element`);
    assert.equal(takesManyTargets(kind), contract.multi.includes(kind), `${kind} several elements`);
    assert.equal(spec.desktopOnly, false, `${kind} runs on both screens`);
  }
  assert.deepEqual(multiTargetKinds, ["viewport_visible", "link_target_blank", "cursor_on_hover", "style_on_hover", ...contract.multi]);
  assert.deepEqual(checkKindSpec.api_text_match.fields.map((field) => field.type), ["request", "request_field"]);
  assert.deepEqual(
    [checkKindSpec.request_ok.label, checkKindSpec.image_loaded.label, checkKindSpec.link_ok.label, checkKindSpec.api_text_match.label],
    ["No request fails when the page loads", "The image has loaded", "The link opens a page that works", "The text matches the data from the server"],
  );
});

test("data requests: only xhr and fetch, grouped by how they answered, labelled without a value", () => {
  const map = { requests: [reqOf(), reqOf({ id: "r2", method: "POST", path: "/api/cart", status: 500, content_type: null }), reqOf({ id: "r3", path: "/logo.png", kind: "image", content_type: "image/png" }), reqOf({ id: "r4", path: "/api/slow", status: 404, kind: "fetch" })] };
  assert.deepEqual(dataRequests(map).map((request) => request.id), ["r1", "r2", "r4"]);
  assert.deepEqual(dataRequests(null), []);
  assert.deepEqual(requestGroups(dataRequests(map)), {
    ok: [{ value: "/api/items", label: "GET /api/items · 200 · json" }],
    error: [{ value: "/api/cart", label: "POST /api/cart · 500" }, { value: "/api/slow", label: "GET /api/slow · 404 · json" }],
  });
  assert.deepEqual(requestGroups([]), { ok: [], error: [] });
});

test("the fields of a request come from the requests with that path, once each", () => {
  const list = [reqOf({ fields: ["items[].title", "items[].price"] }), reqOf({ id: "r2", method: "POST", fields: ["items[].title", "ok"] }), reqOf({ id: "r3", path: "/api/other", fields: ["x"] }), reqOf({ id: "r4", path: "/api/blind", fields: [], body_read: false })];
  assert.deepEqual(requestFields(list, "/api/items"), ["items[].title", "items[].price", "ok"]);
  assert.deepEqual(requestFields(list, "/api/blind"), []);
  assert.deepEqual(requestFields(list, "/nowhere"), []);
  assert.deepEqual(requestFields(list, ""), []);
  assert.deepEqual(requestFields(list, null), []);
});

test("choosing another request clears the field of a text match; the same request and other kinds keep their settings", () => {
  const text: RowPlan = { row_no: 1, row_class: "check", confidence: 0.9, check_kind: "api_text_match", target: { role: "link", name: "Cart" }, params: { url_pattern: "/api/items", field: "items[].title" } };
  assert.deepEqual(withRequest(text, "/api/cart").params, { url_pattern: "/api/cart" });
  assert.deepEqual(withRequest(text, "/api/items").params, { url_pattern: "/api/items", field: "items[].title" });
  assert.deepEqual(withRequest(text, "").params, {}, "an empty choice removes both");
  const network: RowPlan = { row_no: 2, row_class: "check", confidence: 0.9, check_kind: "network_state", params: { url_pattern: "/a", state: "loading", expect_text: "Wait" } };
  assert.deepEqual(withRequest(network, "/b").params, { url_pattern: "/b", state: "loading", expect_text: "Wait" });
  assert.deepEqual(withRequest({ ...network, check_kind: "request_ok", params: { url_pattern: "/a" } }, "").params, {});
});

test("planGap stops a text match without its request or its field, and the other new kinds need nothing more than their element", () => {
  const base: RowPlan = { row_no: 1, row_class: "check", confidence: 0.9, check_kind: "api_text_match", target: { role: "link", name: "Cart" }, params: {} };
  assert.equal(planGap(base), "Fill in: Which data request holds the text.");
  assert.equal(planGap({ ...base, params: { url_pattern: "/api/items" } }), "Fill in: Which field of its reply.");
  assert.equal(planGap({ ...base, params: { field: "items[].title" } }), "Fill in: Which data request holds the text.");
  assert.equal(planGap({ ...base, params: { url_pattern: "/api/items", field: "items[].title" } }), null);
  assert.equal(planGap({ ...base, target: null, params: { url_pattern: "/api/items", field: "x" } }), "Say how to find the element on the page.");
  assert.equal(planGap({ ...base, check_kind: "request_ok", target: null, params: {} }), null, "page level: no element, the pattern is optional");
  assert.equal(planGap({ ...base, check_kind: "link_ok", params: {} }), null);
  assert.equal(planGap({ ...base, check_kind: "link_ok", target: null, params: {} }), "Say how to find the element on the page.");
  assert.equal(planGap({ ...base, check_kind: "image_loaded", target: { element: "e_abc123" }, params: {} }), null, "an element of the map is enough");
  assert.equal(planGap({ ...base, check_kind: "image_loaded", target: null, targets: [{ role: "img", name: "Logo" }, { element: "e_abc123" }], params: {} }), null, "several images");
  assert.equal(planGap({ ...base, check_kind: "link_ok", target: null, targets: [{ role: "link", name: "A" }, { role: "link", name: "B" }], params: {} }), multiGapWords.notAllowed, "a link check takes one element");
});

test("the plan sentence of the four kinds, for one element and for several", () => {
  const plan = (kind: string, params: RowPlan["params"], extra: Partial<RowPlan> = {}): RowPlan => ({ row_no: 1, row_class: "check", confidence: 0.9, check_kind: kind, target: { role: "img", name: "Logo" }, params, ...extra });
  assert.equal(planSentence(plan("request_ok", {}, { target: null })), "Checks that no data request fails while the page loads.");
  assert.equal(planSentence(plan("request_ok", { url_pattern: "/api/" }, { target: null })), 'Checks that no data request fails while the page loads. Only requests whose address holds "/api/" are watched.');
  assert.equal(planSentence(plan("image_loaded", {})), 'Checks that the image "Logo" has loaded.');
  assert.equal(planSentence(plan("image_loaded", {}, { target: null, targets: [{ role: "img", name: "Logo" }, { alt: "Banner" }] })), 'Checks that each of the image "Logo" and the image described as "Banner" has loaded.');
  assert.equal(planSentence(plan("link_ok", {}, { target: { role: "link", name: "Shop" } })), 'Checks that the link "Shop" opens a page that works.');
  assert.equal(planSentence(plan("api_text_match", { url_pattern: "/api/items", field: "items[].title" }, { target: { role: "heading", name: "Items" } })), 'Checks that the heading "Items" shows the text of the field "items[].title" in the reply of "/api/items".');
  assert.equal(planSentence(plan("api_text_match", {}, { target: { role: "heading", name: "Items" } })), 'Checks that the heading "Items" shows the text of the field (not set yet) in the reply of (not set yet).');
});

test("the approval says how many rows were matched against the scan and when, only for a checklist with a map", () => {
  const rows = [matched, unsure, byHand, pageLevelScanned, agent];
  assert.equal(approvalSummary(rows, null).scan, undefined, "no map: no line");
  assert.equal(approvalLines(approvalSummary(rows, null), null, unknownAgentLimit).some((text) => text.includes("scan of the page")), false);
  const summary = approvalSummary(rows, null, { scanned_at: "2026-12-25T21:40:00Z" });
  assert.deepEqual(summary.scan, { matched: 3, at: "2026-12-25T21:40:00Z" });
  const lines = approvalLines(summary, null, unknownAgentLimit);
  assert.equal(lines[lines.length - 1], `3 rows were matched against a scan of the page from ${scanTimeText("2026-12-25T21:40:00Z")}.`);
  assert.equal(approveWords.scanned(1, "25 Dec 2026 21:40"), "1 row was matched against a scan of the page from 25 Dec 2026 21:40.");
  assert.equal(approveWords.scanned(0, "just now"), "0 rows were matched against a scan of the page from just now.");
  assert.equal(scanTimeText("2026-12-25T21:40:00Z", "UTC"), "25 Dec 2026 21:40");
  assert.equal(scanTimeText(null), "just now");
  assert.deepEqual(approvalSummary(rows, null, { scanned_at: null }).scan, { matched: 3, at: null });
  assert.deepEqual({ ...approvalSummary(rows, null), scan: undefined }, { ...approvalSummary(rows, null, { scanned_at: null }), scan: undefined }, "the other counts do not move");
});

test("not found on a row matched to the scan says the element changed; a hand-described row keeps the old sentence", () => {
  const cell = { status: "error" as const, run_id: null, test_name: null, artifact_id: null, session_id: null, detail: { code: "target_unresolved", message: "no match" } };
  const old = codeSentence("target_unresolved");
  assert.equal(cellNote(cell), `${old} What the check reported: no match`);
  assert.equal(cellNote(cell, false), cellNote(cell));
  const changed = cellNote(cell, true)!;
  assert.ok(changed.startsWith("The element on the page changed since the scan"), changed);
  assert.ok(changed.endsWith("What the check reported: no match"));
  assert.equal(cellNote({ ...cell, detail: { code: "assertion_failed" } }, true), codeSentence("assertion_failed"), "other codes do not change");
  assert.equal(codeSentence("target_unresolved", true).startsWith("The element on the page changed since the scan"), true);
  assert.equal(codeSentence("brand_new_code", true), "Reason code: brand_new_code");
  assert.equal(isScanned(matched), true);
  assert.equal(isScanned(byHand), false, "described by hand");
  assert.equal(isScanned(row(20, { target: target({ element: "e_1" }) })), true, "an element code is enough");
  assert.equal(isScanned(row(21, { row_class: "manual", target: null })), false);
  assert.equal(isScanned(undefined), false);
  const results = { checklist_state: "done", approval_id: "a", plan_hash: "h", plan_current: true, runs_total: 1, runs_done: 1, counts: {}, rows: [{ row_no: 1, row_class: "check", check_kind: "viewport_visible", cells: {} }, { row_no: 4, row_class: "check", check_kind: "viewport_visible", cells: {} }] } as ChecklistResults;
  assert.deepEqual(joinResults(results, [matched, byHand]).map((entry) => entry.scanned), [true, false]);
});
