STATUS: PASS
QA VERDICT: PASS (acceptance 8 đạt bằng automation; phần "mở bằng Excel/LibreOffice" chưa kiểm chứng, do user làm)

# Phase 7 — test report (QA r1, 2026-11-29)

## Môi trường
- Windows 11, Python 3.12.12 qua `uv`, `CODEX_BRIDGE_ENABLED=false`.
- PostgreSQL tạm `qa-p7-pg` (postgres:17-alpine, `127.0.0.1:55843`; cổng 55437 nằm trong dải Windows loại trừ) qua plugin pytest `qa_p7db.py` đặt ngoài repo (scratchpad `q7\`). Đã `docker stop` (`--rm`), `docker ps -a --filter name=qa-p7` = 0.
- Không `docker compose`, không mongchiton, không `.env`; không sửa code sản phẩm, không đụng `benchmark/vision/accuracy/run.py` hay `offline-result.json`.

## Đầu ra thật
| Lệnh | Kết quả | File thô |
|---|---|---|
| QA file, có DB | `34 passed, 2 warnings in 14.07s` | `run-qa-db.txt` (lần đầu 2 fail do test của QA sai: ô csv 200 000 ký tự vượt giới hạn trường, và dòng agent chưa có kết quả agent trước phase 9; đã sửa test, không phải lỗi sản phẩm) |
| Hai file phase 7, có DB | `59 passed, 2 warnings in 20.23s` | `run-db.txt` |
| Hai file phase 7, không DB | `49 passed, 10 skipped, 1 warning in 26.57s` (10 skip đều là ca PostgreSQL) | `run-nodb.txt` |
| Hồi quy `-k checklist`, có DB | `626 passed, 2 skipped, 3203 deselected, 2 xfailed, 37 warnings in 264.93s (0:04:24)` (đo trước khi sửa 4 lỗi ruff trong file QA; sau đó chạy lại file QA: `34 passed`) | `run-regress.txt` |
| `uv run ruff check .` | `Found 11 errors.` = đúng 11 lỗi sẵn có (`run.py:292` + 10 ở `dump_xlsx.py`); 0 lỗi ở file phase 7 và file QA (`ruff check tests/test_checklist_phase7_qa.py`: `All checks passed!`) | `run-ruff.txt` |
| Hiệu năng | sheet 20 000 hàng trống (>1,5 MB XML): xuất trong 0,48 s | `run-perf.txt` |

`hgraph check --changed` (chạy từ `auto-at-ui/`, `hgraph check --changed` thẳng): 121 file vừa đổi, chỉ `[uncovered-changed]` (gồm `checklist_export.py` hai file mới của phase; graph `checklist-upload` lập ở phase 11 theo plan, như phase 5 và 6); không `drift`, không `stale-file`. File thô: `hgraph-check.txt`.

## Coverage so với tiêu chí
- Acceptance 8: entry (Q7-01), diff sheet đích (Q7-02), sáu chuỗi + `s` (Q7-03), XML hợp lệ + thứ tự cột (Q7-04), `AF12`/ô thiếu/ô tự đóng/công thức/hàng thiếu (Q7-09..13), shared và inline (fixture tham số hoá), đọc lại bằng parser phase 1 (Q7-05), workbook 196 dòng có ô gộp của phase 1 (mọi ca Q7-01..06).
- Dòng agent không bao giờ `Đạt` (Q7-16, Q7-31); csv chống công thức, số âm giữ, UTF-8 (Q7-20..24); nhánh csv qua HTTP (Q7-30, mới); quyền 404, 409 `no_results`, 409 `source_deleted`, 503 (Q7-32..34).
- "Không dependency mới": `git diff` không đụng `pyproject.toml`/`uv.lock` (không có trong `git status` ngoài danh sách file của user).
- Stress: có một ca hiệu năng (20 000 hàng trống), vì thay đổi là một lượt `re.sub` trên sheet có thể lớn. Không đụng transaction/lock/query nên không cần stress thêm; ghi `Stress test: không cần thêm — chỉ đọc DB, một lượt regex, không đổi lock`.
- Với fix: không áp dụng (đây là feature).

## Phát hiện không chặn (đề nghị sửa nhỏ)
- O-1 (`apps/control-plane/application/checklist_export.py:52-53`): `_ROW_NO` và `_CELL_REF` chỉ khớp `r="..."` nháy kép. Với `<c r='F1' …>` nháy đơn trong hàng nháy kép, ô không được nhận ra, nên ô `F1` mới được chèn thêm: hai ô cùng địa chỉ, không có cảnh báo (`probe-single-quote.txt`). Hàng nháy đơn hoàn toàn thì ra `row_missing` (an toàn). Excel, LibreOffice, openpyxl đều ghi nháy kép nên file thật không bị; nếu muốn chắc, cho cả hai regex nhận `["']`.
- O-2, O-3, O-4: xem cuối `test-cases.md` (không `xml:space="preserve"`; csv thêm `'` vào mọi ô bắt đầu `-` kể cả `- ghi chú`/`-1,5`; file mất trên RustFS ra 503 chứ không phải 409).

## Chưa test được và lý do
- Mở bản xuất bằng Excel hoặc LibreOffice (phần cuối acceptance 8, tiêu chí phase "kết quả mở file thật có trong báo cáo"): LibreOffice không có trên máy. Excel 16.0 (build 20625) có và COM ẩn chạy được: tự tạo xlsx rồi mở lại thành công (`excel-control.txt`), nhưng `Workbooks.Open` báo `Unable to get the Open property` với cả `sample-original.xlsx` (bản gốc tổng hợp) lẫn bản sao ở thư mục khác (`excel-original.txt`) và `sample-export.xlsx`. Vì bản gốc cũng không mở được nên không phân biệt được lỗi của nền tổng hợp (`styles.xml` tối giản, không có `docProps`, ...) với lỗi của phép vá: kết quả không kết luận. Kiểm tay do user làm: mở `reports/phase-07/sample-export.xlsx` và quan trọng hơn là bản xuất của file Home thật (phase 12), ghi tên người kiểm, phiên bản, có báo sửa lỗi không, F/G hiện đúng chữ không.
  - Tiến trình `EXCEL.EXE` do QA mở và bị sót (PID 16264) đã dừng; không còn tiến trình Excel.
- Xuất sheet Home thật có công thức/định dạng có điều kiện/bảng: không có file thật trên máy (phase 12).
- Sheet dùng tiền tố namespace (`<x:row>`): không có file mẫu; dev ghi nhận sẽ ra `row_missing` cho mọi hàng (không hỏng file).
- `<dimension>`/`spans` không cập nhật khi chèn ô mới: đúng thiết kế (giữ byte); Excel chấp nhận ô ngoài `spans`, chưa xác nhận bằng Excel thật vì mục trên.

## Dọn
Container `qa-p7-pg` đã dừng; không tiến trình nền; không `Excel` còn chạy. Tệp tạm: scratchpad `q7\` (plugin DB, probe, script Excel) và `.pytest-artifacts/tmp-qa7*` (thư mục tạm của pytest).
