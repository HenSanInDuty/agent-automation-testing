STATUS: PASS

# leader review FE r2 (delta only)

## (a) r1 BLOCKING
- B1 fixed. spec "replan: a failed planning again ..." now calls confirmReplan(page, true), which checks the d3Box checkbox before "Send and plan again". It then asserts state.resolveRequests == [] and no `POST .../resolve` in the network log (before and after reload) and that the stored tick is null. Guard `next.state !== "failed"` is still at page.tsx:249. Mirror cases exist: ticked + success -> exactly one resolve (state and network); unticked + success -> none. Not re-run here (Playwright forbidden); the developer reports a mutation check (guard removed -> test failed on both viewports, guard restored -> 16 passed).
- B2 fixed. "Claude could not finish." lives only in checklist-words.ts (`replanWords.failedText(string | null)`); page.tsx:519-520 passes `analysisFailureText(reason)` or null and has no literal.

## (b) New defects in the fix
None blocking.
- Partial notice: `replanPartial` needs state analyzed, analysis.replan === true, analysis.state !== "failed", checklist_state analyzed, some batch failed. Matches the real backend shape (completed + replan + failed batch, checklist analyzed). A first planning has replan false/undefined -> not shown (the first-planning failed batch becomes manual rows, no notice). Words say "those rows keep the plan they had before": true for replan. After reload GET /analysis in analyzed is read in loadAside, so it survives reload.
- failure_reason null: `reason` null (or empty string) -> `failedText(null)` -> "Claude could not finish. Your earlier plan is still here ..."; never blank or "null". Unit test covers it.
- Mock rows_total: `sentRows` only differs while `replan.active`; first planning and old cases unchanged (active false). Quirk: the final success response is built after active is set false, so rows_total there is the full count; no test depends on it.

## Evidence
- apps/dashboard `npx tsc --noEmit`: exit 0.
- `node --test app/checklist-replan.test.ts`: tests 13, pass 13, fail 0.
- Not run (as ordered): Playwright, pytest, docker.

## Over-engineering (delta)
No delete:/yagni:/stdlib:/native: findings. Notes only: replanPartial has no Playwright case (mock has no failed batch), covered by unit test.

## Scope
Only the files named; no convention change requested.
