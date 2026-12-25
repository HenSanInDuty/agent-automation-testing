STATUS: PASS

# Leader review phase 9 (r1)

VERDICT: PASS
CONVENTION: docs/code-standards.md (AGENTS.md) has no dashboard rules; compared with neighbouring patterns (words in checklist-words.ts, pure rules in *-model.ts). No deviation.
GRAPH: `hgraph check` exit 0 ("Không có vấn đề"). No new file in this phase (checklist-scan-model.ts is from phase 7/8) -> not applicable. Dev included CONTEXT_CHECK and GRAPH_UPDATE.

Criteria:
- network row picks a request from the map with no search: row-sheet.tsx Setting (groups from `dataRequests(map)`, `requestGroups`), spec test opens sheet with resolve null. OK.
- Four kinds: checklist-words.ts checkKinds and checkKindSpec match contract PARAM_RULES (request_ok{url_pattern}, image_loaded{}, link_ok{}, api_text_match{url_pattern,field} required both = REQUIRED_PARAMS); PAGE_LEVEL_KINDS has request_ok only (needsElement false); MULTI_TARGET_KINDS gets image_loaded only (multiTargetKinds). Never desktop only. Labels as asked. Unit test compares against a contract copy.
- withRequest clears `field` on api_text_match when the request changes; planGap blocks the save (tests in checklist-scan.test.ts).
- Approval line `approveWords.scanned` only when a map exists (approvalSummary scan arg, page.tsx passes null without map). "Element changed since the scan" via scannedCodeWords only for scanned rows (isScanned), hand rows keep old words.
- No API value in DOM: screens read only method/path/status/content_type/kind and `fields` names (requestLabel, requestGroups, requestFields). Spec test "nothing from the reply..." plants MARK in extra keys of map and every request (internal_note, sample, body) and checks table, sheets, approval, results. Limit (finished checklist never reads the map) is stated by dev and is a phase 8 decision.
- Three files outside the list (page.tsx one argument, result-matrix.tsx passes `scanned`, checklist-review-rules.test.ts rename "ten" -> "fourteen"): each one-line wiring, acceptable. types.ts and approve-dialog.tsx not touched, justified (type lives in checklist-words.ts; lines flow through approvalLines).

BLOCKING: none.

OPTIONAL:
- checklist-scan-model.ts:21 `scanTime = scanTimeText` alias is a leftover indirection; fine but could be dropped later (shrink, not a blocker).
- request_ok uses the xhr/fetch list although it watches every request (dev deviation 4); acceptable, the product owner may prefer typing.
- 1280 screenshot, approval dialog and Results sentence were not looked at by dev, only asserted; QA should look.

Over-engineering pass (ponytail format):
- delete: none. yagni: none (every new export is used by a screen or test). stdlib/native: uses NativeSelect + optgroup, no custom widget. dependency: none new. FAIL conditions: none.
- shrink (note only): scanTime alias above.

EVIDENCE:
- apps/dashboard `npm test`: tests 362, pass 362, fail 0.
- `npm run typecheck`: tsc --noEmit, no output (exit 0). `npm run lint`: eslint ., no output (exit 0).
- `hgraph check`: "12 graph, 993 file source / Không có vấn đề." exit 0.
- Playwright spec runs not re-run by me (long, needs harness); dev's logs in this folder list 268/268 dashboard + 60 upload passing.
- Note: working tree mixes earlier phases; I judged only phase-9 elements (words, review-model, scan-model request helpers, Setting, mock, spec group).
