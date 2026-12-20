STATUS: DONE

# Phase 4: cập nhật trang tiến độ (artifact-r1)

File sửa: `plan/20261219-1258-replace-temporal/progress.html` (chỉ Edit, không publish, không viết lại trang).

## Đã làm
- Mục lục: thêm liên kết `#phase-04`.
- Bảng trạng thái tổng: tile `3 / 7` thành `4 / 7`, `4` pending thành `3`; hàng phase 4 thành `completed` (class `phase-done`, có liên kết tới section).
- Thêm `<section id="phase-04">` cuối trang theo mẫu phase 3: Mục tiêu và người làm (4 vai, 3 thẻ), Diff thật (7 file, số lấy từ `git diff --numstat`), Database, Test, Convention, Graph, Ponytail, Điều bất thường, Kết luận, Phase kế (phase 5).

## Số liệu dùng (đối chiếu nguồn)
- Diff git của 7 file: +70 / −152, net −82. Khớp `git diff --stat`. `config.py` là số cộng dồn lẫn phase 1-3; phần phase 4 là 12 dòng xoá (11 khoá và 1 comment). Báo cáo developer ghi −13, trang ghi chú lệch này.
- `test_observability_compose.py` đếm theo git là +10/−3 (báo cáo developer ghi +9/−4); trang dùng số của git.
- Test: 115/115 phép khẳng định live; pytest nhóm A 144 passed / 3 skipped, nhóm B 78 passed, leader 34 passed; ruff chỉ lỗi cũ; hgraph check exit 0.
- AC2-8, 10 đủ số liệu theo yêu cầu (1,58 s; max_overlap 2 và 6; AC4 attempts=3 runner_unavailable; AC6 1198 s gửi / ≥1201,7 s không; AC8a 81,3 s ≤ 116,6 s, attempts=2; 8b, 8c; AC10 ClickHouse có log worker). Vision v4 sống ghi "không chạy được", không tính FAIL.
- Ponytail: 3 ghi chú shrink ở `tests/test_config.py` L95/103/110; không delete/yagni.

## Kiểm tra
- Parser HTML: không thẻ lệch, không thẻ chưa đóng; 5 cặp `<section>`.

## Ghi chú
- Điều chưa chắc: phần "Phase kế: phase 5" liệt kê việc dọn ngoại lệ `temporal-worker` ở test compose, `.env.example`, `config.py:63`. Việc này suy từ báo cáo developer; phase file 5 chưa được đọc để đối chiếu.
- Chờ user: xoá volume `auto-at-ui_temporal-postgres-data` và image `temporalio/*` (chưa xoá), dọn `TEMPORAL_*` trong `.env` thật.
