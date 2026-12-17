STATUS: DONE

Chỉ sửa `progress.html` (bằng Edit) và báo cáo/log này.

- Edit 1: dòng `row-05` của bảng trạng thái, thành Hoàn thành, có link `#phase-05` và ghi chú đo mongchiton.vn. Trang không có số tổng "phase xong/còn lại" nên không cần đổi số.
- Edit 2: chèn `<section id="phase-05">` ngay trước `phase-06`, với các mục Mục tiêu và người làm, Kết quả đo, Diff thật, Cơ sở dữ liệu, Môi trường, Kiểm thử, Convention, Graph, Ponytail, Kết luận của leader, Tiếp theo.
- Số liệu lấy từ plan.md, phase-05 và reports/phase-05; numstat thật: plan.md +88 −20, phase-05 +18 −1 (tổng chưa commit).
- hgraph check --changed: exit 1, 15 file uncovered của phase 02–06.
- Kiểm: thẻ div/section/ul/ol/table/p cân trong phần thêm; không có ký tự lỗi mã hoá.
- Không đụng: dòng "Giới hạn container worker" ở mục Quyết định còn chờ (vẫn là số đo cũ, plan.md vẫn coi là chờ user).
