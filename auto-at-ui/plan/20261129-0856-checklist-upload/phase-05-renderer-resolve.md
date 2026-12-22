---
phase: 5
title: "Renderer, resolve, fixture, ADR-049"
status: completed
priority: P1
owner: both
qa: required
dependencies: [2, 3]
---
## Mục tiêu
Dựng spec Playwright xác định từ `RowPlan` (tám loại check tĩnh), chia lô theo khu vực × viewport, và chạy run
"resolve" chỉ đọc để người duyệt thấy phần tử đã khớp. Fixture cục bộ có lỗi cố ý kèm bảng oracle. Ghi ADR-049. Phủ
acceptance 4 và nền của acceptance 6. (`be-developer` làm renderer, resolve, fixture, ADR; `fe-developer` làm spec
kiểm kho mẫu ở worker.)

## Database Impact
Không migration. Ghi `checklist_rows.resolve`, `checklists.state` (`resolved`), `checklists.resolved_plan_hash`; tạo
`test_cases` (`specification.purpose = "checklist_resolve"`) và `test_runs` qua `CreateRun`.

## File liên quan
Tạo:
- `apps/control-plane/application/checklist_renderer.py`
- `apps/control-plane/application/checklist_resolve.py`
- `apps/control-plane/api/v1/routes/checklist_resolve.py`
- `docs/adr/049-checklist-driven-testing.md`
- `packages/contracts/fixtures/checklist-specs/` — kho spec mẫu do renderer xuất (mỗi `check_kind` × viewport, cả bản
  resolve và bản chấm điểm), sinh bằng một lệnh test có cờ cập nhật; test Python kiểm kho khớp đầu ra hiện tại.
- `workers/playwright/src/checklist-spec-corpus.spec.ts` — chạy `assertAllowedGeneratedSource` trên mọi file của kho.
- `tests/test_checklist_renderer.py`, `tests/test_checklist_resolve.py`
Sửa:
- `benchmarks/targets/task-ui/` — thêm trang `/checklist` (đúng), `/checklist-broken` (lỗi cố ý) và
  `checklist-oracle.json`.
- `apps/control-plane/api/v1/router.py`, `api/v1/dependencies/checklists.py`,
  `infrastructure/persistence/checklist_repository.py` — thêm phần của phase.

## Luồng dữ liệu của phase này
`RowPlan` đã lưu → renderer tra `CHECK_RENDERERS[check_kind]` → mỗi loại cho hai đoạn mã: đoạn resolve (tìm phần tử,
đính kèm mô tả) và đoạn chấm điểm → ghép thành spec theo lô → kiểm bằng `validate_playwright_test_source`; dòng làm
spec bị từ chối được báo riêng theo `row_no` (`resolve = {count: null, reason: "source_rejected"}`).
`POST /checklists/{id}/resolve` → với mỗi lô tạo `TestCaseModel` (id `checklist-{uuid}-resolve-{plan_hash8}-{lô}-{viewport}` (thực tế phase 5),
`specification.purpose = "checklist_resolve"`, theo cách `application/generation.py:356`) và run qua `CreateRun` (khoá
idempotency `checklist-resolve:{checklist_id}:{plan_hash}:{lô}`) → 202.
`GET /checklists/{id}/resolve` chiếu khi đọc (idempotent): run xong thì đọc attachment JSON của từng test (tên
`resolve`) qua `runner_metadata.tests` → ghi `checklist_rows.resolve[viewport] = {count, tag, name, html_excerpt}`;
run xong mà thiếu attachment (promotion lỗi) hoặc run quá `checklist_run_deadline_seconds` → `{count: null, reason:
"resolve_missing"}`. Mọi lô xong → `resolved_plan_hash = plan_hash`, state `resolved`.

Quy tắc dựng (áp cho cả hai loại spec):
- Tên test `r{row_no}@{viewport}`. Source chỉ gồm mẫu cố định cộng giá trị từ `target.*` và `params.*` qua hàm `literal`
  (tái dùng `application/vision_source_renderer.py:12-33`), sau đó thoát ký tự đầu của mọi từ bị cấm thành `\uXXXX`.
  Giới hạn mỗi giá trị 200 ký tự.
- Locator từ `TargetRef`: `role` + `name` → `getByRole(..., {name, exact: true})`; `text` → `getByText(..., {exact: true})`;
  `alt` → `getByAltText`; `label` → `getByLabel`; `literal_id` → `locator('[id="…"]')`.
- Mỗi test: `page.goto` → chờ `load` → chờ phần tử `attached` tối đa 3 giây (phần tử render trễ không thành lỗi) →
  đếm. 0 hoặc lớn hơn 1 → `throw new Error('AUTOAT_TARGET_UNRESOLVED')`. Ngoại lệ: `attribute_literal` với `literal_id`
  không thấy là `fail` thật.
- Spec chấm điểm: assert được bọc để lỗi assertion mang tiền tố `AUTOAT_ASSERT`; ngay sau khi assertion chấm điểm chạy
  xong, đẩy annotation `{type: 'AUTOAT_ASSERTED'}`. Spec resolve không có assertion chấm điểm và không có annotation này.
- Viewport: desktop `{1280, 720}`; mobile `{390, 844}` kèm `isMobile`, `hasTouch`.
- `cursor_on_hover`, `style_on_hover` trên mobile: không sinh test (phase 6 ghi `na`).
- `link_target_blank`: assert `href` và `target="_blank"`; không bấm. Không loại check nào dùng `click`, `fill`, `press`.
- `style_on_hover`: so `getComputedStyle` trước và sau `hover()` trên danh sách thuộc tính cố định; kết quả là "có đổi".
- Loại chưa có trong `CHECK_RENDERERS` (`carousel_autoplay`, `network_state` cho tới phase 10): không sinh test;
  `resolve = {count: null, reason: "kind_not_supported"}`; phase 6 coi dòng đó như `manual`, không chặn duyệt.
- Không `route.continue`, `test.skip`, `test.fixme`, `test.fail`, `test.only`.
- Mỗi renderer khai báo trọng số thời gian ước tính (ms) của một test; hàm chia lô cộng trọng số.
- Ảnh chụp: dùng ảnh tự động của Playwright; chỉ dùng `testInfo.attach` cho dữ liệu resolve.

## Convention áp dụng
`AGENTS.md` mục "Code organization rules" (renderer là code xác định, không gọi model; route gọi use case). ADR-049 ghi:
(1) phạm vi nới ADR-047 Q2 (chỉ lớp check của checklist) và rào chắn (resolve, người duyệt khác người lập kế hoạch,
không thấy / khớp nhiều là `error`); (2) consent phân tích dùng lại đồng ý DOM của Vision cho `claude_cli` cộng xác
nhận từng lần (user chốt 2026-11-29); (3) run của checklist bỏ qua triage và báo cáo model; (4) verdict chỉ từ run xác định.

## Graph liên quan
Đọc trước: `docs/graphs/agent-task-draft*` (renderer và đường `CreateRun`), `docs/graphs/task-ui-stability*`
(fixture). `hgraph impact apps/control-plane/application/vision_source_renderer.py` trước khi import hàm từ đó.
Sau phase: `hgraph check --changed`; `hgraph sync task-ui-stability`.

## Các bước thực hiện
1. Fixture. `/checklist`: logo, menu, nhóm nút tải có `id`, link ngoài `target="_blank"`, thẻ meta, một phần tử xuất
   hiện sau 500 ms, hai phần tử cùng role và tên (để có dòng khớp 2). `/checklist-broken`: con trỏ `default`, thiếu
   `target`, sai `id`, thiếu một mục menu, không đổi style khi hover. `checklist-oracle.json`: mỗi dòng gồm `RowPlan`,
   lỗi cố ý, mong đợi desktop, mong đợi mobile cho từng trang (hover × mobile là `na`; có dòng mong đợi `error` vì khớp 2
   và vì không thấy phần tử). Build lại image `task-target`; chạy lại test sẵn có của fixture `task-ui`.
2. Bảng đăng ký và tám loại check; hàm thoát từ cấm; hàm chia lô.
3. **Kiểm cách thoát:** `validate_playwright_test_source` trên spec có giá trị chứa `net`, `fetch`, `process`, `Worker`,
   URL `https://tpl-vn.atlassian.net/x`; chạy spec đó thật để chắc chuỗi sau thoát vẫn khớp phần tử. Không qua được thì
   đổi sang ghép chuỗi; vẫn không được thì dòng đó nhận `source_rejected`.
4. Kho spec mẫu + test Python kiểm kho; `checklist-spec-corpus.spec.ts` ở worker.
5. Use case, provider, route resolve.
6. **Đo cỡ lô:** trên fixture với 4, 6, 8, 12 test mỗi lô; trên mongchiton.vn tối đa 4 run chỉ đọc (đã có đồng ý
   trong `plan.md`). Chốt cỡ lô và `test.setTimeout` sao cho trường hợp xấu nhất dưới 60 giây; ghi số đo và giá trị
   chốt vào báo cáo và vào hằng số có chú thích.
7. ADR-049. Test, `ruff`.

## Unit test phải viết
- Mỗi loại check × viewport: spec dựng ra đúng mẫu (so với kho); qua `validate_playwright_test_source`.
- Giá trị có từ cấm, dấu nháy, xuống dòng, tiếng Việt, 201 ký tự (bị từ chối): thoát đúng; giá trị JS đọc lại bằng gốc.
- **Marker:** marker đặt ở item / nội dung / nhãn / ghi chú không xuất hiện trong source; marker mà kế hoạch đưa vào
  `target.text` xuất hiện đúng một lần, bên trong literal đã thoát.
- Grep trên toàn kho mẫu: không có `route.continue`, `test.skip`, `test.fixme`, `test.fail`, `test.only`, `click(`,
  `fill(`, `press(`. Spec resolve không chứa `AUTOAT_ASSERT`.
- Chia lô: tổng trọng số mỗi lô không vượt ngưỡng; mỗi dòng × viewport xuất hiện đúng một lần; hover × mobile và loại
  chưa hỗ trợ không có test.
- Resolve: `count` 0, 1, 2 ghi đúng; thiếu attachment → `resolve_missing`; không ghi `checklist_results`; test case có
  `purpose = "checklist_resolve"`; gọi `POST resolve` hai lần cùng `plan_hash` không tạo run trùng.
- Worker: mọi file trong kho qua `assertAllowedGeneratedSource`.
- Trên stack (fixture): resolve `/checklist` trả `count = 1` cho logo, menu, nút tải; `count = 2` cho dòng trùng;
  phần tử trễ 500 ms có `count = 1`.

## Tiêu chí xong (checklist)
- [ ] Acceptance 4 đạt bằng test (Python và worker).
- [ ] Số đo cỡ lô (fixture và mongchiton) có trong báo cáo; giá trị chốt thoả ràng buộc dưới 60 giây.
- [ ] Fixture có hai trang và oracle; image đã build lại; test sẵn có của `task-ui` vẫn xanh.
- [ ] ADR-049 viết xong với bốn mục nêu trên.
- [ ] `ruff` không thêm lỗi; test của phase xanh; spec worker chạy với số bỏ qua bằng 0.

## Rủi ro & tín hiệu nhận biết hỏng
- `getByRole` với `exact: true` không khớp vì tên có khoảng trắng thừa: resolve cho `count = 0`; người sửa mô tả.
- Một lô trên mongchiton vượt 65 giây: mất cả kết quả lô; giảm cỡ lô, không nâng trần worker.
- Sửa fixture làm lệch bộ đo `scripts/run_task_stability.py`: chỉ thêm trang mới, không đổi trang cũ.
- Kho spec mẫu lệch với renderer: test Python đỏ; cập nhật kho bằng lệnh có cờ, không sửa tay.
