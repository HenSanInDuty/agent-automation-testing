# Phase 9 — test cases (QA r1)

Kết quả: PASS = đạt, OBS = quan sát ngoài tiêu chí (không FAIL). Stack: control-plane + temporal-worker mã phase 9, dashboard :3000, fixture `http://task-target:7300/checklist`, actor `qa-p9-uploader` (tải lên, phân tích, sửa) và `qa-p9-reviewer` (duyệt, chạy, đọc), tenant `demo-tenant`, project "Task UI fixture". Ba checklist: R1 `ab996134…` (4 check + 2 agent), R2 `3eb21866…` (2 check, 3 agent, 2 check chưa resolve và được chấp nhận), R3 `43ac5b24…` (3 agent, không check).

## A. Acceptance 7 trên stack thật

| ID | Nhóm | Tiền điều kiện | Bước | Mong đợi | Thực tế | KQ |
| --- | --- | --- | --- | --- | --- | --- |
| A1 | Happy | R1 đã duyệt | `POST /runs` | mỗi dòng agent = 1 phiên `agent_loop`, ô `not_run` `agent_queued` + `session_id` | R1 hai phiên, R2 ba, R3 ba (tổng 8; số phiên của project 156 -> 167 gồm 3 phiên control) | PASS |
| A2 | Happy | A1 xong | `GET /results` ô desktop dòng agent | `agent_advisory` kèm `assessment_status`; không `pass`/`fail` | R1 dòng 7 `achieved`; R2 dòng 4 `achieved`; R3 ba dòng `achieved`; ô lỗi là `error` `session_unavailable`; không ô agent nào `pass`/`fail` | PASS |
| A3 | Happy | như A2 | ô mobile dòng agent | `manual` `agent_desktop_only` | cả 8 dòng agent (R1 x2, R2 x3, R3 x3): `manual` / `agent_desktop_only` | PASS |
| A4 | Happy | R1 xong | `counts` ở `/results` | `agent_advisory` có khoá riêng, `pass` không gồm dòng agent | R1 `{error 5, pass 3, agent_advisory 1, manual 2, na 1}`; `pass` 3 = ô check thật (dòng 3 desktop, 4 và 5 mobile) | PASS |
| A5 | Happy | R1, R3 | dashboard `passed-count` | "N of M cells passed" không gồm advisory | R1 "3 of 12 cells passed. Agent suggestions are not counted."; R3 "0 of 6 cells passed ..." với Agent suggestion: 3 | PASS |
| A6 | Happy | R1, R3 | `Download filled xlsx`, đọc cột F, G | dòng agent desktop "Cần kiểm tay" (advisory) hoặc "Lỗi chạy" (error), mobile "Cần kiểm tay"; không "Đạt" ở dòng agent | R1 dòng 6: `Lỗi chạy` / `Cần kiểm tay`; dòng 7: `Cần kiểm tay` / `Cần kiểm tay`; số "Đạt" = 3 = `counts.pass` | PASS |
| A7 | Happy | R1, R3 | bấm "Agent suggestion" | mở `/agent?vision={session_id}` | R1 `/agent?vision=fafbe2f0…` (trang phiên "Unavailable"), R3 mở phiên `completed`; ảnh `r1-agent-session.png`, `r3-agent-session.png` | PASS |
| A8 | Happy | R1, R3 | đọc `/results` trong lúc chạy | `checklist_state` giữ `running` khi còn phiên | R1 19:21:08 `running`, runs 4/4, phiên dòng 6 còn chạy tới 19:21:30 -> `done` 19:21:39; R3 `running` tới khi phiên cuối xong 19:29:09 `done` | PASS |
| A9 | Biên | R1 | thời điểm đầu/cuối của từng phiên | hai phiên cùng checklist không chồng nhau | R1, R2, R3: `overlaps: none` (khoảng cách giữa phiên 0,13 – 5 s); xem `intervals-run{1,2,3}.txt` | PASS |

Khoảng thời gian (UTC, từ `/explorations/{id}/activities`; cột = started, operation đầu, operation cuối, kết thúc):

| Lần | Phiên | started | op đầu | op cuối | kết thúc | trạng thái |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | 20f7a942 | 12:19:10.190 | 12:19:15.403 | 12:19:18.681 | 12:19:29.664 | completed |
| R1 | fafbe2f0 | 12:19:30.264 | (không có) | (không có) | 12:21:30.422 | unavailable (`step_timeout`) |
| R2 | 7d6d0137 | 12:25:21.480 | 12:25:41.616 | 12:25:45.299 | 12:25:57.065 | completed |
| R2 | 1947717a | 12:26:02.244 | (không có) | (không có) | 12:26:07.996 | unavailable |
| R2 | 1dac5403 | 12:26:09.107 | (không có) | (không có) | 12:26:18.604 | unavailable |
| R3 | 2ca33f48 | 12:28:28.918 | 12:28:30.309 | 12:28:33.223 | 12:28:41.348 | completed |
| R3 | 9e56fd6e | 12:28:41.482 | 12:28:43.027 | 12:28:45.308 | 12:28:53.872 | completed |
| R3 | fdbf2bdb | 12:28:54.097 | 12:28:55.120 | 12:28:57.135 | 12:29:05.507 | completed |

## B. Cổng duyệt, quyền, biên, lỗi, replay

| ID | Nhóm | Bước | Mong đợi | Thực tế | KQ |
| --- | --- | --- | --- | --- | --- |
| B1 | Lỗi | R1 đã resolve nhưng chưa duyệt: `POST /runs` | bị từ chối, không phiên | 409 `plan_changed`; số phiên project 156 -> 156 | PASS |
| B2 | Biên | `POST /runs` lại cùng approval (khoá mới) trên R3 đã `done` | không phiên mới | 202; số phiên 167 -> 167; `session_id` giữ nguyên | PASS |
| B3 | Biên | R2: "Chạy lại lô lỗi" (`only_failed_batches`) khi dòng agent đã `unavailable` | không gửi lại phiên | batch check lỗi chạy lại (1 batch), phiên không đổi 167 -> 167; ô dòng 5, 6 vẫn `error` | OBS-1 |
| B4 | Lỗi | phiên `unavailable` | ô `error` `session_unavailable` + `safe_failure_reason`, checklist vẫn kết thúc `done` | R1 `step_timeout`, R2 `visual_exploration_unavailable`; state `done` | PASS |
| B5 | Biên | R3: 3 dòng agent, 0 batch check | `done` chỉ khi cả 3 phiên xong | `running` 19:28:28–19:28:58, `done` 19:29:09 | PASS |
| B6 | Biên | tiếng Việt có dấu trong `agent_task` | phiên được nhận | task tiếng Việt chạy; tóm tắt R1 dòng 7 đọc đúng menu ("Sản phẩm", "Khuyến mãi", "Liên hệ") | PASS |
| B7 | Đối chứng | 3 phiên `agent_loop` thường (không checklist, không run check) trên cùng fixture | xác định nguyên nhân phiên `unavailable` | 3/3 `completed`, tuần tự (12:26:59–12:27:12, 12:27:12–12:27:23, 12:27:24–12:27:34) | PASS (đối chứng) |

## C. Unit/integration có DB (container postgres tạm, 0 skip ở file phase 9)

| ID | Test | KQ |
| --- | --- | --- |
| C1 | `tests/test_checklist_agent_rows.py` — 40 ca của developer: trước duyệt không phiên; thiếu `SUBMIT_GENERATION` 404; 4 trạng thái -> `agent_advisory`; `unavailable`/`cancelled`/thiếu assessment -> `error`; cờ/policy/consent/bridge tắt -> `not_run` + mã, 0 submit, lô check vẫn tạo; replay cùng key; `rate_limited`; từ chối lúc gửi; `counts`; không `done` khi còn phiên; publisher tuần tự và `busy` | PASS 40/40 |
| C2 | `test_q1_failed_batches_again_never_resubmits_an_unavailable_agent_row` (OBS-1: 409 `no_failed_batches`, chạy đầy đủ lại không tạo phiên, ô giữ `error`) | PASS |
| C3 | `test_q2_a_checklist_of_agent_rows_only_is_running_until_its_last_session_ends` (R3) | PASS |
| C4 | `test_q3_a_vietnamese_task_of_the_full_500_characters_is_accepted` (biên 500 ký tự, có dấu) | PASS |
| C5 | `test_q4_no_advisory_session_ever_writes_a_pass_or_fail_result_row` (hàng đã lưu, không chỉ phép chiếu) | PASS |
| C6 | `test_q5_a_refusal_code_is_closed_and_never_echoes_the_message` x4 (mã đóng, không lộ thông điệp) | PASS |

## D. Hồi quy

| ID | Phạm vi (hgraph: `checklist_runs.py` 22 file phụ thuộc, repository dùng chung phase 1–7) | KQ |
| --- | --- | --- |
| D1 | `tests/test_checklist_*.py` + `tests/test_vision_provider_submission.py` (không kể file phase 9): 680 pass + 2 migration chạy lại pass (lần đầu sai cwd) = 682 pass; 4 skip không phải DB (3 `node is not installed`, 1 `CHECKLIST_SAMPLE_XLSX`); 2 xfail sẵn có; 1 FAIL môi trường `test_checklist_bridge.py::test_a_real_claude_process_returns_a_checklist_answer_without_the_vision_log_fields` (container không có CLI `claude`, cùng kết luận của developer) | PASS (kèm 1 FAIL môi trường) |
| D2 | `GET /results` của dòng check vẫn chạy: R1 `runs_total 4 / runs_done 4`, ô `pass` có `artifact_id`, `run_id` | PASS |
| D3 | Run chấm điểm của dòng check vẫn chạy khi có dòng agent: R1, R2 có ô check `pass` (3 và 1) | PASS |
| D4 | Xuất xlsx phase 7: số "Đạt" = `counts.pass` (3), dòng agent không "Đạt" | PASS |
| D5 | Dashboard phase 8: ma trận hiển thị "Agent suggestion", "Not counted as passed.", link `/agent?vision=…` | PASS |
| D6 | Stress | không cần: không vòng lặp trên tập lớn, không query không index mới, không đổi transaction/lock, tải mỗi `POST /runs` bị chặn bởi `max_requests_per_minute` (đã có test `rate_limited`) |

## OBS (không FAIL)

- OBS-1: dòng agent `unavailable` không thể chạy lại trong cùng một quyết định duyệt: khoá `checklist-agent:{approval_id}:{row_no}` cố định, và nút "Run failed batches again" bị 409 `no_failed_batches` khi mọi batch check đã đạt (trường hợp R1 sau khi chỉ còn agent lỗi). Chỉ duyệt lại (approval mới) mới gửi phiên mới.
- OBS-2: thứ tự bắt đầu phiên không theo `row_no` (R1: dòng 7 trước dòng 6; R2: 4, 6, 5; R3: 3, 4, 2). Hợp đồng chỉ đòi không chồng nhau.
- OBS-3: khi phiên agent chạy cùng lúc với run check trên worker Playwright (bộ nhớ 1 GiB, shm 64 MiB), 3 trên 5 phiên `unavailable`; log worker: `vision.request_rejected` ở `session_open`, `error_origin: browserType.launch`. Không có run check (R3, đối chứng B7): 6/6 `completed`. Tín hiệu môi trường nêu ở phần rủi ro của phase file, không phải lỗi mã phase 9.
