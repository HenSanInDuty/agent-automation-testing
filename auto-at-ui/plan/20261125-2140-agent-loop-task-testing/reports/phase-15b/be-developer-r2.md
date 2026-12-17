STATUS: DONE

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (docs/api-conventions.md không tồn tại)
- graphs: agent-task-draft, vision-exploration
- blast radius: 2 file bị phụ thuộc (tests/test_agent_task_draft_inputs.py, tests/test_agent_task_draft.py) / 25 file phụ thuộc

## Impact
- Database: không đụng. POST không đổi. Không file mới, không đổi import.
- `application/agent_task_draft.py`: `AgentTaskDraftInputs` thêm `has_type_steps: bool = False`; `ReadAgentTaskDraftInputs.execute` tính `has_test_values(trace)` trước nhánh cờ, trả kèm cả khi cờ tắt/không policy (`type_steps` vẫn rỗng khi cờ tắt).
- `api/v1/routes/vision.py`: `AgentTaskDraftInputsResponse` thêm `has_type_steps: bool`, map từ use case.
- `tests/test_agent_task_draft_inputs.py`: cập nhật ca có sẵn + thêm ca cờ tắt không type (use case: POST `values: []` vẫn tạo draft; route), cờ tắt có type (`has_type_steps: true`), quét tiêu chí 6 (`set(data) == {owned_test_target, has_type_steps, type_steps}`). Tổng 30 test.
- `has_type_steps` chỉ là bool: không lộ độ dài, tên locator, giá trị khi cờ tắt.

## Output thật
`uv run ruff check .` -> `All checks passed!`
`CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_agent_task_draft_inputs.py` -> `30 passed, 1 warning in 4.73s`
Nhóm (draft_inputs, draft, draft_routes, qa_phase14, qa_p08, agent_task_trace, consistency, review_guards, qa_p11 renderer, dashboard_route_contracts, vision_routes) -> `400 passed, 105 skipped, 1 xfailed, 9 warnings in 236.94s`. 105 skipped = fixture PostgreSQL không chạy (như r1).
`hgraph check` -> `8 graph, 556 file source ✔ Không có vấn đề.`

## HANDOFF_FE
Route `GET /api/v1/vision/explorations/{session_id}/test-draft/inputs`, header `Cache-Control: private, no-store`. Trường mới `has_type_steps: boolean` (có bước `type` hay không, bất kể cờ). Khoá: `owned_test_target`, `has_type_steps`, `type_steps`. POST không đổi.
Quy tắc FE: chặn khi `!owned_test_target && has_type_steps`; cờ tắt + `!has_type_steps` mở form 0 ô, gửi `values: []`; cờ bật hiện N ô theo `type_steps` (lặp `step_index` được, dùng vị trí mảng làm khoá).
JSON thật (thân phản hồi từ test route, các assert so bằng dict):
1. Cờ bật: `{"owned_test_target":true,"has_type_steps":true,"type_steps":[{"step_index":1,"locator_name":"Tên đăng nhập","text_chars":24},{"step_index":1,"locator_name":"Mật khẩu","text_chars":24}]}`
2. Cờ tắt, không bước type: `{"owned_test_target":false,"has_type_steps":false,"type_steps":[]}`
3. Cờ tắt, có bước type: `{"owned_test_target":false,"has_type_steps":true,"type_steps":[]}`
(Cờ bật không bước type: `{"owned_test_target":true,"has_type_steps":false,"type_steps":[]}`. Không policy = như cờ tắt.)
Lỗi giữ nguyên r1 (404/409).

## GRAPH_UPDATE
- graph đã cập nhật: không cần ở phiên này (không thêm/xoá file, không đổi import). `docs/graphs/agent-task-draft.md:141` còn mô tả `{owned_test_target, type_steps}` và "cờ tắt thì type_steps rỗng"; file nằm ngoài phạm vi được sửa, cần thêm `has_type_steps` ở vòng sau nếu PM cho phép.
- hgraph check: `✔ Không có vấn đề.`
