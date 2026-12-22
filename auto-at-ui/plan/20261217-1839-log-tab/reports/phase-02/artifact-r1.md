STATUS: DONE

# Artifact phase 2, round 1

Cập nhật `plan/20261217-1839-log-tab/progress.html` chỉ bằng Edit (không viết lại trang):

- Dòng ttiêu đề phụ: "sau khi phase 2 xong phần việc".
- Bảng trạng thái: phase 2 thành badge "xong, còn 1 mục QA chưa làm" (b-warn), tên có link `#phase-2`; "Phase kế tiếp" thành phase 3 sau khi user quyết điểm nợ phase 2.
- Thêm `<section id="phase-2">` theo khung phase 1: mục tiêu và ai làm, diff thật (9 file), DB (ClickHouse, Postgres không đụng, rollback), test, thử ClickHouse chết 30 s và 12 phút, convention, graph, ponytail, leader/QA, điểm cần user biết (5 mục), báo cáo gốc.
- `<meta name="claude:search">` sửa cuối cùng.

Số liệu diff: `git diff --numstat` (fluent-bit.conf +22, docker-compose.yml +28, .env.example +5, tests/test_observability_compose.py +142; đều −0), `wc -l` (Dockerfile 7, init.sql 34, users.xml 55, config.xml 34, ADR-052 77). Các số khác lấy từ be-developer-r1.md, leader-r1.md, qa-r1.md, outage-summary.md, test-baseline.md.

Ghi chú: `tests/live_qa_log_tab_p2.py` (QA báo ở qa-r1.md) không còn trên đĩa nên không liệt kê vào diff. Không đọc `qa/phase-02/test-report.md` vì qa-r1.md đã tóm tắt đủ số liệu cần.
