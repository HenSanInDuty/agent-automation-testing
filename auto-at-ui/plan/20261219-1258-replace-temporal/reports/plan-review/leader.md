STATUS: FAIL

# Soi plan `replace-temporal` (leader, chỉ đọc)

VERDICT: FAIL (10 BLOCKING). Phần lớn là lỗ hổng thiết kế hoặc thứ tự bắt được ngay trên giấy; sửa plan xong là cook được.

## BLOCKING

B1. `phase-03:24,36,75` (và `phase-04:26`) — `publish_forever` vẫn đọc khoá `temporal_*` sau phase 3.
`temporal_worker.py:154` có `await asyncio.sleep(settings.temporal_outbox_poll_interval_seconds)`, nằm ngoài `try`. Phase 3 viết "temporal_worker.py không còn đọc chúng" (`:36`) nhưng mục sửa `temporal_worker.py` (`:24`) không nói đổi dòng này; tiêu chí xong (`:75`) chỉ grep `temporalio|temporal_address|TemporalWorkflowStarter`, không bắt được `temporal_outbox_poll_interval_seconds`. Phase 4 xoá khoá đó khỏi `config.py` thì `publish_forever` ném `AttributeError`, task chết lặng, process vẫn sống: triage/report/vision/checklist ngừng nhận event. Chuỗi log `temporal_worker.py:143` ("published to Temporal") cũng làm AC 1 (grep -i temporal) đỏ.
Sửa: phase 3 ghi rõ `publish_forever` dùng `settings.run_dispatch_poll_interval_seconds` và sửa chữ log; thêm tiêu chí phase 3: `grep -rn "temporal_" apps tests scripts` chỉ còn `config.py`; phase 4: trống. `main()` phải `asyncio.wait(..., FIRST_COMPLETED)` rồi huỷ phần còn lại để một task chết thì process thoát và docker khởi động lại (hiện `await build_worker().run()` đóng vai đó, `temporal_worker.py:244`).

B2. `phase-01:82` ("Giữ `list_unpublished` nguyên") và `phase-03:22,47` — dòng requested nằm trong `list_unpublished` suốt thời gian chờ/chạy.
`list_unpublished` (`repositories.py:521-528`: `ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED`) được `PublishOutbox` (`runs.py:450`) và `publish_vision_once` (`vision_publisher.py:21`) gọi. Từ phase 3, dòng `test.run.requested.v1` chỉ có `published_at` khi run xong (lane), nên ở lại trong 100 dòng đầu lâu hơn hẳn trước (trước đây `start_run` đánh dấu ngay). Hai hậu quả:
(a) Backlog từ 100 run trở lên đẩy event triage/report/vision/checklist ra khỏi 100 dòng đầu, các lane đó đói.
(b) Transaction của `PublishOutbox` giữ `FOR UPDATE` trên các dòng requested trong lúc `await` handler (vision/checklist model chạy nhiều phút, khảo sát mục 0.7). `renew_lease`/`complete`/`release_for_retry` là UPDATE theo id, không `SKIP LOCKED`, nên chờ khoá; lease hết hạn thì bị nhận lại và gửi trùng. `claim` (SKIP LOCKED) thấy 0 dòng, AC 2 (dưới 10 s) vỡ mỗi khi có event khác đang xử lý.
Sửa: phase 1 thêm điều kiện loại `event_type = 'test.run.requested.v1'` vào `list_unpublished` (SQL, kèm test hồi quy "không trả requested, vẫn trả loại khác"); sửa câu `:82`. Phase 3 khi đó bỏ được `event_order` sắp requested trước cancelled (`runs.py:445-452`) và nhánh requested.

B3. `phase-02:39,47,71` — activity event theo từng lần thử mất khi lỗi (AC 4 không thể đúng theo thiết kế đã viết).
Plan giữ "một transaction" gồm event `dispatch/running` có `metadata.attempt`. `transactional_session` rollback khi có exception (`session.py:36-38`), nên khi `RunnerUnavailableError` bay ra từ `DispatchRun` thì event của lần thử đó bị rollback (đúng như `temporal.py:55-70` hôm nay). AC 4 (`plan.md:49`) và test `phase-02:71` ("activity event metadata.attempt 1, 2, 3") sẽ đỏ.
Sửa: ghi event `dispatch/running` trong transaction riêng, commit trước (ngắn); phần còn lại (DispatchRun, promotion, RecordDeterministicResult, `completed`, triage/report) giữ một transaction. Ghi vào phase 2.

B4. `phase-02:38` (và `phase-03:40-44`) — gia hạn lease chạy trên event loop dùng chung với code đồng bộ chặn lâu.
`cancel_run` hiện gọi `urlopen` đồng bộ trong `async def` (`temporal.py:170`, timeout 90 s ở `runners.py:97`), và `PublishOutbox` chạy trong cùng loop với task gia hạn lease. Playwright worker treo lúc huỷ thì loop đứng tới 90 s, dài hơn lease 60 s: lease hết trong khi lần thử vẫn chạy, bị nhận lại, `/execute` gửi trùng, vi phạm AC 8 ("đúng một lần"). Các DB call đồng bộ của handler cũng chặn loop ngắn.
Sửa: `RunCanceller` gọi `await asyncio.to_thread(transport.cancel, run_id)`; hoặc chạy renewer trong thread riêng. Thêm test "loop bị chặn không làm mất lease" (ít nhất cho đường huỷ).

B5. `phase-03:22-24,26,32` — không phase nào sở hữu cài đặt `RunCanceller`.
`TemporalWorkflowStarter.cancel_run` (`temporal.py:161-170`) bị xoá cùng `temporal.py`; phase 3 thu hẹp port thành `RunCanceller` nhưng không nói lớp cài đặt nằm ở file nào. `run_dispatch.py` thuộc phase 2 (phase 2 không liệt kê lớp này; phase 3 không có nó trong "Sửa"; `plan.md:72-76` không khai ngoại lệ). Test viết lại ở `phase-03:26` cần nó. Ngoài ra `phase-03:22` nói "bỏ tham số `workflows`" nhưng vẫn gọi `cancel_run` qua port, trong khi mọi nơi gọi truyền theo vị trí (`test_checklist_analyzer.py:220,228,246`, `test_outbox_publishing.py:172-193`).
Sửa: phase 2 thêm `HttpRunCanceller` vào `run_dispatch.py` (kèm test); phase 3 ghi tham số thứ hai của `PublishOutbox` giữ nguyên vị trí, đổi tên `canceller: RunCanceller`.

B6. `phase-05:28-37,55` — grep bước 3 không thể sạch.
`.env.example:62` và `:85` còn chữ `temporal-worker` (đã grep). Phase 4 chỉ sửa `:121-138`; phase 5 "Cấm mọi file khác" và không liệt kê `.env.example`, nhưng bước 3 grep `.env.example` phải trống.
Sửa: thêm `.env.example` (`:62`, `:85`) vào "Sửa" của phase 5 và vào ngoại lệ `plan.md` (phase 4 và 5 cùng sở hữu).

B7. `phase-04:26` — "xoá 9 khoá `temporal_*` `:176-188`" sai về số và về dải.
Thực tế có 11 khoá `temporal_*` (`config.py:176-180,183-188`), và `:181` `artifact_retention_cleanup_interval_seconds` nằm giữa dải, đang được `expire_artifacts_forever` đọc (`temporal_worker.py:187`). Xoá cả dải sẽ xoá nhầm khoá này, job retention ném `AttributeError`.
Sửa: liệt kê đúng 11 tên (`enabled, address, namespace, task_queue, outbox_poll_interval_seconds, max_concurrent_runs, activity_timeout_seconds, run_deadline_seconds, retry_initial_interval_seconds, retry_maximum_interval_seconds, retry_maximum_attempts`), ghi "giữ `:181`".

B8. `phase-02:38-44,62` — bảng phân loại lỗi không đóng.
(a) Exception ngoài hai nhóm (AttributeError, TypeError, RuntimeError lạ, lỗi SQLAlchemy không phải mạng) không có nhánh: task của lane chết (số slot giảm lặng lẽ) hoặc dòng bị nhận lại mãi tới deadline; trái "không bao giờ kẹt" (`plan.md:30`).
(b) `fail_dispatch` từ chối run đã `cancelled/passed/failed` (`phase-01:98`) thì ném ra trong lane thay vì kết thúc event.
(c) Lỗi DB ở chính `claim`/`complete`/`release_for_retry` không có chỗ bắt.
(d) `phase-02:44` xếp mọi `ValueError` vào `dispatch_rejected`, còn `:62` nói `ValueError` "a terminal run cannot ..." là "xong"; hai chỗ mâu thuẫn và chỉ phân biệt được bằng so chuỗi thông điệp (`runs.py:203,413`).
Sửa: vòng lặp mỗi task có `try/except Exception` ngoài cùng (log `error_type`, ngủ `poll_interval`, không chết); exception lạ thì `fail_dispatch(dispatch_rejected)`; `fail_dispatch` trên run đã terminal thì coi xong và `complete`; với mọi `ValueError`, đọc lại run: đã terminal thì `complete`, chưa thì `dispatch_rejected` (không so chuỗi). Thêm test cho exception lạ và "run bị huỷ giữa lúc hết retry".

B9. `phase-01:17,39` — đường dẫn migration sai.
`apps/control-plane/migrations/versions/` không tồn tại; migration nằm ở `migrations/versions/` (gốc repo; `b3c4d5e6f7a8_add_test_run_created_at.py` ở đó; head `e2a4c6d8f0b1` đúng, không file nào lấy nó làm `down_revision`). Dòng "xem thư mục chứa b3c4..." chỉ là lời né.
Sửa: ghi `migrations/versions/<12 hex>_outbox_claim_lease.py`.

B10. `plan.md:72-76` — thiếu ngoại lệ "một file hai phase".
Chưa khai: `infrastructure/workflows/temporal_worker.py` (P3 sửa, P5 đổi tên), `tests/test_temporal_cancellation.py` và `tests/test_temporal_worker_concurrency.py` (P3 viết lại, P5 đổi tên), `tests/test_telemetry.py` (P3, P5), `tests/test_observability_compose.py` (P4, P5), `.env.example` (P4, P5 sau B6). Chỉ là khai báo, nhưng mỗi phase ghi "Cấm: mọi file khác" nên agent cook sẽ tự mâu thuẫn.

## CẦN USER QUYẾT

NEEDS_USER_INPUT
- chuyện: run đang `queued` mà event `test.run.requested.v1` đã có `published_at` (do code cũ đẩy sang Temporal) sẽ kẹt `queued` vĩnh viễn sau lúc cắt (K2: cắt hẳn, không di trú). Trái Outcome 3 "không bao giờ kẹt queued" với dữ liệu cũ, và phase 7 đòi chạy trên DB local có dữ liệu cũ (`phase-07:62`).
- lựa chọn: (1) để nguyên, ghi vào ADR-053 như nợ; (2) một lệnh một lần ở phase 4 do phiên chính chạy trên DB local: `UPDATE outbox_events SET published_at=NULL WHERE event_type='test.run.requested.v1' AND payload->>'run_id' IN (SELECT id::text FROM test_runs WHERE status='queued')` để lane nhận lại (run quá deadline ra `errored dispatch_deadline_exceeded`). Tôi nghiêng về (2): đúng Outcome 3 và rẻ.
- chưa chạy gì, chỉ nêu.

## Kiểm qa/owner

- P1 required (DB) đúng. P4 required (compose, uv.lock, chạy sống) đúng. P7 required (cuối) đúng. Owner đều be-developer, không phase nào đủ điều kiện junior (P1 đổi schema, P3-P6 trên 5 file) đúng.
- Theo chữ luật "đụng contract thì required": P2 thêm 8 khoá env mới, P5 đổi tên service và giá trị `service` của log (contract vận hành) mà đều `skip`. Chấp nhận được vì QA P4 chạy sống mọi khoá `run_dispatch_*` và P7 chạy lại sau đổi tên; nếu muốn đúng chữ luật thì đưa user. Không chặn.

## Mục "đưa user" (đụng phần user đã yêu cầu, không đề nghị cắt)

- Phase 5 (đổi tên `temporal-worker` thành `job-worker`) kéo theo 3 file đổi tên, 4 compose, 3 test, script và nhiều chỗ tài liệu; chi phí user đã nhận (K4). Dòng log cũ mang `auto-at-temporal-worker` còn tới 30 ngày (đã ghi ở `phase-05:41`, đúng).
- `AGENTS.md:76,82` và `docs/code-standards.md:15` (K5): plan giữ đúng phạm vi hai hunk.
- Đường `errored` (K1): run `errored` với `result = NULL` không có chỗ lưu lý do ngoài activity event. API/checklist chịu được `result=None` (run huỷ vốn vậy: `routes/runs.py:200,225,318`, `checklist_execution.py:81-84,222`) nên không vỡ; dashboard sẽ hiện `errored` không kèm lý do. Đó là hệ quả của "không thêm cột" đã chọn.

## NOTE / shrink (một dòng mỗi phát hiện, không chặn)

- phase-02:60 (khoá `run_dispatch_lease_renew_seconds` và validator): shrink: luồng ở `:36` đã nói "gia hạn mỗi lease/3"; bỏ khoá và validator, dùng `lease/3`.
- phase-01:28,32,114 (index một phần, nhánh `CONCURRENTLY`, EXPLAIN 10 000 dòng): yagni: `ix_outbox_events_unpublished(published_at)` đã có (`models.py:674`) và số dòng `published_at IS NULL` nhỏ; claim dùng nó rồi lọc theo `event_type`. Bỏ index mới cùng nhánh CONCURRENTLY và EXPLAIN; vẫn đo `outbox-size.md`.
- phase-06:26 (ghi chú vào 9 ADR 005, 029, 038, 040, 041, 044, 047, 049, 051): delete: user chỉ duyệt AGENTS/code-standards (K5); AC 1 đã cho phép ADR lịch sử nằm trong allowlist. Chỉ giữ ADR-002-local-temporal (Superseded) và ADR-053.
- phase-04:67-68 (hai test mới): delete: bài test `Settings` không còn `temporal_*` (grep ở B1 đã chặn); giữ một assert compose.
- phase-04:26 (`test_infrastructure_services_do_not_log_at_info`, `test_observability_compose.py:142-144`): delete: bỏ service `temporal` thì hàm chỉ còn comment; xoá hẳn hàm thay vì "bỏ phép kiểm".
- phase-07:41-45 (chạy lại mọi AC 2-8, 10): shrink: `phase-07:60` đã chỉ ra AC 8 và AC 10 là chỗ đổi tên có thể làm hỏng; chạy lại AC 2, 8, 10 cùng AC 1, 9, 11-13 là đủ.
- phase-01:54: `last_error=NULL?` còn là câu hỏi mở trong pseudocode; chốt "không đụng `last_error` khi claim, xoá khi `complete`".
- phase-01 (model): `OutboxEventModel` cần khai 6 cột; nếu fixture dựng bằng `create_all` và vẫn giữ index mới thì phải khai `Index` trong `__table_args__`.
- phase-02:35 và phase-03:43: `run_forever(stop)` và `DispatchLane(settings).run_forever()` chữ ký lệch; chốt một dạng. `phase-03:71` "4 task nền" cần fake lane huỷ được.
- phase-02 (thiếu): hết lease khi thread vẫn chạy; "kiểm lease còn hiệu lực khi ghi" (`:93`) chỉ làm được nếu kiểm trong cùng transaction (SELECT `claimed_by`, `lease_expires_at` của dòng outbox trước `RecordDeterministicResult`); nếu không thì dựa vào `RecordDeterministicResult` idempotent (`runs.py:200-203`). Chọn một và nói rõ.
- phase-02 (thiếu): `requested_at` thiếu hoặc sai định dạng trong payload (dòng cũ): dùng `created_at` của outbox làm dự phòng; plan chưa nói (`temporal.py:35-36` cũng chấp nhận None).
- phase-02/06: `temporal_activity_timeout_seconds` (600 s mỗi lần thử) bị bỏ lặng lẽ; lần thử vẫn bị chặn bởi timeout transport 90 s (`runners.py:31`) nên không kẹt; ghi vào ADR-053 như thay đổi có chủ ý.
- phase-03:27,70: test hiện có `test_deferred_v4_vision_does_not_get_marked_published_or_block_run_dispatch` dùng requested event làm "run dispatch"; cần viết lại, không chỉ "bỏ `start_run`".
- phase-05:34: `test_clickhouse_log_reader.py:169` assert `second.service == "temporal-worker"` (đã bỏ tiền tố `auto-at-`), không phải `auto-at-temporal-worker`; sửa thành `"job-worker"` (grep ở `:55` bắt được).
- AC 1 (`plan.md:46`): `.env` thật có 13 dòng `TEMPORAL_*` và không nằm trong danh sách loại trừ; `reports/phase-06/grep-and-allowlist.md` phải ghi `.env` kèm lý do "của user, phase 4 bước 5"; `tests/test_qa_p13_review_guards.py:422` cũng vậy.
- basedpyright có trong dev deps (`pyproject.toml:27`); thêm 4 phương thức vào Protocol `OutboxEventRepository` làm các fake test (`InMemoryOutbox`, các lớp `Outbox` trong test) không còn thoả Protocol về kiểu; plan chỉ kiểm `ruff`. Chạy `basedpyright` trên file sửa nếu repo đang dùng.

## Đã kiểm (bằng lệnh/đọc thật)

- Đọc nguyên văn plan.md và 7 phase; đối chiếu `runs.py:150-230,380-490`, `ports.py:335-375`, `repositories.py:375-470,500-550`, `config.py:150-210`, `temporal_worker.py` (cả file), `temporal.py`, `definitions.py`, `runners.py:23-105`, `session.py:28-40`, `vision_publisher.py`, `domain/runs.py`, `models.py:665-690`, compose, `.env.example`, `tests/test_observability_compose.py`, `tests/test_telemetry.py:170-300`, `tests/test_outbox_publishing.py`.
- `file:line` trong plan còn đúng: `runs.py:425-489` (class ở `:422`, `:455,487` đúng), `ports.py:346-363`, `repositories.py:521-548`, `config.py:176-193`, `:63`, `:159`, `models.py:672-682`, `temporal.py:42-123`, `checklist_repository.py:381`, `repositories.py:1427`, compose `:36-39,56,159-162,168,177`, overlay `:29/:16/:41`, `test_checklist_execution.py:235,239`, `test_telemetry.py:24,177-186,237-249`, `test_clickhouse_log_reader.py:160,169`, `scripts/run_agent_task_draft_e2e.py:55`. Sai: đường migration (B9) và "9 khoá" (B7).
- `grep -rIil temporal` toàn repo (loại các thư mục AC 1): tập file khớp đúng danh sách các phase 3-6 cộng lịch sử (ADR-002-generated-test-authority, milestone, plans, hoppscotch), `.env`, `tests/test_qa_p13_review_guards.py`; ngoài phạm vi các phase chỉ có `.env.example:62,85` (B6). `grep` `temporalio` và import `infrastructure.workflows.(temporal|definitions)` trong `apps tests scripts`: chỉ ở `definitions.py`, `temporal.py`, `temporal_worker.py` và các test đã liệt kê (`test_temporal_cancellation`, `test_workflow_definitions`, `test_telemetry:24`, `test_artifact_retention:10`, `test_temporal_worker_concurrency`): phase 3 phủ đủ.
- `temporal_*` trong `apps tests scripts`: đọc bởi `temporal_worker.py` (`:154,225-228,239`), `temporal.py`, `config.py:192` (phase 2 đổi), `test_checklist_execution.py:235,239` (phase 2), `test_temporal_worker_concurrency.py` (phase 3). Không nơi nào khác đọc `temporal_enabled` (cờ chết, đúng như khảo sát).
- Thứ tự 2, 3, 4: P2 không xoá khoá cũ và đổi `checklist_deadline_seconds` sang khoá mới (test `:235,239` đổi cùng phase, đúng); P3 xoá `temporal.py`/`definitions.py` khi đã đổi mọi import (đủ, trừ B1/B5); P4 xoá khoá thì vỡ ở `temporal_outbox_poll_interval_seconds` và `artifact_retention_cleanup_interval_seconds` (B1, B7). `Settings` có `extra="ignore"` (`config.py:14`): `.env` còn `TEMPORAL_*` không làm sập (đúng như plan nói).
- Graph: `vision-exploration.md:138,166,301,315` và `checklist-upload.md:94` đúng như P3/P5 mô tả; không graph nào liệt kê `test_workflow_definitions.py` hoặc `test_temporal_cancellation.py`, nên `hgraph rm` ở P3 chỉ cần `temporal.py`.
- Ports/fake: fake test (`InMemoutbox` ở `test_outbox_publishing.py:9`, `test_create_run.py:20`) chỉ cài `append/list_unpublished/mark_published`; Protocol mở rộng ở P1 chỉ lệch kiểu (xem NOTE basedpyright), không lệch lúc chạy vì chỉ lane mới gọi 4 phương thức mới.
- Fixture Postgres: các test hiện có dùng `127.0.0.1:55437` và skip khi vắng (`tests/vision_trace_fixtures.py:25`), khớp "Ghi chú môi trường" của plan.
- Không chạy test, không docker, không sửa file nào ngoài báo cáo này.
