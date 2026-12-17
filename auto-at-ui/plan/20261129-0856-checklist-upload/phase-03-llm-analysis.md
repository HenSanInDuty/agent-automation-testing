---
phase: 3
title: "Phân tích bằng Claude, sửa bảng"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [1]
---
## Mục tiêu
Model `claude_cli` (qua bridge Claude) phân loại mỗi dòng vào `check` / `agent` / `manual` theo schema đóng; người sửa
được bảng theo lô; `plan_hash` tính lại sau mỗi lần sửa. Phủ acceptance 2.

## Database Impact
Không migration. Ghi `checklist_analyses` (một hàng mỗi lô), `checklist_rows.plan` / `plan_source` / `edited_by`,
`checklists.state` / `plan_hash` / `failure_reason`, `outbox_events` (event mới), `audit_events`.

## File liên quan
Tạo:
- `packages/contracts/src/auto_at/contracts/checklist_analysis.py` — `CheckKind` (catalog đóng mười loại:
  `text_present`, `viewport_visible`, `link_target_blank`, `cursor_on_hover`, `style_on_hover`, `attribute_literal`,
  `seo_meta`, `url_slug`, `carousel_autoplay`, `network_state`), whitelist `params` theo loại, `TargetRef`, `RowPlan`,
  `ChecklistAnalysis`, và contract bridge riêng `ChecklistAnalysisJob` / `ChecklistAnalysisResponse`.
- `apps/control-plane/agents/checklist/__init__.py`, `apps/control-plane/agents/checklist/analyzer.py`
- `apps/control-plane/agents/prompts/checklist_analysis.py` — `PROMPT_VERSION = "checklist-analysis-v1"`.
- `apps/control-plane/application/checklist_analysis.py` — use case yêu cầu phân tích, sửa dòng theo lô.
- `apps/control-plane/application/checklist_analysis_events.py` — processor của event `agent.checklist_analysis.requested.v1`.
- `apps/control-plane/application/checklist_bridge.py` — phía bridge: `ChecklistBridgeService.run_once`.
- `apps/control-plane/infrastructure/codex_bridge/checklist_spool.py` — spool riêng, thư mục `.checklist` dưới spool của bridge.
- `apps/control-plane/infrastructure/codex_bridge/checklist_process.py` — phía bridge: chạy job bằng `ClaudeProcess`.
- `apps/control-plane/infrastructure/codex_bridge/checklist_model.py` — phía control plane: ghi job vào spool, chờ response.
- `apps/control-plane/api/v1/routes/checklist_analysis.py`
- `tests/test_checklist_analysis_contract.py`, `tests/test_checklist_analyzer.py`, `tests/test_checklist_analysis_routes.py`,
  `tests/test_checklist_bridge.py`

Sửa:
- `apps/control-plane/agents/prompts/README.md` — thêm hàng và version.
- `apps/control-plane/application/runs.py` — `PublishOutbox.execute` (`:427-451`) chỉ xử lý sáu loại event và bỏ qua
  loại lạ: thêm tham số handler và nhánh cho event phân tích.
- `apps/control-plane/infrastructure/workflows/temporal_worker.py` — dựng processor và truyền vào `publish_forever` (`:47-91`).
- `apps/control-plane/application/codex_bridge.py` — vòng phục vụ gọi `generation.run_once()` (`:119-123`): thêm lời gọi
  dịch vụ checklist khi có.
- `apps/control-plane/codex_bridge_cli.py` — engine `claude` (`:48-53`): dựng `ChecklistBridgeService` và truyền vào.
- `apps/control-plane/infrastructure/codex_bridge/claude_process.py` — chỉ khi cần: `run` đọc `request.provider`,
  `request.model`, `request.stage` (`:74-99`, `:260`); `ChecklistAnalysisJob` mang đủ ba trường này (`provider =
  "claude_cli"`, `model = "claude-opus-5-5"`, `stage = "analysis"`) để dùng lại không sửa. Sửa kiểu chú thích nếu
  type-check đòi, không đổi hành vi job Vision.
- `apps/control-plane/api/v1/router.py`, `api/v1/dependencies/checklists.py`,
  `infrastructure/persistence/checklist_repository.py` — thêm phần của phase (ngoại lệ trong `plan.md`).
- `docs/claude-local-bridge.md` — ghi loại job mới và việc phải build lại `claude-bridge`.

Không đụng: `contracts/generation.py`, `contracts/codex_bridge.py`, `contracts/codex_generation.py` (hash ghim bởi test),
`generation_spool.py`, `application/codex_generation_bridge.py`, prompt `agent-loop-v4`, `GenerationProviderPolicy`.
Lý do viết spool và service riêng (ladder): lớp cũ gắn cứng `CodexGenerationJob` (`model: Literal["gpt-6-luna"]`,
`generation_spool.py:6-24`, `codex_generation_bridge.py`) và có test ghim; tổng quát hoá chúng rủi ro hơn khoảng 200
dòng mã song song.

## Luồng dữ liệu của phase này
`POST /checklists/{id}/analysis` → `SUBMIT_GENERATION` → kiểm điều kiện, mỗi điều kiện một mã lỗi:
`bridge_disabled` (`codex_bridge_enabled`), `bridge_tenant_mismatch` (`codex_bridge_allowed_tenant`),
~~`bridge_engine_not_claude`~~ (bỏ, user chốt 2026-11-29: producer giữ engine `codex`; bridge đang chạy phải báo `provider == "claude_cli"` ở `bridge_offline`), `vision_policy_disabled` (`VisionPolicy.enabled`), `provider_not_claude_cli`,
`dom_transfer_not_accepted` (`codex.dom_transfer_accepted` và `dom_transfer_provider == "claude_cli"`),
`bridge_offline` (`bridge_readiness`), `transfer_not_acknowledged` (`accept_text_transfer` khác `true`) → chia lô 35
dòng theo thứ tự `row_no` (khu vực chỉ là ngữ cảnh trong dòng) → một transaction: mỗi lô một hàng `checklist_analyses`
(`queued`) + một outbox event, audit `checklist.analysis.requested` (provider, model, số dòng), state `analyzing` → 202.
Publisher: mỗi event xử lý một lô (tối đa 120 giây): prompt đặt dòng trong khối untrusted, chỉ năm cột → job vào spool
`.checklist` → bridge Claude chạy với `response.schema.json` của `ChecklistAnalysis` → response → kiểm contract → sai
thì thử lại một lần → vẫn sai, quá hạn, hoặc output vượt 65 536 byte thì các dòng của lô thành `manual`
(`analysis_failed`) → ghi `plan`, `plan_source = "model"`. Lô cuối xong: tính `plan_hash`, state `analyzed`. Bridge hỏng
ở mức không thử lại được (offline, login): state về `parsed` kèm `failure_reason`.
Hậu kiểm từng `RowPlan` (đều ép về `manual`, không bao giờ nâng lên): `confidence` < `checklist_min_confidence`;
`agent_task` chứa từ khoá thay đổi dữ liệu (danh sách trong contract: gửi, đăng ký, đăng nhập, nạp, thanh toán, xoá, đặt
hàng, tải, submit, register, login, pay, delete, download, `password=`); `literal_id` không xuất hiện nguyên văn trong
ô nguồn; `params` ngoài whitelist.
`PUT /checklists/{id}/rows` → kiểm từng `RowPlan` bằng cùng contract và hậu kiểm → state `running` thì 409
`checklist_running` → ghi, `plan_source = "human"`, `edited_by`, audit `checklist.row.edited` (row_no, hash trước / sau)
→ `plan_hash` mới → state `resolved` / `approved` / `done` lùi về `analyzed`.

## Convention áp dụng
`AGENTS.md` mục "Code organization rules" (prompt chỉ ở `agents/prompts/`, cập nhật README và version; agent trả đề
xuất có cấu trúc, không đổi suite hay verdict). Mục "Required checks" 5: báo cáo phase ghi đủ tám điểm (model và
provider, phân loại dữ liệu, redaction, giới hạn chi phí và tần suất, dữ liệu đánh giá, ranh giới duyệt, audit, fallback).

## Graph liên quan
Đọc trước: `docs/graphs/codex-bridge*`, `hgraph impact apps/control-plane/application/runs.py`,
`hgraph impact apps/control-plane/application/codex_bridge.py`, `hgraph impact apps/control-plane/codex_bridge_cli.py`.
Sau phase: `hgraph check --changed`; `hgraph sync codex-bridge`.

## Các bước thực hiện
1. Contract + validator + hậu kiểm; prompt + README. Prompt cho phép cả mười loại check (hai loại động chưa có renderer
   sẽ được phase 5 đánh dấu `kind_not_supported` và coi như `manual`).
2. Spool, process, service phía bridge; nối vào vòng phục vụ và CLI; model phía control plane.
3. Event: nhánh trong `PublishOutbox`, processor, nối trong `temporal_worker.py`.
4. Analyzer, use case, provider, route.
5. Build lại image `claude-bridge` và `temporal-worker` (xem memory "Local stack startup"; bridge cũ từng crash khi gặp
   dữ liệu lạ).
6. **Đo thật (đã có đồng ý trong `plan.md`, tối đa 35 dòng sheet Home):** chạy một lô qua bridge, ghi thời gian, số
   token, phân bố lớp. Không dán nguyên văn dòng vào báo cáo.
7. Test, `ruff`.

## Unit test phải viết
- Contract: thiếu dòng, trùng dòng, `check` không có `check_kind`, `params` ngoài whitelist, `agent` thiếu `agent_task`,
  `manual` thiếu `manual_reason` → từ chối.
- Hậu kiểm: `confidence` 0,59 → `manual`; 0,6 giữ nguyên; `agent_task` "bấm nút Gửi form liên hệ" → `manual`
  (`agent_task_mutating`); `literal_id` không có trong ô → `manual`.
- Analyzer với model giả: hợp lệ; sai rồi đúng ở lần thử lại; sai hai lần → lô `manual`; quá hạn → `manual`; output
  vượt 65 536 byte → `manual`.
- Prompt: bytes gửi đi không chứa marker đặt ở cột ghi chú, cột kết quả, tên file, URL đích; năm cột nằm trong khối
  untrusted; ô chứa "ignore previous instructions" không đổi được schema output (kiểm ở mức validator).
- Điều kiện consent: tám điều kiện, mỗi điều kiện thiếu → mã riêng, 0 hàng `checklist_analyses`, 0 outbox event.
- Event: `PublishOutbox` gọi handler cho event mới; sáu loại event cũ vẫn đi đúng nhánh (hồi quy).
- `PUT rows`: `plan_hash` đổi; `approved` lùi về `analyzed`; `running` → 409; audit không chứa nội dung dòng.
- Bridge: job checklist không làm đổi bytes prompt và argv của job Vision (test ghim hiện có vẫn xanh); engine `codex`
  không khởi tạo dịch vụ checklist.

## Tiêu chí xong (checklist)
- [ ] Acceptance 2 đạt bằng test.
- [ ] Một lô thật chạy qua bridge Claude; thời gian, token, phân bố lớp có trong báo cáo.
- [ ] Hash contract `codex-dom-v11`, contract `generation-v1` và prompt `agent-loop-v4` không đổi.
- [ ] Một run thường vẫn được publish khi có event phân tích trong hàng (thử trên stack).
- [ ] README prompt cập nhật; tám điểm của "Required checks" 5 có trong báo cáo.

## Rủi ro & tín hiệu nhận biết hỏng
- Event phân tích không bao giờ được xử lý: nhánh trong `PublishOutbox` thiếu (event rơi vào `else: continue`).
- Sáu lô liên tiếp giữ vòng publish tới 12 phút: run khác chờ. Chấp nhận ở bản này; ghi số đo.
- Phân bố lớp lệch (trên 80% `manual` hoặc trên 90% `check`): xem lại prompt trước khi sang phase 5.
- Consent DOM được dùng cho chữ checklist là quyết định user đã chốt; ghi lại nguyên văn trong ADR-049 (phase 5).
