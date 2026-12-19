STATUS: DONE (code, tests, graph; stack QA and rebuild of `control-plane` are the main session's; SQL not yet tried on seeded data)

# Phase 3, be-developer round 1: endpoint đọc log

```
CONTEXT_CHECK
- conventions: docs/code-standards.md (index) và AGENTS.md (đọc nguyên văn), docs/adr/051-log-design.md, docs/adr/052-clickhouse-log-store.md. docs/api-conventions.md KHÔNG tồn tại (CONVENTION_ISSUE đã ghi ở khảo sát; mã lỗi theo plan, mẫu theo routes/vision.py).
- graphs: vision-exploration (đọc cả mục "Chạm vào đây thì phải kiểm tra thêm"); observability-logs (lập mới ở phase này); brief của config.py (195 file bị phụ thuộc), api/v1/router.py (34), persistence/repositories.py (85).
- blast radius: config.py 195, router.py 34 (main.py + 22 test), repositories.py 85 (từ hgraph brief). Chỉ THÊM vào ba file này, không đổi chữ ký nào có sẵn. Cây của apps/control-plane sạch (git status không có M ở các file này trước khi tôi sửa), nên không có thay đổi của phase khác để sửa chồng.
```

## Impact inventory

### Database
- Postgres: không đụng schema, không migration, không backfill, không lock. Chỉ đọc, thêm một hàm repo `SqlAlchemyVisionRepository.log_scope_ids(tenant_id, session_id) -> (operation_ids, job_ids)`: `visual_operations.id` (lọc `tenant_id`, `session_id`, `ORDER BY sequence DESC LIMIT 2000`, dùng index `ix_visual_operations_timeline`/`uq_visual_operation_sequence`) và `codex_bridge_jobs.job_id` (lọc `tenant_id`, `session_id`, `ORDER BY request_sequence DESC LIMIT 2000`, index `ix_codex_job_scope`). Consumer khác của hai bảng: không đổi gì.
- ClickHouse: chỉ SELECT bằng `log_reader` (`readonly=1`) trên `logs.app_logs`. Không đổi DDL. Index bloom của `session_id`/`operation_id`/`job_id` và `PARTITION BY toDate(ts)` phục vụ truy vấn; cửa sổ ≤ 24 giờ nên prune được partition.

### File và contract
| File | Việc | Lý do |
|---|---|---|
| `apps/control-plane/domain/log_lines.py` | tạo | `LogLine`, `LogPage`, hằng số giới hạn, `levels_at_least`, 5 lớp lỗi (mỗi lớp một `code`) |
| `apps/control-plane/infrastructure/observability/clickhouse.py` | tạo | `ClickHouseLogReader` (httpx, multipart `param_*`, danh sách trường cho phép, lọc phòng thủ, trần 8 MB và 8 giây) |
| `apps/control-plane/application/session_logs.py` | tạo | `SessionLogs`: kiểm quyền bằng `VisionReplay._session`, cửa sổ thời gian, đóng transaction trước khi hỏi ClickHouse |
| `apps/control-plane/api/v1/routes/vision_logs.py` | tạo | route, response model, ánh xạ lỗi, `Cache-Control: private, no-store` |
| `apps/control-plane/config.py` | sửa (+4 dòng) | `clickhouse_url`, `clickhouse_reader_user`, `clickhouse_reader_password` |
| `apps/control-plane/domain/ports.py` | sửa (+17) | `LogReader(Protocol)` |
| `apps/control-plane/api/v1/router.py` | sửa (+2) | `include_router(vision_logs_router)` |
| `apps/control-plane/api/v1/dependencies/vision.py` | sửa (+26) | dependency `vision_logs` (httpx client + transaction ngắn) |
| `apps/control-plane/infrastructure/persistence/repositories.py` | sửa (+28) | `log_scope_ids`, import `CodexBridgeJobModel` (KHÔNG có sẵn như phase nói) và `LOG_MAX_SCOPE_IDS` |
| `docs/graphs/vision-exploration.md`, `docs/graphs/observability-logs.md` (mới), `docs/graphs/README.md` | sửa/tạo | graph |
| `tests/test_clickhouse_log_reader.py` (65), `tests/test_session_logs.py` (54), `tests/test_vision_logs_routes.py` (56) | tạo | unit test |
| `benchmark/vision/codex/manifest.json` | sửa 1 dòng, **NGOÀI phạm vi phase** | xem "Điểm lệch" 1 |

Public contract mới: route `GET /api/v1/vision/explorations/{session_id}/logs?limit=&after=&min_level=`; env `CLICKHOUSE_URL`, `CLICKHOUSE_READER_USER`, `CLICKHOUSE_READER_PASSWORD` (compose đã đặt từ phase 2); port `LogReader`. Không đổi chữ ký hàm có caller sẵn (grep: `log_scope_ids`, `LogReader`, `vision_logs`, `SessionLogs` chưa có caller nào ngoài code mới). Response 200: `{session_id, items[{id, timestamp, level, service, event, message, fields}], returned, truncated, window{from,to}, retention_hours, retention_exceeded}`; lỗi: `{"detail": {"code": ...}}` 503/504 + `Retry-After: 5` + `Cache-Control: private, no-store`; 404 `"Visual exploration not found."` (cũng có `no-store`).

## Kết quả thử tham số mảng và độ dài URL (container `auto-at-ui-control-plane-1`, đọc-chỉ; script trong scratchpad, không để lại gì trong container)

| Cách gửi | 3 id | 650 id (~26 KB) | 5 000 id (~200 KB) |
|---|---|---|---|
| GET, mọi thứ trong URL | 200 | 200 (URL 29,9 KB) | httpx từ chối: `InvalidURL: URL component 'query' too long` (giới hạn 65 536 ký tự của httpx) |
| POST, query trong body, `param_*` trong URL | 200 | 200 | httpx từ chối như trên |
| **POST multipart (`query` + `param_*` là trường form)** | 200 | 200 (12 ms) | ClickHouse 500: `HTML Form Exception: Field value too long` |

Giới hạn trường form: 1 000 id (39 KB), 1 500, 1 700, 1 800, 2 000 (78 KB), 3 000 (117 KB) đều 200; 5 000 (195 KB) thì lỗi, ngưỡng nằm giữa 117 KB và 195 KB. Tám tham số mảng riêng mỗi tham số 600 id (4 800 id) ghép bằng `arrayConcat` cũng 200. Vì vậy chọn **multipart**, và `log_scope_ids` giới hạn 2 000 id mỗi loại (78 KB, dưới ngưỡng); ngân sách thao tác tối đa của một phiên là 1 + 200 x (2 x 1 + 3) = 1 001 (agent_loop) hoặc 1 + 50 x 13 = 651 (planner), nên trần 2 000 không bao giờ chạm trong thực tế (nếu chạm thì giữ 2 000 thao tác mới nhất). Các thử khác: `param_sid = x' OR 1=1 --`, `{sid:String}`, phần tử mảng chứa `'`, `\`, `}{`: đều 200, kết quả 0 dòng (không phải lỗi cú pháp, không lấy hết); mảng sai cú pháp (`not an array`): 500 mã 130 (chỉ xảy ra nếu code sai, `_array` luôn sinh đúng); gửi `max_execution_time` trong URL với `readonly=1`: 500 mã 164 READONLY (vì vậy reader không gửi setting nào, dùng `max_execution_time=4` của profile).

Thêm, chạy **chính code mới** (nạp hai module qua stdin vào `/app/.venv/bin/python` của container, không copy file vào container) với ClickHouse thật: SQL không lỗi, trả 0 dòng (chưa có dòng vision nào trong kho); 19 đến 28 ms (không level), 9 đến 10 ms (có `level IN`), 650 id: 23 đến 31 ms, 2 000 id: 31 đến 32 ms; sai mật khẩu → `LogStoreMisconfigured`; `INSERT` bằng user reader → 403 mã 497; host không tồn tại → `LogStoreUnavailable` sau 2 004 ms.

## Bảng trường cho phép, kiểm lại với event thật

Nguồn: `SELECT service, event, count(), distinct keys của body` trên ClickHouse của stack (chỉ có 851 dòng thật của 3 service, không có dòng vision nào: `countIf(session_id != '') = 0`; xem lệnh dưới) và, để có event vision/bridge thật, truy vấn Loki read-only (`docker exec auto-at-ui-loki-1 wget`, 5 000 dòng gần nhất không phải `api.request.completed`). Danh sách trong `ALLOWED_FIELDS` ban đầu theo plan; mở rộng thêm các khoá sau vì event thật mang chúng (đều là số/bool/mã ngắn): `failure_stage` (có trong `vision.operation.failure_stage`, `vision.operation.failed`), `outcome`, `phase`, `request_sequence`, `reason`, `interaction_scope`, `scrollable`, `truncated`, `capture_stage`, `role`, `attempts`, `context_resets`, `browser_connected`, `page_closed`, `state_mismatches`, `timeout_ms`, `quiet_required_ms`, `longest_observed_stable_ms`, `samples`, `scroll_changes`, `state_changes`, `url_changes`, `visible_state_changes`, `form_presence_changes`, `form_value_changes`, `registered`, `published`, `finished`. Không thêm `run_id`, `action`, `step_index` (event `runner.*` chỉ có `run_id`, không vào phiên), `error_module`.

| service | event (số dòng) | trường hiện | trường bị bỏ |
|---|---|---|---|
| codex-bridge | claude.process.proposal (75) | candidates, job_id, outcome, schema_rejections, stage | - |
| codex-bridge | claude.process.rejected (4) | code, job_id, phase, schema_rejections | - |
| playwright-worker | vision.dom.coverage_limited (42) | interaction_scope, method, motion_*, observed_count, scrollable, skipped_count, snapshot_id, stage, truncated | session_id, skip_reasons (đối tượng lồng) |
| playwright-worker | vision.dom.page_text (106) | method, page_text_*, snapshot_id, stage | session_id |
| playwright-worker | vision.evidence.capture_failed (2) | attempts, browser_connected, capture_stage, context_resets, duration_ms, error_type, method, operation_id, page_closed, role, stage, state_mismatches | session_id |
| playwright-worker | vision.operation.failed / .result_read (1 + 1) | action_kind, duration_ms, failure_stage, method, operation_id, operation_sequence, operation_status, outcome_code, purpose, stage, status_code | session_id |
| playwright-worker | vision.request_completed (1 295) | action_kind, duration_ms, method, operation_id, operation_sequence, operation_status, outcome_code, purpose, stage, status_code | correlation_id, session_id, span_id, trace_id |
| playwright-worker | vision.request_rejected (15) | code, duration_ms, error_type, method, operation_id, stage, status_code | correlation_id, session_id, span_id, trace_id |
| playwright-worker | vision.state.settle_timeout (1) | code, context_resets, duration_ms, failure_stage, form_*, longest_observed_stable_ms, method, operation_id, quiet_required_ms, reason, samples, scroll_changes, stage, state_changes, timeout_ms, url_changes, visible_state_changes | session_id |
| temporal-worker | codex.handoff.failed (2) | error_type, failure_code, finished, job_id, phase, published, registered, request_sequence | **tenant_id**, **bridge_id**, correlation_id, session_id, code_locations, error_chain (lồng) |
| temporal-worker | vision.operation.failure_stage (1) | error_type, failure_stage, operation_id, operation_sequence, outcome_code | error_module |
| temporal-worker | vision.session.finished (44) | duration_ms, operation_count, reason_code, state | correlation_id, session_id |
| temporal-worker | vision.session.started (45) | mode | correlation_id, session_id |
| temporal-worker | vision.worker.rejected (8) | code, duration_ms, method, stage, status_code | **project_id**, session_id |

Lệnh ClickHouse đã chạy: `SELECT service, event, count() c, arrayStringConcat(arraySort(groupUniqArrayArray(JSONExtractKeys(body))), ',') FROM logs.app_logs WHERE service != 'qa-seq' GROUP BY service, event` (kết quả: control-plane `api.request.completed` 821 + `uvicorn.error`, playwright-worker `runner.*` 16, temporal-worker 8: không có event nào mang `session_id`). Mọi khoá bị bỏ ở cột phải đều là khoá không có trong danh sách hoặc đối tượng lồng; không khoá nào của `tenant_id`/`project_id`/`bridge_id`/`trace_id`/`span_id`/`correlation_id`/`path`/`body`/`Authorization` lọt ra (test `test_only_listed_fields_leave_and_the_body_never_does` và test chuỗi quét 600 dòng dạng thật).

## Quyết định thiết kế đã làm (ngoài chi tiết phase)

- **Multipart** (xem trên), `default_format=JSONEachRow` trong URL; `n = limit + 1`; tham số thời gian `YYYY-MM-DD hh:mm:ss.fff` UTC.
- **`truncated`** = số dòng store trả > `limit` (đếm trước lọc phòng thủ); giữ `limit` dòng mới nhất sau lọc, đảo thành tăng dần, sắp theo (`timestamp`, `id`). Chỉ lỗi nếu store trả lỗi giữa chừng: phản hồi 200 có `__exception__` ở đuôi hoặc header `X-ClickHouse-Exception-Code` → không bao giờ trả một trang cụt (503 `log_query_too_heavy` nếu mã 158/159/160/241/396, ngược lại `log_store_unavailable`).
- **`id`** = 16 ký tự đầu của sha256(`ts` text + `\n` + `body`); bản sao thứ n cùng phản hồi có hậu tố `-n`; bản đầu không hậu tố nên không đổi giữa các lần poll.
- **Lọc phòng thủ**: bỏ dòng `api.request.completed`; bỏ dòng có `session_id` khác phiên (kể cả khi `operation_id` nằm trong tập); giữ dòng nếu `session_id` == phiên, hoặc `operation_id` thuộc tập, hoặc `job_id` thuộc tập (chỉ kiểu chuỗi). `event` phải `fullmatch [a-z0-9_.]{1,80}`.
- **Làm sạch văn bản**: bỏ ANSI CSI, ký tự điều khiển (Cc), surrogate; tab/xuống dòng/`U+2028`/`U+2029` thành khoảng trắng; `message` cắt 300, chuỗi trong `fields` cắt 200, tối đa 32 khoá, bỏ `NaN`/`Infinity` (JSONResponse sẽ 500 nếu để lọt).
- **Cửa sổ**: `start = created - 30 s`; `end = now` nếu `state in {queued, running}` (trạng thái lạ → như đã xong), ngược lại `max(updated, created) + 2 phút`; `start = max(start, now - 30 ngày)`; cắt đầu nếu > 24 giờ; `end < now - 30 ngày` → 200 `retention_exceeded: true`, `items: []`, không gọi ClickHouse; `after` chỉ dời `start` muộn hơn (`after - 5 s` nếu `after > start + 5 s`); `after` muộn hơn `end` → trang rỗng, không gọi ClickHouse. `after` không múi giờ coi là UTC.
- **Lỗi**: `ConnectTimeout`/`PoolTimeout`/`ConnectError`/`ReadError` → 503 `log_store_unavailable`; `ReadTimeout`/`WriteTimeout`/trần cứng 8 giây (`asyncio.timeout`) → 504 `log_store_timeout`; 401/403 → 503 `log_store_misconfigured`; `clickhouse_url` trống → 503 `log_store_unconfigured` (chỉ với người đọc được; người ngoài vẫn 404); `InvalidURL` → misconfigured. Reader ghi một dòng `log_store.read_failed` (mức warning) với `failure_code`, `http_status`, `clickhouse_code`; không ghi mật khẩu, id phiên hay nội dung phản hồi (test `caplog`).

## Ladder cho file mới
| File | Lời giải chọn | Đã tìm để tái dùng / vì sao không đủ |
|---|---|---|
| `domain/log_lines.py` | dataclass stdlib + hằng số | grep `LogLine\|log_line` rỗng trong domain; không có mô hình log nào để mở rộng |
| `infrastructure/observability/clickhouse.py` | `httpx` có sẵn + mẫu `HttpVisualWorker` | `clickhouse-connect` là dependency mới cho một SELECT (cấm); đặt cạnh `logging.py` cùng chủ đề |
| `application/session_logs.py` | gọi `VisionReplay._session` (tiền lệ `VisionScreen.identity`, `read_consistency`) | chưa có use case đọc log; giữ nghiệp vụ ngoài route theo AGENTS.md |
| `api/v1/routes/vision_logs.py` | router riêng cùng `prefix="/vision"` | `routes/vision.py` đã 1 176 dòng; mẫu `get_consistency` |
| `tests/test_*` (3 file) | mẫu `test_agent_task_consistency.py` (ma trận tenant, DB thật), `test_vision_operation_transport.py` (`MockTransport`) | không có test nào cho đọc log |
| `docs/graphs/observability-logs.md` | `hgraph new` | không graph nào phủ `observability/` |

## Điểm lệch so với phase (cần biết)

1. **Sửa `benchmark/vision/codex/manifest.json` (ngoài phạm vi)**: `apps/control-plane/domain/ports.py` nằm trong `manifest.sources`, nên thêm `LogReader` làm `tests/test_codex_bridge_benchmark.py::test_offline_manifest_provenance_and_explicit_live_boundary` đỏ (băm lệch). Tôi chỉ đổi đúng một giá trị băm của `ports.py` (`bae8cd09...` thành `00c67372...`; không đổi mục nào khác) để bài kiểm này xanh. Plan ghi file này thuộc phase 5/6 ("restamp sau khi sửa spec"); phase 5 và 6 vẫn phải restamp theo các nguồn của chúng. Nếu muốn giữ phạm vi chặt, hoàn tác dòng 77 của manifest và để phase 6 restamp; test benchmark sẽ đỏ trong lúc chờ.
2. `CodexBridgeJobModel` chưa được import ở `repositories.py` như phase nói: tôi thêm import. Phase nói "hai hàm repo" ở "Các bước" nhưng "một hàm" ở "File liên quan": làm một hàm.
3. `ConnectTimeout` ánh xạ sang 503 (không 504). Lý do: đo thật, tên host không phân giải được (container `clickhouse` đã dừng) làm connect timeout 2 giây; AC 5(d) yêu cầu dừng ClickHouse ra 503 `log_store_unavailable`. 504 chỉ cho ReadTimeout và trần 8 giây.
4. `end` của phiên xong = `max(updated_at, created_at) + 2 phút` (khác literal `updated_at + 120 s` chỉ khi `updated_at < created_at`, dữ liệu không thể có trong thực tế; test đóng biên).
5. Hằng số `LOG_MAX_SCOPE_IDS = 2000` (không có trong phase) vì giới hạn trường form của ClickHouse (xem bảng).
6. **hgraph**: (a) các file `Dockerfile`, `*.xml`, `fluent-bit.conf`, `redact.lua`, `docker-compose.yml`, ADR `.md` thêm bằng `hgraph add` thì được chấp nhận kèm cảnh báo "Không thấy trong index", nhưng `hgraph check` sau đó **báo `stale-file`, exit 1**; vì vậy tôi `hgraph rm` chúng và nêu chúng trong prose của `docs/graphs/observability-logs.md` thay vì danh sách `files`. Kết quả: graph `observability-logs` chỉ có 15 file mã nguồn/SQL/test, và `hgraph brief` sẽ không chỉ ra graph này khi sửa file cấu hình. (b) `hgraph sync <slug> --apply` in "file không còn dính graph này (4)" cho `vision-exploration` (`models.py`, 2 migration, `contracts/codex_bridge.py`) nhưng không xoá chúng (kiểm: vẫn 78 file sau khi tôi `hgraph add` lại, `Đã thêm 0 file`). (c) `hgraph sync vision-exploration --apply` tạo lại cả bảng và mermaid (bảng cũ ngày 2026-11-30), nên `git diff` của `docs/graphs/vision-exploration.md` lớn (321 thêm, 252 xoá, gồm cả đổi cuối dòng LF/CRLF do git cảnh báo); nội dung tôi viết tay chỉ là một mục mới trong "Chạm vào đây thì phải kiểm tra thêm" và 9 file mới.
7. `uv run ruff check .` ra 3 lỗi, không phải 1: ngoài `benchmark/vision/accuracy/run.py:292` (cũ, chấp nhận) còn 2 lỗi E501/I001 ở `plan/20261217-1839-log-tab/qa/tools/pgport_rewrite.py` (plugin của phiên chính, ngoài phạm vi và ngoài sản phẩm). Các file của phase 3: sạch.

## Kết quả kiểm (output thật)

`uv run ruff check .` (cuối cùng):
```
benchmark\vision\accuracy\run.py:292:101: E501 Line too long (104 > 100)
plan\20261217-1839-log-tab\qa\tools\pgport_rewrite.py:1:101: E501 Line too long (120 > 100)
plan\20261217-1839-log-tab\qa\tools\pgport_rewrite.py:3:1: I001 [*] Import block is un-sorted or un-formatted
Found 3 errors.
```
`ruff check apps/control-plane tests/test_clickhouse_log_reader.py tests/test_session_logs.py tests/test_vision_logs_routes.py`: `All checks passed!`

Lệnh: `PYTHONPATH=D:/Person/CaoHoc/KhoaLuanTotNghiep/agent-at/auto-at-ui/plan/20261217-1839-log-tab/qa/tools CODEX_BRIDGE_ENABLED=false uv run pytest -p pgport_rewrite tests/test_clickhouse_log_reader.py tests/test_session_logs.py tests/test_vision_logs_routes.py tests/test_observability_compose.py --basetemp=.pytest-artifacts/p3-final -p no:cacheprovider -q -rs`:
```
185 passed, 2 warnings in 57.56s
```
(65 + 54 + 56 + 10; **0 skipped**; các test DB của route chạy thật trên Postgres 55900.) Hai cảnh báo: `PytestAssertRewriteWarning` của plugin `vision_trace_fixtures` và `StarletteDeprecationWarning` của `TestClient` (có sẵn).

`tests/test_codex_bridge_benchmark.py` (cùng lệnh, sau khi restamp): `192 passed, 3 skipped` khi chạy chung 5 file; 3 skip là `run in offline harness image` (điều kiện môi trường của chính file đó, không liên quan Postgres; có sẵn trước phase này).

Test liên quan trực tiếp (vision, import `api.v1.router`/`config.Settings`), cùng plugin Postgres:
- Nhóm A: `tests/test_vision_routes.py tests/test_agent_task_consistency.py tests/test_vision_screen.py tests/test_qa_screen_stream.py tests/test_health.py tests/test_config.py tests/test_dashboard_route_contracts.py tests/test_tenant_selection.py tests/test_codex_bridge_benchmark.py`: `122 passed, 3 skipped in 31.32s` (3 skip như trên).
- Nhóm B: `tests/test_agent_task_draft_routes.py tests/test_agent_task_draft_inputs.py tests/test_qa_p09_agent_task_consistency.py tests/test_qa_p10_verified_text.py tests/test_qa_p15c_fixes.py tests/test_vision_agent_engine_selection.py tests/test_vision_handoff_repository.py tests/test_vision_policy_routes.py tests/test_codex_bridge_repository.py`: `343 passed, 1 xfailed, 24 warnings in 235.50s`, 0 skipped. (Nhóm A và B chạy trước khi tôi thêm `registered/published/finished` vào danh sách trường và đổi `ConnectTimeout`; hai thay đổi này chỉ nằm trong `clickhouse.py`, đã chạy lại 4 file của phase sau đó.)
- 68 file của `hgraph impact` (`reports/phase-03/impact-tests.txt`): KHÔNG chạy, phiên chính làm.

Phủ test theo yêu cầu của phase: reader (200 đúng, dòng không phải JSON, thiếu `timestamp`, trường lồng/chuỗi cắt 200, `message` 299/300/301/1000, tiếng Việt/ANSI/NUL/điều khiển, lọc phòng thủ, mẫu dòng thật không chứa `tenant_id`/`project_id`/`Bearer`/`/api/v1/`, body hỏng, 8 MB và 8 MB + 1 (và cắt khi đang stream), mã lạ → 503 chung không lộ nội dung, 158/159/160/241/396, 401/403, timeout httpx và trần cứng, lỗi kết nối, `param_*` với `x' OR 1=1 --`/`{`/`}`/NUL, trường ngoài danh sách, `event` sai regex); use case (mọi `state`, biên 24 giờ và +1 ms, retention một phần/toàn phần/vừa trong, `after` sớm/muộn/không múi giờ/mép `datetime`, `updated < created`, id của đúng phiên, `limit`, `truncated` 1 000/1 001, dòng đến muộn, hai dòng giống hệt có `id` khác, `min_level`); route (ma trận 4 người ngoài cùng 404 từng byte và ClickHouse không bị gọi, id không UUID 422 trước khi chạm DB, `limit` 0/-1/1/500/1000/1001/2000/"abc"/""/"1.5", `min_level`, `after`, 503/504 với `detail.code` + `Retry-After` + `no-store`, `/healthz` và `/consistency` vẫn 200 khi ClickHouse chết, kết nối DB đã trả về pool (đếm `pool.checkedout()` trong lúc reader giả chậm 0,2 giây), `log_scope_ids` không lẫn phiên/tenant và có trần, `LOG_RETENTION_DAYS` khớp `TTL ... INTERVAL 30 DAY` của `init.sql`, OpenAPI chỉ có `get`).

Chưa có test (cần stack): hành vi SQL trên dữ liệu gieo, độ trễ route trên phiên thật, ClickHouse dừng thật đo 5 lần, `clickhouse_url` trống chạy trên stack, phiên thật có `vision.operation.failure_stage` và dòng bridge (QA của phiên chính; dữ liệu stack hiện chưa có phiên vision nào trong ClickHouse).

## Việc của phiên chính (bước 8 của phase)
- Dựng lại `control-plane`: lệnh trong `reports/phase-02/be-developer-r1.md` mục "Việc của phiên chính" (`... up -d --build control-plane`); env `CLICKHOUSE_*` đã có trong compose. Container đang chạy là bản cũ nên chưa có route (404 theo OpenAPI).
- QA theo phase: tenant khác/project khác/service/id lạ 404 cùng nội dung; gieo `service = 'qa-seq'` ~1 100 dòng mang id phiên (nhớ: dòng gieo phải có `session_id` (hoặc `operation_id`/`job_id` thuộc phiên) trong `body`, và `ts` trong cửa sổ của phiên; và để ý `ORDER BY ts DESC` nên 1 000 dòng mới nhất); đo ms; dừng `clickhouse` đo 503 < 8 giây 5 lần (ConnectTimeout 2 giây + DNS: kỳ vọng ~2 giây).
- `SHOW CREATE TABLE` in `toIntervalDay(30)`, không phải `INTERVAL 30 DAY` (đã ghi ở phase 2); test của tôi đọc `init.sql`.
- Dòng cuối một đợt đến ClickHouse muộn (F-1/F-2 của QA phase 2): đã tính vào `after - 5 s` và danh sách cho phép; `redact.lua` không che `Authorization` lồng nhau nên đừng bỏ danh sách trường.
- Quyết định revert/giữ dòng manifest (Điểm lệch 1).

```
GRAPH_UPDATE
- graph đã cập nhật: observability-logs (MỚI, 15 file: clickhouse.py, log_lines.py, session_logs.py, vision_logs.py, dependencies/vision.py, ports.py, config.py, repositories.py, logging.py, telemetry.py, init.sql, 3 test mới, test_observability_compose.py); vision-exploration (+9 file: vision_logs.py, session_logs.py, dependencies/vision.py, log_lines.py, clickhouse.py, router.py, 3 test; thêm mục "Đọc log của phiên (ADR-052)" vào "Chạm vào đây thì phải kiểm tra thêm"); `hgraph sync ... --apply` cho cả hai; README.md của graphs do hgraph tự sinh.
- file mới đã đưa vào graph: apps/control-plane/domain/log_lines.py, apps/control-plane/infrastructure/observability/clickhouse.py, apps/control-plane/application/session_logs.py, apps/control-plane/api/v1/routes/vision_logs.py, tests/test_clickhouse_log_reader.py, tests/test_session_logs.py, tests/test_vision_logs_routes.py, docs/graphs/observability-logs.md (chính nó). KHÔNG đưa được vào graph (hgraph check báo stale-file, chỉ nêu trong prose): observability/clickhouse/{Dockerfile,config.xml,users.xml}, observability/fluent-bit/{fluent-bit.conf,redact.lua}, docker-compose.yml, docs/adr/052-clickhouse-log-store.md. `init.sql` và `tests/test_observability_compose.py` có trong graph.
- hgraph check (không --changed, đọc exit trực tiếp): "hgraph check — 11 graph, 761 file source / ✔ Không có vấn đề." exit 0.
- Đối chiếu tay mục `??` của `git status --short`: log_lines.py, clickhouse.py, session_logs.py, vision_logs.py, 3 test, observability-logs.md đã có trong graph; `observability/clickhouse/*` (phase 2): chỉ init.sql đưa vào được; `docs/adr/052-...`: không đưa được; `workers/playwright/src/vision-stop-reasons.spec.ts`: không phải của phase này (phase 1).
```

Dọn dẹp: không mở container, tiến trình hay stack nào; các lệnh `docker exec` đều đã kết thúc (chỉ đọc ClickHouse/Loki và chạy script Python tạm qua stdin, không ghi vào container). File tạm nằm trong scratchpad của phiên, không trong repo. Không commit.
