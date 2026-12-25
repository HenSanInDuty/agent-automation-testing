STATUS: DONE

CONTEXT_CHECK
- conventions: AGENTS.md (read via hook), docs/code-standards.md (per hgraph brief); no docs/api-conventions.md in this repo
- graphs: checklist-upload (docs/graphs/checklist-upload.md)
- blast radius: 16 dependents (hgraph brief, depth 2); change is test-only, one file

Change: tests/test_checklist_map.py only.
- Renamed test to `test_a_row_of_a_phase_06_kind_renders_into_a_batch_without_being_unrendered` (4 params unchanged).
- Assertion: `rendering.unrendered == {}`, `rendering.batches` non-empty, `row.row_no in batch.row_nos` for some batch.

Checks:
- `uv run pytest tests/test_checklist_map.py --basetemp .pytest-artifacts/p6fix -q`: `42 passed in 0.38s` (exit 0)
- `uv run ruff check tests/test_checklist_map.py`: `All checks passed!` (exit 0)

Not done: no commit, no checkout, no stash. No graph update needed (no file added/removed, no import change).
