import assert from "node:assert/strict";
import test from "node:test";
import { sameRow, type BodyRowProps, type DataColumnShape } from "./data-table-rows.ts";

type Item = { id: string };
const item: Item = { id: "a" };
const columns = (): DataColumnShape<Item>[] => [
  { key: "one", header: "One", render: () => "1", className: "w-1", hideHeader: false },
  { key: "two", header: "Two", render: () => "2" },
];
const props = (over: Partial<BodyRowProps<Item>> = {}): BodyRowProps<Item> => ({ row: item, columns: columns(), stacked: false, deps: [1, "x"], ...over });

test("a row without deps on either side is never the same", () => {
  assert.equal(sameRow(props({ deps: undefined }), props()), false);
  assert.equal(sameRow(props(), props({ deps: undefined })), false);
  assert.equal(sameRow(props({ deps: undefined }), props({ deps: undefined })), false);
});

test("identical everything is the same, even when the render functions differ", () => {
  const other = columns().map((column) => ({ ...column, render: () => "different" }));
  assert.equal(sameRow(props(), props({ columns: other, deps: [1, "x"] })), true);
});

test("a changed row object, stacked flag or dep draws the row again", () => {
  assert.equal(sameRow(props(), props({ row: { id: "a" } })), false);
  assert.equal(sameRow(props(), props({ stacked: true })), false);
  assert.equal(sameRow(props(), props({ deps: [1, "y"] })), false);
});

test("deps of a different length are not the same", () => {
  assert.equal(sameRow(props(), props({ deps: [1] })), false);
  assert.equal(sameRow(props({ deps: [] }), props({ deps: [undefined] })), false);
});

test("deps are compared with Object.is: NaN equals NaN, -0 differs from 0", () => {
  assert.equal(sameRow(props({ deps: [Number.NaN] }), props({ deps: [Number.NaN] })), true);
  assert.equal(sameRow(props({ deps: [0] }), props({ deps: [-0] })), false);
  assert.equal(sameRow(props({ deps: [-0] }), props({ deps: [-0] })), true);
});

test("a changed column key, header, className or hideHeader draws the row again", () => {
  const change = (patch: Partial<DataColumnShape<Item>>) => { const next = columns(); next[0] = { ...next[0], ...patch }; return next; };
  assert.equal(sameRow(props(), props({ columns: change({ key: "uno" }) })), false);
  assert.equal(sameRow(props(), props({ columns: change({ header: "Uno" }) })), false);
  assert.equal(sameRow(props(), props({ columns: change({ className: "w-2" }) })), false);
  assert.equal(sameRow(props(), props({ columns: change({ hideHeader: true }) })), false);
});

test("a different number of columns draws the row again", () => {
  assert.equal(sameRow(props(), props({ columns: columns().slice(0, 1) })), false);
  assert.equal(sameRow(props(), props({ columns: [...columns(), { key: "three", header: "Three", render: () => "3" }] })), false);
});
