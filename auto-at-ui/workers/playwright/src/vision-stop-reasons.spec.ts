import { test, expect, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";

/**
 * Plan log-tab, phase 1 QA: why a Vision session stopped (live screen line) and why a run failed.
 * Every /api/v1 request is answered in the browser; the dev server of the harness config cannot reach a control plane.
 * Run from workers/playwright:
 *   node node_modules/@playwright/test/cli.js test --config ../../plan/20261217-1839-log-tab/qa/phase-01/harness.config.cjs
 * Screenshots go to QA_SHOTS_DIR (default: plan/20261217-1839-log-tab/qa/phase-01).
 */
const dashboard = process.env.VISION_DASHBOARD_URL;
test.skip(!dashboard, "Set VISION_DASHBOARD_URL to the harness dashboard server.");
const shots = process.env.QA_SHOTS_DIR ?? path.resolve(process.cwd(), "../../plan/20261217-1839-log-tab/qa/phase-01");
mkdirSync(shots, { recursive: true });

const sessionId = "00000000-0000-4000-8000-0000000000a1";
const project = "00000000-0000-4000-8000-000000000003";
const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aD1kAAAAASUVORK5CYII=", "base64");
const OLD_SENTENCE = "Check the exploration report";

type Mode = { state: string; reason: string | null; resultReason?: string | null };

async function mockVisionApi(page: Page, mode: Mode, theme: "light" | "dark") {
  await page.addInitScript((value) => { window.localStorage.setItem("theme", value); }, theme);
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, json: body });
    if (p.endsWith("/auth/me")) return json({ role: "viewer", email: "reader@fixture.test", tenant_id: "fixture" });
    if (p.endsWith("/projects")) return json([{ id: project, name: "Fixture project", default_target: "web_ui" }]);
    if (p.endsWith("/test-generations/provider")) return json({ policy: { provider: "codex_cli", model: "gpt-6-luna", text_transfer_accepted: true, max_seconds: 120 }, providers: [], revision: "fixture" });
    if (p.endsWith("/vision/providers")) return json({ items: [] });
    if (p.endsWith("/vision/policy")) return json({ enabled: false, provider: "huggingface", model: "custom/hf-model", raw_screenshot_transfer_accepted: true, raw_screenshot_transfer_provider: "huggingface", max_steps: 3, max_screenshot_bytes: 1000, max_session_seconds: 120, max_cost_usd: 0, max_requests_per_minute: 5 });
    if (p.endsWith("/policy")) return json({ allowed_origins: ["https://fixture.test"], vision_max_hops: 3, vision_max_states: 8, vision_owned_test_target: false });
    const session = { id: sessionId, project_id: project, correlation_id: sessionId, state: mode.state, provider: "huggingface", model: "historical/hf-model", trace_version: "v4", max_hops: 3, max_states: 8, max_session_seconds: 60, safe_failure_reason: mode.reason };
    if (p.endsWith("/explorations")) return json({ items: [session], total: 1 });
    const frame = (id: string) => ({ id, availability: "retained", reason_code: null });
    const op = (n: number) => ({ id: `op${n}`, sequence: n, purpose: n === 1 ? "setup" : "explore", action_kind: n === 1 ? "navigate" : "click", status: "completed", started_at: "2026-12-17T12:00:00Z", outcome_code: "observed", state_id: "root", locator_id: `loc${n}`, executed_click: null, before: frame(`b${n}`), after: frame(`a${n}`) });
    if (p.endsWith("/trace")) return json({ session_id: sessionId, schema_version: "v1", revision: "0", trace_version: "v4", items: [op(1), op(2)], locators: [], next_sequence: 3, has_more: false });
    if (p.endsWith("/result")) return json({ schema_version: "v1", session_id: sessionId, project_id: project, revision: "0", exploration_state: mode.state, completion_reason: mode.resultReason ?? null, task_assessment: null, evidence_status: "available", counts: { operations: 2, verified_locators: 0 }, branches: [], handoffs: [], links: { handoff: { state: "not_started" }, generation: { state: "not_started" }, draft: { state: "not_started" }, run: { state: "not_started" }, report: { state: "unavailable" } }, limitations: ["Business outcome unverified."] });
    if (p.endsWith("/locators")) return json({ items: [], has_more: false, next_id: null });
    if (p.endsWith("/screen") || p.includes("/operation-frames/") || p.includes("/replay-frames/")) return route.fulfill({ body: png, contentType: "image/png" });
    if (p.endsWith("/activities/stream")) return route.abort();
    if (p.endsWith("/activities") || p.endsWith("/actions")) return json([]);
    if (p.endsWith("/replay-frames")) return json({ items: [] });
    if (p.endsWith("/trajectory")) return json({ session, trajectory_available: false, legacy_label: null, states: [], proposals: [], edges: [] });
    if (p.endsWith(`/explorations/${sessionId}`)) return json(session);
    return json({}, 404);
  });
}

const stopLine = (page: Page) => page.getByRole("region", { name: "Vision browser screen" });

// [shot slug, group, safe_failure_reason, text the line must contain]
const stoppedCases: [string, string, string, string][] = [
  ["translated-before", "already translated", "model_output_invalid", "The Vision model returned an invalid response or coordinates."],
  ["translated-before-2", "already translated", "worker_state_unavailable", "The browser session was interrupted and cannot be resumed."],
  ["new-unsafe-replay", "newly translated", "unsafe_replay", "going back to an earlier page would have meant repeating an action that is not safe to repeat"],
  ["new-visual-unavailable", "newly translated", "visual_exploration_unavailable", "unexpected error, or because the session was interrupted"],
  ["legacy-model-unavailable", "legacy free text", "vision model is unavailable", "the Vision model returned no usable action"],
  ["unknown-code", "unknown code", "future_mock_code_xyz", "future mock code xyz"],
];

for (const theme of ["light", "dark"] as const) {
  for (const [slug, group, reason, expected] of stoppedCases) {
    test(`stopped session [${group}] ${reason} (${theme})`, async ({ page }) => {
      await page.setViewportSize({ width: 1280, height: 900 });
      await mockVisionApi(page, { state: "unavailable", reason }, theme);
      await page.goto(`${dashboard}/agent?vision=${sessionId}`);
      const screen = stopLine(page);
      await expect(screen).toContainText("Exploration stopped", { timeout: 20_000 });
      await expect(screen).toContainText(expected);
      await expect(screen).not.toContainText(OLD_SENTENCE);
      await expect(page.locator("body")).not.toContainText(OLD_SENTENCE);
      if (theme === "dark") await expect(page.locator("html")).toHaveClass(/dark/);
      else await expect(page.locator("html")).not.toHaveClass(/dark/);
      await page.screenshot({ path: path.join(shots, `session-${slug}-${theme}.png`) });
    });
  }
}

// Every value of the DB set that was newly translated: sentence is shown, old generic line is not.
const newCodes: [string, string][] = [
  ["capture_or_action_failed", "browser action or page capture did not finish"],
  ["download_unsupported", "started a file download"],
  ["operation_unavailable", "could not be completed or read back"],
  ["settle_timeout", "never became stable before the deadline"],
  ["state_changed_during_prepare", "page changed while an action was being prepared"],
  ["unsafe_replay", "not safe to repeat"],
  ["visual_exploration_unavailable", "unexpected error"],
  ["worker_result_mismatch", "did not match what had been requested"],
  ["vision model returned an invalid action", "invalid action"],
  ["vision model returned an invalid candidate batch", "candidate actions that could not be used"],
  ["visual exploration is unavailable", "unexpected error"],
  ["observed", "observed"],
];
for (const [reason, expected] of newCodes) {
  test(`stopped session shows copy for ${reason}`, async ({ page }) => {
    await mockVisionApi(page, { state: "unavailable", reason }, "light");
    await page.goto(`${dashboard}/agent?vision=${sessionId}`);
    const screen = stopLine(page);
    await expect(screen).toContainText("Exploration stopped", { timeout: 20_000 });
    await expect(screen).toContainText(expected);
    await expect(screen).not.toContainText(OLD_SENTENCE);
  });
}

test("reason arriving through the result (completion_reason) is translated the same way", async ({ page }) => {
  await mockVisionApi(page, { state: "unavailable", reason: null, resultReason: "unsafe_replay" }, "light");
  await page.goto(`${dashboard}/agent?vision=${sessionId}`);
  await expect(stopLine(page)).toContainText("not safe to repeat", { timeout: 20_000 });
});

test("whitespace-only reason keeps the short fallback and never the old report sentence", async ({ page }) => {
  await mockVisionApi(page, { state: "unavailable", reason: "   " }, "light");
  await page.goto(`${dashboard}/agent?vision=${sessionId}`);
  const screen = stopLine(page);
  await expect(screen).toContainText("Exploration stopped", { timeout: 20_000 });
  await expect(screen).toContainText("No reason was recorded.");
  await expect(screen).not.toContainText(OLD_SENTENCE);
});

test("very long unknown code is cut to 80 characters on screen", async ({ page }) => {
  await mockVisionApi(page, { state: "unavailable", reason: "x".repeat(10_000) }, "light");
  await page.goto(`${dashboard}/agent?vision=${sessionId}`);
  const screen = stopLine(page);
  await expect(screen).toContainText("Exploration stopped", { timeout: 20_000 });
  const text = (await screen.textContent()) ?? "";
  expect(text).toContain("x".repeat(80));
  expect(text).not.toContain("x".repeat(81));
});

test("Vietnamese unknown code with diacritics is shown as is", async ({ page }) => {
  await mockVisionApi(page, { state: "unavailable", reason: "mã_lỗi_mới_không_xác_định" }, "light");
  await page.goto(`${dashboard}/agent?vision=${sessionId}`);
  await expect(stopLine(page)).toContainText("mã lỗi mới không xác định", { timeout: 20_000 });
});

test("a completed session without a reason is not shown as stopped", async ({ page }) => {
  await mockVisionApi(page, { state: "completed", reason: null }, "light");
  await page.goto(`${dashboard}/agent?vision=${sessionId}`);
  await expect(stopLine(page)).toBeVisible({ timeout: 20_000 });
  await expect(stopLine(page)).not.toContainText("Exploration stopped");
});

// ---- Runs --------------------------------------------------------------------------------------------------------

const runBase = { correlation_id: "c-1", revision: "1", project_id: project, test_case_id: "tc-1", test_case_name: "Checkout smoke", target_type: "web_ui", target_url: "https://fixture.test", artifact_policy: null, playwright_test_source: "import { test } from '@playwright/test';\ntest('x', async () => {});", blocked_external_origins: [], created_at: "2026-12-13T10:00:00Z" };
const runCases: [string, string, string, string][] = [
  ["failed-step", "bcce52b1-0000-4000-8000-000000000001", "failed", "Browser step failed: expect_text."],
  ["failed-playwright", "6fe41d0f-0000-4000-8000-000000000002", "failed", "Playwright Test reported a failure."],
  ["errored-policy", "cd095b5b-0000-4000-8000-000000000003", "errored", "Generated source blocked by execution policy."],
];
for (const theme of ["light", "dark"] as const) {
  for (const [slug, id, status, summary] of runCases) {
    test(`run ${status} shows its cause line: ${slug} (${theme})`, async ({ page }) => {
      await page.setViewportSize({ width: 1280, height: 800 });
      await page.addInitScript((value) => { window.localStorage.setItem("theme", value); }, theme);
      await page.route("**/api/v1/**", async (route) => {
        const p = new URL(route.request().url()).pathname;
        const json = (body: unknown, code = 200) => route.fulfill({ status: code, json: body });
        if (p.endsWith("/auth/me")) return json({ role: "viewer", email: "reader@fixture.test", tenant_id: "fixture" });
        if (p.endsWith(`/runs/${id}`)) return json({ id, status, terminal_summary: summary, ...runBase });
        if (p.endsWith(`/runs/${id}/report`)) return json({ detail: "Run report not found." }, 404);
        if (p.includes("/proposals") ) return json({ items: [], total: 0, limit: 50, offset: 0 });
        if (p.endsWith("/artifacts") || p.endsWith("/browser-actions") || p.endsWith("/activities")) return json([]);
        return json({}, 404);
      });
      await page.goto(`${dashboard}/runs/${id}`);
      await expect(page.getByRole("heading", { name: `Run ${id.slice(0, 8)}` })).toBeVisible({ timeout: 20_000 });
      await expect(page.getByText(`Terminal summary: ${summary}`)).toBeVisible();
      if (theme === "dark") await expect(page.locator("html")).toHaveClass(/dark/);
      await page.screenshot({ path: path.join(shots, `run-${slug}-${theme}.png`) });
    });
  }
}
