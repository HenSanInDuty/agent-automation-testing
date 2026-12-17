STATUS: DONE

# Phase 1 — be-developer, vòng 1 (B1: implement + unit test + graph)

```
CONTEXT_CHECK
- conventions: AGENTS.md (nguyên văn, qua hook) + docs/code-standards.md (nguyên văn; chỉ là chỉ mục sang AGENTS.md). docs/api-conventions.md không tồn tại trong repo.
- graphs: codex-bridge, vision-exploration (đọc phần "Chức năng / Vì sao / Chạm vào đây"); brief còn chỉ ra checklist-upload, vision-agent-loop
- blast radius: 118 file bị phụ thuộc / 60 file phụ thuộc (hgraph brief, depth 2; nặng nhất là logging.py)
```

Bước 0 của phase (mốc test) đã xong từ trước, không làm lại.

## Impact inventory

- Database: không đụng.
- Public contract: chữ ký `configure_logging`, `log_event`, `redact`, `JsonFormatter` không đổi. Không biến môi trường mới. Trường mới trên `api.request.completed`: `method`, `route`, `path`, `duration_ms`. Trên `api.request.failed`: `method`, `route`, `path`, `duration_ms`, `error_type`.
- Caller bị ảnh hưởng: không có hàm đổi chữ ký. `grep caplog|uvicorn.access|api.request` trong tests/ đã làm trước khi sửa: không test nào bắt `uvicorn.access`; `test_agent_task_draft_routes.py:460` cần middleware ghi dòng cho request thường (vẫn đúng); chỉ `test_codex_bridge_process.py:98` phụ thuộc định dạng message của bridge (đã sửa).

## File sửa (không tạo/xoá file nào)

| File | Việc |
|---|---|
| `apps/control-plane/infrastructure/observability/logging.py` | `httpx`, `httpcore` đặt WARNING; `uvicorn.access` xoá handler + `propagate=False`; `uvicorn`, `uvicorn.error`, `fastapi` giữ như cũ |
| `apps/control-plane/main.py` | middleware: `perf_counter`, `duration_ms` int, `method`, `route`, `path`; bỏ dòng khi `/healthz` và status < 400; `api.request.failed` có `error_type` và không có message exception; helper `_route_template` |
| `apps/control-plane/infrastructure/workflows/temporal_worker.py` | `error_type` cho `workflow.outbox.publish_failed`, `artifact.retention.failed`, `vision.debug_evidence.expiry_failed`; `artifact.retention.completed` ghi mọi vòng (sửa chồng lên thay đổi sẵn có: `checklist_analysis_processor`, `build_worker` giữ nguyên) |
| `apps/control-plane/infrastructure/workflows/temporal.py` | `artifact.promotion_failed` có `error_type` (sửa chồng lên thay đổi `SqlAlchemyCatalogRepository` sẵn có) |
| `apps/control-plane/application/checklist_analysis_events.py` | `logger.exception(...)` -> `logger.error(..., extra={event, analysis_id, error_type})`, event `checklist.analysis.batch_crashed` (file chưa track trong git) |
| `apps/control-plane/infrastructure/codex_bridge/process.py` | 2 dòng JSON-trong-message -> `log_event`: `codex.process.rejected`, `codex.process.invalid_response` (thêm import `log_event`) |
| `apps/control-plane/infrastructure/codex_bridge/claude_process.py` | 3 dòng -> `log_event`: `claude.process.proposal` (INFO), `claude.process.rejected`, `claude.process.invalid_response` (sửa chồng lên thay đổi `getattr(output, "outcome", None)` sẵn có) |
| `tests/test_health.py`, `tests/test_telemetry.py`, `tests/test_codex_bridge_process.py` | test, xem dưới |

Tập dữ liệu bridge giữ nguyên từng trường (job_id, stage, outcome, reason, candidates, schema_rejections, phase, code, error_type, output_bytes, json_error_*, fenced, validation_paths, validation_types); không thêm nội dung prompt hay câu trả lời.

## Ladder (ponytail) cho file/helper mới

- File mới: không có (không tạo file, kể cả test).
- `_route_template` trong `main.py` (helper mới duy nhất ở code chạy thật): cần một hàm vì cả `completed` và `failed` dùng chung; `scope["route"].path` bị loại vì thiếu tiền tố; không đưa sang module khác vì chỉ main.py dùng (main.py chứa middleware log sẵn). Không thêm abstraction hay config.
- Test helper `_events`, `_first`, `_retention_loop`, fixture `fresh_logging`, `exploding_route`: chỉ nằm trong file test, tránh lặp; fixture `fresh_logging` bắt buộc vì `configure_logging` chạy một lần mỗi tiến trình.

## Lệch so với phase doc (cần phiên chính biết)

1. `checklist_analysis_events.py` dùng `logger.error(..., extra={"event": ...})` thay vì `log_event`. Lý do: AGENTS.md "Code organization rules" — `application/` không phụ thuộc `infrastructure/`; không file nào trong `application/*.py` import `log_event` (đã grep). Mẫu `extra={"event": ...}` có sẵn ở `application/codex_candidates.py:245`. Đầu ra JSON của formatter giống hệt (`JsonFormatter` redact mọi trường). Dòng cũ có traceback nhưng `JsonFormatter` không bao giờ ghi `exc_info`, nên không mất gì.
2. `route`: dựng từ `path` + `path_params` như phase doc, nhưng thay giá trị **từ phải sang trái** (tham số nằm ở đuôi) thay vì từ trái; để một đoạn tiền tố trùng giá trị tham số (ví dụ `/api/v1/runs/runs/artifacts`) không bị thay nhầm. Có test cho trường hợp này.
3. Tên event bridge mới (phase doc để tự đặt): `codex.process.*`, `claude.process.*`. Event bridge cũ trong repo: `codex.heartbeat.rejected`, `codex.spool.read_failed` — không trùng.

## Rà "mọi dòng mức error có error_type"

`grep logging.ERROR | logger.error | logger.exception | .critical | .log( | exc_info` trong `apps/control-plane`: `spool.py:169` (`codex.spool.read_failed`) đã có `error_type` qua `exception_details`; `temporal.py`, `temporal_worker.py` x3, `main.py`, `checklist_analysis_events.py` đã sửa. Không còn chỗ nào. `logging.serialization_failed` ngoài yêu cầu.

## Unit test

`tests/test_health.py` (7 test, 6 mới):
- route có id trong router lồng tiền tố: `route == "/api/v1/runs/{run_id}"`, `path` thật không có query string, `method`, `status_code`, `duration_ms` int >= 0, không rò `?token=`
- đoạn tiền tố trùng giá trị tham số: `/api/v1/runs/runs/artifacts` -> `/api/v1/runs/{run_id}/artifacts`
- 404: `route == "unmatched"`, `path` đã gọi
- `GET /healthz` 200: không có bản ghi nào của logger `main`; `POST /healthz` (405): có bản ghi
- route ném `RuntimeError("private exception text")`: một bản ghi `api.request.failed`, `error_type == "RuntimeError"`, không có message trong bản ghi, không có `api.request.completed`

`tests/test_telemetry.py` (13 test, 8 mới):
- `configure_logging` (fixture lưu/khôi phục root, cờ `_auto_at_json_logging` và 6 logger): `httpx`/`httpcore` ở WARNING, `uvicorn.access` không handler + không propagate; qua stdout thật (capsys): INFO của httpx/httpcore/uvicorn.access không ra gì, WARNING của httpx và INFO của `uvicorn.error` vẫn ra; `json_logging_enabled=False` không đổi gì
- vòng retention: exception -> `artifact.retention.failed` có `error_type`, không rò text; 0/0 và 3/1 -> đúng một `artifact.retention.completed` với `deleted_count`/`failed_count`
- `workflow.outbox.publish_failed` và `vision.debug_evidence.expiry_failed` có `error_type`
- `artifact.promotion_failed` có `error_type == "ArtifactStorageError"`, không rò text
- `checklist.analysis.batch_crashed` có `error_type == "KeyError"`, không rò text của row

`tests/test_codex_bridge_process.py` (sửa dòng 98 + 1 test mới, 2 case):
- `test_fake_process_lifecycle`: đọc trường của bản ghi (`event == "codex.process.invalid_response"`, `"{"` không có trong message); giữ nguyên các khẳng định không lộ nội dung model
- `test_claude_process_logs_values_as_fields_not_as_json_in_the_message` (mới; dùng lại `run_claude` của `test_agent_loop_bridge` và `claude_request` của `test_claude_bridge`): `claude.process.proposal` (INFO) và `claude.process.invalid_response` (WARNING) có giá trị ở cấp một

**Hai test bridge là posix-only nên bị skip trên máy Windows này.** Để có bằng chứng thật tôi chạy chúng qua script tạm ngoài repo (`C:\Users\hen\AppData\Local\Temp\claude\s\425717187429\scratchpad\run_bridge_on_windows.py`: bỏ marker skipif, giả `os.name`/`os.killpg` trong hai module process). Kết quả: 6 passed (`malformed`, `partial`, `fenced_json`, `extra_fields` của lifecycle + 2 case Claude). Chạy đủ 13 mode lifecycle trên Windows có mode `tool` hỏng vì `killpg` giả không giết được tiến trình — đó là giới hạn của giả lập, không phải lỗi code. Cần chạy thật trong container Linux (phiên chính) để xác nhận.

## Output test thật

- `ruff check apps/control-plane tests/test_telemetry.py tests/test_health.py tests/test_codex_bridge_process.py`: `All checks passed!` (lỗi E501 sẵn ở `benchmark/vision/accuracy/run.py:292` nằm ngoài phạm vi phase).
- Nhóm A (`be-r1-pytest-groupA.txt`): test_telemetry, test_health, test_codex_bridge_process, test_claude_bridge, test_agent_loop_bridge, test_codex_bridge_spool, test_codex_model_batch, test_codex_revalidation, test_gemini_vision_model, test_runner_transport, test_vision_executor, test_vision_operation_failure_stage, test_vision_worker_observability, test_temporal_worker_concurrency, test_temporal_cancellation, test_checklist_bridge, test_checklist_analyzer: **256 passed, 28 skipped** (45 s).
- Nhóm B (`be-r1-pytest-groupB.txt`): test_agent_task_draft_inputs, test_agent_task_draft_routes, test_qa_p13_review_guards, test_qa_phase14_agent_task_draft, test_qa_p11_agent_task_renderer, test_checklist_analysis_routes, test_checklist_phase3_qa, test_run_routes, test_dashboard_route_contracts, test_worker_progress, test_tenant_selection, test_codex_bridge_end_to_end: **214 passed, 174 skipped, 3 xfailed** (6 phút 9 giây).
- Không có test hỏng. 3 test hỏng sẵn ở mốc (`test_checklist_analysis_contract`, `test_checklist_phase10_qa`, `test_vision_benchmark`) không nằm trong các nhóm đã chạy.
- **Hạn chế:** Postgres 55437 không chạy trên máy, tôi không dựng container. Nên phần lớn test dùng DB bị skip (174 ở nhóm B). Chưa chạy: bộ pytest đầy đủ, test dùng DB (nhiều file route/repository), `workers/playwright`, `apps/dashboard` (phase này không đụng chúng). Phiên chính nên chạy lại bộ đầy đủ khi stack có Postgres.

## Giá trị `error_type` của `artifact.retention.failed`

Không thấy được: tôi không đụng docker nên không đọc được log container đang chạy. Đọc code: `ExpireArtifacts.execute` tự bắt lỗi từng artifact (`failed += 1`) nên dòng `artifact.retention.failed` chỉ đến từ lỗi ngoài vòng đó (`list_expired`, mở session, dựng `RustFSArtifactStore`...). Giá trị sẽ có sau khi phiên chính rebuild `temporal-worker`, ở bước QA: `docker logs auto-at-ui-temporal-worker-1 | grep artifact.retention.failed`. Phase 6 dùng giá trị đó.

## Việc còn lại cho QA / phiên chính

- Rebuild `control-plane`, `temporal-worker`, `codex-bridge` (bridge đổi log), rồi QA theo mục "QA" của phase.
- Xác nhận với SSE thật: `duration_ms` là thời gian tới khi trả header (test hiện tại không có route stream).
- `redact` coi khoá chứa `token|secret|…` là nhạy cảm: các trường mới không khớp; `error_type` thì đã thấy xuất hiện trong dữ liệu thật (`codex.spool.read_failed`) và không bị che.

```
GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import giữa các module dự án (chỉ thêm import `infrastructure.observability.logging.log_event` vào `process.py` và `claude_process.py`, cả hai đã thuộc graph codex-bridge cùng với logging.py; cạnh `process.py -> logging.py` vốn đã có, `claude_process.py -> logging.py` cũng đã có)
- file mới đã đưa vào graph: không có
- lưu ý: `apps/control-plane/main.py` vẫn chưa thuộc graph nào (hgraph brief cảnh báo); phase doc nói không cần thêm — chưa có graph tự nhiên chứa nó, đề xuất khi cần thì lập graph "control-plane-api"
- hgraph check (không --changed): exit=0, "hgraph check — 10 graph, 745 file source / ✔ Không có vấn đề."
```
