# Phase 8 QA r1: test cases

All run on the harness (next dev 3108, mock API), each at 1280 and 390 (30 runs = 15 tests x 2). Output: `reports/phase-08/qa-run-new.txt`, `qa-run-results.txt`.

| ID | Group | Case (spec test in group "element pictures and the picker") | Expected | Result |
|---|---|---|---|---|
| T1 | Happy | matched rows show a picture per screen, lazy, alt, design size, 150 rows | no horizontal scroll, all img have alt | PASS (both widths) |
| T2 | Boundary | desktop-only check / unmatched row | one picture / words only | PASS |
| T3 | State | element on one screen | dashed labelled box | PASS |
| T4 | Error | picture 404 | element name as text | PASS |
| T5 | Regression | checklist without page map (old) | no pictures, no new badges | PASS |
| T6 | Happy | Needs a look filter | unsure+unbound rows; card number = rows shown | PASS |
| T7 | Happy | pick another element and save | only PUT /rows, no resolve call, stays resolved | PASS |
| T8 | Happy | search by part of name, case blind | found | PASS |
| T9 | Happy | hand-typing drops element, card offers search | yes | PASS |
| T10 | Happy | typing clears pick / picking clears typed | yes | PASS |
| T11 | Boundary | several elements per row | one picker each, independent | PASS |
| T12 | Error | read-only (cannot edit) | chosen element + pictures, disabled | PASS |
| T13 | State | empty map | empty state, hand fields open | PASS |
| T14 | Keyboard | arrows, Space, Tab out | works | PASS |
| T15 | Regression | Results screen screenshots (shared dialog) | still shown | PASS |
| R1 | Regression | grep `Results|screenshot|matrix` (40 runs incl. above) | pass | PASS (40 passed) |
| U1 | Unit | `npm test` | 354 pass | PASS |
| U2 | Static | typecheck, lint | exit 0 | PASS |
| V1 | Visual | review-table 1280 vs mockup | two crops, caption under, badge above | PASS |
| V2 | Visual | review-table 390 | stacked, crops side by side | PASS |
| V3 | Visual | row-picker 1280 / 390 | 3 radio cards, both crops, best guess, search | PASS |
| V4 | Visual | row-picker-locked 390 | disabled radio, notice | PASS |
| G1 | Graph | hgraph check --changed | no new-file/drift | PASS with known false positive (exit 1, see report) |
