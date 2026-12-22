# Phase 2 — test report (QA r1)

Phán quyết: **PASS** về hành vi (có 2 phát hiện không chặn, F1 và F2, và một điều kiện graph, xem dưới).

## Môi trường
- Image `auto-at-ui-playwright-worker:latest` (Playwright 1.50.1, Chromium trong `/ms-playwright`), container tạm `qa-p2-run1..3`, `qa-p2-full`, `qa-p2-vb`, `qa-p2-final`, `--rm`; không đụng `auto-at-ui-playwright-worker-1`, không rebuild. Sau khi xong `docker ps -a | grep qa-p2` rỗng.
- Mount read-only: `workers/playwright/src` -> `/worker/src`, `packages/contracts/fixtures`, và `benchmark` (cho spec vision đọc).
- Typecheck/lint chạy trên host (`workers/playwright/node_modules`); image không có tsconfig/eslint config.

## Kết quả thật
Bốn spec chạm `execute.js` (+ spec QA), `--reporter=list`:
```
Running 42 tests using 3 workers
  ... 28 dòng ✓ (contract, observability, execute-results, QA-U01..U06) ...
  ✓  20 execute-results.qa.spec.ts:92  QA-R01 real run: skipped, duplicated title, unicode title, flaky (5.2s)
  ✓  23 execute-results.spec.ts:147   a three-test spec yields three records ... (6.4s)
  ✘  33 execute-results.qa.spec.ts:125 QA-R02 ... (2.8s)      <- test.fail(): lỗi dự kiến, tính là passed
  ✓  39 execute-results.spec.ts:165   a one-test spec keeps the legacy artifact kinds ... (2.7s)
QA-R03 elapsed ms: 65063 status: errored keys: browser,source_hash,policy_blocked,policy_reason,evidence
  ✓  40 QA-R03 ... (1.1m)    ✓ 41 QA-R04 (10ms)    ✓ 42 QA-R05 (2.8s)
  42 passed (1.3m)
```
Số skipped = 0 trong các spec này. Số mới do QA thêm: 11 case (6 thuần, 5 chạy thật) trong `workers/playwright/src/execute-results.qa.spec.ts`; developer 9 case.

Suite worker đầy đủ (`npx playwright test --workers=4`, cùng mount): `1 failed, 93 skipped, 436 passed (7.5m)`. Fail duy nhất: `vision-visual-buttons.spec.ts:27` — `EROFS` vì spec ghi `benchmark/vision/visual-buttons/offline-result.json` (file của user) và tôi mount `benchmark` read-only có chủ ý; chạy lại riêng file đó: 2 passed, 1 fail cùng EROFS. Không liên quan phase 2. 93 skipped đến từ các spec vision có guard môi trường (không thuộc 4 spec phase này, đã xác nhận 0 skip ở chúng).

Typecheck host `npm run typecheck`: không lỗi. Lint host `npm run lint`: 23 lỗi, đều ở file có sẵn (fixtures/*, origin-guard.cjs, qa-page-text.spec.ts, vision-contract.ts, vision-dom.spec.ts, vision-outcome-capture.spec.ts); không lỗi ở `execute.ts`, `contract.spec.ts`, `execute-results*.spec.ts`.

Python: `uv run pytest tests/ -k "execution or contract" --basetemp=.pytest-artifacts/tmp-qa2` không chạy được: 33 lỗi collection `ValidationError ... enabled Codex bridge requires explicit local tenant...` (biến môi trường host bật Codex bridge; không liên quan phase). Thay bằng chạy đúng file: `tests/test_execution_contract_fixtures.py tests/test_run_report_contract.py` -> `6 passed`. `git diff` cho `contract.ts` và `packages/contracts` rỗng.

## Phát hiện
- **F1 (có sẵn từ trước phase 2, không chặn phase; nên có ticket):** `testInfo.attach(name, { path })` — Playwright chép file vào `attachments/<name>-<sha1>` không đuôi; `execute.ts` dòng `const extension = file.split(".").pop()` trả cả đường dẫn làm đuôi -> `addEvidence` ENOENT -> cả run trả `errored`/`policy_blocked` (tái hiện: QA-R02; `policy_reason` = `ENOENT ... leak-a-outside./tmp/auto-at-generated-.../attachments/outside-<sha>`). Dòng này không nằm trong diff phase 2. Render checklist dùng attach `body` thì không dính (QA-R05 pass); chỉ dính nếu sinh `attach({path})`. QA-R02 để `test.fail()`; bỏ `test.fail()` khi sửa.
- **F2 (nhỏ):** `slug` dùng NFKD nhưng `Đ/đ` không phân rã nên bị rơi: `Đăng nhập` -> `ang-nhap`. Kind vẫn an toàn và duy nhất, chỉ kém đẹp. Gợi ý: thay `đ->d` trước khi slug.
- **Ghi chú hành vi (đúng như spike, không phải lỗi):** bị kill ở 65 s -> `status: errored`, `policy_blocked: true`, không khoá `tests` (mất toàn bộ kết quả lô; phase 5 phải đo cỡ lô). Thứ tự `tests` là: test ở gốc file rồi từng describe, không phải thứ tự trong source. Với report có đúng 1 test, `tests[0].attachments[].kind` là `playwright-N` (đã ghi trong báo cáo developer).

## Graph
`hgraph check --changed` (trong `auto-at-ui/`): `✖ [uncovered-changed]` cho `workers/playwright/src/contract.spec.ts`, `execute.ts`, `execute-results.spec.ts` và `execute-results.qa.spec.ts` (mới). Không có `drift`/`stale-file`. Plan đã quyết định đưa `execute.ts` vào graph ở phase 11, nên QA không coi là lỗi hành vi; leader xác nhận hoặc chạy `hgraph add <slug> <file>` nếu muốn sạch ngay.

## Chưa test được
- Python `-k "execution or contract"` toàn tập — host env làm hỏng collection (đã thay bằng 2 file contract).
- `vision-visual-buttons.spec.ts:27` — cần ghi file của user; không chạy ghi.
- Corrupt `results.json` trên đường thật (worker không có cách tạo file hỏng từ source được chấp nhận); chỉ phủ ở mức hàm thuần + đọc `.catch(() => undefined)` (đã đọc code).
- Stress: không cần — lý do trong P2-24.
