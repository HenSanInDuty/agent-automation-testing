---
phase: 6
title: "Bốn kiểm tra mới"
status: completed
priority: P2
owner: be-developer
qa: required
dependencies: [3]
---

## Mục tiêu

Thêm bộ sinh spec cho bốn loại kiểm tra đã có trong hợp đồng từ phase 03: `request_ok` (không có request lỗi khi tải trang), `image_loaded` (ảnh đã tải), `link_ok` (link của dòng mở được), `api_text_match` (chữ trên trang bằng một trường của dữ liệu API). Mỗi loại có ca đạt và ca không đạt chạy thật trên fixture.

Các loại này chỉ đọc. Giá trị từ API không rời worker và không xuất hiện trong thông báo lỗi.

## Database Impact

Không đụng.

## File liên quan

- Sửa: `apps/control-plane/application/checklist_renderer.py`
- Sửa: `apps/control-plane/application/checklist_checks_dynamic.py`
- Sửa: `apps/control-plane/application/checklist_execution.py` (chỉ khi cần mã kết quả mới hoặc đổi `RENDERER_VERSION`)
- Tạo: khoảng 16 file trong `packages/contracts/fixtures/checklist-specs/` (resolve và score × bốn loại × hai khung; loại chỉ desktop thì ít hơn), sinh bằng `UPDATE_CHECKLIST_SPECS=1`
- Sửa: `checklist-oracle.json` của fixture (bốn dòng oracle mới; `tests/test_checklist_fixture.py:66` đòi mỗi loại có bộ sinh spec phải có một dòng oracle)
- Sửa test: `tests/test_checklist_renderer.py` (kể cả trả khẳng định `set(PARAM_RULES) == set(CHECK_RENDERERS)` về dấu bằng sau khi phase 03 nới), `tests/test_checklist_checks_dynamic.py` (dòng 83-87: tập `DYNAMIC_RENDERERS` và luật "loại ngoài tập đó không có hook"), `tests/test_checklist_phase10_qa.py` (dòng 285-288: tập loại có hook và `len(CHECK_RENDERERS) == 10`), `tests/test_checklist_phase5_qa.py` (dòng 97, 192-196, 224-232: bảng `EXTRA` tham số cho `api_text_match`, target hợp lệ cho loại mới, tên file corpus `{mode}-{kind}-{viewport}.spec.ts`)
- Không sửa: file hợp đồng (phase 03), `server.mjs` và `tests/test_checklist_fixture.py` (phase 01; thiếu ca thì báo phiên chính).

## Luồng dữ liệu của phase này

`RowPlan` (loại mới + target đã đổi từ mã) → `render_test` → spec. Lúc chạy `score`: spec đăng ký nghe response trước khi tải trang (chỗ chèn mới `pre_goto`), tải trang, đọc dữ liệu trong Node của worker, khẳng định, ghi `AUTOAT_ASSERTED`. Kết quả về `classify_test` (`checklist_execution.py:160-191`) như mọi loại khác.

## Convention áp dụng

`AGENTS.md`: test đi cùng thay đổi; giữ `TestExecutionRequest`/`TestExecutionResult`. Khuôn `CheckRenderer` (`checklist_renderer.py:232-244`). Loại nào có `resolve`, `pre_assert`, `pre_goto` hoặc `timeout_extra_ms` khác 0 phải nằm trong `DYNAMIC_RENDERERS` (`checklist_checks_dynamic.py:184-194`): `request_ok`, `link_ok`, `api_text_match`. `image_loaded` không có hook thì vào `CHECK_RENDERERS` trực tiếp. Spec qua hai bộ kiểm nguồn; không dùng `page.request`, `context.request` hay bất kỳ cách gửi request nào ngoài trình duyệt.

## Graph liên quan

Đọc `checklist-upload`. File corpus mới: `hgraph add checklist-upload <các file spec>` nếu graph đang liệt kê thư mục corpus theo file (xem graph trước); `hgraph check --changed` thoát 0.

## Kết quả phase 01 phải theo

Đo thật ở `reports/phase-01/spike.md` (mã ca `S1` đến `S22` ở mục 5). Mục này thắng các bước bên dưới khi hai bên mâu thuẫn.

- `link_ok` phân loại theo chuỗi `href` trước khi `goto` (ca `S18`): `href=""` làm `goto` trả response 200 của chính trang, `#` trả `null`, `javascript:` ném lỗi, site ngoài ném lỗi. Thông báo của kiểm tra tự dựng (loại link và trạng thái), không bao giờ chép `error.message`: nó chứa nguyên `href` kèm query (ca `S16e`).
- `api_text_match` đọc thân bằng cùng cách của lần quét: `Promise.race([res.body(), hẹn giờ 1500 ms])`. `res.json()` gọi thẳng sẽ treo với response mà trang không đọc. Thân không đọc được trong hạn thì kết thúc như không tìm thấy (`AUTOAT_TARGET_UNRESOLVED` kèm lý do "không đọc được thân"), không phải không đạt.
- Ảnh `loading=lazy` (ca `S9`): cuộn tới rồi chờ tối đa 3 giây như bước 4; sau đó vẫn chưa tải thì không đạt.
- Từ cấm của hai bộ kiểm nguồn áp cho cả chuỗi và chú thích trong spec (spike mục 8).

## Các bước thực hiện

1. Đọc `reports/survey/be-developer.md` mục 7, `reports/phase-01/spike.md` (phần `page.goto` và `res.json()`), báo cáo phase 03.
2. `CheckRenderer` thêm trường tuỳ chọn `pre_goto` (mã chạy trước khi tải trang); `render_test` chèn nó trước dòng `goto` (`checklist_renderer.py:410-415`). Các loại hiện có không đổi: kho spec cũ phải giống từng byte.
3. `request_ok` (mức trang): `pre_goto` đăng ký `page.on('response')` và `page.on('requestfailed')`; sau `load` chờ 500 ms; đạt khi không có response trạng thái từ 400 trở lên (lọc theo `url_pattern` nếu có). Request bị bộ chặn site huỷ không tính là lỗi. Thông báo không đạt: số request lỗi và đường dẫn đã bỏ query của tối đa ba cái đầu.
4. `image_loaded` (một hoặc nhiều target): mỗi ảnh `complete && naturalWidth > 0`; ảnh `loading=lazy` chưa vào khung nhìn thì cuộn tới bằng `scrollIntoViewIfNeeded` rồi chờ tối đa 3 giây.
5. `link_ok` (một target là link): đọc `href`; rỗng, `#` hoặc `javascript:` là không đạt; khác site được phép thì kết thúc bằng đường lỗi sẵn có của `classify_test` (`checklist_execution.py:184-191`) với thông báo nói rõ link ra site khác nên không được mở; không thêm mã kết quả mới; cùng site thì `page.goto(href)` và đạt khi trạng thái dưới 400. Chỉ một lần điều hướng mỗi dòng.
6. `api_text_match` (một target + `url_pattern` + `field`): `pre_goto` nghe response khớp `url_pattern`, đọc thân trong Node bằng `Promise.race` có hạn 1500 ms rồi `JSON.parse` trong `try/catch`, lấy các giá trị tại đường dẫn `field` (đi qua mảng thì lấy mọi phần tử); đạt khi chữ của phần tử bằng một trong các giá trị sau khi gọn khoảng trắng. Không có response khớp: `AUTOAT_TARGET_UNRESOLVED`. Thông báo không đạt chỉ có tên trường và độ dài, không có giá trị, kể cả khi bị cắt 300 ký tự (`_ASSERTED_HELPER`, `checklist_renderer.py:430-437`).
7. Chế độ `resolve` của từng loại: đếm target như các loại có target; `request_ok` là mức trang.
8. Trọng số thời gian (`weight_ms`, `timeout_extra_ms`) cho từng loại theo số đo của spike; `link_ok` cộng một lần tải trang.
9. Cập nhật kho spec (`UPDATE_CHECKLIST_SPECS=1 uv run pytest tests/test_checklist_renderer.py -k corpus`), xem diff: chỉ có file mới, không file cũ nào đổi.
10. Chạy thật bằng Chromium trên fixture, theo mã ca `S…` của `reports/phase-01/spike.md`: mỗi loại một spec đạt và một spec không đạt (`request_ok` đạt trên `/scan-clean`, không đạt trên `/scan`); thêm `link_ok` với link 404, link ra site khác, `href` rỗng, `#`, `javascript:`; `image_loaded` với ảnh `lazy` dưới màn hình đầu và nhóm ba ảnh; `api_text_match` với trường trong mảng, không có response khớp (`AUTOAT_TARGET_UNRESOLVED`) và giá trị dài hơn 300 ký tự. Lưu spec và output vào `reports/phase-06/real-run/` (không xoá) để chạy lại được.
11. Chạy pytest `tests/test_checklist_renderer.py`, `tests/test_checklist_checks_dynamic.py`, `tests/test_checklist_execution.py`, `tests/test_checklist_analysis_contract.py`, `tests/test_checklist_fixture.py`, `tests/test_checklist_phase5_qa.py`, `tests/test_checklist_phase6_qa.py`, `tests/test_checklist_phase10_qa.py`; worker `npx playwright test src/checklist-spec-corpus.spec.ts`; `uv run ruff check .`.

## Unit test phải viết

- Mỗi loại: spec `resolve` và `score` có trong kho và qua `validate_playwright_test_source`; `pre_goto` đứng trước `goto`.
- Kho spec cũ không đổi (test corpus hiện có).
- `api_text_match`: chuỗi thông báo trong spec không nội suy biến giá trị; `field` có ký tự lạ bị hợp đồng từ chối (đã có ở phase 03, ở đây kiểm spec dùng `value_literal`).
- `link_ok`: spec không chứa `request` hay từ cấm; ca site ngoài được `classify_test` xếp vào nhóm lỗi, không bao giờ `pass` hay `fail`.
- `test_api_text_match_failure_message`: output của lần chạy thật ca không đạt không chứa giá trị của API hay giá trị đánh dấu.
- `classify_test`: mỗi loại mới cho `pass` chỉ khi có `AUTOAT_ASSERTED`.

## Tiêu chí xong (checklist)

- [ ] Tiêu chí 7 của plan: tám lần chạy thật (bốn loại × đạt, không đạt) cùng các ca phụ ở bước 10, spec và output trong `reports/phase-06/real-run/`.
- [ ] Tiêu chí 6 điểm (6).
- [ ] Bốn dòng oracle mới; `set(PARAM_RULES) == set(CHECK_RENDERERS)` trở lại dấu bằng.
- [ ] Kho spec: chỉ thêm file; worker corpus check qua.
- [ ] Không thông báo nào chứa giá trị đánh dấu của fixture: có test và có kiểm trên output chạy thật.
- [ ] Mọi lệnh ở bước 11 qua; `hgraph check --changed` thoát 0.

## Rủi ro & tín hiệu nhận biết hỏng

- `pre_goto` làm đổi spec của loại cũ: tín hiệu là diff ở file corpus cũ. Không chấp nhận.
- `request_ok` báo lỗi giả vì request quảng cáo hay theo dõi của bên thứ ba bị chặn: request bị huỷ bởi bộ chặn không tính; chỉ tính response có trạng thái.
- `link_ok` trên production là một lần GET thật tới trang đích: chỉ đọc, nằm trong phạm vi các kiểm tra hiện có (đều tải trang); ghi rõ trong ADR ở phase 10.
- Thời gian: `link_ok` và `api_text_match` cộng thêm lượt tải; trọng số sai làm lô spec vượt trần 65 giây của một run. Tín hiệu: run chạy checklist kết thúc không có kết quả.
