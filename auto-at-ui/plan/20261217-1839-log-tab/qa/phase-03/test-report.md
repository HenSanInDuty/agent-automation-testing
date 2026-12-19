# QA phase 3: test report (endpoint `GET /api/v1/vision/explorations/{id}/logs`)

## Verdict

AC 3, 4, 5a, 5b, 5c were run on the live API (control-plane rebuilt with phase 3 code, port 7000). Everything passed except one defect (F-1) that makes `limit` and `truncated` inexact when ClickHouse holds rows the Python filter then drops. AC 5d is for the main session.

```
QA VERDICT: FAIL
```

## Environment

- Stack: compose project `auto-at-ui`, control-plane container rebuilt by the main session; ClickHouse `auto-at-clickhouse:local`; Postgres of the stack (read only, `docker exec psql` SELECT).
- Auth: local headers (`X-Tenant-Id`, `X-Actor-Id`, `X-Actor-Roles`).
- pytest: `PYTHONPATH=.../qa/tools CODEX_BRIDGE_ENABLED=false uv run pytest -p pgport_rewrite tests/test_clickhouse_log_reader.py tests/test_session_logs.py tests/test_vision_logs_routes.py --basetemp=.pytest-artifacts/p3-qa -p no:cacheprovider -q -rs` gave `175 passed, 2 warnings in 65.02s`, no skipped, Postgres fixture on 55900.

## How the data was made

No real vision session had log lines in ClickHouse (the store held only 851 non-vision lines). So the lines are seeded and the report says so wherever it matters.

- Real sessions: S1 (completed, 7 operations, 5 bridge jobs), S2, S3, S4 (completed). Lines carry their real `session_id`, `operation_id`, `job_id`; timestamps lie in each session's real window.
- Route 1, fluent-bit: one busybox container `qa-p3-seed1` printed 1 624 JSON lines (S1: 600 valid + noise; S3: 4 valid + 1 owner mismatch; S2: 1 000 + 3 noise) with services `auto-at-qa-p3-*`; container removed afterwards (`docker ps -a | grep qa-p3` empty).
- Route 2, direct INSERT as `log_writer` (dev password from docker-compose.yml): S4, exactly 1 000 lines in window + 2 outside, later +1 line. Service `auto-at-qa-p3-direct`.
- Left in ClickHouse for 30 days: 2 621 rows whose service name contains `qa-p3` (1 003 direct, the rest from fluent-bit, including 3 or more rows with garbage bytes, see F-3). No cleanup was done (no DELETE by design).
- Independent oracle: for S1 the expected set was built from `SELECT ... FROM logs.app_logs` with the admin client and rules written separately in the test (not the reader's code); T02 compares 574 = 574 by (ts, event).
- "ClickHouse not called" was measured with `system.events.SelectQuery` read through `clickhouse-client` as admin: the server's `query_log` is disabled by config (`<query_log remove="1"/>`), and `log_reader` cannot read `system.*` anyway. Noise check: three consecutive reads differ by exactly 1 each (the read itself; no healthcheck query), so a delta of 1 around a batch means zero other SELECTs. A 200 call gives delta 2 (control, T06b).
- Project-khác: local header auth carries tenant roles only, so a project-scoped grant cannot be made live. Covered by `tests/test_vision_logs_routes.py` on real Postgres (175 passed).

## Coverage by acceptance criterion

- AC 3: tenant, service principal, unknown id and unknown id in another tenant return 404 with the identical body `{"detail":"Visual exploration not found."}` and `Cache-Control: private, no-store`; non-UUID returns 422; ClickHouse untouched in all eight calls (T04, T05, T06).
- AC 4: 574 lines scanned, no violation of the allow-list, scalar values, event pattern, forbidden strings or noise markers; failure_stage and bridge lines present (T07 to T09b). Note F-2.
- AC 5a: 1/1000 accepted, 0/1001/-1/abc/empty rejected; exactly 1 000 lines gives truncated false, 1 001 gives true with oldest dropped and ascending order, default 500 (T11 to T16b). Fails only when dropped-by-filter rows exist (F-1).
- AC 5b: window equals `[created-30s, updated+120s]` to the millisecond; `after` only moves start later; `after` past the end returns empty without a ClickHouse call; real sessions older than 30 days return `retention_exceeded: true` and the flag flips exactly at the cutoff over 9 real sessions (T20 to T26).
- AC 5c: 23 of 23 permission and injection probes as expected; TTL `toIntervalDay(30)` (T60, T61).
- Timing: see T50.

## Findings

**F-1 (defect, low to medium): `limit` and `truncated` are computed before the Python filter.** `clickhouse.py` asks SQL for `limit + 1` rows (newest first), then `_line` drops rows whose event fails the pattern or whose `session_id` belongs to another session, and `truncated = rows > limit` counts the dropped rows. Result on S1 (574 valid lines, 3 dropped rows inside the newest 501): default `limit=500` returns 497; `limit=574` returns 570 with `truncated: true` (should be all 574, false); `limit=573` returns 570. S3 with exactly 4 valid lines and one dropped row: `limit=4` gives `truncated: true`. AC 5a says `truncated` is true iff there are more than `limit` lines and the result is the newest lines. Clean data (S4) passes, so this needs rows the SQL selects but Python drops: an `event` that fails `^[a-z0-9_.]{1,80}$` (the stack already has such rows from the Kiri burst corruption, F-3) or a line with another `session_id` and this session's operation or job id. Suggested fix, for the developer: make SQL select exactly what Python keeps (`match(event, '^[a-z0-9_.]{1,80}$')` and `(session_id = sid OR (session_id = '' AND (operation_id IN ... OR job_id IN ...)))`), or ask for more rows and refill. Reproduce: `live_qa_log_tab_p3.py verify` cases T10, T13, T14, T34 (the seeded rows stay in the store).

**F-2 (note): free-text `message` is passed through** (only `fields` is allow-listed). A message that contains `tenant_id=...`, `project_id=...` or a `/api/v1/` path is returned as written; fluent-bit already turns the token after `Bearer` into `[REDACTED]`. AC 4 is about lines the apps really emit; none of the real events seen (see phase 2 and the dev table) put those words in `message`, so this passes, but it relies on every logger's discipline. Test T33.

**F-3 (pipeline, phase 2, not this endpoint): a burst through the Kiri raw tail loses and garbles lines.** 1 624 lines in one burst gave 1 575 rows (49 missing, stable for minutes), at least 3 rows with binary bytes inside `service` or `event` (for example `vision.request_com` + frame bytes + `pleted`) and one row whose `ts` fell back to `ingested_at` (a `vision.request_completed` of S2 stamped 2026-12-17). This is why the exact-count tests used direct INSERT. The 5th bridge line of S1 is one of the missing ones. Same family as phase 2 F-1; worth a look at phase 6 because garbled rows are what trigger F-1 above.

## Not tested, and why

- AC 5d (503 `log_store_unavailable`, `Retry-After: 5`, under 8 s, five measurements, `/healthz` and `GET .../explorations/{id}` stay 200): the task keeps it for the main session, since it needs ClickHouse stopped.
- Project-khác over the live API: see above; covered by DB-backed pytest.
- Partial retention (start before the cutoff, end after), the 24 h head cut, and a running session's window `end = now`: no real session fits, and making one writes to Postgres. Reasoning only (unit tests in `tests/test_session_logs.py`, passed); the boundary of the retention rule itself was shown live (T25).
- `clickhouse_url` unset (503 `log_store_unconfigured`): needs another container configuration; unit-tested.
- Stress test: not needed. The endpoint is read only, bounded by a window of at most 24 hours, `LIMIT 1001`, `max_execution_time` 4 s, an 8 MB response cap and a 8 s hard timeout; 10 sequential calls were timed (T50). No loop over a large set, no new transaction or lock.

## Graph gate

`hgraph check` (whole repo, run in `auto-at-ui/`, exit read directly): first run exit 1, `drift observability-logs` for `plan/20261217-1839-log-tab/qa/phase-03/live_qa_log_tab_p3.py` (my own file). I ran `hgraph add observability-logs plan/20261217-1839-log-tab/qa/phase-03/live_qa_log_tab_p3.py` (16 files now), then:

```
hgraph check — 11 graph, 762 file source
✔ Không có vấn đề.      (exit 0)
```

`hgraph check --changed` was not used (false positives on the dirty tree, per the plan).

## Files

- `plan/20261217-1839-log-tab/qa/phase-03/test-cases.md`
- `plan/20261217-1839-log-tab/qa/phase-03/test-report.md`
- `plan/20261217-1839-log-tab/qa/phase-03/live_qa_log_tab_p3.py` (automation; `seed1`, `seed4`, `verify`)
- `plan/20261217-1839-log-tab/qa/phase-03/live-run-b.txt` (output of the last run, 37 of 42 live checks plus T15/T15b from the first run)

QA VERDICT (round 1): FAIL, superseded by round 2 below.

## Round 2 (delta after the F-1 fix)

Details: `plan/20261217-1839-log-tab/reports/phase-03/qa-r2.md`. Live API on port 7000 after the control-plane rebuild.

- F-1 fixed. T10 (default limit gives exactly 500), T13 (limit == total gives all, false), T14 (limit == total-1 gives newest, true), T34 (4 valid + 1 dropped row, limit=4, false) now PASS. Extra cases X01 to X06: limits 499/500/501/573/574/575/595/596/597 on S1 (596 valid lines now, API = SQL oracle), S3 limits 1/3/4/5/1000, S4 exactly 1000 lines (window narrowed with `after`) false, 1001 lines true. All exact. The store still has 1 invalid-event row and 3 foreign-owner rows inside S1's window, so the junk is really there.
- Regression: `verify` 41/42, the one miss is T33 (F-2 observation, message free text passes through, unchanged). AC 3 (404 identical body, ClickHouse SelectQuery delta 0, 422 for non-UUID), AC 4 (596-line scan, no foreign-session lines), AC 5a (limit validation) all PASS.
- pytest 4 files: `194 passed, 2 warnings in 73.48s`, skipped 0.
- Timing: S1 default limit 10 calls min 113 / median 222 / max 351 ms; S4 1000 lines 133 to 170 ms.
- `hgraph check` exit 0. `hgraph check --changed` exit 1 (known dirty-tree false positives plus earlier-phase QA tools, see qa-r2.md).
- Still open: AC 5d (main session), F-2/F-3 unchanged.

QA VERDICT: PASS (chờ 5d do phiên chính)
