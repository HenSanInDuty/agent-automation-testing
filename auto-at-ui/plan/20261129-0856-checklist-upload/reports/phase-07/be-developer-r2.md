STATUS: DONE (nguyên nhân Excel báo sửa chưa tái hiện được từ phép vá; cần user mở lại mẫu mới)

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md`, ADR-049 (đã đọc ở r1)
- graphs: không graph nào phủ file checklist (graph lập ở phase 11)
- blast radius: 0; chỉ sửa 2 regex trong `application/checklist_export.py` và thêm 1 test

## 1. Nguyên nhân Excel báo sửa chữa

### Đã loại bằng diff (sample r1, entry theo entry)
`sample-original` và `sample-export` (r1): 8 entry cùng tên, cùng thứ tự, cùng kiểu nén (8) và cờ (0); chỉ `xl/worksheets/sheet1.xml` khác. Sau khi bỏ các `<c>` cột F/G, hai sheet giống byte. Trong bản xuất: 275 ô, 275 địa chỉ khác nhau (không trùng); 46 hàng; cột tăng dần; `<mergeCells>` y nguyên; `spans="1:8"` phủ cột G. Không thuộc tính trùng, không đổi namespace, `sharedStrings.xml` giữ nguyên (`uniqueCount` = 65 = số `<si>`). Nghi vấn của điều phối: thứ tự phần tử con, spans, dimension (gốc không có `<dimension>`), `t="inlineStr"` thiếu `<is><t>`, `<v>` sót, calcChain (gốc không có) — đều không phải. Đoạn XML (mẫu r1, hàng 2 và hàng 11 có ô chèn):
```
trước: <c r="F2" s="1" t="s"><v>12</v></c><c r="G2" s="1" t="s"><v>12</v></c>
sau:   <c r="F2" s="1" t="inlineStr"><is><t>Đạt</t></is></c><c r="G2" s="1" t="inlineStr"><is><t>Cần kiểm tay</t></is></c>
chèn:  ...<c r="F11" s="1" t="inlineStr"><is><t>Không có/Sai</t></is></c><c r="G11" t="inlineStr"><is><t>Lỗi chạy</t></is></c></row>
```
Mỗi ô đúng ECMA-376 §18.3.1.4 (`c`) và §18.3.1.53 (`is`).

### Bằng chứng thực nghiệm (Excel 16.0 qua COM ẩn, `DisplayAlerts=false`)
Máy dò: một file cố ý hỏng (ô `r="ZZZ"` và F/G đảo thứ tự) làm `Workbooks.Open` lỗi "Unable to get the Open property"; file Excel tự ghi mở được. Nên `Open` thành công = Excel không cần sửa chữa. Mọi `EXCEL.EXE` mở ra đã dừng (`tasklist` = 0).
| File | Kết quả |
|---|---|
| Excel tự tạo (`xl-made.xlsx`, có calcChain, ô gộp, nền màu, công thức) | mở được |
| Cùng file sau khi chạy `export_xlsx` thật (ô chèn, ô thay) | MỞ ĐƯỢC; đọc lại F2:G12 ra đúng 6 chuỗi, ô gộp, màu nền, công thức còn |
| Gói Excel + `sheet1/sharedStrings/styles` của mẫu tổng hợp r1 chưa vá | mở được |
| Cùng gói + `sheet1.xml` ĐÃ VÁ của mẫu r1 (`sharedStrings` count lệch vì F/G không còn tham chiếu) | MỞ ĐƯỢC |
| Gói tổng hợp r1 nguyên bản (cả bản gốc lẫn bản xuất), kể cả khi thêm Override content-type, styles đầy đủ, bỏ ô gộp/công thức/rich text/spans/ẩn, hoặc sheet chỉ một ô | KHÔNG mở được (COM) |
Kết luận: phần sheet do phép vá sinh ra được Excel chấp nhận khi đặt trong gói hợp lệ. Gói tổng hợp của `tests/checklist_workbook.py` (thiếu quan hệ workbook→styles/sharedStrings, thiếu Override cho sheet/styles/sst...) tự nó bị Excel 16 từ chối ở đây, kể cả bản chưa vá. Điều đó mâu thuẫn với báo cáo của user ("bản gốc mở bình thường"): tôi KHÔNG giải thích được vì sao user thấy khác (khác bản Excel / chế độ Protected View?). Chưa có "Repaired Records" của Excel nên không chỉ ra được một dòng XML cụ thể gây báo sửa; tôi không dám nói đã tìm ra nguyên nhân gốc. Phép vá giữ nguyên (đúng spec, test xanh, Excel chấp nhận trên gói hợp lệ), không đổi thiết kế.

## 2. Đã sửa
- `application/checklist_export.py`: `_ROW_NO` và `_CELL_REF` nhận cả `r="…"` và `r='…'` (backreference `\1`); `patch_sheet` đọc nhóm 2. Test tái hiện viết TRƯỚC khi sửa (fail: `row_missing`), sau sửa pass: `test_single_quoted_row_and_cell_references_are_recognised` (`tests/test_checklist_export.py`).
- Mẫu mới: `reports/phase-07/sample-original.xlsx` do CHÍNH Excel tạo (sheet Home, 24 dòng kiểm, ô gộp trang/khu vực, nền màu, công thức ở cột H, nhiều ô G trống không có `<c>`, ô G trống có định dạng), `sample-export.xlsx` là bản `export_xlsx` thật của nó (cùng gói, chỉ `xl/worksheets/sheet1.xml` khác; 0 cảnh báo; mọi trạng thái xuất hiện). Cả hai: Excel COM `Open` = OK. Mẫu tổng hợp cũ đổi tên `*-synthetic-r1.xlsx` (đừng dùng).
  Đoạn trước/sau của mẫu mới (hàng 5, ô G5 chèn mới):
  ```
  trước: ...<c r="E5" t="s"><v>22</v></c><c r="F5" s="1" t="s"><v>13</v></c></row>
  sau:   ...<c r="E5" t="s"><v>22</v></c><c r="F5" s="1" t="inlineStr"><is><t>Chưa chạy</t></is></c><c r="G5" t="inlineStr"><is><t>Đạt</t></is></c></row>
  ```

## 3. Acceptance 8 có cần đổi chữ không
Không. Không phải đổi `spans`, `dimension` hay bất cứ thứ gì ngoài hai cột kết quả. Chữ "giống byte" giữ nguyên.

NEEDS_USER_INPUT
- cần: mở `sample-export.xlsx` (mới, ở `plan/20261129-0856-checklist-upload/reports/phase-07/`) bằng Excel đang dùng; ghi có báo sửa chữa không. Nếu vẫn báo: gửi nội dung "Repaired Records" (mục log lỗi Excel hiển thị khi bấm "Open and Repair") để chỉ ra phần tử cụ thể; và cho biết bản gốc `sample-original.xlsx` mới có báo không.

## 4. Test (output thật)
Có DB (`p7r2-pg`, cổng 55813), `test_checklist_export.py` + `test_checklist_phase7_qa.py`:
```
60 passed, 2 warnings in 21.57s
```
Không DB: `50 passed, 10 skipped, 1 warning in 26.72s`.
Hồi quy `-k checklist` có DB (`r2-regress-checklist-db.txt`): `627 passed, 2 skipped, 3203 deselected, 2 xfailed, 37 warnings in 343.42s`.
`uv run ruff check .`: `Found 11 errors` (đúng 11 lỗi sẵn có: `run.py:292` và 10 ở `dump_xlsx.py`; 0 ở file phase 7).
`hgraph check --changed`: chỉ `[uncovered-changed]` (đã biết, graph phase 11).

## GRAPH_UPDATE
- không cần — không thêm/xoá file mã, không đổi quan hệ import (graph checklist lập ở phase 11)
- hgraph check --changed: chỉ uncovered-changed

## Dọn dẹp
`p7r2-pg` đã dừng (`docker ps -a --filter name=p7r2` = 0). `EXCEL.EXE` = 0 tiến trình. Không commit. Công cụ ngoài repo: `scratchpad\p7\` (`tryopen.sh`, `patch_real.py`, `variants*.py`).
