# Checklist usability fix: QA report

Date: 2026-12-02. Scope: `decision.md` D1 to D17, built from `spec.md`. The table shows the state after D17 (safety rule 2 for AI tasks); the sections below it describe the work in the order it happened. Everything is uncommitted on `develop`.

All screen checks ran against a mocked control plane (own `next dev` on port 3108 wired to a dead API address). Nothing was run against the local stack's data, a real control plane or a real website.

## Results

| Check | Result | Before this work |
|---|---|---|
| Dashboard unit tests (`node --experimental-strip-types --test`) | 227 passed, 0 failed, 0 skipped | 112 |
| Dashboard `tsc --noEmit`, `eslint .` | exit 0, exit 0 | exit 0 |
| Playwright `checklist-dashboard.spec.ts` | 150 passed | 81 across the three specs |
| Playwright `checklist-upload.spec.ts` + `checklist-upload-qa.spec.ts` | 86 passed | |
| Three checklist specs together | 236 passed, 0 failed, 0 skipped (2026-12-02, in chunks) | 81 |
| Playwright `vision-dashboard.spec.ts` (`vision-dashboard.tsx` changed) | 88 passed | 88 |
| Worker `tsc --noEmit`, eslint on the specs and the mock | exit 0, exit 0 | |
| Backend pytest, every checklist test (`pytest tests -k checklist`) | 959 passed, 0 failed, 2 skipped (neither is a database test: `claude -p` is Linux-only; `CHECKLIST_SAMPLE_XLSX` is not set), 2 xfailed | |
| `ruff check` on the changed Python files | clean | |
| `hgraph check` | clean | |

`uv run ruff check .` over the whole repo still exits 1 because of one line that this work did not touch: `benchmark/vision/accuracy/run.py:292` (E501).

The vision spec was last run in the D16 second pass (88 passed). After that run two sentences of the approve dialog changed (see the end of the D16 section); the 34 approval tests of the dashboard spec were run again after it and passed, the other specs were not.

## Safety tests (all pass at 1280x720 and 390x844)

- Opening the checklist page in any state sends no POST and no PUT.
- Planning with the "also look on the page" box unticked sends no `POST /resolve`; with it ticked, exactly one, and only when the open page sees planning finish.
- A tick from another requester, a tick older than 30 minutes, and a cold load with a stored tick start nothing.
- A refused planning request leaves no tick.
- The approve dialog converges after a 409 `unresolved_rows` and after a 422 `accept_unresolved_invalid`.

## Review

Four reviewers (two looked at the real screens through the harness, one read for safety, one for correctness): 49 findings, 8 must fix, 19 should fix, 22 notes. 27 were fixed, none rejected. The safety review found no must-fix.

Partly done or left open:

| Finding | State |
|---|---|
| VB-03: unsaved changes are lost on the browser Back button | Open. Links inside the app and closing or reloading the tab ask first; Back does not. |
| VB-02: a refusal can be out of sight | Minimum done: a toast plus the alert under the card. The refusal is not repeated next to the button that caused it. |
| VB-01: the approve dialog opened scrolled to its end | Minimum done: it no longer scrolls on open. Header and footer are not fixed in place. |
| C-07: checkbox hints are not tied to their checkbox for screen readers | Open. The component lives in the shared `components/agent-ui.tsx`, outside this plan. |

## Two late changes after the final check

1. The independent final check failed one test: "editing a class answers within 200 ms" measured 357 to 404 ms on its first run against a freshly started dev server (4 of 6 repeats passed). Cause: every edit redrew all 196 rows of the plan table. Fix: `DataTable` takes an optional `rowDeps` and redraws a row only when its own data changes; `ReviewTable` reads its in-row handlers through a ref. After the fix the test passed 8 of 8 on cold servers. Two reviewers then tried to break it (code reading, and 56 browser scenarios at both sizes) and could not. The comparator has unit tests (`data-table.test.ts`), and a new spec, "rows keep every edit and every tick when other rows change", covers consecutive edits and ticks on different rows. That spec was not run against the code before the fix, so there is no proof it would have failed there.
2. Found during that attack: ticked rows lost their tick when an edit elsewhere was taken back by hand. The selection now lives in the page and is cleared only on a filter change, a save and a discard; it also survives a visit to the Results tab.

## Screenshots

`qa/screens/`: 55 pictures, the 25 screens of `spec.md` 7.2 at 1280x720 (`d-`) and 390x844 (`m-`), viewport-sized. Request logs are beside them in `qa/screens/requests/`.

## Not tested

- The real control plane with the new screens: what `GET /resolve` and `GET /results` return mid-run, real planning, a real find-the-elements run, a real checklist run, the filled xlsx.
- The owner's 201-row checklist. The mock has 196 rows with English placeholder text.
- A production build of the dashboard for timing. The 200 ms test runs on `next dev`.
- Browsers other than headless Chromium, touch input, a screen reader.
- Focus return after the Leave, Save and Discard confirm dialogs.

## D16: one person may approve

Decision D16 (2026-12-02): the second-approver rule is a setting, off by default. Tested against the mock, which now has `secondPerson`: `not_required` (default, `second_person_required: false` in every viewer block and in the list answer), `required` (true in both; POST /decision for an author answers 409 `reviewer_is_author`), `absent` (an older server: fields left out, refusal applies).

Counts (three checklist specs, `--workers=2`, port 3108 harness config): 218 total, 218 passed, 0 failed, 0 skipped. Before D16: 190. Added 28 = 14 tests at two sizes. `tsc --noEmit` and eslint on the four files: clean.

Existing strict tests kept, turned on with `secondPerson = "required"` (nothing deleted or loosened): the author hand-over card, reviewer_is_author refusal, approver locked rows and the save-and-give-up dialog, the plan dialog author warning, the plan dialog "second person" sentence, the list next step and upload dialog sentences. Without the switch these 4 dashboard tests (8 runs) failed, as expected, in the first run.

New tests ("D16 ..." in checklist-dashboard.spec.ts and checklist-upload.spec.ts): a author sees the approve card (self line, "Approve plan", no hand-over, no Copy link); b1 Approve only sends one POST /decision with the current plan hash, page moves to step 5, no run; b2 Approve and run sends the decision then exactly one POST /runs; opening the page sends no POST or PUT; c nobody is told about becoming an author (no dialog, no bar warning, no plan dialog warning, rows not locked in state resolved, approver and author); c2 approved-state save dialog without "second person"; d wording in both modes (journey caption, list next step, list description, upload dialog, plan dialog sentence, Results empty text, list empty text); e older server behaves as strict; e2 strict author gets the hand-over; f a role that cannot approve gets the waiting card in both modes, and the default sentence has no "who did not prepare this plan"; g the mock does not refuse an author in default mode.

Screens (harness, qa/screens/d-26..d-34 and m-26..m-34): 26 author approve card, 27 approve dialog opened by an author, 28 upload dialog default, 29 list default, 30 strict author hand-over, 31 upload strict, 32 list strict, 33 older server author, 34 reviewer default. Seen at 1280x720: 26 shows "You prepared this plan yourself..." and the blue "Approve plan" button, journey caption "You or a reviewer", no Copy link; 27 shows the approve dialog with "Approve only" and "Approve and run the checks"; 28 shows "The plan has to be approved before the checks run."; 29 shows "Approve the plan" as the next step of the waiting row; 33 shows the hand-over card. 390x844 card (m-26) fits without overflow. Harness scenes without `mode` are strict; new scenes resolved-self, resolved-self-clean, resolved-self-old-server, resolved-reviewer-default, resolved-viewer-default, approved-default, parsed-default, list-default, list-empty-default, list-strict, list-old-server, upload-default, upload-strict. Plan: harness/plans/d16-one-person.json.

Second pass (after the developer fixed R-1 and R-2): R-1 (after a 409 reviewer_is_author the screens switch to the hand-over card) and R-2 (default-mode card (c) says "Copy link for an approver", no "second person" in the link toast) are fixed in the app; the tests passed unchanged. Final counts: dashboard unit tests 218/218 (0 failed, 0 skipped); dashboard tsc 0 and lint 0; playwright tsc 0 and eslint 0. Playwright, port 3108 harness config: checklist-dashboard.spec.ts 132 = 65 (390x844) + 66 passed and 1 failed in one 1280x720 chunk; checklist-upload and upload-qa 86/86; total 218, with 1 flaky failure. The failure is "settings link target > /agent?settings=vision" at the end of a long run, a dev-server stall on the cold /agent page (page crashed in one run, timeout in another); it is unrelated to D16 and passes when run alone. vision-dashboard.spec.ts: 88 passed, 0 failed. The first full run of all three specs hit the 9 minute shell limit, so the specs were run in chunks. No screen changed, so no screenshot was retaken.

Final run after the second pass (2026-12-02 08:53, one command): the three checklist specs 218 passed, 0 failed, so the settings-link failure of the second pass did not come back. Backend: 810 passed (see the table).

Changed after that run: in the approve dialog, when a second person is not needed, the sentence under the rows that were not found now reads "You can cancel and fix them first." (or "Someone who can edit the plan can fix them first." for a role that cannot edit) instead of "The author can fix them first."; and while the box is unticked a line says why the approve buttons are off ("Tick the box to approve with these rows, or cancel and fix them first."). Unit tests 218 passed; the 34 Playwright tests whose name contains "approv" passed after the change. The screenshots d-27 and m-27 were taken before it and still show the old sentence.

Not tested: the real backend together with the screens (the screens were tested against the mock, the backend by its own tests); a real approval on any stack.

## D17: safety rule 2

Decision D17 (2026-12-02): the dashboard mirrors rule 2 (what the task asks, not the names in it). Tested against the mock only; nothing was run against a real backend, Claude, the bridge or a real site.

Counts (three checklist specs, `--workers=2`, port 3108 config, run in three chunks): 236 total, 236 passed, 0 failed, 0 skipped (dashboard 1280x720 73, dashboard 390x844 and unsized 77, upload and upload-qa 86). Before: 218. Added 18 = 9 tests at two sizes. `tsc --noEmit` exit 0; eslint on the four spec and mock files exit 0. Outputs: `qa/d17-full1.txt`, `d17-full2.txt`, `d17-full3.txt`.

Mock (`fixtures/checklist-api-mock.ts`): `PUT /rows` answers 422 `plan_rejected`, reason `agent_task_mutating` for an agent task that the fixture's vectors list as refused (`ruleRefusal`: exact lookup in `packages/contracts/fixtures/checklist-agent-task-rule.json`; any task the fixture does not list is accepted, the mock does not run the rule). `modelPlan` now gives By-hand rows four reasons: design_comparison (10), agent_task_mutating (rows 30, 60, 90, 120, 150, 180), needs_account (40, 80, 160), low_confidence (unchanged). Other counts did not change for any test.

New tests (`checklist-dashboard.spec.ts`, "D17 ..."): a (filter shows the rows of one reason, "Showing 6 of 196 rows", ticks cleared when the filter changes, Clear filters resets), a2 (no filter when no row is By hand), b (bulk to AI suggestion: 5 rows get `Check on the page, at "Item N": Content of item N`, row 60 whose text asks to press "Đăng Ký" is left out and the bar says so, the PUT body carries the five tasks and not row 60), b2 (a double quote in the item becomes an apostrophe), c (Register an account: the planGap sentence with the word and the fix, also in the footer; Save disabled; the quoted look-only form removes it, Save enabled and sent), d (looking verb with an unquoted button name accepted; a Click task and a Vietnamese look-only task checked), d2 (password= refused inside quotes), e (no sideways scroll with the filter, the ticked rows, the skipped notice and the sheet), f (the mock's 422).

Screens (harness scene `analyzed-d17`, plan `harness/plans/d17-safety-rule-2.json`; viewport pictures, looked at): `qa/screens/d-35`/`m-35` filter set to the safety rule with 6 rows ticked, `d-36`/`m-36` the bar after the bulk change (5 changed, 1 left out, notice), `d-37`/`m-37` the row sheet with Register an account and its explanation. Request logs in `qa/screens/requests/*d17*`; WIDTH lines show no sideways scroll.

Seen on the pictures: at 390x844 the "1 row was left as it is" notice sits behind the floating unsaved-changes bar at the scroll position of m-36 (it is reachable by scrolling; not a failure).

### D17 second pass (after the red-team fixes, 114 vectors, rule changed)

Counts, same config and port 3108, chunks: dashboard 1280x720 76 passed, dashboard 390x844 74 passed (150 total), upload and upload-qa 86 passed. Total 236 passed, 0 failed, 0 skipped. No test needed a change; the earlier tests pass unchanged (no application bug was open from the first pass). `workers/playwright`: `tsc --noEmit` exit 0; eslint on the three specs and the mock exit 0. `apps/dashboard`: `tsc --noEmit` exit 0, `eslint .` exit 0, `npm test` 227 tests, 227 pass, 0 fail. Outputs: `qa/d17b-dash-1280.txt`, `d17b-dash-390.txt`, `d17b-upload.txt`, `d17b-unit.txt`. An earlier single run of the dashboard spec hit my 560 s limit at 134/150 with no failure; it was redone in two chunks. Port 3108 is not listening. The browser tests still use the mock, which does not run rule 2 itself, so the new wording (RT-8, RT-11) is covered by the developers' unit tests, not by new browser tests.

Not tested: a real backend (plan_problem on the server, the 422 from the real route), Claude planning with prompt v2, the real 201-row checklist, the other word-list entries in the browser (the unit tests of the developers cover all 54 vectors), the keyboard-only use of the new select, a screen reader.

### D17 third pass (sentences reworded after the red team, RT-11)

The sentences about a refused AI task were reworded: they now say the task "can be read as asking the AI agent to do more than look" instead of "asks the AI agent to do something it may not do" (By hand filter label: "where the AI task could ask for more than looking"; the password= sentence no longer claims an action; the bulk advice ends "reword its task"). Four assertions in `checklist-dashboard.spec.ts` followed (filter option label, `gapSentence`, the bulk "1 row was left as it is" sentence, and D17 d2 which now pins the exact password= sentence and also checks the "can be read as" wording is absent). Same matcher strength; no test weakened or deleted. The mock prompt_version is now `checklist-analysis-v2` (no spec depended on v1).

Counts (three checklist specs, `--workers=2`, port 3108 config, chunks): 236 total, 236 passed, 0 failed, 0 skipped (dashboard 1280x720 73, dashboard 390x844 and unsized 77, upload and upload-qa 86). `tsc --noEmit` exit 0; eslint on three specs and the mock exit 0. Outputs: `qa/d17c-dash-1280.txt`, `d17c-dash-390.txt`, `d17c-upload.txt`. Two earlier attempts with `--shard` hit the 540 s limit (shard does not split this file) and were discarded.

Screens `d-37-d17-sheet-refused-task.png` and `m-37-d17-sheet-refused-task.png` retaken (harness plan d17-safety-rule-2, entry c) and looked at: the field message and the footer both read "The task contains "register", which can be read as asking the AI agent to do more than look (...)". Port 3108 is not listening.
