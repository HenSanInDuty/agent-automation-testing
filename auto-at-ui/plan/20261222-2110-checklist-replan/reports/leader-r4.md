STATUS: PASS

Scope: backend D20 (page grounding), uncommitted diff, dashboard files ignored.
Ran: `uv run ruff check .` -> All checks passed. The one allowed pytest (page, analyzer, analysis_contract, renderer) -> 331 passed in 2.67s. DB-backed tests NOT run (read only).

BLOCKING: none.

## Verified by reading
1. Concurrency / transactions
- The page run is created in the request transaction (same commit as the batches). Its `test.run.requested` event is claimed by `DispatchLane` (own asyncio loops, `claim_next_run_event` in its own sessions, `list_unpublished` never returns it, `PublishOutbox` docstring and `else: continue`). `_page_outline` awaits `self._sleep` (asyncio), so the lane tasks run during the wait; the run can be dispatched and finish. The reader uses a fresh session each poll (no stale read in the publisher's snapshot). No lock the lane needs is held by the publisher (it holds the checklist row, the claimed analysis row, and `FOR UPDATE SKIP LOCKED` on the unpublished non-run events). No deadlock found.
- Cancel (second transaction): touches only the run row (version-checked update), a new outbox row and an audit row; none are locked by the publisher. Safe. Same pattern as `checklist_execution.cancel_queued`.
- Starvation: real but bounded. While a batch waits (<= 90 s from run creation, once per request, since later batches see the run finished or already past the wait) the single publisher does not publish triage / report / generation / vision / `test.run.cancelled` events. Before D20 the model call under the same transaction already blocked it for much longer, so this is not a new class of problem. Note only.
- Blocking sync DB call on the event loop each 2 s (`read_page_run`): short, same as the rest of the repo.
2. Can it make planning fail or lose plans? Not found.
- Page missing/failed/cancelled/timeout -> `analyze_batch(page=None)`, same payload as before (tested).
- Superseded / consent-withdrawn / abort paths return before `_page_outline`: nothing written, no plan lost.
- Replay: `analysis_by_hash` returns before `_request_page`: no second run. Consent refusal raises before `_request_page`: no run. `nothing_to_replan` raises before it too.
- Suspected, narrow: `cancel_queued` catches only `RunNotFoundError`/`RunStateError`; `SqlAlchemyRunRepository.cancel` raises `ConcurrentRunUpdateError` (a RuntimeError, repositories.py:387) when the lane flips queued->running between the read and the cancel. It would escape `_page_outline`, roll the publisher transaction back and be logged by `publish_forever`; the retry then sees a running run past the wait (-> `missing`, no cancel) and goes on. Self-healing, window is milliseconds, same hazard exists in checklist execution. Optional: catch it in `cancel_page_run`.
3. Target touched only when it should be
- Off: setting off, `read_page:false`, origin not allowed / no policy, source rejected -> no run (`page_off_reason`, `_request_page`). Refused, replayed and GET status -> no run. One run per request, key `checklist-page:{id}:{request_key}`, plus idempotent `CreateRun`.
- Edge, not a bug: a run whose batches all end before `_page_outline` (abort of batch 0, superseded request, a replan batch left with only human rows) is not cancelled, so a still-queued page run loads the page once anyway. Still one load per request, and the cancel-on-missing only happens from a batch that reaches the wait.
4. Data to the model / at rest
- Leaves: the five cell columns as before plus `page.outline`, at most 30 000 bytes, whole lines, each line <= 200 chars, `redact_value` applied, `cut` flag. Whole payload still capped by `MAX_PAYLOAD_BYTES` (cell limits shrink, then `payload_too_large` -> manual).
- Block closing: rows block escapes `<`/`>`; the outline block's end marker contains `UNTRUSTED_`, which is broken in the outline, so a page line cannot close or open a block (tested). Text that imitates instructions is declared data in the prompt (system prompt and rules).
- Other agents: `checklist_page` is in `MODEL_FREE_PURPOSES`, so triage and report skip the run (`runs.py` lines for triage/report both call `_is_model_free`). Vision/generation do not read run results of this purpose (grep: only runs.py uses the set).
- At rest: analysis `output` only stores `page: requested|read|missing` / `page_off` (no content). Audits: `checklist.page.requested` only. The outline itself is stored in `test_runs.result.runner_metadata.tests[].annotations` (up to 60 000 chars; the worker does not cap annotation text and the contract does not cap metadata), so anyone allowed to read that run through the runs API can read it. Same exposure as the resolve runs; note, not a leak beyond existing policy. The test case also stores the spec (address only).
- Logs: no outline in log events (crash log leaves the text out as before).
5. Status projection (`_page`)
- Old analyses (no keys) -> off, reason None. Off with reason from batch 0. Any requested batch queued/running -> pending. No `read` -> missing (includes aborted request: all batches `requested`, none consumed). Cancelled-before-run batches count as nothing: read + cancelled -> read; read + missing -> partial. Matches the doc. One imperfect label: an aborted or all-skipped request reports `missing` although the page was simply not consumed. Acceptable.
- Inconsistency by design: batch 1 times out (`missing`) while the run is still running; a later batch started minutes later may see it finished and use it -> `partial`. Documented in tests.
6. Tests
- Coverage is good: 28 tests in `test_checklist_page.py` plus a D20 section (default on, replay, opt-out, strict bool, setting, origin not allowed, refused request, outline to every batch, wait, timeout + cancel of queued run, failed run, no reader, partial, replan). Prompt-block closing, redaction, byte bounds are tested.
- Weakening check: `analyze` default `read_page=False` keeps the old suites independent of the new run; legitimate, the D20 tests pass `read_page=None` to get the API default. `count(world, OutboxEventModel)` -> `events(world)` filters on `EVENT` type, because a request now also writes the run's event; the same numbers are asserted for analysis events, and the remaining assertions on "nothing written" (refused / replay) now ignore run events, so the D20 tests `a_refused_request_creates_no_page_run` and `the_same_request_again_creates_no_second_page_run` are what covers them (they exist). Acceptable, not weakened.
- Untested (I could not run DB tests, so I only read them): the `ConcurrentRunUpdateError` race above; the real publisher + lane interaction end to end (covered only by fake sleep/reader).
7. Over-engineering (ponytail)
- application/checklist_analysis.py:L189 (`runs: RunRepository | None = None`): yagni optional dependency whose only job is the `"disabled"` reason when absent. Make it required; the one caller (`dependencies/checklists.py`) passes it.
- application/checklist_analysis_events.py:L64-L65 (`read_page_run` / `cancel_page_run` optional): yagni; None branches exist only for tests. Make them required.
- application/checklist_page.py:L120-L126 (`source_rejected` + `PlaywrightTestSourceMode.model_validate`): delete-candidate; the spec is a constant template whose only variable, the URL, was already validated by `origin_for_url`. Keep one check or drop the reason.
- application/checklist_page.py:L47 (`RECORD_CHARS = 60_000` vs 30 000 bytes sent): yagni; the run stores twice what can ever be sent. Store 30 000 (or the line-cut size).
- application/checklist_page.py:L52 (`_NO_ARTIFACTS`): fine, needed to keep artifacts off.
