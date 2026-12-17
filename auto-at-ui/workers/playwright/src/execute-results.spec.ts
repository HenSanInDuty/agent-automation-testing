import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

import { executeRequest, parseJsonReport } from "./execute.js";

type Sample = {
  title: string; status?: string; results?: unknown[]; annotations?: unknown[];
};
const result = (status: string, extra: Record<string, unknown> = {}) => ({ status, duration: 10, errors: [], attachments: [], ...extra });
const spec = ({ title, status = "expected", results = [result("passed")], annotations = [] }: Sample) => (
  { title, tests: [{ status, annotations, results }] }
);
const report = (specs: unknown[], suites: unknown[] = []) => ({ suites: [{ title: "generated.spec.ts", specs, suites }] });
const only = (value: unknown) => {
  const parsed = parseJsonReport(value);
  if (parsed === undefined) throw new Error("report was not recognised");
  return parsed;
};

test("maps passed, failed, timed out, skipped and interrupted tests", () => {
  const { tests } = only(report([
    spec({ title: "r1@desktop" }),
    spec({ title: "r2@desktop", status: "unexpected", results: [result("failed", { errors: [{ message: "\u001b[31mTimed out\u001b[39m waiting" }], duration: 25 })] }),
    spec({ title: "r3@mobile", status: "unexpected", results: [result("timedOut", { error: { message: "Test timeout of 1500ms exceeded." } })] }),
    spec({ title: "r4@desktop", status: "skipped", results: [result("skipped")] }),
    spec({ title: "r5@desktop", status: "unexpected", results: [result("interrupted")] }),
    spec({ title: "r6@desktop", status: "skipped", results: [] }),
  ]));
  expect(tests.map((t) => [t.title, t.status])).toEqual([
    ["r1@desktop", "passed"], ["r2@desktop", "failed"], ["r3@mobile", "timedOut"],
    ["r4@desktop", "skipped"], ["r5@desktop", "interrupted"], ["r6@desktop", "skipped"],
  ]);
  expect(tests[0]).toMatchObject({ flaky: false, retries: 0, duration_ms: 10, error_message: null });
  expect(tests[1]).toMatchObject({ duration_ms: 25, error_message: "Timed out waiting" });
  expect(tests[2].error_message).toBe("Test timeout of 1500ms exceeded.");
});

test("reports a test that passed after a retry as flaky with its retry count", () => {
  const { tests } = only(report([spec({
    title: "r1@desktop", status: "flaky",
    results: [result("failed", { errors: [{ message: "first" }], duration: 5 }), result("passed", { duration: 7 })],
  })]));
  expect(tests[0]).toMatchObject({ status: "passed", flaky: true, retries: 1, duration_ms: 12, error_message: null });
});

test("walks nested describe blocks and keeps both records of a duplicated title", () => {
  const nested = { title: "outer", specs: [spec({ title: "r1@desktop" })], suites: [{ title: "inner", specs: [spec({ title: "r1@desktop", status: "unexpected", results: [result("failed")] })] }] };
  const { tests } = only(report([spec({ title: "r1@desktop" })], [nested]));
  expect(tests.map((t) => [t.title, t.status])).toEqual([
    ["r1@desktop", "passed"], ["r1@desktop", "passed"], ["r1@desktop", "failed"],
  ]);
});

test("carries annotations with and without a description", () => {
  const { tests } = only(report([
    spec({ title: "r1@desktop", annotations: [{ type: "AUTOAT_ASSERTED", description: "text" }, { type: "AUTOAT_ASSERTED" }] }),
    spec({ title: "r2@desktop" }),
  ]));
  expect(tests[0].annotations).toEqual([
    { type: "AUTOAT_ASSERTED", description: "text" }, { type: "AUTOAT_ASSERTED", description: "" },
  ]);
  expect(tests[1].annotations).toEqual([]);
});

test("cuts 201 tests to 200 and flags it; cuts long error messages to 500 characters", () => {
  const many = Array.from({ length: 201 }, (_, i) => spec({ title: `r${i}@desktop` }));
  const parsed = only(report(many));
  expect(parsed.tests).toHaveLength(200);
  expect(parsed.tests_truncated).toBe(true);
  expect(only(report(many.slice(0, 200))).tests_truncated).toBe(false);

  const long = only(report([spec({ title: "r1@desktop", status: "unexpected", results: [result("failed", { errors: [{ message: "x".repeat(900) }] })] })]));
  expect(long.tests[0].error_message).toHaveLength(500);
});

test("names attachment kinds after the test, slugged and numbered when they repeat", () => {
  const files = [
    { name: "screenshot", path: "/w/test-results/a/shot.png", contentType: "image/png" },
    { name: "trace", path: "/w/test-results/a/trace.zip" },
    { name: "note", body: "inline, no file" },
  ];
  const { tests, byPath } = only(report([
    spec({ title: "Ví dụ: Đăng nhập / r7@mobile!", results: [result("passed", { attachments: files })] }),
    spec({ title: "Ví dụ: Đăng nhập / r7@mobile!", results: [result("passed", { attachments: [{ name: "screenshot", path: "/w/test-results/b/shot.png" }] })] }),
    spec({ title: "playwright", results: [result("passed", { attachments: [{ name: "output", path: "/w/test-results/c/o.txt" }] })] }),
  ]));
  expect(tests[0].attachments).toEqual([
    { name: "screenshot", kind: "vi-du-ang-nhap-r7@mobile-screenshot" },
    { name: "trace", kind: "vi-du-ang-nhap-r7@mobile-trace" },
  ]);
  expect(tests[1].attachments[0].kind).toBe("vi-du-ang-nhap-r7@mobile-screenshot-2");
  expect(tests[2].attachments[0].kind).toBe("playwright-output-2");
  for (const t of tests) for (const a of t.attachments) expect(a.kind).toMatch(/^[a-z0-9@-]+$/);
  expect(byPath.get("/w/test-results/b/shot.png")).toBe(tests[1].attachments[0]);
  expect(JSON.stringify(tests)).not.toContain("/w/test-results");
});

test("returns undefined, without throwing, for a missing or corrupt report", () => {
  for (const value of [undefined, null, "oops", 3, [], {}, { suites: "x" }]) {
    expect(parseJsonReport(value)).toBeUndefined();
  }
  expect(parseJsonReport({ suites: [null, 4, { specs: [null, { tests: "x" }, { title: "t", tests: [null] }] }] })?.tests).toEqual([]);
});

// The cases below start a real browser, so they need the pinned worker image.
const request = (source: string, policy: Record<string, unknown> = {}) => ({
  contract_version: "v1", run_id: "11111111-1111-4111-8111-111111111111",
  correlation_id: "22222222-2222-4222-8222-222222222222",
  project_id: "33333333-3333-4333-8333-333333333333", test_case_id: "generated-browser",
  target_type: "web_ui", revision: "a".repeat(40),
  runner_config: {
    mode: "playwright_test_source", playwright_test_source: source,
    source_hash: createHash("sha256").update(source).digest("hex"),
    allowed_origins: ["https://example.test"],
  },
  artifact_policy: { trace_on_failure: true, video_on_failure: true, screenshot_on_failure: true, retain_days: 30, ...policy },
});
const threeTests = [
  "import { test, expect } from '@playwright/test';",
  "test('r1@desktop', async ({ page }) => {",
  "  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: 'text' });",
  "  await page.setContent('<button>Save</button>');",
  "  await expect(page.getByRole('button', { name: 'Save' })).toBeEnabled();",
  "});",
  "test('r2@desktop', async ({ page }) => {",
  "  test.info().annotations.push({ type: 'AUTOAT_ASSERTED' });",
  "  await page.setContent('<button>Save</button>');",
  "  await expect(page.getByRole('button', { name: 'Missing' })).toBeVisible({ timeout: 500 });",
  "});",
  "test('r3@mobile', async ({ page }) => {",
  "  test.setTimeout(1500);",
  "  await page.setContent('<button>Save</button>');",
  "  await new Promise((done) => setTimeout(done, 5000));",
  "});",
].join("\n");
const singleTest = [
  "import { test, expect } from '@playwright/test';",
  "test('draft check', async ({ page }) => {",
  "  await page.setContent('<button>Save</button>');",
  "  await expect(page.getByRole('button', { name: 'Save' })).toBeEnabled();",
  "});",
].join("\n");

test("a three-test spec yields three records, annotations, per-test artifacts and a failing verdict", async () => {
  test.skip(!existsSync("/ms-playwright"), "requires the pinned Playwright worker image");
  const out = await executeRequest(request(threeTests), "/tmp/worker-results-artifacts");
  expect(out.status).toBe("failed");
  const tests = out.runner_metadata.tests as Array<{ title: string; status: string; annotations: unknown[]; attachments: Array<{ kind: string }> }>;
  expect(tests.map((t) => [t.title, t.status])).toEqual([
    ["r1@desktop", "passed"], ["r2@desktop", "failed"], ["r3@mobile", "timedOut"],
  ]);
  expect(tests[0].annotations).toEqual([{ type: "AUTOAT_ASSERTED", description: "text" }]);
  expect(tests[2].annotations).toEqual([]);
  expect(out.runner_metadata.tests_truncated).toBe(false);
  const kinds = out.artifacts.map((a) => a.kind);
  for (const t of tests) for (const a of t.attachments) expect(kinds).toContain(a.kind);
  expect(kinds).toEqual(expect.arrayContaining(["r1@desktop-screenshot", "r2@desktop-trace", "r3@mobile-video"]));
  // Only Playwright's own `.last-run.json`, which belongs to no test, keeps the legacy kind.
  expect(kinds.filter((kind) => /^playwright-\d+$/.test(kind))).toHaveLength(1);
});

test("a one-test spec keeps the legacy artifact kinds and does not publish the JSON report", async () => {
  test.skip(!existsSync("/ms-playwright"), "requires the pinned Playwright worker image");
  // Policy without `*_on_success`: a passing run keeps the closing screenshot only (no trace, no video).
  const out = await executeRequest(request(singleTest), "/tmp/worker-results-artifacts");
  expect(out.status).toBe("passed");
  // Inferred from execute.ts (not captured on a real run): screenshot + Playwright's `.last-run.json` as playwright-2/3.
  expect(out.artifacts.map((a) => a.kind)).toEqual([
    "playwright-output", "origin-policy", "playwright-2", "playwright-3",
    "runner-log", "artifact-manifest",
  ]);
  expect(out.artifacts.some((a) => a.uri.endsWith("results.json"))).toBe(false);
  const text = await readFile(fileURLToPath(out.artifacts[0].uri), "utf8");
  expect(text).toContain("1 passed");
  expect(text).not.toContain("\"suites\"");
  const tests = out.runner_metadata.tests as Array<{ attachments: Array<{ name: string; kind: string }> }>;
  expect(tests).toHaveLength(1);
  expect(tests[0].attachments.length).toBeGreaterThan(0);
  expect(tests[0].attachments.map((a) => a.name)).toContain("screenshot");
  expect(tests[0].attachments.map((a) => a.name)).not.toContain("trace");
  expect(tests[0].attachments.map((a) => a.name)).not.toContain("video");
  for (const a of tests[0].attachments) {
    expect(a.kind).toMatch(/^playwright-\d+$/);
    expect(out.artifacts.map((x) => x.kind)).toContain(a.kind);
  }
});

test("a one-test spec keeps trace and video when the policy asks for them on success", async () => {
  test.skip(!existsSync("/ms-playwright"), "requires the pinned Playwright worker image");
  const out = await executeRequest(request(singleTest, { trace_on_success: true, video_on_success: true }), "/tmp/worker-results-artifacts");
  expect(out.status).toBe("passed");
  const tests = out.runner_metadata.tests as Array<{ attachments: Array<{ name: string; kind: string }> }>;
  expect(tests[0].attachments.map((a) => a.name)).toEqual(expect.arrayContaining(["trace", "video", "screenshot"]));
  // Four files on disk (trace, video, screenshot, `.last-run.json`), all named by the legacy `playwright-N` kinds.
  expect(out.artifacts.filter((a) => /^playwright-\d+$/.test(a.kind))).toHaveLength(4);
});
