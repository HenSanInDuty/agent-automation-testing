---
phase: 2
title: "Lõi dispatch (chưa nối vào process)"
status: completed
priority: P1
owner: be-developer
qa: skip
dependencies: [1]
---

## Mục tiêu

Viết lõi thay Temporal: vòng claim, gửi, gia hạn lease, phân loại lỗi, backoff, deadline, hủy. Là code Python thuần dựa trên các port của phase 1; **chưa** nối vào `temporal_worker.py` và **chưa** xoá gì của Temporal (phase 3 làm).

## Database Impact

Không đụng (dùng các cột phase 1).

## File liên quan

**Tạo**
- `apps/control-plane/infrastructure/workflows/run_dispatch.py` (gồm cả `HttpRunCanceller`: lớp cài `RunCanceller`, thay `TemporalWorkflowStarter.cancel_run`, chỉ còn gọi `HttpPlaywrightTransport(...).cancel(run_id)`; phase 3 nối vào `PublishOutbox`)
- `tests/test_run_dispatch.py`

**Sửa**
- `apps/control-plane/config.py` (thêm khoá `run_dispatch_*`; đổi `checklist_deadline_seconds` `:190-193` sang khoá mới; **không xoá** khoá `temporal_*`, phase 4 làm)
- `tests/test_checklist_execution.py` (`:235,239` đổi `temporal_max_concurrent_runs=` thành `run_dispatch_max_concurrent_runs=`)

**Cấm:** `temporal.py`, `definitions.py`, `temporal_worker.py`, `application/runs.py`, mọi file phase 1.

## Luồng dữ liệu của phase này

```
DispatchLane.run_forever(stop)
  N task (N = run_dispatch_max_concurrent_runs), mỗi task lặp:
    event = claim_next_run_event(worker_id, lease)           # None -> ngủ poll_interval
    if now > requested_at + deadline:   fail_dispatch(run, dispatch_deadline_exceeded); complete; continue
    ghi activity event `dispatch/running` (metadata.attempt) trong transaction RIÊNG, commit trước (lần thử thất bại không làm mất nó)
    renewer = tác vụ gia hạn lease mỗi lease_renew_seconds, **chạy bằng `to_thread`/thread riêng** (mọi lệnh gọi `urlopen` đồng bộ, kể cả `cancel`, không được chạy trên event loop: timeout 90 s dài hơn lease 60 s). renew trả false -> huỷ lần thử, không ghi kết quả
    try:  await to_thread(dispatch_one_attempt(event))       # thân của temporal.py:42-123
          complete
    except RetryableError (RunnerUnavailableError, ConcurrentRunUpdateError, DB/mạng):
          nếu attempts >= max_attempts hoặc (now + backoff) > deadline: fail_dispatch(runner_unavailable); complete
          ngược lại: release_for_retry(next = now + min(initial*2^(attempts-1), max), error_type)
    except (ValueError, LookupError) và con cháu:  đọc lại run từ DB; run đã kết thúc -> chỉ complete; còn queued -> fail_dispatch(dispatch_rejected); complete
    except Exception (lạ):  coi như lỗi không retry: log lớp lỗi, như nhánh trên; **mỗi vòng lặp có catch-all**, lỗi của claim/renew/complete (DB tạm chết) chỉ log + ngủ poll_interval, không bao giờ làm task chết lặng
```

`dispatch_one_attempt` là thân `dispatch_test_run` chuyển thành hàm thường: nhận `(settings, session_factory, event, attempt)`; giữ nguyên thứ tự `DispatchRun`, `VerifiedArtifactPromotion` (lỗi promotion chỉ log, không đổi verdict), `RecordDeterministicResult`, activity event `completed`, `RequestFailureTriage`, `RequestRunReport`, trong **một** transaction (riêng với event `dispatch/running` ở trên). `fail_dispatch` trên run đã kết thúc là no-op, không ném. Log `run.retry` từ lần 2.

## Convention áp dụng

`AGENTS.md`: layer một chiều; `config.py` là nơi duy nhất đọc env (lõi nhận `Settings`, không `os.environ`); đổi hành vi kèm test; log theo ADR-051 (`log_event`, chỉ tên lớp lỗi, không URL/thông điệp thô).

## Graph liên quan

Đọc `docs/graphs/checklist-upload.md` (nơi `temporal.py` đang nằm) và `vision-exploration.md`. Tạo graph mới: `hgraph new run-dispatch --feature "Dispatch run test: claim/lease trong outbox Postgres, retry, deadline, hủy (ADR-053)" --entry apps/control-plane/infrastructure/workflows/run_dispatch.py`, rồi `hgraph add run-dispatch tests/test_run_dispatch.py`; `hgraph check` exit 0.

## Các bước thực hiện

1. Đọc `temporal.py:42-123` (thân cần chuyển), `definitions.py`, `application/runs.py:399-419` (`DispatchRun`), `runners.py:37-103` (`HttpPlaywrightTransport`, `cancel`), `config.py:176-193`.
2. Thêm khoá vào `Settings` (mặc định khớp hành vi hôm nay): `run_dispatch_max_concurrent_runs` (2, 1..10), `run_dispatch_lease_seconds` (60, 10..600), `run_dispatch_lease_renew_seconds` (20; validator: nhỏ hơn lease/2), `run_dispatch_poll_interval_seconds` (1.0, 0.1..60), `run_dispatch_deadline_seconds` (1200, 1..7200), `run_dispatch_retry_initial_seconds` (1), `run_dispatch_retry_maximum_seconds` (30), `run_dispatch_retry_maximum_attempts` (3, 1..10). Đổi `checklist_deadline_seconds` dùng khoá mới.
3. Viết `run_dispatch.py`: hàm thuần `classify(error) -> retryable | terminal` (bảng tường minh theo K3), hàm thuần `backoff_seconds(attempt, settings)`, `dispatch_one_attempt`, `DispatchLane` (nhận `Clock` để test đồng hồ giả; không `sleep` thật trong test).
4. Hủy: trước khi gửi, `DispatchRun` từ chối run đã kết thúc → coi là xong (`complete`, không `fail_dispatch`). Nếu `RecordDeterministicResult` ném "a terminal run cannot receive a different result" do run vừa bị hủy → coi là xong, không retry, không ghi đè.
5. Viết test (mục dưới) rồi chạy.
6. `hgraph new run-dispatch …`, `hgraph add`, `hgraph check`, `ruff`.

## Unit test phải viết

`tests/test_run_dispatch.py` (đồng hồ giả, repository thật trên Postgres fixture hoặc fake có cùng hành vi claim; transport giả):
- đường chính: gửi thành công, `complete`, một activity event `dispatch` và một `completed`, `attempts=1`.
- runner trả `failed`/`errored`/`skipped`: ghi đúng verdict, **không retry**.
- `RunnerUnavailableError` 3 lần: lần thử cách nhau 1 s rồi 2 s (đồng hồ giả), sau lần 3 run `errored` + `runner_unavailable`; có activity event `metadata.attempt` 1, 2, 3 và log `run.retry` từ lần 2.
- backoff bị chặn ở 30 s với `maximum_attempts` lớn.
- `ValueError`, `RunStateError`, `LookupError`, `pydantic.ValidationError`: 0 retry, `errored` + `dispatch_rejected`, dòng outbox kết thúc.
- `ConcurrentRunUpdateError`: retry.
- deadline: `requested_at` cũ hơn 1 200 s khi nhận → không gọi transport, `dispatch_deadline_exceeded`; deadline tính cả thời gian chờ slot; retry kế tiếp sẽ vượt deadline thì dừng ngay.
- hủy trước khi gửi: transport không được gọi; hủy giữa lúc gửi: kết quả muộn không ghi đè.
- activity event `dispatch/running` của lần thử thất bại **còn trong DB** sau khi lần thử ném `RunnerUnavailableError` (chống rollback chung transaction).
- `ValueError` khi run đã `cancelled`/`passed`: chỉ `complete`, không `fail_dispatch`; khi run còn `queued`: `dispatch_rejected`.
- lỗi lạ (`RuntimeError('x')`) trong một lần thử và lỗi DB ném từ `claim`/`complete`: task lane vẫn sống, vòng sau vẫn nhận event.
- gia hạn lease không bị chặn khi `HttpRunCanceller.cancel` đang treo 90 s (transport giả ngủ; đồng hồ giả): lease vẫn được gia hạn.
- `HttpRunCanceller.cancel` gọi đúng `run_id` của transport.
- lease: worker A bị "chết" (không gia hạn), đồng hồ vượt lease, worker B nhận; worker A tỉnh lại không ghi được kết quả (`renew_lease` false).
- đồng thời: 6 event, N=2: không bao giờ quá 2 lần gửi cùng lúc, cả 6 xong.
- `Settings`: biên 0 và 11 của trần đồng thời raise; `run_dispatch_lease_renew_seconds >= lease/2` raise; `checklist_deadline_seconds` theo trần mới.
- `tests/test_checklist_execution.py` vẫn pass với khoá mới.

## Tiêu chí xong (checklist)

- [ ] `tests/test_run_dispatch.py` pass, `skipped = 0`; `tests/test_checklist_execution.py` pass.
- [ ] Các test của `config.py` theo `hgraph impact` pass (chạy nhóm, ghi output); không test nào hỏng vì khoá `temporal_*` vẫn còn.
- [ ] `run_dispatch.py` không import `temporalio`; `application/` không import `infrastructure`.
- [ ] `ruff` chỉ còn lỗi cũ; `hgraph check` exit 0; graph `run-dispatch` có đủ file mới.
- [ ] Không file nào ngoài danh sách bị sửa.

## Rủi ro & tín hiệu nhận biết hỏng

- Gọi HTTP đồng bộ trên event loop làm chặn renewer (leader plan-review): mọi lệnh gọi mạng qua `to_thread`.
- Race giữa gia hạn và hết hạn lease: test "worker A tỉnh lại" phải đỏ nếu bỏ kiểm `claimed_by`.
- Thread không ngắt được khi hết lease (như Temporal không có heartbeat): lần thử cũ có thể chạy xong sau khi mất lease; chặn bằng việc **mọi ghi kết quả đều kiểm lease còn hiệu lực** và idempotent.
- Nhầm bảng phân loại (K3) làm retry lỗi logic: test từng lớp lỗi ở trên.
