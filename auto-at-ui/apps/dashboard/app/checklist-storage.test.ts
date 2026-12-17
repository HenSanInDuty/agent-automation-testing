import assert from "node:assert/strict";
import test from "node:test";
import { clearFindAfterPlan, findAfterPlanKey, findAfterPlanMaxAgeMs, hasFindAfterPlan, lastProjectKey, readLastProject, rememberFindAfterPlan, writeLastProject } from "./checklist-storage.ts";

const memory = () => {
  const data = new Map<string, string>();
  return { data, getItem: (key: string) => data.get(key) ?? null, setItem: (key: string, value: string) => void data.set(key, value), removeItem: (key: string) => void data.delete(key) };
};
const broken = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); }, removeItem: () => { throw new Error("blocked"); } };
const t = 1_000_000;

test("the last project is remembered, read back and replaced", () => {
  const s = memory();
  assert.equal(readLastProject(s), null);
  writeLastProject("p1", s);
  assert.equal(s.data.get(lastProjectKey), "p1");
  assert.equal(readLastProject(s), "p1");
  writeLastProject("p2", s);
  assert.equal(readLastProject(s), "p2");
});

test("the find-after-plan tick is remembered, checked and cleared", () => {
  const s = memory();
  rememberFindAfterPlan("c1", "ann", s, t);
  assert.deepEqual(JSON.parse(s.data.get(findAfterPlanKey("c1"))!), { at: t, by: "ann" });
  assert.equal(hasFindAfterPlan("c1", "ann", s, t + 60_000), true);
  assert.equal(hasFindAfterPlan("c1", undefined, s, t + 60_000), true);
  assert.equal(hasFindAfterPlan("c1", null, s, t + 60_000), true);
  assert.equal(hasFindAfterPlan("c2", "ann", s, t), false);
  clearFindAfterPlan("c1", s);
  assert.equal(hasFindAfterPlan("c1", "ann", s, t), false);
  assert.equal(s.data.size, 0);
});

test("the tick does not count for someone else's planning request or when it is too old", () => {
  const s = memory();
  rememberFindAfterPlan("c1", "ann", s, t);
  assert.equal(hasFindAfterPlan("c1", "bob", s, t + 60_000), false);
  assert.equal(hasFindAfterPlan("c1", "ann", s, t + 31 * 60_000), false);
  assert.equal(hasFindAfterPlan("c1", "ann", s, t + findAfterPlanMaxAgeMs), true, "exactly the limit still counts");
  assert.equal(hasFindAfterPlan("c1", "ann", s, t - 1), false, "a tick from the future is nothing");
  rememberFindAfterPlan("c3", null, s, t);
  assert.equal(hasFindAfterPlan("c3", "bob", s, t), true, "a stored requester of null skips the requester test");
});

test("the old value 1 and other shapes count as nothing stored", () => {
  const s = memory();
  for (const value of ["1", "true", "null", "[]", "{}", '{"at":"x","by":"a"}', '{"at":5,"by":7}', "not json"]) {
    s.setItem(findAfterPlanKey("c1"), value);
    assert.equal(hasFindAfterPlan("c1", "a", s, 6), false, value);
  }
});

test("a store that throws on every call behaves as nothing stored", () => {
  assert.equal(readLastProject(broken), null);
  assert.equal(hasFindAfterPlan("x", null, broken), false);
  assert.doesNotThrow(() => { writeLastProject("p", broken); rememberFindAfterPlan("x", "a", broken); clearFindAfterPlan("x", broken); });
});

test("a null store means no storage, and a missing browser is survived", () => {
  assert.equal(readLastProject(null), null);
  assert.equal(hasFindAfterPlan("x", "a", null), false);
  assert.doesNotThrow(() => { writeLastProject("p", null); rememberFindAfterPlan("x", "a", null); clearFindAfterPlan("x", null); });
  // Under node there is no window: the default stores are looked up inside the try block.
  assert.equal(readLastProject(), null);
  assert.equal(hasFindAfterPlan("x"), false);
  assert.doesNotThrow(() => { writeLastProject("p"); rememberFindAfterPlan("x", null); clearFindAfterPlan("x"); });
});
