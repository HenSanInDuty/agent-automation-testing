STATUS: DONE (bước 5 một phần: không có LibreOffice trên máy; file mẫu để user mở bằng Excel)

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md` (chỉ mục trỏ về AGENTS.md), ADR-049; phase file + plan.md
- graphs: không graph nào phủ file checklist (graph `checklist-upload` lập ở phase 11, đã biết); `hgraph brief` báo 0 file bị phụ thuộc
- blast radius: 0 (3 file mới + 2 sửa nhỏ; không đổi chữ ký hàm có sẵn)

## Impact inventory
- Database: không đụng (chỉ đọc). Không migration. Audit `checklist.exported` (khi có ô bị bỏ qua: `checklist.exported:skipped_<n>`).
- Tạo: `apps/control-plane/application/checklist_export.py` (vá sheet, csv, use case), `apps/control-plane/api/v1/routes/checklist_export.py` (route `GET /checklists/{id}/export.xlsx`), `tests/test_checklist_export.py`.
- Sửa: `api/v1/router.py` (+2 dòng), `api/v1/dependencies/checklists.py` (+`checklist_exports`).
- KHÔNG sửa `infrastructure/persistence/checklist_repository.py` dù phase liệt kê: `get_upload`, `list_rows`, `get_checklist`, `project_of` đã đủ (thang: dùng cái có sẵn).
- Public contract mới: route + header `X-Export-Warnings`. Không env/config mới, không dependency mới (stdlib: `zipfile`, `re`, `csv`).
- Không đổi chữ ký hàm nào; caller bị ảnh hưởng: không.

## Thiết kế (ladder)
- Dùng lại `ChecklistExecutions.results()` (phase 6) cho quyền READ, 409 `no_results`, projection; không viết lại truy vấn approval.
- Dùng lại `open_source` / `XlsxSource._sheets` (đọc, không sửa phase 1) để kiểm file đã lưu và lấy đường dẫn XML của sheet; truy cập `_sheets` là thuộc tính private của module cùng package, có `noqa: SLF001` và comment. Đổi lại không phải viết lại phần tra `workbook.xml.rels`.
- Vá bằng một lượt `re.sub` trên `<row>`, trong hàng đọc `<c>`; cột lấy từ `_split_ref` của phase 1 nên `AF12` không bị nhầm `F12`. Không dùng ElementTree để ghi.
- Chỉ sáu chuỗi cố định ghi ra; `escape()` vẫn gọi (rẻ, test riêng). `xml:space="preserve"` không thêm: sáu chuỗi không có khoảng trắng đầu/cuối (code chết nếu thêm).
- Hành vi chọn theo phase text: `plan_current` False (sửa dòng sau khi duyệt) trả 409 `no_results`, vì phase nói "approval khớp plan_hash hiện tại". Nếu PM muốn vẫn cho tải kết quả cũ thì đổi một dòng.
- "Mọi dòng kiểm" = mọi hàng của `list_rows` (spacer đã bị `build_rows` loại ở phase 1); hàng chưa có ô kết quả → `Chưa chạy`.
- csv: ghi bằng `csv`; chống công thức áp cho MỌI ô của bản xuất (không chỉ hai cột kết quả, vì ô gốc do người dùng/kẻ tấn công kiểm soát và được chép lại); số thuần (`-5`, `+1.5`) giữ nguyên. Giữ BOM, kiểu xuống dòng gốc. Tên `<gốc>-ket-qua.csv`.
- Ô chưa tồn tại được chèn dạng `<c r="F5" t="inlineStr">` không có `s` (không có kiểu để kế thừa); ô có sẵn giữ `s`.
- Lỗi lưu trữ: sha256/size lệch (`ValueError`) hoặc `upload.state == "deleted"` → 409 `source_deleted`; `ArtifactStorageError` → 503 (giống route phase 1).

## Giới hạn / chưa phủ
- Đường csv qua route (upload csv thật, tạo checklist, chạy, xuất): chỉ phủ ở mức hàm `export_csv`; nhánh chọn csv trong use case (`suffix == ".csv"`) chưa có test HTTP.
- Sheet dùng namespace prefix (`<x:row>`): regex không thấy hàng nào, mọi hàng báo `row_missing`, file trả về không đổi. Excel/LibreOffice không ghi kiểu đó; chưa có file thật để thử.
- `<dimension>`, `spans` không cập nhật (giữ byte theo acceptance); ô chèn ngoài `spans` là gợi ý, Excel chấp nhận, nhưng chưa xác nhận bằng Excel thật.
- Ô gốc dạng `t="str"`/`t="e"` có `<v>` được thay bằng inlineStr; ô có `<f>` thì bỏ qua.

## Kết quả test (output thật)
Test phase, có PostgreSQL tạm (`p7-pg`, cổng 55812 vì 55437 nằm trong dải loại trừ của Windows, plugin ngoài repo `scratchpad\p7\p7db.py`):
```
tests/test_checklist_export.py  25 passed, 2 warnings in 9.17s
```
Không DB (không có container): `21 passed, 4 skipped, 1 warning in 12.46s` (`phase-nodb.txt`).
Hồi quy `-k checklist` có DB (`regress-checklist-db.txt`):
```
592 passed, 2 skipped, 3203 deselected, 2 xfailed, 37 warnings in 250.85s (0:04:10)
```
`uv run ruff check .`: `Found 11 errors` = đúng 11 lỗi sẵn có (`benchmark\vision\accuracy\run.py:292` + 10 ở `reports\survey\input\dump_xlsx.py`); 0 lỗi ở file phase 7 (`ruff.txt` là lần chạy trước khi sửa 3 lỗi E501/import trong file test; lần chạy cuối ghi ở trên).
`hgraph check --changed`: exit 1, chỉ `[uncovered-changed]` (120 file, gồm 2 file mới `checklist_export.py` của phase này; graph lập ở phase 11, đã biết). Không drift, không stale-file. Đầu ra: `hgraph-check-changed.txt`.

## Acceptance 8 -> test
| Yêu cầu | Test |
|---|---|
| Cùng danh sách và thứ tự entry; `[Content_Types].xml` đầu | `test_the_copy_has_the_same_entries_in_the_same_order_and_only_the_sheet_changes` |
| Mọi entry trừ XML sheet đích giống byte; `sharedStrings.xml` không đổi | cùng test (danh sách entry đổi = đúng `[SHEET]`) |
| Sheet đích: loại `<c>` hai cột kết quả của dòng kiểm, phần còn lại giống byte (`<row>`, `<mergeCells>`, `<dimension>`, `<cols>`) | `test_outside_the_two_result_columns_of_the_check_rows_the_sheet_is_byte_identical` |
| XML hợp lệ, ô tăng dần theo cột | `test_the_result_cells_are_valid_xml_with_cells_in_increasing_column_order` |
| Giữ `s`, đúng sáu chuỗi; bảy trạng thái + chưa có hàng; không chuỗi nào khác | `test_the_seven_statuses_and_a_missing_row_...`, `test_a_styled_cell_keeps_its_style_...` |
| `agent_advisory` -> `Cần kiểm tay` | `test_an_advisory_is_never_written_as_a_pass` + bảng trạng thái |
| Ô tự đóng, ô thiếu, công thức, `AF12`/`F12`, hàng thiếu | 5 test "patch on small sheets" |
| Đọc lại bằng parser phase 1, cùng số dòng (cả 196 dòng + 1000 hàng trống) | `test_the_copy_reads_back_...`, `test_the_default_196_row_sheet_...` |
| csv chống công thức | `test_csv_cells_that_would_run_as_formulas_...` + 3 test csv khác |
| Route: 404 thiếu quyền / khác tenant, 409 `no_results` (chưa duyệt, đã duyệt chưa chạy, sửa kế hoạch sau duyệt), 409 `source_deleted` (sha lệch, upload đã xoá), header | 4 test DB + 2 test route không DB |

## Bước 5 — mở bằng phần mềm
- LibreOffice: `where soffice` / `which soffice` / `C:\Program Files\LibreOffice\program\soffice.exe` đều không có; không có image docker nào chứa LibreOffice. Không chạy được `--convert-to csv`.
- Thư mục `C:\Program Files\Microsoft Office` có nhưng KHÔNG tự động hoá Excel từ nền (có thể treo hộp thoại). Chưa mở bằng Excel/LibreOffice; mục "tên người kiểm, có báo sửa lỗi không" còn trống: cần user.
- File để user mở tay (chỉ dữ liệu tổng hợp, 24 dòng, đủ sáu chuỗi và dòng thiếu ô):
  - `D:\Person\CaoHoc\KhoaLuanTotNghiep\agent-at\auto-at-ui\plan\20261129-0856-checklist-upload\reports\phase-07\sample-export.xlsx`
  - Bản gốc cùng nguồn để phân biệt lỗi do nền tổng hợp và lỗi do phép vá: `...\phase-07\sample-original.xlsx` (nền tổng hợp có `styles.xml` tối giản; nếu Excel báo sửa lỗi ở cả hai thì lỗi là của nền).
  - Cần ghi lại: phần mềm + phiên bản, có thông báo sửa lỗi không, ô F/G hiện đúng chữ không.
- Việc còn lại với file thật (không có trên máy): xuất bản của sheet Home thật và mở bằng Excel; thuộc phase 12/QA.

## GRAPH_UPDATE
- graph đã cập nhật: không có graph phủ vùng checklist; theo plan `checklist-upload` lập ở phase 11. File mới cần đưa vào lúc đó: `apps/control-plane/application/checklist_export.py`, `apps/control-plane/api/v1/routes/checklist_export.py`, `tests/test_checklist_export.py`.
- hgraph check --changed: xem trên (chỉ uncovered-changed).

## Dọn dẹp
Container `p7-pg` đã dừng và tự xoá (`docker ps -a --filter name=p7-pg` = 0). Không tiến trình nền. Không đụng `benchmark/vision/accuracy/run.py`, `offline-result.json`, `.env`, mongchiton, stack. Không commit.
Ngoài repo: `scratchpad\p7\p7db.py`, `make_sample.py`.
