---
phase: 4
title: "Dashboard: danh sách, tải lên, map cột"
status: completed
priority: P1
owner: fe-developer
qa: required
dependencies: [1]
---
## Mục tiêu
Trang `/checklists`: danh sách checklist và hộp thoại tải lên (chọn project, file, sheet, map cột, URL đích). Viết
client API và kiểu cho toàn bộ endpoint trong `plan.md` để phase 8 dùng. Phần đầu của acceptance 9.

## Database Impact
Không đụng.

## File liên quan
Tạo:
- `apps/dashboard/app/checklist-api.ts`, `apps/dashboard/app/checklist-types.ts`
- `apps/dashboard/app/checklist-model.ts`, `apps/dashboard/app/checklist-model.test.ts`
- `apps/dashboard/app/checklists/page.tsx`
- `apps/dashboard/app/checklists/_components/upload-dialog.tsx`, `map-columns.tsx`
- `workers/playwright/src/fixtures/checklist-api-mock.ts` — API giả dùng chung cho spec của phase 4 và phase 8.
- `workers/playwright/src/checklist-upload.spec.ts`
Sửa:
- `apps/dashboard/app/api-client.ts` — `:17` không gắn `Content-Type: application/json` khi `init.body instanceof FormData`.
- `apps/dashboard/app/components/app-shell-state.ts` (`navigationItems`, `:1-8`), `app-shell.tsx` (icon và nhóm
  Workspace, `:22-34`), `app-shell.test.ts` (một assert).

## Luồng dữ liệu của phase này
Chọn file → `FormData` → `POST /api/v1/checklists/uploads` (same-origin qua rewrite Next) → nhận danh sách sheet và
dòng tiêu đề → người chọn sheet, chỉnh map cột (gợi ý sẵn từ tiêu đề) → `POST /api/v1/checklists` → chuyển tới
`/checklists/{id}`. Dashboard không đọc xlsx và không tự suy quyền; chỉ hiển thị lỗi control plane trả (404, 409, 413,
422 kèm `reject_reason`).

## Convention áp dụng
`AGENTS.md`: TypeScript chỉ cho dashboard và worker. `docs/architecture.md` mục "Governed generation experience":
dashboard là client mỏng, không áp luật phân quyền hay redaction ở trình duyệt. Mẫu theo file cùng loại:
`app/projects/page.tsx`, `app/generation-api.ts`, `app/generation-types.ts`, `*-model.ts` + `node --test`. Nhãn và tone
trạng thái dùng `components/status-model.ts` / `status-badge.tsx` sẵn có (kiểm trước; chỉ thêm bảng riêng khi thiếu).

## Graph liên quan
Đọc trước: `docs/graphs/vision-dashboard*` (mục "Chạm vào đây"). `app-shell.tsx` và `next.config.mjs` chưa thuộc graph
nào. Sau phase: `hgraph check --changed`; graph `checklist-dashboard` lập ở phase 11.

## Các bước thực hiện
1. Sửa `api-client.ts`; chạy toàn bộ `pnpm --filter @auto-at/dashboard test`.
2. `checklist-types.ts` và `checklist-api.ts` cho mọi endpoint ở bảng API của `plan.md` (kể cả endpoint của phase 3–7,
   viết theo hợp đồng trong plan; phase 8 được thêm khi lệch).
3. `checklist-model.ts`: kiểm map cột (nội dung và hai cột kết quả là bắt buộc, không trùng cột), gợi ý map từ tiêu đề,
   dựng `FormData`.
4. Trang danh sách và hộp thoại bằng component sẵn có (`DataTable`, `ui/dialog`, `ui/native-select`, `ui/input`,
   `states.tsx`, `Alert`). Mục điều hướng.
5. API giả dùng chung và `checklist-upload.spec.ts` (theo khuôn `vision-dashboard.spec.ts:73-80`, dùng `setInputFiles`).
6. **Thử thật qua cổng 3000:** tải một file khoảng 0,5 MB và một file 5 MB qua `http://127.0.0.1:3000`; ghi kết quả
   (rewrite Next có chặn body không); gọi một API JSON có body qua cùng cổng để chắc header JSON vẫn đúng; tải file sai
   định dạng để thấy lỗi của server.
7. Typecheck, lint.

## Unit test phải viết
- `checklist-model.test.ts`: kiểm map cột (thiếu, trùng), gợi ý từ tiêu đề `Trang/Khu vực/Item/content/label/desktop/mobile`,
  `FormData` có đúng hai trường.
- `app-shell.test.ts`: `/checklists` và `/checklists/abc` đều active.
- API client: request tải lên không có header `Content-Type` do code đặt; request JSON vẫn có `application/json`.
- `checklist-upload.spec.ts` (API giả): danh sách rỗng; mở hộp thoại, chọn file, chọn sheet, sửa map cột, gửi; lỗi 422
  hiện `reject_reason`; 413; 404 không quyền; ở 1280×720 và 390×844 `scrollWidth` không vượt viewport; focus ở lại
  trong hộp thoại; mỗi ô chọn có nhãn.

## Tiêu chí xong (checklist)
- [ ] Tải file qua cổng 3000 tạo được checklist; kết quả thử file 5 MB có trong báo cáo.
- [ ] Trạng thái: đang tải, chưa có checklist, file bị từ chối (hiện lý do), không quyền.
- [ ] `checklist-upload.spec.ts` chạy với số test bị bỏ qua bằng 0 (báo cáo ghi số chạy / bỏ qua).
- [ ] Test dashboard, typecheck, lint xanh.

## Rủi ro & tín hiệu nhận biết hỏng
- Tải lên trả 400 "boundary": header JSON vẫn bị gắn.
- File 5 MB bị cắt hoặc 413 qua proxy: báo lại, không tự thêm middleware; cần quyết định cấu hình.
- Kiểu `Record<NavHref, LucideIcon>` chặt: thiếu icon là lỗi typecheck.
- Spec bị bỏ qua vì thiếu env `VISION_DASHBOARD_URL` mà vẫn "xanh": phải chạy với dashboard thật đang chạy.
