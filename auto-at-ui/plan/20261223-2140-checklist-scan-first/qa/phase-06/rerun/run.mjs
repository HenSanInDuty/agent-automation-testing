// Phase 6 real run, step 2: run specs/*.spec.ts with the worker's pinned Playwright and Chromium
// (same config as workers/playwright/src/execute.ts: timeout 60000, workers 1, no trace/video).
// The fixture server must already be up on 127.0.0.1:7390. Writes out/report.json and out/run.txt.
//   node run.mjs            (from this directory)
import { spawn } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const worker = join(here, "../../../../../workers/playwright");
const workspace = mkdtempSync(join(tmpdir(), "auto-at-p6-"));
const jsonReport = join(workspace, "results.json");
cpSync(join(here, "specs"), join(workspace, "specs"), { recursive: true });
writeFileSync(join(workspace, "package.json"), '{"type":"module"}\n');
symlinkSync(join(worker, "node_modules"), join(workspace, "node_modules"), "junction");
writeFileSync(join(workspace, "playwright.config.ts"),
  "import { defineConfig } from '@playwright/test';\n"
  + `export default defineConfig({ testDir: 'specs', testMatch: '*.spec.ts', outputDir: ${JSON.stringify(join(workspace, "test-results"))}, `
  + "timeout: 60000, workers: 1, use: { trace: 'off', video: 'off', screenshot: 'off', serviceWorkers: 'block' } });\n");

const env = {};
for (const [key, value] of Object.entries(process.env)) {
  if (!/^(PW_|PLAYWRIGHT_|TEST_|NODE_OPTIONS|FORCE_COLOR|NO_COLOR)/.test(key)) env[key] = value;
}
env.PLAYWRIGHT_JSON_OUTPUT_NAME = jsonReport;
const started = Date.now();
const child = spawn(process.execPath,
  [join(worker, "node_modules", "@playwright/test/cli.js"), "test", "--config=playwright.config.ts", "--reporter=line,json"],
  { cwd: workspace, env, stdio: ["ignore", "pipe", "pipe"] });
const output = [];
child.stdout.on("data", (chunk) => output.push(chunk));
child.stderr.on("data", (chunk) => output.push(chunk));
await new Promise((done) => child.once("exit", () => done()));
mkdirSync(join(here, "out"), { recursive: true });
writeFileSync(join(here, "out/run.txt"), Buffer.concat(output));
writeFileSync(join(here, "out/report.json"), readFileSync(jsonReport));
console.log("done in", Date.now() - started, "ms");
try { rmSync(workspace, { recursive: true, force: true, maxRetries: 5, retryDelay: 500 }); } catch { /* EBUSY on Windows */ }
