# Phase 04 test cases (QA r1, 2026-12-25)

Raw outputs: `reports/phase-04/qa-pytest-1.out`, `qa-pytest-2.out`, `qa-ruff.out`, `qa-hgraph.out`, `qa-tsc.out`, `qa-pw.out`, `qa-phase10.out`, `qa-break.out`.

| ID | Group | Criterion | Steps / input | Expected | Actual | Result |
|---|---|---|---|---|---|---|
| T1 | Happy | 1, 6(1)(2), 9 | pytest test_checklist_scan, test_checklist_page, test_checklist_map | all pass, 0 skip | 117 passed, 0 skip | PASS |
| T2 | Regression | plan "analysis as before" | pytest test_checklist_analysis_routes + test_checklist_runs_routes (Postgres 55437) | pass, 0 skip | 128 passed in 157s, 0 skip | PASS |
| T3 | Static | - | `uv run ruff check .` | clean | All checks passed | PASS |
| T4 | Static | - | worker `npx tsc --noEmit` | exit 0 | exit 0 | PASS |
| T5 | E2E | 1 (/scan) | `npx playwright test src/checklist-scan.spec.ts src/checklist-spec-corpus.spec.ts` (spec starts and stops its own fixture) | pass | 90 passed (39.2s); no fixture left listening | PASS |
| T6 | Migration | DB impact | test_the_page_map_column_goes_up_and_down (inside T1) up c7d9e1f3a5b8, up a3c5e7f9b1d2, down, up | column appears and disappears, JSONB nullable | passed, not skipped | PASS |
| T7 | Graph | graph gate | `hgraph check` (whole) | exit 0 | exit 0, "Không có vấn đề" | PASS |
| T8 | Env | - | `test_qa_dump_sources_for_the_worker_check` with new basetemp | find cause | OSError 22 for ANY file written in `.pytest-artifacts/phase-10/sources` (dir dated 2026-12-13, before phase 4); same write in a fresh dir works; test file unchanged since commit 89d9df8 | PRE-EXISTING ENV |
| B1 | Break | 6 | markers in request query/fragment, href query/fragment, title query, field names, id-like names | no QUERY/COOKIE marker in note or map | clean (qa-break) | PASS |
| B2 | Break | 6 | marker in href path segment / request path segment | n/a: a path is kept by design (only ids replaced with `:id`) | kept | NOTE |
| B3 | Break | 6 | computed `cursor` = `url(https://x.test/?m=MARK), pointer` (over 40 chars) | no marker | cut at 40 chars, gone | PASS |
| B4 | Break | 6 | computed `cursor` = `url(a/?m=MARK)` (short) | no marker | marker survives in `facts.cursor` | FAIL-LOW (F-QA4-2, xfail strict) |
| B5 | Break | 9 | note: invalid JSON, empty, `[]`, `null`, 42, wrong viewport, bad element items, huge `unnamed` | None for that frame or safe, other frame intact | OK | PASS |
| B6 | Break | 9 | note with `elements` or `requests` a JSON object | None or safe | KeyError in `_view_of` (slicing a dict); `read_page` calls `parse_scan` outside its try | FAIL-LOW (F-QA4-1, xfail strict) |
| B7 | Break | 9 | two notes, no note, status failed/timedOut/skipped | frame None | OK | PASS |
| B8 | Break | 9 | result None, `[]`, str, `{}`, `tests` not a list | two None | OK | PASS |
| B9 | Break | 1 | picture missing from artifacts, another frame's kind, worker copy `playwright-1`, crop not a str | `crop: null`, map still merges | OK | PASS |
| B10 | Break | 6(2) | trace/video kind in attachments | not used as picture | NOTE: a kind literally `scan@desktop-trace` would be accepted by prefix; the worker names traces differently and the passed run's policy turns trace off | NOTE |
