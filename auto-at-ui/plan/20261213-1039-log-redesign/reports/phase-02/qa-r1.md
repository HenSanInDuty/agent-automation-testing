STATUS: PASS

QA VERDICT: PASS
GRAPH: `hgraph check` exit 0 ("10 graph, 745 file source, Không có vấn đề"). `hgraph check --changed` exit 1: 212 file `uncovered-changed` (cả cây làm việc đang dirty; phase 2 không thêm/xoá file; mọi file phase 2 đã grep đều có trong `docs/graphs/*`, xem test-report.md). Dương tính giả đã biết; phiên chính quyết định có chấp nhận hay không.
Đã test: 28 case chạy - pass 25 / fail 0 / 3 chỉ ghi nhận (TC-10, TC-15, TC-28). 4 mục chưa test được (TC-29..32, trong đó TC-32 là stress "không cần").

## Kết quả theo tiêu chí phase

| Tiêu chí | Kết quả | Bằng chứng |
|---|---|---|
| Run pass mặc định: không trace, video; có ảnh chụp, runner-log, manifest | PASS | run `0e879ac6-9fb6-4a57-aea7-3623667da1aa`: psql trace 0, video 0, shot 1, rlog 1, manifest 1 (9 dòng); zip 9 mục |
| Run hỏng mặc định: trace, video, ảnh chụp | PASS | run `2ae5b46d-46f9-432b-aa61-f59de28d5b55` và `55c15623-ebe7-4e1c-8fee-b6c909dd2b53`: trace 1, video 1, shot 1 (11 dòng) |
| Run kiểm chứng bản nháp giữ trace khi pass | CHỈ UNIT | `test_the_verification_run_keeps_its_trace_when_it_passes` pass; không dựng được bản nháp LLM trên stack |
| Dashboard gửi `trace_on_success:false`, `video_on_success:false` | PASS (code + bundle) | `projects/page.tsx:19`; bundle build trong container `trace_on_success:!1,video_on_success:!1`; test run-api pass. Chưa bấm trên UI (cần đăng nhập) |
| stdout worker không còn `runner.step.completed`, `runner.evidence.*` info | PASS | `grep -c` = 0 trong `worker-docker-logs-qa.txt`; runner-log.jsonl vẫn có đủ |
| `vision.request_rejected` live_screen_stream `session_busy`/`session_unavailable` ở info | PASS | live: `session_unavailable` info, `authentication_failed` warn; `session_busy` info trong container qua `qa-screen-stream.spec.ts` |
| `runner.execution.completed` có `duration_ms` | PASS | 683, 3746, 1737 ms |
| `contract_version` không đổi, fixture execution-v1 qua | PASS | `contract.spec.ts` 19/19 trong container; test pytest fixture pass |
| Staging run pass không còn video tạm | PASS | `/artifacts/0e879ac6-.../video` rỗng, 0 file |

## FAIL

Không có.

## Việc đã làm

1. Tạo project `ec127ce0-520c-4102-97d9-3669954fbed0` và hai test case qua API local; payload ở `reports/phase-02/payloads/` (`test-case-pass.json`, `test-case-fail.json`, `run-pass.json`, `run-fail.json`). Bản đầu của `run-pass.json` dùng `expect_text "Việc cần làm"` trùng hai phần tử (tiêu đề `h1` và liên kết điều hướng) nên Playwright báo vi phạm strict mode và run hỏng (RUN-F0). Đã đổi sang `"Việc mới"` (nhãn duy nhất) thì pass. RUN-F0 giữ làm mẫu run hỏng thứ hai, không bỏ.
2. Chạy ba run, so artifact (API + psql SELECT), log worker, runner-log, thư mục staging, API đọc bằng chứng (`artifacts`, `browser-actions`, `report`, `artifacts.zip`) cho run pass và run hỏng.
3. Chạy test worker trong container `auto-at-ui-playwright-worker-1` (có `/ms-playwright`) bằng bản sao trong `/tmp` của container (đã xoá), vì image chứa `execute-results.spec.ts` cũ và không có fixture contract.
4. Gọi trực tiếp `screen-stream` vào worker để xem mức log; chạy `qa-screen-stream.spec.ts` trong container để thấy `session_busy`.

## Chưa test được

- Xem bằng mắt trang `/runs/{id}` (và bấm tạo run ở `/projects`): dashboard đòi đăng nhập, QA không có tài khoản, không tạo tài khoản. `agent-browser` mở được trang đăng nhập nên công cụ có, thiếu quyền truy cập. Đã thay bằng API + route 200 + đọc code + bundle.
- Luồng duyệt bản nháp (ngoại lệ trace): cần LLM.
- `session_busy` qua phiên vision thật của stack.
- Stress test: không cần - thay đổi chỉ là giá trị mặc định, mức log và một trường `duration_ms`.

## Quan sát

1. `runner.browser.started` còn ở cả stdout (info) và runner-log. Phase doc không yêu cầu bỏ, nhưng mục tiêu 1 chưa triệt để.
2. Chữ mô tả mục Artifacts trang chi tiết run vẫn nhắc video và trace dù run pass không có.
3. Image worker hiện chứa `execute-results.spec.ts` cũ; spec đã sửa (r1b) chưa vào image. Trong container bản cũ fail đúng ở :165 (không còn `playwright-4/5`), bản mới 10/10 pass.
4. Run hỏng giữ lại `.webm` trong staging `/artifacts/<run>/video` (có từ trước phase này).
5. Dữ liệu QA còn trong database local (1 project, 2 test case, 3 run); không dọn.

## Tài liệu

- Test case: `plan/20261213-1039-log-redesign/qa/phase-02/test-cases.md`
- Báo cáo: `plan/20261213-1039-log-redesign/qa/phase-02/test-report.md`
- Output thô và payload: `plan/20261213-1039-log-redesign/reports/phase-02/` (`payloads/`, `psql-artifacts.txt`, `worker-docker-logs-qa.txt`, `runner-log-pass.jsonl`, `vision-rejected-logs.txt`, `worker-container-*.txt`, `staging-ls.txt`, `dashboard-built-policy.txt`, `hgraph-qa.txt`, `hgraph-check-qa.txt`)
- File automation mới: không (dùng test sẵn có của dev; không sửa code sản phẩm)

Tiến trình đã mở: `agent-browser` (đã đóng), file tạm trong container (đã xoá). Không docker compose, không commit.
