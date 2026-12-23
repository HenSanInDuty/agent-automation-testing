import assert from "node:assert/strict";
import test from "node:test";
import {
  addTarget, approvalLines, approvalSummary, byHandReasonOptions, changedRows, codeSentence, filterRows, foundSentence, guideFor, keepFirstTarget, manualReasonOptions, noFilter, partViews, planCounts, planGap, planSentence,
  planWords, relevant, removeTarget, samePlan, setDraft, targetList, unknownAgentLimit, unknownViewer, withClass, withKind, withParam, withTarget, withTargetAt, withTargetWay, withoutSaved, bulkSetManual,
} from "./checklist-review-model.ts";
import type { ChecklistRow, RowPlan, TargetRef } from "./checklist-types.ts";

// Rows that name several elements (`RowPlan.targets`) and rows with nothing to check (`manual_reason: no_question`).

const appStore: TargetRef = { role: "link", name: "App Store" };
const googlePlay: TargetRef = { role: "link", name: "Google Play" };
const emulator: TargetRef = { text: "Giả Lập" };
const many = (extra: Partial<RowPlan> = {}): RowPlan => ({ row_no: 7, row_class: "check", confidence: 0.9, check_kind: "cursor_on_hover", target: null, targets: [appStore, googlePlay, emulator], params: {}, ...extra });
const row = (row_no: number, plan: RowPlan | null, extra: Partial<ChecklistRow> = {}): ChecklistRow => ({ id: `id-${row_no}`, row_no, page: "Home", area: "Footer", item: `Item ${row_no}`, content: `Content ${row_no}`, label: "", orig_desktop: "", orig_mobile: "", plan, plan_source: "model", edited_by: null, resolve: null, ...extra });
const noQuestion = (row_no: number): RowPlan => ({ row_no, row_class: "manual", confidence: 0.9, manual_reason: "no_question" });
const byHand = (row_no: number): RowPlan => ({ row_no, row_class: "manual", confidence: 0.9, manual_reason: "needs_account" });

test("targets survive an edit of another field, a class round trip, and the body of a save", () => {
  const stored = many();
  const edited = withParam(stored, "cursor", "text");
  assert.deepEqual(edited.targets, stored.targets);
  assert.deepEqual(withKind(stored, "viewport_visible").targets, stored.targets);
  assert.deepEqual(withClass(withClass(stored, "manual"), "check").targets, stored.targets);
  const sent = relevant({ ...edited, params: { cursor: "text" } });
  assert.deepEqual(sent.targets, [appStore, googlePlay, emulator]);
  assert.equal(sent.target, null);
  const rows = [row(7, stored)];
  const drafts = setDraft({}, rows[0], { ...edited, params: { cursor: "text" } });
  const body = changedRows(rows, drafts);
  assert.equal(body.length, 1);
  assert.deepEqual(body[0].plan.targets, [appStore, googlePlay, emulator]);
  assert.deepEqual(withoutSaved(drafts, body), {}, "what was sent is forgotten, nothing else");
});

test("an unchanged multi-target plan is not a change, and a change of one element is", () => {
  const stored = many();
  assert.equal(samePlan(stored, many()), true);
  assert.equal(samePlan(stored, withTargetAt(stored, 1, (single) => withTarget(single, "name", "Google Play Store"))), false);
  const rows = [row(7, stored)];
  assert.deepEqual(setDraft({}, rows[0], many()), {}, "handing back the stored plan clears the draft");
});

test("bulk actions keep the elements of the rows they do not turn by hand", () => {
  const rows = [row(7, many()), row(8, noQuestion(8))];
  const next = bulkSetManual(rows, {}, [7], "other");
  assert.equal(next[7].row_class, "manual");
  assert.deepEqual(next[7].targets, [appStore, googlePlay, emulator], "the plan still holds them if the person turns it back");
  assert.equal("targets" in relevant(next[7]), false, "a manual row does not send them");
});

test("add and remove an element; two become one and the plan holds target, not targets", () => {
  const one: RowPlan = { row_no: 7, row_class: "check", confidence: 0.9, check_kind: "style_on_hover", target: appStore, params: {} };
  const two = addTarget(one);
  assert.equal(two.target, null);
  assert.deepEqual(two.targets, [appStore, {}]);
  const filledIn = withTargetAt(two, 1, (single) => withTarget(withTargetWay(single, "role_name"), "name", "Google Play"));
  assert.deepEqual(filledIn.targets?.[1], { name: "Google Play" });
  const three = addTarget(filledIn);
  assert.equal(three.targets?.length, 3);
  const backToTwo = removeTarget(three, 2);
  assert.equal(backToTwo.targets?.length, 2);
  const backToOne = removeTarget(backToTwo, 1);
  assert.equal("targets" in backToOne, false);
  assert.deepEqual(backToOne.target, appStore);
  assert.deepEqual(removeTarget(two, 0).target, null, "the only element left is an empty one: no target");
  assert.deepEqual(targetList(backToOne), [appStore]);
});

test("a row holds at most 8 elements", () => {
  let plan = many();
  for (let n = 0; n < 12; n += 1) plan = addTarget(plan);
  assert.equal(plan.targets?.length, 8);
  assert.equal(addTarget(plan), plan);
});

test("an element is edited without touching the others", () => {
  const next = withTargetAt(many(), 0, (single) => withTarget(single, "name", "App Store Vietnam"));
  assert.deepEqual(next.targets, [{ role: "link", name: "App Store Vietnam" }, googlePlay, emulator]);
  const cleared = withTargetAt(many(), 2, (single) => withTarget(single, "text", ""));
  assert.deepEqual(cleared.targets?.[2], {}, "an emptied element stays in the list so the gap is shown");
  assert.match(planGap(cleared) ?? "", /^Element 3: /);
});

test("validation mirrors the server: every element described, only the four kinds, at most 8", () => {
  assert.equal(planGap(many()), null);
  assert.equal(planGap(many({ check_kind: "viewport_visible" })), null);
  assert.equal(planGap(many({ check_kind: "link_target_blank" })), null);
  assert.equal(planGap(many({ check_kind: "style_on_hover" })), null);
  assert.match(planGap(many({ targets: [appStore, { role: "link" }] })) ?? "", /^Element 2: Choose the kind of element and type the words on it/);
  assert.match(planGap(many({ targets: [appStore, {}] })) ?? "", /^Element 2: Say how to find the element/);
  for (const kind of ["text_present", "attribute_literal", "carousel_autoplay", "url_slug", "seo_meta", "network_state"]) {
    assert.match(planGap(many({ check_kind: kind, params: { text: "x", attribute: "id", value: "v", interval_ms: 1000, slug: "/a", meta: "title", state: "empty", expect_text: "x" } })) ?? "", /Several elements can only be used with/, kind);
  }
  assert.match(planGap(many({ targets: Array.from({ length: 9 }, (_, n) => ({ text: `T${n}` })) })) ?? "", /at most 8 elements/);
  const own = row(7, many({ targets: [{ literal_id: "abc" }, appStore] }), { content: "has xyz only" });
  assert.match(planGap(own.plan as RowPlan, own) ?? "", /^Element 1: This id is not written/);
});

test("a kind switch keeps every element and says why it cannot be saved; keeping the first is the person's choice", () => {
  const switched = withKind(many(), "text_present");
  assert.equal(switched.targets?.length, 3, "nothing is dropped by the switch");
  assert.match(planGap(switched) ?? "", /Several elements can only be used with/);
  const kept = keepFirstTarget(switched);
  assert.deepEqual(kept.target, appStore);
  assert.equal("targets" in kept, false);
  assert.equal(planGap(kept), null);
  assert.equal(keepFirstTarget(kept), kept);
});

test("the plan sentence names every element in words and uses no selector syntax", () => {
  assert.equal(planSentence(many()), 'Checks that the mouse pointer turns into a hand over each of the link "App Store", the link "Google Play" and the text "Giả Lập". Desktop only.');
  assert.equal(planSentence(many({ check_kind: "viewport_visible", targets: [appStore, googlePlay] })), 'Checks that each of the link "App Store" and the link "Google Play" is visible on the page.');
  assert.equal(planSentence(many({ check_kind: "link_target_blank", params: { href_contains: "/app" } })), 'Checks that each of the link "App Store", the link "Google Play" and the text "Giả Lập" opens in a new tab. Its address must contain "/app".');
  assert.match(planSentence(many({ check_kind: "style_on_hover" })), /^Checks that each of the link "App Store", .* changes its look when the mouse is over it\. Desktop only\.$/);
  assert.match(planSentence(many({ targets: [appStore, {}] })), /and an element that is not described yet/);
  for (const text of [planSentence(many()), planSentence(many({ check_kind: "viewport_visible" }))]) assert.doesNotMatch(text, /getBy|role=|\[|\{|=>/);
  assert.match(planSentence({ ...many(), targets: null, target: appStore }), /over the link "App Store"/, "one element reads as before");
});

test("parts: one line for each element, the unmatched or several-matched ones are problems", () => {
  const entry = { count: 0, tag: null, name: null, parts: [{ count: 1, tag: "a", name: "App Store" }, { count: 0 }, { count: 3, tag: "a", name: "Giả Lập" }, { count: null }] };
  const plan = many({ targets: [appStore, googlePlay, emulator, { text: "Zalo" }] });
  const lines = partViews(entry, plan);
  assert.ok(lines);
  assert.deepEqual(lines.map((line) => line.problem), [false, true, true, true]);
  assert.equal(lines[0].text, '1. the link "App Store": found 1 link: "App Store"');
  assert.equal(lines[1].text, '2. the link "Google Play": nothing on the page matches');
  assert.equal(lines[2].text, '3. the text "Giả Lập": 3 elements match, so it cannot tell which one you mean');
  assert.equal(lines[3].text, '4. the text "Zalo": the page could not be read');
  assert.deepEqual(lines.map((line) => line.tag.kind), ["found", "not_found", "several_found", "not_read"]);
  assert.equal(partViews({ count: 1, tag: "a" }, plan), null, "a row with one element has no parts");
  assert.equal(partViews(undefined, plan), null);
  assert.equal(partViews({ count: 1, parts: [{ count: 1 }] }, plan), null);
  assert.equal(partViews({ count: 1, parts: [{ count: 1 }, { count: 1 }] }, null)?.[1].text, "2. Element 2: found 1 element", "a missing plan element falls back to a number");
});

test("the found sentence of a multi-target entry says how many were not found once", () => {
  assert.equal(foundSentence({ count: 1, tag: "a", name: "A", parts: [{ count: 1 }, { count: 1 }, { count: 1 }] }, "desktop"), "Desktop: all 3 elements were found, one match each.");
  assert.equal(foundSentence({ count: 0, parts: [{ count: 1 }, { count: 0 }, { count: 2 }] }, "desktop"), "Desktop: 2 of 3 elements were not found, or were found more than once. See each element below.");
  assert.match(foundSentence({ count: 0 }, "mobile"), /nothing on the page matches/, "a single element reads as before");
});

test("the by-hand count leaves out the rows with nothing to check, which are counted on their own", () => {
  const rows = [row(1, byHand(1)), row(2, noQuestion(2)), row(3, noQuestion(3)), row(4, many()), row(5, byHand(5))];
  const counts = planCounts(rows, {});
  assert.equal(counts.manual, 2);
  assert.equal(counts.noQuestion, 2);
  assert.equal(counts.check, 1);
  assert.equal(counts.total, 5);
  assert.deepEqual(counts.byReason, { needs_account: 2, no_question: 2 });
  assert.match(planWords.byHandNote(counts.manual, counts.byReason), /^2 rows are left for a person.*2 that need signing in\./);
  assert.doesNotMatch(planWords.byHandNote(counts.manual, counts.byReason), /nothing to check/);
  assert.match(planWords.noQuestionNote(2), /^2 rows have nothing to check/);
  assert.match(planWords.noQuestionNote(1), /^1 row has nothing to check/);
  assert.equal(planCounts([row(1, noQuestion(1))], {}).manual, 0);
});

test("a person can choose no_question as the reason, and the reason filter still finds those rows", () => {
  assert.ok(manualReasonOptions.some((option) => option.value === "no_question"));
  const rows = [row(1, byHand(1)), row(2, noQuestion(2))];
  assert.deepEqual(filterRows(rows, {}, { ...noFilter, reason: "no_question" }).map((r) => r.row_no), [2]);
  assert.deepEqual(filterRows(rows, {}, { ...noFilter, rowClass: "manual" }).map((r) => r.row_no), [1, 2]);
  assert.ok(byHandReasonOptions(rows, {}).some((option) => option.value === "no_question" && option.label === "with nothing to check (1)"));
  assert.equal(planSentence(noQuestion(2)), planWords.noQuestionSentence);
  assert.equal(planGap(noQuestion(2)), null);
  const chosen = bulkSetManual(rows, {}, [1], "no_question");
  assert.equal(chosen[1].manual_reason, "no_question");
});

test("the approve dialog and the next-step card do not count no_question rows as by hand", () => {
  const rows = [row(1, byHand(1)), row(2, noQuestion(2)), row(3, noQuestion(3))];
  const summary = approvalSummary(rows, null);
  assert.equal(summary.manual, 1);
  assert.equal(summary.noQuestion, 2);
  const lines = approvalLines(summary, null, unknownAgentLimit);
  assert.ok(lines.includes("1 row stays with a person and is marked as to be checked by hand."));
  assert.ok(lines.includes("2 rows have nothing to check (headings, notes or empty rows)."));
  const counts = planCounts(rows, {});
  const guide = guideFor({
    state: "analyzed", looking: false, unsaved: 0, viewer: { ...unknownViewer, canEdit: true }, readiness: { ready: true }, rowCount: 3, counts, notFound: 0, notRead: 0, groups: null, loads: null, targetUrl: "https://x.test",
    analysis: null, stalled: false, findAfterPlan: false, search: null, run: null, agentWaiting: 0, agent: unknownAgentLimit, failureReason: null, outcomes: null, exportUrl: "",
  });
  assert.match(guide.lines.join(" "), /1 by hand, 2 with nothing to check\./);
});

test("a result of a no_question row has its words", () => {
  assert.equal(codeSentence("no_question"), "There is nothing to check in this row (a heading, a note or an empty row).");
});
