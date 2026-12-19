STATUS: DONE

# BE developer, phase 3 round 2: fix QA F-1 (limit and truncated counted rows Python then drops)

```
CONTEXT_CHECK
- conventions: auto-at-ui/AGENTS.md, docs/code-standards.md
- graphs: observability-logs, vision-exploration (and vision-agent-loop after the optional test, see GRAPH_UPDATE)
- blast radius: 3 files depend on clickhouse.py (dependencies/vision.py, tests/test_session_logs.py, qa script) / 5 it depends on (hgraph brief)
```

## Cause and choice

`_page` counted `rows > limit` over every row the store returned, and `_line` then dropped rows (event not matching the pattern, `session_id` of another session). SQL selected a superset of what Python keeps.

Chosen: option (a), push the filter into SQL. Reasons: one place decides what a line is; no extra round trips, no loop bounds, no tie handling on equal `ts`; `LIMIT limit+1` then counts exactly the lines Python keeps. The Python filter stays as the last defence, and `truncated` is now `len(kept) > limit` (after the filter), so a row that slips past SQL cannot flip it to true by itself.

## Impact inventory

Database: không đụng (read-only query text change; no schema, index, or migration. Columns used already exist: `event`, `session_id`, `operation_id`, `job_id`).

Files:
- `apps/control-plane/infrastructure/observability/clickhouse.py` (sửa): `_HEAD` adds `match(event, '^[a-z0-9_.]{1,80}$')`; `_TAIL` becomes `session_id = sid OR (session_id = '' AND (operation_id IN ops OR job_id IN jobs))` (a line owned by another session never counts, same as `_line`); `_page` drops the raw row counter, `truncated=len(kept) > limit`.
- `apps/control-plane/domain/log_lines.py` (sửa): removed unused `LOG_MIN_LEVELS` (leader optional 2; grep apps/tests: only its definition).
- `tests/test_clickhouse_log_reader.py` (sửa): regression tests, see below.
- `tests/test_vision_logs_routes.py` (sửa): `LOG_MAX_SCOPE_IDS >= worker_operation_budget()` (leader optional 1; pure test, no DB).
Callers: `read()` signature and `LogPage` unchanged; no caller affected. Public contract: unchanged (API response shape the same, only now correct).

## Live check of the new SQL (read-only, log_reader user, qa-p3 rows in the store)

Text of the SQL printed from the module is identical to what was run. `{1,80}` inside the string literal is not mistaken for a query parameter. Rows / valid (valid = event matches and owner is '' or the session):

| Session, n=limit+1 | old SQL | new SQL |
|---|---|---|
| S1, n=501 | 501 rows, 497 valid | 501 rows, 501 valid |
| S1, n=575 | 575 / 571 | 575 / 575 |
| S1, n=574 | 574 / 570 | 574 / 574 |
| S3-like scope, n=5 | 5 / 4 | 4 / 4 |
| S3-like scope, n=6 | 5 / 4 | 4 / 4 |

(S1 was scoped with the 7 operation ids found in the store; the QA's own scope came from Postgres, so exact row totals differ from QA's 574, the point is rows == valid under the new SQL.)

## Tests added (tests/test_clickhouse_log_reader.py)

- `test_the_query_selects_what_the_reader_keeps`: pins both new conditions in the query text.
- `fake_store`: a MockTransport handler that applies the filter ONLY if the query text carries it (so the test goes red if the SQL loses the condition).
- `test_junk_rows_do_not_shorten_the_page_or_flip_truncated`: 574 valid + 9 junk rows (bad event name, other-owner row carrying our op id, binary bytes in event) near the newest and one old; limit 500 -> 500 true, 573 -> 573 true, 574 -> 574 false, 575 -> 574 false; result is the newest valid lines oldest first.
- `test_a_dropped_row_does_not_make_an_exact_page_truncated`: 4 valid + junk, limit=4 -> 4, false; also with a store that does not filter (plain `ok(...)`), still false.
- `test_the_limit_of_1000_valid_lines_with_junk_in_between`: 1000 -> false, 1001 -> true (oldest dropped), junk every 7th line.

## Checks (real output)

- `uv run ruff check .`: 8 errors, none in files of this phase: `benchmark/vision/accuracy/run.py:292` (known) and 7 in the QA script `plan/.../qa/phase-03/live_qa_log_tab_p3.py` (I001, E731 x4, UP031, F841; QA tool, not touched). `ruff check apps/control-plane tests/test_clickhouse_log_reader.py tests/test_vision_logs_routes.py`: All checks passed.
- pytest of the 4 files (command from the task, with `-p pgport_rewrite`): `194 passed, 2 warnings in 71.56s`, no skips (`-rs` shows none). After a one-line test reformat: `tests/test_clickhouse_log_reader.py` rerun, `73 passed`.
- Not run: the whole suite (main session is running it).

## Remaining risk

If ClickHouse parses a body that Python rejects (or the reverse), a selected row can still be dropped in Python; then `limit` could be short by that row. SQL `JSONExtractString` and `json.loads` agree on every case seen in the store (including binary bytes); no read-again loop was added. Not live-tested through the HTTP API (control-plane not rebuilt, as agreed); the main session should rerun QA T10, T13, T14, T34 after the rebuild.

Process note: I edited `clickhouse.py` once with an inline python script (replace of 6 strings) instead of the Edit tool; I re-read the result and it is as intended.

```
GRAPH_UPDATE
- graph đã cập nhật: vision-agent-loop (the new test imports application.vision_agent_loop, so hgraph flagged drift; `hgraph sync vision-agent-loop --apply` added tests/test_vision_logs_routes.py and refreshed the generated lists, it also dropped 2 stale files vision_coverage.py/contracts vision.py from the "no longer touching" list)
- file mới đã đưa vào graph: không có file mới; tests/test_vision_logs_routes.py now also in vision-agent-loop
- hgraph check: "11 graph, 762 file source / ✔ Không có vấn đề." (before the sync: exit 1, drift vision-agent-loop)
```
