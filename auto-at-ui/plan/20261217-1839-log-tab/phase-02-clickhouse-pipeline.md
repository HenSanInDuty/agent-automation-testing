---
phase: 2
title: "Ống ghi, bảng ClickHouse, compose"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: []
---

## Mục tiêu

Dòng log first-party của 4 service vào bảng `logs.app_logs` trong ClickHouse qua fluent-bit, chạy song song với Loki (chưa gỡ gì). Chưa có endpoint đọc (phase 3).

Cơ sở: `reports/survey/clickhouse.md`. Thử nghiệm cô lập (chỉ một output `http`, **chưa từng thử cùng lúc với output Loki**) đã chứng minh: fluent-bit 4.2.0 ghi được qua output `http` (không có output ClickHouse riêng); 1 626 dòng vào, 1 302 dòng ra khớp `redact.lua`; độ trễ trung vị 590 ms; dừng ClickHouse 30 giây không mất, không trùng (6 800/6 800); ClickHouse chạy ở 115–139 MiB RAM lúc rảnh.

## Database Impact

- Postgres: không đụng.
- ClickHouse (kho mới), DB `logs`, bảng `logs.app_logs` (DDL ở `reports/survey/clickhouse.md` mục 3.1):
  - Cột ghi: `body String CODEC(ZSTD(3))` (JSON thô sau `redact.lua`), `ingested_at DateTime64(3) DEFAULT now64(3)`.
  - Cột `MATERIALIZED` từ `body`: `ts` (từ `body.timestamp`, rơi về `ingested_at` nếu không phân tích được), `service`, `environment`, `level`, `event` (`LowCardinality`), `message`, `session_id`, `run_id`, `operation_id`, `job_id`, `correlation_id`; bloom_filter chỉ cho `session_id`, `operation_id`, `job_id` (các cột dùng để truy vấn; `run_id`, `correlation_id` giữ làm cột cho người vận hành, không đánh index vì không truy vấn nào của plan lọc theo chúng).
  - `ENGINE = MergeTree`, `PARTITION BY toDate(ts)`, `ORDER BY (toStartOfHour(ts), service, ts)`, `TTL toDateTime(ts) + INTERVAL 30 DAY DELETE`, `ttl_only_drop_parts = 1`.
  - Hai user: `log_writer` (profile `readonly=0`, `GRANT INSERT ON logs.app_logs`), `log_reader` (profile `readonly=1`, `max_execution_time=4` — khảo sát thử với 5, đồng nhất về 4 để thấp hơn timeout 5 giây của client, `max_result_rows=2000`, `result_overflow_mode=throw`, `max_memory_usage=500000000`, `max_rows_to_read=200000000`, `GRANT SELECT ON logs.app_logs`). Mật khẩu nạp bằng `from_env` (đã chạy thật).
- Rollback: `docker compose rm -sf clickhouse` rồi `docker volume rm` volume `clickhouse-data`, và xoá output `http` khỏi `fluent-bit.conf` (Loki vẫn chạy song song nên không mất đường log). Không có backfill, không có khoá, bảng mới.
- Consumer khác: chỉ fluent-bit (ghi) và control-plane (đọc, phase 3).

## File liên quan

Tạo:
- `observability/clickhouse/Dockerfile` — `FROM clickhouse/clickhouse-server:26.8.51` (ghim tag; ghi chú digest nếu muốn tái lập) + COPY cấu hình. Ladder: mẫu `observability/loki/Dockerfile`.
- `observability/clickhouse/init.sql` — DB, bảng, TTL (chạy qua `/docker-entrypoint-initdb.d`, có sẵn trong image; repo không có công cụ migration).
- `observability/clickhouse/users.xml` — hai user, profile, grants, `from_env`; thu hẹp `networks` về mạng compose nếu làm được.
- `observability/clickhouse/config.xml` — cấu hình giảm RAM đã chạy thật: `mark_cache_size 134217728`, `uncompressed_cache_size 0`, `max_server_memory_usage_to_ram_ratio 0.5`, gỡ (`remove="1"`) các bảng `system.*_log`; log chỉ ra console (gỡ `<log>`/`<errorlog>` bằng `remove="1"`, giữ console; kiểm image 26.8.51 mặc định ghi đâu) để vào json-file của Docker như các service khác, **không cần volume log riêng**; mức `warning` (chưa thử). **Không đặt `background_pool_size`** (làm server không khởi động). Chặn user `default` đăng nhập từ ngoài: thu hẹp `networks` hoặc đặt mật khẩu/vô hiệu hoá (khảo sát mục 8.5 chưa chặn).
- `docs/adr/052-<slug>.md` — bản đề xuất (status proposed): đích log là ClickHouse thay Loki; Grafana bị gỡ; quyết định retry/buffer; tư thế bảo mật mới (người dùng sản phẩm đọc log phiên của mình qua API); người vận hành dùng `clickhouse-client`. Chốt ở phase 6. Số ADR kế tiếp số lớn nhất hiện có (051).

Sửa:
- `observability/fluent-bit/fluent-bit.conf` — thêm `[OUTPUT] http` tới `clickhouse:8123` (`Match docker.*` như output Loki; `URI /?query=INSERT%20INTO%20logs.app_logs%20(body)%20FORMAT%20JSONAsString`, `Format json_lines`, `json_date_key false`, `http_user log_writer`, `http_passwd ${CLICKHOUSE_WRITER_PASSWORD}`, `compress gzip`, `Retry_Limit 10`, `http.response_timeout 10s`, `storage.total_limit_size 256M`); thêm `scheduler.cap 60` trong `[SERVICE]`. **Không dùng `[FILTER] nest`**: filter áp lên record dùng chung cho mọi output cùng tag, làm output Loki (`Labels service=$service,...`, `remove_keys`, dòng `:37-45`) mất nhãn. `FORMAT JSONAsString` gán nguyên object JSON vào cột `body` duy nhất. Cách này **chưa thử** (khảo sát dùng `nest` + `JSONEachRow`): bước thử đầu tiên ở QA phase 2 phải chạy fluent-bit thật với hai output cùng lúc và đếm cả Loki lẫn ClickHouse; nếu `JSONAsString` không chạy, dùng `rewrite_tag` tạo bản sao tag `ch.*`, nest chỉ trên `ch.*` và `Match ch.*` cho output http. **Giữ output Loki nguyên vẹn** (gỡ ở phase 6). Cây bẩn: đọc `git diff` của file trước.
- `docker-compose.yml` — service `clickhouse` (build `./observability/clickhouse`, `logging: *default-logging`, healthcheck `wget -q -O /dev/null http://localhost:8123/ping` interval 5s retries 10 start_period 10s, volume `clickhouse-data:/var/lib/clickhouse`, **không** `ports:`, và `environment:` có **cả hai** `CLICKHOUSE_WRITER_PASSWORD` và `CLICKHOUSE_READER_PASSWORD` vì `users.xml` nạp cả hai bằng `from_env`: thiếu thì server không khởi động và `depends_on: service_healthy` chặn luôn fluent-bit, tức cả đường Loki); `fluent-bit`: `depends_on` thêm `clickhouse: service_healthy` và env `CLICKHOUSE_WRITER_PASSWORD`; `control-plane`: env `CLICKHOUSE_URL: http://clickhouse:8123`, `CLICKHOUSE_READER_USER`, `CLICKHOUSE_READER_PASSWORD` (phase 3 mới đọc, thêm sớm để một lần dựng lại); khối `volumes:` cấp cao thêm `clickhouse-data`. **Mật khẩu dùng `${CLICKHOUSE_WRITER_PASSWORD:-<mặc định dev>}` ngay trong compose** (mẫu Grafana `:327`), vì `.env` thật của user không có hai biến này và agent không được sửa `.env`. Không xoá `loki`, `grafana`.
- `.env.example` — `CLICKHOUSE_WRITER_PASSWORD`, `CLICKHOUSE_READER_PASSWORD` với giá trị mặc định dev rõ ràng (mẫu khối Grafana `:145-148`) khớp mặc định trong compose; secret thật không vào repo. Phase 3 không thêm biến env nào khác (xem phase 3).
- `tests/test_observability_compose.py` — giữ các assert Loki hiện có (Loki còn chạy); thêm assert: fluent-bit có output `http` tới `clickhouse`, `json_date_key false`, `Retry_Limit 10`, `storage.total_limit_size`, **không có `[FILTER] nest`**; service `clickhouse` có `environment:` cho cả hai mật khẩu; service `clickhouse` có `logging: *default-logging` và không có `ports:`; `init.sql` có `TTL ... 30 DAY`, bảng `logs.app_logs`, hai user; `users.xml` dùng `from_env` cho mật khẩu và không chứa mật khẩu thật. Test logging hiện có (`~:120-130`) yêu cầu mọi service dựng mới có `logging: *default-logging`.

Không đụng: `redact.lua`, `parsers.conf`, `observability/loki/`, `observability/grafana/`, mã control-plane.

## Luồng dữ liệu của phase này

stdout container → file log của engine (Kiri `container.log` qua parser `kiri_raw`; Docker `*-json.log`) → fluent-bit `tail` → parser `first_party_json` → `redact.lua` → output `http` (POST gzip, `INSERT ... FORMAT JSONAsString`) → `logs.app_logs`. Song song: cùng record (không bị filter nào đổi) đi tiếp tới output Loki như cũ. Bất đồng bộ, ngoài tiến trình của service; lỗi ClickHouse không ảnh hưởng service.

## Convention áp dụng

- `AGENTS.md` mục "Boundaries requiring user direction": hạ tầng mới (kho log) đã được user quyết ("log thì log vào clickhouse", 2026-12-17); ghi trong ADR-052.
- `AGENTS.md` mục "Required checks before helping" (production/infrastructure: tenant isolation, observability, retention). Retention: TTL 30 ngày khớp `retention_period: 720h` của Loki.
- ADR-051 (log stdout là lớp 1; info chỉ mang "request nào, bao lâu, có lỗi không") — không đổi.
- `docs/api-conventions.md` không tồn tại: không áp dụng ở phase này.

## Graph liên quan

- `observability/` và `docker-compose.yml` chưa thuộc graph nào (`hgraph brief`). Lập graph mới `observability-logs` ở phase 3 khi đã có mã (phủ cả thư mục này); ở phase này chỉ chạy `hgraph check` và đọc exit code.

## Các bước thực hiện

0. (Phiên chính) Xác nhận image `clickhouse/clickhouse-server:26.8.51` còn trên máy (`docker images`), nếu không kéo lại (khoảng 22 giây). Baseline: `docker stats --no-stream` và số dòng `logs` hiện có trong Loki để so.
1. Tạo `observability/clickhouse/*` từ nội dung đã chạy thật ở `reports/survey/clickhouse.md` (mục 3.1 DDL, mục 2 users, mục 6 config). File gốc nếu còn nằm trong scratchpad của phiên lập plan: `…\scratchpad\ch\{init.sql,users.xml,users_env.xml,lowmem.xml}`.
2. Sửa `fluent-bit.conf` (filter + output + `scheduler.cap`), giữ output Loki.
3. Sửa `docker-compose.yml` và `.env.example`.
4. Viết lại/ thêm assert trong `tests/test_observability_compose.py`; chạy `uv run pytest tests/test_observability_compose.py`.
5. Viết ADR-052 (bản đề xuất). Thử sớm `hgraph new observability-logs --feature ... --entry ...` xem hgraph có phủ file `.conf`/`.xml`/`.sql` không (`hgraph which` báo `fluent-bit.conf`, `docker-compose.yml` "chưa thuộc graph nào"); ghi kết quả vào báo cáo để phase 3 biết.
6. (Phiên chính) Dựng: `up -d --build clickhouse fluent-bit` (và `control-plane` để nhận env mới). **Không xoá volume `fluent-bit-buffer`** nếu không cần: xoá làm đọc lại toàn bộ log và nhân đôi dòng vào Loki. Chạy QA.

## Unit test phải viết

- `tests/test_observability_compose.py` như mô tả ở trên (đọc `fluent-bit.conf`, `docker-compose.yml`, `init.sql`, `users.xml` dạng text; không cần stack).
- Chạy: `uv run ruff check .` và `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_observability_compose.py --basetemp=.pytest-artifacts/<mới> -p no:cacheprovider`.

## Tiêu chí xong (checklist)

- [ ] Bảng `logs.app_logs` nhận dòng mới của cả 4 service (đếm theo `service` sau khi chạy một phiên hoặc vài request).
- [ ] Số dòng vào bảng bằng số dòng first-party mà `redact.lua` cho qua (so sánh độc lập như thử nghiệm: đếm bằng script trên cùng đoạn log).
- [ ] Độ trễ `ingested_at - ts` có trung vị dưới 3 giây trên ít nhất 500 dòng thật.
- [ ] Loki vẫn nhận log như cũ (song song), kể cả khi ClickHouse dừng (nhãn `service`, `environment`, `level` còn đúng).
- [ ] `docker compose config` hợp lệ; `clickhouse` healthy; không publish cổng.
- [ ] User đọc không INSERT/DROP/đọc `system.*` được; sai mật khẩu bị từ chối; truy vấn tham số `param_` không tiêm được.
- [ ] `ruff` và test compose sạch; ADR-052 (proposed) đã viết.

QA (bắt buộc), trên stack local do phiên chính dựng (mọi `docker compose exec` dùng `-T`; compose chạy với đủ 4 `-f` và `--profile claude`):
- **Hai output cùng lúc (đầu tiên):** chạy fluent-bit thật với output Loki và output ClickHouse cùng lúc; đếm cả hai (Loki còn nhãn `service`, `environment`, `level` đúng; ClickHouse nhận đủ). Không đạt thì đổi sang `rewrite_tag` theo mục fluent-bit.conf trước khi làm tiếp.
- **Đếm độc lập:** phát dòng thử có số thứ tự bằng script với `service` riêng (`qa-seq`) vào file nằm trong `Path` của `tail` (cần `service`, `environment`, `level` để `first_party_json` chấp nhận); dòng này vào cả bảng thật và Loki, giữ 30 ngày, lọc được theo `service = 'qa-seq'`.
- **Redaction trong bảng:** dòng có `Authorization`/`token`/`Bearer ...` chỉ còn `[REDACTED]` (`count()` của `body LIKE '%Bearer %'` ngoài `[REDACTED]` = 0).
- **User và bảo mật:** `log_reader` `INSERT`/`DROP`/đọc `system.*` bị từ chối; sai mật khẩu bị từ chối; từ container khác `http://clickhouse:8123/?query=SELECT 1` không auth bị từ chối (kiểm user `default`); truy vấn `param_` không tiêm được; `default_format=JSONEachRow` hoạt động với user `readonly=1` (nếu lỗi READONLY 164 thì ghi `FORMAT JSONEachRow` trong câu lệnh); `SHOW CREATE TABLE logs.app_logs` có `TTL ... 30 DAY`; dòng có `timestamp` hỏng cho `ts` = `ingested_at`; dòng `body` không phải JSON không làm hỏng cả lô.
- **Parser thật:** xác nhận chuỗi `kiri_raw` + `container.log` thật → bảng ClickHouse (thử nghiệm chỉ dùng file dạng Docker JSON do script tạo). Chưa chạy ổn thì ghi FAIL, hướng ClickHouse phải xem lại.
- **ClickHouse dừng:** `docker stop` 30 giây, rồi 12 phút (chia lượt chờ ≤ 9 phút, ghi nhịp tim vào `.log`): đếm `count()` và `uniqExact(seq)` trước-sau (dòng `qa-seq`), `RestartCount` của fluent-bit, RAM (`docker stats`, ngưỡng baseline + 100 MiB), kích thước thư mục buffer (`du` trong container, không quá 256 MiB), log fluent-bit; chunk bị bỏ sau hết retry kỳ vọng sau 4 đến 10 phút (mỗi lần chờ ngẫu nhiên trong [5, min(60, 5·2^n)] giây, tính từ công thức trong khảo sát, chưa chạy); trong suốt thời gian dừng Loki vẫn nhận dòng mới (đếm Loki trước-sau); sau khi bật lại dòng mới vào ClickHouse trong 30 giây; ghi rõ mất bao nhiêu dòng.
- **Chạm trần buffer:** đặt tạm trần nhỏ (không sửa file thật; dùng cấu hình thử riêng) và dừng ClickHouse cho tới khi chạm; tiêu chí đạt: fluent-bit không crash, không vượt trần, ghi log mất bao nhiêu chunk, vẫn chạy tiếp và vẫn gửi Loki khi ClickHouse bật lại.
- **Đo:** độ trễ, RAM/CPU của `clickhouse` lúc rảnh và lúc ghi, dung lượng bảng (`system.parts`).
- Đọc lại tài liệu fluent-bit 4.2.0 về `Retry_Limit`/`scheduler.cap` nếu số đo khác kỳ vọng (docs nhánh master mô tả cả tính năng v5.2 mà 4.2.0 chưa có).

## Rủi ro & tín hiệu nhận biết hỏng

- Server ClickHouse không khởi động vì cấu hình (`background_pool_size` đã làm chết ở thử nghiệm). Tín hiệu: healthcheck không qua, `docker logs clickhouse` có `BAD_ARGUMENTS`.
- fluent-bit gửi trùng khi ClickHouse nhận rồi timeout (chưa thử với fluent-bit thật; đã cắt khử trùng khỏi phase này). Tín hiệu: `count() > uniqExact(seq)` trong QA.
- Dòng bị mất một cách im lặng khi ClickHouse trả 4xx do dữ liệu hỏng (cột ghi chỉ là `body String` nên hiếm). Tín hiệu: số dòng vào < số dòng đủ điều kiện, và fluent-bit có `[error]` về status 4xx.
- `Read_from_Head On` + xoá `fluent-bit-buffer` đọc lại toàn bộ log: dòng bị nhân đôi ở cả hai kho. Không xoá volume này nếu không cần.
- Cây làm việc bẩn (`fluent-bit.conf`, `docker-compose.yml`, `.env.example`, `test_observability_compose.py` đều có thay đổi chưa commit của plan trước): đọc `git diff` trước khi sửa chồng; mốc test ở `reports/phase-01/test-baseline.md`.
- Tag image được dựng lại hằng ngày: ghim tag cụ thể; ghi digest trong ADR nếu cần tái lập.
- RAM: thêm khoảng 130 MiB. Tín hiệu: VM Kiri (7,4 GiB) thiếu bộ nhớ khi chạy cả stack.
