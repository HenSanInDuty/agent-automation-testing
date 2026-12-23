---
graph: checklist-upload
feature: "Chạy test theo checklist xlsx/csv: tải lên, phân tích bằng Claude, duyệt, chạy, xuất (ADR-049)"
owner: be
entrypoints:
  - apps/control-plane/api/v1/routes/checklists.py
  - apps/control-plane/api/v1/routes/checklist_analysis.py
  - apps/control-plane/api/v1/routes/checklist_resolve.py
  - apps/control-plane/api/v1/routes/checklist_runs.py
  - apps/control-plane/api/v1/routes/checklist_export.py
conventions:
  - docs/code-standards.md
db:
  - checklists
  - checklist_uploads
  - checklist_rows
  - checklist_analyses
  - checklist_approvals
  - checklist_results
related_graphs:
  - codex-bridge
  - playwright-vision-worker
files:
  - path: apps/control-plane/agents/checklist/__init__.py
    role: other
  - path: apps/control-plane/agents/checklist/analyzer.py
    role: other
  - path: apps/control-plane/agents/prompts/checklist_analysis.py
    role: other
  - path: apps/control-plane/agents/shared/runtime.py
    role: other
  - path: apps/control-plane/agents/shared/vision_providers.py
    role: other
  - path: apps/control-plane/api/v1/dependencies/checklists.py
    role: other
  - path: apps/control-plane/api/v1/router.py
    role: entry
  - path: apps/control-plane/api/v1/routes/checklist_analysis.py
    role: entry
  - path: apps/control-plane/api/v1/routes/checklist_export.py
    role: entry
  - path: apps/control-plane/api/v1/routes/checklist_resolve.py
    role: entry
  - path: apps/control-plane/api/v1/routes/checklist_runs.py
    role: entry
  - path: apps/control-plane/api/v1/routes/checklists.py
    role: entry
  - path: apps/control-plane/application/checklist_agent_rows.py
    role: other
  - path: apps/control-plane/application/checklist_analysis.py
    role: other
  - path: apps/control-plane/application/checklist_analysis_events.py
    role: other
  - path: apps/control-plane/application/checklist_bridge.py
    role: other
  - path: apps/control-plane/application/checklist_checks_dynamic.py
    role: other
  - path: apps/control-plane/application/checklist_execution.py
    role: other
  - path: apps/control-plane/application/checklist_export.py
    role: other
  - path: apps/control-plane/application/checklist_page.py
    role: other
  - path: apps/control-plane/application/checklist_renderer.py
    role: other
  - path: apps/control-plane/application/checklist_resolve.py
    role: other
  - path: apps/control-plane/application/checklist_upload.py
    role: other
  - path: apps/control-plane/application/checklist_xlsx.py
    role: other
  - path: apps/control-plane/application/runs.py
    role: other
  - path: apps/control-plane/application/vision_policy.py
    role: other
  - path: apps/control-plane/config.py
    role: other
  - path: apps/control-plane/domain/checklist.py
    role: service
  - path: apps/control-plane/domain/entities.py
    role: service
  - path: apps/control-plane/domain/ports.py
    role: service
  - path: apps/control-plane/domain/vision_task_assessment.py
    role: service
  - path: apps/control-plane/infrastructure/artifacts/rustfs.py
    role: other
  - path: apps/control-plane/infrastructure/codex_bridge/checklist_model.py
    role: model
  - path: apps/control-plane/infrastructure/codex_bridge/checklist_process.py
    role: other
  - path: apps/control-plane/infrastructure/codex_bridge/checklist_spool.py
    role: other
  - path: apps/control-plane/infrastructure/persistence/checklist_repository.py
    role: repository
  - path: apps/control-plane/infrastructure/persistence/repositories.py
    role: repository
  - path: benchmarks/targets/task-ui/server.mjs
    role: other
  - path: migrations/versions/d1f3a5c7e9b2_add_checklist_tables.py
    role: migration
  - path: migrations/versions/e2a4c6d8f0b1_add_checklist_plan_snapshot.py
    role: migration
  - path: packages/contracts/fixtures/checklist-specs/resolve-all-kinds-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-all-kinds-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-attribute_literal-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-attribute_literal-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-attribute_literal_by_id-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-attribute_literal_by_id-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-carousel_autoplay-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-carousel_autoplay-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-carousel_autoplay_plain-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-carousel_autoplay_plain-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-cursor_on_hover-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-escaped-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-escaped-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-link_target_blank-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-link_target_blank-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-network_state-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-network_state-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-network_state_error-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-network_state_error-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-network_state_loading-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-network_state_loading-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-network_state_no_pattern-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-network_state_no_pattern-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-seo_meta-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-seo_meta-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-style_on_hover-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-text_present-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-text_present-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-url_slug-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-url_slug-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-viewport_visible-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/resolve-viewport_visible-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-all-kinds-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-all-kinds-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-attribute_literal-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-attribute_literal-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-attribute_literal_by_id-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-attribute_literal_by_id-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-carousel_autoplay-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-carousel_autoplay-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-carousel_autoplay_plain-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-carousel_autoplay_plain-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-cursor_on_hover-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-escaped-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-escaped-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-link_target_blank-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-link_target_blank-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-network_state-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-network_state-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-network_state_error-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-network_state_error-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-network_state_loading-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-network_state_loading-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-network_state_no_pattern-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-network_state_no_pattern-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-seo_meta-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-seo_meta-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-style_on_hover-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-text_present-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-text_present-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-url_slug-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-url_slug-mobile.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-viewport_visible-desktop.spec.ts
    role: test
  - path: packages/contracts/fixtures/checklist-specs/score-viewport_visible-mobile.spec.ts
    role: test
  - path: packages/contracts/src/auto_at/contracts/checklist.py
    role: other
  - path: packages/contracts/src/auto_at/contracts/checklist_analysis.py
    role: other
  - path: packages/contracts/src/auto_at/contracts/execution.py
    role: other
  - path: tests/checklist_workbook.py
    role: test
  - path: tests/test_checklist_agent_rows.py
    role: test
  - path: tests/test_checklist_analysis_contract.py
    role: test
  - path: tests/test_checklist_analysis_routes.py
    role: test
  - path: tests/test_checklist_analyzer.py
    role: test
  - path: tests/test_checklist_bridge.py
    role: test
  - path: tests/test_checklist_checks_dynamic.py
    role: test
  - path: tests/test_checklist_execution.py
    role: test
  - path: tests/test_checklist_export.py
    role: test
  - path: tests/test_checklist_fixture.py
    role: test
  - path: tests/test_checklist_page.py
    role: test
  - path: tests/test_checklist_phase10_qa.py
    role: test
  - path: tests/test_checklist_phase1_qa.py
    role: test
  - path: tests/test_checklist_phase3_qa.py
    role: test
  - path: tests/test_checklist_phase5_qa.py
    role: test
  - path: tests/test_checklist_phase6_qa.py
    role: test
  - path: tests/test_checklist_phase7_qa.py
    role: test
  - path: tests/test_checklist_phase9_qa.py
    role: test
  - path: tests/test_checklist_renderer.py
    role: test
  - path: tests/test_checklist_resolve.py
    role: test
  - path: tests/test_checklist_routes.py
    role: test
  - path: tests/test_checklist_runs_routes.py
    role: test
  - path: tests/test_checklist_upload.py
    role: test
  - path: tests/test_checklist_xlsx.py
    role: test
  - path: tests/test_run_use_cases.py
    role: test
updated: 2026-12-23
generated_by: hgraph 1.0.0
---

# Chạy test theo checklist xlsx/csv: tải lên, phân tích bằng Claude, duyệt, chạy, xuất (ADR-049)

## Chức năng này làm gì

Người dùng tải một checklist QA (xlsx/csv) lên, hệ thống phân loại từng dòng bằng Claude qua bridge `claude_cli`
(dòng `check` sinh spec Playwright xác định, dòng `agent` chạy bằng agent loop, dòng `manual` để người làm), người
tạo/sửa bảng rồi một tài khoản khác duyệt kế hoạch; sau duyệt hệ thống chạy từng viewport, ghi kết quả theo dòng
(`pass`/`fail`/`error`/`na`/`manual`/`not_run`) và xuất lại xlsx (ADR-049). Dòng agent chỉ là gợi ý, worker Playwright
vẫn là nguồn phán quyết duy nhất cho dòng `check`.

## Vì sao các file này ảnh hưởng lẫn nhau

Đường đi: `routes/checklists.py` (upload, tạo checklist, đọc dòng) gọi `checklist_upload.py` và `checklist_xlsx.py`
(đọc file không tin cậy: giới hạn kích thước, zip bomb, DOCTYPE, ô gộp) rồi ghi qua `checklist_repository.py`.
`routes/checklist_analysis.py` kiểm consent (`consent_failure` trong `checklist_analysis.py`), ghi job vào outbox;
`checklist_analysis_events.py` gọi `agents/checklist/analyzer.py` + prompt `checklist_analysis.py` qua bridge
(`checklist_bridge.py`, `infrastructure/codex_bridge/checklist_*.py`). `routes/checklist_resolve.py` +
`checklist_resolve.py` chạy một run resolve không chấm điểm; `routes/checklist_runs.py` + `checklist_execution.py`
quản lý quyết định duyệt (`plan_hash`, người duyệt khác tác giả) và `POST /runs`, dựng spec bằng
`checklist_renderer.py` / `checklist_checks_dynamic.py` (kiểu `RowPlan` trong `domain/checklist.py` và contracts
`checklist*.py`), dòng agent đi qua `checklist_agent_rows.py` (dùng `vision_policy.py`, `agents/shared/runtime.py`).
`checklist_export.py` + `routes/checklist_export.py` ghi kết quả ra xlsx. Đổi `RowPlan`/`plan_hash`/contracts làm vỡ
renderer, execution, export, dashboard và spec mẫu của worker; đổi `checklist_xlsx.py` ảnh hưởng cả upload và export.
Fixture `benchmarks/targets/task-ui/` (`/checklist`, `/checklist-broken`) và `checklist-oracle.json` (không nằm trong
index hgraph vì là JSON) là bằng chứng chấm kết quả.

## Chạm vào đây thì phải kiểm tra thêm

- DB: sáu bảng `checklists`, `checklist_uploads`, `checklist_rows`, `checklist_analyses`, `checklist_approvals`
  (cột `plan_snapshot`), `checklist_results`; migration `d1f3a5c7e9b2` và `e2a4c6d8f0b1` (có rollback).
- Ngoài graph: dashboard (`apps/dashboard/app/checklists/**`, graph `checklist-dashboard`), worker Playwright
  (`execute.ts`, `assertAllowedGeneratedSource`, cổng đồng thời `WORKER_MAX_CONCURRENT_RUNS`), `run_dispatch.py` /
  `job_worker.py` (`RUN_DISPATCH_MAX_CONCURRENT_RUNS`), outbox xử lý sự kiện, bridge Claude (graph `codex-bridge`).
- Bảo mật: chỉ năm cột văn bản đi tới model, trong khối untrusted; mọi giá trị từ file vào spec phải qua `literal`.
- Test liên quan: `tests/test_checklist_*.py`; `test_checklist_bridge.py` cần tiến trình claude thật cho một ca.

<!-- hgraph:begin auto -->

## Quan hệ file — hgraph tự sinh, ĐỪNG sửa tay

Cập nhật: 2026-12-23 · `hgraph sync checklist-upload --apply` để tạo lại.

| File | Vai trò | Import (trong graph) | Bị import bởi (trong graph) |
|---|---|---|---|
| `apps/control-plane/agents/checklist/__init__.py` | other | — | — |
| `apps/control-plane/agents/checklist/analyzer.py` | other | — | `apps/control-plane/application/checklist_page.py`<br>`tests/test_checklist_page.py`<br>`apps/control-plane/application/checklist_analysis_events.py`<br>`tests/test_checklist_analyzer.py`<br>`tests/test_checklist_bridge.py` |
| `apps/control-plane/agents/prompts/checklist_analysis.py` | other | — | — |
| `apps/control-plane/agents/shared/runtime.py` | other | `apps/control-plane/config.py`<br>`apps/control-plane/agents/shared/vision_providers.py` | `apps/control-plane/application/checklist_agent_rows.py`<br>`apps/control-plane/application/checklist_analysis.py`<br>`apps/control-plane/application/checklist_analysis_events.py`<br>`apps/control-plane/application/vision_policy.py`<br>`tests/test_checklist_analysis_routes.py` |
| `apps/control-plane/agents/shared/vision_providers.py` | other | — | `apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/application/checklist_agent_rows.py`<br>`apps/control-plane/application/vision_policy.py` |
| `apps/control-plane/api/v1/dependencies/checklists.py` | other | `apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/application/checklist_upload.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/artifacts/rustfs.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py` | — |
| `apps/control-plane/api/v1/router.py` | entry | `apps/control-plane/api/v1/routes/checklist_runs.py` | — |
| `apps/control-plane/api/v1/routes/checklist_analysis.py` | entry | — | — |
| `apps/control-plane/api/v1/routes/checklist_export.py` | entry | `apps/control-plane/infrastructure/artifacts/rustfs.py` | — |
| `apps/control-plane/api/v1/routes/checklist_resolve.py` | entry | — | — |
| `apps/control-plane/api/v1/routes/checklist_runs.py` | entry | `apps/control-plane/application/checklist_agent_rows.py`<br>`apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/config.py` | `apps/control-plane/api/v1/router.py` |
| `apps/control-plane/api/v1/routes/checklists.py` | entry | `apps/control-plane/application/checklist_upload.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/artifacts/rustfs.py` | — |
| `apps/control-plane/application/checklist_agent_rows.py` | other | `apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/agents/shared/vision_providers.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/domain/vision_task_assessment.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`apps/control-plane/application/vision_policy.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py`<br>`apps/control-plane/application/checklist_execution.py` | `apps/control-plane/api/v1/routes/checklist_runs.py`<br>`tests/test_checklist_agent_rows.py`<br>`tests/test_checklist_phase9_qa.py` |
| `apps/control-plane/application/checklist_analysis.py` | other | `apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/application/checklist_page.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py` | — |
| `apps/control-plane/application/checklist_analysis_events.py` | other | `apps/control-plane/agents/checklist/analyzer.py`<br>`apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/application/checklist_page.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py` | `tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_phase3_qa.py` |
| `apps/control-plane/application/checklist_bridge.py` | other | — | `tests/test_checklist_bridge.py`<br>`tests/test_checklist_phase3_qa.py` |
| `apps/control-plane/application/checklist_checks_dynamic.py` | other | `apps/control-plane/application/checklist_renderer.py` | `apps/control-plane/application/checklist_renderer.py`<br>`tests/test_checklist_checks_dynamic.py`<br>`tests/test_checklist_phase10_qa.py` |
| `apps/control-plane/application/checklist_execution.py` | other | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/application/checklist_renderer.py`<br>`apps/control-plane/application/checklist_upload.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py` | `apps/control-plane/api/v1/dependencies/checklists.py`<br>`apps/control-plane/api/v1/routes/checklist_runs.py`<br>`apps/control-plane/application/checklist_agent_rows.py`<br>`apps/control-plane/application/checklist_export.py`<br>`apps/control-plane/application/checklist_resolve.py`<br>`tests/test_checklist_execution.py`<br>`tests/test_checklist_phase6_qa.py` |
| `apps/control-plane/application/checklist_export.py` | other | `apps/control-plane/config.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/application/checklist_upload.py`<br>`apps/control-plane/application/checklist_xlsx.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py` | — |
| `apps/control-plane/application/checklist_page.py` | other | `apps/control-plane/agents/checklist/analyzer.py`<br>`packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/application/checklist_renderer.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py` | `tests/test_checklist_page.py`<br>`apps/control-plane/application/checklist_analysis.py`<br>`apps/control-plane/application/checklist_analysis_events.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_renderer.py` |
| `apps/control-plane/application/checklist_renderer.py` | other | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/application/checklist_checks_dynamic.py` | `apps/control-plane/application/checklist_page.py`<br>`apps/control-plane/application/checklist_checks_dynamic.py`<br>`apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/application/checklist_resolve.py`<br>`tests/test_checklist_checks_dynamic.py`<br>`tests/test_checklist_execution.py`<br>`tests/test_checklist_fixture.py`<br>`tests/test_checklist_phase10_qa.py`<br>`tests/test_checklist_phase5_qa.py`<br>`tests/test_checklist_phase6_qa.py`<br>`tests/test_checklist_renderer.py`<br>`tests/test_checklist_resolve.py`<br>`tests/test_checklist_runs_routes.py` |
| `apps/control-plane/application/checklist_resolve.py` | other | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/application/checklist_renderer.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py` | — |
| `apps/control-plane/application/checklist_upload.py` | other | `apps/control-plane/config.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/application/checklist_xlsx.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py` | `apps/control-plane/api/v1/dependencies/checklists.py`<br>`apps/control-plane/api/v1/routes/checklists.py`<br>`apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/application/checklist_export.py`<br>`tests/test_checklist_upload.py` |
| `apps/control-plane/application/checklist_xlsx.py` | other | `apps/control-plane/config.py` | `apps/control-plane/application/checklist_export.py`<br>`apps/control-plane/application/checklist_upload.py`<br>`tests/test_checklist_export.py`<br>`tests/test_checklist_phase1_qa.py`<br>`tests/test_checklist_phase7_qa.py`<br>`tests/test_checklist_xlsx.py` |
| `apps/control-plane/application/runs.py` | other | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/domain/entities.py`<br>`apps/control-plane/domain/ports.py` | — |
| `apps/control-plane/application/vision_policy.py` | other | `apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/agents/shared/vision_providers.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/domain/ports.py` | `apps/control-plane/application/checklist_agent_rows.py` |
| `apps/control-plane/config.py` | other | — | `apps/control-plane/application/checklist_page.py`<br>`tests/test_checklist_page.py`<br>`apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/api/v1/dependencies/checklists.py`<br>`apps/control-plane/api/v1/routes/checklist_runs.py`<br>`apps/control-plane/api/v1/routes/checklists.py`<br>`apps/control-plane/application/checklist_agent_rows.py`<br>`apps/control-plane/application/checklist_analysis.py`<br>`apps/control-plane/application/checklist_analysis_events.py`<br>`apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/application/checklist_export.py`<br>`apps/control-plane/application/checklist_resolve.py`<br>`apps/control-plane/application/checklist_upload.py`<br>`apps/control-plane/application/checklist_xlsx.py`<br>`apps/control-plane/application/vision_policy.py`<br>`apps/control-plane/infrastructure/artifacts/rustfs.py`<br>`tests/test_checklist_analysis_contract.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_bridge.py`<br>`tests/test_checklist_execution.py`<br>`tests/test_checklist_export.py`<br>`tests/test_checklist_phase1_qa.py`<br>`tests/test_checklist_phase7_qa.py`<br>`tests/test_checklist_routes.py`<br>`tests/test_checklist_runs_routes.py`<br>`tests/test_checklist_upload.py`<br>`tests/test_checklist_xlsx.py` |
| `apps/control-plane/domain/checklist.py` | service | — | — |
| `apps/control-plane/domain/entities.py` | service | `packages/contracts/src/auto_at/contracts/execution.py` | `apps/control-plane/application/runs.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/infrastructure/artifacts/rustfs.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`tests/test_run_use_cases.py` |
| `apps/control-plane/domain/ports.py` | service | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/domain/entities.py` | `apps/control-plane/application/checklist_page.py`<br>`apps/control-plane/application/checklist_analysis.py`<br>`apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/application/checklist_export.py`<br>`apps/control-plane/application/checklist_resolve.py`<br>`apps/control-plane/application/checklist_upload.py`<br>`apps/control-plane/application/runs.py`<br>`apps/control-plane/application/vision_policy.py` |
| `apps/control-plane/domain/vision_task_assessment.py` | service | — | `apps/control-plane/application/checklist_agent_rows.py` |
| `apps/control-plane/infrastructure/artifacts/rustfs.py` | other | `apps/control-plane/config.py`<br>`apps/control-plane/domain/entities.py` | `apps/control-plane/api/v1/dependencies/checklists.py`<br>`apps/control-plane/api/v1/routes/checklist_export.py`<br>`apps/control-plane/api/v1/routes/checklists.py`<br>`tests/test_checklist_phase7_qa.py`<br>`tests/test_checklist_upload.py` |
| `apps/control-plane/infrastructure/codex_bridge/checklist_model.py` | model | `apps/control-plane/infrastructure/codex_bridge/checklist_spool.py` | `tests/test_checklist_bridge.py`<br>`tests/test_checklist_phase3_qa.py` |
| `apps/control-plane/infrastructure/codex_bridge/checklist_process.py` | other | — | `tests/test_checklist_bridge.py` |
| `apps/control-plane/infrastructure/codex_bridge/checklist_spool.py` | other | — | `apps/control-plane/infrastructure/codex_bridge/checklist_model.py`<br>`tests/test_checklist_bridge.py`<br>`tests/test_checklist_phase3_qa.py` |
| `apps/control-plane/infrastructure/persistence/checklist_repository.py` | repository | — | `apps/control-plane/application/checklist_page.py`<br>`tests/test_checklist_page.py`<br>`apps/control-plane/api/v1/dependencies/checklists.py`<br>`apps/control-plane/application/checklist_agent_rows.py`<br>`apps/control-plane/application/checklist_analysis.py`<br>`apps/control-plane/application/checklist_analysis_events.py`<br>`apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/application/checklist_export.py`<br>`apps/control-plane/application/checklist_resolve.py`<br>`apps/control-plane/application/checklist_upload.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_execution.py`<br>`tests/test_checklist_phase3_qa.py`<br>`tests/test_checklist_phase6_qa.py`<br>`tests/test_checklist_resolve.py`<br>`tests/test_checklist_upload.py` |
| `apps/control-plane/infrastructure/persistence/repositories.py` | repository | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/domain/entities.py` | `apps/control-plane/api/v1/dependencies/checklists.py`<br>`apps/control-plane/application/checklist_agent_rows.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_phase3_qa.py`<br>`tests/test_checklist_phase5_qa.py`<br>`tests/test_checklist_runs_routes.py`<br>`tests/test_checklist_upload.py` |
| `benchmarks/targets/task-ui/server.mjs` | other | — | — |
| `migrations/versions/d1f3a5c7e9b2_add_checklist_tables.py` | migration | — | — |
| `migrations/versions/e2a4c6d8f0b1_add_checklist_plan_snapshot.py` | migration | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-all-kinds-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-all-kinds-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-attribute_literal-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-attribute_literal-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-attribute_literal_by_id-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-attribute_literal_by_id-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-carousel_autoplay-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-carousel_autoplay-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-carousel_autoplay_plain-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-carousel_autoplay_plain-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-cursor_on_hover-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-escaped-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-escaped-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-link_target_blank-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-link_target_blank-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-network_state-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-network_state-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-network_state_error-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-network_state_error-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-network_state_loading-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-network_state_loading-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-network_state_no_pattern-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-network_state_no_pattern-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-seo_meta-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-seo_meta-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-style_on_hover-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-text_present-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-text_present-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-url_slug-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-url_slug-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-viewport_visible-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/resolve-viewport_visible-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-all-kinds-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-all-kinds-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-attribute_literal-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-attribute_literal-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-attribute_literal_by_id-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-attribute_literal_by_id-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-carousel_autoplay-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-carousel_autoplay-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-carousel_autoplay_plain-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-carousel_autoplay_plain-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-cursor_on_hover-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-escaped-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-escaped-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-link_target_blank-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-link_target_blank-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-network_state-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-network_state-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-network_state_error-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-network_state_error-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-network_state_loading-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-network_state_loading-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-network_state_no_pattern-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-network_state_no_pattern-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-seo_meta-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-seo_meta-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-style_on_hover-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-text_present-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-text_present-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-url_slug-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-url_slug-mobile.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-viewport_visible-desktop.spec.ts` | test | — | — |
| `packages/contracts/fixtures/checklist-specs/score-viewport_visible-mobile.spec.ts` | test | — | — |
| `packages/contracts/src/auto_at/contracts/checklist.py` | other | — | — |
| `packages/contracts/src/auto_at/contracts/checklist_analysis.py` | other | — | — |
| `packages/contracts/src/auto_at/contracts/execution.py` | other | — | `apps/control-plane/application/checklist_page.py`<br>`tests/test_checklist_page.py`<br>`apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/application/checklist_renderer.py`<br>`apps/control-plane/application/checklist_resolve.py`<br>`apps/control-plane/application/runs.py`<br>`apps/control-plane/domain/entities.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`tests/test_checklist_checks_dynamic.py`<br>`tests/test_checklist_phase10_qa.py`<br>`tests/test_checklist_phase5_qa.py`<br>`tests/test_checklist_renderer.py`<br>`tests/test_checklist_runs_routes.py`<br>`tests/test_run_use_cases.py` |
| `tests/checklist_workbook.py` | test | — | `tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_export.py`<br>`tests/test_checklist_phase1_qa.py`<br>`tests/test_checklist_phase3_qa.py`<br>`tests/test_checklist_phase5_qa.py`<br>`tests/test_checklist_phase7_qa.py`<br>`tests/test_checklist_routes.py`<br>`tests/test_checklist_runs_routes.py`<br>`tests/test_checklist_upload.py`<br>`tests/test_checklist_xlsx.py` |
| `tests/test_checklist_agent_rows.py` | test | `apps/control-plane/application/checklist_agent_rows.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_runs_routes.py`<br>`tests/test_checklist_upload.py` | `tests/test_checklist_phase9_qa.py` |
| `tests/test_checklist_analysis_contract.py` | test | `apps/control-plane/config.py` | — |
| `tests/test_checklist_analysis_routes.py` | test | `apps/control-plane/agents/shared/runtime.py`<br>`apps/control-plane/application/checklist_analysis_events.py`<br>`apps/control-plane/application/checklist_page.py`<br>`tests/checklist_workbook.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`tests/test_checklist_routes.py`<br>`tests/test_checklist_upload.py` | `tests/test_checklist_agent_rows.py`<br>`tests/test_checklist_checks_dynamic.py`<br>`tests/test_checklist_export.py`<br>`tests/test_checklist_phase3_qa.py`<br>`tests/test_checklist_phase5_qa.py`<br>`tests/test_checklist_phase6_qa.py`<br>`tests/test_checklist_phase7_qa.py`<br>`tests/test_checklist_phase9_qa.py`<br>`tests/test_checklist_resolve.py`<br>`tests/test_checklist_runs_routes.py` |
| `tests/test_checklist_analyzer.py` | test | `apps/control-plane/agents/checklist/analyzer.py` | — |
| `tests/test_checklist_bridge.py` | test | `apps/control-plane/agents/checklist/analyzer.py`<br>`apps/control-plane/application/checklist_bridge.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_model.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_process.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_spool.py` | — |
| `tests/test_checklist_checks_dynamic.py` | test | `apps/control-plane/application/checklist_checks_dynamic.py`<br>`apps/control-plane/application/checklist_renderer.py`<br>`packages/contracts/src/auto_at/contracts/execution.py`<br>`tests/test_checklist_analysis_routes.py` | — |
| `tests/test_checklist_execution.py` | test | `apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/application/checklist_renderer.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py`<br>`apps/control-plane/config.py` | — |
| `tests/test_checklist_export.py` | test | `apps/control-plane/application/checklist_xlsx.py`<br>`tests/checklist_workbook.py`<br>`apps/control-plane/config.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_runs_routes.py` | `tests/test_checklist_phase7_qa.py` |
| `tests/test_checklist_fixture.py` | test | `apps/control-plane/application/checklist_renderer.py` | — |
| `tests/test_checklist_page.py` | test | `apps/control-plane/agents/checklist/analyzer.py`<br>`apps/control-plane/application/checklist_page.py`<br>`packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py` | — |
| `tests/test_checklist_phase10_qa.py` | test | `apps/control-plane/application/checklist_checks_dynamic.py`<br>`apps/control-plane/application/checklist_renderer.py`<br>`packages/contracts/src/auto_at/contracts/execution.py` | — |
| `tests/test_checklist_phase1_qa.py` | test | `apps/control-plane/application/checklist_xlsx.py`<br>`tests/checklist_workbook.py`<br>`apps/control-plane/config.py`<br>`tests/test_checklist_routes.py` | — |
| `tests/test_checklist_phase3_qa.py` | test | `apps/control-plane/application/checklist_analysis_events.py`<br>`apps/control-plane/application/checklist_bridge.py`<br>`tests/checklist_workbook.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_model.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_spool.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`tests/test_checklist_analysis_routes.py` | — |
| `tests/test_checklist_phase5_qa.py` | test | `apps/control-plane/application/checklist_renderer.py`<br>`packages/contracts/src/auto_at/contracts/execution.py`<br>`tests/checklist_workbook.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`tests/test_checklist_analysis_routes.py` | — |
| `tests/test_checklist_phase6_qa.py` | test | `apps/control-plane/application/checklist_execution.py`<br>`apps/control-plane/application/checklist_renderer.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_resolve.py`<br>`tests/test_checklist_routes.py`<br>`tests/test_checklist_runs_routes.py`<br>`tests/test_checklist_upload.py` | — |
| `tests/test_checklist_phase7_qa.py` | test | `apps/control-plane/application/checklist_xlsx.py`<br>`tests/checklist_workbook.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/artifacts/rustfs.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_export.py`<br>`tests/test_checklist_routes.py`<br>`tests/test_checklist_runs_routes.py` | — |
| `tests/test_checklist_phase9_qa.py` | test | `apps/control-plane/application/checklist_agent_rows.py`<br>`tests/test_checklist_agent_rows.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_runs_routes.py`<br>`tests/test_checklist_upload.py` | — |
| `tests/test_checklist_renderer.py` | test | `apps/control-plane/application/checklist_page.py`<br>`apps/control-plane/application/checklist_renderer.py`<br>`packages/contracts/src/auto_at/contracts/execution.py` | — |
| `tests/test_checklist_resolve.py` | test | `apps/control-plane/application/checklist_renderer.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_routes.py` | `tests/test_checklist_phase6_qa.py`<br>`tests/test_checklist_runs_routes.py` |
| `tests/test_checklist_routes.py` | test | `tests/checklist_workbook.py`<br>`apps/control-plane/config.py`<br>`tests/test_checklist_upload.py` | `tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_phase1_qa.py`<br>`tests/test_checklist_phase6_qa.py`<br>`tests/test_checklist_phase7_qa.py`<br>`tests/test_checklist_resolve.py`<br>`tests/test_checklist_runs_routes.py` |
| `tests/test_checklist_runs_routes.py` | test | `apps/control-plane/application/checklist_renderer.py`<br>`packages/contracts/src/auto_at/contracts/execution.py`<br>`tests/checklist_workbook.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_resolve.py`<br>`tests/test_checklist_routes.py`<br>`tests/test_checklist_upload.py`<br>`apps/control-plane/config.py` | `tests/test_checklist_agent_rows.py`<br>`tests/test_checklist_export.py`<br>`tests/test_checklist_phase6_qa.py`<br>`tests/test_checklist_phase7_qa.py`<br>`tests/test_checklist_phase9_qa.py` |
| `tests/test_checklist_upload.py` | test | `apps/control-plane/config.py`<br>`apps/control-plane/application/checklist_upload.py`<br>`tests/checklist_workbook.py`<br>`apps/control-plane/infrastructure/artifacts/rustfs.py`<br>`apps/control-plane/infrastructure/persistence/checklist_repository.py`<br>`apps/control-plane/infrastructure/persistence/repositories.py` | `tests/test_checklist_agent_rows.py`<br>`tests/test_checklist_analysis_routes.py`<br>`tests/test_checklist_phase6_qa.py`<br>`tests/test_checklist_phase9_qa.py`<br>`tests/test_checklist_routes.py`<br>`tests/test_checklist_runs_routes.py` |
| `tests/test_checklist_xlsx.py` | test | `apps/control-plane/application/checklist_xlsx.py`<br>`tests/checklist_workbook.py`<br>`apps/control-plane/config.py` | — |
| `tests/test_run_use_cases.py` | test | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/domain/entities.py` | — |

### Ranh giới (blast radius ra ngoài graph)

- **File ngoài graph đang gọi vào** (171): `apps/control-plane/agents/reporting/executor.py`, `apps/control-plane/agents/reporting/service.py`, `apps/control-plane/agents/shared/evidence.py`, `apps/control-plane/agents/shared/gemini.py`, `apps/control-plane/agents/shared/openrouter.py`, `apps/control-plane/agents/triage/executor.py`, `apps/control-plane/agents/triage/service.py`, `apps/control-plane/agents/vision/evidence.py`, `apps/control-plane/agents/vision/executor.py`, `apps/control-plane/api/v1/dependencies/authorization.py`, `apps/control-plane/api/v1/dependencies/generation_policy.py`, `apps/control-plane/api/v1/dependencies/vision.py`, `apps/control-plane/api/v1/routes/activities.py`, `apps/control-plane/api/v1/routes/auth.py`, `apps/control-plane/api/v1/routes/catalog.py`, `apps/control-plane/api/v1/routes/demo.py`, `apps/control-plane/api/v1/routes/generation.py`, `apps/control-plane/api/v1/routes/operations.py`, `apps/control-plane/api/v1/routes/proposals.py`, `apps/control-plane/api/v1/routes/runs.py`, `apps/control-plane/api/v1/routes/vision.py`, `apps/control-plane/api/v1/routes/worker_progress.py`, `apps/control-plane/application/agent_task_consistency.py`, `apps/control-plane/application/agent_task_draft.py`, `apps/control-plane/application/agent_task_renderer.py`, `apps/control-plane/application/artifact_retention.py`, `apps/control-plane/application/codex_bridge.py`, `apps/control-plane/application/codex_candidates.py`, `apps/control-plane/application/generation.py`, `apps/control-plane/application/generation_events.py`, `apps/control-plane/application/generation_policy.py`, `apps/control-plane/application/proposals.py`, `apps/control-plane/application/reporting.py`, `apps/control-plane/application/reporting_events.py`, `apps/control-plane/application/session_logs.py`, `apps/control-plane/application/triage.py`, `apps/control-plane/application/triage_events.py`, `apps/control-plane/application/vision.py`, `apps/control-plane/application/vision_agent_loop.py`, `apps/control-plane/application/vision_events.py`, `apps/control-plane/application/vision_model_batch.py`, `apps/control-plane/application/vision_operations.py`, `apps/control-plane/application/vision_reload.py`, `apps/control-plane/application/vision_source_renderer.py`, `apps/control-plane/application/vision_trace_events.py`, `apps/control-plane/cli.py`, `apps/control-plane/codex_bridge_cli.py`, `apps/control-plane/domain/knowledge.py`, `apps/control-plane/domain/runs.py`, `apps/control-plane/infrastructure/codex_bridge/doctor.py`, `apps/control-plane/infrastructure/codex_bridge/generation_model.py`, `apps/control-plane/infrastructure/observability/logging.py`, `apps/control-plane/infrastructure/persistence/codex_bridge_repository.py`, `apps/control-plane/infrastructure/persistence/session.py`, `apps/control-plane/infrastructure/persistence/vision_unit_of_work.py`, `apps/control-plane/infrastructure/runners.py`, `apps/control-plane/infrastructure/vision/codex_batch.py`, `apps/control-plane/infrastructure/vision/model_batch.py`, `apps/control-plane/infrastructure/workflows/job_worker.py`, `apps/control-plane/infrastructure/workflows/run_dispatch.py`, `apps/control-plane/infrastructure/workflows/vision_publisher.py`, `apps/control-plane/main.py`, `benchmark/vision/codex/live_canary.py`, `benchmark/vision/codex/offline_suite.py`, `benchmark/vision/gehihi/run_offline.py`, `migrations/env.py`, `packages/contracts/src/auto_at/contracts/generation.py`, `plan/20261213-1039-log-redesign/qa/phase-06/s3ro-readonly-probe.py`, `scripts/migrate_minio_to_rustfs.py`, `tests/fixtures/codex_bridge_mount_probe.py`, `tests/test_agent_boundaries.py`, `tests/test_agent_check_source.py`, `tests/test_agent_runtime.py`, `tests/test_agent_task_consistency.py`, `tests/test_agent_task_draft.py`, `tests/test_agent_task_draft_e2e.py`, `tests/test_agent_task_draft_inputs.py`, `tests/test_agent_task_draft_routes.py`, `tests/test_agent_task_renderer.py`, `tests/test_agent_task_review_guards.py`, `tests/test_agent_task_trace.py`, `tests/test_artifact_retention.py`, `tests/test_catalog_routes.py`, `tests/test_claude_bridge.py`, `tests/test_codex_bridge_benchmark.py`, `tests/test_codex_bridge_end_to_end.py`, `tests/test_codex_bridge_migrations.py`, `tests/test_codex_bridge_qualification.py`, `tests/test_codex_bridge_repository.py`, `tests/test_codex_bridge_service.py`, `tests/test_codex_candidate_service.py`, `tests/test_codex_exploration_integration.py`, `tests/test_codex_generation.py`, `tests/test_config.py`, `tests/test_execution_contract_fixtures.py`, `tests/test_gemini_vision_model.py`, `tests/test_generation_contracts.py`, `tests/test_generation_event_processor.py`, `tests/test_generation_planner.py`, `tests/test_generation_policy_audit.py`, `tests/test_generation_preflight.py`, `tests/test_generation_provider_routes.py`, `tests/test_job_worker_concurrency.py`, `tests/test_knowledge_promotion.py`, `tests/test_outbox_claim.py`, `tests/test_outbox_publishing.py`, `tests/test_playwright_worker_compose.py`, `tests/test_proposal_domain.py`, `tests/test_proposal_use_cases.py`, `tests/test_qa_p01_outbox_claim.py`, `tests/test_qa_p08_agent_task_trace.py`, `tests/test_qa_p09_agent_task_consistency.py`, `tests/test_qa_p10_verified_text.py`, `tests/test_qa_p11_agent_task_renderer.py`, `tests/test_qa_p12_policy_audit.py`, `tests/test_qa_p13_review_guards.py`, `tests/test_qa_p15c_fixes.py`, `tests/test_qa_p3_page_text_snapshot.py`, `tests/test_qa_phase14_agent_task_draft.py`, `tests/test_qa_r8_agent_evidence.py`, `tests/test_reporting_event_processor.py`, `tests/test_reporting_executor.py`, `tests/test_reporting_routes.py`, `tests/test_run_dispatch.py`, `tests/test_run_dispatch_cancel.py`, `tests/test_run_domain.py`, `tests/test_run_report_contract.py`, `tests/test_run_report_repository.py`, `tests/test_run_repository.py`, `tests/test_run_routes.py`, `tests/test_runner_transport.py`, `tests/test_rustfs_artifacts.py`, `tests/test_rustfs_operation_storage.py`, `tests/test_rustfs_read_after_write.py`, `tests/test_telemetry.py`, `tests/test_tenant_selection.py`, `tests/test_triage_event_processor.py`, `tests/test_triage_executor.py`, `tests/test_verified_artifacts.py`, `tests/test_vision_agent_engine_selection.py`, `tests/test_vision_agent_evidence_flags.py`, `tests/test_vision_agent_loop.py`, `tests/test_vision_agent_task_assessment.py`, `tests/test_vision_benchmark.py`, `tests/test_vision_event_processor.py`, `tests/test_vision_evidence.py`, `tests/test_vision_executor.py`, `tests/test_vision_handoff_repository.py`, `tests/test_vision_live_persistence.py`, `tests/test_vision_locator_pipeline.py`, `tests/test_vision_logs_routes.py`, `tests/test_vision_migration_compatibility.py`, `tests/test_vision_model_batch.py`, `tests/test_vision_operation_repository.py`, `tests/test_vision_operation_transport.py`, `tests/test_vision_page_batch.py`, `tests/test_vision_policy.py`, `tests/test_vision_policy_persistence.py`, `tests/test_vision_policy_routes.py`, `tests/test_vision_progress.py`, `tests/test_vision_provider_integration.py`, `tests/test_vision_provider_submission.py`, `tests/test_vision_reload.py`, `tests/test_vision_replay.py`, `tests/test_vision_results.py`, `tests/test_vision_target_preflight.py`, `tests/test_vision_trajectory_repository.py`, `tests/test_vision_tree_capacity.py`, `tests/test_vision_viewport_scan.py`, `tests/test_worker_progress.py`, `tests/vision_trace_fixtures.py`
- **File ngoài graph bị graph này gọi** (25): `apps/control-plane/agents/shared/redaction.py`, `apps/control-plane/api/v1/routes/activities.py`, `apps/control-plane/api/v1/routes/auth.py`, `apps/control-plane/api/v1/routes/catalog.py`, `apps/control-plane/api/v1/routes/operations.py`, `apps/control-plane/api/v1/routes/platform.py`, `apps/control-plane/api/v1/routes/vision_logs.py`, `apps/control-plane/api/v1/routes/worker_progress.py`, `apps/control-plane/application/vision_source_renderer.py`, `apps/control-plane/codex_bridge_cli.py`, `apps/control-plane/domain/activity.py`, `apps/control-plane/domain/log_lines.py`, `apps/control-plane/infrastructure/codex_bridge/claude_process.py`, `apps/control-plane/infrastructure/codex_bridge/doctor.py`, `apps/control-plane/infrastructure/codex_bridge/generation_spool.py`, `apps/control-plane/infrastructure/codex_bridge/spool.py`, `apps/control-plane/infrastructure/observability/logging.py`, `apps/control-plane/infrastructure/observability/telemetry.py`, `apps/control-plane/infrastructure/persistence/session.py`, `apps/control-plane/infrastructure/workflows/job_worker.py`, `apps/control-plane/infrastructure/workflows/vision_publisher.py`, `apps/control-plane/main.py`, `packages/contracts/src/auto_at/contracts/agent.py`, `packages/contracts/src/auto_at/contracts/events.py`, `tests/test_outbox_publishing.py`

```mermaid
graph LR
  n0["runtime.py<br/><small>apps/control-plane/agents/shared</small>"]
  n1["config.py<br/><small>apps/control-plane</small>"]
  n2["vision_providers.py<br/><small>apps/control-plane/agents/shared</small>"]
  n3["checklists.py<br/><small>apps/control-plane/api/v1/dependencies</small>"]
  n4["checklist_execution.py<br/><small>apps/control-plane/application</small>"]
  n5["checklist_upload.py<br/><small>apps/control-plane/application</small>"]
  n6["rustfs.py<br/><small>apps/control-plane/infrastructure/artifacts</small>"]
  n7["checklist_repository.py<br/><small>apps/control-plane/infrastructure/persistence</small>"]
  n8["repositories.py<br/><small>apps/control-plane/infrastructure/persistence</small>"]
  n9["router.py<br/><small>apps/control-plane/api/v1</small>"]
  n10["checklist_runs.py<br/><small>apps/control-plane/api/v1/routes</small>"]
  n11["checklist_export.py<br/><small>apps/control-plane/api/v1/routes</small>"]
  n12["checklist_agent_rows.py<br/><small>apps/control-plane/application</small>"]
  n13["checklists.py<br/><small>apps/control-plane/api/v1/routes</small>"]
  n14["vision_task_assessment.py<br/><small>apps/control-plane/domain</small>"]
  n15["vision_policy.py<br/><small>apps/control-plane/application</small>"]
  n16["checklist_analysis.py<br/><small>apps/control-plane/application</small>"]
  n17["ports.py<br/><small>apps/control-plane/domain</small>"]
  n18["checklist_page.py<br/><small>apps/control-plane/application</small>"]
  n19["checklist_analysis_events.py<br/><small>apps/control-plane/application</small>"]
  n20["analyzer.py<br/><small>apps/control-plane/agents/checklist</small>"]
  n21["checklist_checks_dynamic.py<br/><small>apps/control-plane/application</small>"]
  n22["checklist_renderer.py<br/><small>apps/control-plane/application</small>"]
  n23["execution.py<br/><small>packages/contracts/src/auto_at/contracts</small>"]
  n24["checklist_export.py<br/><small>apps/control-plane/application</small>"]
  n25["checklist_xlsx.py<br/><small>apps/control-plane/application</small>"]
  n26["checklist_resolve.py<br/><small>apps/control-plane/application</small>"]
  n27["runs.py<br/><small>apps/control-plane/application</small>"]
  n28["entities.py<br/><small>apps/control-plane/domain</small>"]
  n29["checklist_model.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n30["checklist_spool.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n31["test_checklist_agent_rows.py<br/><small>tests</small>"]
  n32["test_checklist_analysis_routes.py<br/><small>tests</small>"]
  n33["test_checklist_runs_routes.py<br/><small>tests</small>"]
  n34["test_checklist_upload.py<br/><small>tests</small>"]
  n35["test_checklist_analysis_contract.py<br/><small>tests</small>"]
  n36["checklist_workbook.py<br/><small>tests</small>"]
  n37["test_checklist_routes.py<br/><small>tests</small>"]
  n38["test_checklist_analyzer.py<br/><small>tests</small>"]
  n39["test_checklist_bridge.py<br/><small>tests</small>"]
  n40["checklist_bridge.py<br/><small>apps/control-plane/application</small>"]
  n41["checklist_process.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n42["test_checklist_checks_dynamic.py<br/><small>tests</small>"]
  n43["test_checklist_execution.py<br/><small>tests</small>"]
  n44["test_checklist_export.py<br/><small>tests</small>"]
  n45["test_checklist_fixture.py<br/><small>tests</small>"]
  n46["test_checklist_page.py<br/><small>tests</small>"]
  n47["test_checklist_phase10_qa.py<br/><small>tests</small>"]
  n48["test_checklist_phase1_qa.py<br/><small>tests</small>"]
  n49["test_checklist_phase3_qa.py<br/><small>tests</small>"]
  n50["test_checklist_phase5_qa.py<br/><small>tests</small>"]
  n51["test_checklist_phase6_qa.py<br/><small>tests</small>"]
  n52["test_checklist_resolve.py<br/><small>tests</small>"]
  n53["test_checklist_phase7_qa.py<br/><small>tests</small>"]
  n54["test_checklist_phase9_qa.py<br/><small>tests</small>"]
  n55["test_checklist_renderer.py<br/><small>tests</small>"]
  n56["test_checklist_xlsx.py<br/><small>tests</small>"]
  n57["test_run_use_cases.py<br/><small>tests</small>"]
  n58["__init__.py<br/><small>apps/control-plane/agents/checklist</small>"]
  n59["checklist_analysis.py<br/><small>apps/control-plane/agents/prompts</small>"]
  n60["checklist_analysis.py<br/><small>apps/control-plane/api/v1/routes</small>"]
  n61["checklist_resolve.py<br/><small>apps/control-plane/api/v1/routes</small>"]
  n62["checklist.py<br/><small>apps/control-plane/domain</small>"]
  n63["server.mjs<br/><small>benchmarks/targets/task-ui</small>"]
  n64["d1f3a5c7e9b2_add_checklist_tables.py<br/><small>migrations/versions</small>"]
  n65["e2a4c6d8f0b1_add_checklist_plan_snapshot.py<br/><small>migrations/versions</small>"]
  n66["resolve-all-kinds-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n67["resolve-all-kinds-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n68["resolve-attribute_literal-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n69["resolve-attribute_literal-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n70["resolve-attribute_literal_by_id-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n71["resolve-attribute_literal_by_id-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n72["resolve-carousel_autoplay-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n73["resolve-carousel_autoplay-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n74["resolve-carousel_autoplay_plain-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n75["resolve-carousel_autoplay_plain-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n76["resolve-cursor_on_hover-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n77["resolve-escaped-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n78["resolve-escaped-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n79["resolve-link_target_blank-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n80["resolve-link_target_blank-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n81["resolve-network_state-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n82["resolve-network_state-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n83["resolve-network_state_error-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n84["resolve-network_state_error-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n85["resolve-network_state_loading-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n86["resolve-network_state_loading-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n87["resolve-network_state_no_pattern-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n88["resolve-network_state_no_pattern-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n89["resolve-seo_meta-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n90["resolve-seo_meta-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n91["resolve-style_on_hover-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n92["resolve-text_present-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n93["resolve-text_present-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n94["resolve-url_slug-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n95["resolve-url_slug-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n96["resolve-viewport_visible-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n97["resolve-viewport_visible-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n98["score-all-kinds-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n99["score-all-kinds-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n100["score-attribute_literal-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n101["score-attribute_literal-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n102["score-attribute_literal_by_id-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n103["score-attribute_literal_by_id-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n104["score-carousel_autoplay-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n105["score-carousel_autoplay-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n106["score-carousel_autoplay_plain-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n107["score-carousel_autoplay_plain-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n108["score-cursor_on_hover-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n109["score-escaped-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n110["score-escaped-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n111["score-link_target_blank-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n112["score-link_target_blank-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n113["score-network_state-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n114["score-network_state-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n115["score-network_state_error-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n116["score-network_state_error-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n117["score-network_state_loading-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n118["score-network_state_loading-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n119["score-network_state_no_pattern-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n120["score-network_state_no_pattern-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n121["score-seo_meta-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n122["score-seo_meta-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n123["score-style_on_hover-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n124["score-text_present-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n125["score-text_present-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n126["score-url_slug-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n127["score-url_slug-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n128["score-viewport_visible-desktop.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n129["score-viewport_visible-mobile.spec.ts<br/><small>packages/contracts/fixtures/checklist-specs</small>"]
  n130["checklist.py<br/><small>packages/contracts/src/auto_at/contracts</small>"]
  n131["checklist_analysis.py<br/><small>packages/contracts/src/auto_at/contracts</small>"]
  n0 --> n1
  n0 --> n2
  n3 --> n4
  n3 --> n5
  n3 --> n1
  n3 --> n6
  n3 --> n7
  n3 --> n8
  n9 --> n10
  n11 --> n6
  n10 --> n12
  n10 --> n4
  n10 --> n1
  n13 --> n5
  n13 --> n1
  n13 --> n6
  n12 --> n0
  n12 --> n2
  n12 --> n1
  n12 --> n14
  n12 --> n8
  n12 --> n15
  n12 --> n7
  n12 --> n4
  n16 --> n0
  n16 --> n1
  n16 --> n17
  n16 --> n18
  n16 --> n7
  n19 --> n20
  n19 --> n0
  n19 --> n1
  n19 --> n18
  n19 --> n7
  n21 --> n22
  n4 --> n23
  n4 --> n1
  n4 --> n17
  n4 --> n22
  n4 --> n5
  n4 --> n7
  n24 --> n1
  n24 --> n17
  n24 --> n4
  n24 --> n5
  n24 --> n25
  n24 --> n7
  n18 --> n20
  n18 --> n23
  n18 --> n1
  n18 --> n17
  n18 --> n22
  n18 --> n7
  n22 --> n23
  n22 --> n21
  n26 --> n23
  n26 --> n1
  n26 --> n17
  n26 --> n4
  n26 --> n22
  n26 --> n7
  n5 --> n1
  n5 --> n17
  n5 --> n25
  n5 --> n7
  n25 --> n1
  n27 --> n23
  n27 --> n28
  n27 --> n17
  n15 --> n0
  n15 --> n2
  n15 --> n1
  n15 --> n17
  n28 --> n23
  n17 --> n23
  n17 --> n28
  n6 --> n1
  n6 --> n28
  n29 --> n30
  n8 --> n23
  n8 --> n28
  n31 --> n12
  n31 --> n32
  n31 --> n33
  n31 --> n34
  n35 --> n1
  n32 --> n0
  n32 --> n19
  n32 --> n18
  n32 --> n36
  n32 --> n1
  n32 --> n7
  n32 --> n8
  n32 --> n37
  n32 --> n34
  n38 --> n20
  n39 --> n20
  n39 --> n40
  n39 --> n1
  n39 --> n29
  n39 --> n41
  n39 --> n30
  n42 --> n21
  n42 --> n22
  n42 --> n23
  n42 --> n32
  n43 --> n4
  n43 --> n22
  n43 --> n7
  n43 --> n1
  n44 --> n25
  n44 --> n36
  n44 --> n1
  n44 --> n32
  n44 --> n33
  n45 --> n22
  n46 --> n20
  n46 --> n18
  n46 --> n23
  n46 --> n1
  n46 --> n7
  n47 --> n21
  n47 --> n22
  n47 --> n23
  n48 --> n25
  n48 --> n36
  n48 --> n1
  n48 --> n37
  n49 --> n19
  n49 --> n40
  n49 --> n36
  n49 --> n29
  n49 --> n30
  n49 --> n7
  n49 --> n8
  n49 --> n32
  n50 --> n22
  n50 --> n23
  n50 --> n36
  n50 --> n8
  n50 --> n32
  n51 --> n4
  n51 --> n22
  n51 --> n7
  n51 --> n32
  n51 --> n52
  n51 --> n37
  n51 --> n33
  n51 --> n34
  n53 --> n25
  n53 --> n36
  n53 --> n1
  n53 --> n6
  n53 --> n32
  n53 --> n44
  n53 --> n37
  n53 --> n33
  n54 --> n12
  n54 --> n31
  n54 --> n32
  n54 --> n33
  n54 --> n34
  n55 --> n18
  n55 --> n22
  n55 --> n23
  n52 --> n22
  n52 --> n7
  n52 --> n32
  n52 --> n37
  n37 --> n36
  n37 --> n1
  n37 --> n34
  n33 --> n22
  n33 --> n23
  n33 --> n36
  n33 --> n8
  n33 --> n32
  n33 --> n52
  n33 --> n37
  n33 --> n34
  n33 --> n1
  n34 --> n1
  n34 --> n5
  n34 --> n36
  n34 --> n6
  n34 --> n7
  n34 --> n8
  n56 --> n25
  n56 --> n36
  n56 --> n1
  n57 --> n23
  n57 --> n28
```

<!-- hgraph:end auto -->
