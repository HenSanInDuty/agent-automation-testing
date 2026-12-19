STATUS: DONE (steps 1-5; step 0 and 6 are the main session's; nothing was run against the real stack)

# Phase 2, be-developer round 1

```
CONTEXT_CHECK
- conventions: docs/code-standards.md (index to AGENTS.md, read in full); AGENTS.md; docs/adr/051-log-design.md; observability/loki/Dockerfile (template). docs/api-conventions.md does not exist (phase 2 says not applicable).
- graphs: không graph nào phủ vùng này (observability/, docker-compose.yml). Plan says the graph `observability-logs` is phase 3's; not created here.
- blast radius: 0 file bị phụ thuộc / 0 file phụ thuộc (hgraph brief: none of the touched files are in the import index except init.sql and the test)
```

## Impact inventory

### Database
| Mục | |
|---|---|
| Postgres | không đụng |
| ClickHouse DB / bảng | DB `logs`, bảng `logs.app_logs` (mới), `MergeTree`, `PARTITION BY toDate(ts)`, `ORDER BY (toStartOfHour(ts), service, ts)` |
| Cột | ghi: `body String CODEC(ZSTD(3))`, `ingested_at DateTime64(3,'UTC') DEFAULT now64(3)`. MATERIALIZED từ `body`: `ts`, `service`, `environment`, `level`, `event` (LowCardinality), `message`, `session_id`, `run_id`, `operation_id`, `job_id`, `correlation_id`. Không cột nào nullable. Index bloom_filter(0.01): `session_id`, `operation_id`, `job_id` |
| Thay đổi | ADD (bảng và 2 user mới). Không ALTER/DROP |
| Migration | `observability/clickhouse/init.sql` (chạy bởi entrypoint của image khi thư mục dữ liệu trống; `IF NOT EXISTS`). Rollback: `docker compose rm -sf clickhouse` + `docker volume rm auto-at-ui_clickhouse-data`; gỡ `[OUTPUT] http` khỏi `fluent-bit.conf` (Loki chạy song song nên không mất đường log) |
| Backfill | không; 0 dòng cũ |
| Lock & downtime | không (bảng mới) |
| Consumer khác | chỉ fluent-bit (INSERT, `log_writer`) và control-plane (SELECT, `log_reader`, phase 3) |
| Index | bloom cho 3 cột lọc; PK/partition theo `ts` |
| TTL | `toDateTime(ts) + INTERVAL 30 DAY DELETE`, `ttl_only_drop_parts = 1` |

### File và contract
| File | Việc | Lý do |
|---|---|---|
| `observability/clickhouse/Dockerfile` | tạo | image ghim tag 26.8.51 + COPY 3 file cấu hình |
| `observability/clickhouse/init.sql` | tạo | DB, bảng, TTL |
| `observability/clickhouse/users.xml` | tạo | 2 user, profile, grant, `from_env`, `default` chỉ loopback |
| `observability/clickhouse/config.xml` | tạo | log ra console, `warning`, giảm RAM, gỡ `system.*_log` |
| `observability/fluent-bit/fluent-bit.conf` | sửa (+22) | `[OUTPUT] http`, `scheduler.cap 60`; Loki nguyên vẹn; không `nest` |
| `docker-compose.yml` | sửa (+28) | service `clickhouse`, `fluent-bit` depends_on + env, `control-plane` 3 env, volume `clickhouse-data` |
| `.env.example` | sửa (+5) | 2 mật khẩu dev |
| `tests/test_observability_compose.py` | sửa (+142) | 5 test mới |
| `docs/adr/052-clickhouse-log-store.md` | tạo | ADR đề xuất |

Caller / contract: không đổi chữ ký hàm nào. Contract mới: env `CLICKHOUSE_WRITER_PASSWORD`, `CLICKHOUSE_READER_PASSWORD` (compose có mặc định dev, `.env.example` trùng), env của control-plane `CLICKHOUSE_URL`, `CLICKHOUSE_READER_USER`, `CLICKHOUSE_READER_PASSWORD` (chưa có mã đọc, phase 3), image `auto-at-clickhouse:local`, volume `clickhouse-data`, hostname `clickhouse:8123`. `.env` thật không sửa; không có mật khẩu thật trong repo (grep không thấy mật khẩu thử `wpw-test`/`rpw-test`).
Test hiện có phủ vùng: 5 test cũ của `test_observability_compose.py` vẫn qua (Loki, grafana, logging, parser). Chưa có test chạy stack thật (việc của QA bước 6).

## Ladder cho file mới
| File | Lời giải chọn | Đã tìm để tái dùng |
|---|---|---|
| `clickhouse/Dockerfile` | mẫu có sẵn | `observability/loki/Dockerfile:1-3` (FROM tag ghim + COPY) |
| `clickhouse/init.sql` | native của ClickHouse; DDL đã chạy thật ở khảo sát | `reports/survey/clickhouse.md` mục 3.1; không có công cụ migration trong repo (tìm `alembic`/`migrations` chỉ có cho Postgres, không dùng cho kho khác), `/docker-entrypoint-initdb.d` có sẵn trong image (`/entrypoint.sh` xác nhận dòng 172-216) |
| `clickhouse/users.xml` | native (`users.d`, `from_env`, `grants`) | scratchpad `ch/users_env.xml` đã chạy; sửa: thêm `max_memory_usage`/`max_rows_to_read` (phase yêu cầu), profile writer, thu hẹp `networks` |
| `clickhouse/config.xml` | native (`config.d`) | scratchpad `ch/lowmem.xml` đã chạy; thêm khối `<logger>` |
| ADR-052 | mẫu ADR | `docs/adr/051-log-design.md` (đầu đề `# ADR N:`, `Status:`, Context/Decision/Consequences) |
Không thêm dependency, không Lua mới, không code Python mới ngoài test.

## Các điều đã kiểm bằng container tạm (không đụng stack)
Hai container tạm tên `p2dev-ch-tmp` (clickhouse, ảnh `clickhouse/clickhouse-server:26.8.51`, không volume đặt tên, không publish cổng) và `p2dev-fb-tmp` (`auto-at-fluent-bit:local`, chỉ `--dry-run`), cộng vài container `docker run --rm` ngắn để gọi từ "container khác". Tất cả đã xoá (`docker rm -fv`; `docker ps -a --filter name=p2dev` rỗng). Không dùng `docker compose up/build/stop/rm`, không chạm container của stack. (Chỉ đọc: `docker images`, `docker network inspect auto-at-ui_default` = 172.23.0.0/16.)

Kết quả thật (cấu hình cuối cùng, nạp bằng `docker cp` vào `config.d/log-store.xml`, `users.d/log-store-users.xml`, `/docker-entrypoint-initdb.d/init.sql`):
- Server khởi động; `/ping` OK sau khoảng 8 giây; init.sql chạy (`/entrypoint.sh: running /docker-entrypoint-initdb.d/init.sql`); `system.users` có `default`, `log_reader`, `log_writer` (nguồn `users_xml`).
- Log ra console (`docker logs` thấy log của server, `/var/log/clickhouse-server/` rỗng) ở mức warning. Mặc định của image: `<log>`/`<errorlog>` là file, `console` là tự dò TTY, nên `<console>1</console>` là cần.
- RAM `docker stats` 114,6 MiB lúc rảnh.
- `GRANT INSERT ON logs.app_logs TO log_writer`; `GRANT SELECT ON logs.app_logs TO log_reader`.
- `FORMAT JSONAsString` qua HTTP với 2 dòng JSON: 2 dòng vào; `ts` = `body.timestamp` khi hợp lệ, `ts` = `ingested_at` khi `timestamp` là "garbage"; `service`, `level`, `event`, `session_id` trích đúng.
- Từ container khác (qua IP container 172.18.0.2): `default` không auth: 401 code 194; `log_reader` đúng mật khẩu SELECT: 200; sai mật khẩu: 403 code 516; `log_reader` `SELECT system.users`/`DROP TABLE`/`INSERT`: 403 code 497; `log_writer` `SELECT`: 403 code 497; `param_sid = x' OR 1=1 --`: `count() = 0`; `default_format=JSONEachRow` với `readonly=1`: 200 và đúng JSON (không lỗi READONLY 164); tham số `{a:DateTime64(3,'UTC')}` dạng `YYYY-MM-DD hh:mm:ss.fff` hoạt động; `numbers(5000)` > `max_result_rows`: 500 code 396.
- fluent-bit: `fluent-bit --dry-run` với `fluent-bit.conf` mới trong image của stack: `configuration test is successful`.

## Điểm lệch so với phase (cần biết)
1. `SHOW CREATE TABLE logs.app_logs` in TTL là `toDateTime(ts) + toIntervalDay(30)`, KHÔNG phải `INTERVAL 30 DAY`. Tiêu chí "SHOW CREATE TABLE có `TTL ... 30 DAY`" (AC 5c, QA bước 6) sẽ không khớp theo chữ; kiểm `toIntervalDay(30)`. Test của tôi kiểm `init.sql` (nguồn), đúng như phase mô tả. Đã ghi trong ADR-052.
2. Healthcheck `wget /ping` trên localhost có thể qua khi server TẠM của entrypoint (nghe 127.0.0.1) đang chạy `init.sql`. fluent-bit nối bằng IP container nên bị từ chối cho tới khi server thật nghe, rồi retry; không mất dòng, nhưng cửa sổ này có thể cho vài `[warn]` lúc khởi động. Giữ healthcheck theo phase; ghi trong ADR.
3. Phase nói "đặt `networks` về mạng compose nếu làm được": làm bằng loopback + `10/8`, `172.16/12`, `192.168/16` (mạng của stack là 172.23.0.0/16). Nếu engine khác dùng dải khác (ví dụ `198.18/15`) thì writer bị từ chối: tín hiệu là fluent-bit log 403 code 516 hoặc "IP not allowed". Chưa thử trên mạng compose thật. `default` chỉ nhận loopback (image đã làm vậy khi không đặt `CLICKHOUSE_USER`/`PASSWORD`, dòng 146-156 của `/entrypoint.sh`; viết rõ trong `users.xml` để không phụ thuộc entrypoint). `clickhouse-client` trong container vẫn vào được bằng `default` không mật khẩu.
4. Test đối với `[FILTER] nest`: tôi chỉ cấm `nest`, không cấm `rewrite_tag`, vì `rewrite_tag` là phương án dự phòng đã ghi trong phase.
5. Image khai `VOLUME /var/log/clickhouse-server` nên mỗi container vẫn có một volume ẩn danh rỗng (log ra console). Không thêm volume; `docker compose rm -v` xoá nó.
6. Không đặt `ulimits`/`nofile` (khảo sát có đặt 262144, "không kiểm bỏ thì sao"). Tôi không thấy cảnh báo nofile trong log của container tạm; nếu `docker logs clickhouse` có cảnh báo `nofile` ở stack thật thì thêm `ulimits`.

## Kết quả kiểm
`uv run ruff check .`:
```
E501 Line too long (104 > 100)
   --> benchmark\vision\accuracy\run.py:292:101
Found 1 error.
```
(chỉ lỗi cũ được chấp nhận; exit 1 vì lỗi cũ.)

`CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_observability_compose.py --basetemp=.pytest-artifacts/p2-dev3 -p no:cacheprovider -rs`:
```
collected 10 items
tests\test_observability_compose.py ..........                           [100%]
============================= 10 passed in 0.30s ==============================
```
10 passed, 0 skipped (baseline 5 passed). 5 test mới: `test_fluent_bit_sends_every_record_to_clickhouse_and_still_to_loki`, `test_clickhouse_service_is_internal_and_gets_both_passwords`, `test_clickhouse_table_keeps_thirty_days_and_derives_columns_from_body`, `test_clickhouse_users_are_least_privilege_and_hold_no_password`, `test_clickhouse_server_config_logs_to_the_console_and_avoids_the_known_crash`.

`docker compose -f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml -f docker-compose.spool-volume.yml --profile claude config -q` (có `CLAUDE_BRIDGE_TOKEN_DIR`): exit 0; `clickhouse` có `logging` json-file 10m x 3, không `ports`, healthcheck, volume `clickhouse-data`.

`hgraph check` (không `--changed`, đọc exit trực tiếp): exit 0, `10 graph, 752 file source ✔ Không có vấn đề.`

## Khám phá hgraph cho phase 3
`hgraph which`/`brief` trên 9 file của phase: tất cả "chưa thuộc graph nào". Index (`SOURCE_EXT` trong `hgraph.mjs:21-29`) chỉ gồm các đuôi mã nguồn và `.sql`: `init.sql` và `tests/test_observability_compose.py` có trong index; `Dockerfile`, `users.xml`, `config.xml`, `fluent-bit.conf`, `redact.lua`, `docker-compose.yml`, `.env.example`, ADR `.md` là "không có trong index". `hgraph add <slug> <file>` vẫn nhận file ngoài index (`hgraph.mjs:1042-1056`: chỉ in cảnh báo "Không thấy trong index"), nên graph `observability-logs` liệt kê được cả `.conf`/`.xml`, nhưng hgraph không tính cạnh import cho chúng (chỉ có tác dụng liệt kê và `check` kiểm file tồn tại). Tôi không chạy `hgraph add`/`new` (không tạo graph, đúng yêu cầu): chỉ chạy `which`/`brief` và đọc mã nguồn hgraph; hành vi của `check` với file ngoài index chưa thử.

## Việc của phiên chính ở bước 6 (lệnh dựng cụ thể)
```bash
cd auto-at-ui
export CLAUDE_BRIDGE_TOKEN_DIR=C:/Users/hen/.auto-at/claude-bridge-secrets
F="-f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml -f docker-compose.spool-volume.yml --profile claude"
docker compose $F up -d --build clickhouse fluent-bit control-plane
docker compose $F ps clickhouse fluent-bit
docker compose $F logs --no-log-prefix --tail 40 clickhouse fluent-bit
```
- KHÔNG xoá volume `fluent-bit-buffer` (đọc lại toàn bộ log, nhân đôi dòng ở cả hai kho). Rebuild `fluent-bit` cần vì `Dockerfile` của nó COPY file cấu hình vào image.
- Không cần `.env`: mặc định dev nằm trong compose. Nếu `.env` có `CLICKHOUSE_*` thì dùng giá trị đó.
- Mọi `docker compose exec` dùng `-T`. Xem bảng bằng tay: `docker compose $F exec -T clickhouse clickhouse-client -q "SELECT service, count() FROM logs.app_logs GROUP BY service"` (user `default` từ loopback, không mật khẩu).
- Thứ tự QA theo phase: (1) hai output cùng lúc, nếu `JSONAsString` hỏng thì chuyển `rewrite_tag`; (2) đếm độc lập `qa-seq`; (3) redaction; (4) user/bảo mật (các lệnh tôi đã dùng nằm ở mục trên; dùng `docker compose exec -T control-plane python -c ...` hoặc container tạm trong mạng `auto-at-ui_default` để gọi `clickhouse:8123`); (5) `kiri_raw` thật; (6) outage 30 giây rồi 12 phút; (7) chạm trần buffer; (8) đo.

## Chưa thử được vì không có stack (phải làm ở QA)
- Hai output (Loki và ClickHouse) chạy đồng thời trên fluent-bit thật, đếm cả hai; nhãn Loki còn đúng.
- `JSONAsString` với payload `json_lines` của fluent-bit 4.2.0 (tôi chỉ thử chuỗi JSON dòng-một-object bằng `wget`, không phải fluent-bit; cấu hình fluent-bit chỉ qua `--dry-run`).
- `http_passwd ${CLICKHOUSE_WRITER_PASSWORD}` được fluent-bit thay thế đúng, `compress gzip`, `http.response_timeout 10s`, `storage.total_limit_size 256M` ở mức output (dry-run chỉ chứng tỏ cú pháp chấp nhận).
- Parser `kiri_raw` với `container.log` thật; Docker thật.
- `scheduler.cap 60` có đổi thời gian bỏ chunk (4 đến 10 phút) như tính; outage dài; chạm trần buffer; trùng dòng khi ClickHouse nhận rồi timeout.
- Dải IP `networks` với mạng compose thật (hợp lệ trên mạng bridge `172.18.0.0/16` của container tạm và theo `auto-at-ui_default` = 172.23/16, nhưng fluent-bit/control-plane chưa nối thật).
- Độ trễ `ingested_at - ts` trên 500 dòng thật; dung lượng `system.parts`; RAM/CPU lúc ghi.
- Cảnh báo `nofile` ở stack thật; healthcheck có qua sớm trong lúc init hay không.

## GRAPH_UPDATE
- graph đã cập nhật: không cần ở phase này — phase nêu rõ graph `observability-logs` do phase 3 lập; không graph nào hiện có phủ các file này. File `.xml/.conf/Dockerfile` ngoài index của hgraph (xem trên). Nên lập graph mới tên `observability-logs` ở phase 3 (đã có trong plan).
- file mới chưa đưa vào graph: observability/clickhouse/Dockerfile, init.sql, users.xml, config.xml, docs/adr/052-clickhouse-log-store.md
- hgraph check: exit 0, `hgraph check — 10 graph, 752 file source ✔ Không có vấn đề.`
