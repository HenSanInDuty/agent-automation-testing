STATUS: FAIL

# leader review FE r1 - "Plan again with Claude" (dashboard)

Reviewed: checklist-review-model.ts, checklist-types.ts, checklist-words.ts, checklist-replan.test.ts, checklists/[id]/page.tsx, plan-dialog/overview/tab.tsx, checklist-dashboard.spec.ts, fixtures/checklist-api-mock.ts, against the real backend (routes/checklist_analysis.py, application/checklist_analysis.py:195-250, :340-366) and be-developer-r1 "Cho fe-developer".
Not run (as ordered): Playwright, pytest, docker, localhost:3000/7000.

## Contract vs the REAL backend (focus 1): matches
- Request: POST /analysis, body {accept_text_transfer:true}, Idempotency-Key new per call (existing `json(...,true)` path), CSRF unchanged. Matches routes:119-137.
- Response fields `replan`, `state`, `checklist_state`, `failure_reason`, `rows_total`, `rows_done` named as backend (`AnalysisResponse`, routes:54-65). `replan?: boolean` optional in the type is safe.
- Codes: `checklist_running`, `nothing_to_replan` have words; `invalid_transition` (state `analyzing`, e.g. second tab) has the existing "Reload" words; consent codes unchanged. Backend raises `checklist_running` before `transition()` so the code is right.
- Failed replan shape: backend gives state=failed + checklist_state=analyzed + replan=true + failure_reason=checklist reason (application:350-366). `replanFailure` keys on exactly these four (review-model ~L65). First-planning failure = failed + parsed, still the card's (`failureReason` only when state === "parsed", page.tsx:309). Correct.
- Mock shape equals backend shape except one difference (note N1).

## Production safety (focus 2): guard is sufficient by reading, but not proven by a test
Walked every path that could call `requestResolve`/`startChecklistRuns`:
- Only `findElements(auto)` calls `requestResolve`; callers are the user button and the poll branch page.tsx:249.
- Line 249 now requires `mine` (tick stored for THIS request by `rememberFindAfterPlan` after a successful POST, `plan()` page.tsx:387-390; cleared on POST error and on every non-analyzing page open, :173) AND `next.state !== "failed"` AND no unsaved rows AND can_edit. A replan with the box unticked clears the tick (`else clearFindAfterPlan`), so no search. A failed replan clears the tick at :247 and the new guard blocks. Reload mid-planning: tick survives only if `requested_by` matches (D3 existing logic). Reload after planning ended: cleared at :173. No effect watches `checklist_state`. Not reachable otherwise.
- Opening the page in `analyzed` runs `GET /resolve` (pre-existing readAside, unchanged) plus the new `GET /analysis` (pure read). Nothing new calls resolve or run.
- After a successful POST the page clears `resolve`/`results`/`resolving` (:392), so no stale "resolved" card can offer approve/run on the old hash; the buttons are driven by server state (`analyzing` -> `analyzed`), and the plan is re-read after the poll. Approve/run is not opened wrongly.
- The box in the replan dialog is the D3 opt-in (unticked each open, `PlanBody` remounts). Allowed by D3. The ticked-success path starting the search is by design.

## Screen state (focus 3)
- failed+analyzed (replan failed) vs failed+parsed (first failed): told apart correctly, see above. The table is not hidden: notice is a sibling above the Tabs (page.tsx:517-521); the table stays.
- Progress with `rows_total` < all rows: the card uses `analysis.rows_done/rows_total` straight from the server (:302), so it reads "k of 194 rows planned" correctly. Mock does not exercise it (N1).
- After the person edits a row the backend clears `failure_reason` but `GET /analysis` stays failed+replan:true (aborted flag). The notice then stays until the next planning request; it does not hide the table. See N2.

## Counting (focus 4)
`replanCounts`: send = `plan_source !== "human"`, null counts as send, equals backend filter (application:215). Rows are the full list (no paging in `getChecklistRows`). Correct. Unit test covers null.

## BLOCKING
B1. workers/playwright/src/checklist-dashboard.spec.ts (test "replan: a failed planning again ...", ~L805-825) and page.tsx:249 - the only guard that protects production on the failure path (`next.state !== "failed"`, added by this change) has no test. The test comment says "Planning ending in failure must not start the search, ticked or not", but the test never ticks the box (`d3Box` is only asserted unchecked in another test). With the box unticked the guard is never exercised: delete `&& next.state !== "failed"` and every new test still passes.
  Scenario: a future edit to line 249 re-opens "tick + failed replan -> POST /resolve on production" with a green suite.
  Fix: in the failed-replan test, open the dialog, tick `d3Box`, confirm (`failWith="bridge_offline"`), wait for `replan-failed`, assert `state.resolveRequests` equals [] and that no `POST .../resolve` went out (`writes(requests)` is only the analysis POST); do the same after the reload. Add the mirror case (ticked + success -> exactly one resolve request) so the opt-in is shown to be the only trigger.
B2. apps/dashboard/app/checklists/[id]/page.tsx:519 - user-facing sentence hard-coded in the page (`"Claude could not finish."`), outside `checklist-words.ts` (your rule: every new sentence in checklist-words.ts). It also duplicates the unknown-code branch of `analysisFailureText` (words.ts:358).
  Fix: add `replanWords.failedNoReason` (or make `failedText` take `string | null`) in checklist-words.ts and use it here; no string literal in page.tsx.

## Notes (not blocking)
N1. fixtures/checklist-api-mock.ts `analysisOf` (~L246-250): `rows_total` and the batch `rows` are `state.rows.length` also for a replan; the real backend counts only the rows sent (non-human). The mock hides the "rows_total < table size" case the plan asked to check. Suggest `rows_total = rows.filter(plan_source !== "human").length` when `state.replan.active`, and one assertion on the progress label in the replan test.
N2. page.tsx:517 / review-model `replanFailure`: the notice never goes away on its own. (a) After a row edit (reason cleared server side) it reads "...Claude could not finish." with no reason, contradicting AC9 "kÃ¨m lÃ½ do". (b) `save()` does not refresh `analysis`; an edit in `resolved` returns to `analyzed` and the old failed answer shows the notice again without a reload. It never hides the table and is true of the latest request, so not blocking. Cheap fix: return null from `replanFailure` when both `analysis.failure_reason` and `storedReason` are null (the backend cleared it, the person has since changed the plan).
N3. Words: counts line says "K rows you changed are kept" but `plan_source === "human"` also covers rows edited by another person (`edited_by`). Backend does not promise otherwise; "changed by a person" (as in the zero case) would be exact. "Your earlier plan ... can be used" is true, but after a partial replan the hash changed, so the elements must be found again; the failed text does not say it (the card's primary button "Find the elements" does).
N4. During planning again the plan table is replaced by `FilePreview` (`planned` false in `analyzing`, page.tsx ~:360/:528). Not a defect (same as first planning); the person cannot see the old plan while Claude works.
N5. checklist-replan.test.ts: 11 tests (report says 10). The test "the dialog keeps the first planning's acknowledgement text" asserts a constant of `planDialogWords`, no logic. The Playwright tests use the mock for both sides, so the contract is proven only by reading (done above), not by test; this is acceptable until a run against the real control plane.

## Tests (focus 6)
- Unit: replanCounts/canReplan/replanLock/replanFailure and the 409 words are real logic tests, including first-vs-again failure and null plan_source. Good.
- Playwright (6 cases): button visibility by state/role, lock + accessible description, dialog counts + exact POST body + key + second key differs + no resolve after success, 409 wording, failed notice survives reload, first failure not the notice. These do prove AC9 text and the POST. Missing: ticked-box paths (B1), `invalid_transition`, rows_total < table (N1), edit after failure (N2), D3 box unticked on dialog reopen.
- Verified here: `npx tsc --noEmit` in apps/dashboard exit 0; `node --test app/checklist-replan.test.ts`: tests 11, pass 11, fail 0.
- hgraph not re-run (dev reported the known uncommitted-file false positive; new test file was added to graph per its GRAPH_UPDATE).

## Over-engineering pass
- apps/dashboard/app/checklist-review-model.ts:L54 (`replanLock`): shrink: a two-branch function, tested, but could be an inline ternary in the page. Keep, fine.
- apps/dashboard/app/checklists/_components/plan-dialog.tsx:L13 (`ReplanInfo` type): shrink: duplicates the return type of `replanCounts`; `ReturnType<typeof replanCounts>` would do. Note only.
- No delete:/yagni:/stdlib:/native: findings.

## Scope
Only dashboard checklist files, test, mock and spec. Nothing outside the phase. No convention change requested.
