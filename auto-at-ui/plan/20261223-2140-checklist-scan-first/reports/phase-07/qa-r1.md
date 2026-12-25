STATUS: PASS

QA VERDICT: PASS
GRAPH: `hgraph check --changed` exit 1, one category only: `uncovered-changed`, which lists tracked uncommitted files (control-plane files of earlier phases and dashboard files such as checklist-api.ts, checklist-types.ts). `hgraph which` shows those dashboard files, plus the new `checklist-scan-model.ts` and `checklist-scan.test.ts`, ARE in `checklist-dashboard`. No drift, no stale-file. This is the known false positive for uncommitted tracked files (memory: hgraph-run-from-auto-at-ui). Output: `qa-hgraph.txt`.
Đã test: 22 case (qa/phase-07/test-cases.md) - pass 22 / fail 0 (T21 is the graph false positive, judged not a fail)

## Evidence (my own re-run)
- `npm test` (apps/dashboard): tests 339, pass 339, fail 0.
- `npm run typecheck`, `npm run lint`: no output, clean. `npx tsc --noEmit` in workers/playwright: exit 0.
- `checklist-upload.spec.ts` on the harness: `60 passed (2.1m)` (qa-run-upload.txt).
- `checklist-dashboard.spec.ts`: `109 passed (8.1m)` at 1280x720; `110 passed (8.5m)` at 390x844; 3 tests with no viewport `3 passed (19.7s)`. Total 222, no failure, no retry needed (the dev's one cold-compile failure did not recur). Files qa-run-1280.txt, qa-run-390.txt, qa-run-rest.txt.
- Port 3108 has no listener after the runs (only TIME_WAIT). I left no process.

## Checks asked for
- One box, `read_page` true/false: pass (plan dialog and upload dialog specs, screenshot dialog-390 shows one box).
- Seven scan states: running, done, partial, failed (timeout/load_failed/too_large each), not allowed, disabled, empty, plus "chose not to": each has its own spec (checklist-dashboard.spec.ts "page scan" group).
- No-map checklist keeps the same words and buttons: spec for `old` and `none` modes plus unit deep-equal test.
- No search starts by itself (open, after planning, after replan/save, old session tick): four specs pass.
- grep: `findAfterPlan`, `find-after-plan`, `rememberFindAfterPlan`, `findWords.box` are gone from product code. Remaining hits: `checklist-storage.test.ts:34` (negative test), `checklist-dashboard.spec.ts:57` and `checklist-upload.spec.ts:41` (old key constants used to prove it is ignored), and `boxHint` in `checklist-words.ts:861` which is `pageReadWords.boxHint`, the hint of the single new box, not the old find box. Acceptable.
- Screenshots viewed: dialog-390, resolved-1280, analyzed-390. No clipping or overflow.

## Notes (not failures)
1. The resolved card says "Claude matched 157 of 157 rows ... Matched rows need nothing from you" next to "Check the 2 uncertain rows". The count seems to include the unsure rows as matched; wording is odd but consistent with `bindingOf`. Suggest the leader decide in phase 08.
2. The card says "pick the right element from the crops", but crops and picker arrive in phase 08. Fine for a mock-only phase; the text must not ship before phase 08.
3. The hint says Claude gets element names, never a picture (dev deviation 1). Matches the user's consent memory; leader to confirm against design.
4. The dev edited `checklist-types.ts` once through a Python script; the diff is typed and passes tsc.

Chưa test được:
- Real control plane: the phase is on the mock; routes were not called.
- Scan time in a time zone other than UTC (specs pin UTC).
- "Scan again" button: not built.
- Worker `npx eslint src` (22 errors in files not touched by this phase) not examined.

Tài liệu: qa/phase-07/test-cases.md, qa/phase-07/test-report.md; automation: existing `checklist-scan.test.ts`, `checklist-dashboard.spec.ts`, `checklist-upload.spec.ts` (no new test file by QA).
