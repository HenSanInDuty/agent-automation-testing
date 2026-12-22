STATUS: DONE

CONTEXT_CHECK
- conventions: docs/code-standards.md (index) -> AGENTS.md (code organization, prompt rules); ADR-049 read
- graphs: checklist-upload (docs/graphs/checklist-upload.md); `agents/prompts` was reported "not in any graph" by brief (pre-existing, no file added by me)
- blast radius: hgraph brief reported 0 dependents for domain/checklist.py; real callers grepped by hand

## Impact inventory
- Database: không đụng (no schema change, no migration). `analysis.output` JSON gains optional keys `replan` and `aborted`.
- Public contract: `AnalysisResponse` + `replan: bool`; `PROMPT_VERSION` and `ChecklistAnalysisJob.prompt_version` -> v3; new 409 codes `nothing_to_replan` (and `checklist_running` now also from POST /analysis); setting default `checklist_min_confidence` 0.3.
- Callers of `AnalysisStatus(...)`: only `_status` (new field has a default, so positional callers unchanged).

## Files changed (all under auto-at-ui/)
- apps/control-plane/domain/checklist.py: 4 new edges `analyzed|resolved|approved|done -> analyzing`.
- apps/control-plane/application/checklist_analysis.py: `request_analysis` replan branch (running -> `checklist_running`; rows filtered to `plan_source != "human"`; empty -> `nothing_to_replan`; `"replan": true` in each batch output; audit suffix `:replan`); `AnalysisStatus.replan`; `_status` returns `failed` also when a batch carries `aborted`.
- apps/control-plane/application/checklist_analysis_events.py: `_abort` marks `aborted: true`; for a replan batch keeps all plans, recomputes hash, goes `analyzing -> analyzed` with `failure_reason`; falls back to the old parsed path if a row has no plan (cannot normally happen). Docstring updated.
- apps/control-plane/api/v1/routes/checklist_analysis.py: `replan` in `AnalysisResponse`, docstring.
- packages/contracts/src/auto_at/contracts/checklist_analysis.py: v3 constant and Literal; header docstring no longer says "doubtful".
- apps/control-plane/agents/prompts/checklist_analysis.py: `INSTRUCTIONS` replaced verbatim from the plan block (extracted by script, longest line 96 chars, no re-wrapping needed); `SYSTEM_PROMPT` unchanged; module docstring reworded.
- apps/control-plane/agents/prompts/README.md: v3 entry.
- apps/control-plane/config.py: `checklist_min_confidence` default 0.3 + comment. `.env.example` has no such key (nothing to change).
- docs/claude-local-bridge.md: one mention `checklist-analysis-v2` -> v3 (outside plan list, found by grep).
- docs/adr/049-checklist-driven-testing.md: "Bổ sung 2026-12-22 ... (D18)". NOTE: the ADR is written in Vietnamese (not English as the task said); I matched the existing language. Also tagged the old D17 line "v3 ở D18".
- Tests: see below.
- Not touched (as ordered): apps/dashboard/**, workers/** (workers/playwright/src/fixtures/checklist-api-mock.ts line 241 still pins `prompt_version: "checklist-analysis-v2"` and has no `replan` field -> fe-developer). The codex_bridge `checklist_*` files do not pin the version (grep).

## Design decisions of my own
1. `aborted: true` flag in the aborting batch's output, used by `_status` to return `failed`. Reason: after a replan abort the checklist is `analyzed`, and a person's later edit clears `failure_reason`, so a failure_reason test would lose the "failed" fact; and a bad-answer batch (`failed` state, rows manual) must stay `completed`. Old data without the flag behaves as before (the `parsed and failure_reason` rule is kept).
2. Running check placed after consent checks (same place as the old `transition`), so a missing consent still wins over `checklist_running`. `analyzing` still gives 409 `invalid_transition` (no edge).
3. Replan hash/state semantics equal `edit_rows`: `set_checklist_state(..., ANALYZED, plan_hash=new)`; this also clears `failure_reason` on success (`_complete_if_last` unchanged), so the next successful replan clears the old reason.
4. Replan sends rows with `plan_source` of `model` or None (anything not `human`).
5. Test not written: "old `checklist_results` survive" (no code path deletes them; nothing was changed there).

## Tests: old tests whose expectation changed, and why
- tests/test_checklist_phase3_qa.py `test_qa_a_new_analysis_cannot_start_from_a_state_that_would_drop_an_approval[5 states]`: asserted `invalid_transition` for analyzed/resolved/approved/running/done (v2 behaviour). Now only `running` (`checklist_running`) and `analyzing` (`invalid_transition`) refuse; renamed. The replan states are covered by new tests.
- tests/test_checklist_xlsx.py `EDGES` (state machine "exactly the edges"): added the 4 new edges.
- tests/test_checklist_analysis_routes.py `test_the_consumer_demotes_doubtful_rows_and_never_promotes`: row with confidence 0.59 expected `low_confidence` under floor 0.6; now floor 0.3, so it uses 0.29 (the 0.6 row still stays a check).
- tests/test_checklist_analysis_contract.py: prompt version assert v2 -> v3; `test_the_instructions_name_every_catalogue_kind...` asserted `"Hover" not in INSTRUCTIONS` (v2 wording); v3 legitimately contains "Hovering and ..." so it now asserts that sentence and "cannot hover".
- tests/test_checklist_upload.py: settings tuple default 0.6 -> 0.3.
New tests: tests/test_checklist_analysis_routes.py (first analysis not replan; edges; replan from 4 states incl. replay, hash, audit `:replan`, failure_reason cleared; running 409; human rows kept and not sent; `nothing_to_replan`; consent/ack/permission for replan; abort mid replan keeps all plans, hash recomputed, `failed` + `replan` in status, later success clears reason; abort of first batch changes nothing; bad-answer batch stays `completed`; floor 0.3 keeps 0.3/0.45/0.59, demotes 0.29); tests/test_checklist_analysis_contract.py (Settings default 0.3 + harden; prompt v3 key sentences + README mention).

## Output (cwd auto-at-ui, command from the task)
- analysis_routes + analysis_contract: first run `9 failed, 257 passed` (my test bugs: consume() returns outcomes of old events; fixed with `consume_new`; the old hover assertion fixed)
- analysis_routes alone, final: `55 passed, 1 warning in 195.18s`
- group 1 (agent_rows, analysis_contract, analyzer, bridge, checks_dynamic, execution, export, fixture): `412 passed, 1 skipped, 1 warning in 138.06s` (skip: `claude -p is Linux-only`)
- group 2 (phase1,10,3,5,6,7,9 qa, renderer): `6 failed, 318 passed, 2 xfailed` -> 5 were the phase3 old-v2 test (fixed above), 1 is `test_qa_dump_sources_for_the_worker_check` (below)
- group 3 (phase3_qa, resolve, routes, runs_routes, upload, xlsx): `1 failed, 223 passed, 1 skipped, 2 xfailed` -> the EDGES test (fixed above); skip: `CHECKLIST_SAMPLE_XLSX is not set`
- final re-run xlsx + phase3_qa + phase10_qa: `1 failed, 151 passed, 1 skipped, 2 xfailed in 68.34s`; the one failure is `tests/test_checklist_phase10_qa.py::test_qa_dump_sources_for_the_worker_check`: `OSError [Errno 22] Invalid argument: '...\.pytest-artifacts\phase-10\sources\r1-resolve-desktop.spec.ts'` raised by `Path.write_text` (traceback shows the path `/work/tests/...`, i.e. a Docker-oriented path mapping on this host). It writes a debug dump and touches nothing I changed; I did not verify against a clean tree (no stash allowed). Skips for DB reasons: 0.
- Flake seen once: `test_a_job_outside_the_closed_envelope_is_rejected[changes0]` failed in the first (slow, 3 min) run because its parametrized `datetime.now()` is evaluated at collection time; passed in the group-1 run. Pre-existing timing dependency, not changed.
- Not run: test_checklist_phase3_qa etc. were all run; tests/test_qa*checklist* matched no extra files (none exist).
- `uv run ruff check apps packages tests`: `All checks passed!` (no ruff format run)
- `hgraph check`: exit 0 ("12 graph, 778 file source / Không có vấn đề.")

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import
- file mới đã đưa vào graph: không có
- hgraph check: exit 0, "✔ Không có vấn đề."
- gợi ý: `apps/control-plane/agents/prompts` is reported by brief as in no graph (pre-existing).

## Cho fe-developer
`POST /api/v1/checklists/{id}/analysis` body `{"accept_text_transfer": true}`, header `Idempotency-Key`, CSRF as before; 202 with `AnalysisResponse`:
```
{ state: "none"|"running"|"completed"|"failed",
  checklist_state: string, failure_reason: string|null,
  provider: string|null, model: string|null, prompt_version: string|null,   // "checklist-analysis-v3"
  requested_by: string|null,
  batches: [{batch_no, state, rows, failure_reason, attempts, input_tokens, output_tokens, classes: {..}|null}],
  rows_total: number, rows_done: number,
  replan: boolean }          // NEW, always present; false for "none" and for first analyses
```
- `state: "failed"` now also appears with `checklist_state: "analyzed"` when a replan was aborted; `failure_reason` is then the checklist's reason (e.g. `bridge_offline`) and all plans are intact. First-analysis failure is still `failed` + `checklist_state: "parsed"`.
- `rows_total` for a replan counts only the rows sent (non-human), not the whole table.
- Errors: 404 (no permission / other tenant, generic message); 422 `{"detail":{"code":"transfer_not_acknowledged"}}` (ack not exactly JSON true); 409 `{"detail":{"code": ...}}` with `checklist_running`, `nothing_to_replan`, `invalid_transition` (state `analyzing`; body also has `current`, `target`), and consent codes `bridge_disabled`, `bridge_tenant_mismatch`, `vision_policy_disabled`, `provider_not_claude_cli`, `dom_transfer_not_accepted`, `bridge_offline`. Same Idempotency-Key replays the same response.
- Mock fixture `workers/playwright/src/fixtures/checklist-api-mock.ts:241` still has prompt_version v2 and no `replan`.
- Rows the person edited (`plan_source == "human"`) are not sent and stay unchanged; `plan_hash` changes after a successful replan (review/resolve must be redone).
