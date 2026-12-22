---
graph: vision-agent-loop
feature: Vòng agent loop Vision
owner: be
entrypoints:
  - apps/control-plane/application/vision_agent_loop.py
conventions:
  - docs/code-standards.md
db: []
related_graphs: []
files:
  - path: apps/control-plane/agents/prompts/agent_loop.py
    role: other
  - path: apps/control-plane/agents/shared/redaction.py
    role: other
  - path: apps/control-plane/agents/shared/runtime.py
    role: other
  - path: apps/control-plane/agents/shared/vision_providers.py
    role: other
  - path: apps/control-plane/agents/vision/codex_service.py
    role: service
  - path: apps/control-plane/agents/vision/intent.py
    role: other
  - path: apps/control-plane/application/codex_candidates.py
    role: other
  - path: apps/control-plane/application/vision_agent_loop.py
    role: other
  - path: apps/control-plane/application/vision_model_batch.py
    role: model
  - path: apps/control-plane/application/vision_operations.py
    role: other
  - path: apps/control-plane/application/vision_origins.py
    role: other
  - path: apps/control-plane/application/vision_results.py
    role: other
  - path: apps/control-plane/config.py
    role: other
  - path: apps/control-plane/domain/entities.py
    role: service
  - path: apps/control-plane/domain/ports.py
    role: service
  - path: apps/control-plane/domain/verified_text.py
    role: service
  - path: apps/control-plane/domain/vision_agent_safety.py
    role: service
  - path: apps/control-plane/domain/vision_coverage.py
    role: service
  - path: apps/control-plane/domain/vision_task_assessment.py
    role: service
  - path: apps/control-plane/infrastructure/observability/logging.py
    role: other
  - path: apps/control-plane/infrastructure/workflows/vision_publisher.py
    role: other
  - path: packages/contracts/src/auto_at/contracts/agent.py
    role: other
  - path: packages/contracts/src/auto_at/contracts/execution.py
    role: other
  - path: packages/contracts/src/auto_at/contracts/vision.py
    role: other
  - path: tests/test_agent_loop_prompt.py
    role: test
  - path: tests/test_qa_debt_f4_nfc.py
    role: test
  - path: tests/test_qa_p10_verified_text.py
    role: test
  - path: tests/test_qa_p3_page_text_snapshot.py
    role: test
  - path: tests/test_qa_r11_agent_loop_prompt.py
    role: test
  - path: tests/test_qa_r8_agent_evidence.py
    role: test
  - path: tests/test_vision_agent_evidence_flags.py
    role: test
  - path: tests/test_vision_agent_loop.py
    role: test
  - path: tests/test_vision_agent_loop_qa.py
    role: test
  - path: tests/test_vision_agent_safety.py
    role: test
  - path: tests/test_vision_agent_task_assessment.py
    role: test
  - path: tests/test_vision_logs_routes.py
    role: test
  - path: tests/test_vision_verified_text.py
    role: test
updated: 2026-12-22
generated_by: hgraph 1.0.0
---


# Vòng agent loop Vision

## Chức năng này làm gì

Người dùng chọn `engine=agent_loop` khi tạo session Vision. Processor `VisionAgentLoopProcessor` lặp: observe DOM, render snapshot
(ref `version:n`, cắt theo `vision_agent_snapshot_chars`; có chữ trang thì thêm mục `page text` sau danh sách control, tối đa 1/4 trần, capability `page-text-v1` chỉ do phiên agent-loop yêu cầu), gọi model qua bridge (`agent-loop-v4`), kiểm an toàn bằng code
(`domain/vision_agent_safety.py`), chạy từng action qua `ExecuteVisualOperation`, dừng batch khi trang đổi, ghi step log
(`visual_agent_steps`) rồi lặp tới `agent_done` / `agent_stopped` / `agent_step_limit` / `session_timeout`. Không restore/replay.

## Vì sao các file này ảnh hưởng lẫn nhau

`vision_publisher.py` chọn processor theo `record.exploration_engine` (planner v4 giữ nguyên ở `vision_trace_events.py`).
`vision_agent_loop.py` dựng `VisualWorkerOpen(agent_mode=True, blocked_action_terms=BLOCKED_ACTION_TERMS)`; danh sách từ khoá chỉ có
một nguồn ở `vision_agent_safety.py` và worker (`vision-operations.ts`) khớp kiểu "chứa" không bỏ dấu, nên đổi danh sách phải giữ cả
dạng có dấu và không dấu. Prompt ở `agents/prompts/agent_loop.py`; ref/snapshot render ở đây phải khớp định dạng prompt nêu.
`vision_results.py` chỉ đọc step log để thêm `agent_step` vào trace. Ngân sách operation của worker `1 + max_states*(2*max_hops+3)`
phải >= 401 (hằng `WORKER_MAX_STATES`/`WORKER_MAX_HOPS`).

## Chạm vào đây thì phải kiểm tra thêm

- Worker Playwright (graph `playwright-vision-worker`): đổi mã outcome (`origin_blocked`, `sensitive_action_blocked`, `stale_dom_snapshot`) hoặc cách
  worker tính fingerprint sau `type` thì phải xem lại `stop_cause()`.
- Bridge (graph `codex-bridge`): `agent_context`, trần `AGENT_REQUEST_MAX_BYTES`, mỗi lần gọi (retry, stage image) đều qua `CodexCallBudget.reserve`.
- DB `visual_agent_steps` (phase 1): `record_agent_step` redact và fence; `agent_steps(scope)` chưa có trên `SqlAlchemyVisualTraceRepository` nên
  trace chỉ có `agent_step` khi repository đó được nối `agent_steps`.
- ADR 048: `worker_capabilities(..., frozen_clock=True)` (một lời gọi duy nhất trong `vision_agent_loop.py`) xin capability `agent-frozen-clock-v1`
  để worker dừng đồng hồ trang giữa các thao tác (carousel autoplay không làm state lệch trong lúc model nghĩ). Gỡ đối số này là rollback;
  nội dung hiện sau timer chỉ thấy khi agent chạy thao tác kế tiếp (kể cả `wait`), prompt `agent-loop-v4` không đổi.
- ADR-047 (graph `agent-task-draft`, phase 16): phiên `completed` + `task_assessment.status == "achieved"` + `verified_text` là đầu vào của
  `POST .../test-draft`; chạy thật trên fixture (`reports/phase-16/be-developer-r1.md`): 8/8 phiên kỳ vọng `achieved` ra `achieved` (1 phiên trang nhãn "Password" ra `blocked`), nhưng
  `search-results` hai lần liền `verified_text` rỗng (0 ứng viên). Văn bản tự do model viết (`task_assessment.summary/checks`,
  `visual_agent_steps.memory/evaluation_previous_goal/next_goal`) chép lại giá trị mà tác giả task viết trong câu task (`Demo1234`, `Viết báo cáo`):
  đây là nơi ngoài danh sách khai báo của ADR-047 nếu giá trị trùng với giá trị người yêu cầu nhập. Đổi prompt `agent-loop-v4` hay
  `vision_task_assessment.py` là đổi cả đầu vào này lẫn kết quả đo phase 16.
- ADR-047 phase 17: `_loop` gom các chữ agent đã yêu cầu gõ (`typed`, chỉ bộ nhớ, kể cả thao tác bị bỏ qua) và truyền cho `verify_quotes`; ứng viên chứa chữ đó nhận cờ
  `derived_from_typed` trong `task_assessment.verified_text.items[]` (additive trên schema `v1`; key vắng khi false). Không gọi model thêm, không đổi prompt `agent-loop-v4`.
  Từ 2026-11-28 `typed` giữ `(chữ, vị trí bước type)` (`note_typed`, gọi sau `_record`; ô password/nhạy cảm không có vị trí) và item có thêm `typed_step` khi chỉ một bước chứa nó; page text có thêm kind `item` (`li`) từ worker.
- Benchmark `benchmark/vision/accuracy/evidence.py` đọc mọi operation (purpose chỉ `setup`/`explore`).
- ADR-040, ba cờ mặc định tắt chỉ `job-worker` đọc (`VISION_AGENT_CLICK_CONTEXT_ENABLED`, `VISION_AGENT_DOM_PATH_ENABLED`,
  `VISION_AGENT_INVENTORY_ENABLED`): `worker_capabilities()` quyết định capability gửi worker (`click-context-v1`, `agent-dom-path-v1`);
  `_save_inventory` ghi `page_inventory` qua `domain/vision_coverage.py`; `VisualExecutedClick` (contracts `vision.py`) có
  `scroll_x/scroll_y/url_fingerprint` tuỳ chọn và serializer bỏ key vắng để payload/revision cũ không đổi. Đổi các trường này
  phải xem lại `benchmark/vision/accuracy/evidence.py` (graph `vision-accuracy-harness`) và worker (graph `playwright-vision-worker`).

<!-- hgraph:begin auto -->

## Quan hệ file — hgraph tự sinh, ĐỪNG sửa tay

Cập nhật: 2026-12-22 · `hgraph sync vision-agent-loop --apply` để tạo lại.

| File | Vai trò | Import (trong graph) | Bị import bởi (trong graph) |
|---|---|---|---|
| `apps/control-plane/agents/prompts/agent_loop.py` | other | `apps/control-plane/agents/shared/redaction.py` | `apps/control-plane/application/vision_agent_loop.py`<br>`tests/test_agent_loop_prompt.py`<br>`tests/test_qa_p3_page_text_snapshot.py`<br>`tests/test_qa_r11_agent_loop_prompt.py`<br>`tests/test_vision_agent_loop.py`<br>`tests/test_vision_agent_task_assessment.py` |
| `apps/control-plane/agents/shared/redaction.py` | other | — | `apps/control-plane/agents/prompts/agent_loop.py`<br>`apps/control-plane/agents/vision/codex_service.py` |
| `apps/control-plane/agents/shared/runtime.py` | other | `apps/control-plane/config.py`<br>`apps/control-plane/agents/shared/vision_providers.py` | `apps/control-plane/application/codex_candidates.py`<br>`apps/control-plane/application/vision_agent_loop.py`<br>`apps/control-plane/application/vision_model_batch.py`<br>`tests/test_vision_agent_loop.py` |
| `apps/control-plane/agents/shared/vision_providers.py` | other | — | `apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/application/codex_candidates.py`<br>`apps/control-plane/application/vision_agent_loop.py` |
| `apps/control-plane/agents/vision/codex_service.py` | service | `apps/control-plane/agents/shared/redaction.py` | `apps/control-plane/application/codex_candidates.py`<br>`apps/control-plane/application/vision_agent_loop.py`<br>`tests/test_agent_loop_prompt.py` |
| `apps/control-plane/agents/vision/intent.py` | other | — | `apps/control-plane/application/vision_agent_loop.py` |
| `apps/control-plane/application/codex_candidates.py` | other | `apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/agents/shared/vision_providers.py`<br>`apps/control-plane/agents/vision/codex_service.py`<br>`apps/control-plane/application/vision_model_batch.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | `apps/control-plane/application/vision_agent_loop.py` |
| `apps/control-plane/application/vision_agent_loop.py` | other | `apps/control-plane/agents/prompts/agent_loop.py`<br>`apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/agents/shared/vision_providers.py`<br>`apps/control-plane/agents/vision/codex_service.py`<br>`apps/control-plane/agents/vision/intent.py`<br>`apps/control-plane/domain/entities.py`<br>`apps/control-plane/domain/verified_text.py`<br>`apps/control-plane/domain/vision_agent_safety.py`<br>`apps/control-plane/domain/vision_task_assessment.py`<br>`apps/control-plane/application/codex_candidates.py`<br>`apps/control-plane/application/vision_model_batch.py`<br>`apps/control-plane/application/vision_operations.py`<br>`apps/control-plane/application/vision_origins.py` | `apps/control-plane/infrastructure/workflows/vision_publisher.py`<br>`tests/test_agent_loop_prompt.py`<br>`tests/test_qa_debt_f4_nfc.py`<br>`tests/test_qa_p3_page_text_snapshot.py`<br>`tests/test_qa_r11_agent_loop_prompt.py`<br>`tests/test_qa_r8_agent_evidence.py`<br>`tests/test_vision_agent_evidence_flags.py`<br>`tests/test_vision_agent_loop.py`<br>`tests/test_vision_agent_loop_qa.py`<br>`tests/test_vision_agent_task_assessment.py`<br>`tests/test_vision_logs_routes.py`<br>`tests/test_vision_verified_text.py` |
| `apps/control-plane/application/vision_model_batch.py` | model | `apps/control-plane/agents/shared/runtime.py` | `apps/control-plane/application/codex_candidates.py`<br>`apps/control-plane/application/vision_agent_loop.py` |
| `apps/control-plane/application/vision_operations.py` | other | `apps/control-plane/domain/entities.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | `apps/control-plane/application/vision_agent_loop.py` |
| `apps/control-plane/application/vision_origins.py` | other | — | `apps/control-plane/application/vision_agent_loop.py` |
| `apps/control-plane/application/vision_results.py` | other | — | `tests/test_qa_p10_verified_text.py`<br>`tests/test_vision_agent_loop.py`<br>`tests/test_vision_agent_task_assessment.py` |
| `apps/control-plane/config.py` | other | — | `apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/infrastructure/observability/logging.py`<br>`tests/test_qa_p3_page_text_snapshot.py`<br>`tests/test_qa_r8_agent_evidence.py`<br>`tests/test_vision_agent_evidence_flags.py`<br>`tests/test_vision_agent_loop.py`<br>`tests/test_vision_agent_task_assessment.py`<br>`tests/test_vision_logs_routes.py` |
| `apps/control-plane/domain/entities.py` | service | `packages/contracts/src/auto_at/contracts/agent.py`<br>`packages/contracts/src/auto_at/contracts/execution.py` | `apps/control-plane/application/vision_agent_loop.py`<br>`apps/control-plane/application/vision_operations.py`<br>`apps/control-plane/domain/ports.py` |
| `apps/control-plane/domain/ports.py` | service | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/domain/entities.py` | `apps/control-plane/application/vision_operations.py` |
| `apps/control-plane/domain/verified_text.py` | service | — | `apps/control-plane/application/vision_agent_loop.py`<br>`tests/test_qa_debt_f4_nfc.py`<br>`tests/test_qa_p10_verified_text.py`<br>`tests/test_vision_verified_text.py` |
| `apps/control-plane/domain/vision_agent_safety.py` | service | — | `apps/control-plane/application/vision_agent_loop.py`<br>`tests/test_qa_r11_agent_loop_prompt.py`<br>`tests/test_vision_agent_loop.py`<br>`tests/test_vision_agent_loop_qa.py`<br>`tests/test_vision_agent_safety.py`<br>`tests/test_vision_agent_task_assessment.py` |
| `apps/control-plane/domain/vision_coverage.py` | service | — | — |
| `apps/control-plane/domain/vision_task_assessment.py` | service | — | `apps/control-plane/application/vision_agent_loop.py`<br>`tests/test_vision_agent_task_assessment.py` |
| `apps/control-plane/infrastructure/observability/logging.py` | other | `apps/control-plane/config.py` | `apps/control-plane/application/codex_candidates.py`<br>`apps/control-plane/application/vision_operations.py` |
| `apps/control-plane/infrastructure/workflows/vision_publisher.py` | other | `apps/control-plane/application/vision_agent_loop.py` | — |
| `packages/contracts/src/auto_at/contracts/agent.py` | other | — | `apps/control-plane/domain/entities.py` |
| `packages/contracts/src/auto_at/contracts/execution.py` | other | — | `apps/control-plane/domain/entities.py`<br>`apps/control-plane/domain/ports.py` |
| `packages/contracts/src/auto_at/contracts/vision.py` | other | — | — |
| `tests/test_agent_loop_prompt.py` | test | `apps/control-plane/agents/prompts/agent_loop.py`<br>`apps/control-plane/agents/vision/codex_service.py`<br>`apps/control-plane/application/vision_agent_loop.py` | `tests/test_qa_p3_page_text_snapshot.py` |
| `tests/test_qa_debt_f4_nfc.py` | test | `apps/control-plane/application/vision_agent_loop.py`<br>`apps/control-plane/domain/verified_text.py`<br>`tests/test_vision_verified_text.py` | — |
| `tests/test_qa_p10_verified_text.py` | test | `apps/control-plane/application/vision_results.py`<br>`apps/control-plane/domain/verified_text.py`<br>`tests/test_vision_agent_loop.py`<br>`tests/test_vision_agent_task_assessment.py` | — |
| `tests/test_qa_p3_page_text_snapshot.py` | test | `apps/control-plane/agents/prompts/agent_loop.py`<br>`apps/control-plane/application/vision_agent_loop.py`<br>`apps/control-plane/config.py`<br>`tests/test_agent_loop_prompt.py` | — |
| `tests/test_qa_r11_agent_loop_prompt.py` | test | `apps/control-plane/agents/prompts/agent_loop.py`<br>`apps/control-plane/application/vision_agent_loop.py`<br>`apps/control-plane/domain/vision_agent_safety.py`<br>`tests/test_vision_agent_loop.py` | — |
| `tests/test_qa_r8_agent_evidence.py` | test | `apps/control-plane/application/vision_agent_loop.py`<br>`apps/control-plane/config.py` | — |
| `tests/test_vision_agent_evidence_flags.py` | test | `apps/control-plane/application/vision_agent_loop.py`<br>`apps/control-plane/config.py`<br>`tests/test_vision_agent_loop.py` | — |
| `tests/test_vision_agent_loop.py` | test | `apps/control-plane/agents/prompts/agent_loop.py`<br>`apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/application/vision_agent_loop.py`<br>`apps/control-plane/application/vision_results.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/domain/vision_agent_safety.py` | `tests/test_qa_p10_verified_text.py`<br>`tests/test_qa_r11_agent_loop_prompt.py`<br>`tests/test_vision_agent_evidence_flags.py`<br>`tests/test_vision_agent_loop_qa.py`<br>`tests/test_vision_agent_task_assessment.py`<br>`tests/test_vision_verified_text.py` |
| `tests/test_vision_agent_loop_qa.py` | test | `apps/control-plane/application/vision_agent_loop.py`<br>`apps/control-plane/domain/vision_agent_safety.py`<br>`tests/test_vision_agent_loop.py` | — |
| `tests/test_vision_agent_safety.py` | test | `apps/control-plane/domain/vision_agent_safety.py` | — |
| `tests/test_vision_agent_task_assessment.py` | test | `apps/control-plane/agents/prompts/agent_loop.py`<br>`apps/control-plane/application/vision_agent_loop.py`<br>`apps/control-plane/application/vision_results.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/domain/vision_agent_safety.py`<br>`apps/control-plane/domain/vision_task_assessment.py`<br>`tests/test_vision_agent_loop.py` | `tests/test_qa_p10_verified_text.py`<br>`tests/test_vision_verified_text.py` |
| `tests/test_vision_logs_routes.py` | test | `apps/control-plane/config.py`<br>`apps/control-plane/application/vision_agent_loop.py` | — |
| `tests/test_vision_verified_text.py` | test | `apps/control-plane/application/vision_agent_loop.py`<br>`apps/control-plane/domain/verified_text.py`<br>`tests/test_vision_agent_loop.py`<br>`tests/test_vision_agent_task_assessment.py` | `tests/test_qa_debt_f4_nfc.py` |

### Ranh giới (blast radius ra ngoài graph)

- **File ngoài graph đang gọi vào** (217): `apps/control-plane/agents/checklist/analyzer.py`, `apps/control-plane/agents/healing/service.py`, `apps/control-plane/agents/reporting/executor.py`, `apps/control-plane/agents/reporting/service.py`, `apps/control-plane/agents/shared/evidence.py`, `apps/control-plane/agents/shared/gemini.py`, `apps/control-plane/agents/shared/openrouter.py`, `apps/control-plane/agents/triage/executor.py`, `apps/control-plane/agents/triage/service.py`, `apps/control-plane/agents/vision/evidence.py`, `apps/control-plane/agents/vision/executor.py`, `apps/control-plane/api/v1/dependencies/authorization.py`, `apps/control-plane/api/v1/dependencies/checklists.py`, `apps/control-plane/api/v1/dependencies/generation_policy.py`, `apps/control-plane/api/v1/dependencies/vision.py`, `apps/control-plane/api/v1/routes/activities.py`, `apps/control-plane/api/v1/routes/auth.py`, `apps/control-plane/api/v1/routes/catalog.py`, `apps/control-plane/api/v1/routes/checklist_runs.py`, `apps/control-plane/api/v1/routes/checklists.py`, `apps/control-plane/api/v1/routes/demo.py`, `apps/control-plane/api/v1/routes/generation.py`, `apps/control-plane/api/v1/routes/operations.py`, `apps/control-plane/api/v1/routes/proposals.py`, `apps/control-plane/api/v1/routes/runs.py`, `apps/control-plane/api/v1/routes/vision.py`, `apps/control-plane/api/v1/routes/worker_progress.py`, `apps/control-plane/application/agent_task_consistency.py`, `apps/control-plane/application/agent_task_draft.py`, `apps/control-plane/application/agent_task_renderer.py`, `apps/control-plane/application/artifact_retention.py`, `apps/control-plane/application/checklist_agent_rows.py`, `apps/control-plane/application/checklist_analysis.py`, `apps/control-plane/application/checklist_analysis_events.py`, `apps/control-plane/application/checklist_execution.py`, `apps/control-plane/application/checklist_export.py`, `apps/control-plane/application/checklist_renderer.py`, `apps/control-plane/application/checklist_resolve.py`, `apps/control-plane/application/checklist_upload.py`, `apps/control-plane/application/checklist_xlsx.py`, `apps/control-plane/application/codex_bridge.py`, `apps/control-plane/application/generation.py`, `apps/control-plane/application/generation_events.py`, `apps/control-plane/application/generation_policy.py`, `apps/control-plane/application/proposals.py`, `apps/control-plane/application/reporting.py`, `apps/control-plane/application/reporting_events.py`, `apps/control-plane/application/runs.py`, `apps/control-plane/application/session_logs.py`, `apps/control-plane/application/triage.py`, `apps/control-plane/application/triage_events.py`, `apps/control-plane/application/vision.py`, `apps/control-plane/application/vision_events.py`, `apps/control-plane/application/vision_policy.py`, `apps/control-plane/application/vision_reload.py`, `apps/control-plane/application/vision_source_renderer.py`, `apps/control-plane/application/vision_trace_events.py`, `apps/control-plane/benchmark/models.py`, `apps/control-plane/cli.py`, `apps/control-plane/codex_bridge_cli.py`, `apps/control-plane/domain/knowledge.py`, `apps/control-plane/domain/proposals.py`, `apps/control-plane/domain/runs.py`, `apps/control-plane/infrastructure/artifacts/rustfs.py`, `apps/control-plane/infrastructure/codex_bridge/claude_process.py`, `apps/control-plane/infrastructure/codex_bridge/doctor.py`, `apps/control-plane/infrastructure/codex_bridge/generation_model.py`, `apps/control-plane/infrastructure/codex_bridge/process.py`, `apps/control-plane/infrastructure/codex_bridge/spool.py`, `apps/control-plane/infrastructure/observability/__init__.py`, `apps/control-plane/infrastructure/observability/clickhouse.py`, `apps/control-plane/infrastructure/persistence/codex_bridge_repository.py`, `apps/control-plane/infrastructure/persistence/repositories.py`, `apps/control-plane/infrastructure/persistence/session.py`, `apps/control-plane/infrastructure/persistence/vision_unit_of_work.py`, `apps/control-plane/infrastructure/runners.py`, `apps/control-plane/infrastructure/vision/codex_batch.py`, `apps/control-plane/infrastructure/vision/codex_composition.py`, `apps/control-plane/infrastructure/vision/model_batch.py`, `apps/control-plane/infrastructure/vision_worker.py`, `apps/control-plane/infrastructure/workflows/job_worker.py`, `apps/control-plane/infrastructure/workflows/run_dispatch.py`, `apps/control-plane/main.py`, `benchmark/vision/codex/live_canary.py`, `benchmark/vision/codex/offline_suite.py`, `benchmark/vision/gehihi/run_offline.py`, `migrations/env.py`, `packages/contracts/src/auto_at/contracts/generation.py`, `plan/20261119-2212-browser-agent-loop/reports/phase-00/v4_identity.py`, `plan/20261213-1039-log-redesign/qa/phase-06/s3ro-readonly-probe.py`, `scripts/migrate_minio_to_rustfs.py`, `tests/fixtures/codex_bridge_mount_probe.py`, `tests/fixtures/codex_bridge_tool_probe.py`, `tests/test_agent_boundaries.py`, `tests/test_agent_check_source.py`, `tests/test_agent_loop_bridge.py`, `tests/test_agent_loop_bridge_qa.py`, `tests/test_agent_loop_contracts.py`, `tests/test_agent_runtime.py`, `tests/test_agent_task_consistency.py`, `tests/test_agent_task_draft.py`, `tests/test_agent_task_draft_e2e.py`, `tests/test_agent_task_draft_inputs.py`, `tests/test_agent_task_draft_routes.py`, `tests/test_agent_task_renderer.py`, `tests/test_agent_task_review_guards.py`, `tests/test_agent_task_trace.py`, `tests/test_artifact_retention.py`, `tests/test_catalog_routes.py`, `tests/test_checklist_agent_rows.py`, `tests/test_checklist_analysis_contract.py`, `tests/test_checklist_analysis_routes.py`, `tests/test_checklist_bridge.py`, `tests/test_checklist_checks_dynamic.py`, `tests/test_checklist_execution.py`, `tests/test_checklist_export.py`, `tests/test_checklist_phase10_qa.py`, `tests/test_checklist_phase1_qa.py`, `tests/test_checklist_phase5_qa.py`, `tests/test_checklist_phase7_qa.py`, `tests/test_checklist_renderer.py`, `tests/test_checklist_routes.py`, `tests/test_checklist_runs_routes.py`, `tests/test_checklist_upload.py`, `tests/test_checklist_xlsx.py`, `tests/test_claude_bridge.py`, `tests/test_clickhouse_log_reader.py`, `tests/test_codex_bridge_benchmark.py`, `tests/test_codex_bridge_end_to_end.py`, `tests/test_codex_bridge_migrations.py`, `tests/test_codex_bridge_process.py`, `tests/test_codex_bridge_qualification.py`, `tests/test_codex_bridge_repository.py`, `tests/test_codex_bridge_service.py`, `tests/test_codex_bridge_spool.py`, `tests/test_codex_candidate_service.py`, `tests/test_codex_exploration_integration.py`, `tests/test_codex_generation.py`, `tests/test_codex_model_batch.py`, `tests/test_config.py`, `tests/test_execution_contract_fixtures.py`, `tests/test_gemini_vision_model.py`, `tests/test_generation_contracts.py`, `tests/test_generation_event_processor.py`, `tests/test_generation_planner.py`, `tests/test_generation_policy_audit.py`, `tests/test_generation_preflight.py`, `tests/test_generation_provider_routes.py`, `tests/test_healing_proposals.py`, `tests/test_health.py`, `tests/test_job_worker_concurrency.py`, `tests/test_knowledge_promotion.py`, `tests/test_outbox_claim.py`, `tests/test_outbox_publishing.py`, `tests/test_playwright_worker_compose.py`, `tests/test_proposal_domain.py`, `tests/test_proposal_use_cases.py`, `tests/test_qa_p01_outbox_claim.py`, `tests/test_qa_p08_agent_task_trace.py`, `tests/test_qa_p09_agent_task_consistency.py`, `tests/test_qa_p11_agent_task_renderer.py`, `tests/test_qa_p12_policy_audit.py`, `tests/test_qa_p13_review_guards.py`, `tests/test_qa_p15c_fixes.py`, `tests/test_qa_p17_typed_flag.py`, `tests/test_qa_phase14_agent_task_draft.py`, `tests/test_reporting_event_processor.py`, `tests/test_reporting_executor.py`, `tests/test_reporting_routes.py`, `tests/test_run_dispatch.py`, `tests/test_run_dispatch_cancel.py`, `tests/test_run_domain.py`, `tests/test_run_report_contract.py`, `tests/test_run_report_repository.py`, `tests/test_run_repository.py`, `tests/test_run_routes.py`, `tests/test_run_use_cases.py`, `tests/test_runner_transport.py`, `tests/test_rustfs_artifacts.py`, `tests/test_rustfs_operation_storage.py`, `tests/test_rustfs_read_after_write.py`, `tests/test_telemetry.py`, `tests/test_tenant_selection.py`, `tests/test_triage_event_processor.py`, `tests/test_triage_executor.py`, `tests/test_verified_artifacts.py`, `tests/test_vision_agent_engine_selection.py`, `tests/test_vision_benchmark.py`, `tests/test_vision_event_processor.py`, `tests/test_vision_evidence.py`, `tests/test_vision_executor.py`, `tests/test_vision_handoff_repository.py`, `tests/test_vision_intent.py`, `tests/test_vision_live_persistence.py`, `tests/test_vision_locator_pipeline.py`, `tests/test_vision_migration_compatibility.py`, `tests/test_vision_model_batch.py`, `tests/test_vision_operation_failure_stage.py`, `tests/test_vision_operation_transport.py`, `tests/test_vision_origins.py`, `tests/test_vision_page_batch.py`, `tests/test_vision_policy.py`, `tests/test_vision_policy_persistence.py`, `tests/test_vision_policy_routes.py`, `tests/test_vision_progress.py`, `tests/test_vision_provider_integration.py`, `tests/test_vision_provider_submission.py`, `tests/test_vision_reload.py`, `tests/test_vision_replay.py`, `tests/test_vision_results.py`, `tests/test_vision_target_preflight.py`, `tests/test_vision_trajectory_repository.py`, `tests/test_vision_tree_capacity.py`, `tests/test_vision_viewport_scan.py`, `tests/test_vision_worker_observability.py`, `tests/test_worker_progress.py`, `tests/vision_trace_fixtures.py`
- **File ngoài graph bị graph này gọi** (25): `apps/control-plane/application/agent_task_renderer.py`, `apps/control-plane/application/vision_replay.py`, `apps/control-plane/application/vision_source_renderer.py`, `apps/control-plane/application/vision_trace_events.py`, `apps/control-plane/codex_bridge_cli.py`, `apps/control-plane/domain/activity.py`, `apps/control-plane/domain/log_lines.py`, `apps/control-plane/domain/vision_conclusion.py`, `apps/control-plane/infrastructure/artifacts/rustfs.py`, `apps/control-plane/infrastructure/observability/telemetry.py`, `apps/control-plane/infrastructure/persistence/repositories.py`, `apps/control-plane/infrastructure/persistence/session.py`, `apps/control-plane/infrastructure/persistence/vision_unit_of_work.py`, `apps/control-plane/infrastructure/vision/codex_composition.py`, `apps/control-plane/infrastructure/vision/model_batch.py`, `apps/control-plane/main.py`, `tests/test_agent_loop_bridge.py`, `tests/test_agent_task_consistency.py`, `tests/test_agent_task_renderer.py`, `tests/test_agent_task_trace.py`, `tests/test_codex_bridge_contracts.py`, `tests/test_codex_candidate_service.py`, `tests/test_vision_accuracy_agent_evidence.py`, `tests/test_vision_accuracy_binding.py`, `tests/vision_trace_fixtures.py`

```mermaid
graph LR
  n0["agent_loop.py<br/><small>apps/control-plane/agents/prompts</small>"]
  n1["redaction.py<br/><small>apps/control-plane/agents/shared</small>"]
  n2["runtime.py<br/><small>apps/control-plane/agents/shared</small>"]
  n3["config.py<br/><small>apps/control-plane</small>"]
  n4["vision_providers.py<br/><small>apps/control-plane/agents/shared</small>"]
  n5["codex_service.py<br/><small>apps/control-plane/agents/vision</small>"]
  n6["codex_candidates.py<br/><small>apps/control-plane/application</small>"]
  n7["vision_model_batch.py<br/><small>apps/control-plane/application</small>"]
  n8["logging.py<br/><small>apps/control-plane/infrastructure/observability</small>"]
  n9["vision_agent_loop.py<br/><small>apps/control-plane/application</small>"]
  n10["intent.py<br/><small>apps/control-plane/agents/vision</small>"]
  n11["entities.py<br/><small>apps/control-plane/domain</small>"]
  n12["verified_text.py<br/><small>apps/control-plane/domain</small>"]
  n13["vision_agent_safety.py<br/><small>apps/control-plane/domain</small>"]
  n14["vision_task_assessment.py<br/><small>apps/control-plane/domain</small>"]
  n15["vision_operations.py<br/><small>apps/control-plane/application</small>"]
  n16["vision_origins.py<br/><small>apps/control-plane/application</small>"]
  n17["ports.py<br/><small>apps/control-plane/domain</small>"]
  n18["agent.py<br/><small>packages/contracts/src/auto_at/contracts</small>"]
  n19["execution.py<br/><small>packages/contracts/src/auto_at/contracts</small>"]
  n20["vision_publisher.py<br/><small>apps/control-plane/infrastructure/workflows</small>"]
  n21["test_agent_loop_prompt.py<br/><small>tests</small>"]
  n22["test_qa_debt_f4_nfc.py<br/><small>tests</small>"]
  n23["test_vision_verified_text.py<br/><small>tests</small>"]
  n24["test_qa_p10_verified_text.py<br/><small>tests</small>"]
  n25["vision_results.py<br/><small>apps/control-plane/application</small>"]
  n26["test_vision_agent_loop.py<br/><small>tests</small>"]
  n27["test_vision_agent_task_assessment.py<br/><small>tests</small>"]
  n28["test_qa_p3_page_text_snapshot.py<br/><small>tests</small>"]
  n29["test_qa_r11_agent_loop_prompt.py<br/><small>tests</small>"]
  n30["test_qa_r8_agent_evidence.py<br/><small>tests</small>"]
  n31["test_vision_agent_evidence_flags.py<br/><small>tests</small>"]
  n32["test_vision_agent_loop_qa.py<br/><small>tests</small>"]
  n33["test_vision_agent_safety.py<br/><small>tests</small>"]
  n34["test_vision_logs_routes.py<br/><small>tests</small>"]
  n35["vision_coverage.py<br/><small>apps/control-plane/domain</small>"]
  n36["vision.py<br/><small>packages/contracts/src/auto_at/contracts</small>"]
  n0 --> n1
  n2 --> n3
  n2 --> n4
  n5 --> n1
  n6 --> n2
  n6 --> n4
  n6 --> n5
  n6 --> n7
  n6 --> n8
  n9 --> n0
  n9 --> n2
  n9 --> n4
  n9 --> n5
  n9 --> n10
  n9 --> n11
  n9 --> n12
  n9 --> n13
  n9 --> n14
  n9 --> n6
  n9 --> n7
  n9 --> n15
  n9 --> n16
  n7 --> n2
  n15 --> n11
  n15 --> n17
  n15 --> n8
  n11 --> n18
  n11 --> n19
  n17 --> n19
  n17 --> n11
  n8 --> n3
  n20 --> n9
  n21 --> n0
  n21 --> n5
  n21 --> n9
  n22 --> n9
  n22 --> n12
  n22 --> n23
  n24 --> n25
  n24 --> n12
  n24 --> n26
  n24 --> n27
  n28 --> n0
  n28 --> n9
  n28 --> n3
  n28 --> n21
  n29 --> n0
  n29 --> n9
  n29 --> n13
  n29 --> n26
  n30 --> n9
  n30 --> n3
  n31 --> n9
  n31 --> n3
  n31 --> n26
  n26 --> n0
  n26 --> n2
  n26 --> n9
  n26 --> n25
  n26 --> n3
  n26 --> n13
  n32 --> n9
  n32 --> n13
  n32 --> n26
  n33 --> n13
  n27 --> n0
  n27 --> n9
  n27 --> n25
  n27 --> n3
  n27 --> n13
  n27 --> n14
  n27 --> n26
  n34 --> n3
  n34 --> n9
  n23 --> n9
  n23 --> n12
  n23 --> n26
  n23 --> n27
```

<!-- hgraph:end auto -->
