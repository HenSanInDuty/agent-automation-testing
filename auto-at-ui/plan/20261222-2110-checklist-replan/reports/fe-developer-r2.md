STATUS: DONE

# fe-developer r2 (fixes for leader-fe-r1)

CONTEXT_CHECK
- conventions: docs/code-standards.md (index to AGENTS.md), decision.md D3
- graphs: checklist-dashboard
- blast radius: same files as r1

## Changes
- B1 (guard test). spec `replan: a failed planning again ...` now ticks the "find the elements" box, then asserts no resolve request (state and network, after a settle and after a reload) and that the stored tick is cleared. New mirror tests: `replan: with the box ticked and planning succeeding, exactly one search starts` (exactly one resolve request, also after settling) and `replan: unticked and succeeding starts no search`. `confirmReplan(page, tickBox)` helper.
  Self-check: I removed `&& next.state !== "failed"` from page.tsx; `-g stays` then FAILED (both viewports: the failed-replan test timed out waiting for the "Plan ready to review" badge because the search started). Guard restored (grep count 1) and the replan specs re-run green.
- B2. The sentence moved to `replanWords.failedText(reasonText: string | null)`; null gives `Claude could not finish.` inside checklist-words.ts. No string literal left in page.tsx.
- N1. Mock `rows_total` / `rows_done` now count only rows sent (non-human) while a replan is active. The replan dialog test asserts the progress label `0 of 194 rows planned` (table has 196 rows, 2 are human).
- N2. Failed replan with `failure_reason: null` shows the general sentence plus "Your earlier plan is still here and can be used" (never blank, never "null"). Unit test added.
- Item 5. The existing progress screen does not show failed batches, so I added one small notice: `replanWords.partialKept` = "Planning again finished, but for some rows Claude could not give an answer that could be used. Those rows keep the plan they had before." Shown in state analyzed when the latest answer is `replan: true`, not `failed`, and some `batches[].state === "failed"` (`replanPartial` in checklist-review-model.ts, `data-testid="replan-partial"`). Unit test added; no Playwright case (the mock has no failed batch).

## Test output (real)
- dashboard `npm test`: `tests 300, pass 300, fail 0`; `npm run typecheck`: exit 0; `npm run lint`: exit 0, no output.
- workers/playwright `npx tsc --noEmit`: exit 0 (lint was not re-run; r1 showed only pre-existing errors in files not touched).
- Playwright replan cases, private server on 3108 (API mock), both viewports: `16 passed (3.0m)` after the guard was restored (and `16 passed (3.1m)` before the mutation check).
- Not run: the rest of the checklist spec (only the replan group was re-run, as asked). No screenshots taken this round.

GRAPH_UPDATE
- graph đã cập nhật: không cần — no file added or removed this round
- file mới đã đưa vào graph: none
- hgraph check --changed: not re-run this round (r1: exit 1 from the uncommitted-file false positive only)

Not touched: workers/playwright/src/server.ts, apps/control-plane/**. Port 3108 stopped by Playwright; no other process left.
