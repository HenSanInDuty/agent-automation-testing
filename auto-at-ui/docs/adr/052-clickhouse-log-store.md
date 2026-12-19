# ADR 052: ClickHouse is the log store; Loki and Grafana go away

Status: accepted (2026-12-18, plan `plan/20261217-1839-log-tab`, phase 6; the user tried the log tab on the local stack
and agreed to remove Loki and Grafana). It supersedes the parts of ADR-051 that name Loki or Grafana as the place layer 1
is read (the four layers, their bounds and the stdout rules stay). Loki and Grafana are gone from compose, from
`observability/` and from fluent-bit.

## Context

ADR-051 made container stdout layer 1 and Loki plus Grafana its reader: an operator, with Grafana or `docker logs`.
Nobody who uses the product can see a log without that. The user asked on 2026-12-17 for "log vào clickhouse" and for a
Log tab in the dashboard, next to the timeline of a Vision session, instead of Grafana.

Findings of the survey (`reports/survey/clickhouse.md`) that the decision rests on:

- fluent-bit 4.2.0 has no ClickHouse output. Its `http` output can `INSERT` through ClickHouse's HTTP interface.
  In an isolated test (one output only) 1,302 of 1,302 eligible lines arrived, median delay 590 ms, and a 30 second
  ClickHouse outage lost and duplicated nothing (6,800 of 6,800).
- ClickHouse idles at 115 to 139 MiB with the configuration in `observability/clickhouse/config.xml`; the image is
  281 MB (Loki 39 MB, Grafana a few hundred MB).
- A thirty-day table of the real volume (about 107,000 lines in Loki) is an estimated 10 to 20 MB.

## Decision

1. **Destination.** Log lines of the first-party services go to ClickHouse, table `logs.app_logs`
   (`observability/clickhouse/init.sql`). Loki is removed (phase 6); fluent-bit has one output. Old Loki data is not
   migrated.
2. **Grafana is removed** with Loki. The run-investigation dashboard is replaced by the log tab and, for an operator,
   by `docker compose exec clickhouse clickhouse-client`.
3. **One column is written.** fluent-bit sends each record as it leaves `redact.lua` (`Format json_lines`,
   `FORMAT JSONAsString`) into `body`. `ts`, `service`, `environment`, `level`, `event`, `message` and the id columns are
   `MATERIALIZED` from `body`. A new log field is an `ALTER TABLE ... ADD COLUMN ... MATERIALIZED` (0.2 s on a million
   rows, old rows included); no Lua and no rebuild of fluent-bit. `ts` is the time the line was emitted
   (`body.timestamp`), not the time it was read, which is what Loki stored.
4. **No `[FILTER] nest`.** `json_lines` + `JSONAsString` store the record whole, so no filter is needed. (It also
   mattered while Loki ran: a filter rewrites the record that every output of a tag shares and would have stripped the
   Loki labels.) If `JSONAsString` fails on the real stack, the fallback is a `rewrite_tag` copy under a `ch.*` tag.
5. **Loss is accepted, bounded and visible.** `Retry_Limit 10` with `scheduler.cap 60` (waits random in
   [5, min(60, 5 * 2^n)] s) drops a chunk about 10 minutes after ClickHouse died instead of after hours;
   `storage.total_limit_size 256M` bounds the disk buffer of that output. The service never waits on this: stdout is
   still layer 1 and `docker logs` works with ClickHouse down. Duplicate suppression
   (`non_replicated_deduplication_window`) is not enabled; the QA of phase 2 counts `count()` against `uniqExact(seq)`.
6. **Two ClickHouse users, no tenant column.** `log_writer` may only `INSERT` into `logs.app_logs`; `log_reader` is
   `readonly=1` with `GRANT SELECT` on that table, `max_execution_time` 4 s (below the 5 s client timeout),
   `max_result_rows` 2,000 (`throw`), `max_memory_usage` 500 MB and `max_rows_to_read` 200 million. Passwords come from
   the container environment (`from_env`), with development defaults in `docker-compose.yml` and `.env.example` like
   Grafana's. Users may only connect from loopback and private networks, and `default` only from loopback. The port is
   not published.
7. **Tenant isolation stays in Postgres.** A log line carries no tenant. The control-plane route (phase 3) checks the
   caller's right to the session in Postgres first, then reads the lines of that session through a parameterised query
   (`param_...` over HTTP, no string building, no SQL or LogQL from the client) and returns only an allow-list of
   fields, never `body`. The product user therefore reads the log of their own sessions through the API; nobody but an
   operator reads ClickHouse directly.
8. **Retention** is a TTL of 30 days on `ts` (`ttl_only_drop_parts`), equal to the `retention_period` of 720h Loki had.
   This is the figure the user already accepted for Loki; it is not a new retention decision. The constant
   `LOG_RETENTION_DAYS` in `domain/log_lines.py` is tested against `init.sql`.
9. **Logs of ClickHouse itself** go to the console only, at `warning`, so the `json-file` driver of the compose file
   (10 MB x 3) bounds them like every other service, and no log volume is needed.

## Consequences

- ClickHouse is the only log store. When it is down, new lines wait in the fluent-bit buffer for about 10 minutes and are
  then dropped; the log tab answers 503 `log_store_unavailable`; `docker logs <container>` stays the fallback.
- RAM: ClickHouse idles at about 200 MiB (QA phase 2, 198 MiB; the survey said 115 to 139). The Loki and Grafana
  containers it replaces are removed.
- The image tag `clickhouse/clickhouse-server:26.8.51` is pinned (26.8 is a long-term line by ClickHouse's calendar,
  inferred, not checked on the release page). The tag is rebuilt on Docker Hub every day; for an exact rebuild use the
  digest of the image the survey ran: `sha256:476b94eb0e63dac096a6ae6857a57a4cce5745d638dab750e3bd57c42cc36c34`.
- `init.sql` runs only on an empty data directory (the image entrypoint). A later schema change is a manual `ALTER`;
  the repository has no migration tool for ClickHouse.
- `SHOW CREATE TABLE` prints the TTL as `toDateTime(ts) + toIntervalDay(30)`, not `INTERVAL 30 DAY`.
- The image declares a `VOLUME` for `/var/log/clickhouse-server`; with console logging it stays empty, but Docker still
  creates an anonymous volume per container (removed with `docker compose rm -v`).
- The compose healthcheck (`/ping` on localhost) can pass while the entrypoint's temporary server runs `init.sql`; the
  writer's connections are refused until the real server listens, and fluent-bit retries.
- Nested secrets are not redacted by `redact.lua` (it checks top-level keys only; QA phase 2, F-2). The protection of
  the tab is the allow-list of fields in `infrastructure/observability/clickhouse.py`, not the Lua script.
- A burst written at once can arrive late (the tail of a burst waited 22 s to several minutes in QA phase 2, F-1); the
  cause is upstream of fluent-bit (the Kiri engine writes `container.log` late). The tab can show the last lines of a
  burst late; nothing was lost.
- The free text `message` of a line is returned as written (QA phase 3, F-2); only `fields` is allow-listed. A logger
  that writes `tenant_id=...` or a path into `message` would show it to a user who may read that session.

## Measurements (local stack, Kiri engine, 2026-12-17 and 2026-12-18)

| What | Result | Source |
|---|---|---|
| Both outputs, count per service against an independent count of the log file | difference 0 | QA phase 2, A6 |
| Latency `ingested_at - ts`, 805 real rows (none with `ts` fallback) | median 987 ms, p95 1,719 ms | QA phase 2 |
| ClickHouse stopped 30 s, 240 lines emitted | `count()` = `uniqExact(seq)` = 240, no loss, no duplicate; fluent-bit `RestartCount` 0 | `reports/phase-02/outage-summary.md` |
| ClickHouse stopped 12 min | `RestartCount` 0; fluent-bit RSS 15.2 MiB at baseline, 15.8 to 17.2 MiB during; buffer 4.5 MB at the one sample taken (limit 256 MiB; the ceiling itself was not tested); 77 "cannot be retried" lines; 920 of 1,640 lines stored, none duplicated, the lines of the last 5 minutes of the outage arrived and older chunks were dropped | `reports/phase-02/outage-summary.md` |
| After the restart, first new line in ClickHouse | 0 s after `healthy` (healthy after 7 s) | same |
| Log route against a stopped ClickHouse (5 calls) | 503 `log_store_unavailable`, `Retry-After: 5`, 2.05 to 2.07 s each; `GET /healthz` and `GET .../explorations/{id}` stayed 200 | `reports/phase-03/ac5d.txt` |
| Log route, session with 596 lines, default `limit` (10 calls) | min 113, median 222, max 351 ms | QA phase 3, round 2 |
| Route tests (tenant matrix, limit, window, permissions) | `tests/test_clickhouse_log_reader.py`, `test_session_logs.py`, `test_vision_logs_routes.py`: 194 passed, 0 skipped (Postgres fixture) | QA phase 3, round 2 |

## Left to the operator

Loki's data volume (`auto-at-ui_loki-data`), Grafana's (`auto-at-ui_grafana-data`) and the images `auto-at-loki:local`,
`auto-at-grafana:local` are not deleted by the repository; they are removed by hand after the user's separate answer
(`plan/20261217-1839-log-tab/reports/phase-06/ops-todo.md`). The words "Loki" and "Grafana" stay only in this ADR,
ADR-016, ADR-017, ADR-051 and historical benchmark files.
