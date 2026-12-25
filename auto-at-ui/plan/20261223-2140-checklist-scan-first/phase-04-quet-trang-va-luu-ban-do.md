---
phase: 4
title: "Quét trang và lưu bản đồ"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [1, 3]
---

## Mục tiêu

Run đọc trang của D20 trở thành run quét: một run, hai test (`scan@desktop`, `scan@mobile`), ghi phần tử với locator đã đếm, ảnh cắt, và request với tên trường. Control-plane đọc được kết quả thành bản đồ và có chỗ lưu (`checklists.page_map`). Dàn ý `ariaSnapshot` của D20 được giữ nguyên để đường lùi không đổi.

Phase này chưa nối bản đồ vào việc lập kế hoạch (phase 05): sau phase này, lập kế hoạch vẫn cho kết quả như v6, chỉ khác là run đọc trang giờ là run quét.

## Database Impact

- Bảng `checklists` (database chính của control-plane): `ADD COLUMN page_map JSONB NULL`, không default, không index.
- Migration: file mới `migrations/versions/<rev>_add_checklist_page_map.py`, `down_revision = "c7d9e1f3a5b8"` (kiểm lại head bằng cách đọc các file trong `migrations/versions/` trước khi viết). Mẫu: `migrations/versions/e2a4c6d8f0b1_add_checklist_plan_snapshot.py`.
- Upgrade: `op.add_column("checklists", sa.Column("page_map", postgresql.JSONB(astext_type=sa.Text()), nullable=True))`.
- Rollback: `op.drop_column("checklists", "page_map")`.
- Backfill: không. Lock: chỉ sửa catalog, không viết lại bảng.
- Không chạy migration lên database của stack local trong phase này; chỉ trên Postgres fixture của pytest. Database local được nâng ở phase 10 sau khi sao lưu.

## File liên quan

- Tạo: `apps/control-plane/application/checklist_scan.py`
- Tạo: `migrations/versions/<rev>_add_checklist_page_map.py`
- Tạo: `workers/playwright/src/checklist-scan.spec.ts`
- Tạo: `tests/test_checklist_scan.py`
- Sửa: `apps/control-plane/application/checklist_page.py`
- Sửa: `apps/control-plane/infrastructure/persistence/models.py`
- Sửa: `apps/control-plane/infrastructure/persistence/checklist_repository.py`
- Sửa: `apps/control-plane/config.py`
- Sửa: `tests/test_checklist_page.py`
- Không sửa: mọi file trong `workers/playwright/src/` ngoài spec mới; `application/checklist_analysis*.py` (phase 05).

## Luồng dữ liệu của phase này

`request_page_run` (`checklist_page.py:106-140`) → spec từ `checklist_scan.render_scan_spec(url, limits)` → worker chạy hai test → ghi chú `AUTOAT_PAGE` (dàn ý desktop, như cũ) và `AUTOAT_SCAN` (mỗi khung một ghi chú JSON) + file ảnh trong `outputDir` → worker biến file thành artifact, control-plane đưa lên RustFS trong cùng giao dịch với kết quả run (`run_dispatch.py:176-208`) → `read_page` (`checklist_page.py:143-171`) trả thêm bản đồ: `checklist_scan.parse_scan(result, artifacts)` cho dữ liệu thô từng khung, `checklist_map.merge_viewports` gộp, `normalise_path` và `redact_value` lọc lần hai → `repository.set_page_map(checklist, doc)` có sẵn để phase 05 gọi.

Đổi hình dạng: ghi chú của run (chuỗi JSON theo khung) thành bản đồ (một phần tử một lần, thuộc tính theo khung). Tác dụng phụ: trang đích bị tải hai lần thay vì một; tối đa 240 dòng `artifacts` mỗi lần quét.

## Convention áp dụng

`AGENTS.md`: giữ `TestExecutionRequest` và `TestExecutionResult`; phụ thuộc một chiều; test đi cùng thay đổi. Spec sinh ra phải qua hai bộ kiểm nguồn (`execution.py:13-37`, `contract.ts:107-149`): không có chữ `fetch`, `request` làm tên thuộc tính, `process`, `fs`, `net`, `dns`... kể cả trong chuỗi; so loại request bằng `('f' + 'etch')` như `checklist_checks_dynamic.py:114-116`.

## Graph liên quan

Đọc `checklist-upload`, xem qua `run-dispatch` (`hgraph brief apps/control-plane/application/checklist_page.py`). Sau khi tạo file: `hgraph add checklist-upload apps/control-plane/application/checklist_scan.py migrations/versions/<file> workers/playwright/src/checklist-scan.spec.ts tests/test_checklist_scan.py`, `hgraph sync checklist-upload --apply`, `hgraph check --changed` thoát 0.

## Kết quả phase 01 phải theo

Đo thật ở `reports/phase-01/spike.md` (mã ca `S1` đến `S22` ở mục 5). Mục này thắng các bước bên dưới khi hai bên mâu thuẫn.

- **Bước 0, làm trước mọi code:** phép đo còn thiếu của phase 01. Chạy một run `/scan-heavy` (120 ảnh mỗi khung) qua `POST /api/v1/runs` của stack local với spec thử của phase 01 (`scan-spec` trong scratchpad, xem spike mục 3 dòng cuối). Ghi: thời gian từ lúc worker trả kết quả tới lúc run kết thúc, số hàng `artifacts`, có `artifact.promotion_failed` không. Image fixture `task-target` đã được build lại ngày 2026-12-25 và đang phục vụ `/scan-heavy` (xem `plan.md` mục "Đã chuẩn bị cho AFK"). Nếu việc đưa khoảng 485 file lên kho chạm lease 60 giây của dispatch hoặc có file rớt: đo lại với 80, rồi 60, rồi 40 ảnh mỗi khung, chọn mức lớn nhất chạy xong với ít nhất 30% thời gian còn dư, ghi số đo và mức đã chọn vào báo cáo và vào quyết định 10 của `plan.md` (user đã cho phép tự quyết khi chạy AFK, 2026-12-25). Mức 40 vẫn không vừa thì dừng với `STATUS: ESCALATE` kèm số đo.
- **Mỗi ảnh cắt thành hai artifact** (bản gốc `playwright-N.jpg` và bản đính kèm kind `scan@desktop-e-...`): 485 artifact ở trần, không phải 240. `parse_scan` chỉ ghép qua `tests[].attachments` và chỉ nhận kind bắt đầu bằng `scan@`; bỏ qua mọi artifact khác của run.
- **Đọc thân response:** `res.json()` và `res.body()` treo với response mà trang không tự đọc (bốn cách đã thử đều treo). Cách duy nhất chạy được: trong handler `response`, với mỗi response JSON gọi `Promise.race([res.body(), hẹn giờ 1500 ms])`, đẩy promise vào mảng, `await Promise.all` một lần sau khi trang rảnh. Quá hạn thì `fields: []`, `body_read: false`. Không gọi lại request, không `route`.
- **Tên trường đi sâu 5 mức**, trần 60 tên.
- **Run quét hỏng vẫn giữ trace và video** dù ba cờ `*_on_failure` tắt (`execute.ts:226-232` đặt cứng `retain-on-failure`). Không sửa worker. Vì vậy: bản đồ và route chỉ dùng artifact kind `scan@...` của run đạt; không chép `error_message` hay `playwright-output` của run vào ghi chú, log ứng dụng hay lý do quét; lý do là mã cố định.
- **Quét quá giờ mất cả hai khung.** Test hết giờ tốn thêm khoảng 6,4 giây dọn; bắt lỗi `goto` rồi quét tiếp thì treo ở `page.evaluate`. Không bắt lỗi `goto`. "Một khung hỏng, khung kia vẫn dùng được" chỉ đúng khi test của khung đó kết thúc đạt và tự ghi `scanned: false` (ví dụ trang trả lỗi, không có phần tử nào). Quá giờ thì cả lần quét hỏng và lập kế hoạch đi đường D20, D21 cũ.
- **Ngân sách đã đo:** `test.setTimeout` 26 giây mỗi test; vòng chụp dừng khi thời gian của test vượt 18 giây và các phần tử còn lại có `crop: null`; trần 200 phần tử, 40 request, 120 ảnh mỗi khung (số ảnh là quyết định của user sau phase 01, xem `plan.md` quyết định 10).
- **Cắt ở 200 phần tử theo thứ tự DOM**, đặt `truncated` và ghi số phần tử bị bỏ; không xếp ưu tiên theo vùng. Phần tử bị bỏ thì dòng của nó đi đường cũ.
- **Ảnh `loading=lazy` chưa tải** (`complete` sai hoặc `naturalWidth` bằng 0) không có ảnh cắt (`crop: null`): ảnh cắt của nó là khung trống.
- **Phần tử không tên** không có mã, không vào `elements`; chỉ đếm vào `unnamed` của khung.
- **Từ cấm của hai bộ kiểm nguồn** áp cho cả chuỗi và chú thích trong spec (spike mục 8): so loại request bằng chuỗi ghép, không khai báo kiểu `Buffer`. Test Python của phase này chạy spec sinh ra qua cả `validate_playwright_test_source` và một lần `assertAllowedGeneratedSource` phía worker.

## Các bước thực hiện

1. Đọc `reports/phase-01/spike.md` và lấy trần đã đo (số phần tử, số ảnh, ngân sách thời gian). Các số dưới đây là mặc định nếu spike không nói khác: 200 phần tử, 120 ảnh mỗi khung. Ngân sách đếm và chụp của mỗi test không ghi cứng mà tính từ công thức của spike: worker chạy hai test lần lượt (`workers: 1`) trong trần 65 giây của cả run, nên ngân sách mỗi test = (65 giây − khởi động trình duyệt − 2 × thời gian tải và chi phí cố định) ÷ 2, trừ thêm một khoảng an toàn; spec tự dừng chụp khi hết ngân sách.
2. `checklist_scan.py`:
   - `render_scan_spec(url, limits) -> str`: đầu spec như `spec_header` (`checklist_renderer.py:440-448`); hai test. Mỗi test: đăng ký `page.on('response')` trước `goto`; tải trang một lần; (chỉ desktop) `ariaSnapshot` ghi `AUTOAT_PAGE` như hiện nay; `page.evaluate` liệt kê ứng viên (thẻ, vai trò, `aria-label`, chữ cắt 120, `alt`, vùng theo đúng luật `OUTSIDE_LANDMARKS` lấy từ `checklist_renderer.py`, hiện hay ẩn, toạ độ, kiểu con trỏ lúc nghỉ, `target`, host và đường dẫn của `href`); đếm bằng `getByRole(role, {name, exact: true}).count()` cho mỗi cặp, rồi thử từng vùng cho cặp trùng, rồi `getByText`, `getByAltText`, `getByLabel` cho phần còn lại, đúng các chuỗi mà `locator_code` sinh (`checklist_renderer.py:114-139`); ghi `page.title()` của khung; chụp ảnh cắt JPEG chất lượng 60 cho phần tử khớp đúng một và đang hiện, dừng khi hết ngân sách thời gian và đánh dấu `truncated`; ghi `AUTOAT_SCAN`.
   - Request: phương thức, origin và đường dẫn (bỏ query), trạng thái, kiểu nội dung, loại; với JSON nhỏ hơn 200 000 byte đọc thân trong Node bằng `Promise.race` có hạn 1500 ms (xem mục trên) và chỉ giữ tên khoá (độ sâu 5, tối đa 60 tên, mảng lấy phần tử đầu). Không ghi header, cookie, query, giá trị. Tối đa 40 request. Mọi lỗi khi đọc thân phản hồi bị nuốt trong `try/catch` và chỉ để lại cờ "không đọc được": thông báo lỗi của `JSON.parse` thường chép một đoạn thân phản hồi nên không được đi vào ghi chú, log hay lỗi của test. `href` chỉ giữ host và đường dẫn.
   - Không rê chuột, không bấm, không cuộn.
   - `parse_scan(result, artifacts)`: đọc ghi chú của hai test; ghép ảnh với phần tử qua bản ghi `tests[].attachments` `{name, kind}` của kết quả rồi tra `kind` trong danh sách artifact của run để lấy `artifact_id`. Không tự dựng chuỗi `kind`: worker đổi `_` thành `-` và cắt 60 ký tự (`execute.ts:251-253, 285-291`). Dữ liệu thô đi qua `checklist_map.sanitise_scan` trước khi gộp. Khung tự ghi `scanned: false` trong một test đạt thì khung kia vẫn dùng được; run hỏng hoặc quá giờ thì không có bản đồ.
3. `checklist_page.py`: `render_page_spec` gọi spec mới và hằng `TEST_NAME` ("page@desktop") đổi theo tên test mới; chính sách artifact của run quét giữ nguyên ba cờ ảnh, video, trace ở tắt và chỉ đổi `retain_days` thành 30 (file đính kèm trong `outputDir` luôn được đưa lên, không phụ thuộc các cờ đó, `execute.ts:442-448`; bật cờ ảnh chỉ sinh thêm ảnh toàn trang, bật trace sẽ lưu cả cookie và thân phản hồi); `read_page` trả thêm bản đồ và trạng thái quét (xong, một phần, hỏng, lý do) bên cạnh `page`/`page_reason` hiện có; `page_off_reason` (`:89-103`) vẫn là cổng duy nhất quyết có quét không. Khoá idempotency `checklist-page:{checklist_id}:{request_id}` giữ nguyên: một lần lập kế hoạch đúng một run.
4. `config.py`: `checklist_page_wait_seconds` mặc định 150 (hiện 90). Lý do: thời gian chờ tính từ lúc tạo run, gồm cả lúc xếp hàng chờ worker, mà riêng run quét có thể chiếm tới 65 giây. Sửa test đang khẳng định giá trị mặc định.
5. `models.py`: cột `page_map`. `checklist_repository.py`: `set_page_map(checklist, doc)` (ghi lại cùng `run_id` không đổi gì) và đọc; `RunView` (`:36-42`) và `run_by_key` (`:378-396`) trả thêm danh sách artifact của run (`id`, `kind`), vì `read_page` chỉ nhận `RunView`. Migration như mục Database Impact.
6. `workers/playwright/src/checklist-scan.spec.ts`: chạy spec sinh ra trên trang `/scan` của fixture bằng Chromium thật và kiểm kết quả (theo khuôn chạy file mẫu của `checklist-spec-corpus.spec.ts`; spec mẫu để chạy là file sinh từ `render_scan_spec` đặt trong `packages/contracts/fixtures/checklist-specs/`, cập nhật bằng cùng cơ chế `UPDATE_CHECKLIST_SPECS=1`).
7. Chạy: pytest các file `tests/test_checklist_scan.py`, `test_checklist_page.py`, `test_checklist_map.py`, `test_checklist_analysis_routes.py`, `test_checklist_runs_routes.py` (cần Postgres fixture); worker `npx tsc --noEmit`, `npx playwright test src/checklist-scan.spec.ts src/checklist-spec-corpus.spec.ts`; `uv run ruff check .`.

## Unit test phải viết

`tests/test_checklist_scan.py`:
- spec sinh ra qua `validate_playwright_test_source`; có đúng hai test; `page.on('response')` đứng trước `goto`; URL có ký tự lạ được thoát đúng;
- `parse_scan` với kết quả mẫu: hai khung đủ; một khung hỏng; ghi chú hỏng JSON; ảnh thiếu thì `crop: null`; ảnh ghép đúng phần tử qua bản ghi `attachments` khi `kind` đã bị worker đổi ký tự;
- `test_scan_artifacts_only_crops`: chính sách artifact của run quét có ảnh, video, trace đều tắt và `retain_days` 30; `parse_scan` với kết quả mẫu có thêm artifact `playwright-N.jpg`, `scan@desktop-trace`, `scan@desktop-video` chỉ nhận kind `scan@...` có trong `attachments`;
- `test_scan_failed_run_reason_is_code`: run hỏng với `error_message` chứa địa chỉ kèm query cho lý do là mã cố định, không có chuỗi nào của `error_message`;
- giá trị đánh dấu có trong JSON, query và cookie của dữ liệu mẫu không xuất hiện trong ghi chú đã lọc hay trong bản đồ (nửa đầu của tiêu chí 6);
- bản đồ sau khi gộp có đủ trường của tiêu chí 1.

`tests/test_checklist_page.py`: một lần yêu cầu tạo đúng một run; `read_page` trả bản đồ khi run xong, trả `missing` khi quá giờ hoặc run hỏng (tiêu chí 9), dàn ý D20 vẫn như cũ; site ngoài danh sách không tạo run.

Test migration: lên rồi xuống trên Postgres fixture, cột có rồi mất (theo mẫu test migration sẵn có trong `tests/` nếu có; không có thì một test nhỏ trong `tests/test_checklist_scan.py`).

`workers/playwright/src/checklist-scan.spec.ts`: trên `/scan` thật: link trùng tên ở `nav` và `footer` có hai mã, mỗi mã khớp đúng một; hai nút trùng tên trong `main` không duy nhất; nút không tên có `locator_ok` sai; phần tử chỉ ở desktop hoặc chỉ ở mobile đúng cờ; request 200 có tên trường, request 500 có trạng thái; có file ảnh cho phần tử duy nhất, kể cả phần tử dưới màn hình đầu; tiêu đề trang được ghi; hơn 40 request trên `/scan-heavy` bị cắt và có cờ. `test_scan_non_json_body_error_has_no_body`: với thân không phải JSON và JSON lớn hơn 200 000 byte, toàn bộ kết quả của test (ghi chú, lỗi, stdout) không chứa giá trị đánh dấu; khoá dạng mã định danh không có trong tên trường; `href` có query chỉ còn host và đường dẫn. Mỗi ca trích mã `S…` của `reports/phase-01/spike.md`.

## Tiêu chí xong (checklist)

- [ ] Tiêu chí 1 của plan trên fixture.
- [ ] Tiêu chí 6, điểm (1), (2) và nửa `page_map` của điểm (3).
- [ ] Kết quả thật của run qua `execute.ts` đã được nạp vào `parse_scan` ít nhất một lần (nếu phase 01 tìm được đường chạy run từ source qua stack); nếu không, ghi rõ "chưa test được" để phase 10 bước 5 kiểm: số artifact, `kind`, ảnh tải về được.
- [ ] Tiêu chí 9, phần `read_page`; lập lại tạo đúng một run mới (tiêu chí 1).
- [ ] Migration lên và xuống được trên Postgres fixture.
- [ ] Lập kế hoạch khi chưa có phase 05 cho kết quả như trước (các test hiện có của `test_checklist_analysis_routes.py` qua không sửa).
- [ ] Mọi lệnh ở bước 7 qua; số test skip vì thiếu DB bằng 0.
- [ ] `hgraph check --changed` thoát 0.

## Rủi ro & tín hiệu nhận biết hỏng

- Run vượt 65 giây thì mất hết (`execute.ts:37`): ngân sách thời gian trong spec là bắt buộc; tín hiệu là run `scan` kết thúc không có ghi chú nào.
- Ảnh mất lặng lẽ khi đưa lên kho lỗi (`run_dispatch.py:196-207`): bản đồ phải chịu được `crop: null`; test có ca này.
- Từ cấm lọt vào spec qua tên phần tử lấy từ trang: không, vì tên phần tử không nằm trong source spec (spec đọc trang lúc chạy); chỉ URL đi vào source và đã qua `value_literal`.
- `test_checklist_page.py` hiện kiểm chuỗi spec cũ: sửa theo spec mới, không nới lỏng các kiểm về site được phép.
