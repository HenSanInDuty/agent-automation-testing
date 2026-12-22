# QA phase 3: test cases (live API on localhost:7000, 2026-12-17/18)

Sessions: S1 = real completed session with 7 operations and 5 bridge jobs; S2 and S3 = real completed sessions; S4 = real completed session. All four from the stack's Postgres (SELECT only), ids shortened in this file. Test rows were put in ClickHouse in two ways: through fluent-bit (a busybox container that prints NDJSON; S1, S2, S3) and by direct INSERT as `log_writer` (S4, exact counts). Details in `test-report.md`. Automation: `live_qa_log_tab_p3.py` (this folder), output of the last run: `live-run-b.txt`.

Result column: PASS, FAIL, NOTE (observation recorded, not counted as pass).

| ID | AC | Case | Expected | Actual | Result |
|---|---|---|---|---|---|
| T01 | 3 | S1, tenant `demo-tenant`, role tenant_admin | 200, `session_id` echoed, `Cache-Control: private, no-store` | 200, 574 lines | PASS |
| T02 | 3 | S1 items vs independent SQL oracle (clickhouse-client as admin, rules rewritten in the test) on (ts, event) | equal sets | api 574 = oracle 574 | PASS |
| T03 | 3 | order | ascending by (timestamp, id) | ascending | PASS |
| T03b | 5b | window of S1 | `[created-30s, updated+120s]` | 17:45:31.985Z to 17:48:02.499Z, exact | PASS |
| T03c | 3 | two byte-identical lines | distinct ids | 2 lines, ids distinct | PASS |
| T04 | 3 | other tenant / service principal / random UUID / random UUID in other tenant | 404, identical body byte for byte | 4 x 404, body `{"detail":"Visual exploration not found."}`, `Cache-Control: private, no-store` on all | PASS |
| T05 | 3 | ids `not-a-uuid`, `123`, UUID with `zzzz`, `' OR 1=1` | 422 | 4 x 422 | PASS |
| T06 | 3 | ClickHouse not called during 4 x 404 + 4 x 422 | `system.events.SelectQuery` delta 0 (+1 for the reading query itself) | delta 1 | PASS |
| T06b | 3 | positive control: one 200 call | delta = 1 call + 1 read | delta 2 | PASS |
| T07 | 4 | 574 lines: keys of `fields` within allow-list (set comparison with `ALLOWED_FIELDS` + `page_text_*`/`motion_*`), values scalar, `event` matches `^[a-z0-9_.]{1,80}$` | no violation | 0 | PASS |
| T08 | 4 | no `api.request.completed`; no `tenant_id`, `project_id`, `Bearer`, `/api/v1/`, `body`, `trace_id`, nested secrets; none of the 6 noise markers (before/after window, other session, foreign owner, bad event name, no id) | none | none; item keys exactly `id,timestamp,level,service,event,message,fields` | PASS |
| T09 | 4 | >=1 `vision.operation.failure_stage` and >=1 line with a bridge `job_id` | present | 1 and 4 (the 5th bridge line never reached ClickHouse, see F-3) | PASS |
| T09b | 4 | service prefix `auto-at-` stripped | `qa-p3-bridge`, `qa-p3-playwright`, `qa-p3-temporal` | as expected | PASS |
| T10 | 5a | S1 default limit | 500 newest lines, truncated true (574 valid) | returned 497, truncated true | FAIL (F-1) |
| T11-1 | 5a | limit=1 | 200 | 200 | PASS |
| T11-1000 | 5a | limit=1000 | 200 | 200 | PASS |
| T11-0 | 5a | limit=0 | 422 | 422 | PASS |
| T11-1001 | 5a | limit=1001 | 422 | 422 | PASS |
| T11--1 | 5a | limit=-1 | 422 | 422 | PASS |
| T11-abc | 5a | limit=abc | 422 | 422 | PASS |
| T11- | 5a | limit= (empty) | 422 | 422 | PASS |
| T12 | 5a | limit=1 on S1 | the single newest line, truncated true | newest (17:47:55.000Z), truncated true | PASS |
| T13 | 5a | limit = 574 (exactly the valid lines) | truncated false, all 574 | truncated true, 570 returned | FAIL (F-1) |
| T14 | 5a | limit = 573 | truncated true, newest 573 | 570 returned | FAIL (F-1) |
| T15 | 5a | S4 (direct INSERT, exactly 1000 lines in window + 2 outside), limit=1000 | 1000 lines, truncated false, seq 0..999 | 1000, false, seq 0..999, 161 ms | PASS |
| T15b | 5a | S4 1000 lines, limit=999 | truncated true, newest 999 (seq 1..999) | as expected | PASS |
| T16 | 5a | S4 + 1 more line (1001 lines), limit=1000 | truncated true, oldest (seq 0) dropped, 1000 lines ascending | 1000, true, seq 1..1000 present, 0 absent, 117 ms | PASS |
| T16b | 5a | S4 1001 lines, default limit | 500 newest, truncated true | 500 lines, seq 500..999, truncated true (one curl call) | PASS |
| T20 | 5b | `after` = created + 75 s | window.from = after - 5 s; earlier lines absent | from 17:47:11.985Z, 203 lines, all >= from | PASS |
| T21 | 5b | `after` = 3 days before start | start never moves back | window.from unchanged, same 574 lines | PASS |
| T22 | 5b | `after` = tomorrow | 200, `items: []`, ClickHouse not called | 200, [], delta 1 (read only) | PASS |
| T23 | 5b | `after=garbage` | 422 | 422 | PASS |
| T24 | 5b | real session from Sep 2026 (> 30 days) | 200, `items: []`, `retention_exceeded: true` | as expected, truncated false | PASS |
| T25 | 5b | 9 real sessions of 2026-11-17 and 11-18 around the cutoff (now - 30 d = 11-17 15:48) | flag flips where `updated + 120 s < now - 30 d` | 7 true then false from the 23:47 session; matches the rule row by row | PASS |
| T26 | 5b | `retention_hours` | 720 | 720 | PASS |
| T30 | 4 | S3: row with `session_id` of another session but this session's operation id (SQL selects it) | dropped | dropped; 4 lines returned | PASS |
| T31 | 4 | S3: Vietnamese message of about 570 characters | cut to 300, diacritics intact | 300 chars, intact | PASS |
| T32 | 4 | S3: ANSI, newline, tab in message; string field of 300 chars; nested object field | cleaned; field cut to 200; nested dropped | `red line break tab`; 200; dropped | PASS |
| T33 | 4 | S3: message text `... /api/v1/... tenant_id=abc project_id=xyz Authorization: Bearer ...` | not specified for free text | returned verbatim; the token itself is `[REDACTED]` by fluent-bit, the rest passes | NOTE (F-2) |
| T34 | 5a | S3 exactly 4 valid lines + 1 dropped-by-defence row, limit=4 | truncated false | returned 4, truncated true | FAIL (F-1) |
| T40 | 5a | `min_level=warn` | only warn/warning/error; count = filtered full list | 31 = 31 | PASS |
| T41 | 5a | `min_level` = `warning`, `INFO`, `x' OR 1=1 --` | 422 | 422 x 3 | PASS |
| T50 | all | latency of the normal case | ms | S1 default (497 lines, 10 calls): min 120, median 132-137, max 159-201; S3 (4 lines): median 81-88; S4 1000 lines: 117-161; first call of a run 272-288; the very first call after the rebuild (empty result) 868 | PASS (info) |
| T60 | 5c | `log_reader`: INSERT, DROP, TRUNCATE, ALTER, `system.users/parts/processes`, `url()`, raising `max_execution_time`, multi-statement, > max_result_rows; `log_writer` SELECT/DROP/ALTER; wrong passwords; `param_` injection x3 (phase 2 probe, run again) | denied / expected codes | 23 of 23 as expected (403/497, 403/516, 500/164, 400/62, 500/396, injection returns 0) | PASS |
| T61 | 5c | `SHOW CREATE TABLE logs.app_logs` | TTL 30 days | `TTL toDateTime(ts) + toIntervalDay(30)` | PASS |
| T62 | all | `tests/test_clickhouse_log_reader.py`, `tests/test_session_logs.py`, `tests/test_vision_logs_routes.py` with the Postgres plugin | pass, skipped 0 | `175 passed, 2 warnings in 65.02s`, no skipped | PASS |

Totals: 46 cases, pass 41, fail 4 (T10, T13, T14, T34, one cause), note 1 (T33).

Not run live (see report): AC 5d (main session), project-khác over the live API, partial retention, the 24 h cut, a running session's window, `clickhouse_url` empty.
