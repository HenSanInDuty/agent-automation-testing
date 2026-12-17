import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

import {
  executeRequest, executionGate, ExecutionCancelledError, ExecutionTimeoutError, infraKindOf, infraResult, preflightPlaywrightTestSource, WorkerBusyError,
} from "./execute.js";
import { createGate, GateCancelledError, maxConcurrentRuns } from "./run-gate.js";

const fixtures = new URL("../../../packages/contracts/fixtures/execution-v1/", import.meta.url);
const fixture = async (name: string) => JSON.parse(await readFile(fileURLToPath(new URL(name, fixtures)), "utf8")) as Record<string, unknown>;
const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

test.describe.configure({ mode: "serial" });

test("never runs more callers than the limit and lets every waiter through", async () => {
  const gate = createGate(2);
  let running = 0;
  let peak = 0;
  let finished = 0;
  await Promise.all(Array.from({ length: 12 }, async () => {
    const release = await gate.acquire(5_000);
    running += 1;
    peak = Math.max(peak, running);
    await pause(5);
    running -= 1;
    finished += 1;
    release();
  }));
  expect(peak).toBe(2);
  expect(finished).toBe(12);
  expect(gate.active).toBe(0);
  expect(gate.waiting).toBe(0);
});

test("a waiter takes the slot as soon as one is released, in arrival order", async () => {
  const gate = createGate(1);
  const first = await gate.acquire(1_000);
  const order: number[] = [];
  const second = gate.acquire(1_000).then((release) => { order.push(2); return release; });
  const third = gate.acquire(1_000).then((release) => { order.push(3); return release; });
  await pause(10);
  expect(gate.waiting).toBe(2);
  first();
  (await second)();
  (await third)();
  expect(order).toEqual([2, 3]);
  expect(gate.active).toBe(0);
});

test("a waiter that exceeds the wait is refused as busy and leaves the queue", async () => {
  const gate = createGate(1);
  const held = await gate.acquire(1_000);
  await expect(gate.acquire(30)).rejects.toBeInstanceOf(WorkerBusyError);
  expect(gate.waiting).toBe(0);
  held();
  expect(gate.active).toBe(0);
});

test("aborting a waiter removes it from the queue without consuming a slot", async () => {
  const gate = createGate(1);
  const held = await gate.acquire(1_000);
  const controller = new AbortController();
  const waiting = gate.acquire(5_000, controller.signal);
  controller.abort();
  await expect(waiting).rejects.toBeInstanceOf(GateCancelledError);
  expect(gate.waiting).toBe(0);
  held();
  expect(gate.active).toBe(0);
  await expect(gate.acquire(5_000, controller.signal)).rejects.toBeInstanceOf(GateCancelledError);
});

test("releasing twice does not free a second slot", async () => {
  const gate = createGate(1);
  const release = await gate.acquire(1_000);
  release();
  release();
  const again = await gate.acquire(1_000);
  await expect(gate.acquire(20)).rejects.toBeInstanceOf(WorkerBusyError);
  again();
});

test("reads the limit from WORKER_MAX_CONCURRENT_RUNS and defaults to 2", () => {
  expect(maxConcurrentRuns({})).toBe(2);
  expect(maxConcurrentRuns({ WORKER_MAX_CONCURRENT_RUNS: "3" })).toBe(3);
  expect(maxConcurrentRuns({ WORKER_MAX_CONCURRENT_RUNS: "0" })).toBe(2);
  expect(maxConcurrentRuns({ WORKER_MAX_CONCURRENT_RUNS: "abc" })).toBe(2);
});

async function fillGate(): Promise<() => void> {
  const releases: Array<() => void> = [];
  while (executionGate.active < 2) releases.push(await executionGate.acquire(1_000));
  return () => releases.forEach((release) => release());
}

test("a run that cannot get a slot in time returns an infrastructure error, not a policy block", async () => {
  process.env.WORKER_QUEUE_WAIT_MS = "50";
  const releaseAll = await fillGate();
  try {
    const result = await executeRequest(await fixture("request.playwright-test-source.json"), "/tmp/worker-gate-artifacts");
    expect(result.status).toBe("errored");
    expect(result.summary).toMatch(/^Worker busy/);
    expect(result.runner_metadata).toMatchObject({ policy_blocked: false, infra_error: "worker_busy" });
    expect(result.summary).not.toContain("blocked by execution policy");
  } finally {
    releaseAll();
    delete process.env.WORKER_QUEUE_WAIT_MS;
  }
  expect(executionGate.active).toBe(0);
});

test("cancelling a run that is still waiting removes it from the queue", async () => {
  process.env.WORKER_QUEUE_WAIT_MS = "5000";
  const releaseAll = await fillGate();
  try {
    const controller = new AbortController();
    const pending = executeRequest(await fixture("request.playwright-test-source.json"), "/tmp/worker-gate-artifacts", controller.signal);
    await pause(30);
    expect(executionGate.waiting).toBe(1);
    controller.abort();
    await expect(pending).rejects.toBeInstanceOf(ExecutionCancelledError);
    expect(executionGate.waiting).toBe(0);
  } finally {
    releaseAll();
    delete process.env.WORKER_QUEUE_WAIT_MS;
  }
  expect(executionGate.active).toBe(0);
});

test("preflight is not gated: it answers while every execution slot is held", async () => {
  const request = await fixture("request.playwright-test-source.json");
  const releaseAll = await fillGate();
  try {
    await expect(preflightPlaywrightTestSource(request)).resolves.toEqual({ accepted: true });
    expect(executionGate.waiting).toBe(0);
  } finally {
    releaseAll();
  }
});

test("a failed run frees its slot", async () => {
  const request = await fixture("request.playwright-test-source.json");
  (request.runner_config as Record<string, unknown>).source_hash = "a".repeat(64);
  await executeRequest(request, "/tmp/worker-gate-artifacts");
  expect(executionGate.active).toBe(0);
});

test("infrastructure results are errored, carry their kind and never claim a policy block", async () => {
  const request = await fixture("request.playwright-test-source.json") as never;
  const result = infraResult(request, new Date().toISOString(), "timeout", "Worker infrastructure error: x", "Browser run exceeded 65000ms.");
  expect(result).toMatchObject({ status: "errored", summary: "Worker infrastructure error: x" });
  expect(result.runner_metadata).toMatchObject({ policy_blocked: false, infra_error: "timeout" });
  expect(result.runner_metadata).not.toHaveProperty("policy_reason");
});

test("the 65 s ceiling and spawn/launch failures are infrastructure errors; other errors are not", () => {
  expect(infraKindOf(new ExecutionTimeoutError("Browser run exceeded 65000ms."))).toMatchObject({ kind: "timeout" });
  const spawnError = Object.assign(new Error("spawn /usr/bin/node EAGAIN"), { code: "EAGAIN", syscall: "spawn" });
  expect(infraKindOf(spawnError)).toMatchObject({ kind: "spawn" });
  expect(infraKindOf(new Error("browserType.launch: pthread_create: Resource temporarily unavailable (11)"))).toMatchObject({ kind: "spawn" });
  expect(infraKindOf(new Error("Unexpected token in JSON"))).toBeUndefined();
});
