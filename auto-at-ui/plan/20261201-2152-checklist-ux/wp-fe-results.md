# Work package fe-results

Agent: fe-developer. Depends on: fe-model (must be finished first). Runs in parallel with fe-list-upload and fe-plan. fe-page integrates what you build.

Read first: `spec.md` in this folder: the rules at the top, sections "2.9 Result statuses", "2.10 Result codes", "3.11 Results tab", "3.12 Toasts", "3.15 Narrow screens", "4.4 Review model" (part "Results"), "4.7 Results components (fe-results)", "4.9 Compatibility while packages land", "5. Selector contract" (rows Results), "6. Work packages" (the shared tree and the gates), "7.1 Looking at a screen: the harness". Paths are relative to `auto-at-ui/`.

## Goal

Today the results open with "309 of 392 cells passed" for a 196-row sheet, seven chips that are not filters, every row shown, 64 px thumbnails, a developer link on each cell, and a button "Run failed batches again" that does not re-run failed checks. Build a Results tab that answers "what failed and what is left for me":

- a verdict counted in rows whose numbers add up, the problem rows first, also when the run finishes while the tab is open;
- counts that filter;
- each result says what was checked, why it ended as it did, and links back to the plan of its row;
- a larger screenshot on demand;
- "Retry the checks that did not finish" with a line that says how many results are repeated on which website, and "Run everything again" with a confirmation that names the website;
- after an edit of a finished checklist, "Results are hidden" instead of old results or "No results yet".

AI suggestions stay advisory: they are counted apart and never as passed.

## PRODUCTION SAFETY (read twice)

The owner's real checklists target a production site, and the local control plane on 127.0.0.1:7000 holds one of them.

- Your components send no request except the screenshot image (`artifactDownloadUrl`). "Retry" and "Run everything again" only call `onRetry` and `onRunAgain`; "Run everything again" calls it only after its confirmation dialog.
- Never start `next dev` by hand and never open a checklist page of the running stack (`localhost:3000`): opening one already calls `GET /results`, which writes, and puts a run one click away. The only way to look at a screen is the harness of spec 7.1; it cannot reach the control plane.
- Never open a production site, never touch `http://localhost:1000`, never start a run to look at results.
- No git command that changes files (shared tree, nothing committed).

## Owned files (exclusive), all in `apps/dashboard/app/checklists/_components/`

- `result-matrix.tsx` (existing: `ResultMatrix`, `ResultSummary`)
- new `results-tab.tsx` (`ResultsTab`), `screenshot-dialog.tsx`

Do not touch: the model files, `components/data-table.tsx`, `components/confirm-dialog.tsx`, `[id]/page.tsx`, the specs, the harness. If a word or a rule is missing from the model, report it; do not write the sentence in a component.

## Interfaces you implement

Exactly spec "4.7 Results components (fe-results)" (write no return type). Existing props of `ResultMatrix` and `ResultSummary` stay valid; new props are optional, so the current `[id]/page.tsx` (lines 249, 262) keeps compiling until fe-page replaces it.

## What you consume (from `checklist-review-model`, spec 4.4)

`resultWords`, `resultLabels`, `resultStatuses`, `summarizeResults`, `summarizeRows`, `verdict`, `defaultResultFilter`, `filterResults`, `joinResults`, `waitingForAgent`, `retryPlan`, `pageLoads`, `cellNote`, `agentNote`, `runHref`, `agentHref`, `hasScreenshot`, `viewports`, `clip`, `minutesForGroups`, `aboutMinutes`, types `MatrixRow`, `ResultFilter`, `RetryPlan`. From `api-client`: `artifactDownloadUrl`. Components: `DataTable` (with `stacked`), `Section`, `StatusBadge`, `EmptyState`, `Notice`, `Disclosure`, `ConfirmDialog` (unchanged), `Dialog*` from `components/ui/dialog`, `NativeSelect`, `Button`, `Alert`.

## Changes

### 1. `results-tab.tsx`

Everything of spec 3.11, in that order: empty state, section header, earlier-plan alert, verdict, the small results line (`data-testid="passed-count"`), the agent-waiting notice, the count buttons with their hint, the "What do these words mean?" disclosure, the "Show" select, the actions, the matrix.

- Empty state first: when `state` is not "running" and not "done", render ONLY the EmptyState, whatever `results` holds: `earlierHidden` true -> `resultWords.hiddenTitle` / `resultWords.hiddenText`; false -> `resultWords.emptyTitle` / `resultWords.emptyText`. Old results in memory are never shown as current.
- State owned here: the result filter, a `touched` flag and the run-again confirmation. Set the filter to `defaultResultFilter(results.rows)` (a) when results first arrive and (b) when `state` goes from "running" to "done", in both cases only while `touched` is false. The select and the count buttons set `touched` to true. When `results.approval_id` changes, set `touched` to false and apply the default again. Never change the filter on an ordinary poll.
- `matrix = joinResults(results, rows)`; `shownRows = filterResults(matrix, filter)`.
- Agent notice: `n = waitingForAgent(results.rows)`; when above zero `resultWords.agentWaiting(n, targetUrl)`.
- Actions, only when `state === "done" && results.plan_current && canRun`, with `plan = retryPlan(results)`:
  - `plan.retryable > 0`: button `resultWords.retry` calling `onRetry`; under it, in one element with `data-testid="retry-line"`: `resultWords.retryLine(plan, targetUrl)`, and when `plan.notFound > 0` also `resultWords.retryNotFound(plan.notFound)`;
  - `plan.cannotRetry > 0`: the sentence `resultWords.cannotRetry(plan.cannotRetry)` (with or without the button);
  - `plan.retryable === 0 && plan.cannotRetry === 0`: the sentence `resultWords.nothingToRetry` instead of a disabled button.
- "Run everything again": same condition; opens `ConfirmDialog` (`tone="default"`, title `resultWords.runAgainTitle`, description `resultWords.runAgainText(targetUrl, pageLoads(rows, {}), groups === null ? null : aboutMinutes(minutesForGroups(groups)))`, confirm `resultWords.runAgain`, `busy`); confirm calls `onRunAgain`. This posts the scoring runs against the checklist's website: never call it without the confirmed click.
- While `state === "running"` no action button is rendered; the progress bar is in the next-step card, not here.
- The download link is NOT here; it is the primary action of the next-step card (one link with that name on the page).

### 2. `result-matrix.tsx`

- `ResultSummary`: a `<ul aria-label="Result counts">` of buttons. First `resultWords.problems` with `problemRows` (only when `problemRows` is passed and above zero), then one per status whose count is above zero, text `resultWords.count(label, n)`. With `filter` and `onFilterChange` they carry `aria-pressed` and set the filter; without them they render as plain badges like today.
- `ResultMatrix`: `<DataTable stacked>`, caption kept, column headers from `resultWords.columns`. Item cell and result cell as in spec 3.11. `align-top` on body cells only.
- Keep: `data-status` on the cell wrapper, the `img` `alt` text, `href`s from `runHref` / `agentHref`, messages rendered as text only (the specs check that page text never becomes markup).
- "See the plan" is rendered only when `onOpenRow` is passed; the page opens the row sheet without switching tabs (spec 3.11). The line `passed-count` now reads "{pass} of the {total} results of automatic checks passed (each check has two results, desktop and mobile)." (spec 3.11). Its `aria-label` and the screenshot button's contain "row {n}" (a spec checks every button inside a table).

### 3. `screenshot-dialog.tsx`

The thumbnail (`h-16`, kept) is wrapped in a `<button type="button">` with `aria-label` `resultWords.enlarge(n, viewport)`; it opens a `Dialog` (`sm:max-w-4xl`) with `DialogTitle` `resultWords.shotTitle(n, viewport, label)`, the image (`alt` `resultWords.largeAlt(n, viewport)`, `max-h-[75svh]`, scroll inside), the cell's note as text, and a link `resultWords.openNewTab` (`target="_blank" rel="noreferrer"`). When the thumbnail fails to load, the existing plain link `resultWords.downloadShot` stays.

## Tests

No unit test file belongs to this package. Playwright pins that change with your work (`workers/playwright/src/checklist-dashboard.spec.ts`; qa-specs updates them): the text of `passed-count` (288); "Agent suggestion: {n}" becomes "AI suggestion: {n}" (289); link names "Open run of row 2 on desktop" (293) and "Open agent session of row 17" (297); "Agent suggestion" / "Not counted as passed." in the cell (298-299); the default filter (286, 308-310: select "All rows" before counting every status); "Run failed batches again" (318). Kept: the table caption (285), `[data-status]` (286), the screenshot `alt` and `src` (294-296), the `Show` select with values `problems` and `all` (308-310), text stays text (300-302).

## Done criteria

From `apps/dashboard/`:

```bash
node --experimental-strip-types --test
node node_modules/typescript/bin/tsc --noEmit --incremental false
node ../../node_modules/eslint/bin/eslint.js app/checklists/_components/result-matrix.tsx app/checklists/_components/results-tab.tsx app/checklists/_components/screenshot-dialog.tsx
```

- The unit tests pass; eslint on your files exits 0; `tsc` reports no error in a file you own, with the UNCHANGED `[id]/page.tsx`. fe-list-upload and fe-plan work in the same tree at the same time: an error that `tsc` reports in one of THEIR files goes into your report with the path and is not fixed by you (spec section 6).
- No user-facing sentence is written in your files; everything comes from the model.
- An AI suggestion is never rendered or counted as a pass anywhere.
- Selectors match spec section 5 (rows Results). Report any difference.
- Looked at through the harness only (spec 7.1), from `workers/playwright/`, with `HARNESS_TAG=fe-results`: `HARNESS_SCENE=done,running`. Until fe-page lands the old page renders only `ResultMatrix` and `ResultSummary` (with their old props), so check those; `ResultsTab` and the screenshot dialog cannot be seen until fe-page lands. Say in the report what was and was not seen. If port 3108 is in use, another package is running the harness: wait a minute and run again.
