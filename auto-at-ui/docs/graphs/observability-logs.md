---
graph: observability-logs
feature: Log của mọi service vào ClickHouse và đọc theo phiên (ADR-052)
owner: be
entrypoints:
  - apps/control-plane/infrastructure/observability/clickhouse.py
  - observability/clickhouse/init.sql
conventions:
  - docs/code-standards.md
db: []
related_graphs:
  - vision-exploration
files:
  - path: apps/control-plane/api/v1/dependencies/vision.py
    role: other
  - path: apps/control-plane/api/v1/routes/vision_logs.py
    role: entry
  - path: apps/control-plane/application/session_logs.py
    role: other
  - path: apps/control-plane/config.py
    role: other
  - path: apps/control-plane/domain/log_lines.py
    role: service
  - path: apps/control-plane/domain/ports.py
    role: service
  - path: apps/control-plane/infrastructure/observability/clickhouse.py
    role: other
  - path: apps/control-plane/infrastructure/observability/logging.py
    role: other
  - path: apps/control-plane/infrastructure/observability/telemetry.py
    role: other
  - path: apps/control-plane/infrastructure/persistence/repositories.py
    role: repository
  - path: observability/clickhouse/init.sql
    role: other
  - path: plan/20261217-1839-log-tab/qa/phase-03/live_qa_log_tab_p3.py
    role: other
  - path: tests/test_clickhouse_log_reader.py
    role: test
  - path: tests/test_observability_compose.py
    role: test
  - path: tests/test_session_logs.py
    role: test
  - path: tests/test_vision_logs_routes.py
    role: test
updated: 2026-12-19
generated_by: hgraph 1.0.0
---

# Log của mọi service vào ClickHouse và đọc theo phiên (ADR-052)

## Chức năng này làm gì

Log của mọi service đi vào ClickHouse (bảng `logs.app_logs`), và người dùng có quyền đọc một phiên Vision xem được dòng log của đúng phiên đó qua `GET /api/v1/vision/explorations/{id}/logs` (ADR-052, ADR-051). Ghi: fluent-bit (user `log_writer`, chỉ INSERT). Đọc: control-plane (user `log_reader`, `readonly=1`). Kho log cũ đã được gỡ ở phase 6 của plan `plan/20261217-1839-log-tab`: fluent-bit chỉ còn output ClickHouse. Đường dẫn bên dưới tính từ gốc `auto-at-ui/`; code Python nằm ở `apps/control-plane/`.

Ghi chú về chỉ mục: hgraph chỉ lập chỉ mục mã nguồn và `.sql`. `hgraph add` nhận file khác kèm cảnh báo "không thấy trong index", nhưng `hgraph check` sau đó báo `stale-file` (exit 1) cho chúng, nên các file cấu hình **không** nằm trong danh sách `files` mà chỉ được nêu ở đây: `observability/clickhouse/{Dockerfile,config.xml,users.xml}`, `observability/fluent-bit/{fluent-bit.conf,redact.lua}`, `docker-compose.yml` (service `clickhouse`, `fluent-bit`, env của `control-plane`), `.env.example`, `docs/adr/052-clickhouse-log-store.md`. Sửa chúng thì đọc graph này dù `hgraph brief` không chỉ ra.

## Vì sao các file này ảnh hưởng lẫn nhau

1. Đường ghi: stdout của container -> `fluent-bit.conf` (parser, `redact.lua`, output `http` `JSONAsString`) -> `observability/clickhouse/init.sql`. Mọi cột của bảng (trừ `body`, `ingested_at`) là `MATERIALIZED` từ `body`: thêm trường log cần `ALTER ... ADD COLUMN ... MATERIALIZED`. `users.xml` cấp quyền cho hai user và giới hạn của `log_reader` (`max_execution_time` 4 s, `max_result_rows` 2000, bộ nhớ).
2. Đường đọc: route `api/v1/routes/vision_logs.py` -> dependency `vision_logs` (`api/v1/dependencies/vision.py`, mở client httpx, không giữ phiên DB) -> `application/session_logs.py` (`VisionReplay._session` kiểm quyền, `SqlAlchemyVisionRepository.log_scope_ids` lấy `operation_id`/`job_id`, tính cửa sổ thời gian; đóng transaction Postgres) -> `infrastructure/observability/clickhouse.py` (HTTP, tham số `param_*` trong form multipart, lọc trường theo danh sách cho phép) -> `domain/log_lines.py` (`LogLine`, giới hạn, lỗi). ClickHouse không có cột tenant: ranh giới tenant là kiểm quyền Postgres và các id lấy từ Postgres.
3. Hằng số `LOG_RETENTION_DAYS` (`domain/log_lines.py`) phải bằng `TTL ... INTERVAL 30 DAY` của `init.sql` (test `test_the_retention_in_code_is_the_ttl_of_the_table`). `max_execution_time` của `users.xml` (4 s) phải thấp hơn `LOG_QUERY_TIMEOUT_SECONDS` (5 s) để ClickHouse trả lời trước client.

## Chạm vào đây thì phải kiểm tra thêm

- **Danh sách trường cho phép** (`ALLOWED_FIELDS` trong `clickhouse.py`): thêm trường là thêm thứ người dùng tenant nhìn thấy. Event mới có `tenant_id`, `project_id`, `path`, `body`, `Authorization` thì không được thêm vào danh sách. `redact.lua` không che `Authorization` lồng nhau (QA phase 2, F-2): lớp bảo vệ ở đây là danh sách cho phép, không phải `redact.lua`.
- **Mã lỗi của route** (`detail.code`): `log_store_unavailable`, `log_store_timeout`, `log_query_too_heavy`, `log_store_misconfigured`, `log_store_unconfigured`; dashboard (phase 4 và 5) đọc các mã này.
- **Giới hạn**: `LOG_MAX_LINES`, `LOG_DEFAULT_LINES`, cửa sổ 24 giờ và `LOOKBACK` 5 giây (`session_logs.py`), phản hồi tối đa 8 MB và `HARD_TIMEOUT_SECONDS` 8 (`clickhouse.py`).
- **Biến môi trường**: `CLICKHOUSE_URL`, `CLICKHOUSE_READER_USER`, `CLICKHOUSE_READER_PASSWORD` (`config.py`, đặt trong `docker-compose.yml` cho `control-plane`).
- **Chạm `config.py`, `domain/ports.py`, `repositories.py`**: các file này có nhiều phụ thuộc ngược (xem `hgraph impact`); phase 3 chỉ thêm, không đổi cái có sẵn. `domain/ports.py` còn nằm trong `benchmark/vision/codex/manifest.json` (restamp băm khi sửa).
- **Test hồi quy**: `tests/test_clickhouse_log_reader.py`, `tests/test_session_logs.py`, `tests/test_vision_logs_routes.py` (cần Postgres fixture; số `skipped` phải là 0), `tests/test_observability_compose.py`.

<!-- hgraph:begin auto -->

## Quan hệ file — hgraph tự sinh, ĐỪNG sửa tay

Cập nhật: 2026-12-19 · `hgraph sync observability-logs --apply` để tạo lại.

| File | Vai trò | Import (trong graph) | Bị import bởi (trong graph) |
|---|---|---|---|
| `apps/control-plane/api/v1/dependencies/vision.py` | other | `apps/control-plane/application/session_logs.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/observability/clickhouse.py`<br>`apps/control-plane/infrastructure/observability/telemetry.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py` | — |
| `apps/control-plane/api/v1/routes/vision_logs.py` | entry | `apps/control-plane/application/session_logs.py`<br>`apps/control-plane/domain/log_lines.py` | — |
| `apps/control-plane/application/session_logs.py` | other | `apps/control-plane/domain/log_lines.py` | `apps/control-plane/api/v1/dependencies/vision.py`<br>`apps/control-plane/api/v1/routes/vision_logs.py`<br>`tests/test_session_logs.py` |
| `apps/control-plane/config.py` | other | — | `apps/control-plane/api/v1/dependencies/vision.py`<br>`apps/control-plane/infrastructure/observability/logging.py`<br>`tests/test_vision_logs_routes.py` |
| `apps/control-plane/domain/log_lines.py` | service | — | `apps/control-plane/api/v1/routes/vision_logs.py`<br>`apps/control-plane/application/session_logs.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/infrastructure/observability/clickhouse.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`tests/test_clickhouse_log_reader.py`<br>`tests/test_session_logs.py`<br>`tests/test_vision_logs_routes.py` |
| `apps/control-plane/domain/ports.py` | service | `apps/control-plane/domain/log_lines.py` | — |
| `apps/control-plane/infrastructure/observability/clickhouse.py` | other | `apps/control-plane/domain/log_lines.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | `apps/control-plane/api/v1/dependencies/vision.py`<br>`plan/20261217-1839-log-tab/qa/phase-03/live_qa_log_tab_p3.py`<br>`tests/test_clickhouse_log_reader.py`<br>`tests/test_session_logs.py` |
| `apps/control-plane/infrastructure/observability/logging.py` | other | `apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/observability/telemetry.py` | `apps/control-plane/infrastructure/observability/clickhouse.py`<br>`tests/test_clickhouse_log_reader.py` |
| `apps/control-plane/infrastructure/observability/telemetry.py` | other | — | `apps/control-plane/api/v1/dependencies/vision.py`<br>`apps/control-plane/infrastructure/observability/logging.py` |
| `apps/control-plane/infrastructure/persistence/repositories.py` | repository | `apps/control-plane/domain/log_lines.py` | `apps/control-plane/api/v1/dependencies/vision.py`<br>`tests/test_vision_logs_routes.py` |
| `observability/clickhouse/init.sql` | other | — | — |
| `plan/20261217-1839-log-tab/qa/phase-03/live_qa_log_tab_p3.py` | other | `apps/control-plane/infrastructure/observability/clickhouse.py` | — |
| `tests/test_clickhouse_log_reader.py` | test | `apps/control-plane/domain/log_lines.py`<br>`apps/control-plane/infrastructure/observability/clickhouse.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | — |
| `tests/test_observability_compose.py` | test | — | — |
| `tests/test_session_logs.py` | test | `apps/control-plane/application/session_logs.py`<br>`apps/control-plane/domain/log_lines.py`<br>`apps/control-plane/infrastructure/observability/clickhouse.py` | — |
| `tests/test_vision_logs_routes.py` | test | `apps/control-plane/config.py`<br>`apps/control-plane/domain/log_lines.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py` | — |

### Ranh giới (blast radius ra ngoài graph)

- **File ngoài graph đang gọi vào** (156): `apps/control-plane/agents/shared/gemini.py`, `apps/control-plane/agents/shared/openrouter.py`, `apps/control-plane/agents/shared/runtime.py`, `apps/control-plane/api/v1/dependencies/authorization.py`, `apps/control-plane/api/v1/dependencies/checklists.py`, `apps/control-plane/api/v1/dependencies/generation_policy.py`, `apps/control-plane/api/v1/router.py`, `apps/control-plane/api/v1/routes/activities.py`, `apps/control-plane/api/v1/routes/auth.py`, `apps/control-plane/api/v1/routes/catalog.py`, `apps/control-plane/api/v1/routes/checklist_runs.py`, `apps/control-plane/api/v1/routes/checklists.py`, `apps/control-plane/api/v1/routes/demo.py`, `apps/control-plane/api/v1/routes/generation.py`, `apps/control-plane/api/v1/routes/operations.py`, `apps/control-plane/api/v1/routes/proposals.py`, `apps/control-plane/api/v1/routes/runs.py`, `apps/control-plane/api/v1/routes/vision.py`, `apps/control-plane/api/v1/routes/worker_progress.py`, `apps/control-plane/application/checklist_agent_rows.py`, `apps/control-plane/application/checklist_analysis.py`, `apps/control-plane/application/checklist_analysis_events.py`, `apps/control-plane/application/checklist_execution.py`, `apps/control-plane/application/checklist_export.py`, `apps/control-plane/application/checklist_resolve.py`, `apps/control-plane/application/checklist_upload.py`, `apps/control-plane/application/checklist_xlsx.py`, `apps/control-plane/application/codex_bridge.py`, `apps/control-plane/application/codex_candidates.py`, `apps/control-plane/application/generation.py`, `apps/control-plane/application/generation_events.py`, `apps/control-plane/application/reporting_events.py`, `apps/control-plane/application/triage_events.py`, `apps/control-plane/application/vision_events.py`, `apps/control-plane/application/vision_operations.py`, `apps/control-plane/application/vision_policy.py`, `apps/control-plane/application/vision_reload.py`, `apps/control-plane/cli.py`, `apps/control-plane/codex_bridge_cli.py`, `apps/control-plane/infrastructure/artifacts/rustfs.py`, `apps/control-plane/infrastructure/codex_bridge/claude_process.py`, `apps/control-plane/infrastructure/codex_bridge/doctor.py`, `apps/control-plane/infrastructure/codex_bridge/generation_model.py`, `apps/control-plane/infrastructure/codex_bridge/process.py`, `apps/control-plane/infrastructure/codex_bridge/spool.py`, `apps/control-plane/infrastructure/observability/__init__.py`, `apps/control-plane/infrastructure/persistence/codex_bridge_repository.py`, `apps/control-plane/infrastructure/persistence/session.py`, `apps/control-plane/infrastructure/persistence/vision_unit_of_work.py`, `apps/control-plane/infrastructure/runners.py`, `apps/control-plane/infrastructure/vision/codex_batch.py`, `apps/control-plane/infrastructure/vision/model_batch.py`, `apps/control-plane/infrastructure/vision_worker.py`, `apps/control-plane/infrastructure/workflows/job_worker.py`, `apps/control-plane/infrastructure/workflows/run_dispatch.py`, `apps/control-plane/infrastructure/workflows/vision_publisher.py`, `apps/control-plane/main.py`, `benchmark/vision/codex/live_canary.py`, `benchmark/vision/codex/offline_suite.py`, `benchmark/vision/gehihi/run_offline.py`, `migrations/env.py`, `plan/20261213-1039-log-redesign/qa/phase-06/s3ro-readonly-probe.py`, `scripts/migrate_minio_to_rustfs.py`, `tests/fixtures/codex_bridge_mount_probe.py`, `tests/test_agent_runtime.py`, `tests/test_agent_task_consistency.py`, `tests/test_agent_task_draft_inputs.py`, `tests/test_agent_task_draft_routes.py`, `tests/test_agent_task_review_guards.py`, `tests/test_agent_task_trace.py`, `tests/test_artifact_retention.py`, `tests/test_catalog_routes.py`, `tests/test_checklist_analysis_routes.py`, `tests/test_checklist_bridge.py`, `tests/test_checklist_execution.py`, `tests/test_checklist_export.py`, `tests/test_checklist_phase1_qa.py`, `tests/test_checklist_phase3_qa.py`, `tests/test_checklist_phase5_qa.py`, `tests/test_checklist_phase7_qa.py`, `tests/test_checklist_routes.py`, `tests/test_checklist_runs_routes.py`, `tests/test_checklist_upload.py`, `tests/test_checklist_xlsx.py`, `tests/test_codex_bridge_benchmark.py`, `tests/test_codex_bridge_end_to_end.py`, `tests/test_codex_bridge_migrations.py`, `tests/test_codex_bridge_process.py`, `tests/test_codex_bridge_qualification.py`, `tests/test_codex_bridge_repository.py`, `tests/test_codex_bridge_service.py`, `tests/test_codex_bridge_spool.py`, `tests/test_codex_exploration_integration.py`, `tests/test_codex_generation.py`, `tests/test_codex_model_batch.py`, `tests/test_config.py`, `tests/test_gemini_vision_model.py`, `tests/test_generation_event_processor.py`, `tests/test_generation_planner.py`, `tests/test_generation_policy_audit.py`, `tests/test_generation_provider_routes.py`, `tests/test_health.py`, `tests/test_job_worker_concurrency.py`, `tests/test_outbox_claim.py`, `tests/test_outbox_publishing.py`, `tests/test_playwright_worker_compose.py`, `tests/test_qa_p01_outbox_claim.py`, `tests/test_qa_p09_agent_task_consistency.py`, `tests/test_qa_p10_verified_text.py`, `tests/test_qa_p11_agent_task_renderer.py`, `tests/test_qa_p12_policy_audit.py`, `tests/test_qa_p13_review_guards.py`, `tests/test_qa_p3_page_text_snapshot.py`, `tests/test_qa_phase14_agent_task_draft.py`, `tests/test_qa_r8_agent_evidence.py`, `tests/test_reporting_event_processor.py`, `tests/test_reporting_routes.py`, `tests/test_run_dispatch.py`, `tests/test_run_dispatch_cancel.py`, `tests/test_run_report_repository.py`, `tests/test_run_repository.py`, `tests/test_run_routes.py`, `tests/test_rustfs_artifacts.py`, `tests/test_rustfs_operation_storage.py`, `tests/test_rustfs_read_after_write.py`, `tests/test_telemetry.py`, `tests/test_tenant_selection.py`, `tests/test_triage_event_processor.py`, `tests/test_vision_agent_engine_selection.py`, `tests/test_vision_agent_evidence_flags.py`, `tests/test_vision_agent_loop.py`, `tests/test_vision_agent_task_assessment.py`, `tests/test_vision_event_processor.py`, `tests/test_vision_handoff_repository.py`, `tests/test_vision_live_persistence.py`, `tests/test_vision_locator_pipeline.py`, `tests/test_vision_migration_compatibility.py`, `tests/test_vision_model_batch.py`, `tests/test_vision_operation_failure_stage.py`, `tests/test_vision_operation_repository.py`, `tests/test_vision_operation_transport.py`, `tests/test_vision_page_batch.py`, `tests/test_vision_policy.py`, `tests/test_vision_policy_persistence.py`, `tests/test_vision_policy_routes.py`, `tests/test_vision_progress.py`, `tests/test_vision_provider_integration.py`, `tests/test_vision_provider_submission.py`, `tests/test_vision_reload.py`, `tests/test_vision_results.py`, `tests/test_vision_target_preflight.py`, `tests/test_vision_trajectory_repository.py`, `tests/test_vision_tree_capacity.py`, `tests/test_vision_viewport_scan.py`, `tests/test_vision_worker_observability.py`, `tests/test_worker_progress.py`
- **File ngoài graph bị graph này gọi** (15): `apps/control-plane/application/vision_agent_loop.py`, `apps/control-plane/application/vision_policy.py`, `apps/control-plane/application/vision_reload.py`, `apps/control-plane/application/vision_replay.py`, `apps/control-plane/application/vision_screen.py`, `apps/control-plane/domain/activity.py`, `apps/control-plane/domain/entities.py`, `apps/control-plane/infrastructure/codex_bridge/doctor.py`, `apps/control-plane/infrastructure/persistence/session.py`, `apps/control-plane/main.py`, `packages/contracts/src/auto_at/contracts/agent.py`, `packages/contracts/src/auto_at/contracts/events.py`, `packages/contracts/src/auto_at/contracts/execution.py`, `tests/vision_trace_fixtures.py`, `workers/playwright/src/observability.ts`

```mermaid
graph LR
  n0["vision.py<br/><small>apps/control-plane/api/v1/dependencies</small>"]
  n1["session_logs.py<br/><small>apps/control-plane/application</small>"]
  n2["config.py<br/><small>apps/control-plane</small>"]
  n3["clickhouse.py<br/><small>apps/control-plane/infrastructure/observability</small>"]
  n4["telemetry.py<br/><small>apps/control-plane/infrastructure/observability</small>"]
  n5["repositories.py<br/><small>apps/control-plane/infrastructure/persistence</small>"]
  n6["vision_logs.py<br/><small>apps/control-plane/api/v1/routes</small>"]
  n7["log_lines.py<br/><small>apps/control-plane/domain</small>"]
  n8["ports.py<br/><small>apps/control-plane/domain</small>"]
  n9["logging.py<br/><small>apps/control-plane/infrastructure/observability</small>"]
  n10["live_qa_log_tab_p3.py<br/><small>plan/20261217-1839-log-tab/qa/phase-03</small>"]
  n11["test_clickhouse_log_reader.py<br/><small>tests</small>"]
  n12["test_session_logs.py<br/><small>tests</small>"]
  n13["test_vision_logs_routes.py<br/><small>tests</small>"]
  n14["init.sql<br/><small>observability/clickhouse</small>"]
  n15["test_observability_compose.py<br/><small>tests</small>"]
  n0 --> n1
  n0 --> n2
  n0 --> n3
  n0 --> n4
  n0 --> n5
  n6 --> n1
  n6 --> n7
  n1 --> n7
  n8 --> n7
  n3 --> n7
  n3 --> n9
  n9 --> n2
  n9 --> n4
  n5 --> n7
  n10 --> n3
  n11 --> n7
  n11 --> n3
  n11 --> n9
  n12 --> n1
  n12 --> n7
  n12 --> n3
  n13 --> n2
  n13 --> n7
  n13 --> n5
```

<!-- hgraph:end auto -->
