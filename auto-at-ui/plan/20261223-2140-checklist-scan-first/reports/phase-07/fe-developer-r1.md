STATUS: DONE

# Phase 7 B1: dashboard, scan inside the planning box (fe-developer, round 1)

CONTEXT_CHECK
- conventions: `docs/code-standards.md` (an index of `AGENTS.md`; read). It has no dashboard rules, so I followed the neighbouring files of the same kind (words in `checklist-words.ts`, pure rules in a `*-model.ts`, spec compares strings). No CONVENTION_ISSUE.
- graphs: `checklist-dashboard` (read); `checklist-upload` and `vision-dashboard` are related, untouched.
- blast radius: 31 files depend on the files I edited, 29 files they depend on (`hgraph brief` on 9 files, depth 2).

## Impact inventory (as done)

- Screens: `/checklists/[id]` (plan box, scan line, next-step card, the old find-after-plan code), `/checklists` upload dialog.
- Components: `plan-dialog.tsx` (one box, `onConfirm(readPage)`), `upload-dialog.tsx` (find box and its storage call removed), `[id]/page.tsx` (see "Behaviour changes"). `journey.tsx` not changed: six steps kept (design Q4).
- New files: `checklist-scan-model.ts` (pure rules), `checklist-scan.test.ts`. Ladder: no new component; the scan line reuses `<p data-testid="page-read-line">` and `pageReadLine`; the cards reuse `guideFor`; the box reuses `HintedCheckbox`; `cropUrl` reuses `artifactDownloadUrl`. The model file is separate because `checklist-review-model.ts` is already 1254 lines.
- State and data: no store or query key. `AnalysisStatus.scan` added; `TargetRef.element`, `ResolveEntry`/`ResolvePart` `source/element/crop/facts`; `PageMap`, `ScanElement`, `ScanRequest`, `ScanStatus` types; `getPageMap`, `cropUrl` in `checklist-api.ts`.
- Backend contract: I mirrored the code that exists in the tree (`api/v1/routes/checklist_analysis.py` `ScanResponse`, `application/checklist_analysis.py` `page_map_view`, `application/checklist_map.py` `_match`), not only the phase-05 text. See "Deviations".
- Design tokens: none new; only words.
- States covered: loading (scan running), empty (no elements), error (3 reasons + generic), no permission (404 of find swallowed code is gone with the auto path), long text (150 rows), offline unchanged.
- Responsive: dialog, card and scan line viewed at 1280 and 390; all 222 specs run both widths with the overflow checks.
- A11y: one native checkbox with its hint as `aria-describedby` (spec asserts the description); card buttons are real buttons.

## What changed (by file)

- `apps/dashboard/app/checklist-types.ts`: `ScanState`, `ScanStatus`, `PageMap`, `ScanElement`, `ScanScreen`, `ScanRequest`, `CropRef`, `ResolveFacts`; `TargetRef.element`; `AnalysisStatus.scan?`.
- `checklist-api.ts`: `getPageMap` (GET `/page-map`), `cropUrl`.
- `checklist-words.ts`: `pageReadWords.box` = "Scan the page first", hint rewritten; new `scanWords` (all scan-line states and the two cards); `toasts.findAuto` removed; `targetFieldLabels.element` added (required by the `Record<keyof TargetRef, string>` type; not `checkKinds`/`checkKindSpec`).
- `checklist-model.ts`: `findWords.box`/`boxHint` removed (`beforeApproval` stays).
- `checklist-review-model.ts`: `GuideInput.findAfterPlan` removed, `GuideInput.map?: MapGuide | null` added, `guideFor` branches (below), planning-card promise line removed.
- `checklist-scan-model.ts` (new): `hasPageMap`, `scanLine`, `scanTime`, `bindingOf`, `mapCounts`, `mapGuide`, `requestLabel`.
- `checklist-storage.ts`: find-after-plan code deleted (the file keeps only the last-project functions; `pick` lost its unused `area`).
- `plan-dialog.tsx`, `upload-dialog.tsx`, `[id]/page.tsx`: as in the inventory.
- Tests: `checklist-scan.test.ts` (new, 20 tests); edited `checklist-storage.test.ts`, `checklist-model.test.ts`, `checklist-review-rules.test.ts`, and a mechanical removal of `findAfterPlan: false` in `checklist-multitarget/results/second-person/review-rules.test.ts`.
- Worker: `fixtures/checklist-api-mock.ts` (scan state `scan.mode` old/none/running/done/partial/failed/empty, `unmatched`, `unsure`, `rowTotal` for the 150-row variant, `GET /page-map`, crop ids served by the existing artifact route as a 1 px PNG, rows matched by the scan with `element` and `source: "scan"`, straight to `resolved` when nothing is unmatched); `checklist-dashboard.spec.ts`; `checklist-upload.spec.ts`.
- Graph: `docs/graphs/checklist-dashboard.md`.
- Evidence in this folder: `pw-dashboard.config.cjs` (private next dev on 3108, dead upstream), `run-*.txt`, `hgraph-check.txt`, `shots/*.png`.

## Behaviour changes

1. One box "Scan the page first", ticked by default, in the plan dialog (also "Plan again") and in the upload dialog; `read_page` is sent as a real boolean as before.
2. No search starts by itself, on open or after planning or after a save. `findElements()` runs only from the button. A tick written by the old build in `sessionStorage` is ignored (spec seeds one and asserts nothing starts).
3. Scan line (`page-read-line`): with a `scan` answer it speaks of scanning, 7 states: running (with "desktop done, mobile in progress"), done (counts and time), partial (one screen), failed (timeout / load_failed / too_large / other, server codes `not_in_time`, `run_failed`, `run_missing`, `map_invalid`, `no_scan` folded in), empty map, origin not allowed, disabled, and "you chose not to". Without `scan` (older server) it is `pageReadLine` unchanged. In `resolved` the line is shown only when a map exists.
4. Card, only when a map exists (`scan.state` done or partial): `resolved` and may approve: title "Check the N uncertain rows, then approve" (N = unsure below 0.6 + unbound; N = 0 gives "Approve the plan"), a line "Claude matched X of Y rows...", button "Approve the plan" and "Show the N rows". `analyzed` with check rows that have no `resolve`: title "N elements are not matched yet", button "Find the other N elements". The "ask a second person" card gets the same facts. No map: `guideFor` output is deep-equal to before (unit test compares `map` absent, null and undefined across states and viewers).
5. `GET /analysis` is now also read in `resolved` (to get `scan`); a failure of it only hides the line.

## Command output (real)

`npm test` (apps/dashboard):
```
ℹ tests 339
ℹ pass 339
ℹ fail 0
```
`npm run typecheck`: no output after `tsc --noEmit` (clean). `npm run lint`: no output after `eslint .` (clean). `npx tsc --noEmit` in `workers/playwright`: exit 0, no output. `npx eslint` on the 3 worker files I touched: no output (clean). The worker's `npx eslint src` has 22 errors in other files that I did not touch (for example `vision-outcome-capture.spec.ts` `no-explicit-any`); I did not look at them further.

Spec on the harness (private `next dev` on 3108, `CONTROL_PLANE_INTERNAL_URL=http://127.0.0.1:9`, the API is the mock; config `pw-dashboard.config.cjs`):
- the whole `checklist-dashboard.spec.ts` is 222 tests (Playwright does not shard a single file, so I ran it in three runs): `--grep 1280x720` `109 passed (8.1m)`; `--grep 390x844` `110 passed (8.5m)`; the 3 tests without a viewport: 2 passed and 1 failed in the first run (`settings link target › /agent?settings=vision`, `Timed out 15000ms ... element(s) not found`, the first cold compile of `/agent`), then `2 passed (12.6s)` on a second run of the same group. So all 222 have passed, one of them on the second try.
- new `page scan` group (19 tests x 2 widths): `38 passed (3.0m)`, run twice (the second after the last code edit).
- groups I edited (plan, page reading, no search starts, replan, every state shows, coming back): `44 passed (4.7m)`.
- `checklist-upload.spec.ts`: `58 passed` and 2 failed in the first run (`both footer buttons stay inside the screen with a mapped file`, both widths); I fixed the test (see "Test change worth a look"), then `--grep "footer buttons"` passed (exit 0).
- One `Page crashed` (memory) on one `page scan` test in an aborted shard run; the same test passed in all later runs.

## Test change worth a look

`checklist-upload.spec.ts` "both footer buttons stay inside the screen": it used `scrollIntoViewIfNeeded` on the last hint. With one hint fewer in the dialog the hint is already "in view" though partly under the sticky footer, so the check failed. This is a property of the test, not of the dialog (I looked at the layout: the hint is clear of the footer when the dialog is scrolled to its end). The test now scrolls to the end first.

## Deviations and things to know

1. Hint wording: design says "Claude gets the element names and a picture of each". Claude gets names only (the pictures are for the person). The memory of the user's consent (names only to Claude) and the backend (crops are artifacts) agree, so the hint says "Claude gets the names of the elements it finds (never a picture) ... you see a picture of each when you review". Please confirm.
2. The phase text says reasons `timeout`, `load_failed`, `too_large`; the backend sends `not_in_time`, `run_failed`, `run_missing`, `map_invalid`, `no_scan`, `nothing_scanned`. I handle both. `ScanStatus.viewports` is `{desktop: boolean, mobile: boolean}` in `/analysis`, but `{w, h, scanned, count, unnamed}` in `/page-map`. Elements carry `kind`, `region`, `selectable`, `crop: {view: {run_id, artifact_id} | null}` (not a boolean), requests carry `fields: string[]` and `body_read`. I followed the backend code, not the survey.
3. `getPageMap` exists and is tested but `[id]/page.tsx` does not call it: this phase has no screen that uses the map itself (the line and cards use `scan` and `row.resolve`), and an unused state would fail lint. Phase 08 wires it with the crops and picker.
4. "Scan again" button: not built (optional in the design).
5. The scan time is shown in the browser's time zone; specs pin `timezoneId: "UTC"`.
6. Edge: an older checklist on a new server (`scan.state = none`) that was planned with the box unticked now reads "The page was not scanned (you chose not to)." instead of "...not read...". The data cannot tell it from a new plan with the box unticked. All other no-map cases keep the old line.
7. `bindingOf` calls a row "matched" when its `resolve` has `source: "scan"`, "unsure" at confidence below `lowConfidence` (0.6), "by_hand" when the plan describes the element, "unbound" when nothing is named or an element code is named but not confirmed. `attentionItems` is untouched (phase 08): the "Show the N rows" button opens the existing "Needs a look" filter, which already knows low confidence but not yet "unbound".
8. I edited `checklist-types.ts` once with a one-off Python script in Bash instead of the Edit tool (my slip; the diff is small and CRLF was kept). Everything else used Edit/Write.

## GRAPH_UPDATE
- graph đã cập nhật: `checklist-dashboard` (`hgraph add`, then `hgraph sync checklist-dashboard --apply`; the file count went 61 -> 63)
- file mới đã đưa vào graph: `apps/dashboard/app/checklist-scan-model.ts`, `apps/dashboard/app/checklist-scan.test.ts`
- `hgraph check --changed`: exit 1 with only the known false positive: `✖ [uncovered-changed] file vừa đổi/mới nhưng chưa thuộc graph nào`, listing tracked uncommitted files that ARE in the graph (`hgraph which apps/dashboard/app/checklist-api.ts` prints `✔ ... → checklist-dashboard`) plus control-plane files of earlier phases. No drift, no other category. Full text: `hgraph-check.txt` in this folder. `hgraph sync` also lists 53 outside callers and 2 spec files (`checklist-phase10-qa.spec.ts`, `checklist-spec-corpus.spec.ts`) that no longer import the graph; I left them as they were.

## Not done / for later phases
- Phase 08: crops in the table, picker, `row-sheet.tsx` and `review-table.tsx`, wiring `getPageMap`, `attentionItems` kinds `unbound` and `unsure_bind`.
- Phase 09: settings fields, `checkKinds`/`checkKindSpec`.
- Real backend not run (the work is on the mock, as the phase says); the real routes are only read, not called.
- No process of mine is left: the harness server is started and stopped by Playwright; port 3108 has no listener now.
