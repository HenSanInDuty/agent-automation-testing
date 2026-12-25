STATUS: FAIL

Plan: plan/20261223-2140-checklist-scan-first (10 phase). Chỉ đọc, không chạy test/docker. Đã đối chiếu 14 khẳng định với code thật (mục "Đã khớp" cuối file).

## BLOCKING (sửa plan trước khi cook)

B1. phase-03 (bước 2 và bước 6) — thêm 4 `CheckKind`/`PARAM_RULES` trước phase 06 làm đỏ test mà phase 03 không được sửa.
- `tests/test_checklist_renderer.py:275`: `assert set(PARAM_RULES) == set(CHECK_RENDERERS)`. Sau phase 03 PARAM_RULES có 14 khoá, CHECK_RENDERERS còn 10 → đỏ. Bước 6 của phase 03 chạy đúng file này, còn mục "File liên quan" cấm sửa file đó ("không sửa gì khác trong các file đó") và bước 2 bảo gặp kiểu này thì `ESCALATE`. Tức là phase 03 chắc chắn tự dừng.
- Code chạy không vỡ: `checklist_renderer.py:526-528` cho kind lạ vào `unrendered = "kind_not_supported"`, `checklist_execution.py:253-254` bỏ qua dòng không có renderer. Chỉ test là đỏ.
- Sửa plan: cho phase 03 sở hữu việc nới `test_checklist_renderer.py:275` (ví dụ `set(PARAM_RULES) - set(CHECK_RENDERERS) == {4 loại mới}`), phase 06 trả lại thành `==`. Hoặc dời cả 4 loại vào hợp đồng ở phase 06 (khi đó prompt v7 ở phase 03 không được nhắc 4 loại).
- Cùng nhóm: `tests/test_checklist_analysis_contract.py:69` có `len(PARAM_RULES) == 10` (file này đã nằm trong danh sách phase 03, chỉ cần ghi rõ).

B2. phase-06 (mục "File liên quan", "Sửa test", bước 11) — thiếu 5 chỗ test sẽ đỏ khi đăng ký 4 renderer, không phase nào sở hữu:
- `tests/test_checklist_fixture.py:66` `kinds == set(CHECK_RENDERERS)` ("every rendered kind has an oracle row") → cần 4 dòng oracle mới trong `checklist-oracle.json`; phase 01 chỉ ghi "nếu trang mới cần oracle", phase 06 không nhắc oracle.
- `tests/test_checklist_phase10_qa.py:285-288`: `hooked == {"carousel_autoplay","network_state"}` và `len(CHECK_RENDERERS) == 10` → đỏ ngay khi một loại mới có `resolve`/`pre_assert`/`timeout_extra_ms` (api_text_match, link_ok, request_ok đều cần).
- `tests/test_checklist_checks_dynamic.py:83-87`: mọi loại ngoài `DYNAMIC_RENDERERS` phải có `resolve is None and pre_assert is None and timeout_extra_ms == 0`. Loại có hook mới buộc phải vào `DYNAMIC_RENDERERS` (plan nói "CHECK_RENDERERS hoặc DYNAMIC_RENDERERS" mà không chọn) và test này, cùng test `set(DYNAMIC_RENDERERS) == {hai loại}`, phải sửa.
- `tests/test_checklist_phase5_qa.py:97, 192-196, 224-232`: lặp qua mọi `CHECK_RENDERERS` — cần tên file corpus `{mode}-{kind}-{viewport}.spec.ts` (khớp 16 file plan định tạo) và bảng `EXTRA` tham số cho kiểu có tham số (api_text_match cần `url_pattern`, `field`), `plan(number, kind)` cần target hợp lệ.
- Bước 11 của phase 06 chạy renderer/dynamic/execution/contract mà không chạy fixture, phase5_qa, phase6_qa, phase10_qa nên lỗi chỉ lộ ở phase 10.
- Sửa plan: liệt kê các file trên vào "Sửa test" của phase 06 (và oracle JSON), thêm chúng vào lệnh bước 11.

B3. phase-03 bước 3 (`mapped_resolve`, nhánh `network_state`) — "count là số request khớp" đụng cổng duyệt.
- `checklist_execution.py:265`: `count != 1` là dòng chưa tìm. `_network_resolve` hiện ghi `count = 1` khi đã chọn `url_pattern` và có request, bất kể số request khớp (`checklist_checks_dynamic.py:~120-125`).
- Kịch bản: `url_pattern=/api/items` khớp GET và POST → bản đồ cho count 2 → `unresolved_rows` → duyệt bị 409 trên một dòng mà đường cũ cho qua. Sửa: `count = 1` khi có ít nhất một request khớp, 0 khi không; danh sách khớp để ở `requests`.

B4. phase-03 bước 3 / phase-05 bước 4 — "đã gắn" chưa được định nghĩa cho dòng không có phần tử, trong khi tiêu chí 4 dựa vào nó.
- `mapped_resolve` "chỉ khi mọi target có `element`". Dòng cấp trang (`url_slug`, `seo_meta`, `request_ok`, `network_state` không khớp), `attribute_literal` (không sinh `literal_id` từ bản đồ) không có target. Hiểu "mọi target" theo nghĩa rỗng thì trả tài liệu thiếu `tag/name` (mà `_resolve_record(page_level=True)` hiện lấy từ `page.title()`, `checklist_renderer.py:~284`); hiểu chặt thì mọi checklist có một dòng slug/SEO vẫn phải chạy run tìm → tiêu chí 4 gần như không bao giờ xảy ra trên checklist thật (437f7a10 có dòng loại này hay không phải kiểm).
- Sửa plan: nêu bảng "loại dòng → mapped_resolve cho gì / không gắn được" và điều kiện "mọi dòng check đã gắn" ở phase 05 bước 4 phải nói rõ dòng cấp trang tính hay không. Xem CẦN USER.

B5. phase-05 bước 3 / phase-03 mục "Đổi mã" — hướng phụ thuộc ngược với `AGENTS.md:22-30`.
- `analyze_batch` nằm ở `agents/checklist/analyzer.py` (chỉ import contracts và `agents.shared`, `analyzer.py:10-23`) nhưng plan bắt nó gọi `expand` của `application/checklist_map.py`. Hiện đang là `application → agents` (`application/checklist_page.py:21` import `agents.checklist.analyzer`) và phase 04 làm `checklist_page` import `checklist_map` nữa → hai chiều.
- Sửa plan: `analyze_batch` nhận một callable (`transform: Callable[[RowPlan], RowPlan]`) do `application/checklist_analysis_events.py` truyền vào, hoặc đặt `expand` ở nơi `agents` được phép import. Nêu rõ trong phase 05.

## NÊN SỬA

N1. phase-04 bước 2 (`parse_scan(result, artifacts)`) — ba chỗ chưa khớp code.
- `RunView` (`checklist_repository.py:36-42`) và `run_by_key` (`:378-396`) không có artifact; `read_page` chỉ nhận `RunView`. Plan nói `checklist_repository.py` được sửa nhưng không nói thêm `artifacts` (id, kind) vào `RunView`/`run_by_key`.
- Tên `kind` thật là `slug(title)-slug(tên đính kèm)` (`execute.ts:251-253, 285-289`): ký tự ngoài `[a-z0-9@]` thành `-`, cắt 60 ký tự. Mã `e_ab12cd34` + tên `crop-e_ab12cd34` ra `scan@desktop-crop-e-ab12cd34`, không phải `...crop-e_ab12cd34`. Nên ghép bằng bản ghi `tests[].attachments` `{name, kind}` trong báo cáo (`execute.ts:289-291`) thay vì tự dựng chuỗi kind. Phase 01 bước 6 cũng đang "mong đợi" chuỗi sai.
- Chính sách artifact: file đính kèm trong outputDir luôn được đưa lên (`execute.ts:442-448`), không phụ thuộc `screenshot_on_*`. Giữ cả ba `*_on_*` = False, chỉ đổi `retain_days=30`; nếu bật ảnh thì run sinh thêm 2 ảnh toàn trang vô ích. Ảnh crop có `content_type = application/octet-stream` (`execute.ts:448`), route tải trả đúng loại đó (`runs.py:563`); `<img>` vẫn hiện nhưng nên ghi vào phase 08 làm giả định.

N2. phase-05 bước 1 và luồng dữ liệu 1 — "lô đầu" không tồn tại. `execute` của từng batch tự gọi `_page_outline` (`checklist_analysis_events.py:115, 168-180`) và các batch chạy độc lập theo outbox; không bảo đảm lô số 0 chạy trước. Sửa: mỗi lô tự `read_page`, `set_page_map` idempotent theo `run_id` (plan đã có câu này ở mục rủi ro), bỏ cụm "lô sau đọc từ cột".

N3. phase-03 bước 3 (`expand`) — chỉ ghi đè loại, tên, vùng. `TargetRef` còn `text/alt/label/literal_id` Claude gửi kèm (validator `_name_without_role_is_text` còn đổi `name` thành `text`), và `locator_code` chọn theo thứ tự role+name, text, alt, label (`checklist_renderer.py:114-139`). `expand` phải dựng `TargetRef` mới hoàn toàn từ bản đồ (kể cả phần tử tìm bằng `text`/`alt`/`label`, không chỉ role+name), nếu không phép so "TargetRef đã lưu với TargetRef tính lại" của `mapped_resolve` lệch vô cớ. Ở `edit_rows` (`checklist_analysis.py:~318-322`) `expand` phải chạy trước `plan_problem`, vì target chỉ có `element` là rỗng → `target_missing` → `PlanRejected`.

N4. phase-04 bước 2 — ngân sách thời gian mỏng. Worker chạy `workers: 1` tuần tự, trần run 65 s (`execute.ts:~34, 398`). Hai test × (tải + chi phí cố định ~7 s trên mongchiton + 20 s đếm/chụp) ≈ 54 s cộng khởi động trình duyệt. Điểm dừng 45 s của phase 01 là đúng; nên ghi vào phase 04 công thức ngân sách mỗi test thay vì 20 s cố định.

N5. phase-04 bước 4 — `checklist_page_wait_seconds` hiện mặc định 90 (`config.py:156`), plan đổi thành 150 mà không nói tại sao; control-plane chỉ chờ `/execute` 90 s. Ghi lý do (chờ cả hàng đợi worker) và test đổi default.

N6. Chồng phần sở hữu phía dashboard ngoài 5 file đã duyệt (chỉ cần nói rõ ranh giới):
- `checklist-types.ts`: phase 07 (kiểu `ScanStatus`, `PageMap`, `TargetRef.element`, `ResolveEntry.*`) và phase 09 (kiểu trường cài đặt `request`, `request_field`) — vùng khác nhau, ghi rõ.
- `checklist-scan-model.ts` + test: 07 tạo, 08 và 09 mở rộng, mỗi phase đã ghi phần của mình — ổn.
- `CheckKind`/`checkKinds` nằm ở `checklist-words.ts:31`, `Record<CheckKind, KindSpec>` ở `:42`: chỉ phase 09 thêm 4 loại; ghi rõ 07/08 không đụng.

N7. phase-07 "File liên quan" thiếu test/spec chắc chắn phải sửa khi bỏ ô tự tìm:
- `checklist-review-model.ts:947,1010` (`GuideInput.findAfterPlan`) kéo theo test dựng `GuideInput` ở `checklist-multitarget.test.ts:182`, `checklist-results.test.ts:200`, `checklist-review-rules.test.ts:126,218`, `checklist-second-person.test.ts:16`; `checklist-model.test.ts:230-231` (`findWords.boxHint`); `checklist-storage.test.ts:3,24`.
- `workers/playwright/src/checklist-upload.spec.ts:40` (`tickPrefix = "auto-at.checklists.find-after-plan."`) ngoài dòng 329 plan đã nêu: mọi test dùng tick storage này sẽ vỡ.
- Liệt kê file ra, hoặc ghi "mọi file `checklist-*.test.ts` tham chiếu `findAfterPlan`".

N8. phase-10 — owner `both` không phải một agent. Bước 1 (câu trong hộp duyệt và câu "phần tử đã đổi", `approve-dialog.tsx`) chỉ cần API giả, chuyển sang phase 09 (fe-developer), để phase 10 chỉ còn vận hành/ADR/đo với owner be-developer. Giảm một lần chạm nữa vào `checklist-words.ts`, `review-model`, `dashboard.spec.ts`, mock.

N9. phase-03 — kế hoạch mới sẽ ghi `element: null` (`model_dump(mode="json")`, `checklist_analysis.py:~330`), còn `plan_hash` băm nguyên dict đã lưu (`domain/checklist.py:163-171`), nên kế hoạch cũ giữ hash cũ. Test "cùng plan_hash như cũ" phải băm dict đã lưu, không băm sau `RowPlan.model_validate(...).model_dump()`, nếu không `element: None` lọt vào. Ghi rõ trong phase 03.

## Over-engineering (ponytail-review)

- phase-03.md: luồng dữ liệu / phase-05.md: route page-map — yagni `facts` (cursor, target) và `preview` (cursor, opens_new_tab, href_host, href_path). Không có tiêu chí, không phase 07-09 nào dùng, không có trong impact.html. Xoá, thêm khi có người đọc.
- phase-03.md: bước 3 — shrink trần 200 KB + cờ `truncated` của bản đồ trong khi đã có trần 200 phần tử, 40 request, 60 tên trường. Bỏ trần byte, giữ cờ `truncated` do trần phần tử/ngân sách đặt.
- phase-04.md: bước 2/3 — shrink: `safe_field_names` + `redact_value` + `normalise_path` chạy lại ở Python sau khi worker đã lọc: giữ (phòng thủ cho tiêu chí 6) nhưng gộp thành một hàm `sanitise_scan`.
- phase-06.md: bước 5 — shrink mã riêng `link_outside_allowed` + dòng `codeWords` ở phase 09: dùng đường lỗi sẵn có (`classify_test`, `checklist_execution.py:184-191`) với lý do trong thông báo. Quyết định 12 là của user nên: CẦN USER (nhẹ).
- Không thấy chỗ nào khác đáng cắt: bản đồ/mã ổn định, ảnh cắt, bộ chọn, bốn loại kiểm tra đều nằm trong phạm vi user duyệt.

## CẦN USER

1. Dòng cấp trang (`url_slug`, `seo_meta`, `request_ok`, `network_state` không khớp request, `attribute_literal` theo `literal_id`) có tính là "đã gắn" không? Tiêu chí 4 và quyết định 3 nói "mọi dòng check đã gắn" thì tự `resolved`; nếu các dòng này không tính, hầu hết checklist thật vẫn phải chạy run tìm phần tử và lợi ích chính mất. Đề nghị: dòng cấp trang tự coi là đã gắn (`{count: 1, tag: "page", name: <tiêu đề từ lần quét>}`), dòng chỉ có `literal_id` vẫn cần run. Đây là phạm vi, không tự quyết.
2. (nhẹ) Cắt mã riêng `link_outside_allowed` hay giữ.

## Phase, thứ tự, tiêu chí nghiệm thu

- Đồ thị phụ thuộc chạy được: 01 → 03 → (04, 06) → 05; 02, 03 → 07; 05, 07 → 08; 06, 08 → 09; 10 cuối. Không có phase nào cần hàm do phase sau tạo (trừ B1/B2 ở mức test). Phase 07 dùng hình dạng route của phase 05 qua API giả, đã ghi nguồn đúng.
- File sản phẩm backend: mỗi file đúng một phase. `checklist_repository.py` được 04 sửa, 05 chỉ gọi — ổn.
- 11 tiêu chí của plan.md đều có phase kiểm; không tiêu chí nào mồ côi.
- Owner: 01, 03-06 be-developer hợp lý (phase 04 có một spec TS trong worker, cùng khuôn `checklist-spec-corpus.spec.ts`); 02, 07-09 fe-developer hợp lý; 10 xem N8.

## Đã khớp với code thật (14 chỗ)

1. `plan_problem`/`harden` (`checklist_analysis.py:399-466`): element-only → `target_missing` nhờ `is_empty()` (`:170-173`, không đọc `element`) — đúng như phase 03 giả định; `harden` hạ về `manual_plan`.
2. `TargetRef` `extra="forbid"` + `frozen` (`:140`): thêm `element` an toàn; `PAGE_LEVEL_KINDS`/`MULTI_TARGET_KINDS`/`PARAM_RULES` (`:89-135`) đúng như mô tả.
3. `_complete_if_last` (`checklist_analysis_events.py:215-235`, plan ghi 208-224, lệch ~7 dòng) → `ANALYZING→ANALYZED` + `set_checklist_state(plan_hash=)`; thêm `mark_resolved` (`checklist_repository.py:403-407`) trong cùng giao dịch khả thi.
4. `edit_rows` (`checklist_analysis.py:296-348`): `plan_problem` rồi `harden` rồi `set_row_plan` rồi hash rồi luôn ép `ANALYZED`; plan phase 05 bước 5 đúng chỗ.
5. `_render`/`_project` (`checklist_resolve.py:~265-275, 327-362`): `row_resolve` trả `None` cho dòng không render và không có entry (`:166-181`) nên tài liệu `source: "scan"` không bị ghi đè khi dòng bị bỏ khỏi `RenderRow`; `request()` với `requested=True` và 0 batch vẫn sang `RESOLVED` (`:247-249, 350-352`) → bước 5 phase 05 chạy được bằng cơ chế sẵn có.
6. `render_page_spec`/`read_page`/`_NO_ARTIFACTS` (`checklist_page.py:49-60, 76-91, 143-171`): đúng; `read_page` đòi `test.title == TEST_NAME` ("page@desktop") nên phase 04 phải đổi hằng này và test; plan có nêu.
7. `goto` và `CheckRenderer` (`checklist_renderer.py:232-244, 247-256, 395-420`): chỗ chèn `pre_goto` trước dòng `goto` hợp lệ; dataclass frozen thêm trường mặc định None không đổi spec cũ.
8. Head migration: `c7d9e1f3a5b8` (outbox_claim_lease) là head duy nhất (tính trên toàn bộ `migrations/versions`); `e2a4c6d8f0b1_add_checklist_plan_snapshot.py` tồn tại làm mẫu.
9. `execute.ts`: `kind = slug(title)-slug(name)` chỉ khi run có hơn một test (`:442-448`); `RUN_TIMEOUT_MS = 65_000`; `workers: 1`; mọi file trong outputDir được đưa lên → phase 04 dùng hai test đúng, nhưng xem N1 về ký tự.
10. Bộ kiểm nguồn: `execution.py:13-18` cấm `fetch`, `process`, `fs`, `net`, `dns`...; `('f' + 'etch')` đã dùng ở `checklist_checks_dynamic.py:~114`. Phase 04/06 xử lý đúng.
11. Test đòi mọi kind có renderer: CÓ (xem B1, B2); code chạy không vỡ.
12. `checklist-analysis-v6` còn ở: contract, README prompt, ADR 049, `docs/claude-local-bridge.md`, `tests/test_checklist_analysis_contract.py`, `tests/test_checklist_page.py`, `workers/playwright/src/fixtures/checklist-api-mock.ts:294` — phase 03 bước 5 bao phủ (nên ghi tên `test_checklist_page.py`).
13. Khối dữ liệu không tin cậy dùng cặp dấu riêng (`agents/prompts/checklist_analysis.py:159-166`) — mẫu cho khối phần tử/request.
14. Artifact route trả `media_type=artifact.content_type` (`runs.py:534-563`) và dashboard đã dùng `artifactDownloadUrl` cho `<img>` (`screenshot-dialog.tsx:19-23`) — cách phase 08 hiện ảnh cắt đúng mẫu sẵn có.
