# Design decisions: checklist scan-first screens (phase 2)

Mockup: `design/mockup.html` (open as a file; button at the top switches dark). Shots: `design/mockup-1280.png`, `design/mockup-390.png`.
Every answer below is **AFK tự chốt 2026-12-25, user chưa xem**. The user may overturn any of them when back; phases 07-09 follow this file until then.

## Questions (step 5 of the phase)

### Q1. Crop size
- Answer: table crops 112 x 64 px (height 64 as the phase says, `object-cover object-top`), picker crops 150 x 84 px, enlarge on click.
- AFK tự chốt 2026-12-25, user chưa xem. Reason: 2 x 112 + 8 = 232 px fits the stacked "On the page" cell at 390 px (measured 246 px free), and 64 px keeps a row about as tall as today's.

### Q2. Where the label goes
- Answer: a caption line below each crop ("Desktop" / "Mobile"), and the state badge (Matched, Claude is unsure 48%, Not on the page, Only on mobile, Written by hand) above the crops, in the same cell.
- AFK tự chốt 2026-12-25, user chưa xem. Reason: text on top of an image hides the thing being checked and fails contrast on unknown pictures; a caption below never covers it.

### Q3. The element picker
- Answer: native radio group in a `fieldset`/`legend`, three candidates (Claude's best guess first) each with both crops and a one-line place ("Footer, desktop and mobile"), then a search box, then "Describe it yourself" as a closed-by-default `Disclosure` (open in the mockup only to show it). Picking a candidate clears the hand fields; typing in them clears the pick (drops `element_id`).
- AFK tự chốt 2026-12-25, user chưa xem. Reason: no new dependency, arrow keys and Space work natively, and the survey found no combobox component that can show images.
- Multi-element rows: one block per element with "Change element" opening the same picker (3b). Locked second person: radios and fields disabled, enlarge buttons stay active, `Notice` says why (3c).

### Q4. Six steps or five
- Answer: keep six steps (option A).
- AFK tự chốt 2026-12-25, user chưa xem. Reason: phase default; five steps would touch `journey()`, `stateWords`, the cards and many spec strings, and hides that approval is a second person.
- Option A pro/con: no code change, Review and Approve stay distinct, but Review is an empty step when every row is matched. Option B (five): one step fewer, fits the new flow, but hides the second-person step and touches many files.
- Consequence for phase 07: when all rows are matched the state may skip Review in code but the bar still shows six steps; the card "Check the N uncertain rows, then approve" is the Review card.

### Q5. Words of the scan box and the guide card (English)
- Box: checkbox "Scan the page first", on by default, one hint: "Opens {url} once on desktop and mobile, read-only. Claude gets the element names and a picture of each, so it can point at real elements. Nothing on the page is clicked or changed." Buttons "Cancel" / "Send and plan the checks". The box with the two ticks and the "find" tick are gone.
- Guide card (state `resolved`, some rows uncertain): title "Check the N uncertain rows, then approve"; body "Claude matched X of Y rows to elements it saw on the page. Open the N rows marked 'Needs a look' and pick the right element from the crops. Matched rows need nothing from you."; buttons "Show the N rows", "Approve the plan".
- Rows written by hand: title "N elements are not matched yet"; button "Find the other N elements".
- Scan line, six states (exact text in the mockup 4c): "Scanning the page... desktop done, mobile in progress." / "Scanned 412 elements and 38 data requests on desktop and mobile, 25 Dec 2026 21:40." + "Scan again" / "The page could not be scanned" notice / "The page was not scanned: its address is not in this project's allowed origins." / "The scan found no elements" notice / old checklist "This checklist was planned before page scans existed." + "Find the elements on the page".
- AFK tự chốt 2026-12-25, user chưa xem. Reason: same plain tone as the existing `pageReadWords`; reused wherever a string already exists, so spec edits stay small.

## Answers to the survey's open questions that the screens depend on (ASK_PM 1-6)
- ASK_PM 1 (5 or 6 steps): six, see Q4. AFK tự chốt 2026-12-25, user chưa xem. Reason: least layout change.
- ASK_PM 2 (remove the auto-find tick and `sessionStorage`): remove; button "Find the other N elements" only for unmatched rows or old checklists. AFK tự chốt 2026-12-25, user chưa xem. Reason: with one scan box there is nothing left to remember.
- ASK_PM 3 (state after picking another element from the map): stays `resolved`, no new find. AFK tự chốt 2026-12-25, user chưa xem. Reason: otherwise the edit-save-find loop that made it "hard to use" stays; needs backend to agree in phase 04/05.
- ASK_PM 4 (one flag or two): one box, one `read_page` flag; a separate "Scan again" button is shown in the scan line (4c) but wiring it is optional for phase 07. AFK tự chốt 2026-12-25, user chưa xem. Reason: one decision for the user instead of two.
- ASK_PM 5 (element only on one screen): "Only on mobile/desktop" badge is `look`, not `fix`, when the check kind already allows one screen (`desktopOnly`); `fix` otherwise. AFK tự chốt 2026-12-25, user chưa xem. Reason: a burger menu on mobile is normal, blocking approval on it would be noise.
- ASK_PM 6 (who looks at crops): the author before handing over, the second person read-only afterwards (3c). AFK tự chốt 2026-12-25, user chưa xem. Reason: matches the D16 lock rules already in the dashboard.

## Mockup element -> real component

| In the mockup | Real component | New? |
|---|---|---|
| Review table, six columns, stacked at 390 | `DataTable stacked` (`components/data-table.tsx`) in `review-table.tsx` | no |
| Badges (Matched, unsure, Not on the page, Only on mobile) | `StatusBadge`, `resolveTag`, `attentionItems` (two new `AttentionKind` for unsure and unbound) | no (data kinds new) |
| "Needs a look" cards, filter, sort | `PlanOverview` card, `RowFilters.attention` | no |
| Crop thumbnail (112 x 64), picker crop, enlarge | `ElementCrop`; prefer making `ScreenshotButton` (`screenshot-dialog.tsx`) take `src` first, new file only if that is not clean | **yes, new or generalised** |
| Element picker (radio group + search) | `ElementPicker`, built from `fieldset`, native radio, `Input type=search`, `ElementCrop` | **yes, new** |
| Hand fields in "Describe it yourself" | `Disclosure` + existing `ElementFields` | no |
| Edit panel | `Sheet` (`row-sheet.tsx`) | no |
| "How it is checked" select | `NativeSelect` | no |
| Locked second-person notice | `Notice` (`agent-ui.tsx:51`), `editOffReason` | no |
| Plan box, one tick | `PlanDialog` + `HintedCheckbox` | no (one box removed) |
| Guide cards | `guideFor` / `NextStepCard` | no (new variant text) |
| Scan line, six states | `<p data-testid="page-read-line">`, `pageReadLine`, `pageReadWords`, `Notice`, `Progress` | no (new strings) |
| Journey bar | `Journey` (`journey.tsx`) | no |
| Pure logic for badges, candidates, labels | `checklist-scan-model.ts` | **yes, new** |

Not drawn because not in the repo: no combobox, no hover card, no image zoom library.

## Known limits of the mockup
- Crops are drawn stand-ins; real pictures may be busier, so the 64 px height should be re-checked in phase 08 with real crops.
- Dark theme looked at for the review table (1280); other frames dark only by token reuse.
- Not shown: the request picker and new check kinds (phase 09 uses `NativeSelect` as today).
