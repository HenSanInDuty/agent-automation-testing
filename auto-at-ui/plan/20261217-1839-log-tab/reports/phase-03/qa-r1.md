STATUS: FAIL

# QA phase 3, round 1

Full material: `plan/20261217-1839-log-tab/qa/phase-03/test-cases.md` (46 cases), `test-report.md`, automation `live_qa_log_tab_p3.py`. Heartbeat: `qa-r1.md.log`.

```
QA VERDICT: FAIL
GRAPH: hgraph check exit 0 ("11 graph, 762 file source / Không có vấn đề") after `hgraph add observability-logs plan/20261217-1839-log-tab/qa/phase-03/live_qa_log_tab_p3.py` (my own automation file was drift); --changed not used
Đã test: 46 — pass 41 / fail 4 (one cause) / note 1
FAIL:
- T10, T13, T14, T34 — default limit 500 on S1 (574 valid lines) returns 497; limit=574 returns 570 with truncated true (want 574, false); limit=573 returns 570; 4 valid lines + 1 dropped row, limit=4 gives truncated true — F-1: the reader asks SQL for limit+1 rows, then drops rows in Python (event pattern, other-session owner) and counts `truncated` before the drop. Clean data passes (S4: exactly 1000 -> false, 1001 -> true, oldest dropped).
Chưa test được:
- AC 5d (ClickHouse stopped, 503, under 8 s, 5 times) — main session
- project khác on live API — header auth has no project grants; covered by DB-backed pytest (175 passed, skipped 0)
- partial retention, 24 h cut, running-session window — need Postgres writes; reasoning from unit tests; retention boundary shown on 9 real sessions
- clickhouse_url unset — needs another configuration; unit-tested
Tài liệu: qa/phase-03/test-cases.md, qa/phase-03/test-report.md, qa/phase-03/live_qa_log_tab_p3.py
```

Everything else passed: tenant matrix 404 byte-identical + ClickHouse not called (SelectQuery delta 0, positive control 2), 422 on non-UUID, allow-list / forbidden-string scan on 574 lines, failure_stage and bridge lines present, window to the millisecond, `after` only later, retention flag flips at the 30-day cutoff on real sessions, reader/writer permission probe 23/23, TTL `toIntervalDay(30)`. Latency: S1 about 500 lines median 132 to 137 ms (max 201); 1 000 lines 117 to 161 ms.

Findings F-2 (message free text passes through; Bearer token already redacted by fluent-bit) and F-3 (a burst through the Kiri tail lost 49 of 1 624 lines and garbled at least 3) are in `test-report.md`.

Left behind: 2 621 rows with `qa-p3` in the service name in ClickHouse (kept 30 days), nothing else; seed container removed; no Postgres writes; no stack container touched.
