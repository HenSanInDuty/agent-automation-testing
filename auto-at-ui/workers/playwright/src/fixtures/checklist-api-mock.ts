import { readFileSync } from "node:fs";
import type { Page, Route } from "@playwright/test";
import type { AnalysisStatus, Checklist, ChecklistResultRow, ChecklistResults, ChecklistRow, ChecklistState, ChecklistSummary, ChecklistViewer, ResolveEntry, ResolveStatus, ResultCell, RowPlan, UploadPreview } from "../../../../apps/dashboard/app/checklist-types.js";

/*
 * Stand-in for `/api/v1/*` used by the checklist dashboard specs (phase 4 upload, phase 8 review and results).
 * The dashboard under test is a real one (`VISION_DASHBOARD_URL`); only the control plane is replaced. Every
 * reply can be overridden through the returned state, and every write is recorded for the spec to inspect.
 */

export const projectId = "00000000-0000-4000-8000-0000000000a1";
export const uploadId = "00000000-0000-4000-8000-0000000000b1";
export const checklistId = "00000000-0000-4000-8000-0000000000c1";

/**
 * Rule 2 (decision D17) as the mock knows it: the shared fixture lists a task and the word the rule refuses in it. The mock does not run the
 * rule; it answers for a task the fixture names, and accepts any task it does not name (the specs only send fixture tasks and the bulk task).
 */
const ruleVectors = (JSON.parse(readFileSync(new URL("../../../../packages/contracts/fixtures/checklist-agent-task-rule.json", import.meta.url), "utf8")) as { vectors: { task: string; refused: string | null }[] }).vectors;
export const ruleRefusal = (task: string | null | undefined): string | null => ruleVectors.find((vector) => vector.task === (task ?? "").trim())?.refused ?? null;

export const header = ["STT", "Trang", "Khu vực", "Item", "Nội dung", "Label", "Kết quả desktop", "Kết quả mobile", "Ghi chú"];

export const preview: UploadPreview = {
  upload_id: uploadId,
  filename: "checklist.xlsx",
  sheets: [
    { name: "Home", hidden: false, header_row: 2, header, row_count: 196 },
    { name: "Archive", hidden: true, header_row: 1, header: ["Item", "Content", "PC", "Mobile"], row_count: 4 },
    { name: "Blank", hidden: false, header_row: null, header: [], row_count: 0 },
  ],
};

export const summary: ChecklistSummary = {
  id: checklistId, upload_id: uploadId, sheet_name: "Home", target_url: "https://fixture.test/", state: "parsed",
  created_by: "uploader@fixture.test", created_at: "2026-11-29T08:00:00Z", row_count: 196,
};

export const checklist: Checklist = {
  ...summary, column_map: {}, plan_hash: null, resolved_plan_hash: null, failure_reason: null,
  class_counts: {}, status_counts: {},
};

/** `body` is sent as the JSON body; for errors it is `{ detail: ... }` like the control plane's. */
export type Reply = { status: number; body?: unknown };

export type ChecklistApiState = {
  role: string;
  checklists: ChecklistSummary[];
  listReply: Reply | null;
  uploadReply: Reply | null;
  createReply: Reply | null;
  /** When set, the next upload waits for `releaseUpload()` so a spec can look at the loading state. */
  holdUpload: boolean;
  releaseUpload: () => void;
  holdList: boolean;
  releaseList: () => void;
  uploads: { projectId: string; filename: string; contentType: string; bytes: number }[];
  deletedUploads: string[];
  created: unknown[];
  // ---- Phase 8: the checklist `checklistId` through analysis, resolve, approval, runs and results.
  /** What `GET /checklists/{id}` answers; the handlers below move its `state` like the control plane does. */
  detail: Checklist;
  rows: ChecklistRow[];
  /** Replies that win over the scripted behaviour, per endpoint. */
  replies: Partial<Record<"detail" | "rows" | "analysis" | "edit" | "resolve" | "decision" | "runs" | "results", Reply>>;
  /** Polls that still answer "working" before the scripted work finishes (0 = the first poll finishes it). */
  analysisPolls: number;
  resolvePolls: number;
  resultsPolls: number;
  /** Rows whose resolve says not exactly one element; `decision` refuses them unless `accept_unresolved` names them. */
  problemRows: number[];
  reviewerIsAuthor: boolean;
  /** D16. "not_required" (the product default): viewer blocks and the list say `second_person_required: false`, an author may approve. "required": the fields say true and `reviewerIsAuthor` is refused with 409. "absent": an older server, the fields are left out and the refusal applies. */
  secondPerson: "not_required" | "required" | "absent";
  version: number;
  gets: { detail: number; rows: number; analysis: number; resolve: number; results: number };
  analysisGets: number;
  resolveGets: number;
  resultsGets: number;
  resolveStarted: boolean;
  analysisRequests: { body: unknown; key: string }[];
  edits: { rows: { row_no: number; plan: RowPlan }[] }[];
  resolveRequests: { key: string }[];
  decisions: Record<string, unknown>[];
  runRequests: { body: unknown; key: string }[];
  artifactRequests: string[];
  // ---- Checklist UX rebuild: all of these default to "unknown", so a spec opts in.
  /** Returned as `viewer` on `GET /checklists/{id}`; the key is left out when null (an older server). */
  viewer: ChecklistViewer | null;
  /** File name on the detail and on list items (null is sent as `filename: null`). */
  filename: string | null;
  /** `GET /vision/policy`, `GET /vision/providers`, `GET /test-generations/projects/{id}/policy`; null answers 404 (unknown). */
  visionPolicy: Reply | null;
  visionProviders: Reply | null;
  projectPolicy: Reply | null;
  /** `POST /decision` answers with the first entry and removes it; when empty the scripted behaviour applies. */
  decisionReplies: Reply[];
  /** `requested_by` of every analysis answer. */
  requestedBy: string;
  /** Merged into `status_counts` of the detail; a save from state done sets it to the counts of the old results. */
  statusCounts: Record<string, number>;
  /** Row n gets the page `pages[n % pages.length]`. */
  pages: string[];
  /** Rows whose resolve is `{ count: null, reason: "resolve_missing" }` on both screens. */
  notReadRows: number[];
  /** Rows whose resolve is `kind_not_supported` and whose results are manual (legacy data only). */
  legacyRows: number[];
  /** How many times `GET /checklists` (the list) was answered. */
  listGets: number;
  /**
   * "Plan again": `active` is true from the POST until the poll that ends it; `failWith` makes that end a failure (the checklist goes back to
   * Analysed with this `failure_reason`); `lastFailure` is what `GET /analysis` keeps answering in Analysed after such a failure.
   */
  replan: { active: boolean; failWith: string | null; lastFailure: string | null };
  /**
   * D20 page reading. `readPage` is the `read_page` of the last analysis request. `outcome` null: the answer follows the request (box ticked: `read`,
   * unticked: `off` + `not_asked`, still running: `pending`); a name makes the finished answer say that instead. `old` sends no page field at all.
   */
  pageRead: { readPage: boolean | null; outcome: PageOutcome | null };
  /**
   * The page scan (plan checklist-scan-first). `mode` "old" sends no `scan` field and answers 404 on `/page-map`: a server or a checklist from before
   * page scans. "none" is a new server whose checklist has no map. "done" and "partial" (desktop only) have a map: the check rows are matched to it
   * (plan targets carry `element`, `resolve` is written with `source: "scan"`) except `unmatched` (described by hand, no resolve) and `unsure`
   * (confidence 0.5). With none unmatched, finishing the analysis moves the checklist straight to "resolved" like the control plane. "empty" is a
   * finished scan that saw no element, "failed" one that failed with `reason`, "running" one that never ends. Answers of an analysis still
   * running say "running" for every mode but "old" and "none".
   */
  scan: { mode: ScanMode; unmatched: number[]; unsure: number[]; reason: string | null; /** Rows whose element is only on desktop (mobile has no picture and the element is not there). */ oneScreen?: number[]; /** Rows whose pictures do not load (the artifact route answers 404 for them). */ broken?: number[]; /** The page map has no element at all (a finished scan of a page with nothing selectable). */ emptyMap?: boolean; /** A marker value the map and its requests carry in keys the contract does not have (a backend that sent too much). */ leak?: string };
  /** Number of rows of the checklist; the default is the 196-row fixture. A spec that wants another size sets it before `seedChecklist`. */
  rowTotal: number;
  /** How many times `GET /page-map` was answered (with a map or with 404). */
  pageMapGets: number;
};

export type ScanMode = "old" | "none" | "running" | "done" | "partial" | "failed" | "empty";
export type PageOutcome = "read" | "partial" | "missing" | "not_asked" | "target_origin_not_allowed" | "disabled" | "source_rejected" | "old";

export const rowCount = 196;
export const problemRowNos = [3, 9];
const hashOf = (version: number) => `${"ab12".repeat(15)}${String(version).padStart(4, "0")}`;
const areas = ["Header", "Footer", "Hero", "Menu", "Banner"];
const checkKinds = ["text_present", "viewport_visible", "link_target_blank", "carousel_autoplay"] as const;

/**
 * Rows added for the several-elements and nothing-to-check cases (v4 prompt). `hover`: three elements, all found. `visible`: three elements, and
 * when the row is in `problemRows` the second one is not found on the page. `nothing`: a row with no question in it.
 */
export const multiRows = { hover: 191, visible: 192, nothing: 193 } as const;
export const multiTargets = {
  hover: [{ role: "link", name: "App Store" }, { role: "link", name: "Google Play" }, { text: "Giả Lập" }],
  visible: [{ role: "link", name: "Zalo" }, { role: "button", name: "Messenger" }, { text: "Hotline" }],
};

/** Rows of the four kinds of the page scan (phase 9): a page-level request check, an image, a link, a text that must match a field of a reply. */
export const newKindRows = { requestOk: 184, image: 185, link: 186, text: 188 } as const;

/** The plan the model proposes for row `n`: mostly checks, a few manual, agent and low-confidence rows. */
export function modelPlan(n: number): RowPlan {
  if (n === newKindRows.requestOk) return { row_no: n, row_class: "check", confidence: 0.9, check_kind: "request_ok", target: null, params: { url_pattern: "/api/" } };
  if (n === newKindRows.image) return { row_no: n, row_class: "check", confidence: 0.9, check_kind: "image_loaded", target: { role: "img", name: `Item ${n}` }, params: {} };
  if (n === newKindRows.link) return { row_no: n, row_class: "check", confidence: 0.9, check_kind: "link_ok", target: { role: "link", name: `Item ${n}` }, params: {} };
  if (n === newKindRows.text) return { row_no: n, row_class: "check", confidence: 0.9, check_kind: "api_text_match", target: { role: "heading", name: `Item ${n}` }, params: { url_pattern: "/api/items", field: "items[].title" } };
  if (n === multiRows.hover) return { row_no: n, row_class: "check", confidence: 0.9, check_kind: "cursor_on_hover", target: null, targets: multiTargets.hover, params: {} };
  if (n === multiRows.visible) return { row_no: n, row_class: "check", confidence: 0.9, check_kind: "viewport_visible", target: null, targets: multiTargets.visible, params: {} };
  if (n === multiRows.nothing) return { row_no: n, row_class: "manual", confidence: 0.9, manual_reason: "no_question" };
  if (n % 10 === 0 && n % 30 !== 0 && n % 40 !== 0) return { row_no: n, row_class: "manual", confidence: 0.8, manual_reason: "design_comparison" };
  if (n % 17 === 0) return { row_no: n, row_class: "agent", confidence: 0.7, agent_task: "Open the menu and read the labels." };
  if (n % 30 === 0) return { row_no: n, row_class: "manual", confidence: 0.8, manual_reason: "agent_task_mutating" };
  if (n % 40 === 0) return { row_no: n, row_class: "manual", confidence: 0.8, manual_reason: "needs_account" };
  if (n % 19 === 0) return { row_no: n, row_class: "manual", confidence: 0.4, manual_reason: "low_confidence" };
  if (n === 5) return { row_no: n, row_class: "check", confidence: 0.9, check_kind: "network_state", params: { url_pattern: "https://fixture.test/api/items", state: "loading", expect_text: "Loading" } };
  const check_kind = checkKinds[n % checkKinds.length];
  const params: Record<string, string | number | boolean> = check_kind === "text_present" ? { text: `Item ${n}` } : check_kind === "link_target_blank" ? { href_contains: "/home" } : check_kind === "carousel_autoplay" ? { interval_ms: 3000, pause_on_hover: true } : {};
  return { row_no: n, row_class: "check", confidence: 0.9, check_kind, target: { role: "link", name: `Item ${n}`, text: null }, params };
}

/** What differs per row besides the plan: the rows whose page could not be read, legacy rows, and the page names. */
export type RowShape = { notRead?: number[]; legacy?: number[]; pages?: string[]; scan?: { unmatched: number[]; unsure: number[]; oneScreen?: number[]; broken?: number[] } };
const hasMap = (state: ChecklistApiState) => state.scan.mode === "done" || state.scan.mode === "partial";
const shapeOf = (state: ChecklistApiState): RowShape => ({ notRead: state.notReadRows, legacy: state.legacyRows, pages: state.pages, ...(hasMap(state) ? { scan: { unmatched: state.scan.unmatched, unsure: state.scan.unsure, oneScreen: state.scan.oneScreen ?? [], broken: state.scan.broken ?? [] } } : {}) });

/** The id of the stored picture of an element on a screen. A "broken" element has pictures that the artifact route refuses (`crop-broken-...`). */
const cropId = (code: string, view: "desktop" | "mobile", broken = false) => `crop-${broken ? "broken-" : ""}${code}-${view}`;

/** What the control plane writes for a row the scan matched: the entry plus `source: "scan"`, the element code and the stored picture (the artifact route answers any id with a 1 px PNG). */
const scanned = (resolve: ChecklistRow["resolve"], code: string, shape: { oneScreen?: boolean; broken?: boolean } = {}): ChecklistRow["resolve"] => {
  if (!resolve) return resolve;
  const mark = (entry: ResolveEntry, view: "desktop" | "mobile"): ResolveEntry => entry.count !== 1 ? entry : entry.tag === "page" ? { ...entry, source: "scan" } : { ...entry, source: "scan", element: code, crop: { run_id: runId, artifact_id: cropId(code, view, shape.broken) }, facts: view === "desktop" ? { cursor: "pointer", target: "_blank", href_host: "fixture.test", href_path: "/item" } : {}, ...(entry.parts ? { parts: entry.parts.map((part, at) => ({ ...part, source: "scan" as const, element: `${code}-${at}` })) } : {}) };
  // An element that is only on desktop: on mobile the scan found nothing (count 0, no picture).
  const mobile = resolve.mobile && shape.oneScreen && resolve.mobile.count === 1 ? { count: 0 } : resolve.mobile;
  return { ...(resolve.desktop ? { desktop: mark(resolve.desktop, "desktop") } : {}), ...(mobile ? { mobile: mark(mobile, "mobile") } : {}) };
};

const networkRequests = ["https://fixture.test/api/items", "https://fixture.test/api/news"];

function resolveOf(n: number, plan: RowPlan, problems: number[], shape: RowShape = {}): ChecklistRow["resolve"] {
  if (plan.row_class !== "check") return null;
  if (shape.legacy?.includes(n)) return { desktop: { count: null, reason: "kind_not_supported" }, mobile: { count: null, reason: "kind_not_supported" } };
  if (shape.notRead?.includes(n)) return { desktop: { count: null, reason: "resolve_missing" }, mobile: { count: null, reason: "resolve_missing" } };
  if (plan.check_kind === "network_state") {
    const found = () => ({ count: 1, tag: "network", name: "2 request(s)", html_excerpt: networkRequests.join("\n"), requests: networkRequests });
    return { desktop: found(), mobile: found() };
  }
  // A page-level check: the document says the page was read (the title of the page), whether it came from a search or from the scan.
  if (plan.check_kind === "request_ok") return { desktop: { count: 1, tag: "page", name: "Fixture page" }, mobile: { count: 1, tag: "page", name: "Fixture page" } };
  if (plan.targets) {
    const broken = problems.includes(n);
    const parts = () => plan.targets!.map((item, at) => (broken && at === 1 ? { count: 0 } : { count: 1, tag: item.role === "button" ? "button" : item.text ? "span" : "a", name: item.name ?? item.text ?? "", html_excerpt: `<a href="/part-${at}">${item.name ?? item.text}</a>` }));
    const entry = () => { const list = parts(); const first = list.find((part) => part.count !== 1) ?? list[0]; return { ...first, parts: list }; };
    return { desktop: entry(), mobile: plan.check_kind === "cursor_on_hover" ? { count: null, reason: "not_applicable" } : entry() };
  }
  const one = (extra: object = {}) => ({ count: 1, tag: "a", name: `Item ${n}`, html_excerpt: `<a href="/item-${n}">Item ${n}</a>`, ...extra });
  if (n === 7) return { desktop: one({ html_excerpt: "<script>window.__pwned = true</script><b>x</b>" + "y".repeat(400) }), mobile: one() };
  if (problems.includes(n)) return { desktop: { count: n === 3 ? 2 : 1, tag: "a" }, mobile: { count: n === 9 ? 0 : 1 } };
  return { desktop: one(), mobile: one() };
}

export function buildRows(total: number = rowCount, analysed = false, problems: number[] = [], shape: RowShape = {}): ChecklistRow[] {
  const pages = shape.pages?.length ? shape.pages : ["Home"];
  return Array.from({ length: total }, (_, index) => {
    const n = index + 1;
    let plan = analysed ? modelPlan(n) : null;
    // With a page map every check row is matched to it, except the rows the spec names as described by hand.
    const viaScan = !!plan && !!shape.scan && plan.row_class === "check" && !shape.scan.unmatched.includes(n) && !shape.legacy?.includes(n) && !shape.notRead?.includes(n);
    if (plan && viaScan) {
      if (plan.target) plan = { ...plan, target: { ...plan.target, element: `e${n}` } };
      if (plan.targets) plan = { ...plan, targets: plan.targets.map((target, at) => ({ ...target, element: `e${n}-${at}` })) };
      if (shape.scan!.unsure.includes(n)) plan = { ...plan, confidence: 0.5 };
    }
    const byHand = !!plan && !!shape.scan && plan.row_class === "check" && shape.scan.unmatched.includes(n);
    return {
      id: `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`, row_no: n, page: pages[n % pages.length], area: areas[n % areas.length], item: `Item ${n}`, content: `Content of item ${n}`, label: `Label ${n}`,
      orig_desktop: "", orig_mobile: "", plan, plan_source: analysed ? "model" : null, edited_by: null, resolve: !plan || byHand ? null : viaScan ? scanned(resolveOf(n, plan, problems, shape), `e${n}`, { oneScreen: shape.scan?.oneScreen?.includes(n) ?? false, broken: shape.scan?.broken?.includes(n) ?? false }) : resolveOf(n, plan, problems, shape),
    };
  });
}

export function newChecklistApiState(): ChecklistApiState {
  return {
    role: "tenant_admin", checklists: [], listReply: null, uploadReply: null, createReply: null,
    holdUpload: false, releaseUpload: () => {}, holdList: false, releaseList: () => {},
    uploads: [], deletedUploads: [], created: [],
    detail: { ...checklist, row_count: rowCount }, rows: buildRows(), replies: {}, analysisPolls: 0, resolvePolls: 0, resultsPolls: 1,
    problemRows: [], reviewerIsAuthor: false, secondPerson: "not_required", version: 1, gets: { detail: 0, rows: 0, analysis: 0, resolve: 0, results: 0 },
    analysisGets: 0, resolveGets: 0, resultsGets: 0, resolveStarted: false,
    analysisRequests: [], edits: [], resolveRequests: [], decisions: [], runRequests: [], artifactRequests: [],
    viewer: null, filename: "checklist.xlsx", visionPolicy: null, visionProviders: null, projectPolicy: null, decisionReplies: [],
    requestedBy: "uploader@fixture.test", statusCounts: {}, pages: ["Home"], notReadRows: [], legacyRows: [], listGets: 0,
    replan: { active: false, failWith: null, lastFailure: null },
    pageRead: { readPage: null, outcome: null },
    scan: { mode: "old", unmatched: [], unsure: [], reason: null }, rowTotal: rowCount, pageMapGets: 0,
  };
}

/** A Vision policy that lets Claude plan checklists: text transfer accepted, the AI agent on, 5 rows per run. */
export const readyPolicy = {
  enabled: true, provider: "claude_cli", model: "claude-opus-5-5", raw_screenshot_transfer_accepted: false,
  codex: { input_mode: "dom_first", dom_transfer_accepted: true, dom_transfer_provider: "claude_cli", max_dom_elements: 200, max_dom_bytes: 100000 },
  max_steps: 20, max_screenshot_bytes: 1000000, max_session_seconds: 120, max_cost_usd: 0.25, max_requests_per_minute: 5, agent_loop_enabled: true,
};

/** Claude is connected, signed in and qualified. */
export const readyProviders = {
  items: [{ id: "claude_cli", display_name: "Claude", models: [{ id: "claude-opus-5-5", display_name: "Claude Opus" }], configured: true, supports_inline_images: false, bridge_readiness: { configured: true, online: true, authenticated: true, capabilities_qualified: true, model_access: "available", failure_code: null } }],
};

/** The same policy with the text transfer not accepted (a Tenant admin has not allowed it yet). */
export const notAcceptedPolicy = { ...readyPolicy, codex: { ...readyPolicy.codex, dom_transfer_accepted: false, dom_transfer_provider: null } };

/** Websites a project may test, as `GET /test-generations/projects/{id}/policy` answers. */
export const projectPolicyOf = (...origins: string[]) => ({ allowed_origins: origins, vision_max_hops: 3, vision_max_states: 20, vision_owned_test_target: false });

const classCounts = (rows: ChecklistRow[]) => rows.reduce<Record<string, number>>((all, row) => { const key = row.plan?.row_class; if (key) all[key] = (all[key] ?? 0) + 1; return all; }, {});

/** Put the checklist in `at` as the control plane would have left it (rows analysed, matched, approved, results ready). */
export function seedChecklist(state: ChecklistApiState, at: ChecklistState) {
  const analysed = at !== "parsed" && at !== "analyzing";
  state.rows = buildRows(state.rowTotal, analysed, state.problemRows, shapeOf(state));
  const matched = at === "resolved" || at === "approved" || at === "running" || at === "done";
  // The search fills what the scan could not match; before it only the scan's own documents are there.
  for (const row of state.rows) {
    if (!matched) { if (row.resolve?.desktop?.source !== "scan") row.resolve = null; }
    else if (!row.resolve && row.plan) row.resolve = resolveOf(row.row_no, row.plan, state.problemRows, shapeOf(state));
  }
  state.detail = { ...state.detail, row_count: state.rowTotal, state: at, plan_hash: analysed ? hashOf(state.version) : null, resolved_plan_hash: matched ? hashOf(state.version) : null, class_counts: classCounts(state.rows) };
  state.resultsGets = 0;
}

const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");
const cell = (status: ResultCell["status"], extra: Partial<ResultCell> = {}): ResultCell => ({ status, run_id: null, test_name: null, artifact_id: null, session_id: null, detail: {}, ...extra });
export const runId = "00000000-0000-4000-8000-0000000000d1";
export const sessionId = "00000000-0000-4000-8000-0000000000e1";
export const artifactId = "00000000-0000-4000-8000-0000000000f1";
export const pageMessage = "<script>window.__pwned = true</script> expected 'Logo' but the page shows nothing";

/** The matrix of the finished run: every one of the seven statuses appears in rows 1-8; other check rows pass. */
export function resultRows(rows: ChecklistRow[], legacy: number[] = []): ChecklistResultRow[] {
  const tested = (n: number, viewport: "desktop" | "mobile", status: ResultCell["status"], extra: Partial<ResultCell> = {}) => cell(status, { run_id: runId, test_name: `r${n}@${viewport}`, ...extra });
  return rows.map((row) => {
    const n = row.row_no;
    const plan = row.plan;
    const base = { row_no: n, row_class: plan?.row_class ?? "manual", check_kind: plan?.check_kind ?? null };
    if (plan?.row_class === "manual" && plan.manual_reason === "no_question") return { ...base, cells: { desktop: cell("na", { detail: { code: "no_question" } }), mobile: cell("na", { detail: { code: "no_question" } }) } };
    if (plan?.row_class === "manual") return { ...base, cells: { desktop: cell("manual", { detail: { code: "manual_row" } }), mobile: cell("manual", { detail: { code: "manual_row" } }) } };
    if (plan?.row_class === "agent") return { ...base, cells: { desktop: cell("agent_advisory", { session_id: sessionId, detail: { code: "agent_task_assessment" } }), mobile: cell("manual", { detail: { code: "agent_desktop_only" } }) } };
    if (legacy.includes(n)) return { ...base, cells: { desktop: cell("manual", { detail: { code: "kind_not_supported" } }), mobile: cell("manual", { detail: { code: "kind_not_supported" } }) } };
    if (n === 2) return { ...base, cells: { desktop: tested(n, "desktop", "fail", { artifact_id: artifactId, detail: { code: "assertion_failed", message: pageMessage } }), mobile: tested(n, "mobile", "pass") } };
    if (n === 4) return { ...base, cells: { desktop: tested(n, "desktop", "error", { detail: { code: "target_unresolved", message: pageMessage } }), mobile: tested(n, "mobile", "pass", { artifact_id: artifactId }) } };
    if (n === multiRows.hover) return { ...base, cells: { desktop: tested(n, "desktop", "pass"), mobile: cell("na", { detail: { code: "hover_on_mobile" } }) } };
    if (n === 6) return { ...base, cells: { desktop: tested(n, "desktop", "pass"), mobile: cell("na", { detail: { code: "hover_on_mobile" } }) } };
    if (n === 8) return { ...base, cells: { desktop: tested(n, "desktop", "not_run"), mobile: tested(n, "mobile", "not_run") } };
    return { ...base, cells: { desktop: tested(n, "desktop", "pass"), mobile: tested(n, "mobile", "pass") } };
  });
}

function resultsOf(state: ChecklistApiState, finished: boolean): ChecklistResults {
  const rows = resultRows(state.rows, state.legacyRows);
  const counts: Record<string, number> = {};
  for (const row of rows) for (const item of Object.values(row.cells)) counts[item.status] = (counts[item.status] ?? 0) + 1;
  return { checklist_state: finished ? "done" : "running", approval_id: "00000000-0000-4000-8000-0000000000aa", plan_hash: state.detail.plan_hash ?? hashOf(state.version), plan_current: true, runs_total: 10, runs_done: finished ? 10 : 0, counts, rows };
}

/** Rows the model is asked about: all of them for the first planning, only those not changed by a person when planning again. */
const sentRows = (state: ChecklistApiState): number => (state.replan.active ? state.rows.filter((row) => row.plan_source !== "human").length : state.rows.length);

/** `page`, `page_reason` and the batches (with their `page`) of an analysis answer; see `ChecklistApiState.pageRead`. */
function pageFields(state: ChecklistApiState, finished: boolean): Pick<AnalysisStatus, "batches"> & Partial<Pick<AnalysisStatus, "page" | "page_reason">> {
  const { readPage, outcome } = state.pageRead;
  const make = (pages: ("read" | "missing" | null)[], extra: Partial<AnalysisStatus> = {}) => ({
    batches: pages.map((page, index) => ({ batch_no: index, state: finished ? "completed" : "running", rows: state.rows.length, failure_reason: null, attempts: 1, input_tokens: 0, output_tokens: 0, classes: null, page })),
    ...extra,
  });
  if (outcome === "old") return { batches: [{ batch_no: 0, state: finished ? "completed" : "running", rows: state.rows.length, failure_reason: null, attempts: 1, input_tokens: 0, output_tokens: 0, classes: null }] };
  const chosen = outcome ?? (readPage === false ? "not_asked" : "read");
  if (chosen === "read") return make([finished ? "read" : null], finished ? { page: "read", page_reason: null } : { page: "pending", page_reason: null });
  if (chosen === "partial") return make(finished ? ["read", "missing", "read"] : [null, null, null], finished ? { page: "partial", page_reason: null } : { page: "pending", page_reason: null });
  if (chosen === "missing") return make([finished ? "missing" : null], { page: finished ? "missing" : "pending", page_reason: null });
  return make([null], { page: "off", page_reason: chosen });
}

/** The `scan` of an analysis answer; see `ChecklistApiState.scan`. Absent for an older server. */
function scanFields(state: ChecklistApiState, finished: boolean): Pick<AnalysisStatus, "scan"> | Record<string, never> {
  const { mode, reason } = state.scan;
  if (mode === "old") return {};
  const empty = { scanned_at: null, elements: 0, requests: 0, viewports: {}, truncated: false, reason: null };
  if (mode === "none") return { scan: { state: "none", ...empty } };
  if (mode === "running" || !finished) return { scan: { state: "running", ...empty, viewports: { desktop: true, mobile: false } } };
  const at = "2026-12-25T21:40:00Z";
  if (mode === "failed") return { scan: { state: "failed", ...empty, reason } };
  if (mode === "empty") return { scan: { state: "done", ...empty, scanned_at: at, viewports: { desktop: true, mobile: true } } };
  return { scan: { state: mode, scanned_at: at, elements: 412, requests: 38, viewports: { desktop: true, mobile: mode === "done" }, truncated: false, reason: null } };
}

const analysisOf = (state: ChecklistApiState, finished: boolean): AnalysisStatus => ({
  state: finished ? "completed" : "running", checklist_state: finished ? (hasMap(state) && state.detail.state === "resolved" ? "resolved" : "analyzed") : "analyzing", failure_reason: null, provider: "claude_cli", model: "claude-opus-5-5", prompt_version: "checklist-analysis-v7", requested_by: state.requestedBy, replan: state.replan.active,
  ...pageFields(state, finished),
  ...scanFields(state, finished),
  rows_total: sentRows(state), rows_done: finished ? sentRows(state) : 0,
});

/** `GET /page-map`: one element per row (with a picture for each screen) and a few data requests; null before any scan or on a checklist without a map. */
const targetsOfPlan = (plan: RowPlan) => plan.targets ?? (plan.target ? [plan.target] : []);

const mapElement = (code: string, name: string, state: ChecklistApiState, rowNo: number, role = "link") => {
  const both = state.scan.mode === "done" && !state.scan.oneScreen?.includes(rowNo);
  const broken = state.scan.broken?.includes(rowNo) ?? false;
  return {
    id: code, kind: role, role, name, region: "Footer", within: "contentinfo",
    screens: { desktop: { present: true, visible: true, unique: true }, ...(both ? { mobile: { present: true, visible: true, unique: true } } : {}) },
    selectable: true, crop: { desktop: { run_id: runId, artifact_id: cropId(code, "desktop", broken) }, ...(both ? { mobile: { run_id: runId, artifact_id: cropId(code, "mobile", broken) } } : {}) },
    preview: { cursor: "pointer", opens_new_tab: true, href_host: "fixture.test", href_path: "/item" },
  };
};

function pageMapOf(state: ChecklistApiState): Reply {
  if (!hasMap(state)) return { status: 404, body: { detail: "Checklist resource not found." } };
  const both = state.scan.mode === "done";
  // One element per check row (the elements of a row with several are `e<n>-<at>`), all links in the footer so the picker has siblings to offer.
  const elements = (state.scan.emptyMap ? [] : state.rows.filter((row) => row.plan?.row_class === "check")).flatMap((row) => row.plan?.targets
    ? row.plan.targets.map((target, at) => mapElement(`e${row.row_no}-${at}`, target.name ?? target.text ?? "", state, row.row_no, target.role === "button" ? "button" : "link"))
    : [mapElement(`e${row.row_no}`, `Item ${row.row_no}`, state, row.row_no)]);
  // Three data requests: one that answered, one that failed (its reply was not read, so no field names), one made with `fetch`.
  // `leak` makes the map carry a marker value in a key the contract does not have, on the map and on every request (a backend that sent too much): no screen may show it.
  const leak = state.scan.leak;
  const requests = [
    { id: "r1", method: "GET", path: "/api/items", status: 200, content_type: "application/json", kind: "xhr", screens: ["desktop", "mobile"], fields: ["items[].title", "items[].price"], body_read: true, ...(leak ? { sample: leak, body: { items: [{ title: leak }] } } : {}) },
    { id: "r2", method: "POST", path: "/api/cart", status: 500, content_type: "application/json", kind: "xhr", screens: ["desktop"], fields: [], body_read: false, ...(leak ? { sample: leak } : {}) },
    { id: "r3", method: "GET", path: "/api/news", status: 200, content_type: "application/json; charset=utf-8", kind: "fetch", screens: ["desktop", "mobile"], fields: ["news[].headline"], body_read: true, ...(leak ? { sample: leak } : {}) },
  ];
  return { status: 200, body: { scanned_at: "2026-12-25T21:40:00Z", truncated: false, viewports: { desktop: { w: 1280, h: 720, scanned: true, count: elements.length, unnamed: 0 }, ...(both ? { mobile: { w: 390, h: 844, scanned: true, count: elements.length, unnamed: 0 } } : {}) }, elements, requests, ...(leak ? { internal_note: leak } : {}) } };
}

const resolveStatusOf = (state: ChecklistApiState, finished: boolean): ResolveStatus => ({
  state: finished ? "completed" : state.resolveStarted ? "running" : "none", checklist_state: state.detail.state, failure_reason: null, resolved_plan_hash: state.detail.resolved_plan_hash,
  run_ids: state.resolveStarted ? [runId] : [], batches_total: 4, batches_done: finished ? 4 : 0,
});

/** Intercepts every request under `/api/v1/` on `page`. `origin` is the dashboard's origin (for CORS when the API URL differs). */
export async function installChecklistApi(page: Page, origin: string, state: ChecklistApiState = newChecklistApiState()): Promise<ChecklistApiState> {
  const cors = { "access-control-allow-origin": origin, "access-control-allow-credentials": "true", "access-control-allow-methods": "GET, POST, PUT, DELETE, OPTIONS", "access-control-allow-headers": "content-type, x-csrf-token, idempotency-key" };
  const reply = (route: Route, answer: Reply) => route.fulfill({ status: answer.status, json: answer.body ?? {}, headers: cors });
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^.*\/api\/v1/, "");
    const method = request.method();
    if (method === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    if (path === "/auth/me") return reply(route, { status: 200, body: { role: state.role, email: "reader@fixture.test", tenant_id: "fixture" } });
    if (path === "/auth/tenants") return reply(route, { status: 200, body: [] });
    if (path === "/projects") return reply(route, { status: 200, body: [{ id: projectId, name: "Fixture project", default_target: "web_ui" }] });
    if (path === "/checklists/uploads" && method === "POST") {
      const raw = request.postDataBuffer()?.toString("latin1") ?? "";
      state.uploads.push({
        projectId: /name="project_id"\r\n\r\n([^\r]*)/.exec(raw)?.[1] ?? "",
        filename: /name="file"; filename="([^"]*)"/.exec(raw)?.[1] ?? "",
        contentType: request.headers()["content-type"] ?? "",
        bytes: request.postDataBuffer()?.length ?? 0,
      });
      if (state.holdUpload) { state.holdUpload = false; await new Promise<void>((resolve) => { state.releaseUpload = resolve; }); }
      return reply(route, state.uploadReply ?? { status: 201, body: preview });
    }
    if (path.startsWith("/checklists/uploads/") && method === "DELETE") {
      state.deletedUploads.push(path.split("/").pop()!);
      return route.fulfill({ status: 204, headers: cors });
    }
    if (path === "/checklists" && method === "POST") {
      state.created.push(request.postDataJSON());
      return reply(route, state.createReply ?? { status: 201, body: { ...checklist, filename: state.filename } });
    }
    if (path === "/checklists" && method === "GET") {
      if (state.holdList) { state.holdList = false; await new Promise<void>((resolve) => { state.releaseList = resolve; }); }
      state.listGets += 1;
      const items = state.checklists.map((item) => ({ filename: state.filename, ...item }));
      return reply(route, state.listReply ?? { status: 200, body: { items, total: items.length, ...secondPersonField(state) } });
    }
    if (method === "GET" && (path === "/vision/policy" || path === "/vision/providers" || /^\/test-generations\/projects\/[^/]+\/policy$/.test(path))) {
      const held = path === "/vision/policy" ? state.visionPolicy : path === "/vision/providers" ? state.visionProviders : state.projectPolicy;
      return reply(route, held ?? { status: 404, body: { detail: "Not found." } });
    }
    if (/^\/runs\/[^/]+\/artifacts\/[^/]+$/.test(path) && method === "GET") {
      state.artifactRequests.push(path);
      if (/\/artifacts\/crop-broken-/.test(path)) return route.fulfill({ status: 404, json: { detail: "Artifact not found." }, headers: cors });
      return route.fulfill({ status: 200, body: png, contentType: "image/png", headers: cors });
    }
    const answer = reviewReply(state, path, method, request.headers()["idempotency-key"] ?? "", request.postData());
    if (answer) return reply(route, answer);
    return reply(route, { status: 404, body: { detail: "Checklist resource not found." } });
  });
  return state;
}

/** The D16 field the server adds, by mode (nothing for an older server). */
const secondPersonField = (state: ChecklistApiState): { second_person_required?: boolean } => state.secondPerson === "absent" ? {} : { second_person_required: state.secondPerson === "required" };
/** The viewer block as the server sends it: a field the spec set by hand wins. */
const viewerShown = (state: ChecklistApiState): ChecklistViewer => ({ ...secondPersonField(state), ...state.viewer! });
const conflict = (code: string, extra: object = {}): Reply => ({ status: 409, body: { detail: { code, ...extra } } });
const unresolvedOf = (rows: ChecklistRow[]) => rows.filter((row) => row.plan?.row_class === "check" && [row.resolve?.desktop, row.resolve?.mobile].some((entry) => entry && entry.count !== 1 && entry.reason !== "kind_not_supported" && entry.reason !== "not_applicable")).map((row) => row.row_no);

/** The phase 3-7 endpoints of `/checklists/{checklistId}`; null when the path is not one of them. */
function reviewReply(state: ChecklistApiState, path: string, method: string, key: string, raw: string | null): Reply | null {
  const found = /^\/checklists\/([^/]+)(\/.*)?$/.exec(path);
  if (!found || found[1] !== checklistId) return null;
  const rest = found[2] ?? "";
  const body = raw ? JSON.parse(raw) as Record<string, unknown> : {};
  const { detail } = state;
  if (rest === "" && method === "GET") {
    state.gets.detail += 1;
    const shown = { ...detail, filename: state.filename, status_counts: { ...detail.status_counts, ...state.statusCounts }, ...(state.viewer ? { viewer: viewerShown(state) } : {}) };
    return state.replies.detail ?? { status: 200, body: shown };
  }
  if (rest === "/page-map" && method === "GET") { state.pageMapGets += 1; return pageMapOf(state); }
  if (rest === "/rows" && method === "GET") { state.gets.rows += 1; return state.replies.rows ?? { status: 200, body: { items: state.rows, total: state.rows.length } }; }
  if (rest === "/analysis" && method === "POST") {
    state.analysisRequests.push({ body, key });
    state.pageRead.readPage = typeof body.read_page === "boolean" ? body.read_page : null;
    if (state.replies.analysis) return state.replies.analysis;
    if (detail.state === "running") return conflict("checklist_running");
    if (detail.state !== "parsed") {
      // Planning again (analyzed, resolved, approved, done): only rows not changed by a person are sent.
      if (!state.rows.some((row) => row.plan_source !== "human")) return conflict("nothing_to_replan");
      state.replan = { ...state.replan, active: true, lastFailure: null };
      state.detail = { ...detail, state: "analyzing", failure_reason: null };
      state.analysisGets = 0;
      return { status: 202, body: analysisOf(state, false) };
    }
    state.detail = { ...detail, state: "analyzing", failure_reason: null };
    state.analysisGets = 0;
    return { status: 202, body: analysisOf(state, false) };
  }
  if (rest === "/analysis" && method === "GET") {
    state.gets.analysis += 1;
    if (detail.state === "analyzing") {
      state.analysisGets += 1;
      if (state.analysisGets <= state.analysisPolls) return { status: 200, body: analysisOf(state, false) };
      if (state.replan.active) {
        const reason = state.replan.failWith;
        state.replan = { ...state.replan, active: false, lastFailure: reason };
        if (reason) {
          // The old plan stays; the checklist is back in Analysed with the reason.
          state.detail = { ...detail, state: "analyzed", failure_reason: reason };
          return { status: 200, body: { ...analysisOf(state, true), state: "failed", replan: true, failure_reason: reason } };
        }
        // Done: the plan changed (a new hash), so the search and the approval start again; the results already produced stay.
        state.version += 1;
        for (const row of state.rows) { if (row.plan_source !== "human") row.resolve = null; }
        state.detail = { ...detail, state: "analyzed", plan_hash: hashOf(state.version), resolved_plan_hash: null, failure_reason: null, class_counts: classCounts(state.rows) };
        return { status: 200, body: { ...analysisOf(state, true), replan: true } };
      }
      state.rows = buildRows(state.rowTotal, true, state.problemRows, shapeOf(state));
      // With a map every row matched: like the control plane, the checklist goes straight to "resolved" (no search to run).
      const settled = hasMap(state) && state.scan.unmatched.length === 0;
      state.detail = { ...detail, state: settled ? "resolved" : "analyzed", plan_hash: hashOf(state.version), resolved_plan_hash: settled ? hashOf(state.version) : null, class_counts: classCounts(state.rows) };
      return { status: 200, body: analysisOf(state, true) };
    }
    if (detail.state === "parsed") return { status: 200, body: { ...analysisOf(state, false), state: "none", checklist_state: "parsed", provider: null, model: null, prompt_version: null, requested_by: null, batches: [], rows_total: 0, rows_done: 0, failure_reason: detail.failure_reason } };
    if (detail.state === "analyzed" && state.replan.lastFailure) return { status: 200, body: { ...analysisOf(state, true), state: "failed", replan: true, failure_reason: state.replan.lastFailure } };
    return { status: 200, body: analysisOf(state, true) };
  }
  if (rest === "/rows" && method === "PUT") {
    const edit = body as { rows: { row_no: number; plan: RowPlan }[] };
    state.edits.push(edit);
    if (state.replies.edit) return state.replies.edit;
    if (detail.state === "running") return conflict("checklist_running");
    // D17: like the server, refuse an AI-agent task that rule 2 refuses (the first such row, in the order sent).
    for (const item of edit.rows) {
      const word = item.plan.row_class === "agent" ? ruleRefusal(item.plan.agent_task) : null;
      if (word) return { status: 422, body: { detail: { code: "plan_rejected", row_no: item.row_no, reason: "agent_task_mutating", word } } };
    }
    // Leaving state done hides the results: `status_counts` then still counts the old ones, so the page can say so.
    if (detail.state === "done") { state.statusCounts = {}; for (const row of resultRows(state.rows, state.legacyRows)) for (const item of Object.values(row.cells)) state.statusCounts[item.status] = (state.statusCounts[item.status] ?? 0) + 1; }
    for (const item of edit.rows) {
      const row = state.rows.find((entry) => entry.row_no === item.row_no);
      if (row) Object.assign(row, { plan: item.plan, plan_source: "human", edited_by: "reviewer@fixture.test" });
    }
    state.version += 1;
    // Rows that name an element of the page map (a code in every target): the control plane rebuilds their `resolve` from the map and, when
    // nothing else is left to look for, the checklist stays "resolved" (no search, no new run). Any other edit sends it back to "analyzed".
    const byMap = (plan: RowPlan) => plan.row_class !== "check" || (targetsOfPlan(plan).length > 0 && targetsOfPlan(plan).every((target) => !!target.element));
    if (hasMap(state) && detail.state === "resolved" && edit.rows.every((item) => item.plan.row_class === "check" && byMap(item.plan))) {
      const known = (pageMapOf(state).body as { elements: { id: string; name: string; role: string; crop: Partial<Record<"desktop" | "mobile", { run_id: string; artifact_id: string }>> }[] }).elements;
      for (const item of edit.rows) {
        const row = state.rows.find((entry) => entry.row_no === item.row_no);
        const first = known.find((element) => element.id === targetsOfPlan(item.plan)[0]?.element);
        if (!row || !first) continue;
        const entry = (view: "desktop" | "mobile"): ResolveEntry | undefined => (first.crop[view] ? { count: 1, tag: first.role === "button" ? "button" : "a", name: first.name, source: "scan", element: first.id, crop: first.crop[view], facts: {} } : { count: 0 });
        row.resolve = { desktop: entry("desktop")!, mobile: entry("mobile")! };
      }
      state.detail = { ...detail, state: "resolved", plan_hash: hashOf(state.version), resolved_plan_hash: hashOf(state.version), class_counts: classCounts(state.rows) };
      return { status: 200, body: { plan_hash: hashOf(state.version), state: "resolved", updated: edit.rows.length } };
    }
    // With a map, a check row now described by hand has no document until the search runs.
    if (hasMap(state)) for (const item of edit.rows) { const row = state.rows.find((entry) => entry.row_no === item.row_no); if (row && item.plan.row_class === "check" && !byMap(item.plan)) row.resolve = null; }
    state.resolveStarted = false;
    state.detail = { ...detail, state: "analyzed", plan_hash: hashOf(state.version), resolved_plan_hash: null, class_counts: classCounts(state.rows) };
    return { status: 200, body: { plan_hash: hashOf(state.version), state: "analyzed", updated: edit.rows.length } };
  }
  if (rest === "/resolve" && method === "POST") {
    state.resolveRequests.push({ key });
    if (state.replies.resolve) return state.replies.resolve;
    if (detail.state !== "analyzed") return conflict("resolve_stale");
    state.resolveStarted = true;
    state.resolveGets = 0;
    return { status: 202, body: resolveStatusOf(state, false) };
  }
  if (rest === "/resolve" && method === "GET") {
    state.gets.resolve += 1;
    if (detail.state === "analyzed" && state.resolveStarted) {
      state.resolveGets += 1;
      if (state.resolveGets <= state.resolvePolls) return { status: 200, body: resolveStatusOf(state, false) };
      // What the scan wrote stays; the search fills the rest (and writes no `source: "scan"`).
      for (const row of state.rows) if (row.resolve?.desktop?.source !== "scan") row.resolve = row.plan ? resolveOf(row.row_no, row.plan, state.problemRows, shapeOf(state)) : null;
      state.detail = { ...detail, state: "resolved", resolved_plan_hash: detail.plan_hash };
      return { status: 200, body: resolveStatusOf(state, true) };
    }
    return { status: 200, body: resolveStatusOf(state, detail.state !== "analyzed") };
  }
  if (rest === "/decision" && method === "POST") {
    state.decisions.push(body);
    if (state.decisionReplies.length) return state.decisionReplies.shift()!;
    if (state.replies.decision) return state.replies.decision;
    if (state.reviewerIsAuthor && state.secondPerson !== "not_required") return conflict("reviewer_is_author");
    if (body.plan_hash !== detail.plan_hash) return conflict("plan_changed");
    if (detail.state !== "resolved" || detail.resolved_plan_hash !== detail.plan_hash) return conflict("resolve_stale");
    const kept = Array.isArray(body.accept_unresolved) ? body.accept_unresolved as number[] : [];
    const blocked = unresolvedOf(state.rows).filter((no) => !kept.includes(no));
    if (blocked.length) return conflict("unresolved_rows", { row_nos: blocked });
    state.detail = { ...detail, state: "approved" };
    return { status: 200, body: { id: "00000000-0000-4000-8000-0000000000aa", checklist_id: checklistId, plan_hash: detail.plan_hash, approved: true, decided_by: "reviewer@fixture.test", reason: null, created_at: "2026-11-30T08:00:00Z", replayed: false } };
  }
  if (rest === "/runs" && method === "POST") {
    state.runRequests.push({ body, key });
    if (state.replies.runs) return state.replies.runs;
    if (detail.state !== "approved" && detail.state !== "done") return conflict("invalid_transition", { current: detail.state });
    state.detail = { ...detail, state: "running" };
    state.resultsGets = 0;
    return { status: 202, body: { checklist_state: "running", approval_id: "00000000-0000-4000-8000-0000000000aa", run_ids: [runId], batches_created: 10, replayed: false } };
  }
  if (rest === "/results" && method === "GET") {
    state.gets.results += 1;
    if (state.replies.results) return state.replies.results;
    if (detail.state !== "running" && detail.state !== "done") return conflict("no_results");
    if (detail.state === "running") {
      state.resultsGets += 1;
      if (state.resultsGets > state.resultsPolls) state.detail = { ...detail, state: "done" };
    }
    return { status: 200, body: resultsOf(state, state.detail.state === "done") };
  }
  return null;
}
