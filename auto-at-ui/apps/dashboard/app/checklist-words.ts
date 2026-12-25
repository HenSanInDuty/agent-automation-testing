import { findWords } from "./checklist-model.ts";
import type { ChecklistState, ResultStatus, RowClass, TargetRef, Viewport } from "./checklist-types.ts";

/*
 * Every word the checklist screens show, and the tables the rules of `checklist-review-model.ts` read. Nothing here
 * decides anything. `checklist-review-model.ts` re-exports all of it, so a screen imports from that one file.
 * Copy follows plan/20261201-2152-checklist-ux/spec.md sections 2 and 3.
 */

export type Tone = "success" | "danger" | "warning" | "muted" | "neutral";

/** "1 row" / "{n} rows". Every sentence with a count goes through `plural` (spec 4.4 Counts). */
export const plural = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;
export const rowsOf = (n: number): string => plural(n, "row", "rows");

export const humanize = (code: string): string => code.replaceAll("_", " ");
export const sentenceCase = (text: string): string => (text === "" ? text : text.charAt(0).toUpperCase() + text.slice(1));

// ---- Row classes -------------------------------------------------------------------------------------------------

export const rowClassLabels: Record<RowClass, string> = { check: "Automatic check", agent: "AI suggestion", manual: "By hand" };
export const rowClassHelp: Record<RowClass, string> = {
  check: "The platform opens the page and checks it on desktop and mobile. The result is Pass or Fail.",
  agent: "The AI agent tries the row on desktop and writes what it saw. Advice only; it never counts as a pass.",
  manual: "Left for a person. The filled file marks the row as \"Cần kiểm tay\".",
};

// ---- Check kinds and their settings -----------------------------------------------------------------------------

export const checkKinds = ["text_present", "viewport_visible", "link_target_blank", "cursor_on_hover", "style_on_hover", "attribute_literal", "seo_meta", "url_slug", "carousel_autoplay", "network_state", "request_ok", "image_loaded", "link_ok", "api_text_match"] as const;
export type CheckKind = (typeof checkKinds)[number];

/** `request` is the address of a data request the page made (a list when the page was scanned); `request_field` is a field name of the reply of the request chosen before it. */
export type KindField = { key: string; label: string; hint?: string; type: "text" | "number" | "yesno" | "choice" | "request" | "request_field"; required: boolean; choices?: readonly { value: string; label: string }[]; min?: number; max?: number };
export type KindSpec = { label: string; needsElement: boolean; desktopOnly: boolean; fields: readonly KindField[] };

/**
 * Mirror of the server: the keys and types of `PARAM_RULES` (packages/contracts/src/auto_at/contracts/checklist_analysis.py:82-97),
 * what the renderer needs to build a check (apps/control-plane/application/checklist_renderer.py:110-224) and the two
 * dynamic kinds (checklist_checks_dynamic.py:19, 57-63, 132-143). The slider interval is accepted up to 60000 by the
 * contract, but the renderer refuses anything above 15000, so the form says 15000.
 */
export const checkKindSpec: Record<CheckKind, KindSpec> = {
  text_present: { label: "Shows this text", needsElement: true, desktopOnly: false, fields: [
    { key: "text", label: "Text it must show", type: "text", required: false, hint: "Leave empty to check only that the element is visible." },
  ] },
  viewport_visible: { label: "Is visible on the page", needsElement: true, desktopOnly: false, fields: [] },
  link_target_blank: { label: "Link opens in a new tab", needsElement: true, desktopOnly: false, fields: [
    { key: "href_contains", label: "The link address must contain", type: "text", required: false, hint: "For example /lien-he. Leave empty to check only that it opens in a new tab." },
  ] },
  cursor_on_hover: { label: "Mouse pointer changes over it (desktop only)", needsElement: true, desktopOnly: true, fields: [
    { key: "cursor", label: "Pointer to expect", type: "text", required: false, hint: "Leave empty for the hand (pointer)." },
  ] },
  style_on_hover: { label: "Look changes under the mouse (desktop only)", needsElement: true, desktopOnly: true, fields: [] },
  attribute_literal: { label: "Has an exact technical value (for example an id)", needsElement: true, desktopOnly: false, fields: [
    { key: "attribute", label: "Attribute name", type: "text", required: true, hint: "For example id or href." },
    { key: "value", label: "Value it must have", type: "text", required: true },
  ] },
  seo_meta: { label: "Page title or search description is exactly this", needsElement: false, desktopOnly: false, fields: [
    { key: "meta", label: "Which text of the page", type: "choice", required: true, choices: [
      { value: "title", label: "Page title" },
      { value: "description", label: "Search description" },
      { value: "og:title", label: "Title when the page is shared (og:title)" },
      { value: "og:description", label: "Description when the page is shared (og:description)" },
    ] },
    { key: "value", label: "Exact text to expect", type: "text", required: true },
  ] },
  url_slug: { label: "Page address contains this", needsElement: false, desktopOnly: false, fields: [
    { key: "slug", label: "Part of the address that must be there", type: "text", required: true, hint: "For example /san-pham." },
  ] },
  carousel_autoplay: { label: "Slider moves to the next slide by itself", needsElement: true, desktopOnly: false, fields: [
    { key: "interval_ms", label: "Time between slides, in milliseconds", type: "number", required: true, min: 100, max: 15000, hint: "1000 is one second, so 3000 means 3 seconds. From 100 to 15000." },
    { key: "pause_on_hover", label: "Must it stop while the mouse is over it?", type: "yesno", required: false },
  ] },
  network_state: { label: "Shows the right message while loading, when empty or on error", needsElement: false, desktopOnly: false, fields: [
    { key: "url_pattern", label: "Which data request to delay or block", type: "request", required: false, hint: "Pick one of the requests the page made." },
    { key: "state", label: "Situation to show", type: "choice", required: true, choices: [
      { value: "loading", label: "Still loading" },
      { value: "empty", label: "No data" },
      { value: "error", label: "Error" },
    ] },
    { key: "expect_text", label: "Text the page must show then", type: "text", required: true },
  ] },
  // The four kinds of the page scan (contracts PARAM_RULES / REQUIRED_PARAMS / PAGE_LEVEL_KINDS / MULTI_TARGET_KINDS): none of them is desktop only.
  request_ok: { label: "No request fails when the page loads", needsElement: false, desktopOnly: false, fields: [
    { key: "url_pattern", label: "Only the requests whose address holds this", type: "request", required: false, hint: "Leave empty to watch every request the page makes." },
  ] },
  image_loaded: { label: "The image has loaded", needsElement: true, desktopOnly: false, fields: [] },
  link_ok: { label: "The link opens a page that works", needsElement: true, desktopOnly: false, fields: [] },
  api_text_match: { label: "The text matches the data from the server", needsElement: true, desktopOnly: false, fields: [
    { key: "url_pattern", label: "Which data request holds the text", type: "request", required: true, hint: "Pick one of the requests the page made." },
    { key: "field", label: "Which field of its reply", type: "request_field", required: true, hint: "Only the name of the field is shown, never its value." },
  ] },
};

/** The words of the data request lists in the settings of a check. */
export const requestWords = {
  /** Said of a network check on a checklist without a page map: the list exists only after a search. */
  afterFind: "The list appears after the elements were looked for.",
  groupOk: "Answered normally",
  groupError: "Answered with an error",
  chooseRequestFirst: "Choose the data request first",
  noFields: "No field names were read for this request. Type the name of the field, for example items[].title.",
  pickFirstHint: "The fields come from the request chosen above.",
  /** Page text in the label of an option is cut so a long address never breaks the sheet; `title` keeps the whole label. */
  optionMax: 90,
};

/** "Url slug" style fallbacks are never shown: an unknown code becomes its words. */
export const kindLabel = (kind: string | null | undefined): string => {
  if (!kind) return "";
  return (checkKinds as readonly string[]).includes(kind) ? checkKindSpec[kind as CheckKind].label : humanize(kind);
};

// ---- Reasons for "By hand" --------------------------------------------------------------------------------------

/** The reasons a person may give; the platform's own demotion reasons are shown but not offered. */
export const manualReasons = ["design_comparison", "needs_account", "not_observable", "no_question", "other"] as const;

/** The reason of a row that has nothing to check (a heading, a note, an empty row). It is not work for a person, so it is counted apart from the by-hand rows. */
export const noQuestionReason = "no_question";

/** The kinds that may name several elements in one row, and how many (mirror of `MULTI_TARGET_KINDS` and `MAX_TARGETS`, contracts checklist_analysis.py). */
export const multiTargetKinds: readonly string[] = ["viewport_visible", "link_target_blank", "cursor_on_hover", "style_on_hover", "image_loaded"];
export const maxTargets = 8;

export const manualReasonLabels: Record<string, string> = {
  design_comparison: "it has to be compared with the design",
  needs_account: "it needs signing in",
  not_observable: "a script cannot see this on the page",
  no_question: "there is nothing to check in it (a heading, a note or an empty row)",
  other: "there is no automatic way to check it",
  analysis_failed: "Claude could not plan this row",
  low_confidence: "Claude was not sure how to check it",
  agent_task_mutating: "its task can be read as asking the AI agent to do more than look (send, sign in, sign up, register, pay, delete or download); the agent may only look and read",
  literal_id_not_in_source: "the id is not written in this row of your file",
  params_not_allowed: "Claude proposed a setting this check cannot use",
  target_missing: "Claude did not say which element to look at",
};
export const manualReasonText = (code: string | null | undefined): string => (code ? manualReasonLabels[code] ?? humanize(code) : "");

/** Short forms for the sentence that explains why so many rows are by hand (spec 3.5). */
export const manualReasonShort: Record<string, string> = {
  design_comparison: "to compare with the design",
  needs_account: "that need signing in",
  not_observable: "a script cannot see",
  no_question: "with nothing to check",
  other: "with no automatic way to check",
  analysis_failed: "Claude could not plan",
  low_confidence: "where Claude was not sure",
  agent_task_mutating: "where the AI task could ask for more than looking",
  literal_id_not_in_source: "with an id that is not in the file",
  params_not_allowed: "with a setting the check cannot use",
  target_missing: "with no element named",
};

export const manualReasonOptions: readonly { value: string; label: string }[] = [
  { value: "design_comparison", label: "It has to be compared with the design" },
  { value: "needs_account", label: "It needs signing in" },
  { value: "not_observable", label: "A script cannot see this on the page" },
  { value: "no_question", label: "There is nothing to check (heading, note, empty row)" },
  { value: "other", label: "Another reason" },
];

// ---- How to find the element ------------------------------------------------------------------------------------

export const targetWays = ["role_name", "text", "alt", "label", "literal_id"] as const;
export type TargetWay = (typeof targetWays)[number];
export const targetWayLabels: Record<TargetWay, string> = {
  role_name: "Its kind and the words on it",
  text: "The exact text it shows",
  alt: "The description of an image (alt text)",
  label: "The label of a form field",
  literal_id: "An id written in this row of your file",
};
export const targetFieldLabels: Record<keyof TargetRef, string> = { role: "Kind of element", name: "Words on it", text: "Text", alt: "Image description", label: "Label of the field", literal_id: "Id", within: "Part of the page", element: "Element on the page" };
export const targetFieldHints: Partial<Record<keyof TargetRef, string>> = {
  name: "Exactly as shown on the page.",
  text: "The whole text of the element, exactly as shown.",
  label: "The words next to the box, for example Email.",
  literal_id: "Only an id that is written in this row of your spreadsheet can be used.",
  within: "Choose a part when the page shows the same words twice, for example a link in the main content and again in a floating bar.",
};
/** The parts of a page a target can be narrowed to (contracts `Within`, D21). The empty value means no part: the whole page. */
export const withinChoices: readonly { value: string; label: string }[] = [
  { value: "", label: "Anywhere on the page" }, { value: "banner", label: "Header at the top of the page" }, { value: "navigation", label: "Navigation menu" }, { value: "main", label: "Main content" },
  { value: "complementary", label: "Side panel" }, { value: "contentinfo", label: "Footer" }, { value: "outside", label: "Outside all of these (floating bar, pop-up)" },
];
/** How a part of the page is said after the element in a sentence. */
export const withinWords: Record<string, string> = {
  banner: "in the header at the top of the page", navigation: "in the navigation menu", main: "in the main content", complementary: "in the side panel", contentinfo: "in the footer",
  outside: "outside the header, menu, main content, side panel and footer",
};
export const roleChoices: readonly { value: string; label: string }[] = [
  { value: "link", label: "Link" }, { value: "button", label: "Button" }, { value: "img", label: "Image" }, { value: "heading", label: "Heading" },
  { value: "textbox", label: "Text box" }, { value: "checkbox", label: "Checkbox" }, { value: "tab", label: "Tab" }, { value: "menuitem", label: "Menu item" },
  { value: "other", label: "Other" },
];

/** How an element is called in a sentence: the `{link, button, ...}` list of spec 2.5. */
export const roleWords: Record<string, string> = { link: "link", button: "button", img: "image", heading: "heading", textbox: "text box", checkbox: "checkbox", tab: "tab", menuitem: "menu item" };

/** Words for the tag of a found element (spec 3.6): a link, button button, img image, h1 to h6 heading, input and textarea text box, select drop-down list, anything else element. */
export function tagWord(tag: string | null | undefined): string {
  const name = (tag ?? "").toLowerCase();
  if (name === "a") return "link";
  if (name === "button") return "button";
  if (name === "img") return "image";
  if (/^h[1-6]$/.test(name)) return "heading";
  if (name === "input" || name === "textarea") return "text box";
  if (name === "select") return "drop-down list";
  return "element";
}

/** The example every explanation of rule 2 gives. */
export const mutatingFixExample = 'Check that the "Đăng Ký" button is shown.';

// ---- Words the AI agent may not act on --------------------------------------------------------------------------

/*
 * Rule 2 (decision D17): the task of an AI-agent row is refused when it CAN BE READ as asking for more than looking, not when a
 * name contains a word. The lists and the examples live in packages/contracts/fixtures/checklist-agent-task-rule.json, which the
 * server and these screens both read in their tests; the lists below must equal it.
 */
export const mutatingHardTerms: readonly string[] = ["password="];
export const mutatingSubstringWords: readonly string[] = ["gửi", "đăng ký", "đăng kí", "đăng nhập", "nạp", "thanh toán", "xoá", "xóa", "đặt hàng", "tải", "submit", "register", "login", "pay", "delete", "download", "send"];
export const mutatingWholeWords: readonly string[] = ["log in", "sign in", "sign up", "check out", "checkout"];
export const interactionTerms: readonly string[] = ["click", "press", "tap", "type", "fill", "enter", "input", "select", "choose", "tick", "toggle", "upload", "drag", "nhấn", "bấm", "nhấp", "nhập", "điền", "gõ", "chọn", "tích", "kéo", "with", "work", "works", "working", "flow", "process", "successfully", "create", "creates", "với", "chức năng", "hoạt động", "thành công", "luồng", "quy trình"];
export const observationStarters: readonly string[] = ["hover", "look", "check", "verify", "read", "count", "scroll", "observe", "see", "compare", "inspect", "find", "note", "report", "view", "di chuột", "rê chuột", "kiểm tra", "xem", "đọc", "đếm", "cuộn", "quan sát"];
export const leadWords: readonly string[] = ["to", "can", "could", "and", "then", "or", "try", "please", "will", "must", "should", "để", "có thể", "rồi", "và", "hãy", "thử", "sẽ", "phải", "also", "finally", "now", "otherwise", "after", "before", "while", "by", "using", "via", "when", "if", "you", "after that", "khi", "sau khi", "trước khi", "bằng cách", "sau đó", "nếu"];
/** Every keyword in the fixture's order: hard terms, substring keywords, whole-word keywords. */
export const mutatingWords: readonly string[] = [...mutatingHardTerms, ...mutatingSubstringWords, ...mutatingWholeWords];

/** One explicit whitespace set, the same as the server's (JS trim() and Python strip() disagree on U+0085, U+001C to U+001F and U+FEFF). */
const whitespaceChars = /[\t\n\v\f\r\u001c-\u001f \u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]/gu;
/** NFKC, no format characters (zero-width, soft hyphen, BOM ...), plain spaces, lower case: the same fold as the server. */
const foldTask = (text: string): string => text.normalize("NFKC").replace(/\p{Cf}/gu, "").replace(whitespaceChars, " ").toLowerCase();
const isWordChar = (ch: string | undefined): boolean => ch !== undefined && /[\p{L}\p{N}]/u.test(ch);
/** The code point that ends at `end` (not a lone half of a surrogate pair), as the server indexes by code point. */
function charBefore(text: string, end: number): string | undefined {
  if (end <= 0) return undefined;
  const low = text.charCodeAt(end - 1);
  if (end >= 2 && low >= 0xdc00 && low <= 0xdfff) {
    const high = text.charCodeAt(end - 2);
    if (high >= 0xd800 && high <= 0xdbff) return text.slice(end - 2, end);
  }
  return text[end - 1];
}
/** The code point that starts at `at`. */
const charAt = (text: string, at: number): string | undefined => (at >= text.length ? undefined : String.fromCodePoint(text.codePointAt(at) ?? 0));
const quotePairs: readonly (readonly [string, string])[] = [['"', '"'], ["“", "”"], ["«", "»"]];
const nameMaxChars = 40;
const nameMaxWords = 5;

const endsWithWord = (before: string, term: string): boolean => before.endsWith(term) && !(before.length > term.length && isWordChar(charBefore(before, before.length - term.length)));
/** What precedes a word reads as "now do": nothing, . ; , : or a lead word. */
function startsAnAction(before: string): boolean {
  const trimmed = before.replace(/ +$/, "");
  return trimmed === "" || ".;,:".includes(trimmed[trimmed.length - 1]) || leadWords.some((lead) => endsWithWord(trimmed, foldTask(lead)));
}
/** After these a quoted span is still read as one more name in a list ("Tải game" and "Đăng Ký"). */
const listLeads: ReadonlySet<string> = new Set(["and", "or", "và"]);
/** A quoted span stands where an instruction stands: text start, . ; or a lead word. */
function quoteStartsAnAction(before: string): boolean {
  const trimmed = before.replace(/ +$/, "");
  return trimmed === "" || ".;".includes(trimmed[trimmed.length - 1]) || leadWords.some((lead) => !listLeads.has(lead) && endsWithWord(trimmed, foldTask(lead)));
}
/** A quoted span is a control's name: short, and not where an instruction would stand. */
function isName(inner: string, before: string): boolean {
  if (Array.from(inner).length > nameMaxChars || inner.split(" ").filter((word) => word !== "").length > nameMaxWords) return false;
  if (quoteStartsAnAction(before)) return false;
  const trimmed = before.replace(/ +$/, "");
  return !interactionTerms.some((term) => endsWithWord(trimmed, foldTask(term)));
}

/** The folded task with each quoted name replaced by one space; an opening mark with no closing mark removes nothing. A span too long to be a name, or standing where an instruction stands, keeps its words (the marks become spaces). */
function withoutQuoted(text: string): string {
  let out = "";
  let i = 0;
  while (i < text.length) {
    const pair = quotePairs.find(([open]) => text[i] === open);
    if (pair) {
      const end = text.indexOf(pair[1], i + 1);
      if (end !== -1) { out += isName(text.slice(i + 1, end), out) ? " " : ` ${text.slice(i + 1, end)} `; i = end + 1; continue; }
    }
    out += text[i];
    i += 1;
  }
  return out;
}

function occurrences(text: string, word: string, whole: boolean): number[] {
  const found: number[] = [];
  let from = 0;
  for (;;) {
    const at = text.indexOf(word, from);
    if (at === -1) break;
    if (!whole || (!isWordChar(charBefore(text, at)) && !isWordChar(charAt(text, at + word.length)))) found.push(at);
    from = at + 1;
  }
  return found;
}

const keywordList: readonly { word: string; whole: boolean }[] = [
  ...mutatingSubstringWords.map((word) => ({ word: foldTask(word), whole: false })),
  ...mutatingWholeWords.map((word) => ({ word: foldTask(word), whole: true })),
];

/** The text (already folded, quoted names removed) starts with an observation starter as a whole word. */
function startsWithObservation(text: string): boolean {
  const trimmed = text.replace(/^ +| +$/g, "");
  return observationStarters.some((starter) => { const f = foldTask(starter); return trimmed.startsWith(f) && !isWordChar(charAt(trimmed, f.length)); });
}

/** Does the task start with a looking verb (outside quoted names)? Used to tell the person which part of the rule refused it. */
export const taskStartsWithLookingVerb = (task: string | null | undefined): boolean => startsWithObservation(withoutQuoted(foldTask(task ?? "")));

/**
 * What to do about a task that rule 2 refused because of `word`: the advice depends on the cause. A hard term is never allowed, quotes
 * included; a task that already starts with a looking verb is refused because the word reads as something to do.
 */
export function mutatingAdvice(task: string | null | undefined, word: string): string {
  if (mutatingHardTerms.includes(word)) return `"${word}" is never allowed in a task, not even inside double quotes. Take it out of the task, or keep this row By hand.`;
  if (taskStartsWithLookingVerb(task)) return `The task already starts with a looking verb, so the word is read as something to do: it follows "and", a comma or a word such as "then", or the task also asks to press or type. If the word is the name of a button or link, write the name in double quotes, for example: ${mutatingFixExample} Or keep this row By hand.`;
  return `Start the task with a looking verb such as Check, and if the word is the name of a button or link, write the name in double quotes, for example: ${mutatingFixExample} Or keep this row By hand.`;
}

/**
 * The word that makes the server refuse this AI-agent task (rule 2), or null. A hard term is refused anywhere. A keyword outside
 * quoted names is refused unless the task only looks: it starts with an observation starter, has no interaction term, and no keyword
 * is used as an action (first in the text, after . ; , : or after a lead word).
 */
export function mutatingWordIn(task: string | null | undefined): string | null {
  const full = foldTask(task ?? "");
  for (const hard of mutatingHardTerms) if (full.includes(foldTask(hard))) return hard;
  const text = withoutQuoted(full);
  const hits = keywordList.map(({ word, whole }) => ({ word, at: occurrences(text, word, whole) })).filter((hit) => hit.at.length > 0);
  if (hits.length === 0) return null;
  const blank = text.split("");
  for (const hit of hits) for (const at of hit.at) for (let i = at; i < at + hit.word.length; i += 1) blank[i] = " ";
  const blanked = blank.join("");
  const interacts = interactionTerms.some((term) => occurrences(blanked, foldTask(term), true).length > 0);
  if (interacts || !startsWithObservation(text)) return hits[0].word;
  for (const hit of hits) for (const at of hit.at) if (startsAnAction(text.slice(0, at))) return hit.word;
  return null;
}

// ---- States and the journey --------------------------------------------------------------------------------------

/** Sentences that name the approver, each in its two forms (D16): a second person is needed, or whoever may approve can. */
export const approverWords = {
  journeyCaption: (secondPerson: boolean): string => (secondPerson ? "A second person" : "You or a reviewer"),
  resolvedNext: (secondPerson: boolean): string => (secondPerson ? "A second person approves" : "Approve the plan"),
  resultsEmpty: (secondPerson: boolean): string => (secondPerson ? "Results appear here after a second person approves the plan and the checks run." : "Results appear here after the plan is approved and the checks run."),
  approvedAgain: (secondPerson: boolean): string => (secondPerson ? "a second person must approve again" : "the plan must be approved again"),
};

export const stateWords: Record<ChecklistState, { label: string; tone: Tone; live: boolean; step: number; next: string }> = {
  parsed: { label: "Not planned yet", tone: "neutral", live: false, step: 2, next: "Plan the checks with Claude" },
  analyzing: { label: "Claude is planning", tone: "warning", live: true, step: 2, next: "Wait: Claude is planning" },
  analyzed: { label: "Plan ready to review", tone: "neutral", live: false, step: 3, next: "Open it to review the plan" },
  resolved: { label: "Waiting for approval", tone: "neutral", live: false, step: 4, next: approverWords.resolvedNext(true) },
  approved: { label: "Approved, ready to run", tone: "success", live: false, step: 5, next: "Run the checks" },
  running: { label: "Checks running", tone: "warning", live: true, step: 5, next: "Open it to see progress and results" },
  done: { label: "Finished", tone: "success", live: false, step: 6, next: "Download the filled file" },
};
export const lookingWords = { label: "Looking on the page", tone: "warning" as Tone };

export const journeySteps = [
  { key: "upload", title: "Upload", caption: "Your file" },
  { key: "plan", title: "Plan", caption: "Claude proposes" },
  { key: "review", title: "Review", caption: "You check the plan" },
  { key: "approve", title: "Approve", caption: approverWords.journeyCaption(true) },
  { key: "run", title: "Run", caption: "Automatic" },
  { key: "results", title: "Results", caption: "Download the file" },
] as const;

// ---- Why Claude cannot plan --------------------------------------------------------------------------------------

/** The six codes of spec 3.4 (also the refusals of 3.13). `fix` says where the cure is. */
export const blockers: Record<string, { text: string; fix: "settings" | "platform" }> = {
  vision_policy_disabled: { text: "The AI features are switched off for your organisation. A Tenant admin can switch them on in Agent workspace > Vision Agent > Vision settings.", fix: "settings" },
  provider_not_claude_cli: { text: "Your organisation is set to use another AI than Claude. A Tenant admin can choose Claude in Agent workspace > Vision Agent > Vision settings.", fix: "settings" },
  dom_transfer_not_accepted: { text: "Nobody has allowed sending text to Claude for your organisation yet. A Tenant admin can allow it in Agent workspace > Vision Agent > Vision settings.", fix: "settings" },
  bridge_offline: { text: "Claude is not connected right now. Ask the person who runs this platform to start the Claude connection, then press Check again.", fix: "platform" },
  bridge_disabled: { text: "Claude is not set up on this server. Ask the person who runs this platform.", fix: "platform" },
  bridge_tenant_mismatch: { text: "Claude is not available for your organisation. Ask the person who runs this platform.", fix: "platform" },
};

const notConnected = "Claude was not connected. Ask the person who runs this platform to check the Claude connection, then try again.";
const busy = "Claude was busy or took too long. Wait a few minutes, then try again.";
const unusable = "Claude gave an answer that could not be used. Try again. If it happens twice, tell an administrator.";
const revoked = "The permission to send text to Claude was switched off while Claude was working. A Tenant admin has to allow it again in Agent workspace > Vision Agent > Vision settings.";
const failureText: Record<string, string> = {
  ...Object.fromEntries(["bridge_offline", "bridge_login_required", "bridge_cli_unsupported", "bridge_interrupted", "bridge_io_error", "bridge_disabled", "bridge_tenant_mismatch", "analysis_unavailable"].map((code) => [code, notConnected])),
  bridge_model_unavailable: "The Claude model is not available for the account this platform uses. Ask the person who runs this platform to check the Claude sign-in, then try again.",
  ...Object.fromEntries(["bridge_queue_full", "bridge_deadline_exceeded", "bridge_provider_unavailable", "bridge_cancelled"].map((code) => [code, busy])),
  ...Object.fromEntries(["bridge_malformed_output", "bridge_output_limit", "analysis_error", "analysis_incomplete"].map((code) => [code, unusable])),
  ...Object.fromEntries(["bridge_policy_revoked", "vision_policy_disabled", "provider_not_claude_cli", "dom_transfer_not_accepted"].map((code) => [code, revoked])),
};
/** Why planning failed (`failure_reason`), in words (spec 2.11). */
export const analysisFailureText = (code: string): string => failureText[code] ?? `Claude could not finish. Try again. If it keeps failing, give this code to an administrator: ${code}`;

// ---- Results -----------------------------------------------------------------------------------------------------

export const resultStatusWords: Record<ResultStatus, { label: string; hint: string; tone: Tone }> = {
  pass: { label: "Pass", hint: "The check ran and found what the plan says to look for.", tone: "success" },
  fail: { label: "Fail", hint: "The check ran and did not find what the plan says to look for.", tone: "danger" },
  error: { label: "Could not check", hint: "The check did not finish, so there is no pass or fail.", tone: "warning" },
  na: { label: "Does not apply", hint: "This check does not apply to this screen size.", tone: "muted" },
  manual: { label: "By hand", hint: "A person has to check this row.", tone: "neutral" },
  not_run: { label: "Not run yet", hint: "This result is not there yet.", tone: "muted" },
  agent_advisory: { label: "AI suggestion", hint: "What the AI agent saw. Advice only; it is not a pass or a fail.", tone: "neutral" },
};

const screenName = (screen: Viewport): string => (screen === "desktop" ? "desktop" : "mobile");
const screenSize = (screen: Viewport): string => (screen === "desktop" ? "desktop (1280x720)" : "mobile (390x844)");

// ---- Word tables of the screens (spec 4.4) --------------------------------------------------------------------

export const pageWords = {
  eyebrow: "Checklist",
  description: (filename: string | null | undefined, rows: number, url: string): string => `${filename ? `${filename} · ` : ""}${rowsOf(rows)} · Page to check: ${url}`,
  planTab: (n: number): string => `Plan (${n})`,
  resultsTab: "Results",
  tabsLabel: "Checklist views",
  journeyLabel: "Checklist steps",
  cardLabel: "Next step",
  stepOf: (n: number, title: string): string => `Step ${n} of 6: ${title}`,
  reload: "Reload",
  openVisionSettings: "Open Vision settings",
  visionSettingsHref: "/agent?settings=vision",
  openProjectSettings: "Open project settings",
  projectSettingsHref: "/agent?settings=project",
  loadingTitle: "Checklist",
  loadingDescription: "Loading the checklist.",
  loading: "Loading checklist",
  unavailableDescription: "This checklist could not be shown.",
  back: "Back to checklists",
  unavailable: "Checklist unavailable",
  unavailableText: "Reload the page to try again.",
};

const listOfPages = (pages: string[]): string => (pages.length <= 6 ? pages.join(", ") : `${pages.slice(0, 6).join(", ")} and ${pages.length - 6} more`);

export const planWords = {
  overviewTitle: "What Claude planned",
  overviewLabel: "What Claude planned",
  overviewHint: (n: number): string => `${rowsOf(n)} from your file. Press a number to see only those rows.`,
  cards: {
    check: { label: "Automatic check", caption: "Checked by the platform on desktop and on mobile." },
    agent: { label: "AI suggestion", caption: "Advice only. Never counts as a pass." },
    manual: { label: "By hand", caption: "Left for a person. Written as \"Cần kiểm tay\" in your file." },
    attention: { label: "Needs a look", caption: "" },
  } as Record<"check" | "agent" | "manual" | "attention", { label: string; caption: string }>,
  attentionCaption: (fix: number, look: number): string => {
    if (fix > 0 && look > 0) return `${fix} must be fixed before they can be checked. ${look} are optional: Claude was not sure, or left them for you.`;
    if (fix > 0) return `${fix} must be fixed before they can be checked.`;
    if (look > 0) return "Optional: Claude was not sure, or left them for you. You can leave them as they are.";
    return "Nothing needs a look.";
  },
  cardName: (label: string, n: number): string => `${label}: ${rowsOf(n)}`,
  unplanned: (n: number): string => (n === 1 ? "1 row could not be planned by Claude and was set to By hand. Open the row to choose yourself how it is checked." : `${n} rows could not be planned by Claude and were set to By hand. Open a row to choose yourself how it is checked.`),
  /** Rows with nothing to check are not by-hand work: they are told apart from the by-hand rows. */
  noQuestionNote: (n: number): string => (n === 1 ? "1 row has nothing to check (a heading, a note or an empty row). It is not one of the rows left for a person." : `${n} rows have nothing to check (headings, notes or empty rows). They are not among the rows left for a person.`),
  noQuestionCaption: (n: number): string => (n === 1 ? "1 more row has nothing to check." : `${n} more rows have nothing to check.`),
  noQuestionSentence: "Nothing to check in this row (a heading, a note or an empty row). It is not one of the rows left for a person.",
  byHandNote: (manual: number, allReasons: Record<string, number>, mayEdit: boolean = true): string => {
    const byReason = Object.fromEntries(Object.entries(allReasons).filter(([code]) => code !== noQuestionReason));
    const parts = Object.entries(byReason).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]).map(([code, n]) => `${n} ${manualReasonShort[code] ?? humanize(code)}`).join(", ");
    return manual === 1
      ? `1 row is left for a person, because a script cannot judge it: ${parts}. You do not need to do anything with it here. In the file you download it is marked "Cần kiểm tay", so you know which row to check yourself.${mayEdit ? " If you think the row can be checked automatically, open it and change how it is checked." : ""}`
      : `${manual} rows are left for a person, because a script cannot judge them: ${parts}. You do not need to do anything with them here. In the file you download they are marked "Cần kiểm tay", so you know which rows to check yourself.${mayEdit ? " If you think a row can be checked automatically, open it and change how it is checked." : ""}`;
  },
  pagesNote: (pages: string[], url: string, mayEdit: boolean = true): string => `Your file names ${pages.length} pages (${listOfPages(pages)}). Automatic checks and AI suggestions all run on ${url}. Rows about another page will not be found there: ${mayEdit ? "set them By hand, or make one file for each page and upload it with that page's address." : "ask the author to set them By hand, or to upload one file for each page with that page's address."}`,
  unlock: "Edit the plan",
  rowsTitle: "Rows",
  rowsHint: (state: ChecklistState): string => {
    if (state === "analyzed") return "How each row will be checked. Change the way in the list, or open a row to see and change the details. Rows that need a fix come first.";
    if (state === "resolved") return "What was found on the page is shown for each automatic check. Rows that need a fix come first.";
    if (state === "approved" || state === "done") return "The approved plan.";
    if (state === "running") return "The plan that is running. Rows cannot be changed now.";
    return "";
  },
  filterGroup: "Filter rows",
  why: "Why by hand",
  anyReason: "Any reason",
  search: "Search rows",
  searchPlaceholder: "Row number, item or words",
  how: "How it is checked",
  anyWay: "Any way",
  page: "Page",
  allPages: "All pages",
  area: "Area",
  allAreas: "All areas",
  attention: "Needs a look",
  order: "Order",
  orderAttention: "Needs a look first",
  orderFile: "As in the file",
  clear: "Clear filters",
  /** The one count string without a singular form: the specs match /^Showing \d+ of \d+ rows$/. */
  shown: (x: number, y: number): string => `Showing ${x} of ${y} rows`,
  selectAll: (n: number): string => `Select all ${rowsOf(n)} shown`,
  bulkHint: "Tick rows to change several at once.",
  selected: (n: number): string => `${rowsOf(n)} selected`,
  changeTo: "Change to",
  reason: "Reason",
  apply: (n: number): string => `Apply to ${rowsOf(n)}`,
  undo: "Undo changes in these rows",
  clearSelection: "Clear selection",
  bulkAgentHint: "The task is filled in from the What to check text of each row. You can change it in the row. Advice only; it never counts as a pass.",
  bulkCheckHint: "To make a row an automatic check, open the row: it needs its own element.",
  bulkSkipped: (rowNos: number[]): string => (rowNos.length === 1
    ? `1 row was left as it is: row ${rowNos[0]}. Its task can be read as asking the AI agent to do more than look (send, sign in, sign up, register, pay, delete or download). Keep it By hand, or open the row and reword its task.`
    : `${rowNos.length} rows were left as they are: rows ${rowNos.join(", ")}. Their tasks can be read as asking the AI agent to do more than look (send, sign in, sign up, register, pay, delete or download). Keep them By hand, or open a row and reword its task.`),
  caption: "Rows of the checklist and how each will be checked",
  columns: { select: "Select", row: "Row", item: "Item", content: "What to check", how: "How it is checked", onPage: "On the page", details: "Details" },
  selectRow: (n: number): string => `Select row ${n}`,
  howRow: (n: number): string => `How row ${n} is checked`,
  open: "Open",
  openRow: (n: number): string => `Open row ${n}`,
  notSaved: "Not saved",
  notPlanned: "Not planned yet",
  noItem: "(no item)",
  emptyTitle: "No rows match",
  emptyText: "Change or clear the filters to see rows again.",
  previewTitle: "Rows read from your file",
  previewLabel: "Rows read from your file",
  previewHint: (state: ChecklistState, n: number): string => (state === "analyzing"
    ? `${rowsOf(n)}. ${n === 1 ? "Claude is working on it" : "Claude is working on them"}. The plan appears here when it is ready.`
    : `${rowsOf(n)}. This is the text Claude will read to plan the checks. Nothing is planned yet.`),
  previewColumns: { row: "Row", place: "Page / Area", item: "Item", content: "What to check", label: "Text on the page" },
  showAll: (n: number): string => `Show all ${rowsOf(n)}`,
  showFewer: "Show fewer",
};

export const sheetWords = {
  title: (n: number): string => `Row ${n}`,
  /** The page and area come first on the screen: "{page} / {area} · " and then this. */
  position: (i: number, x: number): string => `${i} of ${x} in this list`,
  fromFile: "From your file",
  item: "Item",
  content: "What to check",
  label: "Text on the page",
  source: (row: { plan_source: string | null }, plan: { confidence: number; manual_reason?: string | null } | null): string => {
    if (!plan) return "Not planned yet";
    if (row.plan_source === "human") return "Changed by a person";
    if (plan.manual_reason === "analysis_failed") return "Claude could not plan this row";
    return `Proposed by Claude (${Math.round(plan.confidence * 100)}% sure)`;
  },
  found: "What we found on the page",
  notLooked: "We have not looked on the page yet.",
  technical: "Technical details",
  tag: "Tag",
  html: "HTML",
  foundStale: "This shows what was found before your change. Save, then find the elements again.",
  how: "How this row is checked",
  classLabel: "How is this row checked?",
  kindLabel: "What must be true?",
  kindPlaceholder: "Choose...",
  findLegend: "How do we find it on the page?",
  findHelp: "Choose one way. The words must match the page exactly, including capital letters and accents.",
  findBy: "Find it by",
  findByPlaceholder: "Choose how to find it",
  otherKind: "Other kind",
  otherKindHint: "A technical role name such as combobox or radio. Ask a developer if you are not sure.",
  use: (text: string): string => `Use "${text}"`,
  lookFor: (phrase: string | null): string => `We will look for: ${phrase ?? "(nothing described yet)"}`,
  unusedWays: (labels: string[]): string => `Other descriptions are also stored (${labels.join(", ")}). Only the first one is used.`,
  removeUnused: "Remove the unused ones",
  pageLevel: "This check looks at the whole page, so there is no element to find.",
  /** Several elements in one row (only the kinds in `multiTargetKinds`). */
  elementsLegend: "Which elements?",
  elementsHelp: (max: number): string => `This row can name up to ${max} elements. It passes only when every one of them passes.`,
  elementTitle: (n: number, total: number): string => `Element ${n} of ${total}`,
  addElement: "Add another element",
  addElementName: (n: number): string => `Add another element to row ${n}`,
  removeElement: (n: number): string => `Remove element ${n}`,
  removeElementName: (n: number, row: number): string => `Remove element ${n} of row ${row}`,
  elementsAtMost: (max: number): string => `At most ${max} elements.`,
  keepFirstOnly: "Keep only the first element",
  elementFindBy: (n: number): string => `Find element ${n} by`,
  elementControl: (label: string, n: number, row: number): string => `${label}, element ${n}, row ${row}`,
  settingsLegend: "Settings for this check",
  notSet: "Not set",
  yes: "Yes",
  no: "No",
  noSettings: "This check needs no settings.",
  taskLabel: "What should the AI agent try?",
  taskHint: "One or two sentences. Anything that sends a form, signs in, pays, deletes or downloads has to stay By hand. The agent looks and clicks; only on a project marked as a test environment its owner controls may it also fill in and send forms.",
  reasonLabel: "Why is this checked by hand?",
  unsaved: "Not saved yet.",
  saveAll: (n: number): string => `Save all changes (${n})`,
  prev: "Previous",
  next: "Next",
  prevName: "Previous row",
  nextName: "Next row",
  control: (label: string, n: number): string => `${label}, row ${n}`,
  desktop: "Desktop",
  mobile: "Mobile",
};

/** "What we found on the page" for a row with several elements: one line for each. */
export const partsWords = {
  heading: "Each element",
  line: (n: number, phrase: string, said: string): string => `${n}. ${phrase}: ${said}`,
  elementFallback: (n: number): string => `Element ${n}`,
  /** `name` is page text, already cut by the caller. */
  found: (tag: string | null | undefined, name: string | null | undefined): string => (name ? `found 1 ${tagWord(tag)}: "${name}"` : `found 1 ${tagWord(tag)}`),
  none: "nothing on the page matches",
  several: (n: number): string => `${n} elements match, so it cannot tell which one you mean`,
  unread: "the page could not be read",
  summaryAll: (n: number): string => `all ${n} elements were found, one match each.`,
  summaryBad: (bad: number, n: number): string => `${bad} of ${n} elements were not found, or were found more than once. See each element below.`,
  problemMark: "Needs a fix",
  okMark: "Found",
};

export const barWords = {
  region: "Unsaved changes",
  count: (n: number): string => (n === 1 ? "1 unsaved change" : `${n} unsaved changes`),
  becomesAuthor: "If you save, you become an author of this plan and can no longer approve it.",
  gap: (n: number, text: string): string => `Row ${n}: ${text}`,
  fix: (n: number): string => `Fix row ${n}`,
  discard: "Discard changes",
  save: (n: number): string => `Save changes (${n})`,
  discardTitle: "Discard your changes?",
  discardText: (n: number): string => (n === 1 ? "1 row goes back to how it was saved." : `${n} rows go back to how they were saved.`),
  discardConfirm: "Discard changes",
  leaveTitle: "Leave without saving?",
  leaveText: (n: number): string => `${n === 1 ? "1 row goes" : `${n} rows go`} back to how ${n === 1 ? "it was" : "they were"} saved.`,
  leaveConfirm: "Leave without saving",
};

export const planDialogWords = {
  title: "Send your checklist text to Claude?",
  text: (rows: number, model: string, minutes: string, secondPerson: boolean): string => `To plan the checks, the text of ${rowsOf(rows)} is sent to Claude (${model}), an AI model by Anthropic. Sent: the Page, Area, Item, What to check and Text on the page columns. Not sent: other columns, the result columns, the file name and the page address. Planning takes ${minutes}. ${findWords.beforeApproval(secondPerson)}`,
  becomesAuthor: "If you start planning, you become an author of this plan and can no longer approve it.",
  confirm: "Send and plan the checks",
  cancel: "Cancel",
};

/** "Plan again with Claude": the secondary action of the plan tab, and the dialog it reuses (`planDialogWords`). */
export const replanWords = {
  button: "Plan again with Claude",
  /** Why the button is off: the answer to the question "why can I not press it". */
  lockedUnsaved: "Save or discard your unsaved changes first. Claude plans again from the saved rows.",
  lockedLooking: "Wait until the page has been read, then plan again.",
  title: "Plan again with Claude?",
  /** How many rows go to Claude and how many stay as a person left them (counted from the rows on this page). */
  counts: (send: number, keep: number): string => `${rowsOf(send)} will be sent to Claude. ${keep === 0 ? "No row was changed by a person." : `${rowsOf(keep)} you changed ${keep === 1 ? "is" : "are"} kept.`}`,
  explain: [
    "Rows you changed yourself are kept exactly as they are.",
    "Rows Claude proposed before are proposed again, and the new proposal replaces the old one.",
    "After that the elements must be found on the page again and the plan must be reviewed and approved again.",
    "Results that were already produced are not deleted.",
  ],
  confirm: "Send and plan again",
  /** Planning again stopped part-way (`GET /analysis`: failed, replan, the checklist back in Analysed). */
  failedTitle: "Planning again stopped part-way",
  /** `reasonText` is null when the server gave no reason (for example after an edit made following the failure): a general sentence, never a blank or "null". */
  failedText: (reasonText: string | null): string => `${reasonText ?? "Claude could not finish."} Your earlier plan is still here and can be used. Rows Claude had already planned again have their new plan; the other rows keep the plan they had.`,
  /** A planning again finished, but Claude gave no usable answer for one group of rows: those rows keep their earlier plan. */
  partialKept: "Planning again finished, but for some rows Claude could not give an answer that could be used. Those rows keep the plan they had before.",
};

/** What stops a row with several elements from being saved (mirror of the server's `params_not_allowed` and `target_missing`). */
export const multiGapWords = {
  notAllowed: "Several elements can only be used with: Is visible on the page, Link opens in a new tab, Mouse pointer changes over it, Look changes under the mouse, or The image has loaded. Choose one of those, or keep only the first element.",
  tooMany: (max: number): string => `A row can name at most ${max} elements.`,
  element: (n: number, gap: string): string => `Element ${n}: ${gap}`,
};

export const approveWords = {
  title: "Approve this plan?",
  description: (url: string): string => `After you approve, the checks may run on ${url}.`,
  notFoundHeading: (u: number): string => (u === 1 ? "1 row was not found on the page, or was found more than once" : `${u} rows were not found on the page, or were found more than once`),
  /** With a second person needed, the approver is never the author. Without it, the reader may be the author, so the sentence speaks to them. */
  notFoundText: (mayEdit: boolean, secondPerson: boolean): string => {
    const start = "If they run now, these rows will most likely end as Could not check.";
    if (secondPerson) return `${start} The author can fix them first.${mayEdit ? " If you fix them yourself, you can no longer approve." : ""}`;
    return `${start} ${mayEdit ? "You can cancel and fix them first." : "Someone who can edit the plan can fix them first."}`;
  },
  notReadHeading: (m: number): string => `The page could not be read for ${rowsOf(m)}`,
  notReadText: "These rows were not looked at when we searched. When the checks run they are looked for again and checked normally.",
  unmatchedRow: (n: number, tagLabel: string): string => (tagLabel === "" ? `Row ${n}` : `Row ${n}: ${tagLabel}`),
  seeRow: (n: number): string => `See row ${n}`,
  accept: (t: number): string => (t === 1 ? "Run this row anyway" : `Run these ${t} rows anyway`),
  /** Why the approve buttons are off while the box above is unticked. */
  blocked: (t: number): string => (t === 1 ? "Tick the box to approve with this row, or cancel and fix it first." : "Tick the box to approve with these rows, or cancel and fix them first."),
  listChanged: "The rows changed while this was open. Check the list again.",
  runNote: (url: string): string => `Approve and run the checks starts them now on ${url}.`,
  footnote: "If anyone edits a row afterwards, this approval is cancelled.",
  cancel: "Cancel",
  /** The line of the approval about the scan; `when` is `scanTime` of the map. */
  scanned: (n: number, when: string): string => `${plural(n, "row was", "rows were")} matched against a scan of the page from ${when}.`,
  approveOnly: "Approve only",
  approveAndRun: "Approve and run the checks",
  approve: "Approve plan",
};

/** Lines of the approve dialog about rows with nothing to check. */
export const noQuestionApprove = (n: number): string => (n === 1 ? "1 row has nothing to check (a heading, a note or an empty row)." : `${n} rows have nothing to check (headings, notes or empty rows).`);
export const noQuestionPlanned = (n: number): string => `${n} with nothing to check`;

export const resultWords = {
  emptyTitle: "No results yet",
  emptyText: approverWords.resultsEmpty,
  hiddenTitle: "Results are hidden",
  hiddenText: "The earlier results belong to the plan as it was before it changed. New results appear here when the changed plan has been approved and run.",
  title: "Results",
  description: "Each row is checked on a desktop screen (1280x720) and a mobile screen (390x844). A row passes only when its check ran and found what the plan describes. Press See the plan in a row to read exactly what was checked.",
  earlierTitle: "These results are for an earlier plan",
  earlierPlan: "Rows were edited after these checks ran. Approve and run the changed plan to get new results and a new file.",
  cellLine: (pass: number, total: number): string => `${pass} of the ${total} ${total === 1 ? "result" : "results"} of automatic checks passed (each check has two results, desktop and mobile).`,
  agentWaiting: (n: number, url: string): string => `${n === 1 ? "1 row was" : `${n} rows were`} not sent to the AI agent yet, because it takes only a few rows per run. Run everything again sends the next ones; that also repeats every automatic check on ${url}.`,
  countsHint: "Results by screen. Press one to show only those rows.",
  countsLabel: "Result counts",
  problems: "Failed or could not check",
  count: (label: string, n: number): string => `${label}: ${n}`,
  show: "Show",
  allRows: "All rows",
  retry: "Retry the checks that did not finish",
  retryLine: (plan: { retryable: number; repeated: number }, url: string): string => (plan.repeated > plan.retryable
    ? `This repeats ${plan.repeated} results on ${url}: the ${plan.retryable} that did not finish and the ones that ran together with them. All of them are replaced by the new results.`
    : `This repeats the ${plural(plan.retryable, "result", "results")} that did not finish, on ${url}.`),
  retryNotFound: (n: number): string => `${n} of them did not finish because the element was not found. Running again will most likely end the same way; fix the row instead.`,
  cannotRetry: (n: number): string => `${plural(n, "result needs", "results need")} a setting and cannot be retried. Open the row and complete it.`,
  nothingToRetry: "Every check finished, so there is nothing to retry. A failed check is a real result: fix the page, then run everything again.",
  runAgain: "Run everything again",
  runAgainTitle: "Run all checks again?",
  runAgainText: (url: string, loads: number, minutes: string | null): string => `The current results are replaced by new ones for the same approved plan. Every automatic check is repeated on ${url}: the page is opened about ${plural(loads, "time", "times")}${minutes ? ` (${minutes})` : ""}. The AI agent gets the rows it has not tried yet.`,
  caption: "Result of every row on desktop and mobile",
  columns: { row: "Row", item: "Item", desktop: "Desktop (1280x720)", mobile: "Mobile (390x844)" },
  checked: (sentence: string): string => `Checked: ${sentence}`,
  seePlan: "See the plan",
  seePlanName: (n: number): string => `See the plan of row ${n}`,
  advisory: "Advice only. Not counted as a pass.",
  reported: "What the check reported: ",
  runDetails: "Run details",
  runDetailsName: (n: number, screen: Viewport): string => `Run details of row ${n} on ${screenName(screen)}`,
  agentLink: "What the AI agent did",
  agentLinkName: (n: number): string => `What the AI agent did for row ${n}`,
  screenshotAlt: (n: number, screen: Viewport): string => `Screenshot of row ${n} on ${screenName(screen)}`,
  enlarge: (n: number, screen: Viewport): string => `Enlarge screenshot of row ${n} on ${screenName(screen)}`,
  largeAlt: (n: number, screen: Viewport): string => `Large screenshot of row ${n} on ${screenName(screen)}`,
  shotTitle: (n: number, screen: Viewport, statusLabel: string): string => `Row ${n} on ${screenSize(screen)}: ${statusLabel}`,
  openNewTab: "Open in a new tab",
  downloadShot: "Download screenshot",
  legendTitle: "What do these words mean?",
  noRowsTitle: "No rows to show",
  noRowsText: "No result matches this filter.",
  noItem: "(no item)",
};

export const toasts = {
  planStarted: "Sent to Claude. Planning has started.",
  findStarted: "Looking on the page for the elements.",
  saved: (n: number, mustFindAgain: boolean): string => `Saved ${rowsOf(n)}.${mustFindAgain ? " The elements must be found on the page again." : ""}`,
  approved: "Plan approved.",
  approvedAndRunning: "Plan approved. The checks are running.",
  runStarted: "The checks have started.",
  retryStarted: "Retrying the checks that did not finish.",
  linkCopied: (needSecond: boolean, state: string): string => (state === "approved" ? "Link copied. Send it to someone who may start the checks." : needSecond ? "Link copied. Send it to the second person." : "Link copied. Send it to someone who may approve."),
  copyFailed: "Copy failed. Copy the address from the browser bar instead.",
  movedOn: (label: string): string => `This checklist moved on: ${label}.`,
  bulkApplied: (n: number, label: string): string => `${rowsOf(n)} changed to ${label}. Not saved yet.`,
};

// ---- Result codes (spec 2.10) -------------------------------------------------------------------------------------

const runAgain = "Run it again.";
/** One sentence for each `detail.code` of a result cell. Sources: `checklist_execution.py:158-190, 220-229`, `checklist_agent_rows.py:57-61, 91-123, 186-208, 264`. */
export const codeWords: Record<string, string> = {
  assertion_failed: "The page did not show what this check looks for.",
  target_unresolved: "The element was not found on the page, or was found more than once.",
  test_missing: `This check did not run. ${runAgain}`,
  test_duplicate: `This check ran twice with different answers, so it does not count. ${runAgain}`,
  flaky: "The check passed only on a second try, so it does not count as a pass.",
  assertion_not_confirmed: `The check ended without a clear answer. ${runAgain}`,
  test_unknown: `The check ended without a clear answer. ${runAgain}`,
  run_timeout: `The check ran out of time. ${runAgain}`,
  test_timedOut: `The check ran out of time. ${runAgain}`,
  tests_missing: "These checks did not run. Run them again.",
  tests_truncated: "These checks were cut off. Run them again.",
  no_result: `No answer came back. ${runAgain}`,
  run_errored: `The test machine stopped before this check finished. ${runAgain}`,
  run_cancelled: `The check was cancelled. ${runAgain}`,
  test_failed: `The check stopped with an error before it could decide. ${runAgain}`,
  test_skipped: `The check was skipped. ${runAgain}`,
  test_interrupted: `The check was interrupted. ${runAgain}`,
  hover_on_mobile: "Hover needs a mouse, so this is not checked on mobile.",
  manual_row: "You check this row by hand.",
  no_question: "There is nothing to check in this row (a heading, a note or an empty row).",
  agent_desktop_only: "The AI agent works on desktop only. Check mobile by hand.",
  agent_rows_not_enabled: "The AI agent is not switched on for this server, so this row was not tried.",
  kind_not_supported: "There is no automatic check for this yet. Check it by hand.",
  source_rejected: "This check could not be built. Open the row and complete its settings.",
  rate_limited: "Not sent to the AI agent yet: it takes only a few rows per run. Run everything again sends the next ones and also repeats every automatic check.",
  agent_queued: "Waiting for the AI agent.",
  vision_policy_disabled: "The AI agent is switched off for your organisation, so this row was not tried.",
  bridge_offline: "Claude was not connected, so the AI agent did not try this row.",
  session_unavailable: `The AI agent could not finish this row. ${runAgain}`,
  session_cancelled: "The AI agent was stopped before it finished this row.",
  session_missing: `The AI agent's answer for this row was lost. ${runAgain}`,
  vision_policy_changed: `The AI settings changed while the agent was starting. ${runAgain}`,
  task_rejected: "The AI agent refused this task. Check this row by hand.",
  submit_rejected: "The AI agent could not be started for this row.",
  assessment_missing: "The AI agent finished without an answer.",
  target_origin_not_allowed: "This website is not allowed for this project, so the AI agent did not try this row.",
  agent_task_assessment: "",
};

/** The same codes said for a row that was matched to an element of the page scan: the element was chosen from the scan, so a miss means the page moved on. */
export const scannedCodeWords: Record<string, string> = {
  target_unresolved: "The element on the page changed since the scan: it was not found, or was found more than once. Plan again, or pick the element again in the row.",
};

/** What the AI agent thought (`detail.assessment_status`, `checklist_agent_rows.py:112-116`). */
export const assessmentWords: Record<string, string> = {
  achieved: "The AI agent thinks this works.",
  not_achieved: "The AI agent thinks this does not work.",
  blocked: "The AI agent could not get far enough to tell.",
  inconclusive: "The AI agent could not tell.",
};

// ---- Refusals on the checklist page (spec 3.13) ---------------------------------------------------------------------

export type RefusalWords = { title: string; message: string; reload?: boolean };
/** 409 refusals by `code`. The six Claude codes are built from `blockers`; `unresolved_rows` and the rest of the table are here. */
export const conflictWords: Record<string, RefusalWords> = {
  reviewer_is_author: { title: "You cannot approve your own checklist", message: "A second person has to approve it: someone who did not upload, plan or edit this checklist. Send them this page." },
  plan_changed: { title: "The plan changed while you were looking", message: "Someone edited a row after this page was loaded. Reload to see the current plan, then decide again.", reload: true },
  resolve_stale: { title: "The elements must be found again", message: "The plan changed after the page was read. Reload, then press Find the elements on the page.", reload: true },
  checklist_running: { title: "The checks are still running", message: "Wait until they finish, then try again." },
  no_results: { title: "No results yet", message: "There are no results for this plan yet. Approve the plan and run the checks first." },
  source_deleted: { title: "The original file is gone", message: "The uploaded file was deleted or changed, so it cannot be filled in. Upload it again as a new checklist." },
  not_analyzed: { title: "Not planned yet", message: "Let Claude plan the checks first." },
  nothing_to_replan: { title: "Nothing to plan again", message: "Every row was changed by a person, so there is nothing left for Claude to propose again." },
  invalid_transition: { title: "This step is not possible right now", message: "The checklist moved on while this page was open. Reload to see where it is.", reload: true },
  no_failed_batches: { title: "Nothing to retry", message: "Every check finished, or the ones that did not need a setting first. There is nothing to run again." },
  source_rejected: { title: "A check could not be built", message: "One of the automatic checks could not be built from its settings. Open the rows marked A setting is missing, complete them and save." },
  target_origin_not_allowed: { title: "This website is no longer allowed", message: "This project is not allowed to test this website any more. A Project admin can allow it again in Agent workspace > Vision Agent > Project settings > Allowed origins." },
  unresolved_rows: { title: "Some rows were not found on the page", message: "For these rows the element was not found, was found more than once, or the page could not be read. Open the approval again and choose whether to run them anyway." },
};
export const claudeBlockedTitle = "Claude cannot plan the checks yet";
export const conflictFallbackTitle = "This cannot be done right now";

export const unprocessableWords = {
  transfer_not_acknowledged: { title: "Please confirm first", message: "Confirm that the checklist text may be sent to Claude." } as RefusalWords,
  accept_unresolved_invalid: { title: "The plan changed", message: "Some of those rows were changed in the meantime. Reload and look again.", reload: true } as RefusalWords,
  validationList: { title: "A value is not allowed", message: "One of the values is too long or not allowed. Check what you typed in the row and save again." } as RefusalWords,
  rowTitle: (n: number | null): string => (n === null ? "A row could not be saved" : `Row ${n} could not be saved`),
  rowSuffix: " Nothing was saved. Fix this row and save again.",
};

/** Why a row was refused (`plan_rejected`, spec 3.13). */
export const planRejectedWords: Record<string, string> = {
  target_missing: "Say how to find the element on the page.",
  params_not_allowed: "This check has a setting it cannot use, or a value that is not allowed. Open the row and check its settings.",
  literal_id_not_in_source: "The id must be written in that row of your file.",
  agent_task_mutating: `The task can be read as asking the AI agent to do more than look (send, sign in, sign up, register, pay, delete or download). The agent may only look and read. Start the task with a looking verb such as Check, and if the word is the name of a button or link, write the name in double quotes, for example: ${mutatingFixExample} Or keep this row By hand.`,
  duplicate_row: "This row no longer matches the checklist. Reload the page and try again.",
  row_no_mismatch: "This row no longer matches the checklist. Reload the page and try again.",
  unknown_row: "This row no longer matches the checklist. Reload the page and try again.",
};
export const planRejectedOther = (reason: string | null): string => (reason ? `The row is not valid (code: ${reason}).` : "The row is not valid.");

export const notAllowedWrite: RefusalWords = { title: "Your role does not allow this", message: "You can open this checklist, but your account cannot do this step. Ask an administrator to check your role." };

export const verdictWords = {
  failed: (f: number, a: number): string => `${f} of the ${plural(a, "automatic check", "automatic checks")} failed.`,
  error: (e: number): string => `No automatic check failed, but ${rowsOf(e)} could not be checked.`,
  waiting: (w: number): string => `No automatic check failed so far. ${plural(w, "row has", "rows have")} not run yet.`,
  none: (a: number): string => (a === 1 ? "The 1 automatic check did not fail." : `None of the ${a} automatic checks failed.`),
  noChecks: "No row was checked automatically.",
  failedDetail: (n: number): string => `${n} failed`,
  errorDetail: (n: number): string => `${n} could not be checked`,
  waitingDetail: (n: number): string => `${n} not run yet`,
  passedDetail: (n: number): string => `${n} passed`,
  agentDetail: (n: number): string => `${n} with an AI suggestion (advice only, never a pass)`,
  byHandDetail: (n: number): string => `${n} by hand`,
  naDetail: (n: number): string => `${n} ${n === 1 ? "does" : "do"} not apply`,
};

/**
 * D20 "page reading" and the page scan: the one box next to every "plan" button, and the one line that says what happened
 * to the page. The lines from `reading` down are for a server that does not send `scan` (see `scanWords` for the others).
 */
export const pageReadWords = {
  box: "Scan the page first",
  boxHint: (url: string): string => `Opens ${url.trim() === "" ? "the page" : url.trim()} once on desktop and mobile, read-only. Claude gets the names of the elements it finds (never a picture), so it can point at real elements; you see a picture of each when you review. Nothing on the page is clicked or changed.`,
  reading: "Reading the page…",
  read: "Claude saw the page: element names come from the page as it first loads.",
  partial: (read: number, total: number): string => `The page was read for ${read} of ${total} parts of this plan.`,
  missing: "The page could not be read. This plan comes from the checklist text only; plan again to retry.",
  notAsked: "The page was not read (you chose not to).",
  originNotAllowed: "The page was not read: its address is not in this project's allowed origins.",
  disabled: "Page reading is turned off on this server.",
  neutral: "The page was not read.",
};

/** The page scan (plan checklist-scan-first): the line under the journey, and the next-step card of a checklist whose rows were matched to the scan. */
export const scanWords = {
  running: "Scanning the page…",
  runningViews: (done: string, working: string): string => `Scanning the page… ${done} done, ${working} in progress.`,
  done: (elements: number, requests: number, when: string): string => `Scanned ${plural(elements, "element", "elements")} and ${plural(requests, "data request", "data requests")} on desktop and mobile, ${when}.`,
  partial: (elements: number, requests: number, shown: string, missing: string, when: string): string => `Scanned ${plural(elements, "element", "elements")} and ${plural(requests, "data request", "data requests")} on ${shown} only, ${when}. The ${missing} screen could not be scanned, so rows that need it stay unmatched.`,
  truncated: "The page has more elements than a scan keeps; the rest are not listed.",
  failed: (why: string): string => `The page could not be scanned${why}. This plan comes from the checklist text only and every row is written by hand; plan again to retry.`,
  failedWhy: { timeout: ": it did not finish loading in time", load_failed: ": it could not be opened", too_large: ": it is too large to scan" } as Record<string, string>,
  empty: "The scan found no elements. The page may render only after sign-in, or needs longer to load. Describe the elements yourself, or plan again.",
  originNotAllowed: "The page was not scanned: its address is not in this project's allowed origins.",
  disabled: "Page scanning is turned off on this server.",
  notAsked: "The page was not scanned (you chose not to).",
  views: { desktop: "desktop", mobile: "mobile" } as Record<string, string>,
  matched: (matched: number, checks: number): string => `Claude matched ${matched} of ${plural(checks, "row", "rows")} to elements it saw on the page. Matched rows need nothing from you.`,
  uncertainTitle: (n: number): string => `Check the ${plural(n, "uncertain row", "uncertain rows")}, then approve`,
  uncertainBody: (n: number): string => `Open the ${plural(n, "row", "rows")} marked "Needs a look" and pick the right element from the crops.`,
  approveTitle: "Approve the plan",
  approve: "Approve the plan",
  showRows: (n: number): string => `Show the ${plural(n, "row", "rows")}`,
  unmatchedTitle: (n: number): string => `${plural(n, "element is", "elements are")} not matched yet`,
  findOther: (n: number): string => `Find the other ${plural(n, "element", "elements")}`,
};

/** How a check row stands against the page map (the badges of the review table and the two kinds of "needs a look" that come from it). */
export const bindWords = {
  unbound: "Not matched yet",
  unsure: (confidence: number): string => `Claude is unsure (${Math.round(confidence * 100)}%)`,
  byHand: "Written by hand",
};

const elementWord = (role: string | null | undefined, name: string | null | undefined): string => {
  const kind = role ? (roleWords[role] ?? role) : "element";
  return name ? `${kind} "${name}"` : `unnamed ${kind}`;
};

/** The pictures of elements that the scan took (table, picker, row sheet) and what they say about themselves. */
export const cropWords = {
  element: elementWord,
  caption: { desktop: "Desktop", mobile: "Mobile" } as Record<Viewport, string>,
  alt: (role: string | null | undefined, name: string | null | undefined, screen: Viewport, rowNo: number | null): string => `Picture of the ${elementWord(role, name)} on ${screenName(screen)}${rowNo === null ? "" : `, row ${rowNo}`}`,
  enlarge: (role: string | null | undefined, name: string | null | undefined, screen: Viewport, rowNo: number | null): string => `Enlarge picture of the ${elementWord(role, name)} on ${screenName(screen)}${rowNo === null ? "" : `, row ${rowNo}`}`,
  largeAlt: (role: string | null | undefined, name: string | null | undefined, screen: Viewport): string => `Large picture of the ${elementWord(role, name)} on ${screenName(screen)}`,
  title: (role: string | null | undefined, name: string | null | undefined, screen: Viewport): string => `The ${elementWord(role, name)} on ${screenSize(screen)}`,
  taken: "Taken when the page was scanned. It is not a result of the check.",
  notOn: (screen: Viewport): string => `Not on ${screenName(screen)}`,
  noPicture: "No picture",
  onlyOn: (screen: Viewport): string => `Only on ${screenName(screen)}`,
  openImage: "Open picture",
};

/** The picker of an element of the page map, and the "Found" block of the row sheet when the scan matched the row. */
export const pickerWords = {
  section: "Element on the page",
  legend: "Choose from the page",
  legendMany: (n: number): string => `Element ${n} on the page`,
  hint: "Pick the one this row means. Claude's best guess comes first.",
  bestGuess: "best guess",
  chosen: "chosen",
  place: (region: string | null, screens: Viewport[]): string => `${region || "Page"}, ${screens.length === 2 ? "desktop and mobile" : screens.length === 1 ? `${screenName(screens[0])} only` : "not seen on either screen"}`,
  searchLabel: "Not these? Search the page",
  searchPlaceholder: "Type part of the name, e.g. shipping",
  noMatch: (query: string): string => `No element on the page has "${query}" in its name.`,
  emptyTitle: "No element to pick from",
  emptyText: "The scan has no element for this row. Describe it yourself below.",
  currentGone: "The element chosen is no longer in the page map. Pick another, or describe it yourself.",
  readOnly: "Only the chosen element is shown. This row cannot be changed now.",
  handTitle: "Describe it yourself",
  handHint: "Only when the list above has no element for it. Picking an element clears these fields; typing here clears the pick.",
  bound: (name: string): string => `Matched to ${name} from the scan of the page.`,
  scanFacts: "Seen when the page was scanned, not a result of a check",
  cursor: "Pointer",
  newTab: "Opens in a new tab",
  link: "Link to",
  yes: "yes",
  no: "no",
};
