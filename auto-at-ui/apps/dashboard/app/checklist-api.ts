import { apiRequest, artifactDownloadUrl, idempotencyKey } from "./api-client.ts";
import { uploadForm } from "./checklist-model.ts";
import type { AnalysisStatus, Checklist, ChecklistDecision, ChecklistDecisionRequest, ChecklistList, ChecklistResults, ChecklistRows, ChecklistRunRequest, ChecklistRunsAccepted, ColumnMap, CropRef, EditRowsResult, PageMap, ResolveStatus, RowPlan, UploadPreview } from "./checklist-types.ts";

const base = "/api/v1/checklists";
const idPath = (id: string) => `${base}/${encodeURIComponent(id)}`;
const json = (method: string, body: unknown, key = false) => ({ method, body: JSON.stringify(body), ...(key ? { headers: { "Idempotency-Key": idempotencyKey() } } : {}) });

/** Multipart: the browser writes the boundary header, so `apiRequest` must not set a JSON content type (see api-client.ts). */
export const uploadChecklist = (apiUrl: string, projectId: string, file: File) => apiRequest<UploadPreview>(apiUrl, `${base}/uploads`, { method: "POST", body: uploadForm(projectId, file) });
export const deleteChecklistUpload = (apiUrl: string, uploadId: string) => apiRequest<void>(apiUrl, `${base}/uploads/${encodeURIComponent(uploadId)}`, { method: "DELETE" });
export const createChecklist = (apiUrl: string, payload: { upload_id: string; sheet_name: string; column_map: ColumnMap; target_url: string }) => apiRequest<Checklist>(apiUrl, base, json("POST", payload));
export const listChecklists = (apiUrl: string, projectId: string) => apiRequest<ChecklistList>(apiUrl, `${base}?project_id=${encodeURIComponent(projectId)}`, { cache: "no-store" });
export const getChecklist = (apiUrl: string, id: string) => apiRequest<Checklist>(apiUrl, idPath(id), { cache: "no-store" });
export const getChecklistRows = (apiUrl: string, id: string) => apiRequest<ChecklistRows>(apiUrl, `${idPath(id)}/rows`, { cache: "no-store" });
/** `accept_text_transfer` is always the JSON `true`; the control plane refuses anything else (422 `transfer_not_acknowledged`). `read_page` (D20) is always sent, as a real boolean. */
export const requestAnalysis = (apiUrl: string, id: string, readPage: boolean) => apiRequest<AnalysisStatus>(apiUrl, `${idPath(id)}/analysis`, json("POST", { accept_text_transfer: true, read_page: readPage }, true));
export const getAnalysis = (apiUrl: string, id: string) => apiRequest<AnalysisStatus>(apiUrl, `${idPath(id)}/analysis`, { cache: "no-store" });
export const editChecklistRows = (apiUrl: string, id: string, rows: { row_no: number; plan: RowPlan }[]) => apiRequest<EditRowsResult>(apiUrl, `${idPath(id)}/rows`, json("PUT", { rows }));
/** 404 means the page was never scanned (a checklist planned before page scans existed, or a scan that failed). */
export const getPageMap = (apiUrl: string, id: string) => apiRequest<PageMap>(apiUrl, `${idPath(id)}/page-map`, { cache: "no-store" });
/** The stored picture of one element is a run artifact: the same address as any artifact, opened by the browser with its own cookie. */
export const cropUrl = (apiUrl: string, crop: CropRef) => artifactDownloadUrl(apiUrl, crop.run_id, crop.artifact_id);
export const requestResolve = (apiUrl: string, id: string) => apiRequest<ResolveStatus>(apiUrl, `${idPath(id)}/resolve`, { method: "POST", headers: { "Idempotency-Key": idempotencyKey() } });
export const getResolve = (apiUrl: string, id: string) => apiRequest<ResolveStatus>(apiUrl, `${idPath(id)}/resolve`, { cache: "no-store" });
export const decideChecklist = (apiUrl: string, id: string, payload: ChecklistDecisionRequest) => apiRequest<ChecklistDecision>(apiUrl, `${idPath(id)}/decision`, json("POST", payload));
export const startChecklistRuns = (apiUrl: string, id: string, payload: ChecklistRunRequest = {}) => apiRequest<ChecklistRunsAccepted>(apiUrl, `${idPath(id)}/runs`, json("POST", payload, true));
export const getChecklistResults = (apiUrl: string, id: string) => apiRequest<ChecklistResults>(apiUrl, `${idPath(id)}/results`, { cache: "no-store" });
/** A plain link target: the browser downloads it with its own cookie. */
export const checklistExportUrl = (apiUrl: string, id: string) => `${apiUrl}${idPath(id)}/export.xlsx`;
