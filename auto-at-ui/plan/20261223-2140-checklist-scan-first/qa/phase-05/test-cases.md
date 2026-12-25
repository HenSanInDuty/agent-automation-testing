# Phase 5 — test cases (QA, 2026-12-25)

Automation: `tests/test_checklist_scan_qa5.py` (pytest, Postgres fixture 55437) and
`workers/playwright/src/checklist-scan-qa5.spec.ts` (Chromium on the fixture). Real data in
`reports/phase-05/real-run/`. Plan criteria are those of `plan.md`.

| ID | Group | Criterion | Steps / data | Expected | Actual | Result |
|----|-------|-----------|--------------|----------|--------|--------|
| QA5-01 | Happy | 1 | Scan spec of the control plane run in Chromium on fixture `/scan` (stage scan), result through `parse_scan` + `merge_viewports` (`test_qa5_01_real_map_from_the_fixture_page_scan`) | Two viewports scanned, 26 elements, 9 requests; nav and footer "Liên hệ" have two codes, each unique at both viewports; two "Thêm vào giỏ" not unique; 2 unnamed counted not listed; crops for > 10 elements; broken request has no fields | as expected; map saved `real-run/page-map.json` | PASS |
| QA5-02 | Happy | 6 (sent) | `build_payload` on the real map (`test_qa5_02_...`) | Element and request blocks present; marker count 0 | 0 markers in 3152 bytes | PASS |
| QA5-03 | Happy | 2, 4, 6 | Full flow in host integration test with a fake bridge answer carrying real codes: 5 rows (button, nav text, footer cursor, page `url_slug`, `network_state` `/api/scan/products`) + 3 no-check rows (`test_qa5_03_full_flow_...`) | State `resolved`, `resolved_plan_hash == plan_hash`, runs = 1 (scan only), find-run cases = 0, audit `checklist.resolve.from_map`, docs `source: scan`, crop artifact id is the real artifact, `unresolved_rows == []`, scan state `done`, 26 elements, bytes to model carry 0 markers | all as expected; 0 markers in bytes of every batch | PASS |
| QA5-04 | Biên | 4 | One row described by hand (role+name, no code) next to a mapped row (`test_qa5_04_...`) | `analyzed`; mapped row has scan doc, hand row has none; still 1 run, 0 find runs | as expected | PASS |
| QA5-04b | Đường lỗi | 2 | Answer carries a code the map does not have (`e_abcdef12`) (`test_qa5_04b_...`) | Row becomes manual with `target_missing`, not counted in `unresolved_rows` | as expected | PASS |
| QA5-05 | Happy | 6 (route) | `GET /checklists/{id}/page-map` after QA5-03 flow (`test_qa5_05_...`) | 200; 26 elements, 9 requests; no `locator`/`box`/`facts`/`getBy`; marker count 0; crop artifact ids are real ids | 0 markers in 16017 bytes; ids match | PASS |
| QA5-06 | Happy | 3 | Render `score` specs from the real map with `expand` for the "Đăng ký nhận tin" button: viewport_visible, text_present (right text), text_present (wrong text), each for 2 viewports; same plan on `/scan-changed` dup/gone/hidden (`test_qa5_06_generate_...`) | 12 specs written, locator string comes from the map, guard `AUTOAT_TARGET_UNRESOLVED` and `AUTOAT_ASSERTED` present | 12 specs in `real-run/specs/` | PASS |
| QA5-07a | Happy | 3 | Chromium on `/scan`, passing rows (viewport_visible, text_present) | `classify_test` = `pass` at desktop and mobile | `pass` x4 | PASS |
| QA5-07b | Happy | 3 | Chromium on `/scan`, wrong text | `fail` | `fail / assertion_failed` x2 | PASS |
| QA5-07c | Hồi quy | 10 | Chromium on `/scan-changed?mode=dup` (2 buttons same name) | `error / target_unresolved`, never `pass` | `error / target_unresolved` x2 | PASS |
| QA5-07d | Hồi quy | 10 | `/scan-changed?mode=gone` | `error / target_unresolved` | `error / target_unresolved` x2 | PASS |
| QA5-07e | Hồi quy | 10 | `/scan-changed?mode=hidden` | not `pass` | `error / target_unresolved` x2 (Playwright role queries do not see a `display:none` button, so count is 0) | PASS |
| QA5-08 | Hồi quy | 6 | Count markers in every output file of the 12 score runs | 0 | 0 | PASS |
| QA5-09 | Biên | 3 | Each case ran exactly its one test at both viewports (6 params) | one test each | as expected | PASS |
| QA5-10 | Hồi quy | D16 | Existing tests: `test_reviewer_and_outsider_cannot_edit` (analysis_routes), `test_a_reviewer_reads_what_a_contributor_uploaded_but_cannot_upload`, `test_a_viewer_reads_the_checklist_with_every_capability_off` (routes), `test_nobody_who_made_the_plan_may_approve_it`, `test_the_viewer_block_and_the_list_carry_the_mode_off_and_on` (runs_routes) | pass | 5 passed | PASS |
| QA5-11 | Hồi quy | all | Lane A (analyzer, map, scan, scan_qa4, scan_qa5, execution, phase5_qa, page, renderer) | green | 308 passed, 3 xfailed (the F-QA4 marks of phase 4) | PASS |
| QA5-12 | Hồi quy | all | Lane B `test_checklist_analysis_routes.py` | green | 108 passed in 276 s, 0 skip | PASS |
| QA5-13 | Hồi quy | all | Lane C resolve + routes + runs_routes | green | 106 passed in 105 s, 0 skip | PASS |
| QA5-14 | Hồi quy | phase5_qa:210 | `test_qa_resolve_specs_hold_no_scoring_assertion_and_score_specs_do` after the one-line change `page-` to `scan-` | green | passed (inside lane A and alone) | PASS |
| QA5-15 | Hồi quy | graph | `hgraph check`, `ruff check .`, `tsc --noEmit` | exit 0 | exit 0 / All checks passed / exit 0 | PASS |

Stress test: không cần — phase 5 adds no loop over a large set, no unindexed query, no mass job,
no endpoint expected to be hit densely and no change of transaction or lock scope; the 200
element / 40 request ceilings were measured in phase 4 (S21).
