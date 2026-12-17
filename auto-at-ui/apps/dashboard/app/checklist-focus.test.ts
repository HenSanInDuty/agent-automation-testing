import assert from "node:assert/strict";
import test from "node:test";
import { pickReturnTarget } from "./checklist-focus.ts";
import { leavesPage } from "./checklist-leave.ts";
import { uploadWords } from "./checklist-model.ts";

test("C-03: focus goes back to the element that had it, else to the fallback", () => {
  const button = { isConnected: true };
  const gone = { isConnected: false };
  const heading = { isConnected: true };
  assert.equal(pickReturnTarget(button, heading), button);
  assert.equal(pickReturnTarget(gone, heading), heading);
  assert.equal(pickReturnTarget(null, heading), heading);
  assert.equal(pickReturnTarget(null, null), null);
});

const here = { origin: "http://x.test", pathname: "/checklists/abc", search: "" };

test("VB-03: only a click that leaves the page is stopped", () => {
  assert.equal(leavesPage({ href: "/checklists" }, here), "/checklists");
  assert.equal(leavesPage({ href: "/runs?x=1#top" }, here), "/runs?x=1#top");
  assert.equal(leavesPage({ href: "http://x.test/agent" }, here), "/agent");
  assert.equal(leavesPage({ href: "/checklists/abc" }, here), null);
  assert.equal(leavesPage({ href: "#row-3" }, here), null);
  assert.equal(leavesPage({ href: "https://other.test/a" }, here), null);
  assert.equal(leavesPage({ href: "/agent", target: "_blank" }, here), null);
  assert.equal(leavesPage({ href: "/agent", download: true }, here), null);
  assert.equal(leavesPage({ href: "/api/v1/checklists/abc/export" }, here), null);
  assert.equal(leavesPage({ href: "mailto:a@b.test" }, here), null);
  assert.equal(leavesPage({ href: "" }, here), null);
});

test("VA-03: the upload dialog has one sentence for a missing address", () => {
  assert.match(uploadWords.fixAddress, /page address is missing or not allowed/);
});
