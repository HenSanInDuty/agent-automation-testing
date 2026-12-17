import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { mkdir, mkdtemp, readFile, readdir, rm, symlink, writeFile } from "node:fs/promises";
import { basename, join, resolve } from "node:path";
import { tmpdir } from "node:os";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { chromium, type Page } from "@playwright/test";

import {
  type ExecutionRequestV1,
  type ExecutionResultV1,
  validateExecutionRequestV1,
  validatePlaywrightTestSourceMode,
} from "./contract.js";
import { executionContext, logEvent, RunnerEventSink } from "./observability.js";
import { createGate, GateCancelledError, maxConcurrentRuns, WorkerBusyError } from "./run-gate.js";

export type Step =
  | { action: "goto"; url: string }
  | { action: "expect_text"; text: string }
  | { action: "click"; selector: string };

export type WebUiConfig = {
  browser: "chromium";
  step_timeout_ms: number;
  timeout_ms: number;
  steps: Step[];
};

const DEFAULT_STEP_TIMEOUT_MS = 10_000;
const DEFAULT_TIMEOUT_MS = 60_000;
const MAX_STEPS = 100;
const MAX_TIMEOUT_MS = 10 * 60_000;

export class ExecutionTimeoutError extends Error {}
const RUN_TIMEOUT_MS = 65_000;
// Control-plane waits 90 s on /execute (runners.py): queue wait + the 65 s run ceiling must stay under it.
const DEFAULT_QUEUE_WAIT_MS = 20_000;
/** One slot per Chromium-bearing run (/execute only; /preflight launches no browser). Exported for tests. */
export const executionGate = createGate(maxConcurrentRuns());
export { WorkerBusyError };
const queueWaitMs = (): number => {
  const value = Number(process.env.WORKER_QUEUE_WAIT_MS);
  return Number.isInteger(value) && value >= 0 ? value : DEFAULT_QUEUE_WAIT_MS;
};
export class ExecutionCancelledError extends Error {}
export type ProgressReporter = (stage: string, status: string, safeSummary: string) => void;
export type SourcePreflightResult = { accepted: true } | { accepted: false; reason: string };

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

function timeoutOf(value: unknown, name: string, defaultValue: number): number {
  if (value === undefined) return defaultValue;
  if (
    typeof value !== "number" ||
    !Number.isInteger(value) ||
    value < 1 ||
    value > MAX_TIMEOUT_MS
  ) {
    throw new Error(`${name} must be an integer between 1 and ${MAX_TIMEOUT_MS}`);
  }
  return value;
}

function stepOf(value: unknown): Step {
  if (!isObject(value)) throw new Error("each web_ui step must be an object");
  if (value.action === "goto" && typeof value.url === "string" && value.url.length > 0) {
    let url: URL;
    try {
      url = new URL(value.url);
    } catch {
      throw new Error("goto step url must be an absolute URL");
    }
    if (!["http:", "https:"].includes(url.protocol)) {
      throw new Error("goto step url must use http or https");
    }
    return { action: "goto", url: value.url };
  }
  if (value.action === "expect_text" && typeof value.text === "string" && value.text.length > 0) {
    return { action: "expect_text", text: value.text };
  }
  if (value.action === "click" && typeof value.selector === "string" && value.selector.length > 0) {
    return { action: "click", selector: value.selector };
  }
  throw new Error("web_ui step is invalid");
}

export function configOf(request: ExecutionRequestV1): WebUiConfig {
  if (request.target_type !== "web_ui") throw new Error("Playwright supports only web_ui targets");
  const config = request.runner_config;
  if (config.browser !== undefined && config.browser !== "chromium") throw new Error("only pinned chromium is supported");
  if (!Array.isArray(config.steps) || config.steps.length === 0 || config.steps.length > MAX_STEPS) {
    throw new Error(`web_ui steps must contain between 1 and ${MAX_STEPS} entries`);
  }
  return {
    browser: "chromium",
    step_timeout_ms: timeoutOf(config.step_timeout_ms, "step_timeout_ms", DEFAULT_STEP_TIMEOUT_MS),
    timeout_ms: timeoutOf(config.timeout_ms, "timeout_ms", DEFAULT_TIMEOUT_MS),
    steps: config.steps.map(stepOf),
  };
}

async function addEvidence(
  root: string, runId: string, kind: string, extension: string, contentType: string, body: Buffer | string,
  artifacts: ExecutionResultV1["artifacts"], evidence: Record<string, { checksum: string; size: number }>,
): Promise<void> {
  const directory = resolve(root, runId);
  await mkdir(directory, { recursive: true });
  const path = join(directory, `${kind}.${extension}`);
  const bytes = typeof body === "string" ? Buffer.from(body) : body;
  await writeFile(path, bytes);
  const uri = `file://${path}`;
  artifacts.push({ kind, uri, content_type: contentType });
  evidence[uri] = { checksum: createHash("sha256").update(bytes).digest("hex"), size: bytes.length };
}

export async function addRunnerObservabilityArtifacts(
  root: string, request: ExecutionRequestV1, artifacts: ExecutionResultV1["artifacts"],
  evidence: Record<string, { checksum: string; size: number }>, sink: RunnerEventSink,
): Promise<void> {
  try {
    sink.record("runner.execution.terminal", "Runner reached its terminal result.");
    sink.record("artifact.runner_log.created", "Runner log artifact was created.");
    await addEvidence(root, request.run_id, "runner-log", "jsonl", "application/x-ndjson", sink.serialize(), artifacts, evidence);
    const manifest = {
      schema_version: "v1", run_id: request.run_id, correlation_id: request.correlation_id,
      created_at: new Date().toISOString(),
      artifacts: artifacts.map((artifact) => ({
        name: basename(new URL(artifact.uri).pathname), kind: artifact.kind,
        content_type: artifact.content_type, checksum: evidence[artifact.uri]?.checksum,
        size: evidence[artifact.uri]?.size,
      })),
    };
    await addEvidence(root, request.run_id, "artifact-manifest", "json", "application/json", JSON.stringify(manifest), artifacts, evidence);
  } catch {
    // Staging diagnostics must never influence a deterministic runner verdict.
  }
}

async function performStep(page: Page, step: Step, timeout: number): Promise<void> {
  if (step.action === "goto") await page.goto(step.url, { timeout, waitUntil: "domcontentloaded" });
  else if (step.action === "expect_text") await page.getByText(step.text, { exact: false }).waitFor({ timeout });
  else if (step.action === "click") await page.locator(step.selector).click({ timeout });
}

async function withinTimeout<T>(
  operation: Promise<T>,
  timeoutMs: number,
  signal?: AbortSignal,
): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let removeAbortListener: (() => void) | undefined;
  try {
    const operations: Promise<T>[] = [
      operation,
      new Promise<T>((_, reject) => {
        timer = setTimeout(
          () => reject(new ExecutionTimeoutError(`Browser run exceeded ${timeoutMs}ms.`)),
          timeoutMs,
        );
      }),
    ];
    if (signal !== undefined) {
      if (signal.aborted) throw new ExecutionCancelledError("Browser run was cancelled.");
      operations.push(
        new Promise<T>((_, reject) => {
          const abort = () => reject(new ExecutionCancelledError("Browser run was cancelled."));
          signal.addEventListener("abort", abort, { once: true });
          removeAbortListener = () => signal.removeEventListener("abort", abort);
        }),
      );
    }
    return await Promise.race(operations);
  } finally {
    if (timer !== undefined) clearTimeout(timer);
    removeAbortListener?.();
  }
}

function policyResult(request: ExecutionRequestV1, startedAt: string, reason: string): ExecutionResultV1 {
  return {
    contract_version: "v1", run_id: request.run_id, correlation_id: request.correlation_id,
    status: "errored", started_at: startedAt, completed_at: new Date().toISOString(),
    summary: "Generated source blocked by execution policy.", artifacts: [],
    runner_metadata: { browser: "chromium", source_hash: String(request.runner_config.source_hash ?? ""), policy_blocked: true, policy_reason: reason, evidence: {} },
  };
}

/** Infrastructure failure (not a policy decision): `errored`, never `policy_blocked`. */
export function infraResult(request: ExecutionRequestV1, startedAt: string, kind: string, summary: string, detail: string): ExecutionResultV1 {
  return {
    contract_version: "v1", run_id: request.run_id, correlation_id: request.correlation_id,
    status: "errored", started_at: startedAt, completed_at: new Date().toISOString(),
    summary, artifacts: [],
    runner_metadata: { browser: "chromium", source_hash: String(request.runner_config.source_hash ?? ""), policy_blocked: false, infra_error: kind, infra_reason: detail.slice(0, 500), evidence: {} },
  };
}

const SPAWN_CODES = new Set(["EAGAIN", "ENOMEM", "EMFILE", "ENFILE"]);
export function infraKindOf(error: unknown): { kind: string; summary: string } | undefined {
  if (error instanceof ExecutionTimeoutError) {
    return { kind: "timeout", summary: "Worker infrastructure error: the browser run exceeded the worker time limit." };
  }
  const code = (error as { code?: unknown } | null)?.code;
  const text = error instanceof Error ? error.message : String(error);
  if ((typeof code === "string" && SPAWN_CODES.has(code)) || /pthread_create|EAGAIN|Failed to launch|spawn \S+ E[A-Z]+/.test(text)) {
    return { kind: "spawn", summary: "Worker infrastructure error: the browser process could not be started (worker resources exhausted)." };
  }
  return undefined;
}

async function filesBelow(directory: string): Promise<string[]> {
  const entries = await readdir(directory, { withFileTypes: true }).catch(() => []);
  return (await Promise.all(entries.map(async (entry) => {
    const path = join(directory, entry.name);
    return entry.isDirectory() ? filesBelow(path) : [path];
  }))).flat();
}

/**
 * `use.trace|video|screenshot` of the generated Playwright config.  A missing `*_on_success` falls back to the
 * contract default (`ArtifactPolicy`): trace and video only when the run fails, the closing screenshot always.
 */
export function playwrightEvidenceModes(policy: ExecutionRequestV1["artifact_policy"]): { trace: string; video: string; screenshot: string } {
  return {
    trace: policy.trace_on_success ?? false ? "on" : "retain-on-failure",
    video: policy.video_on_success ?? false ? "on" : "retain-on-failure",
    screenshot: policy.screenshot_on_success ?? true ? "on" : "only-on-failure",
  };
}

const MAX_REPORTED_TESTS = 200;
const MAX_ERROR_MESSAGE_CHARS = 500;
// Kinds the runner itself writes; a per-test kind must never reuse one of them.
const RESERVED_KINDS = ["playwright-output", "origin-policy", "runner-log", "artifact-manifest"];

export type ReportedAttachment = { name: string; kind: string };
export type ReportedTest = {
  title: string; status: string; flaky: boolean; retries: number; duration_ms: number;
  error_message: string | null; annotations: Array<{ type: string; description: string }>;
  attachments: ReportedAttachment[];
};
export type ParsedTestReport = {
  tests: ReportedTest[]; tests_truncated: boolean;
  /** Absolute attachment path -> its record in `tests`, so the caller can name the artifact. */
  byPath: Map<string, ReportedAttachment>;
};

const slug = (value: string): string =>
  value.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/[^a-z0-9@]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60) || "x";

/**
 * Pure: Playwright JSON reporter output -> one record per test.  Returns
 * undefined when the report is not recognisable, so the caller omits `tests`.
 */
export function parseJsonReport(report: unknown): ParsedTestReport | undefined {
  if (!isObject(report) || !Array.isArray(report.suites)) return undefined;
  const found: Record<string, unknown>[] = [];
  const walk = (suite: unknown): void => {
    if (!isObject(suite)) return;
    for (const spec of Array.isArray(suite.specs) ? suite.specs : []) {
      if (!isObject(spec)) continue;
      for (const item of Array.isArray(spec.tests) ? spec.tests : []) {
        if (isObject(item)) found.push({ ...item, title: String(spec.title ?? "") });
      }
    }
    (Array.isArray(suite.suites) ? suite.suites : []).forEach(walk);
  };
  report.suites.forEach(walk);

  const used = new Set(RESERVED_KINDS);
  const byPath = new Map<string, ReportedAttachment>();
  const tests = found.slice(0, MAX_REPORTED_TESTS).map((item): ReportedTest => {
    const results = (Array.isArray(item.results) ? item.results : []).filter(isObject);
    const last = results.at(-1);
    const firstError = Array.isArray(last?.errors) ? last.errors.find(isObject) : undefined;
    const message = firstError?.message ?? (isObject(last?.error) ? last.error.message : undefined);
    const attachments: ReportedAttachment[] = [];
    for (const result of results) {
      for (const attachment of Array.isArray(result.attachments) ? result.attachments : []) {
        // Inline attachments have no file, hence no artifact to name.
        if (!isObject(attachment) || typeof attachment.path !== "string") continue;
        const base = `${slug(String(item.title))}-${slug(String(attachment.name ?? "file"))}`;
        let kind = base;
        for (let n = 2; used.has(kind); n += 1) kind = `${base}-${n}`;
        used.add(kind);
        const record = { name: String(attachment.name ?? ""), kind };
        attachments.push(record);
        byPath.set(resolve(attachment.path), record);
      }
    }
    return {
      title: String(item.title), flaky: item.status === "flaky",
      status: typeof last?.status === "string" ? last.status : item.status === "skipped" ? "skipped" : "interrupted",
      retries: Math.max(0, results.length - 1),
      duration_ms: Math.round(results.reduce((sum, r) => sum + (typeof r.duration === "number" ? r.duration : 0), 0)),
      error_message: typeof message === "string"
        ? message.replace(/\u001b\[[0-9;]*m/g, "").slice(0, MAX_ERROR_MESSAGE_CHARS) : null,
      annotations: (Array.isArray(item.annotations) ? item.annotations : []).filter(isObject).map((a) => (
        { type: String(a.type ?? ""), description: String(a.description ?? "") })),
      attachments,
    };
  });
  return { tests, tests_truncated: found.length > MAX_REPORTED_TESTS, byPath };
}

/**
 * Validate that generated source can be loaded by the pinned Playwright Test
 * runtime without launching a browser or producing a test verdict.  This is a
 * pre-dispatch gate: it intentionally uses the same isolated workspace and
 * dependency tree as execution so generated TypeScript cannot pass a weaker
 * control-plane-only check and fail only after a run has been created.
 */
export async function preflightPlaywrightTestSource(value: unknown): Promise<SourcePreflightResult> {
  let request: ExecutionRequestV1;
  let config;
  try {
    request = validateExecutionRequestV1(value);
    if (request.runner_config.mode !== "playwright_test_source") {
      return { accepted: false, reason: "preflight supports only playwright_test_source mode" };
    }
    config = validatePlaywrightTestSourceMode(request.runner_config);
  } catch (error) {
    return { accepted: false, reason: error instanceof Error ? error.message : "invalid execution request" };
  }

  // Not gated: `test --list` only loads the source in a node process, no Chromium, and the
  // control-plane reads any preflight failure as "source is broken", so it must never queue or 503.
  const workspace = await mkdtemp(join(tmpdir(), "auto-at-preflight-"));
  try {
    const workerRoot = fileURLToPath(new URL("../", import.meta.url));
    const runner = join(workerRoot, "node_modules", "@playwright/test/cli.js");
    await writeFile(join(workspace, "generated.spec.ts"), config.playwright_test_source, { mode: 0o400 });
    await writeFile(join(workspace, "package.json"), "{\"type\":\"module\"}\n", { mode: 0o400 });
    await symlink(join(workerRoot, "node_modules"), join(workspace, "node_modules"), "junction");
    await writeFile(join(workspace, "playwright.config.ts"), "import { defineConfig } from '@playwright/test';\nexport default defineConfig({ testDir: '.', testMatch: 'generated.spec.ts', workers: 1 });\n", { mode: 0o400 });
    const child = spawn(process.execPath, [runner, "test", "--list", "--config=playwright.config.ts"], {
      cwd: workspace,
      env: { PATH: process.env.PATH ?? "", HOME: workspace, TMPDIR: workspace },
      stdio: ["ignore", "ignore", "ignore"],
    });
    const exit = await withinTimeout(new Promise<number | null>((resolveExit, reject) => {
      child.once("error", reject); child.once("exit", resolveExit);
    }), 10_000).catch((error) => { child.kill("SIGKILL"); throw error; });
    return exit === 0
      ? { accepted: true }
      : { accepted: false, reason: "generated source could not be loaded by pinned Playwright Test" };
  } catch (error) {
    return {
      accepted: false,
      reason: error instanceof ExecutionTimeoutError
        ? "generated source preflight timed out"
        : "generated source could not be loaded by pinned Playwright Test",
    };
  } finally {
    await rm(workspace, { recursive: true, force: true });
  }
}

async function executePlaywrightTestSource(
  request: ExecutionRequestV1, artifactRoot: string, signal?: AbortSignal,
): Promise<ExecutionResultV1> {
  const startedAt = new Date().toISOString();
  let config;
  try {
    config = validatePlaywrightTestSourceMode(request.runner_config);
  } catch (error) {
    return policyResult(request, startedAt, error instanceof Error ? error.message : String(error));
  }
  if (signal?.aborted) throw new ExecutionCancelledError("Browser run was cancelled.");
  // Queue time is not run time: the 65 s ceiling below starts only after a slot is held.
  let releaseSlot: () => void;
  try {
    releaseSlot = await executionGate.acquire(queueWaitMs(), signal);
  } catch (error) {
    if (error instanceof GateCancelledError) throw new ExecutionCancelledError("Browser run was cancelled.");
    if (error instanceof WorkerBusyError) {
      return infraResult(request, startedAt, "worker_busy", "Worker busy: no browser execution slot became free in time; retry the run.", error.message);
    }
    throw error;
  }
  const workspace = await mkdtemp(join(tmpdir(), "auto-at-generated-")).catch((error) => { releaseSlot(); throw error; });
  const artifacts: ExecutionResultV1["artifacts"] = [];
  const evidence: Record<string, { checksum: string; size: number }> = {};
  try {
    const resultDirectory = join(workspace, "test-results");
    const policyEvidence = join(workspace, "origin-policy.json");
    const workerRoot = fileURLToPath(new URL("../", import.meta.url));
    const runner = join(workerRoot, "node_modules", "@playwright/test/cli.js");
    const guard = fileURLToPath(new URL("./origin-guard.cjs", import.meta.url));
    await writeFile(join(workspace, "generated.spec.ts"), config.playwright_test_source, { mode: 0o400 });
    await writeFile(join(workspace, "package.json"), "{\"type\":\"module\"}\n", { mode: 0o400 });
    await symlink(join(workerRoot, "node_modules"), join(workspace, "node_modules"), "junction");
    const { trace, video, screenshot } = playwrightEvidenceModes(request.artifact_policy);
    await writeFile(join(workspace, "playwright.config.ts"), `import { defineConfig } from '@playwright/test';\nexport default defineConfig({ testDir: '.', testMatch: 'generated.spec.ts', outputDir: ${JSON.stringify(resultDirectory)}, timeout: 60000, workers: 1, use: { trace: '${trace}', video: '${video}', screenshot: '${screenshot}', serviceWorkers: 'block' } });\n`, { mode: 0o400 });
    const workerHome = process.env.HOME ?? "/home/pwuser";
    const browserPath = existsSync("/ms-playwright")
      ? "/ms-playwright"
      : join(workerHome, ".cache", "ms-playwright");
    // Outside `test-results`, so the report never becomes an artifact.
    const jsonReport = join(workspace, "results.json");
    const child = spawn(process.execPath, [runner, "test", "--config=playwright.config.ts", "--reporter=line,json"], {
      cwd: workspace,
      env: {
        PATH: process.env.PATH ?? "", HOME: workspace, TMPDIR: workspace,
        // The temporary HOME isolates generated source from the worker account,
        // but browser binaries remain part of the pinned Playwright image.
        PLAYWRIGHT_BROWSERS_PATH: browserPath,
        PLAYWRIGHT_ALLOWED_ORIGINS: JSON.stringify(config.allowed_origins),
        PLAYWRIGHT_POLICY_EVIDENCE: policyEvidence,
        PLAYWRIGHT_JSON_OUTPUT_NAME: jsonReport,
        NODE_OPTIONS: `--require ${guard}`,
      },
      stdio: ["ignore", "pipe", "pipe"],
    });
    const output: Buffer[] = [];
    child.stdout.on("data", (chunk: Buffer) => output.push(chunk));
    child.stderr.on("data", (chunk: Buffer) => output.push(chunk));
    const exit = await withinTimeout(new Promise<number | null>((resolveExit, reject) => {
      child.once("error", reject); child.once("exit", resolveExit);
    }), RUN_TIMEOUT_MS, signal).catch((error) => { child.kill("SIGKILL"); throw error; });
    const policy = await readFile(policyEvidence, "utf8").catch(() => "[]");
    const policyViolations = JSON.parse(policy) as unknown;
    // Missing or corrupt report: no `tests` key, everything else as before.
    const report = parseJsonReport(await readFile(jsonReport, "utf8").then(JSON.parse).catch(() => undefined));
    const result = {
      contract_version: "v1" as const, run_id: request.run_id, correlation_id: request.correlation_id,
      status: exit === 0 ? "passed" as const : "failed" as const, started_at: startedAt,
      completed_at: new Date().toISOString(), summary: exit === 0 ? "Playwright Test passed." : "Playwright Test reported a failure.",
      artifacts, runner_metadata: {
        browser: "chromium", playwright_version: "1.50.1", source_hash: config.source_hash,
        policy_blocked: false, blocked_external_origins: policyViolations, evidence,
      },
    };
    await addEvidence(artifactRoot, request.run_id, "playwright-output", "txt", "text/plain", Buffer.concat(output), artifacts, evidence);
    await addEvidence(artifactRoot, request.run_id, "origin-policy", "json", "application/json", policy, artifacts, evidence);
    // One test keeps the legacy `playwright-N` kinds (existing runs and drafts are unchanged);
    // several tests get `<title>-<attachment>` kinds so evidence can be tied back to a test.
    const perTest = report !== undefined && report.tests.length > 1;
    for (const file of await filesBelow(resultDirectory)) {
      const extension = file.split(".").pop() ?? "bin";
      const owner = report?.byPath.get(resolve(file));
      const legacyKind = `playwright-${artifacts.length}`;
      if (owner !== undefined && !perTest) owner.kind = legacyKind;
      await addEvidence(artifactRoot, request.run_id, perTest && owner ? owner.kind : legacyKind, extension, "application/octet-stream", await readFile(file), artifacts, evidence);
    }
    if (report !== undefined) {
      Object.assign(result.runner_metadata, { tests: report.tests, tests_truncated: report.tests_truncated });
    }
    result.artifacts = artifacts;
    result.runner_metadata.evidence = evidence;
    return result;
  } catch (error) {
    if (error instanceof ExecutionCancelledError) throw error;
    const message = error instanceof Error ? error.message : String(error);
    const infra = infraKindOf(error);
    if (infra !== undefined) return infraResult(request, startedAt, infra.kind, infra.summary, message);
    return policyResult(request, startedAt, message);
  } finally {
    await rm(workspace, { recursive: true, force: true });
    releaseSlot();
  }
}

export async function executeRequest(value: unknown, artifactRoot = process.env.ARTIFACT_ROOT ?? "/artifacts", signal?: AbortSignal, report?: ProgressReporter): Promise<ExecutionResultV1> {
  const request = validateExecutionRequestV1(value);
  const logContext = executionContext(request);
  if (request.runner_config.mode === "playwright_test_source") {
    const runnerLog = new RunnerEventSink(logContext);
    runnerLog.record("runner.validation.completed", "Execution request validation completed.");
    const result = await executePlaywrightTestSource(request, artifactRoot, signal);
    const evidence = result.runner_metadata.evidence;
    if (evidence && typeof evidence === "object" && !Array.isArray(evidence)) {
      await addRunnerObservabilityArtifacts(
        artifactRoot,
        request,
        result.artifacts,
        evidence as Record<string, { checksum: string; size: number }>,
        runnerLog,
      );
    }
    return result;
  }
  const config = configOf(request);
  if (signal?.aborted) throw new ExecutionCancelledError("Browser run was cancelled.");
  const startedAt = new Date().toISOString();
  const artifacts: ExecutionResultV1["artifacts"] = [];
  const evidence: Record<string, { checksum: string; size: number }> = {};
  const runnerLog = new RunnerEventSink(logContext);
  runnerLog.record("runner.validation.completed", "Execution request validation completed.");
  const steps: Array<{ step: Step; status: "passed" | "failed"; error?: string }> = [];
  const consoleErrors: string[] = [];
  const networkFailures: string[] = [];
  const browser = await chromium.launch({ headless: true });
  runnerLog.record("runner.browser.started", "Pinned browser started.");
  logEvent("info", "runner.browser.started", "Pinned browser started.", logContext);
  report?.("browser.launched", "running", "Browser launched.");
  // Video is recorded from the start when failures keep it (the verdict is not known yet);
  // a passing run drops the file unless the policy asks to keep it.
  const retainVisualEvidence = request.artifact_policy.video_on_success ?? false;
  const context = await browser.newContext({ recordVideo: (request.artifact_policy.video_on_failure || retainVisualEvidence) ? { dir: join(artifactRoot, request.run_id, "video") } : undefined });
  const page = await context.newPage();
  const video = page.video();
  page.on("console", (message) => { if (message.type() === "error") consoleErrors.push(message.text()); });
  page.on("requestfailed", (requestFailed) => networkFailures.push(`${requestFailed.method()} ${requestFailed.url()} ${requestFailed.failure()?.errorText ?? "failed"}`));
  await context.tracing.start({ screenshots: true, snapshots: true });
  let status: ExecutionResultV1["status"] = "passed";
  let summary = "All configured browser steps passed.";
  try {
    await withinTimeout(
      (async () => {
        for (const [index, step] of config.steps.entries()) {
          try {
            report?.(`browser.todo.${index + 1}`, "running", `Browser todo step ${index + 1} started.`);
            runnerLog.record("runner.step.started", "Browser step started.", { step_index: index + 1, action: step.action });
            await performStep(page, step, config.step_timeout_ms);
            steps.push({ step, status: "passed" });
            runnerLog.record("runner.step.completed", "Browser step completed.", { step_index: index + 1, action: step.action });
            report?.(`browser.todo.${index + 1}`, "passed", `Browser todo step ${index + 1} passed.`);
          } catch (error) {
            const message = error instanceof Error ? error.message : String(error);
            steps.push({ step, status: "failed", error: message });
            runnerLog.record("runner.step.failed", "Browser step failed.", { step_index: index + 1, action: step.action });
            logEvent("warn", "runner.step.failed", "Browser step failed.", logContext, { step_index: index + 1, action: step.action });
            status = "failed";
            summary = `Browser step failed: ${step.action}.`;
            report?.(`browser.todo.${index + 1}`, "failed", `Browser todo step ${index + 1} failed.`);
            break;
          }
        }
      })(),
      config.timeout_ms, signal,
    );
  } catch (error) {
    if (error instanceof ExecutionCancelledError) {
      throw error;
    } else if (error instanceof ExecutionTimeoutError) {
      runnerLog.record("runner.execution.timed_out", "Browser execution timed out.");
      status = "failed";
      summary = error.message;
    } else {
      status = "errored";
      summary = error instanceof Error ? error.message : String(error);
    }
  } finally {
    report?.("evidence.collection", "running", "Collecting configured evidence.");
    runnerLog.record("runner.evidence.collection_started", "Evidence collection started.");
    const snapshot = await page.locator("body").innerText().catch(() => "");
    const dom = await page.locator("body").evaluate((body) => body.outerHTML.slice(0, 20_000)).catch(() => "");
    const accessibility = await page.accessibility.snapshot().catch(() => null);
    await addEvidence(artifactRoot, request.run_id, "step-history", "json", "application/json", JSON.stringify(steps), artifacts, evidence);
    await addEvidence(artifactRoot, request.run_id, "page-url", "txt", "text/plain", page.url(), artifacts, evidence);
    await addEvidence(artifactRoot, request.run_id, "accessibility", "json", "application/json", JSON.stringify(accessibility), artifacts, evidence);
    await addEvidence(artifactRoot, request.run_id, "dom-fragment", "html", "text/html", dom || snapshot, artifacts, evidence);
    await addEvidence(artifactRoot, request.run_id, "console-errors", "json", "application/json", JSON.stringify(consoleErrors), artifacts, evidence);
    await addEvidence(artifactRoot, request.run_id, "network-failures", "json", "application/json", JSON.stringify(networkFailures), artifacts, evidence);
    if ((status !== "passed" && request.artifact_policy.screenshot_on_failure) || (status === "passed" && (request.artifact_policy.screenshot_on_success ?? true))) {
      const image = await page.screenshot({ fullPage: true }).catch(() => Buffer.alloc(0));
      await addEvidence(artifactRoot, request.run_id, "screenshot", "png", "image/png", image, artifacts, evidence);
    }
    if ((status !== "passed" && request.artifact_policy.trace_on_failure) || (status === "passed" && (request.artifact_policy.trace_on_success ?? false))) {
      const tracePath = join(artifactRoot, request.run_id, "trace.zip");
      await context.tracing.stop({ path: tracePath });
      const trace = await readFile(tracePath);
      await addEvidence(artifactRoot, request.run_id, "trace", "zip", "application/zip", trace, artifacts, evidence);
    } else await context.tracing.stop();
    await context.close();
    if (video !== null) {
      const videoPath = await video.path();
      if (status !== "passed" || retainVisualEvidence) {
        await addEvidence(artifactRoot, request.run_id, "video", "webm", "video/webm", await readFile(videoPath), artifacts, evidence);
      } else {
        await rm(videoPath, { force: true });
      }
    }
    await browser.close();
    runnerLog.record("runner.evidence.collection_completed", "Evidence collection completed.");
    report?.("evidence.collection", "passed", "Evidence collection completed.");
  }
  await addRunnerObservabilityArtifacts(artifactRoot, request, artifacts, evidence, runnerLog);
  return { contract_version: "v1", run_id: request.run_id, correlation_id: request.correlation_id, status, started_at: startedAt, completed_at: new Date().toISOString(), summary, artifacts, runner_metadata: { browser: "chromium", playwright_version: "1.50.1", steps, console_errors: consoleErrors, network_failures: networkFailures, evidence } };
}
