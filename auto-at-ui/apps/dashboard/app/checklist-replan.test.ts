import assert from "node:assert/strict";
import test from "node:test";
import {
  analysisFailureText, canReplan, lowConfidence, planDialogWords, replanCounts, replanFailure, replanPartial, replanLock, replanWords, reviewErrorView, unknownViewer, type Viewer,
} from "./checklist-review-model.ts";
import type { ChecklistState } from "./checklist-types.ts";

// "Plan again with Claude": when it is offered, when it is off, what it counts, and the words of its refusals and its failure.

const viewer = (canEdit: boolean | null): Viewer => ({ ...unknownViewer, canEdit });
const conflict = (code: string) => ({ status: 409, message: "x", code, detail: { code } });

test("the button is offered in analyzed, resolved, approved and done, and only when can_edit is true", () => {
  for (const state of ["analyzed", "resolved", "approved", "done"] as ChecklistState[]) assert.equal(canReplan(state, viewer(true)), true, state);
  for (const state of ["parsed", "analyzing", "running"] as ChecklistState[]) assert.equal(canReplan(state, viewer(true)), false, state);
  assert.equal(canReplan("analyzed", viewer(false)), false);
  assert.equal(canReplan("analyzed", viewer(null)), false);
});

test("unsaved changes and a running search turn the button off, with a reason; otherwise there is none", () => {
  assert.equal(replanLock({ unsaved: 2, looking: false }), replanWords.lockedUnsaved);
  assert.equal(replanLock({ unsaved: 0, looking: true }), replanWords.lockedLooking);
  assert.equal(replanLock({ unsaved: 1, looking: true }), replanWords.lockedUnsaved);
  assert.equal(replanLock({ unsaved: 0, looking: false }), null);
  assert.match(replanWords.lockedUnsaved, /Save or discard/);
});

test("rows to send are every row not changed by a person; rows kept are the human ones", () => {
  const rows = [{ plan_source: "model" }, { plan_source: "human" }, { plan_source: null }, { plan_source: "model" }, { plan_source: "human" }];
  assert.deepEqual(replanCounts(rows), { send: 3, keep: 2 });
  assert.deepEqual(replanCounts([]), { send: 0, keep: 0 });
  assert.deepEqual(replanCounts([{ plan_source: "human" }]), { send: 0, keep: 1 });
});

test("the dialog counts say how many go and how many stay, in the singular and the plural", () => {
  assert.equal(replanWords.counts(196, 0), "196 rows will be sent to Claude. No row was changed by a person.");
  assert.equal(replanWords.counts(10, 1), "10 rows will be sent to Claude. 1 row you changed is kept.");
  assert.equal(replanWords.counts(1, 3), "1 row will be sent to Claude. 3 rows you changed are kept.");
});

test("the explanation names what is kept, what is proposed again, the repeated review and the untouched results", () => {
  const text = replanWords.explain.join(" ");
  assert.match(text, /changed yourself are kept/);
  assert.match(text, /proposed again/);
  assert.match(text, /found on the page again/);
  assert.match(text, /approved again/);
  assert.match(text, /not deleted/);
  assert.equal(replanWords.button, "Plan again with Claude");
});

test("the dialog keeps the first planning's acknowledgement text for what is sent", () => {
  assert.match(planDialogWords.text(5, "claude-opus-5-5", "2 minutes", false), /is sent to Claude/);
});

test("the two new 409 codes have their own words; the consent codes keep theirs", () => {
  const nothing = reviewErrorView(conflict("nothing_to_replan"), { action: true });
  assert.equal(nothing.title, "Nothing to plan again");
  assert.match(nothing.message, /Every row was changed by a person/);
  const running = reviewErrorView(conflict("checklist_running"), { action: true });
  assert.equal(running.title, "The checks are still running");
  assert.equal(reviewErrorView(conflict("bridge_offline"), { action: true }).title, "Claude cannot plan the checks yet");
  assert.equal(reviewErrorView({ status: 422, message: "x", code: "transfer_not_acknowledged", detail: { code: "transfer_not_acknowledged" } }, { action: true }).title, "Please confirm first");
});

const failed = { state: "failed", replan: true, checklist_state: "analyzed" as ChecklistState, failure_reason: "bridge_offline" };

test("a planning again that stopped shows a notice with the reason, only in analyzed", () => {
  assert.deepEqual(replanFailure("analyzed", failed, null), { reason: "bridge_offline" });
  assert.deepEqual(replanFailure("analyzed", { ...failed, failure_reason: null }, "bridge_queue_full"), { reason: "bridge_queue_full" });
  assert.deepEqual(replanFailure("analyzed", { ...failed, failure_reason: null }, null), { reason: null });
  assert.equal(replanFailure("resolved", failed, null), null);
  assert.equal(replanFailure("analyzed", null, null), null);
});

test("a failed first planning is not a failed planning again: told apart by replan and checklist_state", () => {
  assert.equal(replanFailure("parsed", { ...failed, replan: false, checklist_state: "parsed" }, null), null);
  assert.equal(replanFailure("analyzed", { ...failed, replan: false }, null), null);
  assert.equal(replanFailure("analyzed", { state: "failed", checklist_state: "analyzed", failure_reason: "bridge_offline" }, null), null);
  assert.equal(replanFailure("analyzed", { ...failed, state: "completed" }, null), null);
  assert.equal(replanFailure("analyzed", { ...failed, checklist_state: "analyzing" }, null), null);
});

test("the failure words say the old plan is still there and usable, and reuse the reason table", () => {
  const text = replanWords.failedText(analysisFailureText("bridge_offline"));
  assert.match(text, /Claude was not connected/);
  assert.match(text, /earlier plan is still here and can be used/);
  assert.match(replanWords.failedTitle, /stopped part-way/);
});

test("lowConfidence keeps its value: a proposal from 0.3 to below 0.6 is kept and labelled", () => {
  assert.equal(lowConfidence, 0.6);
});

test("a failed planning again with no reason (after a later edit) gets the general sentence, never blank or null, and still says the old plan is usable", () => {
  const found = replanFailure("analyzed", { ...failed, failure_reason: null }, null);
  assert.deepEqual(found, { reason: null });
  const text = replanWords.failedText(found!.reason ? analysisFailureText(found!.reason) : null);
  assert.match(text, /^Claude could not finish\. /);
  assert.doesNotMatch(text, /null|undefined/);
  assert.match(text, /earlier plan is still here and can be used/);
});

test("a finished planning again with a failed batch says those rows kept their earlier plan; nothing else does", () => {
  const done = { state: "completed", replan: true, checklist_state: "analyzed" as ChecklistState, batches: [{ state: "completed" }, { state: "failed" }] as never };
  assert.equal(replanPartial("analyzed", done), true);
  assert.equal(replanPartial("analyzed", { ...done, batches: [{ state: "completed" }] as never }), false);
  assert.equal(replanPartial("analyzed", { ...done, replan: false }), false);
  assert.equal(replanPartial("analyzed", { ...done, state: "failed" }), false);
  assert.equal(replanPartial("resolved", done), false);
  assert.equal(replanPartial("analyzed", null), false);
  assert.match(replanWords.partialKept, /keep the plan they had before/);
});
