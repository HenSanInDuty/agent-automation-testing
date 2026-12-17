STATUS: DONE

Đã cập nhật `progress.html` bằng Edit (2 chỗ), không publish, không commit.
- Bảng trạng thái: hàng 03 thành "Hoàn thành", thêm link `#phase-03`. Hàng 04 giữ "Chờ", phụ thuộc 03 đã thoả.
- Thêm `<section id="phase-03">` trước `<!-- PHASE-SECTIONS-END -->`, theo cấu trúc phase 02: mục tiêu, kết quả chính, diff thật, DB, kiểm thử, convention, graph, ponytail, tồn đọng (a-f), kết luận và phase 04.

Lưu ý số liệu:
- ADR-046 +37 là gộp với phase 02 (+25); phần phase 03 ghi là ước khoảng +12.
- Manifest không do phase 03 đổi ("0 refreshed"); chỉ ghi chú, không đưa vào bảng.
- Dev không có dòng `net:` và không thêm comment `ponytail:`; đã ghi "không có".
- Diff +/− lấy từ `git diff --numstat`; file untracked `tests/test_qa_p3_page_text_snapshot.py` đếm bằng `wc -l` (342).
- Hai tài liệu QA phase 03 được ghi vào section, không kèm số dòng +/−.

Không mở tiến trình nào.
