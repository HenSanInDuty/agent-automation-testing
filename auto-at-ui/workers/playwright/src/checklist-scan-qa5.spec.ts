import { spawn, type ChildProcess } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { mkdtemp, rm, symlink, writeFile } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

import { assertAllowedGeneratedSource } from "./contract.js";
import { parseJsonReport } from "./execute.js";

// QA of phase 5 of the checklist scan-first plan (not part of the product).
// Stage "scan": run the scan spec the control plane renders on /scan with real Chromium and save
// what the worker would hand to `parse_scan` (tests + artifact kinds) in real-run/scan-run.json.
// Stage "score": run the score specs that tests/test_checklist_scan_qa5.py generated from the real
// map (real-run/specs/manifest.json) on /scan and on /scan-changed (dup, gone, hidden) and save
// each parsed result in real-run/out/. Python classifies those results afterwards.
const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));
const SAMPLE = here("../../../packages/contracts/fixtures/checklist-specs/scan-page.spec.ts");
const FIXTURE_DIR = here("../../../benchmarks/targets/task-ui/");
const WORKER_ROOT = here("../");
const REAL = here("../../../plan/20261223-2140-checklist-scan-first/reports/phase-05/real-run/");
const SAMPLE_TARGET = "http://task-target:7300/checklist";
const STAGE = process.env.QA5_STAGE ?? "";

let server: ChildProcess | undefined;
let base = "";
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

function runnerEnv(extra: Record<string, string>): NodeJS.ProcessEnv {
  const kept: NodeJS.ProcessEnv = {};
  for (const [key, value] of Object.entries(process.env)) {
    if (!/^(PW_|PLAYWRIGHT_|TEST_|NODE_OPTIONS|FORCE_COLOR|NO_COLOR)/.test(key)) kept[key] = value;
  }
  return { ...kept, ...extra };
}

async function runSource(spec: string) {
  assertAllowedGeneratedSource(spec);
  const workspace = await mkdtemp(join(tmpdir(), "auto-at-qa5-"));
  workspaces.push(workspace);
  const jsonReport = join(workspace, "results.json");
  await writeFile(join(workspace, "generated.spec.ts"), spec);
  await writeFile(join(workspace, "package.json"), "{\"type\":\"module\"}\n");
  await symlink(join(WORKER_ROOT, "node_modules"), join(workspace, "node_modules"), "junction");
  await writeFile(join(workspace, "playwright.config.ts"),
    "import { defineConfig } from '@playwright/test';\n"
    + `export default defineConfig({ testDir: '.', testMatch: 'generated.spec.ts', outputDir: ${JSON.stringify(join(workspace, "test-results"))}, `
    + "timeout: 60000, workers: 1, use: { trace: 'off', video: 'off', screenshot: 'off', serviceWorkers: 'block' } });\n");
  const child = spawn(process.execPath,
    [join(WORKER_ROOT, "node_modules", "@playwright/test/cli.js"), "test", "--config=playwright.config.ts", "--reporter=line,json"],
    { cwd: workspace, env: runnerEnv({ PLAYWRIGHT_JSON_OUTPUT_NAME: jsonReport }), stdio: ["ignore", "pipe", "pipe"] });
  const output: Buffer[] = [];
  child.stdout?.on("data", (chunk: Buffer) => output.push(chunk));
  child.stderr?.on("data", (chunk: Buffer) => output.push(chunk));
  await new Promise<void>((done, fail) => { child.once("error", fail); child.once("exit", () => done()); });
  const report = parseJsonReport(JSON.parse(readFileSync(jsonReport, "utf8")));
  if (report === undefined) throw new Error("report not recognised");
  return { report, text: Buffer.concat(output).toString("utf8") };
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

test("scan: the scan spec of the control plane on /scan, saved for parse_scan", async () => {
  test.skip(STAGE !== "scan", "stage is not scan");
  const source = readFileSync(SAMPLE, "utf8");
  expect(source).toContain(`const TARGET = ${JSON.stringify(SAMPLE_TARGET)};`);
  const { report, text } = await runSource(source.replace(JSON.stringify(SAMPLE_TARGET), JSON.stringify(`${base}/scan`)));
  expect(report.tests.map((t) => [t.title, t.status])).toEqual([["scan@desktop", "passed"], ["scan@mobile", "passed"]]);
  const artifacts = [...report.byPath.values()].map((record) => ({ kind: record.kind }));
  mkdirSync(REAL, { recursive: true });
  writeFileSync(join(REAL, "scan-run.json"), JSON.stringify({ tests: report.tests, artifacts }, null, 1));
  writeFileSync(join(REAL, "scan-run.txt"), text);
  expect(artifacts.length).toBeGreaterThan(10);
  // Proof the marker check is not vacuous: the fixture's own replies do carry the markers.
  const markers = (await (await fetch(`${base}/__sentinels`)).json()) as Record<string, string>;
  const raw: Record<string, Record<string, number>> = {};
  for (const path of ["/scan", "/api/scan/products", "/api/scan/garbled"]) {
    const body = await (await fetch(base + path)).text();
    raw[path] = Object.fromEntries(Object.entries(markers).map(([key, value]) => [key, body.split(value).length - 1]));
  }
  writeFileSync(join(REAL, "fixture-markers.json"), JSON.stringify({ markers, raw_counts: raw }, null, 1));
});

type Case = { name: string; path: string; file: string; placeholder: string };

test("score: the generated score specs, on /scan and on /scan-changed", async () => {
  test.skip(STAGE !== "score", "stage is not score");
  const specs = join(REAL, "specs");
  const cases = JSON.parse(readFileSync(join(specs, "manifest.json"), "utf8")) as Case[];
  expect(cases.length).toBeGreaterThanOrEqual(5);
  mkdirSync(join(REAL, "out"), { recursive: true });
  for (const item of cases) {
    const source = readFileSync(join(specs, item.file), "utf8");
    expect(source).toContain(JSON.stringify(item.placeholder));
    const { report, text } = await runSource(source.replaceAll(JSON.stringify(item.placeholder), JSON.stringify(base + item.path)));
    writeFileSync(join(REAL, "out", `${item.name}.json`), JSON.stringify({ case: item, tests: report.tests }, null, 1));
    writeFileSync(join(REAL, "out", `${item.name}.txt`), text);
    expect(report.tests.length).toBeGreaterThan(0);
  }
  expect(readdirSync(join(REAL, "out")).filter((f) => f.endsWith(".json"))).toHaveLength(cases.length);
  expect(existsSync(join(REAL, "out"))).toBe(true);
});
