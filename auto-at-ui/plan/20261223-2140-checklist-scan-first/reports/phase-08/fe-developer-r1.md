STATUS: DONE

# Phase 8 B1: dashboard, element pictures and the picker (fe-developer, round 1)

CONTEXT_CHECK
- conventions: `docs/code-standards.md` (an index of `AGENTS.md`; read). It has no dashboard rules, so I followed the neighbouring files of the same kind (words in `checklist-words.ts`, pure rules in `*-model.ts`, specs compare strings) and `design/decisions.md`. No CONVENTION_ISSUE.
- graphs: `checklist-dashboard` (read; now 66 files).
- blast radius: `hgraph brief` on 5 target files: 23 files depend on them, 13 they depend on.

## Impact inventory (as done)

- Screen: `/checklists/[id]` (Plan tab table, row sheet, Results screenshots dialog). No route added.
- Components: new `element-crop.tsx` (one picture with caption, blank box, broken picture as the element name; the picture is shared with the dialog, which is why a file of its own: table, picker and the "Found" block all use it), new `element-picker.tsx` (radio group + search), edited `screenshot-dialog.tsx` (now `ImageButton`: `src`, `alt`, `title`, no result cell), `result-matrix.tsx` (its only caller), `review-table.tsx`, `row-sheet.tsx` (`Found`, `ElementFields` split into `ElementFields` + `HandFields`, `Editor` legend), `plan-tab.tsx` and `plan-overview.tsx` (pass `map`/`apiUrl` through), `[id]/page.tsx` (calls `getPageMap`; see "Deviations").
- State/data: no store. `page.tsx` holds `pageMap` (read once per scan, only when `scan.state` is done/partial). `GET /analysis` is now also read in `approved` (to know there is a map, so the table keeps its pictures). Row saves go through the existing `PUT /rows` (`editChecklistRows`), nothing new.
- Backend contract (as in the tree, not as in phase-05 text): `row.resolve[view].crop {run_id, artifact_id}`, `.source`, `.element`, `.facts {cursor, target, href_host, href_path}`; `PageMap.elements[] {id, kind, role, name, region, within, screens{present,visible,unique}, selectable, crop{view:CropRef|null}}`; `target.element` saved with role/name/within (the server rebuilds from the map: "map wins", phase-05 report item 6).
- Tokens/style: no new tokens; sizes from `design/decisions.md` Q1 (table crop 112 x 64, picker crop 150 x 84), badges via `StatusBadge`, empty state via `EmptyState` (`py-4`).
- States: crop loaded / broken (shows `link "Item 1"`) / no picture / not on that screen; one-screen element; desktop-only check (one picture); row without scan (words only, old badges); empty map; element missing from the map; locked (read only); several elements.
- Responsive: table "On the page" column `sm:w-72`, item column `sm:w-[14%]` only when a map exists (so the two crops, 2 x 112 + 8, stay side by side at 1280; before the first try they wrapped under each other); at 390 the stacked cell holds both crops side by side. Spec asserts `scrollWidth <= innerWidth` with 150 rows at both widths.
- A11y: native `fieldset`/`legend`/`input type=radio` (arrows, Space, Tab out; no trap); crop `alt` = `Picture of the link "Item 1" on desktop, row 1`; enlarge button `aria-label`; caption below the picture, never over it; every `img` in table and sheet has `alt` (spec checks all).

## What changed (by file)

- `checklist-review-model.ts`: `bindingOf`/`Binding` moved here from `checklist-scan-model.ts` (the rules need it and the scan model imports this file; it is re-exported from the scan model so callers and phase-07 tests are unchanged); `AttentionKind` + `unbound` (level fix) and `unsure_bind` (level look); `attentionItems`, `attentionLevel`, `needsLook`, `filterRows`, `visibleRows`, `planCounts` take a trailing `map = false`, so a checklist without a page map gets exactly the old results; `unsure_bind` replaces the old `unsure` item on a row matched to the map (text "Claude is unsure (48%)"); `withTarget` drops `element` when role/name/text/alt/label/id/within is typed (`element` itself is set only through key `element`); `withPicked` (choose an element: sets code, role, name, within, per element of a multi row); `planGap` and the multi-target gap accept a target that has an element code (an unnamed element is complete); `PartView` gets `crop` and `name`.
- `checklist-scan-model.ts`: `pickerCandidates` (current element first, then same kind in the same part of the page, at most 3; with a search at most 8, case and accent blind, never twice, never `selectable: false`), `elementScreens`, `rowCrops`, `previewFacts`.
- `checklist-words.ts`: `bindWords`, `cropWords`, `pickerWords`.
- New unit test file `checklist-picker.test.ts` (14 tests). `checklist-scan.test.ts` untouched (still imports `bindingOf` through the scan model; passes).
- Worker: `fixtures/checklist-api-mock.ts` (candidates in the map, `oneScreen`, `broken` (artifact route 404), `emptyMap`, pictures ids, facts, `PUT /rows` with element codes only keeps `resolved`, rebuilds the document, and writes no run; a hand-written row loses its document), `checklist-dashboard.spec.ts` (new group "element pictures and the picker (phase 8)", 15 tests x 2 widths; the "page map is its own route" test now expects the page's own single read of the map: 3 reads instead of 2, and a new check that a checklist without a map reads it 0 times).
- Graph: `docs/graphs/checklist-dashboard.md` (63 -> 66 files).

## Behaviour

1. Review table: a row matched by the scan shows two pictures in "On the page" (112 x 64, `object-cover object-top`, lazy), captions "Desktop"/"Mobile" under them, badges above. A check that runs on desktop only shows one. An element missing on one screen shows a dashed box "Not on mobile". A broken picture becomes the element's name. A row that is not matched shows only words ("Written by hand", "Not matched yet"). The pictures follow the saved plan: a row with an unsaved draft shows none.
2. Needs a look: `unbound` (fix) = a check row, with a map, no element code and no search result; `unsure_bind` (look) = matched, confidence under 0.6. A row matched with confidence is in neither. The card number, the filter and "Showing N of M rows" are the same function (spec checks the three agree).
3. Row sheet: "Found" shows the picture in place of the sentence when the scan took one; "Technical details" also lists what the scan saw (pointer, new tab yes/no, link host and path) with the words "Seen when the page was scanned, not a result of a check". "Element on the page" is a radio group: Claude's pick first with "best guess", both pictures, place line ("Footer, desktop and mobile"), "Only on desktop/mobile" badge; search box under it; "Describe it yourself" (closed; open when the list is empty or the row is hand-written) holds the old fields. A row with several elements has one picker per element. The list is built around the SAVED element, so choosing does not reorder it under the keyboard; the chosen element is added at the end if it was not in the list.
4. Choosing then saving: `PUT /rows` only; no resolve call; the checklist stays `resolved` (mock mirrors phase-05 backend; spec counts `resolveRequests` and the request log: only `PUT .../rows`). Typing in the hand fields drops the pick; picking again clears what was typed. After a hand-written save the card offers "Find the other 1 element" and nothing starts by itself.
5. Locked (`editable` false: role cannot edit, second person locked): the picker shows only the chosen element, disabled, with its pictures (still enlargeable), no search box, text "This row cannot be changed now". Hand fields stay disabled as before.

## Command output (real)

`npm test` (apps/dashboard): `ℹ tests 354 / ℹ pass 354 / ℹ fail 0` (file `npm-test.txt`; 339 before, +15 in `checklist-picker.test.ts`). `npm run typecheck`: `typecheck exit 0`; `npm run lint`: `lint exit 0` (file `tc-lint.txt`). Worker: `npx tsc --noEmit` exit 0; `npx eslint` on the spec and the mock exit 0.

Spec via harness (private `next dev` 3108, dead upstream, `pw-dashboard.config.cjs` in this folder; output files here):
- `run-1280-rest.txt`: every 1280 test except the two groups: `90 passed (6.7m)`.
- `run-390-rest.txt`: every 390 test except the two groups: `91 passed (7.1m)`.
- `run-new-both-1.txt`: group "element pictures": `29 passed`, 1 failed (the broken picture test at 390: the row was below the fold, a lazy picture is not requested there; test fixed to scroll first).
- `run-groups-and-novp.txt`: `page scan` + `element pictures` + the 3 tests without a viewport: `67 passed`, 3 failed: two are the "page map is its own route" test at both widths (expected 2 reads, now 3, because the page reads the map itself; test updated) and one is `settings link target › /agent?settings=vision` (first cold compile of `/agent`, the same flake as phase 07).
- `run-groups-and-novp-2.txt` (after the fixes): `--grep "page map is its own route|element pictures|settings link target"`: `34 passed (2.2m)`.
- `run-upload.txt`: `checklist-upload.spec.ts` `60 passed`.
- Together the whole of `checklist-dashboard.spec.ts` has passed in these runs; tests of phase 09: none were left out (phase 09 is not built, no test of it exists). Not run as one single command because one lane is over the 9-minute limit.
- Earlier runs of the new group at 1280 only (`run-new-1280-1.txt`: 5 failed, `run-new-1280-2.txt`: 1 failed) found my test errors (wrong row kinds, search that matched 8 rows, a group role lookup inside the group itself) and one real bug: the candidate list reordered itself after an arrow key, which broke keyboard use; fixed by building the list around the saved element.

Screens (real, in `plan/20261223-2140-checklist-scan-first/screens/`): `review-table-1280.png`, `review-table-390.png`, `row-picker-1280.png`, `row-picker-390.png`, `row-picker-locked-1280.png`, `row-picker-locked-390.png`. I looked at review-table 1280 and 390 and picker-locked 1280 myself; the table matches the mockup (two crops side by side, caption below, badge above). The two `row-picker-*` pictures taken before my last edit were of the top of the sheet; the spec now scrolls to the picker before the shot and the last full run rewrote them, but I did not look at the rewritten picker images (limit of two images per call). The pictures are a 1 px PNG stretched (the mock's stand-in), so the 64 px height is NOT checked against busy real crops (design "known limits"): phase 10 must look at a real crop. I did not open the dashboard by hand in a browser outside the Playwright run; QA does that.

## Test names for the D16 lock (existing backend tests, from the phase-05 report; I ran none of them)

`test_reviewer_and_outsider_cannot_edit` (analysis routes), `test_a_reviewer_reads_what_a_contributor_uploaded_but_cannot_upload`, `test_a_viewer_reads_the_checklist_with_every_capability_off` (routes, `can_edit: False`), `test_nobody_who_made_the_plan_may_approve_it`, `test_the_viewer_block_and_the_list_carry_the_mode_off_and_on` (runs routes). The picker saves through the existing `PUT /rows`, so the server lock is the same one. `edit_off_reason`/`planLock` exist only in the dashboard; the UI tests for them are the "a person who may not edit sees the chosen element..." spec (both widths) and the unchanged D16 specs, all passed.

## Deviations and things to know

1. `[id]/page.tsx` is not in the phase file's list; the prompt says to wire `getPageMap` there, so I did (state, one effect per `scanned_at`, props). `planCounts`/`visibleRows`/`attentionLevel` get `withMap` there.
2. "On the page" keeps the existing tag "Found on the page" for matched rows (the mockup says "Matched"); changing it would rewrite many specs and strings. Say if you want "Matched".
3. The mockup's "Only on mobile" as a `look` badge is not built as a new kind: an element missing on one screen already reads "Not found on the page (mobile)" (fix) through the old rule; for desktop-only checks mobile is `not_applicable`, so no badge. The picker has the "Only on desktop/mobile" badge per candidate.
4. Elements come in the page-map order (code order), as phase 05 noted; the picker offers "same kind, same part of the page" siblings in that order, not the order in the DOM.
5. `GET /analysis` in `approved` is a new read (so the table keeps its pictures there). `done` still does not read it, so a done checklist shows its table without pictures (the table is not the main view there). Tell me if it should.
6. `foundStale` text ("Save, then find the elements again") is unchanged; for a row picked from the map it is less true. Not touched (words of phase 07 cards).
7. The `Found` block shows desktop and mobile crops at picker size, so the sheet is long (about three screens at 390). It follows the phase text ("crops in place of the sentence").
8. Process slips, to be honest about: I edited some files with shell scripts instead of Edit/Write (python heredocs on `checklist-review-model.ts`, the spec; `cat >>` appends on `checklist-words.ts` and `checklist-scan-model.ts`; `sed -i` on the scan-model import lines and the spec). All files are LF, the diffs are what is described here, and typecheck, lint, tests and the specs pass. One stray `python3` with no script opened a REPL and ended with the tool timeout; no python process of mine is left.
9. The prompt said files are CRLF; the files I touched are LF (checked: zero `\r`).

## GRAPH_UPDATE
- graph đã cập nhật: `checklist-dashboard` (`hgraph add`, then `hgraph sync checklist-dashboard --apply`; 63 -> 66 files)
- file mới đã đưa vào graph: `apps/dashboard/app/checklists/_components/element-picker.tsx`, `apps/dashboard/app/checklists/_components/element-crop.tsx`, `apps/dashboard/app/checklist-picker.test.ts`
- `hgraph check --changed`: exit 1 with only the known false positive: `✖ [uncovered-changed] file vừa đổi/mới nhưng chưa thuộc graph nào`, which lists tracked uncommitted files (control-plane files of earlier phases and dashboard files that ARE in the graph, with the `auto-at-ui/` prefix). The three new files are not in that list (grep count 0). No drift, no other category. Full text: `hgraph-check.txt`; `hgraph-sync.txt`. As in phase 07, `sync` lists 53 outside callers and 2 spec files (`checklist-phase10-qa.spec.ts`, `checklist-spec-corpus.spec.ts`) that no longer import the graph; left as they were.

## Not done / for later
- Phase 09: `Setting`, `checkKinds`/`checkKindSpec` untouched.
- Phase 10: one real crop through the real artifact route (content type `application/octet-stream` assumption); 64 px height against busy pictures.
- QA of the phase (by hand at 1280 and 390, keyboard-only pass, compare with the mockup) not done by me.
- No process of mine is left: Playwright starts and stops the harness server; port 3108 has no listener (only TIME_WAIT sockets).
