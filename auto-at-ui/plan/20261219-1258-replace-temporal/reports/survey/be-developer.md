STATUS: DONE

# Khảo sát BE: thay Temporal

Chỉ đọc. Không sửa file sản phẩm, không docker, không migration, không chạy test. Mọi `file:line` lấy từ cây làm việc hiện tại (branch `feat/agent-live-display`, HEAD `fc11b15`, sạch). Chỗ nào là suy luận, không phải đọc trực tiếp từ code, có ghi "suy luận".

```
CONTEXT_CHECK
- conventions: AGENTS.md (đọc nguyên văn), docs/code-standards.md (chỉ là chỉ mục trỏ về AGENTS.md; không có luật riêng)
- graphs: vision-exploration, playwright-vision-worker, observability-logs, codex-bridge (phần Temporal), thêm checklist-upload (temporal.py thuộc graph này)
- blast radius: hgraph brief/impact cho 4 file seed. temporal.py: phụ thuộc 14 file, bị phụ thuộc 3 (temporal_worker.py, test_temporal_cancellation.py, test_artifact_retention.py). temporal_worker.py: phụ thuộc 55 file. definitions.py: bị phụ thuộc 4 (temporal.py, test_workflow_definitions.py, temporal_worker.py, test_temporal_cancellation.py). config.py: bị phụ thuộc 197 file (nhưng chỉ ~5 file đọc trường temporal_*, xem 2a)
```

Ghi chú về hgraph: `definitions.py`, `tests/test_temporal_cancellation.py`, `tests/test_workflow_definitions.py`, `tests/test_outbox_publishing.py`, `tests/test_telemetry.py`, `tests/test_artifact_retention.py` chưa thuộc graph nào. Đã chạy `brief`, `impact`, `which`; không chạy `--changed`.

---

## 0. Tóm tắt phát hiện quan trọng (đọc phần này trước)

1. **Temporal chỉ làm đúng một việc**: chạy activity `dispatch_test_run` cho event `test.run.requested.v1`. Mọi job nền khác (triage, generation, report, vision, checklist analysis, retention) **đã chạy bằng "Postgres outbox + vòng asyncio"**, không qua Temporal (`temporal_worker.py:87-219`). Bỏ Temporal nghĩa là chuyển đúng một lane (dispatch run) sang cơ chế mới; phần còn lại giữ nguyên.
2. **`temporal_enabled` là cờ chết**: chỉ khai báo ở `config.py:176` và set trong compose; không dòng code nào đọc nó (`grep temporal_enabled` ngoài config: 0 kết quả). Tương tự `runner_dispatch_enabled` (`config.py:167`) không ai đọc. `redis_url` (`config.py:138`) cũng không ai đọc, không có thư viện `redis` trong `uv.lock`; Redis chạy trong stack nhưng **không được dùng để làm gì**.
3. **Trạng thái `running` của run không bao giờ được ghi**. `RunLifecycleStatus.RUNNING` có khai báo (`domain/runs.py:~16`) nhưng không có nơi nào gán. Run ở `queued` suốt lúc worker đang chạy, cho tới khi có kết quả cuối. Hệ quả: hiện **không có cách nào phân biệt "đang chạy" với "đang chờ"** trong DB. Đây vừa là rủi ro vừa là cơ hội của thiết kế thay thế (mục 2d).
4. **Không có reaper hay recovery nào trong code của repo.** Việc phục hồi khi worker chết hoàn toàn do Temporal: server chờ `start_to_close_timeout` 600 giây (không có heartbeat) rồi chạy lại activity (mục 2b). Bỏ Temporal mà không thay thế phần này thì run kẹt `queued` vĩnh viễn.
5. **Khi Temporal hết retry hoặc hết deadline, không ai ghi `errored` cho run.** Workflow fail, run vẫn `queued` (không có `except`/handler nào quanh `execute_activity`, `definitions.py:39-50`). Hành vi hiện tại là lỗ hổng; thay thế nên (và cần user quyết) ghi `errored`.
6. **Nhóm "retry chỉ cho lỗi hạ tầng" thực tế khác với ý định.** `non_retryable_error_types=["ValueError"]` (`definitions.py:48`) khớp theo **tên lớp chính xác** (SDK đặt `type = exception.__class__.__name__`, `.venv/Lib/site-packages/temporalio/converter/_failure_converter.py:113`). Chỉ `ValueError` trơn là không retry; `RunStateError`, `ValidationError` của pydantic, `RunNotFoundError`, `ConcurrentRunUpdateError`, `IdempotencyConflictError`... **đều được retry** (tối đa 3 lần). Phải chốt danh sách phân loại lỗi khi viết lại (câu hỏi Q3).
7. **`PublishOutbox` là một vòng tuần tự, `await` từng event kể cả vision/codex kéo dài nhiều phút** (`application/runs.py:453-488`, `vision_publisher.py:46`). Hiện run dispatch không bị chặn vì Temporal chạy song song. Nếu nhét dispatch vào vòng này, một phiên vision dài sẽ chặn mọi run. Lane dispatch **bắt buộc là task asyncio riêng**.
8. **Bảng `outbox_events` không có `created_at`** và `list_unpublished` sắp xếp theo `id` (UUID ngẫu nhiên) nên không FIFO (`repositories.py:521-541`). Có sẵn `FOR UPDATE SKIP LOCKED` (`:527`) nhưng chỉ giữ khoá trong transaction của cả vòng. Event kiểu `proposal.review-branch.requested.v1` (`application/proposals.py:68`) không có consumer nên không bao giờ được `published` và luôn nằm trong top-100.
9. **Temporal không có tính năng nào code còn lại phụ thuộc vào ngoài (a) hàng đợi bền + giới hạn đồng thời, (b) retry/backoff, (c) timeout phía server kể cả khi worker chết, (d) lịch sử xem trên UI 8080.** Dedup và cancel thực sự được chặn bởi kiểm tra trạng thái trong DB (`runs.py:412-413`, `:200-203`), không phải bởi Temporal.

---

## 1. Impact inventory

### 1.1 Database

| Mục | Nội dung |
|---|---|
| Bảng | `outbox_events` (Postgres chính, schema mặc định) và `test_runs`. Bảng thứ ba chỉ đọc: `activity_events`. |
| Trường hiện có của `outbox_events` | `models.py:672-682`: `id uuid PK`, `event_type varchar(200)`, `schema_version varchar(20)`, `correlation_id uuid idx`, `causation_id uuid null`, `idempotency_key varchar(200) UNIQUE`, `payload jsonb`, `published_at timestamptz null`, `tenant_id varchar(200) idx`. Index `ix_outbox_events_unpublished` trên `published_at` (`models.py:674`, migration `16666d5ab085:57`). |
| Cột claim/lease/attempt/next_retry_at | **Chưa có cột nào.** Cũng chưa có `created_at`. |
| Thay đổi đề xuất (phương án A) | ADD vào `outbox_events`: `created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP`, `attempts int NOT NULL DEFAULT 0`, `claimed_by varchar(100) NULL`, `lease_expires_at timestamptz NULL`, `next_attempt_at timestamptz NULL`, `last_error varchar(200) NULL` (chỉ tên lớp lỗi, khớp quy tắc log của ADR-051). Thêm index một phần `ix_outbox_events_dispatchable ON (created_at) WHERE published_at IS NULL AND event_type = 'test.run.requested.v1'`. |
| Migration | File mới `migrations/versions/<12 hex>_outbox_claim_lease.py`, `down_revision = "e2a4c6d8f0b1"` (head hiện tại, `alembic heads` xác nhận). Quy ước đặt tên của repo: id hex 12 ký tự + slug, không có số thứ tự (31 file). Mẫu: `b3c4d5e6f7a8_add_test_run_created_at.py`. |
| Rollback | `downgrade()`: `DROP INDEX ix_outbox_events_dispatchable; ALTER TABLE outbox_events DROP COLUMN last_error, next_attempt_at, lease_expires_at, claimed_by, attempts, created_at;` (tương đương `op.drop_index` + `op.drop_column`). Lệnh vận hành: `alembic downgrade e2a4c6d8f0b1`. Mất dữ liệu đếm attempt khi downgrade, chấp nhận được. |
| Backfill | Cột mới đều có default hoặc nullable nên không cần backfill thủ công. `created_at` của dòng cũ = thời điểm chạy ALTER (không chính xác); không ai dùng cho dòng đã `published`. Số dòng: **chưa đo** (không truy vấn DB, được yêu cầu chỉ đọc). ADR-047 ghi outbox không có mã xoá (`docs/adr/047...:517`), nên bảng chỉ tăng. |
| Lock & downtime | `ADD COLUMN` với default hằng/NULL trên PG 17 (`postgres:17-alpine`, compose) chỉ đổi metadata, không viết lại bảng; `CURRENT_TIMESTAMP` là STABLE nên cũng nhanh. `CREATE INDEX` thường khoá ghi `outbox_events` trong thời gian xây; bảng nhỏ (suy luận: hàng nghìn dòng) nên < 1 giây. Có thể dùng `CREATE INDEX CONCURRENTLY` nếu cần, nhưng alembic phải chạy ngoài transaction. |
| Consumer khác của bảng | (1) `PublishOutbox` qua `list_unpublished`/`mark_published` (`runs.py:450,487`). (2) `publish_vision_once` (`vision_publisher.py:21,52`). (3) `get_by_idempotency_key` ở `CreateRun`, `CancelRun`, `RequestFailureTriage`, `RequestRunReport` (idempotency). (4) `checklist_repository.py:381` (`run_by_key`, tìm run theo idempotency key). (5) `repositories.py:1427` đọc `published_at IS NULL` của event `run-report:{id}:v1` để hiện trạng thái "pending" của báo cáo trong dashboard. **Không đổi nghĩa `published_at` của các event không phải run** để không làm vỡ (5). |
| Index | Thêm 1 index một phần như trên; truy vấn `claim` đổi từ quét `ix_outbox_events_unpublished` + sort theo UUID sang quét index mới theo `created_at`. Không bỏ index nào. |

Nghĩa của `published_at` cho `test.run.requested.v1` sẽ đổi: hiện là "đã giao cho Temporal" (`runs.py:455,487`), sau đổi là "đã xử lý xong hoặc bị bỏ". Chỉ consumer (5) quan tâm `published_at` và nó chỉ xét event `run-report`, nên an toàn. Nên chốt nghĩa này trong ADR.

Ngoài ra (phương án B): thêm cột lease vào `test_runs` thay vì `outbox_events`, xem mục 3.

### 1.2 File & contract (theo phương án khuyến nghị A; chi tiết số file ở mục 3)

Public contract bị đụng:

| Contract | Thay đổi |
|---|---|
| Port `WorkflowStarter` (`domain/ports.py:358-363`) | Bỏ/đổi tên. Callers: `PublishOutbox.__init__` (`runs.py:428`), `temporal.py:126`, `temporal_worker.py:88`, và test fake `RecordingWorkflowStarter` ở `tests/test_outbox_publishing.py:21`, `tests/test_checklist_analyzer.py:220-245`. |
| `PublishOutbox.__init__` (`runs.py:425-434`) | tham số thứ hai `workflows` đổi. Caller production duy nhất: `temporal_worker.py:93`. Caller test: `test_outbox_publishing.py`, `test_checklist_analyzer.py` (grep thật). |
| `OutboxEventRepository` Protocol (`ports.py:346-355`) | thêm `claim/renew/complete/release`. Implementer duy nhất: `SqlAlchemyOutboxEventRepository`; fake trong test: `InMemoryOutbox` ở `test_outbox_publishing.py`. |
| `Settings` (`config.py:176-188`) | bỏ 3 khoá kết nối Temporal (address, namespace, task_queue) và `temporal_enabled`; giữ hoặc đổi tên 6 khoá policy. Env var đổi tên là breaking với `.env` của người dùng (`.env` thật tồn tại ở gốc repo, có chứa `TEMPORAL`; **không đọc/ghi**). |
| `Settings.checklist_deadline_seconds` (`config.py:190-193`) | dùng `temporal_max_concurrent_runs`; nếu đổi tên thì phải đổi ở đây và `tests/test_checklist_execution.py:235,239`. |
| Event schema `test.run.requested.v1` / `test.run.cancelled.v1` | **không đổi** (payload giữ nguyên). |
| `TestExecutionRequest/Result`, route HTTP | **không đổi.** |
| Activity event `source="workflow"` (`temporal.py:63,101`; hợp lệ ở `domain/activity.py:12`; `tests/test_activity.py:31`) | nên **giữ chuỗi `"workflow"`** để không đổi contract activity mà dashboard đã đọc (Q7). |
| Logger service `auto-at-temporal-worker` (`temporal_worker.py:238`) | xem mục 5. |

---

## 2. Trả lời 8 câu hỏi

### 2a. Mọi chỗ code sản phẩm dùng Temporal

| File | Dòng | Dùng gì |
|---|---|---|
| `infrastructure/workflows/definitions.py` | 1-50 | `@workflow.defn` `TestRunWorkflow` (`:23-50`), dataclass `RunWorkflowInput` (`:11-20`), `RetryPolicy` (`:44-49`). Import `temporalio.workflow`, `temporalio.common`. |
| `infrastructure/workflows/temporal.py` | 1-170 | `@activity.defn dispatch_test_run` (`:42-123`), `TemporalWorkflowStarter` (`:126-170`): `start_run` (`:133-159`), `cancel_run` (`:161-170`). Import `temporalio.activity/client/exceptions`. |
| `infrastructure/workflows/temporal_worker.py` | 1-253 | `Client.connect` (`:239`), `Worker` (`:226-233`, `build_worker`), `publish_forever(client, settings)` (`:87`, tạo `TemporalWorkflowStarter` ở `:88`). Cũng là **entrypoint của service compose** (`docker-compose.yml:177`). |
| `config.py` | 176-188 | 9 trường `temporal_*`. `temporal_enabled` (`:176`) không ai đọc. Comment nhắc tên service: `:63`, `:159`. |
| `domain/ports.py` | 358-363 | Protocol `WorkflowStarter` (`start_run`, `cancel_run`); docstring "durable orchestration". Tên trung tính nhưng là port của Temporal. |
| `application/runs.py` | 26, 422-489 | `PublishOutbox` nhận `WorkflowStarter`, gọi `start_run` (`:455`) và `cancel_run` (`:457`). `CancelRun` docstring "workflow plane" (`:338`). |
| `api/v1/routes/runs.py` | 289-290 | chỉ là **comment** ("the outbox publisher starts the durable workflow"). API không import Temporal. |
| `infrastructure/runners.py` | 28, 83-103 | docstring "can be replaced by a durable workflow transport"; `cancel()` nhắc "durable cancellation". Không import Temporal. |
| `pyproject.toml` | 21 | `"temporalio>=1.21,<2.0"`. Khoá `uv.lock:1817` (`temporalio 1.30.0`), `:116,:143`. |

Ai gọi `start_run`/`cancel_run`: **chỉ** `PublishOutbox.execute` (`runs.py:455,457`), được tạo duy nhất ở `temporal_worker.py:93`. `application/` **không** import `temporalio`; `PublishOutbox` và `WorkflowStarter` là port đúng layer (`AGENTS.md:29`). Dashboard (`apps/dashboard`) không nhắc Temporal: grep trả đúng một file, `app/checklist-model.test.ts`, và đó là khớp `8080`/chữ không liên quan, không có import hay link tới Temporal UI. `workers/playwright` không nhắc Temporal.

Không đọc env nào ngoài `config.py` cho Temporal: đúng convention.

### 2b. Luồng hiện tại và ngữ nghĩa Temporal cung cấp

```
POST /api/v1/runs (routes/runs.py:236-292)
  -> transaction: CreateRun (runs.py:85-172): TestRun(status=queued) + audit + activity "run.created"
     + OutboxEvent test.run.requested.v1 {run_id, request, requested_at} (:156-171), cùng một commit
  -> publish_forever (temporal_worker.py:87), cứ 1.0 s (config.py:180) mở 1 transaction:
       PublishOutbox.execute(limit=100) (runs.py:443): sắp xếp requested(0) < cancelled(1) < khác(2) (:445-452)
         requested -> TemporalWorkflowStarter.start_run (temporal.py:133): start_workflow id=auto-at-run-{run_id} (:155)
         đã tồn tại -> WorkflowAlreadyStartedError -> coi như thành công (:158)
         mark_published (runs.py:487) khi cả transaction commit
  -> Temporal server: workflow TestRunWorkflow (definitions.py:28-50) log queue_delay rồi execute_activity
  -> Worker (temporal_worker.py:222-233): ThreadPoolExecutor(N) + max_concurrent_activities=N, N=temporal_max_concurrent_runs=2
  -> activity dispatch_test_run (temporal.py:42-123), 1 transaction:
       log run.retry nếu attempt>1 (:47-54); activity event "dispatch/running" (:58-70);
       DispatchRun (runs.py:399-419): từ chối nếu run đã terminal / sai correlation/project/revision -> ValueError
         -> HttpPlaywrightTransport.execute (runners.py:37-61): POST {worker}/execute, socket timeout mặc định 90 s (:31)
            TimeoutError/URLError/ValueError -> RunnerUnavailableError(RuntimeError) (:47-61)
       VerifiedArtifactPromotion (temporal.py:77-97); lỗi ArtifactStorageError/ValueError chỉ log, không đổi verdict
       RecordDeterministicResult (runs.py:194-205) -> save_result optimistic version (repositories.py:428-445)
       activity event "completed" (:99-110); RequestFailureTriage + RequestRunReport tạo outbox mới (:111-122)
  -> Playwright worker /execute (server.ts:67-85): cổng FIFO WORKER_MAX_CONCURRENT_RUNS=2 (run-gate.ts), chờ 20 s rồi worker_busy
```

Bảng cơ chế:

| Mối quan tâm | Hiện thực hiện tại | Temporal có đóng góp? |
|---|---|---|
| **Retry** | `RetryPolicy` initial 1s, max 30s, attempts 3 (`definitions.py:44-49`; `config.py:186-188`). Chạy lại **cả activity** (`dispatch_test_run` mở lại transaction). | **Có, hoàn toàn.** Không có code backoff nào khác. Hệ số mặc định 2.0 (không khai báo). Phân loại lỗi: xem phát hiện 6. |
| **Timeout từng lần** | `start_to_close` = 600 s (`definitions.py:42`; `config.py:184`). | Có, do server. Activity là hàm sync chạy trong thread; **không có heartbeat** (`grep heartbeat` trong repo: 0 kết quả ở `temporal.py`), nên thread **không bị ngắt** khi hết hạn, chỉ server coi attempt thất bại rồi lên lịch lại. Thực tế socket 90 s của `urlopen` (`runners.py:31`) mới là trần thật cho một lần gọi worker. |
| **Deadline cả run** | `schedule_to_close` = 1200 s (`definitions.py:43`; `config.py:185`), tính từ lúc lên lịch activity, gồm thời gian chờ slot và mọi lần retry. Hết hạn: workflow fail, **run không được ghi trạng thái** (phát hiện 5). | Có (server). |
| **Hủy** | `CancelRun` ghi `status=cancelled` + event `test.run.cancelled.v1` trong một transaction (`runs.py:359-371`); publisher gọi `cancel_run`: `get_workflow_handle(...).cancel()` rồi HTTP `/cancel` tới Playwright (`temporal.py:169-170`). Hủy workflow **không** ngắt thread activity đang chạy (không heartbeat). Tác dụng thật: (a) `/cancel` làm Playwright abort (`server.ts:54-59`, đặt `cancelledRuns` **vĩnh viễn**, `:56`, `:67`); (b) kiểm tra terminal ở `DispatchRun` (`runs.py:412`) chặn run chưa bắt đầu; (c) khi worker trả kết quả sau khi đã hủy, `RecordDeterministicResult` ném `ValueError("a terminal run cannot receive a different result")` (`runs.py:203`), không retry. | Có một phần nhỏ: dừng retry/không bắt đầu activity trong hàng đợi. Phần quan trọng (DB + HTTP `/cancel`) là code của repo, **thay thế dễ**. |
| **Chống gửi trùng** | Lớp 1: `idempotency_key` UNIQUE trong outbox (`models.py:680`) và `get_by_idempotency_key` trong `CreateRun` (`runs.py:86-94`). Lớp 2: workflow id `auto-at-run-{run_id}` (`temporal.py:155`) + bỏ qua `WorkflowAlreadyStartedError` (`:158`). Lớp 3: `DispatchRun` từ chối run terminal (`runs.py:412`), `RecordDeterministicResult` idempotent khi kết quả y hệt (`:201-202`). | Lớp 2 yếu hơn tưởng: `start_workflow` không đặt `id_reuse_policy`, mặc định `ALLOW_DUPLICATE` (suy luận từ docs Temporal; chưa kiểm bằng chạy thật) nên workflow đã kết thúc vẫn có thể bị bắt đầu lại trong 1 ngày retention; lúc đó lớp 3 mới chặn. **Lớp 1 và 3 là của repo**, không mất khi bỏ Temporal. |
| **Giới hạn đồng thời** | `build_worker`: `max_concurrent_activities=N` và `ThreadPoolExecutor(max_workers=N)` (`temporal_worker.py:222-233`); docstring giải thích run chờ ở server và đồng hồ `start_to_close` chỉ chạy khi thật sự bắt đầu. Cộng thêm cổng 2 slot ở Playwright (`run-gate.ts`). `tests/test_temporal_worker_concurrency.py` khoá hành vi này. | Có. Thay bằng semaphore/N task claim. Phải giữ cả hai cổng căn chỉnh (README `:363-366`). |
| **Phục hồi khi worker chết** | Không có code. Khi process `temporal-worker` bị kill: activity đang chạy mất; Temporal đợi hết `start_to_close` 600 s (không heartbeat), retry attempt 2 (nếu còn trong `schedule_to_close` 1200 s). Run vẫn `queued` suốt thời gian này. Cũng chưa ai kiểm tra: lần chạy cũ ở Playwright **vẫn tiếp tục** (HTTP bị rớt phía client nhưng `activeExecutions` chỉ bị abort bởi `/cancel`, `server.ts:57`), nên retry có thể chạy **trùng song song** trên cùng `run_id` (đã tồn tại trước thay đổi này). `/cancel` không dùng được để dọn vì `cancelledRuns` vĩnh viễn (`server.ts:67`). | **Có, toàn bộ.** Đây là việc lớn nhất phải viết lại. |
| **Hàng đợi bền khi worker/DB tạm chết** | Outbox trong Postgres vẫn là nguồn; Temporal giữ thêm bản sao input + lịch sử 1 ngày (`docker-compose.yml:225`). Nếu `start_run` ném lỗi, cả transaction rollback và vòng sau thử lại (`temporal_worker.py:146-153`). | Có (cho phía Temporal). |
| **Quan sát** | Temporal UI cổng 8080 xem workflow/activity/attempt. Log `run.retry` (`temporal.py:49-54`). Activity event `metadata.attempt` (`:68`). Log `workflow.outbox.published` (`temporal_worker.py:139-145`). | Có (UI). Phần còn lại là code repo. |

Những gì Temporal **không** làm (nên không mất): idempotent result (code repo), artifact promotion, verdict, triage/report enqueue, hủy phía Playwright, giữ verdict runner không bị retry (runner trả 200 `failed` thì activity thành công).

### 2c. Bảng outbox

Đã trả lời ở 1.1. Bổ sung:
- `list_unpublished` (`repositories.py:521-541`): `WHERE published_at IS NULL ORDER BY id LIMIT n FOR UPDATE SKIP LOCKED`. Khoá giữ đến hết transaction của `publish_forever` (`temporal_worker.py:92`), tức **trong suốt thời gian xử lý cả lô** kể cả event triage/vision/codex kéo dài. Không dùng được nguyên xi cho dispatch (cần claim ngắn rồi nhả khoá, giữ bằng lease).
- `mark_published` (`:543-548`) có `published_at IS NULL` nên idempotent.
- Event type có thể lên outbox: `test.run.requested.v1`, `test.run.cancelled.v1`, `agent.triage.requested.v1`, `agent.run_report.requested.v1`, `agent.test_generation.requested.v1`, `agent.visual_exploration.requested.v1`, `agent.checklist_analysis.requested.v1` (`checklist_analysis.py:221`), `proposal.review-branch.requested.v1` (`proposals.py:68`; **không có consumer**, `runs.py:485` bỏ qua, nên mãi `published_at IS NULL`).
- Số hàng `outbox_events` hiện có: không đo (chỉ đọc). Cần đo trước khi chọn kiểu index (câu hỏi cho phase 1).

Migration cần: **một** migration mới (xem 1.1), `down_revision="e2a4c6d8f0b1"`. Tests migration hiện có liên quan: `tests/test_vision_migration_compatibility.py` (theo graph vision-exploration) phải chạy lại.

### 2d. Run status machine

- Trạng thái (`domain/runs.py:14-32`): `queued`, `running`, `passed`, `failed`, `errored`, `skipped`, `cancelled`. Terminal: tất cả trừ `queued`, `running`.
- Chuyển đổi duy nhất có code: `queued -> {passed,failed,errored,skipped}` qua `record_runner_result` (`:~75-88`, `save_result` ở `repositories.py:428-445`) và `queued -> cancelled` qua `cancel()` (`:~90-96`). Đều có optimistic `version` (ném `ConcurrentRunUpdateError`, `repositories.py:379`, `:444`, `:459`).
- **`running` không bao giờ được set** (grep `RunLifecycleStatus.RUNNING|RunStatus.RUNNING` trong `apps`/`packages`: chỉ khai báo). Hệ quả:
  - Run đang chạy và run đang chờ trông giống nhau trong DB.
  - `cancel_queued` của checklist (`checklist_execution.py:195-210`) chỉ hủy khi `status == QUEUED`, và docstring nói "A run that already started is left to the worker's own cap" **nhưng thực tế mọi run chưa terminal đều là `queued`**, nên nó hủy cả run đang chạy. Nếu thay thế bắt đầu ghi `running`, hành vi này **đổi** (run đang chạy sẽ không bị hủy khi checklist quá hạn) và phải có test + quyết định (Q5).
  - Dashboard: các test `checklist-*` chỉ nói về state của checklist, không có state hiển thị riêng cho run `running` mà tôi tìm được; cần FE xác nhận.
- **Khi worker chết giữa lúc chạy: không có reaper, không có recovery trong repo.** Phục hồi hoàn toàn dựa Temporal (mục 2b). Chỉ riêng Vision có cơ chế riêng: lease + fencing token (`vision_trace_events.py:75`, `vision_events.py`, graph vision-exploration mục 3-4); phiên chạy lại chỉ đối soát bằng chứng rồi kết thúc `worker_state_unavailable`, không click lại. Vision **không** đi qua Temporal nên không bị ảnh hưởng, nhưng nó là mẫu thiết kế có sẵn trong repo cho lease/fencing (tái dùng ý tưởng, không tái dùng code).
- Hiện không có job nào đưa run `queued` quá hạn về `errored` (khớp phát hiện 5).
- Quy tắc theo dõi deadline phía checklist là độc lập với Temporal: `read_run(... deadline_seconds)` dựa trên `run.created_at` (`checklist_execution.py:212-219`, `:522-529`). Không đổi.

### 2e. Người dùng theo dõi run qua đâu

- **Dashboard** đọc `GET /runs`, activity events (SSE `routes/activities.py`), run view. Activity events trong luồng dispatch có `source="workflow"` ở stage `dispatch` (`temporal.py:58-70`, `metadata.attempt`) và `completed` (`:99-110`); `source="control_plane"` ở `run.created`/`browser.todo.n`/`run.cancelled` (`runs.py:127-155,383-395`); Playwright worker đẩy tiến trình qua `worker_progress` route (`server.ts:32`). Dashboard **không** nhắc Temporal.
- **Temporal UI** cổng host 8080 (`docker-compose.yml:244`; `README.md:57`) là kênh phụ cho dev. Dashboard/API **không** liên kết tới nó.
- **Log tab** (ClickHouse, ADR-052): theo phiên Vision. Dòng log `run.retry`, `workflow.outbox.*` nằm ở service `temporal-worker`. Không có log dispatch theo `run_id` được dựng thành màn hình riêng (suy luận: chưa thấy route đọc log theo run).
- Mất khi bỏ Temporal: xem lịch sử attempt/lỗi từng activity. Cần bù: ghi `attempts`, `last_error`, `next_attempt_at` vào outbox (hoặc activity event `dispatch` mỗi attempt, đã có `metadata.attempt`) và đưa lên dashboard/log tab. Phần hiển thị dashboard thuộc FE, ngoài phạm vi khảo sát này (Q6).

### 2f. Test bị ảnh hưởng

Đã đọc nội dung từng file (không chạy).

| Test | Nhắc gì | Xử lý |
|---|---|---|
| `tests/test_temporal_cancellation.py` | 2 test: hủy đi tới workflow + Playwright (`:41-63`); trùng request dùng chung 1 workflow id (`:66-86`), mock `WorkflowAlreadyStartedError`. | **Viết lại**: giữ ý nghĩa (cancel gọi HTTP `/cancel` đúng `run_id`; claim hai lần cho cùng `run_id` chỉ chạy một lần). Test thứ hai gắn chặt Temporal nên đổi thành test claim/lease. |
| `tests/test_temporal_worker_concurrency.py` | `build_worker` kwargs: 2 mặc định, 4 khi override, biên 0 và 11 (`:19-33`). | **Viết lại**: kiểm slot dispatch = `max_concurrent_runs`, vẫn khoá `Settings(...=0|11)` raise. Giữ phần "biên 1..10". Đổi tên file nếu đổi tên khoá. |
| `tests/test_workflow_definitions.py` | chính sách retry/timeout của workflow (mock `workflow.execute_activity`). Không nằm trong danh sách bạn nêu nhưng **bắt buộc xoá/viết lại**. | **Xoá**, thay bằng test của bộ phân loại retry (retry khi hạ tầng, không retry khi `ValueError` family, hết deadline -> errored nếu user chọn). |
| `tests/test_outbox_publishing.py` | `RecordingWorkflowStarter` (`:21`), 8+ test của `PublishOutbox` (`:49-211`). | **Sửa**: bỏ `start_run`, test "requested trước cancel" (`:198`) đổi nghĩa (cancel với run chưa dispatch). |
| `tests/test_checklist_analyzer.py` | `PublishOutbox(outbox, RecordingWorkflowStarter(), ...)` (`:220,228,236,245`). | **Sửa** theo chữ ký mới của `PublishOutbox`. |
| `tests/test_telemetry.py` | `from infrastructure.workflows import temporal, temporal_worker` (`:24`); monkeypatch `temporal_worker.*` (`:177-186,237-249`) cho retention + `publish_forever(MagicMock(), Settings())` (`:247`). Có thể dùng `temporal.<...>` trong test promotion (`:260+`, chưa đọc hết). | **Sửa**: đổi import và chữ ký `publish_forever` (bỏ tham số `client`); test promotion lỗi (`test_a_failed_artifact_promotion_logs_the_error_class`) phải trỏ tới module mới. |
| `tests/test_artifact_retention.py` | `from infrastructure.workflows.temporal_worker import ArtifactExpiryStore` (`:10`). | **Sửa import** nếu module đổi tên; nếu giữ tên file `temporal_worker.py` thì không đổi (nhưng tên đó sẽ sai). |
| `tests/test_checklist_execution.py` | `Settings(temporal_max_concurrent_runs=...)` (`:235,239`). | Sửa khi đổi tên khoá. |
| `tests/test_clickhouse_log_reader.py` | fixture `service="auto-at-temporal-worker"` và `second.service == "temporal-worker"` (`:160,169`). Chỉ là **dữ liệu mẫu** kiểm `removeprefix`; không phụ thuộc tên service thật. | Không bắt buộc sửa; đổi tên cho nhất quán nếu rename service (rất rẻ). |
| `tests/test_observability_compose.py` | `_services("docker-compose.yml")["temporal"]["environment"]["LOG_LEVEL"] == "warn"` (`:144`). | **Sửa**: bỏ test (service `temporal` mất) hoặc đổi sang dịch vụ hạ tầng còn lại. Test `test_every_service_bounds_its_container_log_file` (`:120+`) tự co lại theo service. |
| `tests/test_qa_p13_review_guards.py:422` | chỉ là chuỗi anchor `"- Temporal workflow input and history;\n"` để dựng lại đoạn ADR-002-generated-test-authority từ file nháp PM (`plan/.../phase-13/pm-adr002-r1.md`, skip nếu thiếu). So sánh `docs/adr/002-generated-test-authority.md` với nháp. | **Đừng sửa ADR `002-generated-test-authority.md`** (nó là bản ghi lịch sử đã được user duyệt, và test bám theo từng chữ). Chỉ cần ghi chú trong ADR mới. |
| `scripts/run_agent_task_draft_e2e.py:55` | `LOG_CONTAINERS` có `"auto-at-ui-temporal-worker-1"` (tên container compose). | Sửa nếu rename service; nếu không rename thì giữ. Script đọc log container để chứng minh e2e; sai tên thì mất log, không fail. |
| `tests/test_vision_agent_loop.py:1193`, `tests/test_vision_live_persistence.py:452`, `tests/test_checklist_agent_rows.py:28` | import `vision_publisher` / `publish_vision_once`. | Không đổi (vision_publisher không dính Temporal). |
| `tests/test_rustfs_operation_storage.py:31`, `tests/test_codex_bridge_benchmark.py:83` | đọc text `docker-compose.yml` / `docker-compose.codex.yml`. | Chạy lại sau khi sửa compose; có thể vỡ nếu regex dựa trên thứ tự service (chưa kiểm). |
| `tests/test_playwright_worker_compose.py` | cần stack docker thật; mặc định skip. | Chạy ở phase live. |

Chỗ **chưa có test** hôm nay: hành vi worker chết (không có), `attempt>1` log `run.retry`, ghi `errored` khi hết retry (không có hành vi), `dispatch_test_run` toàn phần (chỉ có test lỗi promotion ở `test_telemetry.py`), `publish_forever` trong thành phần ghép với dispatch.

### 2g. Hạ tầng và tài liệu

**Compose chính** (`docker-compose.yml`):
- Service `temporal-worker` `:142-178` (entrypoint `uv run --no-sync python -m infrastructure.workflows.temporal_worker` `:177`; env `TEMPORAL_*` `:159-162`; `depends_on temporal` `:167-169`).
- `control-plane` (`:36-39` env `TEMPORAL_*`; `:56-57` `depends_on: temporal`). **API cũng set env Temporal nhưng không dùng**.
- `temporal-postgres` `:198-212`, `temporal` `:214-232`, `temporal-ui` `:234-245`, volume `temporal-postgres-data` `:333`.
- 3 overlay chỉ ghi đè service `temporal-worker`: `docker-compose.codex.yml:29` (`environment: *codex-producer`, bind spool), `docker-compose.agent-loop.yml:16` (`VISION_AGENT_LOOP_ENABLED`), `docker-compose.spool-volume.yml:41` (depends_on spool-init + volume). **Nếu giữ tên service, 3 file này không cần đổi.**
- `.env.example`: `:121-138` (khối "Temporal and durable workflow policy": `TEMPORAL_ENABLED..TEMPORAL_POSTGRES_PASSWORD`); nhắc tên service ở `:62`, `:85`. Cổng liên quan: 7233 (`TEMPORAL_PORT`), 8080 (`TEMPORAL_UI_PORT`).
- `pyproject.toml:21`, `uv.lock` (xoá `temporalio` và phụ thuộc bắc cầu của nó). Phải chạy `uv lock` (cần mạng, chưa chạy).
- `Dockerfile`/`docker-entrypoint.sh`: không nhắc Temporal.
- Volume/cổng: `temporal-postgres-data` chỉ dùng bởi `temporal-postgres` (`:206`); cổng 7233 và 8080 **không ai khác dùng** trong compose, `docs`, dashboard, scripts, test (đã grep). Port 8080 chỉ là mặc định của Temporal UI. Redis (`:247-260`, volume `redis-data`) **không được dùng bởi code** (xem phát hiện 2); chỉ `control-plane` `depends_on redis` và `docker-compose.yml:52`. Xoá Redis nằm ngoài phạm vi, nhưng nên báo user (Q9).

**Docs nhắc Temporal** (file: nội dung chính):
- `AGENTS.md:76` (mục "Boundaries requiring user direction" liệt kê "managed-vs-self-hosted Temporal deployment") và `:82` ("Temporal, database migrations, authentication... not yet implemented", đã **lỗi thời** cả phần migrations). `docs/code-standards.md:15` nhắc lại "Temporal". **Sửa `AGENTS.md` cần user duyệt** (`code-standards.md:5`).
- `README.md:27` (bảng stack "Workflow engine | Temporal"), `:57-59`, `:68`, `:143`, `:160`, `:304`, `:317`, `:324`, `:365`.
- `docs/operations.md:11`; `docs/architecture.md:12,30`; `docs/architecture-implementation.md:173,336`; `docs/system-flow.md:15,30`; `docs/system-flow.html:79`.
- ADR: `002-local-temporal-workflow-backend.md` (cần đánh dấu Superseded; **không xoá**), `005-proposed-deployment-and-tenant-isolation.md:18`, `029`, `038:82`, `040`, `041`, `044`, `047` (nhiều chỗ: Q10/Q11, bảng nơi lưu source `:166,184,199,339,345,505,517`), `049:56,75`, `051:15,53,67,72,90,158,166`. `002-generated-test-authority.md` (xem 2f, không sửa).
- Khác: `docs/claude-local-bridge.md:113,115`, `docs/codex-local-bridge.md:115,116,227,238` (truy vấn log `service = 'auto-at-temporal-worker'`, `:238` còn là LogQL Loki cũ), `docs/vision-agent-operations.md:183,295,299,362,582,634,655,666`, `docs/milestone/phase-03-durable-orchestration.md`, `docs/plans/**`, `docs/hoppscotch/*.json`, graphs `docs/graphs/{vision-exploration,checklist-upload,playwright-vision-worker,observability-logs,codex-bridge,vision-agent-loop,agent-task-draft}.md`. Nhiều file trong `plan/`, `benchmark/` là lịch sử, **không sửa**.
- Graph phải cập nhật bằng `hgraph rm/add/sync`: `temporal.py` (graph checklist-upload `:94`), `temporal_worker.py` + `test_temporal_worker_concurrency.py` (graph vision-exploration `:138,166`), file mới của dispatcher chưa có graph; đề xuất đưa vào `vision-exploration` hoặc lập graph mới `run-dispatch` (đề xuất tên) vì sau thay đổi đây là một cụm riêng (run dispatch + outbox lease). `definitions.py` chưa thuộc graph nào nên chỉ cần xoá file.

**Tên service `temporal-worker` đang được dùng ở**:
- compose: `docker-compose.yml:142`; overlay `codex:29`, `agent-loop:16`, `spool-volume:41`.
- log: `temporal_worker.py:238` đặt `service="auto-at-temporal-worker"`; `clickhouse.py:47,269` cắt tiền tố `auto-at-`; `observability/clickhouse/init.sql:13` cột `service` là chuỗi tự do (`LowCardinality(String)`, **không enum**), TTL 30 ngày (`:33`). `fluent-bit` không hardcode tên service (grep `observability/`: 0 kết quả); chỉ cần field `service` là string (`redact.lua:6`).
- test: `test_clickhouse_log_reader.py:160,169` (dữ liệu mẫu); `scripts/run_agent_task_draft_e2e.py:55` (tên container).
- docs: danh sách ở trên + comment ở `config.py:63`, `:159`; graph `vision-agent-loop.md:127`.
- Lệnh vận hành người dùng gõ: `docker compose logs -f temporal-worker` (`README.md:304`), `docker compose build ... temporal-worker` (`:68`), `stop ... temporal-worker` (`:143`).

### 2h. `temporal-postgres-data` và cổng 7233/8080

Chỉ `temporal-postgres` dùng volume (`docker-compose.yml:206`) và chỉ Temporal/UI dùng cổng. Không service khác, script, test, dashboard, tài liệu vận hành khác phụ thuộc. `README.md:160` nói "Export the Temporal or Redis volumes separately only when their own operational...": cần sửa. Xoá volume là thao tác phá huỷ dữ liệu lịch sử workflow 1 ngày; cần user chấp thuận trước khi chạy `docker compose down -v` (tôi không làm).

---

## 3. Phương án thay thế

Ladder đã áp dụng: tái dùng có sẵn, rồi stdlib, rồi dependency đã cài (`sqlalchemy`, `psycopg`, `anyio`, `tenacity`), rồi mới.

### Phương án A (khuyến nghị): Postgres outbox có claim + lease, vòng asyncio trong process worker hiện có

**Viết mới / tái dùng**
- Tái dùng: bảng `outbox_events` + idempotency unique (`models.py:672-682`), `FOR UPDATE SKIP LOCKED` (đã có ở `repositories.py:527`), `DispatchRun`/`RecordDeterministicResult`/`VerifiedArtifactPromotion`/`HttpPlaywrightTransport` nguyên xi (`runs.py:194-205,399-419`, `runners.py`), thân activity (`temporal.py:42-123` chuyển gần như nguyên khối vào một hàm thường), `HttpPlaywrightTransport.cancel` (`runners.py:83-103`), mẫu lease/fencing của Vision (chỉ mượn ý).
- stdlib: `asyncio` (task + `asyncio.Semaphore(N)`), `asyncio.to_thread`/`ThreadPoolExecutor(N)` (đã dùng ở `temporal_worker.py:231`), `random` cho jitter, `datetime`.
- dependency đã cài: `sqlalchemy` (UPDATE ... RETURNING), `psycopg`. Không thêm dependency; **gỡ** `temporalio`.
- Mới: (1) migration cột claim/lease (1.1); (2) 4 hàm repository: `claim_next_run_event(worker_id, lease_s)` (một câu `UPDATE ... WHERE id = (SELECT ... FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING`), `renew_lease`, `complete`, `release_for_retry(next_attempt_at, error_type)`; (3) lane dispatch: N task, mỗi task lặp `claim -> dispatch -> complete/release`, có task gia hạn lease mỗi `lease/3`; (4) bộ phân loại lỗi + backoff + deadline; (5) reaper tối thiểu: không cần task riêng vì `claim` đã nhặt lại dòng `lease_expires_at < now()`.

**Giữ hành vi thế nào**
- Retry chỉ cho lỗi hạ tầng: phân loại tường minh (`RunnerUnavailableError`, `ConcurrentRunUpdateError`, lỗi DB/mạng) retry với backoff `min(initial*2^(n-1), max)`, tối đa `max_attempts`; `ValueError` thuần/`RunStateError` coi là xong (đánh dấu published, không retry). Runner báo `failed` thì đã là kết quả bình thường, không retry (không đổi).
- Cancel: `CancelRun` không đổi. Event cancelled vẫn đi qua `PublishOutbox`, chỉ còn gọi HTTP `/cancel` (bỏ nửa Temporal). Dispatcher kiểm tra `DispatchRun` terminal trước khi gửi và ngay khi nhận kết quả; run đã `cancelled` thì `complete` luôn.
- Chống trùng: unique `idempotency_key` (có sẵn) + claim bằng `SKIP LOCKED` (không hai worker lấy cùng dòng) + lease (một dòng chỉ một chủ tại một thời điểm) + kiểm terminal có sẵn.
- Đồng thời: N = `max_concurrent_runs` (task + thread pool); cổng Playwright vẫn là lớp thứ hai.
- Deadline: `requested_at` (đã có trong payload, `runs.py:168`) + `run_deadline_seconds`; kiểm khi claim và khi quyết định retry; quá hạn thì dừng retry, (theo quyết định Q4) ghi `errored`. Đồng hồ này gồm cả thời gian chờ slot (giống `schedule_to_close`).
- Phục hồi worker chết: lease hết hạn thì dòng trở lại claim được. Có thể chọn lease ngắn (vd 60 s, gia hạn mỗi 20 s) nên phục hồi **nhanh hơn** Temporal hôm nay (600 s). Cái giá: nguy cơ chạy trùng trên Playwright (đã tồn tại) phải được xử lý riêng (Q8).
- Quan sát: `attempts`, `claimed_by`, `lease_expires_at`, `next_attempt_at`, `last_error` nằm ngay trong Postgres; activity event `dispatch` mỗi attempt (đã có `metadata.attempt`) đưa lên dashboard sẵn.

**Mất so với Temporal**: UI lịch sử 8080; durable timers tổng quát; replay/versioning workflow; tách hẳn server khỏi worker (nay là cùng một DB). Không mất tính năng nào mà code hiện dùng.

**File chạm** (ước tính): tạo 3-4 (migration, `run_dispatcher.py` hoặc tương đương, test mới x2); sửa ~10 (`models.py`, `repositories.py`, `ports.py`, `runs.py`, `config.py`, `temporal_worker.py` hoặc bản đổi tên, `docker-compose.yml`, `.env.example`, `pyproject.toml`, `uv.lock`); xoá 3 (`definitions.py`, `temporal.py` sau khi chuyển thân, `test_workflow_definitions.py`); sửa test ~7; docs ~15.
**Rủi ro**: trung bình. Rủi ro chính là đúng ở lease/retry (race giữa gia hạn và hết hạn, lease hết hạn trong lúc worker còn sống), và nguy cơ chạy trùng khi redelivery. Giảm bằng test khoá hành vi (fake clock) + chạy live trên stack local, kill -9 worker giữa run.

### Phương án B: lease trên chính hàng `test_runs`, run là đơn vị công việc (có trạng thái `running`)

- Thêm vào `test_runs`: `claimed_by`, `lease_expires_at`, `attempts`, `next_attempt_at`, `started_at`; ghi `status='running'` khi claim. Event `test.run.requested.v1` giữ chỉ làm idempotency/audit và được `mark_published` ngay khi run được ghi nhận (hoặc để `PublishOutbox` bỏ qua).
- **Được**: dashboard, API, log tab thấy "đang chạy / chờ / đang retry" từ bảng `test_runs` mà không cần join outbox; reaper là một truy vấn (`running` + lease hết hạn → `queued`); đáp ứng "trạng thái nằm trong Postgres, thấy được trên dashboard" tốt nhất.
- **Mất / giá**: chạm domain (`TestRun.start()`, `RunLifecycleStatus.RUNNING` thành thật), `repositories.py` (`list`, `save_result`, `cancel`), schema API `RunResponse` có thể phải thêm trạng thái; **đổi hành vi `cancel_queued`** (mục 2d) và mọi nơi lọc theo `queued` (`checklist_execution.py:195-210`, `checklist_resolve.py:330`, báo cáo `repositories.py:1427-1435`). Cần FE hiển thị trạng thái mới. `CancelRun` hiện sai-version-then-conflict (`ConcurrentRunUpdateError`): thêm `running` làm tăng cơ hội xung đột giữa cancel và claim.
- Mọi phần khác (retry, deadline, đồng thời, cancel) như A.
- **File chạm**: A + `domain/runs.py`, `routes/runs.py` (+schema), checklist x2, dashboard (số file chưa đo; FE ngoài khảo sát). **Rủi ro**: cao hơn A (đụng nhiều bề mặt đã có test).
- Khuyến nghị: làm A trước; B là phase sau nếu user muốn hiển thị `running` (câu hỏi Q5). Lưu ý A không ngăn B: cột lease nằm ở outbox, `running` có thể ghi thêm sau mà không đổi cơ chế claim.

### Phương án C: Redis làm hàng đợi (đã chạy sẵn trong stack)

- Redis hiện **không được code dùng** (`redis_url` chỉ khai báo), không có thư viện `redis`/`arq`/`rq` trong `uv.lock`. Dùng Redis nghĩa là thêm dependency mới (`redis` hoặc `arq`) và đưa **trạng thái dispatch ra ngoài Postgres**, trái outcome "Postgres vẫn là nguồn sự thật" và ràng buộc "không dependency mới nếu tránh được". Phải dựng thêm: đối soát outbox <-> Redis (mất message khi Redis restart không bật AOF; `redis-data` volume có nhưng cấu hình persistence chưa kiểm), visibility timeout, DLQ.
- Cái được: thông báo tức thì thay cho polling 1 s (nhưng `LISTEN/NOTIFY` của Postgres, `psycopg` đã cài, làm được mà không thêm dịch vụ).
- **Không khuyến nghị.** Ghi ra để so sánh trung thực.

### Phương án D (phụ trợ, kết hợp được với A): `LISTEN/NOTIFY` để đánh thức vòng dispatch

- Giảm độ trễ từ ~1 s xuống tức thì; bắt buộc có polling dự phòng. Thêm độ phức tạp (kết nối riêng, reconnect) đổi lấy ≤ 1 s; **không cần ở phase đầu**.

### So sánh nhanh

| | A: lease trên outbox | B: lease + `running` trên test_runs | C: Redis |
|---|---|---|---|
| Dependency mới | không | không | có (`redis`/`arq`) |
| Nguồn sự thật | Postgres | Postgres | Postgres + Redis |
| Thấy "đang chạy" | qua outbox (`claimed_by`) | qua `status=running` | khó |
| Chạm domain/API/FE | không | có | không |
| Phục hồi worker chết | lease hết hạn | lease hết hạn | visibility timeout (tự viết) |
| Số file ước tính | ~25 (code+docs) | ~35+ | ~25 + vận hành Redis |
| Rủi ro | trung bình | cao hơn | cao, trái ràng buộc |

---

## 4. Đề xuất chia phase (mỗi file thuộc đúng một phase)

Thứ tự nhằm giữ `main` chạy được sau mỗi phase: dispatch mới chạy song song với Temporal ở phase 3 rồi mới tắt Temporal ở phase 5.

**Phase 1: Schema và repository (nền)**
- tạo `migrations/versions/<id>_outbox_claim_lease.py`
- sửa `apps/control-plane/infrastructure/persistence/models.py` (`OutboxEventModel`)
- sửa `apps/control-plane/infrastructure/persistence/repositories.py` (`SqlAlchemyOutboxEventRepository`: claim/renew/complete/release)
- sửa `apps/control-plane/domain/ports.py` (`OutboxEventRepository` thêm phương thức; **chưa** động tới `WorkflowStarter`)
- tạo test repository claim/lease (tên đề xuất `tests/test_outbox_claim.py`)
- Gate: migration up/down trên DB tạm, test chạy, `alembic heads` còn 1 head. Không chạy migration lên DB thật khi chưa có lệnh.

**Phase 2: Lõi dispatch (logic, chưa nối vào process)**
- tạo `apps/control-plane/infrastructure/workflows/run_dispatch.py` (thân activity chuyển sang hàm thường, bộ phân loại lỗi, backoff, deadline, vòng claim, gia hạn lease)
- sửa `apps/control-plane/config.py` (thêm khoá mới **và** bỏ luôn khoá kết nối Temporal + `temporal_enabled`; đây là phase duy nhất sở hữu `config.py`. Các khoá policy cũ đổi tên/giữ theo Q11. Việc bỏ khoá không làm vỡ Temporal Worker còn chạy ở phase 3 vì chỉ `temporal_worker.py` đọc chúng; nếu cần song song (Q1) thì giữ khoá kết nối tới phase 5 và phase 5 là chủ `config.py`, khi đó phase 2 không chạm file này)
- tạo `tests/test_run_dispatch.py` (retry/không retry, deadline, cancel trước và giữa lúc chạy, lease hết hạn, trùng, đồng thời, giả lập đồng hồ)
- Gate: test mới xanh, test cũ vẫn xanh (chưa đụng Temporal).

**Phase 3: Nối vào worker và tách `PublishOutbox` khỏi Temporal**
- sửa `apps/control-plane/application/runs.py` (`PublishOutbox` bỏ `start_run`, `cancel_run` qua port mới nhỏ)
- (`domain/ports.py` đã thuộc phase 1, gồm cả việc thay `WorkflowStarter` bằng port chỉ có `cancel_run`; phase 3 chỉ sửa các caller.)
- sửa `apps/control-plane/infrastructure/workflows/temporal_worker.py` (chạy lane dispatch mới cạnh publisher; chưa xoá Temporal Worker nếu muốn chạy song song, hoặc cắt hẳn: quyết định ở Q1)
- sửa `tests/test_outbox_publishing.py`, `tests/test_checklist_analyzer.py`, `tests/test_telemetry.py`, `tests/test_temporal_worker_concurrency.py`, `tests/test_temporal_cancellation.py` (viết lại)
- Gate: toàn bộ `uv run pytest` + `ruff` xanh; chưa gỡ dependency.

**Phase 4: Xác minh sống trên stack local (không production)**
- Không có file sản phẩm. Chạy: một run pass/fail; hủy khi `queued` và khi đang chạy; `docker kill` process worker giữa run rồi xem lease hết hạn và run hoàn tất đúng một lần; Playwright down thì retry rồi ghi kết quả đúng chính sách; `ASK`: cần quyền chạy docker (mục NEEDS_PERMISSION của phiên chính). Báo cáo QA riêng.

**Phase 5: Gỡ Temporal khỏi stack và code**
- xoá `apps/control-plane/infrastructure/workflows/definitions.py`, `temporal.py`, `tests/test_workflow_definitions.py`
- sửa `docker-compose.yml` (bỏ `temporal`, `temporal-ui`, `temporal-postgres`, volume, env, `depends_on`; sửa command nếu đổi module)
- sửa `.env.example`, `pyproject.toml`, `uv.lock` (`uv lock`)
- sửa `tests/test_observability_compose.py`, `tests/test_checklist_execution.py` (nếu đổi tên khoá), `tests/test_artifact_retention.py` (nếu đổi tên module)
- Gate: `uv run ruff check .`, `uv run pytest`, `docker compose config` hợp lệ cho cả 4 file, `hgraph check`.

**Phase 6: Tài liệu, ADR, graph**
- tạo `docs/adr/053-postgres-run-dispatch.md` (thay ADR-002-local-temporal; ghi nghĩa mới của `published_at`, lease, phân loại lỗi)
- sửa `docs/adr/002-local-temporal-workflow-backend.md` (đánh dấu Superseded)
- sửa `README.md`, `docs/operations.md`, `docs/architecture.md`, `docs/architecture-implementation.md`, `docs/system-flow.md`, `docs/system-flow.html`, `docs/vision-agent-operations.md`, `docs/claude-local-bridge.md`, `docs/codex-local-bridge.md`, `docs/adr/005`, `docs/graphs/*` liên quan; `AGENTS.md:76,82` và `docs/code-standards.md:15` **chỉ khi user duyệt**
- cập nhật graph: `hgraph rm checklist-upload temporal.py`, `hgraph rm vision-exploration temporal_worker.py` (nếu đổi tên), `hgraph add` file mới, `hgraph sync --apply`, `hgraph check` (không `--changed`).
- Không sửa: `docs/adr/002-generated-test-authority.md`, `plan/**`, `benchmark/**` (lịch sử; test `test_qa_p13_review_guards.py` đang bám text).

**Phase 7 (tuỳ chọn, tách riêng): đổi tên service/module** (mục 5).
**Phase 8 (tuỳ chọn): UI hiển thị attempt/last_error trên dashboard** (FE, ngoài be-developer).
**Phase 9 (tuỳ chọn): Playwright worker chặn `/execute` trùng `run_id` đang chạy** (TS, `workers/playwright/src/server.ts`).

Mỗi file nằm đúng một phase: `ports.py` ở phase 1, `config.py` ở phase 2 (hoặc phase 5 nếu chọn chạy song song theo Q1), `runs.py` ở phase 3. Phase 7 (đổi tên, nếu chọn) sở hữu riêng các file chỉ đổi vì tên: overlay compose x3, `scripts/run_agent_task_draft_e2e.py`, `tests/test_clickhouse_log_reader.py`; riêng `docker-compose.yml` và các docs đã thuộc phase 5/6, nên nếu đổi tên thì **gộp phần compose chính và docs vào phase 5/6** thay vì phase 7. Điểm này leader chốt khi lập kế hoạch; nó phụ thuộc Q10.

---

## 5. Có đáng đổi tên service `temporal-worker` không

Sau thay đổi, process này làm: outbox publisher cho 6 loại event, dispatch run, retention artifact, retention vision debug. Cái tên `temporal-worker` sẽ **nói sai** sự thật, và đã sai một phần (nó chạy cả Vision/Codex/triage).

Giá của việc đổi (liệt kê, chưa đổi gì):
- Compose: 1 service + 3 overlay (`docker-compose.yml:142`, `codex:29`, `agent-loop:16`, `spool-volume:41`), command module path `docker-compose.yml:177`.
- Tên container `auto-at-ui-temporal-worker-1` trong `scripts/run_agent_task_draft_e2e.py:55`.
- Log: giá trị `service` đổi (`temporal_worker.py:238`). ClickHouse giữ dòng cũ `auto-at-temporal-worker` tối đa **30 ngày** (`init.sql:33`), mọi truy vấn cần `service IN ('auto-at-temporal-worker','auto-at-<mới>')` trong thời gian chuyển. Log tab/`session_logs` lọc theo `session_id`/id chứ không theo service cố định (suy luận từ graph observability-logs; cần BE/FE xác nhận), nên ít rủi ro. Fluent-bit/redact không phụ thuộc tên.
- Test: `test_clickhouse_log_reader.py:160,169` (dữ liệu mẫu), `test_artifact_retention.py:10`, `test_telemetry.py:24`, test concurrency (đã viết lại ở phase 3).
- Docs: ~12 file có tên service (xem 2g), `config.py:63,159`, graph `vision-agent-loop.md:127`, câu lệnh trong README/operations người dùng đang gõ (`logs -f temporal-worker`, `build ... temporal-worker`).
- Env: `.env`/`.env.example` không phụ thuộc tên service. Overlay `*codex-producer`... là anchor YAML, không phụ thuộc.

Ý kiến: **đáng đổi, nhưng tách thành phase riêng sau khi dispatch mới đã chạy ổn** (phase 7). Làm cùng lúc với phase 3 và 5 làm diff khó review (đổi tên + đổi hành vi) và cắt khả năng revert từng phần. Tên đề xuất: `job-worker` (module `infrastructure/workflows/job_worker.py`; thư mục `workflows/` cũng mất nghĩa, nhưng đổi thư mục thêm ~10 file import, hgraph và 2 graph, **không đề xuất đổi thư mục** ở plan này). Nếu user chọn giữ tên cũ ở plan này: chấp nhận được, ghi rõ trong ADR-053 và README; nhưng tên sẽ nói sai lâu dài.

---

## 6. Câu hỏi cần user quyết (tôi không tự quyết)

- **Q1. Cắt hẳn hay chạy song song?** Chuyển dispatch từ Temporal sang cơ chế mới một lần (đơn giản, tắt Temporal ngay phase 3/5) hay có cờ để chạy song song một thời gian? Tôi nghiêng về cắt hẳn vì song song hai bên cùng dispatch một run gây trùng; nếu muốn song song thì phải có cờ chọn bên (khoá mới, thêm file).
- **Q2. Chọn phương án A hay B?** A: lease trên outbox, không đổi domain/API. B: thêm trạng thái `running` thật trên `test_runs` (đổi `cancel_queued`, dashboard). Khuyến nghị A trước.
- **Q3. Phân loại "lỗi hạ tầng":** (a) giữ đúng hành vi hôm nay (mọi lỗi trừ `ValueError` trơn đều retry, gồm cả `RunStateError`, `RunNotFoundError`, `ValidationError`), hay (b) tường minh: chỉ `RunnerUnavailableError`, `ConcurrentRunUpdateError`, lỗi DB/mạng retry; mọi lỗi `ValueError`-family và `LookupError` không retry? Prompt nói "retry chỉ cho lỗi hạ tầng": (b) khớp ý định, (a) khớp hành vi. Tôi khuyến nghị (b) và ghi trong ADR.
- **Q4. Khi hết retry hoặc quá deadline, run có được ghi `errored` (kèm lý do an toàn, vd `runner_unavailable`/`dispatch_deadline_exceeded`) không?** Hôm nay run kẹt `queued` mãi. Ghi `errored` là thay đổi hành vi có ích nhưng nó **tạo verdict không do runner quan sát**, trái `AGENTS.md:12` ("must not silently pass failures") nếu hiểu rộng; với `errored` thì không phải pass nên hợp lý, nhưng cần user xác nhận vì `RecordDeterministicResult` hiện chỉ nhận kết quả từ runner (`domain/runs.py:~75-88`: "only an observed runner result sets its verdict", `TestRun` docstring). Có thể cần một đường riêng `fail_dispatch(run, reason)` không tạo `TestExecutionResult` giả.
- **Q5. Có muốn trạng thái `running` thật không** (kéo theo B) và chấp nhận đổi `cancel_queued`? Hay giữ "mọi run chưa xong đều `queued`" cho plan này?
- **Q6. Quan sát thay Temporal UI:** đủ rồi nếu `attempts/last_error/claimed_by` nằm trong Postgres và có activity event mỗi attempt, hay cần màn hình dashboard/log tab riêng cho hàng đợi dispatch (FE)?
- **Q7. Giữ `source="workflow"` trong activity event** (khuyến nghị, không đổi contract) hay đổi sang `"dispatcher"` (cần sửa `domain/activity.py:12`, `test_activity.py`, dashboard nếu lọc theo source)?
- **Q8. Chạy trùng trên Playwright khi redeliver sau worker chết:** chấp nhận như hôm nay (đã có sẵn, chưa ai xử lý) hay thêm bước chặn `/execute` trùng `run_id` đang chạy phía worker TS (phase 9, đổi `server.ts`)? Lưu ý prompt đặt "không đổi logic vision/checklist/retention" nhưng không cấm sửa Playwright worker; cần user nói rõ.
- **Q9. Redis chưa được dùng:** giữ nguyên, hay đưa việc gỡ Redis vào kế hoạch này? (Khuyến nghị: ngoài phạm vi, chỉ ghi nhận.)
- **Q10. Đặt tên và phạm vi đổi tên service/module** (mục 5): đổi ở plan này (phase 7) hay để lại? Tên đề xuất `job-worker`.
- **Q11. Tên khoá env mới:** bỏ tiền tố `TEMPORAL_` (vd `RUN_DISPATCH_*`) là breaking với `.env` thật của người dùng (`.env` tồn tại; tôi không đọc nó). Chấp nhận đổi tên hay giữ `TEMPORAL_MAX_CONCURRENT_RUNS` và các khoá policy với tên cũ cho tới khi dọn?
- **Q12. Sửa `AGENTS.md:76,82` và `docs/code-standards.md:15`:** cần user duyệt (file nói rõ). Dòng 82 đã lỗi thời (migrations đã có); sửa gộp hay chỉ bỏ chữ Temporal?
- **Q13. Phạm vi lease mặc định:** chọn lease ngắn (60 s + gia hạn) hay dài bằng `activity_timeout` (600 s, giống hôm nay)? Ngắn phục hồi nhanh nhưng tăng nguy cơ chạy trùng nếu process bị treo mà chưa chết.

---

## 7. Giới hạn của khảo sát này

- Không chạy test, không truy vấn DB, không đụng container (theo yêu cầu). Số dòng `outbox_events` chưa đo; hành vi `WorkflowIDReusePolicy` mặc định lấy từ hiểu biết về Temporal, chưa chạy kiểm; kiểm bằng cách đọc code SDK chỉ xác nhận phần `type = class name`.
- Không đọc nội dung `.env` (có thể chứa khoá).
- Chưa đọc hết `tests/test_telemetry.py` từ dòng 260 trở đi và chưa mở `tests/test_rustfs_operation_storage.py:31`, `tests/test_codex_bridge_benchmark.py:83` để biết chúng có vỡ khi bỏ service hay không; đánh dấu "chạy lại sau khi sửa compose".
- Chưa kiểm FE dashboard có hiển thị trạng thái run `running` hay không (thuộc FE).
