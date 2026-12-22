# Phase 6 test cases (phần không chạm stack)

| ID | Nhóm | Nội dung | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|---|
| T1 | Happy | test_expiry_deletes_bytes_before_tenant_scoped_metadata | xoá byte rồi metadata, deleted=1 | pass | PASS |
| T2 | Biên | test_an_artifact_that_is_not_yet_due_is_left_alone | chưa hạn không bị đụng | pass | PASS |
| T3 | Lỗi | test_one_failing_delete_does_not_block_the_rest... | failed=1, metadata còn | pass | PASS |
| T4 | Biên | test_one_round_deletes_at_most_one_hundred_artifacts | 150 quá hạn -> xoá 100, còn 50 | pass | PASS |
| T5 | Tái hiện bug | test_the_real_artifact_repository_can_run_the_expiry_round (SQLite, repo thật; dòng chưa hạn, NULL, tenant khác, limit=1) | chạy được vòng, chỉ xoá 1, 3 dòng còn | pass | PASS |
| T6 | Biên/bảo mật | test_delete_expired_is_scoped_to_the_tenant | tenant khác False, đúng tenant True | pass | PASS |
| T7 | Đọc code | list_expired: `retention_until IS NOT NULL AND retention_until <= before`, order by retention_until,id, `.limit(limit)` (repositories.py:588-596); execute truyền cutoff=now(UTC), limit=100 | khớp `<= now()`, 100/vòng | khớp | PASS |
| T8 | Đọc code (tái hiện đỏ) | list_expired/delete_expired nằm trong SqlAlchemyArtifactRepository (549-618); trước sửa nằm ở SqlAlchemyConfigurationRepository nên T5/T6 ném AttributeError (be-developer đã ghi 2 failed trước sửa). T5/T6 gọi thẳng lớp thật nên sẽ đỏ nếu hai method bị chuyển đi lại | đỏ khi hoàn tác | xác nhận bằng đọc code, không chạy hoàn tác | PASS (đọc code) |
| R1 | Hồi quy | test_telemetry, test_rustfs_artifacts, test_run_routes, test_checklist_upload | không vỡ | 35 passed tổng, 33 skipped (cần Postgres host) | PASS |
| S1 | Stack | đếm trước/sau, GET RustFS, trang run cũ, dựng lại temporal-worker | - | CHƯA CHẠY, chờ user duyệt bước 5 | N/A |
