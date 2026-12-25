import assert from "node:assert/strict";
import test from "node:test";
import { attentionItems, attentionLevel, bindingOf, bindWords, planCounts, planGap, planSentence, targetPhrase, visibleRows, withPicked, withTarget, withTargetWay, noFilter } from "./checklist-review-model.ts";
import { elementScreens, pickerCandidates, pickerLimit, previewFacts, rowCrops, searchLimit } from "./checklist-scan-model.ts";
import type { ChecklistRow, CropRef, PageMap, ResolveEntry, RowPlan, ScanElement } from "./checklist-types.ts";

// Phase 8: the candidates of the element picker, the pictures of a row, and the rules that follow from a row being matched to the page map.

const crop = (code: string, view: string): CropRef => ({ run_id: "run-1", artifact_id: `crop-${code}-${view}` });
const element = (id: string, name: string | null, over: Partial<ScanElement> = {}): ScanElement => ({
  id, kind: "link", role: "link", name, region: "Footer", within: "contentinfo", selectable: true,
  screens: { desktop: { present: true, visible: true, unique: true }, mobile: { present: true, visible: true, unique: true } },
  crop: { desktop: crop(id, "desktop"), mobile: crop(id, "mobile") }, ...over,
});
const mapOf = (...elements: ScanElement[]): PageMap => ({ scanned_at: "2026-12-25T21:40:00Z", truncated: false, viewports: {}, elements, requests: [] });

const footer = [element("e1", "FANPAGE"), element("e2", "GROUP"), element("e3", "YOUTUBE"), element("e4", "TikTok"), element("e5", "Đăng ký")];
const bigMap = mapOf(...footer, element("e6", "Groups", { kind: "button", role: "button", region: "Header", within: "banner" }), element("e7", "Hidden thing", { selectable: false }));

test("the candidates start with the element in the plan, then elements of the same kind in the same part of the page", () => {
  const ids = (target: Parameters<typeof pickerCandidates>[1], query = "") => pickerCandidates(bigMap, target, query).map((item) => item.id);
  assert.deepEqual(ids({ element: "e2" }), ["e2", "e1", "e3"]);
  assert.deepEqual(ids({ element: "e6" }), ["e6"], "the button in the header has no sibling of its own kind and part");
});

test("there is a limit, no element is offered twice, and one the map cannot select never is", () => {
  const many = mapOf(...Array.from({ length: 30 }, (_, at) => element(`e${at}`, `Link ${at}`)));
  assert.equal(pickerCandidates(many, { element: "e7" }).length, pickerLimit);
  assert.equal(pickerCandidates(many, { element: "e7" })[0].id, "e7");
  assert.equal(pickerCandidates(many, null, "link").length, searchLimit);
  const ids = pickerCandidates(many, { element: "e7" }, "link").map((item) => item.id);
  assert.equal(new Set(ids).size, ids.length);
  assert.equal(ids[0], "e7", "the current element stays first in a search it matches");
  assert.deepEqual(pickerCandidates(bigMap, null, "hidden"), []);
});

test("a search finds names without caring about capitals or accents", () => {
  assert.deepEqual(pickerCandidates(bigMap, { element: "e2" }, "tiktok").map((item) => item.id), ["e4"]);
  assert.deepEqual(pickerCandidates(bigMap, null, "DANG KY").map((item) => item.id), ["e5"]);
  assert.deepEqual(pickerCandidates(bigMap, null, "đăng").map((item) => item.id), ["e5"]);
  assert.deepEqual(pickerCandidates(bigMap, null, "group").map((item) => item.id), ["e2", "e6"]);
  assert.deepEqual(pickerCandidates(bigMap, null, "nothing like it"), []);
  assert.deepEqual(pickerCandidates(bigMap, null, "   ").length, 0 + pickerCandidates(bigMap, null).length, "a blank search is no search");
});

test("without an element in the plan the candidates are the elements of the kind the plan describes; no map, no candidates", () => {
  assert.deepEqual(pickerCandidates(bigMap, { role: "button", name: "Groups" }).map((item) => item.id), ["e6"]);
  assert.deepEqual(pickerCandidates(bigMap, { role: "link", name: "x" }).map((item) => item.id), ["e1", "e2", "e3"]);
  assert.deepEqual(pickerCandidates(null, { element: "e1" }), []);
  assert.deepEqual(pickerCandidates(mapOf(), { element: "e1" }), []);
  // The plan names a code the map does not have: it is not offered, the rest is.
  assert.deepEqual(pickerCandidates(bigMap, { element: "e99", role: "link" }).map((item) => item.id), ["e1", "e2", "e3"]);
});

test("the screens of an element are the ones it is in", () => {
  assert.deepEqual(elementScreens(element("e1", "A")), ["desktop", "mobile"]);
  assert.deepEqual(elementScreens(element("e1", "A", { screens: { desktop: { present: false, visible: false, unique: false }, mobile: { present: true, visible: true, unique: true } } })), ["mobile"]);
  assert.deepEqual(elementScreens(element("e1", "A", { screens: {} })), []);
});

// ---- rows ----------------------------------------------------------------------------------------------------------------

const plan = (over: Partial<RowPlan> = {}): RowPlan => ({ row_no: 1, row_class: "check", confidence: 0.9, check_kind: "viewport_visible", target: { role: "link", name: "GROUP", element: "e2" }, ...over });
const scanned = (code: string, extra: Partial<ResolveEntry> = {}): ResolveEntry => ({ count: 1, tag: "a", name: "GROUP", source: "scan", element: code, crop: crop(code, "x"), ...extra });
const row = (over: Partial<ChecklistRow> = {}): ChecklistRow => ({ id: "r1", row_no: 1, page: "Home", area: "Footer", item: "GROUP link", content: "x", label: "", orig_desktop: "", orig_mobile: "", plan: plan(), plan_source: "model", edited_by: null, resolve: { desktop: scanned("e2"), mobile: scanned("e2") }, ...over });

test("a row matched with confidence is not in the filter; an unsure one is a look; a row with no match is a fix, but only when there is a map", () => {
  const sure = row();
  assert.equal(attentionLevel(sure, true), null);
  assert.equal(attentionLevel(sure, false), null);
  const unsure = row({ plan: plan({ confidence: 0.48 }) });
  assert.deepEqual(attentionItems(unsure, unsure.plan, true).map((item) => [item.kind, item.level, item.text]), [["unsure_bind", "look", "Claude is unsure (48%)"]]);
  assert.equal(attentionLevel(unsure, true), "look");
  const handWritten = row({ plan: plan({ target: { role: "link", name: "GROUP" } }), resolve: null });
  assert.deepEqual(attentionItems(handWritten, handWritten.plan, true).map((item) => [item.kind, item.level, item.text]), [["unbound", "fix", bindWords.unbound]]);
  assert.equal(attentionLevel(handWritten, true), "fix");
  // An older checklist (no map): the same row is not asked about, exactly as before.
  assert.deepEqual(attentionItems(handWritten, handWritten.plan), []);
  assert.equal(attentionLevel(handWritten), null);
  // A row that was searched for after all has a result and is not "not matched yet".
  const found = row({ plan: plan({ target: { role: "link", name: "GROUP" } }), resolve: { desktop: { count: 1, tag: "a", name: "GROUP" }, mobile: { count: 1, tag: "a", name: "GROUP" } } });
  assert.deepEqual(attentionItems(found, found.plan, true), []);
});

test("a row that Claude was unsure about but that is not matched to the map keeps its old words", () => {
  const old = row({ plan: plan({ confidence: 0.4, target: { role: "link", name: "GROUP" } }), resolve: { desktop: { count: 1, tag: "a" }, mobile: { count: 1, tag: "a" } } });
  assert.deepEqual(attentionItems(old, old.plan, true).map((item) => [item.kind, item.text]), [["unsure", "Claude was not sure"]]);
  assert.equal(bindingOf(old), "by_hand");
});

test("a row a person already changed is not marked unsure again", () => {
  const mine = row({ plan: plan({ confidence: 0.4 }), plan_source: "human" });
  assert.deepEqual(attentionItems(mine, mine.plan, true), []);
});

test("the filter, the card numbers and the shown rows agree for a map", () => {
  const rows = [row({ row_no: 1 }), row({ row_no: 2, plan: plan({ row_no: 2, confidence: 0.4 }) }), row({ row_no: 3, plan: plan({ row_no: 3, target: { role: "link", name: "Z" } }), resolve: null }), row({ row_no: 4, plan: plan({ row_no: 4, row_class: "manual", manual_reason: "visual", target: null }), resolve: null })];
  const counts = planCounts(rows, {}, true);
  assert.deepEqual([counts.attention, counts.fix, counts.look], [2, 1, 1]);
  const shown = visibleRows(rows, {}, { ...noFilter, attention: true }, true);
  assert.deepEqual(shown.map((item) => item.row_no), [3, 2], "fix first, then look");
  assert.equal(shown.length, counts.attention);
  // Without a map the same rows give the numbers they gave before: only Claude's low confidence counts.
  const before = planCounts(rows, {});
  assert.deepEqual([before.fix, before.look], [0, 1]);
});

test("choosing an element sets it and takes its kind, name and part of the page from it; typing the kind, name or part of an element from the map clears it", () => {
  const picked = withPicked(plan({ target: { role: "button", name: "Old", element: "e1" } }), 0, element("e2", "GROUP"));
  assert.deepEqual(picked.target, { element: "e2", role: "link", name: "GROUP", within: "contentinfo" });
  assert.equal(withPicked(plan({ target: null }), 0, element("e3", null, { within: null })).target?.element, "e3");
  assert.deepEqual(withPicked(plan({ target: null }), 0, element("e3", null, { within: null })).target, { element: "e3", role: "link", name: null });
  for (const key of ["role", "name", "within", "text", "alt", "label", "literal_id"] as const) assert.equal(withTarget(picked, key, "x").target?.element, undefined, key);
  assert.equal(withTarget(picked, "name", "").target?.element, undefined);
  assert.equal(withTarget(picked, "name", "Other").target?.role, "link", "the other words stay");
  assert.equal(withTargetWay(picked, "text").target?.element, undefined);
  assert.equal(withTargetWay(picked, "role_name").target?.element, undefined);
  // Setting the code itself is how it is set.
  assert.equal(withTarget(plan({ target: { role: "link", name: "A" } }), "element", "e9").target?.element, "e9");
  // A row with a hand-written element is not changed by any of this.
  assert.deepEqual(withTarget(plan({ target: { role: "link" } }), "name", "A").target, { role: "link", name: "A" });
});

test("the choice is made inside a row with several elements without touching the others", () => {
  const many = plan({ target: null, targets: [{ role: "link", name: "A", element: "e1" }, { role: "link", name: "B", element: "e2" }] });
  const next = withPicked(many, 1, element("e3", "C"));
  assert.deepEqual(next.targets, [{ role: "link", name: "A", element: "e1" }, { element: "e3", role: "link", name: "C", within: "contentinfo" }]);
  assert.equal(next.target, null);
});

test("an element taken from the map reads like any other in the sentence and in the gap check; an unnamed one is complete", () => {
  const picked = withPicked(plan({ target: null }), 0, element("e2", "GROUP"));
  assert.equal(targetPhrase(picked.target), 'the link "GROUP" in the footer');
  assert.equal(planSentence(picked), planSentence({ ...picked, target: { role: "link", name: "GROUP", within: "contentinfo" } }), "the same sentence as for a row typed by hand");
  assert.equal(planGap(picked), null);
  const unnamed = withPicked(plan({ target: null }), 0, element("e3", null));
  assert.equal(planGap(unnamed), null, "the map names it by its code");
  assert.equal(planGap(plan({ target: null })), "Say how to find the element on the page.");
});

test("an old checklist (no scan, no element code) gives the results it gave", () => {
  const old = row({ plan: plan({ target: { role: "link", name: "GROUP" } }), resolve: { desktop: { count: 1, tag: "a", name: "GROUP" }, mobile: { count: 0 } } });
  assert.deepEqual(attentionItems(old, old.plan).map((item) => item.kind), ["not_found"]);
  assert.deepEqual(attentionItems(old, old.plan, true).map((item) => item.kind), ["not_found"]);
  assert.equal(rowCrops(old), null);
});

test("the pictures of a row: one cell for each screen the check runs on, a note when a screen has none", () => {
  const both = rowCrops(row());
  assert.equal(both?.name, "GROUP");
  assert.deepEqual(both?.cells.map((cell) => [cell.view, cell.crop?.artifact_id, cell.note]), [["desktop", "crop-e2-x", null], ["mobile", "crop-e2-x", null]]);
  const oneScreen = rowCrops(row({ resolve: { desktop: scanned("e2"), mobile: { count: 0 } } }));
  assert.deepEqual(oneScreen?.cells.map((cell) => [cell.view, cell.note]), [["desktop", null], ["mobile", "not_on"]]);
  const noPicture = rowCrops(row({ resolve: { desktop: scanned("e2", { crop: null }), mobile: scanned("e2") } }));
  assert.equal(noPicture?.cells[0].note, "no_picture");
  // A kind that is checked on desktop only has one cell.
  const hover = rowCrops(row({ plan: plan({ check_kind: "cursor_on_hover" }), resolve: { desktop: scanned("e2"), mobile: { count: null, reason: "not_applicable" } } }));
  assert.deepEqual(hover?.cells.map((cell) => cell.view), ["desktop"]);
  // Multi-element rows show the first element's name role.
  const several = rowCrops(row({ plan: plan({ target: null, targets: [{ role: "button", name: "A", element: "e1" }, { role: "link", name: "B", element: "e2" }] }) }));
  assert.equal(several?.role, "button");
  // No picture at all for rows the scan did not match, rows that are not checks and rows not looked for.
  assert.equal(rowCrops(row({ resolve: null })), null);
  assert.equal(rowCrops(row({ plan: plan({ row_class: "manual", manual_reason: "visual", target: null }) })), null);
  assert.equal(rowCrops(row({ plan: null })), null);
});

test("the facts the scan saw are shown as text only, cut, and nothing that is not text", () => {
  assert.deepEqual(previewFacts({ cursor: "pointer", target: "_blank", href_host: "facebook.com", href_path: "/fanpage" }), [
    { label: "Pointer", value: "pointer" }, { label: "Opens in a new tab", value: "yes" }, { label: "Link to", value: "facebook.com/fanpage" },
  ]);
  assert.deepEqual(previewFacts({ target: "_self" }), [{ label: "Opens in a new tab", value: "no" }]);
  assert.deepEqual(previewFacts({ cursor: 5, target: null, href_host: {}, href_path: "" }), []);
  assert.deepEqual(previewFacts(null), []);
  assert.deepEqual(previewFacts(undefined), []);
  assert.equal(previewFacts({ href_path: `/${"a".repeat(300)}` })[0].value.length, 120);
});
