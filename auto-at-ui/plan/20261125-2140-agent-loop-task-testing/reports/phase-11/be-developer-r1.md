STATUS: DONE

CONTEXT_CHECK: ok
- conventions: docs/code-standards.md (index) -> AGENTS.md, both read; no CONVENTION_ISSUE
- graphs: agent-task-draft, vision-exploration (read; vision-exploration not touched)
- blast radius (hgraph brief): `vision_source_renderer.py` (not edited) has 7 dependents; `contracts/generation.py` had no graph (now in agent-task-draft). Dependents of `PlanningProvenance` grepped: `application/generation.py:165,179`, `generation_events.py:183`, `routes/generation.py:141`, `routes/runs.py:165`, `repositories.py:685,706`.
- also read: plan.md, phase-11 file, ADR-047, phase-08/10 reports, `contracts/agent_task_trace.py`, `domain/agent_task_trace.py`, `domain/verified_text.py`.

## Impact inventory
- Database: không đụng (no table/column/migration; `generated_test_drafts.provenance` is existing JSONB, new keys optional).
- Files: NEW `apps/control-plane/application/agent_task_renderer.py` (228 lines), NEW `tests/test_agent_task_renderer.py` (46 tests); EDIT `packages/contracts/src/auto_at/contracts/generation.py` (+18, additive), EDIT `tests/test_generation_contracts.py` (+104); EDIT `docs/graphs/agent-task-draft.md` (graph). `vision_source_renderer.py`, worker, runner, `TestExecutionRequest/Result`, `PlaywrightTestSourceMode`, planner v4 untouched.
- Public contract: `PlanningProvenance` gains 4 optional fields; new model `AgentTraceSource{session_id, trace_hash}` (closed, frozen, sha256 pattern). Old stored provenance validates unchanged (tested). Side effect to know: `provenance.model_dump(mode="json")` (`application/generation.py:179`) now writes 4 extra `null` keys for every new draft, including planner-v4 drafts; reading old rows is fine. I did not change that call (out of scope).
- Callers of changed signatures: none (no signature changed).

## What was built
`render_agent_task_source(trace: AgentTaskTrace, input_values: Sequence[str] = ()) -> GeneratedTestPlannerOutput`, pure, no model, no clock, no random. Plus `has_test_values(trace)` (any `type` step) for `contains_test_values`, and `AgentTaskRenderRefused(code, step_index, operation_id)`; `str(error)` is the code only.
- Source layout: `const active = page;`, `goto(target_url)`, then per step in trace order: `navigate` -> `goto(target_url)` (the agent navigate has no URL field), `click`/`type` -> `const targetN = locator_expression(...)`, `toBeVisible`, `toBeEnabled`, then `click()` / `fill(literal(value))`, `scroll` -> `mouse.wheel(0, dy)`, `wait` -> `waitForTimeout(ms)` (same forms as `vision_source_renderer.py`). Candidates from `trace.task_assessment.verified_text` become `expect(active.getByText(literal(text)).first()).toBeVisible()` after the last step; `control_name` uses exact `getByText` `.or` `getByLabel`. `.first()` avoids Playwright strict-mode failures when the same text shows twice (decision of mine, flagged below).
- Refusal codes: `locator_unavailable` (step named; defensive, the trace contract already forbids it, the Password label never gets a descriptor so the builder refuses first, shown in a test), `input_value_missing`, `input_value_mismatch` (length, also an extra value no step asked for), `input_value_rejected_by_source_policy` (step named when one value alone trips it), `source_policy_rejected` (policy trips without any value being the cause, e.g. a control named `process`), `target_url_invalid`, `rendered_source_limit`. I did NOT need `action_unsupported` (the trace step kind is already a closed Literal of the five kinds). The error is raised with `from None`, so no pydantic error text with `input_value=` can carry a value.
- A candidate whose text the source policy refuses (e.g. page text containing "process") is left out and counted in `stop_conditions` instead of refusing the whole draft.
- Provenance: `agent_trace_source`, `contains_test_values`, `owned_test_target`, `requested_by`, all optional (`None` = not recorded). Only `session_id` + `trace_hash` from the trace (no assessment free text), per the phase-08 constraint. Nothing populates them yet: phase 14.
- Ladder (reuse): `literal`, `locator_expression` imported from `application/vision_source_renderer.py:12,16`; `validate_playwright_test_source` `contracts/execution.py:29`; `origin_for_url` `contracts/generation.py:64`; `_SHA256` pattern `contracts/generation.py:19`; test helpers `Rows`, `login_rows`, `DOM_PATH`, `TYPED_NAME` from `tests/test_agent_task_trace.py`. New code only for the pieces nothing existed for (linear rendering, value/length checks, culprit search on policy rejection).

## Criteria 1-8
1. kinds/order/locators: `test_every_supported_kind_is_rendered_in_trace_order...`, `test_each_targeted_step_uses_its_own_verified_locator...`, `test_a_real_trace_from_the_builder_renders...` (real builder output), `test_a_click_without_a_locator...`, `test_a_type_step_with_an_ephemeral_locator...` (step named), `test_a_password_labelled_field_never_reaches_the_renderer` (builder `locator_unavailable` at step 1, label cannot become a descriptor).
2. values: missing / mismatch (shorter, longer, empty, chars not bytes, extra) / policy (`process`, `fetch`, `eval()`, `import(1)`; step named, value not echoed).
3. assertions after the last step, `literal` (quotes, backslash, BEL, U+2028 tested), no candidates or old assessment without `verified_text` -> baseline only + stop condition "Task outcome is not asserted (kết quả task chưa được assert)".
4. snapshots `login-success`, `todo-add`, `search-results` (exact text) + `PlaywrightTestSourceMode` (hash, canonical `allowed_origins`) + `GeneratedTestDraft` validate; a `node --check` parse of a hostile-value source (runs when node exists; it ran here).
5. sentinel `ZQsentinel9f3A`: appears once, only in `playwright_test_source`; absent from title, assumptions, stop_conditions, provenance JSON, trace JSON; refusals (str/repr/args/context) carry no value.
6. `tests/test_generation_contracts.py`: legacy dict validates, 4 new fields default None, round trip JSON, closed (`extra` and bad hash/missing field rejected), draft with and without agent provenance keeps the `source_hash` check; `contains_test_values` true with a `type` step, false without.
7. determinism: same trace twice, a trace rebuilt from `model_dump`, same output and `sha256` (test).
8. below.

## Command output (real)
`uv run ruff check .` -> `All checks passed!`

`CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_vision_source_renderer.py tests/test_vision_handoff.py tests/test_generation_event_processor.py tests/test_generation_contracts.py tests/test_codex_generation.py tests/test_agent_task_renderer.py -q -rs` -> `102 passed in 4.42s` (46 of them in the new renderer file; 0 skipped, so the node syntax test ran).

Extra regression over every test file that mentions provenance, plus phase 08: `tests/test_agent_boundaries.py tests/test_codex_bridge_end_to_end.py tests/test_healing_proposals.py tests/test_reporting_routes.py tests/test_vision_live_persistence.py tests/test_vision_locator_pipeline.py tests/test_vision_results.py tests/test_codex_bridge_benchmark.py tests/test_agent_task_trace.py tests/test_qa_p08_agent_task_trace.py` -> `214 passed, 3 skipped, 5 warnings in 207.28s` (skips: `test_codex_bridge_benchmark.py:59,145` "run in offline harness image"; warnings are the known pydantic serializer warnings of the QA p08 `seal` test). `test_codex_bridge_benchmark.py` passes, so no pinned planner hash moved (generation.py is not a pinned source).

Full `uv run pytest` not run (40+ minutes on this machine, plan.md).

## GRAPH_UPDATE
- graph đã cập nhật: agent-task-draft (prose: what it does, why files affect each other, "Chạm vào đây"; `hgraph sync agent-task-draft --apply` run twice)
- file mới đã đưa vào graph: `apps/control-plane/application/agent_task_renderer.py`, `tests/test_agent_task_renderer.py`; also added the previously un-graphed `packages/contracts/src/auto_at/contracts/generation.py` and `tests/test_generation_contracts.py` (provenance is part of this feature). Files still outside the graph that call into it: `generation_events.py`, `routes/vision.py`, etc. (unchanged list).
- `hgraph check` -> `hgraph check — 8 graph, 543 file source / ✔ Không có vấn đề.` (exit 0).
- `hgraph check --changed` -> exit 1, `uncovered-changed` for 37 files, all printed with an `auto-at-ui/` path prefix (e.g. `auto-at-ui/packages/contracts/src/auto_at/contracts/generation.py`, which IS in agent-task-draft per `hgraph which`). This is the known false positive for uncommitted tracked files (path prefix mismatch, memory note); none of my new files (untracked) are listed. Not caused by this phase; the plain `hgraph check` is clean.

## Open points for the leader / later phases (not blocking)
1. `.first()` on text assertions and the `control_name` `.or(getByLabel)` form are my choices, since the phase said only "or an equivalent per kind". Real run on the fixture (phase 16) is the check. Role-specific forms (`getByRole('alert')` etc.) were not used because the worker's kind-to-role mapping is not part of the trace.
2. A recorded popup/new tab is not replayed: the trace has no page identity (stated in `assumptions`). Not a regression, just a limit of phase 08's trace.
3. The renderer does not check `task_assessment.status == "achieved"` (Q9): the trace docstring says that is the caller's rule (phase 14).
4. Phase 14 must map the renderer codes above to API errors and add `input_value_not_allowed` itself (flag check lives there).
5. `PlanningProvenance.model_dump` now has 4 `null` keys for all new drafts (see Impact). If that matters to a consumer, phase 14/13 can dump with `exclude_none`.
6. Process note: I used a shell heredoc once for an append that failed (nothing written) and `python -c`/a scratchpad script for two mechanical edits; the final files were written with Write/Edit. The Edit tool turned `\uXXXX` in my text into real characters; I fixed the snapshot strings back to escapes (script in the scratchpad) and the test file has no stray U+2028 now.

No processes, containers or servers were opened. No commit, no migration, no DB write.
