STATUS: DONE

# fe-developer r1: "Plan again with Claude" (dashboard)

CONTEXT_CHECK
- conventions: docs/code-standards.md (index to AGENTS.md); plan/20261201-2152-checklist-ux/decision.md (D3, D16, D17); no spec.md section was needed beyond decision.md
- graphs: checklist-dashboard (already covers the files; the new test file was added with `hgraph add`)
- blast radius: brief reported "not in index" for the folder; the work stays inside the dashboard checklist files and the mock

## Files changed and why
- apps/dashboard/app/checklist-types.ts: `AnalysisStatus.replan?: boolean` (absent = false).
- apps/dashboard/app/checklist-words.ts: `replanWords` (button, lock reasons, dialog title/counts/explanation, confirm, failure notice); `conflictWords.nothing_to_replan`. `checklist_running` already had words ("The checks are still running / Wait until they finish, then try again.") and is kept.
- apps/dashboard/app/checklist-review-model.ts: `canReplan`, `replanCounts`, `replanLock`, `replanFailure` (pure, tested); `lowConfidence` stays 0.6, comment rewritten (server now demotes only below 0.3; 0.3 to below 0.6 is kept and labelled "Claude was not sure"). The `low_confidence` reason words ("Claude was not sure how to check it", "where Claude was not sure") are still true for the rows demoted below 0.3, so they were not changed. No `checklist-analysis-v2` string existed in the dashboard.
- apps/dashboard/app/checklists/_components/plan-dialog.tsx: optional `replan` prop. Same dialog, same acknowledgement text, same "find the elements" box (unticked each time); with `replan` it shows the title, the counts and the explanation, and the confirm label "Send and plan again".
- apps/dashboard/app/checklists/_components/plan-overview.tsx, plan-tab.tsx: the button.
- apps/dashboard/app/checklists/[id]/page.tsx: opens the same dialog in "replan" mode; `plan(findAfterPlan, replan)` reuses `requestAnalysis` (same POST, new Idempotency-Key per confirm, via the existing `json(..., true)`); after the 202 the page enters the existing analyzing progress mode; reads GET /analysis in state `analyzed` to show the failure notice; guard so a FAILED planning never starts the automatic search even when the D3 box was ticked.
- workers/playwright/src/fixtures/checklist-api-mock.ts: replan behaviour (POST from analyzed/resolved/approved/done, 409 `checklist_running`/`nothing_to_replan`, failure with `failure_reason`, `replan` in answers, prompt_version v3). New state field `replan: { active, failWith, lastFailure }`.
- workers/playwright/src/checklist-dashboard.spec.ts: 6 new tests (12 runs, two viewports).
- apps/dashboard/app/checklist-replan.test.ts (new): 10 unit tests.

## Where the button is and why
In the header of the "What Claude planned" overview panel on the Plan tab (`PlanOverview` actions slot): a small outline button. It is about the whole plan and is not the step's primary action, so it does not compete with the one primary button of `next-step-card.tsx`; it sits next to the numbers it affects and scrolls with the plan. Visible only in analyzed/resolved/approved/done and only when `viewer.can_edit === true` (unknown viewer = not shown). Not shown in parsed, analyzing, running (running has no plan tab content change; the Plan tab there has no button either).
When off, the button stays visible and disabled with `aria-describedby` pointing at a visible hint line under the panel header. Reasons: unsaved changes, or the element search is running (state analyzed, looking). A request in flight disables it with no hint.

## New wording (verbatim)
- Button: `Plan again with Claude`
- Lock, unsaved: `Save or discard your unsaved changes first. Claude plans again from the saved rows.`
- Lock, searching: `Wait until the page has been read, then plan again.`
- Dialog title: `Plan again with Claude?` ; confirm: `Send and plan again` ; cancel unchanged.
- Dialog description: unchanged first-planning text (what is sent / not sent, duration), with the row count = rows to send.
- Counts line: `N rows will be sent to Claude. No row was changed by a person.` or `N rows will be sent to Claude. K rows you changed are kept.` (singular forms handled)
- Explanation list:
  - `Rows you changed yourself are kept exactly as they are.`
  - `Rows Claude proposed before are proposed again, and the new proposal replaces the old one.`
  - `After that the elements must be found on the page again and the plan must be reviewed and approved again.`
  - `Results that were already produced are not deleted.`
- 409 `nothing_to_replan`: title `Nothing to plan again`, message `Every row was changed by a person, so there is nothing left for Claude to propose again.`
- 409 `checklist_running` (existing): `The checks are still running` / `Wait until they finish, then try again.`
- Failure notice title: `Planning again stopped part-way`; text: `<reason sentence from the existing failure table> Your earlier plan is still here and can be used. Rows Claude had already planned again have their new plan; the other rows keep the plan they had.` (unknown reason: `Claude could not finish.`)

## Behaviour notes
- Counting: send = rows with `plan_source !== "human"` (null counts as send); keep = `plan_source === "human"`, from the rows loaded on the page. Unsaved edits are excluded by the lock, so the count is of saved rows.
- "Failed" is told apart from the first-planning failure by `state === "failed"` AND `replan === true` AND `checklist_state === "analyzed"` AND the page being in `analyzed`. The existing first-planning failure logic keys on the checklist being `parsed` (the card's `failureReason`), so `state === "failed"` was never treated as "not analysed"; no change was needed there. The page also reads GET /analysis once in `analyzed` (pure read, errors swallowed) so the notice survives a reload.
- D3 kept: nothing in the page starts "find the elements" on load, save, or after planning again unless the person ticked the box in the dialog for this request; a failed run never starts it (new guard `next.state !== "failed"`).
- After a successful POST the page clears the held resolve/results and goes to the Plan tab; the existing polling reloads rows and the checklist when it ends.

## Tests (real output)
- `apps/dashboard`: `npm run typecheck` -> exit 0, no errors. `npm run lint` (eslint .) -> exit 0, no output. `npm test` -> `tests 298, pass 298, fail 0` (includes the 10 new tests in checklist-replan.test.ts).
- `workers/playwright`: `npx tsc --noEmit` -> exit 0. `npm run lint` -> 22 errors, all in files I did not touch (vision-contract.ts, vision-dom.spec.ts, exploration-strategy-benchmark.ts, vision-integration-server.ts, vision-outcome-capture.spec.ts); none in the checklist spec or mock.
- Playwright, own private dev server on 3108 with `CONTROL_PLANE_INTERNAL_URL=http://127.0.0.1:9` (config copy kept outside the repo, `-g replan`): `12 passed (4.0m)` (6 tests x 1280x720 and 390x844). They cover: button shown/hidden by state and role; lock with unsaved edits (visible reason, accessible description, enabled again after discard); dialog text and counts (194 sent / 2 kept), cancel sends nothing, confirm sends exactly one POST with body `{"accept_text_transfer": true}` and a key, progress bar, planning ends with no search started, second confirm uses a different key; 409 `nothing_to_replan` and `checklist_running` worded; failed planning again keeps the table, shows notice with reason, survives reload, no search started; failed first planning is still the card's.
- Regression: shard 1 of 5 of the whole checklist spec (same private server) ran 87 of 162 tests before my 535 s limit cut it; 86 passed, 1 failed: `390x844 every select, input and button in a table names its row` failed at its own page open (heading not found in 5 s, dev server slowness late in a long run). Re-run alone with `-g names`: `10 passed (54.6s)`. The other 4 shards (and the rest of shard 1) were NOT run.

## Screens
`plan/20261222-2110-checklist-replan/screens/`: replan-button-{desktop,mobile}.png, replan-dialog-{desktop,mobile}.png, replan-failed-{desktop,mobile}.png, replan-locked-{desktop,mobile}.png, taken through the private 3108 server with the mock (the real control plane and localhost:3000 were never opened). I looked at replan-button-desktop.png (button sits top right of "What Claude planned", fine). replan-dialog-mobile.png was captured while the dialog was still animating in (text overlaps the page behind), so it is not evidence of the final layout; the spec's no-overflow check passed on the mobile dialog. The other six images were not looked at.

## Not verified
- Not run against the real control plane: the backend contract was taken from the plan text and the mock matches it (`replan` field, codes, 202). Backend field names (`failure_reason`, `replan`, `state: failed`) should be compared with be-developer's final output.
- The remaining 4/5 of the Playwright regression suite; the final look of the dialog on 390 px.
- `hgraph check --changed` exits 1: it lists the uncommitted tracked files of both agents as "uncovered-changed" although they are in graph checklist-dashboard (the known false positive for uncommitted tracked files); the only new file was added with `hgraph add`.

GRAPH_UPDATE
- graph đã cập nhật: checklist-dashboard
- file mới đã đưa vào graph: apps/dashboard/app/checklist-replan.test.ts
- hgraph check --changed: exit 1, only "uncovered-changed" for files already in graphs (uncommitted-file false positive), none of the dashboard/playwright files is a real gap

Diff size check: `git diff --stat` of dashboard+workers: 9 files, +273/-30, no CRLF in new/edited files.
Processes: the private dev server on 3108 was stopped by Playwright; port 3108 not listening at the end.
