# Test report, log-tab phase 2 (QA round 1)

QA VERDICT (summary): FAIL, only because the graph gate is not clean (see "Graph gate"). Every behaviour case that was run passed. Outage and buffer-ceiling items belong to the main session.

## Environment

- Kiri engine (VM 7.4 GiB), compose project `auto-at-ui`, `.env` has `CONTAINER_LOG_DIR=/var/lib/kiri-daemon/.local/share/kiri/containers`, `CONTAINER_LOG_GLOB=*/container.log`, `CONTAINER_LOG_PARSER=kiri_raw` (so this run exercised the Kiri parser, not the Docker JSON parser).
- `clickhouse` 26.8.51.4 (built from `observability/clickhouse`), fluent-bit as built by the main session at 13:51 UTC, Loki recreated at the same time. Volume `fluent-bit-buffer` kept: only lines written after 13:51:38 reached ClickHouse (no backfill).
- Run 13:51-14:17 UTC on 2026-12-17. No stack container was stopped, restarted or removed. Own containers (`qa-seq-b1..b6`, `qa-seq-live-*`, a read-only watcher) were all removed; `docker ps -a | grep qa-seq` is empty.

## Result

44 cases: PASS 37, NOTE 6 (pass with a finding), NOT TESTED 1, FAIL 0. Details in `test-cases.md`. Automation: `tests/live_qa_log_tab_p2.py` (operator tool, same convention as `tests/live_qa_log_redesign_p4.py`, not collected by pytest). Regression `tests/test_observability_compose.py`: `10 passed in 0.29s`.

Evidence of the live driver (real output):

```
uv run python tests/live_qa_log_tab_p2.py security   -> 18 probes ok + 3 param_ injections ok + default_format ok -> RESULT PASS
uv run python tests/live_qa_log_tab_p2.py latency    -> rows=805 ts_fallback=0 p50_ms=987 p95_ms=1719 max_ms=108599 -> RESULT PASS
uv run python tests/live_qa_log_tab_p2.py count 250  -> batch=live-4deddcbd emitted=250 clickhouse_unique=170 clickhouse_rows=170 loki=170 -> RESULT FAIL (within its 60 s poll)
uv run python tests/live_qa_log_tab_p2.py count 120  -> batch=live-bf2c4b23 emitted=120 clickhouse_unique=0 clickhouse_rows=0 loki=0 -> RESULT FAIL (within 60 s)
```

The two `count` FAILs are the burst-tail delay (finding F-1): all 250 and all 120 lines arrived later (CH 250 at 14:02:54, 120 at 14:08:33, equal to Loki), right after the driver removed its emitting container. They are kept in this report, not hidden. The driver's `count` therefore needs a wait or a steady trickle to be a reliable check; that is a test limitation, not a pipeline loss.

## Findings (none blocks by itself; the lead decides)

- **F-1 Burst tail is delayed, upstream of fluent-bit.** A burst written at once (250 lines, about 47 KiB): the first about 170 lines arrive within 1-2 s, the rest only 66 s to several minutes later, or when the emitting container stops/is removed. Measured: `container.log` stayed at 33126 B for 95 s while `docker logs` had 251 lines, so the engine had not yet written them. Loki shows the same lag (counts equal at every poll), so it is not ClickHouse. On real data it showed as the last 3 lines of an 800-request burst (22 s), 4 startup lines (24 s, 109 s), 2 playwright lines (12 s). Median and p95 criteria still pass (987 ms / 1.7 s). Cause (engine drains stdout only up to a block until the next write or exit) is an inference, not proven. Consequence for phase 3: a log tab can show the last lines of a burst late; sparse traffic (1 line / 15 s) lagged only 1 s. No line was lost: every emitted line eventually arrived (A6).
- **F-2 Nested secrets are not redacted.** `redact.lua` only checks top-level keys: `{"headers":{"Authorization":"Bearer nestedtok.1"}}` is stored as is, in ClickHouse (30 days) and in Loki. Pre-existing behaviour; phase 2 did not touch `redact.lua`. Top-level `Authorization`, `token`, `api_key`, `password`, `cookie` and `Bearer ...` are redacted (B1-B4). One QA row (seq -7) holds a fake nested value.
- **F-3 A non-JSON line sent straight to ClickHouse rejects the whole batch.** `INSERT ... FORMAT JSONAsString` with a bad line in the middle: 400 code 117, the good neighbours are not stored. Through fluent-bit this was not reproducible: plain text, `{"foo":"bar"}`, a missing-`environment` line and a `1e999` number are all dropped before the output and the rest of the batch landed. By inference `json_lines` always emits one JSON object per record, so a poison line cannot be produced by the pipeline; not proven for every possible record. If one did get through, fluent-bit would retry that chunk 10 times and then drop it.
- **F-4 Reader result overflow after streaming started is not an HTTP error.** A large streamed result returned 200 and then a truncated chunked body (`IncompleteRead(4551 bytes read)`); a result known too big up front returns 500 code 396. Phase 3's client must treat a truncated/chunk error as failure (or send `http_write_exception_in_output_format=1`).
- **F-5 Resource figures above the survey.** Idle `clickhouse` 198 MiB (survey 115-139) and about 8 % of a core when idle (survey ~9 %, background work); 209-225 MiB under 11 lines/s. Baseline for the 12-minute outage threshold ("baseline + 100 MiB"): about 300 MiB.
- **F-6 Small parts.** Each fluent-bit flush becomes a part of about 12 rows until merges run; at the end 2 active parts (104 KiB, 2296 rows). Not a problem at this volume.
- Observed, harmless: 10 startup warnings `Listen [0.0.0.0]:PORT failed: Address already in use` (the IPv6 listener already serves; inference); the server answers normally. The first line of a freshly started container waited 16 s (container discovery, `Refresh_Interval 5`).

## Plan items from the "QA (bắt buộc)" list

| Item | State |
|---|---|
| Two outputs at once | done, PASS (A1-A3) |
| Independent count, difference 0 | done, PASS (A6) |
| Redaction in the table | done, PASS; nested gap F-2 |
| Users and security | done, PASS (C1-C17) |
| `kiri_raw` + real `container.log` | done, PASS (E1) |
| Latency >= 500 real rows | done, PASS: 805 rows, p50 987 ms, p95 1719 ms |
| RAM/CPU idle and writing, table size | done (F1-F3) |
| ClickHouse stopped 30 s / 12 min | not done, main session |
| Buffer ceiling | not done, main session |

## Not tested and why

- codex-bridge (4th service): logs only when a Claude job runs; not triggered (cost, side effects). Its envelope format is the same as the three tested.
- Docker JSON parser (`docker`) and `*-json.log`: this engine is Kiri; not run.
- ClickHouse outage, retry timing, duplicates when ClickHouse stores then times out, buffer ceiling, `RestartCount` after outage, healthcheck passing early during init (stack already built): main session.
- `nofile` ulimit: no warning in the container log (grep), but not tested with a restart.
- Network range of `log_writer`/`log_reader` for another engine's subnet: only 172.23.0.0/16 seen working.
- Stress test: not needed beyond what ran. This phase adds no read endpoint, no unindexed query path and no loop over a large set; the write path was run at about 11 lines/s for 72 s plus 1 MB and 10 000-character lines. Outage and ceiling behaviour are the main session's.

## Left behind (30-day retention)

`service = 'qa-seq'` rows in `logs.app_logs`: 1488 (CH), of which 1478 also in Loki (the 10 `http` batch rows were inserted directly): b1 309, b2 41, sparse 8, stat1/2/3 250 each, live-4deddcbd 250, live-bf2c4b23 120, http 10. One row holds a fake nested `Authorization` value (seq -7, batch b1). Also real rows: control-plane 805+, playwright-worker 3 (from 3 deliberate GETs to an unknown route), temporal-worker 1. To remove: `ALTER TABLE logs.app_logs DELETE WHERE service = 'qa-seq'` as `default` inside the container (not done; no permission to modify real data beyond the QA rows is implied, and Loki rows cannot be removed).

## Graph gate

```
hgraph check --changed   (exit 1)
hgraph check — 10 graph, 753 file source
File vừa đổi: 9
✖ [uncovered-changed] file vừa đổi/mới nhưng chưa thuộc graph nào
  auto-at-ui/apps/dashboard/app/components/vision-live-screen.tsx
  auto-at-ui/apps/dashboard/app/components/vision-provider-model.test.ts
  auto-at-ui/apps/dashboard/app/components/vision-provider-model.ts
  auto-at-ui/tests/test_observability_compose.py
  observability/clickhouse/init.sql
  plan/20261217-1839-log-tab/qa/phase-01/codes-check.mts
  plan/20261217-1839-log-tab/qa/phase-01/harness.config.cjs
  tests/live_qa_log_tab_p2.py
```

Relevant to this phase: `tests/test_observability_compose.py`, `observability/clickhouse/init.sql`, `tests/live_qa_log_tab_p2.py` (this QA's file). The dashboard `vision-*` files and the phase-01 QA files are not from phase 2 (earlier work). The plan defers the `observability-logs` graph to phase 3 and `hgraph` does not index `.conf`/`.xml`; so this is by the plan's own design, but the gate rule says uncovered-changed is a FAIL. Fix when ready: `hgraph new observability-logs ...` then `hgraph add observability-logs observability/clickhouse/init.sql tests/test_observability_compose.py tests/live_qa_log_tab_p2.py`, or the lead waives the gate for phase 2.

QA VERDICT: FAIL
