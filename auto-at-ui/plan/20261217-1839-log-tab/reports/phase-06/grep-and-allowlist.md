# Phase 6, bước 1: danh sách grep và danh sách cho phép (2026-12-18)

Lệnh (chạy trong `auto-at-ui/`):

```
grep -rIl -i -E "loki|grafana" --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=.venv \
  --exclude-dir=.pytest-artifacts --exclude-dir=.pytest_cache --exclude-dir=.next --exclude-dir=tmp \
  --exclude-dir=plan --exclude-dir=qa .
git ls-files observability/loki observability/grafana
```

## Trước khi sửa (24 file)

```
./.env                                              (thật, ignored)
./.env.example                                      -> sửa: xoá khối GRAFANA_*
./benchmark/vision/codex/mongchiton-regression-20261101.json   -> giữ (lịch sử)
./docker-compose.yml                                -> sửa: xoá loki, grafana, loki-data, grafana-data, depends_on loki
./docs/adr/016-vision-button-scope.md               -> giữ (lịch sử)
./docs/adr/017-vision-anonymous-button-bindings.md  -> giữ (lịch sử)
./docs/adr/051-log-design.md                        -> giữ nội dung, thêm 1 dòng "Superseded in part by ADR-052"
./docs/adr/052-clickhouse-log-store.md              -> chốt accepted
./docs/codex-local-bridge.md                        -> sửa
./docs/graphs/observability-logs.md                 -> sửa 1 câu mô tả (graph của phase 3)
./docs/operations.md                                -> sửa
./docs/vision-agent-operations.md                   -> sửa
./observability/clickhouse/init.sql                 -> dòng 32, chỉ chú thích (xem dưới)
./observability/fluent-bit/fluent-bit.conf          -> sửa: bỏ output Loki
./observability/fluent-bit/redact.lua               -> sửa chữ trong chú thích
./observability/grafana/{Dockerfile, provisioning/dashboards/dashboard.yaml, provisioning/datasources/loki.yaml}   -> xoá
./observability/loki/{Dockerfile, loki-config.yaml} -> xoá
./README.md                                         -> sửa
./tests/test_clickhouse_log_reader.py               -> dòng 284, chỉ chú thích (xem dưới)
./tests/test_observability_compose.py               -> viết lại
./workers/playwright/src/vision-observability.spec.ts -> đổi tên test
```

`git ls-files` trước khi xoá: 6 file, đều sạch (đã commit ở 89d9df8):
`observability/grafana/{Dockerfile, dashboards/run-investigation.json, provisioning/dashboards/dashboard.yaml, provisioning/datasources/loki.yaml}`,
`observability/loki/{Dockerfile, loki-config.yaml}`. (`run-investigation.json` không chứa chuỗi "loki"/"grafana" nên không có trong grep.)

## Danh sách cho phép cuối (grep AC8 chỉ được trả các file này)

| File | Vì sao còn chữ Loki/Grafana |
|---|---|
| `docs/adr/016-vision-button-scope.md` | ADR lịch sử, bằng chứng (plan: giữ nguyên) |
| `docs/adr/017-vision-anonymous-button-bindings.md` | ADR lịch sử (plan: giữ nguyên) |
| `docs/adr/051-log-design.md` | ADR lịch sử, nay có dòng "Superseded in part by ADR-052" |
| `docs/adr/052-clickhouse-log-store.md` | ADR quyết định gỡ Loki và Grafana |
| `benchmark/vision/codex/mongchiton-regression-20261101.json` | file benchmark lịch sử (khoá `loki` trong bằng chứng 2026-11-01) |
| `tests/test_observability_compose.py` | test chặn: khẳng định compose/env/cây thư mục KHÔNG còn loki, grafana (`test_loki_and_grafana_are_gone_...`); chữ nằm trong tên service bị cấm |
| `.env` (thật, không vào git) | còn `GRAFANA_PORT`, `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD` (3 khoá). Agent không sửa; user dọn tay (xem `ops-todo.md`). Tạm cho phép tới khi user dọn. |

Hai file nằm ngoài "File liên quan" của phase nên agent này KHÔNG sửa; mỗi file còn đúng một chú thích nhắc Loki. Đề xuất thêm vào danh sách cho phép (chú thích lịch sử, không ảnh hưởng chạy), hoặc phiên chính cho phép sửa một dòng để grep sạch hơn:

| File:dòng | Nội dung | Đổi nếu muốn sạch |
|---|---|---|
| `observability/clickhouse/init.sql:32` | `-- Same 30 days as Loki's retention_period (720h); whole day-partitions are dropped.` | `-- 30 days (the retention the user accepted in ADR-006/052); whole day-partitions are dropped.` (đổi init.sql không tác động DB đã khởi tạo; `init.sql` chỉ chạy khi thư mục dữ liệu trống) |
| `tests/test_clickhouse_log_reader.py:284` | `# ... ids replaced); Loki had removed three keys of each.` | bỏ vế sau dấu chấm phẩy |

`docs/code-standards.md` và `AGENTS.md`: grep `loki|grafana` trong hai file = 0 kết quả. Không có `CONVENTION_CHANGE`.

## Sau khi sửa (grep AC8, chạy lại)

```
./.env
./benchmark/vision/codex/mongchiton-regression-20261101.json
./docs/adr/016-vision-button-scope.md
./docs/adr/017-vision-anonymous-button-bindings.md
./docs/adr/051-log-design.md
./docs/adr/052-clickhouse-log-store.md
./observability/clickhouse/init.sql
./tests/test_clickhouse_log_reader.py
./tests/test_observability_compose.py
```

Khác danh sách cho phép: đúng hai file chú thích ở trên. Mọi thứ còn lại nằm trong danh sách.
