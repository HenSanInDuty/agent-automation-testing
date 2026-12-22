STATUS: DONE

Cập nhật `plan/20261213-1039-log-redesign/progress.html` cho phase 6, chỉ bằng Edit.

Đã sửa:
- Bảng trạng thái tổng: phase 6 từ `pending` sang `completed`, QA "required (PASS)"; ô tóm tắt 5/7 sang 6/7, chưa bắt đầu 2 sang 1, phase kế tiếp là phase 7; footer ghi "sau phase 6".
- Section `phase-6`: thay phần "blocked/chưa bắt đầu" bằng nội dung thật: mục tiêu và người làm, hai nguyên nhân gốc (repositories.py:588,612; 12 dòng `file://`), điểm dừng bước 5 (3 703 dòng, ~2,2 MB, 100 dòng/giờ ≈ 38 giờ), kết quả live (88/12 rồi 100/0; 3703−88−100=3515), diff thật, database, test (24 + 39 passed, ruff, hgraph, QA stack PASS), convention, graph, ponytail, kết luận và việc còn lại.
- Giữ nguyên thẻ `<meta name="claude:search">`, khung, class như các section khác.

Ghi chú: số +/− của repositories.py, temporal_worker.py, test_telemetry.py có lẫn thay đổi chưa commit sẵn có (đã ghi trong trang). Số liệu chỉ lấy từ báo cáo phase 6, before-count.txt, step5-stats.txt và `git diff --numstat`.
