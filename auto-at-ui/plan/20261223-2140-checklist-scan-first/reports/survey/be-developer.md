STATUS: DONE

# Khảo sát backend: checklist scan-first (chỉ đọc, không sửa code sản phẩm)

Nhánh `feat/agent-live-display`, cây sạch (chỉ có thư mục plan chưa theo dõi). Mọi khẳng định về hiện trạng dẫn `file:dòng`. Không chạy docker, pytest, Playwright, không gọi API, không mở trang ngoài.

CONTEXT_CHECK
- conventions: `docs/code-standards.md` (chỉ là chỉ mục, trỏ về) và `AGENTS.md` (đọc nguyên văn: phụ thuộc một chiều, prompt chỉ ở `agents/prompts/`, contract ở `packages/contracts/`, test cùng thay đổi, giữ `TestExecutionRequest/Result`). Không có CONVENTION_ISSUE. Thêm: `plan/20261223-2140-checklist-scan-first/reports/survey/contract.md`, ADR-049 đến hết D21 (dòng 130-284).
- graphs: `checklist-upload` (đọc đủ), `run-dispatch` và `playwright-vision-worker` (chỉ lấy tên qua brief; vùng sửa nằm gần như hoàn toàn trong `checklist-upload`).
- blast radius: `hgraph brief` cho `checklist_page.py`, `checklist_renderer.py`, `contracts/checklist_analysis.py`: 27 file bị phụ thuộc (depth 2), 12 file nền. Lưu ý: hgraph không thấy người import `contracts/checklist_analysis.py` (impact trả 0 vì là namespace package); Grep thật cho 38 file chứa `RowPlan|TargetRef|contracts.checklist_analysis` (13 file `apps/control-plane`, 14 file `tests`, 9 file `apps/dashboard`, 1 fixture worker). Dùng số Grep.

## Tóm tắt quyết định đề xuất

1. Quét chạy bằng cách mở rộng run đọc trang D20 (cùng `request_page_run`, cùng khoá idempotency, cùng chờ trong batch), đổi spec thành hai test `scan@desktop` và `scan@mobile` trong một run. Không cần đường khác.
2. Bản đồ lưu ở một cột JSONB mới `checklists.page_map` (migration nhỏ). Ảnh cắt đi qua đường artifact hiện có (RustFS, route `GET /api/v1/runs/{run_id}/artifacts/{artifact_id}`), mỗi crop một artifact.
3. Chọn cách (b): nền tảng đổi mã phần tử thành `TargetRef` đã kiểm ngay sau khi Claude trả lời (trước `harden`), lưu như hiện nay; mã giữ lại trong `TargetRef.element` chỉ để làm nguồn gốc. Cách (a) làm vỡ `plan_hash` và `plan_snapshot` (xem mục 3).
4. Dòng đã gắn được coi là "đã tìm" bằng cách ghi sẵn `checklist_rows.resolve` từ bản đồ và gọi `mark_resolved` khi không còn dòng check nào cần run tìm phần tử. Không đổi máy trạng thái, không đổi `unresolved_rows`.
5. Tiêu chí 10 (trang đổi sau khi quét): đã được chế độ `score` bảo đảm, không cần code mới (xem mục 5).
6. Bản đồ request: `page.on('response')` đăng ký trước `goto`, đọc tên trường trong Node của worker, chỉ ghi tên vào annotation. Hiện chưa có cách lấy trạng thái/trường (xem mục 6).
7. Rủi ro lớn nhất: trần 65 giây của một run ở worker (`execute.ts:37`) mất toàn bộ kết quả khi vượt. Cần spike đo thời gian trên fixture trước khi chia phase thật.

---

## 1. Chạy lần quét ở đâu

### 1.1 Mở rộng run D20, không cần đường mới
- `application/checklist_page.py:71-86` `render_page_spec`: một test `page@desktop`, `ariaSnapshot`, ghi annotation `AUTOAT_PAGE` (`:41`, `:81-83`). `request_page_run` (`:106-140`) tạo test case + run qua `CreateRun`, khoá `checklist-page:{checklist_id}:{request_id}` (`:66-68`), `_NO_ARTIFACTS` (`:48-51`, `retain_days=7`).
- Mỗi yêu cầu lập kế hoạch (cả lần đầu và lập lại) tạo đúng một run này: `checklist_analysis.py:229-259`. Các batch chờ run này tối đa `checklist_page_wait_seconds` (mặc định 90 giây, `config.py:156`) tính từ lúc tạo run: `checklist_analysis_events.py:160-184` và `read_page` (`checklist_page.py:143-171`).
- Đề xuất: thay `render_page_spec` bằng spec hai test, vẫn một run. Giữ `ariaSnapshot` desktop (làm lùi lại cho `page: read` và cho dàn ý D20 hiện có). Thêm dữ kiện quét và mobile. Giữ `page_off_reason` (`:89-103`) làm cổng: origin ngoài danh sách thì không quét; tắt theo setting và theo yêu cầu đã có (`checklist_page_grounding`, `read_page: false`).
- Hai test trong cùng một run là cần thiết, không phải tuỳ chọn. Lý do: kind của artifact do worker đặt. Một test thì kind là `playwright-{N}` (không có tên phần tử); chỉ khi có hơn một test mới là `<tiêu đề>-<tên attachment>` (`execute.ts:442-448`, `slug` ở `:251-253`). Hai test `scan@desktop`/`scan@mobile` cho kind dạng `scan@desktop-<tên attachment>`, truy được. Nếu muốn mỗi viewport một run thì phải sửa `execute.ts:442` (đụng các run hiện có và bộ test `execute-results*.spec.ts`), không đề xuất.

### 1.2 Giới hạn thật
| Giới hạn | Giá trị | Nguồn |
|---|---|---|
| Trần thời gian một run (mất hết kết quả khi vượt) | 65 000 ms, tính sau khi có slot | `execute.ts:37`, `:422-424` |
| Trần mỗi test trong config sinh ra | 60 000 ms (spec có thể `test.setTimeout` thấp hơn) | `execute.ts:398` |
| Slot đồng thời trên worker | `WORKER_MAX_CONCURRENT_RUNS` (mặc định đọc ở `run-gate.ts:61`); control-plane chờ `/execute` 90 giây | `runners.py:31`, `execute.ts:38-39` |
| Số test được báo cáo | 200 | `execute.ts:234` |
| Kích thước annotation | Không có trần trong code: `parseJsonReport` chỉ cắt `error_message` (500 ký tự, `execute.ts:300-301`), annotation giữ nguyên (`:302-303`). Phản hồi worker đọc `response.read()` không giới hạn (`runners.py:46`). Kết quả lưu nguyên vào `test_runs.result` (JSONB, `models.py:562`). | |
| Source spec | tối đa 100 000 ký tự | `execution.py:84`, `checklist_renderer.py:553` |
| Một artifact | 100 MB (`artifact_upload_max_bytes`) | `config.py:137`, `runners.py:213-214` |
| Số artifact một run | Không có trần trong code | `runners.py:207-246` |
| Tên (kind) artifact | `String(100)` | `models.py:573` |
| Thời hạn artifact | `retain_days` của `ArtifactPolicy` (mặc định 30, nhưng run đọc trang và run tìm phần tử đặt 7: `checklist_page.py:50`, `checklist_resolve.py:68`); dọn mỗi giờ | `job_worker.py:175,200`, `config.py:174` |
| Thời hạn dòng `test_runs` | Không tìm thấy code xoá run: run và `result` tồn tại mãi | Grep `delete(...TestRun...)` không có |

Đo thật đã có: test đọc trang mất 4,4 đến 4,8 giây trên mongchiton (ADR dòng 241, 274). Một test trên mongchiton tốn khoảng 7 giây dù không làm gì (`checklist_renderer.py:35-38`). Hai test (desktop + mobile) đã mất khoảng 14 giây cố định trước khi quét. Còn lại khoảng 50 giây cho tải trang, quét phần tử, chụp crop và bắt request của cả hai viewport. Phải đo trên fixture (không dùng mongchiton cho bước đo) rồi mới chốt số phần tử tối đa và chụp có điều kiện theo thời gian đã dùng.

### 1.3 Spec bị cấm gì
Hai tầng chặn, cùng một danh sách, cả hai phải qua:
- Python `validate_playwright_test_source` (`execution.py:13-18, 29-37`): regex `\b` kể cả trong chuỗi: `require|eval|Function|fetch|XMLHttpRequest|WebSocket|Worker`, `process|Buffer|__dirname|__filename`, `child_process|cluster|dgram|dns|fs|net|tls|vm|worker_threads`, `import(`, và mọi `import/export ... 'module'` ngoài `@playwright/test`.
- Worker `assertAllowedGeneratedSource` (`contract.ts:107-149`): cùng danh sách theo AST, thêm `APIRequestContext`, cấm `request` làm tên thuộc tính trong object literal (`:132-135`) và trong destructuring (`:136-139`), nên không viết được `{ request }`.

Không bị cấm (kiểm bằng cách đọc cả hai danh sách): `page.on('response')`, `page.on('requestfailed')`, `page.screenshot(...)`, `locator.screenshot`, `page.evaluate`/`locator.evaluate` (renderer đã dùng ở `checklist_renderer.py:191,214`, dynamic `:113`), `testInfo.attach`, `page.route`, `ariaSnapshot`, `locator.boundingBox`. Truy cập `page.request.xxx` (thành viên, không phải tên thuộc tính trong literal) không bị bắt bởi AST: lỗ hổng, xem 7.3.
Mẹo cần nhớ: chữ `fetch` không được xuất hiện kể cả trong chuỗi, nên so loại request phải viết `('f' + 'etch')` như `checklist_checks_dynamic.py:114-116,160`. `value_literal` đã "làm mềm" các từ cấm trong giá trị lấy từ checklist (`checklist_renderer.py:64-90`); mã JS tĩnh của bộ quét phải tự tránh các từ đó (ví dụ không đặt biến `process`, `net`, `fs`, `dns`).

### 1.4 Ảnh cắt qua đường artifact
- Đường đi: spec ghi file dưới `outputDir` (`test-results`) → `execute.ts:443-449` đọc mọi file dưới đó thành artifact trong `ARTIFACT_ROOT` → `VerifiedArtifactPromotion.persist_result_artifacts` (`runners.py:199-250`) kiểm checksum, đưa lên RustFS, ghi bảng `artifacts` trong cùng giao dịch với kết quả run (`run_dispatch.py:176-208`), nên khi run đã terminal thì artifact đã có (xoá file tạm sau đó).
- Cách chụp không cuộn trang, không thêm phụ thuộc: `page.screenshot({ clip: {x,y,width,height}, fullPage: true, type: 'jpeg', quality: 60 })` với `boundingBox()` của phần tử (toạ độ trang); ghi `testInfo.outputPath('crop-<mã>.jpg')`, `testInfo.attach('crop-<mã>', { path })`. Cắt ở phía control-plane không đề xuất: Pillow chưa là phụ thuộc (kiểm bằng Grep `pyproject.toml`, không thấy).
- Đã biết nhưng cần spike xác nhận (không có tài liệu trong repo): Playwright 1.50.1 có đặt file đính kèm bằng `path` vào đúng `outputDir` và trả `path` trong JSON report hay không (`parseJsonReport` bỏ qua attachment không có `path`: `execute.ts:285`). Kiểm đúng một phép đo trên fixture.
- Số lượng và dung lượng: crop 60-320 px cạnh dài, JPEG chất lượng 60 khoảng 2-8 KB; 150 crop/viewport ≈ 0,3-1,2 MB mỗi viewport. Số artifact lớn nhất là mối lo thật: 300 dòng `artifacts` mỗi lần quét, mỗi crop một lần `put_verified` tuần tự (`runners.py:232`) trong giao dịch dispatch có lease 60 giây gia hạn mỗi 20 giây (`config.py:177-181`). Thất bại khi đưa lên được nuốt thành `artifact.promotion_failed` (`run_dispatch.py:196-207`): run vẫn hoàn thành, crop mất âm thầm. Đề xuất: trần 120 crop mỗi viewport và bản đồ ghi `crop: null` khi không có; đo thời gian đưa lên trong spike.
- Route phục vụ dashboard hiện nay: `GET /api/v1/runs/{run_id}/artifacts/{artifact_id}` (`routes/runs.py:534-563`, đọc `read_verified_bytes`, `media_type` theo artifact) và `GET /api/v1/runs/{run_id}/artifacts` (`:505-531`, liệt kê `id, kind, uri, checksum, size, content_type`). Dashboard dựng URL ở `apps/dashboard/app/api-client.ts:32-34`, `screenshot-dialog.tsx:19-31` dùng `<img src=...>` trực tiếp. Quyền: `Permission.READ` trên project của run. Không cần route mới nếu bản đồ/doc resolve mang `{run_id, artifact_id}` của mỗi crop (control-plane tra `kind → artifact_id` một lần khi đọc kết quả run).
- Hết hạn: crop hết hạn theo `retain_days`; sau đó artifact không còn (route trả 404 `Artifact not found`). Bản đồ vẫn còn. Đề xuất `retain_days=30` cho run quét (mặc định của `ArtifactPolicy`); màn hình phải chịu được ảnh mất (đã có `onError` → `setFailed` ở `screenshot-dialog.tsx:23`).

---

## 2. Lưu bản đồ ở đâu

Kết quả run có đủ để *đọc một lần*, nhưng không đủ làm kho dùng chung:
1. Bản đồ phải gắn với kế hoạch đã lưu. Lập lại tạo run quét mới; dòng `human` giữ kế hoạch cũ (`checklist_analysis.py:224-228` ghi chú về giữ dòng người sửa), nên một checklist có thể có hơn một run quét liên quan. Không có chỗ nào ghi "run nào là bản đồ hiện hành" (hiện `analysis.output["request_id"]` chỉ có khoá run đọc trang, `checklist_analysis.py:232-240`).
2. Nhiều chỗ đọc: batch phân tích (mỗi batch đọc lại), bước tìm phần tử (bỏ qua dòng đã gắn), kết quả/preview cho dashboard. Mỗi lần đọc phải parse lại annotation 100-200 KB từ `test_runs.result`.
3. Run đọc trang là run "model-free" (`runs.py:37-39`): không ai khác được đọc. Bản đồ có thêm tên request: giữ nguyên ràng buộc này nếu để trong run. Đưa vào cột checklist thì cần chính sách tương đương: chỉ batch phân tích và dashboard đọc.

Đề xuất: một cột JSONB, không bảng mới.

### Database
| Mục | Nội dung |
|---|---|
| Bảng | `checklists` (database chính của control-plane, schema mặc định, `models.py:733-750`) |
| Trường | `page_map JSONB NULL`, không default, không index (chỉ đọc theo khoá chính của checklist) |
| Thay đổi | ADD COLUMN `page_map` |
| Nội dung | `{version, run_id, scanned_at, request_id, truncated, viewports: {desktop:{w,h,scanned,count}, mobile:{...}}, elements: {<mã>: {kind, role, name, text?, region, within, visible:{desktop,mobile}, unique:{desktop,mobile}, locator_ok, box, crop:{desktop:{artifact_id}|null, mobile:...}, facts:{cursor, target, href_host}}}, requests: [{method, path, status, content_type, fields[]}]}`. Trần ghi 200 KB, quá thì cắt phần tử cuối và đặt `truncated: true`. |
| Migration | Tệp mới `migrations/versions/<rev>_add_checklist_page_map.py`, `down_revision = "c7d9e1f3a5b8"` (head hiện tại, tính bằng cách đọc mọi `revision`/`down_revision`). Upgrade: `op.add_column("checklists", sa.Column("page_map", postgresql.JSONB(astext_type=sa.Text()), nullable=True))`. Rollback: `op.drop_column("checklists", "page_map")`. Mẫu y hệt `e2a4c6d8f0b1_add_checklist_plan_snapshot.py`. |
| Backfill | Không: NULL nghĩa là chưa quét. Số dòng ảnh hưởng: 0 (mọi checklist hiện có đều NULL). |
| Lock & downtime | ADD COLUMN nullable không default trên PostgreSQL chỉ sửa catalog, không viết lại bảng; `checklists` là bảng nhỏ (một dòng mỗi sheet). Không downtime. |
| Consumer khác | Chỉ code checklist (graph `checklist-upload`). Không báo cáo/job ngoài đọc bảng `checklists`; `SELECT *`-kiểu mô hình ORM `ChecklistModel` được dùng ở `checklist_repository.py`; thêm cột không phá. |
| Index | Không thêm, không bỏ. Không đổi execution plan. |
| Ai ghi | Một hàm trong luồng phân tích (batch đầu tiên đọc xong run quét): `repository.set_page_map(checklist, doc)`, chạy dưới `lock_checklist` (có sẵn, `checklist_resolve.py:249`), idempotent theo `run_id`. |
| Ai đọc | `checklist_analysis_events` (gửi Claude, mở rộng mã), `checklist_resolve` (bỏ qua dòng đã gắn), route trả dữ kiện xem trước. |

Phương án thay thế không cần migration: giữ bản đồ trong `test_runs.result` và lưu con trỏ `scan_run_key` trong `checklist_analyses.output` (JSONB sẵn có). Rẻ hơn về schema nhưng: không có "bản đồ hiện hành" khi lập lại, parse lại mỗi lần đọc, và bản đồ của dòng `human` cũ không truy ra. Không đề xuất.

Thời hạn giữ: dòng `test_runs` không bị xoá (1.2); crop theo `retain_days`; `page_map` sống cùng checklist, không có code xoá checklist nên không có hạn riêng. Hệ quả: tên request (đường dẫn đã bỏ query) nằm lâu dài trong DB; đề xuất redact đường dẫn khi ghi (mục 6).

---

## 3. Dòng kế hoạch trỏ vào phần tử: (a) hay (b)

| Chủ đề | (a) `RowPlan/TargetRef` mang mã, đổi thành locator lúc sinh spec | (b) đổi mã thành `TargetRef` đã kiểm ngay sau Claude, lưu như hiện nay |
|---|---|---|
| `plan_hash` | `plan_hash` (`domain/checklist.py:163-171`) băm các plan đã lưu + URL + column map. Locator nằm ngoài hash nên đổi bản đồ (quét lại) đổi thứ sẽ chạy mà hash giữ nguyên. Vi phạm lời của chính hàm ("anything that changes what would be run changes the hash"). Phải thêm `map_hash` vào hash và giữ hash cũ khi không có bản đồ. | Không đổi. Cái chạy nằm trong plan. |
| `plan_snapshot` | `_snapshot` (`checklist_execution.py:362-385`) phải chứa cả bản đồ (50-200 KB mỗi lần duyệt) để "render lại mà không gọi model". | Không đổi. |
| Nơi sinh spec | `render_test(plan, viewport, url, mode)` (`checklist_renderer.py:396`) không nhận bản đồ; phải luồn bản đồ qua `render_checklist`, `ChecklistResolves._render` (`checklist_resolve.py:269-278`), `ChecklistExecutions` (đọc từ snapshot), `checklist_agent_rows`. Nhiều điểm vỡ, nhiều test. | Không đổi renderer. |
| `harden`/`plan_problem` | Phải nhận bản đồ để từ chối mã lạ (hiện chỉ nhận `source_texts`, `checklist_analysis.py:399-460`). | Mã lạ → `TargetRef` rỗng → `plan_problem` trả `target_missing` (`:421-426`) → `harden` hạ thành `manual` (`:446-452`): chỉ hạ, không đổi luật. |
| Schema gửi bridge | Đổi (thêm `element`), như (b). | Đổi (thêm `element`). `analysis_schema()` (`:239-242`) sinh từ `ChecklistAnalysis`, nên tự cập nhật. |
| Kế hoạch đã lưu | Cần di trú: dòng cũ không mã. | Không đụng: dòng cũ đọc như trước, hash không đổi (nhưng xem lưu ý dưới). |
| Dashboard sửa tay | Người sửa phải chọn mã; sửa tên bằng tay thì mã lỗi thời. | Người sửa tên/vai trò như hiện nay; mã trở thành nhãn nguồn gốc, bị bỏ qua khi `TargetRef` khác bản đồ. |
| Phần tử không tên | Làm được nếu bản đồ lưu một locator tuỳ ý (nhưng mở lỗ cho CSS do nền tảng sinh; `TargetRef` cố ý chỉ là mô tả, `checklist_analysis.py:143-146`). | Không làm được (xem 4.2). |

Khuyến nghị: (b). Lưu ý đi kèm:
- Thêm `TargetRef.element: str | None` (khuôn `^e_[0-9a-f]{6,10}$`, tối đa 20 ký tự). `is_empty()` (`checklist_analysis.py:170-173`) không tính `element`, nên mã đứng một mình vẫn là `target_missing`. Khi có mã: bản đồ thắng, các trường khác của `TargetRef` bị ghi đè.
- Mở rộng thực hiện ở `agents/checklist/analyzer.py:analyze_batch` (`:125-147`), ngay trước `harden(...)` ở `:149-156`: `analyze_batch(..., page=..., scan=map)`; hàm thuần `expand(plan, map)` ở một module mới (xem 10).
- Lưu `element` trong plan đã lưu làm đổi hash của kế hoạch mới (khoá mới nằm trong JSON). Không ảnh hưởng kế hoạch đã lưu vì hash tính trên JSON đã lưu, không tính lại từ `RowPlan` (`checklist_analysis.py:156-163`). Cũng đúng cho D21: `model_dump(mode="json")` (`checklist_analysis_events.py:149`, `checklist_analysis.py:328`) đã ghi `"within": null` vào plan mới.
- `literal_id_not_in_source` (`checklist_analysis.py:427-436`): bắt buộc `literal_id` xuất hiện trong chữ của dòng. Nếu mở rộng sinh `literal_id` từ bản đồ thì bị hạ oan. v1 không sinh `literal_id` từ bản đồ (xem 4).
- Hai kiểm tra phía server không thể bỏ: (1) dòng gắn mã nhưng `TargetRef` đã lưu không còn khớp với bản đồ (người sửa tay) thì không được coi là "đã tìm": so sánh bằng cách tính lại `TargetRef` từ mã và so với `row.plan` bỏ qua `element` (xem 5); (2) hash mới đã gồm `element`, nên đổi mã cũng đổi hash.
- Hiện nay `ChecklistAnalysisJob.prompt_version` là `Literal["checklist-analysis-v6"]` (`checklist_analysis.py:475`) cùng `PROMPT_VERSION` (`:51`): phải bump đồng thời cả hai (v7) và ba service Python build lại cùng nhau.

---

## 4. Locator khớp đúng một, theo từng khung

### 4.1 Cách tính trong trình duyệt lúc quét
Đề xuất làm trong spec bằng chính API Playwright, để "khớp đúng một" được đo bằng chính cơ chế mà `score` dùng:
1. `page.evaluate` (một lần) liệt kê ứng viên: phần tử có vai trò tương tác hoặc ngữ nghĩa (`a[href]`, `button`, `[role]`, `h1-h6`, `img`, `input/select/textarea`, `summary`, `label`...), kèm thẻ, vai trò tường minh, `aria-label`, chữ (cắt 120), `alt`, `id`, `boundingBox` (qua `getBoundingClientRect`), tổ tiên landmark gần nhất (theo đúng luật `OUTSIDE_LANDMARKS`, `checklist_renderer.py:99-111`), hiện/ẩn (kiểu tính của `_READ_SLIDES`, `checklist_checks_dynamic.py:30-45`).
2. Với mỗi cặp (vai trò, tên) duy nhất: `await page.getByRole(role, { name, exact: true }).count()` (đúng chuỗi `_found_by`, `checklist_renderer.py:114-117`). Tên không đúng tên trợ năng thật của Playwright thì count = 0 → ứng viên bị loại (hoặc thử `getByText`, `getByAltText`, `getByLabel`).
3. Cặp trùng (count > 1): thử lần lượt `page.getByRole(<landmark>).getByRole(...)` cho 5 landmark và biến thể `outside` (cùng chuỗi selector `OUTSIDE_LANDMARKS` lấy làm hằng số truyền vào spec), chọn phần đầu tiên cho count == 1; không có thì `unique=false`, `within=null`. Các lần thử cũng chính là những gì `locator_code` sinh ở `checklist_renderer.py:128-139`.
4. Với phần tử còn lại: văn bản ngắn (`getByText(t, {exact:true})`), `alt` (`getByAltText`), `label` (`getByLabel`).
Chi phí: mỗi `count()` là một vòng CDP khoảng 3-10 ms; dedupe theo cặp để chỉ thử phần trùng. Ước 100-200 cặp duy nhất ≈ 1-3 giây mỗi viewport; số thật đo trong spike. Mã (`e_xxxxxx`) = băm ngắn của (vai trò, tên, within, số thứ tự trong nhóm trùng) để ổn định giữa các lần quét lại (kế hoạch giữ mã cho dòng `human` vẫn tìm được).

### 4.2 Phần tử không có tên (nút mũi tên slide)
- `TargetRef` không diễn tả được (`role` đứng riêng là trống: `is_empty`, `:170-173`) và hợp đồng giữ nguyên "mô tả, không CSS". Nút không tên không có `getByRole(name)`, `text`, `alt`, `label`; chỉ còn `id` (nếu có) qua `literal_id`.
- v1: ghi vào bản đồ với `locator_ok: false`, hiện cho Claude như ngữ cảnh ("2 nút không tên trong vùng main") nhưng không có mã để chọn. Dòng về chúng vẫn là agent/manual như nay. Ghi chú: contract (non-goals) loại bỏ "thứ chỉ hiện sau khi bấm" nhưng nút chuyển slide có sẵn lúc tải; đây là một mất mát có chủ ý của phương án (b), cần PM xác nhận (ASK_PM-1).
- Mở rộng sau (không nên làm v1): sinh `literal_id` từ `id` của phần tử trong bản đồ cần một ngoại lệ ở `plan_problem` (xem lưu ý mục 3), hoặc một `TargetRef.css_path` do nền tảng sinh có ngữ pháp chặt. Đụng "mô tả, không CSS".

### 4.3 Hai khung
Quét chạy riêng mỗi viewport với cùng `test.use` như `spec_header` (`checklist_renderer.py:440-448`: desktop 1280×720; mobile 390×844, `isMobile`, `hasTouch`). Bản đồ lưu một phần tử một lần, với `visible`, `unique`, `box`, `crop` theo từng viewport. Gộp hai khung bằng khoá (vai trò, tên, within, số thứ tự). Quy tắc kết hợp: mã chọn được ở khung nào mà `unique == true` ở khung đó; chỉ khi `unique` ở cả hai khung (hoặc khung đó không chạy: hover chỉ desktop, `desktop_only`) thì `expand` mới coi dòng là "gắn" đầy đủ. Phần tử chỉ có ở một khung (menu hamburger ở mobile) vẫn nằm trong bản đồ, `TargetRef` cũng chỉ khớp ở khung đó → bước duyệt hiện cho người xem `count` từng khung (`unresolved_rows`, `checklist_execution.py:243-268`, duyệt từng khung). Lưu ý: `TargetRef` giống nhau cho hai khung (chưa có khái niệm "locator khác nhau theo khung" ở `render_test`), nên một phần tử có `within` khác nhau giữa hai khung (ví dụ link nằm trong `nav` desktop nhưng ngoài mọi landmark ở mobile) không diễn tả được; bản đồ đánh `locator_ok: false` nếu không tìm được `TargetRef` duy nhất khớp đúng một ở cả hai khung.

---

## 5. Bỏ bước tìm phần tử cho dòng đã gắn

### 5.1 Hiện trạng cổng
- Máy trạng thái `_TRANSITIONS` (`domain/checklist.py:134-149`): `ANALYZED → RESOLVED → APPROVED → RUNNING → DONE`.
- `ChecklistResolves._project` (`checklist_resolve.py:327-362`): khi mọi batch đã đọc (`done == total`) và (`run_ids or requested`) thì `transition(ANALYZED → RESOLVED)` + `mark_resolved(checklist, digest)` (`checklist_repository.py:403-407`, đặt `state` và `resolved_plan_hash`). Ghi `row.resolve` qua `set_row_resolve` (`:398-401`) từ `row_resolve` (`:164-180`), chỉ khi tài liệu không None (dòng chưa đủ viewport giữ nguyên).
- Duyệt (`ChecklistExecutions.decide`, `checklist_execution.py:328-337`): đòi `state is RESOLVED` và `resolved_plan_hash == digest`, rồi `unresolved_rows(rows)` (`:243-268`): mọi dòng check (trừ `attribute_literal` và các kiểu không có renderer) phải có `resolve[viewport].count == 1` ở mọi khung sẽ chạy, và dòng nhiều phần tử cần `len(parts) == len(targets)`; thiếu thì 409 `unresolved_rows` trừ khi người duyệt `accept_unresolved`.
- Một lưu ý quan trọng về ADR: D16 ghi "run tìm phần tử không tự chạy khi mở trang hay sau khi lưu" (`049-checklist-driven-testing.md:142`). Chuyển `analyzed → resolved` tự động ngay sau lập kế hoạch là việc thay đổi luật đó. Cần ghi một mục ADR bổ sung (D22) và PM xác nhận (ASK_PM-2).

### 5.2 Cách ít xáo trộn nhất
Không đổi máy trạng thái, không đổi `unresolved_rows`, không đổi `resolved_plan_hash`. Thêm một hàm thuần `mapped_resolve(row, page_map) -> dict | None` trong module bản đồ mới:
1. Sau `_complete_if_last` (`checklist_analysis_events.py:208-224`) thành công (checklist về `analyzed`, hash mới): với mỗi dòng check, nếu mọi `TargetRef` (target hoặc targets) có `element`, mã có trong `page_map`, và `TargetRef` lưu bằng đúng `TargetRef` tính lại từ bản đồ (bỏ qua `element`) thì ghi `row.resolve = {desktop: {count:1, tag, name, html_excerpt, parts?, source:"scan", element, crop, facts}, mobile: {...}}` (hover: `mobile` = `{count:null, reason:"not_applicable"}` như `row_resolve:176-177`).
2. Nếu mọi dòng check của checklist đều đã gắn (hoặc không có dòng check), gọi `mark_resolved(checklist, digest)` (`analyzed → resolved`). Không thì giữ `analyzed`.
3. `ChecklistResolves._render` (`:269-278`) loại các dòng đã gắn (hàm `mapped_resolve` còn đúng) khỏi `RenderRow`, nên run tìm phần tử chỉ chứa dòng tả tay. Nếu không còn batch nào: `_project` cho `total == 0`, `done == total`, và `requested` → tự sang `resolved` (đúng với `request()` được gọi `requested=True` ở `:234`), vẫn dùng đúng cơ chế hiện có. Người sửa tay một dòng (`edit_rows` → `analyzed`, hash mới, `checklist_analysis.py:329-348`) thì `mapped_resolve` so lại và chỉ giữ doc nếu `TargetRef` khớp bản đồ; còn lại dòng đó vào run tìm phần tử như trước.
4. Doc `source: "scan"` là phần mở rộng không phá: `_match`/`_entry` (`checklist_resolve.py:91-130`) chỉ chuẩn hoá khi đọc run tìm phần tử, không đọc doc đã lưu; `unresolved_rows` chỉ đọc `count`, `parts`. Dashboard hiện đọc `resolve` từ `GET /checklists/{id}/rows` (`routes/checklists.py:114` trường `resolve`), nên trường phụ (`crop`, `facts`) đi theo mà không cần route mới.
5. Kiểm tra lại khi chạy: bản đồ hết hạn nghĩa là dòng đã gắn có thể sai trước khi người duyệt bấm duyệt, nhưng trang thật chỉ được kiểm khi chạy (xem 5.3). Người duyệt vẫn là cổng. Chỉ có hai nguồn của `count == 1`: run tìm phần tử (đo lúc đó) hoặc bản đồ (đo lúc quét, trước đó vài phút).

### 5.3 Tiêu chí 10 (trang đổi sau khi quét): đã được `score` bảo đảm
- `render_test` mode `score` với phần tử không phải page-level: `if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED')` (`checklist_renderer.py:387-390`); nhiều phần tử: `for ... if ((await target.count()) !== 1) throw ...` (`:344-346`); `network_state`: `hits === 0` → cùng lỗi (`checklist_checks_dynamic.py:168`).
- Phân loại: `classify_test` đưa lỗi này thành `error` / `target_unresolved` (`checklist_execution.py:188-189`), không bao giờ `pass`; `pass` đòi `AUTOAT_ASSERTED` sau câu assert (`:176-183`).
- Ngoại lệ có chủ ý: `attribute_literal` theo `literal_id` chỉ lỗi khi `found > 1` (`checklist_renderer.py:388-389`): id vắng là `fail` thật của trang. Dòng gắn bản đồ không dùng `literal_id` (v1), nên không dính.
- Kết luận: không cần code mới cho tiêu chí 10. Chỉ cần một test hồi quy thêm: dòng gắn mã + trang fixture "bị đổi" (hai phần tử cùng tên) → `error/target_unresolved`.

---

## 6. Bản đồ request API

### 6.1 Hiện trạng
- `network_state` lấy URL bằng `performance.getEntriesByType('resource')` sau 500 ms, chỉ `initiatorType` `xmlhttprequest`/`fetch`, chỉ cùng origin, gộp `origin+pathname` (bỏ query), tối đa 20 (`REQUEST_LIMIT`, `checklist_checks_dynamic.py:25,104-129`). Không có trạng thái HTTP, kiểu nội dung, hay trường JSON. Chỉ dùng để chọn `url_pattern`.
- Bước tìm phần tử đọc `requests` từ annotation (`checklist_resolve.py:125-129`, cắt mỗi URL 300 ký tự) và dashboard cho người chọn một địa chỉ.
- Bộ lọc `redact_value` (`agents/shared/redaction.py:41-80`): đệ quy theo `Mapping/list/str`, cắt mọi giá trị query của URL (`_redact_url_query`) và các phép gán kiểu `token=...` (`REDACTED_LOG_ASSIGNMENT`), và che khoá nhạy cảm (`SENSITIVE_FIELD_NAMES`). Chỉ dùng ở `agents/checklist/analyzer.py:71` (dàn ý) và `:89` (ô); chưa dùng ở `checklist_page.py`.
- Payload gửi Claude: `MAX_PAYLOAD_BYTES = 100_000` (`analyzer.py:37`), `PAGE_BYTES = 30_000`, dòng ≤ 200 ký tự (`:41-42`); ô cắt dần 400/200/100 (`:36`); `ChecklistAnalysisJob.input_bytes` ≤ 100 000 (`checklist_analysis.py:477`). Khối bản đồ phần tử (≈ 60-80 byte/phần tử, 200 phần tử ≈ 15 KB) và khối request (≈ 6 KB) vừa trong 100 KB vì ô sẽ cắt dần; dòng dàn ý D20 giữ nguyên làm ngữ cảnh. Cần trần cứng riêng cho từng khối (đề xuất `MAP_BYTES = 20_000`, `REQUEST_BYTES = 6_000`) và test `payload_too_large`.

### 6.2 Cách ghi request/response trong spec, giá trị ở lại trình duyệt/worker
- `page.on('response', async (res) => {...})` đăng ký trước `page.goto` (hiện `goto` ngay khi vào test, nên phải chèn trước dòng goto). Không bị cấm (1.3). Loại request: `res.request().resourceType()` so với `'xhr'` hoặc `('f' + 'etch')`.
- Ghi `method`, `origin+pathname` đã chuẩn hoá (bỏ query, thay đoạn đường dẫn giống UUID/số dài/hex dài bằng `:id`), `status`, `content-type`.
- Tên trường: đọc `await res.json()` trong tiến trình Node của worker (spec chạy trong Node, không phải trong trang). Duyệt một hàm thuần `keysOf(value, depth<=3, maxKeys<=60)`, chỉ giữ tên khoá (tối đa 40 ký tự, chỉ ký tự `[A-Za-z0-9_.$-]`, bỏ khoá còn lại), không bao giờ ghi giá trị; mảng thì gộp phần tử đầu. Bỏ qua body quá lớn (`content-length` > 200 000) và không-JSON. Chỉ ghi annotation chứa tên trường, đường dẫn, trạng thái; không có header, cookie, query có giá trị.
- Redaction hai lớp: trong spec (loại query/giá trị như trên) và ở phía control-plane khi lưu và khi gửi: chạy `redact_value` trên đường dẫn và tên trường, cộng một bộ lọc mới `SENSITIVE_FIELD_NAMES` cho tên trường (ví dụ `token`, `password` làm tên khoá thì thay bằng `[REDACTED]`, tên khoá không phải là giá trị nhưng có thể gợi ý). Test tiêu chí 6: một giá trị đánh dấu (`SENTINEL-…`) nằm trong cả giá trị JSON và query/cookie của fixture; bảo đảm không xuất hiện trong annotation, `page_map`, hay payload (`build_payload` bytes).
- Khó khăn kiểm thử: hàm `keysOf` là JS nằm trong chuỗi mẫu của Python; chạy test thật cần node/Chromium (không có sẵn trong pytest của control-plane). Đề xuất: giữ hàm JS thuần (không `page`), kiểm bằng spec worker `workers/playwright/src/checklist-*.spec.ts` (có sẵn khuôn: `checklist-spec-corpus.spec.ts`) cộng test Python kiểm chuỗi mẫu.
- Ghi chú: `page.on('response')` thấy cả request bị guard cho `route.continue()`; request tới origin cấm bị `route.abort` ở `origin-guard.cjs:28` nên chỉ xuất hiện ở `requestfailed`, không có trạng thái. Chúng đã được worker ghi vào `blocked_external_origins` (`execute.ts:435`).

---

## 7. Kiểm tra mới: làm trong khuôn `CheckRenderer` được không

Khuôn: `CheckRenderer(weight_ms, assertion, page_level, desktop_only, missing_is_failure, resolve, pre_assert, timeout_extra_ms)` (`checklist_renderer.py:232-244`); thêm loại = một dòng trong `CHECK_RENDERERS` (`:247-256`, `DYNAMIC_RENDERERS` ở `checklist_checks_dynamic.py:184-194`), `CheckKind` (`checklist_analysis.py:22-33`), `PARAM_RULES` (`:121-136`), có thể `PAGE_LEVEL_KINDS` (`:89`), `MULTI_TARGET_KINDS` (`:92`).

| Kiểm tra | Khuôn có đủ? | `check_kind` mới | `PARAM_RULES` | Đọc-only? | Ghi chú |
|---|---|---|---|---|---|
| Request lỗi (không có request 4xx/5xx khi tải) | Có, như `network_state`: `pre_assert` đăng ký `page.on('response')` trước `reload`, assert đếm lỗi | `request_ok` (page-level) | `url_pattern` (tuỳ chọn, `_text`) | Có (chỉ quan sát) | `network_state` tải trang hai lần (`NETWORK_EXTRA_MS`, `:24`); `request_ok` đo một lần nếu spec đăng ký listener trước `goto` của chính test (cần chỗ chèn trước goto, khác `pre_assert` hiện tại chạy sau goto: `checklist_renderer.py:410-415,391-392`). Phải thêm hook `pre_goto` hoặc chấp nhận tải lại. |
| Ảnh không tải | Có, `page.evaluate`: mọi `img` đã `complete && naturalWidth > 0` sau `load` (hoặc theo phần tử, dùng `target`) | `images_loaded` (page-level, hoặc theo target) | không | Có | Cần chờ `load`; ảnh lười (`loading=lazy`) dưới màn hình cần quy ước (chỉ ảnh trong viewport hoặc có `complete`). |
| Link hỏng | Phụ thuộc phạm vi | `link_status` | `href_contains` hiện có cho `link_target_blank` | **Cần quyết định bảo mật** | Xem 7.3. |
| Chữ trên trang so với trường của API | Có, đây là kiểm tra mạnh nhất: spec giữ giá trị trong Node, chỉ `field` (đường dẫn tên trường) nằm trong plan | `api_text_match` | `url_pattern`, `field` (đường dẫn, `_text`) | Có | Giá trị API không rời worker; assert `expect(page.getByText(value)).toBeVisible()` với `value` đọc từ `res.json()`; thông báo lỗi phải không chứa giá trị (hiện `asserted` cắt 300 ký tự của message: `_ASSERTED_HELPER`, `checklist_renderer.py:430-437`, nên phải tự soạn message chỉ có tên trường). |

### 7.3 "Chỉ đọc" và link hỏng
- Hiện tại worker chặn origin bằng `context.route('**/*', ...)` cài lên mọi `BrowserContext` mới (`origin-guard.cjs:27-30,35-50`); request bị chặn được ghi (chỉ origin, không query: `:17-18`).
- `context.route` không chặn `APIRequestContext` (`page.request`, `context.request`, `request` fixture). Nguồn chặn duy nhất là: cấm `request` làm tên thuộc tính/binding (`contract.ts:132-139`) và cấm danh từ `APIRequestContext` (`:112`). Truy cập thành viên `page.request.head(url)` không bị bắt (không phải identifier bị cấm, không phải thuộc tính literal). Do đó một spec sinh ra có thể gửi request tới origin tuỳ ý mà không qua guard: một lỗ hổng sẵn có của bộ kiểm nguồn, chưa ai khai thác vì renderer là mẫu cố định.
- Hệ quả cho "link hỏng": không dùng `page.request`. Hai lựa chọn: (1) chỉ kiểm link cùng origin, bằng cách gọi trong trang qua `page.evaluate` (đi qua guard: request tới origin cấm bị `abort` và ghi) với từ khoá `fetch` phải viết lách qua `window['f' + 'etch']` (né danh sách cấm cố ý: không đề xuất) ; (2) quét ghi `href` (host + path, không query) vào bản đồ như dữ kiện, và kiểm tra "link có trả 2xx" chỉ cho link cùng origin bằng điều hướng thật (`page.goto` trong một test riêng, tốn kém) hoặc cho `a[href]` cùng origin dùng `page.on('response')` khi người dùng click (ngoài phạm vi: không bấm). Đề xuất: v1 chỉ ghi `href` (host, đường dẫn) và kiểm "link có `href` không rỗng, không `#`/`javascript:`" (phần đã có trong `_link_target_blank`, `:166-176`); đưa "link trả 2xx" thành ASK_PM-3 (cần quyết định bảo mật và có thể cần một chức năng worker mới có kiểm origin).
- Không nên mở worker: sửa `origin-guard.cjs` để cũng chặn `context.request` là đáng làm bất kể tính năng này (một PR bảo mật nhỏ riêng), nhưng không thuộc phạm vi khảo sát.

---

## 8. Dữ kiện lúc quét làm xem trước (con trỏ, target=_blank, hiện/ẩn)

- Dữ kiện chụp lúc quét, mỗi phần tử mỗi viewport: `visible` (đã có), `cursor` lúc nghỉ (`getComputedStyle(el).cursor`), `target`, `href` (chỉ host + đường dẫn, bỏ query), `tag`, `box`. Không hover cả danh sách ở v1: một lần hover + đọc ≈ 50-100 ms nên 150 phần tử ≈ 8-15 giây; dùng đo thật của spike để quyết (đề xuất hover chỉ để đọc `cursor`, bỏ đo đổi kiểu `style_on_hover` vốn cần chờ 400 ms mỗi phần tử: `checklist_renderer.py:197`).
- Lưu: nằm trong `page_map.elements[mã].facts` và được chép vào `row.resolve[viewport]` của dòng gắn (mục 5.2). Trùng ý với bản ghi resolve hiện có ở chỗ cùng nơi dashboard đã đọc (`resolve` có `count, tag, name, html_excerpt, parts, requests`), nhưng chỉ là phần thêm vào, không thay `count` (cổng duyệt đọc `count`/`parts` mà thôi, `checklist_execution.py:256-265`).
- Trả cho dashboard: `GET /api/v1/checklists/{id}/rows` đã có trường `resolve` (`routes/checklists.py:114`), nên không có route mới. Nếu dashboard cần cả bản đồ (ví dụ danh sách "phần tử không gắn được"), thêm trường `page_map_summary` vào tóm tắt checklist (số phần tử, đã quét lúc nào, `truncated`) thay vì trả cả JSON; đề xuất không trả `elements` nguyên bản.
- Quy tắc cổng: chỉ xem trước; `classify_test` (`checklist_execution.py:160-191`) vẫn là nguồn duy nhất của đạt/không đạt.

---

## 9. Blast radius (ước lượng theo nhóm)

| Nhóm | Sửa | Tạo | Ghi chú |
|---|---|---|---|
| Contract | 1 (`contracts/checklist_analysis.py`: `TargetRef.element`, `PROMPT_VERSION` v7, `ChecklistAnalysisJob.prompt_version`, `CheckKind`, `PARAM_RULES` của kiểm tra mới) | 0 | `execution.py` không đổi (giữ `TestExecutionRequest/Result`) |
| Control-plane application | ~8 (`checklist_page.py`, `checklist_analysis.py`, `checklist_analysis_events.py`, `checklist_resolve.py`, `checklist_renderer.py`, `checklist_checks_dynamic.py`, `checklist_execution.py` (chỉ nếu `RENDERER_VERSION` đổi), `config.py`) | 2 (`checklist_scan.py` mẫu spec + parser; `checklist_map.py` hàm thuần mở rộng, `mapped_resolve`) | |
| Agents/prompt | 3 (`agents/checklist/analyzer.py`, `agents/prompts/checklist_analysis.py`, prompts README) | 0 | |
| Persistence | 2 (`models.py`, `checklist_repository.py`) | 1 migration | |
| API | 1-2 (`routes/checklists.py` hoặc `checklist_analysis.py` thêm trường tóm tắt) | 0 | |
| Worker | 0 bắt buộc (nếu giữ hai test trong một run); `origin-guard.cjs` là PR bảo mật tuỳ chọn | 0 | spec corpus worker `checklist-spec-corpus.spec.ts` đọc kho spec |
| Dashboard | ~9 file có `RowPlan|TargetRef`: `checklist-types.ts`, `checklist-api.ts`, `checklist-review-model.ts` (43 chỗ), `checklist-words.ts`, `_components/row-sheet.tsx`, ... | nhiều | thuộc fe-developer, chỉ liệt kê |
| Tests Python | 14 file có tham chiếu (agent_rows, analysis_contract 35, analysis_routes, analyzer, bridge, checks_dynamic, fixture, phase10/3/5_qa, renderer 42, resolve, runs_routes) | 3-4 mới (scan, map, migration, scrub marker) | `test_checklist_page.py` đổi nhiều |
| Fixture spec corpus | `packages/contracts/fixtures/checklist-specs/` hiện 79 file (resolve + score × kind × viewport); mỗi kind mới thêm khoảng 4 file | 12-16 nếu 3-4 kind mới | Cập nhật bằng `UPDATE_CHECKLIST_SPECS=1 uv run pytest tests/test_checklist_renderer.py -k corpus` (`tests/test_checklist_renderer.py:6,156`). Kiểu hiện có không đổi nếu (b) không đụng renderer. |
| Trang fixture | `benchmarks/targets/task-ui/server.mjs` (424 dòng; trang `/checklist` ở `:296-330, 412-418` có timer, carousel, `fetch('/api/checklist/items')`) | thêm một trang quét: hai bản trùng tên, phần tử không tên, một ảnh hỏng, một request lỗi, một giá trị đánh dấu trong JSON và cookie | cũng `checklist-oracle.json` (không nằm trong hgraph) |
| Tài liệu | ADR-049 (D22 + D23), `agents/prompts/README.md`, graph `checklist-upload` (`hgraph add` cho file mới), có thể README | | |
| Tổng | ~ 20 file sản phẩm BE sửa, 3 tạo (kèm 1 migration), 5-8 file test sửa, 4 test mới, 12-16 spec corpus, FE ~12 | | |

Test hiện phủ vùng này: `test_checklist_page.py` (run đọc trang), `test_checklist_renderer.py` (kho spec, locator), `test_checklist_analyzer.py` (payload, harden), `test_checklist_analysis_routes.py` (luồng), `test_checklist_resolve.py`, `test_checklist_execution.py`, `test_checklist_checks_dynamic.py`, `test_checklist_analysis_contract.py`. Chưa có test: ảnh cắt/artifact theo tên, parse annotation 100-200 KB, bản đồ hai viewport, `mapped_resolve`, redaction của tên trường.

---

## 10. Ladder cho mọi thứ định tạo mới

Thang: 1) bỏ qua/không làm, 2) dùng thẳng thứ có sẵn, 3) mở rộng thứ có sẵn, 4) viết mới nhỏ nhất.

| Thứ mới | Đã tìm chỗ tái dùng | Vì sao không đủ | Bậc chọn |
|---|---|---|---|
| Run quét | `checklist_page.py:106-171` (run, khoá, chờ, huỷ khi queued, `read_page`), `page_off_reason` (`:89-103`) | spec chỉ một test desktop, chỉ outline | 3: sửa `render_page_spec`, `read_page` trả thêm bản đồ |
| Bộ quét phần tử | `workers/playwright/src/vision.ts` `observeVisualTreeState` (`:125-156`) chỉ chụp ảnh; `vision-dom.ts` `observeDom` (`:185`) là bộ quét DOM của engine Vision nhưng chạy trong worker với đối tượng `Page` (không dùng được trong spec sinh ra, vì spec chỉ được nhập `@playwright/test` và đưa qua chuỗi mẫu); ADR D20 outline (`ariaSnapshot`) không có phần tử duy nhất, bounding box, ẩn/hiện, và không map đến phần tử | các nguồn trên không cho "khớp đúng một theo locator Playwright", không cho crop | 4: một mẫu JS trong `checklist_scan.py`, cố tình dùng `getByRole(...).count()` để phản chiếu `locator_code` |
| `page_map` (cột) | `test_runs.result` (JSONB, không hạn), `checklist_analyses.output` (JSONB) | không có "bản đồ hiện hành", đọc lại tốn, xem mục 2 | 4: một cột JSONB, không bảng |
| Migration | khuôn `e2a4c6d8f0b1` | | 4: một file |
| Mở rộng mã → `TargetRef` | `harden`, `plan_problem` (`checklist_analysis.py:399-460`); `TargetRef` | cần bản đồ làm đầu vào và so sánh | 3: thêm `element` + hàm thuần `expand` trong `checklist_map.py` |
| Gắn dòng "đã tìm" | `set_row_resolve`, `mark_resolved` (`checklist_repository.py:398-407`), `unresolved_rows` | | 3: chỉ gọi lại; `mapped_resolve` là hàm thuần mới |
| Ảnh cắt | artifact path, route chạy sẵn (1.4) | | 2: không thêm route; 3: kind theo tên |
| Bản đồ request | `network_state` resolve (`checklist_checks_dynamic.py:104-129`), `REQUEST_LIMIT` | chỉ URL, không trạng thái/trường | 4: listener `page.on('response')` + `keysOf` trong mẫu |
| Redaction | `redact_value` (`agents/shared/redaction.py:41-80`) | không che đoạn đường dẫn ID, và tên trường | 3: dùng nguyên, thêm bước chuẩn hoá đường dẫn trong spec |
| Prompt | `checklist_analysis.py` (v6) | cần khối bản đồ/mã/request | 3: bump v7 |
| `request_ok`, `images_loaded`, `api_text_match` | `CHECK_RENDERERS` + `DYNAMIC_RENDERERS` + hook `pre_assert` | cần chỗ chèn listener trước `goto` | 3: thêm hook `pre_goto` vào `CheckRenderer` (một trường tuỳ chọn); `link_status` hoãn |
| Cắt ảnh phía server | không có Pillow | | 1: không làm |
| Route ảnh | `GET /runs/{run_id}/artifacts/{artifact_id}` | | 2: tái dùng |
| Phụ thuộc mới | | | 1: không thêm |

---

## 11. Phase backend đề xuất, rủi ro, câu hỏi

### Phase (thứ tự, phụ thuộc, QA)
| Phase | Mục tiêu | Sở hữu (file) | Phụ thuộc | QA riêng |
|---|---|---|---|---|
| B0 Spike (không mã sản phẩm) | Đo trên fixture: thời gian hai test, số phần tử, thời gian `count()`/crop, kích thước annotation ~150 KB, thời gian đưa 300 artifact lên RustFS, tên kind artifact thật, `ariaSnapshot` có `/url` không, `page.screenshot({clip, fullPage})` có cuộn không | tạm trong `scratch`, không đụng repo | — | Có (dev tự đo, ghi vào report) |
| B1 Hợp đồng + bản đồ thuần | `TargetRef.element`, `PROMPT_VERSION` v7, parser/validator bản đồ, `expand`, `mapped_resolve`, redaction chuẩn hoá | `contracts/checklist_analysis.py`, `application/checklist_map.py` (mới), test | B0 | Không (test đơn vị) |
| B2 Spec quét + persistence | Spec hai test, `page_map` + migration + repo, đọc bản đồ trong batch đầu, `page: read/partial/missing` giữ như D20 | `checklist_page.py`, `checklist_scan.py` (mới), `models.py`, `checklist_repository.py`, migration, `checklist_analysis*.py`, `config.py` | B1 | Có (chạy trên fixture, stack local) |
| B3 Phân tích bằng mã | Khối bản đồ/mã trong payload, trần byte, prompt v7, mở rộng trước `harden`, schema bridge | `agents/checklist/analyzer.py`, `agents/prompts/checklist_analysis.py`, README prompt | B1, B2 | Có (một lần chạy Claude thật qua bridge, user duyệt) |
| B4 Bỏ bước tìm phần tử cho dòng đã gắn | `mapped_resolve` sau `_complete_if_last`, `_render` loại dòng gắn, tự `resolved`, hồi quy dòng tả tay | `checklist_analysis_events.py`, `checklist_resolve.py`, tests | B2, B3 | Có (duyệt/chạy trên fixture; test tiêu chí 8 và 10) |
| B5 Bản đồ request | listener `response`, `keysOf`, khối request vào payload, test marker (tiêu chí 6) | `checklist_scan.py`, `analyzer.py` | B2 | Có |
| B6 Kiểm tra mới | `request_ok`, `images_loaded`, `api_text_match` (hook `pre_goto`), corpus spec, trang fixture | `checklist_renderer.py`, `checklist_checks_dynamic.py`, `contracts/checklist_analysis.py`, `server.mjs`, `checklist-specs/` | B5 | Có (ca đạt và không đạt trên fixture) |
| B7 Dữ kiện xem trước + ảnh | ghép `kind → artifact_id` vào bản đồ và `row.resolve`, trường tóm tắt, ADR D22/D23 | `checklist_scan.py`/`checklist_map.py`, `routes/checklists.py`, docs | B2, B4 | Có (cùng FE) |
| B8 Đo trên `437f7a10` | số dòng gắn/cần xem so với mốc D21 | chỉ đo; mongchiton read-only, cần user đồng ý riêng | B3-B7 | User |

Phần FE (dashboard) đi song song từ B3: ảnh crop, bộ lọc "cần xem", mobile; không thuộc khảo sát này.

### Rủi ro
1. Trần 65 giây của một run mất trắng kết quả (`execute.ts:37, 422-424`): hai test + quét + crop + hover có thể vượt trên trang dày. Giảm: ngân sách thời gian trong spec (ngừng chụp/hover khi quá giờ, ghi `truncated`), trần số phần tử, đo ở B0. Run quét là best-effort: quá giờ thì `page: missing` và lập kế hoạch như D20/D21 (tiêu chí 9 đã có đường lùi: `checklist_page.py:143-171`).
2. Nuốt lỗi khi đưa artifact lên (`run_dispatch.py:196-207`): crop mất âm thầm. Giảm: trần số crop; màn hình hiện "không có ảnh" thay vì lỗi.
3. Hết hạn ảnh làm preview rỗng sau `retain_days`: chấp nhận được, quét lại thì có.
4. Trang đổi sau khi quét làm bản đồ cũ. `score` đã bảo đảm không báo đạt sai (mục 5.3); người duyệt thấy doc `scanned_at`.
5. Lỗ hổng `page.request` (7.3): không phụ thuộc phương án này, nhưng link hỏng làm lộ rõ nó.
6. Chữ trên trang (và tên request/tên trường) là dữ liệu bên thứ ba gửi cho model: hàng rào đã có (khối không tin cậy, schema đóng, `harden`, người duyệt); thêm khối mới phải nằm trong cặp `<<<UNTRUSTED_…>>>` riêng và không đóng được bằng chữ của trang (như D20: `agents/prompts/checklist_analysis.py:160-166`).
7. Đổi schema bridge ⇒ ba service Python build lại cùng nhau; chạy với Claude thật chưa được kiểm trong repo (memory ghi prompt v2 trước đây chưa chạy Claude thật; D20/D21 đã đo thật nhưng v7 chưa).
8. Thay đổi D16 (run tìm phần tử không tự chạy): phải đi qua ADR và user, xem ASK_PM-2.
9. Hash: thêm khoá `element` vào plan mới đổi hash của kế hoạch *mới* (không đổi kế hoạch đã lưu); các test có hash cứng (`tests/test_checklist_*`) cần rà.
10. Phần tử trùng tên trong cùng landmark vẫn không tách được (giới hạn D21); bản đồ đánh `unique=false` và Claude không chọn được; dòng đó xuống agent/manual như nay.

### Khối câu hỏi cho PM

ASK_PM
- question: Phần tử không có tên (nút mũi tên slide, nút chỉ có icon) có được phép "không gắn được" ở v1 không? Phương án (b) không diễn tả được chúng bằng `TargetRef`; muốn gắn được thì phải cho phép một locator do nền tảng sinh (không phải mô tả), một thay đổi vào nguyên tắc "mô tả, không CSS".
  context: `packages/contracts/src/auto_at/contracts/checklist_analysis.py:143-173` (`TargetRef`, `is_empty`), `checklist_renderer.py:114-139` (`locator_code`)
  blocked_on: thiết kế bản đồ (4.2) và phạm vi B1-B3
- question: Chuyển tự động `analyzed → resolved` khi mọi dòng check đã gắn có được không? ADR-049 D16 đang ghi "run tìm phần tử không tự chạy khi mở trang hay sau khi lưu"; ở đây không có run tìm phần tử nào nhưng người dùng không còn bấm bước nào trước khi duyệt, và `count == 1` đến từ lần quét (trước đó vài phút) chứ không phải lần đo ngay trước khi duyệt.
  context: `docs/adr/049-checklist-driven-testing.md:142`, `checklist_resolve.py:355-357`, `checklist_execution.py:328-337`
  blocked_on: B4 (mục 5.2)
- question: Kiểm tra "link hỏng" làm đến đâu ở v1? Chỉ ghi `href`, và kiểm `href` không rỗng/`#`; hay cần gọi request tới địa chỉ link để lấy trạng thái. Cách sau cần một đường gửi request qua guard origin (hiện `context.route` không bao `APIRequestContext`, xem 7.3) và với link ra ngoài origin được phép thì vi phạm "chỉ đọc, không gửi tới trang ngoài danh sách".
  context: `workers/playwright/src/origin-guard.cjs:27-30`, `workers/playwright/src/contract.ts:107-139`
  blocked_on: B6 (kiểm tra mới thứ ba)
- question: Thời hạn giữ ảnh cắt: 30 ngày (mặc định `ArtifactPolicy`) có chấp nhận không, và trần số crop mỗi viewport (đề xuất 120)? Ảnh có thể chứa dữ liệu hiển thị trên trang production.
  context: `packages/contracts/src/auto_at/contracts/execution.py:62`, `apps/control-plane/application/checklist_page.py:50`
  blocked_on: B2/B7 (chính sách artifact của run quét)
- question: `checklist_page_wait_seconds` (90 giây, tính từ lúc tạo run) có tăng lên 150 giây cho run quét không? Một run có thể chiếm 65 giây ở worker, cộng hàng đợi.
  context: `apps/control-plane/config.py:156`, `workers/playwright/src/execute.ts:37`
  blocked_on: B2

NEEDS_USER_INPUT
- Đo thực tế trên mongchiton.vn (B8): cần user đồng ý riêng cho lần quét mobile và các dữ kiện mới (hover, chụp ảnh, ghi request/status/trường). Khảo sát này không đụng trang nào.

## Việc đã kiểm và không có thay đổi
Database: không đụng trong khảo sát. File sửa/tạo/xoá: không có (chỉ ghi REPORT này và `.log`). Không có process nền nào được mở.

GRAPH_UPDATE
- graph đã cập nhật: không cần — khảo sát chỉ đọc, không thêm/xoá file, không đổi quan hệ import
- file mới đã đưa vào graph: (không có)
- hgraph check --changed: không chạy (không thay đổi mã). Ghi chú cho phase B1: hgraph không thấy người import `packages/contracts/src/auto_at/contracts/checklist_analysis.py` (impact trả 0); khi thực hiện cần `hgraph add checklist-upload application/checklist_scan.py application/checklist_map.py <migration>` rồi `hgraph sync checklist-upload --apply`.
