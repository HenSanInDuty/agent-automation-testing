import { expect, test } from "@playwright/test";

import { createRunLedger } from "./run-ledger.js";

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

function counting(ledgerOptions: Partial<Parameters<typeof createRunLedger<string>>[0]> = {}) {
  let started = 0;
  const ledger = createRunLedger<string>({ ttlMs: 1_000, limit: 8, ...ledgerOptions });
  const start = (value: string, ms = 20) => async () => { started += 1; await pause(ms); return value; };
  return { ledger, start, started: () => started };
}

test("a second send while the run is in flight joins it: one execution, the same result", async () => {
  const { ledger, start, started } = counting();
  const first = ledger.run("run-1", start("result-a"));
  const second = ledger.run("run-1", start("result-b"));
  expect(await first).toEqual({ result: "result-a", joined: false });
  expect(await second).toEqual({ result: "result-a", joined: true });
  expect(started()).toBe(1);
});

test("a send after the run finished gets the finished result without a new execution", async () => {
  const { ledger, start, started } = counting();
  await ledger.run("run-1", start("result-a"));
  expect(await ledger.run("run-1", start("result-b"))).toEqual({ result: "result-a", joined: true });
  expect(started()).toBe(1);
});

test("different run ids never share an execution", async () => {
  const { ledger, start, started } = counting();
  const [one, two] = await Promise.all([ledger.run("run-1", start("a")), ledger.run("run-2", start("b"))]);
  expect([one.result, two.result, one.joined, two.joined]).toEqual(["a", "b", false, false]);
  expect(started()).toBe(2);
});

test("a failed execution fails everyone who joined it and is not remembered", async () => {
  const { ledger, start, started } = counting();
  const failing = async () => { await pause(20); throw new Error("cancelled"); };
  const first = ledger.run("run-1", failing);
  const second = ledger.run("run-1", start("never"));
  await expect(first).rejects.toThrow("cancelled");
  await expect(second).rejects.toThrow("cancelled");
  expect(await ledger.run("run-1", start("result-a"))).toEqual({ result: "result-a", joined: false });
  expect(started()).toBe(1);
});

test("a finished result stops answering once its time is up", async () => {
  let clock = 0;
  const { ledger, start, started } = counting({ ttlMs: 100, now: () => clock });
  await ledger.run("run-1", start("result-a", 0));
  clock = 99;
  expect((await ledger.run("run-1", start("result-b", 0))).joined).toBe(true);
  clock = 100;
  expect(await ledger.run("run-1", start("result-b", 0))).toEqual({ result: "result-b", joined: false });
  expect(started()).toBe(2);
});

test("a result the caller does not keep is executed again on the next send", async () => {
  const { ledger, start, started } = counting({ keep: (result) => result !== "worker busy" });
  await ledger.run("run-1", start("worker busy", 0));
  expect(await ledger.run("run-1", start("result-a", 0))).toEqual({ result: "result-a", joined: false });
  expect(started()).toBe(2);
});

test("only the newest results are kept: the oldest leaves when the limit is passed", async () => {
  const { ledger, start, started } = counting({ limit: 2 });
  for (const id of ["run-1", "run-2", "run-3"]) await ledger.run(id, start(id, 0));
  expect((await ledger.run("run-3", start("again", 0))).joined).toBe(true);
  expect((await ledger.run("run-2", start("again", 0))).joined).toBe(true);
  expect(await ledger.run("run-1", start("again", 0))).toEqual({ result: "again", joined: false });
  expect(started()).toBe(4);
});
