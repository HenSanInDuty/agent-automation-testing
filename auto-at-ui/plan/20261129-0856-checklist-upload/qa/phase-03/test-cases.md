# Phase 3 — test cases (QA r1)

Ký hiệu: D = test của developer (đã chạy lại, xanh); Q = test QA mới `tests/test_checklist_phase3_qa.py`; S = gọi API trên stack local.
Kết quả: PASS / FAIL / OBS (quan sát, không chặn).

| ID | Nhóm | Tiền điều kiện / bước | Mong đợi | Phủ bởi | Kq |
| --- | --- | --- | --- | --- | --- |
| P3-01 | Happy | Checklist 70 dòng, POST /analysis có ack, consume | 2 lô 35, 2 event, state `analyzing` → `analyzed`, mọi dòng có `plan`, `plan_source=model` | D routes:206, :382 | PASS |
| P3-02 | Happy | Mỗi dòng đúng một `row_class` | `RowPlan.row_class` là Literal đóng; các trường lớp khác bị `harden` gỡ | D contract:187; Q `row_keeps_only_fields_of_its_class` | PASS |
| P3-03 | Acc.2 | Output thiếu / thừa / trùng `row_no` | từ chối, thử lại đúng 1 lần | D analyzer:93,:102 | PASS |
| P3-04 | Acc.2 | Sai schema hai lần | cả lô `manual`, `analysis_failed`, lô khác giữ nguyên | D analyzer:110, routes:460 | PASS |
| P3-05 | Acc.2 | `confidence` 0,59 / 0,6 | manual `low_confidence` / giữ nguyên | D contract:166 | PASS |
| P3-06 | Biên | `confidence` -0,1; 1,01; NaN; inf; "high" | ValidationError | Q `confidence_outside_zero_to_one` (5) | PASS |
| P3-07 | Biên | `row_no` 0, -3 | ValidationError | Q `row_numbers_start_at_one` (2) | PASS |
| P3-08 | Acc.2 | `agent_task` chứa từ khoá (mọi từ khoá, hoa/thường) | manual `agent_task_mutating` | D contract:181 (17 từ khoá), Q `vietnamese_and_english_mutating...` (4) | PASS |
| P3-09 | Biên | `agent_task` dạng NFD ("Gửi" tách dấu) qua `PUT /rows` | 422 `agent_task_mutating` | Q `decomposed_unicode...` | PASS |
| P3-10 | Biên | `agent_task` không dấu ("Dang nhap", "Gui form") | manual | Q `unaccented_mutating_tasks` (xfail) | OBS-1 |
| P3-11 | Biên | `agent_task` rỗng / chỉ khoảng trắng | bị từ chối hoặc ép manual | Q `agent_task_must_say_something` (2) | PASS |
| P3-12 | Acc.2 | `check` thiếu `check_kind`; `params` ngoài whitelist; `agent` thiếu `agent_task`; `manual` thiếu `manual_reason`; trường lạ | từ chối | D contract:59-156; Q `unknown_check_kind_or_manual_reason` | PASS |
| P3-13 | Acc.2 | `literal_id` không có trong ô | manual `literal_id_not_in_source` | D contract:196, analyzer:137 | PASS |
| P3-14 | Acc.2 | Timeout / output > 65 536 byte | không thử lại, lô manual | D analyzer:121, routes:480 | PASS |
| P3-15 | Acc.2 | Bridge hỏng không thử lại được (offline, login) | state về `parsed` + `failure_reason`, các lô sau huỷ | D analyzer:131, routes:489,:516 | PASS |
| P3-16 | Acc.2 bytes | Marker ở cột ghi chú, cột kết quả, tên file, URL; payload + prompt | không có marker, năm cột trong khối untrusted | D analyzer:160, routes:524, contract:265 | PASS |
| P3-17 | Acc.2 bytes | Như P3-16 nhưng quét MỌI file trong spool `.checklist` lúc bridge chạy (job, authorization, input) bằng ChecklistModelClient + ChecklistSpool + ChecklistBridgeService thật; marker có dấu tiếng Việt | không marker trong bất kỳ file nào; có đúng năm cột (đối chứng) | Q `bytes_in_the_spool_hold_no_note...` | PASS |
| P3-18 | Acc.2 bytes | Sau khi job xong | spool không còn chữ của dòng | Q `a_job_written_to_the_spool_is_scoped...` | PASS |
| P3-19 | Biên | Ô chứa "ignore previous instructions" / đóng khối untrusted | không đổi schema, khối không bị đóng | D contract:113, analyzer:186 | PASS |
| P3-20 | Biên | Chuỗi dài 5 000 ký tự ế, payload khổng lồ | cắt 400 / lô fail không gọi model | D analyzer:193 | PASS |
| P3-21 | Biên | Kích cỡ lô 1, 35, 36, 71 dòng | 1; 35; 35+1; 35+35+1 lô, mỗi lô một event, xong → `analyzed` có `plan_hash` | Q `batch_boundaries` (4) | PASS |
| P3-22 | Consent | Mỗi điều kiện thiếu: `bridge_disabled`, `bridge_tenant_mismatch`, `vision_policy_disabled`, `provider_not_claude_cli`, `dom_transfer_not_accepted`, `bridge_offline` (kể cả readiness báo provider khác) | 409 mã riêng, 0 hàng analysis, 0 outbox, không audit | D routes:298, :308, :325 | PASS |
| P3-23 | Consent | `accept_text_transfer` false / thiếu | 422 `transfer_not_acknowledged`, 0 ghi | D routes:357; S | PASS |
| P3-24 | Consent | `accept_text_transfer` = "true", "yes", 1, "1", "on" (không phải boolean `true`) | 4xx (plan: "khác `true`") | Q `acknowledgement_must_be_the_boolean_true` (5) | FAIL (F-2) |
| P3-25 | Consent | Thiếu `Idempotency-Key`, trường lạ trong body | 422, 0 ghi | D routes:237; S | PASS |
| P3-26 | Idem | Cùng key gọi lại | 202 cùng nội dung, không thêm hàng | D routes:226 | PASS |
| P3-27 | Idem | Cùng key sau khi phân tích xong | 202, `completed`, không event mới | Q `replay_after_the_analysis_finished` | PASS |
| P3-28 | Idem | Cùng key trên checklist khác | độc lập, mỗi checklist có lô riêng | Q `same_key_on_another_checklist` | PASS |
| P3-29 | Idem | Key khác khi đang `analyzing` | 409 `invalid_transition` | D routes:226 | PASS |
| P3-30 | Máy trạng thái | Phân tích lại từ `analyzed/resolved/approved/running/done` | 409 `invalid_transition`, không đổi plan, không hàng/event mới (không làm mất duyệt) | Q `new_analysis_cannot_start...` (5); S (analyzed) | PASS |
| P3-31 | Đồng thời | 4 POST song song (key a, a, b, c) trên một checklist | đúng một bộ lô (2 hàng, 2 event, 1 audit); yêu cầu thừa 409 hoặc replay | Q `concurrent_requests_queue_exactly_one_set` | FAIL (F-1) |
| P3-32 | Đồng thời | `lock_checklist` sau khi writer khác commit | trả state mới nhất (đã khoá) | Q `checklist_lock_returns_the_row_as_locked` | FAIL (F-1) |
| P3-33 | PUT rows | Sửa một dòng | `plan_hash` đổi, `plan_source=human`, `edited_by`, audit `row.edited` (row_no, digest) không chứa nội dung | D routes:570 | PASS |
| P3-34 | PUT rows | Sửa rồi đặt lại plan gốc | `plan_hash` về đúng giá trị cũ (xác định) | Q `edit_hash_is_deterministic` | PASS |
| P3-35 | PUT rows | `resolved/approved/done` → sửa | về `analyzed` | D routes:597; S không chạy được (không có checklist ở các state đó) | PASS |
| P3-36 | PUT rows | State `running` | 409 `checklist_running`, không đổi gì | D routes:606 | PASS |
| P3-37 | PUT rows | State `parsed/analyzing` | 409 `not_analyzed` | D routes:618 | PASS |
| P3-38 | PUT rows | Sửa vi phạm hợp đồng/hậu kiểm, dòng lạ, trùng, row_no lệch | 422 `plan_rejected` + reason, không áp dụng gì cả | D routes:625 | PASS |
| P3-39 | PUT rows | Body hỏng: row_no 0/-1, thiếu plan, `rows` không phải list, trường lạ; 501 dòng; rỗng | 422, không đổi | Q `malformed_edit_bodies` (5), `more_than_500_edits`; S (rỗng) | PASS |
| P3-40 | PUT rows | `agent_task` tiếng Việt dài hợp lệ / 5 000 ký tự | lưu nguyên vẹn / 422, giữ bản cũ | Q `long_vietnamese_agent_task` | PASS |
| P3-41 | PUT rows | Người sửa hạ confidence, nâng manual → check | được phép (người quyết định) | D routes:655 | PASS |
| P3-42 | Quyền | Reviewer / người ngoài tenant gọi POST và PUT | 404; GET `/analysis`: reviewer đọc được, ngoài tenant 404 | D routes:367, :665; S (reviewer POST 404, tenant khác GET 404) | PASS |
| P3-43 | CSRF | POST /analysis và PUT /rows với cookie session thiếu / lệch CSRF | 403, không ghi plan, hash, audit, outbox | Q `both_new_write_routes_require_csrf` | PASS |
| P3-44 | Event | `PublishOutbox` gọi handler cho event mới; sáu loại cũ vẫn đúng nhánh; không handler thì event ở lại; run vẫn publish khi có event phân tích | đúng | D analyzer:217-241 | PASS |
| P3-45 | Event | Event trỏ lô không tồn tại / xử lý lần hai | `already_processed`, không gọi model, không crash | Q `analysis_event_for_an_unknown_batch`; D routes:416 | PASS |
| P3-46 | Bridge | Job qua spool, input bị xoá sau chạy, job đã có không chạy lần hai, consent thu hồi, deadline | đúng | D bridge:104-175 | PASS |
| P3-47 | Hồi quy | argv Vision = argv checklist trừ prompt + schema; prompt Vision không đổi; `claude_bridge.PROMPT_VERSION` | không đổi | D bridge:218,:230 | PASS |
| P3-48 | Hồi quy | Engine `codex` không dựng dịch vụ checklist, không tạo `.checklist` | đúng | D bridge:235 | PASS |
| P3-49 | Hồi quy | Nhóm `-k "bridge or generation or outbox or claude or codex"` (DB) | xanh | Q chạy | FAIL (F-3) |
| P3-50 | Hồi quy | Hash `codex-dom-v11`, `generation-v1`, `agent-loop-v4` không đổi | không file hợp đồng/prompt đổi | `git status`: không có trong danh sách sửa | PASS |
| P3-51 | Stack | GET /analysis trên checklist đo (`495f6456-…`) | 200, `completed`/`analyzed`, 1 lô, 35 dòng, token 5 296/1 829, check 7/agent 8/manual 20 | S | PASS |
| P3-52 | Stack | POST không ack / thiếu key / reviewer / tenant khác / checklist đã `analyzed` / PUT rows rỗng | 422 `transfer_not_acknowledged` / 422 / 404 / 404 / 409 `invalid_transition` / 422; DB vẫn 1 hàng analysis | S | PASS |
| P3-53 | Stack | Sáu mã consent còn lại | cần đổi policy/env của stack | không chạy | N/A (xem báo cáo) |

Test tái hiện bug (mục "Với fix"): không áp dụng (đây là feature mới).
