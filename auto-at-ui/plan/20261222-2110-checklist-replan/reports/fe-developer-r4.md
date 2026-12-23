STATUS: DONE

# fe-developer r4: D20 page reading in the dashboard

CONTEXT_CHECK
- conventions: docs/code-standards.md (index to AGENTS.md); no FE-specific file, so the pattern of neighbouring files (words in checklist-words.ts, rules in checklist-review-model.ts)
- graphs: checklist-dashboard
- blast radius: 33 dependants (hgraph brief)

## Files changed
- `apps/dashboard/app/checklist-types.ts`: `AnalysisBatch.page`, `PageReadState`, `AnalysisStatus.page` / `page_reason` (all optional: an older server sends none).
- `apps/dashboard/app/checklist-api.ts`: `requestAnalysis(apiUrl, id, readPage)`; body is always `{ accept_text_transfer: true, read_page: <boolean> }`.
- `apps/dashboard/app/checklist-words.ts`: `pageReadWords` (box, hint, every line).
- `apps/dashboard/app/checklist-review-model.ts`: `pageReadLine(analysis)` picks the line (pure); imports `pageReadWords`.
- `apps/dashboard/app/checklists/_components/plan-dialog.tsx`: second checkbox, ticked by default, used for first plan and "Plan again" (same dialog); `onConfirm(find, readPage)`. The dialog now has `max-h-[90svh] overflow-y-auto` (same as approve/upload dialogs): with the extra box the re-plan dialog was taller than a 390x844 screen and Cancel was unreachable (found by the existing replan case failing).
- `apps/dashboard/app/checklists/_components/upload-dialog.tsx`: the third entry point (create and plan in one step) also gets the box when "plan now" is ticked; reset to ticked with the other choices.
- `apps/dashboard/app/checklists/[id]/page.tsx`: `plan(findAfter, readPage, replan)`; one `<p data-testid="page-read-line" role="status">` above the replan notices, shown in `analyzing` and `analyzed` only, from `analysis` (the page already reads GET /analysis in parsed, analyzing and analyzed).
- Tests: `apps/dashboard/app/checklist-pageread.test.ts` (new, 5 tests), `checklist-model.test.ts` (body now has `read_page: true`); `workers/playwright/src/checklist-dashboard.spec.ts` (2 expectations updated, 8 new cases x 2 viewports), `checklist-upload.spec.ts` (1 expectation); mock `fixtures/checklist-api-mock.ts`: v5 string, `state.pageRead = { readPage, outcome }` (readPage recorded from the request; `outcome` null follows the request, or `read | partial | missing | not_asked | target_origin_not_allowed | disabled | source_rejected | old`), `partial` returns 3 batches (read, missing, read), `old` sends no page field at all, `pending` while the analysis runs.
- `docs/graphs/checklist-dashboard.md` (hgraph add + sync --apply; `docs/graphs/README.md` also shows modified, written by hgraph sync).

## Wording (exact)
- Box: "Read the page so Claude can name real elements"
- Hint: "Planning opens <target address> once, read-only, and sends the names of what is on the page (buttons, links, headings, text) to Claude together with the rows. Nothing on the page is clicked or changed."
- Lines: pending "Reading the page…"; read "Claude saw the page: element names come from the page as it first loads."; partial "The page was read for N of M parts of this plan." (N = batches with page `read`, M = all batches); missing "The page could not be read. This plan comes from the checklist text only; plan again to retry."; off+not_asked "The page was not read (you chose not to)."; off+target_origin_not_allowed "The page was not read: its address is not in this project's allowed origins."; off+disabled "Page reading is turned off on this server."; off+source_rejected / unknown reason "The page was not read."; off with no reason, no `page` field, unknown `page` value: nothing.

## Real output
- dashboard `npm test`: tests 320, pass 320, fail 0 (was 315 + 5 new). `npm run typecheck`: exit 0. `npm run lint`: exit 0.
- workers/playwright: `npx tsc --noEmit` exit 0; eslint on the 3 touched files exit 0 (after fixing one unused-variable error in my mock).
- Playwright through the private harness (3108, mocked API), both viewports:
  - new cases + the plan confirmation case (`-g "page reading|plan: the confirmation"`): 18 passed.
  - `-g "replan|plan:|page reading"`: first run 33 passed, 1 failed (mobile replan dialog, Cancel outside viewport, see plan-dialog.tsx above); after the fix `34 passed (4.2m)`.
  - `checklist-upload.spec.ts -g "plan"`: 6 passed.
  - after the last mock edit: `-g "result line for old|the box"`: 4 passed.
- `hgraph check` (from auto-at-ui/): exit 0, "Không có vấn đề".
- Port 3108 not listening at the end (Playwright's webServer stopped it). Temporary screenshot spec deleted from `src`.

## Screens (`plan/20261222-2110-checklist-replan/screens/`)
pg-box-mobile.png (viewed: both boxes, Send and Cancel visible, no sideways scroll), pg-line-desktop.png (viewed: "The page was read for 2 of 3 parts of this plan." under the card), pg-box-desktop.png and pg-line-mobile.png (not viewed; the specs' no-overflow checks passed in both viewports).

## Not run
- The rest of `checklist-dashboard.spec.ts` (bulk, results, row sheet, approve, ...) and the other upload-spec cases, `checklist-phase10-qa`, `checklist-spec-corpus`: not run. The change that could reach them is the new line (analyzing/analyzed only) and the taller plan dialog.
- Nothing tested against the real control plane or a real `page` answer (shape follows the task text only).
- The line shows only while the checklist is `analyzing` or `analyzed` (where the page reads GET /analysis); after resolve/approve it is gone.
- The plan dialog's existing sentence "Not sent: ... the page address" is unchanged (still true: the address is not sent); the new hint says the page names are.
- A stray `python3` heredoc I started by mistake early on (background task, empty script) was not a project process; I did not kill anything by name.

GRAPH_UPDATE
- graph đã cập nhật: checklist-dashboard
- file mới đã đưa vào graph: apps/dashboard/app/checklist-pageread.test.ts
- hgraph check: exit 0, "12 graph, 787 file source - Không có vấn đề."

Not touched: Python, contracts, tests/. Not committed.
