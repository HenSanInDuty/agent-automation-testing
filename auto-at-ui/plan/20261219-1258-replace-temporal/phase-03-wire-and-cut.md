---
phase: 3
title: "Nối vào worker, cắt Temporal khỏi code Python"
status: completed
priority: P1
owner: be-developer
qa: skip
dependencies: [2]
---

## Mục tiêu

Process worker hiện có chạy lane dispatch mới thay Temporal. Sau phase này không file Python nào của sản phẩm hay test import `temporalio`; `PublishOutbox` không còn gọi `start_run`. Đây là lúc **cắt** (K2): từ đây không còn đường nào đưa run tới Temporal. Container Temporal còn trong compose nhưng không ai dùng (phase 4 gỡ).

## Database Impact

Không đụng.

## File liên quan

**Sửa**
- `apps/control-plane/application/runs.py` (`PublishOutbox` `:425-489`: **giữ nguyên vị trí tham số thứ hai** (các nơi gọi truyền theo vị trí) nhưng đổi tên `workflows` → `canceller`, kiểu `RunCanceller`; bỏ nhánh `start_run`; event `test.run.requested.v1` không bao giờ tới đây (phase 1 đã loại ở `list_unpublished`; nhánh xử lý cũ ở `:455,487` bị xoá); event `test.run.cancelled.v1` chỉ còn gọi `canceller.cancel_run`; các loại event khác không đổi)
- `apps/control-plane/domain/ports.py` (thu hẹp `WorkflowStarter` `:358-363` thành port chỉ có `cancel_run`, đổi tên thành `RunCanceller`; bỏ `start_run`)
- `apps/control-plane/infrastructure/workflows/temporal_worker.py` (bỏ `Client.connect`, `Worker`, `build_worker`, import `temporalio`; `main()` chạy `DispatchLane` cạnh `publish_forever` và hai job retention; `publish_forever(settings)` bỏ tham số `client`; **đổi `settings.temporal_outbox_poll_interval_seconds` (`:154`) sang `settings.run_dispatch_poll_interval_seconds`**, truyền `HttpRunCanceller` (từ `run_dispatch.py`) làm `canceller`; không còn bất kỳ `settings.temporal_*` nào; giữ nguyên tên file, phase 5 đổi)
- `tests/test_temporal_cancellation.py` (viết lại: hủy gọi HTTP `/cancel` đúng `run_id`; hủy hai lần không lỗi; bỏ phần `WorkflowAlreadyStartedError`)
- `tests/test_temporal_worker_concurrency.py` (viết lại: trần đồng thời của lane = `run_dispatch_max_concurrent_runs`, biên 1..10)
- `tests/test_outbox_publishing.py` (bỏ `RecordingWorkflowStarter.start_run`; test "requested trước cancel" `:198` đổi nghĩa)
- `tests/test_checklist_analyzer.py` (`:220,228,236,245`: chữ ký `PublishOutbox` mới)
- `tests/test_telemetry.py` (`:24`, `:177-186`, `:237-249`: đổi import, `publish_forever` không còn `client`, test lỗi promotion trỏ `run_dispatch`)

**Xoá**
- `apps/control-plane/infrastructure/workflows/temporal.py`
- `apps/control-plane/infrastructure/workflows/definitions.py`
- `tests/test_workflow_definitions.py`

**Cấm:** `config.py` (phase 4 xoá khoá `temporal_*`; `temporal_worker.py` không còn đọc chúng), compose, `pyproject.toml`, mọi file phase 1-2.

## Luồng dữ liệu của phase này

```
main():  settings -> configure_logging(service="auto-at-temporal-worker")   # tên đổi ở phase 5
         tasks: publish_forever(settings)            # triage/generation/report/vision/checklist + cancel (HTTP /cancel)
                DispatchLane(settings).run_forever() # claim -> gửi -> complete/retry/fail
                expire_artifacts_forever, expire_vision_debug_evidence_forever
```

`PublishOutbox` và `DispatchLane` cùng đọc `outbox_events` nhưng **không tranh nhau**: dispatch chỉ nhận `test.run.requested.v1` bằng claim có lease; `PublishOutbox` bỏ qua loại đó (như bỏ qua `proposal.review-branch.requested.v1`, `runs.py:485`).

## Convention áp dụng

`AGENTS.md`: layer một chiều (`application/` không import `infrastructure/`); đổi hành vi kèm test; `config.py` là nơi duy nhất đọc env.

## Graph liên quan

Đọc `docs/graphs/checklist-upload.md` (liệt kê `temporal.py` ở `:94`), `docs/graphs/vision-exploration.md` (liệt kê `temporal_worker.py`, `test_temporal_worker_concurrency.py` ở `:138,166`), `docs/graphs/run-dispatch.md` (phase 2). Sau phase: `hgraph rm checklist-upload apps/control-plane/infrastructure/workflows/temporal.py`; `hgraph rm` cho `definitions.py` nếu nó có trong graph nào (khảo sát: chưa thuộc graph nào); `hgraph sync run-dispatch --apply` và `hgraph sync vision-exploration --apply` khi import đổi; `hgraph check` exit 0 (không `--changed`).

## Các bước thực hiện

1. Đọc báo cáo developer của phase 2 trong `reports/phase-02/` (nếu có) và `run_dispatch.py` (đã có `HttpRunCanceller`).
2. Sửa `domain/ports.py` rồi `application/runs.py`; chạy nhóm test `tests/test_outbox_publishing.py` để bắt chỗ vỡ sớm.
3. Sửa `temporal_worker.py`; chạy `grep -rn temporalio apps tests scripts` phải trống (trừ `pyproject.toml`, `uv.lock`).
4. Viết lại/sửa các test trong danh sách; xoá `test_workflow_definitions.py`.
5. Xoá `temporal.py`, `definitions.py` sau khi chắc không còn import.
6. Cập nhật graph theo mục trên. Chạy nhóm test: các file của danh sách, `tests/test_artifact_retention.py` (import `ArtifactExpiryStore` từ `temporal_worker`, vẫn đúng ở phase này), `tests/test_vision_agent_loop.py`, `tests/test_vision_live_persistence.py`, `tests/test_checklist_agent_rows.py` (dùng `vision_publisher`).

## Unit test phải viết

Ngoài các test viết lại ở trên:
- `PublishOutbox` + `publish_forever` không bao giờ thấy `test.run.requested.v1` (test với repository thật: event không bị đặt `published_at`); `cancel` đi qua `canceller` và gọi đúng `run_id`; vẫn xử đúng triage/generation/report/vision/checklist-analysis như trước (các test hiện có là hồi quy).
- `publish_forever` gọi `PublishOutbox` mà không cần `client`; lỗi một vòng không làm chết vòng sau (test hiện có `test_telemetry.py`).
- `main()` khởi tạo đúng 4 task nền và huỷ chúng khi dừng (test với fake lane).

## Tiêu chí xong (checklist)

- [ ] `grep -rn "temporalio\|temporal_address\|TemporalWorkflowStarter" apps tests scripts` trống, và `grep -rn "settings.temporal_" apps` trống (chỉ `config.py` còn khai báo, phase 4 xoá). Chạy một lượt `publish_forever` thật trong test để chắc không `AttributeError` khi khoá bị xoá ở phase 4.
- [ ] Các test của nhóm ở bước 6 pass với `skipped = 0` (trừ 3 test đã biết).
- [ ] `uv run ruff check .` chỉ còn lỗi cũ; `hgraph check` exit 0.
- [ ] Graph: `temporal.py` không còn trong graph nào; file mới đều có.
- [ ] Không file nào ngoài danh sách bị sửa.

## Rủi ro & tín hiệu nhận biết hỏng

- Event `test.run.requested.v1` bị cả `PublishOutbox` lẫn lane đánh dấu → mất hoặc chạy trùng. Test "PublishOutbox bỏ qua" phải đỏ nếu quên.
- `publish_forever` và lane dùng chung session factory: mỗi task tự mở transaction, không chia sẻ session.
- Sau phase này, nếu ai chạy stack cũ (còn `temporal-worker` build từ code mới) thì process vẫn chạy được (không cần server Temporal nữa); tín hiệu hỏng là log `workflow.outbox.publish_failed` lặp liên tục.
