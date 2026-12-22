import type { ChecklistState, ChecklistSummary, ColumnMap, ColumnRole } from "./checklist-types.ts";

/*
 * Pure rules for the upload dialog. The dashboard never reads the workbook: the control plane returns each sheet's
 * heading row and the form only helps the person pick which column plays which role. The control plane repeats every
 * check (required roles, distinct columns, column range), so the rules here only save a round trip.
 */

export const columnRoles: readonly { key: ColumnRole; label: string; required: boolean; hint: string }[] = [
  { key: "page", label: "Page", required: false, hint: "Only used to sort and filter rows. Every row is checked on the one page address above." },
  { key: "area", label: "Area", required: false, hint: "The part of the page, such as Header or Footer. Used to filter rows." },
  { key: "item", label: "Item", required: true, hint: "Short name of what is checked" },
  { key: "content", label: "What to check", required: true, hint: "The sentence that says what must be true" },
  { key: "label", label: "Text on the page", required: false, hint: "The exact words on the button, link or heading" },
  { key: "result_desktop", label: "Desktop result", required: true, hint: "The desktop result is written into this column" },
  { key: "result_mobile", label: "Mobile result", required: true, hint: "The mobile result is written into this column" },
];

/** One entry per role: "" when unmapped, otherwise the 0-based column index as the select's string value. */
export type ColumnDraft = Record<ColumnRole, string>;

export const emptyDraft = (): ColumnDraft => ({ page: "", area: "", item: "", content: "", label: "", result_desktop: "", result_mobile: "" });

const tokens = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").replaceAll("đ", "d").replaceAll("Đ", "D").toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);

/** First rule that matches wins, so "Trạng thái desktop" is a result column and not the page column. */
const headingRules: readonly [ColumnRole, (words: string[]) => boolean][] = [
  ["result_desktop", (w) => w.includes("desktop")],
  ["result_mobile", (w) => w.includes("mobile")],
  ["page", (w) => (w.includes("trang") && !w.includes("thai")) || w.includes("page")],
  ["area", (w) => w.includes("vuc") || w.includes("area")],
  ["item", (w) => w.includes("item")],
  ["content", (w) => w.includes("content") || (w.includes("noi") && w.includes("dung"))],
  ["label", (w) => w.includes("label") || w.includes("nhan")],
];

/** A starting point only: the person can change every choice. Each role takes the first column that fits it. */
export function suggestColumns(header: readonly string[]): ColumnDraft {
  const draft = emptyDraft();
  header.forEach((heading, index) => {
    const words = tokens(heading);
    const rule = headingRules.find(([, matches]) => matches(words));
    if (rule && draft[rule[0]] === "") draft[rule[0]] = String(index);
  });
  return draft;
}

export type ColumnProblem = { role: ColumnRole; kind: "missing" | "duplicate" };

export function columnProblems(draft: ColumnDraft): ColumnProblem[] {
  const problems: ColumnProblem[] = [];
  const seen = new Map<string, number>();
  for (const { key } of columnRoles) if (draft[key] !== "") seen.set(draft[key], (seen.get(draft[key]) ?? 0) + 1);
  for (const { key, required } of columnRoles) {
    if (draft[key] === "") { if (required) problems.push({ role: key, kind: "missing" }); continue; }
    if ((seen.get(draft[key]) ?? 0) > 1) problems.push({ role: key, kind: "duplicate" });
  }
  return problems;
}

export function problemText(problem: ColumnProblem): string {
  return problem.kind === "missing" ? "Choose a column." : "This column is already used for another field.";
}

/** The request body for `POST /checklists`, or null while the draft has a problem. `headerRow` comes from the sheet preview. */
export function toColumnMap(draft: ColumnDraft, headerRow: number | null): ColumnMap | null {
  if (headerRow === null || columnProblems(draft).length) return null;
  const at = (role: ColumnRole) => (draft[role] === "" ? null : Number(draft[role]));
  return { header_row: headerRow, page: at("page"), area: at("area"), item: Number(draft.item), content: Number(draft.content), label: at("label"), result_desktop: Number(draft.result_desktop), result_mobile: Number(draft.result_mobile) };
}

/** Exactly two fields; the file name travels with the file part. */
export function uploadForm(projectId: string, file: File): FormData {
  const form = new FormData();
  form.set("project_id", projectId);
  form.set("file", file);
  return form;
}

/** Same ceiling as the control plane (`checklist_upload_max_bytes`, 5 MiB). The server still answers 413 past it. */
export const checklistUploadMaxBytes = 5 * 1024 * 1024;

/** True only when the file is bigger than the ceiling; exactly at the ceiling is allowed. */
export const isTooLarge = (file: { size: number }, maxBytes: number = checklistUploadMaxBytes): boolean => file.size > maxBytes;

/** Why the file reader refused a file or a column map (`reject_reason`); unknown codes get the last sentence of `describeError`. */
const rejectReasons: Record<string, string> = {
  too_large: "The file is larger than 5 MB. Keep only the checklist sheet and try again.",
  not_zip_or_csv: "This is not an .xlsx or .csv file. In Excel use Save As and choose Excel Workbook (.xlsx).",
  not_a_workbook: "This file is not an Excel workbook. Save it as .xlsx and try again.",
  macro_workbook: "Files with macros are not accepted. Save a copy as .xlsx without macros and upload that.",
  external_links: "This file links to other files, which is not accepted. In Excel use Data > Edit Links > Break Link, save and upload again.",
  xml_doctype: "The file contains something Excel does not normally write, so it was refused for safety. Open it in Excel, save it as a new .xlsx and upload that.",
  xml_malformed: "The file is damaged. Open it in Excel, save it as a new .xlsx and upload that.",
  csv_malformed: "The .csv file could not be read. Save it again as CSV UTF-8 (comma delimited) and try again.",
  csv_not_utf8: "The .csv file uses a text format that cannot be read. Save it again as CSV UTF-8 (comma delimited) and try again.",
  zip_bomb_ratio: "The file was refused for safety because it unpacks to far more data than its size. Save a clean copy with only the checklist sheet.",
  zip_corrupt: "The file is damaged. Save it again from Excel and try again.",
  zip_duplicate_entry: "The file is damaged. Save it again from Excel and try again.",
  zip_encrypted: "Password-protected files are not accepted. Remove the password and try again.",
  zip_too_large_uncompressed: "The file holds too much data. Keep only the checklist sheet.",
  zip_too_many_entries: "The file has too many sheets or embedded objects. Keep only the checklist sheet.",
  too_many_rows: "This sheet has more than 500 rows to check. Split it into smaller sheets.",
  column_out_of_range: "One of the chosen columns is not in this sheet. Choose the columns again.",
  sheet_not_found: "That sheet is no longer in the file.",
};

/** Refusals of the create request that are about the page address or the rows, each with its own title. */
const ownTitles: Record<string, ErrorView> = {
  no_check_rows: { title: "No rows to check were found", message: "A row is read only if its Desktop result or Mobile result cell already has something in it. Check that the two result columns are the right ones. If those cells are still empty, type a dash (-) in each row you want checked, save the file and upload it again." },
  invalid_target_url: { title: "This page address cannot be used", message: "Enter a full web address that starts with http:// or https://." },
  target_origin_not_allowed: { title: "This page address cannot be used", message: "This project is not allowed to test that website. A Project admin can allow it in Agent workspace > Vision Agent > Project settings > Allowed origins." },
};

const conflictTitle = "This cannot be done right now";
const conflictCodes: Record<string, ErrorView> = {
  duplicate_upload: { title: "This file is already in this project", message: "It was uploaded before." },
  source_deleted: { title: conflictTitle, message: "The uploaded file was deleted. Upload it again." },
  checklist_running: { title: conflictTitle, message: "The checks are still running. Try again when they finish." },
};

export type ErrorView = { title: string; message: string };
type ErrorLike = { status: number; message: string; code?: string; detail?: Record<string, unknown> };

/** Shown both when the browser refuses a file over the ceiling and when the server answers 413. */
export const tooLargeView: ErrorView = { title: "File too large", message: rejectReasons.too_large };

/** Words for a server refusal. It shows what the API said; it does not decide who may do what. */
export function describeError(error: ErrorLike): ErrorView {
  const reason = typeof error.detail?.reject_reason === "string" ? error.detail.reject_reason : undefined;
  const code = error.code ?? (typeof error.detail?.code === "string" ? error.detail.code : undefined);
  if (error.status === 404) return { title: "Not available", message: "You do not have access to this, or it does not exist." };
  if (error.status === 413 || reason === "too_large") return tooLargeView;
  if (error.status === 422 && reason) return ownTitles[reason] ?? { title: "This file cannot be used", message: rejectReasons[reason] ?? `The file was refused (code: ${reason}). Give this code to an administrator.` };
  if (error.status === 409) return (code && conflictCodes[code]) || { title: conflictTitle, message: error.message };
  if (error.status >= 500) return { title: "The server is not responding", message: "Wait a moment and try again. Nothing was lost." };
  return { title: "That did not work", message: error.message };
}

/** A failed fetch or anything that is not a server answer. */
export const unreachable: ErrorView = { title: "Cannot reach the server", message: "Check your internet connection and try again." };

export function isErrorLike(error: unknown): error is ErrorLike {
  return typeof error === "object" && error !== null && typeof (error as ErrorLike).status === "number" && typeof (error as ErrorLike).message === "string";
}

export const errorView = (error: unknown): ErrorView => (isErrorLike(error) ? describeError(error) : unreachable);

// ---- The page address ---------------------------------------------------------------------------------------------

/** The origin of an http(s) address, or null for anything else. originOf("https://shop.test/a?b") is "https://shop.test". */
export function originOf(url: string): string | null {
  try {
    const parsed = new URL(url.trim());
    return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.origin : null;
  } catch {
    return null;
  }
}

export type TargetProblem = "missing" | "not_web" | "not_allowed";

const originAllowed = (origin: string, origins: readonly string[]) => origins.includes("*") || origins.some((entry) => (originOf(entry) ?? entry.replace(/\/+$/, "")) === origin);

/** `origins` null means unknown and is never "not_allowed"; "*" allows every website; only the origin is compared. */
export function targetProblem(url: string, origins: readonly string[] | null): TargetProblem | null {
  if (url.trim() === "") return "missing";
  const origin = originOf(url);
  if (origin === null) return "not_web";
  if (origins === null) return null;
  return originAllowed(origin, origins) ? null : "not_allowed";
}

export function targetProblemText(problem: TargetProblem, url: string, origins: readonly string[] | null): string {
  if (problem === "missing") return "Enter the address of the page to check.";
  if (problem === "not_web") return "Enter a full web address that starts with http:// or https://.";
  return `This project is not allowed to test ${originOf(url) ?? url.trim()}. Allowed: ${(origins ?? []).join(", ")}.`;
}

/**
 * What the "Page to check" field starts with: the address of the newest checklist when its website is allowed (or when
 * the allowed websites are unknown), else the only allowed website, else nothing.
 */
export function suggestedTarget(origins: readonly string[] | null, lastTarget: string | null): string {
  if (lastTarget && (origins === null || targetProblem(lastTarget, origins) === null)) return lastTarget;
  if (origins !== null && origins.length === 1 && origins[0] !== "*") return `${origins[0].replace(/\/+$/, "")}/`;
  return "";
}

// ---- The same file again ------------------------------------------------------------------------------------------

export type DuplicateView = { title: string; message: string; links: { href: string; label: string }[]; canReuse: boolean };

/** What to tell the person whose file the server already holds (409 `duplicate_upload`). `existing` is the loaded list, or null while unknown. */
export function duplicateView(uploadId: string | null, existing: readonly ChecklistSummary[] | null, statusLabel: (state: ChecklistState) => string): DuplicateView {
  const title = uploadWords.duplicateTitle;
  if (uploadId === null || existing === null) return { title, message: uploadWords.duplicateUnknown, links: [], canReuse: false };
  const users = existing.filter((checklist) => checklist.upload_id === uploadId);
  if (users.length === 0) return { title, message: uploadWords.duplicateUnused, links: [], canReuse: true };
  return { title, message: uploadWords.duplicateUsed, links: users.map((checklist) => ({ href: `/checklists/${checklist.id}`, label: uploadWords.openChecklist(checklist.sheet_name, statusLabel(checklist.state)) })), canReuse: false };
}

/** The `upload_id` a 409 `duplicate_upload` carries, else null. */
export const duplicateUploadId = (error: unknown): string | null => {
  if (!isErrorLike(error) || error.status !== 409) return null;
  if ((error.code ?? error.detail?.code) !== "duplicate_upload") return null;
  const id = error.detail?.upload_id;
  return typeof id === "string" && id ? id : null;
};

// ---- Words ----------------------------------------------------------------------------------------------------

/**
 * Does the deployment require a second person to approve (D16)? The server says it in `second_person_required`; no answer
 * (an older server) means true, because such a server enforces it. Every sentence that mentions the approver has two forms.
 */
export const secondPersonNeeded = (required: boolean | null | undefined): boolean => required !== false;

/** The one sentence about the website before approval (spec 3.2 item 10), in its two forms. */
const beforeApproval = (secondPerson: boolean): string => `${secondPerson ? "No check runs until a second person approves the plan." : "No check runs until the plan is approved."} Before that, the page is only opened and read, and only when you ask for it.`;

export const findWords = {
  beforeApproval,
  box: "When the plan is ready, also open the page and look for the buttons, links and texts the checks need",
  boxHint: (target: string): string => `We open ${target.trim() === "" ? "the page" : target.trim()} in a test browser and read it, once for each automatic check, on desktop and on mobile. Nothing on the website is changed. This starts only if the checklist page is still open when planning ends. If you change rows afterwards, this step has to be repeated. Leave this unticked to start that step yourself later.`,
};

/** Every checklist toast is sent with one of these so that it appears at the top centre, away from the unsaved bar. */
export const toastPlace = { position: "top-center" } as const;
export const toastLong = { position: "top-center", duration: 10000 } as const;

const rowsOf = (n: number) => `${n} ${n === 1 ? "row" : "rows"}`;

export const uploadWords = {
  title: "Upload a checklist",
  description: (secondPerson: boolean): string => `An .xlsx or .csv file, up to 5 MB and 500 rows, with no macros and no password. ${secondPerson ? "A second person has to approve the plan before the checks run." : "The plan has to be approved before the checks run."}`,
  project: (name: string): string => `Project: ${name}`,
  targetLabel: "Page to check",
  targetPlaceholder: "https://www.example.com/page",
  targetHint: (origins: readonly string[] | null): string => (origins && origins.length > 0 && !origins.includes("*") ? `Every row of this sheet is checked on this one page. This project may test: ${origins.join(", ")}.` : "Every row of this sheet is checked on this one page."),
  useSite: (origin: string): string => `Use ${origin}`,
  noSiteTitle: "This project has no website it may test yet",
  noSiteText: "A Project admin has to add one first: Agent workspace > Vision Agent > Project settings > Allowed origins.",
  noSiteLink: "Open project settings",
  noSiteHref: "/agent?settings=project",
  fileLabel: "Checklist file",
  fileHint: "The sheet needs two result columns, one for desktop and one for mobile. Only rows that already have something in one of those cells are read; if they are still empty, type a dash (-) in each row you want checked.",
  reading: "Reading the file...",
  sheetLabel: "Sheet",
  sheetOption: (name: string, hidden: boolean, rows: number): string => `${name}${hidden ? " (hidden)" : ""} - ${rowsOf(rows)}`,
  emptySheet: "This sheet is empty. Choose another sheet.",
  optional: " (optional)",
  columnsMatched: "We matched your columns from the headings. Please check them.",
  columnsMissing: (labels: string[]): string => `We could not find a column for: ${labels.join(", ")}. Choose them below.`,
  legend: "What each column holds",
  chooseColumn: "Choose a column",
  notUsed: "Not used",
  columnOption: (n: number, heading: string): string => `Column ${n}: ${heading}`,
  emptyHeading: "(empty heading)",
  rowRule: "Only rows that already have something in the Desktop result or Mobile result cell are read. If those cells are still empty, type a dash (-) in each row you want checked, save the file and upload it again. In the file you download, what is in these two columns is replaced by the results.",
  fixColumns: "Some columns are missing or used twice. See the fields marked in red.",
  fixAddress: "The page address is missing or not allowed. See the field marked in red at the top.",
  planNow: "Send the text of these rows to Claude and start planning now",
  planNowHint: (model: string, secondPerson: boolean): string => `Sent to Claude (${model}), an AI model by Anthropic: the Page, Area, Item, What to check and Text on the page columns. Not sent: other columns, the result columns, the file name and the page address. ${beforeApproval(secondPerson)}`,
  planNowBlocked: (text: string): string => `Claude is not ready: ${text} You can still create the checklist.`,
  cancel: "Cancel",
  create: "Create checklist",
  createAndPlan: "Create and plan with Claude",
  planNotStarted: "The checklist was created, but planning did not start. Press Plan the checks with Claude on the next page to try again.",
  skippedRows: (read: number, total: number): string => `Read ${read} of ${total} ${total === 1 ? "row" : "rows"} of the sheet. Rows with both result cells empty, such as headings, were skipped.`,
  duplicateTitle: "This file is already in this project",
  duplicateUsed: "It was uploaded before. To check the same sheet on another page address or with other columns, save a copy of the file with any small change (for example a note in an empty cell) and upload the copy.",
  duplicateUnused: "It was uploaded before, but no checklist was made from it.",
  duplicateUnknown: "It was uploaded before. Close this window and look for it in the list.",
  openChecklist: (sheet: string, statusLabel: string): string => `Open ${sheet} (${statusLabel})`,
  useAgain: "Use this file again",
};

export const listWords = {
  eyebrow: "Quality checks",
  title: "Checklists",
  description: (secondPerson: boolean): string => `Upload your QA spreadsheet. Claude proposes how each row is checked, ${secondPerson ? "a second person approves" : "you review and approve the plan"}, the checks run on desktop and on mobile, and you download the file filled in.`,
  upload: "Upload checklist",
  projectLabel: "Project",
  caption: "Checklists of the selected project",
  columns: { checklist: "Checklist", status: "Status", next: "Next step", rows: "Rows", target: "Page to check", created: "Created" },
  loadingProjects: "Loading projects",
  loadingChecklists: "Loading checklists",
  emptyTitle: "No checklists yet",
  empty: (secondPerson: boolean): string => `Upload a spreadsheet of checks to start. Six steps: you upload, Claude plans the checks, you review, ${secondPerson ? "a second person approves" : "you approve the plan"}, the checks run, and you download the file filled in.`,
  firstUpload: "Upload your first checklist",
  noProjectTitle: "No projects yet",
  noProject: "A checklist is uploaded into a project. Create a project first.",
  goToProjects: "Go to projects",
};
