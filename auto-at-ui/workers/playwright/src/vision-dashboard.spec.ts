import { test, expect, type Page } from "@playwright/test";
import type { AgentTaskConsistency, LogLine, LogPage, VisionPolicy, VisionProgressActivity, VisionProvider } from "../../../apps/dashboard/app/generation-types.js";

const dashboard = process.env.VISION_DASHBOARD_URL;
test.skip(!dashboard, "Set VISION_DASHBOARD_URL to the local dashboard fixture server.");
const sessionA = "00000000-0000-4000-8000-000000000001";
const sessionB = "00000000-0000-4000-8000-000000000002";
const sessionC = "00000000-0000-4000-8000-000000000004";
const project = "00000000-0000-4000-8000-000000000003";

for (const condition of ["completed", "partial", "cancelled", "in_progress", "legacy"] as const) {
  test(`exploration conclusion is visible and does not claim functional success: ${condition}`, async ({ page }) => {
    const state = await fixture(page);
    state.exploration = condition === "in_progress" ? "running" : condition === "partial" ? "unavailable" : condition === "legacy" ? "completed" : condition;
    state.report = {
      status: condition === "completed" ? "completed" : "partial",
      coverage: condition === "completed" ? "observed_controls_completed" : "not_established",
      stop_reason: null,
      limits: { max_steps: 20, max_hops: 10, max_states: 50, max_session_seconds: 120 },
      summary: { controls_acted_on: 15, actions_rejected: 0, actions_failed: 0, actions_unknown: 0, scrolls_completed: 47, candidates_not_attempted: 0 },
      findings: [],
      ...(condition === "legacy" ? {} : { conclusion: {
        status: condition, coverage: condition === "completed" ? "observed_controls_completed" : "not_established",
        interaction_scope: "buttons", observed_controls: 15, completed_controls: condition === "completed" ? 15 : 12,
        remaining_controls: condition === "completed" ? 0 : 3, inventory_limited: false,
        operations_completed: 78, operations_failed: condition === "partial" ? 1 : 0,
        operations_rejected: 0, operations_unknown: 0, operations_pending: 0,
        candidates_not_attempted: 0, business_outcome: "unverified",
      } }),
    };
    await page.goto(`${dashboard}/agent?vision=${sessionA}`);
    const summary = page.getByRole("region", { name: "Exploration summary", exact: true });
    await expect(summary.getByRole("heading", { name: "Kết luận", exact: true })).toBeVisible();
    await expect(summary).not.toContainText("Partial coverage");
    const expected = {
      completed: "15/15 nút", partial: "1 lỗi", cancelled: "Phiên đã bị hủy",
      in_progress: "chưa có kết luận cuối cùng", legacy: "Chưa đủ dữ liệu",
    }[condition];
    await expect(summary).toContainText(expected);
    await expect(summary).toContainText(condition === "legacy" ? "chưa xác nhận chức năng" : "Chức năng website: chưa được xác nhận đúng/sai.");
    await page.getByRole("link", { name: "View exploration report", exact: true }).click();
    const report = page.getByRole("region", { name: "Vision result", exact: true });
    await expect(report.getByRole("heading", { name: "Kết luận", exact: true })).toBeVisible();
    await expect(report).toContainText(expected);
    await expect(report).not.toContainText("Partial coverage - full page coverage is not established.");
    expect(state.writes).toHaveLength(0);
  });
}
const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aD1kAAAAASUVORK5CYII=", "base64");
const agentStep = { step_index: 1, evaluation_previous_goal: "Đã mở trang sản phẩm", memory: "Đã thử nút chi tiết; " + "SyntheticLongToken".repeat(40), next_goal: "Mở chi tiết sản phẩm",
  skipped_actions: [{ index: 2, kind: "click", ref: "1:9", skipped_reason: "stale_ref" }] };

let clickBefore: Buffer, clickAfter: Buffer;
test.beforeAll(async ({ browser }) => {
  const preview = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await preview.setContent('<body style="margin:0;background:#eef2f6;font:24px Arial;color:#16263c"><header style="padding:32px;background:white">Synthetic storefront</header><h1 style="margin:48px">Explore products</h1><button style="position:absolute;left:280px;top:220px;width:180px;height:48px;background:#2459c4;color:white;border:0">Open details</button><p style="position:absolute;left:48px;top:360px">Recorded before the browser action</p></body>');
  clickBefore = await preview.screenshot();
  await preview.setContent('<body style="margin:0;background:#e8f4ee;font:24px Arial;color:#16482c"><h1 style="margin:64px">Product details</h1><p style="margin:64px">Recorded after navigation</p></body>');
  clickAfter = await preview.screenshot();
  await preview.close();
});

async function fixture(page: Page, legacy = false) {
  page.on("pageerror", (error) => { console.log("Fixture dashboard error:", error.message); });
  const state = { taskAssessment: null as Record<string, unknown> | null, policyWrites: [] as unknown[], projectPolicy: { allowed_origins: ["https://fixture.test"], vision_max_hops: 3, vision_max_states: 8, vision_owned_test_target: false } as Record<string, unknown>, highlight: false, agentStep: false, progressStage: null as string | null, report: null as Record<string, unknown> | null, extra: 0, calls: 0, delay: false, release: () => {}, exploration: "running", completionReason: null as string | null, role: "viewer", configured: true, catalogueFails: false, evidenceFails: false, screenFails: false, screenCalls: 0, missingCapture: false, saveFails: false, stale: false, writes: [] as unknown[], submissions: [] as unknown[], reloads: [] as { sessionId: string; payload: unknown; key: string | undefined }[],
    codexReadiness: { configured: true, online: true, authenticated: true, capabilities_qualified: true, model_access: "unverified", failure_code: null, busy: false } as NonNullable<VisionProvider["bridge_readiness"]>,
    progressEvents: null as VisionProgressActivity[] | null,
    policy: { enabled: false, provider: "huggingface", model: "custom/hf-model", raw_screenshot_transfer_accepted: true, raw_screenshot_transfer_provider: "huggingface", max_steps: 3, max_screenshot_bytes: 1000, max_session_seconds: 120, max_cost_usd: 0, max_requests_per_minute: 5 } as VisionPolicy };
  const session = (id: string) => ({ id, project_id: project, correlation_id: id, state: state.exploration, provider: id === sessionC ? state.policy.provider : "huggingface", model: id === sessionC ? state.policy.model : "historical/hf-model", trace_version: legacy ? "legacy" : "v4", max_hops: 3, max_states: 8, max_session_seconds: 60, ...(id === sessionB && state.agentStep ? { engine: "agent_loop" } : {}), ...(state.taskAssessment ? { engine: "agent_loop", task_assessment: state.taskAssessment } : {}) });
  const frame = (id: string) => ({ id, availability: "retained", reason_code: null });
  const operation = (number: number, id: string) => ({ id: `${id}-op${number}`, sequence: number, purpose: number === 1 ? "setup" : number === 3 ? "restore" : "explore", action_kind: number === 1 ? "navigate" : number === 3 ? "back" : "click", status: "completed", started_at: "2026-09-08T12:00:00Z", outcome_code: "observed", state_id: "root", locator_id: `${id}-locator${number}`, executed_click: state.highlight && number !== 1 && number !== 3 ? { x: 320 / 1279, y: 240 / 719, viewport_width: 1280, viewport_height: 720, before_frame_id: id + "-before" + number, confirmed_at: "2026-09-08T12:00:01Z" } : null, before: frame(`${id}-before${number}`), after: state.missingCapture ? { id: null, availability: "missing", reason_code: "capture_failed" } : frame(`${id}-after${number}`) });
  const locators = (id: string) => [2, 4].map((n) => ({ id: `${id}-locator${n}`, operation_id: `${id}-op${n}`, status: "verified", reason_code: null, verified_at: "2026-09-08T12:00:00Z", descriptor: { strategy: "role", role: "button", value: n === 2 ? "Branch A" : "Branch B", scope: [] }, bounding_box: state.highlight ? { x: 280 / 1280, y: 220 / 720, width: 180 / 1280, height: 48 / 720 } : { x: .2, y: .2, width: .2, height: .1 } }));
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    const id = path.includes(sessionC) ? sessionC : path.includes(sessionB) ? sessionB : sessionA;
    const headers = { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true", "access-control-allow-methods": "GET, POST, PUT, DELETE, OPTIONS", "access-control-allow-headers": "content-type, x-csrf-token, idempotency-key" };
    const json = (body: unknown) => route.fulfill({ json: body, headers });
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers });
    if (path.endsWith("/auth/me")) return json({ role: state.role, email: "reader@fixture.test", tenant_id: "fixture" });
    if (path.endsWith("/test-generations/provider")) return json({
      policy: { provider: "codex_cli", model: "gpt-6-luna", text_transfer_accepted: true, max_seconds: 120 },
      providers: [{ id: "codex_cli", label: "Codex", model: "gpt-6-luna", configured: true }], revision: "fixture",
    });
    if (path.endsWith("/projects")) return json([{ id: project, name: "Fixture project", default_target: "web_ui" }]);
    if (path.endsWith("/vision/providers")) return state.catalogueFails ? route.fulfill({ status: 503, json: {}, headers }) : json({ items: [
      { id: "huggingface", display_name: "Hugging Face", models: [{ id: "custom/hf-model", display_name: "custom/hf-model" }], configured: true, supports_inline_images: false },
      { id: "gemini", display_name: "Gehihi (Google Gemini)", models: [{ id: "gemini-3.8-flash", display_name: "gemini-3.8-flash" }], configured: state.configured, supports_inline_images: true },
      { id: "codex_cli", display_name: "Codex (existing account)", models: [{ id: "gpt-6-luna", display_name: "gpt-6-luna" }], configured: state.codexReadiness.configured && state.codexReadiness.online && state.codexReadiness.authenticated && state.codexReadiness.capabilities_qualified && !state.codexReadiness.failure_code && state.codexReadiness.model_access !== "unavailable", supports_inline_images: true, bridge_readiness: state.codexReadiness },
    ] });
    if (path.endsWith("/vision/policy")) {
      if (route.request().method() === "PUT") {
        state.writes.push(route.request().postDataJSON());
        if (state.saveFails) return route.fulfill({ status: 409, json: { detail: { code: "provider_not_configured" } }, headers });
        state.policy = route.request().postDataJSON();
        state.policy.input_policy_fingerprint = state.policy.provider === "codex_cli" ? "a".repeat(64) : null;
      }
      return json(state.policy);
    }
    if (path.endsWith("/policy")) {
      if (route.request().method() === "PUT") { const body = route.request().postDataJSON(); state.policyWrites.push(body); state.projectPolicy = { ...state.projectPolicy, ...body }; }
      return json(state.projectPolicy);
    }
    if (path.endsWith("/explorations") && route.request().method() === "POST") {
      state.submissions.push(route.request().postDataJSON());
      if (state.stale) return route.fulfill({ status: 409, json: { detail: { code: "vision_policy_changed" } }, headers });
      return json(session(sessionC));
    }
    if (path.endsWith("/reload") && route.request().method() === "POST") {
      state.reloads.push({ sessionId: id, payload: route.request().postDataJSON(), key: route.request().headers()["idempotency-key"] });
      if (state.stale) return route.fulfill({ status: 409, json: { detail: { code: "vision_policy_changed" } }, headers });
      return json(session(sessionC));
    }
    if (path.endsWith("/explorations")) return json({ items: [...(state.submissions.length || state.reloads.length ? [session(sessionC)] : []), session(sessionA), session(sessionB)], total: state.submissions.length || state.reloads.length ? 3 : 2 });
    if (path.endsWith("/trace")) {
      state.calls++;
      if (state.delay && id === sessionA) { state.delay = false; await new Promise<void>((resolve) => { state.release = resolve; }); }
      return json({ session_id: id, schema_version: "v1", revision: String(state.extra), trace_version: legacy ? "legacy" : "v4", items: Array.from({ length: 4 + state.extra }, (_, n) => ({ ...operation(n + 1, id), ...(state.agentStep && id === sessionB && n === 1 ? { agent_step: agentStep } : {}) })), locators: locators(id), next_sequence: 4 + state.extra, has_more: false });
    }
    if (path.endsWith("/result")) return json({ exploration_report: state.report ?? undefined, schema_version: "v1", session_id: id, project_id: project, revision: String(state.extra), exploration_state: state.exploration, completion_reason: state.completionReason, task_assessment: state.taskAssessment, evidence_status: legacy ? "legacy_evidence_only" : "available", counts: { operations: 4 + state.extra, verified_locators: 2 }, branches: [], handoffs: [{ id: "handoff", branches: [2, 4].map((n, i) => ({ id: `branch${i}`, status: "ready", reason_code: null, steps: [{ operation_id: `${id}-op1` }, { operation_id: `${id}-op${n}` }] })) }], links: { handoff: { state: "ready" }, generation: { state: "failed" }, draft: { state: "not_started" }, run: { state: "failed", id: "run-fixture", href: "/runs/run-fixture" }, report: { state: "unavailable" } }, limitations: ["Business outcome unverified."] });
    if (path.endsWith("/locators") && state.evidenceFails) return route.fulfill({ status: 503, headers });
    if (path.endsWith("/screen")) { state.screenCalls++; return state.screenFails ? route.fulfill({ status: 503, headers }) : route.fulfill({ body: png, contentType: "image/png", headers }); }
    if (path.endsWith("/locators")) return json({ items: locators(id), has_more: false, next_id: null });
    if (path.includes("/operation-frames/")) {
      if (path.endsWith("after2")) return route.fulfill({ status: 404, json: { detail: "Frame unavailable." }, headers });
      return route.fulfill({ body: state.highlight ? (path.includes("before") ? clickBefore : clickAfter) : png, contentType: "image/png", headers });
    }
    if (path.endsWith("/activities/stream")) return route.abort();
    if (path.endsWith("/activities")) return json(state.progressEvents ?? (state.progressStage ? [{ id: "progress-" + state.progressStage, source: "vision", stage: state.progressStage, status: "running", safe_summary: "Visual action candidates were requested.", metadata: {}, occurred_at: "2026-09-08T12:00:05Z" }] : []));
    if (path.endsWith("/actions")) return json([]);
    if (path.endsWith("/replay-frames")) return json({ items: legacy ? Array.from({ length: 7 }, (_, n) => ({ id: `frame${n}`, state_id: `state${n}`, sequence: n + 1, checksum: "a".repeat(64), size: png.length, content_type: "image/png", captured_at: "2026-09-08T12:00:00Z", actions: [] })) : [] });
    if (path.includes("/replay-frames/")) return route.fulfill({ body: png, contentType: "image/png", headers });
    if (legacy && path.endsWith("/trajectory")) return json({ session: session(id), trajectory_available: true, legacy_label: null, proposals: [], states: Array.from({ length: 7 }, (_, n) => ({ id: `state${n}`, parent_id: n ? "state0" : null, hop: n ? 1 : 0, sequence: n + 1, captured_at: "2026-09-08T12:00:00Z", frame_id: `frame${n}` })), edges: Array.from({ length: 6 }, (_, n) => ({ id: `edge${n}`, parent_state_id: "state0", proposal_id: `proposal${n}`, attempt: 1, action: { kind: "click", x: .5, y: .5 }, confidence: 1 - n / 10, status: "observed", outcome_code: null, child_state_id: `state${n + 1}`, observed_at: "2026-09-08T12:00:00Z", duration_ms: 100, url_change: "changed" })) });
    if (path.endsWith("/trajectory")) return json({ session: session(id), trajectory_available: false, legacy_label: null, states: [], proposals: [], edges: [] });
    return json(session(id));
  });
  return state;
}

test("saved page inventory and historical verified target survive reload", async ({ page }) => {
  const state = await fixture(page);
  state.exploration = "completed";
  await page.route("**/trace*", (route) => route.fulfill({ json: {
    schema_version: "v1", trace_version: "v4", session_id: sessionA, revision: "inventory",
    next_sequence: 2, has_more: false,
    items: [{ id: "saved-click", sequence: 2, purpose: "explore", action_kind: "click",
      status: "completed", locator_id: "saved-target", executed_click: null,
      before: { id: "saved-before", availability: "retained" },
      after: { id: "saved-after", availability: "retained" } }],
    locators: [{ id: "saved-target", operation_id: "saved-click", originating_frame_id: "saved-before",
      status: "verified", descriptor: { strategy: "role", role: "link", value: "Home", scope: [] },
      bounding_box: { x: .2, y: .3, width: .2, height: .1 } }],
    pages: [{ state_id: "root", checkpoint_id: "checkpoint", page_url: "https://fixture.test/news",
      url_fingerprint: "a".repeat(64), truncated: false, scrollable: true, skipped_count: 0,
      controls: [{ key: "home", name: "Home", role: "link", status: "completed", operation_id: "saved-click" },
        { key: "news", name: "News", role: "link", status: "pending", operation_id: null }] }],
  } }));
  await page.route("**/operation-frames/*", route => route.fulfill({ body: clickBefore, contentType: "image/png" }));
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  for (let reload = 0; reload < 2; reload++) {
    const inventory = page.getByRole("region", { name: "Page interaction inventory" });
    await expect(inventory).toContainText("2 controls · 1 performed · 1 remaining");
    await expect(inventory.getByRole("link", { name: "Open saved URL" })).toHaveAttribute("href", "https://fixture.test/news");
    const screen = page.getByRole("region", { name: "Vision browser screen" });
    await expect(screen.getByTestId("vision-click-target")).toBeVisible();
    await expect(screen.getByTestId("vision-click-marker")).toHaveCount(0);
    await expect(screen).toContainText("exact click position was not recorded");
    if (!reload) await page.reload();
  }
});

for (const stepMode of [false, true]) test(`partial exploration report shows ${stepMode ? "step" : "historical session"} time limits`, async ({ page }) => {
  const state = await fixture(page);
  state.exploration = "unavailable"; state.completionReason = "model_output_invalid";
  state.report = {
    status: "partial", coverage: "not_established", stop_reason: "model_output_invalid",
    limits: { max_steps: 3, max_session_seconds: 120, step_timeout_seconds: stepMode ? 120 : null, max_hops: 5, max_states: 50 },
    summary: { controls_acted_on: 1, actions_rejected: 25, actions_failed: 0, actions_unknown: 0, scrolls_completed: 1, candidates_not_attempted: 10 },
    findings: [
      { operation_id: "op2", sequence: 2, action_kind: "click", status: "rejected", reason_code: "multiple_matches", target: null, url_change: "unavailable", visual_change: "unavailable" },
      { operation_id: "op28", sequence: 28, action_kind: "click", status: "completed", reason_code: "observed", target: "Open details", url_change: "unchanged", visual_change: "changed" },
    ],
  };
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const report = page.locator('[aria-label="Vision result"]');
  await expect(page.getByRole("region", { name: "Exploration summary" })).toBeVisible();
  await page.getByRole("link", { name: "View exploration report", exact: true }).click();
  await expect(report.getByRole("heading", { name: "Exploration report", exact: true })).toBeInViewport();
  await expect(report).toContainText("Chưa đủ dữ liệu để tổng hợp kết luận cho phiên này.");
  await expect(report).toContainText("3 model requests, 120 seconds");
  await expect(report).toContainText(stepMode ? "seconds per step (no session time limit)" : "seconds per session");
  await expect(report.getByRole("cell", { name: "Not executed", exact: true })).toBeVisible();
  await expect(report.getByRole("cell", { name: "Observed", exact: true })).toBeVisible();
  await expect(report).toContainText("More than one control matches this locator");
  await expect(report.getByRole("link", { name: "Download report JSON" })).toHaveAttribute("href", new RegExp(`/explorations/${sessionA}/result/export$`));
  await expect(report).toContainText("A Playwright execution report becomes available after a generated draft is approved and run");
  await report.screenshot({ path: "../../.pytest_cache/vision-report-desktop.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("image authorization failure explains why completed navigation is not completed coverage", async ({ page }) => {
  const state = await fixture(page);
  state.exploration = "unavailable";
  state.completionReason = "image_delivery_auth_required";
  state.extra = -3;
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const result = page.locator('[aria-label="Vision result"]');
  await expect(result).toContainText("Google Drive authorization must be renewed");
  await expect(result).toContainText("Button coverage is incomplete");
  await expect(page.getByRole("region", { name: "Operation trace", exact: true })).toContainText("Open page");
});

test("live screen keeps updating when evidence fails, recovers and stops polling at completion", async ({ page }) => {
  const state = await fixture(page);
  state.evidenceFails = true;
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(page.getByAltText("Vision browser screen")).toBeVisible();
  await expect(page.getByText("Some saved evidence is unavailable. Live progress is shown independently.")).toBeVisible();
  await expect.poll(() => state.screenCalls).toBeGreaterThan(1);
  state.screenFails = true;
  await expect(page.getByText(/Screen connection interrupted/)).toBeVisible();
  state.screenFails = false;
  await expect(page.getByText("Live browser · updates every second")).toBeVisible();
  state.exploration = "completed";
  await expect(page.getByText("Session stopped · last saved screen")).toBeVisible({ timeout: 12_000 });
  const calls = state.screenCalls;
  await page.waitForTimeout(1600);
  expect(state.screenCalls).toBe(calls);
});

test("failed initial capture shows the cause instead of a blank before image", async ({ page }) => {
  const state = await fixture(page);
  state.exploration = "unavailable"; state.missingCapture = true; state.extra = -3;
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(page.getByRole("region", { name: "Vision browser screen" })).toContainText("The page screenshot could not be captured");
  await expect(page.getByAltText("Before operation frame")).toHaveCount(0);
  expect(state.screenCalls).toBe(0);
});

test("Vision cards align on desktop, keep spacing and stack without mobile overflow", async ({ page }) => {
  const state = await fixture(page);
  state.exploration = "unavailable";
  state.completionReason = "state_restore_failed";
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const screen = page.getByRole("region", { name: "Vision browser screen", exact: true });
  const progress = page.getByRole("region", { name: "Operation trace", exact: true });
  const result = page.locator('[aria-label="Vision result"]');
  await expect(screen.getByRole("img")).toBeInViewport();
  await expect(result).toContainText("could not restore the recorded page state");
  const a = (await screen.boundingBox())!, b = (await progress.boundingBox())!, c = (await result.boundingBox())!;
  expect(Math.abs(a.y - b.y)).toBeLessThan(1);
  expect(Math.abs(a.height - b.height)).toBeLessThan(1);
  expect(b.x - a.x - a.width).toBeGreaterThanOrEqual(23);
  expect(c.y - a.y - a.height).toBeGreaterThanOrEqual(23);
  await page.locator(".vision-live-workspace").screenshot({ path: "../../.pytest_cache/vision-cards-desktop.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  const mobileScreen = (await screen.boundingBox())!, mobileProgress = (await progress.boundingBox())!;
  expect(mobileProgress.y - mobileScreen.y - mobileScreen.height).toBeGreaterThanOrEqual(23);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.locator(".vision-live-workspace").screenshot({ path: "../../.pytest_cache/vision-cards-mobile.png" });
});

test("rejected origin is not presented as a screenshot capture failure", async ({ page }) => {
  const state = await fixture(page);
  state.exploration = "unavailable";
  await page.route("**/trace*", async (route) => {
    // A policy rejection occurs before capture and has no corresponding page image.
    await route.fulfill({ headers: { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" }, json: { session_id: sessionA, schema_version: "v1", revision: "1", trace_version: "v4", items: [{ id: "rejected", sequence: 1, purpose: "restore", action_kind: "back", status: "rejected", started_at: "2026-09-08T12:00:00Z", outcome_code: "origin_denied", locator_id: null, before: { id: null, availability: "missing", reason_code: "capture_failed" }, after: { id: null, availability: "missing", reason_code: "action_not_executed" } }], locators: [], has_more: false, next_sequence: 1 } });
  });
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const screen = page.getByRole("region", { name: "Vision browser screen", exact: true });
  await expect(screen).toContainText("outside the project's allowed origins");
  await expect(screen).not.toContainText("screenshot could not be captured");
});

test("activity stream appends browser and model progress without a page reload", async ({ page }) => {
  await fixture(page);
  await page.route("**/activities/stream", async (route) => {
    const event = { id: "event-live", source: "vision", stage: "candidate.requested", status: "running", safe_summary: "Analyzing the current page", metadata: {}, occurred_at: "2026-09-08T12:00:00Z" };
    await route.fulfill({ contentType: "text/event-stream", headers: { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" }, body: `event: activity\ndata: ${JSON.stringify(event)}\n\n` });
  });
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(page.locator('[role="log"]')).toContainText("Analyzing the current page");
  await expect(page.locator('[role="log"]')).toContainText("Requesting advisory candidates");
});

test("external origins appear as informational progress while Vision keeps running", async ({ page }) => {
  await fixture(page);
  await page.route("**/activities", (route) => route.fulfill({
    headers: { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" },
    json: [{ id: "origin-1", source: "vision", stage: "origin.observed", status: "info",
      safe_summary: "External origin observed; browsing continued.",
      metadata: { origin: "https://cdn.fixture.test", request_kind: "resource" },
      occurred_at: "2026-09-08T12:00:00Z" }],
  }));
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(page.locator('[role="log"]')).toContainText("External origin recorded");
  await expect(page.locator('[role="log"]')).toContainText("https://cdn.fixture.test");
  await expect(page.locator('[role="log"]')).toContainText("browsing continued");
  await expect(page.getByRole("button", { name: "Reload", exact: true })).toBeDisabled();
  await expect(page.getByAltText("Vision browser screen")).toBeVisible();
});

test("saved branches, independent image errors, scrub preservation and live follow", async ({ page }) => {
  test.setTimeout(60_000);
  const state = await fixture(page);
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(page.locator('[aria-label="Vision result"]')).toContainText("Draft generation failed");
  const trace = page.getByRole("region", { name: "Operation trace", exact: true });
  await trace.locator("summary").filter({ hasText: "Filter steps" }).click();
  await trace.getByRole("button", { name: "Branch 2", exact: true }).click();
  await expect(trace.getByLabel("Selected operation")).toContainText("Operation 4");
  await expect(trace.getByLabel("Selected operation")).toContainText("Branch B");
  await trace.getByRole("button", { name: "All operations", exact: true }).click();
  await trace.getByRole("button", { name: "View operation 2 click", exact: true }).click();
  await expect(trace.getByAltText("Before operation frame")).toHaveCount(0);
  await expect(trace.getByAltText("After operation frame")).toHaveCount(0);
  await expect(page.getByAltText("Vision browser screen")).toBeVisible();
  state.extra = 1;
  await expect(trace.getByRole("button", { name: "View operation 5 click", exact: true })).toBeVisible({ timeout: 12_000 });
  await expect(trace.getByLabel("Selected operation")).toContainText("Operation 2");
  await trace.getByLabel("Follow live").check();
  await expect(trace.getByLabel("Selected operation")).toContainText("Operation 5");
  await page.getByRole("button", { name: "New exploration", exact: true }).click();
  const input = page.getByLabel("Target URL", { exact: true });
  await input.fill("https://fixture.test/"); await input.press("Home");
  await expect(trace.getByLabel("Selected operation")).toContainText("Operation 5");
  await trace.focus(); await page.keyboard.press("Home");
  await expect(trace.getByLabel("Selected operation")).toContainText("Operation 1");
  state.exploration = "completed";
  await page.reload();
  await expect(page.locator('[aria-label="Vision result"]')).toContainText(sessionA);
  await page.locator("summary").filter({ hasText: /^Technical details$/ }).click();
  await expect(page.getByText("Saved progress", { exact: true })).toBeVisible();
});

test("a saved session focuses the website and New opens a consent-gated form", async ({ page }) => {
  const state = await fixture(page);
  state.policy.enabled = true;
  state.exploration = "unavailable";
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const form = page.getByRole("region", { name: "Vision exploration", exact: true });
  await expect(page.getByRole("region", { name: "Vision browser screen" })).toBeInViewport();
  await expect(form).toBeHidden();
  await page.getByRole("button", { name: "New exploration", exact: true }).click();
  await expect(form.getByLabel("Target URL", { exact: true })).toBeVisible();
  await expect(page.locator('[aria-label="Vision result"]')).toContainText(sessionA);
  await form.getByLabel("Target URL", { exact: true }).fill("https://fixture.test/");
  await form.getByLabel("Exploration intent", { exact: true }).fill("Explore the fixture navigation");
  await expect(form.getByLabel("Use Vision Agent", { exact: true })).toHaveCount(0);
  await form.getByRole("button", { name: "Start advisory exploration", exact: true }).click();
  expect(state.submissions).toHaveLength(0);
  await page.getByRole("dialog").getByRole("button", { name: "Start advisory exploration", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(sessionC));
  await expect(page.locator('[aria-label="Vision result"]')).toContainText(sessionC);
  expect(state.submissions).toEqual([{ project_id: project, target_url: "https://fixture.test/", task_intent: "Explore the fixture navigation", use_vision: true, expected_provider: "huggingface", expected_model: "custom/hf-model" }]);
  await page.reload();
  await expect(page.locator('[aria-label="Vision result"]')).toContainText(sessionC);
  await expect(form).toBeHidden();
  expect(state.submissions).toHaveLength(1);
});

for (const legacy of [false, true]) test(`Reload starts a new ${legacy ? "legacy" : "v4"} session from the saved request`, async ({ page }) => {
  const state = await fixture(page, legacy);
  state.policy.enabled = true;
  state.exploration = "unavailable";
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  // Reload must work with an empty form after a direct navigation to a saved session.
  const form = page.getByRole("region", { name: "Vision exploration", exact: true });
  await expect(page.locator("#vision-new input[type=url]")).toHaveValue("");
  await expect(form).toBeHidden();
  const reload = page.getByRole("button", { name: "Reload", exact: true });
  await reload.click();
  await expect(page.getByRole("dialog")).toContainText("saved target and intent");
  expect(state.reloads).toHaveLength(0);
  await page.getByRole("dialog").getByRole("button", { name: "Cancel", exact: true }).click();
  expect(state.reloads).toHaveLength(0);
  await reload.click();
  await page.getByRole("dialog").getByRole("button", { name: "Start new session", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(sessionC));
  expect(state.reloads).toHaveLength(1);
  expect(state.reloads[0]).toMatchObject({ sessionId: sessionA, payload: { expected_provider: "huggingface", expected_model: "custom/hf-model" } });
  expect(state.reloads[0].key).toBeTruthy();
  expect(state.submissions).toHaveLength(0);
  await page.getByRole("button", { name: "History", exact: true }).click();
  await expect(page.getByRole("region", { name: "Visual exploration sessions", exact: true })).toContainText(sessionA);
  await page.reload();
  await expect(page).toHaveURL(new RegExp(sessionC));
  expect(state.reloads).toHaveLength(1);
});

test("Reload is disabled while running or when Vision is disabled", async ({ page }) => {
  const state = await fixture(page);
  state.policy.enabled = true;
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(page.getByRole("button", { name: "Reload", exact: true })).toBeDisabled();
  state.exploration = "completed";
  state.policy.enabled = false;
  await page.reload();
  await expect(page.getByRole("button", { name: "Reload", exact: true })).toBeDisabled();
  expect(state.reloads).toHaveLength(0);
});

test("switching session discards a late response from the prior session", async ({ page }) => {
  test.setTimeout(45_000);
  const state = await fixture(page);
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(page.getByRole("region", { name: "Operation trace", exact: true })).toBeVisible();
  state.delay = true;
  await page.locator("summary").filter({ hasText: /^Technical details$/ }).click();
  await page.getByRole("button", { name: "Refresh saved result", exact: true }).click();
  await expect.poll(() => state.delay).toBe(false);
  await page.getByRole("button", { name: "History", exact: true }).click();
  await page.getByRole("region", { name: "Visual exploration sessions", exact: true }).getByRole("button", { name: "View", exact: true }).nth(1).click();
  await expect(page.locator('[aria-label="Vision result"]')).toContainText(sessionB);
  state.release();
  await expect(page.locator('[aria-label="Vision result"]')).not.toContainText(sessionA);
  await expect(page).toHaveURL(new RegExp(sessionB));
});


test("legacy seven-frame gallery can select the sixth sibling", async ({ page }) => {
  await fixture(page, true);
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(page.getByRole("region", { name: "Exploration summary" }).getByText("Legacy evidence only. Verified locators were not recorded for this session.")).toBeVisible();
  const trajectory = page.getByRole("region", { name: "Exploration evidence trajectory", exact: true });
  await trajectory.getByLabel("Branch alternatives").getByRole("button").nth(5).click();
  await expect(trajectory.getByRole("heading", { name: /After/ })).toContainText("7");
  await trajectory.getByRole("button", { name: "View this frame", exact: true }).click();
  await expect(trajectory.getByText("Current gallery selection: state 7.")).toBeVisible();
});

test("Agent loop engine is offered only when enabled and is sent only when chosen", async ({ page }) => {
  const state = await fixture(page);
  state.policy.enabled = true;
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await prepareExploration(page);
  await expect(page.locator("#vision-engine")).toHaveCount(0);
  state.policy.agent_loop_enabled = true;
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const form = await prepareExploration(page);
  await expect(page.locator("#vision-engine")).toHaveValue("planner");
  await form.getByRole("button", { name: "Start advisory exploration", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Start advisory exploration", exact: true }).click();
  await expect.poll(() => state.submissions.length).toBe(1);
  expect(state.submissions[0]).not.toHaveProperty("engine");
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const agentForm = await prepareExploration(page);
  await page.locator("#vision-engine").selectOption("agent_loop");
  await expect(agentForm).toContainText("Agent loop: the agent works through your task step by step");
  await agentForm.getByRole("button", { name: "Start advisory exploration", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Start advisory exploration", exact: true }).click();
  await expect.poll(() => state.submissions.length).toBe(2);
  expect(state.submissions[1]).toEqual({ project_id: project, target_url: "https://fixture.test/", task_intent: "Explore synthetic controls", use_vision: true, expected_provider: "huggingface", expected_model: "custom/hf-model", engine: "agent_loop" });
});

test("agent step shows reasoning and a blocked action for its operation; planner sessions show no agent block", async ({ page }) => {
  const state = await fixture(page);
  state.agentStep = true;
  await page.goto(`${dashboard}/agent?vision=${sessionB}`);
  await page.getByRole("button", { name: "View operation 2 click", exact: true }).click();
  const step = page.locator('[aria-label="Agent step"]');
  await expect(step).toContainText("Đánh giá bước trước");
  await expect(step).toContainText("Đã mở trang sản phẩm");
  await expect(step).toContainText("Memory");
  await expect(step).toContainText("Mục tiêu kế");
  await expect(step).toContainText("Mở chi tiết sản phẩm");
  await expect(step).toContainText("click: The page changed after the agent chose this element");
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await page.getByRole("button", { name: "View operation 2 click", exact: true }).click();
  await expect(page.getByRole("button", { name: "View operation 2 click", exact: true })).toHaveAttribute("aria-current", "step");
  await expect(page.locator('[aria-label="Agent step"]')).toHaveCount(0);
});

test("agent step text wraps at phone width without horizontal page overflow", async ({ page }) => {
  const state = await fixture(page);
  state.agentStep = true;
  await page.setViewportSize({ width: 400, height: 800 });
  await page.goto(`${dashboard}/agent?vision=${sessionB}`);
  await page.getByRole("button", { name: "View operation 2 click", exact: true }).click();
  await expect(page.locator('[aria-label="Agent step"]')).toContainText("SyntheticLongToken");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

async function openSettings(page: Page) {
  await page.locator("summary").filter({ hasText: /^Vision settings$/ }).click();
  return page.getByRole("region", { name: "Vision settings", exact: true });
}

async function prepareExploration(page: Page) {
  await page.getByRole("button", { name: "New exploration", exact: true }).click();
  const form = page.getByRole("region", { name: "Vision exploration", exact: true });
  await form.getByLabel("Target URL", { exact: true }).fill("https://fixture.test/");
  await form.getByLabel("Exploration intent", { exact: true }).fill("Explore synthetic controls");
  return form;
}

function codexPolicy(policy: VisionPolicy): VisionPolicy {
  return { ...policy, provider: "codex_cli", model: "gpt-6-luna", enabled: true,
    raw_screenshot_transfer_accepted: false, raw_screenshot_transfer_provider: null,
    codex: { input_mode: "dom_first", dom_transfer_accepted: true, dom_transfer_provider: "codex_cli", max_dom_elements: 100, max_dom_bytes: 65536 },
    input_policy_fingerprint: "a".repeat(64) };
}

function codexProgress(id: string, stage: string, second: number, metadata: VisionProgressActivity["metadata"] = {}): VisionProgressActivity {
  return { id, stage, run_id: null, correlation_id: sessionA, source: "vision", status: "running",
    safe_summary: "Synthetic Codex progress", occurred_at: `2026-09-08T12:00:${String(second).padStart(2, "0")}Z`,
    metadata: { job_id: "fixture-job", call_sequence: 1, mode: "dom", ...metadata } };
}

test("Codex can be enabled with DOM-only consent and recipient changes clear both permissions", async ({ page }) => {
  const state = await fixture(page); state.role = "tenant_admin";
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const settings = await openSettings(page);
  await settings.getByLabel("Vision provider", { exact: true }).selectOption("codex_cli");
  const dom = settings.getByRole("checkbox", { name: /I accept sanitized page elements/ });
  const images = settings.getByRole("checkbox", { name: /Allow screenshots to OpenAI/ });
  const enabled = settings.getByLabel("Enable vision exploration");
  await expect(settings).toContainText("Bridge ready; model access unverified");
  await expect(dom).not.toBeChecked(); await expect(images).not.toBeChecked();
  await expect(enabled).toBeDisabled();
  await dom.check(); await enabled.check();
  await images.check(); await images.uncheck();
  await expect(enabled).toBeChecked();
  await settings.getByRole("button", { name: "Save vision settings" }).click();
  await expect(page.getByText("Vision policy saved by the control plane.")).toBeVisible();
  expect(state.policy).toMatchObject({ enabled: true, raw_screenshot_transfer_accepted: false, codex: { dom_transfer_accepted: true } });
  const form = await prepareExploration(page);
  await form.getByRole("button", { name: "Start advisory exploration" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Send page elements to OpenAI?");
  await expect(dialog).toContainText("Screenshot transfer is disabled");
  await expect(dialog).toContainText("does not mean offline model processing");
  await dialog.getByRole("button", { name: "Start advisory exploration" }).click();
  await expect(page).toHaveURL(new RegExp(sessionC));
  expect(state.submissions[0]).toMatchObject({ expected_provider: "codex_cli", expected_model: "gpt-6-luna", expected_input_policy_fingerprint: "a".repeat(64) });
  await images.check();
  await dom.uncheck(); await expect(enabled).not.toBeChecked();
  await settings.getByLabel("Vision provider", { exact: true }).selectOption("gemini");
  await expect(settings.getByRole("checkbox", { name: /I accept raw screenshot/ })).not.toBeChecked();
  await settings.getByLabel("Vision provider", { exact: true }).selectOption("codex_cli");
  await expect(dom).not.toBeChecked(); await expect(images).not.toBeChecked();
  expect(state.writes).toHaveLength(1);
});

for (const reload of [false, true]) test(`Codex stale ${reload ? "reload" : "submission"} retains the confirmed consent fingerprint`, async ({ page }) => {
  const state = await fixture(page); state.policy = codexPolicy(state.policy); state.exploration = "unavailable";
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(page.getByLabel("Saved Vision session")).toContainText("Session provider: Hugging Face");
  const trigger = reload ? page.getByRole("button", { name: "Reload", exact: true })
    : (await prepareExploration(page)).getByRole("button", { name: "Start advisory exploration" });
  await trigger.click();
  state.policy = { ...state.policy, raw_screenshot_transfer_accepted: true, raw_screenshot_transfer_provider: "codex_cli", input_policy_fingerprint: "b".repeat(64) };
  state.stale = true;
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Screenshot transfer is disabled");
  await dialog.getByRole("button", { name: reload ? "Start new session" : "Start advisory exploration" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Vision settings changed" })).toBeVisible();
  const requests = () => reload ? state.reloads.map((item) => item.payload) : state.submissions;
  expect(requests()).toHaveLength(1);
  expect(requests()[0]).toMatchObject({ expected_input_policy_fingerprint: "a".repeat(64) });
  await expect(page).toHaveURL(new RegExp(sessionA));
  await expect(dialog).toHaveCount(0);
  state.stale = false;
  await trigger.click();
  await expect(dialog).toContainText("Screenshots may also be sent when requested");
  expect(requests()).toHaveLength(1);
  await dialog.getByRole("button", { name: reload ? "Start new session" : "Start advisory exploration" }).click();
  await expect(page).toHaveURL(new RegExp(sessionC));
  expect(requests()[1]).toMatchObject({ expected_provider: "codex_cli", expected_model: "gpt-6-luna", expected_input_policy_fingerprint: "b".repeat(64) });
});

for (const scenario of [
  { patch: { online: false }, label: "Codex bridge disconnected", ready: false },
  { patch: { authenticated: false }, label: "Codex login required", ready: false },
  { patch: { capabilities_qualified: false }, label: "Codex bridge needs a compatible CLI", ready: false },
  { patch: { model_access: "unavailable" as const }, label: "Selected Codex model unavailable", ready: false },
  { patch: { busy: true }, label: "Codex bridge busy; requests wait in the queue", ready: true },
  { patch: { model_access: "available" as const }, label: "Codex bridge ready", ready: true },
]) test(`Codex read-only settings explain ${scenario.label}`, async ({ page }) => {
  const state = await fixture(page); state.policy = codexPolicy(state.policy); state.exploration = "unavailable";
  Object.assign(state.codexReadiness, scenario.patch);
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const settings = await openSettings(page);
  await expect(settings).toContainText(scenario.label);
  await expect(settings).toContainText("Screenshot transfer is disabled");
  await expect(settings.getByRole("checkbox")).toHaveCount(0);
  await expect(settings.getByRole("button", { name: "Save vision settings" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Reload", exact: true })).toBeEnabled({ enabled: scenario.ready });
  expect(state.writes).toHaveLength(0);
});

test("Codex readiness polling reflects expired login without changing saved consent", async ({ page }) => {
  const state = await fixture(page); state.policy = codexPolicy(state.policy); state.exploration = "unavailable";
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const settings = await openSettings(page);
  await expect(settings).toContainText("Bridge ready; model access unverified");
  state.codexReadiness.authenticated = false;
  await expect(settings).toContainText("Codex login required", { timeout: 12_000 });
  await expect(page.getByRole("button", { name: "Reload", exact: true })).toBeDisabled();
  expect(state.policy.codex?.dom_transfer_accepted).toBe(true);
  expect(state.writes).toHaveLength(0);
});

test("Codex stages survive SSE fallback, preserve selected frames and stop on terminal evidence", async ({ page }) => {
  test.setTimeout(60_000);
  const state = await fixture(page); state.policy = codexPolicy(state.policy); state.highlight = true;
  const queued = codexProgress("queued", "codex.queued", 5);
  const started = codexProgress("started", "codex.started", 6, { elapsed_ms: 1250 });
  state.progressEvents = [queued];
  await page.route("**/activities/stream", route => route.fulfill({ contentType: "text/event-stream",
    headers: { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" },
    body: `event: activity\ndata: ${JSON.stringify(started)}\n\nevent: activity\ndata: ${JSON.stringify(queued)}\n\n` }));
  await page.goto(`${dashboard}/agent?vision=${sessionC}`);
  const screen = page.getByRole("region", { name: "Vision browser screen" });
  await expect(screen).toContainText("Reading page elements");
  await expect(screen).toContainText("Call 1");
  await expect(screen).toContainText("1.3s elapsed at this update");
  await screen.getByRole("button", { name: "Show action" }).click();
  await expect(screen).toContainText("Before operation 4");
  await expect(screen.getByTestId("vision-click-target")).toBeVisible();
  const imageNeeded = codexProgress("image-needed", "codex.image_requested", 7);
  const imageStarted = codexProgress("image-started", "codex.started", 8, { job_id: "image-job", mode: "image", call_sequence: 2 });
  state.progressEvents = [imageStarted, queued, started, started, imageNeeded];
  await page.locator("summary").filter({ hasText: /^Technical details$/ }).click();
  await expect(page.getByRole("region", { name: "Advisory session progress" })).toContainText("polling fallback active");
  await expect(page.getByRole("log")).toContainText("Image needed", { timeout: 12_000 });
  await expect(page.getByRole("log").getByText("Call 1 · 1.3s elapsed at this update", { exact: true })).toHaveCount(1);
  await expect(screen).not.toContainText("Analyzing the requested screenshot");
  await expect(screen).toContainText("Before operation 4");
  await screen.getByRole("button", { name: "Return to live" }).click();
  await expect(screen).toContainText("Analyzing the requested screenshot");
  await expect(screen.locator(".vision-screen-content").getByTestId("vision-click-target")).toHaveCount(0);
  await expect(screen.locator(".vision-last-click").getByTestId("vision-click-target")).toBeVisible();
  state.progressEvents = [...state.progressEvents, codexProgress("validating", "codex.validating", 9, { job_id: "image-job", call_sequence: 2 })];
  await expect(screen).toContainText("Checking proposed action", { timeout: 12_000 });
  // Result polling still says running: the terminal activity must take precedence.
  state.progressEvents = [...state.progressEvents,
    codexProgress("terminal", "unavailable", 10, { reason_code: "bridge_login_required" }),
    codexProgress("late", "codex.started", 11)];
  await expect(screen).toContainText("The Codex login is unavailable or expired", { timeout: 12_000 });
  await expect(screen).toContainText("Click operation 4 · recorded click location");
  await expect(screen.getByRole("img")).toBeVisible();
  await expect(screen).not.toContainText("Reading page elements");
  const calls = state.screenCalls;
  await page.waitForTimeout(1500);
  expect(state.screenCalls).toBe(calls);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  expect(state.submissions).toHaveLength(0);
});

test("admin saves Gehihi consent, reloads and submits the saved model; historical session keeps its provider", async ({ page }) => {
  const state = await fixture(page); state.role = "tenant_admin";
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  let settings = await openSettings(page);
  await expect(settings.getByLabel("Vision model", { exact: true })).toHaveValue("custom/hf-model");
  await settings.getByLabel("Vision provider", { exact: true }).selectOption("gemini");
  await expect(settings.getByLabel("Vision model", { exact: true })).toHaveValue("gemini-3.8-flash");
  const consent = settings.getByRole("checkbox", { name: /I accept raw screenshot/ });
  await expect(consent).not.toBeChecked();
  await expect(settings.getByLabel("Enable vision exploration")).not.toBeChecked();
  await consent.check(); await settings.getByLabel("Enable vision exploration").check();
  await settings.getByRole("button", { name: "Save vision settings" }).click();
  await expect(page.getByText("Vision policy saved by the control plane.")).toBeVisible();
  expect(state.policy.raw_screenshot_transfer_provider).toBe("gemini");
  await page.reload(); settings = await openSettings(page);
  await expect(settings.getByLabel("Vision provider", { exact: true })).toHaveValue("gemini");
  await expect(settings.getByRole("checkbox", { name: /I accept raw screenshot/ })).toBeChecked();
  await expect(page.getByLabel("Saved Vision session")).toContainText("Session provider: Hugging Face");
  const form = await prepareExploration(page);
  await form.getByRole("button", { name: "Start advisory exploration", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Gehihi (Google Gemini)");
  await expect(dialog).toContainText("gemini-3.8-flash");
  await expect(dialog).toContainText("data-use conditions");
  await dialog.getByRole("button", { name: "Start advisory exploration" }).click();
  await expect(page).toHaveURL(new RegExp(sessionC));
  expect(state.submissions[0]).toMatchObject({ expected_provider: "gemini", expected_model: "gemini-3.8-flash" });
  await expect(page.getByLabel("Saved Vision session")).toContainText("Session provider: Gehihi (Google Gemini)");
});

test("unsaved and failed saves keep saved recipient and block runs until discarded", async ({ page }) => {
  const state = await fixture(page); state.role = "tenant_admin"; state.policy.enabled = true; state.saveFails = true;
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const form = await prepareExploration(page); const settings = await openSettings(page);
  await settings.getByLabel("Vision provider", { exact: true }).selectOption("gemini");
  await expect(form).toContainText("Raw screenshots may be sent to Hugging Face");
  await expect(form.getByRole("button", { name: "Start advisory exploration" })).toBeDisabled();
  await settings.getByRole("button", { name: "Save vision settings" }).click();
  await expect(page.getByText(/The Vision provider is not configured/)).toBeVisible();
  await expect(settings.getByLabel("Vision provider", { exact: true })).toHaveValue("gemini");
  await expect(form).toContainText("Raw screenshots may be sent to Hugging Face");
  await settings.getByRole("button", { name: "Discard changes" }).click();
  await expect(settings.getByLabel("Vision model", { exact: true })).toHaveValue("custom/hf-model");
  await form.getByRole("button", { name: "Start advisory exploration" }).click();
  await expect(page.getByRole("dialog")).toContainText("Hugging Face");
  expect(state.submissions).toHaveLength(0);
});

test("stale confirmation sends frozen recipient, refreshes policy and requires a fresh confirmation", async ({ page }) => {
  const state = await fixture(page); state.policy.enabled = true;
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const form = await prepareExploration(page);
  await form.getByRole("button", { name: "Start advisory exploration" }).click();
  state.policy = { ...state.policy, provider: "gemini", model: "gemini-3.8-flash", raw_screenshot_transfer_provider: "gemini" }; state.stale = true;
  await page.getByRole("dialog").getByRole("button", { name: "Start advisory exploration" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByText(/Vision settings changed. Review/)).toBeVisible();
  await expect(form).toContainText("sent to Google");
  await expect(form.getByLabel("Use Vision Agent", { exact: true })).toHaveCount(0);
  expect(state.submissions).toHaveLength(1);
  expect(state.submissions[0]).toMatchObject({ expected_provider: "huggingface", expected_model: "custom/hf-model" });
  state.stale = false;
  await form.getByRole("button", { name: "Start advisory exploration" }).click();
  await expect(page.getByRole("dialog")).toContainText("gemini-3.8-flash");
  await page.getByRole("dialog").getByRole("button", { name: "Start advisory exploration" }).click();
  await expect(page).toHaveURL(new RegExp(sessionC));
  expect(state.submissions).toHaveLength(2);
});

test("missing key blocks enablement without a key input and catalogue failure can be retried", async ({ page }) => {
  const state = await fixture(page); state.role = "tenant_admin"; state.configured = false; state.catalogueFails = true;
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const settings = await openSettings(page);
  await expect(settings.getByText("Vision settings could not be loaded.", { exact: true })).toBeVisible();
  state.catalogueFails = false;
  await settings.getByRole("button", { name: "Retry Vision settings" }).click();
  await settings.getByLabel("Vision provider", { exact: true }).selectOption("gemini");
  await expect(settings).toContainText("Gehihi (Google Gemini) is not configured on the server.");
  await settings.getByRole("checkbox", { name: /I accept raw screenshot/ }).check();
  await expect(settings.getByLabel("Enable vision exploration")).toBeDisabled();
  await expect(settings.getByRole("textbox")).toHaveCount(0);
});

test("selected operation changes the single viewer and keeps image failure independent", async ({ page }) => {
  await fixture(page);
  await page.goto(dashboard + "/agent?vision=" + sessionA);
  const screen = page.getByRole("region", { name: "Vision browser screen" });
  await page.getByRole("button", { name: "View operation 2 click", exact: true }).click();
  await expect(screen).toContainText("Before operation 2");
  await expect(screen.getByRole("img")).toBeVisible();
  await screen.getByRole("button", { name: "After", exact: true }).click();
  await expect(screen).toContainText("Screen unavailable or access revoked.");
  await expect(screen.getByRole("img")).toHaveCount(0);
  await page.getByRole("button", { name: "View operation 4 click", exact: true }).click();
  await expect(screen).toContainText("Before operation 4");
  await expect(screen.getByRole("img")).toBeVisible();
  await screen.getByRole("button", { name: "After", exact: true }).click();
  await expect(screen).toContainText("After operation 4");
  await screen.getByRole("button", { name: "Return to live" }).click();
  await expect(screen).toContainText("Live browser");
});

test("Vision project settings save to the selected project rather than the generation default", async ({ page }) => {
  await fixture(page);
  const otherProject = "00000000-0000-4000-8000-000000000099";
  const writes: string[] = [];
  const headers = { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" };
  await page.route("**/api/v1/projects", (route) => route.fulfill({ headers, json: [
    { id: project, name: "First project", default_target: "web_ui" },
    { id: otherProject, name: "Second project", default_target: "web_ui" },
  ] }));
  await page.route("**/test-generations/projects/*/policy", async (route) => {
    if (route.request().method() === "PUT") writes.push(route.request().url());
    await route.fulfill({ headers, json: { allowed_origins: ["https://fixture.test"], vision_max_hops: 3, vision_max_states: 8 } });
  });
  await page.route("**/vision/explorations/" + sessionA, (route) => route.fulfill({ headers, json: {
    id: sessionA, project_id: otherProject, state: "completed", trace_version: "v4", provider: "huggingface", model: "fixture", correlation_id: sessionA,
  } }));
  await page.goto(dashboard + "/agent?vision=" + sessionA);
  await expect(page.getByLabel("Session controls")).toContainText("Second project");
  await page.locator("summary").filter({ hasText: /^Project settings$/ }).click();
  await page.getByLabel("Allowed origins", { exact: true }).fill("https://second.fixture.test");
  await page.getByRole("button", { name: "Save project policy" }).click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0]).toContain("/projects/" + otherProject + "/policy");
});

test("default exploration and draft deep links retain the human approval dialog", async ({ page }) => {
  await fixture(page);
  const headers = { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" };
  const decisions: unknown[] = [];
  const draft = { id: "fixture-draft", planning_request_id: "fixture-request", correlation_id: "fixture", state: "pending_review", title: "Fixture draft", playwright_test_source: "test('fixture', async () => {});", source_hash: "a".repeat(64), assumptions: [], stop_conditions: [], provenance: {}, linked_test_case_id: null, linked_run_id: null };
  await page.route("**/test-generations/drafts/fixture-draft", (route) => route.fulfill({ headers, json: draft }));
  await page.route("**/test-generations/fixture-request", (route) => route.fulfill({ headers, json: { id: "fixture-request", project_id: project, state: "completed", redacted_request: "Test synthetic controls", target_url: "https://fixture.test", correlation_id: "fixture", request_hash: "a".repeat(64) } }));
  await page.route("**/test-generations/drafts/fixture-draft/decision", (route) => { decisions.push(route.request().postDataJSON()); return route.fulfill({ headers, json: { ...draft, state: "approved" } }); });
  await page.goto(dashboard + "/agent");
  await expect(page.getByRole("tab", { name: "Vision Agent" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByAltText("Vision browser screen")).toBeVisible();
  await page.evaluate(() => window.history.pushState(null, "", "?draft=fixture-draft&vision=00000000-0000-4000-8000-000000000001"));
  await expect(page.getByRole("tab", { name: "Playwright test" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("region", { name: "Generated draft" })).toContainText("Fixture draft");
  await page.getByRole("button", { name: "Approve and dispatch once" }).click();
  expect(decisions).toHaveLength(0);
  await page.getByRole("dialog").getByRole("button", { name: "Cancel" }).click();
  expect(decisions).toHaveLength(0);
  await page.getByRole("button", { name: "Approve and dispatch once" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Approve and dispatch", exact: true }).click();
  await expect.poll(() => decisions.length).toBe(1);
});

test("Website explains model wait and interrupted session while technical details stay closed", async ({ page }) => {
  const state = await fixture(page);
  state.extra = -3;
  state.progressStage = "candidate.requested";
  await page.goto(dashboard + "/agent?vision=" + sessionA);
  const screen = page.getByRole("region", { name: "Vision browser screen" });
  await expect(screen).toContainText("Waiting for model response");
  await expect(screen).toContainText("The page stays still while the model chooses the next action.");
  await expect(page.getByRole("heading", { name: "Advisory session progress" })).not.toBeVisible();
  await screen.getByRole("button", { name: "Show action" }).click();
  await expect(screen).not.toContainText("Waiting for model response");
  await screen.getByRole("button", { name: "Return to live" }).click();
  await expect(screen).toContainText("Waiting for model response");
  state.exploration = "unavailable";
  state.completionReason = "worker_state_unavailable";
  await expect(screen).toContainText("Exploration stopped", { timeout: 12_000 });
  await expect(screen).toContainText("The browser session was interrupted and cannot be resumed.");
  await expect(screen).toContainText("Use Reload to start a new session");
  await expect(screen).toContainText("Session stopped · last saved screen");
  await expect(screen).not.toContainText("Waiting for model response");
  const calls = state.screenCalls;
  await page.waitForTimeout(1500);
  expect(state.screenCalls).toBe(calls);
  expect(state.submissions).toHaveLength(0);
  expect(state.reloads).toHaveLength(0);
  await screen.screenshot({ path: "../../.pytest_cache/vision-interrupted-desktop.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

for (const scenario of [
  { action: "scroll", status: "executing", heading: "Agent is acting", label: "Scroll page", outcome: "In progress" },
  { action: "click", status: "rejected", heading: "Latest action", label: "Click", outcome: "Not executed" },
]) test(`Website activity explains ${scenario.status} ${scenario.action} without a click marker`, async ({ page }) => {
  await fixture(page);
  await page.route("**/trace*", route => route.fulfill({
    headers: { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" },
    json: { session_id: sessionA, schema_version: "v1", revision: "1", trace_version: "v4", locators: [], next_sequence: 1, has_more: false,
      items: [{ id: "activity", sequence: 1, purpose: "explore", action_kind: scenario.action, status: scenario.status, started_at: "2026-09-08T12:00:00Z", outcome_code: null, locator_id: null,
        before: { id: null, availability: "missing", reason_code: null }, after: { id: null, availability: "missing", reason_code: null } }],
    },
  }));
  await page.goto(dashboard + "/agent?vision=" + sessionA);
  const screen = page.getByRole("region", { name: "Vision browser screen" });
  const activity = screen.locator(".vision-screen-activity");
  await expect(activity).toContainText(scenario.heading);
  await expect(activity).toContainText(`Step 1: ${scenario.label}`);
  await expect(activity).toContainText(scenario.outcome);
  await expect(screen.getByTestId("vision-click-marker")).toHaveCount(0);
  await expect(screen.getByTestId("vision-click-target")).toHaveCount(0);
});

test("click highlight stays on its before frame and scales on desktop and mobile", async ({ page }) => {
  const state = await fixture(page); state.highlight = true;
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(dashboard + "/agent?vision=" + sessionA);
  const screen = page.getByRole("region", { name: "Vision browser screen" });
  const marker = screen.locator(".vision-screen-content").getByTestId("vision-click-marker");
  await expect(screen.locator(".vision-screen-activity")).toContainText("Step 4: Click “Branch B”");
  await expect(screen.locator(".vision-screen-activity")).toContainText("Performed");
  await screen.getByRole("button", { name: "Show action", exact: true }).click();
  await expect(marker).toBeVisible();
  await expect(screen.getByTestId("vision-click-target")).toBeVisible();
  await expect(screen.locator(".vision-screen-activity")).toContainText("Selected action");
  const checkPosition = async () => {
    const error = await screen.evaluate((node) => {
      const img = node.querySelector("img")!.getBoundingClientRect();
      const point = node.querySelector('[data-testid="vision-click-marker"]')!.getBoundingClientRect();
      const target = node.querySelector('[data-testid="vision-click-target"]')!.getBoundingClientRect();
      const scale = Math.min(img.width / 1280, img.height / 720);
      return {
        x: Math.abs(point.x + point.width / 2 - (img.x + (img.width - 1280 * scale) / 2 + 320 * scale)),
        y: Math.abs(point.y + point.height / 2 - (img.y + (img.height - 720 * scale) / 2 + 240 * scale)),
        targetX: Math.abs(target.x - (img.x + (img.width - 1280 * scale) / 2 + 280 * scale)),
        targetY: Math.abs(target.y - (img.y + (img.height - 720 * scale) / 2 + 220 * scale)),
        targetWidth: Math.abs(target.width - 180 * scale),
        targetHeight: Math.abs(target.height - 48 * scale),
      };
    });
    expect(error.x).toBeLessThan(2); expect(error.y).toBeLessThan(2);
    expect(error.targetX).toBeLessThan(2); expect(error.targetY).toBeLessThan(2);
    expect(error.targetWidth).toBeLessThan(2); expect(error.targetHeight).toBeLessThan(2);
  };
  await checkPosition();
  await page.screenshot({ path: "../../.pytest_cache/agent-highlight-desktop.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(marker).toBeVisible();
  await expect.poll(async () => marker.evaluate(el => el.getBoundingClientRect().width)).toBe(32);
  await checkPosition();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await screen.screenshot({ path: "../../.pytest_cache/agent-highlight-mobile.png" });
  await screen.getByRole("button", { name: "After", exact: true }).click();
  await expect(screen).toContainText("After operation 4");
  await expect(marker).toHaveCount(0);
  await expect(screen.getByTestId("vision-click-target")).toHaveCount(0);
  await screen.getByRole("button", { name: "Return to live" }).click();
  await expect(screen).toContainText("Live browser");
  await expect(marker).toHaveCount(0);
});

test("new click previews once, honors reduced motion and keeps live polling", async ({ page }) => {
  test.setTimeout(40_000);
  const state = await fixture(page); state.highlight = true;
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(dashboard + "/agent?vision=" + sessionA);
  const screen = page.getByRole("region", { name: "Vision browser screen" });
  const marker = screen.locator(".vision-screen-content").getByTestId("vision-click-marker");
  await expect(page.getByRole("button", { name: "View operation 4 click", exact: true })).toBeVisible();
  await expect(marker).toHaveCount(0);
  const calls = state.screenCalls;
  state.extra = 1;
  await expect(marker).toBeVisible({ timeout: 12_000 });
  await expect(screen.getByText("Recent click · operation 5 · recorded frame")).toBeVisible();
  await expect(screen.locator(".vision-screen-activity")).toContainText("Step 5: Click");
  expect(await marker.evaluate(el => getComputedStyle(el).animationName)).toBe("none");
  await expect(marker).toHaveCount(0, { timeout: 4000 });
  await expect(screen.getByText("Live browser · updates every second")).toBeVisible();
  expect(state.screenCalls).toBeGreaterThan(calls);
  await page.waitForTimeout(5500);
  await expect(marker).toHaveCount(0);
});

test("late click frame and session switch cannot put a marker on a different image", async ({ page }) => {
  const state = await fixture(page); state.highlight = true;
  let requested = false, release = () => {};
  await page.route("**/operation-frames/" + sessionA + "-before2", async route => {
    requested = true;
    await new Promise<void>(resolve => { release = resolve; });
    await route.fulfill({ body: clickBefore, contentType: "image/png", headers: { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" } }).catch(() => undefined);
  });
  await page.goto(dashboard + "/agent?vision=" + sessionA);
  const screen = page.getByRole("region", { name: "Vision browser screen" });
  await page.getByRole("button", { name: "View operation 2 click", exact: true }).click();
  await expect.poll(() => requested).toBe(true);
  await expect(screen.getByTestId("vision-click-marker")).toHaveCount(0);
  await page.getByRole("button", { name: "View operation 4 click", exact: true }).click();
  await expect(screen.getByTestId("vision-click-marker")).toBeVisible();
  release();
  await expect(screen).toContainText("Before operation 4");
  await page.getByRole("button", { name: "History", exact: true }).click();
  await page.getByRole("region", { name: "Visual exploration sessions" }).getByRole("button", { name: "View", exact: true }).nth(1).click();
  await expect(page).toHaveURL(new RegExp(sessionB));
  await expect(screen.locator(".vision-screen-content").getByTestId("vision-click-marker")).toHaveCount(0);
  await expect(screen.locator(".vision-last-click")).toContainText("Last confirmed click");
  await expect(screen).toContainText("Live browser");
});

for (const condition of ["rejected", "unknown", "deleted", "mismatch", "denied", "temporary", "aspect"] as const) test("no fabricated click highlight for " + condition, async ({ page }) => {
  const state = await fixture(page); state.highlight = true;
  const headers = { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" };
  await page.route("**/trace*", route => route.fulfill({ headers, json: {
    session_id: sessionA, schema_version: "v1", revision: "1", trace_version: "v4", locators: [], next_sequence: 1, has_more: false,
    items: [{ id: "click-fixture", sequence: 1, purpose: "explore", action_kind: "click", status: ["rejected", "unknown"].includes(condition) ? condition : "completed", started_at: "2026-09-08T12:00:00Z", outcome_code: "observed", locator_id: null,
      before: { id: "fixture-before", availability: condition === "deleted" ? "deleted" : "retained", reason_code: null },
      after: { id: null, availability: "missing", reason_code: "capture_failed" },
      executed_click: { x: 0.5, y: 0.5, viewport_width: 1280, viewport_height: 720, before_frame_id: condition === "mismatch" ? "wrong" : "fixture-before", confirmed_at: "2026-09-08T12:00:01Z" },
    }],
  } }));
  await page.route("**/operation-frames/fixture-before", route => ["denied", "temporary"].includes(condition)
    ? route.fulfill({ status: condition === "denied" ? 403 : 503, headers })
    : route.fulfill({ body: condition === "aspect" ? png : clickBefore, contentType: "image/png", headers }));
  await page.goto(dashboard + "/agent?vision=" + sessionA);
  await page.getByRole("button", { name: "View operation 1 click" }).click();
  const screen = page.getByRole("region", { name: "Vision browser screen" });
  if (condition === "deleted") await expect(screen).toContainText("This frame was deleted.");
  else if (condition === "denied") await expect(screen).toContainText("Screen unavailable or access revoked.");
  else if (condition === "temporary") await expect(screen).toContainText("Saved screen unavailable.");
  else await expect(screen.getByRole("img")).toBeVisible();
  await expect(screen.getByTestId("vision-click-marker")).toHaveCount(0);
  await expect(screen.getByTestId("vision-click-target")).toHaveCount(0);
});

test("nonadmin reads policy and safe failures while partial trace and draft failure stay visible", async ({ page }) => {
  const state = await fixture(page); state.exploration = "unavailable"; state.completionReason = "provider_rate_limited";
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const settings = await openSettings(page);
  await expect(settings).toContainText("Provider: Hugging Face");
  await expect(settings.getByRole("combobox")).toHaveCount(0);
  await expect(settings.getByRole("button", { name: "Save vision settings" })).toHaveCount(0);
  const result = page.locator('[aria-label="Vision result"]');
  await expect(result).toContainText("quota or request rate limit");
  await expect(result).toContainText("Draft generation failed");
  await expect(page.getByRole("region", { name: "Operation trace", exact: true })).toContainText("Open page");
  expect(state.writes).toHaveLength(0);
});

const taskAssessment = (overrides: Record<string, unknown> = {}) => ({
  schema_version: "v1", status: "achieved", summary: "The cart contains the product the task asked for.",
  checks: [
    { expectation: "Cart shows one item", status: "met", evidence: "Cart badge reads 1 after Add to cart." },
    { expectation: "Order total is visible", status: "not_checked", evidence: "The agent did not open the cart page." },
  ],
  source: "agent", stop_reason: "agent_done", facts: { actions_completed: 5, actions_failed: 1, actions_blocked_or_skipped: 2 }, advisory: true, ...overrides,
});

test("a completed agent session shows its advisory task assessment instead of a failure", async ({ page }) => {
  const state = await fixture(page);
  state.exploration = "completed"; state.completionReason = "agent_done"; state.taskAssessment = taskAssessment();
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const panel = page.getByRole("region", { name: "Task assessment", exact: true });
  await expect(panel).toBeVisible();
  await expect(panel.getByText("Task achieved", { exact: true })).toBeVisible();
  await expect(panel).toContainText("The cart contains the product the task asked for.");
  await expect(panel.getByRole("list", { name: "Task checks" }).getByRole("listitem")).toHaveCount(2);
  await expect(panel).toContainText("Cart shows one item");
  await expect(panel).toContainText("Not checked");
  await expect(panel).toContainText("Cart badge reads 1 after Add to cart.");
  await expect(panel).toContainText("5 actions completed, 1 failed or rejected, 2 blocked or skipped");
  await expect(panel).toContainText("Reported by the agent");
  await expect(panel).toContainText("Advisory assessment by the agent. It is not a test verdict; a deterministic test run decides pass/fail.");
  const detail = page.getByLabel("Saved Vision session");
  await expect(detail).not.toContainText("The agent finished its exploration goal");
  await expect(detail).not.toContainText("Exploration stopped");
  await expect(detail).toContainText("Exploration complete");
  const box = await panel.boundingBox();
  expect(box!.x + box!.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: test.info().outputPath("task-assessment-achieved.png"), fullPage: false });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(panel).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await panel.screenshot({ path: test.info().outputPath("task-assessment-achieved-390.png") });
  expect(state.writes).toHaveLength(0);
});

test("a not_achieved assessment, a step-limit assessment and the session list use the assessment labels", async ({ page }) => {
  const state = await fixture(page);
  state.exploration = "completed"; state.completionReason = "agent_step_limit";
  state.taskAssessment = taskAssessment({ status: "not_achieved", source: "controller", stop_reason: "agent_done", summary: "The Add to cart button did nothing." });
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const panel = page.getByRole("region", { name: "Task assessment", exact: true });
  await expect(panel.getByText("Task not achieved (page finding)", { exact: true })).toBeVisible();
  await expect(panel).toContainText("Reported by the platform");
  await page.getByText("Session history", { exact: true }).click();
  await expect(page.getByLabel("Visual exploration sessions")).toContainText("Task not achieved (page finding)");
  state.taskAssessment = taskAssessment({ status: "inconclusive", stop_reason: "agent_step_limit", summary: "Ran out of budget." });
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(page.getByRole("region", { name: "Task assessment", exact: true })).toContainText("The model call budget ran out");
  await expect(page.getByRole("region", { name: "Task assessment", exact: true }).getByText("Inconclusive", { exact: true })).toBeVisible();
});

test("an unavailable session without an assessment still shows its failure message", async ({ page }) => {
  const state = await fixture(page);
  state.exploration = "unavailable"; state.completionReason = "provider_timeout";
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const summary = page.getByRole("region", { name: "Exploration summary", exact: true });
  await expect(summary).toContainText("The Vision provider did not respond within the allowed time");
  await expect(page.getByRole("region", { name: "Task assessment", exact: true })).toHaveCount(0);
});

test("the owned test target flag is loaded, saved with the project policy and defaults to off", async ({ page }) => {
  const state = await fixture(page);
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await page.getByText("Project settings", { exact: true }).click();
  const owned = page.getByRole("checkbox", { name: "This is a test environment I own (dev/staging)" });
  await expect(owned).toBeVisible();
  await expect(owned).not.toBeChecked();
  await expect(page.getByText("Leave off for public or production sites.")).toBeVisible();
  await owned.click();
  await page.getByRole("button", { name: "Save project policy", exact: true }).click();
  await expect.poll(() => state.policyWrites.length).toBe(1);
  expect(state.policyWrites[0]).toMatchObject({ vision_owned_test_target: true });
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await page.getByText("Project settings", { exact: true }).click();
  await expect(page.getByRole("checkbox", { name: "This is a test environment I own (dev/staging)" })).toBeChecked();
});

// ADR-047 test drafts: fake API only; the dashboard never decides eligibility, redaction or approval itself.
const typedValue = "Zx9!hunter2-sample";
const consistencyReport = (overrides: Record<string, unknown> = {}): AgentTaskConsistency => ({
  schema_version: "v1", session_id: sessionA, group_sessions: 5, assessed_sessions: 5,
  status_counts: { achieved: 5, blocked: 0, inconclusive: 0, not_achieved: 0 }, modal_status: "achieved", modal_count: 5, agreement_rate: 1,
  source_status: "achieved", source_is_modal: true, threshold: 0.9, small_sample: false, eligible: true, reasons: [], advisory: true,
  notice: "Agreement counts how often sessions repeated the same status. It reduces random noise only.", ...overrides,
});
type DraftApi = { consistency: AgentTaskConsistency; inputs: { status: number; json: unknown } | null; typeSteps: number; answer: { status: number; json: unknown }; posts: { url: string; body: unknown; key: string | undefined; csrf: boolean }[]; inputRequests: string[]; consoleText: string[] };
async function agentDraftApi(page: Page, overrides: Partial<DraftApi> = {}) {
  const state = await fixture(page);
  state.exploration = "completed"; state.completionReason = "agent_done"; state.taskAssessment = taskAssessment();
  const api: DraftApi = { consistency: consistencyReport(), inputs: null, typeSteps: 2, answer: { status: 201, json: { request_id: "req-1", draft_id: "draft-1", correlation_id: "corr-1", state: "pending_review", title: "Agent task test", source_hash: "a".repeat(64), contains_test_values: true, owned_test_target: true, created: true } }, posts: [], inputRequests: [], consoleText: [], ...overrides };
  page.on("console", (message) => { api.consoleText.push(message.text()); });
  const names = ["Username", "Search"]; const lengths = [typedValue.length, 5];
  // `step_index` repeats on purpose: one agent step typed twice (the API's own shape).
  const inputsAnswer = () => api.inputs ?? { status: 200, json: { owned_test_target: true, has_type_steps: api.typeSteps > 0, type_steps: Array.from({ length: api.typeSteps }, (_, n) => ({ step_index: 1, locator_name: names[n], text_chars: lengths[n] })) } };
  const headers = { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" };
  await page.route("**/api/v1/vision/explorations/*/consistency", (route) => route.request().method() === "GET" ? route.fulfill({ headers, json: api.consistency }) : route.fallback());
  await page.route("**/api/v1/vision/explorations/*/test-draft/inputs", (route) => { api.inputRequests.push(route.request().method()); return route.fulfill({ headers, status: inputsAnswer().status, json: inputsAnswer().json }); });
  await page.route("**/api/v1/vision/explorations/*/test-draft", (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    api.posts.push({ url: route.request().url(), body: route.request().postDataJSON(), key: route.request().headers()["idempotency-key"], csrf: "x-csrf-token" in route.request().headers() });
    return route.fulfill({ headers, status: api.answer.status, json: api.answer.json });
  });
  return { state, api };
}
const draftPanel = (page: Page) => page.getByRole("region", { name: "Test draft", exact: true });
const holdsNothing = (page: Page) => page.evaluate((value) => ![JSON.stringify({ ...localStorage }), JSON.stringify({ ...sessionStorage }), location.href, document.cookie].some((text) => text.includes(value)), typedValue);

test("an eligible agent session shows the agreement report, asks for each typed value in order and clears them when sent", async ({ page }) => {
  const { state, api } = await agentDraftApi(page);
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const panel = draftPanel(page);
  const report = panel.getByRole("list", { name: "Consistency report" });
  await expect(report).toContainText("5 of 5 sessions of this task have an assessment.");
  await expect(report).toContainText("Results: achieved 5.");
  await expect(report).toContainText("Agreement: 100% reported achieved (the required agreement is 90%).");
  await expect(panel).toContainText("It reduces random noise only.");
  await expect(panel.getByRole("button", { name: /run|execute|approve/i })).toHaveCount(0);
  await panel.getByRole("button", { name: "Create test draft", exact: true }).click();
  const form = panel.getByRole("form", { name: "Test draft values" });
  const first = form.getByLabel("Step 1: Type into field “Username”");
  const second = form.getByLabel("Step 2: Type into field “Search”");
  await expect(first).toBeVisible();
  expect(api.inputRequests).toEqual(["GET"]);
  for (const field of [first, second]) {
    await expect(field).toHaveAttribute("autocomplete", "off");
    await expect(field).not.toHaveAttribute("name", /.+/);
  }
  await expect(form).toHaveAttribute("autocomplete", "off");
  const submit = form.getByRole("button", { name: "Create draft for review", exact: true });
  await expect(submit).toBeDisabled();
  await first.fill(typedValue);
  await expect(form).toContainText(`Needs exactly ${typedValue.length} characters · ${typedValue.length} typed`);
  await expect(form).toContainText("Needs exactly 5 characters · 0 typed");
  await expect(submit).toBeDisabled();
  await second.fill("query");
  await expect(submit).toBeEnabled();
  await page.screenshot({ path: test.info().outputPath("agent-draft-form.png"), fullPage: false });
  await submit.click();
  await expect(panel.getByRole("link", { name: "Open the draft for review" })).toHaveAttribute("href", "/agent?draft=draft-1");
  await expect(panel).toContainText("Draft created. It waits for review by someone other than you.");
  await expect(panel).toContainText("The reviewer sees them in its source");
  expect(api.posts).toHaveLength(1);
  expect(api.posts[0].body).toEqual({ values: [typedValue, "query"] });
  expect(api.posts[0].key).toHaveLength(36);
  expect(api.posts[0].csrf).toBe(true);
  expect(api.posts[0].url.includes(typedValue) || api.posts[0].url.includes(encodeURIComponent(typedValue))).toBe(false);
  await expect(form).toHaveCount(0);
  expect(await page.locator("body").innerHTML()).not.toContain(typedValue);
  expect(await page.locator("input").evaluateAll((inputs) => inputs.map((input) => (input as HTMLInputElement).value))).not.toContain(typedValue);
  expect(await holdsNothing(page)).toBe(true);
  expect(api.consoleText.some((text) => text.includes(typedValue))).toBe(false);
  expect(state.writes).toHaveLength(0);
});

test("an inconsistent or non-modal session shows why and offers no draft", async ({ page }) => {
  const { api } = await agentDraftApi(page, { consistency: consistencyReport({ eligible: false, reasons: ["assessment_inconsistent", "source_not_modal"], assessed_sessions: 5, status_counts: { achieved: 3, not_achieved: 2, blocked: 0, inconclusive: 0 }, agreement_rate: 0.6, source_status: "not_achieved", source_is_modal: false }) });
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const panel = draftPanel(page);
  await expect(panel).toContainText("A test draft cannot be created from this session yet.");
  await expect(panel).toContainText("Results: achieved 3 · not achieved 2.");
  await expect(panel).toContainText("Agreement: 60% reported achieved (the required agreement is 90%).");
  await expect(panel).toContainText("do not agree often enough");
  await expect(panel).toContainText("differs from what most sessions");
  await expect(panel.getByRole("button", { name: "Create test draft" })).toHaveCount(0);
  expect(api.posts).toHaveLength(0);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(panel).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await panel.screenshot({ path: test.info().outputPath("agent-draft-not-eligible-390.png") });
});

test("a failed agreement report, or one the client cannot read, leaves the session usable without a draft button", async ({ page }) => {
  const { api } = await agentDraftApi(page);
  await page.route("**/api/v1/vision/explorations/*/consistency", (route) => route.fulfill({ status: 404, json: { detail: "Visual exploration not found." } }));
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(draftPanel(page)).toContainText("Visual exploration not found.");
  await expect(draftPanel(page).getByRole("button", { name: "Create test draft" })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Task assessment", exact: true })).toBeVisible();
  expect(api.posts).toHaveLength(0);
});

test("a session with no type step needs no values and sends an empty list", async ({ page }) => {
  const { api } = await agentDraftApi(page, { typeSteps: 0, inputs: { status: 200, json: { owned_test_target: false, has_type_steps: false, type_steps: [] } }, answer: { status: 200, json: { request_id: "req-1", draft_id: "draft-1", correlation_id: "corr-1", state: "pending_review", title: "Agent task test", source_hash: "a".repeat(64), contains_test_values: false, owned_test_target: false, created: false } } });
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const panel = draftPanel(page);
  await panel.getByRole("button", { name: "Create test draft", exact: true }).click();
  await expect(panel).toContainText("This session types no values.");
  await expect(panel.getByRole("textbox")).toHaveCount(0);
  await panel.getByRole("button", { name: "Create draft for review", exact: true }).click();
  await expect(panel).toContainText("A draft for this session already exists; no new one was made.");
  await expect(panel).not.toContainText("It contains the test values");
  expect(api.posts.map((post) => post.body)).toEqual([{ values: [] }]);
});

const inputsRefusals = [
  [{ status: 200, json: { owned_test_target: false, has_type_steps: true, type_steps: [] } }, "not declared as a test environment you own"],
  [{ status: 200, json: { owned_test_target: true, has_type_steps: true, type_steps: [{ step_index: 1, locator_name: "Username" }] } }, "could not be read"],
  [{ status: 409, json: { detail: { code: "evidence_expired" } } }, "has expired or is incomplete"],
  [{ status: 409, json: { detail: { code: "session_not_completed" } } }, "has not finished"],
  [{ status: 404, json: { detail: "Visual exploration not found." } }, "Visual exploration not found."],
  [{ status: 500, json: { detail: "boom" } }, "boom"],
] as const;
for (const [inputs, text] of inputsRefusals) {
  test(`when the expected lengths are not usable (${inputs.status}, ${text}) the form does not open and nothing is guessed`, async ({ page }) => {
    const { api } = await agentDraftApi(page, { inputs });
    await page.goto(`${dashboard}/agent?vision=${sessionA}`);
    const panel = draftPanel(page);
    await panel.getByRole("button", { name: "Create test draft", exact: true }).click();
    await expect(panel.getByRole("alert")).toContainText(text);
    await expect(panel.getByRole("form", { name: "Test draft values" })).toHaveCount(0);
    await expect(panel.getByRole("textbox")).toHaveCount(0);
    await expect(panel.getByRole("button", { name: "Create test draft", exact: true })).toBeEnabled();
    expect(api.inputRequests).toEqual(["GET"]);
    expect(api.posts).toHaveLength(0);
  });
}

for (const [status, code, text] of [
  [409, "assessment_inconsistent", "do not agree enough"],
  [422, "input_value_mismatch", "length differs"],
  [409, "input_value_not_allowed", "test environment you own"],
  [409, "credentials_in_source", "cannot be revised with a model"],
  [422, "input_value_missing", "A value is missing"],
  [409, "locator_unavailable", "no verified target"],
] as const) {
  test(`the draft form explains ${code} and keeps no typed value`, async ({ page }) => {
    const { api } = await agentDraftApi(page, { answer: { status, json: { detail: { code, step_index: 1, consistency: { eligible: false } } } } });
    await page.goto(`${dashboard}/agent?vision=${sessionA}`);
    const panel = draftPanel(page);
    await panel.getByRole("button", { name: "Create test draft", exact: true }).click();
    const form = panel.getByRole("form", { name: "Test draft values" });
    await form.getByLabel("Step 1: Type into field “Username”").fill(typedValue);
    await form.getByLabel("Step 2: Type into field “Search”").fill("query");
    await form.getByRole("button", { name: "Create draft for review", exact: true }).click();
    await expect(panel.getByRole("alert")).toContainText(text);
    await expect(panel.getByRole("alert")).not.toContainText(typedValue);
    await expect(form.getByLabel("Step 1: Type into field “Username”")).toHaveValue("");
    await expect(form.getByLabel("Step 2: Type into field “Search”")).toHaveValue("");
    await expect(form.getByRole("button", { name: "Create draft for review", exact: true })).toBeDisabled();
    expect(api.posts).toHaveLength(1);
    expect(await holdsNothing(page)).toBe(true);
    expect(api.consoleText.some((line) => line.includes(typedValue))).toBe(false);
    expect(await page.locator("body").innerHTML()).not.toContain(typedValue);
  });
}

const reviewSource = `import { test, expect } from '@playwright/test';\ntest('Agent task', async ({ page }) => {\n  await page.getByRole('textbox', { name: 'Username' }).fill('${typedValue}');\n});\n`;
const agentDraft = (containsValues: boolean) => ({ id: "fixture-draft", planning_request_id: "fixture-request", correlation_id: "fixture", state: "pending_review", title: "Agent task test from session", playwright_test_source: containsValues ? reviewSource : "test('plain', async () => {});", source_hash: "b".repeat(64), assumptions: ["Steps replay the recorded agent session in order."], stop_conditions: ["The task assessment is advisory; only the run after approval gives a verdict.", "1 candidate(s) were left out: the source policy refuses their text."],
  provenance: { provider: "deterministic", model: "agent-task-renderer", agent_trace_source: { session_id: sessionA, trace_hash: "c".repeat(64) }, contains_test_values: containsValues, owned_test_target: containsValues, requested_by: "requester@fixture.test", consistency: { schema_version: "v1", assessed_sessions: 5, group_sessions: 6, agreement_rate: 1, modal_status: "achieved", threshold: 0.9, small_sample: false } }, linked_test_case_id: null, linked_run_id: null });
async function reviewApi(page: Page, containsValues: boolean, decision: { status: number; json: unknown } | null = null) {
  const state = await fixture(page);
  state.exploration = "completed"; state.taskAssessment = taskAssessment();
  const headers = { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" };
  const draft = agentDraft(containsValues); const decisions: unknown[] = [];
  await page.route("**/test-generations/drafts/fixture-draft", (route) => route.fulfill({ headers, json: draft }));
  await page.route("**/test-generations/requests/fixture-request", (route) => route.fulfill({ headers, json: { id: "fixture-request", project_id: project, state: "completed", redacted_request: "Deterministic draft rendered from a completed agent-loop session trace.", target_url: "https://fixture.test", correlation_id: "fixture", request_hash: "a".repeat(64), failure_reason: null, draft_id: "fixture-draft" } }));
  await page.route("**/test-generations/drafts/fixture-draft/decision", (route) => { decisions.push(route.request().postDataJSON()); return route.fulfill({ headers, status: decision?.status ?? 200, json: decision?.json ?? { ...draft, state: "approved" } }); });
  return { decisions, draft };
}

test("the draft review screen shows the source with its typed values, the advisory assessment, agreement and origin, and holds approval until the box is ticked", async ({ page }) => {
  const { decisions } = await reviewApi(page, true);
  await page.goto(`${dashboard}/agent?draft=fixture-draft`);
  const draft = page.getByRole("region", { name: "Generated draft" });
  await expect(draft).toContainText("Agent task test from session");
  await expect(draft).toContainText("b".repeat(64));
  await expect(draft.getByLabel("Generated Playwright source")).toContainText(typedValue);
  const review = page.getByRole("region", { name: "Agent session review" });
  await expect(review).toContainText(sessionA);
  await expect(review).toContainText("c".repeat(64));
  await expect(review).toContainText("requester@fixture.test");
  await expect(review).toContainText("The requester cannot approve their own draft.");
  const assessment = review.getByRole("region", { name: "Task assessment", exact: true });
  await expect(assessment).toContainText("Task achieved");
  await expect(assessment).toContainText("Cart shows one item");
  await expect(assessment).toContainText("Cart badge reads 1 after Add to cart.");
  await expect(assessment).toContainText("Advisory assessment by the agent. It is not a test verdict");
  await expect(review.getByRole("group", { name: "Session agreement" })).toContainText("5 of 6 sessions of this task have an assessment.");
  await expect(review.getByRole("group", { name: "Session agreement" })).toContainText("Agreement: 100% reported achieved");
  await expect(review.getByRole("group", { name: "Test values" })).toContainText("entered by requester@fixture.test when the draft was requested");
  await expect(review).toContainText("declared a test environment you own");
  await expect(draft).toContainText("1 candidate(s) were left out");
  const approve = page.getByRole("button", { name: "Approve and dispatch once" });
  const ack = page.getByRole("checkbox", { name: "These typed values belong to disposable test accounts that can be reset or deleted." });
  await expect(ack).not.toBeChecked();
  await expect(approve).toBeDisabled();
  await expect(draft.getByRole("button", { name: /run|dispatch/i })).toHaveCount(1);
  await page.screenshot({ path: test.info().outputPath("agent-draft-review.png"), fullPage: true });
  await ack.click();
  await expect(approve).toBeEnabled();
  await approve.click();
  await expect(page.getByRole("dialog")).toContainText("The typed test values are used exactly as written in the source.");
  await page.getByRole("dialog").getByRole("button", { name: "Approve and dispatch", exact: true }).click();
  await expect.poll(() => decisions.length).toBe(1);
  expect(decisions[0]).toEqual({ approved: true, reason: null, acknowledge_disposable_credentials: true });
  expect(await holdsNothing(page)).toBe(true);
});

test("rejecting a draft with test values needs no confirmation and sends none", async ({ page }) => {
  const { decisions } = await reviewApi(page, true, { status: 200, json: { ...agentDraft(true), state: "rejected" } });
  await page.goto(`${dashboard}/agent?draft=fixture-draft`);
  await page.getByRole("button", { name: "Reject draft" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Reject draft", exact: true }).click();
  await expect.poll(() => decisions.length).toBe(1);
  expect(decisions[0]).toEqual({ approved: false, reason: null });
});

test("a draft without test values has no confirmation box and approves without the field", async ({ page }) => {
  const { decisions } = await reviewApi(page, false);
  await page.goto(`${dashboard}/agent?draft=fixture-draft`);
  await expect(page.getByRole("region", { name: "Agent session review" })).toContainText("This draft types no values.");
  await expect(page.getByRole("checkbox", { name: /disposable test accounts/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Approve and dispatch once" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Approve and dispatch", exact: true }).click();
  await expect.poll(() => decisions.length).toBe(1);
  expect(decisions[0]).toEqual({ approved: true, reason: null });
});

for (const [status, detail, text] of [
  [409, "reviewer_must_differ_from_requester", "someone else must review it"],
  [409, "disposable_credentials_ack_required", "disposable test accounts before approving"],
  [409, "owned_test_target_disabled", "no longer declared"],
  [404, "Generated draft not found.", "do not have permission to review it"],
] as const) {
  test(`the review screen explains a refused approval: ${detail}`, async ({ page }) => {
    const { decisions } = await reviewApi(page, true, { status, json: { detail } });
    await page.goto(`${dashboard}/agent?draft=fixture-draft`);
    await page.getByRole("checkbox", { name: /disposable test accounts/ }).click();
    await page.getByRole("button", { name: "Approve and dispatch once" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Approve and dispatch", exact: true }).click();
    await expect(page.getByRole("alert").filter({ hasText: text })).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Approve and dispatch once" })).toBeEnabled();
    expect(decisions).toHaveLength(1);
  });
}

test("the review screen stays readable at phone width", async ({ page }) => {
  await reviewApi(page, true);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${dashboard}/agent?draft=fixture-draft`);
  const review = page.getByRole("region", { name: "Agent session review" });
  await expect(review).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await review.screenshot({ path: test.info().outputPath("agent-draft-review-390.png") });
});

// ---- Session Log tab (plan log-tab, phase 5): the `/logs` route is faked; every other route comes from `fixture`. ----
const logCors = { "access-control-allow-origin": dashboard!, "access-control-allow-credentials": "true" };
const logLine = (n: number, over: Partial<LogLine> = {}): LogLine => ({ id: `line-${n}`, timestamp: `2026-09-08T12:00:${String(n).padStart(2, "0")}.000Z`, level: "info", service: "control-plane", event: `vision.step_${n}`, message: `Log message ${n}`, fields: {}, ...over });
const logPage = (items: LogLine[], over: Partial<LogPage> = {}): LogPage => ({ session_id: sessionA, items, returned: items.length, truncated: false, window: { from: "2026-09-08T11:59:30.000Z", to: "2026-09-08T12:02:00.000Z" }, retention_hours: 720, retention_exceeded: false, ...over });
const mixedLines = [logLine(1), logLine(2, { level: "warning", service: "worker", event: "vision.retry", message: "Retrying the step", fields: { attempt: 2, reason: "timeout" } }),
  logLine(3, { level: "error", service: "worker", event: "vision.operation.failure_stage", message: "The step failed" }), logLine(4, { level: "debug", message: "Quiet detail" }), logLine(5)];
type LogReply = { status?: number; json: unknown };
async function logApi(page: Page, reply: (url: URL, count: number) => LogReply | Promise<LogReply>) {
  const requests: URL[] = [];
  await page.route("**/api/v1/vision/explorations/*/logs*", async (route) => {
    const url = new URL(route.request().url()); requests.push(url);
    const { status = 200, json } = await reply(url, requests.length);
    await route.fulfill({ status, json, headers: logCors });
  });
  return requests;
}
const logPanel = (page: Page) => page.getByTestId("session-log");
const technicalDetails = (page: Page) => page.locator("summary").filter({ hasText: /^Technical details$/ });
async function openLogTab(page: Page, id = sessionA) {
  await page.goto(`${dashboard}/agent?vision=${id}`);
  await technicalDetails(page).click();
  await page.getByRole("tab", { name: "Log", exact: true }).click();
}
/** Stops the page clock a second ahead so the laps below are exact (the app's own timers are the clock's too). */
async function freezeClock(page: Page) { await page.clock.pauseAt(new Date(await page.evaluate(() => Date.now()) + 1000)); }
/** Lets a response that arrived after the last clock step be handled (the clock does not move real time). */
const settle = (page: Page) => page.waitForTimeout(400);
async function lap(page: Page, requests: URL[], ms = 15_000) {
  const before = requests.length;
  await page.clock.runFor(ms);
  await expect.poll(() => requests.length).toBe(before + 1);
  await settle(page);
}
const setVisibility = (page: Page, value: "hidden" | "visible") => page.evaluate((state) => { Object.defineProperty(document, "visibilityState", { value: state, configurable: true }); document.dispatchEvent(new Event("visibilitychange")); }, value);

test("Log tab: Progress stays the default tab, the Log tab opens by keyboard, a legacy session has neither tab nor link", async ({ page }) => {
  await fixture(page);
  await logApi(page, () => ({ json: logPage(mixedLines) }));
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(page.getByRole("link", { name: "View session log", exact: true })).toBeVisible();
  await technicalDetails(page).click();
  await expect(page.getByRole("tablist", { name: "Technical detail views" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Progress", exact: true })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("region", { name: "Advisory session progress" })).toBeVisible();
  await page.getByRole("tab", { name: "Progress", exact: true }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: "Log", exact: true })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("region", { name: "Advisory session progress" })).toBeHidden();
  await expect(logPanel(page)).toContainText("Log message 1");
  await expect(page.getByRole("region", { name: "Session log lines" })).toHaveAttribute("tabindex", "0");
  const legacy = await page.context().newPage();
  await fixture(legacy, true);
  await legacy.goto(`${dashboard}/agent?vision=${sessionA}`);
  await technicalDetails(legacy).click();
  await expect(legacy.getByLabel("Saved Vision session").getByText("Correlation:")).toBeVisible();
  await expect(legacy.getByRole("tab", { name: "Log", exact: true })).toHaveCount(0);
  await expect(legacy.getByRole("tablist", { name: "Technical detail views" })).toHaveCount(0);
  await expect(legacy.getByRole("link", { name: "View session log" })).toHaveCount(0);
});

test("Log tab: no request until the tab is selected, even with Technical details open; the first request asks for the newest 1000 lines", async ({ page }) => {
  await fixture(page);
  const requests = await logApi(page, () => ({ json: logPage(mixedLines) }));
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await technicalDetails(page).click();
  await expect(page.getByRole("region", { name: "Advisory session progress" })).toBeVisible();
  await page.waitForTimeout(1500);
  expect(requests).toHaveLength(0);
  await page.getByRole("tab", { name: "Log", exact: true }).click();
  await expect.poll(() => requests.length).toBe(1);
  expect(requests[0].pathname).toBe(`/api/v1/vision/explorations/${sessionA}/logs`);
  expect(requests[0].searchParams.get("limit")).toBe("1000");
  expect(requests[0].searchParams.has("after")).toBe(false);
  expect(requests[0].searchParams.has("min_level")).toBe(false);
  await expect(logPanel(page).getByText("Showing 5 of 5 loaded lines")).toBeVisible();
});

test("Log tab: a running session reloads at most every 15 s (5 requests in 60 s with the first), asks after the last line and not earlier", async ({ page }) => {
  test.setTimeout(90_000);
  await page.clock.install({ time: new Date("2026-09-08T12:00:00Z") });
  await fixture(page);
  const requests = await logApi(page, () => ({ json: logPage(mixedLines) }));
  await openLogTab(page);
  await expect(logPanel(page)).toContainText("Log message 1");
  await freezeClock(page);
  await page.clock.runFor(13_000);
  await settle(page);
  expect(requests).toHaveLength(1);
  await lap(page, requests, 3_000);
  for (let n = 0; n < 3; n++) await lap(page, requests);
  expect(requests).toHaveLength(5);
  expect(requests[1].searchParams.get("after")).toBe("2026-09-08T12:00:05.000Z");
  await page.clock.runFor(10_000);
  await settle(page);
  expect(requests).toHaveLength(5);
});

test("Log tab: nothing is requested while the page is hidden, it catches up on return, and leaving the tab stops it", async ({ page }) => {
  test.setTimeout(90_000);
  await page.clock.install({ time: new Date("2026-09-08T12:00:00Z") });
  await fixture(page);
  const requests = await logApi(page, () => ({ json: logPage(mixedLines) }));
  await openLogTab(page);
  await expect(logPanel(page)).toContainText("Log message 1");
  await freezeClock(page);
  await setVisibility(page, "hidden");
  await page.clock.runFor(60_000);
  await settle(page);
  expect(requests).toHaveLength(1);
  await setVisibility(page, "visible");
  await page.clock.runFor(100);
  await expect.poll(() => requests.length).toBe(2);
  await settle(page);
  await page.getByRole("tab", { name: "Progress", exact: true }).click();
  await page.clock.runFor(60_000);
  await settle(page);
  expect(requests).toHaveLength(2);
  await page.getByRole("tab", { name: "Log", exact: true }).click();
  await page.clock.runFor(100);
  await expect.poll(() => requests.length).toBe(3);
  expect(requests[2].searchParams.has("after")).toBe(false);
});

test("Log tab: closing Technical details pauses the log while the tab stays selected, reopening catches up", async ({ page }) => {
  test.setTimeout(90_000);
  await page.clock.install({ time: new Date("2026-09-08T12:00:00Z") });
  await fixture(page);
  const requests = await logApi(page, () => ({ json: logPage(mixedLines) }));
  await openLogTab(page);
  await expect(logPanel(page)).toContainText("Log message 1");
  await freezeClock(page);
  await technicalDetails(page).click();
  await page.clock.runFor(60_000);
  await settle(page);
  expect(requests).toHaveLength(1);
  await technicalDetails(page).click();
  await page.clock.runFor(100);
  await expect.poll(() => requests.length).toBe(2);
});

test("Log tab: shows loading, and a slow response is never overlapped by another request", async ({ page }) => {
  test.setTimeout(90_000);
  await page.clock.install({ time: new Date("2026-09-08T12:00:00Z") });
  await fixture(page);
  let release!: () => void;
  const gate = new Promise<void>((resolve) => { release = resolve; });
  const requests = await logApi(page, async () => { await gate; return { json: logPage(mixedLines) }; });
  await openLogTab(page);
  await expect(logPanel(page).getByText("Loading log lines…")).toBeVisible();
  await expect.poll(() => requests.length).toBe(1);
  await freezeClock(page);
  await page.clock.runFor(60_000);
  await settle(page);
  expect(requests).toHaveLength(1);
  release();
  await expect(logPanel(page)).toContainText("Log message 1");
  await expect(logPanel(page).getByText("Loading log lines…")).toHaveCount(0);
  // The answer came after the gap was over, so the next load is due at once (starts are still 15 s or more apart), then the gap applies again.
  await page.clock.runFor(100);
  await expect.poll(() => requests.length).toBe(2);
  await settle(page);
  await page.clock.runFor(10_000);
  await settle(page);
  expect(requests).toHaveLength(2);
  await lap(page, requests, 6_000);
});

test("Log tab: one last load about 8 s after the session ends, then no more", async ({ page }) => {
  test.setTimeout(120_000);
  await page.clock.install({ time: new Date("2026-09-08T12:00:00Z") });
  const state = await fixture(page);
  const requests = await logApi(page, () => ({ json: logPage(mixedLines) }));
  await openLogTab(page);
  await expect(logPanel(page)).toContainText("Log message 1");
  await freezeClock(page);
  state.exploration = "completed";
  const stopped = page.getByRole("region", { name: "Vision browser screen" }).getByText("Session stopped · last saved screen");
  for (let step = 0; step < 8 && !(await stopped.isVisible()); step++) { await page.clock.runFor(5_000); await settle(page); }
  await expect(stopped).toBeVisible();
  const before = requests.length;
  await page.clock.runFor(7_000);
  await settle(page);
  expect(requests).toHaveLength(before);
  await page.clock.runFor(2_000);
  await expect.poll(() => requests.length).toBe(before + 1);
  await settle(page);
  await page.clock.runFor(60_000);
  await settle(page);
  expect(requests).toHaveLength(before + 1);
});

test("Log tab: level, service and search filters narrow the loaded lines and Clear filters restores them", async ({ page }) => {
  await fixture(page);
  await logApi(page, () => ({ json: logPage(mixedLines) }));
  await openLogTab(page);
  const panel = logPanel(page);
  await expect(panel.getByText("Showing 5 of 5 loaded lines")).toBeVisible();
  await expect(panel.getByRole("button", { name: "Clear filters" })).toHaveCount(0);
  await panel.getByRole("combobox", { name: "Minimum level" }).selectOption({ label: "Warnings and errors" });
  await expect(panel.getByText("Showing 2 of 5 loaded lines")).toBeVisible();
  await panel.getByRole("combobox", { name: "Minimum level" }).selectOption({ label: "Errors only" });
  await expect(panel.getByText("Showing 1 of 5 loaded lines")).toBeVisible();
  await expect(panel.getByRole("listitem")).toContainText("The step failed");
  await panel.getByRole("combobox", { name: "Minimum level" }).selectOption({ label: "All levels" });
  await panel.getByRole("combobox", { name: "Service" }).selectOption("worker");
  await expect(panel.getByText("Showing 2 of 5 loaded lines")).toBeVisible();
  await panel.getByRole("searchbox", { name: "Search log lines" }).fill("TIMEOUT");
  await expect(panel.getByText("Showing 1 of 5 loaded lines")).toBeVisible();
  await expect(panel.getByRole("listitem")).toContainText("Retrying the step");
  await expect(panel.getByRole("listitem")).toContainText("warn");
  await panel.getByRole("searchbox", { name: "Search log lines" }).fill("zzz-nothing");
  await expect(panel.getByText("No log line matches the current filters.")).toBeVisible();
  await panel.getByRole("button", { name: "Clear filters" }).click();
  await expect(panel.getByText("Showing 5 of 5 loaded lines")).toBeVisible();
  await expect(panel.getByRole("button", { name: "Clear filters" })).toHaveCount(0);
  const fields = panel.locator("summary").filter({ hasText: /^Fields$/ });
  await expect(fields).toHaveCount(1);
  await fields.click();
  await expect(panel.getByLabel("Log line fields")).toContainText('"attempt": 2');
});

for (const scenario of [
  { name: "still arriving", exploration: "running", page: logPage([]), text: "No log lines yet. Logs arrive a few seconds after the events they describe." },
  { name: "nothing stored", exploration: "completed", page: logPage([]), text: "No log lines were stored for this session." },
  { name: "older than the retention", exploration: "completed", page: logPage([], { retention_exceeded: true }), text: "Logs are kept for 30 days, and this session is older than that." },
]) test(`Log tab: empty list, ${scenario.name}`, async ({ page }) => {
  const state = await fixture(page);
  state.exploration = scenario.exploration;
  await logApi(page, () => ({ json: scenario.page }));
  await openLogTab(page);
  await expect(logPanel(page).getByText(scenario.text)).toBeVisible();
  await expect(logPanel(page).getByText("Showing 0 of 0 loaded lines")).toBeVisible();
  await expect(logPanel(page).getByRole("button", { name: "Copy NDJSON" })).toBeDisabled();
});

test("Log tab: a 503 says the log store is unavailable without touching the session, and Retry loads the lines", async ({ page }) => {
  await fixture(page);
  let down = true;
  const requests = await logApi(page, () => down ? { status: 503, json: { detail: { code: "log_store_unavailable" } } } : { json: logPage(mixedLines) });
  await openLogTab(page);
  const alert = logPanel(page).getByRole("alert");
  await expect(alert).toContainText("The log store is unavailable. The session itself is not affected.");
  await expect(page.getByRole("link", { name: "View exploration report" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Progress", exact: true })).toBeEnabled();
  down = false;
  await alert.getByRole("button", { name: "Retry" }).click();
  await expect(logPanel(page)).toContainText("Log message 1");
  await expect(logPanel(page).getByRole("alert")).toHaveCount(0);
  expect(requests).toHaveLength(2);
});

test("Log tab: losing access clears the lines already shown, says so and stops asking", async ({ page }) => {
  test.setTimeout(90_000);
  await page.clock.install({ time: new Date("2026-09-08T12:00:00Z") });
  await fixture(page);
  const requests = await logApi(page, (_url, count) => count === 1 ? { json: logPage(mixedLines) } : { status: 404, json: { detail: "Visual exploration not found." } });
  await openLogTab(page);
  await expect(logPanel(page)).toContainText("Log message 1");
  await freezeClock(page);
  await lap(page, requests);
  await expect(logPanel(page).getByRole("alert")).toContainText("You do not have access to this session's log.");
  await expect(logPanel(page)).not.toContainText("Log message 1");
  await expect(logPanel(page).getByText("Showing 0 of 0 loaded lines")).toBeVisible();
  await expect(logPanel(page).getByRole("button", { name: "Retry" })).toHaveCount(0);
  await page.clock.runFor(60_000);
  await settle(page);
  expect(requests).toHaveLength(2);
});

test("Log tab: a failed refresh keeps the earlier lines with a warning, and the next good load clears it", async ({ page }) => {
  test.setTimeout(90_000);
  await page.clock.install({ time: new Date("2026-09-08T12:00:00Z") });
  await fixture(page);
  const requests = await logApi(page, (_url, count) => count === 2 ? { status: 503, json: { detail: { code: "log_store_unavailable" } } } : { json: logPage(count === 1 ? mixedLines : [logLine(6)]) });
  await openLogTab(page);
  await expect(logPanel(page)).toContainText("Log message 1");
  await freezeClock(page);
  await lap(page, requests);
  const warning = logPanel(page).getByText("The log could not be refreshed. Showing the lines loaded earlier.");
  await expect(warning).toBeVisible();
  await expect(logPanel(page)).toContainText("The log store is unavailable. The session itself is not affected.");
  await expect(logPanel(page)).toContainText("Log message 1");
  await expect(logPanel(page).getByText("Showing 5 of 5 loaded lines")).toBeVisible();
  await lap(page, requests);
  await expect(warning).toHaveCount(0);
  await expect(logPanel(page).getByText("Showing 6 of 6 loaded lines")).toBeVisible();
});

test("Log tab: a truncated page offers Warnings and errors only, which asks the server for min_level=warn and can be undone", async ({ page }) => {
  await fixture(page);
  const requests = await logApi(page, (url) => url.searchParams.get("min_level") === "warn"
    ? { json: logPage([]) }
    : { json: logPage(mixedLines, { truncated: true }) });
  await openLogTab(page);
  const panel = logPanel(page);
  await expect(panel.getByText("Showing the latest 5 lines. Older lines of this session are not shown.")).toBeVisible();
  await panel.getByRole("button", { name: "Warnings and errors only" }).click();
  await expect.poll(() => requests.length).toBe(2);
  expect(requests[1].searchParams.get("min_level")).toBe("warn");
  expect(requests[1].searchParams.has("after")).toBe(false);
  await expect(panel.getByText("Only warnings and errors were loaded.")).toBeVisible();
  await expect(panel.getByText("No log line matches the current filters.")).toBeVisible();
  await expect(panel.getByRole("button", { name: "Warnings and errors only" })).toHaveCount(0);
  await panel.getByRole("button", { name: "Load all levels" }).click();
  await expect.poll(() => requests.length).toBe(3);
  expect(requests[2].searchParams.has("min_level")).toBe(false);
  await expect(panel.getByText("Showing 5 of 5 loaded lines")).toBeVisible();
});

test("Log tab: Copy NDJSON copies exactly the lines on screen", async ({ page }) => {
  await page.addInitScript(() => {
    const copied: string[] = [];
    Object.defineProperty(window, "__copied", { value: copied });
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: async (text: string) => { copied.push(text); } } });
  });
  await fixture(page);
  await logApi(page, () => ({ json: logPage(mixedLines) }));
  await openLogTab(page);
  const panel = logPanel(page);
  await panel.getByRole("combobox", { name: "Minimum level" }).selectOption({ label: "Warnings and errors" });
  await expect(panel.getByText("Showing 2 of 5 loaded lines")).toBeVisible();
  await panel.getByRole("button", { name: "Copy NDJSON" }).click();
  await expect(panel.getByRole("status").filter({ hasText: "Copied" })).toBeVisible();
  const copied = await page.evaluate(() => (window as unknown as { __copied: string[] }).__copied);
  expect(copied).toHaveLength(1);
  const rows = copied[0].split("\n").map((row) => JSON.parse(row) as LogLine);
  expect(rows.map((row) => row.id)).toEqual(["line-2", "line-3"]);
  expect(rows[0].fields).toEqual({ attempt: 2, reason: "timeout" });
});

test("Log tab: the View session log link opens Technical details on the Log tab", async ({ page }) => {
  await fixture(page);
  const requests = await logApi(page, () => ({ json: logPage(mixedLines) }));
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  await expect(technicalDetails(page).locator("xpath=ancestor::details")).not.toHaveAttribute("open", /.*/);
  expect(requests).toHaveLength(0);
  await page.getByRole("link", { name: "View session log", exact: true }).click();
  await expect(technicalDetails(page).locator("xpath=ancestor::details")).toHaveAttribute("open", /.*/);
  await expect(page.getByRole("tab", { name: "Log", exact: true })).toHaveAttribute("aria-selected", "true");
  await expect(logPanel(page)).toContainText("Log message 1");
  expect(requests).toHaveLength(1);
});

test("Log tab: the progress timeline keeps updating while the Log tab is selected, and a stopped session still shows as stopped", async ({ page }) => {
  test.setTimeout(60_000);
  const state = await fixture(page);
  state.progressEvents = [codexProgress("queued", "codex.queued", 5)];
  await logApi(page, () => ({ json: logPage(mixedLines) }));
  await openLogTab(page);
  const timeline = page.getByRole("region", { name: "Advisory session progress", includeHidden: true });
  await expect(page.getByRole("region", { name: "Advisory session progress" })).toBeHidden();
  await expect(timeline).toContainText("polling fallback active");
  state.progressEvents = [...state.progressEvents, codexProgress("image-needed", "codex.image_requested", 7)];
  await expect(page.getByRole("log", { includeHidden: true })).toContainText("Image needed", { timeout: 12_000 });
  await expect(logPanel(page)).toBeVisible();
  state.progressEvents = [...state.progressEvents, codexProgress("terminal", "unavailable", 10, { reason_code: "bridge_login_required" })];
  await expect(page.getByRole("region", { name: "Vision browser screen" })).toContainText("The Codex login is unavailable or expired", { timeout: 12_000 });
  await expect(logPanel(page)).toBeVisible();
});

const qaShots = "D:/Person/CaoHoc/KhoaLuanTotNghiep/agent-at/auto-at-ui/plan/20261125-2140-agent-loop-task-testing/qa/phase-15";

test("QA phase 15: typed value stays in the single draft POST, never in other requests, URL, storage or console, and no third-party host is contacted", async ({ page }) => {
  const { api } = await agentDraftApi(page);
  const requests: { url: string; body: string | null; method: string }[] = [];
  const pageErrors: string[] = [];
  page.on("request", (request) => { requests.push({ url: request.url(), body: request.postData(), method: request.method() }); });
  page.on("pageerror", (error) => { pageErrors.push(String(error)); });
  await page.goto(`${dashboard}/agent?vision=${sessionA}`);
  const panel = draftPanel(page);
  await panel.getByRole("button", { name: "Create test draft", exact: true }).click();
  const form = panel.getByRole("form", { name: "Test draft values" });
  const first = form.getByLabel("Step 1: Type into field “Username”");
  await first.fill(typedValue);
  await form.getByLabel("Step 2: Type into field “Search”").fill("query");
  expect(await holdsNothing(page)).toBe(true);
  await page.screenshot({ path: `${qaShots}/qa-form-filled.png` });
  await form.getByRole("button", { name: "Create draft for review", exact: true }).click();
  await expect(panel.getByRole("link", { name: "Open the draft for review" })).toBeVisible();
  const origin = new URL(dashboard!).origin;
  const hosts = new Set(requests.map((request) => new URL(request.url).host));
  const carrying = requests.filter((request) => request.url.includes(typedValue) || request.url.includes(encodeURIComponent(typedValue)) || (request.body ?? "").includes(typedValue));
  expect(carrying.map((request) => `${request.method} ${new URL(request.url).pathname}`)).toEqual([`POST /api/v1/vision/explorations/${sessionA}/test-draft`]);
  expect([...hosts].filter((host) => host !== new URL(origin).host && !host.startsWith("127.0.0.1") && !host.startsWith("localhost"))).toEqual([]);
  expect(api.consoleText.filter((line) => line.includes(typedValue))).toEqual([]);
  expect(pageErrors.filter((line) => line.includes(typedValue))).toEqual([]);
  expect(await holdsNothing(page)).toBe(true);
  await page.screenshot({ path: `${qaShots}/qa-form-sent.png` });
});

test("QA phase 15: review screen screenshots for ack gating, 409 and 404 refusals", async ({ page }) => {
  await reviewApi(page, true, { status: 409, json: { detail: "reviewer_must_differ_from_requester" } });
  await page.goto(`${dashboard}/agent?draft=fixture-draft`);
  const approve = page.getByRole("button", { name: "Approve and dispatch once" });
  await expect(approve).toBeDisabled();
  await page.screenshot({ path: `${qaShots}/qa-review-before-ack.png`, fullPage: true });
  await page.getByRole("checkbox", { name: /disposable test accounts/ }).click();
  await approve.click();
  await page.getByRole("dialog").getByRole("button", { name: "Approve and dispatch", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "someone else must review it" })).toBeVisible();
  await page.screenshot({ path: `${qaShots}/qa-review-409.png`, fullPage: true });
  await expect(page.getByRole("button", { name: /^(run|execute)/i })).toHaveCount(0);
});

test("QA phase 15: review 404 screenshot", async ({ page }) => {
  await reviewApi(page, true, { status: 404, json: { detail: "Generated draft not found." } });
  await page.goto(`${dashboard}/agent?draft=fixture-draft`);
  await page.getByRole("checkbox", { name: /disposable test accounts/ }).click();
  await page.getByRole("button", { name: "Approve and dispatch once" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Approve and dispatch", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "do not have permission to review it" })).toBeVisible();
  await page.screenshot({ path: `${qaShots}/qa-review-404.png`, fullPage: true });
});
