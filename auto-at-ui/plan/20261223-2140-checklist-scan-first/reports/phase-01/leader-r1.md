STATUS: PASS

# Leader r1, phase 01 "Đo thử trên fixture"

VERDICT: PASS
CONVENTION: docs/code-standards.md + AGENTS.md (qua brief) - khớp; repo không có docs/api-conventions.md, phase không đổi API.
GRAPH: `hgraph check --changed` exit 1 `uncovered-changed` cho 2 file fixture = dương tính giả đã biết (mục 3a). File mới đã vào graph: không có file nguồn mới.

BLOCKING: không có.

## 1. Review thường
- Phạm vi: `git status` chỉ có 2 file M (`server.mjs`, `test_checklist_fixture.py`) + thư mục plan chưa track. Đúng phase. Không đụng `checklist-oracle.json`.
- Mọi ca bước 2 có trong server.mjs và được test: S1-S6 (nav/footer, nút trùng, nút không tên, desktop/mobile, dưới màn hình đầu), S7-S10 ảnh, S11-S15 request (lồng 3 cấp có mảng, 500, thân hỏng, >200 000 byte, khoá id/lạ), S16 năm giá trị đánh dấu (JSON ẩn, thân hỏng, query request, cookie, query href), S17 bốn ca `api_text_match` (đạt, không đạt, trong mảng, mô tả >300 ký tự), S18 sáu loại href, `/scan-clean`, `/scan-heavy` (222 phần tử, 100 ảnh, 50 request), `/scan-changed` ba chế độ, `/scan-slow`.
- Test mới (10) kiểm thật: parser HTML dựng cây có tổ tiên/landmark, so tên + vùng, GET thật endpoint (404 ảnh, 500, JSON hỏng `pytest.raises`, >200 000 byte), quét mọi thuộc tính tìm SENTINEL ngoài `href`, so `/scan-changed` từng chế độ với `/scan`, `/scan-slow` đo độ trễ bằng socket. Điểm yếu nhỏ, không chặn: S17 chỉ kiểm chuỗi script của trang (`show('shop-name', d.data.shop.name)`), không chạy trình duyệt; chấp nhận vì spike đã chạy Playwright thật.
- Bí mật: chỉ giá trị `SENTINEL-*` bịa; không có khoá/token thật.
- Chạy lại: pytest `tests/test_checklist_fixture.py` -> `18 passed in 2.58s`. `uv run ruff check tests/test_checklist_fixture.py` -> `All checks passed!`. Không `ruff format`.

## 2. Số trong spike.md khớp raw (lấy mẫu)
- `/scan-heavy` wall_ms: heavy-1/2/3 = 36 044 / 37 148 / 38 309 ms, trung vị 37 148 khớp. Hai lần 37 843 và 41 454 (phiên 1) không có raw (spike tự khai raw bị ghi đè); khoảng 36,0-41,5 s dựa vào log vòng 1, không kiểm lại được từ raw (chấp nhận, đã khai).
- `/scan` wall: 12 866 / 12 547 / 14 684 ms khớp.
- Artifact: `/scan` = 97, `/scan-heavy` = 485 ở cả 3 lần; bytes 177 703 và 1 020 466 khớp; `/scan-slow` failed 38 137 ms khớp "38,1 s".
- "Mỗi crop hai artifact": 485 = 5 + 2x2x120, 97 = 5 + 2x2x23; `heavy-1-scan-record.json` có 120 attachment mỗi test; `kinds_sample` có `scan@desktop-e-...` khớp mục 3. Nhất quán.
- Không kiểm lại được từ raw: các mốc con (load, count, shots ms), nằm trong annotation timing mà tôi không bóc ra được; số khớp công thức nội bộ của spike (13,5 s/test và 37,2 s/run dự đoán so với 14,4 và 37,1 đo).

## 3. Hai việc xác nhận
a. Dương tính giả đã biết. Chạy trong auto-at-ui, không MSYS_NO_PATHCONV: `hgraph check --changed` exit 1, `uncovered-changed` đúng 2 file; `hgraph which` exit 0 cho thấy cả hai file thuộc `checklist-upload, task-ui-stability`; `hgraph check` đầy đủ exit 0 (`raw/hgraph.out` của developer). Khớp ghi nhớ: `--changed` báo sai với file tracked chưa commit. Tiêu chí "thoát 0" chỉ kiểm lại được sau commit; không phải lỗi code. Phiên chính chạy lại `hgraph check --changed` sau commit.
b. Thiếu bước 6: có rủi ro cho phase 04, quản lý được, không chặn phase 01.
   - Rủi ro: 480 artifact (240 crop x 2) + 5 lên RustFS tuần tự bằng `put_verified` trong giao dịch dispatch có lease 60 s (spike 7.3). Nếu mỗi put 50-100 ms thì 24-48 s, sát hoặc vượt lease (con số này là ước lượng của tôi, chưa đo). Kết quả quyết định có lọc bản trùng `playwright-N.jpg` trước khi lưu (còn 245) hay phải đổi lease/tách giao dịch.
   - Xử ở: bước đầu tiên bắt buộc của phase 04, trước khi viết code lưu: đo một run `/scan-heavy` qua API sẵn có, ghi thời gian lưu, số hàng `artifacts`, `artifact.promotion_failed`. Đồng thời phase 04 mặc định chỉ lưu kind `scan@...` (bản `playwright-N.jpg` thừa, không cần số đo để biết).

## 4. Over-engineering (ponytail)
Fixture test là phạm vi yêu cầu; không có mục nào đủ để FAIL.
- tests/test_checklist_fixture.py (test_scan_page_has_the_cases_of_the_elements): shrink `nameless = [n for n in tree.find(...)]`, comprehension thừa. Dùng `tree.find(...)` trực tiếp.
- benchmarks/targets/task-ui/server.mjs (`scanLinks`): shrink, hàm dùng đúng một lần. Nội tuyến vào `scanPage`.
- benchmarks/targets/task-ui/server.mjs (`HEAVY_REQUESTS`): shrink, hằng số dùng một lần. Giữ cũng được.
- benchmarks/targets/task-ui/server.mjs đầu file: câu chú thích bị ngắt giữa chừng ("without\n// timers"). Nối lại, không chặn.
Không có delete/yagni/stdlib/native đáng kể.

## Plan cần đổi (từ spike mục 6, 7, 9)
- Phase 03: hợp đồng bản đồ request thêm cờ phân biệt "không có trường" và "không đọc được thân" (`res.body()` treo với phản hồi trang không đọc, 7.1), để `api_text_match` báo đúng lý do.
- Phase 03: `code` của phần tử được rỗng/không có và `unique=false` cho phần tử không tên (S3), vì spec không gán mã cho nó (7.6).
- Phase 04: đọc thân bằng `Promise.race([res.body(), hẹn_giờ 1500 ms])` trong handler `response`, `await Promise.all` một lần sau `networkidle`; cấm `res.json()` thẳng và gọi lại `fetch`/`route.fetch` (7.1).
- Phase 04: độ sâu `keysOf` >= 5 (độ sâu 3 cắt mất `items[].title`, S17c), giữ trần 60 tên trường (7.2).
- Phase 04: mỗi crop hai artifact (485 ở trần); ghép ảnh chỉ qua `tests[].attachments` kind `scan@...`, bỏ `playwright-N.jpg`; đặt phép đo lưu RustFS (thời gian, lease 60 s) làm bước đầu của phase (7.3, việc 3b).
- Phase 04: run quét hỏng luôn giữ trace/video (cờ `*_on_failure=false` vô hiệu) nên lọc theo kind `scan@` khi lưu/trả; không chép `error_message` hay `playwright-output` của run hỏng vào ghi chú (chứa URL đầy đủ); tiêu chí 6(2) chỉ áp cho run đạt (7.4).
- Phase 04 và tiêu chí 9: khung quá giờ làm mất cả hai khung (`failed`/`errored`); bắt lỗi `goto` rồi quét tiếp sẽ treo; sửa tiêu chí 9, để D21 xử lý "quét hỏng hoặc quá giờ" (7.5).
- Phase 04: ngân sách vòng chụp (dừng khi `elapsed` > 18 s), `test.setTimeout` ~26 s, và thứ tự ưu tiên khi cắt trần 200 phần tử (landmark/footer trước, hoặc ghi `truncated`) (7.9, 9). Hạ trần crop (120 vs 80) hay không là việc của user: biên trang thật nặng chỉ 9,5-13 s.
- Phase 06: `link_ok` phân loại theo chuỗi `href` trước `goto` (`""` trả Response của chính trang, `#` trả null, `javascript:` ném, site ngoài ném) và tự dựng thông báo, không chép `error.message` (chứa `?ref=SENTINEL-HREF`) (7.8).
- Phase 06: quyết định ảnh lười (S9) chưa tải là "chưa kiểm được" hay "không đạt" vì crop là khung trống (7.7); `api_text_match` chỉ so với thân phản hồi mà trang đã đọc.
- Phase 05: tôi chưa đọc nội dung phase 05 nên không khẳng định; nếu nó xử lý trạng thái run theo khung thì áp mục "quá giờ mất cả hai khung".

## Evidence
- pytest: `18 passed in 2.58s`; ruff test file: `All checks passed!`.
- `hgraph check --changed`: exit 1 (uncovered-changed, 2 file); `hgraph which` exit 0, cả hai file thuộc 2 graph.
- Không mở localhost:3000, không đụng mongchiton, stack hay tiến trình khác; không mở tiến trình nào.
