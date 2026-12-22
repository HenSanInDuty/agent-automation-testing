# Phase 1 investigation: why a run or a session stopped

Date 2026-12-17. Data: `reports/phase-01/sql-samples.txt` (SELECT only, stack Postgres). Code read at commit 7f51706 plus the dirty tree.

## 1. Run: conclusion (a), with one gap noted for the user

**(a) The cause the system stores for a run is already shown on `/runs/[id]`; no change to the run page.**

Evidence:
- `test_runs.result.summary` is non-empty for all 273 `failed` and all 43 `errored` runs (sql-samples.txt, section 2). There are only 4 distinct values: "Playwright Test reported a failure." (255), "Generated source blocked by execution policy." (43), "Browser step failed: expect_text." (17), "Fixture: Save button locator was not found." (1).
- The API returns it as `terminal_summary` (`apps/control-plane/api/v1/routes/runs.py:79`, filled at `:225` from `run.result.summary`). The dashboard type has it (`apps/dashboard/app/run-api.ts:6`).
- The page shows it: `runs/_components/run-summary.tsx:30-35` renders "Terminal summary: ..." under the result cards whenever `terminal_summary` is set, and `runs/[id]/page.tsx:121` mounts `RunSummary` for every status. So the 3 failed and 2 errored sample runs each show one cause line (sections 3 and 5 of sql-samples.txt). The page also has `TriageSection` for failed/errored (`page.tsx:131`) and the AI review `Failure detail` (`run-sections.tsx:121-130`), but those are empty for almost every run: 36 of 316 runs have a review row and all but one of those are "unavailable".
- Not verified by eye: I did not open the page in a browser (phase QA does that). The conclusion comes from the code path and the stored data.

**Gap (not blocking, needs a user decision, not done here).** The summary is coarse. 255 of 273 failed runs say only "Playwright Test reported a failure.". The specific cause is stored but not exposed:
- `result.runner_metadata.steps[].error` (for the step-based runner), for example run `bcce52b1`: step `expect_text` failed, "locator.waitFor: Timeout 1000ms exceeded ... getByText('deliberately absent')".
- `result.runner_metadata.tests` (Playwright Test runs, e.g. `6fe41d0f`) and `result.runner_metadata.policy_reason` (errored runs).
- `RunResponse` (`runs.py:69-82`) does not include `runner_metadata`, so the dashboard cannot show these without a backend change that adds a field (and a redaction decision, since the error text can echo page text). No storage structure changes, so this is not (c) as the phase defines it ("not stored or the storage must change"), and it is not (b) either (not in the API). I did not touch the backend. If the user wants the specific step error on the run page, that is a separate backend + frontend piece of work.

## 2. Session stop reasons: set at SELECT time

`select safe_failure_reason from visual_exploration_sessions where safe_failure_reason is not null group by 1 order by 1` gave **41** distinct values (515 completed sessions have NULL). The full list is in sql-samples.txt section 6. **13** have no entry in `failureMessages` (`vision-provider-model.ts:73-134`): the same 13 as in the phase file; the set did not change.

### Code to emitter table (13 values)

Paths are under `auto-at-ui/`. "Shown as" is what the new `visionStopMessage` returns.

| Value | Sessions | Where the backend emits it | Meaning | Shown as |
|---|---|---|---|---|
| `capture_or_action_failed` | 3 | `apps/control-plane/application/vision_trace_events.py:1346`, `:1451` | Fallback code when a browser operation did not complete and the worker gave no outcome code | stop copy |
| `download_unsupported` | 1 | `workers/playwright/src/vision-operations.ts:235-236` (page `download` event not owned by the session; in agent mode `recovered`, otherwise `policyFailure`); reaches the session via the operation outcome at `vision_trace_events.py:453-456` / `:1342-1346` | The page started a file download; the worker cancels it and never keeps the file | stop copy |
| `observed` | 1 | Edge status `apps/control-plane/application/vision_events.py:250`, `:528`; `infrastructure/persistence/vision_unit_of_work.py:472`; operation outcome code in `workers/playwright/src/vision-agent-mode.spec.ts:100` | A success status, not a stop cause. In the one stored session (2026-11-08, codex_cli planner) both last operations are `completed`; I did not find the current path that writes it as the session reason, so no sentence is claimed | formatted code: "observed" |
| `operation_unavailable` | 4 | `vision_operations.py:304` (any non-`VisualOperationStopped` error while preparing or executing an operation); worker side `workers/playwright/src/vision-operations.ts:844`, `:1176`, `:1218`; code allow-list `infrastructure/vision_worker.py:39` | An operation could not be completed or read back; a sent action is never repeated (`vision_operations.py:282`) | stop copy |
| `settle_timeout` | 2 | `workers/playwright/src/vision-operations.ts:1063`, `:1070`, `:1074`, `:721`; `vision-checkpoints.ts:388-397` (reasons: document loading/busy, state kept changing, no quiet window); raised to the session at `application/vision_agent_loop.py:570-574` after retries (`UNSETTLED_REFRESH_OUTCOMES`, `:87-89`) | The page never became stable before the deadline | stop copy |
| `state_changed_during_prepare` | 1 | `workers/playwright/src/vision-operations.ts:825`; retried then raised at `vision_trace_events.py:1335-1346` | The page changed while an action was being prepared; the action was not run | stop copy |
| `unsafe_replay` | 17 | `vision_trace_events.py:1054` (`BranchUnreachable`, class at `:45-47`, "uncaught it is the historical terminal `unsafe_replay`"); worker `vision-operations.ts:760` | Returning to an earlier page would need repeating an action that is not a safe link click; nothing was replayed | stop copy |
| `visual_exploration_unavailable` | 13 | Catch-all `except`: `application/vision_events.py:453`, `:476`; `vision_trace_events.py:1569`; `vision_agent_loop.py:517`; legacy session found running on replay: `vision_events.py:73`; allow-list fallback in `_unavailable`, `vision_events.py:476` | Unexpected internal error or an interrupted running session; no specific cause recorded | stop copy |
| `worker_result_mismatch` | 1 | `vision_operations.py:140` (remote result fields differ from the dispatched intent), `:316` (read-back differs from the stored final operation) | The worker's result did not match what was requested or recorded; discarded | stop copy |
| `vision model is unavailable` | 1 | Legacy text, no longer in code. Emitted by `vision_events.py:106` at commit e1c3824 (2026-09-01) when the model returned no action | Model returned no usable action | stop copy, exact string match |
| `vision model returned an invalid action` | 1 | `apps/control-plane/agents/vision/executor.py:111` (`detail=`; older versions stored `detail` as the reason) | Model output failed validation | stop copy, exact string match |
| `vision model returned an invalid candidate batch` | 2 | `agents/vision/executor.py:199`, `:213` (same) | Model's candidate list failed validation | stop copy, exact string match |
| `visual exploration is unavailable` | 3 | Legacy text, no longer in code. Emitted by `vision_events.py:188` at commit e1c3824 and `:238` at d5e8648, in the catch-all `except Exception` | Unexpected error; the modern equivalent is `visual_exploration_unavailable` | stop copy, exact string match |

Sessions that stored these: sql-samples.txt section 7 (all v4 except the 7 legacy huggingface rows from 2026-09).

### Where the new copy shows and where it does not

- Shows: `vision-live-screen.tsx:65` (the line under "Exploration stopped"), through `visionStopMessage`. The sentence "Exploration stopped. Check the exploration report for the reason." is gone; the only fallback left is "Exploration stopped. No reason was recorded.", reachable only when the reason is a blank string.
- `completionNote` (`vision-task-assessment-model.ts:55-58`) does not return `undefined` for an unknown code: it already falls back to `reason.replaceAll("_", " ")`. So the condition in the phase file for passing `visionStopMessage` there is not met, and I changed nothing in `vision-result-summary.tsx`. Effect: the Exploration report note (`vision-result-summary.tsx:30`, passed `visionFailureMessage`) still shows the plain formatted code for the 8 new codes and the legacy strings (for example "unsafe replay"), while the live screen shows the full sentence. If the user wants them to match, the change is one argument at `vision-result-summary.tsx:30` (`visionFailureMessage` to `visionStopMessage`); that file is not in this phase's list, so I left it.
- Passing `visionStopMessage` from `vision-session-detail.tsx`: not needed; `completionReason` flows from `vision-session-detail.tsx:29-30` to `VisionLiveScreen` unchanged. Nothing is left for phase 5 from this item.
- Timeline (`vision-progress-timeline.tsx`, `-model.ts:105`): unchanged by design (it keeps `visionFailureMessage` and the formatted-code fallback).
