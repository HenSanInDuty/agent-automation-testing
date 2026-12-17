STATUS: DONE (khảo sát chỉ đọc; không sửa code; có mục "Cần đo thêm" cho phiên chính)

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md` (chỉ là mục lục trỏ về AGENTS.md). `docs/api-conventions.md` KHÔNG tồn tại trong repo. Đọc thêm `docs/adr/006-proposed-retention-and-deletion.md`.
- graphs: brief báo "không graph nào phủ" cho `telemetry.py`; `hgraph which` cho thấy `logging.py` thuộc codex-bridge / vision-agent-loop / vision-exploration, `domain/activity.py` thuộc vision-exploration, `workers/playwright/src/observability.ts` thuộc playwright-vision-worker, `apps/control-plane/main.py` chưa thuộc graph nào. Chưa đọc nguyên văn 4 file graph .md (dùng `hgraph impact`).
- blast radius (hgraph impact depth 2): `logging.py` 117 file bị phụ thuộc / 2 phụ thuộc; `domain/activity.py` 73 / 0; `vision_unit_of_work.py` 42 / 10; `observability.ts` 66 / 0.

Ghi chú: khảo sát này không có phần Database/migration vì chưa sửa gì. Mục "Impact inventory" dưới đây là bản dự kiến cho từng đề xuất (mục 9).

---------------------------------------------------------------------------

## 1. Điểm phát log stdout

Cơ chế chung (control-plane, temporal-worker, bridge):
- `apps/control-plane/infrastructure/observability/logging.py:96-113` `configure_logging`: handler stdout JSON gắn vào root logger, `root.setLevel(settings.log_level)` (mặc định INFO, `config.py:18`). Không đặt mức riêng cho `httpx`, `httpcore`, `temporalio`, `botocore`, `uvicorn.access` -> mọi thư viện ghi INFO đều đi vào stdout. Không có `setLevel` nào trong `apps/` (grep).
- `logging.py:50-88` `JsonFormatter.format`: mỗi dòng gọi `redact()` đệ quy trên message, event và từng field; `current_trace_context()`; `json.dumps`. `log_event` (`logging.py:91-93`) redact fields thêm một lần nữa, rồi formatter redact lần hai (redact kép trên cùng dữ liệu). Chi phí CPU nhỏ vì field ít, nhưng là cho mỗi dòng.
- Hàm `configure_logging` được gọi ở `main.py:20`, `temporal_worker.py:214`, `codex_bridge_cli.py:96`.

| Nhóm | Event / logger | Mức | Tần suất | Trùng lặp? | Trường chẩn đoán |
|---|---|---|---|---|---|
| uvicorn access | `uvicorn.access` (lệnh chạy `docker-compose.yml:50-51` không có `--no-access-log`; `logging.py:108-111` chỉ xoá handler của uvicorn cho propagate lên root) | INFO | mỗi request | Có: trùng với `api.request.completed` | chỉ method/path/status trong message; KHÔNG có correlation_id (record uvicorn không qua `current_trace_context` vì chạy ngoài middleware) |
| API middleware | `api.request.completed` `main.py:66-72`; `api.request.failed` `main.py:74` | INFO / ERROR | mỗi request | có | `status_code`, correlation_id/trace_id (từ context). KHÔNG có path, method, `duration_ms`, run_id, tenant. Dòng lỗi `api.request.failed` không có tên exception / traceback (cố ý "without exception"), nên 500 không thể chẩn đoán từ log |
| httpx | logger `httpx` (thư viện) | INFO | mỗi HTTP đi ra: control-plane -> playwright-worker (vision), temporal-worker -> playwright-worker / bridge | không | chỉ URL + status; 81% log temporal-worker, 244 dòng control-plane |
| temporalio | `temporalio.workflow` (23 dòng) | INFO | mỗi workflow step | không | |
| Outbox | `workflow.outbox.published` `temporal_worker.py:126-132` | INFO | mỗi lần publish có >0 event (76 dòng / 9 h) | không | `published_count` |
| Outbox lỗi | `workflow.outbox.publish_failed` `temporal_worker.py:134-139` | ERROR | mỗi vòng 1 s nếu DB/Temporal lỗi | tiềm ẩn: lặp mỗi giây khi sự cố kéo dài, không backoff | không có lỗi gì; thiếu tên exception |
| Retention | `artifact.retention.completed` `temporal_worker.py:152-160`; `artifact.retention.failed` `temporal_worker.py:161-163`; `vision.debug_evidence.expiry_*` `:179-193` | INFO / ERROR | mỗi giờ (`config.py:177` 3600 s) | không | `deleted_count`, `failed_count`. `retention.failed` là exception ngoài cùng, **không ghi loại lỗi** -> không biết vì sao (xem mục 4) |
| Reporting / generation | `application.reporting_events` 23 dòng (`reporting_events.py:36` logger) | INFO | mỗi run hoàn tất | không | |
| Vision worker client | `vision.worker.rejected` `vision_worker.py:109`; `vision.worker.transport_failed` `:125` | WARNING | mỗi request bị từ chối | có thể trùng với `vision.request_rejected` phía playwright-worker (cùng một sự kiện nhìn từ hai phía) | |
| Vision operation | `vision.operation.failure_stage` `vision_operations.py:~205` | WARNING | chỉ khi lỗi | không | `failure_stage`, `error_type`, `operation_id`, `outcome_code` -> TỐT |
| Bridge | `claude_process.py:326,337,344`, `process.py:237,243` (`"Claude proposal: %s" json.dumps(...)`); `doctor.py:251`; `spool.py:169`; `codex_batch.py:151` | INFO / WARNING | mỗi job bridge | có: JSON nằm trong chuỗi message (`json.dumps` bên trong message -> JSON lồng trong JSON, Loki không parse được field) | job_id, stage, outcome |
| playwright-worker generic | `logEvent` `workers/playwright/src/observability.ts:32-37` -> `console.log` | info/warn/error | xem dưới | | |
| playwright `runner.*` | `server.ts:44,54,62,70,80,86`; `execute.ts:489,510,516,540,571` | info/warn | mỗi run ~ 8 dòng + 2 dòng / bước (`runner.step.completed`) | **trùng**: mọi sự kiện `runner.*` cũng được ghi vào `RunnerEventSink` (runner-log artifact `execute.ts:126`) | `run_id`, `correlation_id`, `step_index`, `action`; `runner.execution.completed` có `status` nhưng không có `duration_ms` |
| playwright vision HTTP | `vision.request_completed` / `vision.request_rejected` / `vision.operation.failed` / `vision.operation.result_read` `vision-http.ts:42-46` | info/warn/error | mỗi request tới worker (87 + 85 / 9 h) | không | `method`, `stage`, `session_id`, `operation_id`, `status_code`, `duration_ms`, `code`, `error_type`, correlation + trace. Đây là dòng log giá trị nhất, **được dashboard Grafana dùng** |
| playwright vision DOM | `vision.dom.page_text` `vision-dom.ts:491`; `vision.dom.coverage_limited` `:495`; `vision.dom.motion_regrounded` `:487` | info / warn | mỗi quan sát DOM của agent-loop (9 + 9 / 9 h) | không | số đếm; `coverage_limited` giúp chẩn đoán |
| playwright vision khác | `vision-operations.ts:298,330,407,573,598,1161,1186` (`clock.*`, `target.preflight`, `evidence.sample`, `sample_reuse`, `download.destinations`, `checkpoint.mismatch`) | info/warn | mỗi thao tác (một số) | `evidence.sample` + `sample_reuse` là 2 dòng cho 1 quyết định | có số đo (`settle_ms`, `capture_ms`, `verify_ms` ở `:577`) |

Điểm cần nhớ: `vision.request_rejected` = 85 so với `vision.request_completed` = 87 (gần một nửa request bị >=400). Nguyên nhân nằm trong field `code`/`status_code` của Loki chứ không phải code; xem "Cần đo thêm" Q5.

## 2. Đường ghi `activity_events`, `audit_events`, `outbox_events`

`activity_events` (model `models.py:633-661`; repo ghi `repositories.py:780-808`; factory `domain/activity.py:213-247` và `create_vision_progress` `:248-323`):
- Ghi bởi 4 loại nơi gọi:
  1. Run thường: `application/runs.py:128,143,257,323,384`, `triage_events.py:86`, `generation_events.py:241`, `reporting_events.py:192` -> chạy trong session/transaction của bước đó (ghi cùng commit). Trung bình 2 dòng / run (tối đa 11) -> rẻ.
  2. Worker callback `api/v1/routes/worker_progress.py:34-80`: POST từ playwright-worker (`report?.(...)` trong `execute.ts:~493-535`), mỗi bước: `browser.launched`, `browser.todo.N` running + passed, `evidence.collection` running + passed. Mỗi POST = 1 request HTTP + `create_session_factory(settings)` mới (engine mới) + GetRun + INSERT + COMMIT.
  3. Vision legacy `vision_events.py:505-514` (`_progress`) -> cùng session xử lý event, commit gộp.
  4. Vision v4 `vision_unit_of_work.py:94-96` (`progress`) **mỗi lần gọi = transaction riêng**: `_fence` (SELECT ... FOR UPDATE trên hàng session, `repositories.py:949-970`) + SELECT dedupe + INSERT + COMMIT. Gọi từ `vision_trace_events.py` (13 chỗ: 613, 625, 689, 755, 768, 775, 922, 972, 1078, 1111, 1170, 1268, 1420, 1427), `vision_agent_loop.py:598`, `vision_origins.py:31`, và hàng loạt `_progress` bên trong các UoW đã có transaction (`vision_unit_of_work.py:137,201-210,265,381,400`).
- `operation.prepared/executing/completed` (~5 300 dòng mỗi loại): do `_observe` `vision_unit_of_work.py:398-410` ghi **trong cùng transaction với `save_operation`**, nên không tạo thêm commit, chỉ thêm: fence SELECT FOR UPDATE + SELECT dedupe + INSERT + 4-5 index. Mỗi thao tác vision có 3 commit mang trạng thái: `commit_prepared` (`vision_operations.py:243`), `commit_operation(executing)` (`:268`), `commit_captured` (before, after) (`vision_unit_of_work.py:332-388`). Mỗi thao tác = 3 dòng operation.* + 1 `locator.verified` (nếu có) + restore (`state.restore_started` / `state.restored` mỗi nhánh) + `origin.observed` + `edge.proposed` + codex.* (4 dòng, `codex_bridge_repository.py:158`) + `agent.step`.
- `progress_key` = khoá chống trùng: `uq_activity_vision_progress` (session_id, progress_key) `models.py:649-651`, và `append` làm `SELECT ... WHERE session_id AND progress_key` trước khi insert (`repositories.py:781-790`); nếu có rồi thì **bỏ qua** (không ghi đè). Mục đích là idempotency khi lease bị retry. Hệ quả: 1 SELECT thêm cho mỗi INSERT vision (UNIQUE đã đảm bảo; có thể dùng `INSERT ... ON CONFLICT DO NOTHING` của Postgres để bỏ SELECT).
- Index trên bảng: `ix_activity_events_run_timeline`, `ix_activity_events_correlation_timeline`, `ix_activity_events_vision_session_timeline`, unique (session, progress_key), thêm `correlation_id` index=True (`models.py:663`) -> 5 index cho mỗi INSERT. `correlation_id` index đơn có thể thừa vì đã có `correlation_timeline` (tenant_id, correlation_id, occurred_at) nhưng cột đầu là tenant_id nên index đơn không bị phủ; chưa chứng minh được là không ai dùng.
- Dọn dẹp: không có job nào. FK `run_id ... ondelete CASCADE` (migration `b4c5d6e7f8a9`) nên xoá run mới xoá dòng; với phiên vision không có cascade tương đương. Không có retention job cho `activity_events`, `audit_events`, `outbox_events` (grep `delete`/`purge`/`retention` chỉ có artifacts, debug evidence, replay/operation frame).
- Whitelist: `_VISION_PROGRESS` (`domain/activity.py:23-160`) cố định ~40 stage; `validate_safe_metadata` + kiểm tra từng field (`:265-312`) mỗi lần tạo event.

`audit_events` (`models.py:623-630`; `repositories.py:759-776` `append` = add + `flush`):
- 31 chỗ tạo `AuditEvent(` trong `application/ infrastructure/ api/`.
- `vision.operation_frame_read`: ghi bởi `vision_results.py:334` (`read_frame`), gọi từ route **GET** `api/v1/routes/vision.py:1119-1138` (`/explorations/{session_id}/operation-frames/{frame_id}`), dùng `transactional_session` nên **COMMIT trong một request GET**. Mỗi lần dashboard hiển thị một ảnh = 1 audit INSERT + COMMIT. Cũng trong GET đó: `_load` (`vision_results.py:46-52`) nạp **toàn bộ snapshot phiên** (4 query: operations, frames, locators, pages) chỉ để tìm 1 frame, rồi RustFS GET + SHA-256 (`read_operation_frame`, có retry sleep 0.05-0.6 s `rustfs.py:15,158-175`).
- Người đọc audit: chỉ `api/v1/routes/operations.py:102-106` (đếm số dòng cho tổng quan). Không có route đọc nội dung audit; không có logic server nào đọc audit để ra quyết định (grep).

`outbox_events` (`models.py:673-674`, chỉ 1 index `ix_outbox_events_unpublished(published_at)`): `append` `repositories.py:503`; `list_unpublished` `:519`; `mark_published` `:541`. Vòng `publish_forever` `temporal_worker.py:77-141` chạy **mỗi 1 s** (`config.py:174` `temporal_outbox_poll_interval_seconds=1.0`): mở transaction, dựng 4 processor, **khởi tạo `RustFSArtifactStore(settings)` hai lần mỗi vòng** (`:103,:116` -> `boto3.client(...)` `rustfs.py:30-44`) rồi mới biết có event không. Không có job dọn `published_at IS NOT NULL` (2 150 dòng hiện có).

## 3. Ai đọc

| Route | File:line | Phân trang / giới hạn | Query | Index |
|---|---|---|---|---|
| `GET /api/v1/activities?run_id|correlation_id` | `api/v1/routes/activities.py:42-90` | **không limit, không phân trang**; `after` có nhưng dashboard dùng EventSource | `select ActivityEventModel where tenant_id [and run_id | correlation_id | session] [and occurred_at > after] order by occurred_at, id` (`repositories.py:810-849`) | run_timeline / correlation_timeline / vision_session_timeline: đủ. Nhánh correlation lại gọi `runs.get()` **từng event** (N+1, `activities.py:70-82`) |
| `GET /activities/stream` | `activities.py:93-122` | SSE: **mỗi 5 s mỗi người xem chạy lại toàn bộ `list_activities`** (bỏ qua `after`), rồi lọc `seen` trong RAM. Hàm đồng bộ gọi trong `async def` -> chặn event loop của uvicorn mỗi 5 s mỗi viewer | như trên | |
| `GET /vision/explorations/{id}/activities` + `/stream` | `api/v1/routes/vision.py:660-730` | tương tự: stream 5 s, tải lại toàn bộ (tối đa 971 dòng/phiên), `_session_activities` mở **engine mới** mỗi lần (`create_session_factory(settings)()` `vision.py:~668`) | | |
| `GET /vision/.../operation-frames/{id}` | `vision.py:1119` | mỗi ảnh một request | snapshot đầy đủ + RustFS + audit insert | |
| `POST /internal/worker-progress` | `worker_progress.py` | ghi, không đọc | | |

- `create_session_factory(settings)` = `sessionmaker(bind=create_engine(settings))` (`persistence/session.py:23-24`) và được gọi **mỗi request** trong 86 chỗ `grep` (route, SSE, worker_progress). Mỗi lần tạo 1 `Engine` mới (pool riêng, `pool_pre_ping=True`, kết nối TCP/psycopg mới tới Postgres, không `dispose`). Chỉ `temporal_worker.py` tạo một lần ngoài vòng lặp. Đây không phải "log" nhưng là chi phí đường nóng lớn nhất của mọi request API và mọi tick SSE.
- Stage được phía client dùng để quyết định hiển thị (không phải server): `vision-progress-timeline-model.ts` `isVisionModelPending` dùng `candidate.requested` + `codex.queued/started/image_requested/validating`; `latestVisionProgress` dùng `completed/unavailable/cancelled` và `codex.completed/failed`. Mọi stage còn lại chỉ để vẽ danh sách (`stages` map, cùng file).
- Server không đọc lại `activity_events` để ra quyết định: `SqlAlchemyActivityEventRepository.list` chỉ được gọi từ 2 route (activities.py, vision.py) (grep `.list(`). Báo cáo/triage/reporting chỉ **ghi** (`reporting_events.py:192`, `triage_events.py:86`).
- `scripts/watch_vision_session.py`, `tests/test_vision_progress.py`, `test_vision_origins.py`, `test_vision_routes.py`, `test_vision_live_persistence.py`, `test_vision_provider_integration.py`, `test_dashboard_route_contracts.py` có nhắc stage activity (xem mục 7).

## 4. Bằng chứng của worker

Run thường (`execute.ts`):
- Chế độ steps (`:470-576`): luôn `chromium.launch`; `recordVideo` bật nếu `video_on_failure || video_on_success(mặc định true)`; `context.tracing.start({screenshots:true, snapshots:true})` **luôn bật** và chạy suốt run; cuối run: `innerText`, `outerHTML`(<=20k), `accessibility.snapshot`, 6 file JSON/txt nhỏ, `page.screenshot({fullPage:true})` nếu policy (mặc định `screenshot_on_success ?? true`), `trace.zip` (`readFile` cả file vào RAM `:560`), video (`readFile` cả file `:566`), rồi `runner-log.jsonl` (<=64 KB, `observability.ts:6,43-47`) + `artifact-manifest.json`. Tất cả trong `finally`, **chặn việc trả kết quả run**, nhưng nằm trong run chứ không phải mỗi bước.
- Chế độ `playwright_test_source` (`executePlaywrightTestSource` `:353-440`): cấu hình sinh ra `trace: 'on'`, `video: 'on'`, `screenshot: 'on'` mặc định (`:392-394` khi policy không nói `*_on_success=false`), `--reporter=line,json`. Sau đó mọi file trong `test-results` được đọc và đặt tên **`playwright-${artifacts.length}`** (`:431`), content-type `application/octet-stream`. N là vị trí tuần tự trong danh sách artifact (0 = playwright-output, 1 = origin-policy, rồi file thứ tự do `filesBelow` trả) nên `playwright-4` rất có thể là `trace.zip` hoặc `video.webm` của test đơn; 183 file x 3.7 MB khớp với trace/video (xác nhận bằng Q3 dưới).
- Tải lên: `VerifiedLocalArtifactPort`/`RustFS` `runners.py:190-245`: đọc cả file, sha256, `put_verified` (`rustfs.py:46`) **đồng bộ** từng file, ghi bảng `artifacts` với `retention_until = now + retain_days`, rồi `unlink` file staging. Chạy trong activity Temporal; không chặn bước vision.
- Mặc định policy gây số lượng file: checklist dùng `trace_on_success=False, video_on_success=False, screenshot_on_success=False, retain_days=7` (`application/checklist_resolve.py:68`) -> đã tiết kiệm; các đường khác dùng mặc định "bật hết".

Vision (đường nóng, `vision-operations.ts` + `vision_operations.py`):
- Mỗi thao tác 2 ảnh PNG (before, after): `captureVisionScreen` (`vision-operations.ts:~612`) có bracket `inspectState` trước/sau và vòng lặp thử lại; ghi file `before.png`/`after.png` bằng `writeFile(flag:"wx")`, **đọc lại file và băm SHA-256 một lần nữa để verify** (`:636-637`), rồi mới trả về (đồng bộ, chặn). Sau đó control-plane: `worker.frame` HTTP lấy bytes (`vision_operations.py:~170`), kiểm chữ ký PNG, `uow.commit_captured` (`vision_unit_of_work.py:332-388`): `write_operation_frame` (PUT `IfNoneMatch="*"` + **GET đọc lại để xác minh**, `rustfs.py:134-156`, có thể `head_bucket` nếu store mới), `read_operation_frame` **lần nữa** (`vision_unit_of_work.py:358`), rồi mở transaction `add_frame` + `add_locator` + `save_operation` + `_observe` + `locator.*` progress, commit. Cuối cùng `_ack` (HTTP) để worker xoá staging.
  - Tức là mỗi ảnh được băm SHA-256 ~5-6 lần (worker x2, control-plane `commit_captured` check, `write_operation_frame` check, `read` lần 1, `read` lần 2) và được đọc lại từ RustFS 2 lần ngay sau khi PUT. Chủ đích: bất biến "bằng chứng đã được lưu bền vững rồi mới tiến" (comment `vision_unit_of_work.py:~352-356`), liên quan ADR vision trace v4 và `docs/vision-agent-operations.md`; tôi không đề xuất bỏ nó mà chỉ gộp 2 lần đọc lại thành 1.
  - Thêm: `read_snapshot` (`vision_operations.py:~237`, `vision_unit_of_work.py:525-529` REPEATABLE READ, 4 query) chạy **mỗi thao tác** và lớn dần theo số thao tác của phiên (O(n) mỗi lần -> O(n^2) cả phiên).
- ~8.4 GB RustFS không có trong `artifacts`: Phần lớn là **frame thao tác vision**: key `vision-operations/{sha256(tenant)}/{project}/{session}/{operation}/{role}` (`vision_operations.py:~188-193`), metadata nằm ở bảng `visual_operation_frames` (8 800 dòng, 7 MB), không ở `artifacts`. 8 800 ảnh x 2 = ~ (8.4 GB / 8 800) ~ 0.95 MB mỗi PNG: hợp lý cho ảnh viewport đầy đủ. Còn có `write_replay_frame` (`rustfs.py:92`, replay frame của phiên legacy), `checklist_source` (`rustfs.py:233`), và đối tượng mồ côi (xem dưới).
- Retention frame: **không có job**. ADR-006 ghi rõ "Vision replay frames: until an authorized deletion... no scheduled lifecycle expiry" (`docs/adr/006...:23`). Chỉ xoá qua route `vision.py:1143` / `vision_results.py:350-370` (cần quyền MANAGE_TENANT) và `vision_replay.py:57`. Vì vậy 8.4 GB sẽ chỉ tăng. Đổi chính sách này là quyết định retention của user (xem ASK_PM).
- Đối tượng mồ côi: comment `vision_unit_of_work.py:352` nói thẳng "A failed DB commit leaves a known, deterministic orphan key": khi `db_commit` lỗi sau PUT, object vẫn nằm đó và không có hàng nào trỏ tới nó. Không có job quét mồ côi. Không đo được lượng trong khảo sát này.
- Live stream (`vision-display.ts`, `watchScreen` `vision-operations.ts:473-535`): JPEG qua HTTP multipart, **chỉ qua RAM** (`cast.last`), không ghi đĩa / RustFS.
- `artifact.retention.failed` 9 lần / 9 giờ với chu kỳ 3 600 s (`config.py:177`) = **thất bại ở mọi vòng**, tức là thất bại xác định, không phải sự cố tạm. Chỉ có code, không tái hiện: exception ngoài cùng của `expire_artifacts_forever` (`temporal_worker.py:145-163`) bao gồm tạo `RustFSArtifactStore(settings)` (boto3), `list_expired` (`repositories.py:873-892`), `store.delete` từng artifact (lỗi trong `ExpireArtifacts` `application/artifact_retention.py:25-30` đã bị nuốt và đếm vào `failed_count`, nên KHÔNG làm nổ exception ngoài), và commit. Vì lỗi từng artifact không vào `retention.failed`, khả năng cao là lỗi ở bước DB hoặc dựng client. Log không ghi `type(exc)` nên không xác định được từ code; cần Q2 (đọc 1 dòng log đầy đủ / chạy SELECT). Hệ quả: nếu hàm này không bao giờ chạy qua, 1 396 artifact run `retention_until` đã quá hạn (nếu có) không được xoá -> khớp với 0.8 GB trong bảng `artifacts`.
- Debug evidence vision có job riêng (7 ngày, `vision_debug_retention.py`), mỗi mục ghi 2-3 `audit_events` (`:34-55`).

## 5. Chi phí trên đường nóng (xếp theo nghi ngờ tốn nhất)

Một bước vision (từ đề xuất đến bước sau) -- thứ tự nghi ngờ:
1. **Ảnh**: 2 PNG x (chụp + verify đĩa + HTTP fetch + PUT RustFS + 2 GET RustFS + SHA-256 x5) -- `vision-operations.ts:612-637`, `rustfs.py:134-175`, `vision_unit_of_work.py:332-388`. Có retry `sleep` đến 1.1 s tổng (`rustfs.py:15,170`) khi RustFS đọc-sau-ghi trả 0 byte (alpha.73); đồng bộ trong `with failure_stage(...)` trên luồng của event loop? -- `commit_captured` là hàm đồng bộ gọi từ `async _capture` (`vision_operations.py:~197`), nghĩa là boto3 blocking I/O + sleep chạy **trực tiếp trong event loop** nếu không bọc `to_thread` (chưa xác nhận chỗ gọi; cần kiểm trước khi kết luận).
2. **3 commit vận hành + N commit progress**: mỗi `uow.progress` là transaction riêng với `SELECT ... FOR UPDATE` trên hàng session (`repositories.py:949-960`); progress phụ (origin, restore, edge, agent.step, codex.*) = tới 5-8 transaction thêm mỗi thao tác. Mỗi transaction = round-trip BEGIN/SELECT/SELECT/INSERT/COMMIT.
3. `read_snapshot` REPEATABLE READ 4 query mỗi thao tác, lớn dần.
4. `origins.capture()` (`vision_agent_loop.py:331,503,509`, `vision_trace_events.py:327,748,1545`): 1 HTTP (<=2 s) mỗi lần + 1 transaction mỗi origin mới.
5. Activity + redact: `validate_safe_metadata`, kiểm tra whitelist, `uuid4`, 5 index trên INSERT: mỗi dòng tốn ít (micro-giây tới ms), nhưng nhân với 63 dòng / phiên.
6. Log JSON: `redact` đệ quy x2 + `json.dumps` mỗi dòng (`logging.py:58-87`): thấp so với các mục trên.

Một request API thường:
1. `create_session_factory(settings)` tạo **Engine mới + kết nối Postgres mới** mỗi request (`session.py:23-24`, 86 chỗ gọi): nghi ngờ cao nhất, độc lập với log.
2. 2 dòng log mỗi request (uvicorn.access + api.request.completed): format + redact + stdout + docker json-file + fluent-bit.
3. GET frame: snapshot đầy đủ + RustFS GET + SHA-256 + audit INSERT/COMMIT.
4. SSE: mỗi 5 s/viewer chạy lại toàn bộ danh sách trong event loop.
5. Với run thường, mỗi POST worker-progress = engine mới + GetRun + INSERT + COMMIT (~5 POST / run).

Trường thời lượng đã có sẵn để định lượng (không cần chạy run mới):
- DB `visual_operations`: cần kiểm tra cột `duration_ms`/`started_at`/`ended_at` (`domain` `VisualOperation`: `ended_at` thấy ở `vision_operations.py:~148`), `visual_operation_frames.captured_at`, `activity_events.occurred_at` (hiệu giữa `operation.prepared` / `operation.executing` / `operation.completed` cùng operation_id cho thời gian từng pha).
- Log playwright-worker: `duration_ms` mỗi request (`vision-http.ts:44`), `settle_ms`, `capture_ms`, `verify_ms` (`vision-operations.ts:577`).
- Chưa có: thời gian `write_operation_frame` / transaction progress / read_snapshot ở control-plane; không có `duration_ms` trên `api.request.completed`.

## 6. Ống fluent-bit -> Loki -> Grafana

- `observability/fluent-bit/fluent-bit.conf`: tail `/var/lib/docker/containers/*/*-json.log` (mọi container), `Read_from_Head On`, `Refresh_Interval 5`, `Flush 1`, `DB /buffers/tail.db`; parser `first_party_json` (Reserve_Data Off) -> lua `redact.lua` -> loki output, labels `service, environment, level`.
- `redact.lua:1-21` **loại bỏ** (`return -1`) mọi record không có `service`, `environment`, `level` dạng chuỗi. Vì vậy log của Loki, Temporal, Grafana, Postgres, container ngoài dự án KHÔNG vào Loki; chúng chỉ tốn CPU fluent-bit (đọc + parse) và đĩa docker json-file. Nhận định "210 nghìn dòng của Loki bị đưa ngược vào Loki" là **không đúng** theo cấu hình: Loki log logfmt, không có `service` nên bị bỏ ở lua. Chi phí thực: json-file của docker và việc fluent-bit quét chúng. Chưa kiểm được trong Loki thực tế (Q4).
- Không `logging:` driver/options trong `docker-compose*.yml` (grep `logging:` trống) -> json-file không giới hạn kích thước/xoay vòng trừ khi daemon đặt mặc định. `temporal` 9.4 MB và `loki` 25.8 MB chỉ tăng.
- `loki-config.yaml`: không `server.log_level` (mặc định info -> log `recalculate owned streams...`), retention 720h + compactor retention_enabled (khớp ADR-006 30 ngày), `max_entries_limit_per_query: 5000`.
- Grafana dashboard `observability/grafana/dashboards/run-investigation.json` có 2 panel:
  1. "Session / correlation / trace / run search": `{service=~"auto-at-.+"} |= "$search_id" | json | line_format ...` dùng field `operation_status, stage, outcome_code, duration_ms, operation_id, event, message, code`.
  2. "Vision failures": thêm `level=~"warn|warning|error"`, `event=~"vision[.].*"`, `stage!="operation_ack"`, `stage!="operation_read"`.
  - Event thực sự được dashboard dùng: chỉ `vision.*` (đặc biệt `vision.request_completed/rejected`, `vision.operation.failed`, `vision.operation.result_read`) và tìm kiếm full-text theo id cho phần còn lại.
- Event phát ra mà không dashboard / test / tài liệu nào dùng (theo grep): `uvicorn.access`, `httpx`, `temporalio.workflow`, `application.reporting_events` message, `workflow.outbox.published`, `api.request.completed` (chỉ dùng như dòng thô tìm theo id), `vision.dom.page_text`, `vision.evidence.sample(_reuse)`, `runner.step.completed`, `runner.evidence.*`. Tôi không grep toàn bộ `docs/` cho từng event; cần xác nhận bằng grep sau (Q6) trước khi cắt.

## 7. Test và tài liệu ghim hình dạng log

Public contract (đổi sẽ vỡ test):
- `tests/test_observability_compose.py:7-43`: ghim chuỗi `Labels service=$service,environment=$environment,level=$level`, `Read_from_Head On`, `Refresh_Interval 5`, `DB /buffers/tail.db`, comment trong lua `"Only first-party JSON envelopes proceed to Loki"`, biểu thức panel (có `|= "$search_id"`, `stage!="operation_ack"`, `stage!="operation_read"`, `OPERATION {{.operation_status}}`, `reason={{.outcome_code}}`), `gridPos.y==0`, tên service trong compose, `until nc -z rustfs 9000`. => `Read_from_Head On` và label set là hợp đồng test; đổi sang Off hay thêm Path filter phải sửa test.
- `tests/test_telemetry.py:15-61`: trace-context, định dạng `JsonFormatter` (trường timestamp/level/service/event/message/correlation_id... và redact), tên metric phase-6.
- `tests/test_vision_worker_observability.py:22,54` (`vision.worker.rejected`, transport timeout không lộ exception text).
- `workers/playwright/src/observability.spec.ts` (envelope, redact, runner-log cap + manifest) và `vision-observability.spec.ts` (envelope `vision.request_rejected`, `vision.operation.failed`, `vision.operation.result_read`, `vision.evidence.capture_failed` ..., `vision.dom.coverage_limited`, `vision.checkpoint.mismatch`).
- `tests/test_event_contract.py:8,24` + `packages/contracts/src/auto_at/contracts/events.py` (`EventEnvelope`, `EventType`): contract của outbox/workflow event (không phải log) -- không liên quan tới thiết kế log, KHÔNG đụng.
- Contract hiển thị của `activity_events`: danh sách stage trong `domain/activity.py:23-160` (+ test `tests/test_activity.py`, `test_vision_progress.py`, `test_vision_origins.py`) và map `stages` của `vision-progress-timeline-model.ts`; response `ActivityResponse` (`activities.py:28-39`) và `dashboard` `run-api.ts`, `generation-api.ts`, `tests/test_dashboard_route_contracts.py`. Xoá một stage = cập nhật 3 nơi.
- Đổi tự do: các event `uvicorn.access`, `httpx`, `temporalio.*`, `application.reporting_events`, `workflow.outbox.published`, mức log của thư viện, `runner.step.completed`, `api.request.completed` (miễn không test nào khẳng định; cần grep `api.request.completed` trong `tests/`: chưa chạy).
- `AGENTS.md` yêu cầu observability/correlation IDs cho production (mục 6 "Required checks") -> `correlation_id` phải giữ.

## 8. Cấu hình liên quan

- `config.py:18-20`: `log_level` ("INFO"), `json_logging_enabled` (True: nếu False thì `configure_logging` return và **không có gì** được cấu hình), `log_service_name`.
- `config.py:101,107` retention intent 60 ngày, debug evidence 7 ngày (cố định: `ge=7, le=7`); `:177` `artifact_retention_cleanup_interval_seconds=3600`; `:174` `temporal_outbox_poll_interval_seconds=1.0`; `:~176` `temporal_max_concurrent_runs=2`.
- Env: `ENVIRONMENT` (`docker-compose.yml:11`), `LOG_SERVICE_NAME` (phía TS `observability.ts:34`), `VISION_TRACE_V4_ENABLED`. Không có biến nào điều khiển: mức log theo logger, bật/tắt access log, bật/tắt tracing/video theo môi trường (video/trace do `artifact_policy` mỗi run quyết định), retention của activity/audit/outbox/frame.
- `.env.example` không có `LOG_LEVEL`/`JSON_LOGGING_ENABLED`. Cần kiểm lại biến nào đã khai báo trong compose (tôi chỉ grep một số từ khoá).

## 9. Đề xuất (ladder)

Ký hiệu: (a) cắt thuần, (b) giảm tần suất / gộp, (c) ra khỏi đường nóng, (d) thiếu để chẩn đoán.

(a) Cắt thuần, dùng tính năng có sẵn:
- A1. Bỏ dòng access trùng: thêm `--no-access-log` vào lệnh uvicorn (`docker-compose.yml:50-51`, `docker-compose.dev.yml:6-7`) [native uvicorn]. Giữ `api.request.completed`. Tác dụng: ~48% log control-plane. Không có test ghim `uvicorn.access` (cần grep `tests/` để chắc).
- A2. Hạ mức thư viện ồn: trong `configure_logging` (`logging.py:108-111`) thêm `logging.getLogger(name).setLevel(WARNING)` cho `httpx`, `httpcore`, `temporalio` [stdlib logging; đã có vòng lặp tên logger tại đó để mở rộng]. Tác dụng: 81% log temporal-worker, 244 dòng control-plane. Không tạo helper mới.
- A3. Loki: `server.log_level: warn` trong `observability/loki/loki-config.yaml` [native Loki]; Temporal server: biến môi trường `LOG_LEVEL=warn` trong service `temporal` (`docker-compose.yml:195-210`) [native temporalio/auto-setup]; docker json-file: thêm `logging: driver: json-file, options: {max-size, max-file}` cho từng service hoặc `x-logging` anchor [native compose]. Không dependency mới.
- A4. Gỡ ghi audit cho thao tác đọc `vision.operation_frame_read` (`vision_results.py:334`, 61% `audit_events`; không route nào đọc nội dung audit): cần user duyệt vì audit liên quan an ninh (AGENTS.md mục 5/6) -> ASK_PM. Phương án nhẹ hơn: giữ nhưng tách khỏi GET (ghi gộp theo phiên, xem B).
- A5. Cắt `runner.step.completed`/`runner.evidence.*` stdout trùng với runner-log artifact (`execute.ts:510,516,540,571`): giữ `runner-log.jsonl` (đã có, có cap 64 KB), và chỉ giữ stdout cho `warn/error` + một dòng `runner.execution.completed`. Test `observability.spec.ts` không ghim các event này; `server.ts` thì có thể.
- A6. Index `correlation_id` đơn thừa (`models.py:663`) chỉ bỏ sau khi xác nhận bằng `pg_stat_user_indexes.idx_scan` (Q7).

(b) Giảm tần suất / gộp:
- B1. `activity_events` vision: gộp `operation.prepared` + `operation.executing` vào `operation.completed` (một dòng cuối mang `operation_sequence`, `purpose`, `outcome`, `duration_ms`) hoặc bỏ riêng `prepared`/`executing` (mỗi loại ~5 300 dòng = 51% bảng cùng với `origin.observed`). Phụ thuộc: map `stages` của dashboard (chỉ hiển thị) và `isVisionModelPending` (chỉ dùng `operation.status` của `VisualOperation` + `candidate.requested`/`codex.*`, không dùng `operation.*` activity). Dashboard hiện hiển thị "Performing browser action" từ `operation.executing`: đó là hành vi UX, ASK_PM. Tái dùng: `visual_operations` đã lưu status + `started_at` + `ended_at` (`vision_operations.py:~148` ... cần kiểm cột); nghĩa là `prepared/executing/completed` là bản sao của trạng thái đã có trong `visual_operations`, tìm ở `models.py` `VisualOperationModel`.
- B2. `origin.observed` 6 510 dòng, mỗi dòng một transaction (`vision_origins.py:22-31`): gom các origin của một lần `capture()` vào 1 `uow.progress` (metadata danh sách), hoặc chỉ ghi khi origin mới theo phiên (`seen` hiện chỉ sống trong đối tượng observer, nên mỗi lần dựng lại ghi lại; dedupe thật nhờ `uq_activity_vision_progress`).
- B3. `locator.verified`, `state.restore_started/restored`, `candidate.requested/received`, `codex.*` (4 dòng mỗi bridge job): gộp `codex.*` thành 1 dòng cập nhật (cần thiết cho UI "đang chờ model" nên không bỏ `codex.queued/started`), cân nhắc bỏ `codex.validating`/`codex.completed` khi trùng `candidate.received`. ASK_PM vì liên quan UX.
- B4. `uvicorn.access` + `api.request.completed`: sau A1, thêm `method`, `path` (đã có route template?), `duration_ms` vào `api.request.completed` để thay hẳn access log (xem D1).
- B5. SSE: chỉ query `after=last_seen` (đã có tham số `after` ở `repositories.py:827-828`) và nhịp 5 s -> adaptive; `activities.py:93-122`, `vision.py:695-730`.
- B6. `audit_events`/`activity_events` `append`: dùng `INSERT ... ON CONFLICT (visual_exploration_session_id, progress_key) DO NOTHING` [Postgres native; unique constraint đã có `models.py:649-651`] thay cho SELECT-rồi-INSERT (`repositories.py:781-790`): bỏ 1 query mỗi dòng. Cần `sqlalchemy.dialects.postgresql.insert` (đã cài, không dependency mới) và test dùng SQLite? -> kiểm `tests/` (nếu test chạy SQLite thì giữ nhánh cũ). Chưa kiểm.
- B7. Giữ retention: thêm job `DELETE FROM activity_events WHERE occurred_at < now() - interval` (+ `outbox_events published_at IS NOT NULL`) tái dùng khuôn `expire_vision_debug_evidence_forever` (`temporal_worker.py:167-195`) hoặc thêm vào cùng vòng retention hiện có; thời hạn là quyết định user (ADR-006: run/result metadata 1 năm; operational logs 30 ngày; audit 1 năm) -> ASK_PM.

(c) Ra khỏi đường nóng:
- C1. **Engine mới mỗi request**: tạo `create_session_factory(settings)` một lần (module-level + `functools.lru_cache`, `get_settings` đã `lru_cache`?) -- tái dùng: `temporal_worker.py` đã làm đúng một lần ngoài vòng lặp (`:~80`). Thay vì sửa 86 chỗ, sửa **một** hàm `create_session_factory` (`session.py:23`) để cache theo `settings.database_url` [stdlib `functools.lru_cache`]. Không cần helper mới. Rủi ro: test dùng SQLite in-memory per settings; kiểm `tests/` trước (blast radius lớn: 86 chỗ gọi). Tách thành plan riêng nếu user coi nằm ngoài phạm vi "log".
- C2. `GET operation-frames`: đừng `_load` toàn bộ snapshot, chỉ cần 1 hàng `visual_operation_frames` theo `id` (`vision_results.py:46-52,322-335`); audit đọc ảnh đưa ra khỏi request (hoặc bỏ, xem A4). Tái dùng `SqlAlchemyVisualTraceRepository` (thêm 1 query theo id; không lớp mới).
- C3. `publish_forever` (`temporal_worker.py:77-141`): kiểm `list_unpublished` trước, chỉ dựng processor + `RustFSArtifactStore(settings)` khi có event; hoặc dựng store một lần ngoài vòng (như `starter` ở `:79`). Hiện: boto3.client mỗi giây x2.
- C4. Đường vision: nếu `commit_captured`/`write_operation_frame` chạy trong event loop (cần xác minh), bọc `asyncio.to_thread` [stdlib]; bỏ `read_operation_frame` lần 2 (`vision_unit_of_work.py:358` đã trùng với verify bên trong `write_operation_frame` `rustfs.py:152`) -> giữ đúng bất biến "đọc lại xác minh" nhưng chỉ 1 lần. Cần ADR/phê duyệt vì đụng bất biến bằng chứng (AGENTS.md: không đổi thuật toán vision; thay đổi này không đổi thuật toán nhưng đụng đường bằng chứng -> hỏi trước).
- C5. `read_snapshot` mỗi thao tác (`vision_operations.py:~237`): chỉ cần operation theo id + "có thao tác nào chưa kết thúc"; hai query hẹp thay cho snapshot 4 bảng. Không viết abstraction mới.
- C6. `uow.progress` thành transaction riêng với `FOR UPDATE` fence: ghi các progress phụ trong cùng transaction với `commit_captured` (đã làm với `locator.*`) hoặc gộp theo lô cuối thao tác.
- C7. Ảnh run thường: giữ `trace`/`video`/`screenshot` theo policy nhưng đặt mặc định `*_on_success=False` ngoài checklist (`application/checklist_resolve.py:68` đã làm); mặc định hiện tại `?? true` ở `execute.ts:392-394,498,545,551` là "bật hết" -> ADR/UX quyết định (ASK_PM). Native Playwright: `trace: 'retain-on-failure'`, `video: 'retain-on-failure'`.

(d) Thiếu, đáng bổ sung (nhỏ):
- D1. `api.request.completed`: thêm `method`, `route` (template, `request.scope["route"].path` nếu có), `duration_ms` (`time.perf_counter`) -- 3 field vào cùng `log_event` (`main.py:66-72`); thay hẳn `uvicorn.access` (A1). `api.request.failed` thêm `error_type=type(exc).__name__` (không message) + `correlation_id` đã có.
- D2. `artifact.retention.failed` / `workflow.outbox.publish_failed` / `vision.debug_evidence.expiry_failed`: thêm `error_type=type(exc).__name__` (cùng cách `vision_operations.py:~205 _diagnose`: chỉ tên lớp, không message). Cần để tìm nguyên nhân 9 lỗi retention.
- D3. Thời lượng pha trong vision (control-plane): `commit_captured` (store_write, store_readback, db_commit đã có `failure_stage` nhưng không có thời gian) -- thêm `duration_ms` vào `operation.completed` activity metadata (field `duration_ms` đã tồn tại ở `_observe` args `:398` nhưng chưa vào metadata whitelist `domain/activity.py` -- cần kiểm) thay vì thêm dòng log mới.
- D4. `retention_until`/hết hạn: một dòng `artifact.retention.completed` mỗi vòng ngay cả khi 0 (hiện chỉ khi `deleted or failed`), cho phép giám sát "job vẫn sống".
- D5. Dung lượng RustFS theo prefix (`vision-operations/`, `tenants/`): metric, không phải log -- ngoài phạm vi.

Những thứ tôi KHÔNG đề xuất: đổi thuật toán vision, thay Loki/Grafana, thêm dependency, thêm bảng mới, thêm lớp trừu tượng mới.

### Impact inventory dự kiến (nếu user chọn hướng)
- Database: không đụng cho A1-A3, A5, B4, B5, C1, C2-C5, D1-D2, D4. Có thể đụng cho B1/B2/B7: **không ALTER/ADD**; B7 là DELETE hàng loạt trên `activity_events` (31 316 dòng / 33 MB, chưa tính ảnh hưởng khoá; xoá theo lô `LIMIT`, rollback = không khả thi vì xoá dữ liệu -> cần backup / quyết định retention) và `outbox_events` (2 150 dòng). A6 là DROP INDEX `ix_activity_events_correlation_id` (migration mới + `CREATE INDEX` làm rollback). Consumer khác của `activity_events`: 2 route + dashboard SSE.
- File chính: `docker-compose.yml`, `docker-compose.dev.yml`, `observability/loki/loki-config.yaml`, `infrastructure/observability/logging.py`, `main.py`, `application/vision_origins.py`, `infrastructure/persistence/vision_unit_of_work.py`, `repositories.py`, `session.py`, `temporal_worker.py`, `api/v1/routes/activities.py`, `vision.py`, `application/vision_results.py`, `workers/playwright/src/execute.ts`, `server.ts`.
- Test cần cập nhật: `tests/test_observability_compose.py` (nếu đụng fluent-bit / dashboard), `tests/test_telemetry.py`, `tests/test_vision_progress.py`, `tests/test_vision_origins.py`, `tests/test_activity.py`, `observability.spec.ts`.

## ASK_PM
- question: Chính sách retention cho frame thao tác vision (`vision-operations/...` trong RustFS, ~8.4 GB, tăng theo mỗi phiên). ADR-006 (Accepted) ghi "until an authorized deletion; no scheduled lifecycle expiry". Có cho phép đặt hạn tự động (ví dụ 7-30 ngày) không, và với `activity_events` / `audit_events` / `outbox_events` thì giữ bao lâu?
  context: `docs/adr/006-proposed-retention-and-deletion.md:23`; AGENTS.md "Boundaries requiring user direction: production data retention period".
  blocked_on: đề xuất B7 và việc dọn 8.4 GB.
- question: Có cho phép ngừng ghi audit `vision.operation_frame_read` (61% audit) hoặc ghi gộp theo phiên/ngày không?
  context: `vision_results.py:334`; không có reader nào ngoài đếm tổng.
  blocked_on: A4.
- question: Giao diện có cần giữ riêng `operation.prepared` / `operation.executing` trong timeline phiên vision không (hay chỉ `operation.completed`)?
  context: `vision-progress-timeline-model.ts` map `stages`; 5 364 + 5 364 dòng.
  blocked_on: B1.
- question: Mặc định `trace/video/screenshot_on_success` = true cho run thường có giữ không (chi phí lưu trữ lớn nhất của `artifacts`: playwright-4 = 671 MB)?
  context: `execute.ts:392-394,498,545,551`.
  blocked_on: C7.

## Cần đo thêm (phiên chính chạy)
- Q1. Phân rã 8.4 GB theo prefix: `docker exec <rustfs> du -sh /data/<bucket>/*` hoặc dùng `aws s3 ls --recursive --summarize` với prefix `vision-operations/`, `tenants/`, replay, checklist. SQL đối chiếu: `SELECT sum(byte_count), count(*), count(*) FILTER (WHERE deleted_at IS NOT NULL) FROM visual_operation_frames;` (và `visual_replay_frames`, `checklist_*` bảng tương ứng).
- Q2. Nguyên nhân `artifact.retention.failed`: `docker logs <temporal-worker> 2>&1 | grep -n retention.failed | head -3` (lấy thời điểm), đối chiếu log `postgres` / `rustfs` cùng thời điểm; `SELECT count(*), min(retention_until) FROM artifacts WHERE retention_until <= now();` (có quá hạn không bị xoá?). Nếu thêm D2 được duyệt thì lần sau có `error_type`.
- Q3. `SELECT kind, split_part(uri,'.',-1) AS ext, count(*), avg(size) FROM artifacts WHERE kind LIKE 'playwright-%' GROUP BY 1,2 ORDER BY 3 DESC;` -- xác định `playwright-4` là zip/webm.
- Q4. Loki thật sự có nhận dòng không phải first-party không: LogQL `{service=""}` hoặc `sum by (service) (count_over_time({service=~".+"}[9h]))` -- xác nhận lua loại hết log Loki/Temporal.
- Q5. Vì sao 85 `vision.request_rejected`: LogQL `sum by (code, status_code, stage) (count_over_time({service="auto-at-playwright-worker"} | json | event="vision.request_rejected" [9h]))`.
- Q6. Cắt event nào còn ai dùng: `grep -rn "api.request.completed\|uvicorn.access\|workflow.outbox.published\|vision.dom.page_text\|runner.step.completed" tests docs scripts` (tôi chưa chạy đủ).
- Q7. Index có được dùng không: `SELECT indexrelname, idx_scan, pg_size_pretty(pg_relation_size(indexrelid)) FROM pg_stat_user_indexes WHERE relname IN ('activity_events','audit_events','outbox_events') ORDER BY idx_scan;`
- Q8. Phân rã thời lượng một thao tác vision (không chạy run mới): `SELECT o.id, extract(epoch from (max(a.occurred_at) - min(a.occurred_at))) FROM visual_operations o JOIN activity_events a ON a.metadata->>'operation_id' = o.id::text GROUP BY o.id ORDER BY 2 DESC LIMIT 20;` kết hợp `visual_operations.started_at/ended_at` (cần kiểm tên cột) và LogQL `quantile_over_time(0.95, {service="auto-at-playwright-worker"} | json | event=~"vision.request_completed" | unwrap duration_ms [9h]) by (stage)`.
- Q9. Kích thước thực của một dòng activity: `SELECT avg(pg_column_size(t.*)) FROM activity_events t;` và `pg_total_relation_size('activity_events')` so với `pg_relation_size` (tỉ lệ index).
- Q10. Số kết nối Postgres tạm: `SELECT count(*), state FROM pg_stat_activity GROUP BY state;` để xác nhận engine-mỗi-request rò kết nối.

## Phát hiện cần xác minh trước khi hành động (chưa chứng minh)
- Vision `commit_captured` có chạy trong event loop hay đã được `to_thread` (tôi chưa đọc chỗ gọi `vision_operations.py:~197` đến cùng).
- Cột thời lượng trong `visual_operations` (chưa mở `models.py` phần đó).
- Cách các test DB chạy (SQLite hay Postgres), cần cho B6 và C1.

GRAPH_UPDATE
- graph đã cập nhật: không cần — khảo sát chỉ đọc, không thêm/xoá file, không đổi import.
- file mới đã đưa vào graph: không có (chỉ file báo cáo trong `plan/`).
- hgraph check --changed: không chạy (đã dặn không dùng cờ `--changed` vì báo sai với file tracked chưa commit). Đã chạy `hgraph brief`, `hgraph impact` (4 file) và `hgraph which` (4 file); `main.py` chưa thuộc graph nào (gợi ý: thêm vào một graph control-plane khi có thay đổi thật).
