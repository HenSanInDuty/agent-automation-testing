import { bindingOf, pageReadLine, scanTimeText, viewports, type MapGuide } from "./checklist-review-model.ts";
import { checkKindSpec, pickerWords, scanWords, type CheckKind } from "./checklist-words.ts";
import type { AnalysisStatus, ChecklistRow, CropRef, PageMap, RowPlan, ScanElement, ScanRequest, ScanStatus, TargetRef, Viewport } from "./checklist-types.ts";

/*
 * Pure rules for the page scan (plan checklist-scan-first, phase 7): the line that says what the scan did, whether a
 * checklist has a page map at all, and how each check row relates to the map. Nothing here is a permission decision.
 * A checklist planned before page scans existed has no map; every rule here then answers "as before".
 */

/** The page map exists when the scan finished on at least one screen. Anything else (no `scan`, `none`, `running`, `failed`) is a checklist without one. */
export const hasPageMap = (scan: ScanStatus | null | undefined): boolean => scan?.state === "done" || scan?.state === "partial";

/** The server's fixed `reason` codes, folded to the three the screen words tell apart. */
const whyOf = (reason: string | null): string => {
  const code = reason === "not_in_time" ? "timeout" : reason === "run_failed" || reason === "run_missing" || reason === "map_invalid" || reason === "no_scan" ? "load_failed" : (reason ?? "");
  return scanWords.failedWhy[code] ?? "";
};

/** "25 Dec 2026 21:40". `timeZone` is for tests; a screen leaves it out and gets the browser's own. The rule lives in the review model (the approval line uses it too). */
export const scanTime = scanTimeText;

/**
 * The one line under the journey about the page, or null. With a `scan` answer it speaks of scanning; without one (an
 * older server) it is `pageReadLine` unchanged. A `none` scan on a page that was read keeps the old line too.
 */
export function scanLine(analysis: Pick<AnalysisStatus, "page" | "page_reason" | "batches" | "scan"> | null, timeZone?: string): string | null {
  const scan = analysis?.scan;
  if (!analysis || !scan) return pageReadLine(analysis);
  const when = scanTime(scan.scanned_at, timeZone);
  const done = Object.entries(scan.viewports).filter(([, ok]) => ok).map(([view]) => scanWords.views[view] ?? view);
  const missing = (Object.keys(scanWords.views) as Viewport[]).filter((view) => !scan.viewports[view]).map((view) => scanWords.views[view]);
  switch (scan.state) {
    case "running": return done.length === 1 && missing.length === 1 ? scanWords.runningViews(done[0], missing[0]) : scanWords.running;
    case "done":
    case "partial": {
      if (scan.elements === 0) return scanWords.empty;
      const line = scan.state === "done" || done.length === 0 || missing.length === 0 ? scanWords.done(scan.elements, scan.requests, when) : scanWords.partial(scan.elements, scan.requests, done.join(" and "), missing.join(" and "), when);
      return scan.truncated ? `${line} ${scanWords.truncated}` : line;
    }
    case "failed": return scan.reason === "nothing_scanned" ? scanWords.empty : scanWords.failed(whyOf(scan.reason));
    default:
      if (analysis.page === "pending") return scanWords.running;
      if (analysis.page !== "off") return pageReadLine(analysis);
      if (analysis.page_reason === "target_origin_not_allowed") return scanWords.originNotAllowed;
      if (analysis.page_reason === "disabled") return scanWords.disabled;
      return analysis.page_reason === "not_asked" ? scanWords.notAsked : pageReadLine(analysis);
  }
}

// `bindingOf` lives in the review model (the "needs a look" rules use it); it is re-exported here with the other scan rules.
export { bindingOf, type Binding } from "./checklist-review-model.ts";

export type MapCounts = { checks: number; matched: number; unsure: number; byHand: number; unbound: number; uncertain: number; unfound: number };

/** Counts for the two guide cards. `uncertain` is what the person should look at; `unfound` is what the "find" button would still look for (a check row with no `resolve` yet). */
export function mapCounts(rows: readonly ChecklistRow[]): MapCounts {
  const counts: MapCounts = { checks: 0, matched: 0, unsure: 0, byHand: 0, unbound: 0, uncertain: 0, unfound: 0 };
  for (const row of rows) {
    const binding = bindingOf(row);
    if (binding === "not_check") continue;
    counts.checks += 1;
    if (binding === "matched") counts.matched += 1;
    else if (binding === "unsure") counts.unsure += 1;
    else if (binding === "by_hand") counts.byHand += 1;
    else counts.unbound += 1;
    if (row.resolve === null || row.resolve === undefined) counts.unfound += 1;
  }
  counts.uncertain = counts.unsure + counts.unbound;
  return counts;
}

export function mapGuide(scan: ScanStatus | null | undefined, rows: readonly ChecklistRow[]): MapGuide | null {
  if (!hasPageMap(scan)) return null;
  const counts = mapCounts(rows);
  return { matched: counts.matched, checks: counts.checks, uncertain: counts.uncertain, unfound: counts.unfound };
}

/** "GET /api/items · 200 · json": the label of one data request in a list (path and kind only, never a value). */
export const requestLabel = (request: { method: string; path: string; status: number; content_type?: string | null }): string => {
  const type = (request.content_type ?? "").split(";")[0].split("/").pop()?.trim();
  return [`${request.method} ${request.path}`, String(request.status), ...(type ? [type] : [])].join(" · ");
};

// ---- The data requests of the map, for the settings of a check ----------------------------------------------------------------

/** The kinds of request a check can look at: data requests (what the page fetches), not pictures, scripts or pages. */
export const dataRequestKinds: readonly string[] = ["xhr", "fetch"];

/** The data requests of the map (the server keeps only these; a request of another kind is dropped here too). */
export const dataRequests = (map: Pick<PageMap, "requests"> | null | undefined): ScanRequest[] => (map?.requests ?? []).filter((request) => dataRequestKinds.includes(request.kind));

export type RequestOption = { value: string; label: string };
/** Two groups for the list: the requests that answered normally and the ones that answered with an error (status 400 and up). A group with no request is left out. */
export type RequestGroups = { ok: RequestOption[]; error: RequestOption[] };

/** One option for each request: its path is the value saved as `url_pattern`, the label is `GET /api/items · 200 · json` (never a value from the reply). */
export function requestGroups(requests: readonly ScanRequest[]): RequestGroups {
  const groups: RequestGroups = { ok: [], error: [] };
  for (const request of requests) (request.status >= 400 ? groups.error : groups.ok).push({ value: request.path, label: requestLabel(request) });
  return groups;
}

/** The field names of the replies of the requests with this path, once each, in the order the map gives them. Empty for an unknown path or a reply that was not read. */
export function requestFields(requests: readonly ScanRequest[], path: string | null | undefined): string[] {
  if (!path) return [];
  return [...new Set(requests.filter((request) => request.path === path).flatMap((request) => request.fields))];
}

// ---- The picker: which elements of the map to offer for one element of a row -------------------------------------------------

/** How many candidates the picker shows before the person searches, and how many a search shows. */
export const pickerLimit = 3;
export const searchLimit = 8;

const fold = (text: string): string => text.normalize("NFD").replace(/\p{M}/gu, "").replaceAll("đ", "d").replaceAll("Đ", "D").toLowerCase();

/** The screens an element is on (it is in the page), desktop first. */
export const elementScreens = (element: Pick<ScanElement, "screens">): Viewport[] => viewports.filter((view) => element.screens[view]?.present === true);

/**
 * The elements to offer for one element of a row. Without a search: the element the plan has now (Claude's pick, or the person's) first, then the
 * elements of the same kind in the same part of the page, at most `pickerLimit` in all and none twice. When the plan names no element of the
 * map, the elements of the kind it describes. With a search: every element whose name holds the words (case and accent do not matter), at most
 * `searchLimit`, the current one first. Elements the map says cannot be chosen (`selectable: false`) are never offered.
 */
export function pickerCandidates(map: Pick<PageMap, "elements"> | null | undefined, target: TargetRef | null | undefined, query = ""): ScanElement[] {
  const all = (map?.elements ?? []).filter((element) => element.selectable);
  const current = target?.element ? all.find((element) => element.id === target.element) : undefined;
  const wanted = fold(query.trim());
  const out: ScanElement[] = [];
  const add = (element: ScanElement | undefined, cap: number) => { if (element && out.length < cap && !out.some((entry) => entry.id === element.id)) out.push(element); };
  if (wanted !== "") {
    add(current && fold(current.name ?? "").includes(wanted) ? current : undefined, searchLimit);
    for (const element of all) if (fold(element.name ?? "").includes(wanted)) add(element, searchLimit);
    return out;
  }
  add(current, pickerLimit);
  const sameKind = (element: ScanElement): boolean => (current ? element.kind === current.kind && (element.region ?? null) === (current.region ?? null) && (element.within ?? null) === (current.within ?? null) : !target?.role || element.role === target.role);
  for (const element of all) if (sameKind(element)) add(element, pickerLimit);
  return out;
}

/** The pictures of a row for the review table: the first element of the row, one cell per screen the check runs on. `null` for a row the scan did not match. */
export type CropCell = { view: Viewport; crop: CropRef | null; note: "not_on" | "no_picture" | null };
export type RowCrops = { role: string | null; name: string | null; cells: CropCell[] };

export function rowCrops(row: ChecklistRow, plan: RowPlan | null = row.plan): RowCrops | null {
  if (!plan || plan.row_class !== "check" || !row.resolve) return null;
  const kind = checkKindSpec[(plan.check_kind ?? "") as CheckKind];
  const views = kind?.desktopOnly ? viewports.filter((view) => view === "desktop") : viewports;
  if (!views.some((view) => row.resolve?.[view]?.source === "scan")) return null;
  const first = (plan.targets && plan.targets.length > 0 ? plan.targets[0] : plan.target) ?? null;
  const name = views.map((view) => row.resolve?.[view]?.name).find((value) => !!value) ?? null;
  const cells = views.map((view): CropCell => {
    const entry = row.resolve?.[view];
    const crop = entry?.crop ?? null;
    return { view, crop, note: crop ? null : entry?.count === 0 ? "not_on" : "no_picture" };
  });
  return { role: first?.role ?? null, name, cells };
}

/**
 * What the scan saw of an element at rest (`resolve.facts`), as label and value pairs for "Technical details". A preview, never a result of a check:
 * the pointer, whether a link opens a new tab, and the host and path of a link. Anything that is not text is ignored; each value is cut to 120 characters.
 */
export function previewFacts(facts: Record<string, unknown> | null | undefined): { label: string; value: string }[] {
  const text = (value: unknown): string | null => (typeof value === "string" && value !== "" ? (value.length > 120 ? `${value.slice(0, 119)}…` : value) : null);
  const out: { label: string; value: string }[] = [];
  const cursor = text(facts?.cursor);
  if (cursor) out.push({ label: pickerWords.cursor, value: cursor });
  const target = text(facts?.target);
  if (target) out.push({ label: pickerWords.newTab, value: target === "_blank" ? pickerWords.yes : pickerWords.no });
  const host = text(facts?.href_host);
  const path = text(facts?.href_path);
  if (host || path) out.push({ label: pickerWords.link, value: `${host ?? ""}${path ?? ""}` });
  return out;
}
