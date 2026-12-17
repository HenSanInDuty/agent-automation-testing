STATUS: PASS
QA VERDICT: PASS

GRAPH: `hgraph check --changed` = 121 file vừa đổi, chỉ `[uncovered-changed]` (graph `checklist-upload` lập ở phase 11 theo plan, giống phase 5 và 6); không drift, không stale-file. File thô `qa/phase-07/hgraph-check.txt`.

Đã test: 59 ca có DB (25 của dev + 34 mới của QA), pass 59 / fail 0. Không DB: 49 passed, 10 skipped (ca PostgreSQL). Hồi quy `-k checklist` có DB: `626 passed, 2 skipped, 3203 deselected, 2 xfailed in 264.93s`. `uv run ruff check .`: 11 lỗi, đều sẵn có (`run.py:292`, 10 ở `dump_xlsx.py`); 0 lỗi ở file phase 7 và file QA.

QA bổ sung (`tests/test_checklist_phase7_qa.py`): diff entry và diff sheet đích trên workbook 196 dòng có ô gộp, cả hai kiểu shared string và inline; sáu chuỗi, `s` giữ nguyên, giá trị gốc bị thay; XML hợp lệ và cột tăng dần; xuất lặp và xuất chồng; ký tự XML đặc biệt, khoảng trắng; công thức, hàng thiếu, `AF`/`FA`, thứ tự thuộc tính `t`; csv (bốn dấu, số âm, UTF-8, BOM/CRLF, ô nhiều dòng, file rỗng, UTF-16); nhánh csv qua HTTP; 404/409/503; dòng agent và manual không bao giờ `Đạt`; hiệu năng 20 000 hàng trống 0,48 s.

FAIL: không có.

Phát hiện không chặn:
- `apps/control-plane/application/checklist_export.py:52-53` — `_ROW_NO` và `_CELL_REF` chỉ nhận `r="..."` nháy kép: ô nháy đơn đơn lẻ (`<c r='F1'>` trong hàng nháy kép) không được nhận ra, ô `F1` mới được chèn, ra hai ô cùng địa chỉ, không cảnh báo (`qa/phase-07/probe-single-quote.txt`). Excel/LibreOffice/openpyxl ghi nháy kép nên file thật không dính; đề nghị cho hai regex nhận `["']`.
- csv thêm `'` vào mọi ô bắt đầu `-` kể cả `- ghi chú` và `-1,5`; không thêm `xml:space="preserve"` (sáu chuỗi không cần); file mất trên RustFS ra 503, không phải 409 `source_deleted`. Đều là hành vi chấp nhận được, đã ghi nhận.

Chưa test được:
- Mở bản xuất bằng Excel/LibreOffice (phần cuối acceptance 8, tiêu chí "kết quả mở file thật có trong báo cáo"): không có LibreOffice. Excel 16.0 (build 20625) COM ẩn mở được file do chính Excel tạo, nhưng `Workbooks.Open` lỗi với cả `sample-original.xlsx` (bản gốc tổng hợp) lẫn `sample-export.xlsx`, nên không phân biệt được lỗi của nền tổng hợp với lỗi của phép vá: không kết luận. Kiểm tay do user làm (phần mềm, phiên bản, có báo sửa lỗi không, tên người kiểm); nên làm với bản xuất của sheet Home thật ở phase 12.
- Xuất sheet Home thật; sheet dùng tiền tố namespace; `<dimension>`/`spans` sau khi chèn ô mới (đúng thiết kế giữ byte, chưa xác nhận bằng Excel).

Dọn: `qa-p7-pg` đã dừng và tự xoá (`docker ps -a --filter name=qa-p7` = 0). Tiến trình `EXCEL.EXE` PID 16264 do QA mở và sót đã dừng. Không đụng `run.py`, `offline-result.json`, `.env`, mongchiton, compose; không commit.

Tài liệu:
- `plan/20261129-0856-checklist-upload/qa/phase-07/test-cases.md`
- `plan/20261129-0856-checklist-upload/qa/phase-07/test-report.md`
- tệp thô cùng thư mục: `run-qa-db.txt`, `run-db.txt`, `run-nodb.txt`, `run-regress.txt`, `run-ruff.txt`, `run-perf.txt`, `hgraph-check.txt`, `probe-single-quote.txt`, `excel-control.txt`, `excel-original.txt`
- automation: `tests/test_checklist_phase7_qa.py`; plugin DB tạm ngoài repo: scratchpad `q7\qa_p7db.py`

NEEDS_PERMISSION: không cần.
