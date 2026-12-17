---
phase: 2
title: "Worker trả kết quả từng test"
status: completed
priority: P1
owner: fe-developer
qa: required
dependencies: []
---
## Mục tiêu
Một spec có nhiều `test()` chạy ở mode `playwright_test_source` trả về kết quả từng test (kèm annotation) và bằng chứng
gắn được về từng test, không đổi contract v1 và không đổi hành vi của run một-test hiện có. Nền cho acceptance 5.

## Database Impact
Không đụng. `runner_metadata` là JSONB sẵn có trong `test_runs`.

## File liên quan
Sửa:
- `workers/playwright/src/execute.ts` — hàm `executePlaywrightTestSource` (`:239-315`).
- `workers/playwright/src/contract.spec.ts` — ca kiểm source mẫu.
Tạo:
- `workers/playwright/src/execute-results.spec.ts`

Không đụng: `workers/playwright/src/contract.ts`, `packages/contracts/src/auto_at/contracts/execution.py`,
`vision-contract.generated.ts`, trần `65_000` và `timeout: 60000`.

## Luồng dữ liệu của phase này
`generated.spec.ts` → Playwright chạy với reporter `line` + `json` (file JSON nằm trong workspace tạm, ngoài thư mục
`test-results`, nên không thành artifact) → sau khi tiến trình thoát, worker đọc JSON →
`runner_metadata.tests = [{title, status, flaky, retries, duration_ms, error_message, annotations:[{type, description}],
attachments:[{name, kind}]}]` (`status` giữ nguyên giá trị của Playwright: `passed` / `failed` / `timedOut` / `skipped` /
`interrupted`) → artifact của từng test mang `kind` = `<slug của title>-<tên attachment>`; file không thuộc test nào
giữ kiểu cũ `playwright-N`. Verdict tổng vẫn là exit code.

## Convention áp dụng
`AGENTS.md` mục "Required checks" 4 (giữ contract thực thi v1; chỉ thêm khoá trong `runner_metadata`). TypeScript chỉ
cho dashboard và worker.

## Graph liên quan
Đọc trước: `docs/graphs/playwright-vision-worker*`, `hgraph impact workers/playwright/src/execute.ts` (4 file phụ
thuộc: `server.ts`, `contract.spec.ts`, `observability.spec.ts`, `fixtures/vision-integration-server.ts`).
Sau phase: `hgraph check --changed`; `execute.ts` được đưa vào graph ở phase 11.

## Các bước thực hiện
1. **Spike (làm trước, ghi kết quả vào báo cáo):** trong image worker ghim Playwright 1.50.1, chạy một spec 3 test
   (đạt, sai assertion, quá thời gian) với `--reporter=line,json` và `PLAYWRIGHT_JSON_OUTPUT_NAME` (thêm biến này vào
   env whitelist của `spawn`); xác nhận JSON có `status`, `errors`, `annotations`, `attachments[].path` cho từng test.
   Thử thêm một spec vượt 65 giây: ghi nhận JSON có được ghi hay không khi tiến trình bị `SIGKILL`. Không sửa trần.
2. Thêm reporter JSON; giữ `line` cho `playwright-output` (nội dung file này không đổi so với trước).
3. Đọc JSON sau khi thoát (mẫu đọc `origin-policy.json` ngay cạnh); duyệt cây suite lấy từng test; cắt
   `error_message` còn 500 ký tự; tối đa 200 test.
4. Map `attachments[].path` → test; đặt `kind` artifact theo title đã slug hoá (ASCII, `[a-z0-9@-]`); trùng thì đánh số.
5. JSON thiếu hoặc hỏng: không có khoá `tests`, phần còn lại của kết quả như hiện nay.
6. Test; chạy script test của worker theo `workers/playwright/package.json`.

## Unit test phải viết
- Hàm thuần "JSON reporter → danh sách test" với mẫu JSON: đạt, sai assertion, timeout, `skipped`, `interrupted`,
  flaky (đạt sau retry), describe lồng nhau, hai test trùng title (giữ cả hai bản ghi), annotation có và không.
- Giới hạn: 201 test → cắt còn 200 và có cờ `tests_truncated`; `error_message` dài → 500 ký tự.
- Map attachment → `kind`; title có ký tự lạ được slug hoá.
- JSON hỏng / thiếu → không có `tests`, không ném lỗi.
- Ca chạy thật trong container worker: spec 3 test ra đúng 3 mục và exit code khác 0.
- **Hồi quy:** spec một-test kiểu draft ADR-047 cho cùng danh sách `kind` artifact (`playwright-N`, `playwright-output`,
  `origin-policy`) như trước thay đổi; file JSON reporter không có trong danh sách artifact.
- `contract.spec.ts`: spec mẫu dùng `test.use({viewport})`, `hover`, `toHaveCSS`, `route.fulfill`, `route.fallback`,
  `page.clock`, `context.waitForEvent('page')`, `testInfo.attach`, `test.info().annotations.push` qua
  `assertAllowedGeneratedSource`.

## Tiêu chí xong (checklist)
- [ ] Spike có kết quả ghi trong báo cáo, gồm trường hợp bị kill ở 65 giây.
- [ ] `runner_metadata.tests` đúng với spec nhiều test, có `annotations`.
- [ ] Run một-test cũ: cùng `kind` artifact và cùng `playwright-output` như trước; JSON reporter không thành artifact.
- [ ] `contract.ts` và `execution.py` không đổi.
- [ ] Test worker xanh; ca cần browser chạy trong container worker, log dán vào báo cáo, số test bị bỏ qua bằng 0.

## Rủi ro & tín hiệu nhận biết hỏng
- Reporter JSON không ghi file khi worker bị kill: lô vượt 65 giây mất hết kết quả. Đây là lý do phase 5 phải đo cỡ lô.
- `error_message` có thể chứa chữ của trang; chỉ lưu trong `runner_metadata`, đã cắt độ dài.
- Mọi run (kể cả run thường và draft cũ) đi qua cùng hàm: hồi quy ở trên là bắt buộc, không phải tuỳ chọn.
