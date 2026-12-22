STATUS: PASS

CONVENTION: AGENTS.md + docs/code-standards.md (index) - khop (contract chung o packages/contracts, additive, TestExecutionRequest/Result khong doi, agent tra proposal co cau truc).
GRAPH: `hgraph check` -> "8 graph, 543 file source / Khong co van de". `hgraph check --changed` co false positive da biet cho file tracked; agent_task_renderer.py va test_agent_task_renderer.py khong nam trong danh sach loi. File moi da vao docs/graphs/agent-task-draft.md (13 lan nhac).

BLOCKING: khong co.

Tieu chi 1-8: dat (46 test renderer chay that; ruff sach; 102 test pass).

Cac diem developer neu:
(a) 4 khoa null moi qua model_dump o application/generation.py:179: khong doi hash planner (hash tinh tu source/prompt, khong tu provenance; test_codex_generation + benchmark pass), cot provenance la JSONB co san, doc ban cu validate (co test). Khong vi pham tieu chi 6 (truong tuy chon). Luu y rollback: code cu doc dong moi co extra=forbid se loi, nhung chua co ai ghi gia tri khac null truoc phase 14; null keys la khoa moi -> neu can rollback code truoc phase 14 thi phai dump exclude_none. Ghi cho phase 14.
(b) Khong them action_unsupported: chap nhan, kind la Literal dong, nhanh else chi la wait.
(c) getByText(...).first() + control_name exact getByText.or(getByLabel): dung "dang tuong duong theo kind", chi dung text ung vien da verified, khong suy doan role. getByText mac dinh substring/khong phan biet hoa thuong nen assertion yeu hon exact - chap nhan, phase 16 /broken la chot.
(d) Gia tri test khong lot: loi chi mang code co dinh; thong bao cua validate_playwright_test_source la hang so nen __context__ khong mang gia tri; test quet str/repr/args/__context__ va sentinel chi o source.

Over-engineering (ponytail):
- application/agent_task_renderer.py:L27 shrink: SOURCE_MAX_CHARS lap lai gioi han cua GeneratedTestPlannerOutput. Co the bat ValidationError thay vi dem tay (khong chan).
- application/agent_task_renderer.py:L137 shrink: _refuse_by_policy tim thu pham theo tung gia tri hoi cong phu; chap nhan vi cho ma ly do ro, khong in gia tri.
- Khong co delete/yagni/stdlib/native, khong dependency moi (khong dong pyproject/uv.lock).

OPTIONAL:
- Phase 14: map ma loi -> API; can nhac exclude_none khi dump provenance.

EVIDENCE:
- uv run ruff check . -> All checks passed!
- pytest (6 file, --basetemp trong scratchpad vi %TEMP%/pytest-of-hen bi Access denied trong sandbox) -> 102 passed
- hgraph check -> khong co van de
