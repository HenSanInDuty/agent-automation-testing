// QA debt F4 (ADR-046 section 9): list items (`li`, `[role=listitem]`) as page text, on pages built here.
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve, sep } from "node:path";
import { chromium, expect, test, type Browser } from "@playwright/test";
import { VisualOperationWorker, type OperationResult } from "./vision-operations.js";
import { canonical, type VisualWorkerIdentity, type VisualWorkerDomObservation } from "./vision-contract.js";

const wrap = (body: string) => `<!doctype html><meta charset="utf-8"><style>body{margin:8px;font:14px sans-serif}</style>${body}`;
const many = (n: number, f: (i: number) => string) => Array.from({ length: n }, (_, i) => f(i)).join("");
const esc = (t: string) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;");
const SAMPLES: { kept: string[]; dropped: string[] } = JSON.parse(
  readFileSync(new URL("./fixtures/qa-debt-li-samples.json", import.meta.url), "utf-8"));
const PAGES: Record<string, string> = {
  // every way a site menu or page chrome can be marked; only "KEEP ..." may come out
  "/chrome": wrap(`<header><div><ul><li>H1 deep</li></ul></div></header>
    <nav aria-label="x"><ul><li>N1</li><li><ul><li>N2 nested</li></ul></li></ul></nav>
    <footer><ul><li>F1</li></ul></footer><menu><li>M1</li></menu>
    <div role="navigation"><ul><li>R-nav</li></ul></div><div role="menu"><div role="listitem">R-menu</div></div>
    <div role="menubar"><ul><li>R-menubar</li></ul></div><div role="banner"><ul><li>R-banner</li></ul></div>
    <div role="contentinfo"><ul><li>R-contentinfo</li></ul></div>
    <main><ul><li>KEEP one</li><li>KEEP two</li></ul><div role="list"><div role="listitem">KEEP role</div></div></main>`),
  "/content": wrap(`<section><article><h2>Danh sách</h2><ul><li>Việc A</li><li>Việc B <button>Xoá</button></li>
    <li style="display:none">Ẩn 1</li><li style="visibility:hidden">Ẩn 2</li><li aria-hidden="true">Ẩn 3</li>
    <li><textarea>riêng tư ghi chú</textarea> Việc C</li><li>   </li><li></li><li><input value="giá-trị-bí-mật"></li></ul></article></section>`),
  "/alert": wrap(`<div role="alert"><ul><li>Lỗi một</li><li>Lỗi hai</li></ul></div><div role="status"><ul><li>Đã lưu mục</li></ul></div>`),
  "/dup": wrap(`<p>Lặp lại</p><ul><li>Lặp lại</li><li>Lặp lại</li><li>Khác</li></ul><h2>Khác</h2>`),
  "/order": wrap(`<ul>${many(30, i => `<li>Mục ${i}</li>`)}</ul>${many(5, i => `<h2>Đề ${i}</h2>`)}${many(19, i => `<p>Đoạn ${i}</p>`)}`),
  "/onlyli": wrap(`<ul>${many(40, i => `<li>Kết quả ${i}</li>`)}</ul>`),
  "/bytes": wrap(`<ul>${many(30, i => `<li>${"ệ".repeat(150)}${i}</li>`)}</ul>`),
  "/flood": wrap(`<ul>${many(3000, i => `<li>Dòng ${i}</li>`)}</ul>`),
  "/samples": wrap(`<ul>${[...SAMPLES.kept, ...SAMPLES.dropped].map(t => `<li>${esc(t)}</li>`).join("")}</ul>`),
};
let server: Server, origin: string;
let worker: VisualOperationWorker, identity: VisualWorkerIdentity, root: string, browser: Browser, current: string;
test.beforeAll(async () => {
  server = createServer((req, res) => { res.setHeader("content-type", "text/html; charset=utf-8");
    const html = PAGES[new URL(req.url ?? "/", "http://x").pathname];
    res.statusCode = html ? 200 : 404; res.end(html ?? "nf"); });
  origin = await new Promise<string>(r => server.listen(0, "127.0.0.1", () => r(`http://127.0.0.1:${(server.address() as AddressInfo).port}`)));
});
test.afterAll(async () => { server.closeAllConnections(); await new Promise<void>(r => server.close(() => r())); });
test.beforeEach(async () => {
  root = await mkdtemp(join(tmpdir(), "auto-at-vision-qadebt-"));
  worker = new VisualOperationWorker(root, async (options) => { browser = await chromium.launch(options); return browser; });
  identity = { contract_version: "v4", tenant_id: "fixture-tenant", project_id: randomUUID(), session_id: randomUUID(), fencing_token: 1 };
});
test.afterEach(async () => {
  if (worker.hasSession(identity.session_id)) await worker.close(identity, identity.session_id).catch(() => undefined);
  const path = resolve(root); expect(path.startsWith(resolve(tmpdir()) + sep) && path.includes("auto-at-vision-qadebt-")).toBe(true);
  await rm(path, { recursive: true, force: true });
});
function navCommand() { return { ...identity, operation_id: randomUUID(), purpose: "setup", action: { kind: "navigate" },
  expected_state_fingerprint: current, state_id: randomUUID(), proposal_id: randomUUID() }; }
async function open(path: string, extra: object = {}) {
  const opened = await worker.open({ ...identity, target_url: origin + path, allowed_origins: [origin],
    deadline: new Date(Date.now() + 120_000).toISOString(), max_session_seconds: 120, max_states: 20, max_hops: 10,
    max_screenshot_bytes: 1_000_000, ...extra });
  current = opened.state_fingerprint;
  const prepared: OperationResult = await worker.prepare(navCommand());
  const before = prepared.frames.find(f => f.role === "before")!;
  const done = await worker.execute({ ...identity, operation_id: prepared.operation.id, prepared_handle: prepared.prepared_handle,
    before_persisted: true, before_frame_id: before.id, before_checksum: before.checksum });
  expect(done.operation.status, done.operation.outcome_code ?? "").toBe("completed");
  current = done.state_fingerprint ?? current; return opened;
}
const AGENT_TEXT = { agent_mode: true, required_capabilities: ["page-text-v1"] };
const observe = (extra: object = {}): Promise<VisualWorkerDomObservation> =>
  worker.observeDom({ ...identity, snapshot_id: randomUUID(), expected_state_fingerprint: current, ...extra });
const items = async (path: string, extra: object = AGENT_TEXT) => { await open(path, extra); return (await observe()).data.observation; };
const pairs = (o: { page_text: Array<{ kind: string; text: string }> }) => o.page_text.map(i => [i.kind, i.text]);

test("QD-W01 li in nav/header/footer/menu or a navigation role is left out, content li kept", async () => {
  const o = await items("/chrome");
  expect(pairs(o)).toEqual([["item", "KEEP one"], ["item", "KEEP two"], ["item", "KEEP role"]]);
});
test("QD-W02 content list: hidden, empty, field values and button text never appear", async () => {
  const o = await items("/content");
  expect(pairs(o)).toEqual([["heading", "Danh sách"], ["item", "Việc A"], ["item", "Việc B"], ["item", "Việc C"]]);
  expect(JSON.stringify(o.page_text)).not.toMatch(/Ẩn|riêng tư|giá-trị|Xoá/); // the button stays an element, not text
});
test("QD-W03 li inside an alert/status region are part of that item, not extra items", async () => {
  const o = await items("/alert");
  expect(o.page_text.every(i => i.kind === "alert" || i.kind === "status")).toBe(true);
  expect(o.page_text.some(i => i.kind === "item")).toBe(false);
  expect(JSON.stringify(o.page_text)).toContain("Lỗi một");
});
test("QD-W04 duplicates across paragraph, heading and li collapse, first kind wins", async () => {
  const o = await items("/dup");
  expect(pairs(o)).toEqual([["heading", "Khác"], ["paragraph", "Lặp lại"]]);
});
test("QD-W05 priority: li come after headings and paragraphs even when first in the document; cap 24 holds", async () => {
  const o = await items("/order");
  expect(o.page_text).toHaveLength(24);
  expect(o.page_text.slice(0, 5).every(i => i.kind === "heading")).toBe(true);
  expect(o.page_text.slice(5, 24).every(i => i.kind === "paragraph")).toBe(true);
  expect(o.page_text.some(i => i.kind === "item")).toBe(false);
  expect(o.page_text_truncated).toBe(true);
});
test("QD-W06 only li: exactly 24 items, document order, truncated", async () => {
  const o = await items("/onlyli");
  expect(o.page_text).toHaveLength(24);
  expect(o.page_text[0]).toEqual({ kind: "item", text: "Kết quả 0" });
  expect(o.page_text[23].text).toBe("Kết quả 23");
  expect(o.page_text_truncated).toBe(true);
});
test("QD-W07 byte budget 4096 holds for long multibyte li", async () => {
  const o = await items("/bytes");
  const bytes = o.page_text.reduce((n, i) => n + Buffer.byteLength(i.text), 0);
  expect(bytes).toBeLessThanOrEqual(4096);
  expect(o.page_text.every(i => [...i.text].length <= 160)).toBe(true);
  expect(o.page_text_truncated).toBe(true);
  expect(Buffer.byteLength(canonical(o))).toBeLessThanOrEqual(65_536);
});
test("QD-W08 3000 li: bounded and fast", async () => {
  await open("/flood", AGENT_TEXT);
  const t0 = Date.now(); const o = (await observe()).data.observation; const ms = Date.now() - t0;
  expect(o.page_text.length).toBeLessThanOrEqual(24); expect(o.page_text_truncated).toBe(true);
  expect(ms).toBeLessThan(15_000);
  console.log("QD flood ms", ms);
});
test("QD-W09 sensitive li are dropped and counted, the rest kept (Python parity list)", async () => {
  const o = await items("/samples");
  expect(o.page_text.map(i => i.text).sort()).toEqual([...SAMPLES.kept].sort());
  expect(o.page_text_skipped).toBe(SAMPLES.dropped.length);
  expect(JSON.stringify(o)).not.toMatch(/hunter|abc123|example\.com|12345678901|x\.vn/);
});
test("QD-W10 without the capability no li text is read", async () => {
  const o = await items("/chrome", { agent_mode: true });
  expect(o).toMatchObject({ page_text: [], page_text_truncated: false, page_text_skipped: 0 });
});
