---
phase: 1
title: "Schema và repository claim/lease"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: []
---

## Mục tiêu

Thêm nền lưu trữ cho hàng đợi dispatch: 6 cột trên `outbox_events`, bốn thao tác claim/gia hạn/hoàn tất/nhả, và một đường ghi run `errored` do dispatch thất bại. Chưa nối vào process nào, chưa đụng Temporal.

## Database Impact

Bảng `outbox_events` (Postgres chính), migration mới `migrations/versions/<12 hex>_outbox_claim_lease.py` (thư mục `migrations/versions/` ở gốc `auto-at-ui/`), `down_revision = "e2a4c6d8f0b1"` (head hiện tại; xác nhận bằng `alembic heads`). Mẫu tên và cấu trúc: `b3c4d5e6f7a8_add_test_run_created_at.py`.

| Cột | Kiểu | Ghi chú |
|---|---|---|
| `created_at` | `timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP` | để sắp FIFO (bảng hiện sắp theo UUID, `repositories.py:521-541`) |
| `attempts` | `int NOT NULL DEFAULT 0` | |
| `claimed_by` | `varchar(100) NULL` | id worker |
| `lease_expires_at` | `timestamptz NULL` | |
| `next_attempt_at` | `timestamptz NULL` | |
| `last_error` | `varchar(200) NULL` | **chỉ tên lớp lỗi** (ADR-051), không thông điệp |

Index một phần `ix_outbox_events_dispatchable ON (created_at) WHERE published_at IS NULL AND event_type = 'test.run.requested.v1'` (lọc theo loại event để event `proposal.review-branch.requested.v1` không có consumer không làm nhiễu).

- **Rollback:** `downgrade()` bỏ index rồi bỏ 6 cột; lệnh `alembic downgrade e2a4c6d8f0b1`. Mất số đếm attempt, chấp nhận được.
- **Backfill:** không cần (có default hoặc nullable). `created_at` của dòng cũ là lúc ALTER.
- **Lock:** PG 17 `ADD COLUMN` default hằng chỉ đổi metadata; `CREATE INDEX` khoá ghi bảng dưới 1 giây nếu nhỏ. Số dòng đã đo ở `reports/phase-01/outbox-size.md`: nếu trên khoảng 1 triệu dòng thì dùng `CREATE INDEX CONCURRENTLY` (alembic phải chạy ngoài transaction) và ghi vào báo cáo.
- **Ai khác đọc `outbox_events`:** `PublishOutbox`, `publish_vision_once`, `get_by_idempotency_key` (CreateRun, CancelRun, triage, report), `checklist_repository.py:381`, `repositories.py:1427` (đọc `published_at IS NULL` của event `run-report:*`). **Không đổi nghĩa `published_at` của event không phải run.**
- Không chạy migration lên DB thật. Chỉ chạy trên DB tạm (Postgres fixture do phiên chính dựng).

## File liên quan

**Tạo**
- `migrations/versions/<12 hex>_outbox_claim_lease.py` (gốc `auto-at-ui/`, cùng thư mục với `b3c4d5e6f7a8_add_test_run_created_at.py`)
- `tests/test_outbox_claim.py`

**Sửa**
- `apps/control-plane/infrastructure/persistence/models.py` (`OutboxEventModel`, `:672-682`)
- `apps/control-plane/infrastructure/persistence/repositories.py` (`SqlAlchemyOutboxEventRepository`: bốn hàm mới **và `list_unpublished` loại `event_type = 'test.run.requested.v1'` ở SQL**; `SqlAlchemyRunRepository`: `fail_dispatch`)
- `apps/control-plane/domain/ports.py` (**chỉ thêm** phương thức vào `OutboxEventRepository` `:346-355` và `RunRepository`; **không** đụng `WorkflowStarter`, phase 3 làm)
- `apps/control-plane/domain/runs.py` (thêm chuyển trạng thái `queued -> errored` do dispatch, không cần `TestExecutionResult`)

**Cấm:** mọi file khác, kể cả `application/runs.py`, `temporal*.py`, `config.py`.

## Luồng dữ liệu của phase này

```
claim_next_run_event(worker_id, lease_seconds, now)
  UPDATE outbox_events SET claimed_by=:w, lease_expires_at=now+lease, attempts=attempts+1, last_error=NULL?  (giữ last_error cũ tới khi hoàn tất)
  WHERE id = (SELECT id FROM outbox_events
              WHERE event_type='test.run.requested.v1' AND published_at IS NULL
                AND (lease_expires_at IS NULL OR lease_expires_at < now)
                AND (next_attempt_at IS NULL OR next_attempt_at <= now)
              ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1)
  RETURNING <event>
renew_lease(event_id, worker_id, lease_seconds, now) -> bool    # false nếu không còn là chủ (claimed_by khác hoặc hết hạn)
complete(event_id, worker_id, now)                              # đặt published_at, xoá claimed_by/lease; chỉ khi còn là chủ
release_for_retry(event_id, worker_id, next_attempt_at, error_type)  # xoá claimed_by/lease, đặt next_attempt_at, last_error
fail_dispatch(run, reason_code)  (RunRepository)                # queued -> errored + lý do an toàn, optimistic version
```

Khoá hàng chỉ giữ trong câu lệnh claim rồi nhả; quyền sở hữu nằm ở lease. Mọi thao tác sau claim kiểm `claimed_by = :worker` để một worker đã mất lease không ghi đè worker mới.

## Convention áp dụng

`AGENTS.md` (qua `docs/code-standards.md`): mục *Code organization rules* (domain không import infrastructure; port ở `domain/ports.py`; thay đổi hành vi kèm test). Truy vấn có tham số, không ghép chuỗi.

## Graph liên quan

Đọc: `docs/graphs/vision-exploration.md` (`models.py`, `repositories.py`, `ports.py` thuộc graph này), `docs/graphs/checklist-upload.md`. Chạy `hgraph brief` và `hgraph impact` cho `repositories.py` và `ports.py`. File mới: `tests/test_outbox_claim.py` và migration phải `hgraph add vision-exploration <file>`; sau đó `hgraph check` exit 0 (không `--changed`).

## Các bước thực hiện

1. Đọc `reports/phase-01/outbox-size.md` và `test-baseline.md` (phiên chính đã tạo).
2. **Xác định nơi ghi lý do `errored`:** đọc `domain/runs.py`, `models.py` (`TestRunModel`), `repositories.py:428-460`. Run có chỗ lưu lý do an toàn chưa (`safe_failure_reason` hay chỉ qua activity event)? Nếu chỉ cần ghi `status=errored` + activity event `dispatch/errored` với mã lý do: làm vậy. Nếu bắt buộc thêm cột vào `test_runs`: dừng, `STATUS: BLOCKED` + `NEEDS_USER_INPUT` (plan giả định không cần).
3. Viết migration (`upgrade` + `downgrade`), sửa `OutboxEventModel`.
4. Thêm bốn hàm vào `SqlAlchemyOutboxEventRepository` và khai báo trong `OutboxEventRepository` (Protocol). `list_unpublished` (`repositories.py:521-541`) thêm điều kiện `event_type <> 'test.run.requested.v1'`: nếu không, dòng requested (lane dispatch giữ đến lúc xong) nằm mãi trong `LIMIT 100` làm đói các lane khác khi backlog ≥ 100 run, và `FOR UPDATE` của `PublishOutbox` chặn `renew_lease`/`complete`. `mark_published` giữ nguyên.
5. Thêm chuyển trạng thái dispatch-failed ở domain (`TestRun`) và `fail_dispatch` ở repository (optimistic version như `save_result`). Mã lý do là hằng trong domain: `runner_unavailable`, `dispatch_deadline_exceeded`, `dispatch_rejected`.
6. Viết `tests/test_outbox_claim.py` (xem dưới), chạy trên Postgres fixture.
7. Dùng fixture `disposable_database` đã có của repo (Postgres cổng 55437, phiên chính dựng; không dựng fixture mới). Chạy migration lên/xuống/lên trên DB tạm bằng `alembic` (lệnh và output vào báo cáo), `alembic heads` còn 1.
8. `hgraph add`, `hgraph check`, `uv run ruff check .`.

## Unit test phải viết

`tests/test_outbox_claim.py` (Postgres thật, không mock):
- claim lấy event cũ nhất trước (FIFO theo `created_at`); chỉ lấy `test.run.requested.v1`, không lấy loại khác.
- hai connection claim cùng lúc không bao giờ nhận cùng một dòng (AC 9; chạy ≥ 50 vòng).
- `renew_lease` trả false khi `claimed_by` khác hoặc lease đã hết hạn và bị worker khác nhận.
- lease hết hạn thì dòng claim lại được, `attempts` tăng.
- `release_for_retry` đặt `next_attempt_at`; dòng chưa tới giờ không bị claim.
- `complete` đặt `published_at`; dòng đã `complete` không bao giờ bị claim; `complete` bởi worker không còn là chủ không làm gì.
- `last_error` chỉ chứa tên lớp (test với một exception có thông điệp dài, kiểm không lọt thông điệp).
- `fail_dispatch` ghi `errored` + mã lý do; idempotent nếu run đã `errored` cùng lý do; từ chối nếu run đã `passed/failed/cancelled`; `ConcurrentRunUpdateError` khi version lệch.
- `list_unpublished` **không bao giờ** trả `test.run.requested.v1` (kể cả đang có lease, đã hết lease, chưa claim); vẫn trả `test.run.cancelled.v1` và các loại khác như trước; 150 dòng requested chưa claim không làm các loại khác bị đói.
- Trong khi `PublishOutbox` giữ khoá dòng loại khác, `claim`/`renew_lease`/`complete` của dòng requested không bị chặn.
- `skipped = 0`.

## Tiêu chí xong (checklist)

- [ ] Migration up/down/up trên DB tạm xong, output trong báo cáo; `alembic heads` = 1.
- [ ] `tests/test_outbox_claim.py` pass, `skipped = 0`; các test hiện có của `repositories.py`/`ports.py` (theo `hgraph impact`) vẫn pass.
- [ ] `uv run ruff check .` chỉ còn lỗi cũ `benchmark/vision/accuracy/run.py:292`.
- [ ] `hgraph check` exit 0; file mới có trong graph.
- [ ] Không file nào ngoài danh sách bị sửa; không migration chạy lên DB thật.
- [ ] Báo cáo ghi nơi lưu lý do `errored` đã chọn và `file:line`.

## Rủi ro & tín hiệu nhận biết hỏng

- Claim thiếu `claimed_by` ở các thao tác sau → hai worker ghi đè nhau. Test "mất lease" phải bắt được.
- Index một phần không được dùng (planner chọn seq scan) → kiểm `EXPLAIN` trên DB fixture có ≥ 10 000 dòng, ghi vào báo cáo.
- Đổi nhầm `list_unpublished` làm các lane khác (triage, vision) ngừng nhận event: test hồi quy ở trên.
