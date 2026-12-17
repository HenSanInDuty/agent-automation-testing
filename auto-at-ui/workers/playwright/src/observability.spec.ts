import { chromium, expect, test } from "@playwright/test";

import { existsSync } from "node:fs";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { mkdtemp, readdir, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { addRunnerObservabilityArtifacts, executeRequest } from "./execute.js";
import { logEvent, redact, RunnerEventSink, traceContext } from "./observability.js";

test("redacts sensitive fields and credential-shaped values", () => {
  expect(redact({ authorization: "Bearer private-token", url: "https://example.test/?token=private" })).toEqual({ authorization: "[REDACTED]", url: "https://example.test/?token=[REDACTED]" });
});

test("parses only valid W3C traceparent values", () => {
  expect(traceContext(`00-${"a".repeat(32)}-${"b".repeat(16)}-01`)).toEqual({ trace_id: "a".repeat(32), span_id: "b".repeat(16) });
  expect(traceContext("not-a-traceparent")).toEqual({});
});

test("emits a parseable common JSON envelope", () => {
  const emitted: string[] = [];
  const original = console.log;
  console.log = (line: string) => emitted.push(line);
  try {
    logEvent("info", "runner.request.accepted", "Accepted.", { run_id: "run-1", correlation_id: "correlation-1" });
  } finally {
    console.log = original;
  }
  expect(JSON.parse(emitted[0])).toMatchObject({ level: "info", event: "runner.request.accepted", run_id: "run-1", correlation_id: "correlation-1" });
});

test("caps redacted runner JSONL and creates a checksum-backed safe manifest", async () => {
  const sink = new RunnerEventSink({ run_id: "run-1", correlation_id: "correlation-1" }, 100);
  sink.record("runner.step.failed", "Bearer private-value?token=private-value");
  sink.record("runner.step.failed", "This record exceeds the remaining bounded runner-log budget.");
  const root = await mkdtemp(join(tmpdir(), "auto-at-runner-log-"));
  const artifacts: Array<{ kind: string; uri: string; content_type?: string }> = [];
  const evidence: Record<string, { checksum: string; size: number }> = {};
  try {
    await addRunnerObservabilityArtifacts(root, { run_id: "run-1", correlation_id: "correlation-1" } as never, artifacts, evidence, sink);
    const runnerLog = artifacts.find((artifact) => artifact.kind === "runner-log");
    const manifest = artifacts.find((artifact) => artifact.kind === "artifact-manifest");
    expect(runnerLog).toBeDefined();
    expect(manifest).toBeDefined();
    const log = await readFile(runnerLog!.uri.replace("file://", ""), "utf8");
    expect(log).not.toContain("private-value");
    expect(log.split("\n").filter(Boolean).every((line) => JSON.parse(line))).toBeTruthy();
    const parsedManifest = JSON.parse(await readFile(manifest!.uri.replace("file://", ""), "utf8"));
    expect(parsedManifest).toMatchObject({ schema_version: "v1", run_id: "run-1", correlation_id: "correlation-1" });
    expect(parsedManifest.artifacts[0]).toMatchObject({ name: "runner-log.jsonl", checksum: evidence[runnerLog!.uri].checksum });
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

// The cases below run a real Chromium in steps mode against a local page.
const hasChromium = existsSync(chromium.executablePath());
const stepsRequest = (runId: string, url: string, text: string, policy: Record<string, unknown> = {}) => ({
  contract_version: "v1", run_id: runId, correlation_id: "22222222-2222-4222-8222-222222222222",
  project_id: "33333333-3333-4333-8333-333333333333", test_case_id: "evidence-defaults",
  target_type: "web_ui", revision: "a".repeat(40),
  runner_config: { browser: "chromium", step_timeout_ms: 1500, steps: [{ action: "goto", url }, { action: "expect_text", text }] },
  // No `*_on_success` field: the worker must fall back to the contract default.
  artifact_policy: { trace_on_failure: true, video_on_failure: true, screenshot_on_failure: true, retain_days: 30, ...policy },
});

async function runSteps(runId: string, text: string, policy: Record<string, unknown> = {}) {
  const page = createServer((_request, response) => { response.writeHead(200, { "content-type": "text/html" }).end("<h1>Hello evidence</h1>"); });
  await new Promise<void>((resolve) => page.listen(0, "127.0.0.1", resolve));
  const root = await mkdtemp(join(tmpdir(), "auto-at-evidence-"));
  const stdout: string[] = [];
  const original = { log: console.log, warn: console.warn };
  console.log = (line: string) => stdout.push(line);
  console.warn = (line: string) => stdout.push(line);
  try {
    const url = `http://127.0.0.1:${(page.address() as AddressInfo).port}/`;
    const result = await executeRequest(stepsRequest(runId, url, text, policy), root);
    const videoDir = join(root, runId, "video");
    const leftoverVideos = (await readdir(videoDir).catch(() => [] as string[])).filter((name) => name.endsWith(".webm"));
    const runnerLog = await readFile(join(root, runId, "runner-log.jsonl"), "utf8");
    return { result, kinds: result.artifacts.map((artifact) => artifact.kind), stdout, leftoverVideos, runnerLog };
  } finally {
    console.log = original.log; console.warn = original.warn;
    page.closeAllConnections();
    await new Promise<void>((resolve) => page.close(() => resolve()));
    await rm(root, { recursive: true, force: true });
  }
}

test("a passing steps run keeps the closing screenshot but no trace or video by default", async () => {
  test.skip(!hasChromium, "requires the pinned Chromium");
  const run = await runSteps("aaaaaaaa-0000-4000-8000-000000000001", "Hello evidence");
  expect(run.result.status).toBe("passed");
  expect(run.kinds).toEqual(expect.arrayContaining(["screenshot", "step-history", "runner-log", "artifact-manifest"]));
  expect(run.kinds).not.toContain("trace");
  expect(run.kinds).not.toContain("video");
  // The video was recorded from the start; the temporary file must not outlive a passing run.
  expect(run.leftoverVideos).toEqual([]);
});

test("a failing steps run still keeps trace, video and screenshot by default", async () => {
  test.skip(!hasChromium, "requires the pinned Chromium");
  const run = await runSteps("aaaaaaaa-0000-4000-8000-000000000002", "text that is not on the page");
  expect(run.result.status).toBe("failed");
  expect(run.kinds).toEqual(expect.arrayContaining(["trace", "video", "screenshot", "runner-log", "artifact-manifest"]));
});

test("a policy that asks for trace and video on success still gets them", async () => {
  test.skip(!hasChromium, "requires the pinned Chromium");
  const run = await runSteps("aaaaaaaa-0000-4000-8000-000000000003", "Hello evidence", { trace_on_success: true, video_on_success: true });
  expect(run.result.status).toBe("passed");
  expect(run.kinds).toEqual(expect.arrayContaining(["trace", "video", "screenshot"]));
});

test("step progress goes to the runner log only, not to stdout; failures still warn on stdout", async () => {
  test.skip(!hasChromium, "requires the pinned Chromium");
  const pass = await runSteps("aaaaaaaa-0000-4000-8000-000000000004", "Hello evidence");
  const events = (lines: string[]) => lines.map((line) => JSON.parse(line).event as string);
  expect(events(pass.stdout)).not.toContain("runner.step.completed");
  expect(events(pass.stdout).filter((event) => event.startsWith("runner.evidence."))).toEqual([]);
  expect(events(pass.runnerLog.split("\n").filter(Boolean))).toEqual(expect.arrayContaining([
    "runner.step.completed", "runner.evidence.collection_started", "runner.evidence.collection_completed"]));

  const fail = await runSteps("aaaaaaaa-0000-4000-8000-000000000005", "text that is not on the page");
  const warning = fail.stdout.map((line) => JSON.parse(line)).find((line) => line.event === "runner.step.failed");
  expect(warning).toMatchObject({ level: "warn", event: "runner.step.failed", step_index: 2, action: "expect_text" });
});
