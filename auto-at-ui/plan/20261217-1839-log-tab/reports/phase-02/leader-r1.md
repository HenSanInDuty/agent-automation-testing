STATUS: PASS

# Phase 2, leader review r1

VERDICT: PASS
CONVENTION: docs/code-standards.md (index) -> AGENTS.md ("Required checks" mục 6 production/infrastructure, "Boundaries requiring user direction"), ADR-051. docs/api-conventions.md không tồn tại (phase nói không áp dụng). Khớp; không có mục nào bị code làm ngược.
GRAPH: `hgraph check` exit 0 ("10 graph, 752 file source, Không có vấn đề"). Phase 2 không có graph phủ vùng này (graph `observability-logs` là của phase 3, đúng plan); file mới Dockerfile/users.xml/config.xml/ADR nằm ngoài index của hgraph; `init.sql` trong index nhưng chưa thuộc graph, chấp nhận vì plan hẹn phase 3.

## BLOCKING
Không có.

## Theo 8 mục được giao

1. Phạm vi và fluent-bit: diff `fluent-bit.conf` chỉ cộng (scheduler.cap 60 trong [SERVICE], 1 [OUTPUT] http); output Loki, các INPUT/FILTER nguyên vẹn; `redact.lua`, `parsers.conf`, `observability/loki`, `observability/grafana` không đổi (git status rỗng). Không có `[FILTER] nest`. Retry_Limit 10, scheduler.cap 60, storage.total_limit_size 256M, json_date_key false, compress gzip, Match docker.*, URI đúng phase. Graphs README/vision-dashboard sửa trong cây là của phase 1 (diff không nhắc clickhouse/fluent), không thuộc phase này.
2. Bảo mật, đã kiểm trên stack đang chạy (chỉ đọc; gọi từ container control-plane, IP 172.23.0.9):
   - default không auth: 401 code 194 (bị chặn); log_reader SELECT 200; sai mật khẩu 403 code 516; reader SELECT system.users 403 code 497; reader DROP 403; reader INSERT 403; log_writer SELECT 403; reader `SETTINGS max_execution_time=0` 500 code 164 READONLY (không tự nới giới hạn được); reader sleep vượt giới hạn bị chặn code 160.
   - `docker inspect`: ports null, PortBindings rỗng (không publish). Compose `ports:` vắng, test khẳng định.
   - Mật khẩu: chỉ có `from_env` trong users.xml (test khẳng định không có text/hash), mặc định dev `...development-only` trong compose + `.env.example` (có chủ đích, mẫu Grafana). grep không thấy mật khẩu thử `wpw-test`/`rpw-test` hay mật khẩu khác trong repo ngoài plan/.
   - Profile reader đúng phase file: readonly=1, max_execution_time 4, max_result_rows 2000 throw, max_memory_usage 5e8, max_rows_to_read 2e8; grants SELECT/INSERT đúng một bảng.
   - Dải `networks` (loopback + 10/8 + 172.16/12 + 192.168/16): chấp nhận được. Cổng không publish, cần mật khẩu, chỉ container cùng mạng compose với đủ thông tin đăng nhập vào được; dải RFC1918 bao mọi pool bridge mặc định của Docker. Thu hẹp hơn cần ghim subnet cho mạng compose hoặc dựa PTR/host_regexp (mong manh), không đáng. Rủi ro thật duy nhất: engine dùng dải ngoài RFC1918 (vd 198.18/15) thì writer bị từ chối; tín hiệu rõ (403/516 hay "IP not allowed" trong log fluent-bit), không mất đường Loki ngoài việc fluent-bit chờ retry. Giữ nguyên.
3. Compose: healthcheck đúng phase (wget có sẵn trong image; container healthy thật); fluent-bit depends_on clickhouse service_healthy + env WRITER; clickhouse có `logging: *default-logging`, volume `clickhouse-data` khai ở cấp cao, environment đủ cả hai mật khẩu; control-plane có CLICKHOUSE_URL/READER_USER/READER_PASSWORD (control-plane vẫn healthy, không có WRITER). `docker compose ... config -q` (4 file -f, --profile claude): exit 0.
4. init.sql: DDL, `PARTITION BY toDate(ts)`, `ORDER BY (toStartOfHour(ts), service, ts)`, TTL 30 DAY DELETE, ttl_only_drop_parts=1, ba bloom_filter (session_id, operation_id, job_id), `body String CODEC(ZSTD(3))`, `ingested_at DateTime64(3) DEFAULT now64(3)`, các cột MATERIALIZED đúng như phase. SHOW CREATE TABLE trên stack thật khớp.
5. Test: 5 test mới khẳng định giá trị cụ thể (so sánh bằng, không phải `assert True`; phân tích conf/compose/XML thật); phủ mọi assert phase yêu cầu (output http, json_date_key, Retry_Limit, total_limit_size, không nest, hai mật khẩu, logging, không ports, TTL/bảng, from_env, không mật khẩu). 5 test cũ giữ nguyên. Không vacuous.
6. ADR-052: Status proposed; nêu đích ClickHouse thay Loki, Grafana gỡ, retry/buffer (Retry_Limit, cap, 256M), tư thế bảo mật mới (API theo phiên, tenant ở Postgres), người vận hành dùng clickhouse-client, retention 30 ngày; ghi cả điểm lệch (TTL in dạng toIntervalDay, healthcheck). Digest nêu trong ADR (`sha256:476b94...`) và kích thước 281 MB khớp `docker image inspect`.
7. Over-engineering (ponytail): không có delete/yagni/stdlib/native hoặc dependency mới. Không thêm dependency; Dockerfile theo mẫu Loki; init.sql dùng native `/docker-entrypoint-initdb.d`; `default` pinned loopback là bắt buộc của phase (không dựa vào entrypoint) và test giữ nó. Không có tag cần thiết nào.
8. Ba điểm lệch dev báo:
   - TTL in `toIntervalDay(30)`: KHÔNG sửa code. Đã xác nhận trên stack thật: `TTL toDateTime(ts) + toIntervalDay(30)`. ClickHouse luôn chuẩn hoá, không thể in `INTERVAL 30 DAY`. Hệ quả: câu chữ AC 5c trong plan.md và QA bước 6 phase 2 ("SHOW CREATE TABLE có `TTL ... 30 DAY`") sẽ không khớp theo chữ; phiên chính nên sửa chữ thành `toIntervalDay(30)` (phase 3 route + QA). Không phải convention docs.
   - Healthcheck qua khi server tạm đang chạy init.sql: chấp nhận. Chỉ xảy ra ở lần đầu volume trống; fluent-bit nối bằng IP container bị từ chối rồi retry, không mất dòng. Log fluent-bit trên stack thật không có warn/error, `HTTP status=200` cho output http.
   - Dải mạng: xem mục 2, chấp nhận.

## OPTIONAL
- observability/fluent-bit/fluent-bit.conf:9: `scheduler.cap 60` áp cho toàn bộ fluent-bit, kể cả output Loki (Retry_Limit 10 của Loki cũng bỏ chunk sau khoảng 10 phút thay vì hàng giờ). Đúng với quyết định đã duyệt (mục 4) nhưng comment trong conf nói như chỉ ảnh hưởng ClickHouse; có thể sửa chữ cho khỏi gây hiểu nhầm. Không chặn.
- Log ClickHouse lần khởi động đầu có vài `<Warning> Listen [0.0.0.0]:8123/9000/... Address already in use` (image nghe cả `::` lẫn `0.0.0.0`, và server tạm của entrypoint). Vô hại (server healthy, ghi/đọc qua mạng compose chạy), chỉ là ồn ở mức warning. Không cần sửa.
- `ts` lấy từ `body.timestamp` do dịch vụ phát: dòng có timestamp tương lai/xa sẽ tạo partition lệch và không hết hạn đúng lúc. Chỉ 4 service first-party phát, nên rủi ro thấp; nếu phase sau muốn cứng hơn thì kẹp `ts` vào [ingested_at - 30 ngày, ingested_at + 1 ngày].

## Chưa kiểm được ở review (việc của QA phase 2, đúng như dev ghi)
Hai output đồng thời đếm đủ cả Loki lẫn ClickHouse, đếm độc lập `qa-seq`, độ trễ trên 500 dòng, outage 30 giây/12 phút, chạm trần buffer, kiri_raw thật. Trên stack hiện tại bảng mới có 5 dòng của một service; chưa đủ để kết luận AC 1 và AC 2.

## EVIDENCE
- `uv run ruff check .` (CODEX_BRIDGE_ENABLED=false): `Found 1 error.` ở benchmark/vision/accuracy/run.py (lỗi cũ E501), exit 1; không lỗi mới.
- `uv run pytest tests/test_observability_compose.py --basetemp=.pytest-artifacts/p2-leader -p no:cacheprovider -rs`: `collected 10 items ... 10 passed in 0.25s`, 0 skipped.
- `docker compose -f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml -f docker-compose.spool-volume.yml --profile claude config -q`: exit 0.
- `hgraph check`: exit 0.
- `docker ps`: clickhouse/loki/control-plane healthy; `docker inspect clickhouse`: PortBindings rỗng.
- Truy vấn bảo mật từ container control-plane: kết quả ở mục 2.
- `SHOW CREATE TABLE logs.app_logs` (stack thật): `PARTITION BY toDate(ts) ORDER BY (toStartOfHour(ts), service, ts) TTL toDateTime(ts) + toIntervalDay(30) SETTINGS ttl_only_drop_parts = 1`.
- Không dừng/restart/rm container nào; chỉ docker logs/exec đọc và một script đọc chạy qua `python -` trong control-plane (không ghi file trong container).
