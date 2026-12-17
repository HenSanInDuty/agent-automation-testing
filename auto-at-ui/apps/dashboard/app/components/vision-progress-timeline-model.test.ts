import assert from "node:assert/strict";
import test from "node:test";

import {
  isVisionModelPending, latestVisionProgress, orderedVisionProgress, parseVisionProgress, visionConnectionLabel, visionDurationLabel, visionFailureLine, visionModelWaitLabel, visionOriginDetail, visionProgressLabel, visionProgressMetrics,
} from "./vision-progress-timeline-model.ts";
import type { VisionProgressActivity, VisualOperation } from "../generation-types";

test("Codex stages show observed mode and counters without claiming browser work", () => {
  const event: VisionProgressActivity = { id: "job", run_id: null, correlation_id: "fixture", source: "vision", status: "running", safe_summary: "Synthetic progress", stage: "codex.started", occurred_at: "2026-10-24T00:00:00Z", metadata: { job_id: "one", call_sequence: 2, elapsed_ms: 1234, mode: "image" } };
  assert.equal(isVisionModelPending(event, undefined), true);
  assert.equal(visionModelWaitLabel(event), "Analyzing the requested screenshot");
  assert.equal(visionProgressMetrics(event), "Call 2 · 1.2s elapsed at this update");
  assert.equal(visionProgressMetrics({ ...event, metadata: { call_sequence: 99, elapsed_ms: NaN } }), "");
  assert.equal(isVisionModelPending({ ...event, stage: "codex.completed" }, undefined), false);
});

test("late Codex progress cannot replace terminal job or session state", () => {
  const completed: VisionProgressActivity = { id: "a", run_id: null, correlation_id: "fixture", source: "vision", status: "running", safe_summary: "Synthetic progress", stage: "codex.completed", occurred_at: "2026-10-24T00:00:00Z", metadata: { job_id: "one" } };
  const late = { ...completed, id: "b", stage: "codex.started", occurred_at: "2026-10-24T00:00:01Z" };
  assert.equal(latestVisionProgress([late, completed, completed]), completed);
  const terminal = { ...completed, id: "c", stage: "unavailable" };
  assert.equal(latestVisionProgress([late, terminal]), terminal);
  const next = { ...late, metadata: { job_id: "two" } };
  assert.equal(latestVisionProgress([completed, next]), next);
});

test("model wait ends when newer browser work or a completion event is observed", () => {
  const event = { stage: "candidate.requested", occurred_at: "2026-10-23T08:45:55Z" } as VisionProgressActivity;
  const operation = { status: "completed", started_at: "2026-10-23T08:45:46Z" } as VisualOperation;
  assert.equal(isVisionModelPending(event, operation), true);
  assert.equal(isVisionModelPending(event, undefined), true);
  assert.equal(isVisionModelPending(null, operation), false);
  assert.equal(isVisionModelPending({ ...event, stage: "candidate.received" }, operation), false);
  assert.equal(isVisionModelPending({ ...event, stage: "unavailable" }, operation), false);
  assert.equal(isVisionModelPending({ ...event, occurred_at: "invalid" }, operation), false);
  assert.equal(isVisionModelPending(event, { ...operation, started_at: "2026-10-23T08:46:00Z" }), false);
  for (const status of ["prepared", "executing"]) assert.equal(isVisionModelPending(event, { ...operation, status }), false);
});

test("Vision progress is ordered, deduplicated, and mapped to safe user copy", () => {
  const ordered = orderedVisionProgress([
    { id: "b", occurred_at: "2026-09-06T10:00:00Z" },
    { id: "a", occurred_at: "2026-09-06T10:00:00Z" },
    { id: "a", occurred_at: "2026-09-06T10:00:00Z", stage: "completed" },
  ] as never);

  assert.deepEqual(ordered.map((item) => item.id), ["a", "b"]);
  assert.equal(visionProgressLabel("candidate.requested"), "Requesting advisory candidates");
  assert.equal(visionProgressLabel("cancelled"), "Advisory exploration cancelled");
  assert.equal(visionProgressLabel("constructor"), "Advisory progress updated");
  assert.equal(visionConnectionLabel("polling"), "Reconnecting - polling fallback active");
});

test("Vision progress parser rejects untrusted or non-vision event payloads", () => {
  assert.equal(parseVisionProgress({ stage: "action.recorded", text: "do not render" }), null);
  assert.equal(parseVisionProgress({
    id: "safe-1", source: "vision", stage: "action.recorded", status: "running",
    safe_summary: "Candidate action recorded.", metadata: { action_kind: "click" },
    occurred_at: "2026-09-06T10:00:00Z",
  })?.safe_summary, "Candidate action recorded.");
});

const row = (stage: string, metadata: VisionProgressActivity["metadata"] = {}, at = "2026-12-13T00:00:00Z"): VisionProgressActivity => (
  { id: `${stage}-${at}`, run_id: null, correlation_id: "fixture", source: "vision", status: "completed", safe_summary: "Synthetic", stage, occurred_at: at, metadata }
);

test("a failed session gets a reason line and a successful one does not", () => {
  assert.equal(typeof visionFailureLine("unavailable", "policy_disabled"), "string");
  assert.ok(visionFailureLine("unavailable", "policy_disabled")!.length > 0);
  assert.equal(typeof visionFailureLine("cancelled", "policy_disabled"), "string");
  assert.equal(visionFailureLine("completed", "policy_disabled"), undefined);
  assert.equal(visionFailureLine("running", "policy_disabled"), undefined);
  assert.equal(visionFailureLine("unavailable", "no_such_code"), undefined);
  assert.equal(visionFailureLine("unavailable", null), undefined);
});

test("agent steps are labelled and operation duration shows only when recorded", () => {
  assert.notEqual(visionProgressLabel("agent.step"), "Advisory progress updated");
  assert.equal(visionDurationLabel(row("operation.completed", { duration_ms: 1375 })), "Took 1.4s");
  assert.equal(visionDurationLabel(row("operation.completed")), "");
  assert.equal(visionDurationLabel(row("operation.completed", { duration_ms: -5 })), "");
  assert.equal(visionDurationLabel(row("codex.started", { duration_ms: 10 })), "");
});

test("origin rows of both shapes render, even inside one session", () => {
  const batched = row("origin.observed", { origins: [{ origin: "https://a.test" }, { origin: "https://b.test" }] as never });
  const legacy = row("origin.observed", { origin: "https://old.test", request_kind: "script" }, "2026-12-13T00:00:01Z");
  assert.deepEqual(visionOriginDetail(batched), { text: "2 external origins" });
  assert.deepEqual(visionOriginDetail(legacy), { host: "https://old.test", text: " · script" });
  assert.equal(visionOriginDetail(row("origin.observed")), null);
  assert.equal(visionOriginDetail(row("completed")), null);
  assert.equal(orderedVisionProgress([legacy, batched]).length, 2);
});

test("stages that are no longer written still build labels and ordering", () => {
  const old = ["operation.prepared", "operation.executing", "edge.proposed", "locator.verified", "state.restore_started"];
  const rows = old.map((stage, index) => row(stage, {}, `2026-12-13T00:00:0${index}Z`));
  for (const stage of old) assert.notEqual(visionProgressLabel(stage), "Advisory progress updated");
  assert.equal(orderedVisionProgress(rows).length, 5);
  assert.doesNotThrow(() => latestVisionProgress(rows));
});

test("model wait does not depend on the retired operation stages", () => {
  const request = row("candidate.requested", {}, "2026-12-13T00:00:10Z");
  const done = { status: "completed", started_at: "2026-12-13T00:00:05Z" } as VisualOperation;
  assert.equal(isVisionModelPending(request, done), true);
  assert.equal(isVisionModelPending(request, undefined), true);
  assert.equal(isVisionModelPending(row("operation.completed", { duration_ms: 5 }), done), false);
  assert.equal(isVisionModelPending(row("origin.observed", { origins: [] as never }), undefined), false);
});
