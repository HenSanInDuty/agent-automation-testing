STATUS: DONE
CONTEXT_CHECK: ok
- conventions: AGENTS.md, docs/code-standards.md (chỉ mục trỏ về AGENTS.md; áp dụng "Required checks" 4: giữ contract v1)
- graphs: playwright-vision-worker (execute.ts chưa thuộc graph nào; đưa vào ở phase 11 theo plan)
- blast radius: 4 file phụ thuộc (server.ts, contract.spec.ts, observability.spec.ts, fixtures/vision-integration-server.ts); 2 nền (contract.ts, observability.ts). Trong số đó chỉ 3 spec import `execute.js` (contract, observability, execute-results) và cả 3 đã chạy.

# Phase 2 — Worker trả kết quả từng test (vòng 1)

## 1. Spike (image `auto-at-ui-playwright-worker:latest`, Playwright 1.50.1, `docker run --rm --name p2-spike-N`, không đụng container dùng chung)
Spec 4 test (đạt, sai assertion, quá thời gian 1500 ms, một test trong `describe`) với `--reporter=line,json` + `PLAYWRIGHT_JSON_OUTPUT_NAME`:
- exit code 1; stdout vẫn là reporter `line` (không có khối JSON trong stdout: đếm `"suites"` = 0) nên `playwright-output` không đổi.
- `results.json` ghi ra 13 KB. Khoá cấp trên: `config,suites,errors,stats`.
- Cấu trúc: `suites[].specs[].tests[]` (describe lồng nằm ở `suites[].suites[]`), tên test là `spec.title`.
- Mỗi test: `status` (`expected`/`unexpected`/`flaky`/`skipped`), `annotations[]` (`{type, description?}`), `results[]` với `status` (`passed`/`failed`/`timedOut`), `duration`, `errors[].message`, `error.message`, `attachments[]`.
- Test timeout: `annotations` rỗng nếu timeout xảy ra trước `annotations.push` (đúng: không có dấu "đã assert").
- `errors[].message` chứa mã ANSI (`\u001b[31m`) → worker lọc trước khi lưu.
- `attachments[].path` có cho `screenshot`/`video`/`trace` (đường dẫn tuyệt đối dưới `outputDir`, ví dụ `generated-r1-desktop/test-finished-1.png`); attachment inline (`testInfo.attach` với `body`) KHÔNG có `path` → chỉ có `body`, không thành artifact.
- Ngoài ra `outputDir` còn một file không thuộc test nào (`.last-run.json`) → giữ kind cũ `playwright-N`.
- Bị kill: spec `slow` (test 100 s) bị `SIGKILL` sau 15 s → `results.json` KHÔNG tồn tại. `SIGTERM` cũng KHÔNG ghi file. Kết luận: lô vượt 65 s mất toàn bộ kết quả (worker rơi vào `policyResult` như hiện nay); phase 5 phải đo cỡ lô. Không sửa trần.
- Baseline trước khi sửa (cùng image, spec một test): kind artifact = `playwright-output, origin-policy, playwright-2, playwright-3, playwright-4, playwright-5, runner-log, artifact-manifest`; khoá `runner_metadata` = `browser, playwright_version, source_hash, policy_blocked, blocked_external_origins, evidence`; nội dung `playwright-output` = `Running 1 test using 1 worker / [1/1] generated.spec.ts:2:1 › draft check / 1 passed`.

## 2. Thay đổi
`workers/playwright/src/execute.ts` (+94/-2):
- Hàm thuần xuất khẩu `parseJsonReport(report)` → `{tests, tests_truncated, byPath}` hoặc `undefined` khi JSON không nhận ra. `status` giữ nguyên giá trị Playwright của lần chạy cuối; `flaky`, `retries`, `duration_ms` (tổng các lần), `error_message` (bỏ ANSI, cắt 500), `annotations[{type, description}]` (thiếu description thành `""`), `attachments[{name, kind}]` (chỉ attachment có file). Tối đa 200 test, `tests_truncated` luôn có khi có `tests`.
- `kind` = `<slug title>-<slug tên attachment>`, ASCII `[a-z0-9@-]`, tối đa 60 ký tự mỗi phần, trùng thì đánh số `-2`, `-3`; tránh 4 kind runner đã dùng (`playwright-output`, `origin-policy`, `runner-log`, `artifact-manifest`).
- `spawn`: `--reporter=line,json` + `PLAYWRIGHT_JSON_OUTPUT_NAME=<workspace>/results.json` (nằm ngoài `test-results`, nên không thành artifact). Đọc JSON sau khi thoát; thiếu/hỏng → không có khoá `tests`.
- Vòng tạo artifact: file thuộc test (theo `attachments[].path`) lấy kind theo test; file không thuộc test giữ `playwright-N`.
- Không đổi `contract.ts`, `execution.py`, `vision-contract.generated.ts`, trần `65_000`, `timeout: 60000`.

`workers/playwright/src/contract.spec.ts` (+28): ca "accepts the generated-source shapes a checklist renderer emits" — source có `test.use({viewport})`, `hover`, `toHaveCSS`, `route.fulfill`, `route.fallback`, `page.clock`, `context.waitForEvent('page')`, `testInfo.attach`, `test.info().annotations.push`; qua `validatePlaywrightTestSourceMode` (gồm `assertAllowedGeneratedSource`) và preflight `--list` đều đạt.

`workers/playwright/src/execute-results.spec.ts` (mới, 185 dòng): 7 ca thuần (đạt/sai/timeout/skipped/interrupted, flaky, describe lồng + trùng title giữ cả hai, annotation có/không, 201→200 + cờ + 500 ký tự, slug/đánh số/attachment inline/không lộ đường dẫn, JSON hỏng/thiếu) + 2 ca chạy thật trong container (spec 3 test; hồi quy spec một test).
Ladder: không thêm file helper (hàm nằm trong `execute.ts`, đúng phạm vi plan); không thêm dependency.

## 3. Quyết định cần PM biết (không chặn)
Mục tiêu phase yêu cầu run một-test giữ nguyên `kind` (`playwright-N`) nhưng bước 4 yêu cầu kind theo title. Tôi giải: kind theo title CHỈ khi báo cáo có từ 2 test trở lên; một test thì giữ `playwright-N`, và `runner_metadata.tests[0].attachments[].kind` ghi đúng kind thật (`playwright-N`), nên phase 5/6 vẫn map được. Lô một dòng trong checklist do đó có kind kiểu cũ nhưng map vẫn đủ qua `tests[].attachments`. Nếu phase 6 muốn kind theo title cả với một test, đổi điều kiện `perTest` (một dòng) và sửa ca hồi quy.

## 4. Kết quả kiểm
Typecheck (`npm run typecheck` trong `workers/playwright`): không lỗi (output rỗng).
Lint (`npm run lint`): 23 lỗi `no-explicit-any` ở file có sẵn (vision-dom.spec.ts, vision-outcome-capture.spec.ts, origin-guard.cjs, qa-page-text.spec.ts, vision-contract.ts, fixtures/...). Không lỗi nào ở `execute.ts`, `execute-results.spec.ts`, `contract.spec.ts`.
Test trong container worker (mount `workers/playwright/src` và `packages/contracts/fixtures` chỉ đọc vào image sẵn có, `--reporter=list`, 3 spec import `execute.js`):
```
Running 31 tests using 3 workers
  ... 31 dòng ✓ ...
  ✓  18 src/execute-results.spec.ts:147:1 › a three-test spec yields three records, annotations, per-test artifacts and a failing verdict (6.7s)
  ✓  25 src/contract.spec.ts:115:1 › accepts the generated-source shapes a checklist renderer emits (1.4s)
  ✓  29 src/contract.spec.ts:169:1 › runs generated source with the browser bundled in the worker image (2.9s)
  ✓  30 src/execute-results.spec.ts:165:1 › a one-test spec keeps the legacy artifact kinds and does not publish the JSON report (2.5s)
  31 passed (11.7s)
```
Không có dòng skipped (0 bỏ qua). Ca hồi quy so với baseline ở mục 1: danh sách kind giống hệt, không có `results.json` trong artifact.
Chạy cả suite worker (`npx playwright test`) trong container không được vì một số spec đọc `../../benchmark/vision/...` (ENOENT khi chỉ mount `src`); đây là hạn chế của cách chạy, không phải do thay đổi. Chỉ 3 spec import `execute.js`.

## 5. Graph
- `hgraph which`: `execute.ts`, `execute-results.spec.ts`, `contract.spec.ts` đều "chưa thuộc graph nào". Không `add`: plan ghi `execute.ts` vào graph ở phase 11.
- `hgraph check --changed`: không exit 0. Báo `✖ ... → chưa thuộc graph nào` cho 3 file của phase này, cùng các file phase 1 (checklist*.py, migration, tests) và file tracked có sẵn chưa commit (`config.py`, `rustfs.py`, `models.py`, `benchmark/vision/accuracy/run.py`, `tests/test_vision_handoff_repository.py`). Đây là false positive / việc của phase 11 đã được báo trước; phase 2 không thêm lệch import vào graph nào.

## 6. File
Sửa: `workers/playwright/src/execute.ts`, `workers/playwright/src/contract.spec.ts`
Tạo: `workers/playwright/src/execute-results.spec.ts`
Diff stat thật (`git diff --stat -- workers/`): `contract.spec.ts | 28 +`, `execute.ts | 94 +-`, 2 files changed, 120 insertions(+), 2 deletions(-); cộng file mới 185 dòng. `contract.ts` và `execution.py` không đổi (git diff rỗng).
Spike/baseline nằm ở scratchpad `...\scratchpad\p2-spike\` (ngoài repo). Container `p2-spike-1..5` đều `--rm`, đã thoát; `docker ps -a | grep p2-` = 0.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file trong graph; `execute.ts` vào graph ở phase 11
- file mới đã đưa vào graph: không (execute-results.spec.ts chờ phase 11)
- hgraph check --changed: exit khác 0, chỉ vì file chưa thuộc graph (xem mục 5)
