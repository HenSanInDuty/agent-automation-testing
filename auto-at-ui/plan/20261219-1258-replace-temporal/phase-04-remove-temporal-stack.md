---
phase: 4
title: "Gỡ Temporal khỏi stack, thử sống"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [3]
---

## Mục tiêu

Gỡ Temporal khỏi hạ tầng và cấu hình (compose, `.env.example`, `pyproject.toml`, `uv.lock`, khoá `temporal_*`), rồi **chạy thật** trên stack local để chứng minh AC 2 đến 10 (đường chính, đồng thời, retry, deadline, hủy, phục hồi khi worker chết, lane khác không đổi).

## Database Impact

Không đụng schema. Phiên chính áp migration phase 1 lên DB local (đây là DB local của stack dev, không phải production) bằng cách rebuild và khởi động `control-plane`; ghi lệnh và output vào `reports/phase-04/ops.md`.

## File liên quan

**Sửa (agent)**
- `docker-compose.yml` (bỏ service `temporal`, `temporal-ui`, `temporal-postgres`, volume `temporal-postgres-data`; bỏ env `TEMPORAL_*` ở `control-plane` `:36-39` và `temporal-worker` `:159-162`; bỏ `depends_on: temporal` `:56-57`, `:167-169`; compose chỉ `docker compose config -q` kiểm)
- `.env.example` (bỏ khối `:121-138` Temporal; thêm khối `RUN_DISPATCH_*` với mặc định và chú thích ngắn nếu chưa có)
- `pyproject.toml` (`:21` bỏ `temporalio`)
- `uv.lock` (**chạy `uv lock` cần mạng:** nếu bị chặn, `STATUS: BLOCKED` + `NEEDS_PERMISSION` cho phiên chính chạy)
- `apps/control-plane/config.py` (xoá đúng 11 khoá: `temporal_enabled`, `temporal_address`, `temporal_namespace`, `temporal_task_queue`, `temporal_outbox_poll_interval_seconds`, `temporal_max_concurrent_runs`, `temporal_activity_timeout_seconds`, `temporal_run_deadline_seconds`, `temporal_retry_initial_interval_seconds`, `temporal_retry_maximum_interval_seconds`, `temporal_retry_maximum_attempts` (`:176-188`). **Giữ `artifact_retention_cleanup_interval_seconds` ở `:181`**, nó nằm giữa dải và đang được dùng; không đụng khoá `run_dispatch_*`)
- `tests/test_observability_compose.py` (`:144` bỏ kiểm `LOG_LEVEL` của service `temporal`)

**Tạo (báo cáo, không phải file sản phẩm):** `reports/phase-04/*`, `qa/phase-04/*`.

**Cấm:** `docker-compose.codex.yml`, `.agent-loop.yml`, `.spool-volume.yml` (không đổi ở phase này vì tên service giữ nguyên), `.env` thật (không đọc, không ghi).

## Luồng dữ liệu của phase này

Chuỗi thử sống (phiên chính chạy lệnh, `qa` viết kịch bản và đối chiếu bằng chứng; agent nền không chạy docker):

```
rebuild control-plane + temporal-worker  ->  up -d --remove-orphans (3 container Temporal biến mất)
  AC2  tạo 1 run qua API              -> terminal < 10 s, outbox attempts=1, published_at set
  AC3  tạo 6 run cùng lúc (target chậm >= 5 s mỗi run) -> max_overlap == 2 (đọc activity_events), cả 6 terminal; đối chứng trần 6 -> max_overlap > 2
  AC4  docker stop playwright-worker  -> run: 3 lần thử, backoff 1s/2s, errored runner_unavailable; bật lại
  AC5  dừng job-worker, UPDATE payload bằng jsonb_set làm request không khớp run, bật worker -> 0 retry, dispatch_rejected, published_at set
  AC6  dừng job-worker, jsonb_set requested_at cũ 1201 s (và 1199 s làm đối chứng) -> dispatch_deadline_exceeded / vẫn gửi; ghi lệnh vào ops.md
  AC7  hủy run queued; hủy run đang chạy -> cancelled, /cancel gọi đúng run_id
  AC8  (a) docker kill worker giữa lúc run chậm (>= 20 s) đang gửi; mốc kill = SELECT now() của DB ngay trước lệnh -> terminal đúng một lần, attempts=2, published_at - mốc <= 60+30+thời lượng
       (b) gieo claimed_by='dead' + lease ngắn -> được nhận lại  (c) gieo run đã passed + outbox published_at NULL -> chỉ complete, không completed event thứ hai
  AC10 một phiên vision v4 qua tới terminal; log service worker có trong logs.app_logs
```

## Convention áp dụng

`AGENTS.md`: `config.py` là nơi duy nhất đọc env; thay đổi hành vi kèm test. Compose: giữ `logging: *default-logging` cho mọi service còn lại (ADR-051; `tests/test_observability_compose.py` kiểm).

## Graph liên quan

Đọc `docs/graphs/observability-logs.md` (nhắc `docker-compose.yml`, `test_observability_compose.py`). Sau phase: `hgraph check` exit 0 (không `--changed`).

## Các bước thực hiện

0. Phiên chính đặt lại `published_at` cho event của run `queued` (lệnh ở `plan.md`, mục Điểm dừng) **sau khi** bật lane mới và trước khi chạy AC; ghi vào `ops.md`.
1. **be-developer** sửa 6 file ở trên; `docker compose config -q` (4 file + `--profile claude`, `CLAUDE_BRIDGE_TOKEN_DIR` đặt) exit 0, không còn `temporal*` dưới `services`/`volumes`; chạy `tests/test_observability_compose.py`, `tests/test_rustfs_operation_storage.py`, `tests/test_codex_bridge_benchmark.py` (đọc text compose; chưa kiểm sẽ vỡ hay không), `tests/test_checklist_execution.py`; `ruff`.
2. **Phiên chính** (không giao agent nền): rebuild `control-plane` và `temporal-worker` (`up -d --build --remove-orphans`), xác nhận migration phase 1 đã áp (`alembic current` trong container hoặc `\d outbox_events`), `docker compose ps`. Ghi từng lệnh và output vào `reports/phase-04/ops.md`.
3. **qa** viết kịch bản `qa/phase-04/test-cases.md` (AC 2 đến 8, 10) và script; **phiên chính** chạy các bước cần docker (stop/start/kill, `UPDATE` gieo dữ liệu trên DB local), `qa` đối chiếu bằng chứng (SELECT outbox, activity events, log ClickHouse) và ghi `test-report.md` + `QA VERDICT`.
4. **Hỏi lại user ngay trước lệnh không hoàn tác:** `docker volume rm auto-at-ui_temporal-postgres-data`; `docker image rm` cho `temporalio/auto-setup:1.29.7` và `temporalio/ui:2.40.0`. Kiểm tên thật bằng `docker volume ls | grep temporal` trước; không `prune`. Ghi vào `reports/phase-04/ops.md`.
5. Dọn khoá `TEMPORAL_*` trong `.env` thật: **hỏi user**, không tự sửa.

## Unit test phải viết

- `tests/test_observability_compose.py`: bỏ phép kiểm service `temporal`; thêm phép kiểm "không service/volume nào tên bắt đầu `temporal`" cho `docker-compose.yml` (một assert, chặn tái xuất hiện).
- `tests/test_config.py` hoặc file test `Settings` hiện có (tìm bằng `hgraph impact config.py`): `Settings()` không còn thuộc tính `temporal_*`.

## Tiêu chí xong (checklist)

- [ ] `docker compose config -q` exit 0; `docker compose ps` không có container `temporal*`.
- [ ] `grep -n temporalio pyproject.toml uv.lock` trống.
- [ ] QA: AC 2 đến 8 và 10 đều PASS có bằng chứng (số liệu từ DB/log, không chỉ ảnh); `QA VERDICT: PASS`.
- [ ] AC 8 (a), (b), (c) đều đạt; (a) đo bằng đồng hồ DB.
- [ ] `ruff` chỉ còn lỗi cũ; `hgraph check` exit 0.
- [ ] Hai thao tác xoá volume/image đã được hỏi user và ghi lại, hoặc ghi "hoãn".

## Rủi ro & tín hiệu nhận biết hỏng

- `uv lock` kéo nâng phiên bản dependency khác ngoài `temporalio`: so `git diff uv.lock` chỉ được xoá `temporalio` và phụ thuộc bắc cầu riêng của nó; có thay đổi khác → `STATUS: BLOCKED`.
- Worker kill đúng lúc giữa `RecordDeterministicResult` và `complete`: lần nhận lại phải gặp run đã terminal → `complete` không ghi đè; nếu thấy hai `completed` event thì hỏng.
- Dừng `playwright-worker` làm các stack khác ngừng: bật lại ngay sau bước AC4 và ghi vào ops.md.
