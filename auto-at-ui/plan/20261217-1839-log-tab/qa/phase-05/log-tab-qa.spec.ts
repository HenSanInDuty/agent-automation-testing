import { test, expect, type Page } from "../../../../workers/playwright/node_modules/@playwright/test";
import type { LogLine, LogPage } from "../../../../apps/dashboard/app/generation-types.js";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

/**
 * Plan log-tab, phase 5 QA (independent of the developer's cases in workers/playwright/src/vision-dashboard.spec.ts).
 * Every /api/v1 request is answered in the browser; the dev server of harness.config.cjs cannot reach a control plane.
 * Screenshots and measurements go to QA_SHOTS_DIR (default: plan/20261217-1839-log-tab/qa/phase-05).
 */
const dashboard = process.env.VISION_DASHBOARD_URL!;
test.skip(!dashboard, "Set VISION_DASHBOARD_URL to the harness dashboard server.");
const shots = process.env.QA_SHOTS_DIR ?? path.resolve(process.cwd(), "../../plan/20261217-1839-log-tab/qa/phase-05");
const dataDir = path.join(shots, "data");
mkdirSync(dataDir, { recursive: true });
const record = (name: string, value: unknown) => writeFileSync(path.join(dataDir, `${name}.json`), JSON.stringify(value, null, 2));

const sid = "00000000-0000-4000-8000-0000000000a5";
const project = "00000000-0000-4000-8000-000000000003";
const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aD1kAAAAASUVORK5CYII=", "base64");
const cors = { "access-control-allow-origin": dashboard, "access-control-allow-credentials": "true" };
const clockStart = new Date("2026-09-08T12:00:00Z");

// ---------------------------------------------------------------- data
const pad = (n: number, w = 2) => String(n).padStart(w, "0");
const line = (n: number, over: Partial<LogLine> = {}): LogLine => ({ id: `qa-${n}`, timestamp: `2026-09-08T12:00:${pad(Math.floor(n / 10) % 60)}.${pad((n % 10) * 97, 3)}Z`, level: "info", service: "control-plane", event: `vision.step_${n}`, message: `Log message ${n}`, fields: {}, ...over });
const longToken = "x".repeat(220);
const mixed: LogLine[] = [
  line(1, { event: "vision.exploration.started", message: "Exploration started", fields: { max_hops: 3, provider: "codex_cli" } }),
  line(2, { level: "debug", service: "worker", event: "vision.step.prepare", message: "Quiet detail: preparing step 1 of 3" }),
  line(3, { service: "worker", event: "vision.operation.completed", message: "Mở trang Đăng nhập thành công", fields: { operation_id: "op-1", duration_ms: 842, retried: false } }),
  line(4, { level: "warning", service: "worker", event: "vision.retry", message: "Đăng nhập thất bại, thử lại lần 2: timeout waiting for the selector button[name=\"Gửi\"]", fields: { attempt: 2, reason: "timeout" } }),
  line(5, { level: "error", service: "worker", event: "vision.operation.failure_stage", message: "The step failed: locator not found", fields: { stage: "locate", job_id: "job-7" } }),
  line(6, { service: "codex-bridge", event: "codex.job.started", message: "Job started with a very long message that has to wrap on a narrow phone screen without making the page scroll sideways, ending in a long token " + longToken }),
  line(7, { level: "critical", service: "control-plane", event: "vision.fatal", message: "Lỗi nghiêm trọng: không thể tiếp tục" }),
  line(8, { service: "worker", event: "vision.operation.completed", message: "Tìm kiếm (regex) [a-z]+ .* literal characters" }),
  line(9, { level: "debug", service: "codex-bridge", event: "codex.poll", message: "poll tick" }),
  line(10, { level: "warn", service: "control-plane", event: "vision.slow", message: "Slow response from the model provider", fields: { latency_ms: 4100 } }),
];
const page_ = (items: LogLine[], over: Partial<LogPage> = {}): LogPage => ({ session_id: sid, items, returned: items.length, truncated: false, window: { from: "2026-09-08T11:59:30.000Z", to: "2026-09-08T12:02:00.000Z" }, retention_hours: 720, retention_exceeded: false, ...over });
type Reply = { status?: number; json: unknown };
const ok = (items: LogLine[], over: Partial<LogPage> = {}): Reply => ({ json: page_(items, over) });
const down: Reply = { status: 503, json: { detail: { code: "log_store_unavailable" } } };
const denied: Reply = { status: 404, json: { detail: "Visual exploration not found." } };

// ---------------------------------------------------------------- mock
type Exploration = "queued" | "running" | "completed" | "unavailable" | "cancelled";
type Mock = { exploration: Exploration; reason: string | null; legacy: boolean; progress: unknown[]; logs: (url: URL, n: number) => Reply | Promise<Reply>; logRequests: URL[]; inflight: number; maxInflight: number };
async function mockApp(page: Page, theme: "light" | "dark", init: Partial<Mock> = {}): Promise<Mock> {
  const m: Mock = { exploration: "running", reason: null, legacy: false, progress: [], logs: () => ok(mixed), logRequests: [], inflight: 0, maxInflight: 0, ...init };
  page.on("pageerror", (error) => { console.log("PAGE ERROR:", error.message); });
  await page.addInitScript((value) => {
    window.localStorage.setItem("theme", value);
    // Records the page clock at the moment each /logs fetch starts (exact, independent of how the test steps the clock).
    const w = window as unknown as { __logAt: number[] };
    w.__logAt = [];
    const original = window.fetch.bind(window);
    window.fetch = (input: RequestInfo | URL, options?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (/\/vision\/explorations\/[^/]+\/logs/.test(url)) w.__logAt.push(Date.now());
      return original(input, options);
    };
  }, theme);
  await page.route("**/api/v1/**", async (route) => {
    const p = new URL(route.request().url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, json: body, headers: cors });
    if (p.endsWith("/auth/me")) return json({ role: "viewer", email: "reader@fixture.test", tenant_id: "fixture" });
    if (p.endsWith("/projects")) return json([{ id: project, name: "Fixture project", default_target: "web_ui" }]);
    if (p.endsWith("/test-generations/provider")) return json({ policy: { provider: "codex_cli", model: "gpt-6-luna", text_transfer_accepted: true, max_seconds: 120 }, providers: [], revision: "fixture" });
    if (p.endsWith("/vision/providers")) return json({ items: [] });
    if (p.endsWith("/vision/policy")) return json({ enabled: false, provider: "huggingface", model: "custom/hf-model", raw_screenshot_transfer_accepted: true, raw_screenshot_transfer_provider: "huggingface", max_steps: 3, max_screenshot_bytes: 1000, max_session_seconds: 120, max_cost_usd: 0, max_requests_per_minute: 5 });
    if (p.endsWith("/policy")) return json({ allowed_origins: ["https://fixture.test"], vision_max_hops: 3, vision_max_states: 8, vision_owned_test_target: false });
    const session = { id: sid, project_id: project, correlation_id: sid, state: m.exploration, provider: "huggingface", model: "historical/hf-model", trace_version: m.legacy ? "legacy" : "v4", max_hops: 3, max_states: 8, max_session_seconds: 60, safe_failure_reason: m.reason };
    if (p.endsWith("/explorations")) return json({ items: [session], total: 1 });
    const frame = (id: string) => ({ id, availability: "retained", reason_code: null });
    const op = (n: number) => ({ id: `op${n}`, sequence: n, purpose: n === 1 ? "setup" : "explore", action_kind: n === 1 ? "navigate" : "click", status: "completed", started_at: "2026-09-08T12:00:00Z", outcome_code: "observed", state_id: "root", locator_id: `loc${n}`, executed_click: null, before: frame(`b${n}`), after: frame(`a${n}`) });
    if (p.endsWith("/trace")) return json({ session_id: sid, schema_version: "v1", revision: "0", trace_version: m.legacy ? "legacy" : "v4", items: [op(1), op(2)], locators: [], next_sequence: 3, has_more: false });
    if (p.endsWith("/result")) return json({ schema_version: "v1", session_id: sid, project_id: project, revision: "0", exploration_state: m.exploration, completion_reason: m.reason, task_assessment: null, evidence_status: "available", counts: { operations: 2, verified_locators: 0 }, branches: [], handoffs: [], links: { handoff: { state: "not_started" }, generation: { state: "not_started" }, draft: { state: "not_started" }, run: { state: "not_started" }, report: { state: "unavailable" } }, limitations: ["Business outcome unverified."] });
    if (p.endsWith("/locators")) return json({ items: [], has_more: false, next_id: null });
    if (p.endsWith("/screen") || p.includes("/operation-frames/") || p.includes("/replay-frames/")) return route.fulfill({ body: png, contentType: "image/png", headers: cors });
    if (p.endsWith("/activities/stream")) return route.abort();
    if (p.endsWith("/activities")) return json(m.progress);
    if (p.endsWith("/actions")) return json([]);
    if (p.endsWith("/replay-frames")) return json({ items: [] });
    if (p.endsWith("/trajectory")) return json({ session, trajectory_available: false, legacy_label: null, states: [], proposals: [], edges: [] });
    if (p.endsWith(`/explorations/${sid}`)) return json(session);
    return json({}, 404);
  });
  await page.route("**/api/v1/vision/explorations/*/logs*", async (route) => {
    const url = new URL(route.request().url());
    m.logRequests.push(url); m.inflight++; m.maxInflight = Math.max(m.maxInflight, m.inflight);
    try {
      const reply = await m.logs(url, m.logRequests.length);
      await route.fulfill({ status: reply.status ?? 200, json: reply.json, headers: cors });
    } catch { /* page closed or navigated away while the reply was held */ } finally { m.inflight--; }
  });
  return m;
}

// ---------------------------------------------------------------- helpers
const summaryOf = (page: Page) => page.locator("summary").filter({ hasText: /^Technical details$/ });
const logTab = (page: Page) => page.getByRole("tab", { name: "Log", exact: true });
const panelOf = (page: Page) => page.getByTestId("session-log");
const timelineLog = (page: Page) => page.getByRole("log", { includeHidden: true });
async function openLog(page: Page) {
  await page.goto(`${dashboard}/agent?vision=${sid}`);
  await summaryOf(page).click();
  await logTab(page).click();
}
const vnow = (page: Page) => page.evaluate(() => Date.now());
const logAt = (page: Page) => page.evaluate(() => (window as unknown as { __logAt: number[] }).__logAt);
const settle = (page: Page) => page.waitForTimeout(120);
async function freeze(page: Page) { await page.clock.pauseAt(new Date((await vnow(page)) + 1000)); }
async function advance(page: Page, totalMs: number, stepMs = 1000) {
  for (let t = 0; t < totalMs; t += stepMs) { await page.clock.runFor(Math.min(stepMs, totalMs - t)); await settle(page); }
}
const setVisibility = (page: Page, value: "hidden" | "visible") => page.evaluate((state) => {
  Object.defineProperty(document, "visibilityState", { value: state, configurable: true });
  Object.defineProperty(document, "hidden", { value: state === "hidden", configurable: true });
  document.dispatchEvent(new Event("visibilitychange"));
}, value);
const gaps = (times: number[]) => times.slice(1).map((time, index) => time - times[index]);

// ---------------------------------------------------------------- screenshots + layout metrics
async function layoutMetrics(page: Page) {
  return page.evaluate(() => {
    const panel = document.querySelector<HTMLElement>("[data-testid=session-log]")!;
    const scroller = panel.querySelector<HTMLElement>("[role=region]");
    const limit = (scroller ?? panel).getBoundingClientRect().right + 1;
    const spill: string[] = []; const clipped: string[] = [];
    for (const el of Array.from(panel.querySelectorAll<HTMLElement>("*"))) {
      const box = el.getBoundingClientRect();
      if (box.width > 0 && box.right > limit) spill.push(`${el.tagName.toLowerCase()}:${(el.textContent ?? "").slice(0, 30)}`);
      const style = getComputedStyle(el);
      if ((["hidden", "clip"].includes(style.overflowX) && el.scrollWidth > el.clientWidth + 1) || style.textOverflow === "ellipsis") clipped.push(`${el.tagName.toLowerCase()}:${(el.textContent ?? "").slice(0, 30)}`);
    }
    const edges = Array.from(panel.querySelectorAll<HTMLElement>("li")).map((li) => ({ level: li.children[1]?.textContent?.trim() ?? "", borderLeft: getComputedStyle(li).borderLeftWidth + " " + getComputedStyle(li).borderLeftColor }));
    return { viewport: innerWidth, docScrollWidth: document.documentElement.scrollWidth, docOverflowsX: document.documentElement.scrollWidth > innerWidth,
      panelScrollWidth: panel.scrollWidth, panelClientWidth: panel.clientWidth, scrollerScrollWidth: scroller?.scrollWidth ?? null, scrollerClientWidth: scroller?.clientWidth ?? null,
      descendantsPastRightEdge: spill.slice(0, 8), clippedText: clipped.slice(0, 8), rows: panel.querySelectorAll("li").length, levelEdges: edges.slice(0, 12) };
  });
}
async function shoot(page: Page, name: string, theme: string, width: number) {
  const tabs = page.getByRole("tablist", { name: "Technical detail views" });
  const panel = panelOf(page);
  await tabs.scrollIntoViewIfNeeded();
  const a = (await tabs.boundingBox())!; const b = (await panel.boundingBox())!;
  const scrollY = await page.evaluate(() => window.scrollY);
  const clip = { x: 0, y: Math.max(0, a.y + scrollY - 8), width, height: b.y + b.height - a.y + 16 };
  await page.screenshot({ path: path.join(shots, `${theme}-${width}-${name}.png`), fullPage: true, clip });
  const metrics = await layoutMetrics(page);
  record(`layout-${theme}-${width}-${name}`, metrics);
  expect(metrics.docOverflowsX, `document wider than the ${width}px viewport in ${name}/${theme}`).toBe(false);
  expect(metrics.panelScrollWidth, `panel wider than itself in ${name}/${theme}`).toBeLessThanOrEqual(metrics.panelClientWidth + 1);
  expect(metrics.descendantsPastRightEdge, `content past the right edge in ${name}/${theme}`).toEqual([]);
  expect(metrics.clippedText, `clipped text in ${name}/${theme}`).toEqual([]);
}

type Shot = { slug: string; widths: number[]; arrange: (m: Mock, ctl: { release: () => void; gate: Promise<void> }) => void; clock?: boolean; after?: (page: Page, ctl: { release: () => void }) => Promise<void> };
const shotStates: Shot[] = [
  { slug: "lines", widths: [400, 768, 1280], arrange: (m) => { m.logs = () => ok(mixed); }, after: async (page) => { await expect(panelOf(page)).toContainText("Exploration started"); } },
  { slug: "fields-open", widths: [400], arrange: (m) => { m.logs = () => ok(mixed); }, after: async (page) => {
    await expect(panelOf(page)).toContainText("Exploration started");
    const fields = panelOf(page).locator("summary").filter({ hasText: /^Fields$/ });
    for (let i = 0; i < 2; i++) await fields.nth(i).click();
    await expect(panelOf(page).getByLabel("Log line fields").first()).toBeVisible();
  } },
  { slug: "empty-arriving", widths: [400], arrange: (m) => { m.exploration = "running"; m.logs = () => ok([]); }, after: async (page) => { await expect(panelOf(page)).toContainText("No log lines yet. Logs arrive a few seconds after the events they describe."); } },
  { slug: "empty-none-stored", widths: [400], arrange: (m) => { m.exploration = "completed"; m.logs = () => ok([]); }, after: async (page) => { await expect(panelOf(page)).toContainText("No log lines were stored for this session."); } },
  { slug: "empty-expired", widths: [400], arrange: (m) => { m.exploration = "completed"; m.logs = () => ok([], { retention_exceeded: true }); }, after: async (page) => { await expect(panelOf(page)).toContainText("Logs are kept for 30 days, and this session is older than that."); } },
  { slug: "empty-filtered", widths: [400], arrange: (m) => { m.logs = () => ok(mixed); }, after: async (page) => {
    await expect(panelOf(page)).toContainText("Exploration started");
    await panelOf(page).getByRole("searchbox", { name: "Search log lines" }).fill("không-có-dòng-nào-như-vậy");
    await expect(panelOf(page)).toContainText("No log line matches the current filters.");
  } },
  { slug: "503", widths: [400, 768, 1280], arrange: (m) => { m.logs = () => down; }, after: async (page) => { await expect(panelOf(page).getByRole("alert")).toContainText("The log store is unavailable. The session itself is not affected."); } },
  { slug: "denied", widths: [400], arrange: (m) => { m.logs = () => denied; }, after: async (page) => { await expect(panelOf(page).getByRole("alert")).toContainText("You do not have access to this session's log."); } },
  { slug: "truncated", widths: [400], arrange: (m) => { m.logs = () => ok(mixed, { truncated: true }); }, after: async (page) => { await expect(panelOf(page)).toContainText("Older lines of this session are not shown."); } },
  { slug: "refresh-failed", widths: [400], clock: true, arrange: (m) => { m.logs = (_u, n) => n === 1 ? ok(mixed) : down; }, after: async (page) => {
    await expect(panelOf(page)).toContainText("Exploration started");
    await freeze(page); await advance(page, 15_000);
    await expect(panelOf(page)).toContainText("The log could not be refreshed. Showing the lines loaded earlier.");
  } },
  { slug: "loading", widths: [400], arrange: (m, ctl) => { m.logs = async () => { await ctl.gate; return ok(mixed); }; }, after: async (page, ctl) => {
    await expect(panelOf(page)).toContainText("Loading log lines…");
    // Released after the picture by the caller.
    void ctl;
  } },
];
for (const theme of ["light", "dark"] as const) for (const state of shotStates) for (const width of state.widths) {
  test(`[shots] ${state.slug} ${width}px ${theme}`, async ({ page }) => {
    test.setTimeout(90_000);
    await page.setViewportSize({ width, height: 900 });
    if (state.clock) await page.clock.install({ time: clockStart });
    let release!: () => void; const gate = new Promise<void>((resolve) => { release = resolve; });
    const m = await mockApp(page, theme);
    state.arrange(m, { release, gate });
    await openLog(page);
    await expect(page.locator("html")).toHaveClass(theme === "dark" ? /dark/ : /^(?!.*dark).*$/);
    await state.after?.(page, { release });
    await settle(page);
    await shoot(page, state.slug, theme, width);
    release();
  });
}

// ---------------------------------------------------------------- (b) five kinds of session
const kinds: { kind: string; arrange: (m: Mock) => void; check: (page: Page) => Promise<void>; v4: boolean }[] = [
  { kind: "running", v4: true, arrange: (m) => { m.exploration = "running"; }, check: async (page) => { await expect(panelOf(page)).toContainText("Refreshes every 15 seconds while the session runs."); await expect(panelOf(page)).toContainText("Exploration started"); } },
  { kind: "completed", v4: true, arrange: (m) => { m.exploration = "completed"; }, check: async (page) => { await expect(panelOf(page)).toContainText("Exploration started"); await expect(panelOf(page)).not.toContainText("Refreshes every"); } },
  { kind: "failed", v4: true, arrange: (m) => { m.exploration = "unavailable"; m.reason = "model_output_invalid"; }, check: async (page) => {
    await expect(page.getByRole("region", { name: "Vision browser screen" })).toContainText("Exploration stopped");
    await expect(panelOf(page)).toContainText("The step failed"); await expect(panelOf(page)).toContainText("failure_stage");
  } },
  { kind: "expired", v4: true, arrange: (m) => { m.exploration = "completed"; m.logs = () => ok([], { retention_exceeded: true }); }, check: async (page) => { await expect(panelOf(page)).toContainText("Logs are kept for 30 days, and this session is older than that."); await expect(panelOf(page).getByRole("button", { name: "Copy NDJSON" })).toBeDisabled(); } },
  { kind: "not-v4", v4: false, arrange: (m) => { m.exploration = "completed"; m.legacy = true; }, check: async () => {} },
];
for (const k of kinds) test(`[kinds] session ${k.kind}`, async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const m = await mockApp(page, "light");
  k.arrange(m);
  await page.goto(`${dashboard}/agent?vision=${sid}`);
  await expect(summaryOf(page)).toBeVisible({ timeout: 20_000 });
  if (k.v4) await expect(page.getByRole("region", { name: "Vision browser screen" })).toBeVisible({ timeout: 20_000 });
  const link = page.getByRole("link", { name: "View session log", exact: true });
  await summaryOf(page).click();
  if (!k.v4) {
    await expect(page.getByLabel("Saved Vision session").getByText("Correlation:")).toBeVisible();
    await expect(logTab(page)).toHaveCount(0);
    await expect(page.getByRole("tablist", { name: "Technical detail views" })).toHaveCount(0);
    await expect(link).toHaveCount(0);
    await page.waitForTimeout(1500);
    expect(m.logRequests).toHaveLength(0);
    await page.screenshot({ path: path.join(shots, `kind-${k.kind}-light-1280.png`), fullPage: true });
    return;
  }
  await expect(link).toBeVisible();
  await expect(page.getByRole("tab", { name: "Progress", exact: true })).toHaveAttribute("aria-selected", "true");
  expect(m.logRequests).toHaveLength(0);
  await logTab(page).click();
  await k.check(page);
  await page.screenshot({ path: path.join(shots, `kind-${k.kind}-light-1280.png`), fullPage: true });
  record(`kind-${k.kind}`, { logRequests: m.logRequests.map((u) => u.search) });
});
test("[kinds] the link View session log opens Technical details on the Log tab (v4, running)", async ({ page }) => {
  const m = await mockApp(page, "light");
  await page.goto(`${dashboard}/agent?vision=${sid}`);
  await page.getByRole("link", { name: "View session log", exact: true }).click();
  await expect(page.locator("details").filter({ has: summaryOf(page) })).toHaveAttribute("open", "");
  await expect(logTab(page)).toHaveAttribute("aria-selected", "true");
  await expect(panelOf(page)).toContainText("Exploration started");
  expect(m.logRequests).toHaveLength(1);
});

// ---------------------------------------------------------------- (c) request counting with page.clock
test("[count] tab never opened: 0 /logs requests in 60 s, also with Technical details open", async ({ page }) => {
  test.setTimeout(150_000);
  await page.clock.install({ time: clockStart });
  const m = await mockApp(page, "light");
  await page.goto(`${dashboard}/agent?vision=${sid}`);
  await expect(page.getByRole("link", { name: "View session log", exact: true })).toBeVisible();
  await freeze(page);
  await advance(page, 60_000);
  const closedNetwork = m.logRequests.length; const closedFetch = (await logAt(page)).length;
  await summaryOf(page).click();
  await expect(page.getByRole("region", { name: "Advisory session progress" })).toBeVisible();
  await advance(page, 60_000);
  const openNetwork = m.logRequests.length; const openFetch = (await logAt(page)).length;
  record("count-closed", { closedNetwork, closedFetch, openNetwork, openFetch });
  expect([closedNetwork, closedFetch, openNetwork, openFetch]).toEqual([0, 0, 0, 0]);
});

test("[count] running session with the Log tab open: at most 5 requests in 60 s with the opening one, starts at least 15 s apart", async ({ page }) => {
  test.setTimeout(150_000);
  await page.clock.install({ time: clockStart });
  const m = await mockApp(page, "light");
  await openLog(page);
  await expect(panelOf(page)).toContainText("Exploration started");
  const first = (await logAt(page))[0];
  await freeze(page);
  await advance(page, 60_000 - ((await vnow(page)) - first));
  const times = await logAt(page);
  const offsets = times.map((time) => time - first);
  record("count-open-running", { offsetsMs: offsets, gapsMs: gaps(times), network: m.logRequests.length, afterParams: m.logRequests.map((u) => u.searchParams.get("after")), maxInflight: m.maxInflight });
  expect(offsets[0]).toBe(0);
  expect(offsets.filter((offset) => offset <= 60_000).length).toBeLessThanOrEqual(5);
  expect(offsets.filter((offset) => offset <= 60_000).length).toBeGreaterThanOrEqual(4);
  for (const gap of gaps(times)) expect(gap).toBeGreaterThanOrEqual(15_000);
  expect(m.logRequests).toHaveLength(times.length);
  expect(m.maxInflight).toBe(1);
});

test("[count] hidden tab or document: 0 extra requests; coming back catches up; switching to Progress stops", async ({ page }) => {
  test.setTimeout(150_000);
  await page.clock.install({ time: clockStart });
  const m = await mockApp(page, "light");
  await openLog(page);
  await expect(panelOf(page)).toContainText("Exploration started");
  await freeze(page);
  await setVisibility(page, "hidden");
  await advance(page, 60_000);
  const hidden = m.logRequests.length;
  await setVisibility(page, "visible");
  await page.clock.runFor(100); await settle(page);
  await expect.poll(() => m.logRequests.length).toBe(2);
  const afterReturn = m.logRequests.length;
  await page.getByRole("tab", { name: "Progress", exact: true }).click();
  await advance(page, 60_000);
  const onProgress = m.logRequests.length;
  record("count-hidden", { whileHidden: hidden, afterVisible: afterReturn, afterProgressTab60s: onProgress });
  expect(hidden).toBe(1);
  expect(onProgress).toBe(2);
});

test("[count] session turns completed: exactly one last request about 8 s after, then none", async ({ page }) => {
  test.setTimeout(240_000);
  await page.clock.install({ time: clockStart });
  const m = await mockApp(page, "light");
  await openLog(page);
  await expect(panelOf(page)).toContainText("Exploration started");
  await freeze(page);
  m.exploration = "completed";
  const stopped = page.getByRole("region", { name: "Vision browser screen" }).getByText("Session stopped · last saved screen");
  let detected = -1; const base = await vnow(page);
  for (let i = 0; i < 80 && detected < 0; i++) { await page.clock.runFor(250); await settle(page); if (await stopped.isVisible()) detected = (await vnow(page)) - base; }
  expect(detected).toBeGreaterThanOrEqual(0);
  const stopAt = base + detected;
  const beforeEnd = (await logAt(page)).length;
  await advance(page, 20_000, 500);
  const afterWindow = await logAt(page);
  await advance(page, 60_000);
  const final = await logAt(page);
  const lastDelays = afterWindow.slice(beforeEnd).map((time) => time - stopAt);
  record("count-completed", { detectedStopAtMsFromBase: detected, requestsBeforeStopDetected: beforeEnd, requestsAfterStopWithin20s: afterWindow.length - beforeEnd, delaysAfterStopDetectedMs: lastDelays, totalAfter60sMore: final.length, network: m.logRequests.length });
  expect(afterWindow.length - beforeEnd).toBe(1);
  expect(lastDelays[0]).toBeGreaterThanOrEqual(7_000);
  expect(lastDelays[0]).toBeLessThanOrEqual(9_500);
  expect(final.length).toBe(afterWindow.length);
});

test("[count] leaving the page (client-side navigation) stops the timer and the in-flight request", async ({ page }) => {
  test.setTimeout(150_000);
  await page.clock.install({ time: clockStart });
  const m = await mockApp(page, "light");
  await openLog(page);
  await expect(panelOf(page)).toContainText("Exploration started");
  await freeze(page);
  await advance(page, 16_000);
  const before = m.logRequests.length;
  expect(before).toBe(2);
  const link = page.locator('a[href="/projects"]').first();
  await expect(link).toBeVisible();
  await link.click();
  await expect(page).toHaveURL(/\/projects/);
  await advance(page, 60_000);
  const after = m.logRequests.length;
  record("count-leave", { before, after, url: page.url() });
  expect(after).toBe(before);
});

test("[count] slow reply (held 20 s of page time): no second request while it is pending, starts stay 15 s apart", async ({ page }) => {
  test.setTimeout(150_000);
  await page.clock.install({ time: clockStart });
  let release!: () => void; const gate = new Promise<void>((resolve) => { release = resolve; });
  const m = await mockApp(page, "light", { logs: async () => { await gate; return ok(mixed); } });
  await openLog(page);
  await expect.poll(() => m.logRequests.length).toBe(1);
  await expect(panelOf(page)).toContainText("Loading log lines…");
  await freeze(page);
  await advance(page, 20_000);
  const whilePending = m.logRequests.length;
  release();
  await expect(panelOf(page)).toContainText("Exploration started");
  await advance(page, 40_000);
  const times = await logAt(page);
  record("count-slow", { requestsWhilePending20s: whilePending, startsMs: times.map((t) => t - times[0]), gapsMs: gaps(times), maxInflight: m.maxInflight });
  expect(whilePending).toBe(1);
  expect(m.maxInflight).toBe(1);
  for (const gap of gaps(times)) expect(gap).toBeGreaterThanOrEqual(15_000);
});

// ---------------------------------------------------------------- (d) timeline while on the Log tab
const progressEvent = (id: string, stage: string, second: number, summary: string, status = "running", metadata: Record<string, unknown> = {}) => ({ id, stage, run_id: null, correlation_id: sid, source: "vision", status, safe_summary: summary, occurred_at: `2026-09-08T12:00:${pad(second)}Z`, metadata });
for (const tab of ["Log", "Progress"] as const) test(`[timeline] new timeline events reach the Progress content within the 5 s polling period while the ${tab} tab is selected`, async ({ page }) => {
  test.setTimeout(150_000);
  await page.clock.install({ time: clockStart });
  const m = await mockApp(page, "light", { progress: [progressEvent("p1", "codex.queued", 1, "QA marker zero")] });
  await openLog(page);
  if (tab === "Progress") await page.getByRole("tab", { name: "Progress", exact: true }).click();
  await expect(page.getByRole("region", { name: "Advisory session progress", includeHidden: true })).toContainText("polling fallback active");
  await expect(timelineLog(page)).toContainText("QA marker zero");
  await freeze(page);
  const delays: number[] = [];
  for (const [index, lead] of [0, 1700, 3300].entries()) {
    if (lead) { await page.clock.runFor(lead); await settle(page); }
    const marker = `QA marker sample ${index + 1}`;
    m.progress = [...m.progress, progressEvent(`p-s${index + 1}`, "codex.started", 10 + index, marker)];
    const start = await vnow(page); let seen = -1;
    for (let i = 0; i < 40 && seen < 0; i++) { await page.clock.runFor(250); await settle(page); if ((await timelineLog(page).textContent())?.includes(marker)) seen = (await vnow(page)) - start; }
    delays.push(seen);
    await page.clock.runFor(1000); await settle(page);
  }
  record(`timeline-${tab.toLowerCase()}`, { delaysMs: delays, tab });
  for (const delay of delays) { expect(delay).toBeGreaterThan(0); expect(delay).toBeLessThanOrEqual(5_250); }
});

test("[timeline] terminal event while on the Log tab: the screen shows stopped, the timeline says Saved progress, the log tab stays", async ({ page }) => {
  test.setTimeout(150_000);
  await page.clock.install({ time: clockStart });
  const m = await mockApp(page, "light", { progress: [progressEvent("p1", "codex.queued", 1, "QA queued")] });
  await openLog(page);
  await expect(panelOf(page)).toContainText("Exploration started");
  await expect(page.getByRole("region", { name: "Advisory session progress", includeHidden: true })).toContainText("polling fallback active");
  await freeze(page);
  m.exploration = "completed";
  m.progress = [...m.progress, progressEvent("p-done", "completed", 20, "QA all done", "completed")];
  const screen = page.getByRole("region", { name: "Vision browser screen" });
  const progressRegion = page.getByRole("region", { name: "Advisory session progress", includeHidden: true });
  let ok1 = false;
  for (let i = 0; i < 60 && !ok1; i++) { await page.clock.runFor(500); await settle(page); ok1 = (await screen.getByText("Session stopped · last saved screen").isVisible()) && ((await progressRegion.textContent()) ?? "").includes("Saved progress"); }
  expect(ok1).toBe(true);
  await expect(timelineLog(page)).toContainText("QA all done");
  await expect(logTab(page)).toHaveAttribute("aria-selected", "true");
  await expect(panelOf(page)).toContainText("Exploration started");
  await expect(page.getByRole("region", { name: "Advisory session progress" })).toBeHidden();
  await page.getByRole("tab", { name: "Progress", exact: true }).click();
  await expect(page.getByRole("region", { name: "Advisory session progress" })).toContainText("Saved progress");
});

// ---------------------------------------------------------------- (e) keyboard
test("[kbd] Tab reaches the tab list, arrows switch tabs, the scroll area takes focus and scrolls, no aria-live on the list", async ({ page }) => {
  test.setTimeout(90_000);
  await page.setViewportSize({ width: 1280, height: 900 });
  const many = Array.from({ length: 60 }, (_, n) => line(n + 1, { level: n % 7 === 0 ? "error" : n % 5 === 0 ? "warn" : "info", message: `Keyboard line ${n + 1}` }));
  await mockApp(page, "light", { logs: () => ok(many) });
  await page.goto(`${dashboard}/agent?vision=${sid}`);
  await summaryOf(page).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("tablist", { name: "Technical detail views" })).toBeVisible();
  const active = () => page.evaluate(() => { const a = document.activeElement as HTMLElement | null; return a ? `${a.tagName.toLowerCase()}|${a.getAttribute("role") ?? ""}|${a.getAttribute("aria-label") ?? ""}|${(a.textContent ?? "").trim().slice(0, 20)}` : "none"; });
  const trail: string[] = [];
  let presses = 0;
  while (presses < 15) { await page.keyboard.press("Tab"); presses++; const now = await active(); trail.push(now); if (now.includes("|tab|")) break; }
  record("kbd-trail-to-tabs", { presses, trail });
  expect(trail.at(-1)).toContain("|tab||Progress");
  await page.keyboard.press("ArrowRight");
  await expect(logTab(page)).toHaveAttribute("aria-selected", "true");
  expect(await active()).toContain("|tab||Log");
  await expect(panelOf(page)).toContainText("Keyboard line 1");
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByRole("tab", { name: "Progress", exact: true })).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Home");
  expect(await active()).toContain("|tab||Progress");
  await page.keyboard.press("End");
  expect(await active()).toContain("|tab||Log");
  await expect(logTab(page)).toHaveAttribute("aria-selected", "true");
  const trail2: string[] = [];
  let scrollerFocused = false;
  for (let i = 0; i < 12 && !scrollerFocused; i++) { await page.keyboard.press("Tab"); const now = await active(); trail2.push(now); scrollerFocused = now.includes("Session log lines"); }
  record("kbd-trail-to-scroller", { trail2 });
  expect(scrollerFocused).toBe(true);
  const scroller = page.getByRole("region", { name: "Session log lines" });
  await expect(scroller).toBeFocused();
  const ring = await scroller.evaluate((el) => { const s = getComputedStyle(el); return { boxShadow: s.boxShadow, outlineStyle: s.outlineStyle }; });
  await page.screenshot({ path: path.join(shots, "kbd-scroller-focused-light-1280.png"), fullPage: false });
  expect(ring.boxShadow).not.toBe("none");
  const top0 = await scroller.evaluate((el) => el.scrollTop);
  // Chrome animates keyboard scrolling: wait for it to land before reading scrollTop.
  await page.keyboard.press("Home"); await page.waitForTimeout(900);
  const atTop = await scroller.evaluate((el) => el.scrollTop);
  await page.keyboard.press("PageDown"); await page.waitForTimeout(900);
  const moved = await scroller.evaluate((el) => el.scrollTop);
  const live = await panelOf(page).evaluate((panel) => {
    const list = panel.querySelector("[role=region]")!;
    const own = Array.from(panel.querySelectorAll("[aria-live],[role=log]")).map((el) => el.outerHTML.slice(0, 80));
    const ancestor = list.closest("[aria-live],[role=status],[role=alert],[role=log]");
    const statusEls = Array.from(panel.querySelectorAll("[role=status]")).map((el) => (el.textContent ?? "").trim().slice(0, 60));
    return { own, ancestorLive: ancestor ? ancestor.outerHTML.slice(0, 80) : null, statusEls, tabpanel: !!list.closest("[role=tabpanel]"), tabpanelLabel: list.closest("[role=tabpanel]")?.getAttribute("aria-labelledby") ?? null };
  });
  record("kbd-scroller", { ring, top0, atTop, afterPageDown: moved, live });
  expect(moved).toBeGreaterThan(atTop);
  expect(live.own).toEqual([]);
  expect(live.ancestorLive).toBeNull();
  expect(live.tabpanel).toBe(true);
  expect(live.statusEls.length).toBeGreaterThanOrEqual(1);
  expect(live.statusEls.filter((text) => text.startsWith("Showing"))).toHaveLength(1);
});

// ---------------------------------------------------------------- (f) contrast
for (const theme of ["light", "dark"] as const) test(`[contrast] level labels and row text meet 4.5:1 (${theme})`, async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await mockApp(page, theme, { logs: () => ok(mixed) });
  await openLog(page);
  await expect(panelOf(page)).toContainText("Exploration started");
  const rows = await panelOf(page).evaluate(() => {
    const canvas = document.createElement("canvas"); canvas.width = canvas.height = 1;
    const cx = canvas.getContext("2d", { willReadFrequently: true })!;
    const rgba = (css: string): [number, number, number, number] => {
      const draw = (base: string) => { cx.clearRect(0, 0, 1, 1); cx.fillStyle = base; cx.fillRect(0, 0, 1, 1); cx.fillStyle = css; cx.fillRect(0, 0, 1, 1); return cx.getImageData(0, 0, 1, 1).data; };
      const w = draw("#ffffff"); const b = draw("#000000");
      const alpha = Math.min(1, Math.max(0, 1 - ((w[0] - b[0]) + (w[1] - b[1]) + (w[2] - b[2])) / (3 * 255)));
      return alpha === 0 ? [0, 0, 0, 0] : [b[0] / alpha, b[1] / alpha, b[2] / alpha, alpha];
    };
    const over = (top: number[], below: number[]) => [0, 1, 2].map((i) => top[3] * top[i] + (1 - top[3]) * below[i]);
    const effectiveBg = (el: Element) => { const layers: number[][] = []; for (let e: Element | null = el; e; e = e.parentElement) { const c = rgba(getComputedStyle(e).backgroundColor); if (c[3] > 0) layers.push(c); if (c[3] >= 0.999) break; } let acc = [255, 255, 255]; for (const layer of layers.reverse()) acc = over(layer, acc); return acc; };
    const lum = (c: number[]) => { const f = c.map((v) => { const s = v / 255; return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; }); return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]; };
    const ratio = (a: number[], b: number[]) => { const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x); return (hi + 0.05) / (lo + 0.05); };
    const measure = (el: Element) => { const bg = effectiveBg(el); const fgc = rgba(getComputedStyle(el).color); const fg = over(fgc, bg); return { fg: fg.map(Math.round), bg: bg.map(Math.round), ratio: Math.round(ratio(fg, bg) * 100) / 100 }; };
    const out: Record<string, unknown>[] = [];
    for (const li of Array.from(document.querySelectorAll("[data-testid=session-log] li"))) {
      const badge = li.children[1]; const label = (badge.textContent ?? "").trim();
      out.push({ part: `level label "${label}"`, rawLevel: li.children[3]?.textContent, text: label, fontSize: getComputedStyle(badge).fontSize, ...measure(badge) });
      out.push({ part: `time (${label} row)`, ...measure(li.children[0]) });
      out.push({ part: `service (${label} row)`, ...measure(li.children[2]) });
      out.push({ part: `message (${label} row)`, ...measure(li.children[4]) });
    }
    return out;
  });
  record(`contrast-${theme}`, rows);
  const labels = rows.filter((row) => String(row.part).startsWith("level label"));
  expect(new Set(labels.map((row) => row.text)).size).toBeGreaterThanOrEqual(4);
  for (const row of labels) expect.soft(row.ratio as number, `${row.part} ${theme}`).toBeGreaterThanOrEqual(4.5);
  for (const row of rows.filter((r) => !String(r.part).startsWith("level label"))) expect.soft(row.ratio as number, `${row.part} ${theme}`).toBeGreaterThanOrEqual(4.5);
});

// ---------------------------------------------------------------- (g) filters, search, copy, server-side level
const vn: LogLine[] = [
  line(1, { service: "control-plane", event: "vision.exploration.started", message: "Bắt đầu phiên khám phá" }),
  line(2, { service: "worker", event: "vision.operation.completed", message: "Mở trang Đăng nhập thành công", fields: { duration_ms: 842 } }),
  line(3, { level: "warning", service: "worker", event: "vision.retry", message: "Đăng nhập thất bại, thử lại", fields: { reason: "timeout", attempt: 2 } }),
  line(4, { level: "error", service: "worker", event: "vision.operation.failure_stage", message: "Không tìm thấy nút Gửi" }),
  line(5, { level: "debug", service: "codex-bridge", event: "codex.poll", message: "poll tick" }),
  line(6, { level: "critical", service: "control-plane", event: "vision.fatal", message: "Lỗi nghiêm trọng" }),
  line(7, { service: "worker", event: "vision.note", message: "Tìm kiếm (regex) [a-z]+ .* literal" }),
];
test("[filter] level, service, Vietnamese search, Clear filters and the Showing N of M count", async ({ page }) => {
  test.setTimeout(90_000);
  await mockApp(page, "light", { exploration: "completed", logs: () => ok(vn) });
  await openLog(page);
  const panel = panelOf(page);
  const count = (shown: number) => expect(panel.getByRole("status").filter({ hasText: `Showing ${shown} of 7 loaded lines` })).toBeVisible();
  const search = panel.getByRole("searchbox", { name: "Search log lines" });
  const level = panel.getByRole("combobox", { name: "Minimum level" });
  const service = panel.getByRole("combobox", { name: "Service" });
  const results: Record<string, number> = {};
  const rowsNow = async () => panel.getByRole("listitem").count();
  await count(7);
  await expect(panel.getByRole("button", { name: "Clear filters" })).toHaveCount(0);
  await level.selectOption({ label: "Warnings and errors" }); await count(3); results["level warn+error"] = await rowsNow();
  await level.selectOption({ label: "Errors only" }); await count(2); results["level error (error + critical)"] = await rowsNow();
  await level.selectOption({ label: "All levels" });
  expect(await service.locator("option").allTextContents()).toEqual(["All services", "codex-bridge", "control-plane", "worker"]);
  await service.selectOption("worker"); await count(4); results["service worker"] = await rowsNow();
  await level.selectOption({ label: "Warnings and errors" }); await count(2); results["worker + warn/error"] = await rowsNow();
  await panel.getByRole("button", { name: "Clear filters" }).click();
  await count(7);
  await expect(level).toHaveValue("all"); await expect(service).toHaveValue(""); await expect(search).toHaveValue("");
  const queries: [string, number][] = [
    ["đăng nhập", 2], ["ĐĂNG NHẬP", 2], ["đa\u0306ng nha\u0302\u0323p", 2], ["Đăng Nhập", 2], ["dang nhap", 0], ["timeout", 1], ["TIMEOUT", 1], ["842", 1],
    ["vision.retry", 1], ["[a-z]+", 1], [".*", 1], ["(", 1], ["\\", 0], ["  đăng nhập  ", 2], ["zzz-không-có", 0],
  ];
  for (const [query, expected] of queries) {
    await search.fill(query);
    await page.waitForTimeout(400);
    const shownText = (await panel.getByRole("status").filter({ hasText: "Showing" }).first().textContent()) ?? "";
    const rows = await rowsNow();
    results[`search ${JSON.stringify(query)}`] = rows;
    results[`status ${JSON.stringify(query)}`] = shownText as unknown as number;
    expect.soft(rows, `search ${JSON.stringify(query)} (${shownText})`).toBe(expected);
    if (expected === 0) await expect.soft(panel.getByText("No log line matches the current filters.")).toBeVisible();
  }
  await search.fill("");
  await count(7);
  record("filter-results", results);
});

test("[filter] Copy NDJSON copies exactly the lines on screen, in order, with their fields", async ({ page }) => {
  await page.addInitScript(() => {
    const copied: string[] = [];
    Object.defineProperty(window, "__copied", { value: copied });
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: async (text: string) => { copied.push(text); } } });
  });
  await mockApp(page, "light", { exploration: "completed", logs: () => ok(vn) });
  await openLog(page);
  const panel = panelOf(page);
  const read = () => page.evaluate(() => (window as unknown as { __copied: string[] }).__copied);
  await panel.getByRole("button", { name: "Copy NDJSON" }).click();
  await expect(panel.getByRole("status").filter({ hasText: "Copied" })).toBeVisible();
  let copied = await read();
  expect(copied[0].split("\n").map((row) => JSON.parse(row))).toEqual(vn);
  await panel.getByRole("combobox", { name: "Service" }).selectOption("worker");
  await panel.getByRole("searchbox", { name: "Search log lines" }).fill("đăng nhập");
  await expect(panel.getByRole("status").filter({ hasText: "Showing 2 of 7 loaded lines" })).toBeVisible();
  await panel.getByRole("button", { name: "Copy NDJSON" }).click();
  await expect.poll(async () => (await read()).length).toBe(2);
  copied = await read();
  const rows = copied[1].split("\n").map((row) => JSON.parse(row) as LogLine);
  record("filter-copy", { firstCopyLines: copied[0].split("\n").length, secondCopyIds: rows.map((row) => row.id) });
  expect(rows.map((row) => row.id)).toEqual(["qa-2", "qa-3"]);
  expect(rows[1].fields).toEqual({ reason: "timeout", attempt: 2 });
  await panel.getByRole("searchbox", { name: "Search log lines" }).fill("zzz");
  await expect(panel.getByRole("button", { name: "Copy NDJSON" })).toBeDisabled();
});

test("[filter] Copy failure is reported without breaking the panel", async ({ page }) => {
  await page.addInitScript(() => { Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: async () => { throw new Error("denied"); } } }); });
  await mockApp(page, "light", { exploration: "completed", logs: () => ok(vn) });
  await openLog(page);
  await panelOf(page).getByRole("button", { name: "Copy NDJSON" }).click();
  await expect(panelOf(page).getByRole("status").filter({ hasText: "Copy failed" })).toBeVisible();
  await expect(panelOf(page)).toContainText("Bắt đầu phiên khám phá");
});

test("[filter] truncated page: Warnings and errors only asks the server for min_level=warn (no after), Load all levels undoes it", async ({ page }) => {
  const m = await mockApp(page, "light", { exploration: "completed", logs: (url) => url.searchParams.get("min_level") === "warn" ? ok(vn.filter((l) => ["warning", "error", "critical"].includes(l.level)), { truncated: false }) : ok(vn, { truncated: true }) });
  await openLog(page);
  const panel = panelOf(page);
  await expect(panel).toContainText("Showing the latest 7 lines. Older lines of this session are not shown.");
  await panel.getByRole("button", { name: "Warnings and errors only" }).click();
  await expect.poll(() => m.logRequests.length).toBe(2);
  const warn = m.logRequests[1];
  record("filter-server-level", { first: m.logRequests[0].search, second: warn.search });
  expect(warn.searchParams.get("min_level")).toBe("warn");
  expect(warn.searchParams.has("after")).toBe(false);
  expect(warn.searchParams.get("limit")).toBe("1000");
  await expect(panel.getByRole("status").filter({ hasText: "Showing 3 of 3 loaded lines" })).toBeVisible();
  await expect(panel).toContainText("Only warnings and errors were loaded.");
  await expect(panel.getByRole("button", { name: "Warnings and errors only" })).toHaveCount(0);
  await panel.getByRole("button", { name: "Load all levels" }).click();
  await expect.poll(() => m.logRequests.length).toBe(3);
  expect(m.logRequests[2].searchParams.has("min_level")).toBe(false);
  await expect(panel.getByRole("status").filter({ hasText: "Showing 7 of 7 loaded lines" })).toBeVisible();
});

// ---------------------------------------------------------------- error / edge paths
test("[edge] 403 on refresh clears the lines, says so, stops asking; a 503 on the first load shows Retry and recovers", async ({ page }) => {
  test.setTimeout(150_000);
  await page.clock.install({ time: clockStart });
  const m = await mockApp(page, "light", { logs: (_u, n) => n === 1 ? ok(mixed) : { status: 403, json: { detail: "Forbidden" } } });
  await openLog(page);
  await expect(panelOf(page)).toContainText("Exploration started");
  await freeze(page);
  await advance(page, 15_000);
  await expect(panelOf(page).getByRole("alert")).toContainText("You do not have access to this session's log.");
  await expect(panelOf(page)).not.toContainText("Exploration started");
  await expect(panelOf(page).getByRole("status").filter({ hasText: "Showing 0 of 0 loaded lines" })).toBeVisible();
  await advance(page, 60_000);
  record("edge-403", { requests: m.logRequests.length });
  expect(m.logRequests).toHaveLength(2);
});

test("[edge] network failure (no reply) on the first load shows a retryable message", async ({ page }) => {
  const m = await mockApp(page, "light", { exploration: "completed" });
  let first = true;
  await page.route("**/api/v1/vision/explorations/*/logs*", async (route) => { if (first) { first = false; await route.abort("connectionreset"); } else await route.fallback(); });
  await openLog(page);
  const alert = panelOf(page).getByRole("alert");
  await expect(alert).toContainText("Could not reach the server. Check your connection and try again.");
  await alert.getByRole("button", { name: "Retry" }).click();
  await expect(panelOf(page)).toContainText("Exploration started");
  expect(m.logRequests.length).toBe(1);
});

test("[edge] 504 and unknown 500 messages, 422 is not retryable", async ({ page }) => {
  for (const [status, text, retry] of [[504, "The log store took too long to answer.", true], [500, "The log could not be loaded.", true], [422, "The log request was not valid.", false]] as const) {
    const fresh = await page.context().newPage();
    await mockApp(fresh, "light", { exploration: "completed", logs: () => ({ status, json: { detail: "x" } }) });
    await openLog(fresh);
    await expect(panelOf(fresh).getByRole("alert")).toContainText(text);
    await expect(panelOf(fresh).getByRole("alert").getByRole("button", { name: "Retry" })).toHaveCount(retry ? 1 : 0);
    await fresh.close();
  }
});

test("[edge] 1000 lines render in a few seconds and the page keeps working; the very long line stays inside 400 px", async ({ page }) => {
  test.setTimeout(120_000);
  await page.setViewportSize({ width: 400, height: 900 });
  const big = Array.from({ length: 1000 }, (_, n) => line(n + 1, { level: (["info", "warn", "error", "debug"] as const)[n % 4], message: n === 500 ? "Rất dài ".repeat(400) + longToken : `Dòng ${n + 1}: Đăng nhập thất bại`, fields: { n } }));
  const m = await mockApp(page, "light", { exploration: "completed", logs: () => ok(big, { truncated: true }) });
  await page.goto(`${dashboard}/agent?vision=${sid}`);
  await summaryOf(page).click();
  const t0 = Date.now();
  await logTab(page).click();
  await expect(panelOf(page).getByRole("status").filter({ hasText: "Showing 1000 of 1000 loaded lines" })).toBeVisible({ timeout: 30_000 });
  const renderMs = Date.now() - t0;
  const search = panelOf(page).getByRole("searchbox", { name: "Search log lines" });
  const t1 = Date.now();
  await search.fill("đăng nhập thất bại");
  await expect(panelOf(page).getByRole("status").filter({ hasText: /Showing 999 of 1000/ })).toBeVisible({ timeout: 30_000 });
  const filterMs = Date.now() - t1;
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  record("edge-1000-lines", { renderMs, filterMs, docOverflowsX: overflow, requests: m.logRequests.length });
  expect(overflow).toBe(false);
  expect(renderMs).toBeLessThan(10_000);
  await expect(panelOf(page).getByText("Showing the latest 1000 lines. Older lines of this session are not shown.")).toBeVisible();
});

for (const theme of ["light", "dark"] as const) test(`[edge] disabled Copy NDJSON looks disabled (${theme}, 400px)`, async ({ page }) => {
  await page.setViewportSize({ width: 400, height: 900 });
  await mockApp(page, theme, { exploration: "completed", logs: () => ok([]) });
  await openLog(page);
  const button = panelOf(page).getByRole("button", { name: "Copy NDJSON" });
  await expect(button).toBeDisabled();
  await page.waitForTimeout(600);
  const style = await button.evaluate((el) => { const s = getComputedStyle(el); return { opacity: s.opacity, color: s.color, pointerEvents: s.pointerEvents }; });
  record(`disabled-copy-${theme}`, style);
  expect(Number(style.opacity)).toBeLessThan(1);
});
