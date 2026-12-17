---
phase: 1
title: "Log stdout của control-plane, temporal-worker, bridge"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: []
---

## Mục tiêu

Log stdout của ba service Python chỉ còn dòng có ích: một dòng mỗi request có đủ trường chẩn đoán, không còn dòng healthcheck và dòng INFO của thư viện HTTP, mọi dòng lỗi có loại lỗi.

Số đo nền (9 giờ): control-plane 8 820 dòng, trong đó 5 892 là `/healthz` (2 dòng mỗi lần), 244 là `httpx`; temporal-worker 726 dòng, 590 là `httpx`.

## Database Impact

Không đụng.

## File liên quan

Sửa:
- `apps/control-plane/infrastructure/observability/logging.py` — `configure_logging` (dòng 96-113). 117 file phụ thuộc (hgraph impact); **không đổi chữ ký** `configure_logging`, `log_event`, `redact`, `JsonFormatter`.
- `apps/control-plane/main.py` — middleware `correlation_trace` (dòng 56-80).
- `apps/control-plane/infrastructure/workflows/temporal_worker.py` — ba chỗ ghi lỗi (`workflow.outbox.publish_failed` ~dòng 134, `artifact.retention.failed` ~161, `vision.debug_evidence.expiry_failed` ~190) và nhánh `artifact.retention.completed` (~152). **File đang có thay đổi chưa commit: sửa chồng lên, không hoàn tác.**
- `apps/control-plane/infrastructure/codex_bridge/claude_process.py` (~dòng 326, 337, 344; **đang sửa dở**) và `apps/control-plane/infrastructure/codex_bridge/process.py` (~237, 243).
- `apps/control-plane/infrastructure/workflows/temporal.py` — `artifact.promotion_failed` (~dòng 88-95), thêm `error_type`.
- `apps/control-plane/application/checklist_analysis_events.py` — `logger.exception` (~dòng 85), chuyển sang `log_event` có `error_type`.
- `tests/test_telemetry.py`, `tests/test_health.py` — thêm test.
- `tests/test_codex_bridge_process.py` — dòng 98 đang tách JSON ra khỏi message của bridge (`getMessage().split(": ", 1)[1]`); sửa khẳng định sang trường của bản ghi, giữ nguyên các khẳng định không lộ nội dung model (106-108).

Không tạo file mới. Không đụng `docker-compose*.yml` (thuộc phase 3).

## Luồng dữ liệu của phase này

Request → middleware `correlation_trace` (đo `time.perf_counter()` quanh `call_next`) → `log_event` → `JsonFormatter` → stdout. Ghi đồng bộ; mỗi request còn một lần format thay vì hai.

## Convention áp dụng

`AGENTS.md`:
- "Code organization rules": `main.py` không chứa nghiệp vụ (middleware log đã ở đó, chỉ thêm trường); chỉ `config.py` đọc biến môi trường (không thêm biến mới ở phase này); thay đổi hành vi kèm test.
- "Required checks", điểm 6: giữ `correlation_id` trên mọi dòng.

## Graph liên quan

- Đọc trước: `docs/graphs/codex-bridge.md`, `docs/graphs/vision-exploration.md` (hai graph chứa `logging.py`). `main.py` chưa thuộc graph nào.
- Không thêm hay xoá file, không đổi import giữa các module → không cần `hgraph add`. Sau khi xong chạy `hgraph check` trong `auto-at-ui/` và đọc exit code trực tiếp, không qua pipe. Không dùng cờ `--changed`.

## Các bước thực hiện

0. **Mốc test (phiên chính làm trước khi giao developer):** chạy `uv run ruff check .`, `uv run pytest`, test của `workers/playwright` và `apps/dashboard` trên cây làm việc hiện tại; lưu danh sách test hỏng (nếu có) vào `reports/phase-01/test-baseline.md`. pytest trên host cần Postgres của stack đang chạy và `--basetemp` trỏ vào thư mục ghi được.
1. `logging.py`, trong `configure_logging`, sau khi gắn handler:
   - đặt `logging.getLogger(name).setLevel(logging.WARNING)` cho `httpx` và `httpcore`;
   - với `uvicorn.access`: xoá handler và đặt `propagate = False` (thay cho `propagate = True` hiện nay). uvicorn cấu hình logger của nó trước khi import `main:app`, nên thay đổi này có hiệu lực.
   - Không đụng `temporalio`: `temporalio.workflow` là logger của `workflow.logger.info` trong `infrastructure/workflows/definitions.py:33`, tức dòng của dự án.
2. `main.py`, middleware:
   - lấy `started = time.perf_counter()` trước `call_next`; sau đó tính `duration_ms` (số nguyên);
   - `method = request.method`; `path = request.url.path` (không có query string);
   - `route` = mẫu đường dẫn đầy đủ. **Không dùng `request.scope["route"].path`**: với FastAPI đang cài (0.139.2) giá trị đó thiếu tiền tố `include_router` (`/runs/{run_id}` thay vì `/api/v1/runs/{run_id}`). Dựng `route` từ `path` bằng cách thay giá trị của từng phần tử trong `request.path_params` bằng `{tên}`. Khi `request.scope.get("route")` là `None` (404) thì `route = "unmatched"`;
   - không ghi `api.request.completed` khi `path == "/healthz"` và `status_code < 400`;
   - `api.request.failed`: thêm `method`, `route`, `path`, `duration_ms`, `error_type=type(error).__name__`. Không ghi message của exception.
   - Với endpoint streaming (SSE, luồng màn hình), `duration_ms` là thời gian tới khi trả header; không cố đo cả luồng.
3. `error_type=type(error).__name__` cho mọi dòng mức error do dự án phát mà chưa có:
   - `temporal_worker.py`: `workflow.outbox.publish_failed`, `artifact.retention.failed`, `vision.debug_evidence.expiry_failed` (đổi `except Exception:` thành `except Exception as error:`);
   - `infrastructure/workflows/temporal.py:88-95`: `artifact.promotion_failed`;
   - `application/checklist_analysis_events.py:85`: thay `logger.exception(...)` bằng `log_event(..., logging.ERROR, …, error_type=…)` với tên event theo mẫu của file đó.
   - Trước khi kết thúc, grep `logging.ERROR` và `logger.exception` / `logger.error` trong `apps/control-plane` để chắc không sót; dòng dự phòng `logging.serialization_failed` trong `logging.py` nằm ngoài yêu cầu này.
4. `temporal_worker.py`: ghi `artifact.retention.completed` ở **mọi** vòng, kể cả khi `deleted_count == 0 and failed_count == 0` (mỗi giờ một dòng, làm dấu hiệu job còn sống).
5. Bridge (`claude_process.py`, `process.py`): những chỗ đang ghi `logger.info("… %s", json.dumps(payload))` chuyển sang `log_event(logger, level, "<tên event>", "<message cố định>", **fields)` để các giá trị thành trường JSON cấp một. Giữ nguyên tập dữ liệu đang ghi; không thêm nội dung prompt hay câu trả lời của model. Xem các event bridge đã có trước khi đặt tên mới.
6. Chạy `uv run ruff check .` và `uv run pytest`; so với mốc ở bước 0.

## Unit test phải viết

- `configure_logging` đặt `httpx`, `httpcore` ở WARNING và `uvicorn.access` không còn propagate. Dùng một fixture lưu và khôi phục trạng thái các logger cùng cờ "đã cấu hình" của root, vì hàm chỉ chạy một lần mỗi tiến trình.
- Middleware: request tới một route có tham số id nằm trong router lồng tiền tố → một bản ghi `api.request.completed` có `route` đúng bằng mẫu đầy đủ (ví dụ `/api/v1/runs/{run_id}`), `path` là đường dẫn thật, `method`, `status_code`, `duration_ms` là số nguyên ≥ 0.
- Middleware: `GET /healthz` trả 200 → không có bản ghi; `/healthz` trả ≥ 400 (giả lập) → có bản ghi.
- Middleware: route ném exception → bản ghi `api.request.failed` có `error_type` là tên lớp; message exception không xuất hiện trong bản ghi.
- Request không khớp route nào (404) → `route == "unmatched"`, `path` là đường dẫn đã gọi.
- Vòng retention: khi `ExpireArtifacts.execute` ném lỗi, bản ghi `artifact.retention.failed` có `error_type`; khi kết quả 0/0 vẫn có bản ghi `artifact.retention.completed`.
- `artifact.promotion_failed` và dòng lỗi của `checklist_analysis_events` có `error_type`.
- Bridge: bản ghi của proposal có các giá trị là trường riêng, message không chứa chuỗi JSON (`tests/test_codex_bridge_process.py`).

## Tiêu chí xong (checklist)

- [ ] Không còn `uvicorn.access` trong stdout khi `json_logging_enabled` bật.
- [ ] `api.request.completed` có `method`, `route` (mẫu đầy đủ, có tiền tố `/api/v1`), `path`, `duration_ms`, `status_code`, `correlation_id`.
- [ ] `/healthz` thành công không ghi dòng nào.
- [ ] `httpx`, `httpcore` không ghi ở INFO.
- [ ] Mọi dòng mức error do dự án phát ở control-plane và temporal-worker có `error_type` (trừ `logging.serialization_failed`).
- [ ] `artifact.retention.completed` ghi mỗi vòng.
- [ ] Log bridge không còn JSON lồng trong message.
- [ ] Chữ ký `configure_logging`, `log_event`, `redact` không đổi.
- [ ] `uv run ruff check .` và `uv run pytest` qua.
- [ ] `reports/phase-01/test-baseline.md` tồn tại; không có test hỏng mới so với mốc.

QA (bắt buộc, nhẹ), sau khi phiên chính rebuild `control-plane` và `temporal-worker`:
- Gọi 10 request: một route có tham số id, một request 404, một luồng SSE (`/api/v1/activities/stream`, ngắt sau vài giây), một request bị từ chối quyền, còn lại là GET thường. Với mỗi request: đúng một dòng `api.request.completed` trong `docker logs auto-at-ui-control-plane-1`, đủ trường, `route` có tiền tố `/api/v1`.
- Không có dòng `uvicorn.access`; chờ 2 phút không thấy dòng nào cho `/healthz`.
- `docker logs auto-at-ui-temporal-worker-1` sau một phiên vision ngắn: không có `"event":"httpx"`; dòng `artifact.retention.failed` (job vẫn đang lỗi, phase 6 mới sửa) có `error_type` — chép giá trị đó vào báo cáo cho phase 6.
- Phép đo 60 phút của tiêu chí 1 để phase 7 làm; ở đây đếm 10 phút không ai gọi API: không quá 1 dòng info.

## Rủi ro & tín hiệu nhận biết hỏng

- `request.scope["route"]` và `request.path_params` chỉ có sau khi router khớp; với 404 sẽ thiếu → phải có nhánh `"unmatched"`. Tín hiệu hỏng: `KeyError` / `AttributeError` trong middleware, mọi request trả 500.
- Thay giá trị tham số bằng `{tên}` có thể thay nhầm nếu giá trị trùng một đoạn khác của đường dẫn (ví dụ tham số có giá trị `runs`). Thay theo từng đoạn giữa hai dấu `/`, không thay chuỗi con.
- `redact` coi khoá chứa `token|secret|password|…` là nhạy cảm: tên trường mới (`method`, `route`, `duration_ms`, `error_type`) không khớp mẫu đó; đừng đặt tên trường mới chứa các từ ấy.
- Test khác có thể đang bắt `uvicorn.access` hoặc đếm số bản ghi log: grep `caplog` trong `tests/` trước khi sửa.
- Tắt dòng `httpx` INFO làm mất dấu vết từng cuộc gọi tới playwright-worker ở temporal-worker; dấu vết đó vẫn có ở phía worker (`vision.request_completed` có `duration_ms`).
