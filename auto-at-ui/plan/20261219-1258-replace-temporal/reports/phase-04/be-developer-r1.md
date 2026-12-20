STATUS: DONE (phần "Sửa (agent)" của phase 4 xong; uv.lock đã bị `uv run` tự khoá lại, xem mục 6; không có caller ngoài phạm vi)

# Phase 4, phần agent: gỡ Temporal khỏi compose, env, pyproject, config (be-developer, vòng 1)

```
CONTEXT_CHECK: ok
- conventions: AGENTS.md (config.py là nơi duy nhất đọc env; đổi hành vi kèm test; compose giữ logging default) + docs/code-standards.md (qua hgraph brief); phase-04, plan.md, báo cáo phase 3 đọc nguyên văn
- graphs: observability-logs (đọc nguyên văn), run-dispatch / checklist-upload / codex-bridge / vision-agent-loop / vision-exploration (chỉ qua brief: config.py thuộc cả 6)
- blast radius: config.py bị phụ thuộc bởi 203 file (depth 2, hgraph brief); docker-compose.yml, .env.example, pyproject.toml chưa thuộc graph nào (hgraph không index file cấu hình, xem ghi chú trong observability-logs.md)
```

## 1. Impact inventory

- Database: không đụng.
- File sửa:
  - `docker-compose.yml`: bỏ service `temporal`, `temporal-ui`, `temporal-postgres`; volume `temporal-postgres-data`; 4 env `TEMPORAL_*` ở `control-plane` và 4 ở `temporal-worker`; hai `depends_on: temporal`. Giữ `logging: *default-logging` cho mọi service còn lại.
  - `.env.example`: bỏ cả khối Temporal (15 khoá `TEMPORAL_*`); giữ 3 khoá retention (`ARTIFACT_RETENTION_CLEANUP_INTERVAL_SECONDS`, `VISION_DEBUG_EVIDENCE_*`) dưới tiêu đề "Retention sweeps"; thêm khối `RUN_DISPATCH_*` (8 khoá, mặc định đúng `config.py`, chú thích ngắn). Hai chỗ nhắc tên `temporal-worker` (`:62`, `:85` cũ) để nguyên cho phase 5.
  - `pyproject.toml`: bỏ `temporalio>=1.21,<2.0`.
  - `apps/control-plane/config.py`: xoá đúng 11 khoá `temporal_*` (`temporal_enabled`, `_address`, `_namespace`, `_task_queue`, `_outbox_poll_interval_seconds`, `_max_concurrent_runs`, `_activity_timeout_seconds`, `_run_deadline_seconds`, `_retry_initial_interval_seconds`, `_retry_maximum_interval_seconds`, `_retry_maximum_attempts`) cùng comment "Runs executed at once... thread pool" của chúng. Giữ `artifact_retention_cleanup_interval_seconds`, không đụng `run_dispatch_*`, không đụng comment `:63` (nhắc `temporal-worker`, phase 5).
  - `tests/test_observability_compose.py`: thay `test_infrastructure_services_do_not_log_at_info` (chỉ có một assert, kiểm `LOG_LEVEL` của `temporal`) bằng `test_no_temporal_service_or_volume_is_left_in_compose`: một assert, cho phép đúng `temporal-worker` (comment `ponytail:` rằng phase 5 bỏ ngoại lệ).
  - `tests/test_config.py` (file test `Settings` có sẵn, ở trong `hgraph impact config.py`): thêm 2 test.
- Không đụng: `uv.lock` (xem mục 6), `docker-compose.{codex,agent-loop,spool-volume}.yml`, `.env` thật, mọi file phase 1-3.
- Caller của khoá đã xoá (grep trong apps, tests, scripts, benchmark, docs, README, loại plan/.venv/node_modules):
  - `settings.temporal_*` / `Settings(temporal_...)` trong code: không còn ai đọc. Chỗ duy nhất còn nhắc: `tests/test_run_dispatch.py:1092-1093` (phase 2) truyền `temporal_max_concurrent_runs=9` / `=1` vào `Settings(...)` để chứng minh checklist deadline chỉ theo khoá `run_dispatch_*`. `Settings` có `extra="ignore"` (`config.py:14`) nên test vẫn xanh (144 passed ở mục 3), nhưng hai tham số đó giờ vô nghĩa. File ngoài phạm vi phase 4: KHÔNG sửa; đề nghị phiên chính/phase 5-6 xoá hai tham số (một dòng mỗi chỗ).
  - `README.md:365` còn nhắc `TEMPORAL_MAX_CONCURRENT_RUNS` (tài liệu, phase 6).
  - `docker-compose.yml:136,165` còn `temporal-worker` và module `infrastructure.workflows.temporal_worker` (phase 5).
- Public contract: env var `TEMPORAL_*` biến mất khỏi compose/.env.example/Settings; `TEMPORAL_*` trong `.env` thật sẽ bị bỏ qua lặng lẽ (`extra="ignore"`), test mới khẳng định điều đó. Không đổi route, event schema, chữ ký hàm.
- Test hiện có phủ vùng này: `test_observability_compose.py`, `test_config.py`, `test_playwright_worker_compose.py`, `test_run_dispatch.py`. Chưa có test nào kiểm `.env.example` khớp default của `Settings`: đã thêm (mục 2).

## 2. Test mới

- `test_observability_compose.py::test_no_temporal_service_or_volume_is_left_in_compose`: parse `docker-compose.yml` bằng PyYAML, gom tên service và volume bắt đầu bằng `temporal` trừ `temporal-worker`, assert rỗng. Kiểm có răng: tạm thêm volume `temporal-postgres-data:` vào compose thì test đỏ (`AssertionError: assert not {'temporal-postgres-data'}`), đã gỡ lại.
- `test_config.py::test_settings_has_no_temporal_keys_and_ignores_a_leftover_env_value`: `Settings.model_fields` không có khoá bắt đầu `temporal`, không còn thuộc tính `temporal_enabled`, `TEMPORAL_MAX_CONCURRENT_RUNS=9` trong môi trường bị bỏ qua (`run_dispatch_max_concurrent_runs == 2`), và `artifact_retention_cleanup_interval_seconds == 3600` (khoá ở giữa dải xoá vẫn còn).
- `test_config.py::test_env_example_run_dispatch_values_are_the_settings_defaults`: mọi khoá `RUN_DISPATCH_*` trong `.env.example` bằng default của `Settings`, và số khoá bằng số trường `run_dispatch_*` (thêm trường mới mà quên `.env.example` thì đỏ).

## 3. Output thật

pytest chạy với plugin pgredirect (cổng 55437 -> proxy 55800 đang chạy), `CODEX_BRIDGE_ENABLED=false`, `-rs`.

Nhóm A (98,7 s):
`tests/test_observability_compose.py tests/test_config.py tests/test_rustfs_operation_storage.py tests/test_codex_bridge_benchmark.py tests/test_checklist_execution.py tests/test_run_dispatch.py`
```
SKIPPED [1] tests\test_codex_bridge_benchmark.py:59: run in offline harness image
SKIPPED [2] tests\test_codex_bridge_benchmark.py:145: run in offline harness image
144 passed, 3 skipped, 3 warnings in 98.72s (0:01:38)
```
3 skip là 3 test đã biết của `test_codex_bridge_benchmark.py`. `test_offline_manifest_provenance_and_explicit_live_boundary` PASSED (manifest không băm `config.py`, hoặc đã restamp ở phiên chính; không đỏ).

Nhóm B (sau khi sửa lỗi E501 của comment ponytail), 26,7 s:
`tests/test_observability_compose.py tests/test_config.py tests/test_playwright_worker_compose.py tests/test_agent_boundaries.py tests/test_temporal_worker_concurrency.py tests/test_temporal_cancellation.py tests/test_telemetry.py tests/test_outbox_publishing.py tests/test_run_routes.py`
```
78 passed, 1 warning in 26.70s
```
(Nhóm A chạy trước khi tôi rút ngắn comment ponytail ở test_observability_compose.py; nhóm B và một lượt riêng `test_observability_compose.py test_config.py` = `31 passed` chạy sau, nên không có thay đổi nào chưa được chạy.)

Ruff:
```
uv run ruff check .  ->  Found 1 error.   benchmark\vision\accuracy\run.py:292:101 (lỗi cũ)
```
(Lần đầu có 1 lỗi E501 mới của chính tôi ở comment ponytail, đã sửa.)

Chứng minh compose bằng PyYAML (docker không dùng cho kiểm cấu hình):
```
services: ['artifact-init', 'benchmark-target', 'clickhouse', 'control-plane', 'dashboard', 'fluent-bit', 'playwright-worker', 'postgres', 'redis', 'rustfs', 'rustfs-init', 'temporal-worker']
volumes: ['clickhouse-data', 'execution-artifacts', 'fluent-bit-buffer', 'postgres-data', 'redis-data', 'rustfs-data']
temporal*: ['temporal-worker']
depends_on temporal: []
TEMPORAL_ env: []
no logging: []
```
`grep -n -i temporal docker-compose.yml pyproject.toml .env.example` còn đúng 4 dòng: `docker-compose.yml:136` (`temporal-worker:`), `:165` (module `temporal_worker`), `.env.example:62`, `:85` (comment nhắc `temporal-worker`). Tất cả là phase 5. `docker compose config -q` do phiên chính chạy.

## 4. Ladder

- Không file/lớp/helper/dependency mới; chỉ xoá (3 service, 1 volume, 11 khoá, 1 dependency).
- `test_infrastructure_services_do_not_log_at_info` bị thay chứ không giữ thêm một test rỗng: sau khi bỏ phép kiểm `LOG_LEVEL` nó không còn assert nào.
- Test `.env.example` khớp default: bắt buộc theo yêu cầu "mặc định đúng với config.py", viết thành test để khỏi lệch lặng lẽ; đặt trong `test_config.py` có sẵn.
- `ponytail:` comment mới: một, ở `test_observability_compose.py` (ngoại lệ `temporal-worker` tới phase 5).

## 5. Graph

```
GRAPH_UPDATE
- graph đã cập nhật: không cần: không thêm/xoá file, không đổi quan hệ import (config.py chỉ xoá trường; test_config.py và test_observability_compose.py chỉ thêm/sửa test, không thêm import trong graph). docker-compose.yml, .env.example, pyproject.toml là file cấu hình hgraph không index (đã nêu trong prose của observability-logs.md), nên không đưa vào danh sách file.
- file mới đã đưa vào graph: không có
- hgraph check (không --changed): exit 0, "hgraph check — 12 graph, 775 file source / ✔ Không có vấn đề."
```
Lưu ý: `tests/test_config.py` vốn chưa thuộc graph nào (`hgraph which`); tôi không thêm nó vì không phải file mới và ngoài phạm vi.

## 6. Ghi chú cho phiên chính (quan trọng)

1. **`uv.lock` đã bị đổi ngoài ý muốn.** Tôi không chạy `uv lock`, nhưng `uv run` (lệnh test/ruff) tự khoá lại ngay khi thấy `pyproject.toml` đổi. Kết quả `git diff --stat uv.lock`: 57 dòng xoá, 0 dòng thêm: đúng 4 khối `[[package]]` bị xoá (`temporalio` 1.30.0, `nexus-rpc` 1.4.0, `protobuf` 7.35.1, `types-protobuf` 7.34.1.x) cộng 2 dòng tham chiếu `temporalio` trong mục `auto-at-control-plane`. Không có gói nào nâng phiên bản (đúng tiêu chí rủi ro của phase file: chỉ xoá `temporalio` và phụ thuộc bắc cầu riêng của nó). `uv lock --check --offline` -> "Resolved 99 packages", exit 0; `grep -c temporalio uv.lock` = 0. Phiên chính có thể bỏ bước `uv lock` hoặc chạy nó để xác nhận (kỳ vọng không đổi gì). Nếu muốn lock sinh bằng lệnh riêng, `git checkout -- uv.lock` rồi `uv lock`.
2. Hai tham số `temporal_max_concurrent_runs=...` vô nghĩa ở `tests/test_run_dispatch.py:1092-1093` (mục 1).
3. `docker compose config -q` (4 file + `--profile claude`) chưa chạy (việc của phiên chính). Ba file compose còn lại vẫn chỉ nhắc `temporal-worker` (phase 5).
4. Dọn `TEMPORAL_*` trong `.env` thật: hỏi user (bước 5 của phase), tôi không đọc `.env`.
5. Không migration, không commit, không tiến trình nào còn chạy do tôi mở (pytest đã thoát). Tôi chỉ chạy `docker ps` đọc để kiểm container fixture; không start/stop gì.

`net:` thêm 70 dòng, xoá 95 dòng (6 file: compose -62, .env.example +30/-15 tương đương, config.py -13, pyproject -1, test_config +24, test_observability_compose +9/-4); không dependency mới, một dependency gỡ (`temporalio`, kéo theo 3 gói bắc cầu trong lock).
