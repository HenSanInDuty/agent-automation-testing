# Phase 1 — test cases (QA r1)

Chạy trên PostgreSQL 17 dùng một lần (container `qa-p1-pg`, cổng 55761, đã xoá). Viết tắt: X = `tests/test_checklist_xlsx.py`, U = `test_checklist_upload.py`, R = `test_checklist_routes.py`, Q = `test_checklist_phase1_qa.py` (QA thêm). Tất cả "PASS" dưới đây là kết quả lượt chạy 127 + 23 (xem test-report.md).

| ID | Nhóm | Tiền điều kiện / bước | Mong đợi | Test | Kết quả |
| --- | --- | --- | --- | --- | --- |
| A1-1 | Happy | workbook tổng hợp 196 dòng kiểm, 35 ô gộp dọc, 1000 hàng trống cuối; đọc sheet Home | đúng 196 dòng, `row_no` gốc, so với danh sách kỳ vọng độc lập | X `test_home_like_workbook_gives_196_rows...` | PASS |
| A1-2 | Happy | như trên | 35 dòng nhận nội dung từ ô gộp; ô con rỗng trong file | X cùng test | PASS |
| A1-3 | Biên | dòng trống ngoài vùng gộp, dòng đệm, dòng tiêu đề | không bị điền; không là dòng kiểm | X `test_empty_rows_outside_a_merged_range...` | PASS |
| A1-4 | Biên | shared string / inlineStr / rich / công thức / số / ô không có ref | đọc giá trị đã lưu, không tính công thức | X 3 test cell-kinds | PASS |
| A1-5 | Biên | vùng gộp `B2:B1048576` | chi phí theo số dòng giữ, không theo vùng | X `test_a_huge_merged_range...` | PASS |
| A1-6 | Happy HTTP | upload 196 dòng, create, list, get, rows | 201 / 201 / 200 / 200 / 200, `class_counts={"unclassified":196}`, 196 hàng DB | R `test_upload_create_list_get_and_rows` | PASS |
| A1-7 | Real | file thật `CHECKLIST_SAMPLE_XLSX` | 196 dòng / 35 ô gộp | X `test_real_home_sheet...` | BỎ QUA (biến không đặt, file không có trên máy) |
| REJ-1 | Lỗi | `.xlsm` qua HTTP | 422 `macro_workbook`, 0 hàng trong 6 bảng, 0 object, 1 audit `upload_rejected:macro_workbook` | Q `test_every_refused_file...[xlsm]` | PASS |
| REJ-2 | Lỗi | `xl/vbaProject.bin` | 422 `macro_workbook` | Q `[vbaProject]`, X, R | PASS |
| REJ-3 | Lỗi | `xl/externalLinks/` | 422 `external_links` | Q `[external]`, X | PASS |
| REJ-4 | Lỗi | zip bomb (12 MB số 0 nén > 100:1) | 422 `zip_bomb_ratio` | Q `[bomb]`, X | PASS |
| REJ-5 | Lỗi | > 500 entry (501+) | 422 `zip_too_many_entries` | Q `[501+ entries]`, X | PASS |
| REJ-6 | Lỗi | DOCTYPE UTF-8 / UTF-16 BOM / UTF-16-LE không BOM / UTF-32 / ENTITY thuần / trong rels / trong sharedStrings | 422 `xml_doctype` | Q `[DOCTYPE utf8]`,`[utf16]`,`[utf16-le no bom]`,`[ENTITY only]`; X (utf-16-be, utf-32, rels, sharedStrings) | PASS |
| REJ-7 | Lỗi | > 5 MiB (mặc định thật, không hạ cap) | 413 `too_large`, 0 hàng; đúng 5 MiB thì 201 | Q `test_default_cap_is_five_mebibytes...`; R 3 đường (use case, Content-Length, chunked) | PASS |
| REJ-8 | Lỗi | không phải zip/csv: 0 byte, PDF, OLE `.xls`, `.txt`, `.dat`, utf-16 csv, NUL | 422 `not_zip_or_csv` / `csv_not_utf8` / `csv_malformed` | Q `[empty file]`,`[pdf as xlsx]`,`[ole xls]`; X; R | PASS |
| REJ-9 | Lỗi | zip hỏng, mã hoá, trùng entry, tổng giải nén > cap, XML hỏng | 422 mã tương ứng | X | PASS |
| REJ-10 | Lỗi | file bị từ chối rồi gửi lại cùng bytes | vẫn 422, không 409 (chưa lưu gì) | Q `test_a_refused_file_does_not_block...` | PASS |
| REJ-11 | Lỗi | xlsx 501 dòng kiểm ở cấu hình mặc định (500) | 422 `too_many_rows`, không ghi checklist/rows; 500 dòng thì 201 | Q `test_row_limit_500_is_accepted...`; R; X (csv) | PASS |
| LIM-1 | Biên | đúng 500 entry / 501 entry | 500 nhận, 501 `zip_too_many_entries` | Q `test_entry_count_limit...` | PASS |
| LIM-2 | Biên | tỉ lệ nén đúng 100:1 | chưa kiểm đúng biên (khó dựng chính xác); đã kiểm 13,7:1 qua và > 100 bị chặn | X `...stays_under_the_ratio`, Q bomb | PASS (không đo đúng biên) |
| CM-1 | Lỗi | `column_map` thiếu vai trò / trùng cột / vai trò lạ (`note`) | 422 schema | X, R | PASS |
| CM-2 | Lỗi | cột ngoài phạm vi sheet; sheet không có; không có dòng kiểm | 422 `column_out_of_range` / `sheet_not_found` / `no_check_rows`, 0 hàng | X, R | PASS |
| CM-3 | Lỗi | `target_url` ngoài allowlist / `javascript:` / project không có policy | 422 `target_origin_not_allowed` / `invalid_target_url` | R, U | PASS |
| IDEM-1 | Hồi quy | POST /checklists hai lần cùng `upload_id`+`sheet_name` | lần 2 trả 200 cùng id; 1 checklist, 196 dòng | R, U | PASS |
| IDEM-2 | Biên | hai sheet của một upload | hai checklist riêng, mỗi sheet idempotent | Q `test_different_sheets...` | PASS |
| IDEM-3 | Đồng thời | 4 luồng POST cùng upload+sheet | đúng 1 checklist + 196 dòng; mã 200/201/409 | Q `test_parallel_posts...` | PASS (2/2 lần chạy) |
| DUP-1 | Hồi quy | tải lại cùng sha256 | 409 `duplicate_upload` kèm id cũ; xoá rồi tải lại → 201; xoá 2 lần → 204, 1 audit | R, U | PASS |
| DUP-2 | Đồng thời | hai upload cùng sha256 cùng lúc | chạm unique từng phần | U `test_a_concurrent_twin...` | PASS |
| AUTH-1 | Quyền | reviewer/viewer đọc được, tải lên / tạo / xoá → 404 | 404 | R, Q `test_a_viewer_can_read...` | PASS |
| AUTH-2 | Quyền | tenant khác: upload, get, rows, create, delete, list | 404 hết; id lạ 404 | R | PASS |
| AUTH-3 | CSRF | cookie session không có token: POST uploads / POST / DELETE | 403, 0 hàng | R, Q `test_a_missing_csrf_token...` | PASS |
| ROUTE-1 | Biên | `GET /checklists/uploads` (không id) | 404/405/422 có kiểm soát, không 500 / không rơi vào `GET /{id}` thành 200 | Q `test_listing_the_uploads_collection...` | PASS |
| ROUTE-2 | Biên | form thiếu file / project_id sai | 422 | R | PASS |
| ROUTE-3 | Biên | tên file tiếng Việt + `../../etc/passwd` | tên sạch; `storage_key` theo uuid | Q `test_vietnamese_and_hostile...` | PASS |
| ROUTE-4 | Biên | csv BOM + tiếng Việt + dấu phẩy trong ô, qua HTTP | 201, sheet `csv`, dòng đúng | Q `test_csv_upload_over_http...`, X | PASS |
| ROUTE-5 | Lỗi | RustFS hỏng khi put / delete | 503, không ghi hàng, delete rollback | R, U | PASS |
| ROUTE-6 | Kiến trúc | route không import tầng DB | không có `sqlalchemy`, `persistence`, ... | R | PASS |
| MIG-1 | Migration | upgrade c8d0e2f4a6b8 → head, so với models, downgrade, upgrade lại | sáu bảng đủ rồi xoá sạch, bảng cũ còn | U `test_migration_upgrades...` (chạy với DB) | PASS |
| MIG-2 | Hồi quy | test cũ pin revision head | vẫn xanh sau khi thêm migration | `test_vision_handoff_repository.py::test_additive_migration_preserves_legacy_rows_and_defaults`, `test_vision_migration_compatibility.py::test_upgraded_legacy_session_is_readable_without_invented_operations` | **FAIL** — `assert 'd1f3a5c7e9b2' == 'c8d0e2f4a6b8'` (`tests/test_vision_handoff_repository.py:214`) |
| DEP-1 | Phụ thuộc | `pyproject.toml`, `uv.lock` | không đổi | `git status` | PASS |
