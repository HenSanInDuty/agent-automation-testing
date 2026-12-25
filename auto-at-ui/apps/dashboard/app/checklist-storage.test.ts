import assert from "node:assert/strict";
import test from "node:test";
import { lastProjectKey, readLastProject, writeLastProject } from "./checklist-storage.ts";

const memory = () => {
  const data = new Map<string, string>();
  return { data, getItem: (key: string) => data.get(key) ?? null, setItem: (key: string, value: string) => void data.set(key, value), removeItem: (key: string) => void data.delete(key) };
};
const broken = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); }, removeItem: () => { throw new Error("blocked"); } };

test("the last project is remembered, read back and replaced", () => {
  const s = memory();
  assert.equal(readLastProject(s), null);
  writeLastProject("p1", s);
  assert.equal(s.data.get(lastProjectKey), "p1");
  assert.equal(readLastProject(s), "p1");
  writeLastProject("p2", s);
  assert.equal(readLastProject(s), "p2");
});

test("a store that throws on every call behaves as nothing stored", () => {
  assert.equal(readLastProject(broken), null);
  assert.doesNotThrow(() => writeLastProject("p", broken));
});

test("a null store means no storage, and a missing browser is survived", () => {
  assert.equal(readLastProject(null), null);
  assert.doesNotThrow(() => writeLastProject("p", null));
  // Under node there is no window: the default store is looked up inside the try block.
  assert.equal(readLastProject(), null);
  assert.doesNotThrow(() => writeLastProject("p"));
});

test("nothing of the old find-after-plan tick is left in the storage module", async () => {
  const exported = Object.keys(await import("./checklist-storage.ts"));
  assert.deepEqual(exported.sort(), ["lastProjectKey", "readLastProject", "writeLastProject"]);
});
