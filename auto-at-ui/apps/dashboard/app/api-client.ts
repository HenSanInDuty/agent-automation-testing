export class ControlPlaneError extends Error {
  readonly status: number;
  readonly code?: string;
  /** The object form of `detail` (409 `{code, ...}`, 413/422 `{reject_reason}`), when the control plane sent one. */
  readonly detail?: Record<string, unknown>;
  constructor(status: number, message: string, code?: string, detail?: Record<string, unknown>) { super(message); this.status = status; this.code = code; this.detail = detail; }
}

function csrfToken(): string {
  if (typeof document === "undefined") return "";
  return document.cookie.split("; ").find((cookie) => cookie.startsWith("auto_at_csrf="))?.split("=")[1] ?? "";
}

export function idempotencyKey(): string { return crypto.randomUUID(); }

export async function apiRequest<T>(apiUrl: string, path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  // A FormData body needs the browser to write `multipart/form-data; boundary=...` itself.
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (init.method && !["GET", "HEAD"].includes(init.method)) headers.set("X-CSRF-Token", csrfToken());
  const response = await fetch(`${apiUrl}${path}`, { ...init, headers, credentials: "include" });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null;
    const detail = body?.detail;
    const code = detail && typeof detail === "object" && "code" in detail && typeof detail.code === "string" ? detail.code : undefined;
    throw new ControlPlaneError(response.status, typeof detail === "string" ? detail : "The control plane rejected this request.", code, detail && typeof detail === "object" && !Array.isArray(detail) ? detail as Record<string, unknown> : undefined);
  }
  return response.status === 204 ? undefined as T : response.json() as Promise<T>;
}

export function artifactDownloadUrl(apiUrl: string, runId: string, artifactId: string): string {
  return `${apiUrl}/api/v1/runs/${runId}/artifacts/${artifactId}`;
}

export function artifactArchiveDownloadUrl(apiUrl: string, runId: string): string {
  return `${apiUrl}/api/v1/runs/${runId}/artifacts.zip`;
}

export function artifactArchiveEntriesUrl(apiUrl: string, runId: string, artifactId: string): string {
  return `${apiUrl}/api/v1/runs/${runId}/artifacts/${artifactId}/archive-entries`;
}
