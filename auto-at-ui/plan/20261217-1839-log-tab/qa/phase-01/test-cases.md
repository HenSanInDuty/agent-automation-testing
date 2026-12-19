# Phase 1 (log-tab): test cases

Scope: AC 7 of the plan (a failed Vision session or run shows its cause in plain words, from DB data). Spec: `workers/playwright/src/vision-stop-reasons.spec.ts` (35 tests). Unit tests of the developer: `apps/dashboard/app/components/vision-provider-model.test.ts`. Pictures: this folder.

Run: Playwright through `harness.config.cjs` (private `next dev` on 3108, control plane = dead port 127.0.0.1:9, all `/api/v1` mocked with `page.route`). Result of the last run: `playwright-run3.txt` (35 passed).
Mocked session: `state=unavailable`, `safe_failure_reason=<code>`, `result.completion_reason=null`, 2 completed operations. Page: `/agent?vision=<id>`.

| ID | Group | Precondition / input | Steps | Expected | Actual | Result |
|---|---|---|---|---|---|---|
| TC-01 | Happy, translated before | reason `model_output_invalid`, light | open session | line shows "The Vision model returned an invalid response or coordinates." ; no "Check the exploration report" | as expected (session-translated-before-light.png) | PASS |
| TC-02 | Happy, translated before | `model_output_invalid`, dark | same, `localStorage.theme=dark` | same text, `<html class=dark>` | as expected (...-dark.png) | PASS |
| TC-03 | Happy, translated before | `worker_state_unavailable`, light and dark | same | "The browser session was interrupted and cannot be resumed." | as expected (translated-before-2 light/dark) | PASS (x2) |
| TC-04 | Newly translated | `unsafe_replay`, light and dark | same | sentence about going back to an earlier page / not safe to repeat; header "Exploration stopped" | "Exploration ended with incomplete coverage because going back to an earlier page would have meant repeating an action that is not safe to repeat. Earlier evidence is saved." | PASS (x2) |
| TC-05 | Newly translated | `visual_exploration_unavailable`, light and dark | same | "unexpected error, or because the session was interrupted" | as expected | PASS (x2) |
| TC-06 | Legacy free text | `vision model is unavailable`, light and dark | same | "the Vision model returned no usable action" | as expected | PASS (x2) |
| TC-07 | Unknown code (mock) | `future_mock_code_xyz`, light and dark | same | formatted code "future mock code xyz", no generic sentence | as expected | PASS (x2) |
| TC-08 | All new codes | 12 values: capture_or_action_failed, download_unsupported, operation_unavailable, settle_timeout, state_changed_during_prepare, unsafe_replay, visual_exploration_unavailable, worker_result_mismatch, 3 legacy strings (invalid action, invalid candidate batch, "visual exploration is unavailable"), `observed` | one test per value | own key phrase shown; no old sentence | 12/12 | PASS |
| TC-09 | Path | reason only in `result.completion_reason` (session reason null) = `unsafe_replay` | open | translated line | as expected | PASS |
| TC-10 | Boundary, blank | reason `"   "` | open | "Exploration stopped. No reason was recorded."; no old sentence | as expected | PASS |
| TC-11 | Boundary, very long | reason = 10 000 x "x" | open | 80 chars shown, not 81 | as expected | PASS |
| TC-12 | Boundary, Vietnamese | `mã_lỗi_mới_không_xác_định` | open | "mã lỗi mới không xác định" | as expected | PASS |
| TC-13 | Regression | session `completed`, no reason | open | no "Exploration stopped" | as expected | PASS |
| TC-14 | Bug repro (old behaviour) | HEAD code | `git show HEAD:...vision-live-screen.tsx` and old model through `codes-check.mts` | HEAD has the generic sentence; HEAD model has no text for the 13 codes | HEAD sentence count 1 (now 0); old model: `old_without_text=13` of 41 | PASS (derived, see report) |
| TC-15 | DB set | the 41 values of sql-samples.txt section 6, parsed from the file | `codes-check.mts` calls `visionStopMessage` on each | non-empty text for all 41; none contains the old sentence | `total=41 empty_now=0 generic_now=0` (`codes-check-output.txt`) | PASS |
| TC-16 | Unknown / null input | mock code, `null`, `undefined`, `""`, `"  "` | `codes-check.mts` | formatted code; `undefined` x4 | as expected | PASS |
| TC-17 | Run failed (step) | run `bcce52b1`, status failed, `terminal_summary` "Browser step failed: expect_text.", light and dark | open `/runs/<id>` | heading, Failed badge, "Terminal summary: Browser step failed: expect_text." | as expected (run-failed-step light/dark) | PASS (x2) |
| TC-18 | Run failed (Playwright) | run `6fe41d0f`, "Playwright Test reported a failure." | same | cause line visible | as expected | PASS (x2) |
| TC-19 | Run errored | run `cd095b5b`, "Generated source blocked by execution policy." | same | Errored badge and cause line | as expected | PASS (x2) |
| TC-20 | Regression, unit | whole dashboard suite | `npm test` | 256 pass, 0 fail | 256/256 | PASS |
| TC-21 | Regression, static | tsc, eslint (apps/dashboard) | `npx tsc --noEmit`, `npx eslint .` | exit 0 | 0 and 0 | PASS |
| TC-22 | Error path | dependency dead: dev server has control plane at 127.0.0.1:9 | one unmocked `GET /vision/explorations/<id>` hit the dead port while a test tore down | request refused (ECONNREFUSED), not served by a real API | seen once in the log, no test failed | PASS (observation) |

Not run: see test-report.md ("Chưa test được").
