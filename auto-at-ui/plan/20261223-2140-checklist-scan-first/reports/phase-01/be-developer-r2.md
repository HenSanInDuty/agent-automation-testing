STATUS: DONE (điểm dừng 45 s không bị vượt: 36,0-41,5 s; biên mỏng, quyết định thuộc phiên chính, xem mục "Điểm dừng")

# be-developer vòng 2, phase 01 "Đo thử trên fixture"

CONTEXT_CHECK
- conventions: docs/code-standards.md (3 mục), AGENTS.md qua brief; repo không có docs/api-conventions.md (brief không liệt kê); phase không đổi API nên bám code-standards + pattern test fixture cũ
- graphs: checklist-upload, task-ui-stability (hai file mục tiêu thuộc cả hai)
- blast radius: 0 file bị phụ thuộc / 4 file phụ thuộc (hgraph brief)

## Impact inventory

- Database: không đụng.
- File sửa (đều là fixture, đúng "File liên quan" của phase): `benchmarks/targets/task-ui/server.mjs` (các trang `/scan`, `/scan-clean`, `/scan-heavy`, `/scan-changed`, `/scan-slow`, endpoint `/api/scan/*`, `/__sentinels`; vòng này chỉ ngắt lại một dòng chú thích quá dài và thêm "S20 là /scan-clean, S22 là /scan-slow"), `tests/test_checklist_fixture.py` (10 test mới; vòng này chỉ sửa 20 dòng vượt 100 ký tự). Tạo: `reports/phase-01/spike.md`, `raw/`. Không đụng file sản phẩm khác, không đụng `checklist-oracle.json`.
- Public contract: không đổi. Caller: không có hàm bị đổi chữ ký.
- Test hiện có phủ vùng này: `tests/test_checklist_fixture.py` (8 test cũ vẫn qua).

## Đối chiếu từng bước với phase

| Bước | Trạng thái | Ghi chú |
|---|---|---|
| 1 đọc survey và `/checklist` | xong (vòng 1) | |
| 2 trang fixture | xong, kiểm lại đủ ca: S1-S22 (chỉ thiếu ghi chú mã S20, S22 trong server.mjs, đã thêm vào đầu file); mọi ca ở bước 2 của phase có mặt (link nav/footer, nút trùng, nút không tên, desktop/mobile, dưới màn hình đầu, ảnh tải/404/lazy/nhóm ba, XHR lồng 3 cấp, 500, thân không phải JSON, >200 000 byte, khoá id/lạ, 5 giá trị đánh dấu, 4 ca `api_text_match`, 6 loại href, `/scan-clean`, `/scan-heavy`, `/scan-changed` 3 chế độ, `/scan-slow`) | không phải viết lại |
| 3 spec thử | xong (vòng 1: `scan-spec.mjs`) | hai test, `test.use` như `spec_header`, `response` đăng ký trước `goto`, `page.evaluate`, `getByRole.count()`, clip+fullPage JPEG 60, `attach`, `AUTOAT_SCAN` |
| 4 hai bộ kiểm nguồn | **làm vòng này** | spec quét và hai spec thử qua cả `validate_playwright_test_source` (Python) và `assertAllowedGeneratedSource` (worker); danh sách từ cấm trong spike.md mục 8 |
| 5 số đo | xong; thiếu `/scan-clean`, `/scan-changed`, `/scan-slow`, kiểu đọc thân: **đo vòng này** | `/scan` x3, `/scan-heavy` x3 (+2 lần phiên 1), các trang còn lại x1, 4 cách đọc thân x1 |
| 6 run thật qua stack | **chưa đo được**, chuyển phase 04 | ràng buộc lượt này cấm đụng stack local; đã đo `kind` thật và `tests[].attachments` qua `executeRequest`; phép đo còn thiếu nêu ở spike.md mục 3 dòng cuối |
| 7 spike.md | xong | |
| 8 điểm dừng | không kích hoạt | xem dưới |

## Giải thích số artifact (mục 4 của spike.md)

Mỗi crop thành hai artifact: file gốc `outputPath(...)` nhận kind cũ `playwright-<N>`, bản Playwright sao chép khi `attach({path})` nhận kind `scan@desktop-<tên>` (`execute.ts:443-449`). 485 = 2 khung x 120 crop x 2 + 5 cố định; 97 = 2 x 23 x 2 + 5. Đã đếm trực tiếp thư mục artifact: 46 `playwright-N.jpg` + 46 `scan@...jpg` + 5.

## Điểm dừng (bước 8) - số liệu, không kết luận hộ

`/scan-heavy`, 120 ảnh mỗi khung, hai test, 5 lần: 36,0 / 37,1 / 37,8 / 38,3 / 41,5 s (trung vị 37,8 s).
- còn dư so với mốc 45 s: 7,2 s (trung vị), 3,5 s (xấu nhất)
- còn dư so với trần 65 s của worker: 27,2 s (trung vị), 23,5 s (xấu nhất)
- fixture không có chi phí cố định khoảng 7 s mỗi test của trang thật; cộng 14 s: trung vị khoảng 52 s, xấu nhất khoảng 55,5 s, còn 9,5-13 s so với 65 s. Đo trên máy 12 CPU, chưa đo trong container worker.
Các phương án giảm kèm số tiết kiệm nằm ở spike.md mục 9.

## Phát hiện làm phase 03-06 phải đổi (chi tiết spike.md mục 7)

1. `res.json()`/`res.body()` treo với phản hồi mà trang không đọc; thử 4 cách, cả 4 treo; cách an toàn đã chạy: `Promise.race` 1,5 s song song trong handler `response`. Bản đồ không có tên trường cho request trang không đọc (phase 03 nên có cờ; `api_text_match` ở phase 06 chịu cùng giới hạn).
2. `keysOf` độ sâu 3 cắt mất `items[].title` (S17c); cần độ sâu 5.
3. Mỗi crop hai artifact; ghép qua kind `scan@...`.
4. Run quét hỏng luôn giữ trace và video (`artifact_policy.*_on_failure=false` không có tác dụng) nên tiêu chí 6(2) chỉ giữ cho run đạt; phase 04 phải lọc theo kind.
5. Quét quá giờ mất cả hai khung (`failed` ở khoảng 38 s với `setTimeout` 8 s, hoặc `errored` ở 65 s không có gì); bắt lỗi `goto` để quét tiếp cũng treo ở `page.evaluate`. Tiêu chí 9 không giữ được cho khung quá giờ.
6. `goto` lỗi chứa nguyên href kèm query (lộ S16e); `href=""` cho Response của chính trang, `#` cho `null`, `javascript:` ném.
7. Ảnh lazy không tải khi chụp, crop trống; nút không tên không có mã.

## Kiểm tra đã chạy (output thật)

- `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/p01d -p no:cacheprovider -q --tb=short --show-capture=no -rs tests/test_checklist_fixture.py` -> `18 passed in 2.68s`, 0 skip (file này không dùng Postgres fixture).
- `uv run ruff check benchmarks tests/test_checklist_fixture.py` -> trước khi sửa: 20 lỗi E501 (đều trong file test của vòng 1); sau khi sửa: `All checks passed!`. Không chạy `ruff format`.
- `node --check benchmarks/targets/task-ui/server.mjs` -> ok.
- `hgraph check` (toàn bộ): `Không có vấn đề.`, exit 0.
- `hgraph check --changed`: exit 1 với `uncovered-changed` cho đúng hai file fixture. Đây là dương tính giả đã biết (file đã sửa nhưng chưa commit): `hgraph which` báo cả hai file thuộc `checklist-upload, task-ui-stability`, và `hgraph check` đầy đủ thoát 0.

GRAPH_UPDATE
- graph đã cập nhật: không cần - không thêm/xoá file sản phẩm, không đổi quan hệ import
- file mới đã đưa vào graph: không có (spike.md và raw/ là báo cáo, không phải file nguồn)
- hgraph check --changed: exit 1, `uncovered-changed` cho `benchmarks/targets/task-ui/server.mjs` và `tests/test_checklist_fixture.py`; hai file đã thuộc graph (`hgraph which`), `hgraph check` đầy đủ exit 0 ("Không có vấn đề"). Cần phiên chính xác nhận vì tiêu chí phase yêu cầu `--changed` thoát 0.

## Dọn dẹp

Mọi server fixture của tôi do harness tự tắt (PID ghi trong `be-developer-r1.md.log` và `be-developer-r2.md.log`, mỗi dòng "stopped"). Đã kiểm: tiến trình `node` còn lại duy nhất (PID 2900, `web-serve-8766.mjs`) không phải của tôi và không được động tới. Không `kill`, không prune, không đụng container hay stack. Không commit.

## Không có

ASK_PM, NEEDS_PERMISSION, CONVENTION_ISSUE: không có.

Script đo và spec thử (ngoài repo): `C:\Users\hen\AppData\Local\Temp\claude\s\011962314484\scratchpad\` (`measure.mjs`, `scan-spec.mjs`, `probe-body.ts.txt`, `direct2.mjs`, `validate-spec.mjs`, `slow-spec.ts.txt`).
