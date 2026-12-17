# Quyết định của user sau phase 16 r1 (ESCALATE), 2026-11-28

Nguồn: `be-developer-r1.md`.

1. F1 (`routes/runs.py:268` traceparent / `contract.ts:85` 4 khoá) và F2 (renderer assert chữ trạng thái trước): **lập phase sửa mới
   (15c) rồi chạy lại phase 16 vòng r2.**
2. Cách sửa F2: **renderer chỉ assert chữ thấy sau thao tác cuối** (không gắn nhãn trước/sau ở phase 10, không đổi contract).
3. F3 (giá trị trong `0-trace.network`/`resources/*.dat` của trace; chữ tự do của phiên khi câu task chứa giá trị): **chấp nhận,
   cập nhật danh sách nơi khai báo** (ADR-047 nơi 9, Q11) + ghi điều kiện "giá trị chỉ nhập lúc xin draft".
4. Ca âm (i): **chấp nhận `assessment_not_achieved`** (phiên `blocked`) thay cho `locator_unavailable` trên stack thật.

Chưa quyết: F4 (`search-results` 0 ứng viên, test pass nhưng không assert kết quả) — ghi nợ.
