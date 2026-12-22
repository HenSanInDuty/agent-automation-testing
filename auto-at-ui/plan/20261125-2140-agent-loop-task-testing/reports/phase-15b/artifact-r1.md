STATUS: DONE

Đã cập nhật `progress.html` bằng Edit (không publish, không nạp skill artifact):
- Tiêu đề "Trạng thái 17 phase"; `row-15` đổi thành "trả ở phase 15b"; thêm `row-15b` (be-developer + fe-developer, bắt buộc, Hoàn thành, phụ thuộc 15); `row-16` phụ thuộc "15, 15b".
- Thêm `<section id="phase-15b">` trước `<!-- PHASE-SECTIONS-END -->`, theo khuôn phase 15: mục tiêu và diễn biến, diff thật, DB, kiểm thử, convention và graph, ponytail, kết luận, phase kế.

Lệnh đã chạy: Grep progress.html; Read các báo cáo nguồn; `git diff --numstat`, `git status --short`, `wc -l` (số liệu diff); Edit x4 trên progress.html.

Lưu ý: số diff là tổng so với HEAD (lẫn phase 08-15, file untracked là số dòng toàn file); báo cáo dev không tách số riêng của 15b nên phần 15b chỉ nêu bằng lời. Chưa mở trang trong trình duyệt để kiểm hiển thị. Nguồn không có số liệu cho "lệch convention khác" ngoài việc thiếu `docs/api-conventions.md`.
