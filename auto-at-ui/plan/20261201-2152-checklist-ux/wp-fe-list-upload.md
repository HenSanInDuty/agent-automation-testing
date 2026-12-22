# Work package fe-list-upload

Agent: fe-developer. Depends on: fe-model (must be finished first). Runs in parallel with fe-plan and fe-results.

Read first: `spec.md` in this folder: the rules at the top, sections "3.1 List page", "3.2 Upload dialog", "3.12 Toasts", "3.15 Narrow screens", "4.2 Types, storage, DataTable (fe-model)", "4.3 Upload model", "4.8 List and upload components (fe-list-upload)", "5. Selector contract" (rows List and Upload), "6. Work packages" (the shared tree and the gates), "7.1 Looking at a screen: the harness". Paths are relative to `auto-at-ui/`.

## Goal

Make the entry to the feature easy for a first-time QA tester:

- The list says in the same words as the checklist page where each checklist is and what happens next, shows the file name, and remembers the project.
- The upload dialog says what the file needs before a file is chosen (two result columns, and that only rows with something in a result cell are read), names the project, puts the page address first with the websites the project may test, keeps its buttons in view, offers a way out when the same file was uploaded before, and can start planning with the same click through an acknowledgement box that is unticked every time.
- The Overview page links to Checklists.

## PRODUCTION SAFETY (read twice)

The owner's real checklists target a production site, and the local control plane on 127.0.0.1:7000 holds one of them.

- This dialog can start planning (`POST /analysis`). It may do so only after the person ticked the acknowledgement box in this opening of the dialog. Both boxes are unticked on open, after a file change and after a sheet change.
- The D3 tick (`rememberFindAfterPlan`) is written only after `POST /analysis` succeeded, with the `requested_by` of its answer. Never before, never on a refusal.
- "Use this file again" deletes an upload. Read the list again right before the delete and delete only when no checklist uses the upload (spec 3.2).
- Never start `next dev` by hand and never open the running stack (`localhost:3000`) to try the dialog: a create there makes a real checklist, and with the box ticked it sends text to Claude. The only way to look at a screen is the harness of spec 7.1; it cannot reach the control plane.
- Never open a production site, never touch `http://localhost:1000`.
- No git command that changes files (shared tree, nothing committed).

## Owned files (exclusive)

- `apps/dashboard/app/checklists/page.tsx`
- `apps/dashboard/app/checklists/_components/upload-dialog.tsx`
- `apps/dashboard/app/checklists/_components/map-columns.tsx`
- `apps/dashboard/app/page.tsx`

Do not touch: the model files (`apps/dashboard/app/checklist-*.ts`), `components/data-table.tsx`, any other component, `[id]/page.tsx`, the specs, the harness. If a word or a rule is missing from the model, report it; do not write the sentence in a component.

## What you consume (all from fe-model)

- `checklist-model`: `listWords`, `uploadWords`, `findWords`, `toastPlace`, `toastLong`, `columnRoles`, `columnProblems`, `problemText`, `suggestColumns`, `toColumnMap`, `isTooLarge`, `tooLargeView`, `errorView`, `targetProblem`, `targetProblemText`, `suggestedTarget`, `duplicateView`, `duplicateUploadId`.
- `checklist-review-model`: `stateView`, `listNextStep`, `analysisReadiness`, `analysisTarget`.
- `checklist-storage`: `readLastProject`, `writeLastProject`, `rememberFindAfterPlan`.
- `checklist-api`: `listChecklists`, `uploadChecklist`, `deleteChecklistUpload`, `createChecklist`, `requestAnalysis`.
- `generation-api` (existing, not owned by anyone here): `getPolicy`, `getVisionPolicy`, `getVisionProviders`.
- `components/data-table` with the new `stacked` prop; `components/agent-ui` (`CheckboxField`, `Hint`, `Notice`); `toast` from `sonner`, always with `toastPlace` or `toastLong` as the second argument.

## Changes

### 1. `checklists/page.tsx` (spec 3.1)

- Every string from `listWords` (eyebrow, title, description, upload button, project label, caption, column headers, loading words, empty state, no-project state).
- Columns, in order: Checklist, Status, Next step, Rows, Page to check, Created, with headers from `listWords.columns`. The link text stays the sheet name alone; the file name is a second muted line with `data-testid="checklist-filename"`, only when `row.filename` is set.
- Status cell: `const view = stateView(row.state)`; `<StatusBadge status={view.live ? "running" : row.state} tone={view.tone} className="normal-case">{view.label}</StatusBadge>`. `status="running"` is what makes the dot pulse (`apps/dashboard/app/components/status-badge.tsx:18`); the tone prop overrides the colour.
- Next step cell: `listNextStep(row.state)`.
- `<DataTable stacked ... />`.
- Project: in the effect that loads the catalogue (today `page.tsx:38-44`), select `readLastProject()` when that id is in the list, else the first. On change call `writeLastProject`. Read storage inside the effect, not during render (hydration).
- Pass to the dialog: `projectName` (the selected project's `name`), `existing` (`list.kind === "ready" ? list.value : null`), `lastTarget` (`existing?.[0]?.target_url ?? null`; the list is newest first, `apps/control-plane/infrastructure/persistence/checklist_repository.py:172-183`).

### 2. `upload-dialog.tsx` and `map-columns.tsx` (spec 3.2, items 1 to 12 and "Behaviour")

Implement the form order and every behaviour of spec 3.2 exactly. Points that need care:

- New props: `projectName`, `existing`, `lastTarget` (spec 4.8).
- The "Page to check" field moves out of the `preview && sheet && draft` block (today `upload-dialog.tsx:136-140`) to the top of the form, so it is visible before a file is chosen.
- Prefill: keep a `touched` flag for the address field (set by typing and by a "Use {origin}" button, cleared in `reset()`). Set the field to `suggestedTarget(origins, lastTarget)` when the dialog opens and again when the project policy read answers, each time only while `touched` is false. `reset()` sets it back to `suggestedTarget(origins, lastTarget)`, not to "".
- Three reads when the dialog opens (`open` turns true): `getPolicy`, `getVisionPolicy`, `getVisionProviders`, each in its own try/catch; a failure means "unknown" (`origins = null`, readiness `{ ready: null }`). Ignore late answers after the dialog closed.
- Before `createChecklist`: `targetProblem(targetUrl, origins)`; with a problem show `targetProblemText` under the field and send nothing.
- Exactly 8 comboboxes in the dialog (Sheet plus seven columns). The website buttons are plain buttons. Sheet options come from `uploadWords.sheetOption(name, hidden, rows)`.
- The two checkboxes are `HintedCheckbox` (`hinted-checkbox.tsx`) whose label is the text (`uploadWords.planNow`, `findWords.box`). Each hint is a sibling `Hint` tied by `aria-describedby` (`className="pl-[1.625rem] text-xs"`, as in `apps/dashboard/app/generation-dashboard.tsx:159-160`), never a child: the children of `CheckboxField` become the checkbox's accessible name, and the specs find the boxes by their exact names. `findWords.boxHint(targetUrl)` gets the current content of the address field.
- Both boxes are reset to unticked in `reset()`, in `chooseFile` and when the sheet select changes. The second one renders only while the first is ticked and is forced to unticked when the first is unticked.
- Submit with the first box ticked, in this order: `createChecklist`; `const answer = await requestAnalysis(apiUrl, created.id)`; when that succeeded and the second box is ticked, `rememberFindAfterPlan(created.id, answer.requested_by)`; then `onCreated`. On a refused or failed analysis: store nothing, `toast.warning(uploadWords.planNotStarted, toastLong)`, and still `onCreated`. Do not show the reason in the dialog.
- Skipped rows: compare `created.row_count` with `sheet.row_count` of the chosen sheet; `toast.message(uploadWords.skippedRows(created.row_count, sheet.row_count), toastLong)` when smaller.
- Duplicate (409 `duplicate_upload`): keep the chosen `File` in a ref; render `duplicateView(duplicateUploadId(error), existing, (state) => stateView(state).label)`: title, message, links, and the button `uploadWords.useAgain` only when `canReuse`. "Use this file again": first `const fresh = await listChecklists(apiUrl, projectId)`; if that read fails, show `errorView` and delete nothing; compute `duplicateView(uploadId, fresh.items, ...)` again; if it is no longer `canReuse`, render that view (the links) and delete nothing; otherwise `deleteChecklistUpload(apiUrl, uploadId)` and then the normal upload of the kept file. If the delete fails show `errorView`.
- Footer: make `DialogFooter` sticky at the bottom of the scrolling `DialogContent` (`max-h-[90svh] overflow-y-auto`, `upload-dialog.tsx:106`), with the dialog's background and a top border, so "Cancel" and the submit button are visible at 1280x720 and 390x844 with a mapped file.
- `onInteractOutside` prevented once `preview` is set. Escape, the X and Cancel behave as today (the upload is deleted).
- `map-columns.tsx`: legend `uploadWords.legend`; label = `columnRoles[].label` plus `uploadWords.optional` when not required; hints and problems from the model. Props unchanged.
- Accessibility at least as today: every field keeps a `Label`, hints stay linked with `aria-describedby`, errors keep `role="alert"`, focus stays inside the dialog.

### 3. `apps/dashboard/app/page.tsx`

Add the quick link and the getting-started step with exactly this copy (this file is a server component that already holds its copy inline, lines 9-21):

- quick link, after "Projects & Tests": `{ href: "/checklists", title: "Checklists", description: "Upload a QA spreadsheet and get it back filled in.", icon: ListChecks }` (`ListChecks` from `lucide-react`, already used by `checklists/page.tsx:2`).
- step, last: `{ title: "Check a QA spreadsheet", description: "Upload a checklist and let the platform fill in the results.", href: "/checklists" }`.

## Tests

No unit test file belongs to this package (the rules are in the model). Existing Playwright specs that pin this UI will fail until qa-specs updates them; that is expected. Things you changed that they pin (tell qa-specs in your report if you deviate):

- `workers/playwright/src/checklist-upload.spec.ts`: `getByLabel(/^Page/)` (line 60) now matches two fields ("Page to check" and "Page (optional)"), qa-specs switches to the exact label; label "Content" becomes "What to check" (lines 62, 88); /^Label/ becomes /^Text on the page/ (76); "Target URL" becomes "Page to check" (77); "Another role already uses this column." becomes "This column is already used for another field." (89); "Enter the page the checks run against." becomes "Enter the address of the page to check." (93); "File or column map rejected" becomes "This file cannot be used" (122); "No check rows were found" becomes "No rows to check were found" (146); "The control plane is unavailable" becomes "The server is not responding" (161); the too-large message (175).
- `workers/playwright/src/checklist-upload-qa.spec.ts`: lines 47-48 (duplicate), 56, 60, 66, 74, 87 (titles), 82, 88, 104, 181 ("Target URL"), 122 (label "Content" becomes "What to check").
- Kept on purpose: "Upload checklist", "Upload a checklist", "Checklist file", "Sheet", "Item", "Desktop result", "Mobile result", "Create checklist", "Cancel", "Choose a column.", "Reading the file...", "No checklists yet", exactly 8 comboboxes, one table on the list page, the link named by the sheet name.

## Done criteria

From `apps/dashboard/`:

```bash
node --experimental-strip-types --test
node node_modules/typescript/bin/tsc --noEmit --incremental false
node ../../node_modules/eslint/bin/eslint.js app/checklists/page.tsx app/checklists/_components/upload-dialog.tsx app/checklists/_components/map-columns.tsx app/page.tsx
```

- The unit tests pass; eslint on your files exits 0; `tsc` reports no error in a file you own. fe-plan and fe-results work in the same tree at the same time: an error that `tsc` reports in one of THEIR files goes into your report with the path and is not fixed by you (spec section 6).
- No user-facing sentence is written in the three checklist files; every string comes from `listWords`, `uploadWords`, `columnRoles`, `findWords` or a model function. The only inline copy is the two Overview entries.
- Looked at through the harness only (spec 7.1), from `workers/playwright/`, with `HARNESS_TAG=fe-list-upload`. First, before you edit anything, run `HARNESS_SCENE=list,parsed` once on the unchanged screens to confirm the harness works (it was not run in the plan stage) and keep those pictures as "before". Then: `HARNESS_SCENE=list,list-empty,upload,upload-two-sites`, and with a file: `HARNESS_SCENE=upload HARNESS_DO="file:Checklist file;;wait:500;;shot:mapped;;check:Send the text of these rows to Claude and start planning now;;shot:boxes"`. In the pictures at 1280x720 and 390x844: the list does not scroll sideways; with a mapped file both footer buttons are visible; the address is prefilled in `upload` (one website) and the two "Use" buttons show in `upload-two-sites`. The `.requests.txt` of these runs must hold no POST to `/analysis` unless a step ticked the box and pressed the create button.
- If port 3108 is in use, another package is running the harness: wait a minute and run again.
- Report: what you could not verify, and any selector that differs from spec section 5.
