import { createServer, type IncomingMessage } from "node:http";

import type { ExecutionResultV1 } from "./contract.js";
import { executeRequest, preflightPlaywrightTestSource } from "./execute.js";
import { executionContext, logEvent } from "./observability.js";
import { createRunLedger } from "./run-ledger.js";
import { openVisionDisplay } from "./vision-display.js";
import { visualHttpHandler } from "./vision-http.js";

const port = Number(process.env.PORT ?? "7100");
// `VISION_LIVE_DISPLAY=xvfb`: agent sessions run a headed browser on a private virtual display (needs Xvfb).
const handleVisual = visualHttpHandler(process.env.ARTIFACT_ROOT ?? "/artifacts", () => process.env.VISION_WORKER_SECRET,
  process.env.VISION_LIVE_DISPLAY === "xvfb" ? () => openVisionDisplay(process.env) : undefined);
const activeExecutions = new Map<string, AbortController>();
const cancelledRuns = new Set<string>();
// ponytail: 20 minutes is the control-plane's dispatch deadline (RUN_DISPATCH_DEADLINE_SECONDS, default 1200);
// after it no re-send comes. A result with `infra_error` (worker busy, spawn failure) ran no browser: not kept.
const executions = createRunLedger<ExecutionResultV1>({
  ttlMs: 20 * 60_000, limit: 64, keep: (result) => result.runner_metadata.infra_error === undefined,
});

type ProgressPayload = {
  run_id: string;
  correlation_id?: unknown;
};

function progressTenantId(request: IncomingMessage): string | undefined {
  const value = request.headers["x-auto-at-progress-tenant-id"];
  return typeof value === "string" && value.length > 0 ? value : undefined;
}

function reportProgress(payload: ProgressPayload, tenantId: string | undefined, stage: string, status: string, safeSummary: string): void {
  const url = process.env.PROGRESS_CALLBACK_URL;
  const secret = process.env.PROGRESS_CALLBACK_SECRET;
  if (!url || !secret || typeof payload.correlation_id !== "string" || typeof tenantId !== "string") return;
  void fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json", "x-worker-progress-secret": secret },
    body: JSON.stringify({ contract_version: "v1", tenant_id: tenantId, run_id: payload.run_id,
      correlation_id: payload.correlation_id, stage, status, safe_summary: safeSummary }),
  }).catch(() => undefined);
}

createServer(async (request, response) => {
  const received = performance.now();
  const url = request.url ?? "";
  if (url.startsWith("/visual-explorations")) {
    await handleVisual(request, response);
    return;
  }
  if (!["POST", "DELETE"].includes(request.method ?? "") || !["/execute", "/preflight", "/cancel"].includes(url)) {
    logEvent("warn", "runner.request.rejected", "Worker request route was rejected."); response.writeHead(404).end(); return;
  }
  const chunks: Buffer[] = [];
  for await (const chunk of request) chunks.push(Buffer.from(chunk));
  try {
    const payload = JSON.parse(Buffer.concat(chunks).toString("utf8")) as ProgressPayload;
    const context = executionContext(payload);
    const tenantId = progressTenantId(request);
    if (typeof payload.run_id !== "string" || payload.run_id.length === 0) throw new Error("run_id is required");
    if (request.url === "/cancel") {
      logEvent("info", "runner.request.cancelled", "Cancellation request accepted.", context);
      cancelledRuns.add(payload.run_id);
      // A cancel only has to outlive a late `/execute` of the same run: keep the newest 1024, drop the oldest.
      if (cancelledRuns.size > 1024) cancelledRuns.delete(cancelledRuns.values().next().value as string);
      activeExecutions.get(payload.run_id)?.abort();
      response.writeHead(202, { "content-type": "application/json" }).end(JSON.stringify({ run_id: payload.run_id, status: "cancellation_requested" }));
      return;
    }
    if (request.url === "/preflight") {
      const result = await preflightPlaywrightTestSource(payload);
      logEvent("info", "runner.request.preflight_completed", "Preflight request completed.", context, { accepted: result.accepted });
      response.writeHead(200, { "content-type": "application/json" }).end(JSON.stringify(result));
      return;
    }
    if (cancelledRuns.has(payload.run_id)) throw new Error("run was cancelled before execution");
    const { result, joined } = await executions.run(payload.run_id, async () => {
      const controller = new AbortController();
      activeExecutions.set(payload.run_id, controller);
      try {
        logEvent("info", "runner.request.accepted", "Execution request accepted.", context);
        reportProgress(payload, tenantId, "validation", "running", "Worker accepted the execution request.");
        reportProgress(payload, tenantId, "browser.launch", "running", "Browser execution is starting.");
        const outcome = await executeRequest(
          payload,
          process.env.ARTIFACT_ROOT ?? "/artifacts",
          controller.signal,
          (stage, status, summary) => reportProgress(payload, tenantId, stage, status, summary),
        );
        reportProgress(payload, tenantId, "terminal", outcome.status, "Worker returned its deterministic result.");
        logEvent("info", "runner.execution.completed", "Browser execution completed.", context, { status: outcome.status, duration_ms: Math.round(performance.now() - received) });
        return outcome;
      } finally {
        activeExecutions.delete(payload.run_id);
      }
    });
    // A re-send of a run this worker already has (the dispatcher died or timed out): no second browser run.
    if (joined) logEvent("info", "runner.request.joined", "Execution request answered from the run already known for this run_id.", context, { status: result.status });
    response.writeHead(200, { "content-type": "application/json" }).end(JSON.stringify(result));
  } catch {
    logEvent("warn", "runner.request.validation_failed", "Worker request validation failed.");
    response.writeHead(422, { "content-type": "application/json" }).end(JSON.stringify({ detail: "Execution request rejected." }));
  }
}).listen(port, "0.0.0.0");
