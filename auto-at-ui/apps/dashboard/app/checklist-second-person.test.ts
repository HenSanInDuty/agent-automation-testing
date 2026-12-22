import assert from "node:assert/strict";
import test from "node:test";
import { listWords, secondPersonNeeded, uploadWords } from "./checklist-model.ts";
import {
  approveWords, approverWords, barWords, canEditNow, editOffReason, findWords, guideFor, journey, listNextStep, losesApproval, mayApproveNow, needsSecondPerson, planDialogWords,
  planLock, resultWords, saveConsequence, saveWarning, toasts, unknownViewer, viewerOf, type GuideInput, type PlanCounts, type Viewer,
} from "./checklist-review-model.ts";
import type { ChecklistViewer } from "./checklist-types.ts";

// D16: one person may approve their own plan when the deployment says so. Every rule and sentence here has two forms.

const viewer = (isAuthor: boolean | null, canDecide: boolean | null, secondPersonRequired: boolean | null, canEdit: boolean | null = true): Viewer => ({ isAuthor, canEdit, canDecide, canRun: true, secondPersonRequired });
const counts: PlanCounts = { total: 20, check: 14, agent: 4, manual: 2, unplanned: 0, attention: 5, fix: 2, look: 3, analysisFailed: 0, byReason: {} };
const input = (over: Partial<GuideInput>): GuideInput => ({
  state: "resolved", looking: false, unsaved: 0, viewer: unknownViewer, readiness: { ready: true }, rowCount: 20, counts, notFound: 0, notRead: 0, groups: 14, loads: 28, targetUrl: "https://shop.test/",
  analysis: null, stalled: false, findAfterPlan: false, search: null, run: null, agentWaiting: 0, agent: { limit: 1, running: 0, queued: 0 } as unknown as GuideInput["agent"], failureReason: null, outcomes: null, exportUrl: "/x", ...over,
} as GuideInput);

test("secondPersonNeeded is true unless the server said false", () => {
  assert.equal(secondPersonNeeded(true), true);
  assert.equal(secondPersonNeeded(false), false);
  assert.equal(secondPersonNeeded(undefined), true);
  assert.equal(secondPersonNeeded(null), true);
  assert.equal(needsSecondPerson(unknownViewer), true);
  assert.equal(needsSecondPerson(viewer(true, true, false)), false);
});

test("viewerOf carries second_person_required, and no field means unknown", () => {
  const block: ChecklistViewer = { is_author: true, can_edit: true, can_decide: true, can_run: true };
  assert.equal(viewerOf({ viewer: { ...block, second_person_required: false } }).secondPersonRequired, false);
  assert.equal(viewerOf({ viewer: { ...block, second_person_required: true } }).secondPersonRequired, true);
  assert.equal(viewerOf({ viewer: block }).secondPersonRequired, null);
  assert.equal(viewerOf({}).secondPersonRequired, null);
  // A 409 reviewer_is_author proves the server requires a second person, whatever the page load said.
  assert.equal(viewerOf({ viewer: { ...block, second_person_required: false } }, true).secondPersonRequired, true);
  assert.equal(mayApproveNow(viewerOf({ viewer: { ...block, second_person_required: false } }, true)), false);
  assert.equal(mayApproveNow(viewerOf({ viewer: { ...block, is_author: false, second_person_required: false } }, true)), false);
  assert.equal(mayApproveNow(viewerOf({ viewer: { ...block, second_person_required: false } })), true);
});

test("mayApproveNow: can_decide, and an author only when no second person is needed", () => {
  const table: [string, Viewer, boolean][] = [
    ["author, can decide, needed", viewer(true, true, true), false],
    ["author, can decide, field missing", viewer(true, true, null), false],
    ["author, can decide, not needed", viewer(true, true, false), true],
    ["not author, can decide, needed", viewer(false, true, true), true],
    ["not author, can decide, not needed", viewer(false, true, false), true],
    ["author, cannot decide, not needed", viewer(true, false, false), false],
    ["not author, cannot decide, not needed", viewer(false, false, false), false],
    ["unknown author, can decide, needed", viewer(null, true, null), false],
    ["unknown author, can decide, not needed", viewer(null, true, false), true],
    ["unknown viewer", unknownViewer, false],
  ];
  for (const [name, who, expected] of table) assert.equal(mayApproveNow(who), expected, name);
});

test("losesApproval: an edit costs the right to approve only when a second person is needed", () => {
  assert.equal(losesApproval(viewer(false, true, true)), true);
  assert.equal(losesApproval(viewer(false, true, null)), true);
  assert.equal(losesApproval(viewer(false, true, false)), false);
  assert.equal(losesApproval(viewer(true, true, false)), false);
  assert.equal(losesApproval(viewer(true, true, true)), false);
  assert.equal(losesApproval(viewer(false, false, true)), false);
});

test("the journey caption and the list next step have two forms", () => {
  assert.equal(journey("analyzed")[3].caption, "A second person");
  assert.equal(journey("analyzed", true)[3].caption, "A second person");
  assert.equal(journey("analyzed", false)[3].caption, "You or a reviewer");
  assert.deepEqual(journey("resolved", false).map((step) => step.caption), ["Your file", "Claude proposes", "You check the plan", "You or a reviewer", "Automatic", "Download the file"]);
  assert.equal(listNextStep("resolved"), "A second person approves");
  assert.equal(listNextStep("resolved", true), "A second person approves");
  assert.equal(listNextStep("resolved", false), "Approve the plan");
  for (const state of ["parsed", "analyzing", "analyzed", "approved", "running", "done"] as const) assert.equal(listNextStep(state, false), listNextStep(state, true), state);
  assert.equal(approverWords.journeyCaption(false), "You or a reviewer");
});

test("resolved card (a): who may approve now gets the approve card, an author with the self-prepared line", () => {
  const author = guideFor(input({ viewer: viewer(true, true, false) }));
  assert.equal(author.title, "Check the plan and approve it");
  assert.equal(author.turn, "you");
  assert.deepEqual(author.primary, { action: "approve", label: "Approve plan" });
  assert.equal(author.lines[0], "You prepared this plan yourself. Read it through once more: no check runs until you approve it.");
  assert.ok(!author.lines.some((line) => line.startsWith("Do not change rows yourself")), "no price for an edit when no second person is needed");
  assert.ok(!author.lines.some((line) => /second person|who uploaded/.test(line)));
  assert.equal(author.eyebrow, "Step 4 of 6 · Your turn");

  const other = guideFor(input({ viewer: viewer(false, true, false) }));
  assert.equal(other.lines[0], "Someone else prepared this plan. No check runs until you approve it.");
  assert.ok(!other.lines.some((line) => line.startsWith("Do not change rows yourself")));

  const needed = guideFor(input({ viewer: viewer(false, true, true) }));
  assert.equal(needed.lines[0], "Someone else prepared this plan. No check runs until you approve it.");
  assert.ok(needed.lines.includes("Do not change rows yourself: whoever saves a change becomes an author and can no longer approve. Ask the author to make the change."));
  assert.ok(!guideFor(input({ viewer: viewer(false, true, true, false) })).lines.some((line) => line.startsWith("Do not change rows yourself")), "a role that cannot edit is not warned");
});

test("resolved card (b): an author with a second person required gets the hand-over card; a missing field counts as required", () => {
  for (const flag of [true, null]) {
    const guide = guideFor(input({ viewer: viewer(true, true, flag) }));
    assert.equal(guide.title, "Ask a second person to approve", String(flag));
    assert.equal(guide.turn, "other");
    assert.deepEqual(guide.primary, { action: "copy_link", label: "Copy link for the second person" });
    assert.equal(guide.lines[0], "You prepared this plan, so you cannot approve it yourself. Send this page to someone who did not upload, plan or edit this checklist. They need the Reviewer, Project admin or Tenant admin role.");
  }
  assert.equal(guideFor(input({ viewer: viewer(true, false, true) })).title, "Ask a second person to approve", "as before: an author who cannot decide is handed over too");
});

test("resolved card (c): the waiting card names who did not prepare the plan only when a second person is needed", () => {
  const needed = guideFor(input({ viewer: viewer(false, false, true) }));
  assert.equal(needed.title, "Waiting for approval");
  assert.deepEqual(needed.lines, ["Your role cannot approve. Someone with the Reviewer, Project admin or Tenant admin role who did not prepare this plan has to approve it."]);
  assert.deepEqual(guideFor(input({ viewer: viewer(false, false, null) })).lines, needed.lines);
  const alone = guideFor(input({ viewer: viewer(false, false, false) }));
  assert.equal(alone.title, "Waiting for approval");
  assert.deepEqual(alone.lines, ["Your role cannot approve. Someone with the Reviewer, Project admin or Tenant admin role has to approve it."]);
  const author = guideFor(input({ viewer: viewer(true, false, false) }));
  assert.equal(author.title, "Waiting for approval", "an author whose role cannot approve waits, nothing to hand over");
  assert.deepEqual(author.lines, alone.lines);
  assert.deepEqual(needed.primary, { action: "copy_link", label: "Copy link for the second person" });
  assert.deepEqual(alone.primary, { action: "copy_link", label: "Copy link for an approver" }, "no sentence claims a second person in the default mode");
  assert.deepEqual(author.primary, alone.primary);
});

test("the link toast names who to send it to, in both modes", () => {
  assert.equal(toasts.linkCopied(true, "resolved"), "Link copied. Send it to the second person.");
  assert.equal(toasts.linkCopied(false, "resolved"), "Link copied. Send it to someone who may approve.");
  assert.equal(toasts.linkCopied(false, "approved"), "Link copied. Send it to someone who may start the checks.");
  assert.equal(toasts.linkCopied(true, "approved"), "Link copied. Send it to someone who may start the checks.");
});

test("resolved card: an unknown viewer keeps today's card, the rule line only when a second person is needed", () => {
  const guide = guideFor(input({ viewer: unknownViewer }));
  assert.equal(guide.title, "Check the plan and approve it");
  assert.ok(guide.lines.includes("The person who approves must not be the one who uploaded, planned or edited this checklist."));
  assert.ok(!guideFor(input({ viewer: { ...unknownViewer, secondPersonRequired: false } })).lines.includes("The person who approves must not be the one who uploaded, planned or edited this checklist."));
});

test("the planning card promise about approval has two forms and the same second half", () => {
  const needed = guideFor(input({ state: "parsed", viewer: viewer(true, true, true), counts: null }));
  const alone = guideFor(input({ state: "parsed", viewer: viewer(true, true, false), counts: null }));
  assert.ok(needed.lines[1].endsWith("No check runs until a second person approves the plan. Before that, the page is only opened and read, and only when you ask for it."));
  assert.ok(alone.lines[1].endsWith("No check runs until the plan is approved. Before that, the page is only opened and read, and only when you ask for it."));
  assert.ok(!alone.lines[1].includes("second person"));
});

test("saveWarning and planLock: the price of an edit appears only when a second person is needed", () => {
  const needed = viewer(false, true, true);
  const alone = viewer(false, true, false);
  const author = viewer(true, true, false);
  assert.equal(saveWarning("resolved", needed)?.title, "Save and give up approving?");
  assert.equal(saveWarning("resolved", viewer(false, true, null))?.title, "Save and give up approving?");
  assert.equal(saveWarning("resolved", alone), null);
  assert.equal(saveWarning("analyzed", alone), null);
  assert.equal(saveWarning("resolved", author), null);
  assert.equal(saveWarning("approved", alone)?.title, "Save and cancel the approval?");
  assert.equal(saveWarning("approved", alone)?.text, "This plan is approved. If you save this change the approval is cancelled: the elements must be found again and the plan must be approved again before the checks run.");
  assert.equal(saveWarning("approved", viewer(true, true, true))?.text, "This plan is approved. If you save this change the approval is cancelled: the elements must be found again and a second person must approve again before the checks run.");
  assert.equal(saveWarning("approved", viewer(true, true, null))?.text, saveWarning("approved", viewer(true, true, true))?.text);
  assert.equal(saveWarning("done", alone)?.title, "Save and start a new review?");

  assert.deepEqual(planLock("resolved", needed, false), { text: "The rows are locked for you. If you save a change you become an author and can no longer approve.", canUnlock: true });
  assert.equal(planLock("resolved", alone, false), null, "no lock for that reason");
  assert.equal(canEditNow("resolved", alone, false), true);
  assert.equal(canEditNow("resolved", needed, false), false);
  assert.equal(editOffReason({ state: "resolved", viewer: alone, unlocked: false, hasPlan: true }), null);
  assert.equal(editOffReason({ state: "resolved", viewer: needed, unlocked: false, hasPlan: true }), "The rows are locked. Close this row and press Edit the plan to change it.");
  // the other reasons stay in both modes
  assert.equal(planLock("approved", alone, false)?.canUnlock, true);
  assert.equal(planLock("done", alone, false)?.canUnlock, true);
  assert.equal(planLock("resolved", viewer(false, true, false, false), false)?.canUnlock, false);
  assert.equal(editOffReason({ state: "running", viewer: alone, unlocked: false, hasPlan: true }), "You cannot change rows while the checks are running.");
});

test("saveConsequence ends in the form of the mode", () => {
  assert.equal(saveConsequence("approved", false, true), "Saving cancels the approval. The elements must be found again and a second person must approve again.");
  assert.equal(saveConsequence("approved", false, false), "Saving cancels the approval. The elements must be found again and the plan must be approved again.");
  assert.equal(approverWords.approvedAgain(false), "the plan must be approved again");
  assert.equal(saveConsequence("resolved", false, false), "After saving, the elements must be found on the page again before anyone can approve.");
});

test("the before-approval sentence of the plan dialog and the upload dialog has two forms", () => {
  const tail = "Before that, the page is only opened and read, and only when you ask for it.";
  assert.equal(findWords.beforeApproval(true), `No check runs until a second person approves the plan. ${tail}`);
  assert.equal(findWords.beforeApproval(false), `No check runs until the plan is approved. ${tail}`);
  assert.ok(planDialogWords.text(196, "m", "5 minutes", true).endsWith(findWords.beforeApproval(true)));
  assert.ok(planDialogWords.text(196, "m", "5 minutes", false).endsWith(`Planning takes 5 minutes. ${findWords.beforeApproval(false)}`));
  assert.ok(uploadWords.planNowHint("m", true).endsWith(findWords.beforeApproval(true)));
  assert.ok(uploadWords.planNowHint("m", false).endsWith(findWords.beforeApproval(false)));
  assert.ok(!planDialogWords.text(1, "m", "1 minute", false).includes("second person"));
});

test("the upload dialog description, the list description and the list empty text have two forms", () => {
  assert.equal(uploadWords.description(true), "An .xlsx or .csv file, up to 5 MB and 500 rows, with no macros and no password. A second person has to approve the plan before the checks run.");
  assert.equal(uploadWords.description(false), "An .xlsx or .csv file, up to 5 MB and 500 rows, with no macros and no password. The plan has to be approved before the checks run.");
  assert.equal(listWords.description(true), "Upload your QA spreadsheet. Claude proposes how each row is checked, a second person approves, the checks run on desktop and on mobile, and you download the file filled in.");
  assert.equal(listWords.description(false), "Upload your QA spreadsheet. Claude proposes how each row is checked, you review and approve the plan, the checks run on desktop and on mobile, and you download the file filled in.");
  assert.equal(listWords.empty(true), "Upload a spreadsheet of checks to start. Six steps: you upload, Claude plans the checks, you review, a second person approves, the checks run, and you download the file filled in.");
  assert.equal(listWords.empty(false), "Upload a spreadsheet of checks to start. Six steps: you upload, Claude plans the checks, you review, you approve the plan, the checks run, and you download the file filled in.");
  for (const text of [uploadWords.description(false), listWords.description(false), listWords.empty(false)]) assert.ok(!text.includes("second person"));
});

test("the Results empty text and the approve dialog sentence have two forms", () => {
  assert.equal(resultWords.emptyText(true), "Results appear here after a second person approves the plan and the checks run.");
  assert.equal(resultWords.emptyText(false), "Results appear here after the plan is approved and the checks run.");
  assert.ok(approveWords.notFoundText(true, true).endsWith(" If you fix them yourself, you can no longer approve."));
  assert.ok(!approveWords.notFoundText(true, false).includes("no longer approve"));
  assert.equal(approveWords.blocked(1), "Tick the box to approve with this row, or cancel and fix it first.");
  assert.equal(approveWords.blocked(3), "Tick the box to approve with these rows, or cancel and fix them first.");
  assert.ok(!approveWords.notFoundText(false, true).includes("no longer approve"));
  assert.equal(approveWords.notFoundText(false, true), "If they run now, these rows will most likely end as Could not check. The author can fix them first.");
  assert.equal(approveWords.notFoundText(false, false), "If they run now, these rows will most likely end as Could not check. Someone who can edit the plan can fix them first.");
  assert.equal(approveWords.notFoundText(true, false), "If they run now, these rows will most likely end as Could not check. You can cancel and fix them first.");
  // the words that only exist when a second person is needed are unchanged
  assert.equal(barWords.becomesAuthor, "If you save, you become an author of this plan and can no longer approve it.");
  assert.equal(planDialogWords.becomesAuthor, "If you start planning, you become an author of this plan and can no longer approve it.");
});
