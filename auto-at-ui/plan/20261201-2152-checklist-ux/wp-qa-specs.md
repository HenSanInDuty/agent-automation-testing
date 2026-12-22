# Work package qa-specs

Agent: qa. Depends on: all six other packages (finished first). Last package.

Read first: `spec.md` in this folder: the rules at the top, sections "1. Target flow", "3. Screens", "4.1 Backend JSON", "5. Selector contract", "6. Work packages" (gate 3), "7. Verification". Paths are relative to `auto-at-ui/`.

## Goal

The Checklists screens were redesigned (guided page, new words, new dialogs). Three Playwright specs and one API mock pin the old UI almost string by string. Bring the mock and the specs to the new UI, add the cases the new behaviour needs (above all the production-safety rules), run everything, take the screenshots, and bring the file graph up to date.

You test against a mocked control plane only. Never open or request mongchiton.vn or any production site. Never touch `http://localhost:1000`. Never start an analysis, a find-the-elements run, a checklist run or an approval on the local stack. Never start `next dev` without `CONTROL_PLANE_INTERNAL_URL=http://127.0.0.1:9` and never with `reuseExistingServer: true` (spec 7.2): those two settings are what keeps an unmocked request away from the local control plane, which holds a checklist that targets a production site. No git command that changes files.

## Before you start (gate 3)

From `apps/dashboard/`: the unit tests, `tsc --noEmit` and `eslint .` (spec section 7) all exit 0. If not, stop and report; do not edit a file under `apps/`.

## Owned files (exclusive)

- `workers/playwright/src/fixtures/checklist-api-mock.ts`
- `workers/playwright/src/checklist-dashboard.spec.ts`
- `workers/playwright/src/checklist-upload.spec.ts`
- `workers/playwright/src/checklist-upload-qa.spec.ts`
- `docs/graphs/checklist-dashboard.md` and anything else `hgraph sync` rewrites under `docs/graphs/`
- `plan/20261201-2152-checklist-ux/harness/` (written in the plan stage; you may update it once the mock has changed, for example to drop its own answers for the viewer block)
- `plan/20261201-2152-checklist-ux/qa/` (screenshots, report); `qa/dev-screens/` holds throw-away pictures of the other packages

Do not touch: any file under `apps/`. When a screen does not match spec section 5 or section 3, do not bend the spec file to the bug: report it with the selector, the expected text and what the page shows.

## Order inside this package

This is a large package. Work in three stages and run the specs after each: (1) the mock and the rewrites of the three existing specs, until the old 81 tests pass in their new form; (2) the safety tests (new tests 1 to 5, 20 and 21); (3) the other new tests, the screenshots, the graph, the report. If time runs out, report after a finished stage, never in the middle of one.

## Changes to the mock `fixtures/checklist-api-mock.ts`

All additive; defaults keep "viewer unknown, Claude readiness unknown, websites unknown" so a spec opts in.

| Add to `ChecklistApiState` | Default | Used by |
|---|---|---|
| `viewer: ChecklistViewer \| null` | `null` | returned as `viewer` on `GET /checklists/{id}` (omit the key when null) |
| `filename: string \| null` | `"checklist.xlsx"` | `filename` on the detail and on list items |
| `visionPolicy: Reply \| null`, `visionProviders: Reply \| null` | `null` = 404 | `GET /vision/policy`, `GET /vision/providers` |
| `projectPolicy: Reply \| null` | `null` = 404 | `GET /test-generations/projects/{id}/policy` |
| `decisionReplies: Reply[]` | `[]` | `POST /decision` answers with the first entry and removes it; when empty the scripted behaviour applies. Needed to script two refusals in a row |
| `requestedBy: string` | `"uploader@fixture.test"` | `requested_by` of every analysis answer (today a constant in `analysisOf`, line 173) |
| `statusCounts: Record<string, number>` | `{}` | `status_counts` of the detail; a save from state done sets it to the counts of the old results, so "Results are hidden" can be tested |
| `pages: string[]` | `["Home"]` | `buildRows` gives row n the page `pages[n % pages.length]` |
| `notReadRows: number[]` | `[]` | rows whose resolve is `{ count: null, reason: "resolve_missing" }` on both screens |
| `legacyRows: number[]` | `[]` | rows whose resolve is `{ count: null, reason: "kind_not_supported" }` on both screens and whose result cells are `manual` with code `kind_not_supported` (legacy data only; the current server cannot produce it) |

Also:

- Export helpers `readyPolicy` (`{ enabled: true, provider: "claude_cli", model: "claude-opus-5-5", codex: { dom_transfer_accepted: true, dom_transfer_provider: "claude_cli", ... }, max_requests_per_minute: 5, agent_loop_enabled: true, ... }`) and `readyProviders` (`{ items: [{ id: "claude_cli", bridge_readiness: { configured: true, online: true, authenticated: true, capabilities_qualified: true, model_access: "available", failure_code: null }, ... }] }`); shapes in `apps/dashboard/app/generation-types.ts:40-64`. The harness file `plan/20261201-2152-checklist-ux/harness/screens.spec.ts` has working examples of both.
- Row 5 (lines 91-92, 98, 156): it is a `network_state` check with no settings and the resolve reason `kind_not_supported`. Under the new model a row without its required settings is "Not complete" and would come first in every order, and the current server has a check for all ten kinds, so it cannot answer `kind_not_supported`. Change it to a complete row: params `{ url_pattern: "https://fixture.test/api/items", state: "loading", expect_text: "Loading" }`; resolve on both screens `{ count: 1, tag: "network", name: "2 request(s)", html_excerpt: "https://fixture.test/api/items\nhttps://fixture.test/api/news", requests: ["https://fixture.test/api/items", "https://fixture.test/api/news"] }` (the shape the server writes, `apps/control-plane/application/checklist_checks_dynamic.py:104-128`); result cells of row 5 become ordinary tested passes. The `kind_not_supported` case moves behind `legacyRows`.
- Line 230 `unresolvedOf`: also count a row whose entry has `count: null` with reason `resolve_missing` (it already does, because `null !== 1`); keep `kind_not_supported` and `not_applicable` excluded.
- Line 268: `plan_source: "edited"` becomes `"human"` (the server writes "human", `apps/control-plane/application/checklist_analysis.py:283`).
- Line 309: accept `POST /runs` with `{}` from state done (the server does, `apps/control-plane/application/checklist_execution.py:401-404`).
- `POST /checklists` (line 210): keep recording; the answer carries `filename`.
- Keep the request records (`analysisRequests`, `resolveRequests`, `decisions`, `runRequests`, `edits`, `deletedUploads`).

## Changes to `checklist-dashboard.spec.ts`

Line numbers are of today's file. Helpers: `badge` may use `page.getByTestId("checklist-status")`; `classSelect` uses the label "How row {n} is checked"; add `card = page.getByRole("region", { name: "Next step" })`, `primary = page.getByTestId("next-step-primary")`, `planTab` / `resultsTab`, and `d3Box = "When the plan is ready, also open the page and look for the buttons, links and texts the checks need"`.

| Lines | Test today | Update |
|---|---|---|
| 51-62 | every state shows its next step | primary label per state: parsed "Plan the checks with Claude", analyzed "Find the elements on the page", resolved "Approve plan", approved "Run on desktop and mobile", done link "Download the filled file". "Showing 196 of 196 rows": parsed has none, assert region "Rows read from your file"; in done click tab "Plan (196)" first. Also assert the journey's current step and the eyebrow per state. |
| 64-91 | analyse | card button, then dialog "Send your checklist text to Claude?" containing "196 rows", "Claude", "claude-opus-5-5", "the page address" and "No check runs until a second person approves the plan"; it must NOT contain "Nothing runs"; the D3 box is unticked; "Send and plan the checks"; body `{ accept_text_transfer: true }`; progressbar "Analysis progress" and `next-step-progress` "0 of 196 rows planned"; badge "Plan ready to review"; 196 class selects; `resolveRequests` stays EMPTY (box unticked); no more `GET /analysis`. |
| 93-103 | refused analysis | alert title "Claude cannot plan the checks yet", the `dom_transfer_not_accepted` sentence of spec 3.4 ("... for your organisation yet. A Tenant admin can allow it ..."), link "Open Vision settings" with href "/agent?settings=vision", the card button enabled again. |
| 105-144 | editing a class | the 200 ms check reads "1 unsaved change" (unchanged text, now in the bar); selector `select[aria-label="How row 12 is checked"]`; "Find the elements on the page" is absent while unsaved (card has no primary); after the save: no element with "unsaved change", NO button whose name starts with "Save changes" (was: disabled button, line 133), `resolveRequests` still empty; then click "Find the elements on the page", progressbar "Resolve progress", edit row 14: "Save changes (1)" is DISABLED while the progress bar shows and the bar holds "The page is being read for the plan as it was."; badge "Waiting for approval"; the edit survives and Save is enabled. |
| 146-158 | matched elements | button name; badge "Waiting for approval"; text "Found on the page" (row 5 too). The text "No automatic check yet" moves to a new test with `legacyRows = [5]`. |
| 160-175 | description fix and filters | /2 elements match/; "Needs a look" checkbox; count from `rows-shown`; label "How it is checked"; "Area"; "Open row 6" / "Open row 3". Choose Order "As in the file" where the test relies on file order. |
| 177-181 | every table control names its row | unchanged rule; run it in analyzed (Plan tab) and in done (Results tab). |
| 183-213 | row sheet | "Found on the page" inside `matched-desktop`; open the "Technical details" summary before reading the `code`; labels "Time between slides, in milliseconds, row 7" (value "3000"), "Must it stop while the mouse is over it?, row 7" (value "true"), "Words on it, row 7" (value "Item 7"); fill the interval with "4500" and "Words on it" with "Seven"; "Not saved yet."; Escape; bar "1 unsaved change"; "Save changes (1)"; expected PUT body: `target: { role: "link", name: "Seven" }` (the stored `text: null` is dropped by `relevant`), `params: { interval_ms: 4500, pause_on_hover: true }`, interval is a number. In state resolved with an unknown viewer there is no lock and no confirm. |
| 215-232 | approve | dialog lines inside `approve-lines`: "{checks} rows are checked automatically, on desktop and on mobile", "{agents} rows are for the AI agent", "{manuals} rows stay with a person"; the dialog holds "If anyone edits a row afterwards, this approval is cancelled." and does NOT contain "Plan id"; click "Approve only"; badge "Approved, ready to run"; one decision `{ approved: true, reason: null, plan_hash }`; "Run on desktop and mobile" enabled. |
| 234-256 | approval refusals | split into three tests (after `reviewer_is_author` the card no longer offers Approve). Texts: "You cannot approve your own checklist" + "Send them this page."; "The plan changed while you were looking" with "Reload"; 404 on the decision: "Your role does not allow this". |
| 258-272 | unresolved rows | new flow: `approve-not-found` shows "2 rows were not found on the page, or were found more than once", buttons "See row 3", "See row 9"; both approve buttons disabled; tick "Run these 2 rows anyway"; "Approve only"; exactly ONE decision with `accept_unresolved: [3, 9]`. Remove the alert assertions (264-267). |
| 274-324 | run and results | run button; progressbar "Run progress" with "0 of 10 parts done"; badge "Finished"; Results tab is active; the "Show" select has the value `problems` when the run has finished (the default is applied again at the change from running to done); select "All rows" before the seven-status loop; `passed-count` text of spec 3.11; "AI suggestion: {n}" in "Result counts"; link "Run details of row 2 on desktop"; link "What the AI agent did for row 17"; cell texts "AI suggestion" and "Advice only. Not counted as a pass."; link "Download the filled file" with the export href and the sentence "What was in those columns is replaced."; `Show` = problems gives header + 2 rows; button "Retry the checks that did not finish" sends `{ only_failed_batches: true }` and `retry-line` names "https://fixture.test/"; badges "Checks running" then "Finished". |
| 326-333 | while running | progress in the card; no class selects; no button starting with "Save changes"; heading "The checks are running". |
| 335-345 | refused run or edit | state approved: alert "The plan changed while you were looking"; press "Edit the plan" before touching the selects; save opens "Save and cancel the approval?", confirm it; alert title "Row 12 could not be saved" with "Say how to find the element on the page." and a button "Fix row 12"; "1 unsaved change" stays. |
| 347-373 | loading, no access, server failure | "The control plane is unavailable" becomes "The server is not responding"; the rest is unchanged. |
| 377-388 | polling stops on leave | button and dialog names. |

New tests (each at both viewports unless noted):

1. Safety: opening the page in each of parsed, analyzing, analyzed, resolved, approved, running, done sends no POST and no PUT (track requests as `trackRequests` does).
2. Safety: with the D3 box unticked, planning ends and no `POST /resolve` is sent.
3. D3: tick the box in the plan dialog; when planning ends exactly one `POST /resolve` is sent and the badge reads "Looking on the page".
4. D3: `sessionStorage` holds a valid tick (`{ at: Date.now(), by: "uploader@fixture.test" }` under the key of spec 4.2), then the page is loaded cold in state analyzed: no `POST /resolve`, the card shows "Find the elements on the page".
5. Safety: a save in state analyzed and in state resolved sends one PUT and no POST.
6. Author: `viewer = { is_author: true, can_edit: true, can_decide: true, can_run: true }` in resolved: no "Approve plan" anywhere, card "Ask a second person to approve", "Copy link for the second person", no decision request; with `problemRows = [3, 9]` the card also offers "Review the 2 rows that need a fix", which opens dialog "Row 3", and "Next row" leads to "Row 9".
7. Approver who may edit: `viewer = { is_author: false, can_edit: true, can_decide: true, can_run: true }` in resolved: card "Check the plan and approve it" with "What to check:"; no class selects until "Edit the plan"; after unlocking, an edit and Save opens "Save and give up approving?"; the card button "Show the {a} automatic checks" sets the select "How it is checked" to `check`.
8. Roles: `can_decide: false` in resolved shows "Waiting for approval" and no Approve; `can_run: false` in approved shows no Run button; with `can_run: false` the approve dialog has the single button "Approve plan". Role Reviewer, `viewer = { is_author: false, can_edit: false, can_decide: true, can_run: false }` in resolved, approved and done: `plan-lock` holds "Your role cannot change rows." and NO button "Edit the plan"; no class selects; in resolved the card does not contain "Do not change rows yourself".
9. "Approve and run the checks": one decision, then one `POST /runs` with `{}`, the Results tab is active.
10. Approve fallback converges: `problemRows = [3, 9]`, `decisionReplies = [409 unresolved_rows with row_nos [12]]`. Tick the box, "Approve only": the dialog stays open, lists rows 3, 9 and 12, shows "The rows changed while this was open.", the box is unticked. Tick "Run these 3 rows anyway", approve: the second decision carries `accept_unresolved: [3, 9, 12]` and the badge becomes "Approved, ready to run". A second test with `decisionReplies = [422 accept_unresolved_invalid with row_nos [9]]`: the list becomes row 3 only and the next request carries `[3]`.
11. Readiness: `visionPolicy` without acceptance in parsed: card "Claude cannot plan the checks yet", no "Plan the checks with Claude", zero analysis requests; after the mock turns ready, "Check again" brings the button back.
12. Failed planning: `failure_reason: "bridge_model_unavailable"` in parsed shows "Claude could not plan the checks" with the sentence of spec 2.11 and "Try again".
13. Plan tab: the "AI suggestion" overview card filters to the agent rows; a row shows its sentence (`row-sentence-1`); search "item 12" narrows the list; with `problemRows = [3, 9]` in resolved and Order "Needs a look first" the first two `tr[data-row-id]` are rows 3 and 9; `by-hand-note` is visible and names "to compare with the design"; with `pages = ["Home", "About"]` the `pages-note` is visible, the select "Page" exists and choosing "About" narrows the list; with the default pages there is no select "Page".
14. Bulk: tick "Select all {n} rows shown" under "Needs a look", "Change to" By hand with a reason, Apply, then at once click "Save changes ({n})" (at 390x844 this proves the toast does not cover the bar): one PUT whose rows are exactly those rows with `row_class: "manual"` and the reason.
15. Unsaved bar: "Discard changes" then confirm clears the count; an agent row with an empty task shows "Row 150: Write what the AI agent should try." and "Fix row 150" opens the sheet; Save is disabled meanwhile; while row 150 is being edited (its class changed in the table) it keeps its place in the list (compare the order of `tr[data-row-id]` before and after).
16. Row sheet: with `problemRows = [3, 9]` in resolved and the filter "Needs a look", "Next row" moves from row 3 to row 9 and keeps the unsaved edit of row 3; "Previous row" is disabled on the first row; "Save all changes (1)" sends the PUT; choosing "The exact text it shows" sends a target with only `text`. Network check: open row 5, the control "Which data request to delay or block, row 5" is a select; choose "https://fixture.test/api/news", save: the PUT body of row 5 has `params.url_pattern === "https://fixture.test/api/news"` and keeps `state` and `expect_text`.
17. Results: "Run everything again" opens "Run all checks again?" whose text names "https://fixture.test/", confirms and sends `{}` from done; the enlarge button opens the dialog with the large image; "See the plan of row 2" opens dialog "Row 2"; the verdict numbers add up to 196 (parse the second line of `results-verdict`).
18. Stacked layout at 390x844 only: "Open row 1" and the select of row 1 are inside the viewport width without scrolling; in Results the Mobile result of row 2 is inside the viewport width.
19. Settings link (one viewport): `/agent?settings=vision` has the "Vision settings" details open. If the agent page cannot be opened with this mock, report it and cover it in `vision-dashboard.spec.ts` terms without editing that file.
20. D3 safety, stale tick: `sessionStorage` holds a tick with `by: "someone-else@fixture.test"`, the page is loaded in state analyzing (`requestedBy` stays the default) and planning ends: no `POST /resolve`. The same with the right requester but `at` 31 minutes ago: no `POST /resolve`.
21. Coming back: state analyzed with `resolveStarted = true` and `resolvePolls = 0`, cold load: the mock's `GET /resolve` answers `checklist_state: "resolved"`; the page shows the step 4 card ("Check the plan and approve it" for an unknown viewer) and sends no POST.
22. Page not read: `notReadRows = [11]` and `problemRows = [3]` in resolved as approver: the card holds "The page could not be read for 1 of the"; the approve dialog shows `approve-not-found` with row 3 and `approve-not-read` with row 11 and "they are looked for again"; one box "Run these 2 rows anyway"; the decision carries `[3, 11]`. Row 11's sheet shows "Page could not be read" and "You do not need to change this row".
23. Results hidden: state done, press "Edit the plan", change a row, save and confirm "Save and start a new review?": the Plan tab is active; the Results tab shows "Results are hidden" and no matrix (`[data-status]` count 0).
24. AI limit: `visionPolicy = readyPolicy` (limit 5) in resolved. The fixture has 10 agent rows (17, 34, 51, 68, 85, 102, 119, 136, 153, 187; row 170 is by hand; take the number from `state.rows` rather than typing it): the approve dialog line reads "10 rows are for the AI agent. It takes 5 rows per run, so 5 will stay Not run yet". With `agent_loop_enabled: false`: "The AI agent is not switched on for this server".
25. Plan dialog for a possible approver: `viewer = { is_author: false, can_edit: true, can_decide: true, can_run: true }` in parsed: the dialog holds "If you start planning, you become an author of this plan".
26. Legacy data (one viewport): `legacyRows = [5]` in resolved: row 5 shows "No automatic check yet" and the approve dialog has the fourth line.

## Changes to `checklist-upload.spec.ts` and `checklist-upload-qa.spec.ts`

Renames (today's lines): `getByLabel(/^Page/)` (upload 60) becomes the exact label "Page (optional)", because the new field "Page to check" starts with the same word; "Content" becomes "What to check" (upload 62, 88; qa 122); /^Label/ becomes /^Text on the page/ (76); "Target URL" becomes "Page to check" (upload 77, 144, 147; qa 82, 88, 104, 181); "Another role already uses this column." becomes "This column is already used for another field." (89); "Enter the page the checks run against." becomes "Enter the address of the page to check." (93); "File or column map rejected" becomes "This file cannot be used" (122) and the macro sentence (123); "No check rows were found" becomes "No rows to check were found" (146); "The control plane is unavailable" becomes "The server is not responding" (upload 161; qa 56, 60, 87); the too-large message (upload 175); qa 47-48 become "This file is already in this project" and, with an empty list, "no checklist was made from it"; qa 66 "Request refused" becomes "That did not work" and 191's pattern gains it; qa 74 becomes "Cannot reach the server". The "Page to check" field is now visible before a file is chosen; tests that expect an empty field keep working with the default mock (policy unknown, no last target).

Kept: the count of exactly 8 comboboxes (72-74), Escape closes and deletes the upload (114-116), focus stays in the dialog (110-113), the list assertions (38-47, 183).

New tests:

- The list shows status "Waiting for approval", next step "A second person approves" and the file name for a resolved checklist; a running one shows "Open it to see progress and results"; the project chosen is kept after a reload.
- Before a file is chosen the dialog holds "Only rows that already have something in one of those cells are read" and "A second person has to approve the plan before the checks run."
- `projectPolicy` with one website prefills "Page to check", also when that answer arrives after the dialog opened (hold the reply); typing in the field first keeps what was typed. With two websites the buttons "Use {origin}" fill it. An empty list disables the file input and shows the link "Open project settings". A disallowed address stops before any `POST /checklists`.
- Ticking "Send the text of these rows to Claude and start planning now" sends `POST /checklists` then `POST /analysis` with `{ accept_text_transfer: true }` and lands on the checklist page. The two checkboxes are found by their exact names (the hints are not part of the names). With the second box also ticked the checklist page sends one `POST /resolve` when planning ends, and without it none.
- Tick stored only after success: both boxes ticked and `replies.analysis` = 409 `dom_transfer_not_accepted`: the toast holds "planning did not start. Press Plan the checks with Claude", the checklist page opens, and `sessionStorage` has no key that starts with `auto-at.checklists.find-after-plan.`.
- Both boxes are unticked after reopening the dialog and after choosing another sheet.
- The same file with a listed checklist shows "Open Home (...)" and "save a copy of the file"; with none, "Use this file again" sends one more `GET /checklists`, then the DELETE, then uploads again; when that second list answer now holds a checklist with the upload, no DELETE is sent and the link "Open Home (...)" appears.
- Both footer buttons are inside the viewport with a mapped file at 1280x720 and 390x844.

## Graph

From `auto-at-ui/`:

```bash
hgraph sync checklist-dashboard --apply
hgraph check
```

New files to expect in the graph: `apps/dashboard/app/checklist-storage.ts`, `checklist-storage.test.ts`, any split model file, and under `apps/dashboard/app/checklists/_components/`: `plan-tab.tsx`, `plan-overview.tsx`, `bulk-bar.tsx`, `file-preview.tsx`, `results-tab.tsx`, `screenshot-dialog.tsx`, `journey.tsx`, `next-step-card.tsx`, `unsaved-bar.tsx`, `plan-dialog.tsx`, `approve-dialog.tsx`. Update the human-written paragraph of `docs/graphs/checklist-dashboard.md` (line 87) if it names functions that no longer exist.

## Done criteria

Commands: spec.md section "7.2 Playwright specs" (worker tsc, eslint on the four files, the three checklist specs and `vision-dashboard.spec.ts` against the dev server on port 3108 that the config starts with `CONTROL_PLANE_INTERNAL_URL=http://127.0.0.1:9`, the config written outside the repo), then the dashboard unit tests, tsc and eslint once more.

- 0 failed and 0 skipped in the three checklist specs. Report the test count (before: 81).
- `vision-dashboard.spec.ts`: report passed, failed, skipped. A failure that also happens without this work is reported as pre-existing, with the reason you know it (nothing is committed, so there is no earlier commit to compare with; compare with the failure text of an earlier report under `plan/` if there is one, else say that it could not be proven).
- `hgraph check` clean.
- The 25 screenshots of spec section 7.2, at both sizes, under `plan/20261201-2152-checklist-ux/qa/screens/`. Look at each one (two per tool call at most) and note anything that reads badly for a first-time tester. In 14 and 15 a toast is on screen: it must not cover the unsaved bar.
- A short report `plan/20261201-2152-checklist-ux/qa/report.md`: commands run, counts, every place where the UI differs from spec section 3 or 5, and what was not verified.
