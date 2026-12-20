# QA phase 1 — test case (claim/lease schema)

Môi trường: Postgres 17 fixture (cổng 55437 → 55800 qua `pgredirect`), mỗi test một DB tạm `vision_trace_<uuid>`; không đụng DB `auto_at`. Ngày chạy 2026-12-19.
Cột "File": `DEV` = `tests/test_outbox_claim.py` (39 test, developer), `QA` = `tests/test_qa_p01_outbox_claim.py` (38 test, QA). Kết quả: PASS = đã chạy thật (xem `test-report.md`).

## A. Claim FIFO / lease (AC phase: claim, lease hết hạn nhận lại)

| ID | Loại | Tiền điều kiện | Bước / dữ liệu | Mong đợi | File | KQ |
|---|---|---|---|---|---|---|
| C01 | Happy | 3 event requested, created_at khác nhau | claim 4 lần với worker khác nhau | Thứ tự cũ → mới, lần 4 trả None, `created_at` trả đúng | DEV `test_claim_takes_the_oldest...` | PASS |
| C02 | Biên | 3 event cùng `created_at` | claim 3 lần | Tie-break theo `id` | DEV `..._breaks_a_created_at_tie_by_id` | PASS |
| C03 | Happy | requested + cancelled + triage + review-branch | claim | Chỉ lấy requested | DEV `..._only_takes_run_requested_events` | PASS |
| C04 | Happy | 1 event | claim lease 45 s | `claimed_by`, `lease_expires_at = now+45`, `attempts=1`, `published_at` NULL | DEV `..._records_the_owner...` | PASS |
| C05 | Happy | lease còn sống | worker khác claim ở t+59 | None | DEV `..._live_lease_is_not_claimed_again` | PASS |
| C06 | Happy | lease hết hạn | worker khác claim ở t+61 | Nhận lại, `attempts=2`, chủ mới | DEV `..._expired_lease_makes...` | PASS |
| C07 | Happy | dòng gieo `claimed_by='dead'` | claim trước / sau hạn | Chỉ nhận sau hạn, `attempts=2` | DEV `..._seeded_dead_claim...` | PASS |
| C08 | Biên | lease hết đúng `now` | claim ở `expiry`, rồi `expiry+1µs` | Đúng `expiry`: None (so sánh `<` chặt); `+1µs`: nhận | QA `test_qa_lease_expiring_exactly_now...` | PASS |
| C09 | Biên | `next_attempt_at = T0` | claim ở T0-1µs, T0 | None rồi nhận (`<=`) | QA `test_qa_next_attempt_at_equal_to_now...` | PASS |
| C10 | Biên | lease 0 giây | claim ngay cùng thời điểm / +1µs | Không nhận cùng thời điểm, nhận sau 1µs, attempts=2 | QA `test_qa_zero_second_lease...` | PASS |
| C11 | Biên | lease hết hạn từ lâu nhưng `next_attempt_at` T0+30 | claim ở +29 / +30 | Chờ mốc muộn hơn | QA `test_qa_a_lease_that_is_both_expired_and_delayed...` | PASS |
| C12 | Biên | `worker_id` 100 và 101 ký tự | claim | 101 → lỗi DB, dòng không đổi (rollback); 100 → nhận | QA `test_qa_worker_id_of_exactly_100...` | PASS |
| C13 | Biên (unicode) | chủ `công-nhân-Ư-01` | renew/complete/release bằng 5 id gần giống (bỏ dấu, hoa/thường, thừa khoảng trắng, rỗng) | Tất cả False, dòng không đổi; chủ thật complete được | QA `test_qa_vietnamese_worker_ids...` | PASS |
| C14 | Biên | dòng tạo bằng `append` | claim | `attempts=0`, mọi cột claim NULL, `created_at` có giá trị, nhận được | DEV `test_append_leaves...` | PASS |

## B. Không nhận trùng (AC 9, `skipped = 0`)

| ID | Loại | Bước | Mong đợi | File | KQ |
|---|---|---|---|---|---|
| D01 | Happy | 2 connection claim đồng thời (Barrier) × 60 vòng, 1 event/vòng | Đúng 1 người nhận, `attempts=1` | DEV `test_two_claim_loops_never...` | PASS |
| D02 | Happy | 4 claimer, 3 event × 25 vòng | 3 người nhận, 3 event khác nhau | DEV `test_concurrent_claimers_split...` | PASS |
| D03 | Hồi quy / race | 2 claimer tranh 1 event lease đã hết hạn × 40 vòng | Đúng 1 người nhận, `attempts=2` (không phải 3) | QA `test_qa_two_claimers_racing_for_an_expired_lease...` | PASS |
| D04 | Stress | 6 thread xả hàng đợi 40 event (mỗi thread lặp claim đến hết) | Mỗi event đúng 1 lần, `sum(attempts)=40`, mỗi thread thấy event theo thứ tự cũ → mới | QA `test_qa_six_claimers_draining...` | PASS |
| D05 | Race | chủ cũ `complete` đồng thời với worker mới claim sau hạn | Hai kết quả khớp nhau và khớp dòng lưu: hoặc chủ cũ hoàn tất (claim None) hoặc worker mới là chủ (`published_at` NULL) | QA `test_qa_concurrent_claim_and_complete...` | PASS |
| D06 | Chặn khoá | `PublishOutbox` giữ `FOR UPDATE` dòng loại khác | `claim`/`renew`/`complete` dòng requested không bị chặn (kiểm bằng NOWAIT + lock_timeout) | DEV `test_a_claim_is_not_blocked_by_publish_outbox...` | PASS |

## C. renew_lease / complete / release_for_retry không đụng dòng của worker khác

| ID | Loại | Bước | Mong đợi | File | KQ |
|---|---|---|---|---|---|
| R01 | Happy | chủ vs không phải chủ gia hạn | Chỉ chủ gia hạn được; kết quả True/False | DEV `test_renew_lease_extends_only_for_the_owner` | PASS |
| R02 | Đường lỗi | worker A mất lease cho B, A renew | False, dòng giữ B | DEV `..._false_once_another_worker_took...` | PASS |
| R03 | Biên | lease hết hạn chưa ai nhận lại | Chủ cũ vẫn renew được (hành vi do developer chốt, xem mục Ghi chú) | DEV `..._expired_lease_nobody_took...` | PASS |
| R04 | Đường lỗi | renew sau `complete`; id không tồn tại | False | DEV `test_renew_lease_is_false_after_complete...` | PASS |
| R05 | Happy | release_for_retry | Xoá chủ/lease, đặt `next_attempt_at`, `last_error`; chưa tới giờ không nhận; tới giờ nhận, attempts+1 | DEV `test_release_for_retry_delays_the_next_claim` | PASS |
| R06 | Đường lỗi | A đã mất event, A release | False, dòng không đổi | DEV `..._by_a_worker_that_lost_the_event...` | PASS |
| R07 | Happy | `complete` | `published_at` đặt, xoá chủ/lease, không bao giờ nhận lại, complete lần 2 False | DEV `test_complete_sets_published_at...` | PASS |
| R08 | Đường lỗi | `complete` bởi non-owner / "nobody" / id lạ | False, `published_at` NULL | DEV `test_complete_by_a_worker_that_is_not_the_owner...` | PASS |
| R09 | Happy | complete sau 1 lần retry | Giữ `attempts=2`, `last_error` | DEV `test_complete_keeps_the_last_error...` | PASS |
| R10 | Cô lập | 2 event, worker a và b mỗi người một; a thao tác trên event của b | 3 thao tác False; event của b nguyên vẹn; event của a vẫn hoàn tất bình thường | QA `test_qa_operations_on_one_event_never_touch...` | PASS |
| R11 | Cô lập | 7 loại event khác (cancelled, triage, report, generation, vision, checklist, review-branch) | claim → None; complete/renew → False; không dòng nào đổi | QA `test_qa_claim_operations_do_not_complete_or_claim_other_lanes[×7]` | PASS ×7 |
| R12 | Bảo mật | `last_error` | Chỉ tên lớp; thông điệp dài/`token=...` bị từ chối (ValueError), không ghi | DEV `test_last_error_keeps_the_class_name...` | PASS |
| R13 | Bảo mật / biên | 8 chuỗi: rỗng, " ", "Runner Error", "RuntimeError: boom", "a.b", "http://x/execute", "x\n", "0Error" | ValueError "class name"; dòng vẫn do worker giữ, `last_error` NULL | QA `test_qa_last_error_rejects_anything...[×8]` | PASS ×8 |
| R14 | Happy | release lần 2 với lớp lỗi khác | `last_error` bị ghi đè bằng tên mới | QA `test_qa_a_second_release_overwrites...` | PASS |

## D. list_unpublished — lane khác không đổi

| ID | Loại | Bước | Mong đợi | File | KQ |
|---|---|---|---|---|---|
| L01 | Happy | requested ở 5 trạng thái (chưa claim, lease sống, lease hết, backoff, đã published) + cancelled + triage | Chỉ trả cancelled + triage | DEV `test_list_unpublished_never_returns_run_requested...` | PASS |
| L02 | Hồi quy | 150 requested chưa claim + 3 triage + 1 cancelled | Cả 4 loại khác vẫn trả (không bị đói) | DEV `test_a_backlog_of_run_requests...` | PASS |
| L03 | Hồi quy | đủ 7 loại khác (cancelled, triage, report, generation, vision, checklist, review-branch) + 1 requested + 1 triage có `claimed_by/lease/attempts` | Trả 8 dòng khác (kể cả dòng triage mang cột claim), không trả requested, giữ thứ tự `id` | QA `test_qa_every_other_event_type_is_still_listed...` | PASS |
| L04 | Biên | 30 requested + 5 triage, `limit=3` | `LIMIT` chỉ đếm dòng không phải requested: đúng 3 triage | QA `test_qa_list_unpublished_limit_counts...` | PASS |
| L05 | Hồi quy | `mark_published` của loại khác | Rời danh sách, `published_at` đúng | QA `test_qa_mark_published_still_finishes...` | PASS |
| L06 | Hồi quy | `get_by_idempotency_key` sau refactor `_to_domain` | Trả đủ field (kể cả `causation_id`, khoá tiếng Việt), đúng tenant, tenant khác / key lạ → None | QA `test_qa_get_by_idempotency_key_still_returns...` | PASS |

## E. fail_dispatch (K1)

| ID | Loại | Bước | Mong đợi | File | KQ |
|---|---|---|---|---|---|
| F01 | Happy | 3 mã lý do | run `errored`, `version=2`, `result` NULL; 1 activity event `workflow/dispatch/errored`, `metadata.reason_code`, `safe_summary` theo bảng | DEV `test_fail_dispatch_marks_the_run_errored...[×3]` | PASS ×3 |
| F02 | Biên | gọi lại cùng mã | Idempotent (version 2, 1 event) | DEV `..._is_idempotent_for_the_same_reason` | PASS |
| F03 | Đường lỗi | gọi lại mã khác | RunStateError "terminal", event cũ giữ nguyên | DEV `..._refuses_to_replace_a_different_reason` | PASS |
| F04 | Đường lỗi | run `passed/failed/cancelled/skipped` | RunStateError, không đổi, không event | DEV `..._refuses_a_run_that_already_has_an_outcome[×4]` | PASS ×4 |
| F05 | Đường lỗi | run `errored` do runner (không có event dispatch) | RunStateError | DEV `..._errored_run_that_has_a_runner_verdict` | PASS |
| F06 | Biên | mã lạ / rỗng / chuỗi có URL | RunStateError "reason", run vẫn `queued` | DEV `..._rejects_an_unknown_reason` | PASS |
| F07 | Đường lỗi | version lệch | ConcurrentRunUpdateError, không ghi event | DEV `..._with_a_stale_version...` | PASS |
| F08 | Domain | `TestRun.fail_dispatch` | queued → errored, v+1, result None | DEV `test_domain_fail_dispatch...` | PASS |
| F09 | Race | 2 worker (mã khác nhau) `fail_dispatch` cùng run đồng thời × 10 | Đúng 1 thành công, run `errored` v2, đúng 1 activity event | QA `test_qa_two_workers_failing_the_same_run...` | PASS |
| F10 | Race | `run` đọc trước khi hủy; hủy commit; rồi `fail_dispatch` với run cũ | ConcurrentRunUpdateError; run vẫn `cancelled`; không event | QA `test_qa_fail_dispatch_with_a_run_read_before_a_cancel...` | PASS |
| F11 | Race | ngược lại: `fail_dispatch` commit trước, `cancel` với run cũ | ConcurrentRunUpdateError; run vẫn `errored` | QA `test_qa_cancel_after_fail_dispatch...` | PASS |
| F12 | Nguyên tử | `fail_dispatch` rồi rollback | Run vẫn `queued`, không activity event | QA `test_qa_fail_dispatch_and_its_activity_event_roll_back_together` | PASS |
| F13 | Cô lập | 2 run, fail một | Run kia nguyên vẹn; không `TestExecutionResult` giả; `safe_summary` không chứa URL/"Traceback" | QA `test_qa_fail_dispatch_does_not_fabricate...` | PASS |

## F. Migration (AC 11) và hiệu năng index

| ID | Loại | Bước | Mong đợi | File / lệnh | KQ |
|---|---|---|---|---|---|
| M01 | Happy | `alembic heads` | Đúng 1 dòng `c7d9e1f3a5b8 (head)` | CLI + QA `test_qa_head_is_unique...` | PASS |
| M02 | Happy | CLI trên DB tạm trống: `upgrade head` → `downgrade e2a4c6d8f0b1` → `upgrade head` | Cả ba xong, `current` đúng sau mỗi bước | CLI (output ở report) | PASS |
| M03 | Happy | up/down/up trong test với 1 dòng legacy | 6 cột + index, kiểu/nullable/độ dài đúng; dòng cũ còn, `attempts=0` | DEV `test_migration_adds_and_removes...` | PASS |
| M04 | Dữ liệu cũ | 80 requested legacy (30 đã published, 50 chưa) ở revision cũ → `upgrade head` | 80 dòng, mọi cột claim mặc định đúng; 50 dòng chưa published được claim đúng 1 lần mỗi dòng (cơ sở cho bước "đặt lại `published_at`" của phase 4); down + up không mất dòng | QA `test_qa_migration_keeps_legacy_rows...` | PASS |
| M05 | Hồi quy | model và schema đã migrate | Không drift (`compare_metadata` rỗng cho `outbox_events`); đối chứng âm: bỏ index + đổi kiểu cột → bị phát hiện | QA `test_qa_migrated_outbox_schema_has_no_drift...` + DEV `test_the_model_and_the_migrated_schema_agree...` | PASS |
| M06 | Hiệu năng | 12 000 dòng requested, 60 chưa publish, `ANALYZE` | Planner dùng `ix_outbox_events_dispatchable`, không Seq Scan | DEV `test_the_dispatchable_index_serves...` | PASS |

## G. Hồi quy (blast radius: `repositories.py`, `ports.py`, `models.py`, `runs.py`)

| ID | Phạm vi | Mong đợi | KQ |
|---|---|---|---|
| H01 | `tests/test_outbox_publishing.py tests/test_run_routes.py tests/test_checklist_analyzer.py tests/test_activity.py` | pass, skipped=0 | PASS (36) |
| H02 | persistence_schema, create_run, vision_migration_compatibility, temporal_cancellation, run_repository, run_report_repository, checklist_execution, checklist_resolve, run_domain, run_use_cases, reporting_routes, generation_event_processor, checklist_analysis_routes, vision_handoff_repository, temporal_worker_concurrency | pass, skipped=0 | PASS (151) |
| H03 | telemetry, checklist_upload, checklist_runs_routes, checklist_routes, agent_runtime, catalog_routes, vision_results, codex_bridge_repository, vision_live_persistence | pass, skipped=0 | PASS (203) |

Không có test "tái hiện bug cũ" vì phase 1 là tính năng, không phải fix. Hành vi cũ duy nhất bị đổi cố ý (`list_unpublished` bỏ requested) có L01, L02, L03, L04 giữ nguyên các lane khác.
