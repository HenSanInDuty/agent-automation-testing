import { spawn, type ChildProcess } from "node:child_process";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { mkdtemp, rm, symlink, writeFile } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

import { assertAllowedGeneratedSource } from "./contract.js";
import { parseJsonReport, type ParsedTestReport } from "./execute.js";

// Phase 04 of the checklist scan-first plan. The sample spec the control plane renders for a scan
// (`packages/contracts/fixtures/checklist-specs/scan-page.spec.ts`) is run with real Chromium on the
// fixture pages of the page scan, with the same workspace layout the worker uses, and what it notes
// is checked. Case codes S1..S22 are those of `plan/20261223-2140-checklist-scan-first/reports/phase-01/spike.md`.
const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));
const SAMPLE = here("../../../packages/contracts/fixtures/checklist-specs/scan-page.spec.ts");
const FIXTURE_DIR = here("../../../benchmarks/targets/task-ui/");
const WORKER_ROOT = here("../");
const SAMPLE_TARGET = "http://task-target:7300/checklist";
const SENTINELS = ["SENTINEL-JSON-7f3a91", "SENTINEL-BODY-2c58d0", "SENTINEL-QUERY-91be64",
  "SENTINEL-COOKIE-d04e7a", "SENTINEL-HREF-3b6f12"];

type Item = {
  kind: string; role: string | null; name: string; text: string | null; tag: string; region: string;
  within: string | null; visible: boolean; unique: boolean; box: number[]; crop: string | null;
  facts: { cursor: string | null; target: string | null; href_host: string | null; href_path: string | null };
};
type Call = {
  method: string; path: string; status: number; content_type: string | null; kind: string;
  fields: string[]; body_read: boolean;
};
type Note = {
  v: number; viewport: string; w: number; h: number; title: string; scanned: boolean;
  truncated: boolean; dropped: number; unnamed: number; elements: Item[]; requests: Call[];
};
type Scanned = {
  report: ParsedTestReport; records: Record<string, Note>; outline: string | null;
  everything: string; files: string[];
};

let server: ChildProcess | undefined;
let base = "";
const runs = new Map<string, Promise<Scanned>>();
const workspaces: string[] = [];

async function freePort(): Promise<number> {
  return new Promise((done, fail) => {
    const probe = createServer();
    probe.once("error", fail);
    probe.listen(0, "127.0.0.1", () => {
      const { port } = probe.address() as { port: number };
      probe.close(() => done(port));
    });
  });
}

function filesBelow(directory: string, skip: string[] = []): string[] {
  const found: string[] = [];
  for (const entry of readdirSync(directory, { withFileTypes: true })) {
    if (skip.includes(entry.name)) continue;
    const path = join(directory, entry.name);
    if (entry.isDirectory()) found.push(...filesBelow(path, skip));
    else found.push(path);
  }
  return found;
}

function runnerEnv(extra: Record<string, string>): NodeJS.ProcessEnv {
  const kept: NodeJS.ProcessEnv = {};
  for (const [key, value] of Object.entries(process.env)) {
    if (!/^(PW_|PLAYWRIGHT_|TEST_|NODE_OPTIONS|FORCE_COLOR|NO_COLOR)/.test(key)) kept[key] = value;
  }
  return { ...kept, ...extra };
}

async function scanned(path: string): Promise<Scanned> {
  const cached = runs.get(path);
  if (cached) return cached;
  const made = (async (): Promise<Scanned> => {
    const source = readFileSync(SAMPLE, "utf8");
    expect(source).toContain(`const TARGET = ${JSON.stringify(SAMPLE_TARGET)};`);
    const spec = source.replace(JSON.stringify(SAMPLE_TARGET), JSON.stringify(base + path));
    assertAllowedGeneratedSource(spec);
    const workspace = await mkdtemp(join(tmpdir(), "auto-at-scan-"));
    workspaces.push(workspace);
    const outputDir = join(workspace, "test-results");
    const jsonReport = join(workspace, "results.json");
    await writeFile(join(workspace, "generated.spec.ts"), spec);
    await writeFile(join(workspace, "package.json"), "{\"type\":\"module\"}\n");
    await symlink(join(WORKER_ROOT, "node_modules"), join(workspace, "node_modules"), "junction");
    await writeFile(join(workspace, "playwright.config.ts"),
      "import { defineConfig } from '@playwright/test';\n"
      + `export default defineConfig({ testDir: '.', testMatch: 'generated.spec.ts', outputDir: ${JSON.stringify(outputDir)}, `
      + "timeout: 60000, workers: 1, use: { trace: 'retain-on-failure', video: 'retain-on-failure', screenshot: 'off', serviceWorkers: 'block' } });\n");
    const child = spawn(process.execPath,
      [join(WORKER_ROOT, "node_modules", "@playwright/test/cli.js"), "test", "--config=playwright.config.ts", "--reporter=line,json"],
      { cwd: workspace, env: runnerEnv({ PLAYWRIGHT_JSON_OUTPUT_NAME: jsonReport }), stdio: ["ignore", "pipe", "pipe"] });
    const output: Buffer[] = [];
    child.stdout?.on("data", (chunk: Buffer) => output.push(chunk));
    child.stderr?.on("data", (chunk: Buffer) => output.push(chunk));
    await new Promise<void>((done, fail) => { child.once("error", fail); child.once("exit", () => done()); });
    const text = readFileSync(jsonReport, "utf8");
    const report = parseJsonReport(JSON.parse(text));
    if (report === undefined) throw new Error("report not recognised");
    const records: Record<string, Note> = {};
    let outline: string | null = null;
    for (const item of report.tests) {
      const view = item.title.replace("scan@", "");
      const note = item.annotations.filter((a) => a.type === "AUTOAT_SCAN");
      if (note.length === 1) records[view] = JSON.parse(note[0].description) as Note;
      const page = item.annotations.filter((a) => a.type === "AUTOAT_PAGE");
      if (view === "desktop" && page.length === 1) outline = (JSON.parse(page[0].description) as { outline: string }).outline;
    }
    // The text of the run (report, line output) and every file it wrote, but not the browsers' own copy of node_modules.
    const written = filesBelow(workspace, ["node_modules", "generated.spec.ts", "playwright.config.ts"]);
    const everything = [Buffer.concat(output).toString("utf8"), ...written.map((file) => readFileSync(file).toString("latin1"))].join("\n");
    return { report, records, outline, everything, files: written };
  })();
  runs.set(path, made);
  return made;
}

test.describe.configure({ mode: "serial", timeout: 240_000 });

test.beforeAll(async () => {
  const port = await freePort();
  server = spawn(process.execPath, ["server.mjs"], {
    cwd: FIXTURE_DIR, env: { ...process.env, PORT: String(port) }, stdio: "ignore",
  });
  base = `http://127.0.0.1:${port}`;
  for (let attempt = 0; attempt < 100; attempt += 1) {
    try { if ((await fetch(`${base}/healthz`)).ok) return; } catch { /* not up yet */ }
    await new Promise((done) => setTimeout(done, 100));
  }
  throw new Error("the fixture server did not start");
});

test.afterAll(async () => {
  server?.kill();
  for (const workspace of workspaces) {
    await rm(workspace, { recursive: true, force: true, maxRetries: 5, retryDelay: 500 }).catch(() => undefined);
  }
});

const named = (record: Note, name: string, role: string) =>
  record.elements.filter((el) => el.name === name && el.role === role);

test("one run, two tests, a note each; the sample is the one the control plane renders", async () => {
  const scan = await scanned("/scan");
  expect(scan.report.tests.map((t) => [t.title, t.status])).toEqual([["scan@desktop", "passed"], ["scan@mobile", "passed"]]);
  expect(Object.keys(scan.records).sort()).toEqual(["desktop", "mobile"]);
  expect(scan.records.desktop).toMatchObject({ v: 1, viewport: "desktop", w: 1280, h: 720, scanned: true });
  expect(scan.records.mobile).toMatchObject({ viewport: "mobile", w: 390, h: 844, scanned: true });
  expect(scan.records.desktop.title).toBe("Trang quét mẫu - Cửa hàng"); // the page title is kept
  expect(scan.outline).toContain("Liên hệ"); // the outline of D20 is still noted, desktop only
  const outlines = scan.report.tests.flatMap((t) => t.annotations.filter((a) => a.type === "AUTOAT_PAGE"));
  expect(outlines).toHaveLength(1);
});

test("S1: the same link in the nav and in the footer has two codes, each found by one locator", async () => {
  const { records } = await scanned("/scan");
  for (const view of ["desktop", "mobile"]) {
    const links = named(records[view], "Liên hệ", "link");
    expect(links.map((l) => [l.region, l.within, l.unique])).toEqual([
      ["navigation", "navigation", true], ["contentinfo", "contentinfo", true],
    ]);
  }
});

test("S2: two buttons with one name in one region cannot be told apart", async () => {
  const { records } = await scanned("/scan");
  const twins = named(records.desktop, "Thêm vào giỏ", "button");
  expect(twins).toHaveLength(2);
  expect(twins.map((t) => [t.unique, t.within, t.crop])).toEqual([[false, null, null], [false, null, null]]);
});

test("S3: a button with no name is only counted, never listed", async () => {
  const { records } = await scanned("/scan");
  expect(records.desktop.unnamed).toBeGreaterThanOrEqual(2);
  expect(records.desktop.elements.every((el) => el.name.trim() !== "")).toBe(true);
});

test("S4 and S5: an element of one viewport only is listed at the other as not shown", async () => {
  const { records } = await scanned("/scan");
  const map = named(records.desktop, "Xem bản đồ cửa hàng", "button")[0];
  const mapMobile = named(records.mobile, "Xem bản đồ cửa hàng", "button")[0];
  expect([map.visible, map.unique, mapMobile?.visible, mapMobile?.unique]).toEqual([true, true, false, false]);
  const menu = named(records.mobile, "Mở menu", "button")[0];
  const menuDesktop = named(records.desktop, "Mở menu", "button")[0];
  expect([menu.visible, menu.unique, menuDesktop?.visible, menuDesktop?.unique]).toEqual([true, true, false, false]);
});

test("S6, S7, S8, S9, S10: pictures for the elements that are one and shown, below the fold too", async () => {
  const scan = await scanned("/scan");
  const { records, report } = scan;
  const below = named(records.desktop, "Xem thêm cuối trang", "button")[0];
  expect(below.box[1]).toBeGreaterThan(720); // S6: below the first screen
  expect(below.crop).toMatch(/^c\d+$/);
  expect(named(records.desktop, "Ảnh bìa cửa hàng", "img")[0].crop).toMatch(/^c\d+$/); // S7
  expect(named(records.desktop, "Ảnh bị lỗi", "img")[0].crop).toBeNull(); // S8: 404, not loaded
  expect(named(records.desktop, "Ảnh tải lười", "img")[0].crop).toBeNull(); // S9: lazy, not loaded
  for (const name of ["Ảnh thư viện một", "Ảnh thư viện hai", "Ảnh thư viện ba"]) { // S10
    expect(named(records.desktop, name, "img")[0].crop).toMatch(/^c\d+$/);
  }
  // Each picture is a file, named by the worker `scan@<viewport>-<name>`, and the note holds no path.
  for (const view of ["desktop", "mobile"]) {
    const test = report.tests.find((t) => t.title === `scan@${view}`)!;
    const crops = records[view].elements.map((el) => el.crop).filter((crop): crop is string => crop !== null);
    expect(crops.length).toBeGreaterThan(10);
    expect(test.attachments.map((a) => a.name).sort()).toEqual([...crops].sort());
    for (const attachment of test.attachments) expect(attachment.kind).toBe(`scan@${view}-${attachment.name}`);
  }
  for (const [path, record] of report.byPath) {
    expect(existsSync(path) && statSync(path).size > 100).toBe(true);
    expect(readFileSync(path).subarray(0, 2).toString("hex")).toBe("ffd8"); // a JPEG
    expect(record.kind.startsWith("scan@")).toBe(true);
  }
});

test("S11, S12, S15b: requests keep method, path, status and the names of the fields", async () => {
  const { records } = await scanned("/scan");
  const call = (path: string) => records.desktop.requests.find((r) => r.path === path)!;
  const products = call("/api/scan/products");
  expect(products).toMatchObject({ method: "GET", status: 200, kind: "fetch", body_read: true });
  expect(products.fields).toEqual(expect.arrayContaining([
    "data", "data.shop", "data.shop.name", "data.shop.items[].title", "data.shop.owner.profile.city", "meta.total"]));
  expect(call("/api/scan/legacy").kind).toBe("xhr"); // an old-style XMLHttpRequest is seen too
  expect(call("/api/scan/broken")).toMatchObject({ status: 500, fields: [], body_read: false });
  expect(call("/api/scan/orders/:id").status).toBe(200); // S15b: an id in the path becomes :id
  expect(call("/api/scan/users/:id").status).toBe(200);
});

test("S13, S14, S15: a reply that is not JSON, one that is too large and id-like keys give no names", async () => {
  const { records } = await scanned("/scan");
  const call = (path: string) => records.desktop.requests.find((r) => r.path === path)!;
  expect(call("/api/scan/garbled")).toMatchObject({ fields: [], body_read: false });
  expect(call("/api/scan/big")).toMatchObject({ fields: [], body_read: false });
  expect(call("/api/scan/ids")).toMatchObject({ fields: [], body_read: true });
});

test("S16: no marker value of the page is in the notes, the errors, the output or any file of the run", async () => {
  const scan = await scanned("/scan");
  for (const marker of SENTINELS) expect(scan.everything, marker).not.toContain(marker);
  expect(scan.records.desktop.requests.find((r) => r.path === "/api/scan/search")).toBeDefined(); // the query is cut
  const link = named(scan.records.desktop, "Giới thiệu", "link")[0]; // S16e: host and path of the href only
  expect(link.facts).toMatchObject({ href_host: "127.0.0.1", href_path: "/scan-ok", cursor: "pointer" });
  expect(JSON.stringify(scan.report.tests.map((t) => [t.error_message, t.annotations.filter((a) => a.type !== "AUTOAT_SCAN")]))).not.toContain("SENTINEL");
});

test("S21: more elements, requests and pictures than the ceilings are cut and flagged", async () => {
  const scan = await scanned("/scan-heavy");
  for (const view of ["desktop", "mobile"]) {
    const record = scan.records[view];
    expect(record).toMatchObject({ scanned: true, truncated: true });
    expect(record.elements).toHaveLength(200);
    expect(record.dropped).toBeGreaterThan(0);
    expect(record.requests).toHaveLength(40);
    const pictures = record.elements.filter((el) => el.crop !== null).length;
    expect(pictures).toBeGreaterThan(0);
    expect(pictures).toBeLessThanOrEqual(120);
    expect(scan.report.tests.find((t) => t.title === `scan@${view}`)!.attachments).toHaveLength(pictures);
  }
});
