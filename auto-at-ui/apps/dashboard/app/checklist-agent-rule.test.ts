import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  bulkSetAgent, byHandReasonOptions, filterRows, interactionTerms, leadWords, manualReasonShort, mutatingAdvice, planGap, taskStartsWithLookingVerb, mutatingHardTerms, mutatingSubstringWords, mutatingWholeWords, mutatingWordIn,
  mutatingWords, noFilter, observationStarters, planWords, visibleRows,
} from "./checklist-review-model.ts";
import type { ChecklistRow, RowPlan } from "./checklist-types.ts";

/** The one file the server and the screens share (decision D17): the same lists and the same 54 examples. */
type Fixture = {
  hard_terms: string[]; substring_keywords: string[]; whole_word_keywords: string[]; interaction_terms: string[]; observation_starters: string[]; lead_words: string[];
  vectors: { task: string; refused: string | null; why: string }[];
};
const fixture: Fixture = JSON.parse(readFileSync(new URL("../../../packages/contracts/fixtures/checklist-agent-task-rule.json", import.meta.url), "utf8"));

const plan = (row_no: number, extra: Partial<RowPlan> = {}): RowPlan => ({ row_no, row_class: "check", confidence: 0.9, check_kind: "text_present", target: { text: "Logo" }, params: { text: "Logo" }, ...extra });
const row = (row_no: number, extra: Partial<ChecklistRow> = {}): ChecklistRow => ({ id: `id-${row_no}`, row_no, page: "Home", area: "Header", item: `Item ${row_no}`, content: `Content ${row_no}`, label: "", orig_desktop: "", orig_mobile: "", plan: plan(row_no), plan_source: "model", edited_by: null, resolve: null, ...extra });
const byHand = (row_no: number, reason: string | null): ChecklistRow => row(row_no, { plan: plan(row_no, { row_class: "manual", manual_reason: reason }) });

test("the word lists equal the shared fixture", () => {
  assert.deepEqual(mutatingHardTerms, fixture.hard_terms);
  assert.deepEqual(mutatingSubstringWords, fixture.substring_keywords);
  assert.deepEqual(mutatingWholeWords, fixture.whole_word_keywords);
  assert.deepEqual(interactionTerms, fixture.interaction_terms);
  assert.deepEqual(observationStarters, fixture.observation_starters);
  assert.deepEqual(leadWords, fixture.lead_words);
  assert.deepEqual(mutatingWords, [...fixture.hard_terms, ...fixture.substring_keywords, ...fixture.whole_word_keywords]);
});

test("mutatingWordIn gives the fixture's answer for every vector", () => {
  assert.ok(fixture.vectors.length >= 114);
  for (const vector of fixture.vectors) assert.equal(mutatingWordIn(vector.task), vector.refused, `${JSON.stringify(vector.task)} (${vector.why})`);
});

test("rule 2 edges: NFD input, a lone quote mark, a hard term inside quotes", () => {
  assert.equal(mutatingWordIn("Check the “Đăng nhập” link".normalize("NFD")), null);
  assert.equal(mutatingWordIn('Click "Gửi'), "gửi", "an opening mark with no closing mark removes nothing");
  assert.equal(mutatingWordIn('Check the "password=x" box'), "password=", "quotes do not protect a hard term");
  assert.equal(mutatingWordIn(undefined), null);
});

test("bulkSetAgent writes the fixture's two accepted and one refused 'Check on the page, at' tasks", () => {
  const vectors = fixture.vectors.filter((vector) => vector.task.startsWith("Check on the page, at "));
  assert.equal(vectors.length, 3);
  const accepted = bulkSetAgent([row(1, { item: "Nhóm button tải game", content: "Đủ nhóm button tải game tại cả 2 giao diện" })], {}, [1]);
  assert.equal(accepted.drafts[1].agent_task, vectors[0].task);
  assert.deepEqual(accepted.skipped, []);
  const refused = bulkSetAgent([row(2, { item: "Button Đăng Ký", content: "Khi Nhấn vào button thì có open new tab đúng link đăng ký không?" })], {}, [2]);
  assert.deepEqual(refused, { drafts: {}, skipped: [2] });
  assert.equal(mutatingWordIn(vectors[1].task), "đăng ký");
  const header = bulkSetAgent([row(3, { item: "Header", content: "Tải game về máy" })], {}, [3]);
  assert.deepEqual(header.skipped, [3]);
});

test("the filter by reason keeps the By-hand rows with that reason, from the edited plan", () => {
  const rows = [byHand(1, "agent_task_mutating"), byHand(2, "needs_account"), byHand(3, null), row(4), byHand(5, "agent_task_mutating")];
  assert.deepEqual(noFilter.reason, "");
  assert.deepEqual(filterRows(rows, {}, { ...noFilter, reason: "agent_task_mutating" }).map((r) => r.row_no), [1, 5]);
  assert.deepEqual(filterRows(rows, {}, { ...noFilter, reason: "other" }).map((r) => r.row_no), [3], "no reason counts as other, as in the counts");
  assert.deepEqual(filterRows(rows, {}, { ...noFilter, reason: "design_comparison" }), []);
  assert.equal(filterRows(rows, {}, noFilter).length, 5);
  const drafts = { 4: plan(4, { row_class: "manual", manual_reason: "needs_account" }), 1: plan(1) };
  assert.deepEqual(visibleRows(rows, drafts, { ...noFilter, reason: "needs_account", order: "file" }).map((r) => r.row_no), [2, 4], "a draft decides, not the saved plan");
  assert.deepEqual(filterRows(rows, {}, { ...noFilter, reason: "agent_task_mutating", rowClass: "check" }), [], "filters combine");
});

test("byHandReasonOptions counts the reasons of the edited plan, most rows first", () => {
  const rows = [byHand(1, "agent_task_mutating"), byHand(2, "needs_account"), byHand(3, "agent_task_mutating"), row(4), byHand(5, null)];
  assert.deepEqual(byHandReasonOptions(rows, {}), [
    { value: "agent_task_mutating", label: `${manualReasonShort.agent_task_mutating} (2)`, count: 2 },
    { value: "needs_account", label: `${manualReasonShort.needs_account} (1)`, count: 1 },
    { value: "other", label: `${manualReasonShort.other} (1)`, count: 1 },
  ]);
  assert.deepEqual(byHandReasonOptions([row(1)], {}), [], "no By-hand row, no option");
  assert.deepEqual(byHandReasonOptions(rows, { 1: plan(1), 3: plan(3) }).map((o) => o.value), ["needs_account", "other"]);
  assert.equal(planWords.why, "Why by hand");
});

test("the fixture carries the vectors of the red-team slips: format characters, whitespace, code points, folds, connectives, long quotes, flow words", () => {
  const tasks = new Set(fixture.vectors.map((vector) => vector.task));
  for (const task of ["Check the page,\ufeffdownload it", "\u0085Check the download", "\u001cCheck the download", "Check download \u{1d400}click", "Check the download and \ufb01ll the form",
    "Check the page and finally download the file", 'Check "the page and register an account" works', '"Register" a new account', "Check login with valid credentials", "Kiểm tra chức năng đăng nhập"]) {
    assert.ok(tasks.has(task), JSON.stringify(task));
  }
});

test("rule 2 treats the characters of the red-team findings the way the server does", () => {
  assert.equal(mutatingWordIn("Check the page and\u200bdownload it"), "download", "a zero-width space hides nothing");
  assert.equal(mutatingWordIn("Check the page and\u0085download"), "download", "U+0085 is a space");
  assert.equal(mutatingWordIn("\ufeffCheck the download"), null, "a BOM at the start is dropped");
  assert.equal(mutatingWordIn("Check download \u{1d400}click"), null, "a letter outside the BMP touches the word");
  assert.equal(mutatingWordIn("Check the download and \u017felect an item"), "download", "NFKC folds the long s");
  assert.equal(mutatingWordIn('Check the "Tải game" and "Đăng Ký" buttons'), null, "a list of quoted names stays accepted");
  assert.equal(mutatingWordIn('Click "Delete"'), "delete", "a quoted word right after an interaction term is an instruction");
});

test("the advice depends on why the task was refused", () => {
  const hard = mutatingAdvice('Check that the field shows "password=abc"', "password=");
  assert.match(hard, /never allowed in a task, not even inside double quotes/);
  assert.doesNotMatch(hard, /write the name in double quotes/, "quotes cannot cure a hard term");
  const looking = mutatingAdvice("Check the page and finally download the file", "download");
  assert.match(looking, /already starts with a looking verb/);
  assert.match(looking, /write the name in double quotes/);
  const notLooking = mutatingAdvice("Register an account", "register");
  assert.match(notLooking, /^Start the task with a looking verb such as Check/);
  assert.notEqual(looking, notLooking);
  assert.equal(taskStartsWithLookingVerb('Open the "Check" page'), false, "a quoted name does not count");
  assert.equal(taskStartsWithLookingVerb("Kiểm tra nút Gửi"), true);
  assert.match(planGap(plan(1, { row_class: "agent", agent_task: 'Check that the field shows "password=abc"' }))!, /^The task contains "password=". "password=" is never allowed in a task, not even inside double quotes./);
  assert.doesNotMatch(planGap(plan(1, { row_class: "agent", agent_task: 'Check that the field shows "password=abc"' }))!, /name in double quotes/);
});
