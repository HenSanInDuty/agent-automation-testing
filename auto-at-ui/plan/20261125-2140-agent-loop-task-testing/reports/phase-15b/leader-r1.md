STATUS: PASS

VERDICT: PASS
CONVENTION: AGENTS.md, docs/code-standards.md (api-conventions.md khong ton tai) - khop.
GRAPH: `hgraph check` = "8 graph, 556 file source - Khong co van de". `--changed` chi bao uncovered-changed cho file cua phase 08-15 (vision.py, vision-dashboard.tsx, vision-dashboard.spec.ts...), khong phai drift/stale (false positive da biet voi file tracked chua commit). Khong co file moi cua 15b. agent-task-draft.md:141 da them has_type_steps.

BLOCKING: khong co.

Kiem dac biet
1. Mot nguon: `typed_steps` (agent_task_renderer.py:112) dung o `_check_values`, `_refuse_by_policy`, `has_test_values` (:234) va GET (agent_task_draft.py:324). POST khong doi hanh vi.
2. An ninh: ReadAgentTaskDraftInputs dung actor_for_tenant + SUBMIT_GENERATION, AuthorizationError -> AgentTaskDraftNotFound (404 dong nhat, :312-313); header `Cache-Control: private, no-store` (vision.py:1058-1060); co tat/khong policy -> type_steps rong (:318-319); has_type_steps chi la bool; route khong log; /trace khong doi.
3. FE: mot nguon getAgentTaskDraftInputs (generation-api.ts:28); draftInputs khong doan (shape sai -> null); chan dung `!found.owned && found.hasTypeSteps` (panel:52); khoa `step.position` (index+1) nen step_index lap an toan; nhan "Needs exactly N characters" (panel:96); giu autoComplete off/clearInputs cua phase 15.
4. Spec vision-dashboard.spec.ts: `git diff HEAD` chi 1 dong xoa (import type VisionPolicy... bi doi), con lai la them; khong mat dong nao khac cua HEAD.
5. hgraph check sach.

Ponytail: khong co delete/yagni/stdlib/native, khong dependency moi.
OPTIONAL: `typed_steps` tra `list` khong go kieu phan tu (renderer.py:112); nen `list[<kieu step>]`.

EVIDENCE
- `uv run ruff check .` -> All checks passed!
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_agent_task_draft_inputs.py ...` -> 30 passed, 1 warning in 4.22s
- apps/dashboard `npm test` -> tests 80, pass 80, fail 0
- Khong chay Playwright (QA). Khong chay lai nhom 400 test cua dev.
