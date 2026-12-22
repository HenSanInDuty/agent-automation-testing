# Phase 2 (B3) - test cases - QA r1

Ngày 2026-12-13. Stack local, `playwright-worker`, `control-plane`, `dashboard` đã được phiên chính rebuild với code phase 2. Đích duy nhất: fixture task-ui `http://task-target:7300/todos`.
Run dùng trong bảng:

| Nhãn | Run id | Payload | Kết quả |
|---|---|---|---|
| RUN-P | `0e879ac6-9fb6-4a57-aea7-3623667da1aa` | `reports/phase-02/payloads/run-pass.json` | passed |
| RUN-F | `2ae5b46d-46f9-432b-aa61-f59de28d5b55` | `reports/phase-02/payloads/run-fail.json` | failed (có chủ đích) |
| RUN-F0 | `55c15623-ebe7-4e1c-8fee-b6c909dd2b53` | bản đầu của run-pass (`expect_text "Việc cần làm"` trùng hai phần tử, vi phạm strict mode) | failed (ngoài ý muốn, dùng thêm làm mẫu run hỏng thứ hai) |

Cả ba run không truyền `artifact_policy`. Project `ec127ce0-520c-4102-97d9-3669954fbed0`, test case `qa-p2-evidence-pass` và `qa-p2-evidence-fail` (tạo qua `POST /api/v1/projects`, `POST /api/v1/projects/{id}/tests`).

## Happy path và tiêu chí 11

| ID | Nhóm | Tiền điều kiện | Bước | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|---|---|
| TC-01 | Happy | RUN-P xong | `GET /runs/{id}/artifacts` và `select kind ... from artifacts` | không có `trace`, `video`; có `screenshot`, `runner-log`, `artifact-manifest` | 9 dòng: step-history, page-url, accessibility, dom-fragment, console-errors, network-failures, screenshot, runner-log, artifact-manifest; trace 0, video 0 (`psql-artifacts.txt`) | PASS |
| TC-02 | Happy | RUN-F xong | như TC-01 | có `trace`, `video`, `screenshot` (và runner-log, manifest) | 11 dòng; trace 1 (41 931 B), video 1 (49 693 B), screenshot 1, runner-log 1, manifest 1 | PASS |
| TC-03 | Hồi quy | RUN-F0 xong | như TC-01 | như TC-02 (mẫu hỏng thứ hai) | 11 dòng; trace 1, video 1, screenshot 1, runner-log 1, manifest 1 | PASS |
| TC-04 | Happy | tạo run không có `artifact_policy` | đọc `artifact_policy` trong phản hồi `POST /runs` | `trace_on_success=false`, `video_on_success=false`, `screenshot_on_success=true`, ba `*_on_failure=true` | đúng như mong đợi (`run-pass-response.json`) | PASS |
| TC-05 | Biên (unicode) | payload có chữ tiếng Việt có dấu | `expect_text "Việc mới"` (pass) và `"Dòng chữ này không tồn tại trên trang QA-P2-XYZ"` (fail) | pass khớp, fail báo `Browser step failed: expect_text.` | RUN-P `passed` / RUN-F `failed` đúng | PASS |

## Log của worker

| ID | Nhóm | Bước | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|---|
| TC-06 | Happy | `docker logs auto-at-ui-playwright-worker-1` sau ba run | không có `runner.step.completed` hay `runner.evidence.*` mức info | `grep -c` = 0; sự kiện stdout mỗi run: `runner.request.accepted`, `runner.browser.started`, `runner.execution.completed` (+ `runner.step.failed` mức warn cho run hỏng) | PASS |
| TC-07 | Happy | dòng `runner.execution.completed` | có `duration_ms` | RUN-P 683, RUN-F 3746, RUN-F0 1737 | PASS |
| TC-08 | Hồi quy | tải `runner-log.jsonl` của RUN-P qua API artifact | còn `runner.step.completed` x2, `runner.evidence.collection_started`, `runner.evidence.collection_completed` | đủ (`runner-log-pass.jsonl`) | PASS |
| TC-09 | Hồi quy | runner-log của RUN-F | còn `runner.step.failed` | có | PASS |
| TC-10 | Quan sát | so stdout với runner-log | không còn sự kiện cùng tên ở cả hai nơi | `runner.browser.started` vẫn ở cả hai (be-developer đã nêu, ngoài danh sách của phase doc) | GHI NHẬN, không phải tiêu chí |

## Staging video

| ID | Nhóm | Bước | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|---|
| TC-11 | Happy | `docker exec ... ls /artifacts/<RUN-P>` | không còn file video tạm | thư mục `video/` rỗng, `find -type f` = 0 | PASS |
| TC-12 | Hồi quy | cùng lệnh với RUN-F, RUN-F0 | video của run hỏng còn nguyên (được giữ) | mỗi run còn một `.webm` trong `video/` (49 693 B, 23 474 B), khớp kích thước artifact `video` | PASS |

## Trang chi tiết run và API đọc bằng chứng

| ID | Nhóm | Bước | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|---|
| TC-13 | Happy | `GET /runs/{id}`, `/artifacts`, `/browser-actions`, `/report`, `/artifacts.zip` cho RUN-P và RUN-F | 200 | tất cả 200; zip RUN-P 9 mục không trace/video; zip RUN-F 11 mục có trace, video | PASS |
| TC-14 | Đường lỗi / hiển thị | `GET http://localhost:3000/runs/{id}` | 200 | 200 cả hai (trang là client-render, yêu cầu đăng nhập) | PASS (chỉ mức route) |
| TC-15 | Hiển thị | mở trang chi tiết bằng `agent-browser`, nhìn phần Artifacts của RUN-P | không lỗi, không ô trống | KHÔNG KIỂM ĐƯỢC: trang chuyển tới màn "Sign in", không có tài khoản dashboard cho QA; không tạo tài khoản (ghi DB ngoài phạm vi). Đọc code thay thế: `artifacts-section.tsx` chỉ `map` qua danh sách artifact trả về, biết kiểu preview qua content-type, không tra riêng `trace`/`video`; grep `apps/control-plane` không có chỗ nào dựa vào kind `trace`/`video`. Lưu ý chữ: mô tả mục Artifacts vẫn nói "Preview the video or screenshot ... Download the ZIP for the full trace" kể cả khi run pass không có video, trace | CHƯA TEST bằng mắt |
| TC-16 | Happy | run tạo từ dashboard | payload `trace_on_success:false`, `video_on_success:false` | `apps/dashboard/app/projects/page.tsx:19` đúng; chuỗi đã build trong container dashboard (`.next`): `trace_on_success:!1,video_on_success:!1,screenshot_on_success:!0` (`dashboard-built-policy.txt`); test `a run created from the projects screen ...` pass (`node --test app/run-api.test.ts`: 4 pass, 0 fail) | PASS (không bấm nút trên UI: cần đăng nhập) |

## `vision.request_rejected` của luồng màn hình live

| ID | Nhóm | Bước | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|---|
| TC-17 | Happy | GET `/visual-explorations/<uuid lạ>/screen-stream` vào worker đang chạy (`127.0.0.1:7100` trong container, kèm secret của container) | 422 `session_unavailable`, log mức info | 422; dòng `level:"info"`, `code:"session_unavailable"`, `stage:"live_screen_stream"` (`vision-rejected-logs.txt`) | PASS |
| TC-18 | Đường lỗi | cùng đường dẫn, sai secret | 401, log mức warn | 401; `level:"warn"`, `code:"authentication_failed"` | PASS |
| TC-19 | Happy | `session_busy` (5 người xem): không dựng được phiên Chromium thật qua API ngoài; chạy `qa-screen-stream.spec.ts` trong container worker (server HTTP thật trong tiến trình test) | log `session_busy` mức info; `scope_mismatch`, `stale_fencing_token`, `authentication_failed` mức warn | `session_busy` info; `session_unavailable` info; `scope_mismatch`, `stale_fencing_token`, `authentication_failed` x2, một `routing` warn (`worker-container-screen-stream.txt`); 7 test pass | PASS |

## Test tự động trong container worker (`docker exec`, có `/ms-playwright`)

| ID | Nhóm | Lệnh / bước | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|---|
| TC-20 | Hồi quy | `playwright test` 5 file: execute-results, observability, contract, vision-observability, execute-results.qa (image có spec cũ) | không có lỗi do code phase 2 | 46 pass, 13 fail: 12 là `contract.spec.ts` (ENOENT `/packages/contracts/fixtures/...`, image không chứa thư mục `packages/`) và 1 là `execute-results.spec.ts:165` (spec cũ trong image) | xem TC-21, TC-22 |
| TC-21 | Tái hiện bug cũ | `execute-results.spec.ts` trong image (bản trước r1b) khẳng định policy vắng trường giữ `playwright-4`, `playwright-5` (trace, video) | fail trên code mới | fail đúng chỗ: thiếu `playwright-4`, `playwright-5`; nhận `playwright-output, origin-policy, playwright-2, playwright-3, runner-log, artifact-manifest` (`worker-container-old-spec.txt`). Đây là bằng chứng thật mà r1b chỉ suy ra | PASS (xác nhận hành vi mới) |
| TC-22 | Hồi quy | chạy bản `execute-results.spec.ts` của cây làm việc (đã sửa ở r1b) trong container, dựng ở `/tmp` trong container với liên kết mềm tới src | 10 pass | 10 passed (kể cả :165 và :191 mới, :79 cũng pass trong container) (`worker-container-new-spec.txt`) | PASS |
| TC-23 | Hồi quy | `contract.spec.ts` của cây làm việc, fixture chép vào `/tmp` trong container | 19 pass | 19 passed gồm `runs generated source with the browser bundled` và `generated-source config keeps trace and video only on failure unless ...` (`worker-container-contract.txt`) | PASS |
| TC-24 | Hồi quy | `qa-screen-stream.spec.ts` trong container | 7 pass | 7 passed | PASS |

## Phía Python và graph

| ID | Nhóm | Lệnh | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|---|
| TC-25 | Hồi quy | `uv run pytest tests/test_execution_contract_fixtures.py tests/test_agent_task_review_guards.py -k "default_artifact_policy or fixtures_that_state or verification_run_keeps"` | 3 pass | `3 passed, 31 deselected` | PASS |
| TC-26 | Contract | `contract_version` không đổi, fixture `execution-v1` còn hợp lệ | fixture qua test | `contract.spec.ts` (TC-23) và `test_fixtures_that_state_their_policy_keep_it` pass | PASS |
| TC-27 | Cổng graph | `hgraph check` | exit 0 | exit 0, "Không có vấn đề" | PASS |
| TC-28 | Cổng graph | `hgraph check --changed` | sạch | exit 1: 212 file "uncovered-changed", gồm các file phase 2; mọi file kiểm lại đều đã nằm trong graph (xem test-report.md), phase 2 không thêm/xoá file | GHI NHẬN: dương tính giả đã biết |

## Chưa test được

| ID | Mục | Lý do |
|---|---|---|
| TC-29 | Run kiểm chứng bản nháp (`generation.py:377`) giữ trace khi pass | cần một bản nháp sinh bằng LLM và luồng phê duyệt; chỉ có unit test `test_the_verification_run_keeps_its_trace_when_it_passes` (pass, TC-25) |
| TC-30 | Xem bằng mắt trang chi tiết run | cần đăng nhập dashboard (TC-15) |
| TC-31 | `session_busy` qua phiên Chromium thật của stack | cần phiên vision v4 mở và 5 kết nối; thay bằng TC-19 |
| TC-32 | Stress test | không cần: thay đổi chỉ là giá trị mặc định, mức log và một trường `duration_ms`; không đụng vòng lặp trên tập lớn, truy vấn, job hàng loạt hay lock |
