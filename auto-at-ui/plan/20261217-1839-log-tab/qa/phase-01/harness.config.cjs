/*
 * Plan log-tab, phase 1 QA harness: runs workers/playwright/src/vision-stop-reasons.spec.ts against a private
 * `next dev` on port 3108 whose control plane upstream is a dead port (127.0.0.1:9). Every /api/v1 request is mocked
 * in the browser by the spec; anything not mocked fails instead of reaching a real API. Playwright starts the server
 * and stops it when the run ends.
 * Run from auto-at-ui/workers/playwright:
 *   node node_modules/@playwright/test/cli.js test --config ../../plan/20261217-1839-log-tab/qa/phase-01/harness.config.cjs
 */
const os = require("node:os");
const path = require("node:path");

const root = path.resolve(__dirname, "../../../..");
const port = 3108;
process.env.VISION_DASHBOARD_URL = `http://127.0.0.1:${port}`;

module.exports = {
  testDir: path.join(root, "workers/playwright/src"),
  testMatch: "vision-stop-reasons.spec.ts",
  timeout: 120000,
  workers: 1,
  reporter: "line",
  outputDir: path.join(os.tmpdir(), "log-tab-phase01-results"),
  use: { baseURL: `http://127.0.0.1:${port}` },
  webServer: {
    command: `node node_modules/next/dist/bin/next dev -p ${port}`,
    cwd: path.join(root, "apps/dashboard"),
    url: `http://127.0.0.1:${port}/`,
    reuseExistingServer: false,
    timeout: 240000,
    env: { NEXT_TELEMETRY_DISABLED: "1", CONTROL_PLANE_INTERNAL_URL: "http://127.0.0.1:9", NEXT_PUBLIC_CONTROL_PLANE_URL: "" },
  },
};
