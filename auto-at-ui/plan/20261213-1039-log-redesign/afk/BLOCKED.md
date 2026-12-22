
## Phase 6 · production · 2026-12-13 21:30
- Chặn: bước 5 bắt buộc user duyệt trước khi dựng lại `temporal-worker` (job sẽ xoá không hoàn tác dòng `artifacts` + object RustFS).
- Đã làm: nguyên nhân AttributeError = `list_expired`/`delete_expired` nằm nhầm class `SqlAlchemyConfigurationRepository`; đã chuyển sang `SqlAlchemyArtifactRepository` (repositories.py:588,612). 6 test mới (tests/test_artifact_retention.py), leader PASS, QA PASS phần không chạm stack, hgraph check exit 0. Container vẫn chạy mã cũ, chưa xoá gì.
- Số liệu bước 5 (reports/phase-06/step5-stats.txt): 3703 dòng quá hạn, ~2196 kB, cũ nhất 2026-08-22, mới nhất 2026-12-07; chủ yếu artifact-manifest/runner-log (748 mỗi loại), origin-policy/playwright-output/playwright-2 (~720 mỗi loại). Nhịp 100 dòng/giờ, ~38 giờ.
- Cần user: chọn chạy xoá (rebuild temporal-worker) / hoãn / đổi thời hạn trước. Rồi chạy phần QA chạm stack (đếm trước/sau, GET RustFS 3 mẫu, trang run cũ). Kiểm thêm benchmark/vision/accuracy/runs có đọc lại artifact RustFS không.
- Báo cáo: reports/phase-06/{be-developer,leader,qa}-r1.md
