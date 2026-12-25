---
phase: 5
title: "Lập kế hoạch theo bản đồ"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [3, 4]
---

## Mục tiêu

Nối bản đồ vào việc lập kế hoạch: lưu bản đồ khi lô đầu đọc xong run quét, gửi Claude khối phần tử và khối request, đổi mã thành locator trước `harden`, ghi sẵn kết quả tìm cho dòng đã gắn, và cho checklist sang `resolved` khi mọi dòng check đã gắn. Bước tìm phần tử chỉ còn chạy cho dòng tự tả tay. Dashboard có một route để đọc bản đồ.

Đây là phase nặng nhất của backend. Không đổi máy trạng thái, không đổi `unresolved_rows`, không đổi cách tính `plan_hash`.

## Database Impact

Không đổi schema. Ghi dữ liệu vào cột đã có: `checklists.page_map` (từ phase 04), `checklist_rows.resolve` (thêm khoá `source`, `element`, `crop`, `facts`), `checklist_rows.plan` (khoá `element` trong target), `checklists.state` và `resolved_plan_hash` qua `mark_resolved` sẵn có.

## File liên quan

- Sửa: `apps/control-plane/agents/checklist/analyzer.py`
- Sửa: `apps/control-plane/application/checklist_analysis.py`
- Sửa: `apps/control-plane/application/checklist_analysis_events.py`
- Sửa: `apps/control-plane/application/checklist_resolve.py`
- Sửa: `apps/control-plane/api/v1/routes/checklists.py`
- Sửa: `apps/control-plane/api/v1/routes/checklist_analysis.py`
- Sửa test: `tests/test_checklist_analyzer.py`, `tests/test_checklist_analysis_routes.py`, `tests/test_checklist_resolve.py`, `tests/test_checklist_execution.py`, `tests/test_checklist_routes.py`
- Không sửa: `checklist_renderer.py`, `checklist_checks_dynamic.py` (phase 06); `checklist_map.py` (phase 03; nếu thiếu hàm thì báo, sửa nhỏ được phép khi kèm test trong `tests/test_checklist_map.py`).

## Luồng dữ liệu của phase này

1. Các lô chạy độc lập theo outbox, không có lô nào chắc chắn chạy trước (`checklist_analysis_events.py:115, 168-180`). Mỗi lô tự chờ run quét (tối đa 150 giây) và gọi `read_page` như hiện nay; có bản đồ thì `set_page_map` dưới `lock_checklist`, lời gọi thứ hai với cùng `run_id` không đổi gì.
2. `build_payload` thêm hai khối: phần tử (mỗi dòng: mã, loại, tên, vùng, hiện ở khung nào; phần tử không chọn được ghi không có mã) và request (phương thức, đường dẫn, trạng thái, kiểu, tên trường). Trần riêng: `MAP_BYTES = 20_000`, `REQUEST_BYTES = 6_000`; vượt thì cắt và ghi cờ cắt như khối dàn ý (`PAGE_BYTES`). Cả hai đi qua `redact_value` và nằm trong cặp dấu không tin cậy riêng.
3. Claude trả lời → `expand(plan, page_map)` → `plan_problem` và `harden` → lưu như hiện nay. `analyze_batch` nằm trong `agents/` và không được import `application/checklist_map.py` (hướng phụ thuộc trong `AGENTS.md`): nó nhận một tham số `transform: Callable[[RowPlan], RowPlan] | None`, và `checklist_analysis_events.py` truyền `lambda plan: expand(plan, page_map)` vào.
4. Khi lô cuối xong (`_complete_if_last`, `checklist_analysis_events.py` khoảng dòng 215-235), trong cùng giao dịch và **chỉ khi checklist có `page_map`**: với mỗi dòng check, `mapped_resolve` khác `None` thì `set_row_resolve`; sau đó nếu `unresolved_rows(rows)` rỗng thì `mark_resolved(checklist, digest)`. Không có bản đồ thì không điền gì và không tự sang `resolved`, kể cả khi checklist không có dòng check nào. Bảng "Dòng nào được coi là đã tìm" trong `plan.md` là định nghĩa.
5. Người sửa lưu (`edit_rows`, `application/checklist_analysis.py:296-348`): target mang `element` được `expand` lại phía server **trước** `plan_problem` (bản đồ thắng; mã lạ, mã khi không có bản đồ thành target rỗng nên lần lưu bị từ chối bằng `PlanRejected` như mọi target thiếu, không tạo luật mới). Sau khi lưu, tính lại `mapped_resolve` cho dòng đã sửa: có thì ghi, không thì xoá tài liệu `source: "scan"` cũ của dòng đó. Có bản đồ và `unresolved_rows` rỗng thì `mark_resolved` với hash mới; không thì ở `analyzed` như hiện nay và các dòng khác giữ tài liệu của chúng. Lưu không bao giờ tạo run.
6. `ChecklistResolves._render` (`checklist_resolve.py:269-278`) bỏ dòng mà `mapped_resolve` còn đúng; run tìm phần tử chỉ chứa dòng còn lại; kết quả của nó không ghi đè tài liệu `source: "scan"`.
7. Dashboard đọc: `GET /api/v1/checklists/{id}/rows` (đã trả `resolve`), `GET /api/v1/checklists/{id}/page-map` (mới), trạng thái phân tích có thêm `scan`.

Ranh giới giao dịch: bước 4 nằm trong giao dịch hoàn tất phân tích; bước 5 trong giao dịch lưu sửa. Không bước nào tạo run.

## Convention áp dụng

`AGENTS.md`: phụ thuộc một chiều (route gọi use case, không đọc ORM trực tiếp); prompt không nằm ngoài `agents/prompts/` (khối dữ liệu là dữ liệu, không phải lời dặn); test đi cùng thay đổi. Route mới theo mẫu quyền của route sẵn có trong `api/v1/routes/checklists.py`: quyền đọc trên project, 404 cho cả trường hợp không phải của người gọi.

## Graph liên quan

Đọc `checklist-upload` và `run-dispatch`. Không có file mới; đổi import thì `hgraph sync checklist-upload --apply`; `hgraph check --changed` thoát 0.

## Kết quả phase 01 phải theo

Đo thật ở `reports/phase-01/spike.md` (mã ca `S1` đến `S22` ở mục 5). Mục này thắng các bước bên dưới khi hai bên mâu thuẫn.

- Quét quá giờ hoặc run quét hỏng thì không có bản đồ cho khung nào (không có kết quả riêng từng khung). `scan.state = partial` chỉ dành cho run đạt mà một khung tự ghi `scanned: false`.
- `scan.reason` là mã cố định, không phải chữ của `error_message`.
- Request có `body_read: false` không có tên trường; route `page-map` trả cờ này để màn hình nói đúng lý do.
- Ba biến thể `/scan-changed` đã đo (ca `S19`): `dup` cho hai nút cùng tên và cả hai không duy nhất, mã của nút đầu không đổi; `gone` mất nút; `hidden` còn nút nhưng `visible` sai.

## Các bước thực hiện

1. Đọc `reports/survey/be-developer.md` mục 2, 3, 5, 6.1 và báo cáo phase 03, 04.
2. `checklist_analysis_events.py`: mỗi lô lưu bản đồ (idempotent) và truyền `transform` cho `analyze_batch`; sau `_complete_if_last` chạy bước 4 của luồng. Run quét hỏng hoặc quá giờ: không có bản đồ, mọi thứ như v6 (tiêu chí 9).
3. `analyzer.py`: hai khối trong `build_payload`, trần byte, cờ cắt, lọc; `analyze_batch(..., transform=...)` gọi `transform` ngay trước `harden` (`:149-156`); `build_payload` nhận bản đồ dưới dạng dict thuần và tự dựng hai khối; `analyzer.py` không import gì từ `application/`. `input_bytes` vẫn không vượt 100 000: ô checklist tiếp tục bị cắt dần như hiện nay.
4. `application/checklist_analysis.py`: `edit_rows` như bước 5 của luồng. Lập lại (`Plan again`): bản đồ mới thay bản đồ cũ; dòng người sửa giữ kế hoạch cũ được tính lại `mapped_resolve` theo bản đồ mới (mã ổn định theo loại, tên, vùng, thứ tự).
5. `checklist_resolve.py`: bỏ dòng đã gắn khỏi `RenderRow`; không còn dòng nào thì `request()` đưa thẳng sang `resolved` bằng cơ chế sẵn có (`_project`, `:327-362`); không ghi đè tài liệu từ bản đồ.
6. Route:
   - `GET /api/v1/checklists/{id}/page-map` (route gọi một use case trong `application/`, không đọc ORM): `{scanned_at, truncated, viewports, elements: [{id, role, name, within, screens: {desktop: {present, visible, unique}, mobile: {...}}, selectable, crop: {desktop: {run_id, artifact_id} | null, mobile: ...}, preview: {cursor, opens_new_tab, href_host, href_path}}], requests: [{id, method, path, status, content_type, kind, screens, fields}]}`. Không có locator, không có toạ độ, không có giá trị. Chưa quét thì 404.
   - Trạng thái phân tích (`api/v1/routes/checklist_analysis.py`): thêm `scan: {state: none | running | done | partial | failed, scanned_at, elements, requests, viewports: {desktop, mobile}, truncated, reason}`; giữ `page` và `page_reason`.
7. Test hồi quy tiêu chí 10 trong `tests/test_checklist_execution.py`: dòng đã gắn, kết quả `score` với locator khớp hai phần tử và khớp không phần tử cho `error` / `target_unresolved`, không bao giờ `pass`. Phần chạy thật trên `/scan-changed` (ba chế độ) do QA làm bằng Chromium (bước QA dưới).
8. Chạy pytest: nhóm analyzer, analysis_routes, resolve, execution, routes, page, map, phase3_qa, phase5_qa, phase6_qa, agent_rows, runs_routes (cần Postgres fixture, chia hai lượt để mỗi lượt dưới 540 giây); `uv run ruff check .`; `hgraph check --changed`.

**QA của phase (không build lại image, không gọi Claude thật; fixture, pytest và Playwright chạy lần lượt, không cùng lúc):**
- lấy một bản đồ thật: chạy spec quét trên trang `/scan` của fixture bằng Playwright của worker trên host, nạp kết quả qua `parse_scan`, lưu thành file JSON trong `reports/phase-05/real-run/`;
- luồng đầy đủ bằng test tích hợp trên host với câu trả lời bridge giả mang mã phần tử và bản đồ thật ở trên;
- sinh spec `score` cho các dòng đã gắn và chạy bằng Chromium: trên `/scan` (một ca đạt, một ca không đạt) và trên `/scan-changed` ở ba chế độ `dup`, `gone`, `hidden` (không lần nào `pass`). Spec và output lưu trong `reports/phase-05/real-run/`;
- đếm tự động số lần giá trị đánh dấu xuất hiện trong byte của `build_payload` dựng từ bản đồ thật và trong JSON của route `page-map`: phải bằng 0, dán số đếm vào báo cáo;
- hồi quy D16: chạy lại test hiện có về người duyệt bị khoá sửa (tìm theo `edit_off_reason` / `planLock` trong `tests/`), nêu tên test trong báo cáo.

## Unit test phải viết

- `test_checklist_analyzer.py`: dữ liệu gửi có hai khối khi có bản đồ, không có khi không có bản đồ; trần 20 000 và 6 000 byte và cờ cắt; `payload_too_large` vẫn đúng; **giá trị đánh dấu không có trong byte của dữ liệu gửi** (nửa sau tiêu chí 6); câu trả lời có mã hợp lệ thành `TargetRef` của bản đồ; mã lạ thành dòng làm tay, không có trong spec nào do `render_checklist` sinh và không có trong `unresolved_rows` (tiêu chí 2); chữ trong tên phần tử không đóng được cặp dấu không tin cậy; `analyzer.py` không import gì từ `application/` (test đọc import của module).
- `test_checklist_analysis_routes.py`: mọi dòng check đã gắn thì checklist kết thúc ở `resolved`, không có run tìm phần tử nào được tạo, `resolved_plan_hash` bằng hash hiện tại (tiêu chí 4); có bản đồ và toàn dòng mức trang thì `resolved`; có một dòng tự tả tay, hoặc một `network_state` không có request khớp, thì ở `analyzed`; **không có bản đồ và không có dòng check nào thì trạng thái cuối giống hệt trước khi có tính năng** (viết test này trước khi sửa code để ghi lại hành vi hiện nay); mobile quét hỏng thì dòng hai khung đi đường cũ và dòng chỉ desktop vẫn gắn (tiêu chí 9); mất ảnh không đổi trạng thái; hai lô cùng `run_id` gọi `set_page_map` hai lần không đổi gì; lập lại khi run quét cũ còn chạy tạo đúng một run mới; lưu với mã lạ bị từ chối và không tạo run; quét hỏng thì như v6 (tiêu chí 9); checklist không có bản đồ đi đúng đường cũ (tiêu chí 8); sửa dòng chọn mã khác thì vẫn `resolved` với hash mới; sửa dòng tả tay thì về `analyzed`; lập lại giữ dòng người sửa và tính lại theo bản đồ mới; trạng thái phân tích có `scan`.
- `test_checklist_resolve.py`: run tìm phần tử không chứa dòng đã gắn; không còn dòng nào thì sang `resolved` mà không tạo run; kết quả run không ghi đè tài liệu `source: "scan"`; người sửa làm lệch `TargetRef` khỏi bản đồ thì dòng quay lại run tìm.
- `test_checklist_execution.py`: tiêu chí 3 (spec của dòng đã gắn dùng đúng chuỗi locator của bản đồ) và tiêu chí 10; `unresolved_rows` coi tài liệu từ bản đồ như tài liệu từ run; `plan_hash` của một kế hoạch v6 đã lưu (dict cố định) vẫn bằng chuỗi ghi cứng sau các thay đổi của phase này; dòng mang loại chưa có bộ sinh spec (bốn loại mới, nếu phase 06 chưa xong) không làm sập lô và không chặn duyệt.
- `test_checklist_routes.py`: route bản đồ trả đúng hình dạng, không có khoá `locator`, `box` hay giá trị; `test_page_map_route_no_sentinel`; 404 khi chưa quét và khi không có quyền (người của project khác).

## Tiêu chí xong (checklist)

- [ ] Tiêu chí 2, 3, 4, 6 (phần gửi), 8, 9, 10 của plan, mỗi tiêu chí có test nêu tên trong báo cáo.
- [ ] Không run tìm phần tử nào được tạo ngoài lời gọi `request()` của người dùng (D3 giữ nguyên): có test.
- [ ] Mọi lệnh ở bước 8 qua; số test skip vì thiếu DB bằng 0.
- [ ] QA: năm lần chạy thật (đạt, không đạt, ba chế độ trang đổi) có spec và output trong `reports/phase-05/real-run/`; số đếm giá trị đánh dấu bằng 0.
- [ ] `hgraph check --changed` thoát 0.

## Rủi ro & tín hiệu nhận biết hỏng

- Checklist sang `resolved` khi còn dòng chưa tìm: tín hiệu là duyệt bị 409 `unresolved_rows` ngay sau lập kế hoạch. Test tiêu chí 4 phải có cả ca còn một dòng tả tay.
- Tài liệu resolve cũ từ bản đồ còn sót sau khi người sửa đổi target: `mapped_resolve` được tính lại ở mỗi lần lưu và ở `_render`; tài liệu không còn đúng phải bị xoá, có test.
- Hai lô cùng ghi bản đồ: `set_page_map` dưới khoá checklist và không đổi gì khi cùng `run_id`.
- Dữ liệu gửi phình vượt trần ở checklist lớn: tín hiệu `payload_too_large` trong log; trần riêng từng khối và cắt ô như hiện nay.
- Lưu ý ADR: việc tự sang `resolved` là thay đổi so với câu chữ D16; ghi chú trong báo cáo để phase 10 viết D22.
