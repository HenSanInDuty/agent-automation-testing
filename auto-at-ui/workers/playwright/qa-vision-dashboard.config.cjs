/*
 * QA harness: runs src/vision-dashboard.spec.ts against a private `next dev` on port 3108 whose control plane
 * upstream is a dead port (127.0.0.1:9), so any request the spec does not mock fails instead of reaching a real API.
 * Run from workers/playwright: npx.cmd playwright test --config qa-vision-dashboard.config.cjs
 */
const os = require("node:os");
const path = require("node:path");
const port = 3108;
process.env.VISION_DASHBOARD_URL = `http://127.0.0.1:${port}`;
module.exports = {
  testDir: path.join(__dirname, "src"),
  testMatch: "vision-dashboard.spec.ts",
  timeout: 120000,
  workers: 1,
  reporter: "line",
  outputDir: path.join(os.tmpdir(), "qa-vision-dashboard-results"),
  use: { baseURL: `http://127.0.0.1:${port}` },
  webServer: {
    command: `node node_modules/next/dist/bin/next dev -p ${port}`,
    cwd: path.resolve(__dirname, "../../apps/dashboard"),
    url: `http://127.0.0.1:${port}/`,
    reuseExistingServer: false,
    timeout: 240000,
    env: { NEXT_TELEMETRY_DISABLED: "1", CONTROL_PLANE_INTERNAL_URL: "http://127.0.0.1:9", NEXT_PUBLIC_CONTROL_PLANE_URL: "",
      VISION_DASHBOARD_URL: `http://127.0.0.1:${port}` },
  },
};
