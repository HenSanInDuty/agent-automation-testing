STATUS: DONE

Cập nhật `progress.html` bằng Edit (không viết lại, không publish, không nạp lại skill):
- Meta 7/12; bảng trạng thái: phase 7 = completed, QA "PASS (r1)", có link `#phase-7`; câu dưới bảng; mục "Phase kế tiếp" (phase 8 đủ phụ thuộc 3, 5, 6, 7; 9, 10 cũng mở khoá).
- Thêm section `phase-7` theo khuôn phase 6: Mục tiêu, Ai làm, Diff thật (6 file, +1.455/-0), Database, Stack, Test, Kiểm tay Excel, Quyết định, Convention, Graph, Ponytail, Nợ, Kết luận.

Ghi chú về số liệu:
- Diff của `dependencies/checklists.py` (+21, hiệu số 120 - 99) và `router.py` (+2, hiệu số 10 - 8) là hiệu số so với bảng phase 6, đã chú thích trong trang. Không tách riêng được vì file chưa track.
- Số ca developer 26 (25 ở r1, 1 ở r2): suy từ 25 + 1 và 60 - 34, không đếm trực tiếp (grep `def test_` ra 26 và 28 hàm, QA 34 ca do tham số hoá).
- Ponytail: grep `ponytail:` ở bốn file phase 7 không ra dòng nào.
- Thêm hai nhắc phase 8 ngoài danh sách yêu cầu (cảnh báo ghi đè hai cột kết quả; sửa sau duyệt ra 409 no_results), đều lấy từ phase file và báo cáo.
