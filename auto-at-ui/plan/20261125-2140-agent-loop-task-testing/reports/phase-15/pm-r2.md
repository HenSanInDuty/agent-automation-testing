STATUS: DONE

# PM r2 - tạo phase 15b

## Việc đã làm
- Tạo `phase-15b-type-steps-expected-length.md` (frontmatter `phase: 15b`, `owner: both`, `qa: required`, `dependencies: [phase-15]`).
- `plan.md`: thêm dòng 15b sau dòng 15; dòng 16 phụ thuộc `15, 15b`.
- `phase-16-end-to-end-fixture.md`: `dependencies: [phase-15, phase-15b]`; thêm tiêu chí 4b (ca e2e: form/route hiện độ dài mong đợi; cờ tắt thì không có).
- Không đổi gì khác (dòng 15 trong plan.md vẫn ghi "chờ user"; leader cập nhật khi nghiệm thu).

## Kiểm chứng bằng source
- POST thật: `api/v1/routes/vision.py:930` (`/explorations/{session_id}/test-draft`), response model `AgentTaskDraftResponse` `:905`; route consistency `:871`.
- Use case: `application/agent_task_draft.py` (`require SUBMIT_GENERATION` `:125-128`, cờ owned `:141-143`, `_check_assessment` `:211`, `_read_trace` `:224`).
- Nguồn độ dài: `application/agent_task_renderer.py:112-125` (`_check_values`), `contracts/agent_task_trace.py:139` (`text_chars`).
- Phát hiện lệch so với lời giao: `packages/contracts/.../generation.py` KHÔNG chứa kiểu draft agent-task (kiểu response nằm ở `vision.py`), nên 15b không đụng contracts; đã ghi cấm trong phase.
- FE hiện dựng bước `type` từ `/trace` (`agent-task-draft-panel.tsx:49`, `agent-task-draft-model.ts:18`); 15b đổi sang route mới để chỉ còn một nguồn.

## Owner: both, tuần tự (be trước, fe sau), file tách rời
Lý do: FE phụ thuộc hợp đồng route nên tuần tự trong một phase; nhưng FE đụng TypeScript, test dashboard và spec Playwright (ngoài toolchain be), nên không giao be làm cả. Phần FE ngắn nên không tách phase riêng.
- be: `routes/vision.py`, `application/agent_task_draft.py`, `application/agent_task_renderer.py` (chỉ xuất hàm liệt kê dùng chung), `tests/test_agent_task_draft_inputs.py` (mới), `tests/test_agent_task_draft_routes.py`, `tests/test_qa_p08_agent_task_trace.py`, graph `agent-task-draft`, `vision-exploration`.
- fe: `generation-types.ts`, `generation-api.ts`, `agent-task-draft-model.ts` + `.test.ts`, `agent-task-draft-panel.tsx`, `generation-api.test.ts`, `workers/playwright/src/vision-dashboard.spec.ts`, graph `vision-dashboard`.

## An ninh đã đưa vào tiêu chí
Cùng quyền SUBMIT_GENERATION + tenant (404 không phân biệt), `Cache-Control: private, no-store`, chỉ trả độ dài khi cờ owned test target bật, không log body/giá trị, không thêm vào `/trace`, response không có giá trị gõ/ref/toạ độ/operation_id, test quét.

## Điểm mở nhỏ (không chặn)
Tên route mặc định `.../test-draft/inputs`; be có thể đổi nếu `docs/api-conventions.md` đòi khác và ghi tên cuối vào báo cáo.

## File tạo/sửa
- Tạo: `plan/20261125-2140-agent-loop-task-testing/phase-15b-type-steps-expected-length.md`, `reports/phase-15/pm-r2.md`
- Sửa: `plan/20261125-2140-agent-loop-task-testing/plan.md`, `plan/20261125-2140-agent-loop-task-testing/phase-16-end-to-end-fixture.md`
