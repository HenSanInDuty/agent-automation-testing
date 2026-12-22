STATUS: FAIL

# Leader review, phase 1 (log-tab), round 1

VERDICT: FAIL (2 BLOCKING, both about sentences in `sessionStopMessages` that say more than the backend guarantees)

CONVENTION: `AGENTS.md` (Code organization rules: behaviour change comes with tests; Required checks) and `docs/code-standards.md` (index only, no dashboard UI rules). No written UI rule, so compared with neighbouring copy in `failureMessages` (inline English, "what happened / what remains / what to do"). Matches, except the two points below.
GRAPH: `hgraph check` -> "10 graph, 750 file source / Khong co van de." exit 0. No new source file, no new import relation (`vision-live-screen.tsx` already imported `vision-provider-model.ts`). File má»›i Ä‘Ã£ vÃ o graph: khÃ´ng cÃ³ file má»›i.
SCOPE: `git status --short -- auto-at-ui/apps auto-at-ui/docs` shows only the 3 allowed files. Backend untouched. CONTEXT_CHECK and GRAPH_UPDATE blocks present in the dev report.

## BLOCKING

1. `apps/dashboard/app/components/vision-provider-model.ts:149` (`unsafe_replay`) â€” "Nothing was replayed" is false for many of the 17 stored sessions, and "Exploration stopped because going back ..." is not what happens after ADR-044.
   - ADR-022 (`docs/adr/022-popup-return-state-and-replay-preflight.md`, dated 2026-11-09) says the older behaviour was "Replay also executed a safe prefix before discovering a non-replayable click". The preflight of the whole path (`vision_trace_events.py:1050-1054`) only exists from that date. The stored `unsafe_replay` sessions span 2026-10-18..2026-11-22 (`sql-samples.txt` section 7), so most of them predate it: for them some replay steps did run before the stop.
   - Even today `workers/playwright/src/vision-operations.ts:760` can reject mid-path (`source.prepare` missing), after earlier replay steps ran.
   - ADR-044 (approved 2026-11-22): for frozen-input sessions the unreachable branch is skipped and the session continues; `stop_reason="unsafe_replay"` is kept only so the final reason says coverage is incomplete (`vision_trace_events.py:1087-1088`, `:1551`). Such a session did not "stop" at that point.
   - Failure scenario: a user opens a Nov 2026 session that replayed a navigation and two clicks, and reads "Nothing was replayed". Wrong statement about what the browser did on a test target.
   - Fix: remove "Nothing was replayed;" and phrase it as a cause of incomplete coverage that does not claim an immediate stop, e.g. "Exploration ended early because returning to an earlier page would have meant repeating an action that is not safe to repeat. Earlier evidence is saved." (the test asserts `/not safe to repeat/`, still satisfied).

2. `apps/dashboard/app/components/vision-provider-model.ts:152` (`vision model returned an invalid candidate batch`) â€” copy says the model "returned an invalid list of candidate actions", but the same string is also emitted when the model request itself failed.
   - `apps/control-plane/agents/vision/executor.py:193-199`: `except Exception as error:` around `model.ainvoke(payload)` returns `detail="vision model returned an invalid candidate batch"` with `diagnostic_code` of the provider failure (`_provider_failure(error)`). The validation failure path (`:204-213`) uses the same string. For the single-action function the two paths have different strings (`:111` invalid action, `:104` "request failed"), so only the batch string is ambiguous.
   - Failure scenario: a legacy session (huggingface, Sept 2026) whose provider call timed out or was rejected shows "the Vision model returned an invalid list of candidate actions", sending the user to look at model output instead of provider access.
   - Fix: neutral wording that covers both, e.g. "Exploration stopped because the Vision model request failed or returned a list of candidate actions that could not be used. No action was taken from that response. This session was recorded by an older version." Keep the substring "candidate actions" (the test asserts it).

## Checked and correct (item 1, code to sentence)

| Code | Sentence | Backend evidence | Result |
|---|---|---|---|
| `capture_or_action_failed` | action or capture did not finish, no specific cause | `vision_trace_events.py:1346`, `:1451` (`outcome_code or "capture_or_action_failed"` when status not completed) | ok |
| `download_unsupported` | page started a download, cancelled, never saved | `vision-operations.ts:233-240` (`download.cancel()`, "never retain a downloaded file") | ok |
| `operation_unavailable` | operation could not be completed or read back; sent action never repeated | `vision_operations.py:282` comment, `:304` | ok |
| `settle_timeout` | page kept changing/loading, never stable | `vision-operations.ts:1063-1074`, `vision-checkpoints.ts:388-397` | ok |
| `state_changed_during_prepare` | page changed while preparing, action not run | `vision-operations.ts:825`, rejected at prepare (`:828-829`) | ok |
| `unsafe_replay` | see BLOCKING 1 | | fix |
| `visual_exploration_unavailable` | unexpected error or interrupted running session | `vision_events.py:73`, `:453`; `vision_trace_events.py:1569` | ok |
| `worker_result_mismatch` | result differed from requested/recorded, discarded | `vision_operations.py:140`, `:316` | ok |
| `vision model is unavailable` | model returned no usable action | legacy `vision_events.py:106` at e1c3824 (`outcome.action is None`, covers invalid or failed request) | ok, neutral enough |
| `vision model returned an invalid action` | invalid action, none taken | `executor.py:111` (validation only) | ok |
| `vision model returned an invalid candidate batch` | | `executor.py:199` and `:213` | fix |
| `visual exploration is unavailable` | unexpected error, older version | legacy catch-all `vision_events.py:188` at e1c3824 | ok |
| `observed` | no sentence (edge status), formatted code | `vision_events.py:250` | correct decision |

"Earlier evidence is saved" holds: both finish paths pass a partial handoff (`vision_trace_events.py:1573`).

## Other items

2. `failureMessages` / `visionFailureMessage`: unchanged (diff touches only an added block after `:137`). Regression test checks all 60 HEAD keys and the key list read from source. OK.

3. Tests vs "Unit test pháº£i viáº¿t": 41 stored values non-empty and not generic; 4 legacy strings exact-match; unknown code formatted and cut at 80; edges `""`, spaces, Vietnamese, 10 000 chars, `__`, mixed case, `null`/`undefined`; HEAD snapshot and no new key. All present and non-vacuous (they assert exact outputs). Gap that follows from BLOCKING 2: the copy tests assert only phrases, so they will not catch a wrong claim; update the asserts together with the wording. Not a separate blocker.

4. Ponytail (over-engineering), format `file:L<line>: <tag> <what>. <instead>.`:
   - `vision-provider-model.ts:L158`: shrink single-use `const stopCodeLimit = 80`. Inline or keep; the sibling `blockedReasonMessage` (`:188`) writes `slice(0, 80)` literally. Note only.
   - `vision-provider-model.ts:L170`: shrink `Array.from(...).slice(...).join("")` where the sibling uses plain `slice(0, 80)`. Justified (no split surrogate pair, tested); keep, note only.
   - `vision-provider-model.test.ts` regression block: shrink, 60-line frozen copy plus a regex that reads the source file. Required by the phase file ("snapshot ... lÆ°u vÃ o test"), so keep; it is brittle to future legitimate additions to `failureMessages` and the next phase that adds a code must edit it.
   - No delete / yagni / stdlib / native findings. No FAIL tags.

5. `vision-result-summary.tsx:30` shows the raw code ("unsafe replay") while the live screen shows the sentence. Assessment: not needed in this phase. The phase file makes the change conditional on `completionNote` returning `undefined` for unknown codes; it does not (`vision-task-assessment-model.ts:55-58` falls back to the formatted code), and the file is outside the list. The dev's decision to leave it is right. It is a real UX inconsistency on the same page (`VisionSessionDetail` shows both), so recommend a one-argument follow-up (`visionFailureMessage` to `visionStopMessage`, plus the doc comment at `vision-task-assessment-model.ts:54`), placed in phase 5 (which already edits `vision-session-detail.tsx`) or a tiny separate fix after the user decides. Note phase 5's file list does not mention `vision-result-summary.tsx`; add it there if the user wants it. Caveat when doing it: the result note also renders for codes like `exploration_call_limit` which keep their current copy through the fallback chain, so there is no regression risk.

6. Run investigation conclusion (a): evidence is sufficient for the narrow claim "what the API returns is shown". Verified: `runs.py:79` field, `runs.py:225` filled from `run.result.summary`, `run-summary.tsx:30-35` renders it, `page.tsx:121` mounts it, `run-api.ts:6` types it; SQL shows `summary` non-empty for 316/316. It is not sufficient for the label "shown enough": 255 of 273 failed runs only say "Playwright Test reported a failure.", the real cause sits in `runner_metadata` which `RunResponse` (`runs.py:69-82`) does not expose. The report states this gap honestly and correctly says it is neither (b) nor (c) as defined. Accept (a) for this phase on the condition that the gap goes to the user as a decision (backend field plus redaction choice), not that it is closed. Suggest the phase summary to the user reads "(a) with a known gap", not "(a) done".

## Optional (not blocking)

- `vision-live-screen.tsx:65`: fallback "Exploration stopped. No reason was recorded." is fine; unreachable except blank reason.
- QA of phase (screenshots, light and dark, 4 code groups, run failed/errored) is still outstanding and is QA's job; the dev report says it was not done by eye.

## EVIDENCE

```
cd auto-at-ui/apps/dashboard
npm test          -> â„¹ tests 256 / â„¹ pass 256 / â„¹ fail 0 / â„¹ skipped 0   (baseline 249, +7)
npx tsc --noEmit  -> exit 0, no output
npx eslint .      -> exit 0, no output
cd auto-at-ui; hgraph check -> exit 0, "10 graph, 750 file source / Khong co van de."
git status --short -- auto-at-ui/apps auto-at-ui/docs -> 3 modified files, all in phase scope
```
Backend greps were run over `apps/control-plane` and `workers/playwright/src` for each of the 8 codes; ADR-022, ADR-044 read; legacy commit e1c3824 read for the free-text strings.

No CONVENTION_CHANGE needed.
