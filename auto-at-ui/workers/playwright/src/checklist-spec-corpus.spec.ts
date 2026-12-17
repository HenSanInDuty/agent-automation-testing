import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

import { assertAllowedGeneratedSource } from "./contract.js";

// Kho spec mẫu do renderer checklist xuất ra (phase 5). Đường dẫn tương đối giống contract.spec.ts.
const corpusDir = fileURLToPath(
  new URL("../../../packages/contracts/fixtures/checklist-specs/", import.meta.url),
);

// Sàn số lượng, không hard-code tên file. Kho co lại thường nghĩa là lệnh cập nhật kho đã làm mất file.
const MIN_CORPUS_FILES = 40;

// Acceptance 4 của plan checklist-upload: spec sinh ra không được chứa các lệnh sau.
const PROHIBITED_TOKENS = ["route.continue", "test.skip", "test.fixme", "test.fail", "test.only"];

// Đọc mọi file thường trong kho (không lọc đuôi) để file lạ cũng bị kiểm.
const corpusFiles = readdirSync(corpusDir, { withFileTypes: true })
  .filter((entry) => entry.isFile())
  .map((entry) => entry.name)
  .sort();

test("checklist spec corpus is not empty", () => {
  expect(corpusFiles.length).toBeGreaterThanOrEqual(MIN_CORPUS_FILES);
});

for (const name of corpusFiles) {
  test(name, () => {
    const source = readFileSync(join(corpusDir, name), "utf8");

    expect(source.length).toBeGreaterThan(0);
    expect(() => assertAllowedGeneratedSource(source)).not.toThrow();
    expect(PROHIBITED_TOKENS.filter((token) => source.includes(token))).toEqual([]);
  });
}
