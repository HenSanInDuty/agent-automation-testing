import assert from "node:assert/strict";
import test from "node:test";
import { createHeldCache, idleRefreshGate, nextRefresh, operationLabel, operationStatus, selectedOperation, shouldPollVisionResult, visionResultLabel, type RefreshGate } from "./vision-operation-model.ts";

test("steps distinguish execution outcomes and hide technical selectors", () => {
  assert.equal(operationStatus("rejected"), "Not executed");
  assert.equal(operationStatus("unknown"), "Outcome unknown");
  assert.equal(operationStatus("completed"), "Performed");
  const operation = { action_kind: "click" } as never;
  assert.equal(operationLabel(operation, { status: "verified", descriptor: { strategy: "role", value: "Open details" } } as never), "Click “Open details”");
  assert.equal(operationLabel(operation, { status: "verified", descriptor: { strategy: "css", value: '[name="internal"]' } } as never), "Click");
});

test("polling preserves a scrubbed operation and follows latest only when enabled", () => {
  const items = [{ id: "root" }, { id: "a" }, { id: "restore" }, { id: "b" }] as never;
  assert.equal(selectedOperation(items, "a", false), "a");
  assert.equal(selectedOperation(items, "a", true), "b");
  assert.equal(selectedOperation(items, "missing", false), "root");
});
test("terminal exploration polls only active downstream work", () => {
  const result = { exploration_state: "completed", links: { generation: { state: "failed" }, run: { state: "not_started" }, report: { state: "not_started" } } };
  assert.equal(shouldPollVisionResult(result as never), false);
  result.links.report.state = "pending";
  assert.equal(shouldPollVisionResult(result as never), true);
  assert.equal(visionResultLabel("pending_review"), "Awaiting review");
});

/** Drives the gate like the dashboard does: refreshes take `duration` ms, timers fire when due. */
function simulate(eventTimes: number[], duration: number) {
  let gate: RefreshGate = idleRefreshGate;
  const runs: number[] = [];
  const queue: { at: number; kind: "request" | "finished" | "timer" }[] = eventTimes.map((at) => ({ at, kind: "request" as const }));
  let timerArmed = false;
  while (queue.length) {
    queue.sort((a, b) => a.at - b.at);
    const { at, kind } = queue.shift()!;
    if (kind === "timer") timerArmed = false;
    const step = nextRefresh(gate, kind, at);
    gate = step.gate;
    if (step.wait !== null && !timerArmed) { timerArmed = true; queue.push({ at: at + step.wait, kind: "timer" }); }
    if (step.run) { runs.push(at); queue.push({ at: at + duration, kind: "finished" }); }
  }
  return runs;
}

test("ten events in one second start at most two refreshes", () => {
  const runs = simulate(Array.from({ length: 10 }, (_, index) => index * 100), 50);
  assert.ok(runs.length <= 2, `runs: ${runs}`);
  assert.ok(runs.at(-1)! >= 900, "the last event has a refresh after it");
});

test("the last event always gets a refresh after it, even if it arrives while one is running", () => {
  const runs = simulate([0, 400, 5000], 3000);
  assert.ok(runs.at(-1)! >= 5000);
  const during = simulate([0, 200], 3000);
  assert.equal(during.length, 2);
  assert.ok(during[1] >= 3000);
});

test("an event during a running refresh yields exactly one more refresh after it ends", () => {
  let step = nextRefresh(idleRefreshGate, "request", 0);
  assert.equal(step.run, true);
  step = nextRefresh(step.gate, "request", 10);
  step = nextRefresh(step.gate, "request", 20);
  assert.equal(step.run, false);
  step = nextRefresh(step.gate, "finished", 2000);
  assert.equal(step.run, true);
  step = nextRefresh(step.gate, "finished", 2100);
  assert.equal(step.run, false);
  assert.equal(step.wait, null);
});

test("a quiet gate runs immediately and an early finish waits out the one-second gap", () => {
  let step = nextRefresh(idleRefreshGate, "request", 100);
  assert.equal(step.run, true);
  step = nextRefresh(step.gate, "request", 150);
  step = nextRefresh(step.gate, "finished", 200);
  assert.equal(step.run, false);
  assert.equal(step.wait, 900);
  step = nextRefresh(step.gate, "timer", 1100);
  assert.equal(step.run, true);
});

test("held cache: one create per key, even when the holder is replaced in between", () => {
  const timers: { fn: () => void; id: number; live: boolean }[] = [];
  const created: string[] = [], disposed: string[] = [];
  const cache = createHeldCache<string>((key) => { created.push(key); return `v:${key}`; }, (v) => disposed.push(v), 100,
    { set: (fn) => { const t = { fn, id: timers.length, live: true }; timers.push(t); return t.id; }, clear: (id) => { timers[id as number].live = false; } });
  const first = cache.hold("f1"), other = cache.hold("f1");
  assert.equal(first.value, other.value);
  first.release(); first.release(); // a second release of the same holder is ignored
  other.release(); // refs hit zero: unmount of the old image...
  const next = cache.hold("f1"); // ...before the mount of the new one for the same frame
  assert.deepEqual(created, ["f1"]);
  assert.equal(timers[0].live, false); // pending eviction cancelled
  assert.deepEqual(disposed, []);
  next.release();
  timers.at(-1)!.fn(); // grace over, nobody came back
  assert.deepEqual(disposed, ["v:f1"]);
  assert.equal(cache.size(), 0);
  cache.hold("f1");
  assert.deepEqual(created, ["f1", "f1"]);
});

test("held cache: a failed entry is forgotten so the next hold retries; a stale forget is ignored", () => {
  let n = 0;
  const cache = createHeldCache<number>(() => ++n, () => undefined, 100, { set: () => 0, clear: () => undefined });
  const a = cache.hold("k");
  cache.forget("k", 999);
  assert.equal(cache.size(), 1);
  cache.forget("k", a.value);
  assert.equal(cache.size(), 0);
  assert.equal(cache.hold("k").value, 2);
});
