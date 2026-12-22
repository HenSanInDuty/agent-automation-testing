STATUS: PASS (waiting for AC 5d from the main session)

# QA phase 3, round 2 (delta after the F-1 fix)

Live API on localhost:7000 (project `auto-at-ui`, control-plane rebuilt by the main session). Read-only: no Postgres write, no container stop/start/build, no compose command. Heartbeat: `qa-r2.md.log`.

## F-1 re-test (the four cases that failed in r1)

Data note: S1 now yields 596 valid lines (r1 said 574); API and the independent SQL oracle agree (596 = 596), so the totals below use 596. The store still holds junk inside S1's window: 1 row with an invalid event, 3 rows with another session's `session_id` and this session's operation id (query result of the X07 precondition).

| Case | Mongdoi | Thuc te | Ket qua |
|---|---|---|---|
| T10 default limit (S1) | 500 lines, truncated true | returned=500 truncated=True (227 ms), equals the newest 500 of the full list (X01) | PASS |
| T13 limit == total (596) | 596, truncated false | 596, false | PASS |
| T14 limit == total-1 (595) | 595 newest, truncated true | returned=595 truncated=True, oldest dropped | PASS |
| T34 S3: 4 valid + 1 dropped row, limit=4 | 4, false | returned=4 truncated=False | PASS |
| X02 limits 499/500/501/573/574/575/595/596/597 | min(limit,596) lines, truncated iff 596 > limit, ids equal the tail of the full list | all 9 as expected | PASS |
| X03 S3 limits 1/3/4/5/1000 | 1/3/4/4/4, truncated true/true/false/false/false | as expected | PASS |
| T16 S4 1001 lines, limit=1000 | 1000, true, oldest dropped | returned=1000 truncated=True first seq 1 | PASS |
| X05 S4 exactly 1000 lines (window moved with `after` = 17:11:45.100, which cuts only seq 0) limit=1000 | 1000, false | returned=1000 truncated=False | PASS |
| X06 same window limit=999 | 999, true | returned=999 truncated=True | PASS |

The first run of X05/X06 failed, but that was my own arithmetic (`after` of ...45.200 cut two lines, so 999 lines exist and `false` was right); I corrected the test value and reran, the product was not at fault.

## Regression (the important PASS cases from r1, rerun with `verify ... b`)

`live_qa_log_tab_p3.py verify` result: 41 PASS / 1 FAIL out of 42. The one FAIL is T33, the F-2 observation (free-text `message` passes through, Bearer already `[REDACTED]`), a known note from r1, not a regression.

- AC 3: T04 four calls (other tenant, service principal, unknown id, unknown id in other tenant) all 404 with the identical body `{"detail":"Visual exploration not found."}` and `private, no-store`; T05 four non-UUID ids give 422; T06 ClickHouse `SelectQuery` delta 1 (the counter read itself, so 0 queries) over 4x404 + 4x422; T06b positive control delta 2.
- AC 4: T07/T08 scan 596 lines: no key outside the allow-list, scalar values, event pattern ok, none of tenant_id/project_id/Bearer//api/v1//RAW-BODY/trace/secret.module, no BEFORE-WINDOW/AFTER-WINDOW/OTHER-SESSION/FOREIGN-OWNER/BAD-EVENT/NO-ID lines; X08 repeats it and the S2 id also absent. T30: S3's line with the foreign `session_id` + S3 operation id is not returned. T02: API items equal the SQL oracle (596).
- AC 5a: limit 1 and 1000 give 200; 0, 1001, -1, abc, empty give 422; T12 limit=1 returns the newest line.
- AC 5b/5c-related unchanged checks also pass: T03/T03b/T03c window and ordering, T20-T26 (`after`, retention, 720 h), T31/T32 text cleaning, T40/T41 min_level.

## Response time (ms)

S1 default limit, 10 calls: min 113, median 222, max 351 (includes a first-call slowdown; X-series calls 133 to 227 with 500 to 596 lines); first call limit=1000 on S1 732; S4 1000 lines 133 to 170; S3 about 100. All far under the 8 s ceiling.

## pytest (4 files, command from the task)

```
194 passed, 2 warnings in 73.48s (0:01:13)     exit 0, no skipped (-rs prints none)
```

## Graph gate

- `hgraph check`: `11 graph, 762 file source / Không có vấn đề.` exit 0.
- `hgraph check --changed`: exit 1 with 13 `uncovered-changed` entries: 9 are tracked files that were already in the dirty tree (known false positive from the plan: dependencies/vision.py, router.py, config.py, ports.py, repositories.py, dashboard files, test_observability_compose.py) and 4 are plan-dir QA tools (`qa/phase-01/codes-check.mts`, `harness.config.cjs`, `qa/phase-02/live_qa_log_tab_p2.py`, `qa/tools/pgport_rewrite.py`), i.e. test/QA tooling of earlier phases, not product code of this fix. The whole-repo check is clean, which is the gate used in r1 and the developer's r2. Flagging it so the main session can decide whether to `hgraph add` them.

## Not tested

- AC 5d (ClickHouse stopped: 503 `log_store_unavailable`, `Retry-After: 5`, under 8 s, 5 times, `/healthz` and the session GET stay 200): main session.
- Project-khác on the live API, partial retention, running-session window, `clickhouse_url` unset: same as r1 (covered by pytest).
- The 3 findings F-2 and F-3 of r1 are unchanged and out of scope for this delta.

## Left behind

Nothing new in ClickHouse or Postgres; no process started. Scratch files only in the session scratchpad (`r2_extra.py`, `r2-verify.json`).

```
QA VERDICT: PASS (chờ 5d do phiên chính)
GRAPH: hgraph check exit 0 (11 graph, 762 file source, no problems); --changed exit 1 for known dirty-tree false positives + earlier-phase QA tools, see above
Đã test: 63 live (42 verify + 21 extra) + 194 pytest - pass 62 live (T33 = F-2 note, not a defect) / fail 0 real; pytest 194 passed 0 failed 0 skipped
```
