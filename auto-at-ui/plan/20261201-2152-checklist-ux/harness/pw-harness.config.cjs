/*
 * Playwright config of the checklist UX harness (see screens.spec.ts and spec.md section 7).
 *
 * It starts its OWN dashboard dev server on port 3108 and never reuses a running one, because only a server
 * started here is known to carry CONTROL_PLANE_INTERNAL_URL=http://127.0.0.1:9. With that value an API request
 * the mock did not answer is refused by the operating system instead of reaching the local control plane
 * (127.0.0.1:7000), which holds checklists that target a production site.
 *
 * Run from auto-at-ui/workers/playwright:
 *   node node_modules/@playwright/test/cli.js test --config ../../plan/20261201-2152-checklist-ux/harness/pw-harness.config.cjs
 */
const os = require("node:os");
const path = require("node:path");

const root = path.resolve(__dirname, "../../..");
const port = 3108;

module.exports = {
  testDir: __dirname,
  testMatch: "screens.spec.ts",
  timeout: 120000,
  workers: 1,
  reporter: "line",
  outputDir: path.join(os.tmpdir(), "checklist-ux-harness-results"),
  use: { baseURL: `http://127.0.0.1:${port}` },
  // HARNESS_NO_SERVER=1 is only for `--list` (load the file, start nothing).
  webServer: process.env.HARNESS_NO_SERVER ? undefined : {
    command: `node node_modules/next/dist/bin/next dev -p ${port}`,
    cwd: path.join(root, "apps/dashboard"),
    url: `http://127.0.0.1:${port}/checklists`,
    reuseExistingServer: false,
    timeout: 240000,
    env: { NEXT_TELEMETRY_DISABLED: "1", CONTROL_PLANE_INTERNAL_URL: "http://127.0.0.1:9", NEXT_PUBLIC_CONTROL_PLANE_URL: "" },
  },
};
