import assert from "node:assert/strict";
import test from "node:test";
import { ControlPlaneError } from "./api-client.ts";
import {
  agentNote, agentQueued, analysisFailureText, approvalLines, approveWords, barWords, blockers, codeSentence, defaultResultFilter, foundLines, guideFor, joinResults, planWords, resultWords, resultsHidden, retryPlan, reviewErrorView,
  rowOutcome, sheetWords, summarizeRows, toasts, unknownAgentLimit, unknownViewer, verdict, waitingForAgent, agentRunLine,
  type GuideInput, type PlanCounts, type RowOutcomeCounts,
} from "./checklist-review-model.ts";
import { uploadWords } from "./checklist-model.ts";
import type { ChecklistResultRow, ChecklistResults, ChecklistRow, ResultCell, ResultStatus, RowPlan } from "./checklist-types.ts";

const cell = (status: ResultStatus, extra: Partial<ResultCell> = {}): ResultCell => ({ status, run_id: null, test_name: null, artifact_id: null, session_id: null, detail: {}, ...extra });
const resultRow = (row_no: number, desktop: ResultCell | undefined, mobile: ResultCell | undefined, row_class = "check"): ChecklistResultRow => ({ row_no, row_class, check_kind: row_class === "check" ? "text_present" : null, cells: { ...(desktop ? { desktop } : {}), ...(mobile ? { mobile } : {}) } });

// ---- results ------------------------------------------------------------------------------------------------------

test("codeSentence has a sentence for every code of the glossary and names an unknown code", () => {
  assert.equal(codeSentence("assertion_failed"), "The page did not show what this check looks for.");
  assert.equal(codeSentence("run_timeout"), "The check ran out of time. Run it again.");
  assert.equal(codeSentence("test_timedOut"), codeSentence("run_timeout"));
  assert.equal(codeSentence("rate_limited").startsWith("Not sent to the AI agent yet"), true);
  assert.equal(codeSentence("agent_task_assessment"), "");
  assert.equal(codeSentence("brand_new_code"), "Reason code: brand_new_code");
  assert.equal(codeSentence("toString"), "Reason code: toString", "no prototype keys");
  const codes = ["assertion_failed", "target_unresolved", "test_missing", "test_duplicate", "flaky", "assertion_not_confirmed", "test_unknown", "run_timeout", "test_timedOut", "tests_missing", "tests_truncated", "no_result", "run_errored", "run_cancelled", "test_failed", "test_skipped", "test_interrupted", "hover_on_mobile", "manual_row", "agent_desktop_only", "agent_rows_not_enabled", "kind_not_supported", "source_rejected", "rate_limited", "agent_queued", "vision_policy_disabled", "bridge_offline", "session_unavailable", "session_cancelled", "session_missing", "vision_policy_changed", "task_rejected", "submit_rejected", "assessment_missing", "target_origin_not_allowed"];
  for (const code of codes) assert.doesNotMatch(codeSentence(code), /^Reason code/, code);
});

test("agentNote speaks for an AI suggestion only", () => {
  assert.equal(agentNote(cell("pass", { detail: { assessment_status: "achieved" } })), null);
  assert.equal(agentNote(cell("agent_advisory", { detail: { assessment_status: "achieved", summary: "The menu opens." } })), "The AI agent thinks this works. The menu opens.");
  assert.equal(agentNote(cell("agent_advisory", { detail: { assessment_status: "not_achieved" } })), "The AI agent thinks this does not work.");
  assert.equal(agentNote(cell("agent_advisory", { detail: { assessment_status: "blocked" } })), "The AI agent could not get far enough to tell.");
  assert.equal(agentNote(cell("agent_advisory", { detail: { assessment_status: "inconclusive" } })), "The AI agent could not tell.");
  assert.equal(agentNote(cell("agent_advisory", { detail: {} })), null);
  const long = agentNote(cell("agent_advisory", { detail: { assessment_status: "achieved", summary: "y".repeat(500) } }))!;
  assert.equal(Array.from(long).length, "The AI agent thinks this works. ".length + 200);
});

test("rowOutcome gives one outcome per row, worst first, and never a pass to an AI suggestion", () => {
  assert.equal(rowOutcome(resultRow(1, cell("pass"), cell("fail"))), "failed");
  assert.equal(rowOutcome(resultRow(1, cell("pass"), cell("error"))), "error");
  assert.equal(rowOutcome(resultRow(1, cell("pass"), cell("not_run"))), "waiting");
  assert.equal(rowOutcome(resultRow(1, cell("pass"), cell("na"))), "passed");
  assert.equal(rowOutcome(resultRow(1, cell("agent_advisory"), cell("manual"), "agent")), "agent");
  assert.equal(rowOutcome(resultRow(1, cell("manual"), cell("manual"), "manual")), "by_hand");
  assert.equal(rowOutcome(resultRow(1, cell("na"), cell("na"))), "na");
  assert.equal(rowOutcome(resultRow(1, undefined, undefined)), "na");
});

test("summarizeRows counts rows by outcome and the automatic checks", () => {
  const rows = [resultRow(1, cell("pass"), cell("pass")), resultRow(2, cell("fail"), cell("pass")), resultRow(3, cell("agent_advisory"), cell("manual"), "agent"), resultRow(4, cell("manual"), cell("manual"), "manual")];
  assert.deepEqual(summarizeRows(rows), { failed: 1, error: 0, waiting: 0, passed: 1, agent: 1, by_hand: 1, na: 0, total: 4, checks: 2 });
});

const counts = (over: Partial<RowOutcomeCounts> = {}): RowOutcomeCounts => ({ failed: 0, error: 0, waiting: 0, passed: 0, agent: 0, by_hand: 0, na: 0, total: 0, checks: 0, ...over });
const detailTotal = (detail: string): number => detail.split(" · ").reduce((sum, part) => sum + Number(part.split(" ")[0]), 0);

test("verdict gives the five headlines of the results tab and a detail that adds up", () => {
  const failed = counts({ failed: 3, error: 1, passed: 10, agent: 2, by_hand: 4, na: 1, total: 21, checks: 14 });
  assert.deepEqual(verdict(failed), { tone: "danger", headline: "3 of the 14 automatic checks failed.", detail: "3 failed · 1 could not be checked · 10 passed · 2 with an AI suggestion (advice only, never a pass) · 4 by hand · 1 does not apply" });
  assert.equal(detailTotal(verdict(failed).detail), failed.total);
  assert.deepEqual(verdict(counts({ error: 2, passed: 3, total: 5, checks: 5 })).headline, "No automatic check failed, but 2 rows could not be checked.");
  assert.equal(verdict(counts({ error: 1, total: 1, checks: 1 })).headline, "No automatic check failed, but 1 row could not be checked.");
  assert.equal(verdict(counts({ error: 1, total: 1, checks: 1 })).tone, "warning");
  assert.equal(verdict(counts({ waiting: 4, passed: 1, total: 5, checks: 5 })).headline, "No automatic check failed so far. 4 rows have not run yet.");
  assert.equal(verdict(counts({ waiting: 1, total: 1, checks: 1 })).headline, "No automatic check failed so far. 1 row has not run yet.");
  const clean = verdict(counts({ passed: 5, total: 5, checks: 5 }));
  assert.deepEqual([clean.tone, clean.headline], ["success", "None of the 5 automatic checks failed."]);
  assert.equal(verdict(counts({ passed: 1, total: 1, checks: 1 })).headline, "The 1 automatic check did not fail.");
  assert.equal(verdict(counts({ passed: 5, by_hand: 2, total: 7, checks: 5 })).tone, "neutral", "neutral when a by-hand row exists");
  assert.equal(verdict(counts({ passed: 5, agent: 1, total: 6, checks: 5 })).tone, "neutral");
  assert.deepEqual(verdict(counts({ by_hand: 3, total: 3 })), { tone: "neutral", headline: "No row was checked automatically.", detail: "3 by hand" });
  assert.equal(verdict(counts({ na: 1, total: 1 })).detail, "1 does not apply");
});

test("the default filter, the AI agent counters", () => {
  assert.equal(defaultResultFilter([resultRow(1, cell("pass"), cell("pass"))]), "all");
  assert.equal(defaultResultFilter([resultRow(1, cell("pass"), cell("fail"))]), "problems");
  assert.equal(defaultResultFilter([resultRow(1, cell("error"), cell("pass"))]), "problems");
  assert.equal(defaultResultFilter([]), "all");
  const rows = [
    resultRow(1, cell("not_run", { detail: { code: "rate_limited" } }), cell("manual"), "agent"),
    resultRow(2, cell("not_run", { detail: { code: "agent_queued" } }), undefined, "agent"),
    resultRow(3, cell("not_run"), cell("pass")),
    resultRow(4, cell("error", { detail: { code: "agent_queued" } }), undefined, "agent"),
  ];
  assert.equal(waitingForAgent(rows), 1);
  assert.equal(agentQueued(rows), 1, "only a cell that is not_run counts as queued");
});

test("retryPlan counts results, with the example of the spec", () => {
  const rows: ChecklistResultRow[] = [
    resultRow(2, cell("pass", { run_id: "A", test_name: "r2" }), undefined),
    resultRow(4, cell("error", { run_id: "A", test_name: "r4", detail: { code: "target_unresolved" } }), cell("pass", { run_id: "A", test_name: "r4m" })),
    resultRow(6, cell("error", { run_id: "B", test_name: "r6", detail: { code: "run_timeout" } }), undefined),
    resultRow(20, cell("error", { detail: { code: "source_rejected" } }), cell("error", { detail: { code: "source_rejected" } })),
  ];
  const results = { rows } as ChecklistResults;
  assert.deepEqual(retryPlan(results), { retryable: 2, repeated: 4, notFound: 1, cannotRetry: 2 });
  assert.deepEqual(retryPlan(null), { retryable: 0, repeated: 0, notFound: 0, cannotRetry: 0 });
  const onlyRejected = retryPlan({ rows: [rows[3]] } as ChecklistResults);
  assert.equal(onlyRejected.retryable, 0);
  assert.ok(onlyRejected.cannotRetry > 0);
  const agent = retryPlan({ rows: [resultRow(8, cell("error", { session_id: "s", detail: { code: "session_unavailable" } }), undefined, "agent")] } as ChecklistResults);
  assert.deepEqual(agent, { retryable: 1, repeated: 1, notFound: 0, cannotRetry: 0 });
  assert.equal(retryPlan({ rows: [resultRow(1, cell("fail", { run_id: "A", test_name: "r1" }), cell("pass", { run_id: "A", test_name: "r1m" }))] } as ChecklistResults).retryable, 0, "a failed check is a real result");
});

test("resultsHidden is true only for a plan that changed after results existed", () => {
  assert.equal(resultsHidden({ state: "done", status_counts: { pass: 3 } }), false);
  assert.equal(resultsHidden({ state: "running", status_counts: { pass: 3 } }), false);
  assert.equal(resultsHidden({ state: "analyzed", status_counts: { pass: 2, fail: 1 } }), true);
  assert.equal(resultsHidden({ state: "analyzed", status_counts: {} }), false);
  assert.equal(resultsHidden({ state: "approved", status_counts: { pass: 0 } }), false);
});

test("joinResults carries page, area and the sentence of the plan", () => {
  const plan: RowPlan = { row_no: 2, row_class: "check", confidence: 1, check_kind: "text_present", target: { text: "Logo" }, params: { text: "Logo" } };
  const stored = { id: "i", row_no: 2, page: "Home", area: "Header", item: "Logo", content: "Shows the logo", label: "", orig_desktop: "", orig_mobile: "", plan, plan_source: "model", edited_by: null, resolve: null } as ChecklistRow;
  const joined = joinResults({ rows: [resultRow(2, cell("pass"), cell("pass")), resultRow(9, cell("pass"), cell("pass"))] } as ChecklistResults, [stored]);
  assert.deepEqual([joined[0].page, joined[0].area, joined[0].item], ["Home", "Header", "Logo"]);
  assert.match(joined[0].sentence, /^Checks that/);
  assert.deepEqual([joined[1].page, joined[1].sentence], ["", ""]);
});

// ---- refusals -----------------------------------------------------------------------------------------------------

const conflict = (code: string, detail: Record<string, unknown> = {}) => new ControlPlaneError(409, "Server text.", code, { code, ...detail });
const titleOf = (error: unknown, options?: { action?: boolean }) => reviewErrorView(error, options).title;

test("reviewErrorView gives every row of the refusals table its own title", () => {
  const titles: [string, string][] = [
    ["reviewer_is_author", "You cannot approve your own checklist"],
    ["plan_changed", "The plan changed while you were looking"],
    ["resolve_stale", "The elements must be found again"],
    ["checklist_running", "The checks are still running"],
    ["no_results", "No results yet"],
    ["source_deleted", "The original file is gone"],
    ["not_analyzed", "Not planned yet"],
    ["invalid_transition", "This step is not possible right now"],
    ["no_failed_batches", "Nothing to retry"],
    ["source_rejected", "A check could not be built"],
    ["target_origin_not_allowed", "This website is no longer allowed"],
    ["unresolved_rows", "Some rows were not found on the page"],
    ["bridge_disabled", "Claude cannot plan the checks yet"],
    ["bridge_tenant_mismatch", "Claude cannot plan the checks yet"],
    ["vision_policy_disabled", "Claude cannot plan the checks yet"],
    ["provider_not_claude_cli", "Claude cannot plan the checks yet"],
    ["dom_transfer_not_accepted", "Claude cannot plan the checks yet"],
    ["bridge_offline", "Claude cannot plan the checks yet"],
    ["brand_new_code", "This cannot be done right now"],
  ];
  for (const [code, title] of titles) assert.equal(titleOf(conflict(code)), title, code);
  assert.equal(reviewErrorView(conflict("brand_new_code")).message, "Server text.");
  assert.equal(reviewErrorView(conflict("vision_policy_disabled")).message, blockers.vision_policy_disabled.text);
  assert.equal(titleOf(new ControlPlaneError(422, "x", "transfer_not_acknowledged", { code: "transfer_not_acknowledged" })), "Please confirm first");
  assert.equal(titleOf(new ControlPlaneError(422, "x", "plan_rejected", { code: "plan_rejected", row_no: 7, reason: "target_missing" })), "Row 7 could not be saved");
  assert.equal(titleOf(new ControlPlaneError(422, "x", "plan_rejected", { code: "plan_rejected", reason: "target_missing" })), "A row could not be saved");
  assert.equal(titleOf(new ControlPlaneError(422, "x", "accept_unresolved_invalid", { code: "accept_unresolved_invalid" })), "The plan changed");
  assert.equal(titleOf(new ControlPlaneError(422, "x")), "A value is not allowed");
  assert.equal(titleOf(new ControlPlaneError(404, "x")), "Not available");
  assert.equal(titleOf(new ControlPlaneError(404, "x"), { action: true }), "Your role does not allow this");
  assert.equal(titleOf(new ControlPlaneError(503, "x")), "The server is not responding");
  assert.equal(titleOf(new TypeError("Failed to fetch")), "Cannot reach the server");
  assert.equal(titleOf(new ControlPlaneError(418, "Teapot.")), "That did not work");
  assert.equal(reviewErrorView(new ControlPlaneError(418, "Teapot.")).message, "Teapot.");
});

test("reviewErrorView says where to go: reload, the row, the settings", () => {
  for (const code of ["plan_changed", "resolve_stale", "invalid_transition"]) assert.equal(reviewErrorView(conflict(code)).reload, true, code);
  assert.equal(reviewErrorView(new ControlPlaneError(422, "x", "accept_unresolved_invalid", { code: "accept_unresolved_invalid" })).reload, true);
  assert.equal(reviewErrorView(conflict("checklist_running")).reload, undefined);
  for (const code of ["vision_policy_disabled", "provider_not_claude_cli", "dom_transfer_not_accepted"]) assert.equal(reviewErrorView(conflict(code)).settingsLink, "vision", code);
  assert.equal(reviewErrorView(conflict("target_origin_not_allowed")).settingsLink, "project");
  for (const code of ["bridge_offline", "bridge_disabled", "bridge_tenant_mismatch"]) assert.equal(reviewErrorView(conflict(code)).settingsLink, undefined, code);
  const rejected = reviewErrorView(new ControlPlaneError(422, "x", "plan_rejected", { code: "plan_rejected", row_no: 7, reason: "agent_task_mutating" }));
  assert.equal(rejected.openRow, 7);
  assert.deepEqual(rejected.rowNos, [7]);
  assert.ok(rejected.message.endsWith(" Nothing was saved. Fix this row and save again."));
  assert.equal(reviewErrorView(new ControlPlaneError(422, "x", "plan_rejected", { code: "plan_rejected", row_no: 3, reason: "brand_new" })).message.startsWith("The row is not valid (code: brand_new)."), true);
  assert.match(reviewErrorView(new ControlPlaneError(422, "x", "plan_rejected", { code: "plan_rejected", row_no: 3, reason: "unknown_row" })).message, /Reload the page/);
  assert.deepEqual(reviewErrorView(conflict("unresolved_rows", { row_nos: [4, 9, "x"] })).rowNos, [4, 9]);
});

test("analysisFailureText has one sentence per group of failure codes", () => {
  assert.match(analysisFailureText("bridge_offline"), /^Claude was not connected/);
  assert.match(analysisFailureText("bridge_model_unavailable"), /model is not available/);
  assert.match(analysisFailureText("bridge_deadline_exceeded"), /busy or took too long/);
  assert.match(analysisFailureText("analysis_incomplete"), /could not be used/);
  assert.match(analysisFailureText("dom_transfer_not_accepted"), /Vision settings/);
  assert.equal(analysisFailureText("zzz"), "Claude could not finish. Try again. If it keeps failing, give this code to an administrator: zzz");
});

// ---- counts: a singular form for 1 --------------------------------------------------------------------------------

test("every sentence that holds a count has a singular form", () => {
  const planCounts: PlanCounts = { total: 1, check: 1, agent: 0, manual: 0, unplanned: 0, attention: 1, fix: 1, look: 0, analysisFailed: 0, byReason: {} };
  const guide = (over: Partial<GuideInput>): GuideInput => ({
    state: "resolved", looking: false, unsaved: 0, viewer: { isAuthor: true, canEdit: true, canDecide: true, canRun: true, secondPersonRequired: null }, readiness: { ready: true }, rowCount: 1, counts: planCounts, notFound: 1, notRead: 1, groups: 1, loads: 1, targetUrl: "https://shop.test/", analysis: { done: 1, total: 1 }, stalled: false, findAfterPlan: false, search: { done: 1, total: 1 }, run: { done: 1, total: 1 }, agentWaiting: 1, agent: { perRun: 1, enabled: true }, failureReason: null, outcomes: { failed: 1, error: 1, waiting: 1, passed: 1, agent: 1, by_hand: 1, na: 1, total: 7, checks: 1 }, exportUrl: "/x", ...over,
  });
  const guideTexts: string[] = [];
  for (const state of ["parsed", "analyzing", "analyzed", "resolved", "approved", "running", "done"] as const) {
    for (const looking of [false, true]) for (const unsaved of [0, 1]) {
      const g = guideFor(guide({ state, looking, unsaved }));
      guideTexts.push(g.title, ...g.lines, g.progress?.label ?? "", ...[g.primary, ...g.secondary].map((button) => button?.label ?? ""));
    }
  }
  const retry = { retryable: 1, repeated: 1, notFound: 1, cannotRetry: 1 };
  const summary = { check: 1, agent: 1, manual: 1, unmatched: [1], notRead: [2], byHand: 1, runs: 1 };
  const texts = [
    planWords.cardName("Automatic check", 1), planWords.overviewHint(1), planWords.unplanned(1), planWords.byHandNote(1, { needs_account: 1 }), planWords.selectAll(1), planWords.selected(1), planWords.apply(1), planWords.bulkSkipped([4]), planWords.showAll(1), planWords.previewHint("parsed", 1), planWords.previewHint("analyzing", 1),
    barWords.count(1), barWords.discardText(1), sheetWords.saveAll(1),
    approveWords.notFoundHeading(1), approveWords.notReadHeading(1), approveWords.accept(1),
    resultWords.cellLine(1, 1), resultWords.agentWaiting(1, "https://shop.test/"), resultWords.retryLine(retry, "https://shop.test/"), resultWords.retryLine({ ...retry, repeated: 3 }, "https://shop.test/"), resultWords.retryNotFound(1), resultWords.cannotRetry(1), resultWords.runAgainText("https://shop.test/", 1, null),
    toasts.saved(1, false), toasts.saved(1, true), toasts.bulkApplied(1, "By hand"), uploadWords.sheetOption("Sheet1", false, 1), uploadWords.skippedRows(1, 1),
    agentRunLine(1, { perRun: 1, enabled: true }) ?? "", agentRunLine(1, { perRun: 5, enabled: true }) ?? "", agentRunLine(1, { perRun: 5, enabled: false }) ?? "", agentRunLine(1, unknownAgentLimit) ?? "",
    ...foundLines(1, 1, 1), ...foundLines(1, 0, 0), ...foundLines(1, 1, 0), ...foundLines(1, 0, 1),
    ...approvalLines(summary, [1, 1], { perRun: 1, enabled: true }), ...approvalLines(summary, null, unknownAgentLimit), ...approvalLines({ ...summary, agent: 6 }, null, { perRun: 5, enabled: true }),
    ...Object.values(verdict({ failed: 1, error: 1, waiting: 1, passed: 1, agent: 1, by_hand: 1, na: 1, total: 7, checks: 1 })),
    ...Object.values(verdict({ failed: 0, error: 1, waiting: 0, passed: 0, agent: 0, by_hand: 0, na: 1, total: 2, checks: 1 })),
    ...Object.values(verdict({ failed: 0, error: 0, waiting: 1, passed: 0, agent: 0, by_hand: 0, na: 0, total: 1, checks: 1 })),
    ...Object.values(verdict({ failed: 0, error: 0, waiting: 0, passed: 1, agent: 0, by_hand: 0, na: 0, total: 1, checks: 1 })),
    ...guideTexts,
  ];
  assert.ok(texts.length > 100);
  for (const text of texts) assert.doesNotMatch(text, /\b1 (rows|checks|results|parts|times|minutes|changes)\b/, text);
  assert.equal(planWords.cardName("Automatic check", 1), "Automatic check: 1 row");
  assert.deepEqual(foundLines(1, 0, 0), ["The 1 automatic check was found on the page."]);
  assert.equal(planWords.shown(1, 1), "Showing 1 of 1 rows", "the one exception");
  assert.ok(unknownViewer);
});

// ---- glossary guard -----------------------------------------------------------------------------------------------

const banned = ["Nothing runs", "Need a look", "phone screen", "for the reviewer", "could not run", "Check by hand", "tenant administrator", "project administrator", "this workspace", "Plan id", "group", "groups", "exactly once", "would change data", "site", "sites", "control plane", "Analyse", "Analysed", "matched elements", "Agent rows", "Check rows", "verdict", "viewport", "batch", "read-only runs", "cells passed"];

/** The bodies of the string and template literals of a source text; comments are skipped. */
function literalsOf(source: string): string[] {
  const found: string[] = [];
  let i = 0;
  while (i < source.length) {
    const c = source[i];
    const next = source[i + 1];
    if (c === "/" && next === "/") { while (i < source.length && source[i] !== "\n") i += 1; continue; }
    if (c === "/" && next === "*") { const end = source.indexOf("*/", i + 2); i = end < 0 ? source.length : end + 2; continue; }
    if (c === "\"" || c === "'" || c === "`") {
      let j = i + 1;
      let body = "";
      while (j < source.length && source[j] !== c) {
        if (source[j] === "\\") { body += source[j + 1] ?? ""; j += 2; continue; }
        body += source[j];
        j += 1;
      }
      found.push(body);
      i = j + 1;
      continue;
    }
    i += 1;
  }
  return found;
}

test("glossary guard: no screen word of the old vocabulary is left in the checklist models", async () => {
  const { readdirSync, readFileSync } = await import("node:fs");
  const dir = new URL(".", import.meta.url);
  const files = readdirSync(dir).filter((name) => /^checklist-.*\.ts$/.test(name) && !name.endsWith(".test.ts"));
  assert.ok(files.includes("checklist-words.ts") && files.includes("checklist-review-model.ts"));
  const hits: string[] = [];
  for (const file of files) {
    for (const body of literalsOf(readFileSync(new URL(file, dir), "utf8"))) {
      for (const word of banned) {
        const escaped = word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        if (new RegExp(`(^|[^\\p{L}\\p{N}_])${escaped}($|[^\\p{L}\\p{N}_])`, "iu").test(body)) hits.push(`${file}: "${word}" in "${body.slice(0, 80)}"`);
      }
    }
  }
  assert.deepEqual(hits, []);
});
