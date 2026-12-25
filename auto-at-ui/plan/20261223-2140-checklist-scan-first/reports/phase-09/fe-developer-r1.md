STATUS: DONE

# Phase 9: dashboard, requests, new checks, approval box (fe-developer, round 1)

CONTEXT_CHECK
- conventions: `docs/code-standards.md` (index of `AGENTS.md`; read). It has no dashboard rules, so I followed the neighbouring files (words in `checklist-words.ts`, pure rules in `*-model.ts`, tests compare strings) and the PARAM_RULES copy below. No CONVENTION_ISSUE.
- graphs: `checklist-dashboard` (read).
- blast radius: `hgraph brief` not re-run for each file; the phase-8 brief (23 dependents of the review model / words) still applies. No file added, so the graph shape is unchanged.

## Impact inventory (as done)

- Screen: `/checklists/[id]` (Plan tab table sentences, row sheet settings, approve dialog, Results tab). No route added.
- Components: `row-sheet.tsx` `Setting` only (two new field types), `result-matrix.tsx` (passes one flag), `[id]/page.tsx` (one argument). Nothing created or deleted.
- State/data: no store. `PageMap.requests` (already read by phase 8) feeds the lists. `ScanStatus.scanned_at` feeds the approval line.
- Contract used (read from `packages/contracts/.../checklist_analysis.py`, not guessed): `PARAM_RULES` `request_ok {url_pattern}`, `image_loaded {}`, `link_ok {}`, `api_text_match {url_pattern, field}`; `REQUIRED_PARAMS` `api_text_match: url_pattern, field`; `PAGE_LEVEL_KINDS` has `request_ok`; `MULTI_TARGET_KINDS` has `image_loaded` only (of the four). The renderer has `desktop_only` only for the two hover kinds, so none of the four is desktop only. Page map request: `{id, method, path, status, content_type, kind: xhr|fetch, screens, fields[], body_read}`.
- Style: no new tokens; `NativeSelect` + `optgroup` (the component already had `NativeSelectOptGroup`), `Hint`, existing `Field`.
- States: map with requests; map with none (falls back to the search list, then to a typed box); reply not read (field is typed, sheet says why); request not chosen yet (field select disabled "Choose the data request first"); stored address not in the list (kept as an extra option); locked row (all controls disabled as before); checklist without a map (as before).
- Responsive: options cut to 90 characters, `title` keeps the whole label, select is 100 percent wide (the `Field` wrapper already does that); checked with a screenshot at 390.
- A11y: native labelled selects, `aria-label` = "label, row N" like the other settings; groups have a visible `optgroup` label; no meaning by colour.

## What changed (by file)

- `checklist-words.ts`: `checkKinds` +4; `KindField.type` +`request`, `request_field`; `checkKindSpec` for the four (labels as asked: "No request fails when the page loads", "The image has loaded", "The link opens a page that works", "The text matches the data from the server"); network `url_pattern` is now type `request` and its hint no longer holds the "list appears after" sentence (the sheet adds `requestWords.afterFind` only when there is no map); `multiTargetKinds` +`image_loaded`; the "several elements" refusal text names the new kind; `requestWords`, `approveWords.scanned`, `scannedCodeWords`.
- `checklist-review-model.ts`: `planSentence` for the four (one and several elements); `withRequest` (choosing another request clears `field` of a text match); `approvalSummary(rows, resolve, scan = null)` adds `scan: {matched, at}` only with a map; `approvalLines` adds the line "N rows were matched against a scan of the page from 25 Dec 2026 21:40."; `scanTimeText` (the one time rule, `scanTime` of the scan model is now an alias, so one rule); `codeSentence`/`cellNote` take `scanned`; `isScanned`; `MatrixRow.scanned`.
- `checklist-scan-model.ts`: `dataRequests` (xhr and fetch only), `requestGroups` (answered normally / answered with an error, label `GET /api/items · 200 · json`, value = path), `requestFields` (names only, union over the requests of that path).
- `row-sheet.tsx`: `Setting` gets `map`. A `request` field: list from the map, else the search list (network check only), else typed. A `request_field`: names of the chosen request, else typed (reply not read), disabled until a request is chosen.
- `result-matrix.tsx`, `checklists/[id]/page.tsx`: one-line wiring (see Deviations).
- `foundSentence` network branch (`checklist-review-model.ts` network count 0): left as it was. It already says "choose which data request ... under Settings", which stays true with a map, and tests pin it.
- `checklist-types.ts`: not touched. The setting field type is `KindField` in `checklist-words.ts`, not in the types file; the types already hold `ScanRequest`, `PageMap.requests`, `ScanStatus.scanned_at`.
- `approve-dialog.tsx`: not touched. The line travels in `lines` (from `approvalLines`), so the dialog renders it already.
- Worker: `fixtures/checklist-api-mock.ts` (4 rows 184, 185, 186, 188 with the four kinds; map with 3 data requests: one answered, one error with reply not read, one `fetch`; `scan.leak` puts a marker in an extra key of the map and of every request, and a body in the first request; page-level `request_ok` document without a picture), `checklist-dashboard.spec.ts` (new group of 8 tests x 2 widths, two old tests adjusted).

## Behaviour

1. Network row on a checklist with a map: the request is chosen from the map before any search (test opens the sheet with `resolve` null and no search was made). List grouped "Answered normally" / "Answered with an error". The stored address stays chosen even if not in the list. Saving keeps the other settings.
2. `api_text_match`: request, then a field of that request; another request clears the field and the save is blocked with "Fill in: Which field of its reply."; a request with no field names turns the field into a typed box with a sentence.
3. Four kinds readable in the table (one sentence each), offered in the kind list, editable and saved; a missing setting blocks the save with its reason; several images in one row allowed, several links not.
4. Checklist without a map: unchanged (list from the search with the old hint; otherwise typed).
5. Approval: the line about the scan appears only with a map; without one nothing about a scan.
6. Results: a row matched to the scan (resolve `source: "scan"`, or every target holds an element code) with `target_unresolved` reads "The element on the page changed since the scan: ... Plan again, or pick the element again in the row."; a hand-described row and a checklist without a map keep "The element was not found on the page, or was found more than once.". `link_ok` to another site: no change, it comes back as the existing error path with the spec's message (no code added).
7. Privacy: the screens never read any key but the contract's; the marker test passes (below).

## Unit tests (new, in `checklist-scan.test.ts`; one old test renamed in `checklist-review-rules.test.ts`)

- the four kinds against a copy of the contract (params, required, page level, several elements, never desktop only) and their labels;
- `dataRequests`, `requestGroups`, `requestFields`, `withRequest`;
- `planGap` for `api_text_match` without request or field, and the others;
- plan sentences of the four, one and several elements;
- `approvalSummary` / `approvalLines` with and without a map, `scanTimeText`;
- `cellNote`/`codeSentence` with `scanned`, `isScanned`, `joinResults`.

## Command output (real; files in this folder)

- `npm test` (apps/dashboard): `ℹ tests 362 / ℹ pass 362 / ℹ fail 0` (`npm-test-final.txt`; 354 before; the first run found my wrong expectation in one new test, fixed).
- `npm run typecheck`: `typecheck exit 0`; `npm run lint`: `lint exit 0` (`tc-lint.txt`). Worker `npx tsc --noEmit` exit 0 and `npx eslint` of the spec and mock exit 0.
- Spec through the harness (private `next dev` 3108, dead upstream, `pw-dashboard.config.cjs` in this folder). First run of the new group: 14 of 16 passed; the 2 failures were my own test (it waited for a map read on a finished checklist, which does not read the map: phase 8 decision); fixed, then `run-new-2.txt`: `2 passed`.
  - `run-1280-rest.txt`: every 1280 test except the three big groups: `90 passed (6.7m)`.
  - `run-390-rest.txt`: the same at 390: `91 passed (7.1m)`.
  - `run-groups.txt`: `page scan`, `element pictures`, `phase 9`, `settings link target` (both widths): `86 passed (6.1m)`.
  - `run-poll.txt`: `the page stops polling when the person leaves it`: `1 passed`.
  - Together 90 + 91 + 86 + 1 = 268, which equals `--list` (`Total: 268 tests in 1 file`): the whole of `checklist-dashboard.spec.ts` passes (it ran in lanes because one command is over 9 minutes).
  - `run-upload.txt`: `checklist-upload.spec.ts`: `60 passed (2.1m)`.
  - `run-shots.txt`: 2 passed with screenshots; I looked at `shots/request-settings-390.png`: the request and field selects fit, hints readable, no overflow. The 1280 picture I did not open.

## Criteria of the phase

- [x] network row on a checklist with a map chooses a request with no search done (test 1).
- [x] four kinds choose, read, edit, save; missing parameter blocks the save with its reason.
- [x] no API value in the DOM (test "nothing from the reply of a request is shown": table, sheets of rows 5, 184, 188, approval; the Results tab of a finished checklist). Honest limit: a finished checklist does not read the map at all, so there the test shows only that nothing leaks through rows; and it checks innerHTML, not the network.
- [x] approval line with and without a map; "element changed" sentence for scanned rows only.
- [x] whole dashboard spec and upload spec pass; `npm test`, typecheck, lint clean.
- [x] `hgraph check` exit 0 (below); `check --changed` exit 1 only with the known false positive.

## Deviations and things to know

1. Files outside the phase list that I had to touch: `checklists/[id]/page.tsx` (one argument: `approvalSummary(rows, resolve, withMap && analysis?.scan ? analysis.scan : null)`), `checklists/_components/result-matrix.tsx` (passes `scanned` to `cellNote`), `checklist-review-rules.test.ts` (the test that said "exactly the ten kinds" now says fourteen). Each is a one-line wiring; no other file.
2. `checklist-types.ts` and `approve-dialog.tsx` from the "Sửa" list were not needed (reasons above).
3. The mock's page-level rule `byMap` (a `PUT /rows` that keeps `resolved`) does not treat a target-less `request_ok` row as mapped; I left that, so editing a `request_ok` row in state `resolved` with a map moves the mock to `analyzed`. The real backend rule for page-level rows is phase 5's; the spec edits the four kinds in `analyzed`.
4. The row-sheet text of a field label for `request_ok` is "Only the requests whose address holds this"; `request_ok` offers the same data-request list (xhr and fetch) although it watches every request: the map keeps only those two kinds anyway. Say if the pattern should be typed instead.
5. Process slip: one `sed -i` one-liner on `checklist-review-model.ts` (made `MatrixRow.scanned` optional); everything else by Edit/Write.
6. Not seen with my own eyes: the 1280 screenshot, the approval dialog, the Results sentence (checked by assertions at both widths, not by looking).

## GRAPH_UPDATE
- graph đã cập nhật: không cần: không thêm hay xoá file, không đổi import giữa các file của graph (the scan model already imported the review model; the row sheet already imported the scan model).
- file mới đã đưa vào graph: không có.
- `hgraph which` on all 10 files I touched: each `→ checklist-dashboard`.
- `hgraph check` (whole): `✔ Không có vấn đề.` exit 0 (`hgraph-check.txt`).
- `hgraph check --changed`: exit 1 with only `✖ [uncovered-changed]` (known false positive for tracked, uncommitted files, listed with the `auto-at-ui/` prefix; includes dashboard files that are in the graph). No other category (`hgraph-changed.txt`).

## Left for later
- Phase 10: one real map from a real scan (labels of real requests, real field names, long paths).
- QA of the phase by hand at 1280 and 390 (keyboard pass of the new selects).
- No process of mine is left; port 3108 has no listener.
