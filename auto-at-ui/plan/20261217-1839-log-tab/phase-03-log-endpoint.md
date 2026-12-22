---
phase: 3
title: "Endpoint đọc log"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [2]
---

## Mục tiêu

`GET /api/v1/vision/explorations/{session_id}/logs` trả dòng log của đúng phiên cho đúng tenant, đọc từ ClickHouse, có giới hạn thời gian và số dòng, chỉ trả trường trong danh sách cho phép.

## Database Impact

- Postgres: không đổi schema. Đọc `visual_exploration_sessions` (kiểm quyền, `created_at`, `updated_at`, `state`; `SqlAlchemyVisionRepository.get`, `repositories.py:1459`), `visual_operations` (`models.py:360`) và `codex_bridge_jobs` (`models.py:198`, tối đa 20 job mỗi phiên) để lấy `operation_id`, `job_id` của phiên. **Một** hàm repo đọc mới `log_scope_ids(tenant_id, session_id) -> (operation_ids, job_ids)` trên `SqlAlchemyVisionRepository` (`repositories.py:1453`; hai model cùng DB, import sẵn ở file đó), nên không sửa `infrastructure/persistence/codex_bridge_repository.py` và không dựng repository thứ hai ở dependency (`SqlAlchemyCodexBridgeJobRepository` ở `codex_bridge_repository.py:24` chỉ có `add/get/transition/pending/interrupt_pending`).
- ClickHouse: chỉ SELECT bằng user `log_reader` trên `logs.app_logs`.

## File liên quan

Tạo:
- `apps/control-plane/domain/log_lines.py` — `LogLine` (dataclass bất biến), hằng số `LOG_MAX_LINES = 1000`, `LOG_DEFAULT_LINES = 500`, `LOG_RETENTION_DAYS = 30`, `LOG_QUERY_TIMEOUT_SECONDS = 5`, và các lỗi `LogStoreUnavailable`, `LogStoreTimeout`, `LogQueryTooHeavy`, `LogStoreMisconfigured`, `LogStoreUnconfigured` (mỗi mã 503/504 một lớp). Ladder: không có model log nào trong domain (grep `LogLine|log_line` rỗng); dataclass stdlib. Các hằng số này không phải env: tránh thêm biến công khai và tránh hai nguồn sự thật cho 30 ngày; test đọc `init.sql` và khẳng định `TTL ... 30 DAY` bằng `LOG_RETENTION_DAYS`.
- `apps/control-plane/infrastructure/observability/clickhouse.py` — `ClickHouseLogReader(client, base_url, user, password)`: `httpx.AsyncClient`, header `X-ClickHouse-User`/`X-ClickHouse-Key`, truy vấn tham số hoá `param_xxx` với `{name:Type}`, `default_format=JSONEachRow`, parse `body`, lọc trường theo danh sách cho phép (giá trị chỉ số/chuỗi/bool/null; chuỗi trong `fields` cắt 200 ký tự), cắt `message` 300 ký tự, bỏ dòng không phải JSON object, **lọc phòng thủ bằng Python** (bỏ dòng `event == 'api.request.completed'` và dòng không thuộc phiên: `session_id` khác và `operation_id`/`job_id` ngoài tập đã cấp), giới hạn đọc phản hồi 8 MB (vượt: `LogQueryTooHeavy`), ánh xạ lỗi, bọc `asyncio.timeout` để ép cứng mục tiêu 8 giây. Ladder: tái dùng `httpx` (`pyproject.toml:13`) và mẫu `HttpVisualWorker` (`infrastructure/vision_worker.py:69`); `clickhouse-connect` thêm dependency cho một SELECT.
- `apps/control-plane/application/session_logs.py` — `SessionLogs`: gọi `VisionReplay._session(...)` để kiểm quyền (như `VisionScreen.identity`, `application/vision_screen.py:20`, và `read_consistency`, `application/agent_task_consistency.py:70`), tính khoảng thời gian, gọi reader, trả kết quả có `truncated`, `retention_exceeded`. Ladder: giữ nghiệp vụ ra khỏi route theo `AGENTS.md`.
- `apps/control-plane/api/v1/routes/vision_logs.py` — route + response model; 404, 422, 503, 504; `Cache-Control: private, no-store`. Ladder: `routes/vision.py` đã 1 176 dòng; mẫu `get_consistency` (`routes/vision.py:934`).
- `tests/test_clickhouse_log_reader.py`, `tests/test_session_logs.py`, `tests/test_vision_logs_routes.py`.

Sửa:
- `apps/control-plane/config.py` — chỉ ba field: `clickhouse_url: str | None = None`, `clickhouse_reader_user: str = "log_reader"`, `clickhouse_reader_password: str | None = None` (mẫu `playwright_worker_url` `:168`, `rustfs_*` `:139`). Thời gian chờ, số dòng tối đa, số ngày giữ là hằng số ở `domain/log_lines.py`. File này kéo 195 file phụ thuộc: chỉ thêm field, không đổi cái có sẵn. Cây bẩn: đọc `git diff`.
- `apps/control-plane/domain/ports.py` — `LogReader(Protocol)` (mẫu `VisualWorkerTransport` `:248`).
- `apps/control-plane/api/v1/router.py` — +1 `include_router` (cây bẩn).
- `apps/control-plane/api/v1/dependencies/vision.py` — dependency mở client ClickHouse; dùng transaction Postgres **ngắn** để kiểm quyền và gọi `log_scope_ids` rồi đóng **trước** khi gọi ClickHouse (mẫu `vision_screen_stream`, `:87-108`; không dùng `vision_screen` `:72` vì giữ session suốt request).
- `apps/control-plane/infrastructure/persistence/repositories.py` (cây bẩn) — hàm `log_scope_ids` ở trên.
- `docs/graphs/vision-exploration.md` — `hgraph add` route, use case, dependency; cập nhật mục "Log và timeline (ADR-051)".

Graph mới: `observability-logs` (xem dưới).

Không đụng: `main.py`, `redact.lua`, `fluent-bit.conf`, dashboard.

## Luồng dữ liệu của phase này

Dashboard (phase 5) → Next rewrite `/api/*` → route → `SessionLogs`: (1) Postgres kiểm quyền và lấy cửa sổ thời gian, `operation_id`, `job_id`; đóng transaction; (2) `ClickHouseLogReader` gọi HTTP 8123; (3) chuẩn hoá và lọc trường; (4) JSON. Không ghi DB, không migration. Đồng bộ trong một request.

Câu truy vấn:
```
SELECT ts, service, level, event, message, body
FROM logs.app_logs
WHERE ts >= {a:DateTime64(3,'UTC')} AND ts <= {b:DateTime64(3,'UTC')}
  AND event != 'api.request.completed'
  AND level IN {levels:Array(String)}              -- chỉ khi có min_level
  AND (session_id = {sid:String}
       OR operation_id IN {ops:Array(String)}
       OR job_id IN {jobs:Array(String)})
ORDER BY ts DESC LIMIT {n:UInt32}                  -- n = limit + 1; đảo thành tăng dần trước khi trả
```
Tham số mảng qua HTTP **chưa thử** và một phiên có thể có vài trăm `operation_id`: thử POST với query trong body (và multipart form cho `param_ops` nếu URL dài); nếu không được thì chia nhỏ hoặc dùng cách khác, ghi vào báo cáo.

Khoảng thời gian: `start = created_at − 30 s`; `end = now` nếu `state` là `queued`/`running`, ngược lại `updated_at + 120 s`; `start ≥ now − LOG_RETENTION_DAYS`; nếu `end − start > 24 h` thì cắt ở phía đầu (`start = end − 24 h`, giữ phần mới nhất; phiên `running` bị bỏ quên không làm truy vấn phình). Phiên có `end` quá hạn giữ: trả 200 `{"items": [], "retention_exceeded": true}`. `after` (ISO) của client chỉ thu hẹp: `start = max(after − 5 s, window_start)` — **bao gồm cộng nhìn lại 5 giây** vì dòng đến ClickHouse chậm 0,6 đến 3 giây nên có thể có `ts` cũ hơn dòng đã lấy; client khử trùng theo `id`. Tham số thời gian gửi dạng `YYYY-MM-DD hh:mm:ss.fff` (không phải ISO có `T`/`Z`; kiểu `DateTime64(3,'UTC')`). `limit` ngoài `[1, LOG_MAX_LINES]`: 422 (FastAPI `Query(ge=1, le=...)`). Chọn các dòng mới nhất (DESC rồi đảo); `truncated` khi có hơn `limit` dòng; khi dùng `after` mà vẫn có hơn `limit` dòng thì `truncated: true` và client hiểu là có khoảng giữa bị cắt. `id` = băm của `ts` (mili giây) + `body` + hậu tố thứ tự nếu hai dòng giống hệt nhau trong cùng phản hồi (cột `ts` là `DateTime64(3)`, không có nano giây).

Danh sách trường cho phép (điểm xuất phát, kiểm lại với các event thật phát ra): `stage`, `method`, `status_code`, `duration_ms`, `operation_id`, `operation_sequence`, `operation_status`, `outcome_code`, `purpose`, `action_kind`, `code`, `error_type`, `state`, `reason_code`, `operation_count`, `mode`, `snapshot_id`, `page_text_*`, `motion_*`, `skipped_count`, `observed_count`, `candidates`, `schema_rejections`, `job_id`, `call_sequence`, `failure_code`, `status`. Bỏ `tenant_id`, `project_id`, `bridge_id`, `trace_id`, `span_id`, `correlation_id`, `file_name`, `path`, `session_id`, `body`, và mọi khoá không có trong danh sách. `event` chỉ nhận `^[a-z0-9_.]{1,80}$`.

Response 200: `{session_id, items[{id, timestamp, level, service (bỏ tiền tố auto-at-), event, message, fields}], returned, truncated, window{from,to}, retention_hours, retention_exceeded}`, sắp tăng theo `timestamp` rồi `id`. Tham số: `limit` (mặc định 500, tối đa 1 000), `after`, `min_level` (`debug|info|warn|error`; `warn` gồm `warning`; `min_level` ngoài tập này: 422).

Ánh xạ lỗi (đề xuất, không có `api-conventions.md` để theo): 404 phiên không thấy/không quyền (cùng thông báo, `VisionReplayNotFoundError`); 422 tham số sai; lỗi kết nối hoặc HTTP 5xx của ClickHouse không phải mã giới hạn → 503 `log_store_unavailable` + `Retry-After: 5`; timeout httpx → 504 `log_store_timeout`; mã ClickHouse 158/159/160/241/396 → 503 `log_query_too_heavy` (và `log_event`: là lỗi cửa sổ hoặc trần); 403 → 503 `log_store_misconfigured` (không lộ mã; route không bao giờ trả 403); `clickhouse_url` chưa đặt → 503 `log_store_unconfigured`; phản hồi quá 8 MB → 503 `log_query_too_heavy`. Mã nằm ở `detail.code`. Không dùng 500 (middleware `main.py:98-110` đếm lỗi và ghi `api.request.failed`). Đặt `max_execution_time` của reader (4 s) thấp hơn timeout httpx (5 s).

## Convention áp dụng

- `AGENTS.md` mục "Code organization rules": `main.py` không có logic; `config.py` nơi duy nhất đọc env; `api/` chỉ HTTP, gọi use case; `application/` điều phối, phụ thuộc port; `infrastructure/` cài adapter; `domain/` thuần; test kèm thay đổi hành vi (route test + unit test).
- `AGENTS.md` mục "Required checks before helping": đọc ADR liên quan (ADR-051, ADR-052 bản đề xuất), `git status --short`, `uv run ruff check .`, `uv run pytest`.
- `docs/api-conventions.md` không tồn tại (`CONVENTION_ISSUE` đã ghi ở khảo sát): bám mẫu `routes/vision.py`; mã lỗi ở trên do plan đề xuất, user đã duyệt phạm vi.
- Tenant isolation: kiểm quyền Postgres rồi truy vấn theo id đã xác thực; không dùng `correlation_id` làm khoá (client đặt được qua `X-Correlation-Id`).

## Graph liên quan

- Đọc trước: `docs/graphs/vision-exploration.md` (mục "Chạm vào đây thì phải kiểm tra thêm"), `hgraph brief` của từng file sửa; blast radius `config.py` = 195 file, `router.py` = 16 file nền.
- Sau: `hgraph add vision-exploration <file mới>`; lập graph mới `observability-logs` (`hgraph new`, xem `hgraph --help`) phủ `observability/fluent-bit`, `observability/clickhouse`, `infrastructure/observability/*`; `hgraph sync vision-exploration --apply`; `hgraph check` và đọc exit code trực tiếp.

## Các bước thực hiện

1. Đọc mẫu: `VisionReplay._session`, `VisionScreen`, `routes/vision.py:934`, `dependencies/vision.py:63-100`, `tests/test_vision_screen.py:49`, `tests/test_agent_task_consistency.py:150`, `tests/test_vision_operation_transport.py`.
2. `config.py`, `domain/log_lines.py`, `domain/ports.py`.
3. Hai hàm repo (operation ids, job ids theo phiên).
4. Adapter ClickHouse.
5. Use case, route, dependency, router.
6. Test (xem dưới). Chạy ruff, pytest liên quan.
7. Graph.
8. (Phiên chính) Dựng lại `control-plane`; QA. Cổng cuối của hgraph: `hgraph check` (exit 0) và đối chiếu tay `git status --short` mục `??` với graph, không dùng `--changed` (cây bẩn).

## Unit test phải viết

- `test_clickhouse_log_reader.py` (`httpx.MockTransport`): 200 đúng; 200 với dòng không phải JSON (bỏ); `body` thiếu `timestamp`; `fields` lồng nhau (bỏ) và chuỗi cắt 200; `message` đúng 300 và 301 ký tự; Unicode tiếng Việt, ký tự điều khiển, ANSI, NUL trong `message`; **lọc phòng thủ** (dòng `api.request.completed` và dòng của phiên khác trong phản hồi giả bị bỏ); `message` và chuỗi quét không chứa `tenant_id`, `project_id`, `Bearer`, `/api/v1/` (mẫu dòng thật chép từ `reports/survey/`); body hỏng; phản hồi đúng 8 MB và 8 MB + 1; mã ngoại lệ ClickHouse không biết → 503 chung không lộ nội dung; lỗi 500 với `X-ClickHouse-Exception-Code` 158, 160, 241, 396 → `LogQueryTooHeavy`; 403 → misconfigured; timeout; lỗi kết nối; tham số đi qua `param_*` và query không chứa id ghép chuỗi (đưa `x' OR 1=1 --`, `{`, `}` vào `after`, `min_level`: query gửi đi không đổi, chỉ `param_*` đổi); trường ngoài danh sách bị bỏ, `body` không trả; `event` không khớp regex bị bỏ.
- `test_session_logs.py` (đồng hồ tiêm được: `SessionLogs` nhận `now`): cửa sổ cho mọi giá trị `state` của phiên (queued, running, completed, failed, cancelled, stopped, giá trị lạ: đang chạy dùng `now`, còn lại `updated_at + 120 s`); biên đúng 24 giờ và 24 giờ + 1 ms (cắt đầu, giữ phần mới); retention một phần (start < now − 30 ngày < end) và hoàn toàn (`retention_exceeded`); `after` sớm hơn `start`, muộn hơn `end`, không có múi giờ, sai định dạng (422); phiên `updated_at < created_at`; `operation_id`/`job_id` của phiên được truyền, của phiên khác thì không; `limit` 0, −1, 1, 1 000, 1 001, 2 000, chuỗi (422); `truncated` đúng 1 000 dòng false, 1 001 dòng true; đúng là các dòng mới nhất; `min_level`; dòng đến muộn (có `ts` nhỏ hơn dòng đã lấy) vẫn nằm trong phản hồi với `after`; hai dòng cùng mili giây và cùng nội dung có `id` khác nhau.
- `test_vision_logs_routes.py`: ma trận tenant theo mẫu `test_agent_task_consistency.py:150-260` (đúng tenant 200; tenant khác, project khác, service principal, id lạ: cùng 404; id không UUID: 422); `Cache-Control: private, no-store`; 503/504 với `detail.code` và `Retry-After`; không có `api.request.completed` trong kết quả (điều kiện truy vấn).
- Thêm test: kết nối DB đã trả về pool trước khi gọi ClickHouse (reader giả chậm, đếm kết nối checked-out); ClickHouse không bị gọi khi 404; body 404 của bốn trường hợp giống nhau từng byte; `LOG_RETENTION_DAYS` khớp `TTL ... DAY` trong `observability/clickhouse/init.sql`.
- Lệnh: `uv run ruff check .`; `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_clickhouse_log_reader.py tests/test_session_logs.py tests/test_vision_logs_routes.py tests/test_observability_compose.py --basetemp=.pytest-artifacts/<mới> -p no:cacheprovider` (test dùng DB cần Postgres fixture, xem plan.md; **kiểm số test `skipped = 0`**, fixture tự bỏ qua khi thiếu DB nên một lần chạy toàn skip báo xanh giả).

## Tiêu chí xong (checklist)

- [ ] Route trả dòng đúng phiên; ma trận tenant đạt trên DB thật và trên stack.
- [ ] Không `api.request.completed`; không `tenant_id`, `project_id`, `trace_id`, `path`, `body` trong phản hồi.
- [ ] Có dòng của bridge (`job_id`) và `vision.operation.failure_stage` (`operation_id`) trong kết quả của một phiên thật có chúng.
- [ ] Giới hạn: cửa sổ từ DB; 1 000 dòng tối đa; timeout; `truncated`; `retention_exceeded`.
- [ ] 503/504 đúng mã và `Retry-After`; route khác của control-plane không bị ảnh hưởng khi ClickHouse dừng.
- [ ] Tham số mảng và độ dài URL đã thử trên phiên có nhiều `operation_id`; kết quả ghi vào báo cáo.
- [ ] ruff, pytest liên quan sạch (skipped = 0); `hgraph check` exit 0; graph `observability-logs` đã lập (nếu hgraph phủ được file cấu hình; kết quả thử ở phase 2).

QA (bắt buộc), trên stack local do phiên chính dựng:
- Một phiên thật (hoặc phiên fixture task-ui) hoàn tất: gọi route bằng đúng tenant, thấy các dòng `vision.session.started/finished` và dòng của playwright-worker; so số dòng với truy vấn SQL trực tiếp bằng `clickhouse-client` (đếm theo `service`, `event`).
- Tenant khác và project khác: 404 cùng thông báo; id lạ 404; service principal 404; số `skipped` của pytest bằng 0.
- Dừng `clickhouse` (phiên chính làm): route trả 503 `log_store_unavailable` trong dưới 8 giây; `GET /healthz` và route khác vẫn 200; bật lại thì route hoạt động.
- `clickhouse_url` bỏ trống (chạy với cấu hình thử): 503 `log_store_unconfigured`.
- **SQL thật trên dữ liệu gieo** (test bằng `MockTransport` chỉ kiểm chuỗi truy vấn, không kiểm hành vi của SQL): phiên chính gieo vào `logs.app_logs` bằng user `log_writer` khoảng 1 100 dòng thử `service = 'qa-seq'` mang đúng id của một phiên QA thật (và vài dòng của phiên khác, một dòng `api.request.completed` có id trong `path`, dòng trùng `ts`, dòng `ts` ngoài cửa sổ). Dòng thử ở lại 30 ngày (user chỉ có INSERT), nhận diện được bằng `service`. Gọi route: `truncated: true`, 1 000 dòng mới nhất, không có dòng `api.request.completed`, không có dòng của phiên khác.
- Đo thời gian trả lời (ms) với phiên thật.

## Rủi ro & tín hiệu nhận biết hỏng

- Truy vấn nặng làm treo control-plane. Chặn bằng cửa sổ từ DB, `LIMIT`, `max_execution_time` 4 s, timeout client 5 s. Tín hiệu: latency route tăng, `log_query_too_heavy` xuất hiện trong log.
- Dòng của tenant khác lọt vào. Tín hiệu: test ma trận đỏ; kết quả chứa dòng có id phiên khác. Dòng `api.request.completed` có id trong `path` bị loại bằng điều kiện `event`; hai event ghi `tenant_id` của chính tenant (`codex.spool.read_failed`, `codex.handoff.failed`) bị danh sách cho phép loại trường.
- `correlation_id` bị dùng làm khoá (client đặt được): không dùng.
- Tham số mảng qua HTTP không chạy hoặc URL quá dài với phiên nhiều operation: dùng POST; nếu vẫn không được, dừng và ghi `NEEDS_USER_INPUT` thay vì ghép chuỗi vào SQL.
- Giữ DB session trong lúc chờ ClickHouse làm cạn pool: dependency phải đóng transaction trước; test với reader chậm giả (`MockTransport` có độ trễ).
- Mất dòng 4xx của control-plane trong tab: chấp nhận (đã duyệt).
- Log chưa tới ClickHouse (độ trễ khoảng 0,6 đến 3 giây): tab có thể trống vài giây đầu phiên; không phải lỗi.
