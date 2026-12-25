/*
 * Phase 7 run of the checklist dashboard specs against a private `next dev` on port 3108 whose control plane upstream is a dead port
 * (127.0.0.1:9): the API is the mock of workers/playwright/src/fixtures/checklist-api-mock.ts, nothing reaches a real control plane.
 * Run from auto-at-ui/workers/playwright:
 *   node node_modules/@playwright/test/cli.js test --config ../../plan/20261223-2140-checklist-scan-first/reports/phase-07/pw-dashboard.config.cjs [--grep ...]
 */
const os = require("node:os");
const path = require("node:path");
const port = 3108;
process.env.VISION_DASHBOARD_URL = `http://127.0.0.1:${port}`;
const root = path.resolve(__dirname, "../../../..");
module.exports = {
  testDir: path.join(root, "workers/playwright/src"),
  testMatch: process.env.PHASE7_SPECS ? process.env.PHASE7_SPECS.split(",") : ["checklist-dashboard.spec.ts"],
  timeout: 120000,
  workers: 1,
  reporter: "line",
  outputDir: path.join(os.tmpdir(), "phase7-dashboard-results"),
  use: { baseURL: `http://127.0.0.1:${port}` },
  webServer: {
    command: `node node_modules/next/dist/bin/next dev -p ${port}`,
    cwd: path.join(root, "apps/dashboard"),
    url: `http://127.0.0.1:${port}/checklists`,
    reuseExistingServer: false,
    timeout: 240000,
    env: { NEXT_TELEMETRY_DISABLED: "1", CONTROL_PLANE_INTERNAL_URL: "http://127.0.0.1:9", NEXT_PUBLIC_CONTROL_PLANE_URL: "", VISION_DASHBOARD_URL: `http://127.0.0.1:${port}` },
  },
};
