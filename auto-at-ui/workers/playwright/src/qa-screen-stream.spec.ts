import { createServer, request as httpRequest, type ClientRequest, type IncomingMessage, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { randomUUID } from "node:crypto";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium, expect, test, type Browser, type Page } from "@playwright/test";
import { visualHttpHandler } from "./vision-http.js";
import { VisualOperationWorker, type OperationResult } from "./vision-operations.js";
import type { VisualWorkerIdentity } from "./vision-contract.js";

// QA for the live screen stream: HTTP framing, scope, viewer limit, disconnect, frame rate, and no effect on actions.
test.setTimeout(120_000);
const SECRET = "qa-stream-secret";
const BOUNDARY = "auto-at-frame";

let site: Server, origin: string, clicks: string[];
test.beforeAll(async () => {
  clicks = [];
  site = createServer((req, res) => {
    const path = (req.url ?? "").split("?")[0];
    if (path.startsWith("/click/")) { clicks.push(path.slice(7)); res.writeHead(204).end(); return; }
    const animated = path === "/anim";
    res.writeHead(200, { "content-type": "text/html" });
    res.end(`<!doctype html><body style="margin:0;position:relative;height:720px">
      <button id="b" style="position:absolute;left:60px;top:80px;width:100px;height:40px" onclick="fetch('/click/${animated ? "anim" : "still"}')">Press</button>
      <div id="box" style="position:absolute;left:300px;top:200px;width:200px;height:200px;background:#336"></div>
      ${animated ? `<script>let n=0;(function tick(){document.querySelector('#box').style.transform='translateX('+((++n)%100)+'px)';
        document.querySelector('#box').style.background='hsl('+(n*7%360)+',60%,50%)';requestAnimationFrame(tick)})()</script>` : ""}</body>`);
  });
  await new Promise<void>((resolve) => site.listen(0, "127.0.0.1", resolve));
  origin = `http://127.0.0.1:${(site.address() as AddressInfo).port}`;
});
test.afterAll(async () => { site.closeAllConnections(); await new Promise<void>((resolve) => site.close(() => resolve())); });

function identityOf(): VisualWorkerIdentity {
  return { contract_version: "v4", tenant_id: "qa-tenant", project_id: randomUUID(), session_id: randomUUID(), fencing_token: 1 };
}
const openBody = (identity: VisualWorkerIdentity, path: string, extra: object = {}) => ({ ...identity,
  target_url: origin + path, allowed_origins: [origin], deadline: new Date(Date.now() + 120_000).toISOString(),
  max_session_seconds: 120, max_states: 20, max_hops: 10, max_screenshot_bytes: 1_000_000, ...extra });

// ---- HTTP level -------------------------------------------------------------------------------------------------
type Http = { url: string; close: () => Promise<void>; root: string };
async function startHttp(): Promise<Http> {
  const root = await mkdtemp(join(tmpdir(), "auto-at-qa-stream-"));
  const handler = visualHttpHandler(root, () => SECRET);
  const server = createServer((req, res) => { void handler(req, res); });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  return { url: `http://127.0.0.1:${(server.address() as AddressInfo).port}/visual-explorations`, root,
    close: async () => { server.closeAllConnections(); await new Promise<void>((resolve) => server.close(() => resolve())); await rm(root, { recursive: true, force: true }); } };
}
const secretHeaders = { "x-auto-at-vision-worker-secret": SECRET, "content-type": "application/json" };
const scopeOf = (identity: VisualWorkerIdentity, over: Record<string, string> = {}) => ({ "x-auto-at-vision-worker-secret": SECRET,
  "x-auto-at-vision-tenant-id": identity.tenant_id, "x-auto-at-vision-project-id": identity.project_id,
  "x-auto-at-vision-fencing-token": String(identity.fencing_token), ...over });

type Reader = { req: ClientRequest; res: IncomingMessage; bytes: () => Buffer; ended: Promise<void>; stamps: number[]; parts: () => Buffer[] };
function openStream(http: Http, identity: VisualWorkerIdentity, headers: Record<string, string>): Promise<Reader> {
  return new Promise((resolve, reject) => {
    const req = httpRequest(`${http.url}/${identity.session_id}/screen-stream`, { headers }, (res) => {
      // Incremental reader: cuts every part by Content-Length exactly as a client must, checking the framing as it goes.
      let buffer = Buffer.alloc(0), opened = false;
      const frames: Buffer[] = [], stamps: number[] = [], raw: Buffer[] = [];
      const tail = Buffer.from(`\r\n--${BOUNDARY}\r\n`), opening = Buffer.from(`--${BOUNDARY}\r\n`);
      const ended = new Promise<void>((done) => { res.on("end", done); res.on("close", done); });
      res.on("data", (chunk: Buffer) => {
        raw.push(chunk); buffer = Buffer.concat([buffer, chunk]);
        if (!opened) { if (buffer.length < opening.length) return; expect(buffer.subarray(0, opening.length).toString("latin1")).toBe(opening.toString("latin1")); buffer = buffer.subarray(opening.length); opened = true; }
        for (;;) {
          const head = buffer.indexOf("\r\n\r\n");
          if (head < 0) return;
          const text = buffer.subarray(0, head).toString("latin1");
          const length = /content-length: (\d+)/i.exec(text);
          if (!length) throw new Error("part without length: " + text);
          const size = Number(length[1]);
          if (buffer.length < head + 4 + size + tail.length) return;
          if (!text.includes("Content-Type: image/jpeg")) throw new Error("bad part header: " + text);
          if (buffer.subarray(head + 4 + size, head + 4 + size + tail.length).toString("latin1") !== tail.toString("latin1")) throw new Error("part not followed by boundary");
          frames.push(Buffer.from(buffer.subarray(head + 4, head + 4 + size))); stamps.push(Date.now());
          buffer = buffer.subarray(head + 4 + size + tail.length);
        }
      });
      resolve({ req, res, bytes: () => Buffer.concat(raw), ended, stamps, parts: () => frames });
    });
    req.on("error", reject);
    req.end();
  });
}
const waitFor = async (check: () => boolean, ms: number) => { const end = Date.now() + ms; while (!check()) { if (Date.now() > end) throw new Error("timeout"); await new Promise((r) => setTimeout(r, 50)); } };

// The session starts on a blank page; a setup `navigate` operation loads the target, as the control plane does.
async function openOverHttp(http: Http, path = "/still") {
  const identity = identityOf();
  const response = await fetch(http.url, { method: "POST", headers: secretHeaders, body: JSON.stringify(openBody(identity, path)) });
  expect(response.status).toBe(200);
  const opened = await response.json() as { state_fingerprint: string };
  const prepare = await fetch(`${http.url}/${identity.session_id}/operations/prepare`, { method: "POST", headers: secretHeaders,
    body: JSON.stringify({ ...identity, operation_id: randomUUID(), purpose: "setup", action: { kind: "navigate" },
      expected_state_fingerprint: opened.state_fingerprint, state_id: randomUUID(), proposal_id: randomUUID() }) });
  expect(prepare.status).toBe(200);
  const prepared = await prepare.json() as OperationResult;
  const before = prepared.frames.find((frame) => frame.role === "before")!;
  const execute = await fetch(`${http.url}/${identity.session_id}/operations/${prepared.operation.id}/execute`, { method: "POST", headers: secretHeaders,
    body: JSON.stringify({ ...identity, operation_id: prepared.operation.id, prepared_handle: prepared.prepared_handle,
      before_persisted: true, before_frame_id: before.id, before_checksum: before.checksum }) });
  expect(execute.status).toBe(200);
  expect(((await execute.json()) as OperationResult).operation.status).toBe("completed");
  return identity;
}

test("HTTP: framing, auth, scope, unknown session, viewer limit, disconnect and session close", async () => {
  const http = await startHttp();
  const identity = await openOverHttp(http);
  const base = `${http.url}/${identity.session_id}/screen-stream`;
  try {
    // 401 without the secret, JSON 422 for another tenant / fencing token / unknown session; none is a stream.
    expect((await fetch(base)).status).toBe(401);
    expect((await fetch(base, { headers: { "x-auto-at-vision-worker-secret": "wrong" } })).status).toBe(401);
    for (const over of [{ "x-auto-at-vision-tenant-id": "other" }, { "x-auto-at-vision-fencing-token": "2" }] as Record<string, string>[]) {
      const response = await fetch(base, { headers: scopeOf(identity, over) });
      expect(response.status).toBe(422);
      expect(response.headers.get("content-type")).toContain("application/json");
      expect(await response.json()).toHaveProperty("detail");
    }
    const unknown = identityOf();
    const missing = await fetch(`${http.url}/${unknown.session_id}/screen-stream`, { headers: scopeOf(unknown) });
    expect(missing.status).toBe(422);
    expect(await missing.json()).toEqual({ detail: "session_unavailable" });
    const method = await fetch(base, { method: "POST", headers: scopeOf(identity), body: "{}" });
    expect(method.headers.get("content-type") ?? "").not.toContain("multipart");

    // Good stream: headers, opening boundary, whole JPEGs with matching lengths.
    const first = await openStream(http, identity, scopeOf(identity));
    expect(first.res.statusCode).toBe(200);
    expect(first.res.headers["content-type"]).toBe(`multipart/x-mixed-replace; boundary=${BOUNDARY}`);
    expect(first.res.headers["cache-control"]).toBe("no-store");
    await waitFor(() => first.parts().length >= 1, 10_000);
    const body = first.bytes();
    expect(body.subarray(0, 17).toString("latin1")).toBe(`--${BOUNDARY}\r\n`);
    for (const jpeg of first.parts()) {
      expect(jpeg.subarray(0, 3).toString("hex")).toBe("ffd8ff");
      expect(jpeg.subarray(-2).toString("hex")).toBe("ffd9");
    }

    // Viewer limit: 4 allowed, a 5th is refused as JSON, and a slot is free again after the connections close.
    const viewers = [first, await openStream(http, identity, scopeOf(identity)), await openStream(http, identity, scopeOf(identity)),
      await openStream(http, identity, scopeOf(identity))];
    for (const viewer of viewers) expect(viewer.res.statusCode).toBe(200);
    const fifth = await fetch(base, { headers: scopeOf(identity) });
    expect(fifth.status).toBe(422);
    expect(await fifth.json()).toEqual({ detail: "session_busy" });
    for (const viewer of viewers) viewer.req.destroy();
    await new Promise((r) => setTimeout(r, 500));
    const again: Reader[] = [];
    for (let i = 0; i < 4; i += 1) { again.push(await openStream(http, identity, scopeOf(identity))); expect(again[i].res.statusCode).toBe(200); }
    for (const viewer of again) await waitFor(() => viewer.parts().length >= 1, 10_000);

    // Closing the session ends every stream cleanly.
    const closing = await fetch(`${http.url}/${identity.session_id}`, { method: "DELETE", headers: scopeOf(identity) });
    expect(closing.status).toBe(200);
    await Promise.race([Promise.all(again.map((viewer) => viewer.ended)), new Promise((_, no) => setTimeout(() => no(new Error("stream hung after close")), 10_000))]);
    for (const viewer of again) expect(viewer.res.complete).toBe(true);
  } finally { await http.close(); }
});

test("HTTP: stopped viewers stop the screencast, so a fresh viewer after all left gets a new first frame", async () => {
  const http = await startHttp();
  const identity = await openOverHttp(http);
  try {
    const one = await openStream(http, identity, scopeOf(identity));
    await waitFor(() => one.parts().length >= 1, 10_000);
    one.req.destroy();
    await one.ended;
    await new Promise((r) => setTimeout(r, 1500));
    const two = await openStream(http, identity, scopeOf(identity));
    expect(two.res.statusCode).toBe(200);
    await waitFor(() => two.parts().length >= 1, 10_000);
  } finally { await http.close(); }
});

test("HTTP: a changing page is capped near 20 frames per second", async () => {
  const http = await startHttp();
  const moving = await openOverHttp(http, "/anim");
  try {
    const fast = await openStream(http, moving, scopeOf(moving));
    await waitFor(() => fast.parts().length >= 1, 10_000);
    const start = fast.parts().length, t0 = Date.now();
    await new Promise((r) => setTimeout(r, 4000));
    const rate = (fast.parts().length - start) / ((Date.now() - t0) / 1000);
    console.log(`QA animated page: ${rate.toFixed(1)} frames/s`);
    expect(rate).toBeGreaterThan(3);
    expect(rate).toBeLessThanOrEqual(22);
    fast.req.destroy();
  } finally { await http.close(); }
});

test("HTTP: a still page sends a keepalive about every 2 s", async () => {
  const http = await startHttp();
  const still = await openOverHttp(http, "/still");
  try {
    const quiet = await openStream(http, still, scopeOf(still));
    await waitFor(() => quiet.parts().length >= 1, 10_000);
    await new Promise((r) => setTimeout(r, 1200)); // let load-time repaints settle
    const base = quiet.parts().length, t1 = Date.now();
    await new Promise((r) => setTimeout(r, 7000));
    const count = quiet.parts().length - base, elapsed = (Date.now() - t1) / 1000;
    console.log(`QA still page: ${count} frames in ${elapsed.toFixed(1)}s`);
    expect(count).toBeGreaterThanOrEqual(2);
    expect(count).toBeLessThanOrEqual(5);
    quiet.req.destroy();
  } finally { await http.close(); }
});

// ---- Operation level --------------------------------------------------------------------------------------------
async function session(path: string) {
  const root = await mkdtemp(join(tmpdir(), "auto-at-qa-stream-op-"));
  let browser!: Browser;
  const worker = new VisualOperationWorker(root, async (options) => { browser = await chromium.launch(options); return browser; });
  const identity = identityOf();
  const opened = await worker.open(openBody(identity, path) as never);
  let current = opened.state_fingerprint;
  const page: Page = browser.contexts()[0].pages()[0];
  const command = (action: object, extra: object = {}) => ({ ...identity, operation_id: randomUUID(), purpose: "explore", action,
    expected_state_fingerprint: current, state_id: randomUUID(), proposal_id: randomUUID(), ...extra });
  const run = async (action: object, extra: object = {}): Promise<OperationResult> => {
    const prepared = await worker.prepare(command(action, extra) as never);
    expect(prepared.operation.status, prepared.operation.outcome_code ?? "").toBe("prepared");
    const before = prepared.frames.find((frame) => frame.role === "before")!;
    const result = await worker.execute({ ...identity, operation_id: prepared.operation.id, prepared_handle: prepared.prepared_handle,
      before_persisted: true, before_frame_id: before.id, before_checksum: before.checksum } as never);
    current = result.state_fingerprint ?? current;
    return result;
  };
  return { worker, identity, page, run, root, close: async () => { if (worker.hasSession(identity.session_id)) await worker.close(identity, identity.session_id); await rm(root, { recursive: true, force: true }); } };
}

for (const path of ["/still", "/anim"]) {
  test(`watching does not change what a prepare/execute click does (${path})`, async () => {
    const outcomes: Array<{ status: string; code: unknown; clicked: boolean; sequence: number }> = [];
    for (const watched of [false, true]) {
      const s = await session(path);
      const none = () => undefined;
      const frames: Buffer[] = [];
      const leave = watched ? await s.worker.watchScreen(s.identity, s.identity.session_id, (jpeg) => frames.push(jpeg), none) : none;
      try {
        const setup = await s.run({ kind: "navigate" }, { purpose: "setup", checkpoint_id: randomUUID(), checkpoint_state_id: randomUUID() });
        expect(setup.operation.status).toBe("completed");
        const before = clicks.length;
        const result = await s.run({ kind: "click", x: 110 / 1279, y: 100 / 719 });
        outcomes.push({ status: result.operation.status, code: result.operation.outcome_code ?? null,
          clicked: clicks.length === before + 1 && clicks.at(-1) === path.slice(1), sequence: result.operation.sequence });
        if (watched) expect(frames.length).toBeGreaterThan(0);
      } finally { leave(); await s.close(); }
    }
    console.log(`QA click ${path}: ${JSON.stringify(outcomes)}`);
    expect(outcomes[1]).toEqual(outcomes[0]);
    expect(outcomes[0].status).toBe("completed");
    expect(outcomes[0].clicked).toBe(true);
  });
}

test("a viewer that leaves, and a page that closes by itself, both end the cast without hanging the session", async () => {
  const s = await session("/still");
  try {
    const none = () => undefined;
    let ended = 0;
    const leave = await s.worker.watchScreen(s.identity, s.identity.session_id, none, () => { ended += 1; });
    leave(); leave(); // idempotent
    expect(ended).toBe(1);
    // a new viewer after everyone left starts a new cast
    const frames: Buffer[] = [];
    const again = await s.worker.watchScreen(s.identity, s.identity.session_id, (jpeg) => frames.push(jpeg), none);
    await waitFor(() => frames.length > 0, 10_000);
    again();
  } finally { await s.close(); }
});
