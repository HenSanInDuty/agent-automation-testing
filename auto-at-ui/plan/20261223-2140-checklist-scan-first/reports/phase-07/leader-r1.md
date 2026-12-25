STATUS: PASS

# Phase 7 review r1 (leader)

CONVENTION: docs/code-standards.md (index of AGENTS.md) has no dashboard rules; compared with neighbouring files (words in checklist-words.ts, pure rules in *-model.ts, spec compares strings) and design/decisions.md. Match. Context blocks CONTEXT_CHECK and GRAPH_UPDATE are present in the dev report.
GRAPH: `hgraph check --changed` exit 1, only `[uncovered-changed]` listing tracked uncommitted files (known false positive, memory hgraph-run-from-auto-at-ui); `hgraph which checklist-scan-model.ts` gives `-> checklist-dashboard`. No drift. New files in graph: yes.

BLOCKING: none.

## Points asked
1. No search box code or words left: grep for findAfterPlan, find-after-plan, rememberFindAfter, findWords.box, findAuto, "find after" in apps/dashboard/app and workers/playwright/src gives only (a) tests that assert the absence (checklist-storage.test.ts:34, checklist-dashboard.spec.ts:57 seeds an old tick and asserts nothing starts), (b) checklist-upload.spec.ts:41 `tickPrefix` kept to assert the key is never written, (c) `pageReadWords.boxHint`, which is the new one-box hint. page.tsx: judgeFirstAnalysis, judgePending, findTick, statusOf and the auto branch of findElements are deleted; `findElements()` is called only from the `find` button action (page.tsx ~455). After polling, `loadAside` only; no auto find. OK.
2. No map keeps old wording: `guideFor` adds `map` (null/absent -> mapTitle null, mapLines [], mapButtons [], `a>0 && map!==null && unfound>0` branch skipped), so the old cards are byte-identical; the unit test compares map absent/null/undefined across states and viewers. `scanLine` without `scan` returns `pageReadLine` unchanged; in `resolved` the line is shown only with a map. One removed line ("If this page is still open ... we also look") only existed under the removed tick, so it cannot differ for a user. Accepted deviation 6 (scan.state none + page off + not_asked now says "you chose not to") is a small, disclosed change in scanLine default branch; only when the server sends `scan`.
3. Seven states: running (+views), done, partial, failed (timeout/load_failed/too_large + server codes folded), empty (also nothing_scanned), origin not allowed, disabled; plus "not asked" and truncated. checklist-scan.test.ts covers every state/reason (20 tests); 19x2 spec tests on the harness per the dev report.
4. "never a picture" in the hint: true. The analyzer/prompt (agents/prompts/checklist_analysis.py, analyzer.py) send names only; crops are artifacts shown to the person; this matches the user's consent (names only to Claude). The mockup/design Q5 sentence "Claude gets the element names and a picture of each" would tell the user something false, so deviating is correct and disclosed (dev deviation 1). Wording is clear: "you see a picture of each when you review". Keep; update design/decisions.md Q5 text for consistency (optional, no CONVENTION_CHANGE needed: it is a plan doc, AFK-chosen).
5. getPageMap/cropUrl unused by screens: not yagni here. Phase file step 2 explicitly requires both in this phase ("nền dữ liệu cho phase 08"), both have unit tests, `cropUrl` reuses `artifactDownloadUrl`, each is one line. Keep.

## ponytail-review
- apps/dashboard/app/checklist-scan-model.ts:L104 (requestLabel): yagni-lite, no production caller yet; phase step 3 lists "nhãn request" and phase 08/09 picker uses it. Keep, not a FAIL.
- checklist-scan-model.ts:L16 (whyOf): ok, folds server codes; no change.
- No new dependency, no stdlib/native replacement available, nothing to delete. No finding of tag delete/stdlib/native/dependency.

## OPTIONAL
- checklist-scan-model.ts bindingOf: `targets.every(t => t.element) ? "unbound" : "by_hand"` for element-coded but not scan-confirmed targets is subtle; a one-line comment is already present in the docblock, fine.
- design/decisions.md Q5 hint sentence now differs from the shipped hint; note it in phase 08/10 report.
- workers/playwright `npx eslint src` has 22 pre-existing errors in untouched files (per dev); not verified by me.

## EVIDENCE
- `npm test` (apps/dashboard): tests 339, pass 339, fail 0.
- `npm run typecheck`: clean. `npm run lint`: clean.
- Spec/harness runs not repeated (heavy, RAM tight); dev report lists 222 dashboard spec tests passed (one on retry, cold compile), 38 scan tests, upload spec fixed for one footer test (test-only change, reasoned correctly).
- Scope: changed files are all in the phase file list (+ docs/graphs, new scan spec files checklist-scan.spec.ts, checklist-scan-qa5.spec.ts are untracked and appear QA's, not counted).
