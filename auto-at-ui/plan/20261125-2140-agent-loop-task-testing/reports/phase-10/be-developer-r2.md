STATUS: DONE

CONTEXT_CHECK
- conventions: docs/code-standards.md, AGENTS.md
- graphs: agent-task-draft (docs/graphs/agent-task-draft.md)
- blast radius: hgraph brief 0 dependents / 0 dependencies for the two target files

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi import giữa các file trong graph
- hgraph check: "8 graph, 540 file source — Không có vấn đề."

## Changes (r2, option A)
- `packages/contracts/.../agent_task_trace.py`: new closed models `VerifiedTextItem` (kind in alert/status/heading/paragraph/control_name = `CodexPageTextItem` kinds + control_name; text 1..160 = PAGE_TEXT_MAX_CHARS; check_index 0..11), `VerifiedText` (items max `VERIFIED_TEXT_ITEMS_MAX`=100, dropped>=0, truncated bool); `AgentTaskAssessmentCopy.verified_text: VerifiedText | None = None`. Docstrings record the relaxed phase-08 criterion 4 for this field only (user decision 2026-11-27).
- `compute_hash`: dumps, then pops `task_assessment.verified_text` when it is None. Works on the dumped dict because `seal` calls it on a `model_construct` model whose `task_assessment` is still a dict (first attempt using the attribute crashed in `test_qa_p08...::test_p08_hash_changes_on_each_single_field...`, fixed).
- `apps/control-plane/domain/agent_task_trace.py`: `_assessment` unchanged in logic; `verified_text` passes through `_without_refs` (dump -> validate) untouched, ref stripping only touches summary/expectation/evidence. Decision + reasoning in the `_without_refs` docstring.
- `apps/control-plane/domain/verified_text.py`: `VERIFIED_ITEMS_MAX = 100` (matches contract); candidates over it count as `dropped`. Needed because the producer had no cap (12 checks x many quotes could exceed the contract).
- `tests/test_agent_task_trace.py`: 5 new test functions (13 cases).

## Hash of old assessments: unchanged
Naively `verified_text: None` WOULD be serialized into canonical JSON and change every old hash; the contract had no omit-empty mechanism. Hence the pop in `compute_hash`. Proof: `test_an_assessment_without_verified_text_hashes_exactly_as_before_phase_10` rebuilds the pre-phase-10 payload (dump minus the key), hashes it independently with sha256 and asserts equality with `trace_hash`. An empty-but-present `verified_text` (`items=[]`) is hashed (differs), as intended. Side effect: `model_dump_json()` of a trace without candidates still shows `"verified_text":null` (only the hash omits it).

## Ref-masking decision
`_REF_SHAPE` NOT applied to `verified_text.items[].text`: masking `Meeting at 12:30` would corrupt the assertion. A real agent ref (`1:7`) cannot be there because an item exists only when the quote equals observed page text or a control name (or sits inside page-text item), and refs are controller bookkeeping, never page text. Test: `12:30` is kept verbatim.

## Sample trace fragment
```json
"task_assessment": {"schema_version":"v1","status":"achieved","summary":"Signed in and read the greeting.",
 "checks":[{"expectation":"Greeting shown","status":"met","evidence":"'Hi demo'"}],"source":"agent",
 "stop_reason":"agent_done","facts":{...},"advisory":true,
 "verified_text":{"items":[{"kind":"status","text":"Hi demo","check_index":0}],"dropped":0,"truncated":false}}
```

## Tests added
- verified_text copied unredacted (12:30 kept), JSON round-trip, hash changes on text/count/dropped/kind edit
- old-hash equivalence (above)
- malformed (9 cases: unknown key at top and inside item, kind "banner", text 161 chars, empty text, 101 items, dropped -1, check_index 12, non-object) -> `AgentTaskTraceRefused("assessment_unavailable")`
- real `verify_quotes` output (status/paragraph/control_name + a dropped quote) accepted and equal after round-trip
- `verify_quotes` never exceeds the contract cap (300 matching quotes -> 100 items, 200 dropped)
- existing `surprise` key test (line ~386) still passes, unchanged.

## Command output
`uv run ruff check .` -> `All checks passed!` (one import-order fix applied to my test file first).
pytest (8 files, CODEX_BRIDGE_ENABLED=false, Postgres 55437): `409 passed, 1 xfailed, 3 warnings in 200.83s`; 0 skipped, no connection drop. The one xfail is pre-existing (not in my files). First run, before the compute_hash fix: `1 failed, 408 passed, 1 xfailed` (the crash above).
Warnings: Pydantic serializer warnings in `test_qa_p08...::test_p08_hash_changes...` come from `seal`'s `model_construct` with raw dicts (QA's test passes strings); not an error.
`hgraph check` -> `✔ Không có vấn đề.` `hgraph sync` not needed (no import change between graph files).

## For QA
No test in `test_qa_p08_agent_task_trace.py` / `test_qa_p09_agent_task_consistency.py` went red after the fix. Not touched. Their "no typed value in the trace" scans do not currently see `verified_text` because no fixture supplies one; QA should add a case allowing verified_text as the relaxed exception.

Not done (as instructed): criterion 7 live run, stack restart, commit, migration.
