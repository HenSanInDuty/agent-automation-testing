# Test cases, log-tab phase 2 (QA round 1)

Stack: Kiri engine, compose project `auto-at-ui`, `clickhouse` 26.8.51.4, `fluent-bit` (parser `kiri_raw`, glob `*/container.log`), Loki alongside. Date 2026-12-17, 13:51-14:12 UTC.
Probes from another container ran inside `auto-at-ui-control-plane-1` (172.23.0.9, ClickHouse is 172.23.0.18). Passwords are the dev defaults of docker-compose.yml and are not repeated here.
Test rows tagged `service = 'qa-seq'` (batch column in `body`): emitted by throwaway `busybox:1.37` containers (all removed). `http` batch = rows inserted directly over HTTP by the writer user.

"Mong doi" = expected. Result: PASS / FAIL / NOTE (passes, with a finding listed in test-report.md).

## A. Two outputs at once, counts

| ID | Group | Steps | Expected | Actual | Result |
|---|---|---|---|---|---|
| A1 | Happy | fluent-bit with Loki + http outputs; container `qa-seq-b1` writes 300 numbered lines + 10 eligible special lines (+3 ineligible) | ClickHouse and Loki both receive every eligible line | CH 309 rows / 309 unique seq; Loki 309 (`count_over_time`) | PASS |
| A2 | Happy | Loki labels of those lines | `service`, `environment`, `level` right (not stripped by the second output) | streams `{service=qa-seq, environment=local, level=info/warning/error}`; per level 279/24/6 in both stores | PASS |
| A3 | Happy | real `control-plane`: 800 HTTP requests to `/api/v1/platform` | CH = Loki = container stdout | stdout 805 JSON lines, CH 805, Loki 805 (since 13:51); sets equal by (timestamp, correlation_id): 0 differing lines | PASS |
| A4 | Happy | count of rows per service | rows for real first-party services | control-plane 805, playwright-worker 3 (GET to unknown route), temporal-worker 1 (hourly line 14:11:06, arrived +171 ms); Loki equal for each | PASS (3 of 4 services) |
| A5 | Happy | codex-bridge (4th service) | rows | not triggered: it logs only when a Claude job runs (cost, side effects) | NOT TESTED |
| A6 | Independent count | seq lines, difference emitted vs CH vs Loki | 0 | b1 309/309/309 (eligible after kiri_raw, see A7); b2 41/41/41; sparse 8/8/8; stat1-3 250/250/250 each (CH = emitted; Loki total qa-seq 1478 = CH 1488 minus 10 direct `http` rows) | PASS |
| A7 | Boundary | line without `timestamp` key (qa seq -6) | dropped by `kiri_raw` by design (regex needs `{"timestamp":`), same in both stores | absent in CH and Loki | PASS |
| A8 | Boundary | ineligible lines in same stdout: no `environment`, plain text, `{"foo":"bar"}`, number `1e999` | dropped before outputs, rest of batch lands | all dropped in both; all other lines landed (b1 309, b2 41); `huge int` 123456789012345678901234567890 kept as `1.234567890123457e+29` | PASS |
| A9 | Boundary | burst of 250 lines at once (about 47 KiB) | all arrive promptly | first 170-174 lines arrive in 1-2 s; the last 76-80 lines arrive only after 66 s (live-4deddcbd), 115 s (stat3) or after the container was stopped/removed (stat1, stat2, live-bf2c4b23). `container.log` size stayed at 33126 B for 95 s while `docker logs` already had 251 lines: delay is upstream of fluent-bit; Loki shows the same lag | NOTE (no loss, late) |

## B. Redaction in the table

| ID | Steps | Expected | Actual | Result |
|---|---|---|---|---|
| B1 | message `call with Bearer abc123.def-456 end` | `Bearer [REDACTED]` | `call with Bearer [REDACTED] end` | PASS |
| B2 | key `Authorization: Bearer zzz999.yyy` | `[REDACTED]` | `"Authorization":"[REDACTED]"` | PASS |
| B3 | keys `token`, `api_key`, `password`, `cookie` | `[REDACTED]` | all four `[REDACTED]`; no `tok_live`, `hunter2`, `AKIA999`, `zzz999`, `abc123.def` anywhere in the table (count 0) | PASS |
| B4 | whole table `countIf(replaceAll(body,'Bearer [REDACTED]','') LIKE '%Bearer %')` for non-QA rows | 0 | 0 for real services; 1 total = qa row -7 (see B5) | PASS |
| B5 | nested object `{"headers":{"Authorization":"Bearer nestedtok.1"}}` | (not in plan; `redact.lua` only reads top-level keys) | stored un-redacted in CH and Loki | NOTE (existing gap, finding F-2) |

## C. Users and security (from another container unless said)

| ID | Steps | Expected | Actual | Result |
|---|---|---|---|---|
| C1 | `default` without auth: `GET clickhouse:8123/?query=SELECT 1` | denied | 401 code 194 (also with `X-ClickHouse-User: default`) | PASS |
| C2 | `log_reader` wrong password; `log_writer` wrong password; unknown user | denied | 403 code 516 each | PASS |
| C3 | `log_reader` INSERT / DROP TABLE / TRUNCATE / ALTER DELETE | denied | 403 code 497 each | PASS |
| C4 | `log_reader` `system.users`, `system.parts`, `system.processes`, `system.server_settings`, `system.grants` | denied | 403 code 497 each | PASS |
| C5 | `log_reader` public metadata: `system.settings`, `databases`, `tables`, `columns`, `one`, `functions` | (not specified) | readable but filtered by grants: `SHOW TABLES FROM logs` = `app_logs`, `SHOW DATABASES` = `logs`; `system.settings` has no password text (query for `%password%`/dev password: 0 rows) | NOTE |
| C6 | `log_reader` `url()`, `file('/etc/passwd')`, `numbers()` | denied/limited | url: 403 497 (needs READ ON URL); file: 500 code 291 (outside user_files); `numbers(3)`: allowed | PASS |
| C7 | `log_reader` changes `max_execution_time`, `max_result_rows`; `SET readonly=0;`; `SELECT 1; DROP TABLE` | refused | 500 code 164 READONLY (x2); multi-statement 400 code 62 | PASS |
| C8 | `log_writer` SELECT / DROP / `system.users` / INSERT other table / CREATE / ALTER | denied | 403 code 497 each | PASS |
| C9 | `param_sid` = `x' OR 1=1 --`, `'; DROP TABLE logs.app_logs; --`, `\' OR \'1\'=\'1` | no injection | `count() = 0` each, table intact; bad `DateTime64` param (`2026-01-01' OR 1=1`) -> 500 code 457; good param -> 200 | PASS |
| C10 | `default_format=JSONEachRow` as `readonly=1` | works | 200 `{"service":"auto-at-control-plane","c":5}` (no READONLY 164) | PASS |
| C11 | `SHOW CREATE TABLE logs.app_logs` | TTL 30 days | `TTL toDateTime(ts) + toIntervalDay(30)`, `PARTITION BY toDate(ts)`, `ORDER BY (toStartOfHour(ts), service, ts)`, `ttl_only_drop_parts = 1`; equivalent to INTERVAL 30 DAY (accepted by lead) | PASS |
| C12 | `max_result_rows` | error | `numbers(5000)`: 500 code 396; a larger streamed result: HTTP 200 then truncated body (client sees `IncompleteRead`) | NOTE (finding F-4) |
| C13 | `max_memory_usage` 500 MB | error | `groupArray(toString(number))` of 30M rows: 500 code 241, "maximum: 476.84 MiB" after 2.4 s | PASS |
| C14 | `max_execution_time` 4 s | error | first attempts hit `max_rows_to_read` (code 158) / `sleep` limit (code 160); a CPU-bound `sipHash128(toString(...))` over 190M rows: HTTP 408 code 159 `Timeout exceeded: elapsed 4002 ms, maximum: 4000 ms`, elapsed 4.0 s | PASS |
| C15 | no published port | none | `docker port` empty; host `curl localhost:8123/ping` -> 000 | PASS |
| C16 | writer allowed range | fluent-bit writes from the compose net | fluent-bit "HTTP status=200" on every flush; reader from control-plane 172.23.0.9 works | PASS |
| C17 | `default` inside the container (loopback) | still works for the operator | `clickhouse-client` without password works in `exec` | PASS |

## D. Direct INSERT edge cases (writer, `FORMAT JSONAsString`, same form as fluent-bit)

| ID | Steps | Expected | Actual | Result |
|---|---|---|---|---|
| D1 | 3 good rows, gzip | accepted | 200; 3 rows | PASS |
| D2 | `timestamp` = `"garbage"`, `""`, number 12345, key absent | `ts = ingested_at` | `ts = ingested_at` in all four (rows -104..-107) | PASS |
| D3 | valid timestamp | `ts = timestamp` | rows -101..-103 have ts 14:00:00.000 (ingested 13:56:28) | PASS |
| D4 | `timestamp` with `Z` suffix and with `+00:00` | parsed | playwright rows (`...Z`) and control-plane rows (`+00:00`) both parsed; `ts_fallback` = 0 on 805 rows | PASS |
| D5 | batch with a non-JSON line in the middle (`this is not json at all`) sent straight to ClickHouse | batch survives | 400 code 117: the whole batch is rejected, both neighbours not stored; same for `[1,2,3]` and a truncated object | NOTE (finding F-3) |
| D6 | non-JSON stdout line inside a real container (`plain text line`), through fluent-bit | batch survives | line dropped by the parser stage; 309/309 around it landed | PASS |
| D7 | invalid UTF-8 (U+FFFD), empty body, 1 MB message (gzip), Vietnamese `Đăng nhập thất bại — mật khẩu sai ✓`, `session_id` `phiên-đặc-biệt` | accepted, round trip exact | all 200; unicode and `session_id` extracted exactly; 10 000-char message through fluent-bit OK (seq -8) | PASS |
| D8 | JSON string escapes (`\"`, `\\`, `\n`, `\t`), timestamp one day in the future | stored | stored; future ts goes to partition 2026-12-18 | PASS |

## E. Parser and latency on real data

| ID | Steps | Expected | Actual | Result |
|---|---|---|---|---|
| E1 | real `kiri_raw` + Kiri `container.log` -> table | rows | every row above came through `container.log`; real control-plane, playwright-worker and temporal-worker lines included | PASS |
| E2 | latency `ingested_at - ts`, 805 real control-plane rows (load 11 req/s for 72 s) | median < 3 s, p95 < 10 s, rows with ts fallback excluded | n 805, fallback 0, p50 987 ms, p95 1719 ms, p99 ~1.9 s, max 108.6 s; after dropping the 4 startup rows: n 800, p50 987, p95 1704, p99 1893, max 22.4 s | PASS |
| E3 | tail of latency | note | 4 startup lines 23.6 s / 108.6 s; last 3 lines of the load burst 22.2-22.4 s; two playwright lines 12 s: all in the engine-flush pattern of A9 | NOTE |
| E4 | sparse trickle: 1 line every 15 s, 8 lines | about 1 s | lag 1 s each (first line 16 s, until the container was discovered) | PASS |
| E5 | compose regression: `tests/test_observability_compose.py` | 10 pass | `10 passed in 0.29s` | PASS |

## F. Measurements

| ID | Measure | Value |
|---|---|---|
| F1 | clickhouse idle (docker stats) | 198 MiB, CPU 7.5-8.8 % of one core (survey: 115-139 MiB, ~9 % idle); fluent-bit 14.6 MiB, 0.02 % |
| F2 | clickhouse while writing (about 11 lines/s) | 209-225 MiB, CPU 7.5-9.2 %; fluent-bit 15.5-15.9 MiB, 0.05-0.30 %; 213 MiB afterwards |
| F3 | table size (`system.parts`, active) | 2 parts, 104.47 KiB for 2296 rows = 46.6 B/row (one row is a 1 MB message of "y", compresses to ~4.5 KiB); each flush made a new part of about 12 rows before merging |
| F4 | fluent-bit | RestartCount 0, OOMKilled false, no `[warn]`/`[error]` line in the whole run; ClickHouse container log shows only startup warnings (10 `Listen [0.0.0.0]:... Address already in use`) and no `nofile` warning |

## G. Not done by this QA (the main session owns them)

ClickHouse stop 30 s and 12 min (count/uniqExact before-after, RestartCount, RAM, buffer dir, retry timing), buffer ceiling, any `docker stop|restart|rm|kill|compose up/down` on stack containers, early-healthcheck window, duplicates on timeout.
