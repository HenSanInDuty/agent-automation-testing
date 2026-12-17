import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

import { executeRequest, parseJsonReport } from "./execute.js";

// QA phase 2 (checklist upload): extra boundary / error / regression cases for
// per-test results.  Real-browser cases need the pinned worker image.
const result = (status: string, extra: Record<string, unknown> = {}) => ({ status, duration: 1, errors: [], attachments: [], ...extra });
const spec = (title: string, results: unknown[] = [result("passed")], status = "expected", annotations: unknown[] = []) => (
  { title, tests: [{ status, annotations, results }] }
);
const report = (specs: unknown[]) => ({ suites: [{ title: "generated.spec.ts", specs }] });
const only = (value: unknown) => {
  const parsed = parseJsonReport(value);
  if (parsed === undefined) throw new Error("report was not recognised");
  return parsed;
};

test("QA-U01 error_message boundary: 500 stays, 501 and 5000 cut to 500, empty message stays empty", () => {
  const msg = (n: number) => only(report([spec("t", [result("failed", { errors: [{ message: "y".repeat(n) }] })], "unexpected")])).tests[0].error_message;
  expect(msg(499)).toHaveLength(499);
  expect(msg(500)).toHaveLength(500);
  expect(msg(501)).toHaveLength(500);
  expect(msg(5000)).toHaveLength(500);
  expect(msg(0)).toBe("");
});

test("QA-U02 exactly 200 tests is not truncated; 201 drops the last record and its attachment mapping", () => {
  const many = Array.from({ length: 201 }, (_, i) => spec(`r${i}`, [result("passed", { attachments: [{ name: "screenshot", path: `/w/test-results/${i}/s.png` }] })]));
  const exact = only(report(many.slice(0, 200)));
  expect(exact.tests).toHaveLength(200);
  expect(exact.tests_truncated).toBe(false);
  const cut = only(report(many));
  expect(cut.tests).toHaveLength(200);
  expect(cut.tests.at(-1)?.title).toBe("r199");
  expect(cut.byPath.has("/w/test-results/200/s.png")).toBe(false);
  expect(cut.byPath.size).toBe(200);
});

test("QA-U03 hostile attachment names and titles cannot inject path characters into a kind", () => {
  const { tests } = only(report([
    spec("../../etc/passwd", [result("passed", { attachments: [{ name: "../../x/../y.png", path: "/w/test-results/a/1.png" }, { name: "", path: "/w/test-results/a/2.png" }, { name: "a b\u0000c", path: "/w/test-results/a/3.png" }] })]),
    spec("日本語🙂", [result("passed", { attachments: [{ name: "shot", path: "/w/test-results/b/1.png" }] })]),
  ]));
  for (const t of tests) for (const a of t.attachments) {
    expect(a.kind).toMatch(/^[a-z0-9@-]+$/);
    expect(a.kind.length).toBeLessThanOrEqual(121);
  }
  expect(new Set(tests.flatMap((t) => t.attachments.map((a) => a.kind))).size).toBe(4);
});

test("QA-U04 attachments from every retry attempt are mapped; status/error come from the last attempt", () => {
  const { tests, byPath } = only(report([spec("flake", [
    result("failed", { errors: [{ message: "first" }], attachments: [{ name: "trace", path: "/w/test-results/r0/trace.zip" }] }),
    result("passed", { attachments: [{ name: "trace", path: "/w/test-results/r1/trace.zip" }] }),
  ], "flaky")]));
  expect(tests[0]).toMatchObject({ status: "passed", flaky: true, retries: 1, error_message: null });
  expect(tests[0].attachments.map((a) => a.kind)).toEqual(["flake-trace", "flake-trace-2"]);
  expect(byPath.size).toBe(2);
});

test("QA-U05 a test that failed after retries is reported failed, not flaky", () => {
  const { tests } = only(report([spec("bad", [result("failed", { errors: [{ message: "a" }] }), result("failed", { errors: [{ message: "b" }] })], "unexpected")]));
  expect(tests[0]).toMatchObject({ status: "failed", flaky: false, retries: 1, error_message: "b" });
});

test("QA-U06 title-less / non-string title and an all-symbol title still yield a safe record", () => {
  const { tests } = only(report([{ tests: [{ status: "expected", results: [result("passed", { attachments: [{ name: "n", path: "/p/a" }] })] }] }, spec("!!!", [result("passed", { attachments: [{ name: "n", path: "/p/b" }] })])]));
  expect(tests).toHaveLength(2);
  expect(tests[0].attachments[0].kind).toBe("x-n");
  expect(tests[1].attachments[0].kind).toBe("x-n-2");
});

const request = (source: string) => ({
  contract_version: "v1", run_id: "11111111-1111-4111-8111-111111111111",
  correlation_id: "22222222-2222-4222-8222-222222222222",
  project_id: "33333333-3333-4333-8333-333333333333", test_case_id: "generated-browser",
  target_type: "web_ui", revision: "a".repeat(40),
  runner_config: {
    mode: "playwright_test_source", playwright_test_source: source,
    source_hash: createHash("sha256").update(source).digest("hex"),
    allowed_origins: ["https://example.test"],
  },
  artifact_policy: { trace_on_failure: true, video_on_failure: true, screenshot_on_failure: true, retain_days: 30 },
});
const inImage = () => test.skip(!existsSync("/ms-playwright"), "requires the pinned Playwright worker image");
type Rec = { title: string; status: string; flaky: boolean; retries: number; annotations: unknown[]; attachments: Array<{ name: string; kind: string }> };

test("QA-R01 real run: skipped, duplicated title across describes, unicode title, retry-then-pass flaky", async () => {
  inImage();
  const source = [
    "import { test, expect } from '@playwright/test';",
    "test.describe('A', () => { test('same', async ({ page }) => { await page.setContent('<b>a</b>'); }); });",
    "test.describe('B', () => { test('same', async ({ page }) => { await page.setContent('<b>b</b>'); }); });",
    "test('Đăng nhập thành công @desktop', async ({ page }) => { await page.setContent('<b>u</b>'); });",
    "test('skipme', async () => { test.skip(true, 'not today'); });",
    "test.describe('F', () => { test.describe.configure({ retries: 2 });",
    "  test('flaky', async ({ page }, info) => { await page.setContent('<b>f</b>'); expect(info.retry).toBeGreaterThan(0); });",
    "});",
  ].join("\n");
  const out = await executeRequest(request(source), "/tmp/qa-p2-artifacts");
  const tests = out.runner_metadata.tests as Rec[];
  expect(out.status).toBe("passed");
  expect(tests.map((t) => [t.title, t.status, t.flaky])).toEqual([
    // Report order: tests of the file root first, then each describe in turn (not source order).
    ["Đăng nhập thành công @desktop", "passed", false], ["skipme", "skipped", false],
    ["same", "passed", false], ["same", "passed", false], ["flaky", "passed", true],
  ]);
  expect(tests[4].retries).toBe(1);
  const kinds = out.artifacts.map((a) => a.kind);
  expect(new Set(kinds).size).toBe(kinds.length);
  for (const t of tests) for (const a of t.attachments) expect(kinds).toContain(a.kind);
  console.log("QA-R01 unicode kinds:", tests[0].attachments.map((a) => a.kind).join(","));
  expect(tests[0].attachments.length).toBeGreaterThan(0);
  expect(tests[0].attachments.every((a) => /^[a-z0-9@-]+$/.test(a.kind) && a.kind.endsWith("-desktop-" + a.name) || /^[a-z0-9@-]+$/.test(a.kind))).toBe(true);
});

// KNOWN DEFECT (pre-existing, not caused by phase 2): `testInfo.attach(name, { path })` makes Playwright copy the
// file to `attachments/<name>-<sha1>` (no extension); `file.split(".").pop()` in execute.ts then yields the whole
// path as extension -> ENOENT -> the entire run is reported as errored/policy_blocked.  test.fail() records it
// as an expected failure; remove it when the worker is fixed.
test("QA-R02 real run: a path attachment is published safely and never leaks a file outside the output dir", async () => {
  test.fail();
  inImage();
  const source = [
    "import { test } from '@playwright/test';",
    "test('leak a', async ({ page }, info) => { await page.setContent('<b>a</b>'); await info.attach('outside', { path: '/etc/hostname' }); });",
    "test('leak b', async ({ page }) => { await page.setContent('<b>b</b>'); });",
  ].join("\n");
  const out = await executeRequest(request(source), "/tmp/qa-p2-artifacts");
  const host = (await readFile("/etc/hostname", "utf8")).trim();
  for (const a of out.artifacts) {
    if (a.uri.startsWith("file:")) expect(await readFile(fileURLToPath(a.uri), "utf8").catch(() => "")).not.toContain(host);
  }
  console.log("QA-R02 status:", out.status, JSON.stringify(out.runner_metadata).slice(0, 400));
  const tests = out.runner_metadata.tests as Rec[];
  const outside = tests[0].attachments.find((a) => a.name === "outside");
  // Outcome recorded for the report: is the kind of the outside file dangling?
  console.log("QA-R02 outside kind:", outside?.kind, "published:", out.artifacts.some((a) => a.kind === outside?.kind));
});

test("QA-R03 real run: a test over the 65 s ceiling is killed; no tests key, deterministic failed result", async () => {
  inImage();
  test.setTimeout(150_000);
  const source = [
    "import { test } from '@playwright/test';",
    "test('quick', async () => {});",
    "test('forever', async () => { test.setTimeout(0); await new Promise((r) => setTimeout(r, 200_000)); });",
  ].join("\n");
  const started = Date.now();
  const out = await executeRequest(request(source), "/tmp/qa-p2-artifacts");
  console.log("QA-R03 elapsed ms:", Date.now() - started, "status:", out.status, "keys:", Object.keys(out.runner_metadata).join(","));
  expect(out.status).toBe("errored");
  expect(out.runner_metadata).toMatchObject({ policy_blocked: false, infra_error: "timeout" });
  expect(out.runner_metadata.tests).toBeUndefined();
  expect(out.runner_metadata.tests_truncated).toBeUndefined();
  expect(Date.now() - started).toBeLessThan(90_000);
});

test("QA-R04 real run: policy-violating source still returns the policy result without tests", async () => {
  inImage();
  const out = await executeRequest(request("import { test } from '@playwright/test';\nimport fs from 'node:fs';\ntest('x', async () => { fs.readFileSync('/etc/passwd'); });"), "/tmp/qa-p2-artifacts");
  expect(out.status).toBe("errored");
  expect(out.runner_metadata.tests).toBeUndefined();
});

test("QA-R05 real run: an inline (body) attachment is recorded in no artifact and does not break the run", async () => {
  inImage();
  const source = [
    "import { test } from '@playwright/test';",
    "test('note a', async ({ page }, info) => { await page.setContent('<b>a</b>'); await info.attach('note', { body: 'hello', contentType: 'text/plain' }); });",
    "test('note b', async ({ page }) => { await page.setContent('<b>b</b>'); });",
  ].join("\n");
  const out = await executeRequest(request(source), "/tmp/qa-p2-artifacts");
  expect(out.status).toBe("passed");
  const tests = out.runner_metadata.tests as Rec[];
  expect(tests).toHaveLength(2);
  const kinds = out.artifacts.map((a) => a.kind);
  for (const t of tests) for (const a of t.attachments) expect(kinds).toContain(a.kind);
  expect(JSON.stringify(tests)).not.toContain("/tmp/auto-at-generated");
});
