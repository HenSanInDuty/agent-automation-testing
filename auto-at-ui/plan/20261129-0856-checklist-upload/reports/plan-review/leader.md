STATUS: FAIL

Soi plan `plan/20261129-0856-checklist-upload/` (plan.md + 11 phase), đối chiếu code thật. FAIL vì có 8 mục chặn cook (đa số là thiếu file hoặc thiếu đường nối, không phải sai hướng). Không cần `CONVENTION_CHANGE`: thiết kế plan tuân `AGENTS.md`; việc các route cũ tự mở session (`routes/runs.py:244`) là lệch sẵn của repo, plan đúng khi tránh.

## Chặn cook

1. **Xử lý nền cho phân tích (phase 3) và dòng agent (phase 9) không có file consumer nào được giao.**
   - Plan: phase 3 "xử lý nền theo mẫu outbox `application/generation.py:131-145`"; phase 9 "xử lý nền, từng dòng một".
   - Code: `PublishOutbox.execute` (`application/runs.py:427-451`) chỉ có nhánh cho 6 event type cố định; event lạ rơi vào `else: continue` và không bao giờ được publish. Handler được nối tay trong `infrastructure/workflows/temporal_worker.py:47-91` (`publish_forever`). Outbox event ở `generation.py:133-145` chạy được chỉ vì `runs.py:436-440` và `temporal_worker.py:58` đã có nhánh cho nó.
   - Thiếu: sửa `application/runs.py` (thêm tham số và nhánh `agent.checklist_analysis.requested.v1`), sửa `temporal_worker.py` (dựng processor), processor mới. Ba thứ này không nằm trong file list của phase nào, vi phạm luật một file một phase.
   - Sửa đề nghị: thêm vào phase 3 (`runs.py`, `temporal_worker.py`, `application/checklist_analysis_events.py`) và thêm ngoại lệ vào `plan.md`. Mỗi lô 35 dòng là một outbox event riêng: handler chạy trong vòng `PublishOutbox` và `await` trong transaction (`temporal_worker.py:47-91`), nên 6 lô x 120 s trong một event sẽ chặn việc publish mọi event khác, kể cả `test_run.requested`.

2. **Thiết kế job bridge của phase 3 (phương án a) không khả thi như viết.**
   - Plan: "dùng lại `GenerationSpool` với thư mục con riêng", chỉ sửa `generation_spool.py` "khi cần".
   - Code: `GenerationSpool` gắn cứng `CodexGenerationJob` (`infrastructure/codex_bridge/generation_spool.py:6-10`, `load` :18-24); job có `model: Literal["gpt-6-luna"]` (`contracts/codex_generation.py:36`). `GenerationBridgeService.run_once` (`application/codex_generation_bridge.py:6,56`) gắn cứng `CodexGenerationResponse`. Vòng phục vụ chỉ gọi `generation.run_once()` khi `generation is not None` (`application/codex_bridge.py:119-123`). `ClaudeProcess.run` đọc `request.provider` / `request.model` (`claude_process.py:260`), thứ `CodexGenerationJob` không có, và đọc `response.schema.json` trong thư mục job. Phía control plane `CodexGenerationModel.check` cứng `provider != "codex_cli"` (`generation_model.py:46-47`).
   - Thiếu trong file list: `application/codex_generation_bridge.py`, `application/codex_bridge.py`, `domain/codex_bridge.py`, có thể `contracts/codex_generation.py` (hash ghim bởi test hợp đồng bridge).
   - Sửa đề nghị: chốt thiết kế ngay trong plan (job + spool + service riêng cho checklist, hay tổng quát hoá lớp cũ có test ghim) và liệt kê đủ file. Đừng để "chọn một" cho người cook, vì lựa chọn quyết định phạm vi file.

3. **Điều kiện consent của phase 3 không khớp trường nào có thật; cần user quyết trước khi cook.**
   - Plan: "policy Vision đã lưu chọn `claude_cli` và có đồng ý chuyển dữ liệu văn bản".
   - Code: `VisionPolicy` (`agents/shared/runtime.py:37-78`) chỉ có `enabled`, `provider`, `raw_screenshot_transfer_accepted/provider` và `codex: CodexInputPolicy`. Với bridge provider, đồng ý là `codex.dom_transfer_accepted` + `dom_transfer_provider == provider` (`contracts/codex_bridge.py:62-73`; ép ở `runtime.py:62-66`; dùng ở `application/vision.py:137`). Đó là đồng ý chuyển DOM đã lọc, không phải chữ của checklist. Trường `text_transfer_accepted` chỉ có ở `GenerationProviderPolicy` (`codex_generation.py:12-17`), mà `provider` Literal của nó không có `claude_cli`.
   - Hệ quả: bước 2 của phase 3 ("không có trường phù hợp thì DỪNG, `NEEDS_USER_INPUT`") chắc chắn kích hoạt. Điều kiện cũng thiếu `policy.enabled` và `bridge_readiness(...).provider == "claude_cli"` (`vision_policy.py:54-59`).
   - Sửa đề nghị: đưa user quyết ba lối: (i) dùng `codex.dom_transfer_accepted` với `dom_transfer_provider="claude_cli"` kèm `accept_text_transfer` ở request (nới nghĩa, không đổi contract); (ii) thêm trường đồng ý văn bản vào `CodexInputPolicy` (đổi contract, có test ghim); (iii) chỉ dựa `accept_text_transfer` + audit. Ghi lựa chọn vào phase 3 và bỏ chữ "dữ liệu văn bản" mơ hồ trong mục Mặc định của `plan.md`.

4. **Phase 9 không có danh tính để gọi submit exploration.**
   - Plan: xử lý nền gọi "use case submit exploration sẵn có".
   - Code: `RequestVisualExploration.execute` đòi `principal` và `require(..., SUBMIT_GENERATION)` (`application/vision.py:38-39`), cùng `expected_provider`, `expected_model`, `expected_input_policy_fingerprint` cho bridge provider (`vision.py:~118-145`; route `routes/vision.py:379-389`). Người duyệt thường là `REVIEWER` (chỉ `READ` + `DECIDE_PROPOSAL`, `domain/authorization.py:44`); tiến trình nền không có principal; phase 6 lại cấm service identity.
   - Sửa đề nghị: gửi toàn bộ phiên agent ngay trong request `POST /runs` (có principal của người chạy, cần `SUBMIT_GENERATION` + `CREATE_RUN`), mỗi phiên một `Idempotency-Key` theo `approval_id` + `row_no`; lấy `expected_*` từ `VisionPolicies.read`. Khi đó không cần consumer riêng cho phase 9, và "tuần tự" lấy từ `publish_vision_once` (`infrastructure/workflows/vision_publisher.py:~37-63`, vòng `for event` await lần lượt; cần kiểm lại nhánh `busy`). Plan phải chọn một lối, hiện chưa có.

5. **Ràng buộc "mongchiton chạy tuần tự" bị phá bởi phase 6.**
   - Plan.md Constraints: "chạy tuần tự". Phase 6 tạo mọi run của mọi lô cùng lúc qua `CreateRun`.
   - Code: mỗi run thành một workflow; `activity_executor=ThreadPoolExecutor(max_workers=2)` (`temporal_worker.py:176-182`) nên tối đa 2 run chạy đồng thời trên production; `server.ts` không có hàng đợi. Phase 11 còn chạy cả phiên agent song song với run.
   - Sửa đề nghị: hoặc phase 6 phát hành từng lô (lô sau chỉ tạo khi lô trước xong, cần cùng đường "gom kết quả" của mục 6), hoặc sửa ràng buộc thành "tối đa 2 run đồng thời" và đưa user quyết. Plan không thể giữ cả hai.

6. **Đường kết quả "về" control plane (phase 6) chưa có thật; "mẫu đang dùng cho run thường" không tồn tại.**
   - Plan: "hook hoặc đọc khi `GET results`; chọn theo mẫu đang dùng cho run thường".
   - Code: `dispatch_test_run` kết thúc ở `RecordDeterministicResult` + `RequestFailureTriage` + `RequestRunReport` (`infrastructure/workflows/temporal.py:41-111`); không có điểm móc cho consumer ngoài. Chỉ còn: chiếu khi đọc (GET có ghi), hoặc sửa `temporal.py` / `runs.py` (ngoài phạm vi).
   - Run kẹt `queued` hoặc chưa có `result` không bao giờ tự sang `error`; plan nêu "phải có đường đọc trạng thái run" nhưng không nói hạn chót.
   - Sửa đề nghị: chọn chiếu-khi-đọc và ghi rõ: use case `project_results(checklist_id)` idempotent, chạy trong `GET /results` và `GET /{id}`; run quá hạn (ví dụ 10 phút sau khi tạo, không có result) coi là `error`; chuyển `running` sang `done` khi mọi run kết thúc. Nếu chọn phát hành từng lô (mục 5) thì bước phát hành lô tiếp theo cũng nằm trong use case này.

7. **Dòng `check` loại `carousel_autoplay` / `network_state` làm kẹt cổng duyệt khi phase 10 chưa làm hoặc bị cắt.**
   - Plan: phase 3 whitelist đủ mười loại, model được phép gán; phase 5 "không resolve được và phải là `manual` cho tới phase 10"; phase 6 chặn duyệt khi có dòng `check` có `resolve.count` khác 1.
   - Hệ quả: không ai chuyển dòng sang `manual` (phase 5 chỉ "báo"), nên dòng không có `resolve` chặn duyệt vĩnh viễn; phase 10 ghi là "cắt được" nhưng không cắt được nếu phase 3 vẫn cho model chọn hai loại này.
   - Sửa đề nghị: phase 5 ghi `resolve = {count: null, reason: "kind_not_supported"}` và phase 6 coi như `manual` (không chặn duyệt, kết quả `manual`); hoặc phase 3 chỉ mời các loại đã có renderer (danh sách lấy từ một hằng ở `checklist_renderer.py`, phase 10 mở rộng). Ghi quyết định vào cả ba phase.

8. **Danh sách file thiếu hai thứ mà mọi route và use case cần.**
   - (a) `infrastructure/persistence/checklist_repository.py` thuộc phase 1, nhưng phase 3 (ghi plan/hash/analysis), 5 (ghi resolve), 6 (approvals, results), 7 (đọc results), 9 (results agent) đều cần phương thức mới; không phase nào được sửa file này.
   - (b) Provider use case cho route: mẫu của repo là `api/v1/dependencies/*.py` (`dependencies/vision.py:52-63`, `Depends(vision_policies)`). "Route không mở session" của phase 1 buộc phải có file loại này, nhưng không phase nào liệt kê `api/v1/dependencies/checklists.py`.
   - Sửa đề nghị: phase 1 định nghĩa trọn bộ phương thức repository (liệt kê trong phase 1), hoặc thêm `checklist_repository.py` và `dependencies/checklists.py` vào danh sách ngoại lệ ở `plan.md` ("mỗi phase BE thêm phương thức / provider của mình").

## Nên sửa (không chặn nhưng sẽ làm người cook vướng)

1. **Mỗi run `fail` / `errored` của checklist tự sinh triage và report qua model.** `RequestFailureTriage` (`runs.py:195-230`, gọi ở `temporal.py:~97`) tạo `agent.triage.requested.v1` cho mọi run failed/errored; `triage_events.py:6,55` dùng `create_language_model` với provider đã cấu hình, chứng cứ gồm `runner_metadata` (có `error_message` chứa chữ của trang). `RequestRunReport` cũng tạo sự kiện cho mọi run kết thúc (`runs.py:255-290`). Hàng chục run checklist sẽ sinh hàng chục đề xuất triage trong `/reviews` và một luồng dữ liệu tới provider ngoài consent của phase 3 (AGENTS "Required checks" 5). Plan phải nêu: chấp nhận, hay đánh dấu run checklist để bỏ qua triage (cần sửa `runs.py`, đưa vào phase 6). Đưa user quyết.
2. **`artifact_kind` sang id.** Phase 8 dùng `artifactDownloadUrl(apiUrl, runId, artifactId)` (`api-client.ts`) nhưng phase 6 `detail` chỉ giữ `artifact_kind`. Thêm `artifact_id` vào `GET /results` (join `ArtifactModel.kind`, `models.py:568-575`). Lưu ý worker gán `content_type = application/octet-stream` cho mọi artifact (`execute.ts:~309`); dashboard nhận ảnh qua đuôi `.png` (`artifacts-section.tsx:14`).
3. **Phase 8 trích mẫu sai dòng.** `artifacts-section.tsx:86-88` là danh sách entry lưu trữ; thẻ img thật ở `:96`. Mẫu poll `runs/[id]/page.tsx:50-58` đúng là poll 2000 ms nhưng của generation request, không phải run.
4. **Mã lỗi quyền không nhất quán.** `plan.md` và phase 6: lỗi quyền trả 404; phase 8 spec "403 khoá nút duyệt" và "phản ánh mã 403 / 404 / 409". Chốt một mã, và mã cho "người duyệt trùng người tải lên" (409 theo ADR-047 dòng 306).
5. **Kiểm "người duyệt khác người tải lên" so với trường nào.** Phase 6 so `checklists.created_by`; acceptance 3 và `plan.md` nói "người tải lên" (`checklist_uploads.created_by`). Hai người này có thể khác nhau. Nên so cả hai, và cả `edited_by` của người sửa dòng và người yêu cầu phân tích (ADR-047 Q7 so với người yêu cầu).

6. **Ràng buộc DB.** `checklist_uploads` unique (tenant, project, sha256) mâu thuẫn với route xoá (state `deleted`): tải lại cùng file sau khi xoá sẽ 409 mãi; dùng unique từng phần chỉ cho state khác `deleted`. `checklist_approvals` unique (checklist_id, plan_hash) cản việc duyệt sau một lần từ chối cùng hash; đổi thành unique từng phần cho `approved = true`. `Idempotency-Key` của `POST /checklists` không có cột lưu; chốt là dựa unique (upload_id, sheet_name).
7. **Máy trạng thái thiếu cạnh.** (i) Phân tích hỏng giữa chừng / bridge offline: checklist kẹt `analyzing`; thêm cạnh về `parsed` kèm `failure_reason`. (ii) Sửa dòng khi `running`: phase 3 chỉ nói `resolved` / `approved` lùi về `analyzed`; cần từ chối (409) khi `running`. (iii) Sửa sau `done`: lùi về `analyzed`, kết quả cũ giữ gắn approval cũ; phase 7 và 8 phải nói xuất file theo approval nào (mới nhất khớp `plan_hash`).
8. **Xuất file khi chưa có kết quả đọc là "Không có/Sai".** Survey (`reports/survey/be-developer.md`, phát hiện 2): 196/196 ô F/G đã điền sẵn "Không có/Sai". Phase 7: "dòng chưa có kết quả nào giữ nguyên giá trị gốc" nghĩa là dòng chưa chạy hiện thành "Không có/Sai" (giống `fail`). Nên: chỉ cho xuất khi đã có approval, hoặc ghi `Chưa chạy` cho mọi dòng kiểm không có kết quả.
9. **Retention 30 ngày do plan tự chọn.** AGENTS "Boundaries requiring user direction" liệt kê "production data retention period". Plan để trong "Mặc định, user chưa phản đối"; cần user xác nhận rõ.
10. **Phase 4 viết client cho endpoint của phase 3-7 "theo hợp đồng trong plan" và cấm phase 8 sửa**; chỗ lệch sẽ thành `ESCALATE` lặp lại. Cho phép phase 8 thêm (append) vào `checklist-api.ts` / `checklist-types.ts`, ghi vào ngoại lệ của plan.md.
11. **Idempotency khi chạy lại.** Phase 6 `POST runs` + `only_failed_batches` chưa nói khoá run mỗi lô (`CreateRun` chống trùng bằng khoá outbox, `runs.py:69-77`): cần khoá dạng "checklist-run, approval_id, số lô, lần thử"; test case id cũng cần quy ước (`generation.py:354` dùng tiền tố `generated-` cộng draft id).
12. **Resolve phụ thuộc artifact đã promote.** Phase 5 đọc attachment JSON; `temporal.py:55-70` coi lỗi promotion là "retriable, không thay verdict", nghĩa là có run xong mà thiếu attachment. Cần quy tắc: thiếu attachment resolve thì `count` không xác định và chặn duyệt dòng đó.
13. **Phase 1 quá lớn** (6 bảng, parser an toàn, 4 file test, route, RustFS). Cân nhắc tách parser + an toàn khỏi bảng + route; parser có thể chạy song song với phase 2.
14. `application/checklist_xlsx.py` (zip/XML I/O) là adapter; AGENTS mô tả `infrastructure/` cho adapter. Đặt ở `infrastructure/` hoặc giữ nhưng ghi lý do (stdlib thuần). Không chặn.

## Over-engineering

- yagni: phase 1 mục Database, `checklist_uploads.retention_until` + `checklist_retention_days` — không job nào đọc; bỏ cột và setting, giữ route xoá tay. [mặc định plan, user chưa chốt]
- yagni: phase 6 `only_failed_batches` + nút "Chạy lại lô lỗi" (phase 8) — chạy lại cả checklist là đủ lần đầu; hoặc giữ vì production dao động (hỏi user).
- shrink: phase 9 `checklist_agent_rows.py` + trạng thái resume sau restart — gửi mọi phiên ngay ở `POST /runs`, publisher Vision vốn tuần tự; kết quả chiếu từ `visual_exploration_sessions` khi đọc. Mất cả file xử lý nền.
- shrink: phase 5 / 6 "mỗi test một ảnh chụp đính kèm" bằng `testInfo.attach` — config sinh ra đã có `screenshot` bật khi `screenshot_on_success=true` (`execute.ts:~262-265`, mặc định `ArtifactPolicy`), JSON reporter đã liệt kê attachment `screenshot`; không cần attach thủ công trong spec.
- shrink: phase 5 property test trên `RowPlan` ngẫu nhiên cho "không `route.continue`" — bảng ví dụ mỗi loại + test grep trên đầu ra là đủ (chưa chắc có `hypothesis` trong dependency; không được thêm).
- shrink: phase 3 chia lô "theo khu vực" rồi tối đa 35 dòng; chia đều 35 dòng theo thứ tự dòng, giữ khu vực làm ngữ cảnh.
- shrink: phase 4 `checklist-model.ts` tone/nhãn trạng thái — dùng `components/status-model.ts` / `status-badge.tsx` hiện có thay vì bảng riêng (kiểm trước khi viết).
- yagni: phase 1 `has_formula` ở `checklist_rows` — không phase nào đọc (xuất ghi đè ô kết quả); bỏ hoặc ghi rõ ai dùng.
- delete: phase 8 `resolve-preview.tsx` tách file riêng — gộp vào `row-sheet.tsx` / `review-table.tsx` (chỉ dùng một chỗ).
- stdlib/native: phase 7 vá XML bằng regex là hợp lý (đã nêu lý do cấm ElementTree); phase 2 dùng reporter JSON native của Playwright là đúng, không viết reporter riêng. Không đổi.
- [user quyết] phase 10, resolve bằng run riêng, thực thi lai/agent giữ nguyên. Gợi ý chỉ nằm ở cách làm (shrink phase 9), không đề nghị bỏ tính năng.

## Owner

- Phase 1: senior (zip bomb, XML, DB, route multipart).
- Phase 2: senior (spike reporter; `execute.ts` dùng chung với draft ADR-047, dễ hồi quy mọi run).
- Phase 3, 5, 6, 7: senior (bridge, thoát chuỗi spec, cổng duyệt, vá xlsx).
- Phase 4: hợp lý cho junior (form tải lên, client), riêng sửa `api-client.ts` cần review kỹ.
- Phase 8: senior (bảng 196 dòng sửa được, poll, spec UI 390 px).
- Phase 9: senior nếu giữ consumer; nhỏ và có thể junior nếu theo shrink ở trên sau khi chốt thiết kế.
- Phase 10: senior (thời gian thật, test chập chờn). Phase 11 both: hợp lý.
- Ghi chú: các phase hiện ghi `be-developer` / `fe-developer`, không có bản `-junior`; nếu muốn dùng junior thì chỉ phase 4 phù hợp.

## Khẳng định đã kiểm đúng

- `execute.ts:239-315` đúng: hàm `executePlaywrightTestSource`, `--reporter=line` (:~270), config sinh ra :265 có `timeout: 60000`, `workers: 1`; trần 65_000 (:~288); env spawn là whitelist (phải thêm `PLAYWRIGHT_JSON_OUTPUT_NAME`, plan có nêu); `kind` artifact hiện là `playwright-N`; `blocked_external_origins` là khoá `runner_metadata`.
- `contracts/execution.py:13-18`: regex cấm theo từ, khớp cả trong chuỗi (`fetch`, `process`, `net`, `fs`, `Worker`...). `route.continue` không bị cấm ở validator, nên renderer tự bảo đảm (đúng như plan).
- `ArtifactPolicy` (`execution.py:53-62`) có `trace_on_success`, `video_on_success`, `screenshot_on_success`: phần "tắt trace và video khi đạt" khả thi.
- `codex_bridge_cli.py:35-70`: `generation = None` cho engine `claude` đúng (:48-53); `ClaudeProcess.run` đã nhận `argv` và `output_parser` tuỳ chọn (`claude_process.py:254-258`); giới hạn prompt 131072 phù hợp trần 100 000 byte của plan; `CLAUDE_MODEL = "claude-opus-5-5"` khớp.
- `generation.py`: outbox ở :133-145 (plan ghi 131-145, lệch 2 dòng), tạo test case + `CreateRun` ở :356-379, kiểm `requested_by == decided_by` ở :291-293.
- (b) `routes/runs.py:244-285`: route HTTP đòi test case tồn tại (`get_test_case`, 404 nếu không) và `revision` trùng; FK `test_runs.test_case_id` sang `test_cases.id` (`models.py:556`). Phase 5 / 6 gọi use case `CreateRun` trực tiếp và tự thêm `TestCaseModel` như `generation.py:356`: plan có nói "tạo test case + run", nên đúng, miễn quy ước id (Nên sửa 11).
- (d) `agents/__init__.py` và các thư mục con đều có `__init__.py`; `agents/prompts/__init__.py` chỉ là docstring, nên "đăng ký prompt" = một hàng trong `agents/prompts/README.md` + `PROMPT_VERSION`; cần tạo `agents/checklist/__init__.py`. Plan đúng.
- Migration: `uv run alembic heads` cho `c8d0e2f4a6b8 (head)`, khớp phase 1; `visual_exploration_sessions` tồn tại (`models.py:114`); `python-multipart` có trong `uv.lock` (qua `fastapi[standard]`).
- `rustfs.py:84` `write_replay_frame`: mẫu ghi + head-verify có thật; key cứng theo frame record nên `put_checklist_source` phải viết mới theo cùng tinh thần (plan đã nói "theo mẫu").
- `api-client.ts:17` đúng là dòng gắn `Content-Type` khi có `init.body`; `app-shell-state.ts:1-8` đúng; `app-shell.tsx:22-34` (`Record<NavHref, LucideIcon>`, nhóm Workspace) đúng; `next.config.mjs` chỉ có `rewrites`.
- `vision-dashboard.spec.ts:73-80` (`page.route` trên `**/api/v1/**`) đúng khuôn; `generation-polling.ts` có `shouldPollGeneration` đúng khuôn `shouldPoll...`.
- ADR cuối là 048 nên ADR-049 hợp lệ; ADR-047 Q2 và Q7 đúng nội dung plan trích (`docs/adr/047-...md:141,146`).
- `docs/code-standards.md` chỉ là mục lục trỏ `AGENTS.md`; không có `docs/api-conventions.md`; đối chiếu convention chỉ với `AGENTS.md` và pattern sẵn có.
- Phụ thuộc giữa các phase (1 và 2 song song; 3, 4 sau 1; 5 sau 2, 3; 6 sau 5; 7 sau 6; 8 sau 3, 5, 6, 7; 9, 10 sau 6; 11 sau tất cả) không có vòng và đủ để xếp thứ tự cook, ngoài các lỗ ở mục chặn. Mọi endpoint trong bảng API của `plan.md` đều có phase làm (1: uploads, list, detail, rows; 3: analysis, PUT rows; 5: resolve; 6: decision, runs, results; 7: export).
