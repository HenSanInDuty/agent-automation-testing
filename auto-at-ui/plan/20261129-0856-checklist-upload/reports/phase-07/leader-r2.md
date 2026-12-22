STATUS: PASS

# Leader r2 — Phase 7

## 1. Bản sửa regex
- `checklist_export.py:52-53`: `_ROW_NO = \sr=(["'])(\d+)\1`, `_CELL_REF = \sr=(["'])([A-Za-z]+\d+)\1`. Backreference `\1` bắt buộc nháy đóng giống nháy mở, nên `r="1'` không khớp. Giá trị nằm ở nhóm 2; cả hai chỗ dùng (`:98`, `:133`) đã đổi sang `group(2)`.
- Tiền tố `\s` ngăn khớp nhầm vào thuộc tính khác như `xr:uid`. Hai regex chỉ tìm trong thẻ mở (cắt tới `>` đầu tiên) nên không bắt thuộc tính của phần tử con.
- Hàng nháy đơn lẫn ô nháy kép (và ngược lại): mỗi regex xử lý độc lập từng thẻ, không phụ thuộc nhau. Ô chèn mới luôn dùng nháy kép (`:112`), hợp lệ XML.
- Test `test_single_quoted_row_and_cell_references_are_recognised` (`tests/test_checklist_export.py:303`) có assert thật: không cảnh báo, F1/G2 thay tại chỗ không nhân đôi, 4 địa chỉ ô khác nhau. Có phủ trường hợp nháy lẫn trong cùng một sheet (`s='2'`, `t='s'`).
- Không phát hiện lỗi mới.

## 2. Lập luận nguyên nhân Excel báo sửa
- Dev tự nhận không tìm ra dòng XML gây lỗi và không khẳng định nguyên nhân gốc; điều này trung thực. Bằng chứng: gói tổng hợp của test bị Excel COM từ chối kể cả khi chưa vá; `sheet1.xml` đã vá đặt vào gói do Excel tạo thì mở được; `export_xlsx` thật trên file Excel tạo cũng mở được.
- Mâu thuẫn còn lại: user ở r1 báo bản gốc tổng hợp mở bình thường. Dev chưa giải thích được (khác phiên bản Excel / Protected View). Đây là điểm mở, không phải bằng chứng phép vá sai.
- Rủi ro còn lại: thấp. Phép vá chỉ sinh ô `inlineStr` đúng spec, giữ nguyên mọi phần khác của gói; user xác nhận ở `user-excel-r2.md` rằng cả mẫu gốc và mẫu xuất do Excel tạo mở bình thường. Không đủ lý do chặn phase.

BLOCKING: không có.

OPTIONAL
- Nếu sau này có file thật của khách báo sửa chữa, lấy nội dung "Repaired Records" để định vị phần tử cụ thể.

EVIDENCE
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_checklist_export.py --basetemp=.pytest-artifacts/tmp-ld7b -p no:cacheprovider -q` → `22 passed, 4 skipped, 1 warning in 13.68s` (4 skip là test cần DB).
- `uv run ruff check apps/control-plane/application/checklist_export.py` → `All checks passed!`
- Hai file ở trạng thái untracked nên không có `git diff`; đã đọc trực tiếp mã.
