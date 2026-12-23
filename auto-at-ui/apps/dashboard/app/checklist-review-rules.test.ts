import assert from "node:assert/strict";
import test from "node:test";
import {
  actionsFor, agentLimitOf, bulkChangedCount, cardFoundCounts, summarizeResults, barWords, planDialogWords, planWords, resultWords, sheetWords, agentRunLine, aboutMinutes, analysisFailureText, analysisReadiness, approvalSummary, areaOptions, attentionItems, attentionLevel, attentionReasons, blockers, bulkSetAgent, bulkSetManual, canEditNow, checkKindSpec, checkKinds, discardDrafts, editOffReason, filterRows, foundLines, foundSentence, guideFor, journey, listNextStep, manualReasonOptions, matchesSearch, minutesForGroups, minutesForPlanning, mutatingWordIn, needsLook, noFilter, pageLoads, pageOptions, planCounts,
  planGap, planLock, planSentence, rowOutcome, rowResolveTag, resolveTag, saveConsequence, saveWarning, setDraft, setParam, sheetNeighbours, stalledAfterMs, stateView, summarizeRows, tagWord, targetPhrase, targetWay, unionRows, unknownAgentLimit, unknownViewer, unmatchedItems, unusedWays, viewerOf, visibleRows, withKind, withoutRows, withTargetWay, relevant, samePlan, withTarget, withinChoices, withinWords,
  type AgentLimit, type GuideInput, type PlanCounts, type Viewer,
} from "./checklist-review-model.ts";
import type { ChecklistResultRow, ChecklistRow, ChecklistState, ResultStatus, RowPlan } from "./checklist-types.ts";
import type { VisionPolicy, VisionProvider } from "./generation-types.ts";

const plan = (row_no: number, extra: Partial<RowPlan> = {}): RowPlan => ({ row_no, row_class: "check", confidence: 0.9, check_kind: "text_present", target: { text: "Logo" }, params: { text: "Logo" }, ...extra });
const row = (row_no: number, extra: Partial<ChecklistRow> = {}): ChecklistRow => ({ id: `id-${row_no}`, row_no, page: "Home", area: "Header", item: `Item ${row_no}`, content: `Content ${row_no}`, label: "", orig_desktop: "", orig_mobile: "", plan: plan(row_no), plan_source: "model", edited_by: null, resolve: null, ...extra });
const states: ChecklistState[] = ["parsed", "analyzing", "analyzed", "resolved", "approved", "running", "done"];

// ---- state, journey, viewer, readiness ----------------------------------------------------------------------------

test("stateView gives the eight badges of the glossary and ignores looking outside analyzed", () => {
  assert.deepEqual(stateView("parsed"), { label: "Not planned yet", tone: "neutral", live: false, step: 2 });
  assert.deepEqual(stateView("analyzing"), { label: "Claude is planning", tone: "warning", live: true, step: 2 });
  assert.deepEqual(stateView("analyzed"), { label: "Plan ready to review", tone: "neutral", live: false, step: 3 });
  assert.deepEqual(stateView("analyzed", true), { label: "Looking on the page", tone: "warning", live: true, step: 3 });
  assert.deepEqual(stateView("resolved"), { label: "Waiting for approval", tone: "neutral", live: false, step: 4 });
  assert.deepEqual(stateView("approved"), { label: "Approved, ready to run", tone: "success", live: false, step: 5 });
  assert.deepEqual(stateView("running"), { label: "Checks running", tone: "warning", live: true, step: 5 });
  assert.deepEqual(stateView("done"), { label: "Finished", tone: "success", live: false, step: 6 });
  for (const state of states.filter((value) => value !== "analyzed")) assert.deepEqual(stateView(state, true), stateView(state));
});

test("journey marks the steps before the current one done", () => {
  assert.deepEqual(journey("resolved").map((step) => step.status), ["done", "done", "done", "current", "todo", "todo"]);
  assert.deepEqual(journey("parsed").map((step) => step.status), ["done", "current", "todo", "todo", "todo", "todo"]);
  assert.equal(journey("done")[5].status, "current");
  assert.deepEqual(journey("analyzed").map((step) => step.title), ["Upload", "Plan", "Review", "Approve", "Run", "Results"]);
  assert.equal(journey("analyzed")[3].caption, "A second person");
  assert.deepEqual(journey("running").map((step) => step.no), [1, 2, 3, 4, 5, 6]);
});

test("the list says what to do next for each of the seven states", () => {
  assert.deepEqual(states.map((state) => listNextStep(state)), ["Plan the checks with Claude", "Wait: Claude is planning", "Open it to review the plan", "A second person approves", "Run the checks", "Open it to see progress and results", "Download the filled file"]);
});

test("viewerOf reads the server block, treats a missing block as unknown and honours a refused approval", () => {
  assert.deepEqual(viewerOf({ viewer: { is_author: false, can_edit: true, can_decide: true, can_run: false } }), { isAuthor: false, canEdit: true, canDecide: true, canRun: false, secondPersonRequired: null });
  assert.deepEqual(viewerOf({}), unknownViewer);
  assert.deepEqual(viewerOf({ viewer: null }), unknownViewer);
  assert.equal(viewerOf({}, true).isAuthor, true);
  assert.equal(viewerOf({ viewer: { is_author: false, can_edit: true, can_decide: true, can_run: true } }, true).isAuthor, true);
  assert.equal(unknownViewer.isAuthor, null);
});

const goodPolicy = { enabled: true, provider: "claude_cli", codex: { dom_transfer_accepted: true, dom_transfer_provider: "claude_cli" } } as unknown as VisionPolicy;
const goodBridge = { configured: true, online: true, authenticated: true, capabilities_qualified: true, model_access: "available", failure_code: null };
const providers = (bridge: Record<string, unknown> | null = goodBridge): VisionProvider[] => [{ id: "claude_cli", display_name: "Claude", models: [], configured: true, supports_inline_images: false, bridge_readiness: bridge as VisionProvider["bridge_readiness"] }];

test("analysisReadiness names the first blocker in the order of the server", () => {
  assert.deepEqual(analysisReadiness(goodPolicy, providers()), { ready: true });
  assert.deepEqual(analysisReadiness(null, providers()), { ready: null });
  assert.deepEqual(analysisReadiness(goodPolicy, null), { ready: null });
  const off = analysisReadiness({ ...goodPolicy, enabled: false }, providers());
  assert.deepEqual(off, { ready: false, code: "vision_policy_disabled", text: blockers.vision_policy_disabled.text, fix: "settings" });
  assert.equal((analysisReadiness({ ...goodPolicy, enabled: false, provider: "codex_cli" }, providers()) as { code: string }).code, "vision_policy_disabled", "the first blocker wins");
  assert.equal((analysisReadiness({ ...goodPolicy, provider: "codex_cli" }, providers()) as { code: string }).code, "provider_not_claude_cli");
  assert.equal((analysisReadiness({ ...goodPolicy, codex: { dom_transfer_accepted: false, dom_transfer_provider: "claude_cli" } } as VisionPolicy, providers()) as { code: string }).code, "dom_transfer_not_accepted");
  assert.equal((analysisReadiness({ ...goodPolicy, codex: { dom_transfer_accepted: true, dom_transfer_provider: "codex_cli" } } as VisionPolicy, providers()) as { code: string }).code, "dom_transfer_not_accepted");
  assert.equal((analysisReadiness({ ...goodPolicy, codex: null }, providers()) as { code: string }).code, "dom_transfer_not_accepted");
  const offline = analysisReadiness(goodPolicy, providers({ ...goodBridge, online: false }));
  assert.deepEqual(offline, { ready: false, code: "bridge_offline", text: blockers.bridge_offline.text, fix: "platform" });
  assert.equal(analysisReadiness(goodPolicy, []).ready, false, "no claude_cli provider at all");
  assert.equal(analysisReadiness(goodPolicy, providers({ ...goodBridge, model_access: "unavailable" })).ready, false);
  assert.equal(analysisReadiness(goodPolicy, providers({ ...goodBridge, failure_code: "x" })).ready, false);
  assert.equal(analysisReadiness(goodPolicy, providers(null)).ready, false);
  assert.equal(analysisReadiness(goodPolicy, providers({ ...goodBridge, model_access: "unverified" })).ready, true);
});

test("the agent limit and its sentence follow the server", () => {
  assert.deepEqual(agentLimitOf(null), unknownAgentLimit);
  assert.deepEqual(agentLimitOf({ max_requests_per_minute: 5, agent_loop_enabled: true }), { perRun: 5, enabled: true });
  assert.deepEqual(agentLimitOf({ max_requests_per_minute: 5 } as VisionPolicy), { perRun: 5, enabled: null });
  assert.equal(agentRunLine(0, { perRun: 5, enabled: true }), null);
  assert.equal(agentRunLine(33, { perRun: 5, enabled: true }), "33 rows are for the AI agent. It takes 5 rows per run, so 28 will stay Not run yet until you run everything again. Its answer is advice only and never counts as a pass.");
  assert.equal(agentRunLine(33, { perRun: 5, enabled: false }), "The AI agent is not switched on for this server, so the 33 AI rows will not be tried.");
  assert.equal(agentRunLine(1, { perRun: 5, enabled: false }), "The AI agent is not switched on for this server, so the 1 AI row will not be tried.");
  assert.equal(agentRunLine(3, { perRun: 5, enabled: true }), "3 rows are for the AI agent. Its answer is advice only and never counts as a pass.");
  assert.equal(agentRunLine(5, { perRun: 5, enabled: null }), "5 rows are for the AI agent. Its answer is advice only and never counts as a pass.");
  assert.equal(agentRunLine(1, { perRun: 5, enabled: true }), "1 row is for the AI agent. Its answer is advice only and never counts as a pass.");
  assert.equal(agentRunLine(1, unknownAgentLimit), "1 row is for the AI agent. Its answer is advice only and never counts as a pass.");
  assert.equal(agentRunLine(33, unknownAgentLimit), "33 rows are for the AI agent. It takes only a few rows per run; the rest stay Not run yet until you run everything again. Its answer is advice only and never counts as a pass.");
  assert.match(agentRunLine(2, { perRun: 1, enabled: true })!, /It takes 1 row per run, so 1 will stay/);
});

test("page loads count two per automatic check and one for a hover check, on the edited plan", () => {
  const rows = Array.from({ length: 14 }, (_, index) => row(index + 1, index < 2 ? { plan: plan(index + 1, { check_kind: "cursor_on_hover" }) } : {}));
  assert.equal(pageLoads(rows, {}), 26);
  assert.equal(pageLoads([row(1), row(2, { plan: plan(2, { row_class: "manual", manual_reason: "other" }) }), row(3, { plan: null }), row(4, { plan: plan(4, { check_kind: "brand_new" }) })], {}), 2);
  const drafts = setDraft({}, rows[5], { ...rows[5].plan!, row_class: "manual", manual_reason: "other" });
  assert.equal(pageLoads(rows, drafts), 24);
});

test("the minute estimates match the two measured runs", () => {
  assert.equal(minutesForPlanning(196), 2);
  assert.equal(minutesForPlanning(35), 1);
  assert.equal(minutesForPlanning(500), 5);
  assert.equal(minutesForPlanning(0), 1);
  assert.deepEqual(minutesForGroups(4), [1, 2]);
  assert.deepEqual(minutesForGroups(14), [2, 6]);
  assert.deepEqual(minutesForGroups(20), [2, 8]);
  assert.deepEqual(minutesForGroups(200), [17, 75]);
  assert.equal(aboutMinutes(1), "about 1 minute");
  assert.equal(aboutMinutes(2), "about 2 minutes");
  assert.equal(aboutMinutes([2, 6]), "about 2 to 6 minutes");
  assert.equal(aboutMinutes([1, 1]), "about 1 minute");
  assert.equal(stalledAfterMs, 300_000);
});

// ---- the next-step card -------------------------------------------------------------------------------------------

const counts = (over: Partial<PlanCounts> = {}): PlanCounts => ({ total: 20, check: 14, agent: 4, manual: 2, unplanned: 0, attention: 5, fix: 2, look: 3, analysisFailed: 0, byReason: {}, ...over });
const author: Viewer = { isAuthor: true, canEdit: true, canDecide: true, canRun: true, secondPersonRequired: null };
const approver: Viewer = { isAuthor: false, canEdit: true, canDecide: true, canRun: false, secondPersonRequired: null };
const reviewer: Viewer = { isAuthor: false, canEdit: false, canDecide: true, canRun: false, secondPersonRequired: null };
const cannotApprove: Viewer = { isAuthor: false, canEdit: true, canDecide: false, canRun: true, secondPersonRequired: null };
const cannotEdit: Viewer = { isAuthor: false, canEdit: false, canDecide: false, canRun: false, secondPersonRequired: null };
const viewers: Viewer[] = [author, approver, reviewer, cannotApprove, cannotEdit, unknownViewer];
const ready = { ready: true } as const;
const input = (over: Partial<GuideInput> = {}): GuideInput => ({
  state: "analyzed", looking: false, unsaved: 0, viewer: author, readiness: ready, rowCount: 20, counts: counts(), notFound: 0, notRead: 0, groups: 14, loads: 28, targetUrl: "https://shop.test/", analysis: null, stalled: false, findAfterPlan: false, search: null, run: null, agentWaiting: 0, agent: { perRun: 5, enabled: true }, failureReason: null, outcomes: null, exportUrl: "/export.xlsx", ...over,
});
const offline = { ready: false, code: "bridge_offline", text: blockers.bridge_offline.text, fix: "platform" } as const;
const settingsBlock = { ready: false, code: "vision_policy_disabled", text: blockers.vision_policy_disabled.text, fix: "settings" } as const;

test("guideFor gives the title and the one primary button of every row of the table", () => {
  const cases: [string, Partial<GuideInput>, string, string | null][] = [
    ["parsed, role cannot edit", { state: "parsed", viewer: cannotEdit, counts: null }, "Waiting for the author to plan the checks", null],
    ["parsed, not ready", { state: "parsed", readiness: offline, counts: null }, "Claude cannot plan the checks yet", "Check again"],
    ["parsed, failed", { state: "parsed", failureReason: "bridge_offline", counts: null }, "Claude could not plan the checks", "Try again"],
    ["parsed", { state: "parsed", counts: null }, "Let Claude plan how each row is checked", "Plan the checks with Claude"],
    ["analyzing", { state: "analyzing", counts: null }, "Claude is planning the checks", null],
    ["analyzed, looking", { looking: true }, "Looking on the page for the elements", null],
    ["analyzed, role cannot edit", { viewer: cannotEdit }, "The author is still preparing the plan", null],
    ["analyzed, automatic checks", {}, "Review the plan, then find the elements", "Find the elements on the page"],
    ["analyzed, none automatic", { counts: counts({ check: 0, fix: 0, look: 0 }) }, "Review the plan", "Continue to approval"],
    ["resolved, author", { state: "resolved" }, "Ask a second person to approve", "Copy link for the second person"],
    ["resolved, cannot approve", { state: "resolved", viewer: cannotApprove }, "Waiting for approval", "Copy link for the second person"],
    ["resolved, second person", { state: "resolved", viewer: approver }, "Check the plan and approve it", "Approve plan"],
    ["resolved, unknown viewer", { state: "resolved", viewer: unknownViewer }, "Check the plan and approve it", "Approve plan"],
    ["approved, cannot run", { state: "approved", viewer: cannotApprove.canRun ? { ...cannotApprove, canRun: false } : cannotApprove }, "Approved. Waiting for someone to start the checks", "Copy link"],
    ["approved", { state: "approved" }, "Run the checks", "Run on desktop and mobile"],
    ["running", { state: "running" }, "The checks are running", null],
    ["done", { state: "done" }, "Results are ready", "Download the filled file"],
  ];
  for (const [name, over, title, primary] of cases) {
    const guide = guideFor(input(over));
    assert.equal(guide.title, title, name);
    assert.equal(guide.primary?.label ?? null, primary, name);
  }
  assert.equal(guideFor(input({ state: "done" })).primary?.href, "/export.xlsx");
});

test("guideFor holds its invariants for every state, looking, unsaved and viewer", () => {
  for (const state of states) for (const looking of [false, true]) for (const unsaved of [0, 1]) for (const viewer of viewers) for (const readiness of [ready, offline] as const) {
    const label = `${state} looking=${looking} unsaved=${unsaved} ${JSON.stringify(viewer)}`;
    const guide = guideFor(input({ state, looking, unsaved, viewer, readiness, failureReason: state === "parsed" ? "analysis_error" : null }));
    const strings = [guide.eyebrow, guide.title, ...guide.lines, guide.progress?.label ?? "", guide.primary?.label ?? "", ...guide.secondary.map((button) => button.label), ...guide.links.map((link) => link.label)];
    if (guide.turn === "working") assert.equal(guide.primary, null, label);
    if (unsaved > 0 && ["analyzed", "resolved", "approved", "done"].includes(state) && guide.primary) assert.equal(guide.primary.action, "download", label);
    for (const text of strings) { assert.doesNotMatch(text, /unsaved change/i, label); assert.doesNotMatch(text, /Nothing runs/, label); assert.doesNotMatch(text, /\b1 (rows|checks|results)\b/, label); }
    if (guide.primary?.label === "Approve plan") assert.ok(viewer.isAuthor !== true && viewer.canDecide !== false, label);
    if (viewer.canEdit === false) assert.ok(!guide.lines.some((line) => line.startsWith("Do not change rows yourself")), label);
    if (state === "resolved" && unsaved === 0 && viewer.canDecide !== false) assert.ok([guide.primary, ...guide.secondary].some((button) => button?.action === "review_fix"), label);
    assert.ok(guide.step >= 1 && guide.step <= 6, label);
  }
});

test("guideFor resolves the overlaps of the binding order", () => {
  const blockedAndFailed = { state: "parsed", counts: null, failureReason: "analysis_error", readiness: offline } satisfies Partial<GuideInput>;
  const noEdit = guideFor(input({ ...blockedAndFailed, viewer: cannotEdit }));
  assert.equal(noEdit.title, "Waiting for the author to plan the checks");
  assert.equal(noEdit.primary, null);
  assert.equal(guideFor(input({ ...blockedAndFailed })).title, "Claude cannot plan the checks yet");
  const looking = guideFor(input({ looking: true, unsaved: 1, search: { done: 3, total: 10 } }));
  assert.equal(looking.title, "Looking on the page for the elements");
  assert.deepEqual(looking.progress, { name: "Resolve progress", label: "3 of 10 parts done", percent: 30 });
  assert.equal(looking.lines.length, 1);
  assert.ok(looking.lines[0].startsWith("Your changes are kept."));
  assert.deepEqual(looking.secondary, []);
  const waiting = guideFor(input({ state: "approved", viewer: { ...author, canRun: false }, unsaved: 1 }));
  assert.equal(waiting.title, "Approved. Waiting for someone to start the checks");
  assert.equal(waiting.primary, null);
  const unsaved = guideFor(input({ unsaved: 2 }));
  assert.equal(unsaved.title, "Review the plan");
  assert.deepEqual(unsaved.lines, ["Save or discard your changes first. Both buttons are in the bar at the bottom of the screen."]);
  assert.deepEqual([unsaved.primary, unsaved.secondary, unsaved.links], [null, [], []]);
  const done = guideFor(input({ state: "done", unsaved: 1 }));
  assert.equal(done.primary?.action, "download");
  assert.equal(done.lines.at(-1), "Save or discard your changes first. Both buttons are in the bar at the bottom of the screen.");
  assert.ok(done.lines.length > 1, "the base lines of a finished checklist stay");
  assert.equal(guideFor(input({ state: "analyzing", unsaved: 3, counts: null })).title, "Claude is planning the checks", "unsaved is ignored where nothing can be edited");
});

test("the example card of the specification", () => {
  const guide = guideFor(input({ state: "resolved", notFound: 2, notRead: 1, counts: counts({ fix: 2, look: 3 }) }));
  assert.equal(guide.turn, "other");
  assert.equal(guide.title, "Ask a second person to approve");
  assert.deepEqual(guide.primary, { action: "copy_link", label: "Copy link for the second person" });
  assert.deepEqual(guide.secondary, [{ action: "review_fix", label: "Review the 2 rows that need a fix" }, { action: "review_look", label: "Show the 3 rows worth a look" }]);
  assert.ok(guide.lines.includes("For 2 of the 14 automatic checks the element was not found, or was found more than once."));
  assert.ok(guide.lines.includes("The page could not be read for 1 of the 14 automatic checks. They are looked for again when the checks run."));
  assert.equal(guide.eyebrow, "Step 4 of 6 · Waiting for someone else");
});

test("the planning card shows its progress, the D3 promise and the stall", () => {
  const base = { state: "analyzing", counts: null, rowCount: 196 } satisfies Partial<GuideInput>;
  const plain = guideFor(input({ ...base }));
  assert.deepEqual(plain.progress, { name: "Analysis progress", label: "Starting...", percent: 0 });
  assert.ok(plain.lines[0].startsWith("This takes about 2 minutes."));
  assert.equal(plain.lines.length, 1);
  assert.equal(plain.eyebrow, "Step 2 of 6 · Working");
  const open = guideFor(input({ ...base, findAfterPlan: true, analysis: { done: 35, total: 196 } }));
  assert.equal(open.progress?.label, "35 of 196 rows planned");
  assert.ok(open.lines.some((line) => line.includes("still open") && line.includes("Find the elements on the page")));
  const stalled = guideFor(input({ ...base, stalled: true }));
  assert.ok(stalled.lines.some((line) => line.startsWith("Nothing has moved for 5 minutes")));
});

test("the running card shows the wait for the AI agent and the approved card names the website and the page loads", () => {
  const running = guideFor(input({ state: "running", run: { done: 14, total: 14 }, agentWaiting: 4 }));
  assert.equal(running.progress?.label, "All automatic checks finished. Waiting for the AI agent (4 rows).");
  assert.equal(guideFor(input({ state: "running", run: { done: 14, total: 14 }, agentWaiting: 1 })).progress?.label, "All automatic checks finished. Waiting for the AI agent (1 row).");
  assert.equal(guideFor(input({ state: "running", run: { done: 3, total: 14 }, agentWaiting: 4 })).progress?.label, "3 of 14 parts done");
  assert.equal(guideFor(input({ state: "running", run: null })).progress?.label, "Starting...");
  assert.ok(running.lines.includes("The AI agent then works on its rows; each can take a few minutes."));
  const approved = guideFor(input({ state: "approved", loads: 28, counts: counts({ check: 14, agent: 33 }) }));
  const text = approved.lines.join(" ");
  assert.match(text, /14 rows are checked on https:\/\/shop\.test\//);
  assert.match(text, /about 28 times, two at a time\. This takes about 2 to 6 minutes\./);
  assert.match(text, /33 rows are for the AI agent\. It takes 5 rows per run, so 28 will stay Not run yet/);
  assert.ok(!guideFor(input({ state: "approved", groups: null })).lines.join(" ").includes("This takes"), "no duration while the groups are unknown");
  assert.deepEqual(guideFor(input({ state: "approved", counts: counts({ check: 0, agent: 0 }) })).lines, ["The plan is approved. No row is checked automatically."]);
});

test("the finished card counts rows, and the review cards offer their three buttons", () => {
  const outcomes = { failed: 2, error: 1, waiting: 0, passed: 9, agent: 4, by_hand: 3, na: 0, total: 19, checks: 12 };
  const done = guideFor(input({ state: "done", outcomes }));
  assert.equal(done.lines[0], "9 of the 12 automatic checks passed. 2 failed. 1 could not be checked. 4 with an AI suggestion (advice only). 3 by hand.");
  assert.equal(guideFor(input({ state: "done", outcomes: null })).lines.length, 1, "no outcome line before the results are loaded");
  assert.equal(guideFor(input({ state: "done", outcomes: { ...outcomes, checks: 0 } })).lines[0].startsWith("No row was checked automatically."), true);
  const review = guideFor(input({ state: "resolved", viewer: approver, counts: counts({ check: 1, fix: 1, look: 1 }) }));
  assert.deepEqual(review.secondary, [{ action: "show_checks", label: "Show the 1 automatic check" }, { action: "review_fix", label: "Review the 1 row that needs a fix" }]);
  assert.ok(review.lines.some((line) => line.startsWith("What to check: the 1 automatic check and the 4 AI tasks.")));
  assert.ok(guideFor(input({ state: "resolved", viewer: approver, counts: counts({ check: 3, agent: 0 }) })).lines.some((line) => line.startsWith("What to check: the 3 automatic checks. Does")));
  assert.ok(guideFor(input({ state: "resolved", viewer: approver, counts: counts({ check: 0, agent: 2 }) })).lines.some((line) => line.startsWith("What to check: the 2 AI tasks. Does")));
  assert.ok(!guideFor(input({ state: "resolved", viewer: approver, counts: counts({ check: 0, agent: 0 }) })).lines.some((line) => line.startsWith("What to check")));
  const settings = guideFor(input({ state: "parsed", counts: null, readiness: settingsBlock }));
  assert.deepEqual(settings.links, [{ label: "Open Vision settings", href: "/agent?settings=vision" }]);
  assert.deepEqual(guideFor(input({ state: "parsed", counts: null, readiness: offline })).links, []);
  assert.ok(guideFor(input({ state: "parsed", counts: null, failureReason: "bridge_offline" })).lines[0].startsWith("Claude was not connected."));
  assert.ok(guideFor(input({ state: "parsed", counts: null, readiness: ready })).lines.includes("Claude is connected and allowed to receive checklist text."));
});

test("the by-one forms of the card lines", () => {
  const one = guideFor(input({ counts: counts({ total: 1, check: 1, agent: 0, manual: 0, fix: 1, look: 1 }), rowCount: 1 }));
  assert.ok(one.lines.includes("Claude planned 1 row: 1 automatic check, 0 AI suggestions (advice only), 0 by hand."));
  assert.ok(one.lines.includes("1 row needs a fix before it can be checked."));
  assert.ok(one.lines.some((line) => line.startsWith("1 more row is worth a look but needs no fix")));
  assert.deepEqual(one.secondary.map((button) => button.label), ["Review the 1 row that needs a fix", "Show the 1 row worth a look"]);
});

test("foundLines for no automatic check, all found, some not found, some not read, both and one", () => {
  assert.deepEqual(foundLines(0, 0, 0), ["No row is checked automatically."]);
  assert.deepEqual(foundLines(14, 0, 0), ["All 14 automatic checks were found on the page."]);
  assert.deepEqual(foundLines(14, 2, 0), ["For 2 of the 14 automatic checks the element was not found, or was found more than once."]);
  assert.deepEqual(foundLines(14, 0, 3), ["The page could not be read for 3 of the 14 automatic checks. They are looked for again when the checks run."]);
  assert.deepEqual(foundLines(14, 2, 3), ["For 2 of the 14 automatic checks the element was not found, or was found more than once.", "The page could not be read for 3 of the 14 automatic checks. They are looked for again when the checks run."]);
  assert.deepEqual(foundLines(1, 0, 0), ["The 1 automatic check was found on the page."]);
  assert.deepEqual(foundLines(1, 1, 0), ["For 1 of the 1 automatic check the element was not found, or was found more than once."]);
});

// ---- rows of the plan -----------------------------------------------------------------------------------------------

const notFoundDesktop = { desktop: { count: 0 }, mobile: { count: 1 } };

test("planCounts reads classes from the edited plan and attention from the saved plan", () => {
  const rows = [
    row(1),
    row(2, { plan: plan(2, { row_class: "manual", check_kind: null, manual_reason: "design_comparison" }) }),
    row(3, { plan: plan(3, { row_class: "manual", manual_reason: "analysis_failed", confidence: 0 }) }),
    row(4, { resolve: notFoundDesktop }),
    row(5, { plan: null }),
    row(6, { plan: plan(6, { confidence: 0.3 }) }),
    row(7, { plan: plan(7, { row_class: "manual", manual_reason: undefined }) }),
  ];
  const result = planCounts(rows, {});
  assert.deepEqual(result, { total: 7, check: 3, agent: 0, manual: 3, noQuestion: 0, unplanned: 1, attention: 4, fix: 2, look: 2, analysisFailed: 1, byReason: { design_comparison: 1, analysis_failed: 1, other: 1 } });
  assert.equal(result.attention, result.fix + result.look);
  const drafts = setDraft({}, rows[0], { ...rows[0].plan!, row_class: "manual", manual_reason: "needs_account" });
  const edited = planCounts(rows, drafts);
  assert.deepEqual([edited.check, edited.manual, edited.byReason.needs_account], [2, 4, 1]);
  assert.equal(edited.attention, 4, "a draft never moves a row between the attention counts");
  assert.deepEqual(pageOptions([row(1, { page: "Home" }), row(2, { page: "About" }), row(3, { page: "" }), row(4, { page: "Home" })]), ["About", "Home"]);
});

test("attentionItems says one thing per cause and keeps fix apart from look", () => {
  assert.deepEqual(attentionItems(row(1)), []);
  assert.deepEqual(attentionItems(row(1, { plan: null })), []);
  assert.deepEqual(attentionItems(row(1, { plan: plan(1, { confidence: 0.3 }) })), [{ kind: "unsure", level: "look", text: "Claude was not sure" }]);
  assert.deepEqual(attentionItems(row(1, { plan: plan(1, { row_class: "manual", manual_reason: "low_confidence", confidence: 0.3 }) })).map((item) => item.text), ["Claude was not sure"]);
  assert.deepEqual(attentionItems(row(1, { plan: plan(1, { row_class: "manual", manual_reason: "analysis_failed" }) })), [{ kind: "not_planned", level: "look", text: "Claude could not plan this row" }]);
  assert.deepEqual(attentionItems(row(1, { plan: plan(1, { row_class: "manual", manual_reason: "target_missing" }) })), [{ kind: "left_for_you", level: "look", text: "Claude did not say which element to look at" }]);
  assert.deepEqual(attentionItems(row(1, { plan: plan(1, { row_class: "manual", manual_reason: "design_comparison" }) })), []);
  assert.deepEqual(attentionItems(row(1, { resolve: notFoundDesktop })), [{ kind: "not_found", level: "fix", text: "Not found on the page (desktop)" }]);
  assert.deepEqual(attentionItems(row(1, { resolve: { desktop: { count: 2 }, mobile: { count: 2 } } })).map((item) => [item.kind, item.text]), [["several_found", "2 elements match"]]);
  assert.deepEqual(attentionItems(row(1, { resolve: { desktop: { count: null, reason: "source_rejected" }, mobile: { count: null, reason: "source_rejected" } } })).map((item) => item.kind), ["missing_setting"]);
  const unread = attentionItems(row(1, { resolve: { desktop: { count: null, reason: "resolve_missing" }, mobile: { count: null, reason: "resolve_missing" } } }));
  assert.deepEqual(unread, [{ kind: "not_read", level: "look", text: "Page could not be read" }]);
  assert.equal(attentionLevel(row(1, { resolve: { desktop: { count: null, reason: "resolve_missing" }, mobile: { count: null, reason: "resolve_missing" } } })), "look", "nothing to fix when the page could not be read");
  const incomplete = attentionItems(row(1, { plan: plan(1, { check_kind: null }), resolve: { desktop: { count: null, reason: "source_rejected" }, mobile: { count: 1 } } }));
  assert.deepEqual(incomplete.map((item) => item.kind), ["not_complete"], "no missing_setting item next to a gap");
  assert.equal(incomplete[0].text, "Not complete: Choose what must be true.");
  assert.deepEqual(attentionItems(row(1, { plan: plan(1, { confidence: 0.2 }), plan_source: "human" })), [], "a person's plan removes the look-level items");
  assert.deepEqual(attentionItems(row(1, { plan: plan(1, { confidence: 0.2 }), plan_source: "human", resolve: notFoundDesktop })).map((item) => item.level), ["fix"]);
  assert.deepEqual(attentionReasons(row(1, { plan: plan(1, { confidence: 0.3 }) })), ["Claude was not sure"]);
  assert.equal(attentionLevel(row(1)), null);
  assert.equal(attentionLevel(row(1, { plan: plan(1, { confidence: 0.3 }), resolve: notFoundDesktop })), "fix");
  assert.equal(attentionLevel(row(1, { plan: plan(1, { confidence: 0.3 }) })), "look");
  // An edited plan that differs from the saved one gets no look-level item (the saved reason no longer applies).
  assert.deepEqual(attentionItems(row(1, { plan: plan(1, { confidence: 0.3 }) }), plan(1, { confidence: 0.3, params: { text: "Other" } })), []);
});

test("needsLook stays true for an edited row until it is saved", () => {
  const stored = row(1);
  assert.equal(needsLook(stored, {}), false);
  const broken = setDraft({}, stored, { ...stored.plan!, check_kind: null });
  assert.equal(needsLook(stored, broken), true);
  assert.equal(needsLook(row(2, { plan: plan(2, { confidence: 0.3 }) }), {}), true);
});

test("search ignores case, accents and đ, and finds a row by its number", () => {
  const found = row(12, { item: "Nút Đăng ký", content: "Hiện nút", label: "" });
  assert.equal(matchesSearch(found, found.plan, "dang ky"), true);
  assert.equal(matchesSearch(found, found.plan, "ĐĂNG KÝ"), true);
  assert.equal(matchesSearch(found, found.plan, "12"), true);
  assert.equal(matchesSearch(found, found.plan, "13"), false);
  assert.equal(matchesSearch(found, found.plan, ""), true);
  assert.equal(matchesSearch(found, found.plan, "  "), true);
  assert.equal(matchesSearch(row(3, { content: "Banner 12 months" }), plan(3), "12"), true, "digits also match text elsewhere");
  assert.equal(matchesSearch(found, found.plan, "opens in a new tab"), false);
  assert.equal(matchesSearch(row(1), plan(1, { check_kind: "link_target_blank", target: { role: "link", name: "Xem thêm" }, params: {} }), "xem them"), true, "the sentence of the plan is searched");
  assert.equal(matchesSearch(row(1, { page: "Trang chủ" }), plan(1), "trang chu"), true);
});

test("visibleRows orders by the saved plan, in file order on request, and filters by page", () => {
  const rows = [
    row(1),
    row(2, { plan: plan(2, { confidence: 0.3 }) }),
    row(3, { resolve: notFoundDesktop, page: "About" }),
    row(4),
    row(5, { resolve: { desktop: { count: 2 }, mobile: { count: 1 } }, page: "About" }),
  ];
  assert.deepEqual(visibleRows(rows, {}, noFilter).map((r) => r.row_no), [3, 5, 2, 1, 4]);
  assert.deepEqual(visibleRows(rows, {}, { ...noFilter, order: "file" }).map((r) => r.row_no), [1, 2, 3, 4, 5]);
  assert.deepEqual(visibleRows(rows, {}, { ...noFilter, page: "About" }).map((r) => r.row_no), [3, 5]);
  assert.deepEqual(visibleRows(rows, {}, { ...noFilter, search: "item 4" }).map((r) => r.row_no), [4]);
  assert.deepEqual(filterRows(rows, {}, { ...noFilter, attention: true }).map((r) => r.row_no), [2, 3, 5]);
  assert.deepEqual(areaOptions(rows), ["Header"]);
  const agentRows = [row(1, { plan: plan(1, { row_class: "agent", agent_task: "Open the menu" }) }), row(2), row(3, { resolve: notFoundDesktop })];
  const before = visibleRows(agentRows, {}, noFilter).map((r) => r.row_no);
  const emptied = setDraft({}, agentRows[0], { ...agentRows[0].plan!, agent_task: "" });
  assert.deepEqual(visibleRows(agentRows, emptied, noFilter).map((r) => r.row_no), before, "a draft with a gap changes neither the order nor the position");
  assert.deepEqual(filterRows(agentRows, emptied, { ...noFilter, attention: true }).map((r) => r.row_no), [1, 3], "but the row joins the Needs a look filter");
});

// ---- what a plan says -------------------------------------------------------------------------------------------------

test("checkKindSpec holds exactly the ten kinds", () => {
  assert.deepEqual(Object.keys(checkKindSpec).sort(), [...checkKinds].sort());
  assert.equal(checkKinds.length, 10);
  for (const kind of ["seo_meta", "url_slug", "network_state"] as const) assert.equal(checkKindSpec[kind].needsElement, false, kind);
  for (const kind of ["cursor_on_hover", "style_on_hover"] as const) assert.equal(checkKindSpec[kind].desktopOnly, true, kind);
  assert.equal(checkKinds.filter((kind) => checkKindSpec[kind].desktopOnly).length, 2);
  assert.deepEqual(checkKindSpec.carousel_autoplay.fields.map((field) => [field.key, field.min, field.max]), [["interval_ms", 100, 15000], ["pause_on_hover", undefined, undefined]]);
  assert.deepEqual(manualReasonOptions.map((option) => option.value), ["design_comparison", "needs_account", "not_observable", "no_question", "other"]);
});

test("targetPhrase follows the way the server uses, and a role without a name is nothing", () => {
  assert.equal(targetPhrase({ role: "link", name: "Xem thêm", text: "x" }), 'the link "Xem thêm"');
  assert.equal(targetPhrase({ role: "link" }), null);
  assert.equal(targetPhrase({ name: "x" }), null);
  assert.equal(targetPhrase({ alt: "Logo" }), 'the image described as "Logo"');
  assert.equal(targetPhrase({ text: "Buy" }), 'the text "Buy"');
  assert.equal(targetPhrase({ label: "Email" }), 'the form field labelled "Email"');
  assert.equal(targetPhrase({ literal_id: "hero" }), 'the element with id "hero"');
  assert.equal(targetPhrase({ role: "combobox", name: "Size" }), 'the "combobox" element "Size"');
  assert.equal(targetPhrase({ role: "textbox", name: "Email" }), 'the text box "Email"');
  assert.equal(targetPhrase(null), null);
  assert.equal(targetPhrase({ role: "link", name: "x".repeat(100) }), `the link "${"x".repeat(59)}…"`);
});

test("planSentence reads each kind, a missing value, an AI row and a by-hand row", () => {
  const el = { role: "link", name: "Xem thêm" };
  const of = (check_kind: string, params: RowPlan["params"] = {}, target: RowPlan["target"] = el) => planSentence(plan(1, { check_kind, params, target }));
  assert.equal(of("link_target_blank"), 'Checks that the link "Xem thêm" opens in a new tab.');
  assert.equal(of("link_target_blank", { href_contains: "/lien-he" }), 'Checks that the link "Xem thêm" opens in a new tab. Its address must contain "/lien-he".');
  assert.equal(of("text_present", { text: "Hi" }), 'Checks that the link "Xem thêm" is visible and contains "Hi".');
  assert.equal(of("text_present", {}, { text: "Hello" }), 'Checks that the text "Hello" is visible and contains "Hello".', "the text of the target stands in");
  assert.equal(of("text_present"), 'Checks that the link "Xem thêm" is visible.');
  assert.equal(of("viewport_visible"), 'Checks that the link "Xem thêm" is visible on the page.');
  assert.equal(of("cursor_on_hover"), 'Checks that the mouse pointer turns into a hand over the link "Xem thêm". Desktop only.');
  assert.equal(of("cursor_on_hover", { cursor: "zoom-in" }), 'Checks that the mouse pointer changes to "zoom-in" over the link "Xem thêm". Desktop only.');
  assert.equal(of("style_on_hover"), 'Checks that the link "Xem thêm" changes its look when the mouse is over it. Desktop only.');
  assert.equal(of("attribute_literal", { attribute: "id", value: "hero" }), 'Checks that the link "Xem thêm" has id = "hero".');
  assert.equal(of("seo_meta", { meta: "title", value: "Shop" }, null), 'Checks that the page title is exactly "Shop".');
  assert.equal(of("seo_meta", { meta: "description", value: "Shop" }, null), 'Checks that the page\'s "description" text is exactly "Shop".');
  assert.equal(of("url_slug", { slug: "/san-pham" }, null), 'Checks that the page address contains "/san-pham".');
  assert.equal(of("carousel_autoplay", { interval_ms: 3000, pause_on_hover: true }), 'Checks that the link "Xem thêm" moves to the next slide by itself (time between slides: 3 s). It must stop while the mouse is over it.');
  assert.equal(of("carousel_autoplay", { interval_ms: 4500 }), 'Checks that the link "Xem thêm" moves to the next slide by itself (time between slides: 4.5 s).');
  assert.equal(of("network_state", { state: "loading", expect_text: "Loading" }, null), 'Checks that the page shows "Loading" when its data is still loading.');
  assert.equal(of("network_state", { state: "empty", expect_text: "None" }, null), 'Checks that the page shows "None" when its data comes back empty.');
  assert.equal(of("network_state", { state: "error", expect_text: "Oops" }, null), 'Checks that the page shows "Oops" when its data fails to load.');
  assert.equal(of("url_slug", {}, null), 'Checks that the page address contains (not set yet).');
  assert.equal(of("viewport_visible", {}, null), "Checks that an element that is not described yet is visible on the page.");
  assert.equal(of("brand_new_kind"), "Automatic check: brand new kind.");
  assert.equal(planSentence(plan(1, { check_kind: null })), "No check chosen yet. Open the row and choose what must be true.");
  assert.equal(planSentence(plan(1, { row_class: "agent", agent_task: "Open the menu" })), 'The AI agent tries: "Open the menu". Advice only.');
  assert.equal(planSentence(plan(1, { row_class: "manual", manual_reason: "needs_account" })), "By hand: it needs signing in.");
  assert.equal(planSentence(plan(1, { row_class: "manual", manual_reason: "brand_new" })), "By hand: brand new.");
  assert.equal(planSentence(null), "");
  assert.ok(planSentence(plan(1, { row_class: "agent", agent_task: "x".repeat(300) })).length < 170, "a long task is cut");
});

test("the tags of the page, one per line of the glossary", () => {
  assert.deepEqual(resolveTag({ count: 1 }), { kind: "found", label: "Found on the page", tone: "success" });
  assert.deepEqual(resolveTag({ count: 0 }), { kind: "not_found", label: "Not found on the page", tone: "warning" });
  assert.deepEqual(resolveTag({ count: 2 }), { kind: "several_found", label: "2 elements match", tone: "warning" });
  assert.deepEqual(resolveTag({ count: null, reason: "resolve_missing" }), { kind: "not_read", label: "Page could not be read", tone: "warning" });
  assert.equal(resolveTag({ count: null })?.kind, "not_read", "a null count with no other reason");
  assert.deepEqual(resolveTag({ count: null, reason: "source_rejected" }), { kind: "missing_setting", label: "A setting is missing", tone: "warning" });
  assert.deepEqual(resolveTag({ count: null, reason: "kind_not_supported" }), { kind: "by_hand", label: "No automatic check yet", tone: "muted" });
  assert.deepEqual(resolveTag({ count: null, reason: "not_applicable" }), { kind: "not_applicable", label: "Not checked on mobile", tone: "muted" });
  assert.equal(resolveTag(undefined), null);
});

test("rowResolveTag names the screen only when one screen has the problem", () => {
  assert.equal(rowResolveTag(row(1, { resolve: { desktop: { count: 1 }, mobile: { count: 2 } } }))?.label, "2 elements match (mobile)");
  assert.equal(rowResolveTag(row(1, { resolve: notFoundDesktop }))?.label, "Not found on the page (desktop)");
  assert.equal(rowResolveTag(row(1, { resolve: { desktop: { count: 0 }, mobile: { count: 0 } } }))?.label, "Not found on the page");
  assert.equal(rowResolveTag(row(1, { resolve: { desktop: { count: 1 }, mobile: { count: null, reason: "not_applicable" } } }))?.label, "Found on the page");
  assert.equal(rowResolveTag(row(1, { resolve: { desktop: { count: null, reason: "resolve_missing" }, mobile: { count: 0 } } }))?.kind, "not_found", "something to fix outranks a page that could not be read");
});

test("foundSentence gives the sentences of the row sheet", () => {
  assert.equal(foundSentence(undefined, "desktop"), "Desktop: not looked for yet.");
  assert.equal(foundSentence({ count: 1, tag: "page", name: "Shop" }, "mobile"), 'Mobile: read the page "Shop".');
  assert.equal(foundSentence({ count: 1, tag: "carousel" }, "desktop"), "Desktop: found the slider.");
  assert.equal(foundSentence({ count: 1, tag: "network" }, "desktop"), "Desktop: found the data request.");
  assert.equal(foundSentence({ count: 1, tag: "a", name: "Xem thêm" }, "desktop"), 'Desktop: found 1 link: "Xem thêm".');
  assert.equal(foundSentence({ count: 1, tag: "select" }, "desktop"), "Desktop: found 1 drop-down list.");
  assert.equal(foundSentence({ count: 0, tag: "network", requests: ["/api/a"] }, "desktop"), "Desktop: choose which data request to delay or block, under Settings for this check.");
  assert.equal(foundSentence({ count: 0, tag: "network", requests: [] }, "desktop"), "Desktop: the page made no data request that could be seen.");
  assert.match(foundSentence({ count: 0 }, "desktop"), /^Desktop: nothing on the page matches\. Check the words/);
  assert.equal(foundSentence({ count: 3 }, "mobile"), "Mobile: 3 elements match, so the check cannot tell which one you mean. Say which part of the page it is in, or find it in a more specific way.");
  assert.match(foundSentence({ count: null, reason: "resolve_missing" }, "desktop"), /^Desktop: the page could not be read this time/);
  assert.equal(foundSentence({ count: null, reason: "source_rejected" }, "desktop"), "Desktop: this check is not complete. Fill in its settings below.");
  assert.match(foundSentence({ count: null, reason: "kind_not_supported" }, "desktop"), /there is no automatic check for this yet/);
  assert.equal(foundSentence({ count: null, reason: "not_applicable" }, "mobile"), "Mobile: not checked. Hover needs a mouse.");
  assert.deepEqual(["a", "button", "img", "h3", "input", "textarea", "select", "div", null].map(tagWord), ["link", "button", "image", "heading", "text box", "text box", "drop-down list", "element", "element"]);
});

// ---- editing a row ------------------------------------------------------------------------------------------------------

test("withKind keeps only what the new kind allows, and the same kind changes nothing", () => {
  const base = plan(1, { check_kind: "text_present", params: { text: "a" } });
  assert.deepEqual(withKind(base, "carousel_autoplay").params, {});
  assert.deepEqual(withKind({ ...base, params: { href_contains: "/x", text: "a" } }, "link_target_blank").params, { href_contains: "/x" });
  assert.deepEqual(withKind({ ...base, check_kind: "style_on_hover", params: { property: "color" } }, "style_on_hover").params, { property: "color" });
  assert.equal(withKind(base, "text_present"), base);
  assert.equal(withKind(base, "carousel_autoplay").check_kind, "carousel_autoplay");
  assert.equal(withKind(base, null).check_kind, null);
  const row1 = row(1, { plan: base });
  assert.deepEqual(setDraft({}, row1, withKind(base, "text_present")), {}, "opening a row creates no draft");
  assert.deepEqual(withKind({ ...base, check_kind: "carousel_autoplay", params: { property: "x" } }, "style_on_hover").params, { property: "x" });
});

test("setParam types by the kind, and an empty text removes the key", () => {
  const carousel = plan(1, { check_kind: "carousel_autoplay", params: { interval_ms: 3000, pause_on_hover: true } });
  assert.equal(setParam(carousel, "interval_ms", "4500").params!.interval_ms, 4500);
  assert.equal("interval_ms" in setParam(carousel, "interval_ms", "").params!, false);
  assert.equal(setParam(carousel, "interval_ms", "abc"), carousel);
  assert.equal(setParam(carousel, "interval_ms", "1.5"), carousel, "an integer only");
  assert.equal(setParam(plan(1, { check_kind: "carousel_autoplay", params: {} }), "interval_ms", "2000").params!.interval_ms, 2000, "typed by the kind even when the key is not stored yet");
  assert.equal(setParam(carousel, "pause_on_hover", "false").params!.pause_on_hover, false);
  assert.equal(setParam(carousel, "pause_on_hover", "true").params!.pause_on_hover, true);
  assert.equal("pause_on_hover" in setParam(carousel, "pause_on_hover", "").params!, false);
  const text = plan(1);
  assert.equal(setParam(text, "text", "b").params!.text, "b");
  assert.deepEqual(setParam(text, "text", "").params, {});
  assert.deepEqual(setParam(plan(1, { check_kind: "seo_meta", params: {} }), "meta", "og:title").params, { meta: "og:title" });
});

test("targetWay, unusedWays and withTargetWay", () => {
  assert.equal(targetWay({ role: "link", name: "x", text: "y" }), "role_name");
  assert.equal(targetWay({ role: "link", text: "y" }), "text");
  assert.equal(targetWay({ role: "link" }), null);
  assert.equal(targetWay({ name: "x" }), null);
  assert.equal(targetWay({ alt: "a", label: "l" }), "alt");
  assert.equal(targetWay({ label: "l", literal_id: "i" }), "label");
  assert.equal(targetWay({ literal_id: "i" }), "literal_id");
  assert.equal(targetWay(null), null);
  assert.deepEqual(unusedWays({ role: "link", name: "x", text: "y", literal_id: "i" }), ["text", "literal_id"]);
  assert.deepEqual(unusedWays({ text: "y" }), []);
  assert.deepEqual(unusedWays(undefined), []);
  const p = plan(1);
  assert.deepEqual(withTargetWay({ ...p, target: { role: "link", name: "Item 7", text: "Seven" } }, "text").target, { text: "Seven" });
  assert.deepEqual(withTargetWay({ ...p, target: { role: "link", name: "Item 7" } }, "text").target, { text: "Item 7" });
  assert.deepEqual(withTargetWay({ ...p, target: { text: "Logo" } }, "role_name").target, { name: "Logo" });
  assert.deepEqual(withTargetWay({ ...p, target: { text: "Logo" } }, "literal_id").target, null, "an id is never carried over");
  assert.deepEqual(withTargetWay({ ...p, target: { alt: "Logo" } }, "label").target, { label: "Logo" });
  assert.deepEqual(withTargetWay({ ...p, target: { role: "button", name: "Go", text: "Go" } }, "role_name").target, { role: "button", name: "Go" });
});

test("the part of the page (within) narrows a target and is not a way of finding it", () => {
  const p = plan(1);
  assert.equal(targetWay({ within: "main" }), null, "a part alone finds nothing");
  assert.equal(planGap({ ...p, target: { within: "main" } }), "Say how to find the element on the page.");
  assert.equal(planGap({ ...p, target: { role: "link", name: "APK", within: "main" } }), null);
  assert.equal(targetPhrase({ role: "link", name: "APK", within: "main" }), 'the link "APK" in the main content');
  assert.equal(targetPhrase({ text: "APK", within: "outside" }), 'the text "APK" outside the header, menu, main content, side panel and footer');
  assert.equal(targetPhrase({ alt: "Logo", within: "banner" }), 'the image described as "Logo" in the header at the top of the page');
  assert.equal(targetPhrase({ role: "link", name: "APK" }), 'the link "APK"');
  assert.equal(targetPhrase({ role: "link", name: "APK", within: "somewhere" }), 'the link "APK"', "a part this screen does not know adds no words");
  // changing how the element is found keeps the part; an id is still never carried over
  assert.deepEqual(withTargetWay({ ...p, target: { role: "link", name: "APK", within: "main" } }, "text").target, { text: "APK", within: "main" });
  assert.deepEqual(withTargetWay({ ...p, target: { text: "APK", within: "outside" } }, "literal_id").target, { within: "outside" });
  assert.deepEqual(unusedWays({ role: "link", name: "APK", within: "main" }), []);
  // the choice "Anywhere on the page" is the empty value: it removes the field
  assert.deepEqual(relevant(withTarget({ ...p, target: { role: "link", name: "APK", within: "main" } }, "within", "")).target, { role: "link", name: "APK" });
  assert.deepEqual(relevant(withTarget({ ...p, target: { role: "link", name: "APK" } }, "within", "contentinfo")).target, { role: "link", name: "APK", within: "contentinfo" });
  assert.equal(samePlan({ ...p, target: { role: "link", name: "APK", within: "main" } }, { ...p, target: { role: "link", name: "APK" } }), false);
  assert.deepEqual(withinChoices.map((choice) => choice.value), ["", "banner", "navigation", "main", "complementary", "contentinfo", "outside"]);
  for (const choice of withinChoices) if (choice.value) assert.ok(withinWords[choice.value], choice.value);
});

test("planGap names what is missing, in the order of the table", () => {
  const link = (extra: Partial<RowPlan>) => plan(1, { check_kind: "link_target_blank", target: { role: "link", name: "Xem" }, params: {}, ...extra });
  assert.equal(planGap(plan(1)), null);
  assert.equal(planGap(plan(1, { check_kind: null })), "Choose what must be true.");
  assert.equal(planGap(link({ target: null })), "Say how to find the element on the page.");
  assert.equal(planGap(link({ target: {} })), "Say how to find the element on the page.");
  assert.equal(planGap(link({ target: { role: "link" } })), "Choose the kind of element and type the words on it.");
  assert.equal(planGap(link({ target: { name: "Xem" } })), "Choose the kind of element and type the words on it.");
  assert.equal(planGap(plan(1, { check_kind: "url_slug", target: null, params: {} })), "Fill in: Part of the address that must be there.");
  assert.equal(planGap(plan(1, { check_kind: "url_slug", target: null, params: { slug: "/a" } })), null, "a page-level kind needs no element");
  assert.equal(planGap(plan(1, { check_kind: "attribute_literal", params: { attribute: "id" } })), "Fill in: Value it must have.");
  assert.equal(planGap(plan(1, { check_kind: "network_state", target: null, params: { state: "loading", expect_text: "x" } })), null, "url_pattern is not a gap");
  assert.equal(planGap(plan(1, { check_kind: "carousel_autoplay", params: { interval_ms: 50 } })), "Time between slides, in milliseconds must be a whole number from 100 to 15000.");
  assert.equal(planGap(plan(1, { check_kind: "carousel_autoplay", params: { interval_ms: 20000 } })), "Time between slides, in milliseconds must be a whole number from 100 to 15000.");
  assert.equal(planGap(plan(1, { check_kind: "carousel_autoplay", params: { interval_ms: 1500.5 } }))?.includes("whole number"), true);
  assert.equal(planGap(plan(1, { check_kind: "carousel_autoplay", params: { interval_ms: 3000 } })), null);
  const byId = plan(1, { target: { literal_id: "hero" }, check_kind: "viewport_visible", params: {} });
  assert.equal(planGap(byId, row(1, { content: "Shows hero banner", plan: byId })), null);
  assert.equal(planGap(byId, row(1, { content: "Shows banner", plan: byId })), "This id is not written in this row of your file, so it would be refused.");
  assert.equal(planGap(byId), null, "without a row the id cannot be tested");
  assert.equal(planGap(plan(1, { row_class: "agent", agent_task: " " })), "Write what the AI agent should try.");
  assert.equal(planGap(plan(1, { row_class: "manual", manual_reason: null })), "Choose why this row is checked by hand.");
  assert.match(planGap(plan(1, { row_class: "agent", agent_task: "Bấm nút Đăng nhập" }))!, /^The task contains "đăng nhập", which can be read as asking the AI agent to do more than look \(send, sign in, sign up, register, pay, delete or download\)\. The agent may only look and read\./);
  assert.match(planGap(plan(1, { row_class: "agent", agent_task: "Click submit" }))!, /contains "submit"/);
  assert.equal(planGap(plan(1, { row_class: "agent", agent_task: "Open the menu" })), null);
  assert.equal(planGap(plan(1, { row_class: "agent", agent_task: 'Check that the "Đăng Ký" button is shown.' })), null, "a name in quotes is not a request");
  assert.equal(
    planGap(plan(1, { row_class: "agent", agent_task: "Click submit" })),
    'The task contains "submit", which can be read as asking the AI agent to do more than look (send, sign in, sign up, register, pay, delete or download). The agent may only look and read. Start the task with a looking verb such as Check, and if the word is the name of a button or link, write the name in double quotes, for example: Check that the "Đăng Ký" button is shown. Or keep this row By hand.',
  );
});

test("mutatingWordIn refuses what the task asks, also in Vietnamese (rule 2)", () => {
  assert.equal(mutatingWordIn("Bấm nút Đăng nhập"), "đăng nhập");
  assert.equal(mutatingWordIn("Open the menu"), null);
  assert.equal(mutatingWordIn("Check the download link"), null, "looking at a name is fine");
  assert.equal(mutatingWordIn("Download the report"), "download");
  assert.equal(mutatingWordIn("Đăng ký".normalize("NFD")), "đăng ký", "NFC folding");
  assert.equal(mutatingWordIn(null), null);
  assert.equal(mutatingWordIn(""), null);
  assert.equal(mutatingWordIn("Fill password=x"), "password=");
});

test("bulk edits create drafts only where something changes", () => {
  const rows = [row(1), row(2, { plan: plan(2, { row_class: "manual", manual_reason: "needs_account" }) }), row(3, { content: "Click the login button" }), row(4, { content: "Open the menu" }), row(5, { plan: null })];
  const manual = bulkSetManual(rows, {}, [1, 2, 5], "needs_account");
  assert.deepEqual(Object.keys(manual), ["1"], "row 2 is by hand for that reason already, row 5 has no plan");
  assert.equal(manual[1].row_class, "manual");
  assert.equal(manual[1].manual_reason, "needs_account");
  const agent = bulkSetAgent(rows, {}, [1, 3, 4]);
  assert.deepEqual(agent.skipped, [3]);
  assert.deepEqual(Object.keys(agent.drafts), ["1", "4"]);
  assert.equal(agent.drafts[4].agent_task, 'Check on the page, at "Item 4": Open the menu');
  const unnamed = bulkSetAgent([row(1, { item: "", area: "", content: "Open the menu" }), row(2, { item: "", area: "Footer", content: "" }), row(3, { item: 'The "big" one', content: "Open the menu" })], {}, [1, 2, 3]);
  assert.equal(unnamed.drafts[1].agent_task, "Check on the page: Open the menu", "no name at all");
  assert.equal(unnamed.drafts[2].agent_task, 'Check on the page, at "Footer": ', "the area names it when the item is empty");
  assert.equal(unnamed.drafts[3].agent_task, `Check on the page, at "The 'big' one": Open the menu`, "a double quote in the name becomes an apostrophe");
  const keeps = bulkSetAgent([row(1, { plan: plan(1, { row_class: "agent", agent_task: "Open the menu" }) })], {}, [1]);
  assert.deepEqual(keeps, { drafts: {}, skipped: [] }, "a row that is an AI row with its task already needs no draft");
  const long = bulkSetAgent([row(1, { content: "y".repeat(900) })], {}, [1]);
  assert.equal(Array.from(long.drafts[1].agent_task!).length, 500);
  const drafts = bulkSetManual(rows, {}, [1], "other");
  assert.deepEqual(discardDrafts({ ...drafts, 4: plan(4) }, [1]), { 4: plan(4) });
  assert.deepEqual(sheetNeighbours([3, 9, 12], 9), { index: 2, total: 3, prev: 3, next: 12 });
  assert.deepEqual(sheetNeighbours([3, 9, 12], 3), { index: 1, total: 3, prev: null, next: 9 });
  assert.deepEqual(sheetNeighbours([3, 9, 12], 12), { index: 3, total: 3, prev: 9, next: null });
  assert.equal(sheetNeighbours([3, 9], 5), null);
});

// ---- saving and locking --------------------------------------------------------------------------------------------------------

test("saveConsequence names what a save costs in each state", () => {
  assert.equal(saveConsequence("analyzed"), null);
  assert.equal(saveConsequence("parsed"), null);
  assert.equal(saveConsequence("analyzed", true), "The page is being read for the plan as it was. You can save when that has finished; the elements must then be found again.");
  assert.equal(saveConsequence("resolved"), "After saving, the elements must be found on the page again before anyone can approve.");
  assert.equal(saveConsequence("approved"), "Saving cancels the approval. The elements must be found again and a second person must approve again.");
  assert.equal(saveConsequence("approved", false, true), "Saving cancels the approval. The elements must be found again and a second person must approve again.");
  assert.equal(saveConsequence("approved", false, false), "Saving cancels the approval. The elements must be found again and the plan must be approved again.");
  for (const state of ["parsed", "analyzed", "resolved", "done"] as const) assert.equal(saveConsequence(state, false, false), saveConsequence(state, false, true), state);
  assert.equal(saveConsequence("analyzed", true, false), saveConsequence("analyzed", true, true));
  assert.equal(saveConsequence("done"), "Saving cancels the approval. The results and the filled file are hidden until the changed plan has been approved and run.");
});

test("saveWarning asks first for a second person, an approved plan and a finished one", () => {
  assert.equal(saveWarning("analyzed", author), null);
  assert.equal(saveWarning("resolved", author), null);
  assert.equal(saveWarning("analyzed", unknownViewer), null);
  assert.equal(saveWarning("resolved", approver)?.title, "Save and give up approving?");
  assert.equal(saveWarning("analyzed", approver)?.confirm, "Save anyway");
  assert.equal(saveWarning("approved", approver)?.title, "Save and give up approving?", "the first match wins");
  assert.equal(saveWarning("approved", author)?.title, "Save and cancel the approval?");
  assert.equal(saveWarning("approved", author)?.confirm, "Save and cancel the approval");
  assert.equal(saveWarning("done", author)?.title, "Save and start a new review?");
  assert.equal(saveWarning("done", unknownViewer)?.confirm, "Save and start a new review");
});

test("planLock follows its table, and a role that cannot edit is never offered the unlock", () => {
  for (const state of ["parsed", "analyzing", "running"] as const) assert.equal(planLock(state, cannotEdit, false), null, state);
  assert.deepEqual(planLock("approved", unknownViewer, false), { text: "This plan is approved, so the rows are locked. Changing a row cancels the approval.", canUnlock: true });
  assert.equal(planLock("approved", unknownViewer, true), null);
  assert.deepEqual(planLock("done", author, false), { text: "These rows produced the results, so they are locked. Changing a row starts a new review.", canUnlock: true });
  assert.deepEqual(planLock("resolved", approver, false), { text: "The rows are locked for you. If you save a change you become an author and can no longer approve.", canUnlock: true });
  assert.equal(planLock("resolved", approver, true), null);
  assert.equal(planLock("resolved", author, false), null);
  assert.equal(planLock("resolved", unknownViewer, false), null);
  assert.equal(planLock("analyzed", author, false), null);
  const noEdit = { text: "Your role cannot change rows. Ask the author if something has to change.", canUnlock: false };
  assert.deepEqual(planLock("resolved", { isAuthor: false, canEdit: false, canDecide: true, canRun: false, secondPersonRequired: null }, true), noEdit);
  assert.deepEqual(planLock("analyzed", cannotEdit, false), noEdit);
  assert.equal(canEditNow("resolved", { isAuthor: false, canEdit: false, canDecide: true, canRun: false, secondPersonRequired: null }, true), false);
  assert.equal(canEditNow("analyzed", author, false), true);
  assert.equal(canEditNow("approved", author, false), false);
  assert.equal(canEditNow("approved", author, true), true);
  assert.equal(canEditNow("running", author, true), false);
  assert.equal(canEditNow("parsed", author, true), false);
});

test("editOffReason gives one reason, in order", () => {
  const ask = (state: ChecklistState, viewer: Viewer, unlocked: boolean, hasPlan: boolean) => editOffReason({ state, viewer, unlocked, hasPlan });
  assert.equal(ask("running", author, false, true), "You cannot change rows while the checks are running.");
  assert.equal(ask("analyzed", cannotEdit, false, true), "Your role cannot change rows.");
  assert.equal(ask("approved", author, false, true), "The rows are locked. Close this row and press Edit the plan to change it.");
  assert.equal(ask("analyzed", author, false, false), "Not planned yet. Let Claude plan the checks first.");
  assert.equal(ask("analyzed", author, false, true), null);
  assert.equal(ask("approved", author, true, true), null);
});

test("actionsFor turns resolve and save off while the search runs", () => {
  const base = { state: "analyzed" as const, dirty: 0, busy: false, planHash: "h", resolvedPlanHash: null, errorCells: 0 };
  assert.equal(actionsFor(base).resolve, true);
  assert.equal(actionsFor({ ...base, looking: true }).resolve, false);
  assert.equal(actionsFor({ ...base, dirty: 2, looking: true }).save, false);
  assert.equal(actionsFor({ ...base, dirty: 2 }).save, true);
  assert.equal(actionsFor({ ...base, looking: false }).resolve, true);
});

// ---- approval ---------------------------------------------------------------------------------------------------------------------

test("unmatchedItems carries the tag of the row and splits unread rows from rows to fix", () => {
  const rows = [
    row(3, { resolve: { desktop: { count: 2 }, mobile: { count: 1 } } }),
    row(9, { resolve: { desktop: { count: 1 }, mobile: { count: 0 } } }),
    row(11, { resolve: { desktop: { count: null, reason: "resolve_missing" }, mobile: { count: null, reason: "resolve_missing" } } }),
  ];
  const summary = approvalSummary(rows, { batches_total: 3 });
  assert.deepEqual(summary.unmatched, [3, 9, 11]);
  assert.deepEqual(summary.notRead, [11]);
  assert.deepEqual(unmatchedItems(rows, [3, 11]), [{ rowNo: 3, label: "2 elements match (desktop)", kind: "not_found" }, { rowNo: 11, label: "Page could not be read", kind: "not_read" }]);
  assert.deepEqual(unmatchedItems(rows, [99, 9]), [{ rowNo: 99, label: "", kind: "not_found" }, { rowNo: 9, label: "Not found on the page (mobile)", kind: "not_found" }]);
  assert.equal(summary.unmatched.length - summary.notRead.length, 2, "rows with something to fix");
});

test("unionRows and withoutRows keep a sorted list without repeats", () => {
  assert.deepEqual(unionRows([3, 9], [12, 3]), [3, 9, 12]);
  assert.deepEqual(unionRows([], []), []);
  assert.deepEqual(withoutRows([3, 9, 12], [9]), [3, 12]);
  assert.deepEqual(withoutRows([3, 9, 12], [1]), [3, 9, 12]);
});

test("the approve fallbacks converge in at most three requests", () => {
  // A server that answers like checklist_execution.py:323-330: first numbers it does not hold (422), then held rows that were not accepted (409).
  const held = [3, 9, 12];
  const server = (accepted: number[]): { ok: true } | { status: 409 | 422; rowNos: number[] } => {
    const unknown = accepted.filter((rowNo) => !held.includes(rowNo));
    if (unknown.length) return { status: 422, rowNos: unknown };
    const missing = held.filter((rowNo) => !accepted.includes(rowNo));
    return missing.length ? { status: 409, rowNos: missing } : { ok: true };
  };
  for (const start of [[3, 9], [3, 7, 9], [], [1, 2, 3, 4, 9, 12, 20]]) {
    let list = start;
    let requests = 0;
    for (;;) {
      requests += 1;
      const answer = server(list);
      if ("ok" in answer) break;
      list = answer.status === 409 ? unionRows(list, answer.rowNos) : withoutRows(list, answer.rowNos);
      assert.ok(requests < 4, `${start} did not converge`);
    }
    assert.ok(requests <= 3, `${start}: ${requests} requests`);
  }
});

// ---- results ------------------------------------------------------------------------------------------------------------------------

const cellOf = (status: ResultStatus) => ({ status, run_id: null, test_name: null, artifact_id: null, session_id: null, detail: {} });
const resultRow = (row_no: number, desktop: ResultStatus | null, mobile: ResultStatus | null, row_class = "check"): ChecklistResultRow => ({ row_no, row_class, check_kind: null, cells: { ...(desktop ? { desktop: cellOf(desktop) } : {}), ...(mobile ? { mobile: cellOf(mobile) } : {}) } });

test("rowOutcome ranks the worst cell first and never calls an AI suggestion a pass", () => {
  assert.equal(rowOutcome(resultRow(1, "pass", "fail")), "failed");
  assert.equal(rowOutcome(resultRow(1, "pass", "error")), "error");
  assert.equal(rowOutcome(resultRow(1, "pass", "not_run")), "waiting");
  assert.equal(rowOutcome(resultRow(1, "pass", "na")), "passed");
  assert.equal(rowOutcome(resultRow(1, "agent_advisory", "manual", "agent")), "agent");
  assert.equal(rowOutcome(resultRow(1, "manual", "manual", "manual")), "by_hand");
  assert.equal(rowOutcome(resultRow(1, "na", "na")), "na");
  assert.equal(rowOutcome(resultRow(1, null, null)), "na");
  assert.equal(rowOutcome(resultRow(1, "agent_advisory", "agent_advisory", "agent")), "agent");
  const summary = summarizeRows([resultRow(1, "pass", "pass"), resultRow(2, "fail", "pass"), resultRow(3, "agent_advisory", "manual", "agent"), resultRow(4, "manual", "manual", "manual")]);
  assert.deepEqual(summary, { failed: 1, error: 0, waiting: 0, passed: 1, agent: 1, by_hand: 1, na: 0, total: 4, checks: 2 });
});

test("analysisFailureText gives one sentence for each group of codes", () => {
  assert.match(analysisFailureText("bridge_offline"), /^Claude was not connected\./);
  assert.match(analysisFailureText("bridge_model_unavailable"), /^The Claude model is not available/);
  assert.match(analysisFailureText("bridge_queue_full"), /^Claude was busy or took too long\./);
  assert.match(analysisFailureText("analysis_incomplete"), /^Claude gave an answer that could not be used\./);
  assert.match(analysisFailureText("dom_transfer_not_accepted"), /^The permission to send text to Claude was switched off/);
  assert.equal(analysisFailureText("brand_new"), "Claude could not finish. Try again. If it keeps failing, give this code to an administrator: brand_new");
});

test("the unknown limit and the none-limit type compile", () => {
  const limit: AgentLimit = unknownAgentLimit;
  assert.equal(limit.perRun, null);
  assert.equal(minutesForPlanning(1), 1);
});

// ---- review fixes (VA-07, VA-08, VB-07, VB-08, C-01, C-04, C-06, VA-03, VB leave) --------------------------------------

test("C-01: a row Claude failed to plan gets one badge even though the server sends confidence 0", () => {
  const failed = row(1, { plan: plan(1, { row_class: "manual", manual_reason: "analysis_failed", confidence: 0 }) });
  assert.deepEqual(attentionItems(failed).map((item) => item.kind), ["not_planned"]);
  const unsure = row(2, { plan: plan(2, { confidence: 0.2 }) });
  assert.deepEqual(attentionItems(unsure).map((item) => item.kind), ["unsure"]);
  const lowReason = row(3, { plan: plan(3, { row_class: "manual", manual_reason: "low_confidence", confidence: 0.1 }) });
  assert.deepEqual(attentionItems(lowReason).map((item) => item.kind), ["unsure"]);
  assert.equal(sheetWords.source({ plan_source: "model" }, { confidence: 0, manual_reason: "analysis_failed" }), "Claude could not plan this row");
  assert.equal(sheetWords.source({ plan_source: "model" }, { confidence: 0.5, manual_reason: null }), "Proposed by Claude (50% sure)");
});

test("VA-07: the way chosen in Find it by is never reported as also stored", () => {
  assert.deepEqual(unusedWays({ role: "link", name: "" }, "role_name"), []);
  assert.deepEqual(unusedWays({ text: "y", label: "z" }, "text"), ["label"]);
});

test("VA-08 and VB-08: wording follows the subject and the viewer", () => {
  assert.match(planDialogWords.text(196, "m", "5 minutes", true), /the text of 196 rows is sent to Claude/);
  assert.match(planDialogWords.text(1, "m", "1 minute", true), /the text of 1 row is sent to Claude/);
  assert.match(planWords.byHandNote(2, { needs_account: 2 }), /open it and change how it is checked|open a row|change how it is checked/);
  assert.doesNotMatch(planWords.byHandNote(2, { needs_account: 2 }, false), /change how it is checked/);
  assert.doesNotMatch(planWords.byHandNote(1, { needs_account: 1 }, false), /change how it is checked/);
  assert.match(planWords.pagesNote(["A", "B"], "https://x.test/"), /set them By hand/);
  assert.match(planWords.pagesNote(["A", "B"], "https://x.test/", false), /ask the author/);
});

test("VB-07: the passed line counts only the results of automatic checks", () => {
  const rows = [resultRow(1, "pass", "pass"), resultRow(2, "fail", "pass"), resultRow(3, "agent_advisory", "manual", "agent"), resultRow(4, "manual", "manual", "manual"), resultRow(5, "na", "not_run")];
  const counts = summarizeResults(rows);
  assert.equal(counts.total, 10);
  assert.equal(counts.automatic, 5);
  assert.equal(counts.automaticPass, 3);
  assert.equal(resultWords.cellLine(3, 5), "3 of the 5 results of automatic checks passed (each check has two results, desktop and mobile).");
  assert.doesNotMatch(resultWords.cellLine(3, 5), /AI suggestions are not counted/);
});

test("C-06: the bulk toast counts only rows whose draft really changed", () => {
  const rows = [row(1), row(2, { plan: plan(2, { row_class: "manual", manual_reason: "other", check_kind: null, target: null, params: {} }) })];
  const next = bulkSetManual(rows, {}, [1, 2], "other");
  assert.equal(bulkChangedCount({}, next, [1, 2]), 1);
  assert.equal(bulkChangedCount(next, bulkSetManual(rows, next, [1, 2], "other"), [1, 2]), 0);
});

test("C-04: the card counts a not-found attribute_literal row the way the table shows it", () => {
  const miss = { desktop: { count: 0 }, mobile: { count: 0 } };
  const literal = row(1, { plan: plan(1, { check_kind: "attribute_literal", target: { text: "Logo" }, params: { attribute: "id", value: "x" } }), resolve: miss });
  const summary = approvalSummary([literal], { batches_total: 1 });
  assert.deepEqual(summary.unmatched, []);
  assert.deepEqual(cardFoundCounts([literal], summary), { notFound: 1, notRead: 0 });
  const found = row(2, { resolve: { desktop: { count: 1 }, mobile: { count: 1 } } });
  assert.deepEqual(cardFoundCounts([found], approvalSummary([found], null)), { notFound: 0, notRead: 0 });
  assert.equal(barWords.leaveTitle, "Leave without saving?");
  assert.equal(barWords.leaveText(1), "1 row goes back to how it was saved.");
  assert.equal(barWords.leaveText(3), "3 rows go back to how they were saved.");
});
