STATUS: DONE

CONTEXT_CHECK
- conventions: AGENTS.md (via docs/code-standards.md), ADR-049, leader-be-r1.md (N1-N3, N5)
- graphs: checklist-upload (no file added or removed)
- blast radius: only `ChecklistAnalysisEventProcessor.execute`; no contract or schema change

## Code (apps/control-plane/application/checklist_analysis_events.py, `execute`)
- N1a: after the `analyzing` check, the batch is compared with the newest request of the checklist (`request_id` of the last row of `list_analyses`). A different request -> `_finish(analysis, "cancelled", "superseded_request")`, return `already_processed`, no model call, checklist untouched.
- N1b: for a replan batch the rows are re-filtered to `plan_source != "human"` before sending and writing, even if `row_nos` was fixed earlier. If nothing is left the batch is `completed` without a model call and `_complete_if_last` runs.
- N3: for a replan batch with `result.completed == False` (not fatal; includes the `analysis_error` crash) no plan is written: batch `failed` with `result.failure_reason`, then `_complete_if_last`, so other batches continue and the checklist returns to `analyzed` with the recomputed hash (unchanged when every batch failed). Return value `batch_failed`. First analysis unchanged (rows -> `manual`/`analysis_failed`). The batch output of a failed replan batch has no `classes`/token counts (they would describe the throw-away manual plans).
- `GET /analysis` for a replan with a bad batch: `batches[i].state == "failed"`, `failure_reason` = `invalid_output` / `analysis_error`; overall `state == "completed"` (existing rule: only an abort, flagged `aborted`, gives `failed`), `replan == true`, `checklist_state == "analyzed"`, checklist `failure_reason == null`. FE should read the batch states to show "some rows were not re-planned".
- ADR-049 D18: the sentence about bad batches replaced by the first-analysis / replan distinction, plus the superseded-event and "never overwrite human" rule.

## Tests
New, tests/test_checklist_analysis_routes.py: late event of an older request writes nothing (2 tests: r2 still runs; r1 alone changes neither plans nor state); human row inside a replan batch's `row_nos` is not sent and not overwritten; replan batch with only human rows is completed with no model call; bad answer / crash in a replan keeps old plans, batch `failed` with reason, state `analyzed`, hash unchanged, overall `completed` (parametrized crash False/True); first-analysis bad batch still `manual`/`analysis_failed`; a second request while replanning -> 409 `invalid_transition` and `edit_rows` -> 409 `not_analyzed`, nothing queued.
New, tests/test_checklist_runs_routes.py `test_after_planning_again_neither_a_run_nor_an_approval_is_possible_until_resolved[approved|done]` (real approval, and for `done` real run + results): during the replan `POST /runs` -> 409 `plan_changed`; after it (new hash) `POST /runs` -> 409 `plan_changed`, `POST /decision` with the new hash -> 409 `resolve_stale`; no new score runs; `checklist_results` count unchanged and (for done) `plan_current == false`; still one approval.
Fixed: `test_a_job_outside_the_closed_envelope_is_rejected` (flake): params are now lambdas of `now`, evaluated inside the test body.
Note: not tested, by design: `decide(approved=True)` with the OLD hash while `analyzing` replays the old approval (200, state unchanged, no gate opened); it was already the behaviour of "approve again" and cannot start a run because `start_runs` also requires state approved/done.

## N5 (`test_qa_dump_sources_for_the_worker_check`)
Not a Windows file-name problem. Run alone it fails the same way, and with plain Python `open()` on ANY name inside `.pytest-artifacts/phase-10/sources/` (x.txt, r1.ts) gives `OSError [Errno 22]`, while writing in the parent `.pytest-artifacts/` works. The directory (dated Dec 13) lists empty but `rm` of the probe files says "File exists": it is a wedged directory (probably delete-pending entries / a handle held by another process). Not fixed in test code; remedy for the user: close whatever holds the directory (or delete `.pytest-artifacts/phase-10/sources` once released) and rerun. I did not delete it (outside the task).

## Output (pytest from auto-at-ui, `--basetemp=.pytest-artifacts/tmp-replan-be2`, one command at a time)
- tests/test_checklist_analysis_routes.py: `63 passed, 1 warning in 112.65s`
- tests/test_checklist_runs_routes.py + test_checklist_analysis_contract.py + test_checklist_phase10_qa.py: `1 failed, 313 passed, 6 warnings in 114.42s` (the failure is the wedged-directory OSError above; the flaky contract test passed)
- runs_routes `-k after_planning_again`: `2 passed`
- `uv run ruff check apps packages tests`: `All checks passed!` (one `ruff --select I --fix` on the two test files I edited, import order only)
- `hgraph check`: exit 0
- No test skipped for DB reasons.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import
- file mới đã đưa vào graph: không có
- hgraph check: exit 0
