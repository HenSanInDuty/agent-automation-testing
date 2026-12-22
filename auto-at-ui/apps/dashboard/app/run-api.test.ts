import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { artifactArchiveDownloadUrl } from "./api-client.ts";
import { createProject, runReport } from "./run-api.ts";

test("project creation sends only the user-facing name and target", async () => {
  const originalFetch = globalThis.fetch;
  let received: Request | undefined;
  globalThis.fetch = async (input, init) => {
    received = new Request(input, init);
    return new Response(JSON.stringify({ id: "generated-uuid", name: "Project-01", default_target: "web_ui" }), { status: 201 });
  };
  try {
    await createProject("http://control-plane", { name: "Project-01", default_target: "web_ui" });
    assert.equal(received?.method, "POST");
    assert.match(received?.url ?? "", /\/api\/v1\/projects$/);
    assert.equal(await received?.text(), JSON.stringify({ name: "Project-01", default_target: "web_ui" }));
  } finally { globalThis.fetch = originalFetch; }
});

test("run reporting is read through the dedicated immutable report route", async () => {
  const originalFetch = globalThis.fetch;
  let received: Request | undefined;
  globalThis.fetch = async (input, init) => {
    received = new Request(input, init);
    return new Response(JSON.stringify({ status: "unavailable" }));
  };
  try {
    await runReport("http://control-plane", "run-id");
    assert.equal(received?.method, "GET");
    assert.match(received?.url ?? "", /\/api\/v1\/runs\/run-id\/report$/);
  } finally { globalThis.fetch = originalFetch; }
});

test("a run created from the projects screen keeps only the final screenshot on success and the diagnostics on failure", () => {
  // The policy is a page-local constant (a Next page file cannot export it), so the source is checked directly.
  const source = readFileSync(new URL("./projects/page.tsx", import.meta.url), "utf8");
  const line = source.match(/const artifactPolicy = (\{[^}]*\});/)?.[1] ?? "";
  assert.ok(line, "artifactPolicy literal not found in projects/page.tsx");
  assert.match(line, /trace_on_success: false/);
  assert.match(line, /video_on_success: false/);
  assert.match(line, /screenshot_on_success: true/);
  assert.match(line, /trace_on_failure: true/);
  assert.match(line, /video_on_failure: true/);
  assert.match(line, /screenshot_on_failure: true/);
});

test("artifact archive download uses the run-scoped ZIP route", () => {
  assert.equal(
    artifactArchiveDownloadUrl("http://control-plane", "run-id"),
    "http://control-plane/api/v1/runs/run-id/artifacts.zip",
  );
});
