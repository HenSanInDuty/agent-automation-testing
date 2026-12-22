---
graph: codex-bridge
feature: Bridge Codex/Claude local
owner: be
entrypoints:
  - apps/control-plane/codex_bridge_cli.py
  - apps/control-plane/application/codex_bridge.py
conventions: []
db:
  - table: codex_bridge_jobs
    columns: [job_id, bridge_id, session_id, fencing_token, request_sequence, stage, status, request_hash, response_hash, safe_reason, usage, cli_version, actual_model, dom_sha256, dom_element_count, deadline]
related_graphs:
  - vision-exploration
files:
  - path: apps/control-plane/agents/prompts/agent_loop.py
    role: other
  - path: apps/control-plane/agents/prompts/checklist_analysis.py
    role: other
  - path: apps/control-plane/agents/prompts/claude_bridge.py
    role: other
  - path: apps/control-plane/agents/prompts/codex_exploration.py
    role: other
  - path: apps/control-plane/agents/vision/codex_service.py
    role: service
  - path: apps/control-plane/application/checklist_bridge.py
    role: other
  - path: apps/control-plane/application/codex_bridge.py
    role: other
  - path: apps/control-plane/application/codex_candidates.py
    role: other
  - path: apps/control-plane/application/codex_generation_bridge.py
    role: other
  - path: apps/control-plane/codex_bridge_cli.py
    role: other
  - path: apps/control-plane/config.py
    role: other
  - path: apps/control-plane/domain/activity.py
    role: service
  - path: apps/control-plane/domain/codex_bridge.py
    role: service
  - path: apps/control-plane/domain/entities.py
    role: service
  - path: apps/control-plane/domain/log_lines.py
    role: service
  - path: apps/control-plane/domain/ports.py
    role: service
  - path: apps/control-plane/infrastructure/codex_bridge/catalogue.py
    role: other
  - path: apps/control-plane/infrastructure/codex_bridge/checklist_model.py
    role: model
  - path: apps/control-plane/infrastructure/codex_bridge/checklist_process.py
    role: other
  - path: apps/control-plane/infrastructure/codex_bridge/checklist_spool.py
    role: other
  - path: apps/control-plane/infrastructure/codex_bridge/claude_process.py
    role: other
  - path: apps/control-plane/infrastructure/codex_bridge/doctor.py
    role: other
  - path: apps/control-plane/infrastructure/codex_bridge/generation_process.py
    role: other
  - path: apps/control-plane/infrastructure/codex_bridge/generation_spool.py
    role: other
  - path: apps/control-plane/infrastructure/codex_bridge/process.py
    role: other
  - path: apps/control-plane/infrastructure/codex_bridge/spool.py
    role: other
  - path: apps/control-plane/infrastructure/observability/logging.py
    role: other
  - path: apps/control-plane/infrastructure/observability/telemetry.py
    role: other
  - path: apps/control-plane/infrastructure/vision/codex_batch.py
    role: other
  - path: packages/contracts/src/auto_at/contracts/execution.py
    role: other
  - path: plan/20261119-2212-browser-agent-loop/reports/phase-00/v4_identity.py
    role: test
    note: "đối chứng v4: hash schema CodexOutput + prompt codex-dom-v11 (phase 0)"
  - path: tests/test_agent_loop_bridge.py
    role: test
  - path: tests/test_agent_loop_bridge_qa.py
    role: test
  - path: tests/test_agent_loop_prompt.py
    role: test
  - path: tests/test_checklist_bridge.py
    role: test
  - path: tests/test_codex_bridge_contracts.py
    role: test
  - path: tests/test_codex_bridge_qualification.py
    role: test
  - path: tests/test_codex_bridge_spool.py
    role: test
  - path: tests/test_qa_p2_page_text.py
    role: test
  - path: tests/test_qa_r11_agent_loop_prompt.py
    role: test
  - path: tests/test_qa_r9_bridge_receipt.py
    role: test
  - path: tests/test_qa_text_blocks_contract.py
    role: test
updated: 2026-12-22
generated_by: hgraph 1.0.0
---



# Bridge Codex/Claude local

## Chức năng này làm gì

Người vận hành chạy một container bridge cục bộ (`python codex_bridge_cli.py run`, `codex_bridge_cli.py:61-79`). Container này dùng CLI Codex hoặc Claude đã đăng nhập để trả lời yêu cầu từ Vision (đề xuất hành động từ DOM, có thể kèm ảnh) và từ sinh test (generation). Không có API key trong ứng dụng: control-plane và bridge chỉ trao đổi qua một thư mục spool dùng chung. Kết quả là câu trả lời có cấu trúc, đã kiểm hash và fencing, hoặc mã lỗi an toàn như `bridge_offline`, `bridge_cancelled`. Đường dẫn bên dưới tính từ `apps/control-plane/`.

## Vì sao các file này ảnh hưởng lẫn nhau

1. **Khởi động.** `codex_bridge_cli.py:61-73` chạy `doctor` (`infrastructure/codex_bridge/doctor.py:75`) và thoát nếu CLI chưa đủ điều kiện hoặc chưa đăng nhập. Sau đó `run` (`:22-58`) ghép `FileSpool`, `CodexProcess` hoặc `ClaudeProcess` (theo `codex_bridge_engine`, `:35-50`) và `BridgeService` (`:51`). `doctor` đối chiếu phiên bản CLI ghim ở `domain/codex_bridge.py:20-23`, `process.py:23` (`TOOL_ISOLATION_QUALIFIED_VERSIONS`) và `doctor.py:85,108`. Đổi phiên bản mà quên một nơi thì `doctor` trả `bridge_cli_unsupported`.
2. **Sống/chết.** `BridgeService.serve` (`application/codex_bridge.py:107-139`) ghi `.heartbeat.json` (`spool.py:579`). Phía control-plane `FileReadiness.read` (`doctor.py:171`) đọc lại file đó và bác nếu cũ hơn `codex_bridge_stale_seconds`, hoặc lệch tenant, bridge_id, model, cli_version. Đổi định dạng heartbeat một phía thì Vision báo `bridge_offline` (`application/vision.py:127-130`).
3. **Gửi việc (producer, ngoài graph).** `CodexModelBatch.__call__` (`infrastructure/vision/codex_batch.py:41-159`) đăng ký dòng `codex_bridge_jobs` (`persistence/codex_bridge_repository.py:175`), gọi `spool.publish` (`spool.py:275`, kiểm hash và giới hạn trước khi `rename`), rồi lặp: `authorize` mỗi 2 giây với TTL 8 giây (`codex_batch.py:121-125`), đọc `stages` và `result`.
4. **Nhận việc.** `_run_locked` (`codex_bridge.py:35-105`) duyệt `spool.jobs()`. Nó chỉ chạy job khi `stop_reason` (`spool.py:367-396`) rỗng, tức là có `authorization.json` còn hạn và TTL không quá 10 giây. Sau đó `claim` (`spool.py:398`), rồi `process.run` (`process.py:149`) chạy `codex exec` với đối số cố định (`process.py:56-72`). Nếu nâng TTL ở `codex_batch.py:124` quá 10 giây (giới hạn ở `spool.py:392`), mọi job bị `bridge_policy_revoked`.
5. **Trả kết quả.** `spool.complete` (`spool.py:418`) kiểm `request_hash` và `validate_response` (`domain/codex_bridge.py:88`). Producer đọc `response.json`, gọi `gateway.finish` (`codex_bridge_repository.py:229`) rồi `spool.acknowledge`. Job đã có `claim.json` mà chưa có `response.json` (bridge chết giữa chừng) bị ghi `bridge_interrupted` thay vì chạy lại (`codex_bridge.py:49-50`).
6. **Generation.** `serve` còn gọi `GenerationBridgeService.run_once` (`codex_bridge.py:116-122`, `application/codex_generation_bridge.py:14`) trên spool con `.generation` (`generation_spool.py`). `GenerationSpool` kế thừa `FileSpool` nên đổi `FileSpool` là đổi cả hai. Producer là `generation_model.py:90-107` (chưa thuộc graph).

## Chạm vào đây thì phải kiểm tra thêm

- **Bảng DB** `codex_bridge_jobs` (`persistence/models.py:180-228`): bridge không tự ghi DB, chỉ gateway của control-plane ghi. Migration `c0d1e2f3a4b5` (tạo bảng) và `d1e2f3a4b5c6` (thêm `dom_sha256`, `dom_element_count`). Đổi cột hoặc CHECK `status`/`stage` thì thêm migration có downgrade và chạy `tests/test_codex_bridge_migrations.py`, `test_codex_bridge_repository.py`.
- **Contract**: `packages/contracts/src/auto_at/contracts/codex_bridge.py` và `codex_generation.py` (chưa thuộc graph; `CodexBridgeRequest`, `Response`, `Receipt`, `Readiness`). Sửa các model này thì `spool.py`, `domain/codex_bridge.py` và `codex_batch.py` cùng vỡ. Chạy `tests/test_codex_bridge_contracts.py`.
- **Worker và container**: `docker-compose.codex.yml` (service `codex-bridge`, spool bind mount dùng chung, `read_only`, `cap_drop`), `docker/codex-bridge/Dockerfile` (ghim `@openai/codex@0.164.0`), `seccomp.json`, `qualify.py`. `job-worker` và control-plane cũng mount spool này, vì producer chạy trong `job-worker` (`vision_publisher.py:31` qua `codex_candidate_factory`, `job_worker.py:102` qua `generation_model_factory`).
- **Cờ config** (`config.py:59-74`): `codex_bridge_enabled`, `codex_bridge_id`, `codex_bridge_allowed_tenant`, `codex_bridge_container_spool`, `codex_bridge_engine`, `heartbeat/stale/cancel_poll/kill_grace_seconds`. Validator ở `config.py:151-173` bắt buộc `environment=local` và `stale > heartbeat`.
- **Prompt**: `agents/prompts/codex_exploration.py` (`PROMPT_VERSION = "codex-dom-v11"`, dòng 7) được producer ghi vào request và bridge kiểm (`:80`). Sửa prompt phải tăng version và cập nhật `agents/prompts/README.md`. `claude_bridge.py:9` tương tự.
- **Họ prompt thứ hai (agent loop)**: `agents/prompts/agent_loop.py` (`agent-loop-v1`) cạnh `codex-dom-v11`. Bridge chọn builder theo `prompt_version` (`PROMPT_BUILDERS` ở `codex_bridge_cli.py`), chọn parser theo `request.agent_context` (`process.py`, `claude_process.py`); job agent không qua `with_response_schema` (builder nhúng schema ở khối 2). `request.json` được phép tới `REQUEST_MAX_BYTES` = 131 072 (`spool.py`, hằng lấy từ contract); `dom.json`/`response.schema.json` vẫn 65 536. Đổi builder v4 hay schema `CodexOutput` là vỡ hash đối chứng `tests/fixtures/v4_identity.json` (`tests/test_agent_loop_bridge.py`, `tests/test_agent_loop_contracts.py`).
- **Log của process bridge (ADR-051)**: `process.py` và `claude_process.py` ghi qua `log_event` các event `codex.process.rejected`, `codex.process.invalid_response`, `claude.process.rejected`, `claude.process.invalid_response`, `claude.process.proposal`; giá trị (`job_id`, `stage`, `outcome`, `reason`, `output_bytes`, `validation_paths`...) là trường của bản ghi, không còn là JSON trong message, và không có nội dung prompt hay câu trả lời của model. Mọi dòng `level=error` phải có `error_type`. Đổi tên trường thì sửa `tests/test_codex_bridge_process.py`.
- **Test hồi quy**: `tests/test_codex_bridge_{spool,service,process,qualification,end_to_end}.py`, `test_claude_bridge.py`, `test_codex_model_batch.py`, `test_codex_candidate_service.py`, `test_codex_generation*.py`.

<!-- hgraph:begin auto -->

## Quan hệ file — hgraph tự sinh, ĐỪNG sửa tay

Cập nhật: 2026-12-22 · `hgraph sync codex-bridge --apply` để tạo lại.

| File | Vai trò | Import (trong graph) | Bị import bởi (trong graph) |
|---|---|---|---|
| `apps/control-plane/agents/prompts/agent_loop.py` | other | — | `tests/test_agent_loop_bridge.py`<br>`tests/test_agent_loop_bridge_qa.py`<br>`tests/test_agent_loop_prompt.py`<br>`tests/test_qa_r11_agent_loop_prompt.py` |
| `apps/control-plane/agents/prompts/checklist_analysis.py` | other | — | — |
| `apps/control-plane/agents/prompts/claude_bridge.py` | other | — | `apps/control-plane/infrastructure/codex_bridge/claude_process.py` |
| `apps/control-plane/agents/prompts/codex_exploration.py` | other | — | `apps/control-plane/application/codex_bridge.py`<br>`apps/control-plane/infrastructure/codex_bridge/catalogue.py`<br>`apps/control-plane/infrastructure/vision/codex_batch.py`<br>`plan/20261119-2212-browser-agent-loop/reports/phase-00/v4_identity.py`<br>`tests/test_agent_loop_bridge.py`<br>`tests/test_codex_bridge_qualification.py` |
| `apps/control-plane/agents/vision/codex_service.py` | service | — | `apps/control-plane/application/codex_candidates.py`<br>`apps/control-plane/infrastructure/vision/codex_batch.py`<br>`plan/20261119-2212-browser-agent-loop/reports/phase-00/v4_identity.py`<br>`tests/test_agent_loop_bridge.py`<br>`tests/test_agent_loop_prompt.py` |
| `apps/control-plane/application/checklist_bridge.py` | other | — | `apps/control-plane/codex_bridge_cli.py`<br>`tests/test_checklist_bridge.py` |
| `apps/control-plane/application/codex_bridge.py` | other | `apps/control-plane/agents/prompts/codex_exploration.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/domain/ports.py` | — |
| `apps/control-plane/application/codex_candidates.py` | other | `apps/control-plane/agents/vision/codex_service.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | `apps/control-plane/infrastructure/vision/codex_batch.py` |
| `apps/control-plane/application/codex_generation_bridge.py` | other | — | `apps/control-plane/codex_bridge_cli.py` |
| `apps/control-plane/codex_bridge_cli.py` | other | `apps/control-plane/application/checklist_bridge.py`<br>`apps/control-plane/application/codex_generation_bridge.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_process.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_spool.py`<br>`apps/control-plane/infrastructure/codex_bridge/claude_process.py`<br>`apps/control-plane/infrastructure/codex_bridge/doctor.py`<br>`apps/control-plane/infrastructure/codex_bridge/generation_process.py`<br>`apps/control-plane/infrastructure/codex_bridge/generation_spool.py`<br>`apps/control-plane/infrastructure/codex_bridge/process.py`<br>`apps/control-plane/infrastructure/codex_bridge/spool.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | `tests/test_agent_loop_bridge.py`<br>`tests/test_agent_loop_bridge_qa.py`<br>`tests/test_checklist_bridge.py`<br>`tests/test_qa_r11_agent_loop_prompt.py` |
| `apps/control-plane/config.py` | other | — | `apps/control-plane/application/codex_bridge.py`<br>`apps/control-plane/codex_bridge_cli.py`<br>`apps/control-plane/infrastructure/codex_bridge/doctor.py`<br>`apps/control-plane/infrastructure/observability/logging.py`<br>`tests/test_checklist_bridge.py`<br>`tests/test_codex_bridge_qualification.py` |
| `apps/control-plane/domain/activity.py` | service | — | `apps/control-plane/domain/ports.py` |
| `apps/control-plane/domain/codex_bridge.py` | service | — | — |
| `apps/control-plane/domain/entities.py` | service | `packages/contracts/src/auto_at/contracts/execution.py` | `apps/control-plane/domain/ports.py` |
| `apps/control-plane/domain/log_lines.py` | service | — | `apps/control-plane/domain/ports.py` |
| `apps/control-plane/domain/ports.py` | service | `packages/contracts/src/auto_at/contracts/execution.py`<br>`apps/control-plane/domain/activity.py`<br>`apps/control-plane/domain/entities.py`<br>`apps/control-plane/domain/log_lines.py` | `apps/control-plane/application/codex_bridge.py`<br>`apps/control-plane/infrastructure/vision/codex_batch.py` |
| `apps/control-plane/infrastructure/codex_bridge/catalogue.py` | other | `apps/control-plane/agents/prompts/codex_exploration.py` | `apps/control-plane/infrastructure/codex_bridge/doctor.py`<br>`apps/control-plane/infrastructure/codex_bridge/generation_process.py`<br>`apps/control-plane/infrastructure/codex_bridge/process.py`<br>`tests/test_codex_bridge_qualification.py` |
| `apps/control-plane/infrastructure/codex_bridge/checklist_model.py` | model | `apps/control-plane/infrastructure/codex_bridge/checklist_spool.py`<br>`apps/control-plane/infrastructure/codex_bridge/spool.py` | `tests/test_checklist_bridge.py` |
| `apps/control-plane/infrastructure/codex_bridge/checklist_process.py` | other | `apps/control-plane/infrastructure/codex_bridge/claude_process.py` | `apps/control-plane/codex_bridge_cli.py`<br>`tests/test_checklist_bridge.py` |
| `apps/control-plane/infrastructure/codex_bridge/checklist_spool.py` | other | `apps/control-plane/infrastructure/codex_bridge/generation_spool.py`<br>`apps/control-plane/infrastructure/codex_bridge/spool.py` | `apps/control-plane/codex_bridge_cli.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_model.py`<br>`tests/test_checklist_bridge.py` |
| `apps/control-plane/infrastructure/codex_bridge/claude_process.py` | other | `apps/control-plane/agents/prompts/claude_bridge.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | `apps/control-plane/codex_bridge_cli.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_process.py`<br>`apps/control-plane/infrastructure/codex_bridge/doctor.py`<br>`tests/test_agent_loop_bridge.py`<br>`tests/test_checklist_bridge.py` |
| `apps/control-plane/infrastructure/codex_bridge/doctor.py` | other | `apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/codex_bridge/catalogue.py`<br>`apps/control-plane/infrastructure/codex_bridge/claude_process.py`<br>`apps/control-plane/infrastructure/codex_bridge/process.py`<br>`apps/control-plane/infrastructure/codex_bridge/spool.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | `apps/control-plane/codex_bridge_cli.py`<br>`tests/test_codex_bridge_qualification.py` |
| `apps/control-plane/infrastructure/codex_bridge/generation_process.py` | other | `apps/control-plane/infrastructure/codex_bridge/catalogue.py`<br>`apps/control-plane/infrastructure/codex_bridge/process.py` | `apps/control-plane/codex_bridge_cli.py` |
| `apps/control-plane/infrastructure/codex_bridge/generation_spool.py` | other | `apps/control-plane/infrastructure/codex_bridge/spool.py` | `apps/control-plane/codex_bridge_cli.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_spool.py` |
| `apps/control-plane/infrastructure/codex_bridge/process.py` | other | `apps/control-plane/infrastructure/codex_bridge/catalogue.py`<br>`apps/control-plane/infrastructure/codex_bridge/spool.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | `apps/control-plane/codex_bridge_cli.py`<br>`apps/control-plane/infrastructure/codex_bridge/doctor.py`<br>`apps/control-plane/infrastructure/codex_bridge/generation_process.py`<br>`tests/test_agent_loop_bridge.py` |
| `apps/control-plane/infrastructure/codex_bridge/spool.py` | other | `apps/control-plane/infrastructure/observability/logging.py` | `apps/control-plane/codex_bridge_cli.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_model.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_spool.py`<br>`apps/control-plane/infrastructure/codex_bridge/doctor.py`<br>`apps/control-plane/infrastructure/codex_bridge/generation_spool.py`<br>`apps/control-plane/infrastructure/codex_bridge/process.py`<br>`tests/test_agent_loop_bridge.py`<br>`tests/test_agent_loop_bridge_qa.py`<br>`tests/test_checklist_bridge.py`<br>`tests/test_codex_bridge_spool.py`<br>`tests/test_qa_r9_bridge_receipt.py` |
| `apps/control-plane/infrastructure/observability/logging.py` | other | `apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/observability/telemetry.py` | `apps/control-plane/application/codex_candidates.py`<br>`apps/control-plane/codex_bridge_cli.py`<br>`apps/control-plane/infrastructure/codex_bridge/claude_process.py`<br>`apps/control-plane/infrastructure/codex_bridge/doctor.py`<br>`apps/control-plane/infrastructure/codex_bridge/process.py`<br>`apps/control-plane/infrastructure/codex_bridge/spool.py`<br>`apps/control-plane/infrastructure/vision/codex_batch.py`<br>`tests/test_codex_bridge_spool.py` |
| `apps/control-plane/infrastructure/observability/telemetry.py` | other | — | `apps/control-plane/infrastructure/observability/logging.py` |
| `apps/control-plane/infrastructure/vision/codex_batch.py` | other | `apps/control-plane/agents/prompts/codex_exploration.py`<br>`apps/control-plane/agents/vision/codex_service.py`<br>`apps/control-plane/application/codex_candidates.py`<br>`apps/control-plane/domain/ports.py`<br>`apps/control-plane/infrastructure/observability/logging.py` | — |
| `packages/contracts/src/auto_at/contracts/execution.py` | other | — | `apps/control-plane/domain/entities.py`<br>`apps/control-plane/domain/ports.py` |
| `plan/20261119-2212-browser-agent-loop/reports/phase-00/v4_identity.py` | model | `apps/control-plane/agents/prompts/codex_exploration.py`<br>`apps/control-plane/agents/vision/codex_service.py` | — |
| `tests/test_agent_loop_bridge.py` | test | `apps/control-plane/agents/prompts/agent_loop.py`<br>`apps/control-plane/agents/prompts/codex_exploration.py`<br>`apps/control-plane/agents/vision/codex_service.py`<br>`apps/control-plane/codex_bridge_cli.py`<br>`apps/control-plane/infrastructure/codex_bridge/claude_process.py`<br>`apps/control-plane/infrastructure/codex_bridge/process.py`<br>`apps/control-plane/infrastructure/codex_bridge/spool.py`<br>`tests/test_codex_bridge_contracts.py` | `tests/test_agent_loop_bridge_qa.py`<br>`tests/test_qa_r11_agent_loop_prompt.py` |
| `tests/test_agent_loop_bridge_qa.py` | test | `apps/control-plane/agents/prompts/agent_loop.py`<br>`apps/control-plane/codex_bridge_cli.py`<br>`apps/control-plane/infrastructure/codex_bridge/spool.py`<br>`tests/test_agent_loop_bridge.py` | — |
| `tests/test_agent_loop_prompt.py` | test | `apps/control-plane/agents/prompts/agent_loop.py`<br>`apps/control-plane/agents/vision/codex_service.py`<br>`tests/test_codex_bridge_contracts.py` | — |
| `tests/test_checklist_bridge.py` | test | `apps/control-plane/application/checklist_bridge.py`<br>`apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_model.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_process.py`<br>`apps/control-plane/infrastructure/codex_bridge/checklist_spool.py`<br>`apps/control-plane/infrastructure/codex_bridge/claude_process.py`<br>`apps/control-plane/infrastructure/codex_bridge/spool.py`<br>`apps/control-plane/codex_bridge_cli.py` | — |
| `tests/test_codex_bridge_contracts.py` | test | — | `tests/test_agent_loop_bridge.py`<br>`tests/test_agent_loop_prompt.py`<br>`tests/test_codex_bridge_spool.py`<br>`tests/test_qa_r11_agent_loop_prompt.py` |
| `tests/test_codex_bridge_qualification.py` | test | `apps/control-plane/config.py`<br>`apps/control-plane/infrastructure/codex_bridge/catalogue.py`<br>`apps/control-plane/infrastructure/codex_bridge/doctor.py`<br>`apps/control-plane/agents/prompts/codex_exploration.py` | — |
| `tests/test_codex_bridge_spool.py` | test | `apps/control-plane/infrastructure/codex_bridge/spool.py`<br>`apps/control-plane/infrastructure/observability/logging.py`<br>`tests/test_codex_bridge_contracts.py` | `tests/test_qa_r9_bridge_receipt.py` |
| `tests/test_qa_p2_page_text.py` | test | — | — |
| `tests/test_qa_r11_agent_loop_prompt.py` | test | `apps/control-plane/agents/prompts/agent_loop.py`<br>`apps/control-plane/codex_bridge_cli.py`<br>`tests/test_agent_loop_bridge.py`<br>`tests/test_codex_bridge_contracts.py` | — |
| `tests/test_qa_r9_bridge_receipt.py` | test | `apps/control-plane/infrastructure/codex_bridge/spool.py`<br>`tests/test_codex_bridge_spool.py` | — |
| `tests/test_qa_text_blocks_contract.py` | test | — | — |

### Ranh giới (blast radius ra ngoài graph)

- **File ngoài graph đang gọi vào** (205): `apps/control-plane/agents/reporting/executor.py`, `apps/control-plane/agents/reporting/service.py`, `apps/control-plane/agents/shared/evidence.py`, `apps/control-plane/agents/shared/gemini.py`, `apps/control-plane/agents/shared/openrouter.py`, `apps/control-plane/agents/shared/runtime.py`, `apps/control-plane/agents/triage/executor.py`, `apps/control-plane/agents/triage/service.py`, `apps/control-plane/agents/vision/evidence.py`, `apps/control-plane/api/v1/dependencies/authorization.py`, `apps/control-plane/api/v1/dependencies/checklists.py`, `apps/control-plane/api/v1/dependencies/generation_policy.py`, `apps/control-plane/api/v1/dependencies/vision.py`, `apps/control-plane/api/v1/routes/activities.py`, `apps/control-plane/api/v1/routes/auth.py`, `apps/control-plane/api/v1/routes/catalog.py`, `apps/control-plane/api/v1/routes/checklist_runs.py`, `apps/control-plane/api/v1/routes/checklists.py`, `apps/control-plane/api/v1/routes/demo.py`, `apps/control-plane/api/v1/routes/generation.py`, `apps/control-plane/api/v1/routes/operations.py`, `apps/control-plane/api/v1/routes/proposals.py`, `apps/control-plane/api/v1/routes/runs.py`, `apps/control-plane/api/v1/routes/vision.py`, `apps/control-plane/api/v1/routes/vision_logs.py`, `apps/control-plane/api/v1/routes/worker_progress.py`, `apps/control-plane/application/agent_task_draft.py`, `apps/control-plane/application/agent_task_renderer.py`, `apps/control-plane/application/artifact_retention.py`, `apps/control-plane/application/checklist_agent_rows.py`, `apps/control-plane/application/checklist_analysis.py`, `apps/control-plane/application/checklist_analysis_events.py`, `apps/control-plane/application/checklist_execution.py`, `apps/control-plane/application/checklist_export.py`, `apps/control-plane/application/checklist_renderer.py`, `apps/control-plane/application/checklist_resolve.py`, `apps/control-plane/application/checklist_upload.py`, `apps/control-plane/application/checklist_xlsx.py`, `apps/control-plane/application/generation.py`, `apps/control-plane/application/generation_events.py`, `apps/control-plane/application/proposals.py`, `apps/control-plane/application/reporting.py`, `apps/control-plane/application/reporting_events.py`, `apps/control-plane/application/runs.py`, `apps/control-plane/application/session_logs.py`, `apps/control-plane/application/triage.py`, `apps/control-plane/application/triage_events.py`, `apps/control-plane/application/vision.py`, `apps/control-plane/application/vision_agent_loop.py`, `apps/control-plane/application/vision_events.py`, `apps/control-plane/application/vision_operations.py`, `apps/control-plane/application/vision_policy.py`, `apps/control-plane/application/vision_reload.py`, `apps/control-plane/application/vision_source_renderer.py`, `apps/control-plane/application/vision_trace_events.py`, `apps/control-plane/cli.py`, `apps/control-plane/domain/knowledge.py`, `apps/control-plane/domain/runs.py`, `apps/control-plane/infrastructure/artifacts/rustfs.py`, `apps/control-plane/infrastructure/codex_bridge/generation_model.py`, `apps/control-plane/infrastructure/observability/__init__.py`, `apps/control-plane/infrastructure/observability/clickhouse.py`, `apps/control-plane/infrastructure/persistence/codex_bridge_repository.py`, `apps/control-plane/infrastructure/persistence/repositories.py`, `apps/control-plane/infrastructure/persistence/session.py`, `apps/control-plane/infrastructure/persistence/vision_unit_of_work.py`, `apps/control-plane/infrastructure/runners.py`, `apps/control-plane/infrastructure/vision/codex_composition.py`, `apps/control-plane/infrastructure/vision/model_batch.py`, `apps/control-plane/infrastructure/vision_worker.py`, `apps/control-plane/infrastructure/workflows/job_worker.py`, `apps/control-plane/infrastructure/workflows/run_dispatch.py`, `apps/control-plane/main.py`, `benchmark/vision/codex/live_canary.py`, `benchmark/vision/codex/offline_suite.py`, `benchmark/vision/gehihi/run_offline.py`, `docker/codex-bridge/check_mount.py`, `migrations/env.py`, `packages/contracts/src/auto_at/contracts/generation.py`, `plan/20261213-1039-log-redesign/qa/phase-06/s3ro-readonly-probe.py`, `scripts/migrate_minio_to_rustfs.py`, `tests/fixtures/codex_bridge_mount_probe.py`, `tests/fixtures/codex_bridge_tool_probe.py`, `tests/test_activity.py`, `tests/test_agent_boundaries.py`, `tests/test_agent_loop_contracts.py`, `tests/test_agent_runtime.py`, `tests/test_agent_task_consistency.py`, `tests/test_agent_task_draft.py`, `tests/test_agent_task_draft_e2e.py`, `tests/test_agent_task_draft_inputs.py`, `tests/test_agent_task_draft_routes.py`, `tests/test_agent_task_renderer.py`, `tests/test_agent_task_review_guards.py`, `tests/test_agent_task_trace.py`, `tests/test_artifact_retention.py`, `tests/test_catalog_routes.py`, `tests/test_checklist_analysis_contract.py`, `tests/test_checklist_analysis_routes.py`, `tests/test_checklist_checks_dynamic.py`, `tests/test_checklist_execution.py`, `tests/test_checklist_export.py`, `tests/test_checklist_phase10_qa.py`, `tests/test_checklist_phase1_qa.py`, `tests/test_checklist_phase3_qa.py`, `tests/test_checklist_phase5_qa.py`, `tests/test_checklist_phase7_qa.py`, `tests/test_checklist_renderer.py`, `tests/test_checklist_routes.py`, `tests/test_checklist_runs_routes.py`, `tests/test_checklist_upload.py`, `tests/test_checklist_xlsx.py`, `tests/test_claude_bridge.py`, `tests/test_clickhouse_log_reader.py`, `tests/test_codex_bridge_benchmark.py`, `tests/test_codex_bridge_end_to_end.py`, `tests/test_codex_bridge_migrations.py`, `tests/test_codex_bridge_process.py`, `tests/test_codex_bridge_repository.py`, `tests/test_codex_bridge_service.py`, `tests/test_codex_candidate_service.py`, `tests/test_codex_exploration_integration.py`, `tests/test_codex_generation.py`, `tests/test_codex_model_batch.py`, `tests/test_config.py`, `tests/test_execution_contract_fixtures.py`, `tests/test_gemini_vision_model.py`, `tests/test_generation_contracts.py`, `tests/test_generation_event_processor.py`, `tests/test_generation_planner.py`, `tests/test_generation_policy_audit.py`, `tests/test_generation_preflight.py`, `tests/test_generation_provider_routes.py`, `tests/test_health.py`, `tests/test_job_worker_concurrency.py`, `tests/test_knowledge_promotion.py`, `tests/test_outbox_claim.py`, `tests/test_outbox_publishing.py`, `tests/test_playwright_worker_compose.py`, `tests/test_proposal_domain.py`, `tests/test_proposal_use_cases.py`, `tests/test_qa_p01_outbox_claim.py`, `tests/test_qa_p09_agent_task_consistency.py`, `tests/test_qa_p11_agent_task_renderer.py`, `tests/test_qa_p12_policy_audit.py`, `tests/test_qa_p13_review_guards.py`, `tests/test_qa_p15c_fixes.py`, `tests/test_qa_p3_page_text_snapshot.py`, `tests/test_qa_phase01_edges.py`, `tests/test_qa_phase14_agent_task_draft.py`, `tests/test_qa_r8_agent_evidence.py`, `tests/test_reporting_event_processor.py`, `tests/test_reporting_executor.py`, `tests/test_reporting_routes.py`, `tests/test_run_dispatch.py`, `tests/test_run_dispatch_cancel.py`, `tests/test_run_domain.py`, `tests/test_run_report_contract.py`, `tests/test_run_report_repository.py`, `tests/test_run_repository.py`, `tests/test_run_routes.py`, `tests/test_run_use_cases.py`, `tests/test_runner_transport.py`, `tests/test_rustfs_artifacts.py`, `tests/test_rustfs_operation_storage.py`, `tests/test_rustfs_read_after_write.py`, `tests/test_session_logs.py`, `tests/test_telemetry.py`, `tests/test_tenant_selection.py`, `tests/test_triage_event_processor.py`, `tests/test_triage_executor.py`, `tests/test_verified_artifacts.py`, `tests/test_vision_agent_engine_selection.py`, `tests/test_vision_agent_evidence_flags.py`, `tests/test_vision_agent_loop.py`, `tests/test_vision_agent_task_assessment.py`, `tests/test_vision_dom_transport.py`, `tests/test_vision_event_processor.py`, `tests/test_vision_evidence.py`, `tests/test_vision_handoff_repository.py`, `tests/test_vision_live_persistence.py`, `tests/test_vision_locator_pipeline.py`, `tests/test_vision_logs_routes.py`, `tests/test_vision_migration_compatibility.py`, `tests/test_vision_model_batch.py`, `tests/test_vision_operation_failure_stage.py`, `tests/test_vision_operation_transport.py`, `tests/test_vision_origins.py`, `tests/test_vision_page_batch.py`, `tests/test_vision_policy.py`, `tests/test_vision_policy_persistence.py`, `tests/test_vision_policy_routes.py`, `tests/test_vision_progress.py`, `tests/test_vision_provider_integration.py`, `tests/test_vision_provider_submission.py`, `tests/test_vision_reload.py`, `tests/test_vision_replay.py`, `tests/test_vision_results.py`, `tests/test_vision_target_preflight.py`, `tests/test_vision_trajectory_repository.py`, `tests/test_vision_tree_capacity.py`, `tests/test_vision_viewport_scan.py`, `tests/test_vision_worker_observability.py`, `tests/test_worker_progress.py`, `tests/vision_trace_fixtures.py`
- **File ngoài graph bị graph này gọi** (13): `apps/control-plane/agents/checklist/analyzer.py`, `apps/control-plane/agents/shared/redaction.py`, `apps/control-plane/agents/shared/runtime.py`, `apps/control-plane/agents/shared/vision_providers.py`, `apps/control-plane/application/vision_agent_loop.py`, `apps/control-plane/application/vision_model_batch.py`, `apps/control-plane/domain/vision_agent_safety.py`, `packages/contracts/src/auto_at/contracts/agent.py`, `tests/test_agent_loop_contracts.py`, `tests/test_claude_bridge.py`, `tests/test_codex_bridge_service.py`, `tests/test_codex_model_batch.py`, `tests/test_vision_agent_loop.py`

```mermaid
graph LR
  n0["codex_bridge.py<br/><small>apps/control-plane/application</small>"]
  n1["codex_exploration.py<br/><small>apps/control-plane/agents/prompts</small>"]
  n2["config.py<br/><small>apps/control-plane</small>"]
  n3["ports.py<br/><small>apps/control-plane/domain</small>"]
  n4["codex_candidates.py<br/><small>apps/control-plane/application</small>"]
  n5["codex_service.py<br/><small>apps/control-plane/agents/vision</small>"]
  n6["logging.py<br/><small>apps/control-plane/infrastructure/observability</small>"]
  n7["codex_bridge_cli.py<br/><small>apps/control-plane</small>"]
  n8["checklist_bridge.py<br/><small>apps/control-plane/application</small>"]
  n9["codex_generation_bridge.py<br/><small>apps/control-plane/application</small>"]
  n10["checklist_process.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n11["checklist_spool.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n12["claude_process.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n13["doctor.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n14["generation_process.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n15["generation_spool.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n16["process.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n17["spool.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n18["entities.py<br/><small>apps/control-plane/domain</small>"]
  n19["execution.py<br/><small>packages/contracts/src/auto_at/contracts</small>"]
  n20["activity.py<br/><small>apps/control-plane/domain</small>"]
  n21["log_lines.py<br/><small>apps/control-plane/domain</small>"]
  n22["catalogue.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n23["checklist_model.py<br/><small>apps/control-plane/infrastructure/codex_bridge</small>"]
  n24["claude_bridge.py<br/><small>apps/control-plane/agents/prompts</small>"]
  n25["telemetry.py<br/><small>apps/control-plane/infrastructure/observability</small>"]
  n26["codex_batch.py<br/><small>apps/control-plane/infrastructure/vision</small>"]
  n27["v4_identity.py<br/><small>plan/20261119-2212-browser-agent-loop/reports/phase-00</small>"]
  n28["test_agent_loop_bridge.py<br/><small>tests</small>"]
  n29["agent_loop.py<br/><small>apps/control-plane/agents/prompts</small>"]
  n30["test_codex_bridge_contracts.py<br/><small>tests</small>"]
  n31["test_agent_loop_bridge_qa.py<br/><small>tests</small>"]
  n32["test_agent_loop_prompt.py<br/><small>tests</small>"]
  n33["test_checklist_bridge.py<br/><small>tests</small>"]
  n34["test_codex_bridge_qualification.py<br/><small>tests</small>"]
  n35["test_codex_bridge_spool.py<br/><small>tests</small>"]
  n36["test_qa_r11_agent_loop_prompt.py<br/><small>tests</small>"]
  n37["test_qa_r9_bridge_receipt.py<br/><small>tests</small>"]
  n38["checklist_analysis.py<br/><small>apps/control-plane/agents/prompts</small>"]
  n39["codex_bridge.py<br/><small>apps/control-plane/domain</small>"]
  n40["test_qa_p2_page_text.py<br/><small>tests</small>"]
  n41["test_qa_text_blocks_contract.py<br/><small>tests</small>"]
  n0 --> n1
  n0 --> n2
  n0 --> n3
  n4 --> n5
  n4 --> n6
  n7 --> n8
  n7 --> n9
  n7 --> n2
  n7 --> n10
  n7 --> n11
  n7 --> n12
  n7 --> n13
  n7 --> n14
  n7 --> n15
  n7 --> n16
  n7 --> n17
  n7 --> n6
  n18 --> n19
  n3 --> n19
  n3 --> n20
  n3 --> n18
  n3 --> n21
  n22 --> n1
  n23 --> n11
  n23 --> n17
  n10 --> n12
  n11 --> n15
  n11 --> n17
  n12 --> n24
  n12 --> n6
  n13 --> n2
  n13 --> n22
  n13 --> n12
  n13 --> n16
  n13 --> n17
  n13 --> n6
  n14 --> n22
  n14 --> n16
  n15 --> n17
  n16 --> n22
  n16 --> n17
  n16 --> n6
  n17 --> n6
  n6 --> n2
  n6 --> n25
  n26 --> n1
  n26 --> n5
  n26 --> n4
  n26 --> n3
  n26 --> n6
  n27 --> n1
  n27 --> n5
  n28 --> n29
  n28 --> n1
  n28 --> n5
  n28 --> n7
  n28 --> n12
  n28 --> n16
  n28 --> n17
  n28 --> n30
  n31 --> n29
  n31 --> n7
  n31 --> n17
  n31 --> n28
  n32 --> n29
  n32 --> n5
  n32 --> n30
  n33 --> n8
  n33 --> n2
  n33 --> n23
  n33 --> n10
  n33 --> n11
  n33 --> n12
  n33 --> n17
  n33 --> n7
  n34 --> n2
  n34 --> n22
  n34 --> n13
  n34 --> n1
  n35 --> n17
  n35 --> n6
  n35 --> n30
  n36 --> n29
  n36 --> n7
  n36 --> n28
  n36 --> n30
  n37 --> n17
  n37 --> n35
```

<!-- hgraph:end auto -->
