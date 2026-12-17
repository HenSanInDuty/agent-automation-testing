import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

import { assertAllowedGeneratedSource } from "./contract.js";

// QA phase 10: sources of the two dynamic kinds with hostile typed values, written by
// tests/test_checklist_phase10_qa.py (test_qa_dump_sources_for_the_worker_check).
const dir = fileURLToPath(new URL("../../../.pytest-artifacts/phase-10/sources/", import.meta.url));
const files = existsSync(dir) ? readdirSync(dir).filter((name) => name.endsWith(".spec.ts")).sort() : [];

test("the QA source dump exists", () => {
  expect(files.length).toBeGreaterThanOrEqual(80);
});

for (const name of files) {
  test(name, () => {
    const source = readFileSync(join(dir, name), "utf8");
    expect(() => assertAllowedGeneratedSource(source)).not.toThrow();
    // `route.continue` is only legal as plain text inside a typed value, never as a call.
    expect(source).not.toMatch(/route\.continue\s*\(\s*\)\s*;?\s*\n/);
    for (const token of ["test.skip", "test.fixme", "test.fail", "test.only"]) {
      const hostile = name.startsWith("r2") || name.startsWith("r3");
      if (!hostile) expect(source).not.toContain(token);
    }
  });
}
