STATUS: DONE

# Khảo sát BE — tải checklist, phân tích, duyệt, chạy, xuất xlsx

CONTEXT_CHECK
- conventions: `AGENTS.md` (đọc nguyên văn: Code organization rules, Required checks, Boundaries); `docs/code-standards.md` (chỉ là mục lục trỏ về AGENTS.md; không có `docs/api-conventions.md` trong repo)
- graphs: `agent-task-draft`, `vision-agent-loop` (qua `hgraph impact`), `playwright-vision-worker`; `domain/authorization.py` và `application/generation_policy.py` không thuộc graph nào. Chưa có graph nào phủ "checklist" → đề xuất lập graph mới `checklist-upload` ở phase cuối.
- blast radius (hgraph impact, depth 2): `routes/generation.py` phụ thuộc 11 file, bị phụ thuộc 0; `application/generation.py` 5 / 0; `contracts/generation.py` 1 / 0; `workers/playwright/src/execute.ts` 2 / 4 (contract.spec.ts, vision-integration-server.ts, observability.spec.ts, server.ts); `domain/authorization.py` 0 / 0 (không graph); `main.py` 12 / 0.

Không có CONVENTION_ISSUE chặn. Ghi chú: routes hiện tại tự gọi `create_session_factory` ngay trong route (ví dụ `api/v1/routes/generation.py:330`, `vision.py:430`), trái chữ AGENTS.md "routes không gọi database". Route mới nên đi qua use case ở `application/` thay vì chép pattern đó.

Mọi mệnh đề dưới đây có file:line đã mở đọc. Chỗ nào là ước lượng hoặc chưa đo thì ghi rõ.

---

## Phát hiện ngoài danh sách phiên chính đưa

1. **35 trong 196 dòng kiểm không có `content` (cột D) ở dòng đó.** Ví dụ E31=Google Play, E32=APK, E33=Giả lập, D để trống (ô D gộp dọc, giá trị nằm ở dòng đầu của vùng gộp). Parse phải kéo xuống cả cột D, không chỉ B/C. Nên dùng danh sách `<mergeCells>` (53 vùng) để kéo xuống, không kéo xuống mù, vì ô trống không gộp là trống thật. (`input/home-sheet.txt`; đếm bằng grep: 196 dòng có F=`Không có/Sai`, 35 dòng không có D.)
2. **Mọi ô F/G đều đã điền sẵn "Không có/Sai"** (196/196, grep). Sheet không chứa chữ "Đạt" hay "Pass". Bản xuất không thể coi "giữ nguyên ô" là "chưa chạy". Phải chốt (xem ASK_PM) chuỗi ghi cho từng trạng thái.
3. **Workbook thật có 13 sheet, 47 entry zip, `sharedStrings.xml` 184 KB, `xl/persons/person.xml`, rels có hyperlink/drawing** (đầu ra `dump_xlsx.py`). Sheet Home là `sheet1.xml`, `dim=None`, 1143 hàng `<row>` (phần lớn trống). Yêu cầu "giữ nguyên mọi ô/sheet khác" nghĩa là chỉ vá một sheet.
4. **Validator nguồn spec chặn theo từ, kể cả trong chuỗi ký tự.** `execution.py:13-18` chặn `\b(process|fetch|Function|Worker|fs|net|tls|dns|vm|cluster|...)\b`. Chạy thật: spec chứa `page.route`, `setViewportSize`, `hover`, `toHaveCSS`, `page.clock.install`, `test.use({viewport})`, `page.evaluate(() => getComputedStyle(...))` đều **qua**; nhưng `getByText('net')`, `'Quy trình process'`, `'fetch'` đều **bị từ chối**. Checklist tiếng Việt và nội dung "label" có thể chứa các từ này (ví dụ "process", "net"). Cách xử lý: renderer thoát ký tự đầu của từ bị cấm thành `\uXXXX` trong literal. Về lý thuyết regex không còn khớp `fetch` liền nhau; **tôi chưa kiểm được bằng lệnh** vì ca thử của tôi lẫn từ `net` trần. Cần unit test riêng ở phase renderer.
5. **Origin guard bị bypass nếu spec gọi `route.continue()`.** `origin-guard.cjs:26` đăng ký `context.route("**/*")` trước; `page.route` trong spec đăng ký sau nên chạy trước. Nếu handler của spec gọi `route.continue()` thì request không qua guard. Template renderer phải dùng `route.fallback()` cho request không giả lập (renderer sinh, model không viết, nên kiểm bằng test renderer).
6. **Giới hạn thời gian của một run:** `execute.ts:265` timeout mỗi test 60 s; `execute.ts:288` chờ cả file 65 s; transport control-plane→worker `infrastructure/runners.py:31` timeout 90 s. Một spec chứa toàn bộ 340 test (170 dòng check × 2 viewport) **không thể** chạy trong một run. Phải chia lô (xem mục f).
7. **Provider sinh test không có `claude_cli`.** `GenerationProviderPolicy.provider` là Literal `codex_cli | huggingface | openrouter` (`contracts/codex_generation.py:13`). `claude_cli` chỉ nằm ở nhóm provider vision/exploration (`agents/shared/vision_providers.py:8,31`) và agent_loop. Contract bridge sinh test còn ghim `model: Literal["gpt-6-luna"]`, `kind: text|vision`, `input_bytes ≤ 100_000`, output là union `GeneratedTestPlannerOutput | VisionGroundedPlannerOutput` (`codex_generation.py:27-40, 64`). Giả định "claude_cli qua bridge" của phiên chính **không đúng cho đường generation hiện có**.

---

## a. Upload file

- Hiện **chưa có route nhận file upload**. `grep UploadFile|File(|multipart` trong `apps/control-plane`: không có hit nào cho route; các hit `multipart` ở `agents/vision/temporary_images.py:98-103,221` là gọi Google Drive đi ra, không liên quan.
- `python-multipart` **đã có trong `uv.lock`** (`uv.lock:486` là dependency của fastapi[standard], `uv.lock:1505` là gói). `pyproject.toml:14` khai `fastapi[standard]`, nên `UploadFile` dùng được, không thêm dependency, không đổi lock. Không có dòng `python-multipart` trong `pyproject.toml` (phụ thuộc bắc cầu).
- Kho artifact không dùng được nguyên trạng: `RustFSArtifactStore.put_verified` (`infrastructure/artifacts/rustfs.py:38-61`) gọi `_validate_key` (`:258-265`) buộc key chứa `/runs/` và `/artifacts/`; `read_verified_bytes` cần `ArtifactRecord` có `run_id` (`:63-82`, `:246-255`). Tiền lệ có sẵn để thêm key kiểu khác: `write_replay_frame`/`read_replay_frame` (`:84-117`, `:201-217`) dùng schema key riêng `tenants/{t}/vision-explorations/{id}/states/...` với kiểm key và checksum. Đề xuất thêm `put_checklist_source`/`read_checklist_source`/`delete_checklist_source` với key `tenants/{tenant}/checklists/{upload_id}/source.bin`, cùng kiểu kiểm sha256 + ContentLength + Metadata (ladder: nhân bản mẫu `write_replay_frame`, không đụng `put_verified`).
- Kích thước: `artifact_upload_max_bytes` mặc định 100 MB (`config.py:146`) là hạn cho artifact của worker; không nên dùng chung. Thêm `checklist_upload_max_bytes` (đề xuất 5 MB) vào `config.py` (chỗ duy nhất đọc env) và chặn ở route bằng đọc theo khối (không `await file.read()` hết).
- Retention: `ArtifactModel.retention_until` (`models.py:568-577`) + `ExpireArtifacts` (`application/artifact_retention.py:19-37`) chỉ quản artifact gắn run. Replay frame và debug evidence có retention riêng (`config.py:101,107`, `application/vision_debug_retention.py`). File checklist là dữ liệu của user, chưa có chính sách giữ. AGENTS.md:76 yêu cầu hỏi user về "production data retention period" (xem ASK_PM Q4).

## b. Parse xlsx/csv bằng stdlib, và ghi lại xlsx

Đọc (khả thi, `input/dump_xlsx.py` đã chứng minh với workbook thật: zipfile + ElementTree):
- Rủi ro cần xử lý ở parser thật:
  - `sharedStrings.xml`: chuỗi rich text (`<r><t>`) phải nối tất cả `<t>`; script mẫu đã làm (`dump_xlsx.py:36-37`). Có thể 184 KB đọc hết vào RAM, chấp nhận được; vẫn chặn theo kích thước.
  - `t="inlineStr"`, `t="str"` (kết quả công thức), `t="b"`, `t="e"`, số: đọc `<v>` đã lưu, **không bao giờ tính công thức**. Ô có `<f>` thì gắn cờ `has_formula` và dùng giá trị cache; hiển thị dạng văn bản.
  - Ô gộp: lấy từ `<mergeCells>` (53 vùng ở Home), kéo xuống giá trị ô đầu cho B/C/D (mục phát hiện 1).
  - Tên sheet → đường dẫn qua `workbook.xml` + `workbook.xml.rels` (`dump_xlsx.py:44-54`), không đoán `sheetN.xml`. Sheet ẩn (`state`) cần hiển thị cờ.
  - Số hàng `<row>` trống rất lớn (1143 hàng, ~1000 trống): cắt ở hàng cuối có dữ liệu.
- Đầu vào không tin cậy:
  - Zip bomb: duyệt `infolist()` **trước** khi giải nén; từ chối khi tổng `file_size` > hạn (đề xuất 50 MB), một entry > 20 MB, > 500 entry, tỉ lệ nén > 100. Đọc có giới hạn byte, không tin `file_size` trong header (đọc `z.open().read(limit+1)`).
  - Từ chối: header không phải `PK\x03\x04` (OLE/mã hoá), có `xl/vbaProject.bin`, content type macro (`.xlsm`/`vnd.ms-excel.sheet.macroEnabled`), `xl/externalLinks/`, XML chứa `<!DOCTYPE`/`<!ENTITY` (kiểm bytes trước khi parse; expat của Python 3.12 đã có giới hạn khuếch đại nhưng chặn rõ ràng vẫn rẻ).
  - Tên entry có `..` hoặc đường dẫn tuyệt đối: không bao giờ ghi ra đĩa theo tên entry (đọc vào bộ nhớ).
  - Đầu ra tới trình duyệt/LLM: chuỗi là dữ liệu, thoát khi hiển thị (dashboard React), đặt trong khối ngăn cách "untrusted" khi đưa vào prompt (mẫu có ở `agent_loop.py` prompt, mục README `prompts/README.md:10`). Output model là schema đóng nên injection không tạo được loại hành động mới.
  - CSV: stdlib `csv`, giới hạn số dòng/cột/ô, tự nhận BOM/UTF-8; khi xuất CSV thì tiền tố `'` cho ô bắt đầu bằng `= + - @`.

Ghi bản xuất xlsx (khả thi nhưng có ba bẫy):
- Không dùng `ElementTree` để ghi lại XML sheet. ET đổi tiền tố namespace thành `ns0` và bỏ khai báo namespace chỉ được `mc:Ignorable` tham chiếu, Excel hay báo file hỏng. Vá **ở mức chuỗi**: tìm `<c r="F12" ...>...</c>` bằng regex neo theo `r="F12"` và thay phần ruột. 1 sheet, vài trăm ô, chi phí không đáng kể.
- Ô F/G đã tồn tại với `t="s"` (chuỗi shared). Ghi giá trị mới bằng `t="inlineStr"><is><t>…</t></is>` giữ nguyên thuộc tính `s=` (style), không đụng `sharedStrings.xml` (bên chỉnh `count/uniqueCount` là chỗ dễ sai). Excel mở `inlineStr` bình thường và chuyển thành shared khi lưu. Ô chưa tồn tại (nếu có hàng thiếu ô G) cần chèn `<c>` đúng thứ tự cột trong `<row>`; kiểm tra bằng test với fixture.
- Giữ "mọi phần khác": copy nội dung mọi entry khác nguyên vẹn (cùng bytes sau giải nén; `zipfile` không sao chép raw nên bytes nén có thể khác, chỉ ảnh hưởng checksum zip, không ảnh hưởng nội dung). Cần giữ thứ tự entry, `[Content_Types].xml` đứng đầu. Test chấp nhận: so sánh bytes giải nén của mọi entry khác `sheet1.xml`, và so sánh toàn bộ ô khác trong `sheet1.xml`. Không chạm `calcChain.xml` (workbook này không có), vì chỉ ghi giá trị không phải công thức.
- Sheet đích có data validation (dropdown F/G) hay không: **tôi không đọc xlsx gốc nên chưa biết**. Ghi chuỗi ngoài danh sách không làm hỏng file nhưng Excel sẽ hiện cảnh báo khi người dùng sửa ô.

## c. Phân tích bằng LLM

- Đường có sẵn: `GenerationPolicies` (`application/generation_policy.py:17-81`): policy theo tenant, provider `codex_cli`/`huggingface`/`openrouter`, `text_transfer_accepted` là **consent chuyển text tới provider** (`contracts/codex_generation.py:14-24`; cập nhật yêu cầu `MANAGE_TENANT` và provider phải cấu hình, `generation_policy.py:63-68`; có audit `generation.policy.updated`, `:75-80`). Vậy consent truyền text đã có sẵn, dùng lại được cho dữ liệu checklist (text, không ảnh).
- Dữ liệu checklist vào prompt là văn bản QC (nội dung, nhãn). Chưa thấy PII, nhưng ô có thể chứa URL Confluence nội bộ (cột H, `home-sheet.txt:151`). Cột H (ghi chú) nên **không** gửi. Cột đã dùng để phân loại: A-E. Chạy qua `redact_generation_request` (`generation.py:85-89`) là mẫu từ chối dữ liệu có thông tin xác thực.
- Giới hạn: `agent_generation_max_requests_per_minute=10` (`config.py:53`); bridge sinh test chạy tuần tự dưới khoá consumer (`codex_generation_bridge.py:14-20`); mỗi job `deadline ≤ 120 s`, `input_bytes ≤ 100_000`, `max_output_bytes ≤ 65_536` (`codex_generation.py:27-40`). 196 dòng × (khoảng 150 byte vào, 150-250 byte ra) ≈ 30 KB vào, 30-50 KB ra: sát trần 65 KB, nên **chia lô theo "Khu vực" ≤ 30-40 dòng/job**. Ước lượng số job: 5-8. Chưa đo thời gian thực.
- Cách tái dùng, hai lựa chọn:
  1. Dùng `huggingface`/`openrouter` qua `agents/generation/planner.py` (`plan_test`, `:106`) với prompt mới. Không cần đổi contract bridge. Phụ thuộc cấu hình provider của tenant.
  2. Mở rộng bridge sinh test (Codex): thêm `kind="checklist"` + output type mới vào `CodexGenerationJob`/`CodexGenerationResponse` (`codex_generation.py:27,64`) + `prompt_version` Literal. Là đổi contract riêng tư của bridge (phiên bản `generation-v1` → cần quyết version). Chỉ Codex; `claude_cli` vẫn không dùng được trừ khi mở thêm provider cho generation (đổi Literal và `claude_process.py:260` đang chỉ nhận kiểu job khác).
  - Khuyến nghị: bắt đầu bằng đường 1 (không đổi contract bridge); đường 2 sau khi user muốn Codex. Dù theo đường nào, "claude_cli" không phải mặc định như phiên chính nghĩ. Cần user chốt (ASK_PM Q1).
- Giảm gọi model (ladder: tái dùng trước): 196 dòng lặp rất nhiều ("hover vào item thì con trỏ chuột có dạng bàn tay không?" xuất hiện hàng chục lần). Có thể chuẩn hoá nội dung và dùng bảng luật xác định (regex tiếng Việt) làm tiền phân loại, model chỉ xử lý phần dư; đồng thời cache theo hash nội dung đã chuẩn hoá. Là tối ưu tuỳ chọn, không bắt buộc cho phase đầu.
- Prompt: file mới `agents/prompts/checklist_analysis.py` (hằng số `PROMPT_VERSION = "checklist-analysis-v1"`), thêm một hàng vào `agents/prompts/README.md`. Caller không hard-code chuỗi.
- Đề xuất contract đóng, file mới `packages/contracts/src/auto_at/contracts/checklist.py` (không sửa `generation.py` để blast radius = 0):

```python
Viewport = Literal["desktop", "mobile"]
CheckKind = Literal["text_present", "link_target_blank", "cursor_on_hover", "style_on_hover",
                    "attribute_literal", "viewport_visible", "network_state", "seo_meta",
                    "url_slug", "carousel_autoplay"]          # catalog đóng, mở rộng = đổi version

class TargetRef(BaseModel):            # model chỉ MÔ TẢ; xem mục d
    description: str                   # "logo ở header" (max 200)
    strategy: Literal["role", "text", "alt", "label", "literal_id"] | None
    role: str | None; name: str | None; text: str | None
    literal_id: str | None             # chỉ từ chuỗi có trong ô checklist, kiểm bằng regex

class RowPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    row_no: int                        # số dòng gốc
    klass: Literal["check", "agent", "manual"]
    check_kind: CheckKind | None
    params: dict[str, str | int | bool]   # whitelist theo check_kind, validate bằng model_validator
    target: TargetRef | None
    viewports: list[Viewport]
    agent_task: str | None             # chỉ khi klass == "agent"
    manual_reason: str | None
    confidence: float

class ChecklistAnalysis(BaseModel):
    contract_version: Literal["v1"] = "v1"
    prompt_version: str; rows: list[RowPlan] = Field(max_length=500)
    # validator: mỗi row_no đúng một lần, đủ tập row_no nhận vào; klass↔check_kind↔params khớp
```
  Output sai schema, thiếu dòng, trùng dòng, hoặc `klass="check"` không có `check_kind` hợp lệ → từ chối cả lô và retry bounded (`max 1-2`), dòng không phân loại được → `manual`, không bao giờ mặc định `check`.

## d. Vấn đề locator

Sự thật trong repo:
- ADR-047 Q2: "Selector không do model viết" (`docs/adr/047-...md:124,141`); `vision_source_renderer.py:1` và `locator_expression` (`:18-33`) dựng từ `VisualLocatorDescriptor` đã xác minh (role+name exact, label, test_id, css có scope).
- Quan sát DOM của worker: `observeDom` (`workers/playwright/src/vision-dom.ts:108`), `verifySnapshotTarget` (`:434`), `resolveDomTarget` (`:446`). Snapshot chỉ có role/name/state; không có `id`/`class`/giá trị CSS (`getComputedStyle` dùng nội bộ cho khả kiến/opacity, `:66,159,175`). Viewport worker ghim 1280×720 (`vision-operations.ts:158,849,882`).
- `VisionGroundedPlannerOutput` (`contracts/generation.py:155-164`) là mẫu "model chọn tham chiếu bất biến, không viết selector".

Phương án:

| | Mô tả | Ưu | Nhược |
|---|---|---|---|
| (i) model chỉ mô tả, ground bằng DOM của worker, model chọn ID ứng viên | Bước ground chạy trên URL đích mỗi viewport, liệt kê ứng viên (role, name, text, href, id, vị trí), model chọn `candidate_id`; renderer dựng locator từ ứng viên | Đúng nguyên tắc Q2; locator đã xác minh duy nhất | Việc lớn: thêm thao tác worker mới có tham số viewport (đổi `contracts/vision_worker.py` và `vision-operations.ts`), thêm vòng gọi model thứ hai; ID ứng viên chỉ sống trong một snapshot |
| (ii) model đề xuất `role/name/text`, renderer dựng `getByRole(...)`; runner: 0 hoặc >1 khớp = **lỗi chạy**, không phải fail | Không đổi worker; sinh spec xác định; mọi sai lệch lộ ra thành "lỗi chạy" | Trái chữ Q2 (selector xuất phát từ model), rủi ro khớp nhầm phần tử (ví dụ `name` "logo" khớp ảnh khác) cho kết quả đạt/không đạt trên phần tử sai | Cần giảm rủi ro khớp nhầm bằng bước (iii) bên dưới |
| (iii) = (ii) cộng bước "resolve" chỉ-đọc trước khi duyệt | Spec xác định chạy một lần, mỗi target ghi `{count, accessible name, tag, outerHTML cắt 200 ký tự, bbox}` vào file đính kèm (`testInfo.attach`), nằm trong `test-results` nên `execute.ts:302-305` đã thu thành artifact | Người duyệt **thấy phần tử được khớp** trước khi duyệt: duyệt người là rào chắn thật; không đổi worker/contract | Thêm một run resolve (chỉ đọc, không verdict) trước bước duyệt; resolve cũng phải chạy 2 viewport |
| (iv) agent_loop ground target | Dùng engine agent | Tái dùng được | Agent không có hover và snapshot không có id/class (`codex_bridge.py:418`, `:105-121`); chậm, đắt, bất định; **không khuyến nghị** |

Khuyến nghị: **(iii)** cho phase đầu. Lý do: không đổi worker/contract, giữ mọi verdict xác định, đưa phần tử thực tế cho người duyệt. Ghi vào ADR mới rằng Q2 được nới có chủ đích: model đề xuất mô tả, người duyệt xác nhận phần tử đã resolve, runner coi không tìm thấy/mơ hồ là lỗi chạy. Nếu user muốn giữ nguyên Q2 chữ-theo-chữ thì chọn (i), tốn thêm một phase worker.

Check id/class (F12): giá trị `id`/`class` đã ghi **nguyên văn trong ô** (ví dụ `home-sheet.txt:90`: `<button id="Apk" class="relative bg-apkButton2 link-button w-[122px] ...">`). Trích **bằng regex xác định** (không do model), chuẩn hoá: id, tập token class, tag. Spec: locator `[id="Apk"]` (dùng `getByRole` không được vì cần id), kiểm `toHaveAttribute('id', 'Apk')` và từng token class bằng `toHaveClass(new RegExp(...))` đã thoát. Không tìm thấy phần tử với id đó = **fail đúng nghĩa** (checklist yêu cầu đúng id). Ca này dùng `strategy="literal_id"` và là ngoại lệ hợp lệ với Q2 vì giá trị đến từ tài liệu người dùng, không từ model; validator chỉ chấp nhận id nếu chuỗi đó xuất hiện nguyên văn trong ô nguồn.

`page.route` cho "loading / [] / lỗi": spec hợp lệ về validator (mục phát hiện 4). Vấn đề không phải kỹ thuật mà là **endpoint nào** để chặn. Checklist chỉ nói "khi data trả về []". Cần pattern URL API; resolve step có thể ghi các request XHR/fetch của trang (`page.on('request')`) để người duyệt chọn. Nếu không chọn được thì dòng thành `manual`. Nguy cơ cao nhất của phần "network_state"; khuyến nghị đưa sau, không vào phase đầu.

Loại check nên vào catalog đợt đầu (độ chắc chắn cao): `text_present`, `link_target_blank` (kiểm `href` + `target=_blank`; **không click** để không rời trang production), `cursor_on_hover` (`hover()` + `toHaveCSS('cursor','pointer')`), `style_on_hover` (so `getComputedStyle` trước/sau hover bằng `evaluate`; kết quả "có đổi" chứ không phải "đúng thiết kế"), `attribute_literal`, `viewport_visible`. Chưa chắc: `network_state`, `carousel_autoplay` (`page.clock` có sẵn trong Playwright pinned 1.50.1, `workers/playwright/package.json:13`, nhưng nếu trang cuộn bằng animation CSS thì cần thiết kế riêng), `seo_meta`/`url_slug`.

Các dòng "đúng theo thiết kế" (D10, D25, D26...) = `manual` (đối chiếu Figma, ngoài phạm vi).

## e. Duyệt

- Tái dùng `generated_test_drafts`/decision **không hợp** cho bảng 196 dòng:
  - `generated_test_drafts.planning_request_id` UNIQUE (`models.py:528-530`) và `DecideGeneratedDraft` tạo **một** test case + **một** run mỗi draft (`application/generation.py:311-331`, `linked_run_id` đơn). Một draft mỗi (dòng × viewport) = 340 draft, 340 quyết định: không dùng được cho người.
  - `PlanningProvenance` có `extra="forbid"` (`contracts/generation.py:128-143`); chỉ đánh dấu loại draft mới bằng cách đổi contract chung, và `is_agent_task_draft` (`application/generation.py:48-50`) khoá vào `agent_trace_source`.
  - Đối tượng người duyệt là **bảng phân tích** (phân loại, tham số, phần tử đã resolve), không phải mã nguồn spec.
- Đề xuất: bảng duyệt mới `checklist_approvals` (mục h). Quyết định bất biến, gắn `plan_hash` (hash chuẩn hoá của `RowPlan` đã chốt); mọi sửa sau duyệt đổi hash → phải duyệt lại. Tái dùng nguyên các mảnh: kiểm origin bằng `ProjectExecutionPolicy.allows` (`application/generation.py:84-86`, `:261`), tạo test case + run bằng `TestCaseModel` + `CreateRun`/`CreateRunCommand` (`generation.py:311-331`), `AuditEvent`.
- Q7 áp dụng: model đề xuất ⇒ người duyệt cần `DECIDE_PROPOSAL` và khác người yêu cầu, theo mẫu `generation.py:259-263`, `routes/generation.py:360-368`. Ghi chú: `CONTRIBUTOR` không có `DECIDE_PROPOSAL` (`authorization.py:36-43`), `REVIEWER` có (`:44`); người dùng một mình (tenant_admin) tự upload rồi tự duyệt sẽ bị chặn bởi luật "khác người": xem ASK_PM Q3.
- Audit event đề xuất (mẫu `AuditEvent` của `generation.py:119-126`): `checklist.uploaded`, `checklist.parsed`, `checklist.analysis.requested`, `checklist.analysis.completed`, `checklist.analysis.failed`, `checklist.row.edited` (actor, row_no, before/after hash), `checklist.approved` / `checklist.rejected`, `checklist.run.started`, `checklist.run.completed`, `checklist.exported`. "Không có run nào trước duyệt" kiểm bằng: use case khởi chạy từ chối khi không có approval khớp `plan_hash`; test sẽ khẳng định cả `0` outbox event run trước duyệt.

## f. Thực thi và kết quả từng dòng

Đo/ước từ code: một run = outbox → worker; mỗi lần là `node playwright test` mới + khởi động chromium + tạo workspace (`execute.ts:250-286`) với trace/video/screenshot bật mặc định (`ArtifactPolicy` mặc định bật cả "on_success", `execution.py:62-70`). **Chưa có số đo trong repo** về thời gian một run; ước lượng của tôi 5-15 s mỗi run (spawn + launch) nên (i) = 340 run ≈ 30-85 phút tuần tự. **Đây là ước lượng, cần đo ở phase thử nghiệm.**

- (i) một run mỗi dòng × viewport: không cần đổi runner, kết quả từng dòng = verdict từng run (đã có). Nhược: 340 run, 340 bộ trace/video, bảng `test_runs`/`artifacts`/outbox phình, tốn lưu trữ (RustFS), chậm.
- (ii) một spec nhiều `test()` + JSON reporter: nhanh hơn nhiều, bằng chứng gom. Cần đổi `execute.ts:270` (`--reporter=line` → `--reporter=line,json`, kèm `PLAYWRIGHT_JSON_OUTPUT_NAME` trong `env` ở `:272-280`) và đọc JSON đưa vào `runner_metadata["tests"]`.
  - `TestExecutionResult.runner_metadata` là `dict[str, Any]` (`execution.py`, cuối file) và phía worker chỉ kiểm `isObject` (`workers/playwright/src/contract.ts:155`), nên **thêm khoá mới không đổi contract v1** và không cần bump `contract_version` (additive). Verdict tổng vẫn là exit code (`execute.ts:293`).
  - Phải chia lô vì trần 65 s/file và 90 s transport (mục phát hiện 6): ~15-20 test mỗi run (mỗi test ~1-3 s với trang production) ≈ 20-25 run toàn bộ thay vì 340. Cũng có thể thêm khoá cấu hình `timeout_ms` vào `PlaywrightTestSourceMode` (`extra="forbid"` ⇒ đổi contract cả `execution.py` lẫn `contract.ts`); **không khuyến nghị cho phase đầu**.
  - Viewport: trong cùng file dùng `test.describe('desktop', () => { test.use({ viewport: { width: 1280, height: 720 } }); ... })` và mobile `{width:390,height:844}`, `isMobile`/`hasTouch` tuỳ ngữ nghĩa; hợp lệ với validator. Hoặc tách lô theo viewport để run nào cũng chỉ một viewport (đơn giản hơn để lập báo cáo).
  - Phân biệt "Không có/Sai" với "lỗi chạy": đặt tên test `r{row_no}@{viewport}` để ánh xạ; lỗi tìm target (0/>1 khớp) ném `Error('AUTOAT_TARGET_UNRESOLVED')`; JSON reporter trả `error.message` nên parser phía control plane phân loại: assertion fail → "Không có/Sai"; message có `AUTOAT_TARGET_UNRESOLVED`, timeout hoặc lỗi khác → "lỗi chạy". Nếu `tests` thiếu (worker cũ, JSON hỏng) → toàn lô "lỗi chạy", không bao giờ suy đạt.
- **Khuyến nghị: (ii)** — lô theo (khu vực, viewport), ≤ ~15 test, `runner_metadata.tests`. Lý do: số run giảm 15 lần, bằng chứng gọn, không đổi contract. Run đi qua `CreateRun` cũ nên giữ idempotency/audit/outbox.
- Hệ quả mô hình: mỗi lô là một test case + run thật (`test_runs`), bảng kết quả dòng × viewport của checklist trỏ về `run_id` + tên test.
- Bằng chứng theo dòng: link tới artifact của run lô (`GET /runs/{id}/artifacts/{artifact_id}`, `routes/runs.py:534`), kèm tên test; trace theo test có trong bundle trace chung (video/trace chia theo test thuộc cùng `test-results`).

## g. Agent task

- Submit từ API: `POST /vision/explorations` (`routes/vision.py:363-394`), cần `Idempotency-Key`, `engine=agent_loop`, quyền `SUBMIT_GENERATION` (`application/vision.py:~39`), cờ `vision_agent_loop_enabled` (mặc định **false**, `config.py:60`; khi tắt trả "agent_loop engine is disabled", `application/vision.py:127-128`), bridge Codex/Claude online (`:130,141`). `task_intent` ≤ 4000 ký tự (`vision.py:~133` model `SubmitExplorationRequest`) và bị từ chối nếu chứa thông tin xác thực (`application/vision.py:88`).
- Đồng thời: không thấy giới hạn "một phiên" trong code control-plane (grep `max_active|concurrent` không có kết quả liên quan), nhưng thực tế tuần tự: bridge dùng khoá consumer, `vision_max_requests_per_minute=5` (`config.py:97`), `max_session_seconds=120` (`:95`), script vận hành chạy "one at a time" (`scripts/run_task_stability.py:8`). Số dòng `agent` chưa biết (thuộc kết quả phân tích), mỗi phiên vài chục giây đến vài phút → phải chạy nền tuần tự, có trạng thái, không trong một request.
- Gom kết quả: `ExplorationResponse.task_assessment` (`routes/vision.py:~172`, ADR-046, "advisory end-of-task report; never a test verdict"). Dòng checklist lưu `session_id` + bản chép gọn của assessment (status achieved/not_achieved/blocked, tóm tắt).
- Hiển thị: nhãn riêng "Gợi ý của agent: đạt / không đạt / bị chặn", **không** dùng nhãn Đạt/Không có/Sai và **không tự ghi vào cột F/G** của file xuất. Muốn thành verdict phải qua đường ADR-047 (draft từ phiên → người duyệt → run xác định): với dòng agent có thể có nút "tạo draft" dùng `POST /vision/explorations/{id}/test-draft` hiện có; không thuộc phase đầu. Agent chỉ chạy 1280×720 (`vision-operations.ts:158`) nên dòng agent chỉ có cột desktop; mobile = "cần người".
- F-A (`getByText` ghép nhiều phần tử) và F-B (409 evidence_expired với phiên chỉ goto, `domain/agent_task_trace.py:192`) là bug draft đang mở. Chúng chỉ ảnh hưởng nếu thêm "tạo draft từ dòng agent"; không chặn phase đầu.
- Điều kiện an toàn: allowlist origin áp dụng cho phiên (đã có trong submit); target mongchiton.vn production phải là chỉ-đọc, Target mode mặc định read-only (theo prompt `agent_loop.py` v3, `README.md:10`).

## h. DB: bảng tối thiểu

Head alembic hiện tại: **`c8d0e2f4a6b8`** (`uv run alembic heads` → một head). Migration mới `down_revision = "c8d0e2f4a6b8"`. Tất cả kế thừa `TenantRecord` (cột `tenant_id`, như `models.py:507`). Chỉ **bảng mới**, không ALTER bảng cũ, không backfill, không khoá bảng lớn, không downtime. Rollback: `downgrade()` drop theo thứ tự ngược FK.

| Bảng | Cột chính | FK / Index |
|---|---|---|
| `checklist_uploads` | id uuid PK; project_id uuid; filename varchar(255); content_type varchar(100); size int; sha256 char(64); storage_key text; created_by varchar(200); created_at timestamptz; retention_until timestamptz null; state varchar(32) (`stored`/`parsed`/`rejected`); reject_reason varchar(64) null | FK `projects.id`; index (tenant_id, project_id, created_at); unique (tenant_id, project_id, sha256) cho idempotency |
| `checklists` | id; upload_id; sheet_name varchar(200); column_map JSONB (A-H → vai trò); target_url text; state varchar(32) (`parsed`/`analyzing`/`analyzed`/`approved`/`running`/`done`); plan_hash char(64) null; created_by; created_at | FK `checklist_uploads.id`; unique (upload_id, sheet_name); index state |
| `checklist_rows` | id; checklist_id; row_no int; page/area/item/content/label text (đã kéo xuống ô gộp); orig_desktop/orig_mobile text; has_formula bool; plan JSONB null (`RowPlan` hiện hành); plan_source varchar(16) (`model`/`human`); edited_by varchar(200) null | FK `checklists.id`; unique (checklist_id, row_no) |
| `checklist_analyses` | id; checklist_id; provider; model; prompt_version; input_hash char(64); output JSONB (nguyên bản model, để audit); state; failure_reason text null; created_by; created_at | FK `checklists.id`; index (checklist_id) |
| `checklist_approvals` | id; checklist_id; plan_hash char(64); approved bool; decided_by varchar(200); reason text null; created_at | FK `checklists.id`; unique (checklist_id, plan_hash) (bất biến như `generated_test_decisions`, `models.py:542-549`) |
| `checklist_results` | id; checklist_id; approval_id; row_id; viewport varchar(8); status varchar(16) (`pass`/`fail`/`error`/`manual`/`not_run`/`agent_advisory`); run_id uuid null; test_name varchar(100) null; session_id uuid null (agent); detail JSONB (mã lỗi, assessment gọn); updated_at | FK `checklists`, `checklist_approvals`, `checklist_rows`; unique (approval_id, row_id, viewport); FK `test_runs.id` và `visual_exploration_sessions.id` nullable |

Người đọc: chỉ code mới + dashboard. Không service/job/report cũ đọc các bảng này. Bảng cũ dùng lại: `projects`, `project_execution_policies`, `test_cases`, `test_runs`, `artifacts`, `audit_events`, `outbox_events`, `visual_exploration_sessions`.

Ghi chú: model ORM thêm vào `infrastructure/persistence/models.py` (một file ~700 dòng, chấp nhận như hiện nay); repository mới `infrastructure/persistence/checklist_repository.py` (không nhồi vào `repositories.py` đã lớn).

Database: **mới 6 bảng, không đụng bảng cũ.**

## i. Tenancy / RBAC

Không cần quyền mới (`domain/authorization.py:19-28`). Mapping:

| Hành động | Quyền | Ai có |
|---|---|---|
| Upload, parse, phân tích, sửa bảng | `SUBMIT_GENERATION` (cùng quyền submit exploration `application/vision.py:~39` và sinh test) | contributor, project_admin, tenant_admin |
| Duyệt / từ chối | `DECIDE_PROPOSAL`, người duyệt ≠ người upload (Q7) | reviewer, project_admin, tenant_admin; service bị chặn (`authorization.py:108-115`) |
| Khởi chạy sau duyệt | `CREATE_RUN` + approval khớp `plan_hash` | contributor+, service có `CREATE_RUN` nhưng bị chặn bởi điều kiện approval |
| Xem kết quả, xuất xlsx | `READ` (xuất tải về qua route có tenant/project scope; `actor_for_tenant(principal, tenant_id, project_id)`) | mọi vai |
| Đổi provider/consent | `MANAGE_TENANT` (đã có, `generation_policy.py:63`) | tenant_admin |

Lỗi dùng cùng mẫu 404 "resource not found" của `AuthorizationError` để tránh dò tenant. Route ghi dùng `require_csrf` (`api/v1/dependencies/authorization.py:99`, mẫu `vision.py:398`).

## j. File BE bị ảnh hưởng

Ladder: tái dùng repo → stdlib → native → dependency đã cài → viết mới.

| File | Tạo/Sửa | Lý do | Ladder (chỗ đã tìm để tái dùng) |
|---|---|---|---|
| `packages/contracts/src/auto_at/contracts/checklist.py` | tạo | `RowPlan`, `ChecklistAnalysis`, `CheckKind` đóng | Mẫu `VisionGroundedPlannerOutput` (`contracts/generation.py:155`), `extra="forbid"` |
| `apps/control-plane/domain/checklist.py` | tạo | Luật thuần: chuẩn hoá hàng, hash `plan_hash`, bảng tra trạng thái dòng × viewport, quy tắc lớp | Mẫu `domain/agent_task_trace.py`, `domain/proposals.py` |
| `apps/control-plane/application/checklist_xlsx.py` | tạo | Parse + vá xlsx/csv bằng stdlib | `input/dump_xlsx.py` (zipfile + ET); không dependency mới |
| `apps/control-plane/application/checklist.py` | tạo | Use case: upload, parse, phân tích, sửa, duyệt, khởi chạy, gom kết quả, xuất | Mẫu `application/agent_task_draft.py:136-241` (tạo bản ghi + audit), `generation.py:311-331` (test case + `CreateRun`) |
| `apps/control-plane/application/checklist_renderer.py` | tạo | Dựng spec xác định từ `RowPlan` đã duyệt; thoát chuỗi cấm; chỉ `route.fallback()` | `application/vision_source_renderer.py:12-33` (`literal` ensure_ascii) và `agent_task_renderer.py` |
| `apps/control-plane/agents/checklist/analyzer.py` | tạo | Gọi provider, parse schema, retry có giới hạn | `agents/generation/planner.py:59-115` (`parse_planner_response`, `plan_test`) |
| `apps/control-plane/agents/prompts/checklist_analysis.py` | tạo | Prompt + `PROMPT_VERSION` | Bắt buộc theo AGENTS.md:31 |
| `apps/control-plane/agents/prompts/README.md` | sửa | Thêm hàng và version | AGENTS.md:31 |
| `apps/control-plane/infrastructure/artifacts/rustfs.py` | sửa | `put/read/delete_checklist_source` | Mẫu `write_replay_frame` (`:84-117`) |
| `apps/control-plane/infrastructure/persistence/models.py` | sửa | 6 model mới | `models.py:507-549` |
| `apps/control-plane/infrastructure/persistence/checklist_repository.py` | tạo | Truy vấn theo tenant | Mẫu `codex_bridge_repository.py` |
| `migrations/versions/<rev>_add_checklist_tables.py` | tạo | Bảng mới, `down_revision="c8d0e2f4a6b8"` | Mẫu `migrations/versions/c8d0e2f4a6b8_agent_task_assessment.py` |
| `apps/control-plane/api/v1/routes/checklists.py` | tạo | Upload multipart (`UploadFile`, có sẵn), phân tích, sửa, duyệt, chạy, kết quả, xuất | Mẫu `routes/vision.py:363` (Idempotency-Key, csrf) |
| `apps/control-plane/api/v1/router.py` | sửa | Đăng ký router | (đã nằm trong cây import của `main.py`) |
| `apps/control-plane/config.py` | sửa | `checklist_upload_max_bytes`, hạn zip, retention | `config.py:146` |
| `apps/control-plane/application/generation_events.py` (hoặc event mới) | sửa/tạo | Xử lý nền phân tích và chạy lô (không trong request) | Mẫu outbox `generation.py:131-145`, consumer `generation_events.py:59` |
| `workers/playwright/src/execute.ts` | sửa | `--reporter=line,json`, đọc JSON → `runner_metadata.tests` | `execute.ts:270,295-298`; blast: 4 file phụ thuộc, test `contract.spec.ts` |
| `workers/playwright/src/contract.ts` | không sửa | `runner_metadata` chỉ kiểm `isObject` (`:155`) | |
| `packages/contracts/.../execution.py` | không sửa | v1 giữ nguyên | |
| `tests/test_checklist_*.py` | tạo | Xem phase | Mẫu `tests/test_agent_task_draft*.py` |

Caller hàm bị đổi chữ ký: **không đổi chữ ký hàm nào hiện có** (chỉ thêm). `execute.ts` đổi hành vi ghi `runner_metadata` (thêm khoá), không đổi kiểu.

Test hiện có phủ vùng: `tests/test_agent_task_draft*.py`, `test_generation_*`, `workers/playwright/src/contract.spec.ts`. Chưa có test cho upload, xlsx, JSON reporter của worker.

## k. Chia phase BE và rủi ro

| Phase | Mục tiêu | File sở hữu | Phụ thuộc |
|---|---|---|---|
| B1 | Parse xlsx/csv an toàn + bảng + upload + lưu RustFS; không LLM | `checklist_xlsx.py`, `domain/checklist.py`, `contracts/checklist.py` (phần dòng), models + migration, `rustfs.py`, `routes/checklists.py` (upload/parse/list), config. Fixture xlsx tổng hợp nhỏ (có ô gộp, shared string, inline, công thức, zip bomb) | không |
| B2 | Phân tích bằng LLM + sửa bảng + prompt | `agents/checklist/analyzer.py`, prompt + README, `ChecklistAnalysis`, use case phân tích + chỉnh sửa, audit | B1; quyết Q1 |
| B3 | Renderer xác định + bước resolve (chỉ đọc) + worker JSON reporter | `checklist_renderer.py`, `execute.ts`, parser `runner_metadata.tests` | B2; cần chạy thử trên fixture có lỗi cố ý |
| B4 | Duyệt + khởi chạy lô + gom kết quả dòng × viewport + bằng chứng | use case duyệt/chạy, `checklist_approvals/results`, nối `CreateRun` | B3 |
| B5 | Dòng agent (tuần tự, advisory) | use case điều phối phiên, ánh xạ `task_assessment` | B4; cờ `vision_agent_loop_enabled` |
| B6 | Xuất xlsx điền F/G + graph `checklist-upload` | `checklist_xlsx.py` (ghi), route xuất | B4 |

Thứ tự thực tế có thể dời B6 lên trước B5 (độc lập). Mỗi phase có unit test và test route đi kèm (AGENTS.md:34). B3/B4 cần phần FE duyệt để thử đầu cuối; BE kiểm bằng test route.

Rủi ro chính: (1) khớp nhầm phần tử (mục d), giảm bằng resolve + duyệt người; (2) validator từ cấm trong literal (mục phát hiện 4); (3) JSON reporter chưa thử trong container worker pinned, cần spike nhỏ ở B3; (4) hover trên "mobile" vô nghĩa với viewport cảm ứng: cần quy tắc; (5) bridge/LLM không sẵn (consent `text_transfer_accepted=false` mặc định → phân tích bị từ chối, phải báo rõ trên UI).

## Câu hỏi cần user quyết

ASK_PM
- question: Q1. Phân tích dùng provider nào? Đường generation hiện có chỉ hỗ trợ Codex (gpt-6-luna), HuggingFace, OpenRouter; **không có claude_cli** (`contracts/codex_generation.py:13`). Chọn (a) HuggingFace/OpenRouter qua đường trực tiếp (không đổi contract bridge), (b) Codex qua bridge (mở rộng contract riêng tư của bridge), hay (c) cho phép claude_cli làm provider sinh test (đổi contract + bridge).
  context: `application/generation_policy.py:17-81`, `agents/shared/vision_providers.py:8,31`, AGENTS.md:76 (chọn LLM provider cần hỏi user)
  blocked_on: B2
- question: Q2. Quy tắc locator: chấp nhận nới ADR-047 Q2 (model đề xuất mô tả/role/name, người duyệt xác nhận phần tử đã resolve, "không tìm thấy/mơ hồ" = lỗi chạy), hay giữ Q2 nguyên chữ (model chỉ chọn ứng viên do worker liệt kê, tốn thêm một phase worker)?
  context: `docs/adr/047-...md:124,141`, `vision-dom.ts:108,434,446`
  blocked_on: B3
- question: Q3. Người duyệt phải khác người upload (Q7) hay cho phép tenant_admin tự duyệt khi làm một mình? Áp luật Q7 sẽ chặn người dùng đơn lẻ.
  context: `application/generation.py:259-263`, `domain/authorization.py:36-57`
  blocked_on: B4
- question: Q4. Giữ file gốc đã upload bao lâu (retention) và có cho xoá sớm không? File có thể chứa nội dung nội bộ (cột H có URL Confluence).
  context: AGENTS.md:76; `config.py:101,107` là retention của loại dữ liệu khác
  blocked_on: B1
- question: Q5. Khi xuất xlsx, ghi chuỗi nào cho từng trạng thái ở cột F/G? Hiện mọi ô là "Không có/Sai" và sheet không chứa chữ "Đạt". Cần: chuỗi cho Đạt, cho Không có/Sai, và với dòng manual/agent/lỗi chạy/chưa chạy thì để nguyên "Không có/Sai", để trống, hay ghi chuỗi riêng (ví dụ "Cần người").
  context: `input/home-sheet.txt` (196/196 ô F,G = "Không có/Sai"); ghi ngoài danh sách dropdown (nếu có) có thể gây cảnh báo Excel
  blocked_on: B6
- question: Q6. Với check "hover → con trỏ bàn tay / hiệu ứng" ở cột mobile: coi là "không áp dụng" (không tính vào Không có/Sai), hay vẫn chạy trên viewport 390×844? Hover không có nghĩa trên thiết bị cảm ứng nên kết quả sẽ đổi.
  context: `home-sheet.txt:64,68,80-81` (nhiều dòng hover có cả F và G)
  blocked_on: B3

Không có CONVENTION_ISSUE.

GRAPH_UPDATE
- graph đã cập nhật: không cần — khảo sát chỉ đọc, không thêm/xoá file sản phẩm, không đổi quan hệ import
- file mới đã đưa vào graph: (không có)
- hgraph check --changed: không chạy (không có thay đổi mã). Đề xuất lập graph mới tên `checklist-upload` (owner be) khi B1-B4 xong, vì chưa graph nào phủ vùng này và không nên nhồi vào `agent-task-draft`.
