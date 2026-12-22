// QA (ADR-046 "page text", last group): any other block of text, as kind `paragraph`. Pages are built here; the worker is real.
// Positive pages and their expected items live in fixtures/qa-text-blocks-positive.json, which tests/test_qa_text_blocks_contract.py
// also reads (every expected item must satisfy the Python contract).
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
const fixture = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/${name}`, import.meta.url), "utf-8"));
const POSITIVE: Array<{ name: string; html: string; expected: Array<[string, string]> }> = fixture("qa-text-blocks-positive.json").cases;
const SAMPLES: { kept: string[]; dropped: string[] } = fixture("qa-debt-li-samples.json");
const CONTRACT_SAMPLES: Array<{ text: string; worker_keeps: boolean }> =
  JSON.parse(readFileSync(new URL("../../../packages/contracts/fixtures/vision-page-text-v1/samples.json", import.meta.url), "utf-8")).samples;

const MARK = "ẨNDẤU"; // text that must never come out; the page also carries one visible "KEEP" block
const SR_ONLY = "position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)";
const GIF = "data:image/gif;base64,R0lGODlhAQABAAAAACw=";
// Never read: the page shows (or hides) the marker text, the worker must say only "KEEP".
const NEVER: Record<string, string> = {
  "nav made only of links": `<nav><a href="#">${MARK}1</a> <a href="#">${MARK}2</a></nav><div><div><a href="#">${MARK}3</a></div></div>`,
  "button": `<div><button type="button">${MARK}</button></div><button>${MARK}2</button>`,
  "label": `<label>${MARK} <input></label><div><label for="x">${MARK}2</label></div>`,
  "select and option": `<select><option>${MARK}1</option><optgroup label="g"><option>${MARK}2</option></optgroup></select>`,
  "textarea content": `<textarea>${MARK}</textarea>`,
  "input values": `<input value="${MARK}1"><input type="submit" value="${MARK}2"><input type="button" value="${MARK}3">`,
  "summary": `<details open><summary>${MARK}</summary></details>`,
  "contenteditable div and descendants": `<div contenteditable="true">${MARK}1<div>${MARK}2</div><span>${MARK}3</span></div>`,
  "script style noscript template": `<script>var a="${MARK}1"</script><style>.q{}/*${MARK}2*/</style><noscript>${MARK}3</noscript><template><div>${MARK}4</div></template>`,
  "svg title and text": `<svg width="100" height="40"><title>${MARK}1</title><text x="0" y="20">${MARK}2</text></svg>`,
  "canvas object video audio fallback": `<canvas>${MARK}1</canvas><object>${MARK}2</object><video>${MARK}3</video><audio>${MARK}4</audio>`,
  "iframe content and fallback": `<iframe srcdoc="<div>${MARK}1</div>">${MARK}2</iframe>`,
  "closed shadow root": `<div id="h"></div><script>document.getElementById("h").attachShadow({mode:"closed"}).innerHTML="<div>${MARK}</div>"</script>`,
  "closed details with a block child": `<details><summary>Tóm tắt</summary><div>${MARK}</div></details>`,
  "display none": `<div style="display:none">${MARK}1</div><div style="display:none"><div>${MARK}2</div></div>`,
  "visibility hidden": `<div style="visibility:hidden">${MARK}1</div><div style="visibility:hidden"><div>${MARK}2</div></div>`,
  "opacity 0": `<div style="opacity:0">${MARK}1</div><div style="opacity:0"><div>${MARK}2</div></div>`,
  "aria-hidden on the element": `<div aria-hidden="true">${MARK}</div>`,
  "aria-hidden on an ancestor": `<div aria-hidden="true"><div><div>${MARK}1</div><span>${MARK}2</span></div></div>`,
  "hidden attribute": `<div hidden>${MARK}1</div><div hidden><div>${MARK}2</div></div>`,
  "1px screen-reader-only block": `<div style="${SR_ONLY}">${MARK}1</div><div style="${SR_ONLY}"><div>${MARK}2</div></div>`,
  "parked off-screen left": `<div style="position:absolute;left:-9999px">${MARK}1</div><div style="position:absolute;left:-9999px"><div>${MARK}2</div></div>`,
  "parked off-screen top": `<div style="position:absolute;top:-9999px">${MARK}</div>`,
  "transform off-screen": `<div style="transform:translateX(-9999px)">${MARK}</div>`,
  "zero-height overflow hidden, text directly inside": `<div style="height:0;overflow:hidden">${MARK}</div>`,
  "font-size 0": `<div style="font-size:0">${MARK}</div>`,
  "content-visibility hidden": `<div style="content-visibility:hidden"><div>${MARK}</div></div>`,
  "pseudo-element content": `<style>.q::before{content:"${MARK}1"}.q::after{content:"${MARK}2"}</style><div class="q"></div>`,
  "alt title placeholder aria-label": `<div title="${MARK}1" aria-label="${MARK}2"></div><img alt="${MARK}3" src="${GIF}"><input placeholder="${MARK}4">`,
  "text of li in nav footer header": `<nav><ul><li><div>${MARK}1</div></li><li><a href="#">${MARK}2</a></li></ul></nav><footer><ul><li>${MARK}3</li></ul></footer><header><ul><li>${MARK}4</li></ul></header>`,
  "role=navigation and role=menu li": `<div role="navigation"><ul><li>${MARK}1</li></ul></div><div role="menu"><div role="listitem">${MARK}2</div></div>`,
};
for (const role of ["button", "link", "tab", "menuitem", "option", "checkbox", "radio", "switch", "textbox", "combobox"]) {
  NEVER[`role=${role} div`] = `<div role="${role}">${MARK}</div>`;
}
// Text the user cannot see. QA found the worker read each of these (2026-12-07); `rendered()` in vision-dom.ts now refuses them.
const LEAKS: Record<string, string> = {
  "closed details with text directly inside": `<details><summary>Tóm tắt</summary>${MARK}</details>`,
  "text-indent off-screen": `<div style="text-indent:-9999px;overflow:hidden;width:200px">${MARK}</div>`,
  "inline span moved off-screen with position:relative": `<div>Xin <span style="position:relative;left:-9999px">${MARK}</span> chào</div>`,
  "block child of a zero-height overflow:hidden box": `<div style="height:0;overflow:hidden"><div>${MARK}</div></div>`,
  "block child of a max-height:0 overflow:hidden box": `<div style="max-height:0;overflow:hidden"><div>${MARK}</div></div>`,
  "fully clipped by clip-path": `<div style="clip-path:inset(50%);width:100px;height:20px">${MARK}</div>`,
};
const PAGES: Record<string, string> = {
  "/footer": wrap(POSITIVE[0].html),
  "/priority": wrap(`<div>Lời đầu trang</div><ul><li>Mục danh sách</li></ul><div role="alert">Báo lỗi</div><div role="status">Đã lưu</div>
    <h2>Tiêu đề</h2><p>Đoạn văn</p><div>Lời cuối trang</div>`),
  "/covered": wrap(`<div role="alert"><div>Lỗi một</div></div><div role="status"><span>Ổn rồi</span></div><h2>Tiêu <span>đề</span></h2>
    <div role="heading" aria-level="3">Vai trò tiêu đề</div><p>Đoạn <b>văn</b></p><ul><li>Dòng <div>con</div></li></ul>
    <div role="list"><div role="listitem">Theo vai trò</div></div><div>Ngoài cùng</div>`),
  "/dupp": wrap(`<div>Giống đoạn</div><p>Giống đoạn</p><div>Giống mục</div><ul><li>Giống mục</li></ul><div>Giống tiêu đề</div><h3>Giống tiêu đề</h3>`),
  "/mix": wrap(`${many(30, i => `<div>D${i}</div>`)}<ul>${many(30, i => `<li>L${i}</li>`)}</ul>${many(30, i => `<p>P${i}</p>`)}`),
  "/few": wrap(`${many(10, i => `<div>D${i}</div>`)}${many(10, i => `<p>P${i}</p>`)}`),
  "/flood": wrap(many(3000, i => `<div>Dòng ${i}</div>`)),
  "/long": wrap(`<div>${"lời ".repeat(75).trim()}</div><div>${"ế".repeat(200)}</div>`),
  "/bytes": wrap(many(12, i => `<div>${String(i).padStart(2, "0")}${"ế".repeat(150)}</div>`)),
  "/samples": wrap([...SAMPLES.kept, ...SAMPLES.dropped].map(t => `<div>${esc(t)}</div>`).join("")),
  "/contract-samples": wrap(CONTRACT_SAMPLES.map(s => `<div>${esc(s.text)}</div>`).join("")),
  "/observed-mixed-controls": wrap(`<div><label>NHÃN</label> <span>Địa chỉ</span> <span role="button">NÚT</span> <a href="#">LIÊN KẾT</a></div>`),
  "/observed-field-label": wrap(`<div><label for="f">NHÃN-Ô</label> <span>Địa chỉ</span> <input id="f"></div>`),
  "/observed-contents": wrap(`<div><span style="display:contents">HIỆN-contents</span></div>`),
  "/observed-ce-false": wrap(`<div contenteditable="true"><div contenteditable="false">Đảo chỉ đọc</div></div>`),
  "/observed-open-shadow": wrap(`<div id="h"></div><script>document.getElementById("h").attachShadow({mode:"open"}).innerHTML="<div>Trong shadow mở</div>"</script>`),
};
for (const p of POSITIVE) PAGES[`/pos/${p.name}`] = wrap(p.html);
for (const [i, html] of Object.values(NEVER).entries()) PAGES[`/never/${i}`] = wrap(`${html}<div>KEEP</div>`);
for (const [i, html] of Object.values(LEAKS).entries()) PAGES[`/leak/${i}`] = wrap(`${html}<div>KEEP</div>`);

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
  root = await mkdtemp(join(tmpdir(), "auto-at-vision-qatb-"));
  worker = new VisualOperationWorker(root, async (options) => { browser = await chromium.launch(options); return browser; });
  identity = { contract_version: "v4", tenant_id: "fixture-tenant", project_id: randomUUID(), session_id: randomUUID(), fencing_token: 1 };
});
test.afterEach(async () => {
  if (worker.hasSession(identity.session_id)) await worker.close(identity, identity.session_id).catch(() => undefined);
  const path = resolve(root); expect(path.startsWith(resolve(tmpdir()) + sep) && path.includes("auto-at-vision-qatb-")).toBe(true);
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
const para = (...texts: string[]) => texts.map(t => ["paragraph", t]);

// --- positive -------------------------------------------------------------------------------------------------------------------
for (const c of POSITIVE) {
  test(`QB-P ${c.name}`, async () => {
    const o = await items(`/pos/${c.name}`);
    expect(pairs(o)).toEqual(c.expected);
    expect(o).toMatchObject({ page_text_truncated: false, page_text_skipped: 0 });
  });
}
test("QB-P20 a div directly inside header, nav and footer is read (page chrome is not skipped for this group)", async () => {
  expect(pairs(await items("/pos/div-in-chrome")).length).toBe(3);
});

// --- never read -----------------------------------------------------------------------------------------------------------------
for (const [i, name] of Object.keys(NEVER).entries()) {
  test(`QB-N${String(i).padStart(2, "0")} never read: ${name}`, async () => {
    const o = await items(`/never/${i}`);
    expect(JSON.stringify(o.page_text)).not.toContain(MARK);
    expect(pairs(o)).toEqual(para("KEEP"));
  });
}
for (const [i, name] of Object.keys(LEAKS).entries()) {
  test(`QB-L${i} text the user cannot see is not read: ${name}`, async () => {
    const o = await items(`/leak/${i}`);
    expect(JSON.stringify(o.page_text)).not.toContain(MARK);
  });
}
test("QB-L6 a span with display:contents keeps its visible text", async () => {
  expect(pairs(await items("/observed-contents"))).toEqual(para("HIỆN-contents"));
});
test("QB-O1 in one line: a bare label and a link are part of it, a role=button is not", async () => {
  expect(pairs(await items("/observed-mixed-controls"))).toEqual(para("NHÃN Địa chỉ LIÊN KẾT"));
});
test("QB-O1b a label of a field is the field's name, not part of the line next to it", async () => {
  expect(pairs(await items("/observed-field-label"))).toEqual(para("Địa chỉ"));
});
test("QB-O2 OBSERVED a contenteditable=false island inside an editable region is not read", async () => {
  expect(pairs(await items("/observed-ce-false"))).toEqual([]);
});
test("QB-O3 OBSERVED an open shadow root is not read either", async () => {
  expect(pairs(await items("/observed-open-shadow"))).toEqual([]);
});

// --- covered elements, priority, caps --------------------------------------------------------------------------------------------
test("QB-C01 text inside alert, status, heading, p and li is not repeated as a block item", async () => {
  const o = await items("/covered");
  expect(pairs(o)).toEqual([["alert", "Lỗi một"], ["status", "Ổn rồi"], ["heading", "Tiêu đề"], ["heading", "Vai trò tiêu đề"],
    ["paragraph", "Đoạn văn"], ["item", "Dòng con"], ["item", "Theo vai trò"], ["paragraph", "Ngoài cùng"]]);
});
test("QB-C02 group order: alert, status, heading, p, li, then other blocks (document order inside each)", async () => {
  const o = await items("/priority");
  expect(pairs(o)).toEqual([["alert", "Báo lỗi"], ["status", "Đã lưu"], ["heading", "Tiêu đề"], ["paragraph", "Đoạn văn"],
    ["item", "Mục danh sách"], ["paragraph", "Lời đầu trang"], ["paragraph", "Lời cuối trang"]]);
});
test("QB-C03 a block whose text equals an earlier p, li or heading is not repeated (first kind wins)", async () => {
  expect(pairs(await items("/dupp"))).toEqual([["heading", "Giống tiêu đề"], ["paragraph", "Giống đoạn"], ["item", "Giống mục"]]);
});
test("QB-C04 30 p + 30 li + 30 div: 48 items, all p then li, no block line, truncated", async () => {
  const o = await items("/mix");
  expect(o.page_text).toHaveLength(48);
  expect(o.page_text.slice(0, 30).map(i => [i.kind, i.text])).toEqual(Array.from({ length: 30 }, (_, i) => ["paragraph", `P${i}`]));
  expect(o.page_text.slice(30).map(i => [i.kind, i.text])).toEqual(Array.from({ length: 18 }, (_, i) => ["item", `L${i}`]));
  expect(o.page_text.some(i => i.text.startsWith("D"))).toBe(false);
  expect(o.page_text_truncated).toBe(true);
});
test("QB-C05 10 p + 10 div: all 20 appear, p first, not truncated", async () => {
  const o = await items("/few");
  expect(o.page_text).toHaveLength(20);
  expect(pairs(o)).toEqual(para(...Array.from({ length: 10 }, (_, i) => `P${i}`), ...Array.from({ length: 10 }, (_, i) => `D${i}`)));
  expect(o.page_text_truncated).toBe(false);
});
test("QB-C06 3000 plain div lines: bounded, flagged, small, fast", async () => {
  await open("/flood", AGENT_TEXT);
  const t0 = Date.now(); const o = (await observe()).data.observation; const ms = Date.now() - t0;
  expect(o.page_text.length).toBeLessThanOrEqual(48); expect(o.page_text.length).toBeGreaterThan(0);
  expect(o.page_text_truncated).toBe(true);
  expect(o.page_text[0]).toEqual({ kind: "paragraph", text: "Dòng 0" });
  expect(Buffer.byteLength(canonical(o))).toBeLessThanOrEqual(65_536);
  expect(ms).toBeLessThan(15_000);
  console.log("QB flood ms", ms, "items", o.page_text.length);
});
test("QB-C07 a 300-char line is cut to 160 characters ending with an ellipsis", async () => {
  const o = await items("/long");
  const [cut, wide] = o.page_text.map(i => i.text);
  expect([...cut].length).toBeLessThanOrEqual(160); expect(cut.endsWith("…")).toBe(true); expect(cut.startsWith("lời lời")).toBe(true);
  expect([...wide].length).toBe(160); expect(wide.endsWith("…")).toBe(true);
});
test("QB-C08 byte budget 4096 holds for long multibyte div lines", async () => {
  const o = await items("/bytes");
  expect(o.page_text).toHaveLength(9);
  expect(o.page_text.reduce((n, i) => n + Buffer.byteLength(i.text), 0)).toBeLessThanOrEqual(4096);
  expect(o.page_text.every(i => [...i.text].length <= 160)).toBe(true);
  expect(o.page_text_truncated).toBe(true);
  expect(Buffer.byteLength(canonical(o))).toBeLessThanOrEqual(65_536);
});

// --- sensitive filter -----------------------------------------------------------------------------------------------------------
test("QB-S01 sensitive blocks are dropped and counted, the rest kept (shared li samples)", async () => {
  const o = await items("/samples");
  expect(o.page_text.map(i => i.text).sort()).toEqual([...SAMPLES.kept].sort());
  expect(o.page_text.every(i => i.kind === "paragraph")).toBe(true);
  expect(o.page_text_skipped).toBe(SAMPLES.dropped.length);
  expect(JSON.stringify(o)).not.toMatch(/hunter|abc123|example\.com|12345678901|x\.vn/);
});
test("QB-S02 the contract parity samples (vision-page-text-v1) give the same verdict for a block as for a paragraph", async () => {
  const o = await items("/contract-samples");
  expect(o.page_text.map(i => i.text)).toEqual(CONTRACT_SAMPLES.filter(s => s.worker_keeps).map(s => s.text));
  expect(o.page_text_skipped).toBe(CONTRACT_SAMPLES.filter(s => !s.worker_keeps).length);
});
test("QB-S03 a sensitive part of a line drops the whole line", async () => {
  const sensitive = "Liên hệ <span>a.b@example.com</span> hoặc password: x hoặc 12345678 hoặc https://x.vn";
  PAGES["/s03"] = wrap(`<div>${sensitive}</div><div>An toàn</div>`);
  const o = await items("/s03");
  expect(pairs(o)).toEqual(para("An toàn")); expect(o.page_text_skipped).toBe(1);
});

// --- gating (same matrix as QA-W09 / QD-W10) ------------------------------------------------------------------------------------
test("QB-G01 block text needs agent_mode AND the page-text-v1 capability", async () => {
  const cases: Array<[string, object, boolean]> = [
    ["agent+cap", AGENT_TEXT, true], ["agent only", { agent_mode: true }, false],
    ["cap only", { required_capabilities: ["page-text-v1"] }, false], ["neither", {}, false],
    ["agent+other cap", { agent_mode: true, required_capabilities: ["agent-dom-path-v1", "click-context-v1"] }, false],
    ["agent+cap+owned", { agent_mode: true, required_capabilities: ["owned-test-target-v1", "page-text-v1"] }, true]];
  for (const [label, extra, expectText] of cases) {
    const opened = await open("/footer", extra);
    expect(opened.capabilities, label).toContain("page-text-v1");
    const o = (await observe()).data.observation;
    expect(o.page_text.length > 0, label).toBe(expectText);
    if (!expectText) expect(o).toMatchObject({ page_text: [], page_text_truncated: false, page_text_skipped: 0 });
    else expect(pairs(o), label).toEqual(para("Cấu hình:", "Android 12 / iOS 15, RAM 6GB trở lên"));
    await worker.close(identity, identity.session_id); identity = { ...identity, session_id: randomUUID() };
  }
});
