STATUS: FAIL (graph gate only; every behaviour case run passed; outage and buffer-ceiling items not done, they belong to the main session)

# QA phase 2, round 1

Full material: `plan/20261217-1839-log-tab/qa/phase-02/test-cases.md` (44 cases) and `test-report.md`. Automation: `tests/live_qa_log_tab_p2.py`. Heartbeat: `qa-r1.md.log`.

```
QA VERDICT: FAIL
GRAPH: hgraph check --changed exit 1, [uncovered-changed]: observability/clickhouse/init.sql, tests/test_observability_compose.py, tests/live_qa_log_tab_p2.py
       (+ 5 files not from this phase: 3 dashboard vision-* files, 2 plan/.../qa/phase-01 files)
Đã test: 44 — pass 37 / fail 0 / note 6 (pass with finding) / not tested 1 (codex-bridge)
FAIL:
- GRAPH — hgraph check --changed → sạch vs uncovered-changed (plan defers graph `observability-logs` to phase 3; the lead may waive)
Chưa test được:
- ClickHouse stop 30 s / 12 min, buffer ceiling, early healthcheck, duplicates on timeout — main session
- codex-bridge lines — needs a Claude job
- Docker JSON parser — engine is Kiri
Tài liệu: qa/phase-02/test-cases.md, qa/phase-02/test-report.md, tests/live_qa_log_tab_p2.py
```

## Main numbers

- Two outputs at once: qa-seq batch b1 emitted-eligible 309 = ClickHouse 309 = Loki 309; b2 41/41/41; real control-plane stdout 805 = ClickHouse 805 = Loki 805, same set by (timestamp, correlation_id). Loki labels `service`, `environment`, `level` intact. Real rows also from playwright-worker (3) and temporal-worker (1).
- Redaction: top-level `Authorization`, `token`, `api_key`, `password`, `cookie` and `Bearer x` are `[REDACTED]`, 0 leaks. Nested object not redacted (F-2, pre-existing `redact.lua`).
- Security: `default` without auth 401/194; wrong password 403/516; reader INSERT/DROP/TRUNCATE/ALTER/`system.users|parts|processes` 403/497; writer SELECT/DROP/ALTER 403/497; `param_` injection x3 gives 0 rows, table intact; `default_format=JSONEachRow` works with `readonly=1`; `max_execution_time` 4 s -> 408/159; memory -> 241; no published port. `SHOW CREATE TABLE`: `TTL toDateTime(ts) + toIntervalDay(30)`.
- Bad `timestamp` (garbage, empty, number, absent) -> `ts = ingested_at`. 
- Latency (805 real control-plane rows): p50 987 ms, p95 1719 ms, max 108.6 s, 0 ts fallbacks.
- ClickHouse idle 198 MiB / ~8 % CPU; writing about 11 lines/s 209-225 MiB; table 104 KiB for 2296 rows. fluent-bit 15 MiB, 0 restarts, no warn/error.

## Findings for the lead

- F-1 Burst tail late (66 s to minutes, or until the emitter stops) — upstream of fluent-bit (`container.log` stayed 33126 B for 95 s), same in Loki, nothing lost. Hurts a future log tab for the last lines of a burst; `tests/live_qa_log_tab_p2.py count` fails inside its 60 s poll for this reason.
- F-2 Nested secrets stored un-redacted (ClickHouse and Loki).
- F-3 A non-JSON line sent straight to ClickHouse rejects the whole batch (400/117); not reachable through fluent-bit in the cases tried (inference for the rest).
- F-4 Reader result overflow after streaming started returns 200 with a truncated body; phase 3 client must treat it as an error.
- F-5 Idle RAM 198 MiB, above the survey's 115-139; baseline for the 12-minute test about 300 MiB.

## Left behind

qa-seq rows kept 30 days: 1488 in ClickHouse (1478 also in Loki; 10 inserted directly), one holds a fake nested `Authorization`. All QA containers removed (`docker ps -a | grep qa-seq` empty). No secrets or token files saved; only dev-default passwords are used and not written in the docs.
