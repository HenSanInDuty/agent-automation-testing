STATUS: DONE

# Phase 5 - cập nhật progress.html (artifact-r1)

File: plan/20261219-1258-replace-temporal/progress.html (chỉ Edit, không viết lại, không publish).

Đã sửa:
- Mục lục: thêm link `#phase-05`.
- Bảng trạng thái: tile 5/7 xong, 2 pending; dòng phase 5 thành `phase-done` + pill `completed`, tên có link tới section.
- Thêm `<section id="phase-05">` sau phase 4, đúng khuôn phase 3/4: mục tiêu và người làm, diff thật, Database (không đụng), Test, QA (bỏ), Convention, Graph, Ponytail, việc ngoài phạm vi chuyển phase 6, kết luận (leader PASS), lệnh rebuild, phase kế (6).

Nguồn: phase-05-rename-job-worker.md, reports/phase-05/{be-developer-r1,leader-r1,ops}.md, git status/diff numstat trong auto-at-ui.

Lưu ý về số liệu:
- Cây bẩn do phase 1-4 nên số +/- của một số file được suy ra bằng phép trừ số phase trước (ghi "suy ra" trong trang): job_worker.py 1/1, test_observability_compose.py net +8.
- Không tách được số thuần phase 5 cho test_job_worker_concurrency.py, test_outbox_publishing.py, test_telemetry.py, graph; để dấu "-" và ghi lý do. Dòng Tổng 21/13 chỉ cộng các dòng có số (mức sàn), net +8.
- config.py (+1/-1) và .env.example (+2/-2) là ước lượng từ nội dung diff, ghi rõ trong trang.
- Test: dev 136 passed/5 skipped/0 failed; leader 134 passed/5 skipped/2 errors (rustfs fixture timeout do Kiri); 2 test outbox_publishing:231,249 skip, chạy lại ở phase 7.
