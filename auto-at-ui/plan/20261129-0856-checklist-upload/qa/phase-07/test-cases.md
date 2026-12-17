# Phase 7 — test cases (QA r1)

Nguồn: acceptance 8 và "Tiêu chí xong" của `phase-07-export-xlsx.md`. "Dev" = `tests/test_checklist_export.py` (25 ca), "QA" = `tests/test_checklist_phase7_qa.py` (34 ca, một số ca tham số hoá cho hai kiểu chuỗi nên chạy ra 34 mục).
Kết quả: mọi ca PASS (có DB `59 passed`; không DB `49 passed, 10 skipped`, 10 ca skip là ca cần PostgreSQL). Không ca nào FAIL. Dữ liệu vào: workbook tổng hợp 196 dòng của phase 1 (`tests/checklist_workbook.py`: ô gộp dọc cho nội dung/khu/trang, 1000 hàng trống cuối, sheet thứ hai ẩn, ô công thức ở cột H, shared string + rich text + inline string); `shared=False` cho biến thể inline.

| ID | Nhóm | Tiền điều kiện / bước | Mong đợi | Test | Kết quả |
|---|---|---|---|---|---|
| Q7-01 | Happy, AC8 | Xuất 196 dòng, sáu chuỗi xoay vòng; so entry zip (shared và inline) | cùng danh sách và thứ tự, `[Content_Types].xml` đầu, mọi entry trừ `sheet1.xml` giống byte (kể cả `sheet2.xml`, `sharedStrings.xml`), `testzip()` sạch | QA `q7_01` x2; dev `the_copy_has_the_same_entries...` | PASS |
| Q7-02 | Happy, AC8 | Loại `<c>` cột F/G của 196 dòng kiểm khỏi hai bản | phần còn lại giống byte; số `<mergeCell>` và `<row>` bằng gốc | QA `q7_02` x2; dev `outside_the_two_result_columns...` | PASS |
| Q7-03 | Happy, AC8 | Đọc hai cột kết quả của 196 dòng | 392 ô, đúng bằng một trong sáu chuỗi (đủ cả sáu), `s` giữ nguyên; ghi toàn `Đạt` thì không còn `Không có/Sai` ở đâu trong sheet | QA `q7_03` x2; dev `a_styled_cell_keeps_its_style...` | PASS |
| Q7-04 | Happy, AC8 | Parse sheet đã vá bằng `ElementTree` | well-formed; trong mỗi hàng cột tăng dần, không trùng; ô thuộc đúng hàng | QA `q7_04` x2; dev `the_result_cells_are_valid_xml...` | PASS |
| Q7-05 | Hồi quy phase 1 | Đọc bản xuất bằng `open_source` + `build_rows` | đủ 196 dòng cùng `row_no`, page/area/item/content/label (ô gộp vẫn nạp đúng), `orig_desktop/mobile` = chuỗi vừa ghi | QA `q7_05` x2; dev `the_copy_reads_back...` | PASS |
| Q7-06 | Biên | Xuất hai lần cùng đầu vào; xuất chồng lên bản đã xuất với kết quả khác | bytes giống nhau lần một; chồng lên không nhân đôi `t=`, kết quả bằng xuất trực tiếp | QA `q7_06` x2 | PASS |
| Q7-07 | Biên | Chuỗi `a<b>&c"d'`, khoảng trắng đầu/cuối, `]]>`, `&amp;`, tiếng Việt vào `patch_sheet` | XML hợp lệ, đọc lại đúng chuỗi, không thêm `xml:space` | QA `q7_07`; dev `text_is_escaped...` | PASS (ghi chú O-2) |
| Q7-08 | Biên | Ô khác chứa `<`, `&`, `"`, `'`, khoảng trắng hai đầu, tiếng Việt (inline) | ô đó giữ nguyên byte | QA `q7_08` | PASS |
| Q7-09 | Đường lỗi | Ô kết quả có `<f>` (cả hai cột) | không ghi đè, cảnh báo `formula_cell:F2`, `formula_cell:G3`, ô kia vẫn ghi | QA `q7_09`; dev `a_cell_with_a_formula...` | PASS |
| Q7-10 | Đường lỗi | Hàng 400 không tồn tại trong sheet | cảnh báo `row_missing:400`, không tạo hàng, phần còn lại giống byte | QA `q7_10`; dev `a_row_the_sheet_does_not_have...` | PASS |
| Q7-11 | Biên | Ô `AF2`, `FA2`, hàng 22 cạnh `F2` | không nhầm `AF`/`FA`/`F22` với `F2` | QA `q7_11`; dev `af12_is_not_mistaken...` | PASS |
| Q7-12 | Biên | Hàng 0, 1, 2 ô, ô sau cột đích, ô số có `s` | ô chèn đúng thứ tự cột; ô có sẵn giữ `s` | QA `q7_12`; dev ô tự đóng / ô thiếu | PASS |
| Q7-13 | Biên | `t` đứng trước `r`/sau `s`, `t="s"`, `t="str"` | thay chứ không nhân đôi thuộc tính (parse được) | QA `q7_13` | PASS |
| Q7-14 | Biên (quan sát) | Thuộc tính nháy đơn `r='F1'` | xem O-1 | QA `q7_14` + `probe-single-quote.txt` | PASS (test chỉ khẳng định well-formed ở trường hợp nháy đơn toàn bộ); phát hiện O-1 |
| Q7-15 | Biên | `column_letters` 0..799 qua `Z`, `AA`, `ZZ`, `AAA` | khớp hàm đảo | QA `q7_15` | PASS |
| Q7-16 | Happy, AC8 | Bảy trạng thái + `None`, rỗng, lạ (`PASS`, `passed`, `Đạt`, `agent`) | đúng sáu chuỗi; chỉ `pass` ra `Đạt`; còn lại `Chưa chạy` | QA `q7_16`; dev `the_seven_statuses...` | PASS |
| Q7-17 | Stress/hiệu năng | Sheet 20000 hàng trống (>1,5 MB XML) + 196 dòng | một lượt, dưới 10 s, phần ngoài hai cột giống byte | QA `q7_17` | PASS (xem số đo trong báo cáo) |
| Q7-20 | csv | Mọi ô bắt đầu `=`, `+`, `-`, `@` (cả `=`, `+`, `-`, `@` trơn, `-abc`, `- 5`); số `-5`, `+1.5`, `-0.25`, `-1e3`, `-12`, `+7`, `-0`; ô thường | bốn dạng công thức thêm `'`; số thuần giữ nguyên; ô thường không đổi | QA `q7_20`; dev `csv_cells_that_would_run...` | PASS |
| Q7-21 | csv | UTF-8 có BOM + CRLF, tiếng Việt, ngoặc kép cong, dấu phẩy trong ô | BOM và CRLF giữ nguyên, cột F/G đúng, dòng tiêu đề và ô khác không đổi | QA `q7_21`; dev `csv_gets_the_two_columns...` | PASS |
| Q7-22 | csv | Không BOM, LF, ô nhiều dòng trước dòng kiểm | không thêm BOM/CRLF; số hàng tính theo record như phase 1; hàng ngắn được đệm | QA `q7_22`; dev `csv_pads_short_rows...` | PASS |
| Q7-23 | csv, biên | File rỗng, hàng quá cuối, UTF-16, ô 100 000 ký tự | `row_missing` + 0 byte; `csv_malformed` cho UTF-16; ô dài giữ nguyên | QA `q7_23`; dev `csv_that_is_not_utf8...` | PASS (ô 200 000 ký tự bị từ chối vì quá giới hạn trường của `csv`, cùng giới hạn lúc tải lên phase 1) |
| Q7-24 | csv (quan sát) | Ô `- ghi chú`, `-1,5` | xem O-3 | QA `q7_24` | PASS (hành vi ghi nhận) |
| Q7-30 | csv qua HTTP | Upload `.csv`, tạo/phân tích/duyệt/chạy, `GET export.xlsx` | 200 `text/csv; charset=utf-8`, tên `danh-sach-ket-qua.csv`, BOM+CRLF, mỗi dòng kiểm ra đúng chuỗi theo `/results`, ô gốc `=HYPERLINK(...)` thành `'=HYPERLINK(...)`, `-5` giữ, `@SUM(A1)` thành `'@SUM(A1)`, audit `checklist.exported` | QA `q7_30` | PASS |
| Q7-31 | AC7/AC8 | Dòng agent và manual qua HTTP; ép ô agent sang `agent_advisory` ở DB | trước phase 9: `Chưa chạy` (không phải `Đạt`); sau khi ép: `Cần kiểm tay` cả hai cột; các dòng khác vẫn có `Đạt` | QA `q7_31`; dev `an_advisory_is_never...` | PASS |
| Q7-32 | Quyền | id không tồn tại; người ngoài tenant trên checklist chưa duyệt; viewer khi chưa duyệt; sau từ chối | 404 / 404 không lộ `no_results` / 409 `no_results` / 409 `no_results` | QA `q7_32`; dev `before_an_approval...`, `an_outsider_is_told_404...` | PASS |
| Q7-33 | Đường lỗi | Lưu trữ lỗi `ArtifactStorageError`; sha lệch (`ValueError`) | 503; 409 `source_deleted` | QA `q7_33`; dev `a_deleted_source_or_a_checksum_mismatch...` | PASS (ghi chú O-4) |
| Q7-34 | Đường lỗi | `upload.state = deleted` | 409 `source_deleted`, không có audit `checklist.exported` | QA `q7_34`; dev cùng ca | PASS |
| Q7-35 | Happy | Hai ô `fail` ở dòng đầu qua HTTP | `Không có/Sai` ở F và G; mọi dòng kiểm có chuỗi trong sáu | QA `q7_35`; dev `a_finished_run_is_exported...` | PASS |
| Q7-40 | Quyền + header | Fake use case: ánh xạ 404/409/422; tên file có dấu; hơn 20 cảnh báo | 404 `Checklist resource not found.`, 409 `{code}`, 422, `filename*=UTF-8''...`, header cắt 20 + `+10` | dev 2 ca không DB | PASS |
| Q7-41 | Hồi quy | `pytest -k checklist` có DB | không ca nào đỏ | xem test-report | PASS (626 passed) |
| Q7-42 | AC8 mở bằng phần mềm | Excel/LibreOffice mở bản xuất, không báo sửa lỗi | không báo lỗi | chưa chạy được | NOT TESTED (xem test-report) |

Ghi chú:
- O-1: ô nháy đơn đơn lẻ (`<c r='F1' …>` trong hàng nháy kép): `_CELL_REF` chỉ nhận nháy kép nên ô không được nhận, ô mới `F1` được chèn thêm => hai ô `F1`, không cảnh báo (`probe-single-quote.txt`). Hàng nháy đơn thì ra `row_missing`, an toàn. Excel, LibreOffice, openpyxl đều ghi nháy kép; không chặn.
- O-2: không bao giờ thêm `xml:space="preserve"`; sáu chuỗi cố định không có khoảng trắng hai đầu nên chưa phát sinh.
- O-3: chống công thức áp cho mọi ô csv; ô gốc như `- ghi chú` hoặc `-1,5` (dấu phẩy thập phân) bị thêm `'` ở bản xuất.
- O-4: file mất trên RustFS (không phải cờ `deleted`) ra 503, không phải 409 `source_deleted`; phase chỉ nói "đã xoá"; hành vi hợp lý, ghi nhận.
