/*
 * Phase 10 screens: a private `next dev` on port 3108 whose control plane upstream is a dead port, so the page can only
 * see the answers the spec gives it (the JSON saved from the real API in reports/phase-10, plus the crops read from the
 * real API with GET only). No page of localhost:3000 is opened.
 *
 * Run from auto-at-ui/workers/playwright:
 *   node node_modules/@playwright/test/cli.js test --config ../../plan/20261223-2140-checklist-scan-first/reports/phase-10/harness/pw-harness.config.cjs
 */
const os = require("node:os");
const path = require("node:path");

const root = path.resolve(__dirname, "../../../../..");
const port = 3108;

module.exports = {
  testDir: __dirname,
  testMatch: "screens.spec.ts",
  timeout: 180000,
  workers: 1,
  reporter: "line",
  outputDir: path.join(os.tmpdir(), "phase10-harness-results"),
  use: { baseURL: `http://127.0.0.1:${port}` },
  webServer: {
    command: `node node_modules/next/dist/bin/next dev -p ${port}`,
    cwd: path.join(root, "apps/dashboard"),
    url: `http://127.0.0.1:${port}/checklists`,
    reuseExistingServer: false,
    timeout: 240000,
    env: { NEXT_TELEMETRY_DISABLED: "1", CONTROL_PLANE_INTERNAL_URL: "http://127.0.0.1:9", NEXT_PUBLIC_CONTROL_PLANE_URL: "" },
  },
};
