STATUS: DONE

# Phase 12 — be-developer-junior r2: sửa test giả lập audit repository

CONTEXT_CHECK: ok

## CONTEXT_CHECK
- conventions: `AGENTS.md` (đọc nguyên văn: test HTTP cho mỗi thay đổi hành vi, `api/` chỉ HTTP) và `docs/code-standards.md` (chỉ là chỉ mục). Không có CONVENTION_ISSUE.
- graphs: `vision-exploration` (`docs/graphs/vision-exploration.md`, file test đã thuộc graph này theo `hgraph which`).
- blast radius: `hgraph brief tests/test_vision_tree_capacity.py` báo 0 file bị phụ thuộc (depth 2); 1 file nền (`apps/control-plane/config.py`).

## Thay đổi đã làm

### Sửa `tests/test_vision_tree_capacity.py` (một lệnh monkeypatch, trong `test_project_policy_capacity_http_round_trip_and_enforcement`, ngay sau dòng `SqlAlchemyGenerationRepository`)
```python
monkeypatch.setattr(generation, "SqlAlchemyAuditEventRepository",
                    lambda _session: SimpleNamespace(append=lambda event: None))
```
- `SimpleNamespace` đã được import sẵn (dòng 3), không thêm import.
- Không đổi assertion nào, không đổi hành vi được kiểm.
- Không sửa route `apps/control-plane/api/v1/routes/generation.py`, test audit mới `tests/test_generation_policy_audit.py`, repository, hay file khác.

## Kiểm chứng (output thật)

`uv run ruff check .`
```
All checks passed!
RUFF_RC=0
```

`CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_generation_policy_audit.py tests/test_dashboard_route_contracts.py tests/test_vision_agent_task_assessment.py tests/test_vision_tree_capacity.py tests/test_vision_policy_routes.py -q --basetemp <scratchpad>/pt-p12r2`
```
........................................................................ [ 69%]
...............................                                          [100%]
============================== warnings summary ===============================
.venv\Lib\site-packages\_pytest\config\__init__.py:833
  PytestAssertRewriteWarning: Module already imported so cannot be rewritten; vision_trace_fixtures
.venv\Lib\site-packages\fastapi\testclient.py:1
  StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
103 passed, 2 warnings in 28.73s
PYTEST_RC=0
```
Basetemp: `C:/Users/hen/AppData/Local/Temp/claude/920469b1ee901aec/2bc971fb-0eac-48dd-a98c-7151947722f9/scratchpad/pt-p12r2` (không có PermissionError).

`hgraph check`
```
hgraph check — 8 graph, 545 file source
✔ Không có vấn đề.
HGRAPH_RC=0
```
`hgraph which tests/test_vision_tree_capacity.py` → `vision-exploration`. Không cần thêm graph, không chạy `hgraph sync`/`--apply`.

## Lỗi/lưu ý
- Không có BLOCKING hay FAIL còn lại. Lỗi vòng 1 (`AttributeError: 'NoneType' object has no attribute 'add'` tại `repositories.py:760`) đã hết: test giả lập repository audit nên `append` không chạm session `None`.
- `hgraph check --changed` không chạy trong vòng này; vòng 1 đã ghi nhận nó báo false positive tiền tố `auto-at-ui/` cho các file chưa commit, nên dùng `hgraph check` (toàn bộ) làm kiểm tra chính.

## Impact inventory
### Database
Không đụng.

### File & contract
- Sửa: `tests/test_vision_tree_capacity.py` (thêm 2 dòng monkeypatch trong một test). Lý do: user duyệt mở rộng phạm vi, theo `phase-12-audit-project-policy-route.md` mục "File liên quan".
- Caller đổi: không có. Không đổi chữ ký hàm, route, response, hay contract.

## GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import.
- file mới đã đưa vào graph: không có
- hgraph check: `✔ Không có vấn đề.` (HGRAPH_RC=0)

## Không làm
- Không commit, không chạy migration, không sửa `.env`, không đụng route hay test audit mới.
- Không chạy nền, không mở server/docker; không có tiến trình nào cần dọn.
