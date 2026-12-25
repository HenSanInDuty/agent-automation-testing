# Phase 7 test cases (QA r1)

Environment: harness `next dev` on 3108, upstream dead (127.0.0.1:9), API = `checklist-api-mock.ts`. All results are from my own re-run (output in `reports/phase-07/qa-run-*.txt`).

| ID | Group | Case | Expected | Actual | Result |
|---|---|---|---|---|---|
| T1 | Happy | Plan dialog: one box "Scan the page first", ticked, sends `read_page: true` (spec "page scan: the box is ticked by default...") | one box, true | as expected, both widths | PASS |
| T2 | Boundary | Untick: sends `read_page: false`, line says page not read | false | as expected | PASS |
| T3 | Happy | Upload dialog: one box, true/false sent (checklist-upload.spec, 60 tests) | one box | 60 passed | PASS |
| T4 | Happy | Scan line state running | "Scanning the page... desktop done, mobile in progress." | as expected | PASS |
| T5 | Happy | Scan done (counts + time) | counts and time | as expected | PASS |
| T6 | Boundary | Partial (one screen) | partial text | as expected | PASS |
| T7 | Error | Failed: timeout, load_failed, too_large | one line per reason | as expected | PASS |
| T8 | Error | Site not allowed | line | as expected | PASS |
| T9 | Boundary | Scanning turned off on server | line | as expected | PASS |
| T10 | Boundary | User chose not to scan | line | as expected | PASS |
| T11 | Boundary | Empty map (0 elements) | line | as expected | PASS |
| T12 | Happy | resolved + map: "Check the N uncertain rows, then approve" (shot resolved-1280) | N=2 | seen | PASS |
| T13 | Happy | analyzed + map: "Find the other N elements" (shot analyzed-390) | N=2 | seen | PASS |
| T14 | Regression | No map (old server, scan none): same cards/buttons/words | deep-equal old | spec x2 widths + unit test | PASS |
| T15 | Regression | Opening a page in analyzed, planning ends, replan, save: no search starts; old sessionStorage tick ignored | no find request | 4 "no search starts by itself" specs pass | PASS |
| T16 | Boundary | 150-row variant, 390 and 1280, no overflow | no horizontal overflow | `noOverflow` checks pass | PASS |
| T17 | Static | grep `findAfterPlan`, `find-after-plan`, `rememberFindAfterPlan`, `findWords.box` | none in product code | only a negative storage test, a spec constant for the old key, and `pageReadWords.boxHint` (the new single box hint) | PASS (note) |
| T18 | Unit | `npm test` | all pass | 339/339 | PASS |
| T19 | Static | dashboard typecheck, lint; worker `tsc --noEmit` | clean | clean, exit 0 | PASS |
| T20 | Regression | Whole `checklist-dashboard.spec.ts` | pass | 109 (1280) + 110 (390) + 3 (no viewport) = 222 passed | PASS |
| T21 | Gate | `hgraph check --changed` | exit 0 | exit 1, only known false positive | see report |
| T22 | Visual | Shots 1280 and 390: dialog, analyzed, resolved | no clipping | seen, clean | PASS |

Stress test: not needed. No loop on a big set, no new query, no lock; the 150-row variant is covered by T16.
