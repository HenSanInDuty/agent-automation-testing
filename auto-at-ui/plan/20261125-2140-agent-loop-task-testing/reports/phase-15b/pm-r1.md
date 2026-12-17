STATUS: DONE

# PM r1 phase 15b — trả lời ASK_PM của fe-developer

Dẫn chứng: POST `agent_task_draft.py:173-176` chỉ từ chối `input_value_not_allowed` khi `has_values and not owned`. Cờ tắt + không bước type: POST cho tạo draft. GET hiện (`:314-315`) trả `false, ()` cho cả hai ca nên FE không phân biệt được.

## (a) Hành vi đúng
- Cờ tắt + không bước type: mở form 0 ô, gửi `values: []`, tạo draft (như phase 15). Không hồi quy.
- Cờ tắt + có bước type: không mở form, hiện thông báo (POST sẽ trả `input_value_not_allowed`).
- Cờ bật: form hiện N ô với "Needs exactly N characters".

## (b) Cách sửa nhỏ nhất
Chọn: BE thêm `has_type_steps: bool` vào response GET. FE dùng nó. (Không chọn "FE luôn mở khi type_steps rỗng": ca cờ tắt + có type sẽ mở form 0 ô rồi mới bị POST từ chối, UX sai.)
- be-developer (r2): `application/agent_task_draft.py` (`AgentTaskDraftInputs` thêm `has_type_steps`, tính bằng `has_test_values(trace)` trước nhánh cờ), `api/v1/routes/vision.py` (model response + map), `tests/test_agent_task_draft_inputs.py` (3 ca: cờ tắt+type, cờ tắt+không type, cờ bật), cập nhật quét tiêu chí 6 cho trường mới, graph nếu cần. Không đổi POST.
- fe-developer (sau BE): `generation-types.ts`, `generation-api.ts`, `agent-task-draft-model.ts(+test)`, `agent-task-draft-panel.tsx`: chặn chỉ khi `!owned_test_target && has_type_steps`; test `generation-api.test.ts` + spec.
Rủi ro lộ tin: `has_type_steps` chỉ cho biết có/không bước type. Thông tin này đã thấy trong replay `/trace` (bước kind=type) và qua mã lỗi POST; không lộ độ dài, tên locator, giá trị. Phương án FE-only không thêm trường nhưng UX kém. Thêm `type_step_count` bị loại vì lộ số bước khi cờ tắt, không cần.

## (c) Sửa file phase
Đã sửa `phase-15b-type-steps-expected-length.md`: shape response (header), tiêu chí 4 (ba ca + `has_type_steps`), tiêu chí 8 (điều kiện chặn). Ghi chú "PM r2 2026-11-27". Không cần user quyết.
