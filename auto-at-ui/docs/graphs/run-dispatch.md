---
graph: run-dispatch
feature: "Dispatch run test: claim/lease trong outbox Postgres, retry, deadline, hủy (ADR-053)"
owner: both
entrypoints:
  - apps/control-plane/infrastructure/workflows/run_dispatch.py
conventions:
  - docs/code-standards.md
db: []
related_graphs: []
files:
  - path: apps/control-plane/application/runs.py
    role: other
  - path: apps/control-plane/config.py
    role: other
  - path: apps/control-plane/domain/activity.py
    role: service
  - path: apps/control-plane/domain/entities.py
    role: service
  - path: apps/control-plane/domain/log_lines.py
    role: service
  - path: apps/control-plane/domain/ports.py
    role: service
  - path: apps/control-plane/domain/runs.py
    role: service
  - path: apps/control-plane/infrastructure/artifacts/rustfs.py
    role: other
  - path: apps/control-plane/infrastructure/observability/logging.py
    role: other
  - path: apps/control-plane/infrastructure/observability/telemetry.py
    role: other
  - path: apps/control-plane/infrastructure/persistence/repositories.py
    role: repository
  - path: apps/control-plane/infrastructure/persistence/session.py
    role: other
  - path: apps/control-plane/infrastructure/runners.py
    role: other
  - path: apps/control-plane/infrastructure/workflows/job_worker.py
    role: other
  - path: apps/control-plane/infrastructure/workflows/run_dispatch.py
    role: other
  - path: packages/contracts/src/auto_at/contracts/agent.py
    role: other
  - path: packages/contracts/src/auto_at/contracts/events.py
    role: other
  - path: packages/contracts/src/auto_at/contracts/execution.py
    role: other
  - path: tests/test_job_worker_concurrency.py
    role: test
  - path: tests/test_run_dispatch.py
    role: test
  - path: tests/test_run_dispatch_cancel.py
    role: test
  - path: workers/playwright/src/observability.ts
    role: job
updated: 2026-12-19
generated_by: hgraph 1.0.0
---

# Dispatch run test: claim/lease trong outbox Postgres, retry, deadline, hủy (ADR-053)

## Chức năng này làm gì

Sau khi `POST /api/v1/runs` ghi run `queued` cùng event `test.run.requested.v1` vào `outbox_events`,
`DispatchLane` (`run_dispatch.py`) nhận event bằng claim + lease, gửi run sang Playwright worker, ghi
verdict của runner; hạ tầng lỗi thì retry có backoff, hết retry hoặc quá deadline thì run `errored` kèm mã
lý do an toàn; `HttpRunCanceller` báo worker dừng run bị hủy. Đã thay workflow engine cũ (ADR-053). `job_worker.py`
`main()` chạy `DispatchLane` cạnh `publish_forever` và hai job retention.

## Vì sao các file này ảnh hưởng lẫn nhau

- `run_dispatch.py` gọi `claim_next_run_event / renew_lease / complete / release_for_retry` và
  `fail_dispatch` trong `repositories.py` (khai báo ở `domain/ports.py`, kiểu `ClaimedRunEvent` và mã lý do ở
  `domain/runs.py`), và dùng nguyên `DispatchRun`, `RecordDeterministicResult`, `RequestFailureTriage`,
  `RequestRunReport` của `application/runs.py` cùng `HttpPlaywrightTransport` của `runners.py`.
- Quyền sở hữu event là `claimed_by` + lease: đổi `_update_owned` hoặc điều kiện claim ở repository thì
  test "worker mất lease không ghi kết quả" và "không nhận trùng" phải còn đỏ/xanh đúng.
- `config.py` giữ các khoá `run_dispatch_*`; `checklist_deadline_seconds` cũng đọc
  `run_dispatch_max_concurrent_runs` nên đổi khoá này đổi hạn chờ của checklist.
- Mọi lệnh gọi `urlopen` (gửi run, `/cancel`) phải chạy qua `to_thread`: socket timeout 90 s dài hơn lease 60 s.

## Chạm vào đây thì phải kiểm tra thêm

- DB: `outbox_events` (cột claim/lease của phase 1, `published_at` nghĩa là "đã xử lý xong"), `test_runs`,
  `activity_events` (`source="workflow"`, stage `dispatch`/`completed`, `metadata.attempt`, `metadata.reason_code`).
- `application/runs.py` `PublishOutbox` chỉ còn `cancel_run` (qua `RunCanceller`, cài là `HttpRunCanceller`) và không
  bao giờ nhận `test.run.requested.v1`; `job_worker.py` nối lane vào process.
- Event `agent.triage.requested.v1` và `agent.run_report.requested.v1` do một lần dispatch thành công tạo ra,
  được `PublishOutbox` xử lý; `application/checklist_execution.py` và `checklist_resolve.py` đọc trạng thái run.
- Playwright worker `/execute` và `/cancel` (`workers/playwright/src/server.ts`): mỗi `run_id` chỉ chạy một lần; lần gửi lại (dispatcher chết hoặc hết thời gian chờ) dùng chung lần chạy đang dở hoặc nhận kết quả đã xong (`workers/playwright/src/run-ledger.ts`, trong bộ nhớ, giữ 20 phút).

<!-- hgraph:begin auto -->

## Quan hệ file — hgraph tự sinh, ĐỪNG sửa tay

Cập nhật: 2026-12-19 · `hgraph sync run-dispatch --apply` để tạo lại.

| File | Vai trò | Import (trong graph) | Bị import bởi (trong graph) |
|---|---|---|---|
| `apps/control-plane/application/runs.py` | other | `packages/contracts/src/auto_at/contracts/events.py`<br>`packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/domain/activity.py`<br>`apps/control-plane/domain/entities.py` | — |
| `apps/control-plane/config.py` | other | — | `apps/control-plane/infrastructure/workflows/run_dispatch.py`<br>`tests/test_run_dispatch.py`<br>`apps/control-plane/infrastructure/artifacts/rustfs.py`<br>`apps/control-plane/infrastructure/observability/logging.py`<br>`apps/control-plane/infrastructure/persistence/session.py`<br>`apps/control-plane/infrastructure/workflows/job_worker.py`<br>`tests/test_job_worker_concurrency.py`<br>`tests/test_run_dispatch_cancel.py` |
| `apps/control-plane/domain/activity.py` | service | — | `apps/control-plane/infrastructure/workflows/run_dispatch.py`<br>`apps/control-plane/application/runs.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py` |
| `apps/control-plane/domain/entities.py` | service | `packages/contracts/src/auto_at/contracts/agent.py`<br>`packages/contracts/src/auto_at/contracts/execution.py` | `apps/control-plane/application/runs.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/infrastructure/artifacts/rustfs.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`apps/control-plane/infrastructure/runners.py` |
| `apps/control-plane/domain/log_lines.py` | service | — | `apps/control-plane/domain/ports.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py` |
| `apps/control-plane/domain/ports.py` | service | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/domain/activity.py`<br>`apps/control-plane/domain/entities.py`<br>`apps/control-plane/domain/log_lines.py` | — |
| `apps/control-plane/domain/runs.py` | service | `packages/contracts/src/auto_at/contracts/execution.py` | — |
| `apps/control-plane/infrastructure/artifacts/rustfs.py` | other | `apps/control-plane/config.py`<br>`apps/control-plane/domain/entities.py` | `apps/control-plane/infrastructure/workflows/run_dispatch.py`<br>`apps/control-plane/infrastructure/runners.py`<br>`apps/control-plane/infrastructure/workflows/job_worker.py` |
| `apps/control-plane/infrastructure/observability/logging.py` | other | `apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/observability/telemetry.py` | `apps/control-plane/infrastructure/workflows/run_dispatch.py`<br>`tests/test_run_dispatch.py`<br>`apps/control-plane/infrastructure/runners.py`<br>`apps/control-plane/infrastructure/workflows/job_worker.py` |
| `apps/control-plane/infrastructure/observability/telemetry.py` | other | — | `apps/control-plane/infrastructure/observability/logging.py` |
| `apps/control-plane/infrastructure/persistence/repositories.py` | repository | `packages/contracts/src/auto_at/contracts/agent.py`<br>`packages/contracts/src/auto_at/contracts/events.py`<br>`packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/domain/activity.py`<br>`apps/control-plane/domain/entities.py`<br>`apps/control-plane/domain/log_lines.py` | `apps/control-plane/infrastructure/workflows/run_dispatch.py`<br>`tests/test_run_dispatch.py`<br>`apps/control-plane/infrastructure/workflows/job_worker.py` |
| `apps/control-plane/infrastructure/persistence/session.py` | other | `apps/control-plane/config.py` | `apps/control-plane/infrastructure/workflows/run_dispatch.py`<br>`apps/control-plane/infrastructure/workflows/job_worker.py` |
| `apps/control-plane/infrastructure/runners.py` | other | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/domain/entities.py`<br>`apps/control-plane/infrastructure/artifacts/rustfs.py`<br>`workers/playwright/src/observability.ts`<br>`apps/control-plane/infrastructure/observability/logging.py` | `apps/control-plane/infrastructure/workflows/run_dispatch.py`<br>`tests/test_run_dispatch.py`<br>`apps/control-plane/infrastructure/workflows/job_worker.py` |
| `apps/control-plane/infrastructure/workflows/job_worker.py` | other | `apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/artifacts/rustfs.py`<br>`workers/playwright/src/observability.ts`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`apps/control-plane/infrastructure/persistence/session.py`<br>`apps/control-plane/infrastructure/runners.py`<br>`apps/control-plane/infrastructure/workflows/run_dispatch.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | — |
| `apps/control-plane/infrastructure/workflows/run_dispatch.py` | other | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/domain/activity.py`<br>`apps/control-plane/infrastructure/artifacts/rustfs.py`<br>`workers/playwright/src/observability.ts`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`apps/control-plane/infrastructure/persistence/session.py`<br>`apps/control-plane/infrastructure/runners.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | `tests/test_run_dispatch.py`<br>`apps/control-plane/infrastructure/workflows/job_worker.py`<br>`tests/test_job_worker_concurrency.py`<br>`tests/test_run_dispatch_cancel.py` |
| `packages/contracts/src/auto_at/contracts/agent.py` | other | — | `apps/control-plane/domain/entities.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py` |
| `packages/contracts/src/auto_at/contracts/events.py` | other | — | `tests/test_run_dispatch.py`<br>`apps/control-plane/application/runs.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py` |
| `packages/contracts/src/auto_at/contracts/execution.py` | other | — | `apps/control-plane/infrastructure/workflows/run_dispatch.py`<br>`apps/control-plane/application/runs.py`<br>`apps/control-plane/domain/entities.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/domain/runs.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`apps/control-plane/infrastructure/runners.py` |
| `tests/test_job_worker_concurrency.py` | test | `apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/workflows/run_dispatch.py` | — |
| `tests/test_run_dispatch.py` | test | `packages/contracts/src/auto_at/contracts/events.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`apps/control-plane/infrastructure/runners.py`<br>`apps/control-plane/infrastructure/workflows/run_dispatch.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | — |
| `tests/test_run_dispatch_cancel.py` | test | `apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/workflows/run_dispatch.py` | — |
| `workers/playwright/src/observability.ts` | job | — | `apps/control-plane/infrastructure/workflows/run_dispatch.py`<br>`apps/control-plane/infrastructure/runners.py`<br>`apps/control-plane/infrastructure/workflows/job_worker.py` |

### Ranh giới (blast radius ra ngoài graph)

- **File ngoài graph đang gọi vào** (211): `apps/control-plane/agents/healing/service.py`, `apps/control-plane/agents/reporting/executor.py`, `apps/control-plane/agents/reporting/service.py`, `apps/control-plane/agents/shared/evidence.py`, `apps/control-plane/agents/shared/gemini.py`, `apps/control-plane/agents/shared/openrouter.py`, `apps/control-plane/agents/shared/runtime.py`, `apps/control-plane/agents/triage/executor.py`, `apps/control-plane/agents/triage/service.py`, `apps/control-plane/agents/vision/evidence.py`, `apps/control-plane/api/v1/dependencies/authorization.py`, `apps/control-plane/api/v1/dependencies/checklists.py`, `apps/control-plane/api/v1/dependencies/generation_policy.py`, `apps/control-plane/api/v1/dependencies/vision.py`, `apps/control-plane/api/v1/routes/activities.py`, `apps/control-plane/api/v1/routes/auth.py`, `apps/control-plane/api/v1/routes/catalog.py`, `apps/control-plane/api/v1/routes/checklist_export.py`, `apps/control-plane/api/v1/routes/checklist_runs.py`, `apps/control-plane/api/v1/routes/checklists.py`, `apps/control-plane/api/v1/routes/demo.py`, `apps/control-plane/api/v1/routes/generation.py`, `apps/control-plane/api/v1/routes/operations.py`, `apps/control-plane/api/v1/routes/proposals.py`, `apps/control-plane/api/v1/routes/runs.py`, `apps/control-plane/api/v1/routes/vision.py`, `apps/control-plane/api/v1/routes/vision_logs.py`, `apps/control-plane/api/v1/routes/worker_progress.py`, `apps/control-plane/application/agent_task_draft.py`, `apps/control-plane/application/agent_task_renderer.py`, `apps/control-plane/application/checklist_agent_rows.py`, `apps/control-plane/application/checklist_analysis.py`, `apps/control-plane/application/checklist_analysis_events.py`, `apps/control-plane/application/checklist_execution.py`, `apps/control-plane/application/checklist_export.py`, `apps/control-plane/application/checklist_renderer.py`, `apps/control-plane/application/checklist_resolve.py`, `apps/control-plane/application/checklist_upload.py`, `apps/control-plane/application/checklist_xlsx.py`, `apps/control-plane/application/codex_bridge.py`, `apps/control-plane/application/codex_candidates.py`, `apps/control-plane/application/generation.py`, `apps/control-plane/application/generation_events.py`, `apps/control-plane/application/proposals.py`, `apps/control-plane/application/reporting.py`, `apps/control-plane/application/reporting_events.py`, `apps/control-plane/application/session_logs.py`, `apps/control-plane/application/triage.py`, `apps/control-plane/application/triage_events.py`, `apps/control-plane/application/vision.py`, `apps/control-plane/application/vision_agent_loop.py`, `apps/control-plane/application/vision_events.py`, `apps/control-plane/application/vision_operations.py`, `apps/control-plane/application/vision_policy.py`, `apps/control-plane/application/vision_reload.py`, `apps/control-plane/application/vision_source_renderer.py`, `apps/control-plane/application/vision_trace_events.py`, `apps/control-plane/benchmark/models.py`, `apps/control-plane/cli.py`, `apps/control-plane/codex_bridge_cli.py`, `apps/control-plane/domain/knowledge.py`, `apps/control-plane/domain/proposals.py`, `apps/control-plane/infrastructure/codex_bridge/claude_process.py`, `apps/control-plane/infrastructure/codex_bridge/doctor.py`, `apps/control-plane/infrastructure/codex_bridge/generation_model.py`, `apps/control-plane/infrastructure/codex_bridge/process.py`, `apps/control-plane/infrastructure/codex_bridge/spool.py`, `apps/control-plane/infrastructure/observability/__init__.py`, `apps/control-plane/infrastructure/observability/clickhouse.py`, `apps/control-plane/infrastructure/persistence/codex_bridge_repository.py`, `apps/control-plane/infrastructure/persistence/vision_unit_of_work.py`, `apps/control-plane/infrastructure/vision/codex_batch.py`, `apps/control-plane/infrastructure/vision/model_batch.py`, `apps/control-plane/infrastructure/vision_worker.py`, `apps/control-plane/infrastructure/workflows/vision_publisher.py`, `apps/control-plane/main.py`, `apps/control-plane/runners/ports.py`, `benchmark/vision/codex/live_canary.py`, `benchmark/vision/codex/offline_suite.py`, `benchmark/vision/gehihi/run_offline.py`, `migrations/env.py`, `packages/contracts/src/auto_at/contracts/generation.py`, `plan/20261213-1039-log-redesign/qa/phase-06/s3ro-readonly-probe.py`, `scripts/migrate_minio_to_rustfs.py`, `tests/fixtures/codex_bridge_mount_probe.py`, `tests/test_activity.py`, `tests/test_agent_boundaries.py`, `tests/test_agent_runtime.py`, `tests/test_agent_task_consistency.py`, `tests/test_agent_task_draft.py`, `tests/test_agent_task_draft_e2e.py`, `tests/test_agent_task_draft_inputs.py`, `tests/test_agent_task_draft_routes.py`, `tests/test_agent_task_renderer.py`, `tests/test_agent_task_review_guards.py`, `tests/test_agent_task_trace.py`, `tests/test_artifact_retention.py`, `tests/test_catalog_routes.py`, `tests/test_checklist_analysis_routes.py`, `tests/test_checklist_bridge.py`, `tests/test_checklist_checks_dynamic.py`, `tests/test_checklist_execution.py`, `tests/test_checklist_export.py`, `tests/test_checklist_phase10_qa.py`, `tests/test_checklist_phase1_qa.py`, `tests/test_checklist_phase3_qa.py`, `tests/test_checklist_phase5_qa.py`, `tests/test_checklist_phase7_qa.py`, `tests/test_checklist_renderer.py`, `tests/test_checklist_routes.py`, `tests/test_checklist_runs_routes.py`, `tests/test_checklist_upload.py`, `tests/test_checklist_xlsx.py`, `tests/test_clickhouse_log_reader.py`, `tests/test_codex_bridge_benchmark.py`, `tests/test_codex_bridge_end_to_end.py`, `tests/test_codex_bridge_migrations.py`, `tests/test_codex_bridge_process.py`, `tests/test_codex_bridge_qualification.py`, `tests/test_codex_bridge_repository.py`, `tests/test_codex_bridge_service.py`, `tests/test_codex_bridge_spool.py`, `tests/test_codex_exploration_integration.py`, `tests/test_codex_generation.py`, `tests/test_codex_model_batch.py`, `tests/test_config.py`, `tests/test_event_contract.py`, `tests/test_execution_contract_fixtures.py`, `tests/test_gemini_vision_model.py`, `tests/test_generation_contracts.py`, `tests/test_generation_event_processor.py`, `tests/test_generation_planner.py`, `tests/test_generation_policy_audit.py`, `tests/test_generation_preflight.py`, `tests/test_generation_provider_routes.py`, `tests/test_healing_proposals.py`, `tests/test_health.py`, `tests/test_knowledge_promotion.py`, `tests/test_outbox_claim.py`, `tests/test_outbox_publishing.py`, `tests/test_playwright_worker_compose.py`, `tests/test_proposal_domain.py`, `tests/test_proposal_use_cases.py`, `tests/test_qa_p01_outbox_claim.py`, `tests/test_qa_p09_agent_task_consistency.py`, `tests/test_qa_p10_verified_text.py`, `tests/test_qa_p11_agent_task_renderer.py`, `tests/test_qa_p12_policy_audit.py`, `tests/test_qa_p13_review_guards.py`, `tests/test_qa_p15c_fixes.py`, `tests/test_qa_p3_page_text_snapshot.py`, `tests/test_qa_phase14_agent_task_draft.py`, `tests/test_qa_r8_agent_evidence.py`, `tests/test_reporting_event_processor.py`, `tests/test_reporting_executor.py`, `tests/test_reporting_routes.py`, `tests/test_run_domain.py`, `tests/test_run_report_contract.py`, `tests/test_run_report_repository.py`, `tests/test_run_repository.py`, `tests/test_run_routes.py`, `tests/test_run_use_cases.py`, `tests/test_runner_transport.py`, `tests/test_rustfs_artifacts.py`, `tests/test_rustfs_operation_storage.py`, `tests/test_rustfs_read_after_write.py`, `tests/test_session_logs.py`, `tests/test_telemetry.py`, `tests/test_tenant_selection.py`, `tests/test_transaction_boundary.py`, `tests/test_triage_event_processor.py`, `tests/test_triage_executor.py`, `tests/test_verified_artifacts.py`, `tests/test_vision_agent_engine_selection.py`, `tests/test_vision_agent_evidence_flags.py`, `tests/test_vision_agent_loop.py`, `tests/test_vision_agent_task_assessment.py`, `tests/test_vision_event_processor.py`, `tests/test_vision_evidence.py`, `tests/test_vision_handoff_repository.py`, `tests/test_vision_live_persistence.py`, `tests/test_vision_locator_pipeline.py`, `tests/test_vision_logs_routes.py`, `tests/test_vision_migration_compatibility.py`, `tests/test_vision_model_batch.py`, `tests/test_vision_operation_failure_stage.py`, `tests/test_vision_operation_repository.py`, `tests/test_vision_operation_transport.py`, `tests/test_vision_origins.py`, `tests/test_vision_page_batch.py`, `tests/test_vision_policy.py`, `tests/test_vision_policy_persistence.py`, `tests/test_vision_policy_routes.py`, `tests/test_vision_progress.py`, `tests/test_vision_provider_integration.py`, `tests/test_vision_provider_submission.py`, `tests/test_vision_reload.py`, `tests/test_vision_replay.py`, `tests/test_vision_results.py`, `tests/test_vision_target_preflight.py`, `tests/test_vision_trajectory_repository.py`, `tests/test_vision_tree_capacity.py`, `tests/test_vision_viewport_scan.py`, `tests/test_vision_worker_observability.py`, `tests/test_worker_progress.py`, `tests/vision_trace_fixtures.py`, `workers/playwright/src/execute.ts`, `workers/playwright/src/observability.spec.ts`, `workers/playwright/src/server.ts`, `workers/playwright/src/vision-http.ts`, `workers/playwright/src/vision-observability.ts`
- **File ngoài graph bị graph này gọi** (14): `apps/control-plane/application/artifact_retention.py`, `apps/control-plane/application/checklist_analysis_events.py`, `apps/control-plane/application/generation_events.py`, `apps/control-plane/application/reporting_events.py`, `apps/control-plane/application/triage_events.py`, `apps/control-plane/application/vision_debug_retention.py`, `apps/control-plane/application/vision_events.py`, `apps/control-plane/infrastructure/codex_bridge/checklist_model.py`, `apps/control-plane/infrastructure/codex_bridge/doctor.py`, `apps/control-plane/infrastructure/codex_bridge/generation_model.py`, `apps/control-plane/infrastructure/persistence/checklist_repository.py`, `apps/control-plane/infrastructure/persistence/vision_unit_of_work.py`, `apps/control-plane/infrastructure/vision/model_batch.py`, `apps/control-plane/infrastructure/workflows/vision_publisher.py`

```mermaid
graph LR
  n0["runs.py<br/><small>apps/control-plane/application</small>"]
  n1["events.py<br/><small>packages/contracts/src/auto_at/contracts</small>"]
  n2["execution.py<br/><small>packages/contracts/src/auto_at/contracts</small>"]
  n3["activity.py<br/><small>apps/control-plane/domain</small>"]
  n4["entities.py<br/><small>apps/control-plane/domain</small>"]
  n5["agent.py<br/><small>packages/contracts/src/auto_at/contracts</small>"]
  n6["ports.py<br/><small>apps/control-plane/domain</small>"]
  n7["log_lines.py<br/><small>apps/control-plane/domain</small>"]
  n8["runs.py<br/><small>apps/control-plane/domain</small>"]
  n9["rustfs.py<br/><small>apps/control-plane/infrastructure/artifacts</small>"]
  n10["config.py<br/><small>apps/control-plane</small>"]
  n11["logging.py<br/><small>apps/control-plane/infrastructure/observability</small>"]
  n12["telemetry.py<br/><small>apps/control-plane/infrastructure/observability</small>"]
  n13["repositories.py<br/><small>apps/control-plane/infrastructure/persistence</small>"]
  n14["session.py<br/><small>apps/control-plane/infrastructure/persistence</small>"]
  n15["runners.py<br/><small>apps/control-plane/infrastructure</small>"]
  n16["observability.ts<br/><small>workers/playwright/src</small>"]
  n17["job_worker.py<br/><small>apps/control-plane/infrastructure/workflows</small>"]
  n18["run_dispatch.py<br/><small>apps/control-plane/infrastructure/workflows</small>"]
  n19["test_job_worker_concurrency.py<br/><small>tests</small>"]
  n20["test_run_dispatch.py<br/><small>tests</small>"]
  n21["test_run_dispatch_cancel.py<br/><small>tests</small>"]
  n0 --> n1
  n0 --> n2
  n0 --> n3
  n0 --> n4
  n4 --> n5
  n4 --> n2
  n6 --> n2
  n6 --> n3
  n6 --> n4
  n6 --> n7
  n8 --> n2
  n9 --> n10
  n9 --> n4
  n11 --> n10
  n11 --> n12
  n13 --> n5
  n13 --> n1
  n13 --> n2
  n13 --> n3
  n13 --> n4
  n13 --> n7
  n14 --> n10
  n15 --> n2
  n15 --> n4
  n15 --> n9
  n15 --> n16
  n15 --> n11
  n17 --> n10
  n17 --> n9
  n17 --> n16
  n17 --> n13
  n17 --> n14
  n17 --> n15
  n17 --> n18
  n17 --> n11
  n18 --> n2
  n18 --> n10
  n18 --> n3
  n18 --> n9
  n18 --> n16
  n18 --> n13
  n18 --> n14
  n18 --> n15
  n18 --> n11
  n19 --> n10
  n19 --> n18
  n20 --> n1
  n20 --> n10
  n20 --> n13
  n20 --> n15
  n20 --> n18
  n20 --> n11
  n21 --> n10
  n21 --> n18
```

<!-- hgraph:end auto -->
