---
phase: 3
title: "Hợp đồng v7 và bản đồ thuần"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [1]
---

## Mục tiêu

Đặt nền mà mọi phase sau dựa vào: hợp đồng cho phép Claude trả lời bằng mã phần tử và bốn loại kiểm tra mới, prompt v7 dặn Claude cách chọn, và một module hàm thuần biết kiểm bản đồ, đổi mã thành `TargetRef` đã kiểm, và tính dòng nào đã gắn. Mọi thứ kiểm được bằng unit test với bản đồ viết tay, chưa cần quét thật.

QA của phase này nhẹ nhưng bắt buộc vì phase đổi hợp đồng gửi cho bridge: chạy lại các test hợp đồng, kiểm test `plan_hash` của kế hoạch cũ (cột chính của tiêu chí 8), và kiểm rằng dòng mang một trong bốn loại mới, khi chưa có bộ sinh spec, không làm sập gì (đường `kind_not_supported` sẵn có ở `checklist_renderer.py:526-528`, `checklist_execution.py:253-254`).

## Database Impact

Không đụng.

## File liên quan

- Sửa: `packages/contracts/src/auto_at/contracts/checklist_analysis.py`
- Sửa: `apps/control-plane/agents/prompts/checklist_analysis.py`
- Sửa: `apps/control-plane/agents/prompts/README.md`
- Sửa: `docs/claude-local-bridge.md` (chỗ ghi version prompt)
- Tạo: `apps/control-plane/application/checklist_map.py`
- Tạo: `tests/test_checklist_map.py`
- Sửa: `tests/test_checklist_analysis_contract.py`
- Sửa đúng một khẳng định trong `tests/test_checklist_renderer.py` (dòng 275 lúc soi plan: `set(PARAM_RULES) == set(CHECK_RENDERERS)`) thành: phần `PARAM_RULES` thừa ra so với `CHECK_RENDERERS` bằng đúng bốn loại mới. Phase 06 trả nó về dấu bằng.
- Chỉ đổi literal `checklist-analysis-v6` thành v7 ở những nơi ghi cứng: `tests/test_checklist_page.py`, `workers/playwright/src/fixtures/checklist-api-mock.ts` (dòng 294 lúc soi plan) và nơi khác tìm thấy trong `tests/`; không sửa gì khác trong các file đó.

## Luồng dữ liệu của phase này

Không có luồng chạy. Hình dạng dữ liệu được chốt ở đây:

- **Bản đồ** (lưu ở `checklists.page_map` từ phase 04): `{version, run_id, scanned_at, request_id, truncated, viewports: {desktop: {w, h, scanned, count, title}, mobile: {...}}, elements: {<mã>: {kind, role, name, text?, within, visible: {desktop, mobile}, unique: {desktop, mobile}, locator_ok, box, crop: {desktop: {artifact_id} | null, mobile: ...}, facts: {cursor, target, href_host, href_path}}}, requests: [{id, method, path, status, content_type, kind, screens, fields[], body_read}]}`; mỗi khung trong `viewports` có thêm `unnamed`.
- **Mã phần tử:** `e_` + 8 ký tự hex đầu của sha256 trên (loại, tên, vùng, số thứ tự trong nhóm trùng). Ổn định giữa các lần quét khi phần tử không đổi, nên dòng người sửa giữ mã cũ vẫn tìm được sau khi lập lại.
- **Đổi mã:** `expand(plan, page_map)` chạy trước `plan_problem` và `harden`. Target có `element` hợp lệ và `locator_ok` thì được thay bằng một `TargetRef` dựng mới hoàn toàn từ bản đồ (đúng cách tìm mà lần quét đã đếm: loại và tên, hoặc `text`, `alt`, `label`, kèm `within`), chỉ giữ `element`; mọi trường khác Claude hay người sửa gửi kèm bị bỏ, để phép so "đã lưu bằng bản đồ" của `mapped_resolve` không lệch vô cớ. Mã không có trong bản đồ, hoặc `locator_ok` sai, thì target thành rỗng để `plan_problem` trả `target_missing` và `harden` hạ dòng.

## Convention áp dụng

`AGENTS.md`: prompt chỉ ở `agents/prompts/` và phải nâng version; hợp đồng giữa các service ở `packages/contracts/`; phụ thuộc một chiều (module trong `application/` không import từ `api/` hay `infrastructure/`); test đi cùng thay đổi. Bản đồ là dữ liệu nội bộ của control-plane nên model của nó nằm trong `checklist_map.py`, không vào `packages/contracts/`. Hướng phụ thuộc hiện có là `application → agents` (`application/checklist_page.py:21`), nên không file nào trong `agents/` được import `checklist_map.py`; phase 05 đưa `expand` vào `analyze_batch` dưới dạng một hàm truyền vào.

## Graph liên quan

Đọc `checklist-upload`. Sau khi tạo file: `hgraph add checklist-upload apps/control-plane/application/checklist_map.py tests/test_checklist_map.py`, `hgraph sync checklist-upload --apply`, `hgraph check --changed` thoát 0. Lưu ý `hgraph impact` không thấy người import file hợp đồng (namespace package): dùng tìm kiếm thật cho `RowPlan|TargetRef|contracts.checklist_analysis` (38 file lúc khảo sát).

## Kết quả phase 01 phải theo

Đo thật ở `reports/phase-01/spike.md` (mã ca `S1` đến `S22` ở mục 5). Mục này thắng các bước bên dưới khi hai bên mâu thuẫn.

- Mỗi request trong bản đồ có thêm `body_read: true | false`. Thân của response mà trang không tự đọc thì không đọc được (spike mục 7 điểm 1): request đó có `fields: []` và `body_read: false`. Nhờ vậy dòng `api_text_match` trỏ vào nó báo đúng lý do "không đọc được thân", không báo "không có trường".
- Phần tử không có tên không có mã và không nằm trong `elements` (bản đồ khoá theo mã). Mỗi khung ghi thêm `unnamed: <số phần tử bị bỏ vì không tên>`.
- `safe_field_names` đi sâu 5 mức, không phải 3 (độ sâu 3 cắt mất `items[].title`, ca `S17c`). Trần 60 tên giữ nguyên.
- Lý do quét hỏng trong bản đồ và trong trạng thái quét là mã cố định (`scan_failed`, `scan_timeout`, `scan_off`...), không bao giờ là chữ lấy từ `error_message` của run: thông báo lỗi của `page.goto` chứa nguyên địa chỉ kèm query.

## Các bước thực hiện

1. Đọc `reports/phase-01/spike.md` (trần và từ phải tránh), `reports/survey/be-developer.md` mục 3, 4, 5, 7.
2. Hợp đồng:
   - `TargetRef.element: str | None`, khuôn `^e_[0-9a-f]{6,10}$`. `is_empty()` không tính `element`: mã đứng một mình vẫn là target rỗng.
   - `CheckKind` thêm `request_ok`, `image_loaded`, `link_ok`, `api_text_match`. `PARAM_RULES`: `request_ok` nhận `url_pattern` tuỳ chọn; `api_text_match` bắt buộc `url_pattern` và `field` (đường dẫn tên trường, tối đa 120 ký tự, chỉ `[A-Za-z0-9_.$\[\]-]`); `link_ok` và `image_loaded` không có tham số. `request_ok` vào `PAGE_LEVEL_KINDS`; `image_loaded` vào `MULTI_TARGET_KINDS`.
   - `PROMPT_VERSION` và literal của `ChecklistAnalysisJob.prompt_version` thành `checklist-analysis-v7`, cùng lúc.
   - Hai test đếm loại sẽ đỏ và thuộc phase này: `tests/test_checklist_analysis_contract.py` (dòng 69 lúc soi plan: `len(PARAM_RULES) == 10` thành 14) và khẳng định ở `tests/test_checklist_renderer.py` nêu trong mục File. Code chạy không vỡ vì loại chưa có bộ sinh spec đi đường `kind_not_supported`. Không sửa `checklist_renderer.py` (phase 06).
3. `checklist_map.py`, toàn hàm thuần, không I/O:
   - model kiểm cấu trúc bản đồ (`MAP_VERSION = 1`); trần theo số lượng (200 phần tử, 40 request, 60 tên trường mỗi request), vượt thì cắt và đặt `truncated`; không có trần theo byte;
   - `element_id(...)`, `merge_viewports(desktop, mobile)` gộp theo (loại, tên, vùng, số thứ tự);
   - `normalise_path(url)`: bỏ query và fragment, thay đoạn giống UUID, số dài, hex dài bằng `:id`; `safe_field_names(names)`: giữ tên tối đa 40 ký tự thuộc `[A-Za-z0-9_.$-]`, tối đa 60 tên, độ sâu 5, và bỏ tên trông như dữ liệu (toàn số, UUID, hex từ 16 ký tự, chuỗi kiểu base64 dài); `sanitise_scan(raw)`: một hàm gộp `normalise_path`, `safe_field_names` và `redact_value` (`agents/shared/redaction.py`) chạy trên dữ liệu thô của lần quét, kể cả host và đường dẫn của `href`;
   - `expand(plan, page_map)` như mục luồng dữ liệu, cho cả `target` và `targets`; không sinh `literal_id` từ bản đồ; `page_map` là `None` thì mọi `element` thành mã lạ;
   - `mapped_resolve(plan, page_map, viewports)` trả tài liệu resolve hoặc `None`, theo đúng bảng "Dòng nào được coi là đã tìm" trong `plan.md`:
     - dòng có target: `{desktop: {count: 1, tag, name, html_excerpt: "", parts?, source: "scan", element, crop, facts}, mobile: {...}}` chỉ khi mọi target có `element`, mã có trong bản đồ, `TargetRef` đã lưu bằng `TargetRef` của bản đồ (bỏ qua `element`), `unique` đúng ở mọi khung sẽ chạy và khung đó đã quét được. Loại chỉ chạy desktop: `mobile` là `{count: null, reason: "not_applicable"}` như `row_resolve` (`checklist_resolve.py:176-177`);
     - dòng mức trang (`PAGE_LEVEL_KINDS`): `count: 1` với tiêu đề trang của khung đó trong bản đồ, cùng các khoá mà `_resolve_record(page_level=True)` (`checklist_renderer.py`, khoảng dòng 284) ghi, thêm `source: "scan"`;
     - `network_state`: có ít nhất một request trong bản đồ khớp `url_pattern` thì `count: 1` kèm `requests` (như `_network_resolve` hiện nay: 1 khi có, không đếm số request khớp); không có thì `None`;
     - loại mà `unresolved_rows` vốn miễn: `None`.
4. Prompt v7 (`agents/prompts/checklist_analysis.py`), viết có điều kiện để vẫn đúng khi không có bản đồ:
   - khi dữ liệu có khối phần tử: chọn target bằng `element` lấy từ khối đó; không được bịa mã; không có phần tử phù hợp thì không đặt target và hạ độ tin cậy hoặc xếp làm tay; phần tử ghi là không chọn được thì không dùng;
   - khi có khối request: `url_pattern` và `field` chỉ lấy từ khối đó;
   - khi không có khối nào: làm như v6 (loại, tên, `within`);
   - mô tả ngắn bốn loại kiểm tra mới và khi nào dùng;
   - mỗi khối mới nằm trong cặp dấu dữ liệu không tin cậy riêng, theo mẫu của khối dàn ý D20 (`agents/prompts/checklist_analysis.py:160-166`).
   Cập nhật dòng v7 trong `agents/prompts/README.md` và chỗ ghi version trong `docs/claude-local-bridge.md`.
5. Đổi literal version ở các test và mock đang ghi cứng.
6. Chạy: `tests/test_checklist_map.py`, `tests/test_checklist_analysis_contract.py`, `tests/test_checklist_renderer.py`, `tests/test_checklist_page.py`, `tests/test_checklist_analyzer.py` (không cần DB); `uv run ruff check .`; `hgraph check --changed`.

## Unit test phải viết

`tests/test_checklist_map.py`:
- mã hợp lệ đổi thành đúng loại, tên, vùng của bản đồ, kể cả khi Claude gửi kèm tên sai;
- mã không có trong bản đồ, mã có `locator_ok` sai: target rỗng, `harden` hạ dòng thành làm tay với lý do `target_missing`;
- mã cùng một phần tử giống nhau giữa hai lần gộp; hai phần tử trùng tên khác vùng có mã khác nhau;
- `mapped_resolve`: gắn đủ ở hai khung; chỉ duy nhất ở một khung thì `None`; một khung quét hỏng thì dòng hai khung `None` và dòng chỉ desktop vẫn có tài liệu; nhiều target có đủ `parts`; `TargetRef` bị người sửa lệch khỏi bản đồ thì `None`; dòng mức trang cho `count: 1` với tiêu đề; `network_state` khớp hai request vẫn `count: 1`, không khớp thì `None`; mất ảnh (`crop: null`) không đổi kết quả;
- phần tử tìm bằng `text`, `alt` hoặc `label` đổi mã ra đúng trường đó; trường thừa Claude gửi kèm bị bỏ;
- `test_safe_field_names_drops_id_like_keys`: khoá toàn số, UUID, hex dài, base64 dài, khoá có dấu cách bị loại;
- `normalise_path` bỏ query và thay mã định danh; `safe_field_names` loại tên lạ, không bao giờ trả giá trị;
- bản đồ quá 200 phần tử hoặc 40 request bị cắt và có `truncated`;
- **`plan_hash` của kế hoạch cũ:** một kế hoạch v6 đã lưu (dict JSON cố định trong test, không có khoá `element`) cho đúng chuỗi hash ghi cứng. Băm chính dict đã lưu như `plan_hash` làm (`domain/checklist.py:163-171`), không băm sau `RowPlan.model_validate(...).model_dump()`, vì cách sau làm `element: None` lọt vào.

`tests/test_checklist_analysis_contract.py`: `element` sai khuôn bị từ chối; `element` đứng một mình là rỗng; hai target chỉ khác `element` vẫn là hai target; `PARAM_RULES` của bốn loại mới; prompt v7 có các câu dặn ở bước 4 và version khớp hợp đồng.

## Tiêu chí xong (checklist)

- [ ] Tiêu chí 2 của plan đúng ở mức hàm thuần (mã lạ bị hạ).
- [ ] QA: test hợp đồng và test hash chạy lại độc lập; một `RowPlan` loại `request_ok` đi qua `render_checklist` cho `kind_not_supported`, không ném lỗi.
- [ ] Kế hoạch đã lưu từ trước (không có khoá `element`) đọc được và cho cùng `plan_hash` như cũ: có test.
- [ ] Mọi test ở bước 6 qua, không skip vì thiếu DB ở các file không cần DB.
- [ ] `uv run ruff check .` sạch; `hgraph check --changed` thoát 0.
- [ ] Không file nào ngoài mục File liên quan bị sửa (trừ đổi literal version).

## Rủi ro & tín hiệu nhận biết hỏng

- Thêm khoá `element` vào plan mới làm đổi hash của kế hoạch mới: đúng ý, nhưng test có hash ghi cứng sẽ đỏ. Tín hiệu: test hash đỏ ở file không thuộc phase; xử bằng cách chỉ ra nguyên nhân trong báo cáo, không sửa hash mù.
- Prompt v7 dài thêm làm vượt trần dữ liệu ở lô lớn: phase 05 có test `payload_too_large`; ở đây giữ phần thêm dưới 1 500 ký tự.
- Giữa phase 03 và 06, bốn loại mới có trong hợp đồng nhưng chưa có bộ sinh spec: dòng mang loại đó không sinh spec (`kind_not_supported`); không build lại image cho tới phase 10.
