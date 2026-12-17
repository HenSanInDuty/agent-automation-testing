# Work package fe-plan

Agent: fe-developer. Depends on: fe-model (must be finished first). Runs in parallel with fe-list-upload and fe-results. fe-page integrates what you build.

Read first: `spec.md` in this folder: the rules at the top, sections "2. Glossary", "3.5 Plan tab", "3.6 Row sheet", "3.15 Narrow screens", "4.4 Review model", "4.5 Plan components (fe-plan)", "4.9 Compatibility while packages land", "5. Selector contract" (rows Plan, Page file preview, Sheet), "6. Work packages" (the shared tree and the gates), "7.1 Looking at a screen: the harness". Paths are relative to `auto-at-ui/`.

## Goal

Today the plan is a table of 196 dropdowns saying Check / Agent / Manual; what a row checks is behind one "Open" button per row, in a form with raw field names (role, name, literal id, interval ms). A non-developer cannot review it. Build the Plan tab and the row sheet so that:

- the tab opens with what Claude planned (four counts that filter), says why rows are left by hand, and warns when the file names several pages;
- every row says in one sentence how it is checked and what was found on the page;
- rows that need a fix come first, then rows worth a look; rows can be searched and changed several at once;
- the row sheet shows what was found before the editor, asks "Find it by" as one choice, shows the settings of the chosen check in plain words, walks to the previous and next row, and can save.

All rows of the shown list stay in the DOM in the plan table: no paging, no virtualisation, no collapsed sections. (The file preview is exempt, spec 3.5.)

## PRODUCTION SAFETY (read twice)

The owner's real checklists target a production site, and the local control plane on 127.0.0.1:7000 holds one of them.

- Your components send no request at all. They only call the callbacks they are given. Keep it that way: no `fetch`, no import from `checklist-api`.
- Never start `next dev` by hand and never open a checklist page of the running stack (`localhost:3000`): opening one already calls `GET /resolve` or `GET /results`, which write, and puts a run one click away. The only way to look at a screen is the harness of spec 7.1; it cannot reach the control plane.
- Never open a production site, never touch `http://localhost:1000`, never start an analysis, a find-the-elements run, a checklist run or an approval on the local stack.
- No git command that changes files (shared tree, nothing committed).

## Owned files (exclusive), all in `apps/dashboard/app/checklists/_components/`

- `review-table.tsx` (existing: `RowFilters`, `ReviewTable`)
- `row-sheet.tsx` (existing: `RowSheet`)
- new `plan-tab.tsx` (`PlanTab`), `plan-overview.tsx`, `bulk-bar.tsx`, `file-preview.tsx` (`FilePreview`)

Do not touch: the model files, `components/data-table.tsx`, `[id]/page.tsx` (fe-page wires your components), any shared component, the specs, the harness. If a word or a rule is missing from the model, report it; do not write the sentence in a component.

## Interfaces you implement

Exactly the exports and props of spec "4.5 Plan components (fe-plan)" (write no return type). Existing props of `RowFilters`, `ReviewTable` and `RowSheet` stay valid and required as today; every new prop is optional, so the current `[id]/page.tsx` (lines 267-268, 272) keeps compiling until fe-page replaces it.

## What you consume (all from `checklist-review-model`, spec 4.4)

`planWords`, `sheetWords`, `rowClasses`, `rowClassLabels`, `planCounts`, `pageOptions`, `attentionItems`, `visibleRows`, `areaOptions`, `noFilter`, `planOf`, `setDraft`, `withClass`, `planSentence`, `rowResolveTag`, `resolveTag`, `foundSentence`, `clip`, `checkKinds`, `checkKindSpec`, `kindLabel`, `withKind`, `setParam`, `withField`, `withTarget`, `targetWay`, `unusedWays`, `withTargetWay`, `targetWays`, `targetWayLabels`, `targetFieldLabels`, `targetFieldHints`, `roleChoices`, `targetPhrase`, `manualReasonOptions`, `manualReasonText`, `sentenceCase`, `planGap`, `bulkSetManual`, `bulkSetAgent`, `discardDrafts`, `viewports`, `toasts`, `toastPlace`, type `PlanLock`. Components: `DataTable` (with `stacked`), `Section`, `StatusBadge`, `EmptyState`, `Notice`, `Disclosure`, `CheckboxField`, `Hint` (`components/agent-ui.tsx`), `Checkbox`, `NativeSelect`, `Input`, `Textarea`, `Button`, `Sheet*` (`components/ui/sheet.tsx` has `SheetFooter`), `toast` from `sonner`.

## Changes

### 1. `plan-tab.tsx`

Composes, top to bottom: `PlanOverview`; the notices of spec 3.5 in their order (rows Claude could not plan; the by-hand note, `data-testid="by-hand-note"`; the several-pages note, `data-testid="pages-note"`, with `props.targetUrl`); the lock notice (`data-testid="plan-lock"`: `props.lock.text`, and the button "Edit the plan" calling `props.onUnlock` only when `props.lock.canUnlock`); the Rows section with `RowFilters` (pass `pages={pageOptions(rows)}`), `BulkBar` (only when `props.editable`), `ReviewTable`. Copy and layout: spec 3.5.

- `shown = visibleRows(rows, drafts, filter)`.
- Class change in the table: `onDraftsChange(setDraft(drafts, row, withClass(plan, rowClass)))`.
- Selection (`Set<number>`) is local state. Clear it when `filter` changes and when `drafts` becomes empty after having had entries. Only rows in `shown` can be selected.

### 2. `plan-overview.tsx`

Four card buttons from `planCounts(rows, drafts)` and `planWords.cards`, each with `aria-pressed` and the accessible name `planWords.cardName(label, n)`. The fourth card shows `counts.attention` and the caption `planWords.attentionCaption(counts.fix, counts.look)`. Pressing sets `{ ...filter, rowClass }` or `{ ...filter, attention: true }`; pressing the active one clears that part. Two cards per row at 390 px.

### 3. `review-table.tsx`

- `RowFilters`: add the search input (first), rename the class filter label to `planWords.how` with first option `planWords.anyWay`, add the "Page" select (label `planWords.page`, first option `planWords.allPages`; rendered only when the optional prop `pages` has more than one entry), the "Order" select, the "Clear filters" button, and put the count in its own element with `data-testid="rows-shown"`. Keep: `role="group"` `aria-label="Filter rows"`, native selects, the checkbox "Needs a look", option values `all` / `check` / `agent` / `manual`.
- `ReviewTable`: the columns of spec 3.5 with `<DataTable stacked>`. Keep: the caption, the native class select (the specs set its value through `HTMLSelectElement`), option values, one "Open row {n}" button per row, the empty state. The select's `aria-label` becomes `planWords.howRow(n)`. The select column is rendered only when `selected` and `onSelectedChange` are passed and `editable` is true. Before a plan exists the cell shows nothing editable (this table is no longer used in parsed and analyzing; `FilePreview` is).
- Every `select`, `input` and `button` inside the table has an `aria-label` that contains "row {n}" (a spec checks this for all table controls). The Radix `Checkbox` is a button: give it `aria-label={planWords.selectRow(n)}`.
- Page text (`item`, `content`) is rendered as text only.
- The table renders the rows in the order it is given; it never sorts. The order comes from `visibleRows`, which reads the saved plan only, so a row does not move while it is edited.

### 4. `bulk-bar.tsx`

Spec 3.5 "Bulk bar". It sits outside the `<table>`. The "Reason" select lists `manualReasonOptions`. "Apply" calls `bulkSetManual` or `bulkSetAgent` and hands the new drafts to `onDraftsChange`; then `toast.message(toasts.bulkApplied(n, label), toastPlace)` (top centre, so it does not cover the unsaved bar); skipped rows go into the Notice. "Undo changes in these rows" = `discardDrafts(drafts, selected)`.

### 5. `file-preview.tsx`

Spec 3.5 "File preview": first 10 rows, "Show all {N} rows" / "Show fewer", plain table with `stacked`, no controls per row.

### 6. `row-sheet.tsx`

Spec 3.6, block by block. Points that need care:

- Order of blocks: From your file; the sentence; What we found on the page; How this row is checked; sticky footer.
- Keep: `SheetTitle` "Row {n}" (the specs find the dialog by this name), `data-testid="matched-{viewport}"`, the excerpt as text inside one `<code>` cut with `clip` to 200 characters, never `dangerouslySetInnerHTML`.
- "Find it by": the chosen way is local state per open row, initialised from `targetWay(plan.target)`. Changing the select calls `withTargetWay(plan, way)`. Opening a row and closing it without typing must not create a draft: call `onChange` only from a user event.
- "Kind of element": a select of `roleChoices`; "Other" shows a free text input (`maxLength` 40) with the hint `sheetWords.otherKindHint`. A stored role that is not in `roleChoices` selects "Other" and fills the input.
- Settings: render every field of `checkKindSpec[kind].fields`; value from `plan.params[key]`, empty when absent; write with `setParam(plan, key, raw)`. For a number keep the typed text in local state so the field can be emptied. A choice field (`type === "choice"`) is a native select with the first option `sheetWords.notSet`; when the stored value is not among `choices`, add it as one more option with its own text. For `network_state.url_pattern`: when `row.resolve?.desktop?.requests?.length` the field is a native select of those addresses (first option `sheetWords.notSet`; a stored value that is not in the list is one more option), otherwise a text input.
- By hand: the select lists `manualReasonOptions`; a platform reason already stored is listed first with `sentenceCase(manualReasonText(code))`.
- Controls are disabled when `editable` is false; then show `offReason` (nothing when it is null or undefined).
- Every control: visible `Label` plus `aria-label={sheetWords.control(label, n)}`.
- Footer: Previous and Next call `onGo(position.prev)` / `onGo(position.next)`, are disabled when that is null, keep focus on themselves, and are hidden when `position` or `onGo` is missing. On the last row "Next" is disabled; do not close the sheet. "Save all changes ({n})" is shown when `onSave` is passed and `unsaved > 0`; disabled when `saveBlocked` is set (put that text in `title` and next to the button) or `saving`. `saveBlocked` may be a gap of another row or the sentence that the page is still being read; show whatever text you get.
- The sheet stays `w-full sm:max-w-lg`; content scrolls, the footer does not. At 390 px Previous and Next show an arrow icon only but keep their accessible names.

## Tests

No unit test file belongs to this package. The Playwright specs that pin this UI fail until qa-specs updates them; expected. What they pin today and you change (`workers/playwright/src/checklist-dashboard.spec.ts`): the label "Class of row {n}" (lines 30, 82, 109, 329); "Not analysed" (67); "Matched 1 element", "Will be checked by hand", "Needs description fix (2 matched)" (152, 153, 162, 191); the filter label "Class" (168, 170); the sheet's `aria-label`s "Parameter interval ms of row 7", "Parameter pause on hover of row 7", "Target name of row 7", "Target text of row 7", "Check kind of row 7" (199-204); "Edited, not saved yet." (205). What you must keep so the rest of the specs survive: listed under "Keep" above, plus "Showing {x} of {y} rows", "Needs a look", "Area", "Open row {n}" (exact).

## Done criteria

From `apps/dashboard/`:

```bash
node --experimental-strip-types --test
node node_modules/typescript/bin/tsc --noEmit --incremental false
node ../../node_modules/eslint/bin/eslint.js app/checklists/_components/review-table.tsx app/checklists/_components/row-sheet.tsx app/checklists/_components/plan-tab.tsx app/checklists/_components/plan-overview.tsx app/checklists/_components/bulk-bar.tsx app/checklists/_components/file-preview.tsx
```

- The unit tests pass; eslint on your files exits 0; `tsc` reports no error in a file you own, with the UNCHANGED `[id]/page.tsx` (it still passes only the old props). fe-list-upload and fe-results work in the same tree at the same time: an error that `tsc` reports in one of THEIR files goes into your report with the path and is not fixed by you (spec section 6).
- No user-facing sentence is written in your files; everything comes from the model.
- Selectors match spec section 5 (rows Plan, Sheet, file preview). Report any difference.
- Looked at through the harness only (spec 7.1), from `workers/playwright/`, with `HARNESS_TAG=fe-plan`. Until fe-page lands the old page renders only `RowFilters`, `ReviewTable` and `RowSheet`, so check those: `HARNESS_SCENE=analyzed,resolved-approver-problems` and `HARNESS_SCENE=resolved-approver-problems HARNESS_DO="click:button:Open row 3"`. In the pictures at 1280x720 and 390x844: the table does not scroll the page sideways; the sheet footer stays in view. `PlanTab`, `PlanOverview`, `BulkBar` and `FilePreview` cannot be seen until fe-page lands; say so in the report. If port 3108 is in use, another package is running the harness: wait a minute and run again.
