STATUS: ESCALATE

Code, tests and graph are done and green. ESCALATE because of one side effect the user must decide (see "Side effect on phase 08" below): storing `verified_text` as an extra key of `task_assessment` makes `build_agent_task_trace` (phase 08) refuse every new agent_loop session with `assessment_unavailable`.

CONTEXT_CHECK
- conventions: docs/code-standards.md (index) -> AGENTS.md (read), phase file, plan.md, ADR-047 refs
- graphs: vision-agent-loop, agent-task-draft (read), playwright-vision-worker (not touched)
- blast radius: 12 file depend on vision_agent_loop.py / 17 file it depends on (hgraph brief). All dependents' tests ran (below).

## Impact inventory
- Database: không đụng (no column/table/migration; `task_assessment` is existing JSONB, `finish` redacts it at vision_unit_of_work.py:159-161).
- Files: NEW apps/control-plane/domain/verified_text.py (99 lines, pure), NEW tests/test_vision_verified_text.py (209 lines); EDIT apps/control-plane/application/vision_agent_loop.py (+6 / -1 lines, phase-10 only). graph docs updated by hgraph.
- Public contract: only the stored `task_assessment` dict gains key `verified_text`. No prompt, planner, contract, API, env, migration change. `schema_version` stays `v1`.

## vision_agent_loop.py: phase-10 hunks only
1. import `from domain.verified_text import ObservedText, verify_quotes` (sorted before `domain.vision`).
2. `_loop`: `seen = ObservedText()  # ADR-047 ...` after `transient_failures, all_entries = 0, []`.
3. `_loop`: `seen.add(bound.observation)` right after `bound = await self._observe(run, version)`.
4. `_loop` task_result branch: `return from_task_result(output, facts())` becomes `return {**from_task_result(output, facts()), "verified_text": verify_quotes(output.checks, seen)}` (with a one-line comment).
No change to model-call count, retry, budget, `task_result` format or prompt `agent-loop-v4`. The merge is at the `task_result` return inside `_loop` (the assessment already flows from there to `uow.finish`), not literally beside `finish`, because `seen` lives in `_loop`.

## Shape of `verified_text` (only when the session ended with `task_result`)
```json
"verified_text": {
  "items": [
    {"kind": "status", "text": "Buy milk", "check_index": 0},
    {"kind": "control_name", "text": "Send", "check_index": 0}
  ],
  "dropped": 1,
  "truncated": false
}
```
`kind` in alert|status|heading|paragraph|control_name; `check_index` = index in `checks`; `dropped` = quotes that matched nothing observed; `truncated` = the in-memory observed set hit its 200 cap. Bare stop and step limit have no `verified_text` key. Task_result with no match: `{"items": [], "dropped": n, "truncated": false}`.

## Ladder (reuse found)
- whitespace normalise: `" ".join(text.split())`, same idiom as domain/vision_scope.py:8 (that helper also casefolds, so not importable; case must stay).
- 160-char cap: PAGE_TEXT_MAX_CHARS, codex_bridge.py:127 (mirrored as CANDIDATE_MAX_CHARS, domain does not need the contract import).
- redaction/sensitive filter: not re-implemented. Page text items pass `validate_locator_value` in CodexPageTextItem.safe_text (codex_bridge.py:137-141), element names in CodexDomElement.safe_name (codex_bridge.py:117-122); the observed set is built only from those validated fields, so a filtered word can never match. Storage redaction is `finish` -> `redact_value` (vision_unit_of_work.py:159-161).
- observed cap 200 and test fixtures: new tiny class; fakes reused from tests/test_vision_agent_loop.py (`FakeWorker`, `run_agent`, `page_items`, `step`, `click`) and tests/test_vision_agent_task_assessment.py (`task_result`).
- `ponytail:` comment (one): domain/verified_text.py:19, FRAGMENT_MIN_CHARS = 2 (a 1-char quote may match only a whole item, never a fragment of a sentence; raise it if live runs show noise).

## Design notes
- Match rule: quote (whitespace collapsed, case-sensitive) equals an observed item (any kind), or is a substring of a page_text item (kind of that item; control names are whole-match only). Quotes: "..", curly quotes, '..' (not apostrophes inside words). Read from `evidence` and `expectation`, `met` checks only.
- Field values are never added (only `page_text` and element `name`). Raw page text is never stored (test asserts an unquoted page text item is absent from the stored JSON).

## Tests (real output)
`uv run ruff check .` -> `All checks passed!`

Group 1: `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_vision_verified_text.py tests/test_vision_agent_loop.py tests/test_agent_loop_prompt.py tests/test_qa_r11_agent_loop_prompt.py tests/test_vision_agent_loop_qa.py tests/test_vision_agent_task_assessment.py tests/test_qa_p3_page_text_snapshot.py -q -rs --basetemp=.pytest-artifacts/tmp-p10 -p no:cacheprovider`
-> `324 passed, 4 skipped, 1 warning in 186.51s` (skips: tests/test_qa_p3_page_text_snapshot.py:213, "contract refuses this payload before it can reach the renderer"; the warning is the known PytestAssertRewriteWarning for `vision_trace_fixtures`).

Group 2: `... pytest tests/test_agent_task_trace.py tests/test_qa_p08_agent_task_trace.py tests/test_agent_task_consistency.py tests/test_vision_results.py -q -rs --basetemp=.pytest-artifacts/tmp-p10b ...`
-> `180 passed, 3 warnings in 36.25s` (Postgres 55437 used; no DB skips).

New test file alone: 18 tests. Criterion 4 mapping: (a) test_a_quote_that_matches_the_page_becomes_a_candidate_with_its_source_kind (+ substring test); (b) test_a_quote_the_model_invented_is_dropped_and_counted; (c) test_text_the_worker_filtered_out_cannot_match (also asserts the contract refuses "Password: hunter2"); (d) test_hostile_page_text_is_still_only_data; (e) test_over_the_cap_the_set_is_cut_and_marked; (f) test_an_observation_without_page_text_gives_an_empty_result_without_error. Loop tests: stored assessment carries only verified quotes, exactly 2 model calls for step+task_result (unchanged), no raw page text stored; empty list on a page without text; bare stop has no key. Also: only `met` checks, quote styles/apostrophes, 1-char rule, over-160 quote, field values excluded.

Criterion 5: the six regression files all pass (group 1, plus tests/test_vision_agent_loop.py's own call-count assertions, e.g. `len(run.exchange.calls) == 2` with page text).

Manifest: `uv run python .pytest-artifacts/refresh_manifest.py` -> `0 refreshed:` (vision_agent_loop.py is not a pinned source in manifest.json). `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_codex_bridge_benchmark.py -q` -> `7 passed, 3 skipped`.

Dashboard: không đụng dashboard. Evidence unknown keys are ignored: apps/dashboard/app/components/vision-task-assessment-model.ts:49-52 `validTaskAssessment` only checks `status`, `checks`, `facts`; type is `Partial<Assessment>` cast, nothing is enumerated or strict-parsed. Backend: api/v1/routes/vision.py:165 `task_assessment: dict | None`, vision_results.py:182-200 passes the dict through (tests/test_vision_results.py pass). application/agent_task_consistency.py:77-80 reads only `["status"]` (key ignored). npm typecheck/test not run (no TS change).

## GRAPH_UPDATE
- graph đã cập nhật: vision-agent-loop (33 file), agent-task-draft (16 file); `hgraph sync <slug> --apply` for both
- file mới đã đưa vào graph: apps/control-plane/domain/verified_text.py, tests/test_vision_verified_text.py (both graphs)
- `hgraph check` -> `8 graph, 540 file source / ✔ Không có vấn đề.` (exit 0). `hgraph which`: verified_text.py and test_vision_verified_text.py -> agent-task-draft, vision-agent-loop; vision_agent_loop.py -> vision-agent-loop, vision-exploration. (`--changed` not used: known false positive.)

## Criterion 7 (live run): chưa chạy, để QA
Not run, no rebuild/restart (stack is built from old code). After the main session rebuilds control-plane:
`uv run python scripts/run_task_stability.py run --task todo-add --repeat 1 ...` and the same with `--task search-empty` (remaining flags per plan.md "Cách chạy"). Read the result: `GET .../result` of the session (vision_results.py:166-200), field `task_assessment.verified_text`; expect `items` to contain the exact on-page strings (e.g. the added todo text, the empty-search message) with kind alert|status|heading|paragraph. Report the share of runs with a non-empty `items` (risk in phase file: model may not quote); if low, propose a prompt change (needs user approval, outside this phase).

## Side effect on phase 08 (needs user decision)
Verified, not guessed:
- packages/contracts/src/auto_at/contracts/agent_task_trace.py:65-66 `_Closed` has `extra="forbid"`; :77-87 `AgentTaskAssessmentCopy` has no `verified_text`.
- apps/control-plane/domain/agent_task_trace.py:66-69 `AgentTaskAssessmentCopy.model_validate(stored)` -> `ValidationError` -> `AgentTaskTraceRefused("assessment_unavailable")`.
- Reproduced: validating a valid v1 assessment passes; adding `verified_text` gives `Extra inputs are not permitted [type=extra_forbidden]`.
- tests/test_agent_task_trace.py:386 even pins `{**stored_assessment(), "surprise": 1}` as refused. Existing tests still pass only because none of them stores `verified_text`.
So once this phase's code runs, every new session that ends with `task_result` cannot produce an AgentTaskTrace (phase 11/14 draft path), and the trace never carries `verified_text` either. I did not touch either file (out of scope).

Options (user decides):
- A (smallest): add `verified_text: AgentTaskVerifiedText | None = None` (closed model: items/dropped/truncated) to `AgentTaskAssessmentCopy` and pass it through `_without_refs`; trace_hash then covers it (old sessions without the key hash as before only if the key is omitted on dump, so decide `exclude_none`). Touches phase-08 contract + domain + their tests.
- B: have `domain/agent_task_trace.py::_assessment` drop `verified_text` before validation and read it separately for phase 11 (renderer). Smaller, but trace would not carry the candidates.
- C: store candidates elsewhere (new column/table): rejected by the phase rules (needs ESCALATE and a migration).
Recommendation: A, as a small phase-08 follow-up before phase 11.

ESCALATE
- decision needed: choose A or B above (or revert the wiring in vision_agent_loop.py) before any rebuild/QA of new sessions, otherwise draft creation (phase 14) is refused for all new sessions.
- also note: agent_task_consistency (phase 09) and dashboard are unaffected.

ASK_PM: none. CONVENTION_ISSUE: none. NEEDS_PERMISSION: none. Processes opened: none (fixture Postgres was pre-existing).
