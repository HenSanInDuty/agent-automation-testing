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
- Prompt phân tích thành `checklist-analysis-v2` (D17; v3 ở D18): tác vụ bắt đầu bằng động từ xem, tên điều khiển đặt trong ngoặc kép.

Các lớp phía sau **không đổi** và vẫn là hàng rào thật trên site đang chạy: người duyệt kế hoạch; ngưỡng tin cậy (`checklist_min_confidence`); executor của agent (`domain/vision_agent_safety.py`: từ chối nút submit/reset, tên bị chặn, văn bản gõ không an toàn, tải file, origin khác); gợi ý của AI không bao giờ là một lần đạt.

Chưa kiểm chứng: prompt v2 chưa chạy với model thật, nên chưa biết Claude có tuân thủ cách viết mới hay không; luật 2 là bộ lọc từ khoá nên một tác vụ diễn đạt khéo vẫn có thể lọt, và khi đó chỉ còn người duyệt và executor chặn. Agent không có hành động hover, nên tác vụ hover an toàn nhưng agent không làm được thật. Kế hoạch đã phân tích trước đây giữ nguyên, chỉ lần phân tích sau dùng luật và prompt mới.

Sửa luật 2 sau đợt red team (2026-12-02, vẫn D17): (1) hai phía dùng cùng một cách chuẩn hoá: NFKC, bỏ ký tự định dạng (Cf: zero-width, soft hyphen, BOM), mọi khoảng trắng thành dấu cách, `lower()`/`toLowerCase()`, vị trí tính theo code point; trước đây `strip()` của Python và `trim()` của JS lệch nhau ở U+0085, U+001C–U+001F, U+FEFF và chữ ngoài BMP. (2) Từ dẫn thêm các từ nối (also, finally, now, after, before, by, when, if, you, khi, bằng cách...), và từ tương tác thêm các từ nghĩa "chạy tính năng" (with, works, flow, chức năng, với...). (3) Một đoạn trong ngoặc kép chỉ là tên khi dài tối đa 40 ký tự và 5 từ, không đứng đầu câu, không đứng sau một từ dẫn (trừ and/or/và, nối danh sách tên) và không đứng ngay sau động từ bấm/gõ; ngược lại các từ trong đoạn đó vẫn được xét. Phần còn lại của lọc vẫn là bộ lọc từ khoá: `Check "x" and "delete" the first row` vẫn lọt (và/or nối danh sách tên), khi đó chỉ còn người duyệt và executor chặn. Ví dụ nay là 114.

## Bổ sung 2026-12-22: lập kế hoạch lại, prompt v3, ngưỡng tin cậy 0,3 (D18)

Bối cảnh (đo trên database ngày 2026-12-22, checklist `437f7a10`, 201 dòng, mongchiton.vn): 154 dòng "làm tay", 33 dòng agent, 14 dòng kiểm tra tự động. Lý do làm tay: `design_comparison` 59, `other` 35, `low_confidence` 34 (model có đề xuất, độ tin cậy 0,4–0,55, bị hạ vì ngưỡng 0,6 và đề xuất bị xoá), `agent_task_mutating` 18 (bộ lọc cũ trước D17), `not_observable` + `needs_account` 8. Ba nguyên nhân gốc: prompt v2 dặn "Prefer manual over a guess" nên model chỉ dùng 3 trong 10 loại kiểm tra; ngưỡng 0,6 xoá đề xuất trong khi màn hình đã có nhãn "Claude was not sure"; checklist đã có kế hoạch không lập lại được (`_TRANSITIONS` chỉ có `parsed → analyzing`).

Quyết định:

- **Lập kế hoạch lại.** `POST /api/v1/checklists/{id}/analysis` khi checklist ở `analyzed`, `resolved`, `approved`, `done` thì lập lại: thêm bốn cạnh `→ analyzing`. `running` trả 409 `checklist_running`; `analyzing` giữ hành vi cũ (409 `invalid_transition`). Chỉ các dòng có `plan_source != "human"` được gửi cho model; dòng người đã sửa giữ nguyên kế hoạch, nguồn và người sửa. Không còn dòng nào để gửi thì 409 `nothing_to_replan`, không đổi trạng thái. Mỗi batch ghi `"replan": true` trong `analysis.output`; audit có hậu tố `:replan`. Consent và ô xác nhận chuyển chữ y như lần đầu.
- **Hash và trạng thái.** Lập lại thành công đưa checklist về `analyzed` với `plan_hash` mới (cùng ngữ nghĩa với `edit_rows`), nên bước tìm phần tử và duyệt phải làm lại bằng cơ chế hash sẵn có. `checklist_results` không bị xoá. `failure_reason` của checklist được xoá khi lần lập lại sau thành công.
- **Lập lại thất bại giữa chừng** (bridge không dùng được): không xoá kế hoạch nào. Dòng đã có kết quả mới giữ kết quả mới, dòng chưa xử lý giữ kế hoạch cũ; checklist về `analyzed` với `plan_hash` tính lại và `failure_reason` là mã lỗi. Lần phân tích đầu giữ hành vi cũ (xoá kế hoạch của model, về `parsed`). Batch bị huỷ ghi `aborted: true` trong output để `GET /analysis` phân biệt với batch model trả lời hỏng.
- **`GET /analysis`** trả thêm `replan: bool` (lần yêu cầu mới nhất là lập lại), và `state = "failed"` khi lần yêu cầu mới nhất bị huỷ giữa chừng, kể cả khi checklist đang ở `analyzed`. Batch `failed` vì model trả lời hỏng vẫn không làm `state` tổng thành `failed`: ở lần phân tích đầu các dòng của batch thành `manual`/`analysis_failed`; ở lần LẬP LẠI các dòng giữ kế hoạch cũ, batch ghi `failed` kèm lý do (xem `batches[]`) và `state` tổng vẫn là `completed`. Một event của lần yêu cầu cũ tới muộn (khi checklist đã có lần yêu cầu mới hơn) bị huỷ (`superseded_request`) và không ghi gì; batch lập lại cũng không bao giờ ghi lên dòng đã là `human`.
- **Prompt `checklist-analysis-v3`.** Nói cho model biết kết quả được dùng thế nào (người duyệt từng dòng, bước tìm phần tử cho thấy phần tử khớp, dòng `manual` phải kiểm tay mỗi bản phát hành) nên đề xuất kiểm tra khi có loại phù hợp và dùng `confidence` để nói mức chắc. Mô tả từng loại kiểm tra, có hướng dẫn chọn (hover, tab mới, "có hiển thị", id trong source, tự chuyển), so thiết kế và dòng hai câu hỏi là `manual`. `style_on_hover` để params rỗng. `SYSTEM_PROMPT` không đổi.
- **Ngưỡng.** `checklist_min_confidence` mặc định 0,3 (trước 0,6). Đề xuất từ 0,3 tới dưới 0,6 giữ nguyên loại; màn hình vẫn gắn nhãn "Claude was not sure" cho dòng dưới 0,6 (`lowConfidence`, không đổi). Dưới 0,3 vẫn hạ thành `manual`/`low_confidence`.

Hệ quả: nhiều dòng hơn thành check hoặc agent, với độ tin cậy thấp hơn; người duyệt và bước tìm phần tử là hàng rào, như D17. Kế hoạch đã lưu không tự đổi, chỉ lần lập lại mới dùng prompt v3 và ngưỡng mới. Không đổi schema, không có migration. Agent vẫn chỉ là tham khảo, không bao giờ là một lần đạt.

Chưa làm: model chưa thấy trang thật (DOM của trang đích) khi phân loại. Đây là đòn bẩy lớn nhất còn lại nhưng đụng tới việc đọc trang production và gửi nội dung cho Claude, cần user đồng ý riêng.

Đo thật ngày 2026-12-22 trên checklist `437f7a10` (ba lần lập lại qua Claude bridge, chỉ gửi chữ của dòng, không mở trang đích):

| | làm tay | check | agent | ghi chú |
|---|---|---|---|---|
| Trước (prompt v1, ngưỡng 0,6) | 154 | 14 | 33 | 3 loại check được dùng |
| Lần 1 (v3 bản đầu) | 144 | 42 | 15 | 7 đề xuất bị hạ `target_missing` |
| Lần 2 (thêm "đi theo link là đọc", "check cần target có tên") | 133 | 32 | 36 | 17 đề xuất bị hạ `target_missing` |
| Lần 3 (thêm quy tắc tên không kèm vai trò) | 118 | 47 | 36 | 0 `target_missing`, 6 loại check được dùng |

Hai điều rút ra từ số đo, đã đưa vào code:

- **Tên không kèm vai trò.** Model hay đặt `target.name` mà bỏ `role`; `TargetRef.is_empty()` coi đó là trống nên cả đề xuất bị hạ thành `manual`/`target_missing`. `TargetRef` giờ đọc một `name` không có `role` là `text` (tìm theo chữ hiển thị, khớp chính xác). Một `role` đứng riêng vẫn là trống.
- **Prompt v3 được chỉnh hai câu sau lần 1** (cùng phiên bản, chưa phát hành bản đầu): đi theo link, tab, logo hay mục menu để xem nó dẫn tới đâu là đọc, agent được làm; mọi check trừ ba loại cấp trang cần target có tên, chữ, alt hoặc label.

118 dòng còn làm tay gồm: `design_comparison` 52 (không có bản thiết kế để so), `not_observable` 18 (dòng hỏi "đúng link không" mà không ghi link, hoặc trạng thái API mà không ghi địa chỉ request), `needs_account` 3, `other` 45. Trong 45 dòng `other`: 14 dòng hỏi hover trên cả một nhóm phần tử (một check chỉ phủ một phần tử, agent không hover được), 9 dòng không có câu hỏi (tiêu đề, dòng trống, dòng giữ chỗ), 6 dòng so cả một thẻ HTML, 16 dòng lẻ (zoom, vuốt, tìm kiếm, phân trang). Hướng tiếp theo, chưa làm: check trên nhiều phần tử trong một dòng; lý do riêng cho dòng không có câu hỏi để không tính là việc làm tay; nguồn thiết kế cho `design_comparison`; cho model thấy trang thật.

Số đo phụ thuộc model: ba lần chạy cho ba kết quả khác nhau trên cùng dữ liệu, nên con số trên là một lần đo, không phải mức bảo đảm.

## Bổ sung 2026-12-23: một dòng kiểm tra nhiều phần tử, và dòng không có gì để kiểm (D19)

Bối cảnh: sau D18, trong 45 dòng `other` của checklist `437f7a10` có 14 dòng hỏi cùng một câu cho cả một nhóm phần tử ("Khi hover vào item thì con trỏ chuột có dạng bàn tay không?" của nhóm "Nhóm button tải game") và 9 dòng không hỏi gì (tiêu đề, dòng trống, "các yêu cầu khác thêm vào đây"). Dòng nhóm không tự động được vì một check chỉ phủ một phần tử và agent không hover được; dòng không hỏi gì bị đếm oan là việc phải làm tay.

Quyết định:

- **`RowPlan.targets`.** Một dòng `check` giữ `target` (một phần tử) hoặc `targets` (2 tới 8 phần tử, `MAX_TARGETS`), không bao giờ cả hai. Chỉ bốn loại hỏi mỗi phần tử cùng một câu, cùng params, mới nhận `targets` (`MULTI_TARGET_KINDS`): `viewport_visible`, `link_target_blank`, `cursor_on_hover`, `style_on_hover`. Dòng đạt khi mọi phần tử đạt. Chuẩn hoá khi đọc: `target` đứng cạnh `targets` thì nhập vào danh sách, phần tử lặp bị bỏ, danh sách còn một phần tử thành `target`. `plan_problem` hạ thành `manual` khi `targets` đi với loại khác (`params_not_allowed`), khi một phần tử trống (`target_missing`) hoặc khi một `literal_id` không có trong chữ của dòng.
- **Một test cho cả dòng.** Dòng nhiều phần tử vẫn là một test `r<row>@<viewport>`: tải trang một lần rồi hỏi lần lượt từng phần tử (trên mongchiton.vn mỗi test tốn khoảng 7 giây dù không làm gì, nên mỗi phần tử một test sẽ chậm gấp nhiều lần). Mỗi phần tử sau phần tử đầu cộng 2,5 giây vào timeout của test (`PER_TARGET_TIMEOUT_MS`), và test chiếm số chỗ trong batch tương ứng với timeout đó (`_places`), nên trường hợp xấu nhất của một batch vẫn dưới 44 giây như trước.
- **Tìm phần tử.** Spec `resolve` ghi `parts`: mỗi phần tử một bản ghi `{count, tag, name, html_excerpt}` theo thứ tự trong kế hoạch. Số `count` của dòng được tính lại ở server từ `parts` (phần tử đầu tiên không khớp đúng một, nếu có), nên luật "dòng đã tìm được khi `count == 1`" và cổng duyệt không đổi.
- **Chấm.** Spec `score` đòi mọi phần tử khớp đúng một (không thì `AUTOAT_TARGET_UNRESOLVED`, tức `error`), hỏi hết các phần tử rồi mới kết luận, và khi hỏng thì nêu tên các phần tử hỏng: `AUTOAT_ASSERT 2 of 3 elements failed: Same tab, App Store. ...`.
- **`no_question`.** Lý do `manual` mới cho dòng không có gì để kiểm. Ô kết quả của dòng này là `na` với mã `no_question` (xuất file ghi "Không áp dụng"), không còn là `manual`/"Cần kiểm tay"; màn hình không tính nó vào số dòng làm tay.
- **Prompt `checklist-analysis-v4`.** Khi một dòng hỏi cả nhóm và các thành viên có tên, trong chính dòng đó hoặc ở cột label/item của dòng khác cùng trang, khu vực và item trong cùng batch, model đưa `targets`. Không dòng nào nêu tên thì vẫn là agent hoặc `manual` như v3. Dòng không có gì để kiểm thì `manual`/`no_question`; dòng có hỏi, dù mơ hồ, thì không.

Hệ quả: không đổi schema database, không có migration (kế hoạch là JSON). Kế hoạch đã lưu không có khoá `targets` vẫn đọc được và `plan_hash` của nó không đổi. Tên lấy từ dòng khác là suy đoán của model, nên các dòng này có độ tin cậy 0,5 tới 0,7 và bước tìm phần tử cho thấy từng tên khớp gì trước khi duyệt.

Đo thật ngày 2026-12-23 trên checklist `437f7a10` (một lần lập lại qua Claude bridge với prompt v4, chỉ gửi chữ của dòng, không mở trang đích):

| | phải làm tay | không có gì để kiểm | check | agent |
|---|---|---|---|---|
| Sau D18 (prompt v3, lần 3) | 109 | 9 (khi đó tính là làm tay) | 47 | 36 |
| Prompt v4 | 104 | 11 | 61 | 25 |

15 dòng dùng `targets` (2 tới 4 phần tử mỗi dòng): 10 dòng hover trước đây là `manual`/`other`, 4 dòng "có đủ ... không" trước đây là agent, 1 dòng trước đây là check một phần tử. Tên lấy từ chính dòng ("Nhóm Button đến Facebook, cộng đồng, youtube") hoặc từ cột label của dòng cùng nhóm ("App Store", "Google Play", "APK", "Gỉa Lập"). 11 dòng `no_question` gồm 9 dòng đã đếm tay ở D18 và hai dòng mẫu câu bỏ lửng ("Khi loading ở khu vực header thì hiện........"). Cũng lần chạy này 6 dòng agent về tìm kiếm và phân trang thành `manual`/`other`: đó là dao động của model giữa hai lần chạy, không do thay đổi của D19. 30 dòng `other` còn lại: 6 dòng so cả một thẻ HTML, 5 dòng hover trên nhóm mà không dòng nào nêu tên thành viên, phần còn lại là tìm kiếm, phân trang, vuốt, SEO khi chia sẻ.

Giới hạn đã biết: hai phần tử trong `targets` có thể cùng khớp một node (ví dụ một tên tìm theo vai trò, một tên tìm theo chữ); khi đó dòng đạt dù thực tế chỉ kiểm một phần tử, và người duyệt chỉ thấy điều này ở bước tìm phần tử (hai dòng khớp giống nhau). Một dòng có câu hỏi mà model gắn nhầm `no_question` sẽ rời khỏi số làm tay; màn hình báo riêng số dòng này và bộ lọc lý do tìm được chúng.

Chưa làm: nhóm mà không dòng nào nêu tên thành viên (ví dụ "Nhóm tab List Thông tin"); muốn tự động được thì model phải thấy trang thật.

## Bổ sung 2026-12-23: đọc trang đích khi lập kế hoạch (D20)

Bối cảnh: sau D19 còn các dòng mà checklist không ghi tên phần tử ("Nhóm tab List Thông tin", "hover vào từng item"), và nhiều tên do model ghép từ chữ của dòng không khớp phần tử nào trên trang. Model chỉ thấy chữ của checklist nên không biết trang có gì. User đồng ý ngày 2026-12-23 cho hệ thống đọc trang đích khi lập kế hoạch và yêu cầu bật mặc định cho mọi trang đích ("đồng ý, đặt làm mặc định với các trang khác luôn").

Quyết định:

- **Một lần đọc, chỉ đọc.** Mỗi yêu cầu lập kế hoạch (`POST /checklists/{id}/analysis`, cả lần đầu lẫn lập lại) tạo thêm đúng một run Playwright (`purpose: checklist_page`, `application/checklist_page.py`): mở địa chỉ đích ở viewport desktop, chờ tải như một check, rồi ghi **dàn ý trợ năng** của trang (`ariaSnapshot`: vai trò và tên, ví dụ `- link "App Store"`, `- tab "Sự Kiện"`) vào một annotation `AUTOAT_PAGE`. Spec cố định, chỉ nhận địa chỉ đích; không click, không gõ, không hover, không assert. Yêu cầu lặp lại cùng `Idempotency-Key` không tạo run thứ hai; yêu cầu bị từ chối (thiếu consent, sai trạng thái) không tạo run nào.
- **Bật mặc định, tắt được ở ba chỗ.** `CHECKLIST_PAGE_GROUNDING` (mặc định `true`) tắt cho cả server; `read_page: false` trong request tắt cho một lần (hộp thoại lập kế hoạch có ô chọn, mặc định bật); địa chỉ đích không nằm trong origin được phép của project thì không đọc (cùng luật với bước tìm phần tử) và kế hoạch vẫn được lập từ chữ. Trạng thái trả về ở `page` (`off`/`pending`/`read`/`partial`/`missing`) và `page_reason`.
- **Trang không bao giờ làm hỏng việc lập kế hoạch.** Mỗi batch chờ run đọc trang tối đa `CHECKLIST_PAGE_WAIT_SECONDS` (mặc định 150 giây từ khi run đọc trang thành run quét hai khung, scan-first phase 4; trước đó 90; tính từ lúc tạo run). Không có dàn ý đúng hạn (run lỗi, trang không tải, hàng đợi dài) thì batch được lập từ chữ như v4 và ghi `page: missing`; run còn `queued` lúc đó bị huỷ để không mở trang vô ích về sau. Cũng vậy khi yêu cầu kết thúc mà chưa batch nào chờ trang (bridge hỏng, yêu cầu bị yêu cầu mới thay thế, mọi dòng đã do người sửa): run còn `queued` bị huỷ.
- **Dữ liệu gửi cho model.** Thêm vào payload của mỗi batch tối đa 30 000 byte dàn ý, cắt theo nguyên dòng (mỗi dòng tối đa 200 ký tự), qua cùng bộ lọc `redact_value` như các ô. Không có HTML, không có địa chỉ link, không có phần tử ẩn. Trong prompt nó là khối không tin cậy thứ hai (`<<<UNTRUSTED_PAGE_OUTLINE … UNTRUSTED_PAGE_OUTLINE>>>`); chữ của trang không đóng được khối. Consent: dùng lại đúng đồng ý chuyển DOM sang `claude_cli` của mục 2 (đây chính là nghĩa gốc của consent đó) cộng `accept_text_transfer: true` từng lần; hộp thoại nói rõ trang sẽ được mở và tên các phần tử sẽ được gửi.
- **Dữ liệu lưu lại.** Dàn ý (tối đa 30 000 ký tự) nằm trong `result` của run đọc trang, như `html_excerpt` của bước tìm phần tử. Audit, log và `output` của batch chỉ ghi `read`/`missing`, không ghi nội dung trang. Run `checklist_page` thuộc `MODEL_FREE_PURPOSES`: agent triage và agent báo cáo không bao giờ nhận nó; model duy nhất thấy dàn ý là model phân tích checklist.
- **Prompt `checklist-analysis-v5`.** Mục mới "The page outline": ghi target bằng vai trò và tên của đúng dòng trong dàn ý, chép nguyên văn; vai trò và tên xuất hiện nhiều lần thì không chỉ ra một phần tử; thành viên của một nhóm được lấy từ các dòng dàn ý đứng cùng nhau (tối đa 8, không đoán khi không rõ nhóm kết thúc ở đâu); dàn ý không đổi điều dòng hỏi và `params` vẫn chỉ lấy từ dòng; dòng nói về thứ dàn ý không có thì trả lời như khi không có dàn ý.

Không đổi: model vẫn chỉ đề xuất; `plan_problem`/`harden` chỉ hạ; người duyệt và bước tìm phần tử vẫn là cổng trước khi chạy; không đổi schema database (không migration); `plan_hash` không đổi cách tính.

Giới hạn đã biết: dàn ý là trang lúc vừa tải ở viewport desktop, nên thứ chỉ hiện sau khi click, sau khi cuộn tải thêm, hoặc chỉ có ở mobile thì model không thấy; trang dài bị cắt ở 30 000 byte (`cut: true`), phần cuối trang có thể thiếu. Nền tảng không kiểm chứng rằng tên trong target có trong dàn ý hay `params` có trong dòng (chỉ `literal_id` được kiểm); chữ trên trang là dữ liệu của bên thứ ba và có thể cố điều khiển model, hàng rào là khối không tin cậy, output có schema đóng, luật 2 cho `agent_task` (D17), và người duyệt. Mỗi lần lập kế hoạch là một lần tải trang đích thật.

Đo thật ngày 2026-12-23 trên checklist `437f7a10` (một lần lập lại với prompt v5, đọc trang bật; hệ thống mở mongchiton.vn đúng một lần, test đọc trang chạy 4,4 giây, cả 6 batch nhận được dàn ý, toàn bộ lần lập lại mất khoảng 2 phút 15 giây). Dàn ý của trang chỉ có 118 dòng, 4 909 byte, không bị cắt.

| | phải làm tay | không có gì để kiểm | check | agent |
|---|---|---|---|---|
| Prompt v4 (chỉ chữ) | 104 | 11 | 61 | 25 |
| Prompt v5 (có dàn ý trang) | 103 | 11 | 60 | 27 |

Số dòng theo loại gần như không đổi (11 dòng đổi loại, hai chiều, phần lớn là dao động giữa hai lần chạy). Cái thay đổi là **tên phần tử**. So các target với dàn ý vừa đọc (ước lượng ngoại tuyến, chưa chạy bước tìm phần tử):

| | target khớp đúng một dòng dàn ý | khớp hai dòng trở lên | không khớp dòng nào | dòng check mà mọi target khớp đúng một |
|---|---|---|---|---|
| Prompt v4 | 0 trên 95 | 26 | 69 | 0 trên 61 |
| Prompt v5 | 25 trên 96 | 55 | 16 | 13 trên 60 |

Với v4 model viết tên theo chữ của checklist ("App Store", "Logo", "Đăng Ký" dạng button) trong khi trang ghi "APPSTORE", "logo_app", link "ĐĂNG KÝ"; không target nào khớp đúng một phần tử. Với v5, 86 trên 96 target là vai trò và tên chép từ dàn ý. Hai điều còn chặn:

- **Tên trùng trên trang.** Trang có hai bản của hầu hết link chính ("NẠP THẺ", "ĐĂNG KÝ", "APPSTORE", "GOOGLE PLAY", "APK", "Facebook", "Youtube", "CHƠI NGAY"): một trong `main`, một ở thanh nổi ngoài `main`. `TargetRef` không có cách nói "cái nằm trong main", nên 35 dòng check có target khớp hai phần tử và sẽ không qua bước tìm phần tử. Model thấy điều này và hạ độ tin cậy: 39 trên 60 dòng check dưới 0,6 (v4: 13 trên 61), tức màn hình gắn nhãn "Claude was not sure" đúng chỗ.
- **Thứ trang không có lúc tải.** Khu tin tức đang hiện "Thông tin đang cập nhật", các nút chuyển slide không có tên; các dòng về tab tin tức, phân trang, slide vẫn là agent hoặc làm tay.

Chưa làm, đề xuất tiếp: cho `TargetRef` một phạm vi (`within`: vùng `main`, `navigation`, `contentinfo`...) để chọn một trong hai bản trùng tên; theo số trên, việc đó mở được 35 dòng check của checklist này.

## Bổ sung 2026-12-23: target nói mình nằm ở phần nào của trang (D21)

Lần đo của D20 cho thấy trang đích có hai phần tử trùng vai trò và tên (một trong `main`, một ở thanh nổi ngoài mọi landmark), và 35 dòng check của checklist `437f7a10` bị chặn vì thế: 17 dòng thuộc khu "Header" của checklist, 18 dòng thuộc khu "Sidebar". User đồng ý làm tiếp ("có, làm đi").

- **`TargetRef.within`**, tuỳ chọn, một trong sáu giá trị đóng: `banner`, `navigation`, `main`, `contentinfo`, `complementary` (năm landmark, đúng tên vai trò mà dàn ý trang ghi) và `outside` (phần tử không nằm trong landmark nào trong năm cái đó: thanh nổi, pop-up). Nó thu hẹp mọi cách tìm (vai trò và tên, text, alt, label, id); đứng một mình thì không tìm được gì và dòng vẫn là `target_missing`. Hai target trong `targets` chỉ khác nhau ở `within` là hai target.
- **Bộ sinh spec.** Có landmark: `page.getByRole(<landmark>).getBy…(…)`. `outside`: locator thường, thêm `.and(page.locator(<selector cố định>))`, selector đó là hằng số của nền tảng (`OUTSIDE_LANDMARKS`), không ghép từ chữ của checklist, và theo đúng luật của Playwright 1.50.1 về `<header>` và `<footer>` (nằm trong `article`, `aside`, `main`, `nav`, `section` thì không phải landmark), để `outside` khớp với dàn ý mà model đọc. Không có `within` thì locator y như trước; kế hoạch đã lưu không đổi và hash kế hoạch của chúng không đổi.
- **Prompt `checklist-analysis-v6`.** Vai trò và tên xuất hiện nhiều lần trong dàn ý: nói bản nào bằng `within`, chọn theo chữ của cột trang, khu vực, mục (các chữ đó lỏng: "Header" có thể là đầu `main`, "Sidebar" có thể là thanh nổi), kiểm rằng trong phần đã chọn nó chỉ xuất hiện một lần. Chỉ ghi `within` cho tên bị trùng và chỉ ghi phần mà dàn ý có. Hai bản cùng một phần, hoặc dòng không nói bản nào: giữ tên, bỏ `within`, hạ độ tin cậy. Schema của câu trả lời đổi nên ba service Python phải build lại cùng nhau.
- **Dashboard.** Bảng sửa dòng có ô chọn "Part of the page" cho từng phần tử (mặc định "Anywhere on the page"); câu "We will look for" đọc thêm phần đã chọn ("the link "APK" in the main content"); câu báo "N elements match" nhắc chọn phần của trang. Đổi cách tìm phần tử thì phần đã chọn được giữ.
- **Không đổi:** cổng duyệt, bước tìm phần tử (vẫn do người bấm, vẫn đòi đúng một phần tử khớp), luật chỉ hạ cấp của `harden`, dữ liệu gửi cho Claude.
- **Giới hạn đã biết.** Không phân biệt được hai bản trùng tên nằm trong cùng một phần; không có landmark có tên (`region "Tin tức"`), `form`, `search`; trang không dùng landmark thì `within` không giúp gì. Dàn ý được đọc ở khung desktop, nên một phần tử đổi chỗ trên mobile có thể khớp khác ở khung mobile; bước tìm phần tử sẽ cho thấy.
- **Đã kiểm trên Chromium thật** (Playwright 1.50.1) với một trang mẫu có link trùng tên ở `nav` trong `header`, trong `main`, trong thanh nổi và trong `footer`: mỗi giá trị `within` khớp đúng một phần tử; `header` nằm trong `section` hay `article` không bị tính là landmark; không có `within` thì khớp ba. Chưa kiểm trên trang đích thật: việc đó là bước tìm phần tử.

Đo thật ngày 2026-12-23 trên checklist `437f7a10` (một lần lập lại với prompt v6; trang được đọc một lần, 4,8 giây, dàn ý giống hệt lần đo của D20: 118 dòng, 4 909 byte). Vẫn là ước lượng ngoại tuyến bằng cách so target với dàn ý, chưa chạy bước tìm phần tử.

| | target khớp đúng một dòng dàn ý | khớp hai dòng trở lên | không khớp dòng nào | dòng check mà mọi target khớp đúng một | dòng check dưới 0,6 |
|---|---|---|---|---|---|
| Prompt v5 (D20) | 25 trên 96 | 55 | 16 | 13 trên 60 | 39 |
| Prompt v6 (D21) | 84 trên 89 | 0 | 5 | 49 trên 54 | 21 |

- Model ghi `within` cho 62 target: 30 target của khu "Header" nhận `main`, 28 target của khu "Sidebar" nhận `outside`, 4 target của khu "Footer" nhận `contentinfo`. Không còn target nào khớp hai phần tử.
- Năm target không khớp gì: "Xem Toàn Bộ" (hai dòng; khu tin tức đang hiện "Thông tin đang cập nhật"), link "TikTok" ở footer (hai dòng; footer của trang có FANPAGE, GROUP, YOUTUBE, không có TikTok, có thể là lỗi thật của trang hoặc checklist cũ), chữ "Hotline" (nằm giữa một đoạn chữ dài nên không khớp nguyên văn).
- Số dòng theo loại: làm tay 114 (trong đó 9 dòng không có gì để kiểm), check 54, agent 33; lần đo D20 là 114, 60, 27. Bảy dòng check thành làm tay trong lần chạy này, trong đó bốn dòng `carousel_autoplay` (128, 129, 137, 138); phần đổi của prompt v6 không nói gì về slide, nên nhiều khả năng đây là dao động giữa hai lần chạy như đã ghi ở D18, nhưng một lần đo thì không khẳng định được. Tám dòng làm tay thành agent.

## Bổ sung 2026-12-25: quét trang trước khi đọc checklist (D22)

Bối cảnh: sau D21 người dùng vẫn thấy khó xài ("vẫn khó xài quá", 2026-12-23): model chỉ thấy dàn ý chữ của trang, mọi dòng check vẫn phải qua bước tìm phần tử do người bấm, và các dòng về mạng không có gì để dựa vào. User đồng ý ngày 2026-12-23 với phạm vi: quét một lần lúc lập kế hoạch (tải lần đầu, không bấm), chỉ gửi Claude địa chỉ, trạng thái và tên trường JSON; checklist cũ chạy như trước.

- **Quét thay cho đọc trang.** Run `checklist_page` của D20 giờ chạy hai test (desktop 1280×720, mobile 390×844), mỗi test tải trang như một check rồi ghi **bản đồ trang** (phần tử và request) vào kết quả; không click, không rê chuột. Mỗi yêu cầu lập kế hoạch có `read_page: true` tạo đúng một run quét. Phần tử trong bản đồ có mã `e_<hex>`, loại, tên, vùng (landmark), hiện hay ẩn, duy nhất hay không theo từng khung, chọn được hay không, và ảnh cắt theo từng khung. Trần: 200 phần tử, 40 request, 60 tên trường mỗi request; bị cắt thì đặt cờ `truncated`. Ảnh cắt: tối đa 120 mỗi khung, vòng chụp tự dừng khi test chạy quá 18 giây (phần tử còn lại không có ảnh), `test.setTimeout` 26 giây; ảnh nằm trong kho artifact sẵn có và giữ 30 ngày. Chờ quét tối đa 150 giây (`CHECKLIST_PAGE_WAIT_SECONDS`).
- **Bản đồ lưu ở cột mới `checklists.page_map`** (JSONB, migration `add_checklist_page_map`, nullable; checklist cũ NULL). Route mới `GET /checklists/{id}/page-map` trả bản đồ cho dashboard: không có locator, không có giá trị JSON. Ảnh cắt đọc qua `GET /runs/{run_id}/artifacts/{artifact_id}` như mọi artifact.
- **Mã phần tử thành `TargetRef` ngay sau khi Claude trả lời, trước `harden`.** Prompt `checklist-analysis-v7` cho model danh sách phần tử và request (hai khối không tin cậy `UNTRUSTED_PAGE_ELEMENTS`, `UNTRUSTED_PAGE_REQUESTS`) và model gắn dòng vào mã (`TargetRef.element`). Nền tảng đổi mã thành chuỗi locator của chính bản đồ; mã không có trong bản đồ không bao giờ thành target: dòng bị hạ làm tay với lý do `target_missing`, không có trong spec nào và không đếm vào `unresolved_rows`. Kế hoạch lưu như trước nên `plan_hash` và `plan_snapshot` không đổi cách tính. Người sửa dòng mang mã lạ bị từ chối theo luật lưu hiện có.
- **Dòng đã gắn được coi là đã tìm.** Không có khái niệm mới: dùng đúng cổng duyệt `unresolved_rows`. Sau khi lập kế hoạch, nền tảng điền tài liệu resolve từ bản đồ cho dòng có target mà mọi mã có trong bản đồ và khớp đúng một ở mọi khung sẽ chạy (`count: 1` cùng tên, thẻ, ảnh cắt), dòng mức trang (kể cả `request_ok`; `count: 1` với tiêu đề trang ghi lúc quét), và dòng `network_state` có `url_pattern` khớp ít nhất một request đã ghi. Checklist có bản đồ mà `unresolved_rows` rỗng sau đó tự sang `resolved` với `resolved_plan_hash` bằng hash hiện tại. Còn một dòng tự tả tay, một dòng `network_state` không có request khớp, một phần tử không duy nhất ở một khung sẽ chạy hoặc một khung quét hỏng thì checklist ở `analyzed` và dòng đó đi qua bước tìm phần tử như trước. Checklist không có bản đồ không bao giờ tự sang `resolved`.
- **D3 vẫn đúng.** Không có run tìm phần tử nào tự chạy: lần quét là một run duy nhất do yêu cầu lập kế hoạch tạo (D20), chỉ đọc; việc điền kết quả tìm từ bản đồ là ghi dữ liệu của chính lần quét đó, không có run mới. Con số "khớp đúng một" đến từ lần quét ở viewport lúc quét, không phải ước lượng ngoại tuyến như D20 và D21. Quyết định coi dòng mức trang là đã tìm do phiên lập plan chốt sau khi leader soi, theo đúng mục tiêu user đã duyệt, và đã báo lại cho user.
- **Quét hỏng không làm hỏng việc lập kế hoạch.** Quét hỏng hoặc quá giờ: không có bản đồ cho khung nào và mọi dòng đi đường cũ (D20). Khi run quét đạt mà một khung tự ghi là không quét được (trang tải được nhưng không có gì để quét), dòng chạy ở cả hai khung đi đường cũ, dòng chỉ chạy ở khung còn lại vẫn gắn được. Run quét hỏng giữ trace và video trong kho như mọi run hỏng nhưng không bao giờ là nguồn cho bản đồ, ghi chú hay dữ liệu gửi Claude. Run quét đạt chỉ giữ ảnh cắt và bản trùng của chúng (không trace, video, ảnh toàn trang).
- **Dữ liệu gửi Claude.** Mã, loại, tên, vùng, trạng thái duy nhất của phần tử; địa chỉ (đường dẫn, không query), trạng thái và tên trường JSON của request. Giá trị JSON, query, cookie, thân phản hồi không rời worker và không có trong `page_map`, route `page-map`, ghi chú run, thông báo lỗi hay DOM dashboard. Consent: cùng `accept_text_transfer: true` của D20; hộp thoại nói trang sẽ được tải hai lần và ảnh nhỏ của phần tử được giữ 30 ngày trên máy.
- **Tắt được ở ba chỗ:** `CHECKLIST_PAGE_GROUNDING=false`, `read_page: false` cho một lần, hoặc target ngoài origin được phép của project.
- **Dashboard.** Hộp lập kế hoạch có ô quét duy nhất; bảng duyệt hiện ảnh cắt, bộ lọc "Needs a look" và bộ chọn phần tử; nút tìm phần tử chỉ hiện khi còn dòng tự tả tay hoặc checklist cũ; người sửa chọn phần tử khác trong bản đồ thì không phải tìm lại.

Giới hạn đã biết:

- Phần tử không có tên không gắn được (cắt có chủ ý). Hai phần tử trùng tên trong cùng một vùng không duy nhất nên dòng đó vẫn qua bước tìm phần tử. Một locator có thể khớp khác ở hai khung: phần tử chỉ có ở một khung thì khung kia tính là không tìm thấy, người duyệt quyết (quyết định 7 của plan).
- Chỉ trang đích lúc tải lần đầu: thứ hiện sau khi bấm, rê chuột, cuộn tải thêm, trang cần đăng nhập, dòng so thiết kế đều ở ngoài phạm vi.
- Ảnh giữ 30 ngày, tối đa 120 ảnh mỗi khung; vòng chụp dừng sau 26 giây ở khung desktop và 18 giây ở khung mobile, tính từ lúc test bắt đầu (desktop là 18 giây cho tới 2026-12-25); phần tử còn lại không có ảnh.
- Nợ sẵn có, không do thay đổi này: bộ kiểm nguồn spec (`source_hash`, danh sách cấm của `checklist_renderer`) không chặn `page.request`; bốn loại kiểm tra mới không dùng nó (D23) nhưng bộ kiểm chưa chặn.

Đo thật ngày 2026-12-25 trên fixture `benchmarks/targets/task-ui` (trang `/scan`, một checklist 16 dòng viết tay cho trang đó, một lần lập kế hoạch với Claude thật qua cầu `claude_cli`, prompt v7; chưa chạm mongchiton.vn):

| | Số đo |
|---|---|
| Thời gian run quét (hai khung) | 10,7 giây |
| Phần tử trong bản đồ / request | 26 / 9 (mỗi khung 21 ảnh cắt; 3 phần tử không duy nhất hoặc không chọn được) |
| Artifact của run quét | 89 = 42 ảnh cắt + 42 bản trùng + 5 file cố định; không trace, video, ảnh toàn trang |
| Dòng theo loại | check 11, làm tay 5 (một dòng nút trùng tên trong `main`, một dòng nút không tên, một dòng chữ không phải phần tử có vai trò, hai dòng về phần tử không có trên trang) |
| Dòng check đã tìm ngay sau lập kế hoạch | 11 trên 11, mỗi dòng `count: 1` ở hai khung; không run tìm phần tử nào; checklist tự sang `resolved` |
| Dòng bị hạ | 0 (mã Claude trả đều có trong bản đồ); độ tin cậy dưới 0,6: 0 trong 11 dòng check |
| Chạy sau khi duyệt | pass 16, fail 6, manual 10 ô; khớp điều fixture có: ảnh lỗi, link 404 và request lỗi đều `fail`, phần còn lại `pass` |

Một lỗi của sản phẩm hiện ra lúc đo (đã sửa ngày 2026-12-25: gói bằng chứng cắt danh sách artifact về 100, và bộ xuất bản outbox xử lý từng sự kiện trong một savepoint nên một sự kiện lỗi không hoàn lại cả lượt): một sự kiện `agent.run_report.requested.v1` cũ có run 485 artifact vượt trần 100 của `EvidenceBundle` làm mọi lượt xuất bản outbox lỗi và hoàn lại, nên một batch lập kế hoạch gọi Claude lặp lại; nó không đến từ run quét (run `checklist_page` không sinh sự kiện báo cáo).

Đã cắt khỏi phạm vi (user duyệt 2026-12-23): dòng so thiết kế, dòng cần đăng nhập, thứ chỉ hiện sau khi bấm, quét nhiều trang, rê chuột lúc quét, kiểm link hỏng cho mọi link trên trang, gắn phần tử không có tên, đổi cách chấm đạt hay không đạt lúc chạy.

## Bổ sung 2026-12-25: bốn loại kiểm tra mới (D23)

Bản đồ ghi request nên có thể kiểm thứ mà checklist hay nói tới nhưng chỉ có tay người mới kiểm được. Bốn loại mới, tất cả xác định, tên trong `CheckKind` và `CHECK_RENDERERS`:

- `request_ok`: mức trang; không request nào khớp `url_pattern` (tuỳ chọn; không có thì mọi request) trả trạng thái từ 400 trở lên trong lúc tải. Thông báo nêu tối đa ba request lỗi (trạng thái và đường dẫn). Không click.
- `image_loaded`: một hay nhiều `<img>` (hoặc `<img>` đầu tiên bên trong phần tử) đã tải thật (`complete` và `naturalWidth > 0`); ảnh lazy thì cuộn tới rồi chờ tối đa 3 giây.
- `link_ok`: **một lần GET tới trang đích của chính dòng đó** bằng `page.goto` (không bấm; link `#...` chỉ kiểm chỗ neo có trên trang), chỉ với site được phép; link ra site khác kết thúc bằng đường lỗi sẵn có với lý do trong thông báo, không thêm mã kết quả mới. Không kiểm mọi link của trang.
- `api_text_match`: đọc phản hồi JSON của request khớp `url_pattern` trong lúc tải, lấy giá trị ở đường dẫn tên `field` (`data.shop.name`, `items[].title`) và so với chữ của phần tử trên trang (sau khi gộp khoảng trắng); không đạt thì thông báo chỉ nêu số ký tự và số giá trị, không chứa giá trị API. Không có phản hồi khớp hoặc không đọc được thân thì đường lỗi `target_unresolved`, không phải `fail`. **Giá trị API không rời worker**: không vào ghi chú, artifact, `page_map`, route `page-map`, prompt hay DOM dashboard.

Các loại này không đổi `TestExecutionRequest`/`TestExecutionResult`, không đổi cách chấm; spec thêm một bước `pre_goto` (gắn bộ nghe request trước khi tải trang) chỉ ở chế độ `score`. Ca đạt và không đạt của từng loại chạy thật trên fixture `benchmarks/targets/task-ui` (`checklist-oracle.json` dòng 21 đến 24).

Đo thật ngày 2026-12-25 trên checklist `437f7a10` (một lần lập lại với prompt v7 và quét trang; một run quét, hai lần tải mongchiton.vn, không bấm gì; không chạy bước tìm phần tử, không duyệt, không chạy):

| Số cần ghi | Mốc D21 | Lần đo 2026-12-25 (prompt v7, có quét) |
|---|---|---|
| Dòng theo loại | check 54, làm tay 114, agent 33 | check 59, làm tay 111, agent 31 (11 dòng làm tay thành check, 6 dòng check thành làm tay, 3 dòng agent thành làm tay, 1 dòng làm tay thành agent) |
| Dòng check được coi là đã tìm ngay sau lập kế hoạch | 0 thật (49 theo ước lượng ngoại tuyến) | **34 trên 59** (mốc mong đợi: ít nhất 40, không đạt) |
| Dòng check dưới 0,6 | 21 | **29** (mốc mong đợi: không quá 21, không đạt); 16 trong số đó là dòng đã tìm |
| Dòng check mà mọi target mang mã phần tử | không có | 57 trên 59; 2 dòng còn lại là dòng mức trang (`network_state`) |
| Dòng bị hạ làm tay với `target_missing` | không có | 2 (dòng 116 và 121, nút "Xem Toàn Bộ"; lần trước là dòng check) |
| Dòng check chưa tìm, theo nguyên nhân | | 25, tất cả có phần tử trong bản đồ nhưng không duy nhất ở cả hai khung mà dòng chạy: 19 dòng phần tử không có ở khung mobile (12 `viewport_visible`, 7 `link_target_blank`), 5 dòng tên lặp ở khung mobile, 1 dòng tên lặp ở khung desktop |
| Phần tử không tên | | 17 mỗi khung, không vào bản đồ; không đếm được theo dòng |
| Dòng gắn từ request | không có | 2 dòng `network_state` (172, 173), cả hai đã tìm từ request `/api/v1/post` |
| Run quét | đọc dàn ý 4,8 giây | 40,7 giây (test desktop 22,2 giây, test mobile 13,9 giây), trạng thái `passed` |
| Bản đồ | | 93 phần tử, 16 request; `truncated: true` vì vòng chụp ở khung desktop dừng ở ngân sách 18 giây |
| Ảnh cắt | | 53 (desktop 13, mobile 40); 111 artifact = 53 ảnh + 53 bản trùng + 5 file cố định |
| Trạng thái kết thúc của checklist | `analyzed` | `analyzed` (25 dòng check còn phải qua bước tìm phần tử) |
| Số lần gọi Claude | 6 | 6 (mỗi lô một lần, không lặp); 92 078 token vào, 13 479 token ra; mỗi lô 14 529 đến 16 058 vào, 1 487 đến 2 817 ra |
| Thời gian cả lần lập lại | khoảng 2 phút 15 giây | 2 phút 46 giây |

Hai mốc mong đợi (ít nhất 40 dòng đã tìm, không quá 21 dòng dưới 0,6) đều không đạt. Claude chọn được mã phần tử cho mọi dòng có target; 25 dòng chưa tìm đều do luật "duy nhất ở mọi khung dòng chạy" gặp phần tử chỉ có ở desktop (19 dòng) hoặc tên lặp ở một khung (6 dòng). Nguyên nhân độ tin cậy thấp hơn chưa xác định. Ở khung desktop, ngân sách 18 giây chỉ đủ 13 ảnh cắt trên trang thật. Chi tiết: `reports/phase-10/measure.md` của plan `20261223-2140-checklist-scan-first`.

Quyết định của user sau lần đo (2026-12-25): (1) giữ luật "dòng chỉ được coi là đã tìm khi phần tử duy nhất ở mọi khung dòng chạy", nên dòng có phần tử chỉ ở một khung vẫn qua bước tìm phần tử; (2) nới ngân sách vòng chụp. Vòng chụp của khung desktop giờ dừng sau 26 giây tính từ lúc test bắt đầu (trước là 18 giây), khung mobile giữ 18 giây; `test.setTimeout` là 34 và 26 giây. Cả hai khung cùng chạm ngân sách thì run mất khoảng 4,6 + (26 + 4,2) + (18 + 4,2) = 57 giây trên trần 65 giây của worker. Đã chạy lại bộ quét bằng Chromium trên fixture (118 ca qua); chưa đo lại trên trang thật, nên số ảnh desktop có thêm trên mongchiton.vn chưa biết.
