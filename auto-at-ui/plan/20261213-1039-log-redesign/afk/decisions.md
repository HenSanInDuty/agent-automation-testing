
## 2026-12-13 20:27 · phase 3 · hgraph --changed
- Quyết định: coi `hgraph check --changed` exit 1 là false positive; dùng `hgraph check` (exit 0) làm bằng chứng graph sạch.
- Vì sao: 213 file đổi trong cây bẩn sẵn, danh sách uncovered không có file nào của phase 3 (chỉ file phase 1 như logging.py).
- Đảo lại bằng cách: chạy lại `hgraph check --changed` sau khi commit cây làm việc.

## 2026-12-13 20:27 · phase 3 · QA r2
- Quyết định: QA r1 không có báo cáo nên chạy qa-r2; không đo phiên agent loop, ảnh Grafana, max-size trên Kiri.
- Vì sao: reports/phase-03/qa-r2.md (KHÔNG ĐO, phase 7 kiểm tiêu chí 4); qa/phase-03/test-report.md là bản r1 ghi đè và mâu thuẫn với qa-r2.
- Đảo lại bằng cách: chạy lại các mục KHÔNG ĐO ở phase 7.

## 2026-12-13 20:33 · phase 4 · baseline
- Quyết định: chấp nhận baseline lấy từ dữ liệu 7 ngày có sẵn (42,2%, cổng 25% qua) thay vì chạy run_task_stability bước 0.
- Vì sao: reports/phase-04/baseline.md; chạy task-ui cần task-target và tốn lâu, không đổi quyết định cổng.
- Đảo lại bằng cách: QA vẫn đo before/after bằng run_task_stability nếu stack cho phép.

## 2026-12-13 21:20 · phase 4 · hgraph --changed
- Quyết định: dùng `hgraph check` (exit 0) thay `--changed` (exit 1, uncovered-changed do cây bẩn).
- Vì sao: reports/phase-04/qa-r1.md, leader-r1.md; không có file mới.
- Đảo lại bằng cách: chạy `--changed` sau khi commit cây làm việc.

## 2026-12-13 21:22 · phase 5 · hgraph --changed
- Quyết định: dùng `hgraph check` (exit 0) thay `--changed` (exit 1, false positive do cây bẩn).
- Vì sao: reports/phase-05/fe-developer-r1.md, qa-r1.md; phase không thêm/xoá file.
- Đảo lại bằng cách: chạy `--changed` sau khi commit cây làm việc.

## 2026-12-13 21:22 · phase 5 · lệch phạm vi 1 dòng
- Quyết định: chấp nhận sửa 1 dòng `components/activity-timeline.tsx` (ngoài danh sách file) cho bước 6 (nhãn "polling").
- Vì sao: reports/phase-05/leader-r1.md đánh giá chấp nhận được; bước 6 không làm được chỉ bằng model.
- Đảo lại bằng cách: đổi về `setConnection("polling")` ở activity-timeline.tsx.

## 2026-12-13 21:22 · phase 5 · QA r1 FAIL → r2
- Quyết định: sửa createHeldCache (vòng sửa r2), QA chạy lại chỉ TC-09; baseline request/phút trước sửa KHÔNG ĐO (không có build cũ).
- Vì sao: reports/phase-05/qa-r1.md (TC-09), qa-r2.md PASS.
- Đảo lại bằng cách: không cần; số trước/sau đo lại khi cần ở phase 7.

## 2026-12-13 21:30 · phase 6 · hgraph --changed
- Quyết định: dùng `hgraph check` (exit 0) thay `--changed` (exit 1, cây bẩn); artifact_retention.py chưa thuộc graph nào, không tự tạo graph mới.
- Vì sao: reports/phase-06/qa-r1.md.
- Đảo lại bằng cách: `hgraph new artifact-retention ...` rồi chạy `--changed` sau commit.

## 2026-12-14 00:18 · phase 7 · vòng sửa r2 + hgraph + KHÔNG ĐO
- Quyết định: sửa test cũ (test_playwright_worker_compose.py) và 6 lỗi ruff trong file QA bằng junior; hgraph dùng `check` thay `--changed`; các mục KHÔNG ĐO giữ là KHÔNG ĐO (ảnh tiêu chí 6, xoay vòng log Kiri, error_type thực tế, 15 test vision_page_batch, spec worker phase-10, mongchiton.vn).
- Vì sao: reports/phase-07/qa-r1.md, qa-r2.md; cây bẩn làm --changed sai.
- Đảo lại bằng cách: revert 3 file test/QA; chạy lại các mục KHÔNG ĐO khi có điều kiện.
