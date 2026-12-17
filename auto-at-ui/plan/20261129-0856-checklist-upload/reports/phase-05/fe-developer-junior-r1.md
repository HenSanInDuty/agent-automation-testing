STATUS: DONE

Phạm vi: tạo `workers/playwright/src/checklist-spec-corpus.spec.ts` (kiểm kho spec mẫu ở `packages/contracts/fixtures/checklist-specs/`). Không sửa file khác ngoài graph doc (xem mục 5). Không sửa kho mẫu, không thêm dependency, không commit/stash/checkout/reset, không đụng `apps/control-plane/application/runs.py`, không `docker compose`.

CONTEXT_CHECK
- conventions: `AGENTS.md` (mục Code organization, Required checks) và `docs/code-standards.md` (chỉ mục trỏ về AGENTS.md) đã đọc nguyên văn. Worker là TypeScript, dùng `node_modules` có sẵn, import kiểu `./contract.js` như các spec khác.
- graphs: `playwright-vision-worker` (brief: 41 file; file mới đã thêm vào graph này ở mục 5). Graph không có mục "Chạm vào đây" riêng cho kho checklist.
- blast radius: hgraph brief cho `workers/playwright/src/contract.spec.ts`: 0 file phụ thuộc vào, 3 file nền (`contract.ts`, `execute.ts`, `observability.ts`). File mới không có file phụ thuộc, không sửa file nền.

## 1. Impact inventory
- Màn hình / route: không (worker, không UI).
- Component: không.
- State & data: không đổi. Đọc file thường trong `packages/contracts/fixtures/checklist-specs/` qua `fs.readdirSync`/`readFileSync` (đường dẫn `../../../packages/contracts/fixtures/checklist-specs/` tính từ `import.meta.url`, cùng cách `contract.spec.ts` đọc `execution-v1/`).
- Contract backend: không đổi. Dùng `assertAllowedGeneratedSource` (export ở `workers/playwright/src/contract.ts:107`).
- Design token / style: không.
- Trạng thái: không áp dụng. Kho rỗng hoặc thiếu thư mục là lỗi (test đỏ), không bỏ qua.
- Responsive / A11y: không áp dụng.

## 2. Nội dung file mới (LF, UTF-8, 37 dòng)

```ts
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
```

Thiết kế: một test cho mỗi file, title = tên file, để báo lỗi đúng file. Kiểm: không rỗng, `assertAllowedGeneratedSource` không ném, không chứa năm chuỗi cấm (so khớp chuỗi thường, tương đương grep). Test "không rỗng" khẳng định số file ≥ 40 (đếm, không so tên).

## 3. Kiểm tra

### 3.1 Typecheck worker (host, `workers/playwright/node_modules`)
Lệnh: `cd workers/playwright && node node_modules/typescript/bin/tsc --noEmit` (tsconfig có `include: src/**/*.ts`, nên file mới được kiểm)
```
tsc exit=0
```
(Chạy hai lần: trước và sau khi đổi sang LF; cùng kết quả.)

### 3.2 Spec trong container tạm (image có sẵn, không build)
Container `p5-corpus-1`, `--rm`, mount `workers/playwright/src` → `/worker/src:ro` và `packages/contracts/fixtures` → `/packages/contracts/fixtures:ro`:
```
docker run --rm --name p5-corpus-1 -v "D:/…/auto-at-ui/workers/playwright/src:/worker/src:ro" -v "D:/…/auto-at-ui/packages/contracts/fixtures:/packages/contracts/fixtures:ro" -w /worker auto-at-ui-playwright-worker:latest npx playwright test src/checklist-spec-corpus.spec.ts --reporter=list
exit=0
```
Output đầu (nguyên văn):
```
Running 41 tests using 1 worker

  ✓  1 src/checklist-spec-corpus.spec.ts:25:1 › checklist spec corpus is not empty (52ms)
```
Output tóm tắt (nguyên văn, đầy đủ ở `corpus-run-1.txt`):
```
  41 passed (8.9s)
```
Số ghi: 41 test = 1 (kho không rỗng) + 40 file. Đã chạy: 41. Passed: 41. Failed: 0. Skipped: 0 (số bỏ qua = 0). Log đầy đủ: `plan/20261129-0856-checklist-upload/reports/phase-05/corpus-run-1.txt`.

### 3.3 Thử âm (chứng minh test đỏ khi có lỗi)
Bản sao kho ở scratchpad (`…\scratchpad\p5-neg\checklist-specs\`, 40 file gốc) cộng một file lỗi `zz-negative-bad.spec.ts` (`test.skip` và `route.continue`), mount thay cho kho thật, container `p5-corpus-2`:
```
Running 42 tests using 1 worker
  ✘  42 src/checklist-spec-corpus.spec.ts:30:3 › zz-negative-bad.spec.ts (29ms)
  1 failed
  41 passed (3.3s)
```
Kết quả: đúng một test đỏ, đúng tên file lỗi; 41 test còn lại xanh. Log: `plan/20261129-0856-checklist-upload/reports/phase-05/corpus-negative.txt`.

### 3.4 Lint
`workers/playwright/package.json` có script `lint: eslint src`, nhưng `workers/playwright/node_modules` không có `eslint` (thư mục `eslint@` là link gãy), và không có eslint trong image hay PATH. Root `eslint.config.mjs` import `typescript-eslint` từ gốc repo, mà gốc repo không có `node_modules`. Cách xử lý: cài `eslint@9` + `typescript-eslint@8` vào scratchpad `…\scratchpad\p5-lint\` bằng `npm install --prefix` (ngoài repo, không đổi `package.json` hay lockfile của repo), rồi chạy với bản sao cấu hình root (cùng `ignores` và `tseslint.configs.recommended`):
```
cd workers/playwright && node <scratch>/p5-lint/node_modules/eslint/bin/eslint.js -c <scratch>/p5-lint/eslint.config.mjs src/checklist-spec-corpus.spec.ts
eslint exit=0 (không có cảnh báo)
```
Đã xác nhận rule được áp (`--print-config` có `typescript-eslint/parser` và các rule recommended). Đây không phải eslint của repo: nếu repo có eslint chính thức thì nên chạy lại bằng đúng cấu hình đó.

## 4. Lỗi/điểm lệch cần biết
- Định dạng dòng: công cụ Write ghi CRLF. Plan yêu cầu LF, nên đã chạy `sed -i 's/\r$//'` trên đúng file mới (một lệnh tại chỗ, không heredoc, không stdin). Đã kiểm: 0 ký tự CR. Đây là chỗ lệch nhỏ so với quy tắc "chỉ Write/Edit".
- Cài eslint vào scratchpad (`npm install --prefix`) là tải gói từ registry, nằm ngoài repo. Ghi nhận để leader biết.
- `contract.spec.ts` vẫn chưa thuộc graph nào (hgraph brief báo, ngoài phạm vi).

## 5. GRAPH_UPDATE
- graph đã cập nhật: `playwright-vision-worker` (`hgraph add playwright-vision-worker workers/playwright/src/checklist-spec-corpus.spec.ts` → "Đã thêm 1 file vào docs/graphs/playwright-vision-worker.md (tổng 42)"). Đây là sửa `docs/graphs/playwright-vision-worker.md`, bắt buộc theo quy trình graph dù prompt ghi "không sửa file khác"; nêu rõ để leader xem lại.
- file mới đã đưa vào graph: `workers/playwright/src/checklist-spec-corpus.spec.ts`
- `hgraph which workers/playwright/src/checklist-spec-corpus.spec.ts`: `✔ … → playwright-vision-worker`
- `hgraph check --changed`: exit 1, do `uncovered-changed` của file KHÁC (tests/test_checklist_upload.py, tests/test_checklist_xlsx.py, workers/playwright/src/checklist-upload*.spec.ts, execute-results*.spec.ts, fixtures/checklist-api-mock.ts, … tổng 110 file đổi). Không có dòng nào cho `checklist-spec-corpus.spec.ts`. Output đầy đủ: `plan/20261129-0856-checklist-upload/reports/phase-05/hgraph-check-changed.txt`. Các file đó thuộc phase khác/việc người khác, không phải phần của lượt này; cần graph `checklist-upload` (phase 11) hoặc leader quyết định.

## 6. Dọn dẹp
- Container `p5-corpus-1`, `p5-corpus-2`, `p5-corpus-3` đều `--rm`; `docker ps -a --filter name=p5-` = 0.
- Không tiến trình nền nào được mở. Thư mục scratchpad `p5-neg` và `p5-lint` để lại (ngoài repo) để kiểm lại.

## 7. Việc chưa làm / ngoài phạm vi
- Không sửa `apps/control-plane/application/runs.py` (đang được người khác sửa).
- Không có test Python/kho mới. Kho mẫu vẫn 40 file, không đổi.

GRAPH_UPDATE block trên là khối bắt buộc của file agent.

REPORT: D:\Person\CaoHoc\KhoaLuanTotNghiep\agent-at\auto-at-ui\plan\20261129-0856-checklist-upload\reports\phase-05\fe-developer-junior-r1.md
