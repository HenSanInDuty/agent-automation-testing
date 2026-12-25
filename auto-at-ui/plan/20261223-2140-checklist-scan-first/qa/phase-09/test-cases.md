# Phase 9 test cases (QA run 1, 2026-12-25)

Automation: group "data requests, new checks and the scan in the approval (phase 9)" in `workers/playwright/src/checklist-dashboard.spec.ts` (8 tests x 2 widths = 16), `checklist-scan.test.ts` and `checklist-review-rules.test.ts` (unit). All cases below ran through them.

| ID | Group | Criterion | Expected | Evidence | Result |
|---|---|---|---|---|---|
| T1 | Happy | network row, checklist with map, no search yet | request chosen from map, grouped, no search needed | phase 9 group 16/16 (1280+390) | PASS |
| T2 | Happy | api_text_match: request then field | field list from chosen request; save keeps settings | same | PASS |
| T3 | Edge | change request | `field` cleared, save blocked with "Fill in: ..." | same + unit `withRequest` | PASS |
| T4 | Happy | four new kinds read, choose, edit, save | sentences in table and sheet; missing param blocks save with reason | same + unit vs PARAM_RULES copy | PASS |
| T5 | Privacy | marker value in extra keys of map and requests | no marker string in DOM: table, sheets, approval, results | same (innerHTML only, not network) | PASS |
| T6 | Happy | approval box scan sentence | line with map, absent without map | same + unit `approvalSummary` | PASS |
| T7 | Happy | results: scanned row `target_unresolved` | "The element on the page changed since the scan"; hand row keeps old sentence | same | PASS |
| T8 | Error | map absent (old checklist) | list from search, else typed box | same | PASS |
| T9 | Regression | `page scan` + `element pictures` groups, both widths | pass | 68 passed | PASS |
| T10 | Regression | checklist-upload.spec.ts | pass | 60 passed | PASS |
| T11 | Unit | `npm test` | 0 fail | 362/362 | PASS |
| T12 | Static | typecheck, lint | exit 0 | exit 0, exit 0 | PASS |
| T13 | Graph | `hgraph check --changed` | clean | exit 1, only known false positive `uncovered-changed` for tracked uncommitted files | PASS (known) |

Stress test: not needed, dashboard rendering only, request list capped at 40 by the map.
