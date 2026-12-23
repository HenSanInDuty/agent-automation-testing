import assert from "node:assert/strict";
import test from "node:test";
import { ControlPlaneError } from "./api-client.ts";
import { actionsFor, relevant, type ActionInput, agentHref, approvalLines, approvalSummary, approvalText, unknownAgentLimit, areaOptions, attentionReasons, canEditRows, cellNote, changedRows, clip, errorCellCount, filterResults, filterRows, hasScreenshot, joinResults, noFilter, planGap, planOf, resolveTag, resultLabels, resultStatuses, reviewErrorView, rowResolveTag, runHref, setDraft, shouldPollChecklist, summarizeResults, withClass, withParam, withTarget, withoutSaved } from "./checklist-review-model.ts";
import type { ChecklistResultRow, ChecklistResults, ChecklistRow, ChecklistState, ResultCell, ResultStatus, RowPlan } from "./checklist-types.ts";

const plan = (row_no: number, extra: Partial<RowPlan> = {}): RowPlan => ({ row_no, row_class: "check", confidence: 0.9, check_kind: "text_present", target: { text: "Logo" }, params: { text: "Logo" }, ...extra });
const row = (row_no: number, extra: Partial<ChecklistRow> = {}): ChecklistRow => ({ id: `id-${row_no}`, row_no, page: "Home", area: "Header", item: `Item ${row_no}`, content: `Content ${row_no}`, label: "", orig_desktop: "", orig_mobile: "", plan: plan(row_no), plan_source: "model", edited_by: null, resolve: null, ...extra });
const matched = { desktop: { count: 1, tag: "a", name: "Home", html_excerpt: "<a>" }, mobile: { count: 1 } };

test("filters narrow by class, area and 'needs a look' together", () => {
  const rows = [
    row(1),
    row(2, { area: "Footer", plan: plan(2, { row_class: "manual", check_kind: null, manual_reason: "design_comparison" }) }),
    row(3, { plan: plan(3, { confidence: 0.4 }) }),
    row(4, { resolve: { desktop: { count: 2 }, mobile: { count: 2 } } }),
    row(5, { plan: null }),
  ];
  assert.equal(filterRows(rows, {}, noFilter).length, 5);
  assert.deepEqual(filterRows(rows, {}, { ...noFilter, rowClass: "manual" }).map((r) => r.row_no), [2]);
  assert.deepEqual(filterRows(rows, {}, { ...noFilter, area: "Footer" }).map((r) => r.row_no), [2]);
  assert.deepEqual(filterRows(rows, {}, { ...noFilter, attention: true }).map((r) => r.row_no), [3, 4], "row 5 has no plan, so there is nothing to look at");
  assert.deepEqual(filterRows(rows, {}, { ...noFilter, rowClass: "check", area: "Header", attention: true }).map((r) => r.row_no), [3, 4]);
  assert.deepEqual(areaOptions(rows), ["Footer", "Header"]);
});

test("the class filter looks at the edited plan, not only the stored one", () => {
  const rows = [row(1), row(2)];
  const drafts = setDraft({}, rows[0], withClass(plan(1), "manual"));
  assert.deepEqual(filterRows(rows, drafts, { ...noFilter, rowClass: "manual" }).map((r) => r.row_no), [1]);
  assert.deepEqual(filterRows(rows, drafts, { ...noFilter, rowClass: "check" }).map((r) => r.row_no), [2]);
});

test("attention reasons say why, and platform demotions are named", () => {
  assert.deepEqual(attentionReasons(row(1)), []);
  assert.deepEqual(attentionReasons(row(1, { plan: null })), []);
  assert.deepEqual(attentionReasons(row(1, { plan: plan(1, { row_class: "manual", manual_reason: "low_confidence", confidence: 0.3 }) })), ["Claude was not sure"]);
  assert.deepEqual(attentionReasons(row(1, { plan: plan(1, { row_class: "manual", manual_reason: "design_comparison" }) })), []);
  // A row the page does not render for a viewport (kind_not_supported / not_applicable) is not a description problem.
  assert.deepEqual(attentionReasons(row(1, { resolve: { desktop: { count: null, reason: "kind_not_supported" }, mobile: { count: null, reason: "not_applicable" } } })), []);
  assert.deepEqual(attentionReasons(row(1, { resolve: { desktop: { count: 0 }, mobile: { count: 1 } } })), ["Not found on the page (desktop)"]);
});

test("a diff holds only rows whose plan really changed, and undoing an edit clears it", () => {
  const rows = [row(1), row(2), row(3)];
  let drafts = setDraft({}, rows[1], withClass(rows[1].plan!, "manual"));
  assert.deepEqual(changedRows(rows, drafts).map((c) => c.row_no), [2]);
  assert.equal(changedRows(rows, drafts)[0].plan.row_class, "manual");
  assert.equal(planOf(rows[1], drafts)?.row_class, "manual");
  assert.equal(planOf(rows[0], drafts)?.row_class, "check");
  // Same value again, or back to the stored plan: nothing to save.
  drafts = setDraft(drafts, rows[1], rows[1].plan!);
  assert.deepEqual(drafts, {});
  assert.deepEqual(changedRows(rows, setDraft({}, rows[0], { ...rows[0].plan! })), []);
  // Key order does not make a difference.
  const reordered: RowPlan = { target: { text: "Logo" }, params: { text: "Logo" }, check_kind: "text_present", confidence: 0.9, row_class: "check", row_no: 1 };
  assert.deepEqual(setDraft({}, rows[0], reordered), {});
});

test("after a save only the drafts that were sent are dropped", () => {
  const rows = [row(1), row(2)];
  const sentPlan = withClass(rows[0].plan!, "manual");
  let drafts = setDraft({}, rows[0], sentPlan);
  drafts = setDraft(drafts, rows[1], withClass(rows[1].plan!, "manual"));
  const sent = [{ row_no: 1, plan: sentPlan }];
  assert.deepEqual(Object.keys(withoutSaved(drafts, sent)), ["2"]);
  // Row 1 was edited again while the save was in flight: it stays a draft.
  const newer = setDraft(drafts, rows[0], withClass(sentPlan, "agent"));
  assert.deepEqual(Object.keys(withoutSaved(newer, sent)), ["1", "2"]);
});

test("class, target and param edits keep types and fill what the class needs", () => {
  const base = plan(1);
  assert.equal(withClass(base, "manual").manual_reason, "other");
  assert.equal(withClass({ ...base, manual_reason: "needs_account" }, "manual").manual_reason, "needs_account");
  assert.equal(withClass(base, "agent").agent_task, "");
  assert.equal(withClass(base, "check").check_kind, "text_present");
  assert.deepEqual(withTarget(base, "name", "Logo").target, { text: "Logo", name: "Logo" });
  assert.equal(withTarget({ ...base, target: { text: "Logo" } }, "text", "").target, null);
  const typed = { ...base, params: { text: "a", interval_ms: 3000, pause_on_hover: true } };
  assert.deepEqual(withParam(typed, "interval_ms", "4500").params, { text: "a", interval_ms: 4500, pause_on_hover: true });
  assert.deepEqual(withParam(typed, "pause_on_hover", "false").params?.pause_on_hover, false);
  assert.equal(withParam(typed, "text", "b").params?.text, "b");
  assert.equal(withParam(typed, "interval_ms", "abc"), typed, "a number that does not parse changes nothing");
  assert.equal(withParam(typed, "interval_ms", ""), typed);
});

test("planGap mirrors what each class needs", () => {
  assert.equal(planGap(plan(1)), null);
  assert.match(planGap(plan(1, { check_kind: null }))!, /what must be true/);
  assert.match(planGap(plan(1, { row_class: "agent", agent_task: "  " }))!, /AI agent should try/);
  assert.match(planGap(plan(1, { row_class: "manual", manual_reason: null }))!, /checked by hand/);
});

test("polling runs only while the control plane is working", () => {
  const polled = (["parsed", "analyzing", "analyzed", "resolved", "approved", "running", "done"] as ChecklistState[]).filter((state) => shouldPollChecklist(state));
  assert.deepEqual(polled, ["analyzing", "running"]);
  assert.equal(shouldPollChecklist("analyzed", true), true, "while the matched elements are being read");
  for (const state of ["parsed", "resolved", "approved", "done"] as ChecklistState[]) assert.equal(shouldPollChecklist(state, true), false, state);
});

test("each button is enabled only in the state it belongs to", () => {
  const input: ActionInput = { state: "analyzed", dirty: 0, busy: false, planHash: "h", resolvedPlanHash: null, errorCells: 0 };
  const enabled = (over: Partial<typeof input>) => Object.entries(actionsFor({ ...input, ...over })).filter(([, on]) => on).map(([name]) => name);
  assert.deepEqual(enabled({ state: "parsed" }), ["analyze"]);
  assert.deepEqual(enabled({ state: "analyzing" }), []);
  assert.deepEqual(enabled({}), ["resolve"]);
  assert.deepEqual(enabled({ dirty: 2 }), ["save"], "unsaved edits block resolve until saved");
  assert.deepEqual(enabled({ state: "resolved", resolvedPlanHash: "h" }), ["approve"]);
  assert.deepEqual(enabled({ state: "resolved", resolvedPlanHash: "old" }), [], "resolved for another plan");
  assert.deepEqual(enabled({ state: "resolved", resolvedPlanHash: "h", dirty: 1 }), ["save"]);
  assert.deepEqual(enabled({ state: "approved" }), ["run"]);
  assert.deepEqual(enabled({ state: "running", dirty: 1 }), [], "no edits while running");
  assert.deepEqual(enabled({ state: "done" }), ["download"]);
  assert.deepEqual(enabled({ state: "done", errorCells: 3 }), ["rerunFailed", "download"]);
  assert.deepEqual(enabled({ state: "parsed", busy: true }), []);
  assert.deepEqual([canEditRows("parsed"), canEditRows("analyzing"), canEditRows("analyzed"), canEditRows("running"), canEditRows("done")], [false, false, true, false, true]);
});

test("resolve tags tell a fix from a hand check", () => {
  assert.equal(resolveTag({ count: 1 })?.tone, "success");
  assert.match(resolveTag({ count: 2 })!.label, /2 elements match/);
  assert.equal(resolveTag({ count: 0 })?.tone, "warning");
  assert.equal(resolveTag({ count: null, reason: "resolve_missing" })?.label, "Page could not be read");
  assert.equal(resolveTag({ count: null, reason: "kind_not_supported" })?.label, "No automatic check yet");
  assert.equal(resolveTag(undefined), null);
  assert.equal(rowResolveTag(row(1, { resolve: matched }))?.label, "Found on the page");
  assert.equal(rowResolveTag(row(1, { resolve: { desktop: { count: 2 }, mobile: { count: 1 } } }))?.tone, "warning");
  assert.equal(rowResolveTag(row(1, { resolve: { desktop: { count: null, reason: "kind_not_supported" }, mobile: { count: null, reason: "kind_not_supported" } } }))?.label, "No automatic check yet");
  assert.equal(rowResolveTag(row(1, { plan: plan(1, { row_class: "manual" }), resolve: matched })), null, "only check rows show a match");
  assert.equal(rowResolveTag(row(1)), null);
});

test("the approval summary counts rows per class and names what will not match", () => {
  const rows = [
    row(1, { resolve: matched }),
    row(2, { resolve: { desktop: { count: 2 }, mobile: { count: 2 } } }),
    row(3, { resolve: { desktop: { count: null, reason: "kind_not_supported" }, mobile: { count: null, reason: "kind_not_supported" } } }),
    row(4, { plan: plan(4, { check_kind: "attribute_literal" }), resolve: { desktop: { count: 0 }, mobile: { count: 0 } } }),
    row(5, { plan: plan(5, { row_class: "agent", agent_task: "look" }) }),
    row(6, { plan: plan(6, { row_class: "manual", manual_reason: "other" }) }),
    row(7, { plan: plan(7, { row_class: "manual", manual_reason: "other" }) }),
  ];
  const summary = approvalSummary(rows, { batches_total: 4 });
  assert.deepEqual(summary, { check: 4, agent: 1, manual: 2, noQuestion: 0, unmatched: [2], notRead: [], byHand: 1, runs: 4 });
  assert.equal(approvalSummary(rows, null).runs, null);
  // The page was never read: a missing screen counts, and so does resolve_missing on both screens.
  const unread = [
    row(8, { resolve: { desktop: { count: 1 } } }),
    row(9, { resolve: { desktop: { count: null, reason: "resolve_missing" }, mobile: { count: null, reason: "resolve_missing" } } }),
    row(10, { plan: plan(10, { check_kind: "cursor_on_hover" }), resolve: { desktop: { count: 1 } } }),
    row(11, { resolve: { desktop: { count: 0 }, mobile: { count: null, reason: "resolve_missing" } } }),
  ];
  const second = approvalSummary(unread, null);
  assert.deepEqual(second.unmatched, [8, 9, 11]);
  assert.deepEqual(second.notRead, [8, 9], "a row with a count of 0 on any screen is not in notRead; a hover row needs no mobile entry");
});

test("the approval lines say what runs, what the AI agent takes and what stays with a person", () => {
  const summary = { check: 14, agent: 33, manual: 2, unmatched: [], notRead: [], byHand: 0, runs: 14 };
  const lines = approvalLines(summary, [2, 6], { perRun: 5, enabled: true });
  assert.deepEqual(lines, [
    "14 rows are checked automatically, on desktop and on mobile (about 2 to 6 minutes).",
    "33 rows are for the AI agent. It takes 5 rows per run, so 28 will stay Not run yet until you run everything again. Its answer is advice only and never counts as a pass.",
    "2 rows stay with a person and are marked as to be checked by hand.",
  ]);
  assert.equal(approvalLines(summary, null, unknownAgentLimit)[0], "14 rows are checked automatically, on desktop and on mobile.", "no bracket without minutes");
  assert.match(approvalLines(summary, null, unknownAgentLimit)[1], /takes only a few rows per run/);
  assert.match(approvalLines(summary, null, { perRun: 5, enabled: false })[1], /not switched on for this server, so the 33 AI rows will not be tried/);
  assert.equal(approvalLines({ ...summary, byHand: 3 }, null, unknownAgentLimit)[3], "3 of the automatic rows have no automatic check yet; they are also marked as to be checked by hand.");
  assert.deepEqual(approvalLines({ check: 0, agent: 0, manual: 0, unmatched: [], notRead: [], byHand: 0, runs: null }, null, unknownAgentLimit), ["No row is checked automatically."]);
  assert.equal(approvalLines({ ...summary, check: 1, manual: 1 }, null, unknownAgentLimit).filter((line) => /^1 row/.test(line)).length, 2);
  assert.equal(typeof approvalText(summary, "abcdef0123456789"), "string");
});

const cell = (status: ResultStatus, extra: Partial<ResultCell> = {}): ResultCell => ({ status, run_id: null, test_name: null, artifact_id: null, session_id: null, detail: {}, ...extra });
const matrixRow = (row_no: number, desktop: ResultStatus, mobile: ResultStatus): ChecklistResultRow => ({ row_no, row_class: "check", check_kind: "text_present", cells: { desktop: cell(desktop), mobile: cell(mobile) } });

test("all seven result statuses have a distinct word, not only a colour", () => {
  assert.equal(resultStatuses.length, 7);
  const labels = resultStatuses.map((status) => resultLabels[status].label);
  assert.equal(new Set(labels).size, 7);
  for (const status of resultStatuses) assert.match(resultLabels[status].label, /\p{L}{3,}/u);
  assert.equal(resultLabels.agent_advisory.label, "AI suggestion");
  assert.match(resultLabels.agent_advisory.hint, /not a pass or a fail/);
});

test("the passed count never includes an agent suggestion", () => {
  const rows = [matrixRow(1, "pass", "pass"), matrixRow(2, "fail", "na"), matrixRow(3, "agent_advisory", "manual"), matrixRow(4, "error", "not_run")];
  assert.deepEqual(summarizeResults(rows), { pass: 2, fail: 1, error: 1, na: 1, manual: 1, not_run: 1, agent_advisory: 1, total: 8, automatic: 5, automaticPass: 2 });
  assert.equal(summarizeResults([matrixRow(1, "agent_advisory", "agent_advisory")]).pass, 0);
  assert.equal(summarizeResults([]).total, 0);
  const results = { rows } as ChecklistResults;
  assert.equal(errorCellCount(results), 1);
  assert.equal(errorCellCount(null), 0);
});

test("result filters keep the rows with a matching cell in either viewport", () => {
  const rows = [matrixRow(1, "pass", "pass"), matrixRow(2, "fail", "pass"), matrixRow(3, "pass", "error"), matrixRow(4, "agent_advisory", "manual")];
  assert.deepEqual(filterResults(rows, "all").map((r) => r.row_no), [1, 2, 3, 4]);
  assert.deepEqual(filterResults(rows, "problems").map((r) => r.row_no), [2, 3]);
  assert.deepEqual(filterResults(rows, "error").map((r) => r.row_no), [3]);
  assert.deepEqual(filterResults(rows, "agent_advisory").map((r) => r.row_no), [4]);
});

test("joined results carry the row's own words", () => {
  const results = { rows: [matrixRow(2, "pass", "pass"), matrixRow(9, "pass", "pass")] } as ChecklistResults;
  const joined = joinResults(results, [row(2)]);
  assert.deepEqual(joined.map((r) => [r.id, r.item, r.content]), [["2", "Item 2", "Content 2"], ["9", "", ""]]);
});

test("cell notes cut page text and never produce markup", () => {
  const long = "x".repeat(500);
  assert.equal(clip("short"), "short");
  assert.equal(Array.from(clip(long)).length, 200);
  assert.ok(clip(long).endsWith("…"));
  assert.equal(Array.from(clip("😀".repeat(300))).length, 200, "counts characters, not UTF-16 units");
  const note = cellNote(cell("error", { detail: { code: "target_unresolved", message: `<script>alert(1)</script>${long}` } }))!;
  assert.match(note, /^The element was not found/);
  assert.ok(note.includes("<script>alert(1)</script>"), "kept as text for the page to escape");
  assert.ok(note.length < 330);
  assert.equal(cellNote(cell("pass")), null);
  assert.equal(cellNote(cell("error", { detail: { code: "brand_new_code" } })), "Reason code: brand_new_code");
});

test("links to the run, the screenshot and the agent session need the right ids", () => {
  assert.equal(runHref(cell("pass", { run_id: "r-1" })), "/runs/r-1");
  assert.equal(runHref(cell("manual")), null);
  assert.equal(agentHref(cell("agent_advisory", { session_id: "s 1" })), "/agent?vision=s%201");
  assert.equal(agentHref(cell("agent_advisory")), null);
  assert.equal(hasScreenshot(cell("fail", { run_id: "r", artifact_id: "a" })), true);
  assert.equal(hasScreenshot(cell("fail", { run_id: "r" })), false);
  assert.equal(hasScreenshot(cell("fail", { artifact_id: "a" })), false);
});

test("each 409 code has its own message and the unresolved rows are listed", () => {
  const conflict = (code: string, detail: Record<string, unknown> = {}) => new ControlPlaneError(409, "The control plane rejected this request.", code, { code, ...detail });
  const messages = new Set<string>();
  for (const code of ["reviewer_is_author", "plan_changed", "resolve_stale", "checklist_running", "no_results", "source_deleted", "not_analyzed", "invalid_transition", "no_failed_batches", "source_rejected", "target_origin_not_allowed", "unresolved_rows", "bridge_disabled", "bridge_tenant_mismatch", "vision_policy_disabled", "provider_not_claude_cli", "dom_transfer_not_accepted", "bridge_offline"]) {
    const view = reviewErrorView(conflict(code));
    assert.notEqual(view.message, "The control plane rejected this request.", code);
    messages.add(view.message);
  }
  assert.equal(messages.size, 18);
  assert.match(reviewErrorView(conflict("reviewer_is_author")).message, /second person/);
  assert.match(reviewErrorView(conflict("plan_changed")).message, /Reload/);
  const unresolved = reviewErrorView(conflict("unresolved_rows", { row_nos: [4, 9, "x"] }));
  assert.deepEqual(unresolved.rowNos, [4, 9]);
  assert.equal(unresolved.code, "unresolved_rows");
  assert.equal(reviewErrorView(conflict("bridge_offline")).settingsLink, undefined);
  assert.equal(reviewErrorView(conflict("dom_transfer_not_accepted")).settingsLink, "vision");
  assert.equal(reviewErrorView(conflict("plan_changed")).settingsLink, undefined);
});

test("other refusals fall back to the shared wording; 404 means no access", () => {
  assert.equal(reviewErrorView(new ControlPlaneError(404, "Checklist resource not found.")).title, "Not available");
  assert.equal(reviewErrorView(new ControlPlaneError(413, "x")).title, "File too large");
  assert.equal(reviewErrorView(new ControlPlaneError(503, "x")).title, "The server is not responding");
  assert.equal(reviewErrorView(new TypeError("Failed to fetch")).title, "Cannot reach the server");
  assert.equal(reviewErrorView(new ControlPlaneError(409, "Some text.", "brand_new_code", { code: "brand_new_code" })).message, "Some text.");
  const rejected = reviewErrorView(new ControlPlaneError(422, "x", "plan_rejected", { code: "plan_rejected", row_no: 7, reason: "target_missing" }));
  assert.equal(rejected.title, "Row 7 could not be saved");
  assert.ok(rejected.message.startsWith("Say how to find the element on the page."));
  assert.equal(rejected.openRow, 7);
  assert.deepEqual(rejected.rowNos, [7]);
  assert.equal(reviewErrorView(new ControlPlaneError(422, "x", "transfer_not_acknowledged", { code: "transfer_not_acknowledged" })).title, "Please confirm first");
  assert.deepEqual(reviewErrorView(new ControlPlaneError(422, "x", "accept_unresolved_invalid", { code: "accept_unresolved_invalid", row_nos: [3] })).rowNos, [3]);
});

test("switching a class and back leaves no change, and a body never carries what the class ignores", () => {
  const stored = row(1);
  const asManual = withClass(stored.plan!, "manual");
  assert.deepEqual(setDraft({}, stored, asManual)[1], asManual);
  assert.deepEqual(setDraft(setDraft({}, stored, asManual), stored, withClass(asManual, "check")), {});
  assert.deepEqual(setDraft({}, stored, withClass(withClass(stored.plan!, "agent"), "check")), {});
  const sent = changedRows([stored], setDraft({}, stored, asManual));
  assert.deepEqual(sent, [{ row_no: 1, plan: { row_no: 1, row_class: "manual", confidence: 0.9, manual_reason: "other" } }]);
  assert.deepEqual(Object.keys(relevant(withClass(stored.plan!, "agent"))), ["row_no", "row_class", "confidence", "agent_task"]);
  assert.deepEqual(relevant({ row_no: 2, row_class: "check", confidence: 1, check_kind: "url_slug", target: { text: "", name: null }, params: undefined }), { row_no: 2, row_class: "check", confidence: 1, check_kind: "url_slug", target: null, params: {} });
});
