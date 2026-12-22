STATUS: PASS

# Phase 4 (phần agent) — review leader r1

VERDICT: PASS
CONVENTION: AGENTS.md (config.py là nơi duy nhất đọc env; đổi hành vi kèm test; compose giữ `logging: *default-logging`) — khớp, không mục nào lệch.
GRAPH: `hgraph check` (không --changed) -> "12 graph, 775 file source / Không có vấn đề.", exit 0. Phase 4 không có file mới (không cần vào graph).

## Phạm vi
File phase 4 bị sửa: docker-compose.yml, .env.example, pyproject.toml, uv.lock, apps/control-plane/config.py, tests/test_observability_compose.py, tests/test_config.py. Đúng 7 file; không thấy docker-compose.{codex,agent-loop,spool-volume}.yml hay .env bị đụng. (config.py và test_config.py còn chứa diff phase 1-3 `run_dispatch_*`/validator; không tính vào phase 4.)

## Đối chiếu tiêu chí
- compose: diff chỉ xoá 3 service (`temporal`, `temporal-ui`, `temporal-postgres`), volume `temporal-postgres-data`, 4 env `TEMPORAL_*` ở control-plane và 4 ở temporal-worker, hai `depends_on: temporal`. Còn `temporal-worker` (docker-compose.yml:136) đúng kế hoạch phase 5. Mọi service còn lại (control-plane, dashboard, playwright-worker, artifact-init, benchmark-target, temporal-worker, postgres, redis, rustfs, rustfs-init, clickhouse, fluent-bit) giữ `logging: *default-logging` (grep từng service). `depends_on` của control-plane/temporal-worker không còn trỏ service đã xoá. `docker compose config -q` do phiên chính chạy (ops.md ghi exit 0); tôi không có docker.
- uv.lock: diff 57 dòng xoá, 0 thêm: 4 khối `[[package]]` (temporalio, nexus-rpc, protobuf, types-protobuf) + 2 dòng tham chiếu `temporalio`. `grep -iE 'nexus|protobuf|temporal' uv.lock` -> trống: không gói nào còn lại khai báo phụ thuộc vào chúng. `grep -rE '^\s*(import|from) (temporalio|google.protobuf|nexus_rpc)'` trong apps/tests/scripts/benchmark -> trống. Không nâng phiên bản gói nào.
- pyproject.toml: chỉ bỏ `temporalio>=1.21,<2.0` (1 dòng).
- config.py: 11 khoá `temporal_*` xoá; `artifact_retention_cleanup_interval_seconds` còn; `run_dispatch_*` không bị phase 4 đụng. grep `temporal_(enabled|address|...)` trong apps/tests/scripts/benchmark/compose: chỉ còn test_config.py (assert vắng mặt) và tests/test_run_dispatch.py:1092-1093 (xem OPTIONAL).
- .env.example: khối Temporal bỏ; giữ 3 khoá retention dưới tiêu đề mới; khối `RUN_DISPATCH_*` 8 khoá khớp default config.py (max_concurrent 2, lease 60, renew 20, poll 1.0, deadline 1200, retry 1/30/3), và test `test_env_example_run_dispatch_values_are_the_settings_defaults` đối chiếu bằng máy. Hai chữ `temporal-worker` trong comment (.env.example:62, :85) để phase 5/6.
- Test có răng: `test_no_temporal_service_or_volume_is_left_in_compose` assert tập rỗng trên services+volumes (dev báo đã chứng minh đỏ khi thêm volume `temporal-postgres-data`). `test_settings_has_no_temporal_keys...` assert model_fields không có `temporal*`, biến môi trường cũ bị bỏ qua, khoá retention còn. Test `.env.example` assert `example` không rỗng, từng giá trị = default, số khoá = số trường `run_dispatch_*` (bắt lệch hai chiều).

## BLOCKING
Không có.

## OPTIONAL (không chặn)
- tests/test_run_dispatch.py:1092-1093 — còn `temporal_max_concurrent_runs=9/1` truyền vào `Settings(...)`, vô nghĩa vì `extra="ignore"` (test vẫn xanh). Ngoài phạm vi phase 4; xoá ở phase 5/6.
- README.md:365 còn `TEMPORAL_MAX_CONCURRENT_RUNS` — phase 6 (tài liệu).
- Dọn `TEMPORAL_*` trong `.env` thật và xoá volume/image Temporal: chờ user (bước 4-5 của phase), chưa làm.

## Ponytail (over-engineering)
- tests/test_config.py:L95: shrink: `assert not hasattr(settings, "temporal_enabled")` lặp ý assert `model_fields` ngay trên. Bỏ một dòng.
- tests/test_config.py:L103: shrink: `from pathlib import Path` import trong hàm. Đưa lên đầu file.
- tests/test_config.py:L110: shrink: `in (value, f"{float(value)}")` khó đọc, chỉ để so "1.0" với "1". Có thể so `type(default)(value) == default`; không bắt buộc.
Không có `delete:`/`yagni:`/`stdlib:`/`native:`; không dependency mới (một dependency gỡ). -> không FAIL.

## EVIDENCE
```
$ CODEX_BRIDGE_ENABLED=false uv run --offline --frozen pytest tests/test_observability_compose.py tests/test_config.py tests/test_playwright_worker_compose.py -q
34 passed in 13.28s
```
(Lần chạy đầu không đặt `CODEX_BRIDGE_ENABLED=false`: 4 test cũ của test_config.py đỏ vì môi trường máy bật Codex bridge, không liên quan diff phase 4; dev cũng chạy với biến này.)
```
$ uv run --offline --frozen ruff check apps/control-plane/config.py tests/test_config.py tests/test_observability_compose.py
All checks passed!
$ hgraph check ; exit=0  — 12 graph, 775 file source / Không có vấn đề.
$ grep -iE 'nexus|protobuf|temporal' uv.lock  -> (trống)
$ git diff --stat uv.lock -> 57 deletions(-)
```
Không chạy: docker compose config/ps (không có docker; ops.md của phiên chính ghi exit 0), nhóm test rộng (dev đã chạy 144 passed + 78 passed theo be-developer-r1.md).
