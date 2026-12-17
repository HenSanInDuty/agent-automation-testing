STATUS: DONE

CONTEXT_CHECK
- conventions: docs/code-standards.md (brief hgraph)
- graphs: vision-dashboard
- blast radius: 15 file phụ thuộc (hgraph brief)

## Thay đổi
- generation-types.ts: `AgentTaskDraftInputs` thêm `has_type_steps: boolean`.
- generation-api.ts: không đổi (trả nguyên JSON, không liệt kê trường); generation-api.test.ts: answer có `has_type_steps`.
- agent-task-draft-model.ts: `DraftInputs` thêm `hasTypeSteps`; `draftInputs` yêu cầu `has_type_steps` kiểu boolean (thiếu = null, không đoán).
- agent-task-draft-panel.tsx: chặn chỉ khi `!found.owned && found.hasTypeSteps`; cờ tắt + không type mở form 0 ô, POST `values: []`.
- agent-task-draft-model.test.ts: 3 ca + cờ bật không type; shape sai (thiếu/không phải boolean `has_type_steps`).
- vision-dashboard.spec.ts: mock mặc định `has_type_steps: api.typeSteps > 0` (cờ bật); ca "no type step" dùng cờ tắt + `has_type_steps:false` (form 0 ô, body `[{values: []}]`); ca refusal cờ tắt + `has_type_steps:true` (không mở form, thông báo). `git diff` spec: chỉ 1 dòng xoá (import type có từ trước), không xoá nhầm.
- docs/graphs/agent-task-draft.md:141: thêm `has_type_steps` vào shape, không sửa gì khác.

## Output thật
- apps/dashboard `npm run typecheck`: tsc --noEmit, không lỗi
- `npm run lint`: eslint ., không lỗi
- `npm test`: tests 80, pass 80, fail 0
- workers/playwright `npm run typecheck`: không lỗi
- spec vision-dashboard.spec.ts (dev server 3107 qua script wrapper, đã taskkill; port không còn LISTEN): `88 passed (3.8m)`
- `hgraph check`: 8 graph, 556 file source / ✔ Không có vấn đề.

## GRAPH_UPDATE
- graph đã cập nhật: không cần (không thêm/xoá file, không đổi import); vision-dashboard.md không cần sửa
- file mới đã đưa vào graph: không
- hgraph check: ✔ Không có vấn đề.

Chưa xem ảnh bằng mắt; kiểm bằng khẳng định text của spec. Bảo đảm riêng tư phase 15 giữ nguyên (ca privacy spec vẫn pass).
