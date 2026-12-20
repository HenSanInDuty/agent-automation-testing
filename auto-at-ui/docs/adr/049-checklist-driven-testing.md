# ADR 049: Kiểm thử theo checklist tải lên (check xác định, resolve chỉ đọc, người duyệt)

> Ghi chú (ADR-053): Temporal đã bị thay bằng hàng đợi Postgres; `temporal-worker` dưới đây nay là `job-worker`, `temporal.py` nay là `run_dispatch.py`.

Status: accepted (user chốt 2026-11-29; các quyết định mục 1 và 2 ghi theo plan `plan/20261129-0856-checklist-upload`);
offline xanh ở phase 5; chạy trên stack và mongchiton.vn chờ phase 5 lượt sau và phase 12

## Bối cảnh

Người dùng tải một file checklist QA (xlsx hoặc csv) lên một project. Mỗi dòng kiểm cần một kết quả theo viewport
desktop 1280x720 và mobile 390x844. Model chỉ phân loại dòng vào `check` (spec Playwright xác định), `agent` (task cho
`agent_loop`) hoặc `manual`; người duyệt xem, sửa, duyệt; sau duyệt hệ thống chạy và hiện kết quả. Ba ràng buộc có
sẵn không được vỡ: kết quả thực thi chỉ do runner xác định (ADR-001, ADR-002), model không tự đổi suite hay verdict
mà không qua duyệt, và selector không do model viết (ADR-047 Q2).

Hai chỗ plan phải nới hoặc nói rõ, nên có ADR này.

## Quyết định

### 1. Nới ADR-047 Q2 chỉ cho lớp `check` của checklist, kèm rào chắn

ADR-047 Q2 chỉ cho renderer dùng locator đã `verified` của worker. Checklist không có phiên Vision nào để lấy locator
đó: người viết checklist chỉ mô tả phần tử ("nút tải trên App Store", "logo"). Với lớp `check` (và chỉ lớp này), model
được **đề xuất mô tả** phần tử qua `RowPlan.target` (`role` + `name`, `text`, `alt`, `label`, `literal_id`). Model không
viết CSS, XPath hay mã. Renderer (`application/checklist_renderer.py`, không gọi model) dựng locator từ mô tả đó:
`getByRole(..., {name, exact: true})`, `getByText(..., {exact: true})`, `getByAltText`, `getByLabel`, hoặc
`locator('[id="..."]')` cho `literal_id` (chỉ nhận id xuất hiện nguyên văn trong dòng nguồn, kiểm ở `harden`).

Rào chắn, đều là điều kiện để nới này hợp lệ:

- **Run resolve trước khi duyệt.** Mỗi mô tả được chạy chỉ đọc trước (`test_cases.specification.purpose =
  "checklist_resolve"`): spec không có assertion chấm điểm, không ghi `checklist_results`, và cho người duyệt thấy số
  phần tử khớp, tag, tên, đoạn HTML. Run chấm điểm là loại khác (`purpose = "checklist_score"`, phase 6).
- **Người duyệt khác người lập kế hoạch**, có `DECIDE_PROPOSAL` (ADR-047 Q7): khác người tải lên, người tạo checklist,
  người yêu cầu phân tích và mọi người đã sửa dòng (phase 6).
- **Không thấy phần tử hoặc khớp nhiều hơn một là `error`, không phải `pass` hay `fail`.** Mô tả sai không bao giờ
  thành một phán quyết về trang. Ngoại lệ duy nhất: `attribute_literal` theo `literal_id` mà id không có trên trang là
  `fail` thật (id đúng là thứ cần kiểm).
- **Spec chỉ gồm mẫu cố định cộng giá trị từ trường có kiểu của `RowPlan`** (`target.*`, `params.*`), mỗi giá trị qua
  hàm `literal`, tối đa 200 ký tự, và từ bị cấm được thoát ký tự đầu thành `\uXXXX` (xem "Thoát từ cấm"). Tên test
  là `r{row_no}@{viewport}`. Không `route.continue` (bỏ qua origin guard), `test.skip`/`fixme`/`fail`/`only`, và không
  loại check nào dùng `click`, `fill`, `press`; link ngoài chỉ kiểm `href` và `target="_blank"`, không bấm.
- Verdict chỉ từ run xác định đã duyệt; model chỉ đề xuất. Plan đã duyệt (JSON `RowPlan`, `plan_hash`,
  `prompt_version`, model, SHA git) được lưu để chạy lại không cần gọi model.

### 2. Consent phân tích: dùng lại đồng ý DOM của Vision, cộng xác nhận từng lần (user chốt 2026-11-29)

Gửi chữ của checklist tới `claude_cli` dùng lại **đồng ý chuyển DOM của Vision**
(`VisionPolicy.codex.dom_transfer_accepted` và `dom_transfer_provider == "claude_cli"`,
`agents/shared/runtime.py:37-78`) cộng `accept_text_transfer: true` trong từng request, có audit. Không đổi contract.

Đây là **nới nghĩa** của consent DOM: trước đây nó cho phép chuyển DOM của một trang đã quét sang provider; từ nay nó
cũng cho phép chuyển năm cột chữ của một checklist (trang, khu vực, item, nội dung, nhãn) sang cùng provider. Lý do chọn
nới thay vì thêm khoá consent mới: cùng provider, cùng bridge, cùng loại dữ liệu (chữ của trang đích, không phải bí mật
của người dùng), và khoá mới đòi đổi `VisionPolicy` (contract chung). Bù lại, xác nhận từng request là bắt buộc, mỗi
điều kiện thiếu có mã 4xx riêng và không ghi job, và payload gửi đi bị giới hạn: không có cột ghi chú, giá trị cột kết
quả, tên file, URL đích. Điều kiện engine (cập nhật 2026-11-29, phase 3): **bỏ `bridge_engine_not_claude`**.
`control-plane` và `temporal-worker` giữ `CODEX_BRIDGE_ENGINE=codex` (không tắt sinh nháp Codex); việc có Claude hay
không được kiểm bằng readiness của bridge (`provider == "claude_cli"` và đang sẵn sàng, mã `bridge_offline`).

Luật `confidence` dưới `checklist_min_confidence` (0,6) thành `manual` **chỉ áp cho output của model** (user chốt
2026-11-29, phase 3). Dòng do người sửa (`PUT /rows`) không bị luật này và được nâng `manual` lên `check`/`agent`,
nhưng vẫn qua mọi hậu kiểm khác (từ khoá đổi dữ liệu, whitelist `params`, `literal_id`, target; vi phạm là 422). Cổng
thật cho dòng người sửa là người duyệt khác người sửa.

### 3. Run của checklist bỏ qua triage và báo cáo model

Run có `test_cases.specification.purpose` là `checklist_resolve` hoặc `checklist_score` không tạo
`RequestFailureTriage` và `RequestRunReport` (làm ở phase 5, theo quyết định user 2026-11-29). Lý do:
triage và báo cáo gửi bằng chứng của run (gồm đoạn HTML và chữ của trang) tới model, khác với consent ở mục 2 vốn chỉ
cho chữ của checklist; checklist đã có người duyệt đọc kết quả, và hàng trăm run nhỏ sẽ tốn model vô ích.

Cách làm: hằng `CHECKLIST_RESOLVE_PURPOSE`, `CHECKLIST_SCORE_PURPOSE` và tập `MODEL_FREE_PURPOSES` nằm ở
`application/runs.py`. `RequestFailureTriage` và `RequestRunReport` nhận thêm tham số tuỳ chọn `test_cases` (cuối danh
sách, mặc định `None` là hành vi cũ). Khi có, use case tra test case theo `(tenant_id, test_case_id)` qua Protocol
`TestCaseLookup`; nếu `specification["purpose"]` thuộc `MODEL_FREE_PURPOSES` thì return sớm, không outbox, không audit,
không activity. Hai caller production `infrastructure/workflows/temporal.py` và `api/v1/routes/runs.py` truyền
`SqlAlchemyCatalogRepository(session)`. Test: `tests/test_run_use_cases.py::test_checklist_runs_never_queue_triage_or_report`.

### 4. Verdict chỉ từ run xác định

Kết quả của mỗi dòng × viewport là một trong `pass`, `fail`, `error`, `na`, `manual`, `not_run`.
`pass` chỉ khi test `r{row_no}@{viewport}` có trạng thái `passed`, không flaky, đúng một bản ghi, thuộc run đã kết
thúc không `errored`, và mang annotation `AUTOAT_ASSERTED` (đẩy ngay sau assertion chấm điểm). Lô thiếu `tests`, thiếu
hoặc trùng một test, `skipped`, `interrupted`, run `errored` hoặc quá hạn: `error`. Lỗi assertion mang tiền tố
`AUTOAT_ASSERT`; không thấy hoặc khớp nhiều phần tử ném `AUTOAT_TARGET_UNRESOLVED`. Dòng `agent` luôn là
`agent_advisory`, không cộng vào số đạt. Lớp `manual` và loại check chưa có renderer (`carousel_autoplay`,
`network_state` cho tới phase 10) không bao giờ ra `pass` hay `fail`.

## Chi tiết dựng spec (phase 5)

- **Thoát từ cấm.** `validate_playwright_test_source` chặn theo từ cả trong chuỗi (`net`, `fetch`, `process`,
  `Worker`...). `value_literal` dùng `literal` (JSON, `ensure_ascii`), đổi mọi escape hai ký tự (`\n`, `\"`, `\\`) sang
  `\uXXXX` (để `\net` không bị đọc thành từ `net`), rồi đổi ký tự đầu của mọi từ ASCII nằm trong danh sách bị cấm
  (cộng `import`/`export`) thành `\uXXXX`. Giá trị JS đọc lại giống gốc (test Python so với `json.loads`; test trên
  Chromium thật cho chuỗi có `net`, `fetch`, `process`, `Worker`, nháy kép, gạch chéo ngược, tiếng Việt và URL
  `https://tpl-vn.atlassian.net/x` vẫn khớp đúng phần tử). Dòng nào vẫn không qua kiểm thì nhận `source_rejected`,
  không làm hỏng cả lô.
- **Resolve ghi kết quả bằng annotation, không bằng `testInfo.attach`.** Worker chỉ giữ attachment có `path`
  (`parseJsonReport` bỏ attachment `body`), và `attach(name, {path})` làm cả run `errored` (F1 của phase 2). Annotation
  `AUTOAT_RESOLVE` (`description` là JSON `{count, tag, name, html_excerpt}`) đi qua `runner_metadata.tests[].annotations`
  mà không đổi worker. Spec resolve **không ném** khi `count` khác 1: nó đo, không phán quyết, và ném sẽ bỏ qua
  annotation (đẩy sau lệnh đếm) làm mất count. Test fail chỉ làm run `failed`; run resolve không sinh triage hay báo
  cáo (mục 3).
- **Chia lô** theo khu vực, rồi theo trọng số thời gian ước tính của từng loại check, sao cho trường hợp xấu nhất của
  một run (số test × `test.setTimeout`) dưới 60 giây; trần worker là 65 giây và mất cả kết quả khi bị kill. Mỗi
  (lô, viewport) là một spec và một run; id test case `checklist-{checklist_id}-resolve-{plan_hash[:8]}-{lô}-{viewport}`;
  khoá idempotency `checklist-resolve:{checklist_id}:{plan_hash}:{lô}:{viewport}`, nên cùng một plan không tạo run trùng
  và sửa dòng (đổi `plan_hash`) tạo bộ run mới.
- **hover × mobile là `na`**: không sinh test (`cursor_on_hover`, `style_on_hover`).
- **Kho spec mẫu** `packages/contracts/fixtures/checklist-specs/` do renderer xuất, mỗi `check_kind` × viewport × (resolve,
  chấm điểm) cộng các ca thoát ký tự; test Python so kho với đầu ra hiện tại (cập nhật bằng cờ, không sửa tay) và spec
  worker chạy `assertAllowedGeneratedSource` trên từng file.

## Hệ quả

- Một lớp spec sinh tự động mới được chạy ở production sau khi người duyệt xem phần tử đã khớp; tin cậy dựa vào resolve
  và mắt người, không vào model. Rủi ro còn lại: mô tả khớp nhầm một phần tử khác (ví dụ "logo" khớp ảnh khác); phase 12
  đo tỉ lệ này bằng kiểm tay.
- Nghĩa consent DOM rộng hơn; đổi nghĩa này thêm lần nữa (ví dụ gửi cột ghi chú) phải sửa ADR.
- Run của checklist không sinh triage và báo cáo model (mục 3, làm ở phase 5). Phase 6 dùng `CHECKLIST_SCORE_PURPOSE`
  từ `application.runs` cho run chấm điểm, không thêm điều kiện riêng.
- Thêm loại check mới (phase 10) là thêm một dòng vào `CHECK_RENDERERS` và mẫu vào kho; phải cập nhật kho bằng cờ.

## Không làm

So với Figma; docx, pdf, markdown; biến gợi ý của agent thành verdict; model tự sửa test; tự duyệt; nâng trần thời gian
của worker; triage và báo cáo bằng model cho run của checklist.

## Bổ sung 2026-12-02: một người được tự duyệt kế hoạch của mình (D16)

Chủ sản phẩm quyết định: một người có thể duyệt chính kế hoạch mình tạo. Luật "người duyệt khác mọi tác giả"
(người tải lên, người tạo, người yêu cầu phân tích, người sửa dòng; lỗi 409 `reviewer_is_author`) thành một
cài đặt triển khai, **tắt theo mặc định**: `checklist_require_second_approver` (env `CHECKLIST_REQUIRE_SECOND_APPROVER`).

- `false` (mặc định): ai có vai trò được duyệt đều duyệt được, kể cả tác giả; quyết định ghi như mọi lần duyệt
  (`decided_by` là người thao tác). `true`: luật cũ, lỗi cũ.
- Server báo chế độ cho màn hình: `viewer.second_person_required` và `second_person_required` ở cấp ngoài của
  `GET /api/v1/checklists`. `is_author` và `can_decide` giữ nghĩa cũ. Màn hình không nhận trường này coi như cần người thứ hai.
- Không đổi: duyệt vẫn là hành động có chủ ý của người có vai trò được duyệt, cho một `plan_hash`; replay và
  kiểm `plan_hash` giữ nguyên; xác nhận từng lần trước khi gửi văn bản cho Claude; run tìm phần tử không tự chạy khi
  mở trang hay sau khi lưu; gợi ý của AI không bao giờ là một lần đạt.

## Bổ sung 2026-12-02: luật 2 cho tác vụ của agent (D17)

Luật cũ từ chối mọi tác vụ agent **chứa** một từ như "tải", "đăng ký", "nạp", "download", "register". Trên checklist thật của chủ sản phẩm, luật này chuyển 18 dòng chỉ-xem sang "Cần kiểm tay" vì nút chính của trang tên là "Tải game", "Đăng Ký", "Nạp Thẻ". Luật 2 nhìn vào việc tác vụ **yêu cầu**, không nhìn tên:

- `password=` luôn bị từ chối, kể cả trong dấu ngoặc kép.
- Chữ trong cặp ngoặc kép (`"…"`, `“…”`, `«…»`) là tên điều khiển, bị bỏ qua khi tìm từ khoá. Dấu mở không có dấu đóng thì không bỏ gì.
- Không có từ khoá thì chấp nhận. Có từ khoá vẫn chấp nhận khi tác vụ bắt đầu bằng động từ xem (check, look, read, count, hover, scroll, kiểm tra, xem, đọc…), không có động từ bấm/gõ (click, press, type, fill, bấm, nhập, chọn…) và không từ khoá nào đứng ở chỗ ra lệnh (đầu câu, sau `. ; , :` hoặc sau từ dẫn như "to", "and", "hãy"). Ngược lại bị từ chối, báo từ khoá đầu tiên theo thứ tự danh sách.
- Danh sách thêm `send`, `log in`, `sign in`, `sign up`, `check out`, `checkout`.
- Cài đặt: `agent_task_refusal` trong `packages/contracts/src/auto_at/contracts/checklist_analysis.py`; `plan_problem` trả `agent_task_mutating` đúng khi hàm này từ chối. Quy tắc, danh sách và 114 ví dụ (54 ban đầu + 60 sau red team) nằm trong `packages/contracts/fixtures/checklist-agent-task-rule.json`, dùng chung cho test của server và màn hình.
- Prompt phân tích thành `checklist-analysis-v2`: tác vụ bắt đầu bằng động từ xem, tên điều khiển đặt trong ngoặc kép.

Các lớp phía sau **không đổi** và vẫn là hàng rào thật trên site đang chạy: người duyệt kế hoạch; ngưỡng tin cậy (`checklist_min_confidence`); executor của agent (`domain/vision_agent_safety.py`: từ chối nút submit/reset, tên bị chặn, văn bản gõ không an toàn, tải file, origin khác); gợi ý của AI không bao giờ là một lần đạt.

Chưa kiểm chứng: prompt v2 chưa chạy với model thật, nên chưa biết Claude có tuân thủ cách viết mới hay không; luật 2 là bộ lọc từ khoá nên một tác vụ diễn đạt khéo vẫn có thể lọt, và khi đó chỉ còn người duyệt và executor chặn. Agent không có hành động hover, nên tác vụ hover an toàn nhưng agent không làm được thật. Kế hoạch đã phân tích trước đây giữ nguyên, chỉ lần phân tích sau dùng luật và prompt mới.

Sửa luật 2 sau đợt red team (2026-12-02, vẫn D17): (1) hai phía dùng cùng một cách chuẩn hoá: NFKC, bỏ ký tự định dạng (Cf: zero-width, soft hyphen, BOM), mọi khoảng trắng thành dấu cách, `lower()`/`toLowerCase()`, vị trí tính theo code point; trước đây `strip()` của Python và `trim()` của JS lệch nhau ở U+0085, U+001C–U+001F, U+FEFF và chữ ngoài BMP. (2) Từ dẫn thêm các từ nối (also, finally, now, after, before, by, when, if, you, khi, bằng cách...), và từ tương tác thêm các từ nghĩa "chạy tính năng" (with, works, flow, chức năng, với...). (3) Một đoạn trong ngoặc kép chỉ là tên khi dài tối đa 40 ký tự và 5 từ, không đứng đầu câu, không đứng sau một từ dẫn (trừ and/or/và, nối danh sách tên) và không đứng ngay sau động từ bấm/gõ; ngược lại các từ trong đoạn đó vẫn được xét. Phần còn lại của lọc vẫn là bộ lọc từ khoá: `Check "x" and "delete" the first row` vẫn lọt (và/or nối danh sách tên), khi đó chỉ còn người duyệt và executor chặn. Ví dụ nay là 114.
