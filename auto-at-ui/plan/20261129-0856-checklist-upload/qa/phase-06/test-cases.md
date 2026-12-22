# Phase 6 - test cases (QA r1)

Kết quả: PASS cả bảng. "Dev" = test dev đã viết (`tests/test_checklist_execution.py`, `tests/test_checklist_runs_routes.py`);
"QA" = `tests/test_checklist_phase6_qa.py` (75 ca, cộng khai triển tham số). "Stack" = `stack_oracle.py` trên fixture.
Mọi ca DB chạy trên PostgreSQL tạm `qa-p6-pg` (cổng 55893).

## Acceptance 3 - cổng duyệt

| ID | Nhóm | Tiền điều kiện / bước | Mong đợi | Nơi chạy | KQ |
| --- | --- | --- | --- | --- | --- |
| A3-01 | Happy | checklist `resolved`, người duyệt khác tác giả, hash khớp, mọi dòng resolve count 1 | 200, state `approved`, audit `checklist.approved`, `plan_snapshot` có | Dev `an_approval_moves_to_approved...` | PASS |
| A3-02 | Cổng | Trước duyệt: `POST /runs` | 409 `plan_changed` | Dev `before_an_approval...` | PASS |
| A3-03 | Cổng | Trước duyệt: đếm `test_runs` có `purpose` khác resolve (có sẵn run resolve), `checklist_results`, `visual_exploration_sessions`, `checklist_approvals` | 0, 0, 0, 0 | Dev `before_an_approval...` | PASS |
| A3-04 | Cổng | Trước duyệt: `POST /runs` các biến thể (`only_failed_batches`, body rác, khoá khác nhau), sau một lần từ chối, rồi `GET /results` | 409/422; `/results` 409; 0 run chấm điểm, 0 kết quả, 0 phiên | QA `before_any_approval_every_start_variant...` | PASS |
| A3-05 | Cổng | Từ chối rồi bắt đầu chạy | 409, 0 run, state vẫn `resolved` | Dev `a_rejection_does_not_open_the_gate` | PASS |
| A3-06 | Cổng | Sau duyệt + chạy với mixed plan có dòng `agent`: đếm `visual_exploration_sessions` | 0 | QA `no_agent_session_exists...` | PASS |
| A3-07 | Hồi quy | Sửa một dòng sau duyệt rồi `POST /runs` | 409 `plan_changed` tới khi resolve + duyệt lại; 0 run mới | Dev `editing_after_the_approval...` | PASS |
| A3-08 | Biên | Đổi `target_url` sau duyệt (sửa thẳng DB, vì không có route đổi URL); `POST /runs`; duyệt hash cũ / hash mới | hash tính lại đổi; runs 409 `plan_changed`; hash cũ `plan_changed`; hash mới `resolve_stale`; approval cũ nguyên | QA `changing_the_url_or_the_column_map...[target_url]` | PASS |
| A3-09 | Biên | Như A3-08 với `column_map` | như A3-08 | QA `...[column_map]` | PASS |
| A3-10 | Biên | Đổi URL sau khi đã chạy: `GET /results`, rồi `POST /runs` khoá khác | `plan_current=false`, approval cũ giữ; 409 `plan_changed`; vẫn 2 run | QA `a_changed_url_after_a_start...` | PASS |
| A3-11 | Quyền | Người tải lên / người tạo / người yêu cầu phân tích / người sửa dòng duyệt hoặc từ chối | 409 `reviewer_is_author`, 0 approval; người lạ duyệt được | Dev `nobody_who_made_the_plan...` | PASS |
| A3-12 | Quyền | Người sửa CHỈ dòng cuối (tài khoản `ed-2` không có mặt ở bước khác), duyệt/từ chối, hash đúng/cũ/sai | 409 `reviewer_is_author` ở mọi tổ hợp (kiểm tác giả đi trước kiểm hash) | QA `an_editor_of_any_single_row...` | PASS |
| A3-13 | Quyền | Thiếu `DECIDE_PROPOSAL` (contributor, viewer), service identity, người ngoài tenant | 404, 0 approval, state không đổi | Dev `without_decide_permission...` | PASS |
| A3-14 | Quyền | Duyệt ổn nhưng người bắt đầu chạy là viewer / reviewer (không `CREATE_RUN`) | 404; 0 run, 0 kết quả | QA `a_user_without_create_run...` | PASS |
| A3-15 | Đường lỗi | Hash cũ; resolve cũ; dòng count 0/2 kèm `row_nos`; `kind_not_supported` không chặn | 409 `plan_changed` / `resolve_stale` / `unresolved_rows` | Dev (3 ca) | PASS |
| A3-16 | Biên | Từ chối rồi duyệt cùng hash; duyệt hai lần; đã duyệt thì không từ chối | được; lần hai `replayed`; 409 | Dev `a_rejected_plan_can_be_approved_later...` | PASS |
| A3-17 | Đua | `PUT rows` và `POST decision` đồng thời | không có approval gắn hash mới; run 409 | Dev `an_edit_racing_a_decision...` | PASS |
| A3-18 | Idempotency | `POST runs` cùng khoá hai lần; khác khoá khi `running` | `replayed`; 409 `checklist_running` | Dev `the_same_key_again...` | PASS |
| A3-19 | Đua | 6 luồng `POST /runs` song song (hai khoá) | đúng một 202 mới, còn lại 202 replay hoặc 409; 2 run chấm điểm; 0 ô trùng (row,viewport) | QA `parallel_starts_create_one_set...` | PASS |

## Quyết định mới 1 - `accept_unresolved`

| ID | Nhóm | Bước | Mong đợi | Nơi chạy | KQ |
| --- | --- | --- | --- | --- | --- |
| U-01 | Happy | Dòng count 0 (desktop) và 2 (mobile); gửi đủ danh sách (có số trùng) | 200; chạy; hai ô `error target_unresolved`; ô lân cận `pass`; audit `accept_unresolved=2:` | Dev `a_listed_unresolved_row_is_approved...` | PASS |
| U-02 | Đường lỗi | Thiếu một dòng trong danh sách | 409 `unresolved_rows` kèm đúng dòng còn thiếu; 0 approval | Dev (cùng ca) + QA `the_accept_list_follows_the_gate_order...` | PASS |
| U-03 | Đường lỗi | Danh sách có dòng đã resolve 1, số không tồn tại, dòng carousel (không renderer), hover; số 0; từ chối kèm danh sách | 422 `accept_unresolved_invalid` | Dev `a_listed_row_that_is_not_unresolved...` | PASS |
| U-04 | Đường lỗi | Kế hoạch sạch nhưng gửi danh sách | 422 | Dev `a_clean_plan_with_a_list...` | PASS |
| U-05 | Biên | Body xấu: `["a"]`, `[-1]`, `[1.5]`, `[true]`, `"12"`, object, 501 phần tử, `[null]`, `[2^70]`, tên trường sai | 422, 0 approval, state `resolved` (10 ca tham số) | QA `a_malformed_accept_list_is_a_422...` | PASS |
| U-06 | Thứ tự | Hash cũ kèm danh sách sai | 409 `plan_changed` (không 422) | QA `the_accept_list_follows_the_gate_order...` | PASS |
| U-07 | Idempotency | Duyệt lại với danh sách khác sau khi đã duyệt | trả quyết định cũ `replayed`, snapshot giữ danh sách cũ, 1 approval | QA (cùng ca) | PASS |
| U-08 | Stack | `/checklist`: không gửi danh sách; gửi `[12,13]` | 409 `row_nos [12,13]`; 200 | Stack | PASS |
| U-09 | Stack | `/checklist-broken`: không gửi; gửi `[5,12,13]` | 409 `[5,12,13]`; 200 | Stack | PASS |

## Quyết định mới 2 - `plan_snapshot`

| ID | Nhóm | Bước | Mong đợi | Nơi chạy | KQ |
| --- | --- | --- | --- | --- | --- |
| S-01 | Happy | Duyệt rồi chạy; dựng lại spec từ snapshot bằng `render_checklist` | tập nguồn spec bằng tập đã tạo (2), không gọi model; đủ khoá | Dev `the_approval_keeps_a_snapshot...` | PASS |
| S-02 | Tự kiểm | Tính lại `plan_hash` từ `rows[].plan`, `target_url`, `column_map` trong snapshot | bằng `snapshot.plan_hash` và `approval.plan_hash`; `row_no` đúng tập dòng | QA `the_snapshot_checks_itself...` | PASS |
| S-03 | Bất biến | Sửa một dòng sau duyệt | snapshot và `plan_hash` của approval không đổi | QA (cùng ca) | PASS |
| S-04 | Biên | Từ chối | `plan_snapshot` NULL; `git_sha` lấy từ settings khi có | Dev `a_rejection_stores_no_snapshot...` | PASS |
| S-05 | Migration | upgrade, downgrade `d1f3a5c7e9b2`, upgrade; cột nullable JSONB | đúng | Dev `the_snapshot_migration_goes_down_and_up_again`; QA `the_snapshot_column_exists...` (jsonb, YES) | PASS |
| S-06 | Stack | Hai approval trên stack | `plan_snapshot.plan_hash = plan_hash`; 15 dòng; `accept_unresolved` đúng; model `claude-opus-5-5`; `git_sha` null kèm lý do (chưa đặt `GIT_SHA`) | Stack `stack-db-more.txt` | PASS |

## Acceptance 5 - phân loại

| ID | Nhóm | Đầu vào | Mong đợi | Nơi chạy | KQ |
| --- | --- | --- | --- | --- | --- |
| C-01 | Happy | `passed` + `AUTOAT_ASSERTED`, không flaky | `pass` | Dev | PASS |
| C-02 | Biên | `passed` thiếu annotation; annotation sai kiểu/hoa thường/hậu tố; danh sách annotation hỏng (None, chuỗi, dict, phần tử None) | `error assertion_not_confirmed` | Dev + QA (10 ca tham số) | PASS |
| C-03 | Biên | flaky (passed hoặc failed) | `error flaky` | Dev + QA `a_failed_test_that_is_also_flaky` | PASS |
| C-04 | Happy | `failed` + `AUTOAT_ASSERT` đầu chuỗi (có hoặc không `Error: `) | `fail` | Dev + QA (6 ca) | PASS |
| C-05 | Biên | `failed` mà `AUTOAT_ASSERT` ở giữa chuỗi / sau xuống dòng / sau `TypeError:` / sau `Error: Error:` / khoảng trắng đầu / chữ thường / `AUTOAT_ASSERTED` / hậu tố `_X` / kiểu không phải chuỗi | KHÔNG `fail`: `error test_failed` (17 ca) | Dev (3 ca) + QA | PASS |
| C-06 | Lỗi | `failed` + `AUTOAT_TARGET_UNRESOLVED` | `error target_unresolved` | Dev | PASS |
| C-07 | Lỗi | `timedOut`, `skipped`, `interrupted`, trạng thái lạ, thiếu trạng thái | `error` | Dev + QA ma trận | PASS |
| C-08 | Lỗi | thiếu bản ghi; trùng title | `error test_missing` / `test_duplicate`; trùng chỉ hỏng đúng tên đó | Dev + QA `a_duplicated_name_spoils_only_that_name` | PASS |
| C-09 | Ma trận | tích đầy đủ: trạng thái(7) x flaky(3) x annotation(3) x message(6) x số bản ghi(3) = 1134 tổ hợp | `pass` khi và chỉ khi đúng 1 bản ghi, `passed`, không flaky, có `AUTOAT_ASSERTED`; `fail` chỉ khi `failed`, không flaky, message mở đầu bằng marker; mã `None` khi và chỉ khi `pass`; đủ 3 giá trị xuất hiện | QA `acceptance_5_matrix...` | PASS |
| C-10 | Lô | run `errored` / `cancelled` / `skipped` kể cả bản ghi toàn `passed` | mọi dòng `error` | Dev + QA `a_run_that_did_not_finish_normally_never_passes` | PASS |
| C-11 | Lô | thiếu `tests`; `tests=[]`; `tests=None`; dict; chuỗi; `runner_metadata` None/list; result `{}`, list, chuỗi, NULL; `tests_truncated` | cả lô `error` (`tests_missing` / `no_result` / `tests_truncated` / `test_missing`) | Dev + QA (8 + 1 ca) | PASS |
| C-12 | Lô | run chưa xong quá hạn (kể cả khi có báo cáo `passed` muộn) | `error run_timeout`; trong hạn giữ `not_run` | Dev + QA `a_run_past_its_deadline...` + DB `a_run_past_its_deadline...` | PASS |
| C-13 | Biên | phần tử rác trong `tests` (None, số, chuỗi); bản ghi thừa của tên không ai hỏi | bỏ qua, không làm đổi ô nào | QA | PASS |
| C-14 | Biên | tiếng Việt có dấu; thông điệp 100 000 ký tự | không vỡ; `Lỗi: AUTOAT_ASSERT` không là `fail` | QA `unicode_and_very_long...` | PASS |
| C-15 | Bất biến | mọi hàng `pass`/`fail` có `run_id`, `test_name` khác null | 0 vi phạm (DB và stack) | Dev + QA + Stack | PASS |
| C-16 | Chuỗi đầy đủ | báo cáo hỗn hợp thù địch (trùng, `interrupted`, `TypeError: ... AUTOAT_ASSERT` giữa chuỗi, `Error: AUTOAT_ASSERT` đầu chuỗi, bản ghi thừa): đọc lại từng ô từ chính hàng `test_runs` bằng SQL | ô khớp bản ghi gốc; mọi `pass` có `passed` + annotation + đúng một bản ghi + run không `errored`; mọi `fail` bắt đầu bằng marker; 0 phiên agent | QA `cells_equal_an_independent_reading...` | PASS |
| C-17 | Hover | hover x mobile `na`; desktop vẫn chấm; dòng manual `manual`; agent mobile `manual`, agent desktop `not_run agent_rows_not_enabled` | đúng | Dev | PASS |
| C-18 | Song song | `GET /results` hai lần liên tiếp | giống hệt, 0 ô đổi | Dev | PASS |
| C-19 | Song song | 8 luồng đọc khi run chưa xong, rồi ghi báo cáo, rồi 10 luồng đọc | 10 phản hồi giống nhau; state `done`; 0 hàng (row,viewport) trùng; đọc lại không đổi | QA `many_parallel_reads_while_runs_finish...` | PASS |
| C-20 | Quyền | viewer đọc được; người ngoài tenant 404 | đúng | Dev | PASS |
| C-21 | Chạy lại | `only_failed_batches` | chỉ lô có `error` tạo lại, `{lần}` tăng | Dev | PASS |
| C-22 | Triage | run chấm điểm `failed`: 0 event triage/báo cáo; bỏ `purpose` thì có 2 | đúng | Dev | PASS |

## Acceptance 6 - oracle trên stack (chỉ fixture)

| ID | Trang | Mong đợi | Thực tế | KQ |
| --- | --- | --- | --- | --- |
| O-01 | `/checklist` | 30 ô khớp `checklist-oracle.json`; hai dòng `control` ra `error`; còn lại `pass`/`na` | 0 lệch / 30 ô (pass 24, na 2, error 4) | PASS |
| O-02 | `/checklist-broken` | 30 ô khớp oracle: 8 `fail`, dòng đúng `pass`, 2 phần tử và không thấy `error`, `late-banner` `pass` | 0 lệch / 30 ô (pass 14, fail 8, error 6, na 2) | PASS |
| O-03 | cả hai | mọi ô `pass`/`fail`/`error` có run có `artifact_id` ảnh | `shot True` ở mọi ô có run | PASS |
| O-04 | cả hai | thời lượng mọi lô dưới 60 s | scoring max 23,7 s; resolve max 17,2 s (xem report) | PASS |
| O-05 | cả hai | `POST /runs` lặp cùng khoá | `replayed = True`, cùng run | PASS |
| O-06 | cả hai | actor tác giả tự duyệt | 409 `reviewer_is_author` | PASS |
| O-07 | cả hai | triage/báo cáo cho run chấm điểm; `blocked_external_origins` | 0 event; `[]` ở 20/20 run | PASS |
