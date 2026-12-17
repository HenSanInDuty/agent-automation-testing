# Work package fe-page

Agent: fe-developer. Depends on: fe-model, fe-plan, fe-results (all finished first). be-viewer is needed only to see the viewer-specific cards on the live stack; without it `viewer` is missing and the page behaves as "viewer unknown".

Read first: `spec.md` in this folder: the rules at the top, sections "1. Target flow", "3.3" to "3.4", "3.7" to "3.10", "3.12" to "3.14", "4.4 Review model", "4.5" to "4.7", "5. Selector contract" (rows Page, Bar, Plan dialog, Approve dialog, Confirm dialogs, Download, Toasts, Agent page), "6. Work packages" (the gates), "7.1 Looking at a screen: the harness". Paths are relative to `auto-at-ui/`.

## Goal

The checklist page is a state badge, a grey sentence and a 196-row table; the person works out the journey from refusals. Rebuild `apps/dashboard/app/checklists/[id]/page.tsx` as a guided page: title and status, a six-step journey strip, one "next step" card with at most one primary action, the refusal alert, then the content (file preview, or the tabs Plan and Results), plus the unsaved bar, the plan dialog, the approve dialog and toasts.

## PRODUCTION SAFETY (read twice)

The owner's real checklists target a production site, and the local control plane on 127.0.0.1:7000 holds one of them.

- Nothing that reaches the target website may start without a visible choice the person made for that request: planning (`POST /analysis`), finding the elements (`POST /resolve`), running (`POST /runs`).
- Nothing starts on page load. Nothing starts after a save.
- The only automatic start is the D3 rule of spec "3.9 Finding the elements", implemented exactly as written there (the tick is written only after a successful planning request, holds the requester and the time, and is checked against `requested_by`).
- While building and checking: never open a production site, never touch `http://localhost:1000`, never start an analysis, a find-the-elements run, a checklist run or an approval on the local stack.
- Never start `next dev` by hand and never open a checklist page of the running stack (`localhost:3000`). The only way to look at a screen is the harness of spec 7.1; it cannot reach the control plane.
- No git command that changes files (shared tree, nothing committed).

## Before you start (gate 2)

Run the three commands of "Done criteria". All three must exit 0 with the work of fe-model, fe-plan and fe-results in place. If one fails, stop and report the file and the message; do not repair a file you do not own.

## Owned files (exclusive)

- `apps/dashboard/app/checklists/[id]/page.tsx`
- new, in `apps/dashboard/app/checklists/_components/`: `journey.tsx`, `next-step-card.tsx`, `unsaved-bar.tsx`, `plan-dialog.tsx`, `approve-dialog.tsx`
- `apps/dashboard/app/vision-dashboard.tsx` (only the settings deep link of spec 3.14)

Do not touch: the model files, the components of fe-plan and fe-results, `components/confirm-dialog.tsx`, `components/status-badge.tsx`, `components/states.tsx`, `app/layout.tsx`, the specs, the harness. If a word or a rule is missing from the model, report it; do not write the sentence in a component.

## Interfaces

- You implement spec "4.6 Page components (fe-page)" exactly (file, export name, props; write no return type).
- You consume `PlanTab`, `FilePreview`, `RowSheet` (spec 4.5), `ResultsTab` (spec 4.7), and from `checklist-review-model` (spec 4.4): `stateView`, `journey`, `guideFor`, `viewerOf`, `analysisReadiness`, `analysisTarget`, `agentLimitOf`, `unknownAgentLimit`, `pageLoads`, `stalledAfterMs`, `planCounts`, `visibleRows`, `attentionLevel`, `noFilter`, `changedRows`, `withoutSaved`, `setDraft`, `planOf`, `planGap`, `sheetNeighbours`, `approvalSummary`, `approvalLines`, `unmatchedItems`, `unionRows`, `withoutRows`, `minutesForGroups`, `minutesForPlanning`, `aboutMinutes`, `summarizeRows`, `agentQueued`, `resultsHidden`, `shouldPollChecklist`, `actionsFor`, `canEditNow`, `planLock`, `editOffReason`, `saveConsequence`, `saveWarning`, `reviewErrorView`, `pageWords`, `barWords`, `planDialogWords`, `approveWords`, `findWords`, `toasts`, `toastPlace`. From `checklist-storage`: `rememberFindAfterPlan`, `hasFindAfterPlan`, `clearFindAfterPlan`. From `generation-api`: `getVisionPolicy`, `getVisionProviders`. `toast` from `sonner`, always with `toastPlace` as the second argument.

## Changes

### 1. Page frame (spec 3.3)

Render order: `PageHeader` (badge only in `actions`), `Journey`, `NextStepCard`, the refusal `Alert`, then `FilePreview` (parsed, analyzing) or `Tabs` (other states), `UnsavedBar`, `RowSheet`, `PlanDialog`, `ApproveDialog`, two `ConfirmDialog`s (save warning, discard).

Remove from today's file: the header buttons (lines 194-199), the grey sentence (203-206), the failure alert (221-224), the three progress sections (226-239, 243-246), the inline Results section (241-264), the two `ConfirmDialog`s for analyse and approve (274-293), the alert button "Approve and keep these rows" (214), the link to "/" (215).

Keep: `load` / `reload` / `refresh`, the 2 s poll with its guard and its cleanup (lines 82-119), `act()`, the `disposed` ref, drafts kept apart from loaded rows, the loading and error returns (131-138) with their words from `pageWords`.

`Journey` must not be inside a `<header>` element (a spec finds the status badge by its exact text inside `header` elements). No text of the journey or the card may equal a badge label inside a `header`.

### 2. State the page holds

Existing: `load`, `drafts`, `analysis`, `resolve`, `results`, `resolving` (= `looking`), `busy`, `notice`, `openRow`, `filter`. New:

| State | Purpose |
|---|---|
| `tab: "plan" \| "results"` | spec 3.3: Results on a first load in running or done, else Plan; set to "results" when the state turns to running; set to "plan" when the state leaves running or done |
| `dialog: "plan" \| "approve" \| "save" \| "discard" \| null` | |
| `readiness: Readiness` | state parsed; starts `{ ready: null }` |
| `agent: AgentLimit` | `agentLimitOf(policy)`; starts `unknownAgentLimit` |
| `unlocked: boolean` | "Edit the plan" pressed; reset to false after a successful save and when the state changes |
| `refusedAsAuthor: boolean` | set after a 409 `reviewer_is_author`; passed to `viewerOf(checklist, refusedAsAuthor)` |
| `unmatchedNos: number[] \| null` | the list the approve dialog shows once the server corrected it (spec 3.10 "Fallbacks"); null = use `summary.unmatched`; reset to null when the dialog closes |
| `listChanged: boolean` | true after a 409 `unresolved_rows` or a 422 `accept_unresolved_invalid` inside the dialog; reset when the dialog closes |
| `stalled: boolean` | analyzing and `analysis.rows_done` unchanged for `stalledAfterMs` |
| `findTick: boolean` | `hasFindAfterPlan(id, analysis?.requested_by)`, read in an effect (never during render), for the card line |
| `sheetList: "shown" \| "fix"` | which list Previous and Next walk; "fix" while the sheet was opened by the card action `review_fix` |

Derived on every render: `viewer`, `dirtyRows = changedRows(rows, drafts)`, `gaps` (`dirtyRows` with `planGap(plan, row)`), `counts = state has a plan ? planCounts(rows, drafts) : null`, `summary = approvalSummary(rows, resolve)`, `notRead = state === "resolved" ? summary.notRead.length : 0`, `notFound = state === "resolved" ? summary.unmatched.length - summary.notRead.length : 0`, `shown = visibleRows(rows, drafts, filter)`, `groups = state === "running" ? results?.runs_total ?? null : resolve?.batches_total ?? null`, `loads = counts ? pageLoads(rows, drafts) : null`, `agentWaiting = state === "running" && results ? agentQueued(results.rows) : 0`, `outcomes = state === "done" && results ? summarizeRows(results.rows) : null`, `guide = guideFor({...})`, `editable = canEditNow(state, viewer, unlocked) && busy === null`.

### 3. Loading and polling

- `loadAside(checklist, again = true)`: as today (analysis in parsed and analyzing; resolve in analyzed, resolved, approved; results in running and done), plus the stale-state rule of spec 3.4 "Coming back": when the answer of `GET /resolve` or `GET /results` carries a `checklist_state` other than `checklist.state` and `again` is true, call `const now = await reload()` and then `loadAside(now, false)`. One repeat only, never a loop. Do NOT add a results read in other states: the Results tab outside running and done needs none (`resultsHidden(checklist)` reads `status_counts`).
- Readiness and the AI limit: `Promise.allSettled([getVisionPolicy(apiUrl), getVisionProviders(apiUrl)])`; a failed read gives `null` for that argument. Read once on the first load in state parsed (for `readiness`) and in resolved, approved and done (for `agent` only), and again on the card action `check_again`. Both are GET; a failure is silent.
- On the first successful load: if `checklist.state !== "analyzing"`, call `clearFindAfterPlan(id)`. If it is `analyzing`, wait for the first `GET /analysis` answer and call `clearFindAfterPlan(id)` unless `hasFindAfterPlan(id, answer.requested_by)`. This is the "never on page open" half of D3.
- Poll tick, state analyzing (today lines 99-103): when `next.checklist_state !== "analyzing"`: `const now = await reload()`; if `now?.state === "analyzed"` and `hasFindAfterPlan(id, next.requested_by)` and there is no unsaved change and `viewer.canEdit !== false`: `clearFindAfterPlan(id)`, then request the search (below) with the toast `toasts.findAuto`; otherwise `clearFindAfterPlan(id)` and `loadAside(now)`. A 404 on this automatic request is swallowed (no alert).
- Poll tick, state analyzed (today lines 104-108): also `setResolving(false)` when `next.state === "none"`.
- Stalled: remember the time `analysis.rows_done` last changed; `stalled` is true after `stalledAfterMs` without a change while analyzing.
- Watching (spec 3.4): while `guide.turn === "other"` and `document.visibilityState === "visible"`, every 15 s `getChecklist(apiUrl, id)`; when its `state` differs, `refresh()` and `toast.message(toasts.movedOn(stateView(newState).label), toastPlace)`. Clear the timer in the effect cleanup. Never call the resolve or results endpoints from this timer.
- Tab: an effect on `state` applies the rule of spec 3.3 (to "results" on entering running; to "plan" on leaving running or done).

### 4. Actions

| Action | What it does |
|---|---|
| plan (card) | open `PlanDialog` with `becomesAuthor = viewer.isAuthor === false && viewer.canDecide === true` |
| PlanDialog confirm(findAfterPlan) | `const answer = await requestAnalysis(apiUrl, id)`; on success: `findAfterPlan ? rememberFindAfterPlan(id, answer.requested_by) : clearFindAfterPlan(id)`, update state as today (line 156), `toast.success(toasts.planStarted, toastPlace)`; on refusal `clearFindAfterPlan(id)` and the alert. Never write the tick before the request succeeded |
| check_again (card) | read readiness again |
| find (card) | `requestResolve`; if the answer still says analyzed, `setResolving(true)`; else `refresh()`; `toast.message(toasts.findStarted, toastPlace)` |
| review_fix | `setFilter({ ...noFilter, attention: true })`, `setTab("plan")`, `setSheetList("fix")`, open the first row whose `attentionLevel(row)` is "fix" |
| review_look | `setFilter({ ...noFilter, attention: true })`, `setTab("plan")`; no sheet |
| show_checks | `setFilter({ ...noFilter, rowClass: "check" })`, `setTab("plan")`; no sheet |
| copy_link | `navigator.clipboard.writeText(window.location.href)` in try/catch; `toast.success(toasts.linkCopied, toastPlace)` or `toast.error(toasts.copyFailed, toastPlace)` |
| approve (card) | open `ApproveDialog` |
| ApproveDialog onApprove(accept, thenRun) | `decideChecklist({ approved: true, reason: null, plan_hash, ...(accept.length ? { accept_unresolved: accept } : {}) })`; on success close, `refresh()`, toast; with `thenRun`: `startChecklistRuns(apiUrl, id, {})`, set the state from the answer, load results, `setTab("results")`. Refusals inside the dialog, spec 3.10 "Fallbacks", with `view = reviewErrorView(error, { action: true })` (`view.code`, `view.rowNos` = the server's `detail.row_nos`): 409 `unresolved_rows` -> keep the dialog open, `reload()`, `setUnmatchedNos(unionRows(accept, view.rowNos ?? []))`, `setListChanged(true)`; 422 `accept_unresolved_invalid` -> keep it open, `setUnmatchedNos(withoutRows(unmatchedNos ?? summary.unmatched, view.rowNos ?? []))`, `setListChanged(true)`; 409 `reviewer_is_author` -> close, `setRefusedAsAuthor(true)`, alert; anything else -> close, alert. (`act()` closes the dialog in its `finally` today, line 124; these two refusals must not close it.) |
| run (card) | `startChecklistRuns(apiUrl, id, {})` as today (lines 177-181), `setTab("results")`, `toast.success(toasts.runStarted, toastPlace)` |
| ResultsTab onRetry | `startChecklistRuns(apiUrl, id, { only_failed_batches: true })`, `toast.message(toasts.retryStarted, toastPlace)` |
| ResultsTab onRunAgain | `startChecklistRuns(apiUrl, id, {})`, `toast.success(toasts.runStarted, toastPlace)` |
| save (bar or sheet) | not possible while `resolving` (the bar and the sheet disable it). `const warning = saveWarning(state, viewer)`; with a warning open the save `ConfirmDialog`, else save. Save = today's `save()` (lines 158-165) plus: `setResolving(false)` first; after success `setResults(null)`, `setUnlocked(false)` and `toast.success(toasts.saved(n, stateBeforeSave !== "analyzed"), toastPlace)`. Nothing else starts. |
| discard (bar) | discard `ConfirmDialog`, then `setDrafts({})` |
| unlock (PlanTab) | `setUnlocked(true)` |
| alert buttons | "Reload" when `notice.reload`: clear the notice, `refresh()`. "Fix row {n}" (`barWords.fix(n)`) when `notice.openRow`; it opens the row sheet. Links when `notice.settingsLink`. |

Every write passes `{ action: true }` to `reviewErrorView` so that a 404 reads "Your role does not allow this".

ApproveDialog props: `lines = approvalLines(summary, groups === null ? null : minutesForGroups(groups), agent)`; `unmatched = unmatchedItems(rows, unmatchedNos ?? summary.unmatched)`; `listChanged`; `canRun = viewer.canRun !== false`; `mayEdit = viewer.canEdit !== false`.

Props for the tabs: `PlanTab` gets `targetUrl = checklist.target_url` and `lock = planLock(state, viewer, unlocked)`. `ResultsTab` gets `targetUrl`, `earlierHidden = resultsHidden(checklist)`, `groups = results?.runs_total ?? null`, `canRun = viewer.canRun !== false`.

### 5. Components (spec 4.6)

- `journey.tsx`: `<nav aria-label={pageWords.journeyLabel}><ol>`; per step `data-testid="journey-step-{key}"`, `data-status`, `aria-current="step"` on the current one; numbered circles in the style of the Overview list (`apps/dashboard/app/page.tsx:52-58`), a check icon for done. Below 640 px: `pageWords.stepOf(n, title)` and six segments.
- `next-step-card.tsx`: `<Section aria-label={pageWords.cardLabel}>`; eyebrow `data-testid="next-step-eyebrow"`; `<h2>` title; lines as `<p>` in normal text colour inside one element with `data-testid="next-step-lines"`; progress: `<Progress value aria-label={guide.progress.name}>` and the label with `data-testid="next-step-progress"`, inside a wrapper with `aria-busy="true"`; primary `data-testid="next-step-primary"`: a `<Button>` calling `onAction`, or for `download` `<Button asChild><a href>`; secondary buttons `variant="outline"`; `guide.links` as `<Link>`. Buttons are disabled while `busy`. The card region has `aria-live="polite"`.
- `unsaved-bar.tsx`: spec 3.7. `role="region"` `aria-label={barWords.region}`, `sticky bottom-4 z-10`, card look, wraps at 390 px. The phrase from `barWords.count` appears once. Save is disabled when `gaps.length > 0`, when `blocked`, and when `saving`. The page passes `consequence = saveConsequence(state, resolving)` and `blocked = resolving`.
- `plan-dialog.tsx` and `approve-dialog.tsx`: spec 3.8 and 3.10, built on `components/ui/dialog` like `components/confirm-dialog.tsx:9-30` (`showCloseButton={false}`, Cancel focused on open, Escape and outside click ignored while busy, spinner in the pressed button). The D3 checkbox is a `HintedCheckbox`, the hint a sibling `Hint` tied to it by `aria-describedby` (the children become the checkbox name). They start unticked every time `open` turns true; the approve box is also unticked whenever the row numbers in `unmatched` change. `ApproveDialog` splits `unmatched` by `kind` into the two groups of spec 3.10.
- `RowSheet` wiring: `position = sheetNeighbours(order, openRow)` where `order` is `shown.map((row) => row.row_no)`, or the numbers of the rows whose `attentionLevel` is "fix" while `sheetList === "fix"`; fall back to all rows by number when the row is not in the list (for example when opened from Results or from the approve dialog). `onGo = setOpenRow`; `unsaved = dirtyRows.length`; `saveBlocked = resolving ? saveConsequence(state, true) : gaps[0] ? barWords.gap(gaps[0].row_no, planGap(...)) : null`; `onSave` = the save action; `offReason = editOffReason({ state, viewer, unlocked, hasPlan })`, but `null` while `busy === "save"`. Closing the sheet sets `sheetList` back to "shown".
- Leave guard: a `beforeunload` listener while `dirtyRows.length > 0`, plus a capture-phase click listener that stops a click on an in-app link that leaves the page (`leavesPage`, `checklist-leave.ts`) and asks "Leave without saving?" (spec 3.7). The browser Back button is not covered. Refusals of an action also raise a toast (spec 3.13).

### 6. `vision-dashboard.tsx` (spec 3.14)

One effect and one ref. Do not change anything else in this file; it belongs to another feature.

## Tests

No unit test file belongs to this package. Run the model's unit tests to make sure nothing was broken. The Playwright dashboard spec will fail until qa-specs rewrites it; expected. To help qa-specs, keep to spec section 5 and report every deviation.

## Done criteria

From `apps/dashboard/`:

```bash
node --experimental-strip-types --test
node node_modules/typescript/bin/tsc --noEmit --incremental false
node ../../node_modules/eslint/bin/eslint.js .
```

- All three exit 0 (gate 3: the whole dashboard is green when you finish).
- `grep -rn "stateLabels\|nextStep\b\|approvalText\|humanize\|errorCellCount" apps/dashboard/app/checklists` finds nothing.
- No user-facing sentence is written in your files.
- Looked at through the harness only (spec 7.1), from `workers/playwright/`, with `HARNESS_TAG=fe-page`: `HARNESS_SCENE=all`, and with steps for the dialogs, for example `HARNESS_SCENE=parsed-ready HARNESS_DO="click:button:Plan the checks with Claude"`, `HARNESS_SCENE=resolved-approver-problems HARNESS_DO="click:button:Approve plan"`, `HARNESS_SCENE=analyzed HARNESS_DO="select:How row 12 is checked=manual"`. Check in the pictures at both sizes: one primary button at most; no sideways scroll; the badge, the journey step and the card agree; a toast does not cover the unsaved bar.
- The harness itself asserts that opening a scene sends only GET requests; `HARNESS_SCENE=all` must pass. From the `.requests.txt` logs also confirm: a save sends exactly one PUT and no POST; in `analyzed-looking` Save is disabled; the search starts by itself in no scene.
- Report: what was seen in the pictures, what was not, and any selector that differs from spec section 5.
