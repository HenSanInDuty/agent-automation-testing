# Work package fe-model

Agent: fe-developer. Depends on: nothing. Runs in parallel with be-viewer. Every other frontend package waits for this one.

Read first: `spec.md` in this folder: the rules at the top, sections "2. Glossary", "3. Screens" (for the copy), "4.2 Types, storage, DataTable (fe-model)", "4.3 Upload model", "4.4 Review model", "4.9 Compatibility while packages land". Paths are relative to `auto-at-ui/`.

## Goal

The Checklists screens are hard to use because rules and words are scattered and written as internal codes. This package puts ALL rules and ALL user-facing words of the feature into pure, unit-tested functions and tables. The screen packages (fe-list-upload, fe-plan, fe-results, fe-page) only render what you export; they are built by other people who see nothing but `spec.md` section 4. So: export exactly the names and signatures of 4.2, 4.3 and 4.4, with exactly the copy of sections 2 and 3. If a signature in section 4 turns out to be impossible, stop and report; do not improvise a different one.

## Owned files (exclusive)

- `apps/dashboard/app/checklist-types.ts`
- `apps/dashboard/app/checklist-api.ts` (no change expected)
- `apps/dashboard/app/checklist-model.ts`, `apps/dashboard/app/checklist-model.test.ts`
- `apps/dashboard/app/checklist-review-model.ts`, `apps/dashboard/app/checklist-review-model.test.ts`
- new `apps/dashboard/app/checklist-storage.ts`, `apps/dashboard/app/checklist-storage.test.ts`
- optional new files `apps/dashboard/app/checklist-*.ts` if you split the review model (for example `checklist-words.ts`); everything must stay importable from `checklist-review-model.ts`
- `apps/dashboard/app/components/data-table.tsx` (the `stacked` option; this file is imported only by the three checklist tables)

Do not touch: any `.tsx` under `apps/dashboard/app/checklists/`, `apps/dashboard/app/page.tsx`, `apps/dashboard/app/layout.tsx`, any other shared component, `generation-api.ts`, `generation-types.ts`, `api-client.ts`, anything under `workers/` or `apps/control-plane/`. No git command that changes files (the tree is shared and nothing is committed, see the rules at the top of `spec.md`).

## Rules for this package

- Pure functions only, except `checklist-storage.ts` (browser storage inside try/catch) and `data-table.tsx`. No React and no `sonner` import in the model files (`toastPlace` and `toastLong` are plain objects). Relative imports carry the `.ts` extension, as today (`checklist-review-model.ts:1-2`), because the tests run with `node --experimental-strip-types`.
- `checklist-review-model.ts` imports from `checklist-model.ts` (`checklist-review-model.ts:1`), never the other way round. `findWords`, `toastPlace` and `toastLong` are therefore DEFINED in `checklist-model.ts` and re-exported from `checklist-review-model.ts` (spec 4.3).
- `VisionPolicy`, `VisionProvider`, `Checklist` and `ChecklistSummary` are type-only imports.
- Compatibility (spec 4.9): after your change the untouched screens must still compile. Keep every name exported today. `stateLabels`, `nextStep`, `approvalText` stay as thin wrappers marked `@deprecated`. `RowFilter` gains fields; `noFilter` carries them. `ApprovalSummary` gains `notRead`. `resolveTag` gains `kind`. `ReviewErrorView.settingsLink` becomes `"vision" | "project"` (truthy where it was `true`). `planGap`, `saveConsequence` and `actionsFor` gain optional arguments only. `errorCellCount` and `humanize` stay.
- Every sentence a person can read is in a table or built by a function of this package. No screen will write its own.
- Every sentence with a count has a singular form for 1 (spec 4.4 "Counts"). The one exception is `planWords.shown`.
- Mirrors of server rules carry a comment with the server file and line: `checkKindSpec` (`packages/contracts/src/auto_at/contracts/checklist_analysis.py:82-97`, `apps/control-plane/application/checklist_renderer.py:110-224`, `checklist_checks_dynamic.py:19, 57-63, 132-143`), `targetWay` (`checklist_renderer.py:93-107`), `mutatingWords` and `mutatingWordIn` (`checklist_analysis.py:54-57, 169-170, 184`), `approvalSummary` (`application/checklist_execution.py:242-263`), `analysisReadiness` (`application/checklist_analysis.py:105-128`), `retryPlan` (`application/checklist_execution.py:422-456, 609-614`), `agentRunLine` (`application/checklist_agent_rows.py:189-191, 233-234`), `pageLoads` (`checklist_renderer.py:274, 357`), `stalledAfterMs` (`checklist_analysis.py:51` of the contracts package, `agents/checklist/analyzer.py:103`), `resultsHidden` (`infrastructure/persistence/checklist_repository.py:221-240`).

## Order inside this package

This is a large package on the critical path. Build it in two stages so that a partial result is already usable; run the three commands after each stage.

Stage A (what the page logic needs): `checklist-types.ts`; `checklist-storage.ts` with its tests; `data-table.tsx`; in `checklist-model.ts` the new functions, `findWords`, `toastPlace`, `toastLong`; in the review model: `stateView`, `journey`, `listNextStep`, `viewerOf`, `analysisReadiness`, `blockers`, `agentLimitOf`, `agentRunLine`, `pageLoads`, the estimate helpers, `stalledAfterMs`, `planCounts`, `attentionItems`, `attentionLevel`, `needsLook`, `filterRows`, `visibleRows`, `approvalSummary`, `unmatchedItems`, `unionRows`, `withoutRows`, `saveConsequence`, `saveWarning`, `planLock`, `canEditNow`, `editOffReason`, `actionsFor`, `foundLines`, `guideFor`.

Stage B (words and the rest): every word table, `checkKindSpec` and the row-editing functions, `planSentence`, `targetPhrase`, `resolveTag`, `foundSentence`, the results functions, `reviewErrorView`, `analysisFailureText`, the glossary guard and the counts test.

## Changes

1. `checklist-types.ts`: the additions of spec 4.2.
2. `checklist-storage.ts`: the functions of spec 4.2. Default stores are resolved inside the try block (`window.localStorage`, `window.sessionStorage`); a passed `null` means "no storage". The D3 tick is JSON `{ at, by }`; `hasFindAfterPlan` applies the age limit `findAfterPlanMaxAgeMs` and the requester test exactly as written in spec 4.2.
3. `components/data-table.tsx`: the `stacked` option of spec 4.2. Without the prop the rendered markup must be byte-for-byte what it is today plus `data-row-id` and `data-label`. Use Tailwind `max-sm:` variants; `apps/dashboard/components/ui/table.tsx` cells are `whitespace-nowrap`, override with `max-sm:whitespace-normal`.
4. `checklist-model.ts`: spec 4.3. New copy for `columnRoles`, `problemText`, the reject reasons (add `csv_not_utf8`), `tooLargeView`, `describeError`, `unreachable` (tables in spec 3.2). New `originOf`, `targetProblem`, `targetProblemText`, `suggestedTarget`, `duplicateView`, `duplicateUploadId`, `uploadWords`, `listWords`, `findWords`, `toastPlace`, `toastLong`. `describeError` gives `no_check_rows`, `invalid_target_url` and `target_origin_not_allowed` their own titles; a 422 without `reject_reason` and without a code keeps falling to the last line ("That did not work").
5. `checklist-review-model.ts`: spec 4.4, group by group:
   - words and tables (2.3 to 2.11, and the word tables listed in 4.4), `manualReasonShort`, `manualReasonOptions`, `mutatingWordIn`;
   - `stateView`, `journey`, `listNextStep`, `viewerOf`, `analysisReadiness`, `blockers`, `agentLimitOf`, `unknownAgentLimit`, `agentRunLine`, `pageLoads`, `stalledAfterMs`, the three estimate helpers;
   - `guideFor` and `foundLines`: first the binding order of spec 3.4 (base card by first match inside the state's block, then the unsaved rule, then counts), then the table;
   - `planCounts` (with `fix`, `look`, `byReason`), `pageOptions`, `attentionItems`, `attentionLevel`, `needsLook`, `matchesSearch`, `filterRows`, `visibleRows`, `targetPhrase`, `planSentence`, `resolveTag`, `rowResolveTag`, `tagWord`, `foundSentence`;
   - `withKind`, `setParam`, `targetWay`, `unusedWays`, `withTargetWay`, `planGap`, `bulkSetManual`, `bulkSetAgent`, `discardDrafts`, `sheetNeighbours`;
   - `saveConsequence(state, looking)`, `saveWarning`, `planLock` (returns `PlanLock` with `canUnlock`), `canEditNow`, `editOffReason`, `actionsFor` with `looking`;
   - `approvalSummary` (new rule for `unmatched`, new `notRead`), `approvalLines(summary, minutes, agent)`, `unmatchedItems`, `unionRows`, `withoutRows`;
   - `resultLabels`, `codeSentence`, `cellNote`, `agentNote`, `rowOutcome`, `summarizeRows` (with `checks`), `verdict`, `defaultResultFilter`, `waitingForAgent`, `agentQueued`, `retryPlan`, `resultsHidden`, `joinResults`;
   - `reviewErrorView(error, { action })` with the table of spec 3.13, `analysisFailureText`.

Details that are easy to get wrong:

- `attentionReasons(row)` for a row without a plan returns `[]` (today `["No plan yet"]`).
- `attentionLevel` and the order "attention" look at the SAVED plan only. A draft never moves a row. The class filter looks at the edited plan. A draft with a gap only adds the row to the "Needs a look" filter.
- "Page could not be read" (`not_read`) has level look, not fix: there is nothing to fix.
- `guideFor`: `primary` is null for every card whose `turn` is "working"; the fix and look buttons of the looking card are secondary buttons.
- `guideFor` in state parsed: a role that cannot edit wins over readiness and over a failed planning; a readiness blocker wins over a failed planning.
- `planSentence` for `text_present` uses `params.text`, else `target.text` (the renderer does the same, `checklist_renderer.py:122-127`).
- The slider interval is 100 to 15000 (the renderer's cap), not 60000.
- `setParam` with `""` removes the key; the server refuses an empty text setting (`checklist_analysis.py:66-67`).
- `withKind` with the same kind returns a plan for which `samePlan` is true, and opening a row never creates a draft.
- No string of `guideFor` may contain "unsaved change" or "Nothing runs"; only `barWords.count` has the first.
- `rowOutcome` never returns "passed" for a row whose only non-manual cell is an AI suggestion.
- `verdict`: the numbers in `detail` add up to `counts.total`.
- `retryPlan` counts results (a row has two), and a result without a test name that is not an AI row is never retryable.
- `planGap` for a task with a word of `mutatingWords` names the word (`mutatingWordIn`), and that word may be Vietnamese.
- `reviewErrorView` for a 404 returns "Not available" unless `{ action: true }` is passed.

## Unit tests

Run with `node --experimental-strip-types --test` from `apps/dashboard/`. Existing assertions that change (line numbers of today's files):

`apps/dashboard/app/checklist-review-model.test.ts`

| Line | Today | Becomes |
|---|---|---|
| 22 | attention filter gives `[3, 4, 5]` | `[3, 4]` (row 5 has no plan) |
| 23 | a `RowFilter` literal with three fields | spread `noFilter` |
| 36 | `["No plan yet"]` | `[]` |
| 37 | `["Low confidence", "Set to manual: low confidence"]` | `["Claude was not sure"]` |
| 41 | `["Needs description fix"]` | `["Not found on the page (desktop)"]` |
| 84-85 | `withParam` | keep (the function stays); add the same cases for `setParam` with its own expectations (empty removes the key) |
| 90-92 | `/check kind/`, `/task/`, `/reason/` | `/what must be true/`, `/AI agent should try/`, `/checked by hand/` |
| 122-129 | old tag labels | `/2 elements match/`, `"Page could not be read"` for `resolve_missing`, `"No automatic check yet"`, `"Found on the page"`; tones unchanged |
| 145 | `unmatched: [2]` | unchanged with these rows, plus `notRead: []`; add a row with a missing mobile entry (counts, and is in `notRead`), a row with `resolve_missing` on both screens (in `notRead`) and a `cursor_on_hover` row with only a desktop entry (does not count) |
| 146-154 | `approvalText` regexes | assertions on `approvalLines` (the lines, the fourth line, no bracket when minutes is null, the AI line for the three states of `AgentLimit`); keep one assertion that `approvalText` still returns a string |
| 165-166 | `"Agent suggestion"`, `/not a verdict/` | `"AI suggestion"`, `/not a pass or a fail/` |
| 200 | `/^The element was not found/` | unchanged |
| 204 | `"brand new code"` | `"Reason code: brand_new_code"` |
| 220-225 | 18 distinct messages | still 18 distinct |
| 226 | `/another reviewer/` | `/second person/` |
| 227 | `/Reload/` | unchanged |
| 231 | `settingsLink === true` for `bridge_offline` | `undefined` for `bridge_offline`; `"vision"` for `dom_transfer_not_accepted` |
| 238, 239 | "The control plane is unavailable", "Cannot reach the control plane" | "The server is not responding", "Cannot reach the server" |
| 242 | `"Row 7: target missing."` | title `"Row 7 could not be saved"`, message starts `"Say how to find the element on the page."`, `openRow === 7` |
| 244 | `"Confirmation missing"` | `"Please confirm first"` |

`apps/dashboard/app/checklist-model.test.ts`

| Line | Today | Becomes |
|---|---|---|
| 54 | tooLargeView message "The file is larger than the upload limit." | "The file is larger than 5 MB. Keep only the checklist sheet and try again." |
| 59 | `/macros/` | unchanged |
| 60 | "The control plane rejected the request (brand_new_reason)." | "The file was refused (code: brand_new_reason). Give this code to an administrator." |
| 63 | `/already uploaded/` | `/uploaded before/` (the message of `duplicateView`; `describeError` for `duplicate_upload` returns title "This file is already in this project") |
| 65, 66 | control plane titles | "The server is not responding", "Cannot reach the server" |

Add tests (one `test(...)` per bullet):

- `stateView` for the eight cases of spec 2.2; `journey` statuses per state; `listNextStep` for the seven states.
- `viewerOf`: server block, missing block, `refusedAsAuthor`.
- `analysisReadiness`: each of the four blockers in order, ready, either argument null.
- `agentLimitOf` and `agentRunLine` with the examples of spec 4.4 plus the unknown limit, b below the limit, b = 1 and b = 0.
- `pageLoads` with the example of spec 4.4 and with a draft that turns a check row into a by-hand row.
- `minutesForPlanning`, `minutesForGroups`, `aboutMinutes` with the examples of spec 4.4, including the two measured points (20 -> [2, 8], 200 -> [17, 75]).
- `guideFor`: one assertion per row of the table in spec 3.4 (title and primary label); the invariants listed under "The guide" in spec 4.4, looped over every state, `looking`, `unsaved` 0 and 1, and the six viewer variants; the four overlap assertions written there; the analyzing card with `findAfterPlan` (the line names the condition "still open") and with `stalled`; the running card with `agentWaiting` (the progress label); the approved card names the website and the number of page loads.
- `foundLines` for a = 0, all found, some not found, some not read, both, and a = 1.
- `planCounts` with drafts (`fix`, `look`, `attention = fix + look`, `byReason`); `pageOptions`; `attentionItems` levels, one item for low confidence, `plan_source: "human"` removes look-level items, `not_read` has level look; `attentionLevel`; `needsLook` stays true for an edited row until saved.
- `matchesSearch` (accents, đ, digits); `visibleRows` order "attention" and "file"; a draft that creates a gap (an AI row whose task is emptied) leaves the order of `visibleRows` unchanged; the page filter.
- `checkKindSpec` has exactly the ten kinds of `checkKinds`; `planSentence` for each kind, for a missing value, for an agent row, for a by-hand row; `targetPhrase` precedence and "role without name is nothing".
- `resolveTag` for each line of spec 2.8; `rowResolveTag` screen suffix; `foundSentence` for each line of the table in spec 3.6; `tagWord`.
- `withKind` drops foreign keys; `setParam` types and removal; `targetWay`, `unusedWays`, `withTargetWay` with the examples of spec 4.4; `planGap` for each sentence of spec 3.6, including the id that is not in the row; a task containing "Đăng nhập" gives a sentence that contains `"đăng nhập"`, a task containing "submit" one that contains `"submit"`; `mutatingWordIn` with the examples of spec 4.4.
- `bulkSetManual` (no draft for an identical row), `bulkSetAgent` (keeps a task, skips a row with a mutating word, cuts at 500), `discardDrafts`, `sheetNeighbours`.
- `saveConsequence` (four states, and `looking`), `saveWarning` (the three cases and null), `planLock` (each row of its table, `canUnlock` false for a role that cannot edit even when `unlocked` is true), `canEditNow`, `editOffReason`; `actionsFor({ looking: true })` has `resolve === false` and `save === false`.
- `approvalSummary.notRead`, `unmatchedItems` with the example of spec 4.4, `unionRows`, `withoutRows`; the convergence of the approve fallbacks as a small simulation: a fake server holding `[3, 9, 12]` that answers like `checklist_execution.py:323-330`; starting from the browser list `[3, 9]` and from `[3, 7, 9]`, applying `unionRows` after a 409 and `withoutRows` after a 422, the server accepts within three requests.
- `rowOutcome` for each outcome, `summarizeRows` (with `checks`), `verdict` (the five headlines; the numbers named in `detail` add up to `total`; tone neutral when nothing failed but by-hand rows exist), `defaultResultFilter`, `waitingForAgent`, `agentQueued`, `agentNote`, `codeSentence` for every code of spec 2.10.
- `retryPlan` with the example of spec 4.4, with only `source_rejected` errors (`retryable` 0, `cannotRetry` > 0), with an AI row whose session failed, with `null`.
- `resultsHidden` for done (false), analyzed with counts (true), analyzed without counts (false), approved without counts (false).
- `reviewErrorView`: every row of the table in spec 3.13 (title), `{ action: true }` for a 404, `reload`, `openRow`, `settingsLink`; `analysisFailureText` for one code of each group of spec 2.11.
- `checklist-model`: `originOf`, `targetProblem`, `suggestedTarget`, `duplicateView` (three cases with their three messages), `duplicateUploadId`, `uploadWords.sheetOption`, `findWords.boxHint("")`.
- `checklist-storage`: remember, has, clear; the requester test and the age limit with the examples of spec 4.2; the old value "1" counts as nothing stored; a store that throws on every call; `null` store.
- Counts: the test of spec 4.4 "Counts".
- Glossary guard: the test of spec 4.4 "Glossary guard".

## Done criteria

From `apps/dashboard/`:

```bash
node --experimental-strip-types --test
node node_modules/typescript/bin/tsc --noEmit --incremental false
node ../../node_modules/eslint/bin/eslint.js .
```

- All three exit 0 (before this work: 112 tests pass). The untouched screens compile. You are the first frontend package, so the whole dashboard must be green when you finish (gate 1 of spec section 6).
- Every name of spec 4.2, 4.3 and 4.4 is exported with the signature written there. List in your report any name you could not deliver exactly.
- The glossary guard and the counts test pass.
- Report: the list of exported names, and the count of unit tests before and after.
