import { errorView, findWords, secondPersonNeeded, type ErrorView } from "./checklist-model.ts";
import {
  approverWords, bindWords, planWords, scanWords, withinWords, analysisFailureText, assessmentWords, blockers, claudeBlockedTitle, codeWords, conflictFallbackTitle, conflictWords, notAllowedWrite, pageReadWords, planRejectedOther, planRejectedWords, replanWords, resultStatusWords, resultWords, unprocessableWords, verdictWords, type RefusalWords, checkKindSpec, checkKinds, humanize, journeySteps, lookingWords, noQuestionApprove, noQuestionPlanned, noQuestionReason, manualReasonLabels, manualReasonShort, manualReasonText, maxTargets, multiGapWords, multiTargetKinds, mutatingAdvice, mutatingHardTerms, mutatingWordIn, partsWords, plural, roleWords, rowsOf, sentenceCase, stateWords, tagWord, targetWays, type CheckKind, type KindField, type TargetWay, type Tone,
} from "./checklist-words.ts";
import { approveWords, scannedCodeWords } from "./checklist-words.ts";
import type { AnalysisStatus, Checklist, CropRef, ScanStatus, ChecklistResultRow, ChecklistResults, ChecklistRow, ChecklistState, ChecklistViewer, ResolveEntry, ResolvePart, ResolveStatus, ResultCell, ResultStatus, RowClass, RowPlan, ScanElement, TargetRef, Viewport } from "./checklist-types.ts";
import type { VisionPolicy, VisionProvider } from "./generation-types.ts";

/*
 * Pure rules for the checklist review page (`/checklists/[id]`). Everything here only decides what to show and which
 * button looks enabled. The control plane repeats every rule that matters (state machine, a second person approves,
 * plan hash, permissions) and the page always shows what it answered, so nothing here is a permission decision.
 * The words are in `checklist-words.ts` and are re-exported from here.
 */

export * from "./checklist-words.ts";
export { findWords, secondPersonNeeded, toastPlace, toastLong } from "./checklist-model.ts";

export const viewports: readonly Viewport[] = ["desktop", "mobile"];
export const rowClasses: readonly RowClass[] = ["check", "agent", "manual"];

/**
 * Display hint only, and it stays 0.6. The control plane now demotes only a proposal below 0.3 (`checklist_min_confidence`,
 * to by hand with `low_confidence`); a proposal from 0.3 up to (not including) 0.6 is kept as proposed and the row gets the label
 * "Claude was not sure" here.
 */
export const lowConfidence = 0.6;
/** What the analysis step sends rows to. Mirrors `ANALYSIS_PROVIDER`/`ANALYSIS_MODEL` in the contract; `GET /analysis` only reports them after the first request. */
export const analysisTarget = { provider: "claude_cli", model: "claude-opus-5-5" } as const;
export const maxShownText = 200;

/** Page text (`html_excerpt`, `error_message`) is shown as text and cut to this many characters. */
export function clip(text: string, limit: number = maxShownText): string {
  const characters = Array.from(text);
  return characters.length <= limit ? text : `${characters.slice(0, limit - 1).join("")}…`;
}

// ---- State, journey, viewer, readiness ---------------------------------------------------------------------------

export type StateView = { label: string; tone: Tone; live: boolean; step: number };

/** The badge of a checklist, the same on the list and on the page. `looking` (the search is running) only matters in state analyzed. */
export function stateView(state: ChecklistState, looking: boolean = false): StateView {
  const view = stateWords[state];
  if (state === "analyzed" && looking) return { label: lookingWords.label, tone: lookingWords.tone, live: true, step: view.step };
  return { label: view.label, tone: view.tone, live: view.live, step: view.step };
}

export type JourneyStep = { no: number; key: "upload" | "plan" | "review" | "approve" | "run" | "results"; title: string; caption: string; status: "done" | "current" | "todo" };

/** `secondPerson`: is a second person needed to approve (D16)? It only changes the caption of step 4. */
export function journey(state: ChecklistState, secondPerson: boolean = true): JourneyStep[] {
  const current = stateWords[state].step;
  return journeySteps.map((step, index) => ({ no: index + 1, key: step.key, title: step.title, caption: step.key === "approve" ? approverWords.journeyCaption(secondPerson) : step.caption, status: index + 1 < current ? "done" : index + 1 === current ? "current" : "todo" }));
}

/** The "Next step" cell of the list (spec 3.1). */
export const listNextStep = (state: ChecklistState, secondPerson: boolean = true): string => (state === "resolved" ? approverWords.resolvedNext(secondPerson) : stateWords[state].next);

/** `secondPersonRequired` is what the server said about the deployment (D16); null = it did not say, which counts as required. */
export type Viewer = { isAuthor: boolean | null; canEdit: boolean | null; canDecide: boolean | null; canRun: boolean | null; secondPersonRequired: boolean | null };
export const unknownViewer: Viewer = { isAuthor: null, canEdit: null, canDecide: null, canRun: null, secondPersonRequired: null };

/** What the server says about the caller; no block means unknown. `refusedAsAuthor` (a 409 reviewer_is_author in this session) makes the caller an author and proves the server requires a second person, whatever the page load said. */
export function viewerOf(checklist: { viewer?: ChecklistViewer | null }, refusedAsAuthor: boolean = false): Viewer {
  const block = checklist.viewer;
  const viewer: Viewer = block ? { isAuthor: block.is_author, canEdit: block.can_edit, canDecide: block.can_decide, canRun: block.can_run, secondPersonRequired: typeof block.second_person_required === "boolean" ? block.second_person_required : null } : { ...unknownViewer };
  return refusedAsAuthor ? { ...viewer, isAuthor: true, secondPersonRequired: true } : viewer;
}

export type ReadinessCode = "vision_policy_disabled" | "provider_not_claude_cli" | "dom_transfer_not_accepted" | "bridge_offline";
export type Readiness = { ready: true } | { ready: null } | { ready: false; code: ReadinessCode; text: string; fix: "settings" | "platform" };

/**
 * Mirror of `consent_failure`, apps/control-plane/application/checklist_analysis.py:105-128: the same four checks in the
 * same order. Either argument null means "not read yet" and never blocks.
 */
export function analysisReadiness(policy: VisionPolicy | null, providers: readonly VisionProvider[] | null): Readiness {
  if (policy === null || providers === null) return { ready: null };
  const blocked = (code: ReadinessCode): Readiness => ({ ready: false, code, text: blockers[code].text, fix: blockers[code].fix });
  if (!policy.enabled) return blocked("vision_policy_disabled");
  if (policy.provider !== "claude_cli") return blocked("provider_not_claude_cli");
  if (!(policy.codex?.dom_transfer_accepted && policy.codex.dom_transfer_provider === "claude_cli")) return blocked("dom_transfer_not_accepted");
  const bridge = providers.find((provider) => provider.id === "claude_cli")?.bridge_readiness;
  if (!bridge || !(bridge.configured && bridge.online && bridge.authenticated && bridge.capabilities_qualified && bridge.failure_code === null && bridge.model_access !== "unavailable")) return blocked("bridge_offline");
  return { ready: true };
}

export type AgentLimit = { perRun: number | null; enabled: boolean | null };
export const unknownAgentLimit: AgentLimit = { perRun: null, enabled: null };

/** `agent_loop_enabled: false` is certain; `true` is "probably" (the checklist also needs `vision_trace_v4_enabled`, checklist_agent_rows.py:233). */
export function agentLimitOf(policy: Pick<VisionPolicy, "max_requests_per_minute" | "agent_loop_enabled"> | null): AgentLimit {
  if (!policy) return unknownAgentLimit;
  return { perRun: policy.max_requests_per_minute, enabled: policy.agent_loop_enabled ?? null };
}

/**
 * What happens to the AI rows of one run. The server takes only `policy.max_requests_per_minute` rows per run request
 * (apps/control-plane/application/checklist_agent_rows.py:189-191) and none when the server flag is off (:233-234).
 */
export function agentRunLine(agentRows: number, limit: AgentLimit): string | null {
  if (agentRows <= 0) return null;
  const advice = "Its answer is advice only and never counts as a pass.";
  if (limit.enabled === false) return `The AI agent is not switched on for this server, so the ${plural(agentRows, "AI row", "AI rows")} will not be tried.`;
  const head = `${plural(agentRows, "row is", "rows are")} for the AI agent.`;
  if (limit.perRun !== null && agentRows > limit.perRun) return `${head} It takes ${rowsOf(limit.perRun)} per run, so ${agentRows - limit.perRun} will stay Not run yet until you run everything again. ${advice}`;
  if (limit.perRun !== null || agentRows === 1) return `${head} ${advice}`;
  return `${head} It takes only a few rows per run; the rest stay Not run yet until you run everything again. ${advice}`;
}

// ---- Estimates ---------------------------------------------------------------------------------------------------

/** Planning takes one part for every 35 rows (`checklist_analysis_batch_rows`, apps/control-plane/config.py:157), about 20 s each. */
export const minutesForPlanning = (rows: number): number => Math.max(1, Math.ceil((Math.ceil(rows / 35) * 20) / 60));
/** 10 to 45 s per part, two at a time (checklist_renderer.py:36-43). Measured: 20 parts -> [2, 8], 200 parts -> [17, 75]. */
export const minutesForGroups = (groups: number): [number, number] => [Math.max(1, Math.ceil((groups * 10) / 2 / 60)), Math.max(1, Math.ceil((groups * 45) / 2 / 60))];
export function aboutMinutes(value: number | [number, number]): string {
  const [low, high] = typeof value === "number" ? [value, value] : value;
  return low === high ? `about ${plural(low, "minute", "minutes")}` : `about ${low} to ${high} minutes`;
}

/** "Nothing has moved" shows when the planned rows have not changed for this long: one part may take 120 s and is tried twice (packages/contracts/.../checklist_analysis.py:51, agents/checklist/analyzer.py:103). */
export const stalledAfterMs = 300_000;

// ---- Row edits -------------------------------------------------------------------------------------------------

/** Unsaved plans by `row_no`. An entry exists only while it differs from the stored plan. */
export type Drafts = Readonly<Record<number, RowPlan>>;

const canonical = (value: unknown): string => JSON.stringify(value, (_key, item) => (item && typeof item === "object" && !Array.isArray(item) ? Object.fromEntries(Object.entries(item).filter(([, entry]) => entry !== undefined).sort(([a], [b]) => (a < b ? -1 : 1))) : item));

export const planOf = (row: ChecklistRow, drafts: Drafts): RowPlan | null => drafts[row.row_no] ?? row.plan;

/**
 * The fields of a plan that mean something for its class; an unset field and an empty one count as the same. Switching a
 * row's class and back therefore leaves no change, and a body to `PUT /rows` never carries fields the class ignores.
 */
export function relevant(plan: RowPlan): RowPlan {
  const base = { row_no: plan.row_no, row_class: plan.row_class, confidence: plan.confidence };
  if (plan.row_class === "manual") return { ...base, manual_reason: plan.manual_reason ?? null };
  if (plan.row_class === "agent") return { ...base, agent_task: plan.agent_task ?? null };
  const clean = (item: TargetRef | null | undefined): TargetRef | null => (item && Object.values(item).some((entry) => entry) ? Object.fromEntries(Object.entries(item).filter(([, entry]) => entry)) : null);
  // Several elements stay several: they are never cut down to `target`. An entry with nothing in it stays as `{}` so that the gap is shown instead of the element vanishing.
  if (plan.targets && plan.targets.length >= 2) return { ...base, check_kind: plan.check_kind ?? null, target: null, targets: plan.targets.map((item) => clean(item) ?? {}), params: plan.params ?? {} };
  return { ...base, check_kind: plan.check_kind ?? null, target: clean(plan.targets?.length === 1 ? plan.targets[0] : plan.target), params: plan.params ?? {} };
}

export const samePlan = (a: RowPlan | null, b: RowPlan | null): boolean => canonical(a && relevant(a)) === canonical(b && relevant(b));

/** Store `plan` for `row`; handing back the stored plan removes the draft, so undoing an edit clears the count. */
export function setDraft(drafts: Drafts, row: ChecklistRow, plan: RowPlan): Drafts {
  const next = { ...drafts };
  if (samePlan(plan, row.plan)) delete next[row.row_no];
  else next[row.row_no] = plan;
  return next;
}

/** The body rows of `PUT /rows`: only rows whose plan differs from the stored one, in row order. */
export function changedRows(rows: readonly ChecklistRow[], drafts: Drafts): { row_no: number; plan: RowPlan }[] {
  return rows.filter((row) => drafts[row.row_no] && !samePlan(drafts[row.row_no], row.plan)).map((row) => ({ row_no: row.row_no, plan: relevant(drafts[row.row_no]) }));
}

/** After a save, forget the drafts that were sent and are still what was sent (a newer edit stays). */
export function withoutSaved(drafts: Drafts, sent: readonly { row_no: number; plan: RowPlan }[]): Drafts {
  const next = { ...drafts };
  for (const item of sent) if (next[item.row_no] && samePlan(next[item.row_no], item.plan)) delete next[item.row_no];
  return next;
}

export const withClass = (plan: RowPlan, rowClass: RowClass): RowPlan => ({
  ...plan,
  row_class: rowClass,
  ...(rowClass === "manual" ? { manual_reason: plan.manual_reason ?? "other" } : {}),
  ...(rowClass === "agent" ? { agent_task: plan.agent_task ?? "" } : {}),
});

export const withField = (plan: RowPlan, patch: Partial<RowPlan>): RowPlan => ({ ...plan, ...patch });

/** An empty value clears the field; a target with no field left becomes `null`. */
export function withTarget(plan: RowPlan, key: keyof TargetRef, value: string): RowPlan {
  // Typing the kind, the words or the part of the page of an element taken from the page map makes it a hand-described one: the code goes.
  const { element: bound, ...rest } = plan.target ?? {};
  const target = { ...(key === "element" ? { ...rest, element: bound } : rest), [key]: value === "" ? null : value };
  return { ...plan, target: Object.values(target).some((entry) => entry) ? target : null };
}

// ---- Several elements in one row -----------------------------------------------------------------------------------

/** The elements a row names, in order: `targets` when there are several, else the one `target` (nothing when none is set). */
export const targetList = (plan: RowPlan): TargetRef[] => (plan.targets && plan.targets.length > 0 ? plan.targets : plan.target ? [plan.target] : []);

/** Does this row hold a list of elements (two or more)? */
export const hasManyTargets = (plan: RowPlan): boolean => (plan.targets?.length ?? 0) >= 2;

/** Does this kind take several elements? */
export const takesManyTargets = (kind: string | null | undefined): boolean => !!kind && multiTargetKinds.includes(kind);

const withoutList = (plan: RowPlan): RowPlan => { const { targets: _unused, ...rest } = plan; void _unused; return rest; };

/** Run an edit made for one element (`withTarget`, `withTargetWay`) on the element at `index`; a row with one element is edited as before. An element left empty stays in the list as `{}`. */
export function withTargetAt(plan: RowPlan, index: number, change: (single: RowPlan) => RowPlan): RowPlan {
  if (!hasManyTargets(plan)) return change(plan);
  const list = [...targetList(plan)];
  list[index] = change({ ...withoutList(plan), target: list[index] ?? null }).target ?? {};
  return { ...plan, target: null, targets: list };
}

/** One more element (at most `maxTargets`). From one element it becomes two; an empty one is added for the person to describe. */
export function addTarget(plan: RowPlan): RowPlan {
  const list = targetList(plan);
  if (list.length >= maxTargets) return plan;
  return { ...plan, target: null, targets: [...(list.length === 0 ? [{}] : list), {}] };
}

/** Take one element out. Two elements become one, and the plan then holds `target` and no `targets`. */
export function removeTarget(plan: RowPlan, index: number): RowPlan {
  const rest = targetList(plan).filter((_, at) => at !== index);
  if (rest.length >= 2) return { ...plan, target: null, targets: rest };
  return { ...withoutList(plan), target: rest[0] && Object.values(rest[0]).some((entry) => entry) ? rest[0] : null };
}

/** For a kind that takes one element: keep the first and drop the others. Only done when the person asks. */
export const keepFirstTarget = (plan: RowPlan): RowPlan => (hasManyTargets(plan) ? { ...withoutList(plan), target: targetList(plan)[0] ?? null } : plan);

/** Params keep the type they have: a number stays a number and a flag stays a flag. A value that does not parse is ignored. Kept for the old row sheet; `setParam` types by the kind. */
export function withParam(plan: RowPlan, key: string, raw: string): RowPlan {
  const current = plan.params?.[key];
  let value: string | number | boolean = raw;
  if (typeof current === "number") {
    value = Number(raw);
    if (raw.trim() === "" || !Number.isFinite(value)) return plan;
  } else if (typeof current === "boolean") value = raw === "true";
  return { ...plan, params: { ...plan.params, [key]: value } };
}

const fieldOf = (plan: RowPlan, key: string): KindField | undefined => {
  const spec = isKind(plan.check_kind) ? checkKindSpec[plan.check_kind] : undefined;
  return spec?.fields.find((field) => field.key === key);
};
function isKind(kind: string | null | undefined): kind is CheckKind {
  return !!kind && (checkKinds as readonly string[]).includes(kind);
}

/** Choose the kind of check (the elements stay as they are: a kind that takes one element while several are named is reported by `planGap` until the person keeps one). Only the settings the new kind allows survive (for style_on_hover a stored `property` is kept, though it is not offered). The same kind returns the same plan. */
export function withKind(plan: RowPlan, kind: string | null): RowPlan {
  if ((plan.check_kind ?? null) === kind) return plan;
  const allowed = new Set<string>(isKind(kind) ? checkKindSpec[kind].fields.map((field) => field.key) : []);
  if (kind === "style_on_hover") allowed.add("property");
  const params = Object.fromEntries(Object.entries(plan.params ?? {}).filter(([key]) => allowed.has(key)));
  return { ...plan, check_kind: kind, params };
}

/**
 * Set one setting from the text of its input. Typed by the kind: a number field takes an integer (anything else leaves
 * the plan as it is), a yes/no field stores a flag, and an empty text removes the key (the server refuses an empty text
 * setting, checklist_analysis.py:66-67).
 */
export function setParam(plan: RowPlan, key: string, raw: string): RowPlan {
  const rest = Object.fromEntries(Object.entries(plan.params ?? {}).filter(([name]) => name !== key));
  if (raw === "") return { ...plan, params: rest };
  const type = fieldOf(plan, key)?.type;
  if (type === "number") {
    if (!/^-?\d+$/.test(raw.trim())) return plan;
    return { ...plan, params: { ...rest, [key]: Number(raw.trim()) } };
  }
  if (type === "yesno") return { ...plan, params: { ...rest, [key]: raw === "true" } };
  if (type === undefined) return withParam(plan, key, raw);
  return { ...plan, params: { ...rest, [key]: raw } };
}

/**
 * Choose the data request of a check by its address (`url_pattern`). For `api_text_match` the `field` belongs to the request it was chosen
 * from, so another request clears it; the same request, or an empty choice for a check that needs no field, leaves it.
 */
export function withRequest(plan: RowPlan, path: string): RowPlan {
  const next = setParam(plan, "url_pattern", path);
  if (plan.check_kind !== "api_text_match" || param(plan, "url_pattern") === path) return next;
  const { field: _gone, ...params } = next.params ?? {};
  void _gone;
  return { ...next, params };
}

// ---- How to find the element ----------------------------------------------------------------------------------------

const filled = (value: string | null | undefined): value is string => typeof value === "string" && value !== "";

/** The one way the server uses, in this order (checklist_renderer.py:93-107); a role without a name counts as nothing (contracts checklist_analysis.py:114-117). */
export function targetWay(target: TargetRef | null | undefined): TargetWay | null {
  if (!target) return null;
  if (filled(target.role) && filled(target.name)) return "role_name";
  if (filled(target.text)) return "text";
  if (filled(target.alt)) return "alt";
  if (filled(target.label)) return "label";
  if (filled(target.literal_id)) return "literal_id";
  return null;
}

const wayHoldsValue = (target: TargetRef, way: TargetWay): boolean => (way === "role_name" ? filled(target.role) || filled(target.name) : filled(target[way]));

/** The ways that hold a value but are not the one in force. `chosen` is the way picked in "Find it by": it is being filled in, not "also stored". */
export function unusedWays(target: TargetRef | null | undefined, chosen: TargetWay | null = null): TargetWay[] {
  if (!target) return [];
  const inForce = targetWay(target);
  return targetWays.filter((way) => way !== inForce && way !== chosen && wayHoldsValue(target, way));
}

/** Choose how to find the element: the target keeps only the keys of `way`; the main field takes its own value, else the words of the way in force (an id is never carried over). */
export function withTargetWay(plan: RowPlan, way: TargetWay): RowPlan {
  const target = plan.target ?? {};
  const inForce = targetWay(target);
  const words = inForce === "role_name" ? target.name : inForce === "text" || inForce === "alt" || inForce === "label" ? target[inForce] : null;
  const next: TargetRef = {};
  if (way === "role_name") {
    if (filled(target.role)) next.role = target.role;
    const name = filled(target.name) ? target.name : words;
    if (filled(name)) next.name = name;
  } else if (way === "literal_id") {
    if (filled(target.literal_id)) next.literal_id = target.literal_id;
  } else {
    const value = filled(target[way]) ? target[way] : words;
    if (filled(value)) next[way] = value;
  }
  // The part of the page is not a way of finding the element: it stays whatever way is chosen.
  if (filled(target.within)) next.within = target.within;
  return { ...plan, target: Object.keys(next).length ? next : null };
}

const quote = (value: string | null | undefined, limit: number = 60): string => (filled(value) ? `"${clip(value, limit)}"` : "(not set yet)");

/** The element as a phrase (spec 2.5), the way the server would find it; null when nothing is usable. */
export function targetPhrase(target: TargetRef | null | undefined): string | null {
  const way = targetWay(target);
  if (!way || !target) return null;
  const part = filled(target.within) && withinWords[target.within] ? ` ${withinWords[target.within]}` : "";
  if (way === "role_name") return (roleWords[target.role as string] ? `the ${roleWords[target.role as string]} ${quote(target.name)}` : `the ${quote(target.role)} element ${quote(target.name)}`) + part;
  if (way === "text") return `the text ${quote(target.text)}${part}`;
  if (way === "alt") return `the image described as ${quote(target.alt)}${part}`;
  if (way === "label") return `the form field labelled ${quote(target.label)}${part}`;
  return `the element with id ${quote(target.literal_id)}${part}`;
}

// ---- What a plan says, in a sentence -----------------------------------------------------------------------------------

const param = (plan: RowPlan, key: string): string => {
  const value = plan.params?.[key];
  return value === undefined || value === null ? "" : String(value);
};

const notDescribed = "an element that is not described yet";

/** "a, b and c" */
const joinWords = (items: string[]): string => (items.length <= 1 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`);

/** The element or elements of a plan as words: one phrase, or "each of ... and ...". */
function elementsPhrase(plan: RowPlan): string {
  if (!hasManyTargets(plan)) return targetPhrase(plan.targets?.length === 1 ? plan.targets[0] : plan.target) ?? notDescribed;
  return `each of ${joinWords(targetList(plan).map((item) => targetPhrase(item) ?? notDescribed))}`;
}

/** The sentence a person reads instead of the plan (spec 2.4). "" for no plan. */
export function planSentence(plan: RowPlan | null): string {
  if (!plan) return "";
  if (plan.row_class === "agent") return `The AI agent tries: ${quote(plan.agent_task, 120)}. Advice only.`;
  if (plan.row_class === "manual" && plan.manual_reason === noQuestionReason) return planWords.noQuestionSentence;
  if (plan.row_class === "manual") return `By hand: ${manualReasonText(plan.manual_reason) || "(not set yet)"}.`;
  const kind = plan.check_kind;
  if (!kind) return "No check chosen yet. Open the row and choose what must be true.";
  if (!isKind(kind)) return `Automatic check: ${humanize(kind)}.`;
  const element = elementsPhrase(plan);
  switch (kind) {
    case "text_present": {
      const text = param(plan, "text") || plan.target?.text || "";
      return text ? `Checks that ${element} is visible and contains ${quote(text)}.` : `Checks that ${element} is visible.`;
    }
    case "viewport_visible": return `Checks that ${element} is visible on the page.`;
    case "link_target_blank": return `Checks that ${element} opens in a new tab.${param(plan, "href_contains") ? ` Its address must contain ${quote(param(plan, "href_contains"))}.` : ""}`;
    case "cursor_on_hover": {
      const cursor = param(plan, "cursor");
      return cursor && cursor !== "pointer" ? `Checks that the mouse pointer changes to ${quote(cursor)} over ${element}. Desktop only.` : `Checks that the mouse pointer turns into a hand over ${element}. Desktop only.`;
    }
    case "style_on_hover": return `Checks that ${element} changes its look when the mouse is over it. Desktop only.`;
    case "attribute_literal": return `Checks that ${element} has ${param(plan, "attribute") ? clip(param(plan, "attribute"), 60) : "(not set yet)"} = ${quote(param(plan, "value"))}.`;
    case "seo_meta": return param(plan, "meta") === "title" ? `Checks that the page title is exactly ${quote(param(plan, "value"))}.` : `Checks that the page's ${quote(param(plan, "meta"))} text is exactly ${quote(param(plan, "value"))}.`;
    case "url_slug": return `Checks that the page address contains ${quote(param(plan, "slug"))}.`;
    case "carousel_autoplay": {
      const ms = plan.params?.interval_ms;
      const seconds = typeof ms === "number" ? `${ms / 1000} s` : "(not set yet)";
      return `Checks that ${element} moves to the next slide by itself (time between slides: ${seconds}).${plan.params?.pause_on_hover === true ? " It must stop while the mouse is over it." : ""}`;
    }
    case "network_state": {
      const situations: Record<string, string> = { loading: "when its data is still loading", empty: "when its data comes back empty", error: "when its data fails to load" };
      const when = situations[param(plan, "state")] ?? "when its data is in the situation you chose (not set yet)";
      return `Checks that the page shows ${quote(param(plan, "expect_text"))} ${when}.`;
    }
    case "request_ok": return `Checks that no data request fails while the page loads.${param(plan, "url_pattern") ? ` Only requests whose address holds ${quote(param(plan, "url_pattern"), 80)} are watched.` : ""}`;
    case "image_loaded": return `Checks that ${element} has loaded.`;
    case "link_ok": return `Checks that ${element} opens a page that works.`;
    case "api_text_match": return `Checks that ${element} shows the text of the field ${quote(param(plan, "field"), 80)} in the reply of ${quote(param(plan, "url_pattern"), 80)}.`;
  }
}

// ---- What is missing in a plan ---------------------------------------------------------------------------------------

const nfc = (value: string): string => value.normalize("NFC");

const oneTargetGap = (target: TargetRef | null | undefined): string => (filled(target?.role) || filled(target?.name) ? "Choose the kind of element and type the words on it." : "Say how to find the element on the page.");

/** The gap of a row that names several elements: the kind must take them, there are at most `maxTargets`, every one must be described (the server answers `params_not_allowed` and `target_missing`). */
function manyTargetsGap(plan: RowPlan, row?: ChecklistRow): string | null {
  const list = targetList(plan);
  if (!takesManyTargets(plan.check_kind)) return multiGapWords.notAllowed;
  if (list.length > maxTargets) return multiGapWords.tooMany(maxTargets);
  for (const [at, item] of list.entries()) {
    if (targetWay(item) === null && !filled(item.element)) return multiGapWords.element(at + 1, oneTargetGap(item));
    if (targetWay(item) === "literal_id" && row) {
      const id = nfc(item.literal_id ?? "");
      if (![row.page, row.area, row.item, row.content, row.label].some((cell) => nfc(cell ?? "").includes(id))) return multiGapWords.element(at + 1, "This id is not written in this row of your file, so it would be refused.");
    }
  }
  return null;
}

/**
 * A hint about what the control plane would refuse (`RowPlan` needs these per class); it stays the authority. First match
 * wins, in the order of spec 4.4. `row` lets it also test an id against the row's own cells.
 */
export function planGap(plan: RowPlan, row?: ChecklistRow): string | null {
  if (plan.row_class === "check") {
    if (!plan.check_kind) return "Choose what must be true.";
    if (isKind(plan.check_kind)) {
      const spec = checkKindSpec[plan.check_kind];
      const target = plan.target;
      if (hasManyTargets(plan)) return manyTargetsGap(plan, row);
      if (spec.needsElement && targetWay(target) === null && !filled(target?.element)) return oneTargetGap(target);
      if (targetWay(target) === "literal_id" && row) {
        const id = nfc(target?.literal_id ?? "");
        if (![row.page, row.area, row.item, row.content, row.label].some((cell) => nfc(cell ?? "").includes(id))) return "This id is not written in this row of your file, so it would be refused.";
      }
      for (const field of spec.fields) {
        const value = plan.params?.[field.key];
        const empty = value === undefined || value === null || (typeof value === "string" && value.trim() === "");
        if (field.required && empty) return `Fill in: ${field.label}.`;
        if (field.type === "number" && !empty && (typeof value !== "number" || !Number.isInteger(value) || value < (field.min ?? -Infinity) || value > (field.max ?? Infinity))) return `${field.label} must be a whole number from ${field.min} to ${field.max}.`;
      }
    }
    return null;
  }
  if (plan.row_class === "agent") {
    if (!plan.agent_task?.trim()) return "Write what the AI agent should try.";
    const word = mutatingWordIn(plan.agent_task);
    if (word) {
      if (mutatingHardTerms.includes(word)) return `The task contains "${word}". ${mutatingAdvice(plan.agent_task, word)}`;
      return `The task contains "${word}", which can be read as asking the AI agent to do more than look (send, sign in, sign up, register, pay, delete or download). The agent may only look and read. ${mutatingAdvice(plan.agent_task, word)}`;
    }
    return null;
  }
  return plan.manual_reason ? null : "Choose why this row is checked by hand.";
}

/** Rows to by hand with one reason. A row already by hand with that reason gets no draft. */
export function bulkSetManual(rows: readonly ChecklistRow[], drafts: Drafts, rowNos: readonly number[], reason: string): Drafts {
  let next = drafts;
  for (const row of rows) {
    const plan = planOf(row, drafts);
    if (!rowNos.includes(row.row_no) || !plan) continue;
    next = setDraft(next, row, { ...withClass(plan, "manual"), manual_reason: reason });
  }
  return next;
}

/**
 * The task a bulk change writes for a row that has none: `Check on the page, at "{name}": {content}`. The name is the item, or the area
 * when the item is empty, with a double quote inside it turned into an apostrophe; with no name: `Check on the page: {content}`. When the
 * content is empty the item takes its place. Cut to 500 characters.
 */
export function bulkAgentTask(row: ChecklistRow): string {
  const name = (row.item?.trim() || row.area?.trim() || "").replaceAll('"', "'");
  const head = name ? `Check on the page, at "${name}": ` : "Check on the page: ";
  return clip(`${head}${row.content || row.item}`, 500);
}

/** Rows to AI suggestions. The task is the plan's own, or `bulkAgentTask`; a task that rule 2 refuses (`mutatingWordIn`) leaves the row as it is. */
export function bulkSetAgent(rows: readonly ChecklistRow[], drafts: Drafts, rowNos: readonly number[]): { drafts: Drafts; skipped: number[] } {
  let next = drafts;
  const skipped: number[] = [];
  for (const row of rows) {
    const plan = planOf(row, drafts);
    if (!rowNos.includes(row.row_no) || !plan) continue;
    const task = plan.agent_task?.trim() ? plan.agent_task : bulkAgentTask(row);
    if (mutatingWordIn(task)) { skipped.push(row.row_no); continue; }
    next = setDraft(next, row, { ...withClass(plan, "agent"), agent_task: task });
  }
  return { drafts: next, skipped };
}

/** How many of `rowNos` have another draft after a bulk change than before (a row that was already as asked counts as none). */
export function bulkChangedCount(before: Drafts, after: Drafts, rowNos: readonly number[]): number {
  return rowNos.filter((rowNo) => JSON.stringify(before[rowNo] ?? null) !== JSON.stringify(after[rowNo] ?? null)).length;
}

export function discardDrafts(drafts: Drafts, rowNos: readonly number[]): Drafts {
  const next = { ...drafts };
  for (const rowNo of rowNos) delete next[rowNo];
  return next;
}

/** Where a row stands in a list of row numbers (1-based), or null when it is not in it. */
export function sheetNeighbours(order: readonly number[], rowNo: number): { index: number; total: number; prev: number | null; next: number | null } | null {
  const at = order.indexOf(rowNo);
  if (at < 0) return null;
  return { index: at + 1, total: order.length, prev: at > 0 ? order[at - 1] : null, next: at < order.length - 1 ? order[at + 1] : null };
}

// ---- How a row relates to the page map ----------------------------------------------------------------------------------

/**
 * How a row relates to the scan. `matched`: the scan wrote its `resolve` (`source: "scan"`) and Claude was sure;
 * `unsure`: the same, but Claude's confidence is below `lowConfidence`; `by_hand`: the plan describes the element itself;
 * `unbound`: nothing on the page was named for it; `not_check`: a row that asks nothing of an element.
 */
export type Binding = "matched" | "unsure" | "by_hand" | "unbound" | "not_check";

const locatorKeys = ["role", "name", "text", "alt", "label", "literal_id"] as const;
const targetsOf = (row: ChecklistRow): TargetRef[] => row.plan?.targets ?? (row.plan?.target ? [row.plan.target] : []);
const described = (target: TargetRef): boolean => locatorKeys.some((key) => (target[key] ?? "") !== "");

export function bindingOf(row: ChecklistRow): Binding {
  const plan = row.plan;
  if (!plan || plan.row_class !== "check") return "not_check";
  const scanned = Object.values(row.resolve ?? {}).some((entry) => entry?.source === "scan");
  if (scanned) return plan.confidence < lowConfidence ? "unsure" : "matched";
  const spec = checkKindSpec[(plan.check_kind ?? "") as CheckKind];
  if (spec !== undefined && !spec.needsElement) return "not_check";
  const targets = targetsOf(row);
  if (targets.length === 0 || targets.every((target) => !described(target) && !target.element)) return "unbound";
  return targets.every((target) => target.element) ? "unbound" : "by_hand";
}

/**
 * Pick an element of the page map for the element at `index` of a row: the target becomes that element (its code, kind, name and part
 * of the page, as the server rebuilds them from the map), whatever it was before. The way of finding it is not a choice any more.
 */
export function withPicked(plan: RowPlan, index: number, element: Pick<ScanElement, "id" | "role" | "name" | "within">): RowPlan {
  const target: TargetRef = { element: element.id, role: element.role || null, name: element.name || null, ...(element.within ? { within: element.within } : {}) };
  return withTargetAt(plan, index, (single) => ({ ...single, target }));
}

// ---- What was found on the page ---------------------------------------------------------------------------------------

export type ResolveKind = "found" | "not_found" | "several_found" | "not_read" | "missing_setting" | "by_hand" | "not_applicable";
export type ResolveTag = { kind: ResolveKind; label: string; tone: Tone };

/** The tag for one screen of `row.resolve` (spec 2.8). */
export function resolveTag(entry: ResolveEntry | undefined): ResolveTag | null {
  if (!entry) return null;
  if (entry.count === 1) return { kind: "found", label: "Found on the page", tone: "success" };
  if (entry.reason === "kind_not_supported") return { kind: "by_hand", label: "No automatic check yet", tone: "muted" };
  if (entry.reason === "not_applicable") return { kind: "not_applicable", label: "Not checked on mobile", tone: "muted" };
  if (entry.reason === "source_rejected") return { kind: "missing_setting", label: "A setting is missing", tone: "warning" };
  if (typeof entry.count === "number" && entry.reason !== "resolve_missing") return entry.count === 0 ? { kind: "not_found", label: "Not found on the page", tone: "warning" } : { kind: "several_found", label: `${entry.count} elements match`, tone: "warning" };
  return { kind: "not_read", label: "Page could not be read", tone: "warning" };
}

/** The screens a plan runs on: mobile is skipped for a kind that needs a mouse. */
const screensOf = (plan: RowPlan | null): Viewport[] => (isKind(plan?.check_kind) && checkKindSpec[plan.check_kind].desktopOnly ? ["desktop"] : [...viewports]);

/**
 * The tag of the worst screen: a problem a person can fix comes before "page could not be read"; on a tie desktop comes
 * first. The label ends with " (desktop)" or " (mobile)" when only that screen has a problem.
 */
function worstProblem(row: ChecklistRow): ResolveTag | null {
  const found = viewports.map((screen) => ({ screen, tag: resolveTag(row.resolve?.[screen]) })).filter((item): item is { screen: Viewport; tag: ResolveTag } => item.tag?.tone === "warning");
  if (found.length === 0) return null;
  const worst = found.find((item) => item.tag.kind !== "not_read") ?? found[0];
  return { ...worst.tag, label: found.length === 1 ? `${worst.tag.label} (${worst.screen})` : worst.tag.label };
}

/** One tag for the table: by-hand wins, then the worst screen with a problem, otherwise found. Only for an automatic check that was looked for. */
export function rowResolveTag(row: ChecklistRow, plan: RowPlan | null = row.plan): ResolveTag | null {
  if (plan?.row_class !== "check" || !row.resolve) return null;
  const tags = viewports.map((screen) => resolveTag(row.resolve?.[screen])).filter((tag): tag is ResolveTag => tag !== null);
  return tags.find((tag) => tag.kind === "by_hand") ?? worstProblem(row) ?? tags.find((tag) => tag.tone === "success") ?? tags[0] ?? null;
}

export type PartView = { index: number; phrase: string; text: string; tag: ResolveTag; problem: boolean; /** The stored picture of the element, when the scan wrote one. */ crop: CropRef | null; name: string | null };

/** The line of one element of a multi-target row: its words, what matched. `phrase` comes from the plan's element at the same place (parts are in plan order). */
export function partView(part: ResolvePart, index: number, target: TargetRef | null | undefined): PartView {
  const tag = resolveTag({ count: part.count, tag: part.tag, name: part.name }) ?? { kind: "not_read" as const, label: "Page could not be read", tone: "warning" as Tone };
  const phrase = targetPhrase(target) ?? partsWords.elementFallback(index + 1);
  const said = part.count === 1 ? partsWords.found(part.tag, part.name ? clip(part.name, 80) : null)
    : part.count === 0 ? partsWords.none
    : typeof part.count === "number" ? partsWords.several(part.count)
    : partsWords.unread;
  return { index, phrase, text: partsWords.line(index + 1, phrase, said), tag, problem: part.count !== 1, crop: part.crop ?? null, name: part.name ?? null };
}

/** One line for each element of the entry, or null when the entry has no `parts` (a row with one element). */
export function partViews(entry: ResolveEntry | undefined, plan: RowPlan | null): PartView[] | null {
  if (!entry?.parts || entry.parts.length < 2) return null;
  const list = plan ? targetList(plan) : [];
  return entry.parts.map((part, index) => partView(part, index, list[index]));
}

/** One sentence per screen for the row sheet (spec 3.6), starting with "Desktop: " or "Mobile: ". */
export function foundSentence(entry: ResolveEntry | undefined, screen: Viewport): string {
  const prefix = screen === "desktop" ? "Desktop: " : "Mobile: ";
  if (!entry) return `${prefix}not looked for yet.`;
  if (entry.parts && entry.parts.length > 1 && !entry.reason) {
    const bad = entry.parts.filter((part) => part.count !== 1).length;
    return `${prefix}${bad === 0 ? partsWords.summaryAll(entry.parts.length) : partsWords.summaryBad(bad, entry.parts.length)}`;
  }
  if (entry.reason === "kind_not_supported") return `${prefix}there is no automatic check for this yet. The row is marked as to be checked by hand.`;
  if (entry.reason === "not_applicable") return `${prefix}not checked. Hover needs a mouse.`;
  if (entry.reason === "source_rejected") return `${prefix}this check is not complete. Fill in its settings below.`;
  if (entry.count === 1) {
    if (entry.tag === "page") return `${prefix}read the page "${clip(entry.name ?? "", 80)}".`;
    if (entry.tag === "carousel") return `${prefix}found the slider.`;
    if (entry.tag === "network") return `${prefix}found the data request.`;
    return entry.name ? `${prefix}found 1 ${tagWord(entry.tag)}: "${clip(entry.name, 80)}".` : `${prefix}found 1 ${tagWord(entry.tag)}.`;
  }
  if (typeof entry.count === "number" && entry.reason !== "resolve_missing") {
    if (entry.count === 0) {
      if (entry.tag === "network") return entry.requests && entry.requests.length > 0 ? `${prefix}choose which data request to delay or block, under Settings for this check.` : `${prefix}the page made no data request that could be seen.`;
      return `${prefix}nothing on the page matches. Check the words for typing mistakes, capital letters and extra spaces; they must match exactly.`;
    }
    return `${prefix}${entry.count} elements match, so the check cannot tell which one you mean. Say which part of the page it is in, or find it in a more specific way.`;
  }
  return `${prefix}the page could not be read this time (it took too long or the browser stopped). You do not need to change this row: the check looks for the element again when it runs. Looking again before approval is only possible after a row of the plan was changed and saved.`;
}

// ---- Filtering and what needs a look -----------------------------------------------------------------------------

export type AttentionKind = "not_complete" | "not_found" | "several_found" | "not_read" | "missing_setting" | "unsure" | "unbound" | "unsure_bind" | "not_planned" | "left_for_you";
export type AttentionItem = { kind: AttentionKind; level: "fix" | "look"; text: string };

const platformReasons = new Set(["analysis_failed", "low_confidence", "agent_task_mutating", "literal_id_not_in_source", "params_not_allowed", "target_missing"]);

/**
 * Why a person should look at a row (spec 2.8), one item per cause. Level fix: the row cannot be checked as it is.
 * Level look: it can stay as it is. A row without a plan has none.
 */
export function attentionItems(row: ChecklistRow, plan: RowPlan | null = row.plan, map = false): AttentionItem[] {
  if (!plan) return [];
  const items: AttentionItem[] = [];
  const gap = planGap(plan, row);
  if (gap) items.push({ kind: "not_complete", level: "fix", text: `Not complete: ${gap}` });
  if (plan.row_class === "check" && row.resolve) {
    const problem = worstProblem(row);
    if (problem && !(gap && problem.kind === "missing_setting")) items.push({ kind: problem.kind as AttentionKind, level: problem.kind === "not_read" ? "look" : "fix", text: problem.label });
  }
  if (row.plan_source !== "human" && samePlan(plan, row.plan)) {
    const reason = plan.row_class === "manual" ? plan.manual_reason : null;
    if ((reason === null || reason === "low_confidence") && (plan.confidence < lowConfidence || reason === "low_confidence")) {
      // A row matched to an element of the page map says how unsure Claude was about that element; any other row keeps the old words.
      if (bindingOf(row) === "unsure") items.push({ kind: "unsure_bind", level: "look", text: bindWords.unsure(plan.confidence) });
      else items.push({ kind: "unsure", level: "look", text: "Claude was not sure" });
    }
    if (reason === "analysis_failed") items.push({ kind: "not_planned", level: "look", text: "Claude could not plan this row" });
    else if (reason && platformReasons.has(reason) && reason !== "low_confidence") items.push({ kind: "left_for_you", level: "look", text: sentenceCase(manualReasonLabels[reason]) });
  }
  // With a page map, a check row that names no element of it and has no search result is not matched yet: it must be fixed (a pick, or "Find the other elements").
  if (map && plan.row_class === "check" && !row.resolve && (bindingOf(row) === "unbound" || bindingOf(row) === "by_hand") && !items.some((item) => item.kind === "not_complete")) items.push({ kind: "unbound", level: "fix", text: bindWords.unbound });
  return items;
}

export const attentionReasons = (row: ChecklistRow, plan: RowPlan | null = row.plan): string[] => attentionItems(row, plan).map((item) => item.text);

/**
 * The two counts of the next-step card in state resolved. A row counts as not found when the server's `unresolved_rows` rule
 * lists it (that rule, and the approve dialog, exempt `attribute_literal`) or when the table shows it as "Not found" / "Found more than once".
 * The card and the table then say the same.
 */
export function cardFoundCounts(rows: readonly ChecklistRow[], summary: Pick<ApprovalSummary, "unmatched" | "notRead">): { notFound: number; notRead: number } {
  const notRead = new Set(summary.notRead);
  const missing = new Set(summary.unmatched.filter((rowNo) => !notRead.has(rowNo)));
  for (const row of rows) if (attentionItems(row, row.plan).some((item) => item.kind === "not_found" || item.kind === "several_found")) missing.add(row.row_no);
  return { notFound: missing.size, notRead: summary.notRead.length };
}

/** From the SAVED plan only: a draft never moves a row. */
export function attentionLevel(row: ChecklistRow, map = false): "fix" | "look" | null {
  const items = attentionItems(row, row.plan, map);
  if (items.some((item) => item.level === "fix")) return "fix";
  return items.length ? "look" : null;
}

/** True for a row with something to look at, or whose unsaved edit has a gap (that only decides the "Needs a look" filter, never the order). */
export function needsLook(row: ChecklistRow, drafts: Drafts, map = false): boolean {
  if (attentionLevel(row, map) !== null) return true;
  const draft = drafts[row.row_no];
  return !!draft && planGap(draft, row) !== null;
}

export const areaOptions = (rows: readonly ChecklistRow[]): string[] => [...new Set(rows.map((row) => row.area).filter(Boolean))].sort((a, b) => a.localeCompare(b));
export const pageOptions = (rows: readonly ChecklistRow[]): string[] => [...new Set(rows.map((row) => row.page).filter(Boolean))].sort((a, b) => a.localeCompare(b));

export type RowFilter = { rowClass: RowClass | "all"; page: string; area: string; reason: string; attention: boolean; search: string; order: "attention" | "file" };
export const noFilter: RowFilter = { rowClass: "all", page: "", area: "", reason: "", attention: false, search: "", order: "attention" };

const fold = (text: string): string => text.normalize("NFD").replace(/\p{M}/gu, "").replaceAll("đ", "d").replaceAll("Đ", "D").toLowerCase();

/** Case and accent insensitive (đ counts as d) over the row number, page, area, item, content, label and the plan's sentence. */
export function matchesSearch(row: ChecklistRow, plan: RowPlan | null, query: string): boolean {
  const wanted = fold(query.trim());
  if (wanted === "") return true;
  if (/^\d+$/.test(wanted) && String(row.row_no) === wanted) return true;
  const text = [row.page, row.area, row.item, row.content, row.label, planSentence(plan)].map(fold).join("\n");
  return text.includes(wanted);
}

/** One option for each reason that occurs among the By-hand rows of the edited plan, the most rows first: value = the reason code, label = its short plain form and the number of rows. */
export function byHandReasonOptions(rows: readonly ChecklistRow[], drafts: Drafts): { value: string; label: string; count: number }[] {
  const counts = planCounts(rows, drafts).byReason;
  return Object.entries(counts).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([value, count]) => ({ value, label: `${manualReasonShort[value] ?? humanize(value)} (${count})`, count }));
}

export function filterRows(rows: readonly ChecklistRow[], drafts: Drafts, filter: RowFilter, map = false): ChecklistRow[] {
  return rows.filter((row) => {
    const plan = planOf(row, drafts);
    if (filter.rowClass !== "all" && plan?.row_class !== filter.rowClass) return false;
    if (filter.page && row.page !== filter.page) return false;
    if (filter.area && row.area !== filter.area) return false;
    if (filter.reason && !(plan?.row_class === "manual" && (plan.manual_reason ?? "other") === filter.reason)) return false;
    if (filter.attention && !needsLook(row, drafts, map)) return false;
    return !filter.search || matchesSearch(row, plan, filter.search);
  });
}

/** The rows to show: filtered, then rows that need a fix, rows worth a look, the rest (order "attention", saved plan only) or file order. */
export function visibleRows(rows: readonly ChecklistRow[], drafts: Drafts, filter: RowFilter, map = false): ChecklistRow[] {
  const kept = filterRows(rows, drafts, filter, map);
  const rank = (row: ChecklistRow): number => {
    if (filter.order === "file") return 0;
    const level = attentionLevel(row, map);
    return level === "fix" ? 0 : level === "look" ? 1 : 2;
  };
  return kept.map((row) => ({ row, rank: rank(row) })).sort((a, b) => a.rank - b.rank || a.row.row_no - b.row.row_no).map((item) => item.row);
}

/** `manual` is the rows to check by hand: the rows with nothing to check (`noQuestion`) are not in it. `byReason` has every manual reason, `no_question` too, so the reason filter finds them. */
export type PlanCounts = { total: number; check: number; agent: number; manual: number; noQuestion?: number; unplanned: number; attention: number; fix: number; look: number; analysisFailed: number; byReason: Record<string, number> };

/** Classes and reasons from the edited plan; "needs a look" from the saved plan. */
export function planCounts(rows: readonly ChecklistRow[], drafts: Drafts, map = false): PlanCounts {
  const counts: PlanCounts = { total: rows.length, check: 0, agent: 0, manual: 0, noQuestion: 0, unplanned: 0, attention: 0, fix: 0, look: 0, analysisFailed: 0, byReason: {} };
  for (const row of rows) {
    const plan = planOf(row, drafts);
    if (!plan) counts.unplanned += 1;
    else {
      if (plan.row_class === "manual") {
        const reason = plan.manual_reason ?? "other";
        counts.byReason[reason] = (counts.byReason[reason] ?? 0) + 1;
        if (reason === noQuestionReason) counts.noQuestion = (counts.noQuestion ?? 0) + 1;
        else counts.manual += 1;
      } else counts[plan.row_class] += 1;
    }
    if (row.plan?.row_class === "manual" && row.plan.manual_reason === "analysis_failed") counts.analysisFailed += 1;
    const level = attentionLevel(row, map);
    if (level) counts[level] += 1;
  }
  counts.attention = counts.fix + counts.look;
  return counts;
}

/** The estimate of one run: one page load for every screen an automatic check runs on (checklist_renderer.py:274; hover kinds have no mobile test, :357). */
export function pageLoads(rows: readonly ChecklistRow[], drafts: Drafts): number {
  let loads = 0;
  for (const row of rows) {
    const plan = planOf(row, drafts);
    if (plan?.row_class === "check" && isKind(plan.check_kind)) loads += checkKindSpec[plan.check_kind].desktopOnly ? 1 : 2;
  }
  return loads;
}

// ---- Approval ----------------------------------------------------------------------------------------------------

/** `unmatched` follows `unresolved_rows`; use it in state resolved only (before that no row has an entry). `notRead` is the part of it where the page was never read. */
export type ApprovalSummary = { check: number; agent: number; manual: number; noQuestion?: number; unmatched: number[]; notRead: number[]; byHand: number; runs: number | null;
  /** Only for a checklist with a page map: how many rows were matched against the scan, and when the page was scanned (ISO time, null when the server gave none). */
  scan?: { matched: number; at: string | null };
};

/**
 * Mirror of application/checklist_execution.py:242-263: what the person is about to approve, and the rows that did not match exactly one element.
 * `scan` is the scan status of a checklist that has a page map (pass null for one that has none): it adds the count of rows matched against it and its time.
 */
export function approvalSummary(rows: readonly ChecklistRow[], resolve: Pick<ResolveStatus, "batches_total"> | null, scan: Pick<ScanStatus, "scanned_at"> | null = null): ApprovalSummary {
  const summary: ApprovalSummary = { check: 0, agent: 0, manual: 0, noQuestion: 0, unmatched: [], notRead: [], byHand: 0, runs: resolve ? resolve.batches_total : null };
  if (scan) summary.scan = { matched: rows.filter((row) => row.plan?.row_class === "check" && Object.values(row.resolve ?? {}).some((entry) => entry?.source === "scan")).length, at: scan.scanned_at };
  for (const row of rows) {
    const plan = row.plan;
    if (!plan) continue;
    if (plan.row_class === "manual" && plan.manual_reason === noQuestionReason) summary.noQuestion = (summary.noQuestion ?? 0) + 1;
    else summary[plan.row_class] += 1;
    if (plan.row_class !== "check") continue;
    if (viewports.some((screen) => row.resolve?.[screen]?.reason === "kind_not_supported")) { summary.byHand += 1; continue; }
    if (!isKind(plan.check_kind) || plan.check_kind === "attribute_literal") continue;
    const open = screensOf(plan).filter((screen) => { const entry = row.resolve?.[screen]; return entry?.reason !== "not_applicable" && (!entry || entry.count !== 1); });
    if (open.length === 0) continue;
    summary.unmatched.push(row.row_no);
    if (open.every((screen) => { const entry = row.resolve?.[screen]; return !entry || resolveTag(entry)?.kind === "not_read"; })) summary.notRead.push(row.row_no);
  }
  return summary;
}

/** The lines of the approve dialog (spec 3.10). A line whose count is 0 is left out, except the first. */
export function approvalLines(summary: ApprovalSummary, minutes: [number, number] | null, agent: AgentLimit): string[] {
  const lines = [summary.check > 0 ? `${plural(summary.check, "row is", "rows are")} checked automatically, on desktop and on mobile${minutes ? ` (${aboutMinutes(minutes)})` : ""}.` : "No row is checked automatically."];
  const agentLine = agentRunLine(summary.agent, agent);
  if (agentLine) lines.push(agentLine);
  if (summary.manual > 0) lines.push(`${plural(summary.manual, "row stays", "rows stay")} with a person and ${summary.manual === 1 ? "is" : "are"} marked as to be checked by hand.`);
  if ((summary.noQuestion ?? 0) > 0) lines.push(noQuestionApprove(summary.noQuestion ?? 0));
  if (summary.byHand > 0) lines.push(summary.byHand === 1 ? "1 of the automatic rows has no automatic check yet; it is also marked as to be checked by hand." : `${summary.byHand} of the automatic rows have no automatic check yet; they are also marked as to be checked by hand.`);
  if (summary.scan) lines.push(approveWords.scanned(summary.scan.matched, scanTimeText(summary.scan.at)));
  return lines;
}

/** "25 Dec 2026 21:40" for the time of a scan ("just now" when the server gave none). The same words as the line under the journey (`scanTime` in `checklist-scan-model.ts`, which imports this file, so the rule is repeated here in one line). */
export function scanTimeText(iso: string | null, timeZone?: string): string {
  const date = iso ? new Date(iso) : null;
  if (!date || Number.isNaN(date.getTime())) return "just now";
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, ...(timeZone ? { timeZone } : {}) }).format(date).replace(",", "");
}

/** Is a second person needed to approve for this viewer? True unless the server said false (D16). */
export const needsSecondPerson = (viewer: Viewer): boolean => secondPersonNeeded(viewer.secondPersonRequired);

/** "May approve now" (D16): the role may approve (canDecide) and either the person is not an author or no second person is needed. */
export const mayApproveNow = (viewer: Viewer): boolean => viewer.canDecide === true && (viewer.isAuthor === false || !needsSecondPerson(viewer));

/** @deprecated Use `approvalLines`. Kept until the page stops calling it; the hash is ignored. */
export function approvalText(summary: ApprovalSummary, planHash?: string): string {
  void planHash;
  return approvalLines(summary, null, unknownAgentLimit).join(" ");
}

export type UnmatchedItem = { rowNo: number; label: string; kind: "not_found" | "not_read" };

export function unmatchedItems(rows: readonly ChecklistRow[], rowNos: readonly number[]): UnmatchedItem[] {
  const notRead = new Set(approvalSummary(rows, null).notRead);
  const byNumber = new Map(rows.map((row) => [row.row_no, row]));
  return rowNos.map((rowNo): UnmatchedItem => {
    const row = byNumber.get(rowNo);
    return { rowNo, label: row ? rowResolveTag(row)?.label ?? "" : "", kind: row && notRead.has(rowNo) ? "not_read" : "not_found" };
  });
}

export const unionRows = (a: readonly number[], b: readonly number[]): number[] => [...new Set([...a, ...b])].sort((x, y) => x - y);
export const withoutRows = (list: readonly number[], removed: readonly number[]): number[] => list.filter((rowNo) => !removed.includes(rowNo));

// ---- State: what is polled, what can be pressed ---------------------------------------------------------------------

/** The page only polls an aggregate endpoint while the control plane is still working. `resolving` is true between "find the elements" and `resolved`. */
export function shouldPollChecklist(state: ChecklistState, resolving: boolean = false): boolean {
  return state === "analyzing" || state === "running" || (state === "analyzed" && resolving);
}

/** The states in which `PUT /rows` is accepted (a running checklist answers 409 `checklist_running`). */
export const canEditRows = (state: ChecklistState): boolean => state === "analyzed" || state === "resolved" || state === "approved" || state === "done";

export type ActionInput = { state: ChecklistState; dirty: number; busy: boolean; planHash: string | null; resolvedPlanHash: string | null; errorCells: number; looking?: boolean };
export type Actions = { analyze: boolean; save: boolean; resolve: boolean; approve: boolean; run: boolean; rerunFailed: boolean; download: boolean };

/** Which buttons are enabled. A button that stays enabled wrongly only earns a refusal from the control plane. While the search runs (`looking`) nothing can be saved or searched again. */
export function actionsFor({ state, dirty, busy, planHash, resolvedPlanHash, errorCells, looking = false }: ActionInput): Actions {
  const clean = !busy && dirty === 0;
  return {
    analyze: !busy && state === "parsed",
    save: !busy && !looking && dirty > 0 && canEditRows(state),
    resolve: clean && !looking && state === "analyzed",
    approve: clean && state === "resolved" && planHash !== null && planHash === resolvedPlanHash,
    run: clean && state === "approved",
    rerunFailed: clean && state === "done" && errorCells > 0,
    download: state === "done",
  };
}

/** @deprecated Use `stateView(state).label`. */
export const stateLabels: Record<ChecklistState, string> = Object.fromEntries((Object.keys(stateWords) as ChecklistState[]).map((state) => [state, stateWords[state].label])) as Record<ChecklistState, string>;

/** @deprecated Use `listNextStep(state)`. */
export const nextStep: Record<ChecklistState, string> = Object.fromEntries((Object.keys(stateWords) as ChecklistState[]).map((state) => [state, stateWords[state].next])) as Record<ChecklistState, string>;

// ---- Saving and locking --------------------------------------------------------------------------------------------------

/** What a save does to the checklist, in a sentence (spec 3.7); null when nothing follows. `looking` is the search running in state analyzed. */
export function saveConsequence(state: ChecklistState, looking: boolean = false, secondPerson: boolean = true): string | null {
  if (state === "analyzed" && looking) return "The page is being read for the plan as it was. You can save when that has finished; the elements must then be found again.";
  if (state === "resolved") return "After saving, the elements must be found on the page again before anyone can approve.";
  if (state === "approved") return `Saving cancels the approval. The elements must be found again and ${approverWords.approvedAgain(secondPerson)}.`;
  if (state === "done") return "Saving cancels the approval. The results and the filled file are hidden until the changed plan has been approved and run.";
  return null;
}

/** The edit costs the right to approve only when a second person is needed and the viewer may approve now (D16). */
export const losesApproval = (viewer: Viewer): boolean => needsSecondPerson(viewer) && mayApproveNow(viewer);

/** The question before a save that has a price (spec 3.7); null saves at once. */
export function saveWarning(state: ChecklistState, viewer: Viewer): { title: string; text: string; confirm: string } | null {
  if (losesApproval(viewer)) return { title: "Save and give up approving?", text: "If you save, you become an author of this plan, and an author cannot approve it. Someone else will have to approve. To keep your right to approve, cancel and ask the author to make the change.", confirm: "Save anyway" };
  if (state === "approved") return { title: "Save and cancel the approval?", text: `This plan is approved. If you save this change the approval is cancelled: the elements must be found again and ${approverWords.approvedAgain(needsSecondPerson(viewer))} before the checks run.`, confirm: "Save and cancel the approval" };
  if (state === "done") return { title: "Save and start a new review?", text: "The results on this page belong to the approved plan. If you save this change the plan goes back to review: the results and the filled file are hidden until the changed plan has been approved and run.", confirm: "Save and start a new review" };
  return null;
}

export type PlanLock = { text: string; canUnlock: boolean };

/** Why the rows are locked, and whether the person may unlock them (spec 3.5, first match). */
export function planLock(state: ChecklistState, viewer: Viewer, unlocked: boolean): PlanLock | null {
  if (state === "parsed" || state === "analyzing" || state === "running") return null;
  if (viewer.canEdit === false) return { text: "Your role cannot change rows. Ask the author if something has to change.", canUnlock: false };
  if (unlocked) return null;
  if (state === "approved") return { text: "This plan is approved, so the rows are locked. Changing a row cancels the approval.", canUnlock: true };
  if (state === "done") return { text: "These rows produced the results, so they are locked. Changing a row starts a new review.", canUnlock: true };
  if (state === "resolved" && losesApproval(viewer)) return { text: "The rows are locked for you. If you save a change you become an author and can no longer approve.", canUnlock: true };
  return null;
}

export const canEditNow = (state: ChecklistState, viewer: Viewer, unlocked: boolean): boolean => canEditRows(state) && viewer.canEdit !== false && planLock(state, viewer, unlocked) === null;

// ---- Planning again -----------------------------------------------------------------------------------------------------

const replanStates: ReadonlySet<ChecklistState> = new Set(["analyzed", "resolved", "approved", "done"]);

/** "Plan again with Claude" is offered once a plan exists and is not being run, and only to someone who may edit (`viewer.can_edit` is true; unknown is not enough). */
export const canReplan = (state: ChecklistState, viewer: Viewer): boolean => replanStates.has(state) && viewer.canEdit === true;

/** How many rows go to Claude (every row not changed by a person) and how many are kept, counted from the rows held on this page. */
export function replanCounts(rows: readonly Pick<ChecklistRow, "plan_source">[]): { send: number; keep: number } {
  const keep = rows.filter((row) => row.plan_source === "human").length;
  return { send: rows.length - keep, keep };
}

/** Why the button is off, or null. Unsaved edits and a running search both make the answer stale. */
export function replanLock(input: { unsaved: number; looking: boolean }): string | null {
  if (input.unsaved > 0) return replanWords.lockedUnsaved;
  if (input.looking) return replanWords.lockedLooking;
  return null;
}

/** D20: the one line that says what happened to the page, or null (an older server sends no `page`, or `off` with no reason: show nothing). */
export function pageReadLine(analysis: Pick<AnalysisStatus, "page" | "page_reason" | "batches"> | null): string | null {
  if (!analysis) return null;
  switch (analysis.page) {
    case "pending": return pageReadWords.reading;
    case "read": return pageReadWords.read;
    case "partial": {
      const batches = analysis.batches ?? [];
      return pageReadWords.partial(batches.filter((batch) => batch.page === "read").length, batches.length);
    }
    case "missing": return pageReadWords.missing;
    case "off":
      if (!analysis.page_reason) return null;
      if (analysis.page_reason === "not_asked") return pageReadWords.notAsked;
      if (analysis.page_reason === "target_origin_not_allowed") return pageReadWords.originNotAllowed;
      if (analysis.page_reason === "disabled") return pageReadWords.disabled;
      return pageReadWords.neutral;
    default: return null;
  }
}

/** A planning again that finished while some group of rows got no usable answer from Claude (batch failed): those rows keep their earlier plan. */
export function replanPartial(state: ChecklistState, analysis: Pick<AnalysisStatus, "state" | "replan" | "batches" | "checklist_state"> | null): boolean {
  if (state !== "analyzed" || !analysis || analysis.replan !== true || analysis.state === "failed" || analysis.checklist_state !== "analyzed") return false;
  return (analysis.batches ?? []).some((batch) => batch.state === "failed");
}

/**
 * The notice for a planning-again that stopped part-way. Only the latest request counts: `state: "failed"` with `replan: true`
 * while the checklist is back in Analysed. A first planning that failed leaves the checklist in Parsed and is shown by the card,
 * so a failed answer is told apart by `checklist_state`, never by `state` alone. Null reason = the server gave none.
 */
export function replanFailure(state: ChecklistState, analysis: Pick<AnalysisStatus, "state" | "replan" | "failure_reason" | "checklist_state"> | null, storedReason: string | null): { reason: string | null } | null {
  if (state !== "analyzed" || !analysis) return null;
  if (analysis.state !== "failed" || analysis.replan !== true || analysis.checklist_state !== "analyzed") return null;
  return { reason: analysis.failure_reason ?? storedReason };
}

/** The one line that says why a row cannot be edited (spec 3.6); null when it can be, and has a plan. */
export function editOffReason(input: { state: ChecklistState; viewer: Viewer; unlocked: boolean; hasPlan: boolean }): string | null {
  if (input.state === "running") return "You cannot change rows while the checks are running.";
  if (input.viewer.canEdit === false) return "Your role cannot change rows.";
  if (planLock(input.state, input.viewer, input.unlocked) !== null) return "The rows are locked. Close this row and press Edit the plan to change it.";
  if (!input.hasPlan) return "Not planned yet. Let Claude plan the checks first.";
  return null;
}

// ---- The next-step card ------------------------------------------------------------------------------------------------

export type GuideAction = "plan" | "check_again" | "find" | "review_fix" | "review_look" | "show_checks" | "copy_link" | "approve" | "run" | "download";
export type GuideButton = { action: GuideAction; label: string; href?: string };
export type Guide = {
  step: number;
  turn: "you" | "working" | "other" | "done";
  eyebrow: string;
  title: string;
  lines: string[];
  progress: { name: string; label: string; percent: number } | null;
  primary: GuideButton | null;
  secondary: GuideButton[];
  links: { label: string; href: string }[];
};
/** What the two scan cards need: rows matched by the scan, check rows, rows worth a look, rows the "find" button would still look for. */
export type MapGuide = { matched: number; checks: number; uncertain: number; unfound: number };
export type GuideInput = {
  state: ChecklistState;
  looking: boolean;
  unsaved: number;
  viewer: Viewer;
  readiness: Readiness;
  rowCount: number;
  counts: PlanCounts | null;
  notFound: number;
  notRead: number;
  groups: number | null;
  loads: number | null;
  targetUrl: string;
  analysis: { done: number; total: number } | null;
  stalled: boolean;
  /** Set only for a checklist that has a page map (`mapGuide`); null or absent means planned without one, and the card is what it was before page scans. */
  map?: MapGuide | null;
  search: { done: number; total: number } | null;
  run: { done: number; total: number } | null;
  agentWaiting: number;
  agent: AgentLimit;
  failureReason: string | null;
  outcomes: RowOutcomeCounts | null;
  exportUrl: string;
};

/** The lines that say what was found on the page for the automatic checks (spec 3.4). `a` automatic checks, `u` not found or found twice, `m` page not read. */
export function foundLines(checks: number, notFound: number, notRead: number): string[] {
  if (checks === 0) return ["No row is checked automatically."];
  const lines: string[] = [];
  const noun = checks === 1 ? "automatic check" : "automatic checks";
  if (notFound === 0 && notRead === 0) lines.push(checks === 1 ? "The 1 automatic check was found on the page." : `All ${checks} automatic checks were found on the page.`);
  if (notFound > 0) lines.push(`For ${notFound} of the ${checks} ${noun} the element was not found, or was found more than once.`);
  if (notRead > 0) lines.push(`The page could not be read for ${notRead} of the ${checks} ${noun}. They are looked for again when the checks run.`);
  return lines;
}

const saveFirst = "Save or discard your changes first. Both buttons are in the bar at the bottom of the screen.";
const progressOf = (name: string, state: { done: number; total: number } | null, unit: [string, string], tail: string = ""): Guide["progress"] =>
  !state || state.total <= 0 ? { name, label: "Starting...", percent: 0 } : { name, label: `${state.done} of ${state.total} ${state.total === 1 ? unit[0] : unit[1]}${tail}`, percent: Math.max(0, Math.min(100, Math.round((state.done / state.total) * 100))) };
const eyebrowOf = (step: number, turn: Guide["turn"]): string => (turn === "done" ? "Step 6 of 6 · Finished" : `Step ${step} of 6 · ${{ you: "Your turn", working: "Working", other: "Waiting for someone else" }[turn]}`);

/** Everything the next-step card shows, in the binding order of spec 3.4: base card by state, then the unsaved rule, then counts and durations. */
export function guideFor(input: GuideInput): Guide {
  const { state, viewer, counts } = input;
  const a = counts?.check ?? 0;
  const b = counts?.agent ?? 0;
  const c = counts?.manual ?? 0;
  const q = counts?.noQuestion ?? 0;
  const x = counts?.fix ?? 0;
  const y = counts?.look ?? 0;
  const searchMinutes = input.groups !== null ? aboutMinutes(minutesForGroups(input.groups)) : null;
  const planMinutes = aboutMinutes(minutesForPlanning(input.rowCount));
  const loads = input.loads ?? a * 2;
  const make = (step: number, turn: Guide["turn"], title: string, lines: (string | false | null | undefined)[], extra: Partial<Pick<Guide, "progress" | "primary" | "secondary" | "links">> = {}): Guide => ({
    step, turn, eyebrow: eyebrowOf(step, turn), title, lines: lines.filter((line): line is string => !!line), progress: extra.progress ?? null, primary: turn === "working" ? null : extra.primary ?? null, secondary: extra.secondary ?? [], links: extra.links ?? [],
  });
  const fixButton: GuideButton[] = x > 0 ? [{ action: "review_fix", label: `Review the ${plural(x, "row that needs", "rows that need")} a fix` }] : [];
  const lookButton: GuideButton[] = y > 0 ? [{ action: "review_look", label: `Show the ${plural(y, "row", "rows")} worth a look` }] : [];
  const planLine = `Claude planned ${plural(input.rowCount, "row", "rows")}: ${plural(a, "automatic check", "automatic checks")}, ${plural(b, "AI suggestion", "AI suggestions")} (advice only), ${c} by hand${q > 0 ? `, ${noQuestionPlanned(q)}` : ""}.`;
  const fixLine = x > 0 ? (x === 1 ? "1 row needs a fix before it can be checked." : `${x} rows need a fix before they can be checked.`) : null;
  const lookLine = y > 0 ? (y === 1 ? "1 more row is worth a look but needs no fix: Claude was not sure, or left it for you. You can leave it as it is." : `${y} more rows are worth a look but need no fix: Claude was not sure, or left them for you. You can leave them as they are.`) : null;
  const whatToCheck = a > 0 || b > 0 ? `What to check: the ${[a > 0 ? plural(a, "automatic check", "automatic checks") : null, b > 0 ? plural(b, "AI task", "AI tasks") : null].filter(Boolean).join(" and the ")}. Does each sentence say what the row means? The by-hand rows need no decision.` : null;
  const found = foundLines(a, input.notFound, input.notRead);
  const approveButtons: GuideButton[] = [...(a > 0 ? [{ action: "show_checks" as const, label: `Show the ${plural(a, "automatic check", "automatic checks")}` }] : []), ...fixButton];
  const reviewButtons: GuideButton[] = [...fixButton, ...lookButton];
  const map = input.map ?? null;
  const mapTitle = map ? (map.uncertain > 0 ? scanWords.uncertainTitle(map.uncertain) : scanWords.approveTitle) : null;
  const mapLines = map ? [scanWords.matched(map.matched, map.checks), map.uncertain > 0 && scanWords.uncertainBody(map.uncertain)] : [];
  const mapButtons: GuideButton[] = map && map.uncertain > 0 ? [{ action: "review_look", label: scanWords.showRows(map.uncertain) }] : [];
  const needSecond = needsSecondPerson(viewer);
  const copy: GuideButton = { action: "copy_link", label: "Copy link for the second person" };
  const copyApprover: GuideButton = { action: "copy_link", label: needSecond ? copy.label : "Copy link for an approver" };

  let guide: Guide;
  if (state === "parsed") {
    if (viewer.canEdit === false) guide = make(2, "other", "Waiting for the author to plan the checks", ["Your role cannot start planning. The person who uploaded this checklist, a Project admin or a Tenant admin can."]);
    else if (input.readiness.ready === false) guide = make(2, "other", "Claude cannot plan the checks yet", [input.readiness.text, "Your rows are saved. Come back when this is fixed."], { primary: { action: "check_again", label: "Check again" }, links: input.readiness.fix === "settings" ? [{ label: "Open Vision settings", href: "/agent?settings=vision" }] : [] });
    else if (input.failureReason) guide = make(2, "you", "Claude could not plan the checks", [analysisFailureText(input.failureReason), "Nothing was changed. Your rows are still here."], { primary: { action: "plan", label: "Try again" } });
    else guide = make(2, "you", "Let Claude plan how each row is checked", [`We read ${plural(input.rowCount, "row", "rows")} from your file. Claude, an AI model, reads the text of each row and proposes how to check it: automatically, by the AI agent (advice only), or by hand.`, `Planning takes ${planMinutes}. ${findWords.beforeApproval(needSecond)}`, input.readiness.ready === true && "Claude is connected and allowed to receive checklist text."], { primary: { action: "plan", label: "Plan the checks with Claude" } });
  } else if (state === "analyzing") {
    guide = make(2, "working", "Claude is planning the checks", [
      `This takes ${planMinutes}. You can leave this page: the work continues, and the page updates by itself while it is open.`,
      input.stalled && "Nothing has moved for 5 minutes, which is longer than usual. You can keep waiting or leave. If it stays like this, ask the person who runs this platform to check the Claude connection.",
    ], { progress: progressOf("Analysis progress", input.analysis, ["row planned", "rows planned"]) });
  } else if (state === "analyzed") {
    if (input.looking) guide = make(3, "working", "Looking on the page for the elements", [
      `${searchMinutes ? `This takes ${searchMinutes}. ` : ""}It only opens and reads ${input.targetUrl}; nothing on the website is changed.`,
      "You can look through the rows meanwhile. A change can be saved when this has finished, and the elements must then be found again.",
      "You can leave this page. Open it again to continue.",
    ], { progress: progressOf("Resolve progress", input.search, ["part done", "parts done"]), secondary: reviewButtons });
    else if (viewer.canEdit === false) guide = make(3, "other", "The author is still preparing the plan", ["Nothing for you to do yet. This page updates by itself while it is open."]);
    else if (a > 0 && map !== null && map.unfound > 0) guide = make(3, "you", scanWords.unmatchedTitle(map.unfound), [planLine, fixLine, lookLine, scanWords.matched(map.matched, map.checks), `For the other ${plural(map.unfound, "row", "rows")}, we open ${input.targetUrl} in a test browser and look for the elements.${searchMinutes ? ` This takes ${searchMinutes}.` : ""} It only reads the page; nothing on the website is changed.`], { primary: { action: "find", label: scanWords.findOther(map.unfound) }, secondary: reviewButtons });
    else if (a > 0) guide = make(3, "you", "Review the plan, then find the elements", [planLine, fixLine, lookLine, `The elements are the buttons, links, images and texts your rows talk about. Next we open ${input.targetUrl} in a test browser about ${plural(loads, "time", "times")} (once for each automatic check, on desktop and on mobile) and look for them.${searchMinutes ? ` This takes ${searchMinutes}.` : ""} It only reads the page; nothing on the website is changed.`], { primary: { action: "find", label: "Find the elements on the page" }, secondary: reviewButtons });
    else guide = make(3, "you", "Review the plan", [planLine, fixLine, lookLine, "No row is checked automatically, so there is nothing to find on the page."], { primary: { action: "find", label: "Continue to approval" }, secondary: reviewButtons });
  } else if (state === "resolved") {
    if (mayApproveNow(viewer)) guide = make(4, "you", mapTitle ?? "Check the plan and approve it", [viewer.isAuthor === true ? "You prepared this plan yourself. Read it through once more: no check runs until you approve it." : viewer.isAuthor === false && "Someone else prepared this plan. No check runs until you approve it.", ...mapLines, whatToCheck, ...found, needSecond && viewer.canEdit !== false && "Do not change rows yourself: whoever saves a change becomes an author and can no longer approve. Ask the author to make the change."], { primary: { action: "approve", label: map ? scanWords.approve : "Approve plan" }, secondary: map ? [...mapButtons, ...fixButton] : approveButtons });
    else if (viewer.isAuthor === true && needSecond) guide = make(4, "other", "Ask a second person to approve", ["You prepared this plan, so you cannot approve it yourself. Send this page to someone who did not upload, plan or edit this checklist. They need the Reviewer, Project admin or Tenant admin role.", "Check the plan before you send it.", ...mapLines, ...found, "No second person yet? A Tenant admin can add people in Admin.", "This page updates by itself when they approve, while it is open."], { primary: copy, secondary: reviewButtons });
    else if (viewer.canDecide === false) guide = make(4, "other", "Waiting for approval", [`Your role cannot approve. Someone with the Reviewer, Project admin or Tenant admin role${needSecond ? " who did not prepare this plan" : ""} has to approve it.`], { primary: copyApprover });
    else guide = make(4, "you", mapTitle ?? "Check the plan and approve it", [...mapLines, whatToCheck, ...found, needSecond && "The person who approves must not be the one who uploaded, planned or edited this checklist."], { primary: { action: "approve", label: map ? scanWords.approve : "Approve plan" }, secondary: map ? [...mapButtons, ...fixButton] : approveButtons });
  } else if (state === "approved") {
    if (viewer.canRun === false) guide = make(5, "other", "Approved. Waiting for someone to start the checks", ["Your role cannot start the checks. The person who uploaded this checklist, a Project admin or a Tenant admin can. This page updates by itself while it is open."], { primary: { action: "copy_link", label: "Copy link" } });
    else guide = make(5, "you", "Run the checks", [
      a > 0 ? `The plan is approved. ${plural(a, "row is", "rows are")} checked on ${input.targetUrl}, on a desktop screen (1280x720) and a mobile screen (390x844). The page is opened about ${plural(loads, "time", "times")}, two at a time.${searchMinutes ? ` This takes ${searchMinutes}.` : ""}` : "The plan is approved. No row is checked automatically.",
      agentRunLine(b, input.agent),
    ], { primary: { action: "run", label: "Run on desktop and mobile" } });
  } else if (state === "running") {
    const finished = !!input.run && input.run.total > 0 && input.run.done >= input.run.total;
    const progress = progressOf("Run progress", input.run, ["part done", "parts done"]);
    if (progress && finished && input.agentWaiting > 0) progress.label = `All automatic checks finished. Waiting for the AI agent (${rowsOf(input.agentWaiting)}).`;
    guide = make(5, "working", "The checks are running", [
      `${searchMinutes ? `The automatic checks take ${searchMinutes}. ` : ""}Results appear in the Results tab as they finish.`,
      b > 0 && "The AI agent then works on its rows; each can take a few minutes.",
      "You can leave this page. Open it again to see the results.",
    ], { progress });
  } else {
    const o = input.outcomes;
    const first = o ? (o.checks > 0 ? `${o.passed} of the ${plural(o.checks, "automatic check", "automatic checks")} passed.` : "No row was checked automatically.") : null;
    const rest = o ? [o.failed > 0 && `${o.failed} failed.`, o.error > 0 && `${o.error} could not be checked.`, o.waiting > 0 && `${o.waiting} not run yet.`, o.agent > 0 && `${o.agent} with an AI suggestion (advice only).`, o.by_hand > 0 && `${o.by_hand} by hand.`].filter(Boolean) : [];
    const outcomeLine = first ? [first, ...rest].join(" ") : null;
    guide = make(6, "done", "Results are ready", [outcomeLine, "The file is your original with the two result columns filled in. What was in those columns is replaced."], { primary: { action: "download", label: "Download the filled file", href: input.exportUrl } });
  }

  if (input.unsaved > 0 && (state === "analyzed" || state === "resolved" || state === "approved" || state === "done")) {
    const line = input.looking && state === "analyzed" ? "Your changes are kept. You can save them when the page has been read. Both buttons are in the bar at the bottom of the screen." : saveFirst;
    guide = {
      ...guide,
      title: state === "analyzed" && !input.looking && viewer.canEdit !== false ? "Review the plan" : guide.title,
      lines: state === "done" ? [...guide.lines, line] : [line],
      primary: guide.primary?.action === "download" ? guide.primary : null,
      secondary: [],
      links: [],
    };
  }
  return guide;
}

// ---- Results -----------------------------------------------------------------------------------------------------

export const resultStatuses: readonly ResultStatus[] = ["pass", "fail", "error", "na", "manual", "not_run", "agent_advisory"];
export const resultLabels: Record<ResultStatus, { label: string; hint: string; tone: Tone }> = resultStatusWords;

/** A sentence for a `detail.code` (spec 2.10); an unknown code names itself; the agent's own note has no sentence. */
export function codeSentence(code: string, scanned = false): string {
  if (scanned && Object.hasOwn(scannedCodeWords, code)) return scannedCodeWords[code];
  return Object.hasOwn(codeWords, code) ? codeWords[code] : `Reason code: ${code}`;
}

/**
 * The sentence for the cell's `detail.code`, then the run's own message as page text (cut), or null. `scanned` is true for a row whose element
 * was matched against the page scan: for that row "not found" says the element changed since the scan; a row described by hand keeps the old words.
 */
export function cellNote(cell: ResultCell, scanned = false): string | null {
  const code = typeof cell.detail?.code === "string" ? cell.detail.code : null;
  const message = typeof cell.detail?.message === "string" && cell.detail.message !== "" ? clip(cell.detail.message) : null;
  const sentence = code ? codeSentence(code, scanned) : "";
  return [sentence, message ? `${resultWords.reported}${message}` : ""].filter(Boolean).join(" ") || null;
}

/** What the AI agent said about a row, only for an AI suggestion (spec 2.10, last paragraph). */
export function agentNote(cell: ResultCell): string | null {
  if (cell.status !== "agent_advisory") return null;
  const status = typeof cell.detail?.assessment_status === "string" ? cell.detail.assessment_status : null;
  const summary = typeof cell.detail?.summary === "string" ? cell.detail.summary : "";
  const parts = [status && Object.hasOwn(assessmentWords, status) ? assessmentWords[status] : "", summary ? clip(summary, 200) : ""].filter(Boolean);
  return parts.length > 0 ? parts.join(" ") : null;
}

/** `automatic` and `automaticPass` count only the results of automatic checks that can pass or fail (pass, fail, error, not run). */
export type ResultCounts = Record<ResultStatus, number> & { total: number; automatic: number; automaticPass: number };

/** Counts over every cell. "Passed" is `pass` only: a `agent_advisory` cell never adds to it. */
export function summarizeResults(rows: readonly ChecklistResultRow[]): ResultCounts {
  const counts = { pass: 0, fail: 0, error: 0, na: 0, manual: 0, not_run: 0, agent_advisory: 0, total: 0, automatic: 0, automaticPass: 0 } as ResultCounts;
  for (const row of rows) {
    for (const screen of viewports) {
      const cell = row.cells[screen];
      if (!cell) continue;
      counts[cell.status] += 1;
      counts.total += 1;
      if (row.row_class === "check" && (cell.status === "pass" || cell.status === "fail" || cell.status === "error" || cell.status === "not_run")) {
        counts.automatic += 1;
        if (cell.status === "pass") counts.automaticPass += 1;
      }
    }
  }
  return counts;
}

export type MatrixRow = ChecklistResultRow & { id: string; item: string; content: string; page: string; area: string; sentence: string; /** The row's elements were matched against the page scan. */ scanned?: boolean };

/** Was the row matched against the page scan: its search result says `source: "scan"` on some screen, or every element of its plan names an element code of the map. */
export function isScanned(row: ChecklistRow | undefined): boolean {
  if (!row?.plan || row.plan.row_class !== "check") return false;
  if (Object.values(row.resolve ?? {}).some((entry) => entry?.source === "scan")) return true;
  const targets = targetsOf(row);
  return targets.length > 0 && targets.every((target) => !!target.element);
}

/** Result rows with the row's own words (the results endpoint carries only the row number). */
export function joinResults(results: ChecklistResults, rows: readonly ChecklistRow[]): MatrixRow[] {
  const byNumber = new Map(rows.map((row) => [row.row_no, row]));
  return results.rows.map((row) => {
    const own = byNumber.get(row.row_no);
    return { ...row, id: String(row.row_no), item: own?.item ?? "", content: own?.content ?? "", page: own?.page ?? "", area: own?.area ?? "", sentence: planSentence(own?.plan ?? null), scanned: isScanned(own) };
  });
}

export type ResultFilter = ResultStatus | "all" | "problems";

/** `problems` is fail and run error, the cells a reviewer has to open. */
export function filterResults<T extends ChecklistResultRow>(rows: readonly T[], filter: ResultFilter): T[] {
  if (filter === "all") return [...rows];
  const wanted = (status: ResultStatus) => (filter === "problems" ? status === "fail" || status === "error" : status === filter);
  return rows.filter((row) => viewports.some((screen) => { const cell = row.cells[screen]; return cell !== undefined && wanted(cell.status); }));
}

export const errorCellCount = (results: ChecklistResults | null): number => (results ? summarizeResults(results.rows).error : 0);

/** The page of the run that produced a cell, or null when no run did. */
export const runHref = (cell: ResultCell): string | null => (cell.run_id ? `/runs/${cell.run_id}` : null);
/** The agent session behind a suggestion, or null. */
export const agentHref = (cell: ResultCell): string | null => (cell.session_id ? `/agent?vision=${encodeURIComponent(cell.session_id)}` : null);
/** A screenshot URL is only offered when the cell names an artifact and a run (`.png`, see `artifactDownloadUrl`). */
export const hasScreenshot = (cell: ResultCell): cell is ResultCell & { run_id: string; artifact_id: string } => !!cell.run_id && !!cell.artifact_id;

export type RowOutcome = "failed" | "error" | "waiting" | "passed" | "agent" | "by_hand" | "na";
export type RowOutcomeCounts = Record<RowOutcome, number> & { total: number; checks: number };

/** One outcome per row, worst first: any fail, then any error, any not run, any pass, any AI suggestion, any by hand, else does not apply. An AI suggestion is never a pass. */
export function rowOutcome(row: ChecklistResultRow): RowOutcome {
  const statuses = viewports.map((screen) => row.cells[screen]?.status).filter((status): status is ResultStatus => status !== undefined);
  for (const [status, outcome] of [["fail", "failed"], ["error", "error"], ["not_run", "waiting"], ["pass", "passed"], ["agent_advisory", "agent"], ["manual", "by_hand"]] as const) if (statuses.includes(status)) return outcome;
  return "na";
}

export function summarizeRows(rows: readonly ChecklistResultRow[]): RowOutcomeCounts {
  const counts: RowOutcomeCounts = { failed: 0, error: 0, waiting: 0, passed: 0, agent: 0, by_hand: 0, na: 0, total: rows.length, checks: 0 };
  for (const row of rows) {
    counts[rowOutcome(row)] += 1;
    if (row.row_class === "check") counts.checks += 1;
  }
  return counts;
}

export function verdict(counts: RowOutcomeCounts): { tone: Tone; headline: string; detail: string } {
  const a = counts.checks;
  let tone: Tone;
  let headline: string;
  if (counts.failed > 0) { tone = "danger"; headline = verdictWords.failed(counts.failed, a); }
  else if (counts.error > 0) { tone = "warning"; headline = verdictWords.error(counts.error); }
  else if (counts.waiting > 0) { tone = "warning"; headline = verdictWords.waiting(counts.waiting); }
  else if (a > 0) { tone = counts.by_hand === 0 && counts.agent === 0 ? "success" : "neutral"; headline = verdictWords.none(a); }
  else { tone = "neutral"; headline = verdictWords.noChecks; }
  const detail = ([[counts.failed, verdictWords.failedDetail], [counts.error, verdictWords.errorDetail], [counts.waiting, verdictWords.waitingDetail], [counts.passed, verdictWords.passedDetail], [counts.agent, verdictWords.agentDetail], [counts.by_hand, verdictWords.byHandDetail], [counts.na, verdictWords.naDetail]] as const)
    .filter(([n]) => n > 0).map(([n, say]) => say(n)).join(" · ");
  return { tone, headline, detail };
}

/** "problems" when any row failed or could not be checked, otherwise "all". */
export function defaultResultFilter(rows: readonly ChecklistResultRow[]): ResultFilter {
  return rows.some((row) => { const outcome = rowOutcome(row); return outcome === "failed" || outcome === "error"; }) ? "problems" : "all";
}

const cellsOf = (row: ChecklistResultRow): ResultCell[] => viewports.map((screen) => row.cells[screen]).filter((cell): cell is ResultCell => cell !== undefined);
const hasCode = (cell: ResultCell, code: string): boolean => cell.detail?.code === code;

/** Rows with a result that was not sent to the AI agent because of its rate limit. */
export const waitingForAgent = (rows: readonly ChecklistResultRow[]): number => rows.filter((row) => cellsOf(row).some((cell) => hasCode(cell, "rate_limited"))).length;
/** Rows whose AI result is waiting for the agent. */
export const agentQueued = (rows: readonly ChecklistResultRow[]): number => rows.filter((row) => cellsOf(row).some((cell) => cell.status === "not_run" && hasCode(cell, "agent_queued"))).length;

export type RetryPlan = { retryable: number; repeated: number; notFound: number; cannotRetry: number };

/**
 * What "Retry the checks that did not finish" does. All four count results (a row has two), not rows.
 * Mirrors `POST /runs { only_failed_batches: true }`: `application/checklist_execution.py:422-456`; a result that ended as an
 * error without a test name (code `source_rejected`, `checklist_execution.py:609-614`) is not retried.
 */
export function retryPlan(results: ChecklistResults | null): RetryPlan {
  const plan: RetryPlan = { retryable: 0, repeated: 0, notFound: 0, cannotRetry: 0 };
  if (!results) return plan;
  const entries = results.rows.flatMap((row) => cellsOf(row).map((cell) => ({ cell, agent: row.row_class === "agent" })));
  const retryable = (entry: { cell: ResultCell; agent: boolean }): boolean => entry.cell.status === "error" && (!!entry.cell.test_name || entry.agent);
  const parts = new Set(entries.filter((entry) => retryable(entry) && entry.cell.test_name && entry.cell.run_id).map((entry) => entry.cell.run_id));
  for (const entry of entries) {
    const { cell } = entry;
    if (retryable(entry)) {
      plan.retryable += 1;
      if (hasCode(cell, "target_unresolved")) plan.notFound += 1;
    } else if (cell.status === "error" && !cell.test_name && !entry.agent) plan.cannotRetry += 1;
    if (entry.agent ? retryable(entry) : !!cell.test_name && (retryable(entry) || (!!cell.run_id && parts.has(cell.run_id)))) plan.repeated += 1;
  }
  return plan;
}

/** Results of an earlier plan exist but are not shown (`infrastructure/persistence/checklist_repository.py:221-240`). */
export function resultsHidden(checklist: Pick<Checklist, "state" | "status_counts">): boolean {
  if (checklist.state === "running" || checklist.state === "done") return false;
  return Object.values(checklist.status_counts ?? {}).reduce((sum, n) => sum + n, 0) > 0;
}

// ---- Refusals ----------------------------------------------------------------------------------------------------

export type ReviewErrorView = ErrorView & { code?: string; rowNos?: number[]; settingsLink?: "vision" | "project"; reload?: boolean; openRow?: number };
type ErrorLike = { status: number; message: string; code?: string; detail?: Record<string, unknown> };

const visionSettingsCodes = ["vision_policy_disabled", "provider_not_claude_cli", "dom_transfer_not_accepted"];

/** Words for each refusal the review page can meet (spec 3.13). It shows what the server said and decides nothing. */
export function reviewErrorView(error: unknown, options: { action?: boolean } = {}): ReviewErrorView {
  const base = errorView(error);
  const failure = error as Partial<ErrorLike> | null;
  if (!failure || typeof failure.status !== "number") return base;
  const detail = failure.detail ?? {};
  const code = failure.code ?? (typeof detail.code === "string" ? detail.code : undefined);
  const rowNos = Array.isArray(detail.row_nos) ? detail.row_nos.filter((entry): entry is number => typeof entry === "number") : undefined;
  const rowNo = typeof detail.row_no === "number" ? detail.row_no : null;
  const extras = (words: RefusalWords) => ({ ...(code ? { code } : {}), ...(rowNos ? { rowNos } : {}), ...(words.reload ? { reload: true } : {}) });
  if (failure.status === 404 && options.action) return { title: notAllowedWrite.title, message: notAllowedWrite.message };
  if (failure.status === 409 && code) {
    if (Object.hasOwn(conflictWords, code)) {
      const words = conflictWords[code];
      return { title: words.title, message: words.message, ...extras(words), ...(code === "target_origin_not_allowed" ? { settingsLink: "project" as const } : {}) };
    }
    if (Object.hasOwn(blockers, code)) return { title: claudeBlockedTitle, message: blockers[code].text, code, ...(visionSettingsCodes.includes(code) ? { settingsLink: "vision" as const } : {}) };
    return { title: conflictFallbackTitle, message: failure.message ?? base.message, code };
  }
  if (failure.status === 422 && code && Object.hasOwn(unprocessableWords, code) && (code === "transfer_not_acknowledged" || code === "accept_unresolved_invalid")) {
    const words = unprocessableWords[code];
    return { title: words.title, message: words.message, ...extras(words) };
  }
  if (failure.status === 422 && code === "plan_rejected") {
    const reason = typeof detail.reason === "string" ? detail.reason : null;
    const sentence = reason && Object.hasOwn(planRejectedWords, reason) ? planRejectedWords[reason] : planRejectedOther(reason);
    return { title: unprocessableWords.rowTitle(rowNo), message: `${sentence}${unprocessableWords.rowSuffix}`, code, ...(rowNo !== null ? { rowNos: [rowNo], openRow: rowNo } : {}) };
  }
  if (failure.status === 422 && !code && typeof detail.reject_reason !== "string") return { title: unprocessableWords.validationList.title, message: unprocessableWords.validationList.message };
  return base;
}
