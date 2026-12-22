STATUS: DONE

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (docs/api-conventions.md không tồn tại; route đặt tên theo route anh em `.../test-draft`)
- graphs: agent-task-draft, vision-exploration
- blast radius: 3 file bị phụ thuộc (test_agent_task_draft.py, test_agent_task_renderer.py, test_qa_p11_agent_task_renderer.py) / 25 file phụ thuộc (hgraph brief)

## Impact inventory
- Database: không đụng (không bảng, cột, migration, backfill, index). Chỉ đọc phiên, trace, policy.
- File sửa: `apps/control-plane/application/agent_task_renderer.py` (thêm `typed_steps`, dùng chung; không đổi hành vi),
  `application/agent_task_draft.py` (mixin `_DraftSession` chứa nguyên văn `_check_assessment`/`_read_trace` chuyển từ `CreateAgentTaskDraft`;
  thêm `ReadAgentTaskDraftInputs`, `AgentTaskDraftInputs`; `execute` của POST không đổi), `api/v1/routes/vision.py` (route + 2 model;
  tách `_draft_refusal` dùng chung cho POST và GET, ánh xạ mã lỗi y hệt).
- File tạo: `tests/test_agent_task_draft_inputs.py` (28 test). Sửa test: `tests/test_qa_p08_agent_task_trace.py` (+2 ca).
- Caller đổi chữ ký: không (`grep _check_values`/`has_test_values`: chỉ renderer và draft). Contract chung: không đổi (`packages/contracts/**`, `/trace`, POST không đụng).
- Route mới: `GET /api/v1/vision/explorations/{session_id}/test-draft/inputs`.

## Ladder cho helper mới
- Đã tìm: danh sách bước `type` được dựng inline 3 lần ở `agent_task_renderer.py:113` (`_check_values`), `:130` (`_refuse_by_policy`), `:226` (`has_test_values`).
  Không có hàm sẵn có để dùng lại -> thêm `typed_steps` (`agent_task_renderer.py:112`), thay cả 3 chỗ (một nguồn). Không thêm lớp/abstraction khác.
- `_DraftSession` mixin: không nhân đôi `_check_assessment`/`_read_trace` (`agent_task_draft.py:104`); chuyển chỗ, không đổi thân hàm.
- Test hiện có: `tests/test_agent_task_draft*.py`, `test_qa_phase14*`, `test_qa_p08*`. Chưa có test: route có DB thật (xem "Hạn chế").

## Hành vi (khớp tiêu chí 1-7)
1. `typed_steps(trace)` dùng chung; test `values_as_long_as_the_answer_say_are_accepted_by_the_post_use_case` (POST không `input_value_mismatch/missing`) và `one_value_more_or_less...`.
2. `actor_for_tenant` + `require(SUBMIT_GENERATION)`; thiếu quyền / khác tenant / không có phiên đều `AgentTaskDraftNotFound` -> 404 cùng body `{"detail":"Visual exploration not found."}` (test so ba body bằng nhau).
3. `Cache-Control: private, no-store` (200). Lỗi 404/409 là phản hồi lỗi chuẩn của app (không đặt header riêng, như POST).
4. Cờ tắt hoặc không có policy: `owned_test_target:false, type_steps:[]`. Cờ bật không có bước `type`: `true, []`.
5. Dùng `_check_assessment` và `_read_trace` y POST; không đòi consistency (test: nhóm không nhất quán vẫn đọc được inputs, POST vẫn `assessment_inconsistent`).
6. Model đóng `extra="forbid"`; `locator_name = step.locator.value` (giá trị locator đã verified và đã qua `validate_locator_value`, cũng là chuỗi renderer ghi vào source). Test quét: không có sentinel, `version:`, bounding, operation_id, locator_id, session_id.
7. Không log/audit/ghi; test `route_logs_nothing_and_writes_nothing`; test `/trace`: `text_chars` không xuất hiện trong `vision_replay.py`, `vision_results.py` (qa_p08).

## Output thật
`uv run ruff check .` -> `All checks passed!`

`CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_agent_task_draft_inputs.py tests/test_agent_task_draft.py tests/test_agent_task_draft_routes.py tests/test_qa_phase14_agent_task_draft.py tests/test_qa_p08_agent_task_trace.py tests/test_agent_task_trace.py tests/test_agent_task_consistency.py tests/test_agent_task_review_guards.py tests/test_qa_p11_agent_task_renderer.py tests/test_dashboard_route_contracts.py tests/test_vision_routes.py -q`
-> `398 passed, 105 skipped, 1 xfailed, 9 warnings in 237.14s`. Lần chạy rộng hơn có thêm `test_agent_task_renderer.py`: `441 passed, 105 skipped, 1 xfailed, 1 error`; error là
`PermissionError: [WinError 5] Access is denied: 'C:\Users\hen\AppData\Local\Temp\pytest-of-hen'` ở `test_the_source_is_valid_javascript` (fixture tmp_path của môi trường, không liên quan thay đổi).
Hạn chế: 105 skipped do PostgreSQL fixture (127.0.0.1:55437) không chạy; các ca route DB thật (`test_agent_task_draft_routes.py`, `test_qa_phase14`) bị skip. Ca route mới chạy bằng
`TestClient` với repository in-memory + transaction giả (qua `routes.Sql*Repository`), nên SQL thật của GET chưa được chạy (chỉ dùng lại repository mà POST đã dùng).

## HANDOFF_FE
- Route: `GET /api/v1/vision/explorations/{session_id}/test-draft/inputs`. Không cần CSRF, không `Idempotency-Key`, không body. Xác thực/tenant như các route vision khác.
- Header trả về: `Cache-Control: private, no-store`.
- Trạng thái: 200; 404 `{"detail":"Visual exploration not found."}` (không có phiên / khác tenant / thiếu quyền, không phân biệt);
  409 `{"detail":{"code":...}}` cùng mã POST: `session_not_completed`, `assessment_unavailable`, `assessment_not_achieved`, `evidence_expired`,
  và mã builder (`operation_failed`, `action_outcome_unknown`, `locator_unavailable`, `ephemeral_locator`, `action_unsupported`; có thể kèm `step_index`, `operation_id`).
  Không có `assessment_inconsistent`/`origin_not_allowed`/`input_value_*` (GET không kiểm). 422 `input_value_*` không xảy ra.
- Trường: `owned_test_target: boolean`, `type_steps: [{ step_index: int, locator_name: string, text_chars: int }]`.
- LƯU Ý: `step_index` là bước agent, một bước có nhiều lệnh `type` thì lặp `step_index` (ví dụ dưới). Dùng vị trí trong mảng làm thứ tự/khoá, không dùng `step_index` làm khoá duy nhất. Thứ tự mảng = thứ tự giá trị mà POST `values` đòi.
- Cờ bật (JSON thật từ test, thân phản hồi nguyên văn; tiếng Việt xuất UTF-8):
  `{"owned_test_target":true,"type_steps":[{"step_index":1,"locator_name":"Tên đăng nhập","text_chars":24},{"step_index":1,"locator_name":"Mật khẩu","text_chars":24}]}`
- Cờ tắt (hoặc project chưa có policy): `{"owned_test_target":false,"type_steps":[]}`
- Cờ bật, không bước `type`: `{"owned_test_target":true,"type_steps":[]}`
- Lỗi 409 ví dụ thật: `{"detail":{"code":"session_not_completed"}}`; 404: `{"detail":"Visual exploration not found."}`.

## GRAPH_UPDATE
- graph đã cập nhật: agent-task-draft (mục "Độ dài mong đợi (phase 15b)", file test mới), vision-exploration (ghi chú phase 15b); `sync --apply` cả hai
- file mới đã đưa vào graph: tests/test_agent_task_draft_inputs.py (agent-task-draft)
- hgraph check: `8 graph, 556 file source — ✔ Không có vấn đề.` (chạy `hgraph check` toàn bộ; `hgraph which` xác nhận route vision.py -> agent-task-draft, vision-exploration)
- `sync` in cảnh báo "file không còn dính graph" (13/4 file) nhưng danh sách file của graph giữ nguyên (33 và 68); không xoá file nào.

## Không làm / tồn đọng
- Không commit, không migration, không đụng FE, `packages/contracts/**`, `/trace`, POST. `docs/graphs/vision-dashboard.md` thuộc fe.
- Chưa chạy được GET trên PostgreSQL thật (DB fixture không chạy trong phiên này).
