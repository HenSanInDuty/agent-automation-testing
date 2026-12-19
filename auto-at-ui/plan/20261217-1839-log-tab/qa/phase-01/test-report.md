# Phase 1 (log-tab) QA report

## Environment
- Dashboard `next dev` on port 3108 started and stopped by Playwright (config `harness.config.cjs`); control plane upstream `127.0.0.1:9` (dead). All `/api/v1` calls answered by `page.route`. No stack container, no localhost:1000, no real API touched. Port 3108 had no listener after the runs.
- Chromium of the repo's Playwright, viewport 1280x900 (sessions) and 1280x800 (runs). Theme switched with `localStorage.theme` (next-themes), asserted by the `dark` class on `<html>`.
- Product code state: dirty tree (`vision-provider-model.ts`, `.test.ts`, `vision-live-screen.tsx`). The developer changed two sentences at 20:15:32 while my first run was in progress (`unsafe_replay` and `invalid candidate batch`); I re-ran everything after the file stopped changing. All results and pictures below are from the final run.

## Results
| Check | Command | Result |
|---|---|---|
| Playwright spec | `node node_modules/@playwright/test/cli.js test --config ../../plan/20261217-1839-log-tab/qa/phase-01/harness.config.cjs` (in workers/playwright) | `35 passed (1.0m)`, exit 0 (`playwright-run3.txt`). Earlier run on the previous sentence version also 35 passed (then re-run after the edit; one expectation of mine updated to the new sentence). |
| Unit | `npm test` (apps/dashboard) | `tests 256 / pass 256 / fail 0` (`npm-test-output.txt`) |
| tsc, eslint | `npx tsc --noEmit`, `npx eslint .` | exit 0, exit 0 |
| DB code set | `node --experimental-strip-types codes-check.mts` | `SUMMARY total=41 empty_now=0 generic_now=0 old_without_text=13` (`codes-check-output.txt`) |
| hgraph | `hgraph check` | exit 0, "Không có vấn đề." |
| hgraph | `hgraph check --changed` | exit 1, see "Graph gate" |

Manual run of the code set: the 41 values are parsed from `reports/phase-01/sql-samples.txt` section 6 (41 unique). Every one gives a non-empty line; none contains "Check the exploration report". 13 of them had no text in HEAD's model (`OLD:none` in the output); `observed` stays the formatted code "observed" by design (edge status, not a stop cause); the other 12 now have stop copy.

Unknown/odd input: mock `future_mock_code_xyz` gives "future mock code xyz"; `null`, `undefined`, `""`, `"  "` give `undefined` from the function, and the live screen shows "Exploration stopped. No reason was recorded." for a whitespace reason (empty string is not "stopped" at all, same as before).

## Pictures (all 18 opened and looked at; folder `qa/phase-01/`)
Session pages (Agent workspace, Vision Agent tab; amber "EXPLORATION STOPPED" box on the Website panel; the 1x1 mock frame shows as a white column; the round "N" bottom-left is the Next dev indicator):
1. `session-translated-before-light.png` — `model_output_invalid`: box reads "The Vision model returned an invalid response or coordinates. No action was taken from that response." then "Step 2: Click / Performed". Text fully visible, two lines, no overlap.
2. `session-translated-before-dark.png` — same text; dark panel, amber left border, white text readable, contrast fine.
3. `session-translated-before-2-light.png` — `worker_state_unavailable`: "The browser session was interrupted and cannot be resumed. The last saved screen is shown. Use Reload to start a new session; previous evidence is preserved." Readable.
4. `session-translated-before-2-dark.png` — same, dark, readable.
5. `session-new-unsafe-replay-light.png` — "Exploration ended with incomplete coverage because going back to an earlier page would have meant repeating an action that is not safe to repeat. Earlier evidence is saved." Three lines; "Show action" button sits on the right without covering text.
6. `session-new-unsafe-replay-dark.png` — same, dark, readable.
7. `session-new-visual-unavailable-light.png` — `visual_exploration_unavailable`: "Exploration stopped by an unexpected error, or because the session was interrupted while it was running. No more specific cause was recorded. Earlier evidence is saved; reload to start a new session." Readable.
8. `session-new-visual-unavailable-dark.png` — same, dark.
9. `session-legacy-model-unavailable-light.png` — legacy string "vision model is unavailable": "Exploration stopped because the Vision model returned no usable action. This session was recorded by an older version."
10. `session-legacy-model-unavailable-dark.png` — same, dark.
11. `session-unknown-code-light.png` — mock `future_mock_code_xyz`: one muted line "future mock code xyz" (formatted code), no sentence, no old generic text.
12. `session-unknown-code-dark.png` — same, dark.
Run pages (`/runs/<id>`, header, status badge, 8 info cards):
13. `run-failed-step-light.png` — "Run bcce52b1", red "Failed" badge, card "Terminal summary: Browser step failed: expect_text." under the cards; tabs Overview/Evidence/Activity, "What ran" below.
14. `run-failed-step-dark.png` — same, dark; readable.
15. `run-failed-playwright-light.png` — "Run 6fe41d0f", Failed, "Terminal summary: Playwright Test reported a failure."
16. `run-failed-playwright-dark.png` — same, dark.
17. `run-errored-policy-light.png` — "Run cd095b5b", red "Errored" badge, "Terminal summary: Generated source blocked by execution policy."
18. `run-errored-policy-dark.png` — same, dark.
The first set of pictures I viewed before the developer's edit; after the edit all 11 session pictures that changed on disk were re-opened (the 6 run pictures were byte-identical across runs).

## Findings (not blocking)
- UI wording: the box header already says "EXPLORATION STOPPED" and most new sentences start again with "Exploration stopped because ...". Redundant but the same pattern as existing copy (`image_delivery_auth_required`). Cosmetic.
- `vision-result-summary.tsx:30` still passes `visionFailureMessage` to the report note, so the "Exploration report" note shows the formatted code ("unsafe replay") for the new codes while the live screen shows the sentence. Developer already listed this as an open item; not covered by AC 7 as written; not tested.
- Run page shows only the coarse `terminal_summary` (255 of 273 failed runs say "Playwright Test reported a failure."). That is the investigation's conclusion (a) plus a noted gap that needs a backend field. Confirmed the page shows what the API gives; the gap itself is not an AC failure.
- Frame of the mock is a 1x1 px PNG, so the screen area is blank white. Layout of the stop box is what was checked, not the frame.

## Bug reproduction (old behaviour)
I did not run the browser test against HEAD (would need touching product code or a second checkout). Evidence instead: HEAD `vision-live-screen.tsx` contains "Check the exploration report" (count 1; working tree 0); HEAD's model returns no text for 13 of the 41 values (`old_without_text=13`), and in HEAD the stop line fell back to that sentence whenever the text was missing. The Playwright cases for the 12 new codes assert the opposite (specific text, old sentence absent), so they would fail on HEAD. This is inference, not a run.

## Stress test
Stress test: không cần — change is a pure lookup and a text line; no loop over large sets, query, job, endpoint or lock.

## Graph gate
`hgraph check` exit 0. `hgraph check --changed` exit 1 listing: the 3 dashboard files (`vision-live-screen.tsx`, `vision-provider-model.ts`, `.test.ts`) and my `plan/.../qa/phase-01/harness.config.cjs`. For the 3 dashboard files this is the known false positive for uncommitted tracked files: `hgraph which` puts them in graph `vision-dashboard`. The harness config is a plan-folder helper (same as the existing checklist harness config, also not in any graph). I added my new spec with `hgraph add vision-dashboard workers/playwright/src/vision-stop-reasons.spec.ts` (changed `docs/graphs/vision-dashboard.md` and `docs/graphs/README.md`: the tool reported "tổng 43" files for that graph), which cleared that entry. The leader should confirm the remaining 4 lines are accepted as false positives; if not, they cannot be fixed by the developer.

## Chưa test được
- Real session/run data through the real API (no stack by instruction); wording is checked from mocks of the real DB values.
- Browser test on HEAD (see "Bug reproduction").
- Mobile width / long-reason wrapping on a real 390 px screen: not asked, only 1280 px shots.
- The result-report note (`vision-result-summary`) and timeline: not in phase scope.
- Whether each sentence matches the backend's meaning: not QA's scope here (leader compares per code, backend table is in `run-investigation.md`).

## Files
- `qa/phase-01/test-cases.md`, `qa/phase-01/test-report.md`
- Automation: `workers/playwright/src/vision-stop-reasons.spec.ts`, `qa/phase-01/harness.config.cjs`, `qa/phase-01/codes-check.mts`
- Outputs: `playwright-run3.txt`, `npm-test-output.txt`, `codes-check-output.txt`, 18 PNG
- Processes opened: Playwright-owned `next dev` on 3108 (exited with the run, no listener left); nothing else.

Đã test: 22 case (35 Playwright tests + 256 unit + script) — pass 22 / fail 0

QA VERDICT: PASS
