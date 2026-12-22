STATUS: DONE

# Khảo sát ClickHouse thay Loki làm kho log (ống ghi fluent-bit -> ClickHouse, reader trong control-plane)

Chỉ khảo sát + thử nghiệm cô lập. Không sửa file sản phẩm, không đụng container `auto-at-ui-*` (đã kiểm: trước và sau đều 19 container đang chạy; chỉ `docker logs --tail 600` và `docker ps/stats` lên stack thật). Mọi file thử nghiệm nằm trong scratchpad `C:\Users\hen\AppData\Local\Temp\claude\s\418457868280\scratchpad\` (`ch/init.sql`, `ch/users.xml`, `ch/users_env.xml`, `ch/lowmem.xml`, `fb/fluent-bit.conf`, `outage_test.py`, `mk_docker_log.py`). Các file này là bản đề xuất có chạy thật; plan có thể copy.

```
CONTEXT_CHECK
- conventions: AGENTS.md qua docs/code-standards.md (chỉ là mục lục trỏ về AGENTS.md); docs/api-conventions.md không tồn tại
  (đã nêu CONVENTION_ISSUE ở be-developer.md). Bám pattern HttpVisualWorker + port ở domain/ports.py.
- graphs: không graph nào phủ `observability/` và `docker-compose.yml` (hgraph brief: "chưa thuộc graph nào"); graph vision-exploration
  đã đọc ở khảo sát BE trước.
- blast radius: brief báo 0 file bị phụ thuộc / 0 file phụ thuộc cho observability/ và docker-compose.yml (không có import);
  blast radius thật là cấu hình: docker-compose.yml, .env.example, README.md, docs/*, tests/test_observability_compose.py (mục 5).
```

## Impact inventory (phần ClickHouse, chưa sửa gì)

### Database
- Postgres: **không đụng** (không bảng/cột/migration). Reader chỉ cần đọc thêm id: `visual_operations` (`models.py:360`) và `codex_bridge_jobs` (`models.py:198`) theo `session_id` (hàm repo đọc mới, xem mục 3.3).
- ClickHouse (kho mới, DB `logs`, bảng `logs.app_logs`): thiết kế đầy đủ ở mục 3. Không có dữ liệu cũ phải backfill (mục 7). Rollback = `DROP TABLE logs.app_logs` hoặc xoá volume `clickhouse-data`; không có khoá/downtime vì bảng mới. Consumer khác: chỉ control-plane (user đọc-chỉ) và fluent-bit (user ghi-chỉ).

### File & contract (đề xuất; chi tiết + Ladder ở mục 9)
- Mới: `observability/clickhouse/{Dockerfile,init.sql,users.xml,config.xml}`; code control-plane (`infrastructure/observability/clickhouse.py`, `application/session_logs.py`, `api/v1/routes/vision_logs.py`, domain port) giữ như be-developer.md nhưng đổi Loki -> ClickHouse.
- Sửa: `observability/fluent-bit/fluent-bit.conf` ([OUTPUT] + 1 filter), `docker-compose.yml`, `.env.example`, `README.md`, `config.py` (+URL/user/password reader), `tests/test_observability_compose.py`, docs.
- Xoá (phase cuối): `observability/loki/*`, `observability/grafana/*`, service `loki`/`grafana`, volume `loki-data`/`grafana-data`.
- Public contract mới: env `CLICKHOUSE_URL`, `CLICKHOUSE_READER_USER`, `CLICKHOUSE_READER_PASSWORD`, `CLICKHOUSE_WRITER_PASSWORD`; route `GET /api/v1/vision/explorations/{id}/logs` (đã có ở khảo sát BE). Không đổi `EventEnvelope`, `TestExecutionRequest/Result`.
- Test hiện có phủ vùng: `tests/test_observability_compose.py` (đọc fluent-bit.conf, loki-config.yaml, grafana; phải viết lại, mục 5); chưa có test nào cho đọc kho log.

### Luồng dữ liệu
stdout container -> file log engine (Kiri `container.log` / Docker `*-json.log`) -> fluent-bit `tail` + parser -> filter `first_party_json` -> `redact.lua` -> filter `nest` (mới) -> output `http` (POST gzip, `INSERT ... FORMAT JSONEachRow`) -> ClickHouse `logs.app_logs` (user `log_writer`) ... dashboard -> Next rewrite -> control-plane (Postgres kiểm quyền) -> httpx -> ClickHouse HTTP 8123 (user `log_reader`, `readonly=1`) -> JSON allowlist -> dashboard.

### Luồng nghiệp vụ
Không đổi so với be-developer.md: người dùng mở tab Log của phiên Vision, thấy dòng log đúng phiên. Khác: dòng của bridge và `vision.operation.failure_stage` giờ có thể hiện (mục 3.3) nhờ danh sách id từ Postgres.

### Ladder (tóm tắt; từng file ở mục 9)
tái dùng (fluent-bit, httpx, MockTransport, mẫu Dockerfile loki) -> stdlib -> native của ClickHouse (MATERIALIZED, TTL, bloom_filter, `from_env`, `param_`) -> không dependency mới. Không viết Lua mới, không thư viện clickhouse-connect.

---

## 1. Ống ghi: fluent-bit 4.2.0 -> ClickHouse

**Không có output ClickHouse riêng.** Kiểm bằng chạy thật: `docker run --rm fluent/fluent-bit:4.2.0 /fluent-bit/bin/fluent-bit --help`, danh sách Outputs gồm `http`, `es`, `opensearch`, `forward`, `kafka`, `loki`, `pgsql`, `tcp`, `opentelemetry`..., **không có `clickhouse`**. Dùng output `http` tới giao diện HTTP của ClickHouse (cổng 8123) với `INSERT ... FORMAT JSONEachRow`. (Output `pgsql` không dùng: ClickHouse không phải Postgres thật cho INSERT kiểu fluent-bit; chưa thử, không cần.)

**Cấu hình đã chạy thật** (scratchpad `fb/fluent-bit.conf`; filter parser + lua giữ nguyên bản repo; thêm 1 filter `nest`):

```
[FILTER]
    Name          nest
    Match         docker.*
    Operation     nest
    Wildcard      *
    Nest_under    body

[OUTPUT]
    Name            http
    Match           docker.*
    Host            clickhouse
    Port            8123
    URI             /?query=INSERT%20INTO%20logs.app_logs%20(body)%20FORMAT%20JSONEachRow
    Format          json_lines
    json_date_key   false
    http_user       log_writer
    http_passwd     ${CLICKHOUSE_WRITER_PASSWORD}
    compress        gzip
    Retry_Limit     10
    http.response_timeout 10s
    storage.total_limit_size 64M
```

Kết quả thật: `HTTP status=200`, gzip được ClickHouse giải mã (không cần cấu hình thêm), basic auth qua `http_user/http_passwd` hoạt động; ClickHouse đọc object lồng `body` thành **chuỗi JSON thô** nhờ `input_format_json_read_objects_as_strings` (mặc định bật): `body` là String chứa nguyên dòng log đã redact, đủ mọi key (kể cả `timestamp`, `service`...).

**Nguồn tài liệu**: bảng tham số của output http lấy từ `fluent-bit-docs/pipeline/outputs/http.md` (nhánh master, đã đọc); chú ý nhánh master mô tả cả tính năng v5.2 (tín hiệu throttle 429/503 `Retry-After`) mà **4.2.0 chưa có** (chưa kiểm, theo docs nó nói "v5.2 or later"): trên 4.2.0 mọi lỗi HTTP là retry thường. Retry: `administration/scheduling-and-retries.md`: `Retry_Limit` mặc định **1**, `no_limits` hoặc `False` = vô hạn, `scheduler.base` 5, `scheduler.cap` 2000 (giây); mỗi lần chờ là ngẫu nhiên giữa base và min(cap, base*2^n). Hết số lần retry thì **chunk bị bỏ** (trừ khi bật Dead Letter Queue `storage.keep.rejected on`).

**Map các key hiện có sang cột** (hiện `fluent-bit.conf:[OUTPUT]` dùng `Labels service=$service,environment=$environment,level=$level` và `remove_keys timestamp,service,environment,level`):
| Loki hiện tại | ClickHouse |
|---|---|
| label `service`, `environment`, `level` | cột `service`, `environment`, `level` `LowCardinality(String)`, `MATERIALIZED JSONExtractString(body,'...')` (không phải fluent-bit gửi) |
| `remove_keys timestamp,...` (Loki giữ ts của fluent-bit = lúc ĐỌC) | bỏ `remove_keys`: `body` giữ nguyên dòng JSON, kể cả `timestamp`; cột `ts` lấy từ `body.timestamp` (lúc PHÁT), `ingested_at` = giờ server ClickHouse khi nhận |
| `line_format json` | `body String` (JSON thô) |
| `json_date_key` | `false` (không gửi ts của fluent-bit nữa; thời gian sự kiện nằm trong body). Nếu muốn giữ ts của fluent-bit thì `json_date_key _read_ts` + `json_date_format iso8601`; không cần vì có `ingested_at` |

**Hành vi khi ClickHouse chết (đã thử thật 30 giây, 100 dòng/giây, 6.800 dòng)**: `docker stop qa-ch-server` ở t=17 s, `docker start` ở t=45 s. fluent-bit KHÔNG treo: log `[warn] getaddrinfo(host='clickhouse') Timeout while contacting DNS servers` (trên Kiri, tên dịch vụ biến mất khi container dừng; Docker thật sẽ là connection refused/NXDOMAIN, chưa đo), `no upstream connections available`, `failed to flush chunk ..., retry in 6..20 seconds`; 94 dòng warn/error trong 70 giây. Sau khi bật lại: `flush chunk ... succeeded at retry 1/2`, **kết quả `count = 6800, uniqExact(seq) = 6800`: không mất dòng, không trùng**, trong ~30 giây sau lúc bật lại (lần poll đầu của tôi ở t+3 giây đã thấy đủ). RAM fluent-bit lúc đó 7,6 MiB (không phình). Chunk nằm trên đĩa nhờ `storage.type filesystem` hiện có (`fluent-bit.conf:[INPUT]`).

**Chưa kiểm** (nói rõ): (a) outage dài hơn 30 giây, (b) chạm `storage.total_limit_size` (theo docs thì bỏ chunk cũ nhất), (c) retry hết hạn thì mất bao nhiêu dòng, (d) HTTP 4xx do dữ liệu hỏng (chunk bị retry rồi bỏ; vì cột ghi chỉ là `body String` nên hầu như không có lỗi kiểu dữ liệu), (e) Kiri `container.log` + parser `kiri_raw` (tôi dùng file định dạng Docker JSON do script tạo từ `docker logs`; parser `kiri_raw` không được chạy trong thử nghiệm này), (f) Docker thật.
**Khuyến nghị theo docs + số đo** (chưa chạy với giá trị này): giữ `Flush 1`; **đặt `storage.total_limit_size` cho output** (hiện repo không đặt: `fluent-bit-buffer` có thể phình khi ClickHouse chết lâu; dòng `fluent-bit.conf:[OUTPUT]` hiện không có); thêm `scheduler.cap 60` trong `[SERVICE]` (mặc định 2000 giây làm một chunk có thể chờ hàng chục phút giữa các lần thử, `Retry_Limit 10` hiện tại có thể kéo hàng giờ) và giữ `Retry_Limit 10`: chờ tối đa ~10 phút, sau đó chunk bị bỏ (user chấp nhận mất log). `Mem_Buf_Limit 5MB` + `storage.type filesystem` giữ nguyên: RAM bị chặn.

## 2. Thử nghiệm cô lập (lệnh và kết quả thật)

Môi trường: engine Kiri (`docker version`: Server 27.5.1 linux), mạng `qa-ch-net`, container `qa-ch-server`, `qa-ch-fb`, `qa-ch-gen`, `qa-ch-env`.
- **Image**: `clickhouse/clickhouse-server:26.8.51` (digest `sha256:476b94eb...c36c34`), `docker images` báo **281 MB** (Docker Hub báo ~280 MB nén); kéo về mất 22 giây. Cách chọn: Docker Hub `tags?name=26.8.`: 26.8.51 cập nhật lần cuối 2026-11-29 (18 ngày; >= 2 tuần), dòng 26.8 mới nhất là 26.8.67 (2026-12-16); tag 26.11/26.10/26.9 đều mới hơn; theo lịch phát hành của ClickHouse (tháng 3 và tháng 8 là LTS) 26.8 là LTS, **việc này suy từ quy ước, chưa kiểm trên trang release**. Lưu ý: Docker Hub dựng lại tag mỗi ngày (số patch tăng hằng ngày), nên khi viết compose phải ghim tag cụ thể (kể cả digest nếu muốn tái lập). Image vẫn còn trên máy (không xoá, xem cuối báo cáo).
- `fluent/fluent-bit:4.2.0` có sẵn (47,4 MB, trùng image của stack).
- Người dùng: `log_writer` (profile readonly=0, `GRANT INSERT ON logs.app_logs`), `log_reader` (profile `readonly=1`, `max_execution_time=5`, `max_result_rows=2000`, `result_overflow_mode=throw`, `max_memory_usage=500000000`, `max_rows_to_read=200000000`, `GRANT SELECT ON logs.app_logs`), tạo bằng `users.d/*.xml` với `<grants><query>GRANT ...</query></grants>`.
- **Lỗi gặp khi dựng và bài học**: đặt `<background_pool_size>4</background_pool_size>` làm server không khởi động (`BAD_ARGUMENTS ... number_of_free_entries_in_pool_to_execute_mutation (20) is greater than background_pool_size*ratio (8)`), nên **đừng giảm `background_pool_size`**; giảm RAM bằng cách khác (xem mục 6).

### 2.1 Nạp file mẫu thật
`docker logs --tail 600` của control-plane (600), temporal-worker (352), playwright-worker (600), claude-bridge (84) = 1.626 dòng; `mk_docker_log.py` bọc thành dòng Docker-JSON; fluent-bit (config thử, parser `docker`, `first_party_json`, `redact.lua` bản repo) đọc `/in/sample.log`.
| Chỉ số | Kết quả |
|---|---|
| dòng vào fluent-bit | 1.626 |
| dòng đủ điều kiện (service/environment/level là string, tính bằng Python độc lập) | 1.302 |
| dòng trong bảng (`SELECT count()`) | **1.302** (khớp; 324 dòng non-JSON/không first-party bị `redact.lua` bỏ như hiện hành) |
| `ts` min | 2026-12-13 14:56:05.909 (thời điểm phát, từ `body.timestamp`), `ingested_at` 2026-12-17 12:01:57.558: `ts` đúng là lúc PHÁT, không phải lúc đọc |
| dung lượng sau ghi (4 part nhỏ) | nén 95.429 B, trên đĩa 122.563 B, thô 722.177 B => **~73 B/dòng nén** |
| số dòng có id | `session_id` 627, `job_id` 79, `operation_id` 332, `run_id` 28, `correlation_id` 562 |

### 2.2 Độ trễ
`outage_test.py` phát 100 dòng/giây, 20 giây (`base`): 2.000 dòng vào, 2.000 dòng ra, 2.000 seq phân biệt. `dateDiff(ts, ingested_at)` (ts do host phát, ingested_at do server ClickHouse; chênh đồng hồ host-VM ~0,2 giây): **trung bình 647 ms, trung vị 590 ms, p99 1.653 ms, max 1.654 ms**. INSERT là đồng bộ nên dòng thấy được ngay khi HTTP 200 trả về; tôi không đo riêng độ trễ SELECT sau INSERT. Hiện Loki đo được 0,6-3,0 giây (be-developer.md mục 7.3): tương đương.

### 2.3 Dung lượng, truy vấn khi bảng lớn
Sinh thêm 1.000.000 dòng giả bằng `INSERT ... SELECT ... FROM numbers(1000000)` (10 giây; id là UUID ngẫu nhiên nên nén kém, là trường hợp xấu cho id), rồi `OPTIMIZE ... FINAL`:
| | |
|---|---|
| bảng 1,0 triệu dòng | 175,3 MiB nén (`body` 70,4; `correlation_id` 34,2; `operation_id` 33,9; `session_id` 30,7; `ts` 4,4), 178,8 MiB trên đĩa, 639 MiB thô |
| index bloom (`system.data_skipping_indices`) | session 626 KiB, operation 1,09 MiB, correlation 1,15 MiB |
| ước cho 30 ngày thật (Loki: 106.600 dòng) | ~8 MB nén cho `body` + vài MB cho id/ts = **~10-20 MB** |
Truy vấn (user `log_reader` qua HTTP `param_`, đo bằng `X-ClickHouse-Summary`):
| Truy vấn | Đọc | Thời gian |
|---|---|---|
| `session_id = {sid}` + `event != 'api.request.completed'`, KHÔNG có điều kiện ts (1,09 triệu dòng, id rải đều 29 ngày = xấu nhất) | 1.447.281 dòng | 121 ms (lần đầu), `--time` client: 35-65 ms |
| thêm `ts BETWEEN a AND b` (cửa sổ 2 giờ) | 34.773 dòng | **7,3 ms** |
| phiên thật từ file mẫu (10 dòng) | | 5-14 ms |
=> điều kiện `ts` làm PK/phân vùng cắt 40 lần số dòng đọc; bloom filter của id KHÔNG cắt được ở dữ liệu giả (id rải khắp, mỗi granule 8192 dòng có hầu hết các id) nhưng ở dữ liệu thật id gom theo thời gian nên sẽ cắt tốt (chưa đo, dữ liệu thật quá nhỏ để đo).

### 2.4 Truy vấn tham số hoá bằng HTTP (không ghép chuỗi)
`GET http://clickhouse:8123/?param_sid=<uuid>&param_a=<ts>&param_b=<ts>&query=SELECT ... WHERE session_id = {sid:String} AND ts BETWEEN {a:DateTime64(3)} AND {b:DateTime64(3)} ...` header `X-ClickHouse-User` / `X-ClickHouse-Key`; trả đúng dòng; với `default_format=JSONEachRow` trả `{"ts":"2026-11-21 22:18:51.123","service":...}`. **Thử tiêm**: `param_sid = x' OR 1=1 --` => `count() = 0` (không lỗi, không khớp: giá trị tham số là dữ liệu, không phải SQL).

### 2.5 Giới hạn user đọc-chỉ (kết quả thật, mã lỗi ClickHouse trong header `X-ClickHouse-Exception-Code`)
| Thử | HTTP | Code |
|---|---|---|
| đổi setting qua URL (`max_result_rows=...`) với `readonly=1` | 500 | 164 READONLY |
| `SELECT ... LIMIT 5000` (> `max_result_rows` 2000) | 500 | 396 TOO_MANY_ROWS_OR_BYTES (result) |
| truy vấn đọc quá nhiều dòng (`max_rows_to_read`) | 500 | 158 TOO_MANY_ROWS |
| `sleepEachRow(1) FROM numbers(20)` (max_execution_time 5) | 500 sau 0,45 s | 160 TOO_SLOW (ước lượng thời gian vượt giới hạn, cắt sớm) |
| `groupArray(repeat('x',1e6)) FROM numbers(2000)` (max_memory_usage 500 MB) | 500 | 241 MEMORY_LIMIT_EXCEEDED |
| INSERT / `SELECT * FROM system.users` / `DROP TABLE` bằng reader | 403 | 497 ACCESS_DENIED |
| nhiều câu lệnh `SELECT 1; SELECT 2` | 400 | 62 SYNTAX_ERROR (HTTP chỉ nhận một câu) |
| writer `SELECT` / `DROP TABLE` | 403 | 497 |
| sai mật khẩu | 403 | 516 AUTHENTICATION_FAILED |
Ghi chú: nên đặt `max_execution_time` của reader thấp hơn timeout httpx (đề xuất server 4 giây, client read 5 giây) để lỗi do server trả về trước; lỗi sau khi đã bắt đầu stream kết quả có thể là HTTP 200 kèm text lỗi trong thân (theo docs ClickHouse, chưa tái hiện; kết quả <= 2000 dòng nhỏ nên mọi lỗi tôi gặp đều 500 trước khi trả dữ liệu).

### 2.6 Thay đổi schema (rủi ro mục 8)
`ALTER TABLE logs.app_logs ADD COLUMN trace_id String MATERIALIZED JSONExtractString(body,'trace_id')` trên bảng 1 triệu dòng: **0,2 giây**, và dòng CŨ lập tức có giá trị (đếm được 477 dòng `trace_id != ''`: cột tính từ `body` khi đọc, không viết lại dữ liệu cũ). Sau đó DROP COLUMN lại. => thêm trường log mới = thêm cột server-side, không rebuild fluent-bit.

### 2.7 Khử trùng lặp khi retry (bảng thử riêng, không phải bảng chính)
Bảng `MergeTree` với `SETTINGS non_replicated_deduplication_window=1000`: chèn cùng một payload hai lần => `count = 2` (khử trùng); bảng không có setting => `count = 4`. fluent-bit gửi lại đúng cùng chunk khi retry nên setting này loại trùng khi request đã được ghi nhưng phản hồi bị mất. **Chưa áp vào bảng chính và chưa thử với fluent-bit thật** (trong thử nghiệm outage 30 giây tôi không thấy trùng vì ClickHouse từ chối kết nối chứ không nhận-rồi-timeout).

## 3. Thiết kế bảng (đã chạy)

### 3.1 DDL đã dùng (`ch/init.sql`, chạy qua `/docker-entrypoint-initdb.d`, khởi tạo thành công)
```sql
CREATE DATABASE IF NOT EXISTS logs;
CREATE TABLE IF NOT EXISTS logs.app_logs
(
    body           String CODEC(ZSTD(3)),                       -- JSON thô sau redact.lua; fluent-bit chỉ ghi cột này
    ingested_at    DateTime64(3, 'UTC') DEFAULT now64(3),
    ts             DateTime64(3, 'UTC') MATERIALIZED coalesce(parseDateTime64BestEffortOrNull(JSONExtractString(body,'timestamp'),3,'UTC'), ingested_at),
    service        LowCardinality(String) MATERIALIZED JSONExtractString(body,'service'),
    environment    LowCardinality(String) MATERIALIZED JSONExtractString(body,'environment'),
    level          LowCardinality(String) MATERIALIZED JSONExtractString(body,'level'),
    event          LowCardinality(String) MATERIALIZED JSONExtractString(body,'event'),
    message        String MATERIALIZED JSONExtractString(body,'message'),
    session_id     String MATERIALIZED JSONExtractString(body,'session_id'),
    run_id         String MATERIALIZED JSONExtractString(body,'run_id'),
    operation_id   String MATERIALIZED JSONExtractString(body,'operation_id'),
    job_id         String MATERIALIZED JSONExtractString(body,'job_id'),
    correlation_id String MATERIALIZED JSONExtractString(body,'correlation_id'),
    INDEX idx_session session_id TYPE bloom_filter(0.01) GRANULARITY 1,   -- + idx_run, idx_operation, idx_job, idx_correlation
)
ENGINE = MergeTree
PARTITION BY toDate(ts)
ORDER BY (toStartOfHour(ts), service, ts)
TTL toDateTime(ts) + INTERVAL 30 DAY DELETE
SETTINGS ttl_only_drop_parts = 1, index_granularity = 8192;
```
Đề xuất thêm khi vào sản phẩm (chưa thử trên bảng chính): `non_replicated_deduplication_window = 1000` (mục 2.7).

### 3.2 Trích id: MATERIALIZED hay Lua
| | MATERIALIZED trong ClickHouse (đã thử) | Lua trong fluent-bit |
|---|---|---|
| thêm trường log mới | `ALTER ... ADD COLUMN ... MATERIALIZED` 0,2 s, áp cả dòng cũ (đã đo) | sửa `redact.lua` hoặc thêm script, rebuild image fluent-bit, restart |
| fluent-bit | chỉ thêm 1 filter `nest`; không thêm mã | thêm mã Lua chạy mỗi dòng trong collector; `Lua` lỗi = mất dòng (như `redact.lua` đang `return -1`) |
| lệch cấu trúc | id không có trong dòng => chuỗi rỗng, không lỗi | cần xử lý nil/kiểu; schema JSONEachRow phải liệt kê cột đúng |
| chi phí CPU | tính khi INSERT, ở 100 dòng/giây: server 7-9% CPU của một lõi | tính trong fluent-bit (đang 0,03% CPU) |
| raw body | giữ nguyên | giữ được nếu Lua không xoá |
=> **MATERIALIZED**. Không cần Lua mới. Kiểu `JSON` native của ClickHouse không được thử (tồn tại, nhưng `String` + `JSONExtract*` đủ và ít phụ thuộc phiên bản).

### 3.3 Dòng nào trích được session_id (từ be-developer.md mục 2)
| Dòng (service / event) | Id trong JSON | `session_id` trích được? | Cách tab thấy dòng này |
|---|---|---|---|
| playwright `vision.request_completed/_rejected`, `vision.operation.failed/result_read`, `vision.dom.*` | `session_id`, `operation_id` | **có**, từ trường | `session_id = {sid}` |
| temporal-worker / control-plane `vision.session.started/finished` | `session_id` | có | `session_id = {sid}` |
| `vision.worker.rejected/transport_failed` | `session_id`, `operation_id` | có | như trên |
| `vision.codex.stale_response` | `session_id` | có | như trên |
| `codex.handoff.failed` | `job_id`, `session_id`, `tenant_id`, `bridge_id` | có | như trên (allowlist bỏ `tenant_id`, `bridge_id`) |
| control-plane `api.request.completed` | CHỈ `path` chứa session/run id; `correlation_id` của request | **không có trường**; trích được từ `path` bằng `extract(JSONExtractString(body,'path'),'/explorations/([0-9a-f-]{36})')` nhưng nên LOẠI luôn (vòng phản hồi poll) | loại bằng `event != 'api.request.completed'` |
| control-plane `vision.operation.failure_stage` | CHỈ `operation_id` | **không** | `operation_id IN {ops}` |
| bridge `claude.process.proposal/rejected/invalid_response`, `codex.process.*` | CHỈ `job_id` | **không** | `job_id IN {jobs}` |
| `runner.*` (run) | `run_id`, `correlation_id` | không (là run) | ngoài phạm vi phiên; nếu làm run: `run_id = {rid}` |
| `workflow.outbox.published` và dòng tự do | không | không | không hiện (không thuộc phiên nào) |

**Đề xuất truy vấn**: `WHERE ts BETWEEN {a} AND {b} AND event != 'api.request.completed' AND (session_id = {sid:String} OR operation_id IN {ops:Array(String)} OR job_id IN {jobs:Array(String)}) ORDER BY ts LIMIT {n}`; `ops` lấy từ `visual_operations` (`models.py:360`), `jobs` từ `codex_bridge_jobs` (`models.py:198`, tối đa 20 job/phiên theo `ck_codex_job_sequence`) theo `session_id` của phiên đã được kiểm quyền. Tham số mảng là `param_ops=['a','b']`; **chưa thử Array param qua HTTP** (cú pháp theo docs ClickHouse). Số operation tối đa một phiên chưa tra (be-developer.md ước 160); mảng vài trăm UUID vẫn nằm trong giới hạn URL của HTTP GET? Nên dùng POST với query trong body và `param_*` trong query string/form (chưa thử): ghi vào phase để QA.

**Hệ quả với cô lập tenant**: dòng log KHÔNG có tenant. Kiểm quyền Postgres (`VisionReplay._session`, be-developer.md mục 1) rồi truy vấn theo **id đã xác thực** là đủ vì: (1) mọi id (session, operation, job) do server sinh, UUID v4, duy nhất toàn cục, nên dòng mang id đó thuộc đúng phiên đó; (2) ClickHouse so bằng **bằng nhau trên cột trích từ khoá JSON cấp 1** chứ không phải khớp chuỗi con như Loki `|= "<uuid>"`, nên một giá trị chứa id nằm trong trường khác (vd. `message`, `path`) không tạo khớp giả; (3) không dùng `correlation_id` làm khoá: client có thể tự đặt `X-Correlation-Id` (be-developer.md mục 2), nên người dùng khác có thể làm cho dòng của họ mang một correlation_id tuỳ ý; (4) id không bao giờ do client gửi: lấy từ Postgres, đưa vào `param_`. Rủi ro còn lại: dòng `api.request.completed` của request tenant khác có id trong `path` (loại bằng điều kiện event, mục be-developer 1) và hai dòng ngoại lệ ghi `tenant_id` của chính tenant (allowlist bỏ). Dòng của hai phiên song song chia sẻ bridge không bị lẫn vì lọc theo job_id của phiên.

## 4. Phía control-plane: httpx hay clickhouse-connect

| | httpx qua HTTP 8123 | `clickhouse-connect` |
|---|---|---|
| dependency | **đã có** (`pyproject.toml:13` `httpx>=0.28,<1.0`) | mới (urllib3, certifi, pytz, zstandard, lz4... theo trí nhớ, chưa kiểm); cần thêm vào `uv.lock` + image |
| tham số | `param_xxx` + `{name:Type}` (đã chạy, mục 2.4) | `parameters={...}` dùng cùng cơ chế server-side hoặc định dạng client-side (dễ lẫn) |
| async | `httpx.AsyncClient` đúng mẫu `HttpVisualWorker` | có `get_async_client` nhưng là lớp bọc executor (theo docs, chưa kiểm) |
| test | `httpx.MockTransport` như `tests/test_vision_operation_transport.py` | phải mock client |
| lỗi | tự map mã (mục dưới) | exception riêng |
**Ladder: chọn httpx** (tái dùng dependency và mẫu đã có; không cần thư viện cho một `SELECT` có tham số).

**Mẫu repo**: port `LogReader` trong `domain/ports.py` (theo `VisualWorkerTransport`, `ports.py:248` theo be-developer.md), adapter `infrastructure/observability/clickhouse.py` (nhận `httpx.AsyncClient`, base_url, user, password; theo `HttpVisualWorker`, `vision_worker.py:60-`), lắp ở `api/v1/dependencies/vision.py` (theo `vision_screen_stream`, `:79-100`: đóng transaction Postgres trước khi gọi kho log). **Cấu hình**: `config.py` là nơi duy nhất đọc env (`config.py:168` `playwright_worker_url`, `:139-141` `rustfs_endpoint/access_key/secret_key` mặc định dev). Thêm `clickhouse_url: str | None = None`, `clickhouse_reader_user: str = "log_reader"`, `clickhouse_reader_password: str | None = None`, `clickhouse_timeout_seconds: float = Field(5, gt=0, le=30)`, `log_max_lines`, `log_retention_days`; compose đặt cho control-plane `CLICKHOUSE_URL: http://clickhouse:8123` và mật khẩu từ `.env` (mẫu `GRAFANA_ADMIN_PASSWORD` ở `.env.example:145-148`; secret thật không vào repo, `.env.example` chỉ có mặc định dev rõ ràng). Gửi xác thực bằng header `X-ClickHouse-User`/`X-ClickHouse-Key` (đã chạy) hoặc basic auth (fluent-bit đã chạy).

**Khác biệt so với Loki khi lỗi** (số đo thật mục 2.5): ClickHouse không có hàng đợi 429 như Loki; lỗi truy vấn là HTTP 500 + header `X-ClickHouse-Exception-Code` (158/160/241/396 = vượt giới hạn; 164 readonly), 403 + 497/516 (quyền/mật khẩu), 400 + 62 (cú pháp). **Không có `Retry-After`** (không gặp trong thử nghiệm). Đề xuất map: lỗi kết nối/timeout httpx hoặc HTTP 5xx không phải mã giới hạn => 503 `log_store_unavailable` + `Retry-After: 5` (như be-developer.md mục 3); mã 158/159/160/241/396 => 503 `log_query_too_heavy` (bug cửa sổ/limit, ghi `log_event`); 403 => 503 `log_store_misconfigured` (không lộ mã); `clickhouse_url` chưa cấu hình => 503 `log_store_unconfigured`.

**Giới hạn đề xuất (cập nhật)**: số đo mục 2.3 cho thấy truy vấn có `ts` BETWEEN rẻ (7 ms; không có `ts` 121 ms ở 1 triệu dòng). Vì vậy **không còn cần trần cửa sổ 6 giờ để bảo vệ kho** (Loki cần vì `split_queries_by_interval=1h`, `max_concurrent 4`); vẫn cần **điều kiện `ts` lấy từ DB** (`start = created_at - 30 s`, `end = now` hoặc `updated_at + 120 s`) vì (a) tận dụng phân vùng/PK, (b) không để `since` của client nới cửa sổ, (c) khớp retention. Đề xuất: bỏ trần 6 giờ, chặn bằng `end - start <= 24 h` chỉ như chốt an toàn dữ liệu bất thường (phiên tối đa 3.600 s theo `vision_max_session_seconds`); `LOG_MAX_LINES` 2.000 giữ (kích thước phản hồi, và khớp `max_result_rows=2000` của reader, `LIMIT 2001` để đặt `truncated`); timeout server 4 s / client 5 s; bỏ semaphore 4 slot (ClickHouse không có hàng đợi querier 4 slot); `LOG_RETENTION_DAYS` 30 khớp `TTL`.

## 5. Dấu vết Loki cần gỡ/đổi (grep thật, bỏ qua `plan/`, `benchmark/`, `.pytest-artifacts/` là artefact lịch sử)

Đã grep `loki|3100` (không phân biệt hoa thường) trong toàn repo trừ `node_modules`, `.git`, `.venv`, `plan`, `benchmark`, `__pycache__`, lock file: **không có kết quả** trong `apps/` (Python), `workers/` (chỉ tên test), `scripts/`, `.github/`, `docs/graphs/`, `.env.example`, 3 file compose phụ (`docker-compose.codex.yml`, `.agent-loop.yml`, `.dev.yml`, `.spool-volume.yml`).
| file:dòng | Nội dung | Việc |
|---|---|---|
| `docker-compose.yml:289-301` | service `loki` (build `./observability/loki`, image `auto-at-loki:local`, volume `loki-data`, healthcheck `http://localhost:3100/ready`) | xoá (phase cuối); thay bằng service `clickhouse` (mục 6) ở phase đầu |
| `docker-compose.yml:303-319` | `fluent-bit`: `depends_on: loki: service_healthy` (`:308-310`) | đổi sang `clickhouse: service_healthy`; thêm env `CLICKHOUSE_WRITER_PASSWORD` |
| `docker-compose.yml:320-335` | `grafana` `depends_on: loki` (`:330-332`) | xoá cả khối grafana (đã trong khảo sát BE mục 6) |
| `docker-compose.yml:343` | volume `loki-data:` | xoá; thêm `clickhouse-data:` |
| `observability/fluent-bit/fluent-bit.conf:37-44` | `[OUTPUT] Name loki Host loki Port 3100 Labels ... remove_keys ... line_format json Retry_Limit 10` | thay bằng `nest` filter + output `http` (mục 1) |
| `observability/fluent-bit/redact.lua:4` | comment "Only first-party JSON envelopes proceed to Loki." | sửa chữ thành ClickHouse; **test đang assert chuỗi này** (`tests/test_observability_compose.py:43`) nên đổi cả hai cùng lúc |
| `observability/fluent-bit/redact.lua:5-7` | logic bỏ dòng thiếu `service/environment/level` | GIỮ (cùng ý nghĩa: chỉ dòng first-party vào kho) |
| `observability/loki/Dockerfile:1,3`, `loki-config.yaml` (cả file) | image `grafana/loki:3.5.3` | xoá thư mục (phase cuối); LƯU Ý khảo sát BE ghi "GIỮ" Dockerfile vì nghĩ là Grafana UI; với quyết định mới Loki bị bỏ nên xoá |
| `observability/grafana/provisioning/datasources/loki.yaml:3-6` | datasource Loki | xoá cùng thư mục grafana |
| `tests/test_observability_compose.py:27-61` | `..._out_of_loki_labels`: assert `Labels service=...` (`:32`), `Labels` tách correlation_id (`:36`), chuỗi redact.lua (`:43`), `dashboard[...]` (`:44-56`), `"loki:" in compose` (`:57`), `build: ./observability/loki` (`:58`), grafana (`:59,:60-61`) | viết lại: assert output `http` tới `clickhouse`, `json_date_key false`, `Read_from_Head On`, `Refresh_Interval 5`, `DB /buffers/tail.db`, `storage.total_limit_size`; bỏ mọi assert loki/grafana; thêm "compose không còn service loki/grafana" |
| `tests/test_observability_compose.py:104` | comment "never reaches Loki" | sửa chữ |
| `tests/test_observability_compose.py:131-137` | `test_infrastructure_services_do_not_log_at_info`: đọc `observability/loki/loki-config.yaml`, assert `log_level == warn`, `retention_period == "720h"` | bỏ phần loki; thay bằng assert TTL 30 ngày trong `observability/clickhouse/init.sql` và (nếu đặt) ClickHouse logger level `warning` trong `config.xml`; giữ assert `temporal LOG_LEVEL warn` |
| `tests/test_observability_compose.py` (test logging ~`:120-130`) | mọi service dựng mới phải có `logging: *default-logging` json-file 10m x 3 | service `clickhouse` phải có `logging: *default-logging` hoặc test này gãy |
| `workers/playwright/src/vision-observability.spec.ts:12` | tên test "carry Loki envelope" | đổi tên (chỉ chữ; không đổi hành vi); phụ thuộc `Loki envelope` ở nhiều log artefact trong `.pytest-artifacts/` (không sửa) |
| `README.md:307` | "Project logs also go to Loki (Grafana, GRAFANA_PORT, dashboard "run investigation")" | sửa: log vào ClickHouse, xem ở tab Log |
| `README.md:313-314` | hướng dẫn `docker exec loki wget .../loki/api/v1/query_range` | thay bằng lệnh `docker compose exec clickhouse clickhouse-client -q "SELECT ... WHERE correlation_id = ..."` (xem được cả khi không có tab) |
| `docs/operations.md:3,5,7,27` | "forwards to Loki", Grafana, "durable Loki topology", "Grafana/Loki must retain only safe..." | viết lại sang ClickHouse + tab Log; `:27` "Grafana/Loki" -> "kho log" |
| `docs/vision-agent-operations.md:305,317,446,723` | "IDs remain JSON fields, not Loki labels", "search Loki with:", "in Loki (event=...)", "query Loki:" (cộng 5 dòng Grafana đã có ở khảo sát BE) | viết lại ví dụ truy vấn sang SQL ClickHouse / tab Log |
| `docs/codex-local-bridge.md:223` | "query Loki by the exploration session ID" | sửa sang tab Log / SQL |
| `docs/adr/051-log-design.md:16,40,47,51,178` | mô tả ống dẫn tới Loki; `:178` "No change of Loki or Grafana" | KHÔNG sửa lịch sử; ADR mới (052) supersede ADR-051 phần đích Loki/Grafana; thêm 1 dòng "Superseded in part by ADR-052" ở đầu ADR-051 |
| `docs/adr/016:62`, `017:49` | nhắc Loki như bằng chứng lịch sử | giữ |
| `.env.example:145-148` | khối Grafana | xoá (phase cuối); thêm khối `CLICKHOUSE_*_PASSWORD` ở phase đầu |
| `.env.example:150-159` | `CONTAINER_LOG_*` | giữ (không liên quan đích) |
| `docs/graphs/*.md` | không nhắc Loki | không sửa; lập graph mới `observability-logs` (xem GRAPH_UPDATE) |
| `plan/20261213-1039-log-redesign/phase-03-log-pipeline.md:3,13,25,37,43,56,67,73,76,79-83,89`; `plan/.../plan.md` (8 chỗ); `phase-04-activity-audit.md` (2) | tiêu đề "Ống thu log tới Loki", `loki-config.yaml` thêm `log_level: warn`, bước 6, kiểm `loki-config.yaml`, truy vấn `count_over_time(...)`, "Loki không còn ghi dòng mức info", QA qua `wget` trong container loki, rủi ro `Read_from_Head` | KHÔNG sửa plan cũ; plan mới ghi đè: các tiêu chí Loki không còn áp dụng; rủi ro `Read_from_Head` + xoá `fluent-bit-buffer` giữ nguyên nhưng hệ quả đổi (mục 8) |

## 6. Chi phí vận hành (đo trên máy này, Kiri, 7,4 GiB RAM cho VM)

| | |
|---|---|
| image | `clickhouse/clickhouse-server:26.8.51` **281 MB** (so với `auto-at-loki:local` 39,2 MB và grafana ~vài trăm MB; gỡ Grafana bù một phần) |
| RAM lúc rảnh (sau khởi động, config lowmem) | **115-139 MiB** (`docker stats`; 115,6 MiB container mới 15 giây sau khi healthy; 131,8 MiB sau restart) |
| RAM sau 1 triệu dòng + truy vấn nặng | 389 MiB đỉnh quan sát (cache); tự giảm về ~132 MiB sau restart |
| CPU lúc ghi 100 dòng/giây | server **7,8-9,1%** của một lõi (kể cả lúc rảnh ~9% vì tác vụ nền); fluent-bit **0,03-0,05% CPU, 7,6 MiB** |
| khởi động | healthy sau **5,3 s** lần đầu (gồm chạy `init.sql`), `/ping` OK sau **1,9 s** khi restart |
| healthcheck cho compose | `test: ["CMD","wget","-q","-O","/dev/null","http://localhost:8123/ping"]`, `interval 5s`, `retries 10`, `start_period 10s` (wget có sẵn trong image, `docker exec ... which wget` = `/usr/bin/wget`) |
| cấu hình giảm (`ch/lowmem.xml`, đã chạy) | `mark_cache_size 134217728`, `uncompressed_cache_size 0`, `max_server_memory_usage_to_ram_ratio 0.5`, gỡ (`remove="1"`) mọi bảng `system.*_log`: `query_log, query_thread_log, query_views_log, part_log, text_log, trace_log, metric_log, asynchronous_metric_log, session_log, opentelemetry_span_log, processors_profile_log, asynchronous_insert_log, error_log, backup_log, blob_storage_log, crash_log`. **Không đặt `background_pool_size`** (làm server chết, mục 2). Chưa đo ảnh hưởng riêng của từng cấu hình lên RAM |
| cổng | không publish. Trên host: `9000` đang bị RustFS chiếm (`docker-compose.yml` `${RUSTFS_API_PORT:-9000}:9000`; `netstat` thấy `127.0.0.1:9000 LISTENING`), `3001` Grafana; `8123`, `9009` rảnh; `3100` lúc đo không có tiến trình lắng nghe. ClickHouse lắng nghe 8123 (HTTP), 9000 (native, trùng RustFS NẾU publish), 9009 (interserver) **bên trong** mạng compose, control-plane và fluent-bit dùng `clickhouse:8123`; đề xuất KHÔNG có `ports:` (giống `loki`). Muốn xem tay: `docker compose exec clickhouse clickhouse-client` |
| volume | `clickhouse-data:/var/lib/clickhouse`. Image khai `VOLUME` thêm `/var/log/clickhouse-server` nên mỗi container tạo volume ẩn danh (tôi đã xoá volume ẩn danh của mình; compose nên đặt `clickhouse-logs:/var/log/clickhouse-server` hoặc `command` ghi log ra console để không rò volume ẩn danh). Nạp mật khẩu: `<password from_env="CLICKHOUSE_WRITER_PASSWORD"/>` trong `users.xml` **đã chạy** (`ch/users_env.xml`: reader/writer đăng nhập đúng, sai mật khẩu bị từ chối, writer INSERT được, `ts` trích đúng từ `timestamp`) nên secret chỉ ở `.env`/môi trường, không ở file cấu hình |
| `ulimit` | tôi đặt `--ulimit nofile=262144:262144`; không kiểm cái gì xảy ra nếu bỏ |
| log của chính ClickHouse | `logging: *default-logging` (json-file 10m x 3) bắt buộc theo test hiện có; đặt `<logger><level>warning</level>` (không thử) cho khớp ADR-051 "không ghi info" |

## 7. Dữ liệu cũ trong Loki (30 ngày, ~106.600 dòng)

**Đề xuất bỏ, không di trú.** Lý do: user chấp nhận mất log; nguyên nhân hỏng lấy từ DB; phiên mới sinh log mới. Dữ liệu Loki chủ yếu là dòng poll `api.request.completed` (control-plane 38.119 / 106.600, be-developer.md). Chi phí nếu vẫn muốn di trú (chỉ ước lượng, không làm): kéo qua `loki/api/v1/query_range` (giới hạn 5.000 dòng/lần, `max_query_length 721h`, chia theo giờ -> ~720 truy vấn nhỏ), dựng lại `body` từ nhãn + dòng (Loki đã tách `timestamp/service/environment/level` ra khỏi thân bằng `remove_keys`, nên phải ghép lại), `INSERT` vào ClickHouse; khoảng vài chục dòng script và <1 giờ chạy, nhưng ts của Loki là lúc đọc chứ không phải lúc phát (ADR-051), nên dữ liệu cũ có `ts` lệch. Giá trị thấp. Tắt Loki + xoá volume `auto-at-ui_loki-data` mất toàn bộ chỗ log đó (hành động phá huỷ: để phiên chính/user chạy, không phải tôi).

## 8. Rủi ro và cái chưa kiểm

1. **Schema đổi khi thêm trường log**: không phải rủi ro, vì `body` giữ JSON thô, thêm cột là `ALTER ... MATERIALIZED` 0,2 s và áp cả dòng cũ (đã đo). Rủi ro nhỏ: trường đổi kiểu/đổi tên (ví dụ `session_id` thành số) -> cột rỗng, không lỗi.
2. **fluent-bit gửi trùng khi retry**: không thấy trùng ở outage 30 s (6.800/6.800); trường hợp ClickHouse nhận rồi timeout có thể trùng. Giảm: `non_replicated_deduplication_window` (đã thử trên bảng riêng, mục 2.7). Chưa thử với fluent-bit thật.
3. **`ts`**: có `body.timestamp` (lúc phát) dùng thay lúc đọc, đã verify: `ts` 2026-12-13 trong khi `ingested_at` 2026-12-17. Hệ quả phụ thuận lợi: sau khi xoá volume buffer và `Read_from_Head On` đọc lại, dòng cũ vẫn có `ts` đúng (hết cảnh "dòng phiên cũ nằm ngoài cửa sổ"), nhưng **bị nhân đôi** (không có khử trùng nếu ngoài cửa sổ dedup 1.000 block) và TTL tính theo `ts` nên dòng quá 30 ngày bị TTL xoá ngay. Đọc có thể khử trùng bằng `LIMIT 1 BY body`/`cityHash64(body)` (chưa thử). Chưa thử tình huống `ts` = tương lai/rác: `parseDateTime64BestEffortOrNull` trả NULL -> `coalesce` về `ingested_at`.
4. **Kiri vs Docker**: thử nghiệm chỉ trên Kiri và với file log định dạng Docker JSON do tôi tạo; parser `kiri_raw` (binary frame) và đường `container.log` thật KHÔNG được chạy trong thử nghiệm này; Docker thật chưa đo. Hostname `clickhouse` giải được trong mạng `qa-ch-net` trên Kiri khi container chạy; khi container dừng, DNS timeout (mất tên) thay vì connection refused.
5. **Bảo mật**: user đọc `readonly=1` + `GRANT SELECT` chỉ trên `logs.app_logs` (đã thử: không INSERT/DROP/đọc `system.*`, không đổi setting); user ghi chỉ INSERT; mạng nội bộ compose, không publish cổng; mật khẩu qua `from_env`. Chưa thử TLS (không cần trong mạng compose local), chưa chặn mạng `networks: ::/0` trong `users.xml` bằng subnet compose (nên thu hẹp về mạng compose); chưa thử `access_management`.
6. **Truy cập chéo log của stack khác**: fluent-bit tail mọi container (`/var/lib/docker/containers/*/...`) kể cả makemoney, lore-admin; `redact.lua` bỏ dòng không phải first-party (giữ nguyên, đã thấy 324/1.626 dòng bị bỏ trong mẫu).
7. **`redact.lua` chỉ cấp 1** (be-developer.md mục 5): body thô lưu cả object lồng nhau; lớp redact ở nguồn (`logging.py:28-47`, `observability.ts:6-16`) vẫn là lớp chính; API vẫn lọc allowlist (không trả `body`).
8. **Thời gian chạy/thử**: chưa thử outage > 30 giây, đĩa đầy, `storage.total_limit_size` kích hoạt, `Retry_Limit` hết, nhiều người đọc đồng thời (mỗi truy vấn 7-120 ms, nên thấp rủi ro).
9. **Phụ thuộc phiên bản**: tag 26.8.51 là bản dựng lại hằng ngày; nên ghim digest nếu cần tái lập.

## 9. Đề xuất chia phase (phần ClickHouse)

| Phase | Mục tiêu | File | Ladder |
|---|---|---|---|
| **CH-1** ống ghi + bảng + compose | dòng mới vào `logs.app_logs`, không đụng Loki/Grafana (chạy song song được vì fluent-bit có thể có 2 output: giữ `loki` thêm `http`) | **Mới** `observability/clickhouse/Dockerfile` (`FROM clickhouse/clickhouse-server:26.8.51` + COPY, mẫu `observability/loki/Dockerfile`); **Mới** `observability/clickhouse/init.sql` (đã chạy, mục 3.1); **Mới** `observability/clickhouse/users.xml` (`from_env`, đã chạy), **Mới** `observability/clickhouse/config.xml` (lowmem, đã chạy). **Sửa** `observability/fluent-bit/fluent-bit.conf` (thêm `nest` + output `http`), `docker-compose.yml` (service `clickhouse` có `logging: *default-logging`, healthcheck, volume, không `ports`; `fluent-bit` thêm `depends_on`/env), `.env.example` (2 mật khẩu), `tests/test_observability_compose.py` (assert mới, mục 5) | init.sql/users.xml/config.xml: native của ClickHouse (không có công cụ migration trong repo; `docker-entrypoint-initdb.d` có sẵn trong image); Dockerfile: theo mẫu loki; KHÔNG Lua mới (MATERIALIZED đủ) |
| QA CH-1 | dòng mới vào bảng; độ trễ; mất log khi ClickHouse chết; kiểm `kiri_raw` thật | chạy trên stack thật khi phiên chính cho phép rebuild fluent-bit; đo: `count()`/`uniqExact` trước-sau, `ingested_at - ts`, `docker stop clickhouse` 30 s và 5 phút, `storage.total_limit_size` | số đo thật |
| **CH-2** reader + route | thay Loki trong khảo sát BE cũ | **Mới** `domain/log_lines.py`, `domain/ports.py` (+`LogReader`), `infrastructure/observability/clickhouse.py` (httpx, mẫu `HttpVisualWorker`), `application/session_logs.py`, `api/v1/routes/vision_logs.py`, repo: hàm liệt kê `operation_id`/`job_id` theo `session_id` (sửa `repositories.py`/`codex_bridge_repository.py`), tests (`httpx.MockTransport`: 200, 403, 500 mã 158/241, timeout, body hỏng; ma trận tenant; lọc `api.request.completed`; cửa sổ ts; `truncated`). **Sửa** `config.py`, `api/v1/router.py`, `api/v1/dependencies/vision.py`, `docker-compose.yml` (`CLICKHOUSE_*` cho control-plane), `.env.example` | httpx đã cài; không thêm dependency; mỗi file mới theo mẫu repo đã nêu ở be-developer.md mục 4 |
| QA CH-2 | phiên thật: tab thấy dòng, tenant khác 404, ClickHouse dừng -> 503; kiểm `Array` param, độ dài URL (POST) | | |
| FE + Gate | tab Log (fe-developer.md) và user thử | | |
| **CH-3** gỡ Loki + Grafana | dọn | **Xoá** `observability/loki/*`, `observability/grafana/*`, service `loki`, `grafana`, volume `loki-data`, `grafana-data`; **Sửa** `fluent-bit.conf` (bỏ output loki), `docker-compose.yml`, `.env.example`, `README.md`, `docs/operations.md`, `docs/vision-agent-operations.md`, `docs/codex-local-bridge.md`, `redact.lua` (comment), `workers/playwright/src/vision-observability.spec.ts` (tên test), `tests/test_observability_compose.py` (bỏ phần loki/grafana); **Mới** `docs/adr/052-...` + dòng supersede ở đầu ADR-051; graph `observability-logs`; lệnh vận hành do phiên chính/user chạy: `docker compose rm -sf loki grafana`, `docker volume rm auto-at-ui_loki-data auto-at-ui_grafana-data`, `docker image rm auto-at-loki:local auto-at-grafana:local` | chỉ xoá/sửa chữ |

## ASK_PM

```
ASK_PM
- question: Chấp nhận fluent-bit `scheduler.cap 60` + `Retry_Limit 10` (chunk bị bỏ sau ~10 phút ClickHouse chết) và `storage.total_limit_size` (đề xuất 256M) thay vì giữ vô hạn?
  context: user đã chấp nhận mất log; hiện repo không đặt `storage.total_limit_size` (fluent-bit.conf:[OUTPUT]), nên đĩa buffer có thể phình khi kho chết lâu
  blocked_on: giá trị cấu hình CH-1
- question: Có chạy Loki và ClickHouse song song một thời gian (fluent-bit hai output) hay cắt ngay?
  context: song song cho phép QA CH-1 mà không mất log Loki; tốn thêm RAM (~130 MiB)
  blocked_on: thứ tự CH-1 / CH-3
```

## GRAPH_UPDATE
- graph đã cập nhật: không cần — đây là khảo sát, không thêm/xoá file, không đổi import trong repo.
- file mới đã đưa vào graph: không có. Khi build: lập graph mới `observability-logs` (phủ `observability/fluent-bit`, `observability/clickhouse`, `apps/control-plane/infrastructure/observability/*`, route/use case logs) vì brief báo `observability/` và `docker-compose.yml` chưa thuộc graph nào; cập nhật `vision-exploration` và `vision-dashboard` (mục "Log và timeline (ADR-051)").
- hgraph check --changed: không chạy (khảo sát không sửa file; chỉ chạy `hgraph brief`).

## Dọn dẹp (đã làm, đã kiểm)

Đã tạo: container `qa-ch-server`, `qa-ch-fb`, `qa-ch-gen`, `qa-ch-env`; mạng `qa-ch-net` (tạo hai lần); volume `qa-ch-data`, `qa-ch-in`, `qa-ch-fbbuf` và 2 volume ẩn danh của image ClickHouse (`99ca289a...`, `be638aae...`, tạo ngày 2026-12-17). **Đã xoá hết**: `docker ps -a | grep qa-ch` = 0, `docker network ls | grep qa-ch` rỗng, `docker volume ls | grep qa-ch` rỗng, các volume ẩn danh dated 2026-12-17 rỗng; stack `auto-at-ui-*` vẫn 19 container đang chạy như lúc bắt đầu (không đụng). **Còn lại có chủ đích**: image `clickhouse/clickhouse-server:26.8.51` (281 MB) để CH-1 không phải kéo lại; muốn bỏ: `docker image rm clickhouse/clickhouse-server:26.8.51`. Có nhiều volume dangling cũ (từ 2026-11-25 trở đi, ví dụ `agent-at_clickhouse_data`) không phải của tôi, không đụng. File thử nghiệm nằm trong scratchpad (ngoài repo). Cây repo: chỉ thêm thư mục `plan/20261217-1839-log-tab/reports/survey/clickhouse.md` và `.log`.
