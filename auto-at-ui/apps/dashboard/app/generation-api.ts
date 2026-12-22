import { apiRequest, ControlPlaneError, idempotencyKey } from "./api-client.ts";
import type { VisualTrace, VisualLocator, VisionResult, VisionProvider } from "./generation-types";
import type { AgentTaskConsistency, AgentTaskDraftInputs, AgentTaskDraftCreated, Artifact, GeneratedDraft, GenerationRequest, Page, ProjectExecutionPolicy, Proposal, ProposalDecision, Run, VisualAction, VisualExploration, VisualReplayFrames, VisualTrajectory, VisionDebugEvidence, VisionDebugEvidencePayload, VisionPolicy, VisionProgressActivity } from "./generation-types";
import type { LogLevel, LogPage } from "./generation-types";
export { ControlPlaneError } from "./api-client.ts";

export function submitGeneration(apiUrl: string, payload: { project_id: string; target_url: string; request: string }) {
  return apiRequest<GenerationRequest>(apiUrl, "/api/v1/test-generations", {
    method: "POST", headers: { "Idempotency-Key": idempotencyKey() }, body: JSON.stringify(payload),
  });
}
export function getGenerationRequest(apiUrl: string, id: string) {
  return apiRequest<GenerationRequest>(apiUrl, `/api/v1/test-generations/requests/${id}`);
}
export function listGenerationRequests(apiUrl: string, state?: string) { return apiRequest<Page<GenerationRequest>>(apiUrl, `/api/v1/test-generations/requests${state ? `?state=${encodeURIComponent(state)}` : ""}`); }
export function getDraft(apiUrl: string, id: string) {
  return apiRequest<GeneratedDraft>(apiUrl, `/api/v1/test-generations/drafts/${id}`);
}
export function listDrafts(apiUrl: string, state?: string) { return apiRequest<Page<GeneratedDraft>>(apiUrl, `/api/v1/test-generations/drafts${state ? `?state=${encodeURIComponent(state)}` : ""}`); }
/** `acknowledgeDisposableCredentials` is sent only when true; the API requires it to approve a draft that carries test values. */
export function decideDraft(apiUrl: string, id: string, approved: boolean, reason: string, acknowledgeDisposableCredentials = false) {
  return apiRequest<GeneratedDraft>(apiUrl, `/api/v1/test-generations/drafts/${id}/decision`, {
    method: "POST", body: JSON.stringify({ approved, reason: reason || null, ...(acknowledgeDisposableCredentials ? { acknowledge_disposable_credentials: true } : {}) }),
  });
}
export function getAgentTaskConsistency(apiUrl: string, sessionId: string, signal?: AbortSignal) {
  return apiRequest<AgentTaskConsistency>(apiUrl, `/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/consistency`, { signal, cache: "no-store" });
}
export function getAgentTaskDraftInputs(apiUrl: string, sessionId: string, signal?: AbortSignal) {
  return apiRequest<AgentTaskDraftInputs>(apiUrl, `/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/test-draft/inputs`, { signal, cache: "no-store" });
}
/** `values`: one typed value per `type` step, in step order. They travel only in this request body: never in the URL, a header or storage. */
export function createAgentTaskDraft(apiUrl: string, sessionId: string, values: readonly string[]) {
  return apiRequest<AgentTaskDraftCreated>(apiUrl, `/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/test-draft`, {
    method: "POST", headers: { "Idempotency-Key": idempotencyKey() }, body: JSON.stringify({ values }), cache: "no-store",
  });
}
export function setPolicy(apiUrl: string, projectId: string, policy: ProjectExecutionPolicy) {
  return apiRequest<ProjectExecutionPolicy>(apiUrl, `/api/v1/test-generations/projects/${projectId}/policy`, {
    method: "PUT", body: JSON.stringify(policy),
  });
}
export function getPolicy(apiUrl: string, projectId: string) {
  return apiRequest<ProjectExecutionPolicy>(apiUrl, `/api/v1/test-generations/projects/${projectId}/policy`);
}
export function getRun(apiUrl: string, id: string) {
  return apiRequest<Run>(apiUrl, `/api/v1/runs/${id}`);
}
export function getArtifacts(apiUrl: string, runId: string) {
  return apiRequest<Artifact[]>(apiUrl, `/api/v1/runs/${runId}/artifacts`);
}
export function listProposals(apiUrl: string, decided?: boolean, runId?: string) {
  const query = new URLSearchParams();
  if (decided !== undefined) query.set("decided", String(decided));
  if (runId) query.set("run_id", runId);
  return apiRequest<Page<Proposal>>(apiUrl, `/api/v1/proposals${query.size ? `?${query}` : ""}`);
}
export function decideProposal(apiUrl: string, id: string, approved: boolean, reason: string) { return apiRequest<ProposalDecision>(apiUrl, `/api/v1/proposals/${id}/decision`, { method: "POST", body: JSON.stringify({ approved, reason: reason || null }) }); }
export function getVisionPolicy(apiUrl: string) { return apiRequest<VisionPolicy>(apiUrl, "/api/v1/vision/policy"); }
export function getVisionProviders(apiUrl: string) { return apiRequest<{ items: VisionProvider[] }>(apiUrl, "/api/v1/vision/providers"); }
export function setVisionPolicy(apiUrl: string, policy: VisionPolicy) { return apiRequest<VisionPolicy>(apiUrl, "/api/v1/vision/policy", { method: "PUT", body: JSON.stringify(policy) }); }
export function submitVisualExploration(apiUrl: string, payload: { project_id: string; target_url: string; task_intent: string; use_vision: true; expected_provider?: string; expected_model?: string; expected_input_policy_fingerprint?: string; engine?: "planner" | "agent_loop" }) {
  return apiRequest<VisualExploration>(apiUrl, "/api/v1/vision/explorations",{ method: "POST", headers: { "Idempotency-Key": idempotencyKey() }, body: JSON.stringify(payload) });
}
export function reloadVisualExploration(apiUrl: string, sessionId: string, confirmation: { expected_provider: string; expected_model: string; expected_input_policy_fingerprint?: string }) {
  return apiRequest<VisualExploration>(apiUrl, `/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/reload`, { method: "POST", headers: { "Idempotency-Key": idempotencyKey() }, body: JSON.stringify(confirmation) });
}
export function listVisualExplorations(apiUrl: string, projectId: string) { return apiRequest<{ items: VisualExploration[]; total: number }>(apiUrl, `/api/v1/vision/explorations?project_id=${encodeURIComponent(projectId)}`); }
export function getVisualExploration(apiUrl: string, id: string) { return apiRequest<VisualExploration>(apiUrl, `/api/v1/vision/explorations/${id}`); }
export function listVisualActions(apiUrl: string, id: string) { return apiRequest<VisualAction[]>(apiUrl, `/api/v1/vision/explorations/${id}/actions`); }
export function listVisualReplayFrames(apiUrl: string, id: string) { return apiRequest<VisualReplayFrames>(apiUrl, `/api/v1/vision/explorations/${id}/replay-frames`); }
export function getVisualTrajectory(apiUrl: string, id: string) { return apiRequest<VisualTrajectory>(apiUrl, `/api/v1/vision/explorations/${id}/trajectory`); }
export async function getVisualReplayFrameBlob(apiUrl: string, sessionId: string, frameId: string) {
  const response = await fetch(`${apiUrl}/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/replay-frames/${encodeURIComponent(frameId)}`, { credentials: "include", headers: { Accept: "image/png" } });
  if (!response.ok) throw new ControlPlaneError(response.status, "Replay frame is unavailable.");
  return response.blob();
}
export function deleteVisualReplayFrame(apiUrl: string, sessionId: string, frameId: string) { return apiRequest<void>(apiUrl, `/api/v1/vision/explorations/${sessionId}/replay-frames/${frameId}`, { method: "DELETE", body: JSON.stringify({ confirm: true }) }); }
export function deleteVisualReplayFrames(apiUrl: string, sessionId: string) { return apiRequest<void>(apiUrl, `/api/v1/vision/explorations/${sessionId}/replay-frames`, { method: "DELETE", body: JSON.stringify({ confirm: true }) }); }
export function listVisionProgress(apiUrl: string, id: string, after?: string) { return apiRequest<VisionProgressActivity[]>(apiUrl, `/api/v1/vision/explorations/${id}/activities${after ? `?after=${encodeURIComponent(after)}` : ""}`); }
export function visionProgressStreamUrl(apiUrl: string, id: string) { return `${apiUrl}/api/v1/vision/explorations/${encodeURIComponent(id)}/activities/stream`; }
export function listVisionDebugEvidence(apiUrl: string, id: string) { return apiRequest<VisionDebugEvidence[]>(apiUrl, `/api/v1/vision/explorations/${id}/debug-evidence`); }
export function getVisionDebugEvidence(apiUrl: string, sessionId: string, evidenceId: string) { return apiRequest<VisionDebugEvidencePayload>(apiUrl, `/api/v1/vision/explorations/${sessionId}/debug-evidence/${evidenceId}`); }

export function getVisionResult(apiUrl: string, sessionId: string, signal?: AbortSignal) {
  return apiRequest<VisionResult>(apiUrl, `/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/result`, { signal, cache: "no-store" });
}
export async function getVisualTrace(apiUrl: string, sessionId: string, signal?: AbortSignal): Promise<VisualTrace> {
  for (let attempt = 0; attempt < 2; attempt++) {
    let result: VisualTrace | undefined;
    try {
      for (let page = 0; page < 100; page++) {
        const query = new URLSearchParams({ limit: "100", after_sequence: String(result?.next_sequence ?? 0) });
        if (result) query.set("revision", result.revision);
        const next: VisualTrace = await apiRequest(apiUrl, `/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/trace?${query}`, { signal, cache: "no-store" });
        if (next.session_id !== sessionId || (result && next.has_more && next.next_sequence <= result.next_sequence)) throw new Error("Invalid trace page");
        result = result ? { ...next, items: [...result.items, ...next.items], locators: [...result.locators, ...next.locators] } : next;
        if (!next.has_more) return result;
      }
      throw new Error("Trace page limit reached");
    } catch (error) {
      if (!(error instanceof ControlPlaneError) || error.status !== 409 || attempt > 0) throw error;
    }
  }
  throw new Error("Trace changed during loading");
}
export function getVisualLocators(apiUrl: string, sessionId: string, afterId?: string, signal?: AbortSignal) {
  const query = new URLSearchParams({ limit: "100" });
  if (afterId) query.set("after_id", afterId);
  return apiRequest<{ items: VisualLocator[]; has_more: boolean; next_id: string | null }>(apiUrl, `/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/locators?${query}`, { signal });
}
export async function getOperationFrameBlob(apiUrl: string, sessionId: string, frameId: string, signal?: AbortSignal) {
  const response = await fetch(`${apiUrl}/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/operation-frames/${encodeURIComponent(frameId)}`, { credentials: "include", signal, cache: "no-store" });
  if (!response.ok) throw new ControlPlaneError(response.status, "Frame unavailable or access revoked.");
  return response.blob();
}
export async function getVisionScreen(apiUrl: string, sessionId: string, signal?: AbortSignal): Promise<Blob | null> {
  const response = await fetch(`${apiUrl}/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/screen`, { credentials: "include", signal, cache: "no-store" });
  if (!response.ok) throw new ControlPlaneError(response.status, "Live screen unavailable.");
  return response.status === 204 ? null : response.blob();
}
/** Live viewport stream (`multipart/x-mixed-replace` JPEG); 204 while the session is not running. */
export function openVisionScreenStream(apiUrl: string, sessionId: string, signal?: AbortSignal): Promise<Response> {
  return fetch(`${apiUrl}/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/screen/stream`, { credentials: "include", signal, cache: "no-store" });
}
export function deleteOperationFrames(apiUrl: string, sessionId: string, frameId?: string) {
  return apiRequest<void>(apiUrl, `/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/operation-frames${frameId ? `/${encodeURIComponent(frameId)}` : ""}`, { method: "DELETE", body: JSON.stringify({ confirm: true }) });
}
/**
 * Newest log lines of one session, ascending. `after` is an ISO time (the control plane includes it and looks back 5 s, so merge by `id`);
 * `limit` is sent only when set (the route defaults to 500 and refuses values outside 1..1000). 404 = no access or no such session; 503/504 carry `code`.
 */
export function getVisionLog(apiUrl: string, sessionId: string, options: { limit?: number; after?: string; minLevel?: LogLevel; signal?: AbortSignal } = {}) {
  const query = new URLSearchParams();
  if (options.limit !== undefined) query.set("limit", String(options.limit));
  if (options.after) query.set("after", options.after);
  if (options.minLevel) query.set("min_level", options.minLevel);
  return apiRequest<LogPage>(apiUrl, `/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/logs${query.size ? `?${query}` : ""}`, { signal: options.signal, cache: "no-store" });
}
export function visionResultExportUrl(apiUrl: string, sessionId: string) { return `${apiUrl}/api/v1/vision/explorations/${encodeURIComponent(sessionId)}/result/export`; }
