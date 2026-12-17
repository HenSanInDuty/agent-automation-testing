---
phase: 8
title: "Dashboard: xem bảng, duyệt, kết quả"
status: completed
priority: P1
owner: fe-developer
qa: required
dependencies: [3, 5, 6, 7]
---
## Mục tiêu
Trang `/checklists/[id]`: bảng phân tích sửa được, xem phần tử đã khớp, duyệt, theo dõi chạy, ma trận kết quả dòng ×
viewport, tải xlsx. Phủ acceptance 9.

## Database Impact
Không đụng.

## File liên quan
Tạo:
- `apps/dashboard/app/checklists/[id]/page.tsx`
- `apps/dashboard/app/checklists/_components/review-table.tsx`, `row-sheet.tsx`, `result-matrix.tsx`
- `apps/dashboard/app/checklist-review-model.ts`, `apps/dashboard/app/checklist-review-model.test.ts`
- `workers/playwright/src/checklist-dashboard.spec.ts`
Sửa (chỉ thêm, theo ngoại lệ trong `plan.md`):
- `apps/dashboard/app/checklist-api.ts`, `checklist-types.ts` — thêm hàm hoặc kiểu còn thiếu so với API thật.
- `workers/playwright/src/fixtures/checklist-api-mock.ts` — thêm dữ liệu giả cho các endpoint của phase 3–7.

## Luồng dữ liệu của phase này
`GET /checklists/{id}` + `GET /rows` → hiển thị theo `state`:
- `parsed`: nút "Phân tích" → hộp xác nhận nêu provider, model, số dòng sẽ gửi → `POST /analysis` với
  `accept_text_transfer: true`. Lỗi điều kiện hiện đúng mã server trả và chỉ chỗ bật (cài đặt Vision).
- `analyzing`: tiến độ theo lô, poll 2000 ms (`GET /analysis`).
- `analyzed`: bảng sửa được; "Lưu thay đổi" gửi các dòng đã đổi bằng `PUT /rows`; "Xem phần tử đã khớp" → `POST /resolve`,
  rồi poll `GET /resolve`.
- `resolved`: phần tử đã khớp theo viewport hiện trong ngăn bên của dòng (số khớp, tag, tên, đoạn HTML dạng chữ); dòng
  `count` khác 1 gắn nhãn "cần sửa mô tả", dòng `kind_not_supported` gắn nhãn "sẽ kiểm tay"; nút "Duyệt" →
  `ConfirmDialog` tóm tắt số dòng mỗi lớp và số run → `POST /decision` kèm `plan_hash`.
- `approved`: nút "Chạy" → `POST /runs` kèm `Idempotency-Key`.
- `running` / `done`: ma trận kết quả, poll `GET /results` tới khi `done`; nút "Chạy lại lô lỗi"; nút "Tải xlsx đã
  điền" (`<a href>` tới `/export.xlsx`) kèm dòng chữ "hai cột kết quả trong file sẽ được ghi lại".
Dashboard chỉ poll endpoint tổng hợp, không poll từng run.

## Convention áp dụng
`docs/architecture.md` mục "Governed generation experience": dashboard không áp luật quyền, chỉ phản ánh mã lỗi của
control plane (404 thiếu quyền hoặc không tồn tại; 409 kèm `code`); duyệt và verdict do control plane quyết. Mẫu:
`app/runs/[id]/page.tsx` (`useParams`, poll 2000 ms), `components/confirm-dialog.tsx`, `components/data-table.tsx`,
`status-badge.tsx` + `status-model.ts`, `generation-polling.ts` (hàm thuần `shouldPoll…`), thẻ ảnh ở
`runs/_components/artifacts-section.tsx:96`.

## Graph liên quan
Đọc trước: `docs/graphs/vision-dashboard*`, `docs/graphs/agent-task-draft*` (mục dashboard). Sau phase:
`hgraph check --changed`.

## Các bước thực hiện
1. `checklist-review-model.ts`: lọc (lớp, khu vực, "cần xem"), diff dòng đã sửa, `shouldPollChecklist(state)`, nhãn của
   bảy trạng thái kết quả, tóm tắt trước duyệt, điều kiện bật từng nút theo `state`, thông báo cho từng `code` 409.
2. Bảng xem / sửa: `DataTable` + `NativeSelect` (lớp) + nút mở `Sheet`; trình sửa tham số dựng chung từ danh sách khoá
   của `params` (không viết riêng cho từng loại check).
3. Ma trận kết quả: link "Mở run" (`/runs/{run_id}`); ảnh chụp bằng `artifactDownloadUrl(apiUrl, runId, artifactId)`
   trong thẻ `<img>` (kiểm thật response là inline hay attachment; attachment thì chỉ để link tải). Dòng
   `agent_advisory` hiện nhãn "Gợi ý của agent" + link `/agent?vision={session_id}`; không cộng vào số đạt.
4. Chữ lấy từ trang (`html_excerpt`, `error_message`) hiển thị như văn bản, cắt 200 ký tự; không dùng
   `dangerouslySetInnerHTML`.
5. `checklist-dashboard.spec.ts` với API giả dùng chung; đi hết luồng ở 1280×720 và 390×844.
6. Test dashboard, typecheck, lint; chạy spec với dashboard đang chạy.

## Unit test phải viết
- Model: lọc, diff, poll dừng ở `analyzed` / `resolved` / `approved` / `done`, tóm tắt, nhãn bảy trạng thái (có chữ, không
  chỉ màu), điều kiện nút, số "đạt" không gồm `agent_advisory`.
- Spec UI: bảng 196 dòng giả; đổi lớp một dòng rồi lưu (body chỉ chứa dòng đổi); đổi lớp phản hồi dưới 200 ms; poll
  không ghi đè thay đổi chưa lưu; duyệt gửi đúng `plan_hash`; 409 `plan_changed`, `reviewer_is_author`,
  `unresolved_rows` (hiện danh sách dòng) có thông báo riêng; 404 hiện trạng thái không quyền; ma trận hiện đủ bảy trạng
  thái; `html_excerpt` chứa `<script>` hiển thị như chữ; link tải xlsx đúng đường dẫn; ở cả hai viewport `scrollWidth`
  không vượt bề rộng.

## Tiêu chí xong (checklist)
- [ ] Acceptance 9 đạt (kết hợp với phase 4).
- [ ] Mỗi ô chọn và ô nhập trong bảng có `aria-label` kèm số dòng.
- [ ] Không có quyết định quyền nào ở phía trình duyệt.
- [ ] Test dashboard, typecheck, lint xanh; spec UI chạy với số bỏ qua bằng 0 (báo cáo ghi số chạy / bỏ qua).
- [ ] Một lượt đi luồng trên stack thật (không API giả) với fixture `/checklist`, ghi vào báo cáo.

## Rủi ro & tín hiệu nhận biết hỏng
- Poll không dừng khi rời trang: dọn `setInterval` trong cleanup.
- API thật lệch với client viết ở phase 4: sửa bằng cách thêm vào `checklist-api.ts` / `checklist-types.ts`, ghi chỗ
  lệch vào báo cáo.
- Ảnh không hiện vì `content_type` là `application/octet-stream`: dùng đuôi `.png` để nhận dạng như
  `artifacts-section.tsx:14`.
