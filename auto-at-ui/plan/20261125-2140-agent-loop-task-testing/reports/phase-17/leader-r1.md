STATUS: PASS

VERDICT: PASS
CONVENTION: AGENTS.md (docs/code-standards.md chi la muc luc) - khop: domain/verified_text.py thuan (chi re, collections.abc); application goi domain; contract o packages/contracts; khong doi prompt; khong dependency moi. Repo khong co api-conventions.md.
GRAPH: `hgraph check` -> "8 graph, 561 file source / Khong co van de" (exit 0). Khong co file moi cua phase 17.

BLOCKING: khong co.

Kiem theo yeu cau:
- Pham vi: cac file dung deu trong danh sach phase (verified_text.py, vision_agent_loop.py chi them `typed` list + extend + truyen vao verify_quotes, agent_task_renderer.py, contracts/agent_task_trace.py, test, ADR-047, 2 graph). Khong doi prompt, worker, dashboard.
- Khong luu gia tri go: `typed` chi la list bo nho trong _loop; verify_quotes chi ghi co boolean; step log van chi text_chars. Ghi chu renderer khong chua chu nao.
- Contract: `derived_from_typed: bool = Field(default=False, exclude_if=not flag)` (agent_task_trace.py:95). compute_hash dung model_dump nen khoa vang khi false -> hash phien cu giu; test ghim sha256 doc lap.
- Renderer: `_candidate_lines` bo item co co va dem; `_stop_conditions` ghi dong "N candidate(s) were left out ... typed in the session" (agent_task_renderer.py:72, 239-244).
- Quy tac overlap (verified_text.py:83-96): casefold + squash; bang/chua/nam trong; doan < 2 ky tu chi khop ca muc (cung quy tac _kind_of). Am tinh gia (bien doi dau/ngon ngu) va duong tinh gia (loai thua) da ghi ADR-047; huong loai thua la an toan. Hop ly.
- Phu thuoc mot chieu: dung.
- F4: bang chung khop. vision-dom.ts:46-48 chi lay alert/status/heading/p va chan BUTTON/INPUT...; server.mjs:176 ket qua la `<li>`. ADR-047 (dong 524-550) ghi F5 da sua + gioi han phien cu, F4 chua sua kem nguyen nhan va huong. Dung.
- Test: 317 passed, 19 skipped, 1 xfailed (skip = ca DB, QA phu trach). Test kiem hanh vi that (co, renderer, hash sha256, 10 ca overlap, f5_01/f5_04/f4_02).

OPTIONAL:
- 2 test loop can DB (test_a_candidate_holding_a_value_the_agent_typed..., test_nothing_typed_in_the_session...) chua co bang chung chay o host; QA can xac nhan.
- He qua da biet: draft login mat assertion "Xin chao, demo"; chap nhan theo ADR.

Over-engineering (ponytail): khong co delete/yagni/stdlib/native, khong dependency moi. `exclude_if` la tinh nang pydantic san co, nho hon sua compute_hash. Khong co shrink dang ghi.

EVIDENCE:
- CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_vision_verified_text.py tests/test_agent_task_renderer.py tests/test_agent_task_trace.py tests/test_qa_p16_e2e.py tests/test_qa_p10_verified_text.py tests/test_qa_p11_agent_task_renderer.py -> 317 passed, 19 skipped, 1 xfailed, 2 warnings
- uv run ruff check <8 file phase 17> -> All checks passed!
- hgraph check -> exit 0
