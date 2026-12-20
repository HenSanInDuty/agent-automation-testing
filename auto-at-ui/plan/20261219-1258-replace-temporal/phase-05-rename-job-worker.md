---
phase: 5
title: "Đổi tên service và module thành job-worker"
status: completed
priority: P2
owner: be-developer
qa: skip
dependencies: [4]
---

## Mục tiêu

Process không còn chạy Temporal nên tên `temporal-worker` nói sai. Đổi tên service compose thành `job-worker`, module thành `job_worker.py`, giá trị `service` trong log thành `auto-at-job-worker`, và các test/script tham chiếu. Thuần đổi tên: **không đổi hành vi**. Diff phải đọc được là "đổi tên".

Nếu user đổi ý ở K4 (giữ tên cũ): bỏ phase này, ghi vào ADR-053 (phase 6), đánh `status: completed` với ghi chú "bỏ theo quyết định user".

## Database Impact

Không đụng.

## File liên quan

**Đổi tên (git mv)**
- `apps/control-plane/infrastructure/workflows/temporal_worker.py` → `job_worker.py`
- `tests/test_temporal_cancellation.py` → `tests/test_run_dispatch_cancel.py`
- `tests/test_temporal_worker_concurrency.py` → `tests/test_job_worker_concurrency.py`

**Sửa**
- `apps/control-plane/infrastructure/workflows/job_worker.py` (`configure_logging(service="auto-at-job-worker")`, docstring)
- `docker-compose.yml` (service `temporal-worker` → `job-worker`; `command: … python -m infrastructure.workflows.job_worker`)
- `docker-compose.codex.yml` (`:29`), `docker-compose.agent-loop.yml` (`:16`), `docker-compose.spool-volume.yml` (`:41`): đổi khoá service
- `apps/control-plane/config.py` (chỉ hai comment `:63`, `:159` nhắc tên service)
- `tests/test_artifact_retention.py` (`:10` import), `tests/test_telemetry.py` (`:24` và các `monkeypatch` `temporal_worker.*`), `tests/test_clickhouse_log_reader.py` (`:160,169` dữ liệu mẫu `auto-at-temporal-worker` → `auto-at-job-worker`)
- `.env.example` (`:62`, `:85`: hai chỗ nhắc tên service)
- `scripts/run_agent_task_draft_e2e.py` (`:55` `auto-at-ui-temporal-worker-1` → `auto-at-ui-job-worker-1`)
- hai file test vừa đổi tên (sửa import)

**Cấm:** tài liệu và README (phase 6), mọi file khác. Không đổi tên thư mục `workflows/`.

## Luồng dữ liệu của phase này

Không có luồng mới. Hệ quả vận hành: dòng log mới mang `service = auto-at-job-worker`; dòng cũ mang `auto-at-temporal-worker` còn trong ClickHouse tối đa 30 ngày (TTL `observability/clickhouse/init.sql:33`). Truy vấn log theo service trong thời gian chuyển phải dùng `service IN ('auto-at-temporal-worker','auto-at-job-worker')`. Log tab lọc theo phiên, không theo service cố định (khảo sát mục 5, suy luận: kiểm lại bằng `grep` trong `infrastructure/observability/clickhouse.py` và `application/session_logs.py`).

## Convention áp dụng

`AGENTS.md`: đổi tên không đổi hành vi, vẫn phải chạy lại toàn bộ test bị ảnh hưởng.

## Graph liên quan

`docs/graphs/vision-exploration.md` (`:138,166` nhắc `temporal_worker.py` và test concurrency), `docs/graphs/run-dispatch.md`, `docs/graphs/vision-agent-loop.md` (`:127`, sẽ sửa ở phase 6 vì là tài liệu). Sau phase: `hgraph rm` đường dẫn cũ, `hgraph add` đường dẫn mới, `hgraph sync <slug> --apply`, `hgraph check` exit 0.

## Các bước thực hiện

1. `git mv` 3 file; sửa import trong các file ở danh sách.
2. Sửa 4 file compose; `docker compose config -q` (4 file + profile) exit 0 và `docker compose config --services` có `job-worker`, không có `temporal-worker`.
3. `grep -rn "temporal_worker\|temporal-worker" apps tests scripts docker-compose*.yml .env.example` phải trống (tài liệu để phase 6; `.env` thật không đọc).
4. Chạy nhóm test: các file đổi tên/sửa, `tests/test_clickhouse_log_reader.py`, `tests/test_observability_compose.py`, `tests/test_rustfs_operation_storage.py`, `tests/test_codex_bridge_benchmark.py`.
5. Cập nhật graph. **Không rebuild container** (phiên chính làm ở phase 7 hoặc khi user cần; ghi lệnh: `docker compose … up -d --build --remove-orphans job-worker`, nhớ container `temporal-worker` cũ sẽ thành orphan nên cần `--remove-orphans`).

## Unit test phải viết

Không thêm test mới. Thêm một assert vào `tests/test_observability_compose.py`: compose có service `job-worker` và không có `temporal-worker` (chặn đổi tên nửa vời).

## Tiêu chí xong (checklist)

- [ ] `git diff -M --stat` cho thấy 3 file là rename; phần còn lại là sửa tên.
- [ ] `grep` ở bước 3 trống; `docker compose config --services` đúng.
- [ ] Nhóm test ở bước 4 pass, `skipped = 0` (trừ 3 test đã biết).
- [ ] `ruff` chỉ còn lỗi cũ; `hgraph check` exit 0.

## Rủi ro & tín hiệu nhận biết hỏng

- Quên một overlay compose → `docker compose up` với overlay đó tạo service `temporal-worker` mồ côi hoặc mất `VISION_AGENT_LOOP_ENABLED`/spool volume: kiểm `docker compose config` của từng tổ hợp overlay có `job-worker` mang đủ env/volume.
- Người dùng gõ lệnh cũ `docker compose logs -f temporal-worker` sẽ lỗi: README sửa ở phase 6.
