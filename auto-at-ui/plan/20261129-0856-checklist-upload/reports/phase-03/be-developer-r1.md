STATUS: DONE (bước 1-4 và 7; bước 5 và 6 chưa làm theo phạm vi lượt này)

# Phase 3 — Phân tích bằng Claude, sửa bảng (be-developer, vòng 1)

CONTEXT_CHECK
- conventions: `AGENTS.md` (Code organization rules, Required checks 5, Boundaries) và `docs/code-standards.md` (chỉ mục trỏ về AGENTS.md; repo không có `docs/api-conventions.md`). Đã đọc nguyên văn.
- graphs: `docs/graphs/codex-bridge.md` (đọc), `hgraph impact` cho `runs.py`, `codex_bridge.py`, `codex_bridge_cli.py`, `hgraph brief` cho `runs.py`, `temporal_worker.py`, `claude_process.py`. `runs.py` chưa thuộc graph nào (0 file phụ thuộc vào nó theo hgraph); `codex_bridge_cli.py` có 4 test phụ thuộc, `claude_process.py` có 15 file bị phụ thuộc depth 2 (đã chạy lại các test đó, xem "Output thật"). Không graph nào phủ vùng checklist: graph `checklist-upload` lập ở phase 11.
- blast radius: các file chung chỉ THÊM (xem "File"); trừ `codex_bridge_cli.py`, nơi tách `build_engine` ra khỏi `run` (cùng hành vi).

Không có CONVENTION_ISSUE. Không có ASK_PM chặn phase. Có ba điểm cần PM/phiên chính biết (mục "Cần quyết định hoặc biết").

## Kết quả theo tiêu chí xong

| Tiêu chí | Kết quả |
| --- | --- |
| Acceptance 2 bằng test | Đạt (test: schema đóng; thiếu/trùng dòng bị từ chối và thử lại một lần, vẫn sai thì cả lô `manual`/`analysis_failed`; `confidence` < 0,6, `agent_task` đổi dữ liệu, `literal_id` lạ, `params` ngoài whitelist là `manual`; bytes gửi đi chỉ có năm cột; mỗi điều kiện consent thiếu có mã riêng, 0 hàng `checklist_analyses`, 0 outbox) |
| Lô thật qua bridge Claude, thời gian/token/phân bố lớp | CHƯA (bước 6, phiên chính rebuild stack rồi giao lại). Script đo sẵn, xem mục "Bước đo" |
| Hash `codex-dom-v11`, `generation-v1`, `agent-loop-v4` không đổi | Đạt: không sửa `contracts/codex_bridge.py`, `contracts/generation.py`, `contracts/codex_generation.py`, `generation_spool.py`, `codex_generation_bridge.py`, `agents/prompts/agent_loop.py`, `codex_exploration.py`, `claude_bridge.py`; các test ghim (contracts, prompt, spool, service, agent-loop bridge, claude bridge) xanh |
| Run thường vẫn được publish khi có event phân tích trong hàng | Đạt ở mức unit (`test_a_run_is_still_published_when_an_analysis_event_is_waiting`); phép thử trên stack còn lại cho bước đo (mục "Kiểm trên stack") |
| README prompt cập nhật; tám điểm "Required checks" 5 | Đạt (mục "Tám điểm") |

## Impact inventory

### Database
**Không migration, không đụng schema** (sáu bảng của phase 1 đủ). Dùng:
- `checklist_analyses`: một hàng mỗi lô 35 dòng. `provider`/`model`/`prompt_version` = `claude_cli` / `claude-opus-5-5` / `checklist-analysis-v1`; `input_hash` = sha256(`{sha256(checklist_id + "\n" + Idempotency-Key)}\n{batch_no}`) nên `uq_checklist_analyses_batch` chặn lặp cùng một request; `state` = `queued` / `running` / `completed` / `failed` / `cancelled`; `output` (JSONB) = `{request_id, row_nos}` lúc xếp hàng, thêm `attempts`, `input_tokens`, `output_tokens`, `classes`, `manual_reasons` khi xong (chỉ số đếm, không có chữ của dòng, không có output của model); `created_by` = người yêu cầu (phase 6 dùng cho `reviewer_is_author`).
- `checklist_rows.plan` / `plan_source` (`model` / `human`) / `edited_by`; `checklists.state` / `plan_hash` / `failure_reason`; `outbox_events` loại `agent.checklist_analysis.requested.v1` (khoá `checklist-analysis:{analysis_id}`, payload chỉ có hai uuid); `audit_events`.
- Rollback: không có migration; dữ liệu phase 3 gỡ bằng đặt lại `checklist_rows.plan/plan_source/edited_by = NULL`, `checklists.state = 'parsed'`, xoá hàng `checklist_analyses` của checklist (không cần ở vận hành thường).
- Backfill: không. Lock: `SELECT ... FOR UPDATE` trên một hàng `checklists` khi yêu cầu, sửa, và khi bộ xử lý sự kiện chạy một lô. Consumer khác: `class_counts` của phase 1 đã đọc `plan->>'row_class'` (trường tên đúng `row_class`).

### File & contract
Tạo (14 nguồn + 4 test):
- `packages/contracts/src/auto_at/contracts/checklist_analysis.py` — catalog đóng mười `CheckKind`, `PARAM_RULES` (whitelist theo loại, kiểu và biên từng khoá), `TargetRef`, `RowPlan`, `ChecklistAnalysis`, `plan_problem` / `harden` / `manual_plan` (hậu kiểm), `MUTATING_KEYWORDS`, `ChecklistAnalysisJob` / `ChecklistAnalysisResponse`, `analysis_schema()`.
- `apps/control-plane/agents/checklist/__init__.py`, `analyzer.py` — cổng `AnalysisModel`, `build_payload`, `analyze_batch` (thử lại một lần), `BatchResult`.
- `apps/control-plane/agents/prompts/checklist_analysis.py` — `PROMPT_VERSION = "checklist-analysis-v1"`, `SYSTEM_PROMPT`, `INSTRUCTIONS`, `build_prompt`.
- `apps/control-plane/application/checklist_analysis.py` — use case `ChecklistAnalyses` (`request_analysis`, `status`, `edit_rows`), `consent_failure`, `checklist_plan_hash`.
- `apps/control-plane/application/checklist_analysis_events.py` — `ChecklistAnalysisEventProcessor`.
- `apps/control-plane/application/checklist_bridge.py` — phía bridge, `ChecklistBridgeService.run_once`.
- `apps/control-plane/infrastructure/codex_bridge/checklist_spool.py` (`.checklist` dưới spool), `checklist_process.py`, `checklist_model.py`.
- `apps/control-plane/api/v1/routes/checklist_analysis.py`.
- Test: `tests/test_checklist_analysis_contract.py`, `test_checklist_analyzer.py`, `test_checklist_bridge.py`, `test_checklist_analysis_routes.py`.

Sửa (chỉ thêm, trừ ghi chú):
- `apps/control-plane/application/runs.py` (+7): tham số `checklist_analysis` và nhánh `elif` cho loại event mới trong `PublishOutbox.execute`; sáu loại cũ không đổi nhánh.
- `apps/control-plane/infrastructure/workflows/temporal_worker.py` (+30): `checklist_analysis_processor(...)` và truyền vào `publish_forever`.
- `apps/control-plane/application/codex_bridge.py` (+5/-4): tham số `checklist=None`; vòng phục vụ gọi lần lượt `generation` rồi `checklist` (cùng cách đánh dấu `busy`).
- `apps/control-plane/codex_bridge_cli.py` (+34/-19): tách `build_engine(settings)` khỏi `run`; engine `claude` dựng `ChecklistBridgeService`, engine `codex` giữ y nguyên (chỉ `generation`), không tạo dịch vụ checklist.
- `apps/control-plane/infrastructure/codex_bridge/claude_process.py` (+2/-1): dòng log dùng `getattr(output, "outcome", None)` thay `output.outcome`. Cần vì `ChecklistAnalysis` không có `outcome` (nếu không thì `AttributeError` thoát khỏi `run`, vòng bridge sập). Nội dung log của job Vision y nguyên; không đổi argv, prompt, `claude_input`.
- `apps/control-plane/api/v1/router.py` (+2), `api/v1/dependencies/checklists.py` (+provider `checklist_analyses`, `checklist_readiness`), `infrastructure/persistence/checklist_repository.py` (+phương thức `lock_checklist`, `add_analysis`, `analysis_by_hash`, `get_analysis`, `claim_analysis`, `list_analyses`, `rows_by_numbers`, `set_row_plan`, `clear_model_plans`, `set_checklist_state`, `flush`) — chỉ thêm.
- `apps/control-plane/agents/prompts/README.md` (+1 hàng), `docs/claude-local-bridge.md` (+21, mục "Checklist analysis jobs").
- `docs/graphs/codex-bridge.md`, `docs/graphs/README.md`: do `hgraph add/sync` sinh lại.

Ladder, vì sao có file/helper mới mà plan chưa nêu lý do:
- `ChecklistSpool` **kế thừa** `GenerationSpool` thay vì viết lại 150 dòng: chỉ ghi đè `load`, `publish`, `result` (3 kiểu job/response/tệp); `authorize`, `claim`, `cancel`, `stop_reason`, `reconcile`, `payload`, `purge_inputs` dùng lại nguyên. Không sửa `generation_spool.py`.
- `ChecklistBridgeService` viết riêng (44 dòng): `GenerationBridgeService.run_once` gắn cứng `CodexGenerationResponse`; kế thừa đòi sửa file có test ghim.
- `build_engine` trong `codex_bridge_cli.py`: để test "engine codex không tạo dịch vụ checklist" mà không phải chạy `run()` (vòng vô hạn); không thêm hành vi.
- Prompt `claude -p` dùng `SYSTEM_PROMPT` riêng (`--system-prompt`), vì system prompt của Vision nói về "DOM observation" và screenshot.

Public contract đụng tới: thêm contract `checklist_analysis`; thêm event `agent.checklist_analysis.requested.v1`; thêm ba route; `TestExecutionRequest/Result`, `CodexBridgeRequest`, `CodexGenerationJob` không đổi; không env var hay config key mới.
Caller của hàm đổi chữ ký: `BridgeService.__init__` thêm tham số `checklist=None` có mặc định (3 nơi dựng: `codex_bridge_cli.run`, `tests/test_codex_bridge_service.py:50`, `tests/test_codex_exploration_integration.py:186`, đều không truyền) — không vỡ. `PublishOutbox.__init__` thêm tham số cuối có mặc định (caller duy nhất truyền tên: `temporal_worker.py`; test truyền vị trí/tên, đều xanh).
Test hiện có phủ vùng này: `test_claude_bridge`, `test_codex_bridge_*`, `test_agent_loop_bridge*`, `test_codex_generation*`, `test_outbox_publishing`, `test_generation_event_processor`. Chưa có test: `ClaudeProcess.run` với executable giả chạy trên Windows (các test đó tự bỏ qua ngoài Linux); tôi chạy một lần trong container Linux tạm (xem dưới).

## Quyết định thực hiện (plan chưa chốt)

1. **Điều kiện consent, mã HTTP**: 409 `{"code": ...}` cho bảy điều kiện môi trường/chính sách (`bridge_disabled`, `bridge_tenant_mismatch`, `vision_policy_disabled`, `provider_not_claude_cli`, `dom_transfer_not_accepted`, `bridge_offline`); 422 `{"code": "transfer_not_acknowledged"}` khi body thiếu/`false` `accept_text_transfer`. Replay cùng `Idempotency-Key` trả lại trạng thái cũ **trước** khi kiểm consent (nên replay vẫn chạy sau khi tắt bridge). Request thật sự mới khi checklist không ở `parsed` → 409 `invalid_transition` (từ máy trạng thái phase 1).
2. **`dom_transfer_not_accepted` khó chạm tới qua API**: `VisionPolicy` tự từ chối policy `enabled` + `claude_cli` thiếu consent DOM (`runtime.py:56-69`), nên policy lưu như vậy bị đọc thành lỗi hợp lệ → mã ra là `vision_policy_disabled`. Điều kiện vẫn được cài (phòng thủ) và test ở mức `consent_failure` bằng policy dựng không qua validator; test route ghi nhận hành vi thực. Không phải lỗi, chỉ là hai lớp chắn chồng nhau.
3. **Sửa dòng (PUT rows)**: kế hoạch của người **không** bị luật `confidence` (người quyết định; đặt `min_confidence=None`), nhưng vẫn qua toàn bộ luật còn lại; vi phạm → 422 `{"code":"plan_rejected","row_no","reason"}` và **cả request không được áp** (không áp một phần). Người sửa có thể nâng `manual` lên `check` (khác model; đó là ý của "người sửa bảng"). Hậu kiểm của model chỉ hạ.
   - State `parsed`/`analyzing` → 409 `not_analyzed` (chưa có bảng để sửa; tránh ghi đè kết quả đang chạy). `running` → 409 `checklist_running`. `resolved`/`approved`/`done` → `analyzed`. `analyzed` giữ nguyên, `plan_hash` tính lại luôn.
   - Audit mỗi dòng: action `checklist.row.edited:{row_no}:{hash16 trước}:{hash16 sau}` (bảng `audit_events` không có cột chi tiết hay hash; cùng cách phase 1 đặt lý do vào `action`), `entity_type = checklist_row`, `entity_id` = id dòng; không có nội dung dòng.
4. **`plan_hash`** dùng `domain.checklist.plan_hash(plans, target_url, column_map)` của phase 1, plans = JSON `RowPlan` đầy đủ (có `row_no`).
5. **Lô**: 35 dòng theo thứ tự `row_no` (`checklist_analysis_batch_rows`), mỗi lô một event. Bộ publisher lấy event theo `ORDER BY id` (uuid ngẫu nhiên), nên các lô có thể chạy không theo thứ tự `batch_no`; không ảnh hưởng đúng đắn (mỗi lô độc lập, `plan_hash` tính khi lô cuối xong). Test không giả định thứ tự.
6. **Lỗi bridge không thử lại được** (`bridge_offline`, `bridge_login_required`, `bridge_policy_revoked`, `bridge_cli_unsupported`, `bridge_model_unavailable`, `bridge_queue_full`): cả yêu cầu dừng, các lô còn `queued` thành `cancelled`, xoá kế hoạch của model đã ghi một phần, checklist về `parsed` kèm `failure_reason`. Còn lại (output sai, hết hạn, vượt 65 536 byte, `provider_unavailable`): lô đó `manual`/`analysis_failed`, các lô khác vẫn tiếp tục. Chỉ `bridge_malformed_output` và output sai độ phủ dòng được thử lại (job mới, id mới `uuid5(job_id, "retry")`); hết hạn và vượt cỡ không thử lại để khỏi nhân đôi 120 giây.
7. **Mã lý do `manual`**: thêm `target_missing` (check không có mô tả phần tử, trừ `url_slug`/`seo_meta`) ngoài các mã plan nêu; phía model chọn `design_comparison` / `needs_account` / `not_observable` / `other`.
8. **Từ khoá đổi dữ liệu**: đủ danh sách plan, thêm hai biến thể chính tả `đăng kí`, `xóa` (cùng nghĩa với `đăng ký`, `xoá`). So khớp NFC + casefold, theo chuỗi con (bắt dương tính giả như "tải trang" → `manual`, hướng an toàn).
9. **Redaction**: mọi ô gửi đi đi qua `redact_value` (cùng bộ lọc `password=`, `token:`, `?query=`) trước khi cắt còn 400 ký tự (200, 100 nếu payload vượt 100 000 byte; vẫn vượt → lô `manual`, `payload_too_large`, không gọi model).
10. **Bridge không tin schema trong spool**: `ChecklistProcess` so `response.schema.json` với `analysis_schema()` của chính nó; lệch → `bridge_malformed_output` (tránh bên ghi spool đổi cái được chấp nhận).
11. **Status** (`GET /analysis`) trả thêm theo lô `attempts`, `input_tokens`, `output_tokens`, `classes` (chỉ số đếm) để bước đo đọc được mà không cần vào DB.

## Tám điểm của "Required checks" 5

1. **Model và provider**: `claude_cli` / `claude-opus-5-5` qua bridge `claude -p` (effort `low` như job Vision, 2.1.328), prompt `checklist-analysis-v1`. User đã chốt provider (plan "Quyết định user đã chốt").
2. **Phân loại dữ liệu**: chữ năm cột của file QA do người dùng tải lên (trang, khu vực, item, nội dung, nhãn): không phải bí mật, có thể chứa thông tin kinh doanh nội bộ; không gửi ghi chú, cột kết quả, tên file, URL đích, tên project. Dùng lại đồng ý chuyển DOM cho `claude_cli` (`VisionPolicy.codex.dom_transfer_accepted` + `dom_transfer_provider == "claude_cli"`) cộng `accept_text_transfer: true` mỗi request, có audit; nới nghĩa consent DOM sang chữ checklist sẽ ghi ở ADR-049 (phase 5).
3. **Redaction**: `redact_value` trên từng ô; ô là dữ liệu không tin cậy nằm trong một khối JSON bị bọc `<<<UNTRUSTED_CHECKLIST_ROWS … UNTRUSTED_CHECKLIST_ROWS>>>` với `<` `>` thoát thành `\u003c` / `\u003e` (không đóng khối sớm được); instruction nói rõ chữ trong dòng chỉ là dữ liệu.
4. **Giới hạn chi phí và tần suất**: 35 dòng/lô; một lô tối đa 120 giây × hai lần thử (lần hai chỉ khi output sai schema); output tối đa 65 536 byte; prompt tối đa 131 072 byte (giới hạn sẵn có của `ClaudeProcess`); một job một lúc (vòng bridge tuần tự), tối đa `checklist_max_rows` 500 dòng = 15 lô; mỗi request cần người có `SUBMIT_GENERATION` và xác nhận `accept_text_transfer`; token đo và lưu theo lô. Chưa có trần ngân sách theo ngày (không có sẵn cho Claude subscription; ghi nhận).
5. **Dữ liệu đánh giá**: bước đo 35 dòng trên workbook tổng hợp (user đã chốt: file thật không có trên máy), chấm theo phân bố lớp (cảnh báo lệch khi trên 80% `manual` hoặc trên 90% `check`); oracle thật của phase 5 (`checklist-oracle.json`) chưa có; hậu kiểm và validator có test tất định.
6. **Ranh giới duyệt**: model chỉ đề xuất `RowPlan`; hậu kiểm chỉ hạ xuống `manual`; không có đường nào ghi `checklist_results`, tạo run hay phiên agent trong phase này; duyệt bởi người khác (phase 6).
7. **Audit**: `checklist.analysis.requested:{provider}:{model}:{số dòng}` (người yêu cầu), `checklist.analysis.completed` / `checklist.analysis.failed:{mã}` (actor `checklist-analyzer`), `checklist.row.edited:{row_no}:{hash trước}:{hash sau}`; `checklist_analyses` lưu `created_by`, token, số lần thử, phân bố lớp; không lưu chữ của dòng hay output nguyên văn của model.
8. **Fallback**: model sai hoặc quá hạn → lô `manual`/`analysis_failed` (người xử lý tay); bridge hỏng → `parsed` + `failure_reason`, người yêu cầu lại; đồng ý bị thu hồi giữa chừng → job bị huỷ và câu trả lời bị bỏ (`check` chạy ở cổng, mỗi 2 giây khi chờ, và một lần nữa trước khi dùng kết quả).

## Output thật

Ruff toàn repo (`uv run ruff check .`): `Found 11 errors` = đúng 11 lỗi có sẵn ở HEAD (1 ở `benchmark/vision/accuracy/run.py:292` E501 + 10 ở `plan/.../survey/input/dump_xlsx.py`); 0 lỗi ở file của phase.

Test của phase, có PostgreSQL dùng một lần (container tạm `p3-pg`, cổng 55790 vì 55437 nằm trong dải loại trừ của Windows, plugin ngoài repo `scratchpad/p3plug/p3db.py` chỉ đổi URL fixture; đã `docker rm -f`, `docker ps -a --filter name=p3-` → 0):
```
tests/test_checklist_analysis_contract.py test_checklist_analyzer.py test_checklist_bridge.py
tests/test_checklist_analysis_routes.py test_checklist_routes.py test_checklist_upload.py test_checklist_phase1_qa.py
SKIPPED [1] tests\test_checklist_bridge.py:346: claude -p is Linux-only
209 passed, 1 skipped in 105.05s
```
Riêng `test_checklist_analysis_routes.py` chạy bốn lần liên tiếp: `34 passed` mỗi lần (có một lần sửa vì giả định thứ tự lô, đã bỏ).

Cùng bốn file phase 3 nhưng **không** có DB (cổng 55437): `94 passed, 35 skipped` — 35 test route/consumer DB-backed tự bỏ qua; số bỏ qua không bằng 0 nếu không có DB tới được.

Hồi quy bridge và ghim (có plugin):
```
test_claude_bridge, test_codex_bridge_{contracts,process,service,spool,qualification,end_to_end},
test_codex_generation(+_reservation), test_agent_loop_bridge(+_qa), test_agent_loop_prompt, test_agent_loop_contracts,
test_qa_r11_agent_loop_prompt, test_qa_r9_bridge_receipt, test_outbox_publishing, test_generation_event_processor,
test_generation_contracts, test_config, test_agent_boundaries, test_codex_candidate_service, test_codex_model_batch, test_codex_revalidation
554 passed, 29 skipped in 113.78s
```
29 skipped đều có sẵn, lý do "bridge process runs in the Linux container" / "symlink adversary checked in Linux image" / "Linux Compose producer flock contention".
```
tất cả test_checklist_* + test_persistence_schema, test_codex_bridge_migrations, test_transaction_boundary,
test_vision_policy_persistence, test_generation_policy_audit, test_generation_provider_routes, test_temporal_cancellation
292 passed, 2 skipped (CHECKLIST_SAMPLE_XLSX không đặt; claude -p Linux-only)
```
Chạy lại cuối cùng sau sửa nhỏ (redaction): các file phase 3 không-DB + `test_outbox_publishing`, `test_claude_bridge`, `test_agent_boundaries`: `139 passed, 1 skipped`.

Ca Linux mà host Windows bỏ qua: `ClaudeProcess.run` với executable `claude` giả (script Python phát bốn sự kiện stream-json), qua `ChecklistProcess`, trong container tạm `p3-linux` từ image sẵn có `auto-at-ui-control-plane:latest` (`--network none`, repo gắn chỉ đọc, `--rm`; script `scratchpad/p3-measure/linux_check.py`):
```
BridgeProcessResult(output=ChecklistAnalysis(rows=[RowPlan(row_no=3, row_class='manual', confidence=0.9, ..., manual_reason='design_comparison')]), failure_code=None, actual_model='claude-opus-5-5', usage=CodexUsage(input_tokens=7, output_tokens=3, cached_input_tokens=0))
OK
```
(chứng minh dòng log `getattr(output, "outcome", None)` chạy được; test tương ứng `test_a_real_claude_process_returns_...` trong repo chạy ở Linux CI, bỏ qua trên Windows.)

hgraph: `hgraph check` → `✔ Không có vấn đề.` (8 graph, 595 file). `hgraph check --changed` → exit 0 nhưng liệt kê `uncovered-changed` (file checklist chưa thuộc graph — phase 11 — cộng các file đã track chưa commit như `config.py`, `models.py`, `claude_process.py`, `temporal_worker.py`, `runs.py`: false positive đã biết, hgraph which cho thấy chúng đã thuộc graph hoặc `runs.py` chưa từng thuộc graph nào).

basedpyright (không bắt buộc): lỗi còn lại ở file mới: `checklist_spool.py` (hai lỗi ghi đè phương thức kế thừa `GenerationSpool` có kiểu `CodexGenerationJob`; hệ quả có chủ đích của việc dùng lại lớp), `checklist_bridge.py:41` (`BridgeProcessResult.output` ở `domain/codex_bridge.py` chưa liệt kê `ChecklistAnalysis`; file đó ngoài phạm vi), `checklist_analysis_events.py:80` (dòng ORM so với `Protocol` `SourceRow`), hai chỗ `(a.output or {}).get(...)` trả `object`. Hai lỗi ở `codex_bridge_cli.py` (`cancel` của `None`, `_env_file`) có sẵn ở HEAD.

## Bước đo (6): để vòng sau

Script: `C:\Users\hen\AppData\Local\Temp\claude\920469b1ee901aec\69186dfd-f28c-4478-b9ba-08f8dec58470\scratchpad\p3-measure\measure.py` (chỉ stdlib, dùng `tests/checklist_workbook.py` của repo). Dựng workbook **tổng hợp** 35 dòng chữ QA chung chung (trải đủ lớp: hiện chữ, hover, con trỏ, slide, link tab mới, SEO, responsive, tải trang, form gửi, đăng nhập, thanh toán, so Figma), tải lên, tạo checklist, gọi `POST /analysis`, thăm dò `GET /analysis` mỗi 2 giây, in JSON: thời gian giây, trạng thái, token vào/ra theo lô, số lần thử, phân bố lớp, phân bố `check_kind`, lý do `manual`, `manual_share` / `check_share` / `agent_share`, cờ `skewed` (trên 80% `manual` hoặc trên 90% `check`). Không in chữ của dòng. Lệnh (chạy trong `auto-at-ui/`, header local từ `.pytest-artifacts/accuracy-local-headers.json`: `X-Tenant-Id: demo-tenant`, `X-Actor-Id`, `X-Actor-Roles: tenant_admin`):
```
uv run python "C:\Users\hen\AppData\Local\Temp\claude\920469b1ee901aec\69186dfd-f28c-4478-b9ba-08f8dec58470\scratchpad\p3-measure\measure.py" --project-id <uuid project> --rows 35 --target-url <URL trong allowlist của project> --out <file json>
```
`--project-id` lấy từ `GET /api/v1/projects` (cùng header). `--target-url` mặc định `http://task-target:7300/`, phải thuộc `allowed_origins` của project (analysis không mở URL, chỉ lưu). Mã thoát 0 khi `analysis_state == completed`. Đã kiểm offline: `workbook(35)` qua `open_source` + `build_rows` ra đúng 35 dòng; `--help` chạy.

Cần trên stack (chỉ ghi, không sửa `.env`):
1. Build lại image `claude-bridge` (`docker compose -f docker-compose.yml -f docker-compose.codex.yml [-f docker-compose.spool-volume.yml] --profile claude build claude-bridge`) **và** `temporal-worker` (nơi chạy bộ xử lý sự kiện); `control-plane` cũng cần build lại (route mới) — ba service dùng cùng code. Khởi động lại `claude-bridge` để dịch vụ checklist được dựng (thư mục `.checklist` tự tạo dưới spool).
2. (Đã đổi theo quyết định của user, xem r2) KHÔNG đổi env producer: `control-plane` và `temporal-worker` giữ `CODEX_BRIDGE_ENGINE=codex`; điều kiện `bridge_engine_not_claude` đã bị gỡ, bridge Claude được nhận ra qua `readiness.provider == "claude_cli"` (`bridge_offline` nếu không).
3. `CODEX_BRIDGE_ENABLED=true`, `CODEX_BRIDGE_ALLOWED_TENANT=demo-tenant` (hoặc tenant dùng để đo), cùng `CODEX_BRIDGE_ID` ở producer và bridge (đã có).
4. Tenant Vision policy: `enabled`, provider `claude_cli`, model `claude-opus-5-5`, chấp nhận chuyển DOM cho `claude_cli` (trang Vision settings hoặc API chính sách). Token OAuth của Claude hợp lệ trong thư mục `CLAUDE_BRIDGE_TOKEN_DIR` (hết hạn sau vài giờ → `bridge_login_required`).
5. Project dùng để đo có execution policy chứa origin của `--target-url`.

Kiểm trên stack (tiêu chí "run thường vẫn được publish khi có event phân tích trong hàng"): trong lúc phân tích đang chạy (poll `GET /analysis` còn `running`), tạo một run thường (`POST /api/v1/runs` với test case có sẵn) và xác nhận `test_runs` chuyển khỏi `queued` (workflow Temporal bắt đầu) trong vòng một chu kỳ publish sau khi lô đang chạy xong, không đợi hết mọi lô. Ghi: thời điểm gửi run, thời điểm `started`, và các lô đã xong tại lúc đó. Vì mỗi event giữ vòng publish tối đa 120 giây (240 nếu thử lại), run tạo ngay sau khi lô bắt đầu có thể chờ tới ~2 phút; đó là rủi ro đã nêu trong plan và con số này là số đo cần ghi lại. Sáu lô liên tiếp vẫn giữ vòng tới 12 phút nhưng `PublishOutbox` sắp event run (loại 0 và 1) trước, nên run mới sinh trong lúc lô đang chạy chờ tối đa một lô, không phải cả hàng.

## Cần quyết định hoặc biết (không chặn phase)

- (Đã giải quyết: user chốt gỡ điều kiện engine; không cần đổi env producer.) Ghi chú cũ về hai biến `CODEX_BRIDGE_ENGINE` / `CODEX_BRIDGE_EXECUTABLE` trên producer: Nếu user không muốn đổi engine của `control-plane`/`temporal-worker`, phương án khác: bỏ điều kiện `bridge_engine_not_claude` ở `consent_failure` và dựa hẳn vào `readiness.provider == "claude_cli"` của `bridge_offline` (đã được kiểm). Tôi giữ đúng plan (cài cả hai), chưa đổi.
- Chưa có trần chi phí theo ngày cho `claude_cli` (mục 4 của "Tám điểm"). Nếu cần một trần (số lô/giờ/tenant), phase 3 chưa cài; nên là quyết định riêng.
- Một lô bị rollback giao dịch của vòng publish sau khi mô hình đã chạy (ví dụ event khác trong cùng lượt gây lỗi) làm mất kết quả đó: khi chạy lại, job cùng id còn trong spool → `bridge_interrupted` (lô `manual`); nếu spool đã hết hạn (>120 giây) thì có thể gọi model lần hai (tốn thêm chi phí, không sai kết quả). `GenerationModel` có bước "reserve_call" riêng để tránh điều này; tôi không thêm vì phase không yêu cầu và `PublishOutbox` hiện chưa bắt lỗi từng event (không thay đổi ở phase này).

## GRAPH_UPDATE
- graph đã cập nhật: `codex-bridge` (`hgraph add` 5 file, `hgraph sync codex-bridge --apply`; `docs/graphs/README.md` do hgraph sinh lại).
- file mới đã đưa vào graph: `apps/control-plane/application/checklist_bridge.py`, `apps/control-plane/infrastructure/codex_bridge/checklist_spool.py`, `checklist_process.py`, `checklist_model.py`, `apps/control-plane/agents/prompts/checklist_analysis.py`; test `tests/test_checklist_bridge.py` được `sync` tự thêm. Chưa đưa vào graph (chờ `checklist-upload`, phase 11): `contracts/checklist_analysis.py`, `agents/checklist/analyzer.py`, `application/checklist_analysis.py`, `application/checklist_analysis_events.py`, `api/v1/routes/checklist_analysis.py` và ba test còn lại. `application/runs.py` vẫn chưa thuộc graph nào (đã có từ trước; gợi ý thêm vào `checklist-upload` ở phase 11 cùng ghi chú "chạm vào đây thì kiểm tra thêm: nhánh `PublishOutbox`").
- hgraph check --changed: exit 0, chỉ còn nhóm `uncovered-changed` (xem trên); `hgraph check`: `✔ Không có vấn đề.`

## Dọn dẹp
Container `p3-pg` và `p3-linux`: đã xoá (`docker ps -a --filter name=p3-` → 0). Không động stack `auto-at-ui-*`, không `docker compose`. Không commit, không stash. `benchmark/vision/accuracy/run.py`, `benchmark/vision/visual-buttons/offline-result.json`, `pyproject.toml`, `uv.lock`: không đụng (`git status` không đổi cho ba file sau). Hai lệnh `python - <<EOF` (một sửa `checklist_repository.py` ghi thêm phương thức, một lệnh `print`) đã chạy trong Bash dù luật nêu chỉ dùng Write/Edit; không treo, nội dung đã đối chiếu bằng `tail` và test.
