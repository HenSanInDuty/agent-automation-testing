/*
 * Shapes of `/api/v1/checklists/*`, mirroring the control plane's response models (phase 1, 3, 5, 6; phase 8 checked
 * the phase 5-6 shapes against `api/v1/routes/checklist_*.py`).
 * Columns are 0-based indexes into the sheet's `header` list.
 */

export type ColumnRole = "page" | "area" | "item" | "content" | "label" | "result_desktop" | "result_mobile";
export type ColumnMap = { header_row: number; item: number; content: number; result_desktop: number; result_mobile: number; page?: number | null; area?: number | null; label?: number | null };

export type UploadSheet = { name: string; hidden: boolean; header_row: number | null; header: string[]; row_count: number };
export type UploadPreview = { upload_id: string; filename: string; sheets: UploadSheet[] };

export type ChecklistState = "parsed" | "analyzing" | "analyzed" | "resolved" | "approved" | "running" | "done";
/** `second_person_required` (D16): true = an author may not approve; false = anyone whose role may approve can. Absent on an older server, which means true. */
export type ChecklistViewer = { is_author: boolean; can_edit: boolean; can_decide: boolean; can_run: boolean; second_person_required?: boolean };
/** `filename` is the stored name of the upload (null only when the upload row cannot be read; absent on older servers). */
export type ChecklistSummary = { id: string; upload_id: string; sheet_name: string; target_url: string; state: ChecklistState; created_by: string; created_at: string; row_count: number; filename?: string | null };
export type Checklist = ChecklistSummary & { column_map: Record<string, unknown>; plan_hash: string | null; resolved_plan_hash: string | null; failure_reason: string | null; class_counts: Record<string, number>; status_counts: Record<string, number>; viewer?: ChecklistViewer | null };
/** `second_person_required` (D16) is absent on an older server, which means true. */
export type ChecklistList = { items: ChecklistSummary[]; total: number; second_person_required?: boolean };

export type RowClass = "check" | "agent" | "manual";
/** `within` (D21) narrows any way of finding the element to one part of the page: a landmark, or `outside` for what is in none. Alone it finds nothing. */
export type TargetRef = { role?: string | null; name?: string | null; text?: string | null; alt?: string | null; label?: string | null; literal_id?: string | null; within?: string | null };
export type RowPlan = { row_no: number; row_class: RowClass; confidence: number; check_kind?: string | null; target?: TargetRef | null; /** Two to eight elements asked the same question (only the kinds in `multiTargetKinds`); then `target` is null. */ targets?: TargetRef[] | null; params?: Record<string, string | number | boolean>; agent_task?: string | null; manual_reason?: string | null };
/** One viewport of `row.resolve` (control plane: `application/checklist_resolve.py`). `reason` appears when `count` is null. */
/** One element of a multi-target row, in plan order. */
export type ResolvePart = { count: number | null; tag?: string | null; name?: string | null; html_excerpt?: string | null };
/** `parts` is there for a row with several targets; the entry's own count/tag/name is then the first part whose count is not 1 (the first part when all are 1). */
export type ResolveEntry = { count: number | null; tag?: string | null; name?: string | null; html_excerpt?: string | null; reason?: string; requests?: string[]; parts?: ResolvePart[] };
export type RowResolve = Partial<Record<"desktop" | "mobile", ResolveEntry>>;
export type ChecklistRow = { id: string; row_no: number; page: string; area: string; item: string; content: string; label: string; orig_desktop: string; orig_mobile: string; plan: RowPlan | null; plan_source: string | null; edited_by: string | null; resolve: RowResolve | null };
export type ChecklistRows = { items: ChecklistRow[]; total: number };

export type AnalysisBatch = { batch_no: number; state: string; rows: number; failure_reason: string | null; attempts: number; input_tokens: number; output_tokens: number; classes: Record<string, number> | null; /** D20: did this part get the page outline. An older server sends none. */ page?: "read" | "missing" | null };
export type PageReadState = "off" | "pending" | "read" | "partial" | "missing";
export type AnalysisStatus = { state: string; checklist_state: ChecklistState; failure_reason: string | null; provider: string | null; model: string | null; prompt_version: string | null; requested_by: string | null; batches: AnalysisBatch[]; rows_total: number; rows_done: number; /** True when the latest request was "Plan again"; a server that does not send it means false. */ replan?: boolean; /** D20 page reading; an older server sends neither, which means `off` with no reason. */ page?: PageReadState; page_reason?: "disabled" | "not_asked" | "target_origin_not_allowed" | "source_rejected" | null };
export type EditRowsResult = { plan_hash: string; state: ChecklistState; updated: number };

/** Phase 5: the read-only resolve run. `state` is `none` (no run for this plan), `running` or `completed`. */
export type ResolveStatus = { state: string; checklist_state: ChecklistState; failure_reason: string | null; resolved_plan_hash: string | null; run_ids: string[]; batches_total: number; batches_done: number };
/** Phase 6 (`routes/checklist_runs.py`). */
export type ChecklistDecisionRequest = { approved: boolean; reason: string | null; plan_hash: string; accept_unresolved?: number[] };
export type ChecklistDecision = { id: string; checklist_id: string; plan_hash: string; approved: boolean; decided_by: string; reason: string | null; created_at: string; replayed: boolean };
export type ChecklistRunRequest = { only_failed_batches?: boolean };
export type ChecklistRunsAccepted = { checklist_state: ChecklistState; approval_id: string; run_ids: string[]; batches_created: number; replayed: boolean };
export type Viewport = "desktop" | "mobile";
export type ResultStatus = "pass" | "fail" | "error" | "na" | "manual" | "not_run" | "agent_advisory";
/** `detail.code` names why a cell is `error`/`na`/`manual`; `detail.message` is page text and must be shown as text only. */
export type ResultCell = { status: ResultStatus; run_id: string | null; test_name: string | null; artifact_id: string | null; session_id: string | null; detail: Record<string, unknown> };
export type ChecklistResultRow = { row_no: number; row_class: string; check_kind: string | null; cells: Partial<Record<Viewport, ResultCell>> };
export type ChecklistResults = { checklist_state: ChecklistState; approval_id: string; plan_hash: string; plan_current: boolean; runs_total: number; runs_done: number; counts: Record<string, number>; rows: ChecklistResultRow[] };
