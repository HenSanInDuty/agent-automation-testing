# Phase 4 — test cases (QA r1)

Chạy trên dashboard :3000 (image đã rebuild có bản chặn 5 MiB). Loại: U = unit dashboard (`node --test`), S = spec Playwright với API giả (cả 1280x720 và 390x844 trừ khi ghi khác), L = thử thật qua :3000 vào control plane thật, T = tsc/eslint.
Spec dev = `workers/playwright/src/checklist-upload.spec.ts`; spec QA = `workers/playwright/src/checklist-upload-qa.spec.ts` (QA thêm, 26 chạy).

| ID | Nhóm | Tiêu chí | Bước / dữ liệu | Mong đợi | Loại, nơi | Kết quả |
| --- | --- | --- | --- | --- | --- | --- |
| H1 | Happy | Danh sách rỗng (acc 9) | mở `/checklists`, API trả 0 | vùng "No checklists yet", `scrollWidth <= innerWidth` | S dev | PASS |
| H2 | Happy | Danh sách có dòng | 2 checklist, tên sheet rất dài | link `/checklists/{id}`, 196 dòng, không tràn | S dev | PASS |
| H3 | Happy | Upload, chọn sheet, sửa map, tạo | csv, giữ hold để thấy "Reading the file...", sửa Label rỗng, URL | gợi ý map 1/2/3/4/6/7, request multipart có boundary, body tạo đúng, chuyển trang | S dev | PASS |
| H4 | Happy | Thử thật qua :3000 | `qa-copy-*.xlsx` (zip đóng lại từ sample-with-results, sha khác) | 201, map gợi ý đúng, tạo checklist 201, chuyển `/checklists/{id}` | L tay | PASS (xem report) |
| H5 | Happy | Gợi ý map từ tiêu đề | `Trang/Khu vực/Item/Nội dung/Label/Kết quả desktop|mobile` | map đúng; sheet Archive `Item,Content,PC,Mobile` -> Item 0, Content 1, Desktop trống, Mobile 3 | U dev + S QA-map-hint | PASS |
| B1 | Biên | Ngưỡng 5 MiB | 5 MiB đúng gửi; 5 MiB + 1 không gửi, lỗi xoá khi file hợp lệ theo sau | exact: 1 request; +1: 0 request; alert biến mất | S dev (+1) + S QA-boundary | PASS |
| B2 | Biên | File 6 MB thật | `sample-over-limit-6mb.xlsx` qua trình duyệt | "File too large" ngay, 0 request tới `/api` | L tay | PASS |
| B3 | Biên | Tên file tiếng Việt rất dài | 4x "Danh sách kiểm tra ... Đạt/Không đạt" + .csv | gửi nguyên tên, dialog trong viewport, không tràn | S QA-unicode | PASS |
| B4 | Biên | Sheet rỗng | chọn sheet Blank | alert "This sheet is empty", nút Create disabled | S dev | PASS |
| B5 | Biên | Map trùng/thiếu/URL rỗng | Content = cột Item, Mobile rỗng | chữ lỗi tô cả hai ô, "Choose a column.", "Enter the page...", 0 request tạo | S dev | PASS |
| B6 | Biên | Chọn file thứ hai | thay file | upload cũ bị DELETE, preview mới | S QA-replace | PASS |
| B7 | Biên | Trả lời muộn | giữ upload, đổi sang file quá cỡ, nhả giữ | không hiện preview, upload bị xoá, lỗi quá cỡ còn | S QA-late | PASS |
| E1 | Lỗi | 422 `reject_reason` | macro_workbook (mock) | "Workbooks with macros are not accepted." | S dev | PASS |
| E1b | Lỗi | 422 thật | `not-a-workbook.xlsx` qua :3000 | `reject_reason: not_zip_or_csv` hiện chữ "neither an .xlsx workbook nor a UTF-8 .csv" | L tay | PASS |
| E2 | Lỗi | 413 từ server | mock 413 | "File too large" | S dev | PASS |
| E3 | Lỗi | 404 không quyền | mock 404 | "Not available" | S dev | PASS |
| E4 | Lỗi | 409 duplicate_upload (upload) | mock 409 | "Request conflicts..." + "already uploaded" | S QA-409 | PASS |
| E4b | Lỗi | 409 thật | tải lại `sample-with-results.xlsx` qua :3000 | cùng chữ, không có form map | L tay | PASS |
| E5 | Lỗi | 5xx upload | mock 500, rồi file tốt | "The control plane is unavailable"; lần sau chạy bình thường, lỗi biến mất | S QA-5xx | PASS |
| E6 | Lỗi | 403 upload | mock 403 "CSRF token missing." | "Request refused" + message server | S QA-403 | PASS |
| E7 | Lỗi | Mất kết nối | route abort | "Cannot reach the control plane", hết spinner | S QA-net | PASS |
| E8 | Lỗi | Tạo bị từ chối | 422 no_check_rows (dev); 409 source_deleted, 502 (QA) | chữ lý do, form và URL giữ, nút bật lại | S dev + S QA-create | PASS |
| E9 | Lỗi | Danh sách: đang tải, 404, 503, 403 | giữ list, đổi reply | "Loading checklists", "Not available", "control plane is unavailable", "Request refused" | S dev + S QA-list-403 | PASS |
| E10 | Lỗi | Đang tạo | giữ POST /checklists | Create, Cancel disabled, Esc không đóng, đúng 1 request, rồi chuyển trang | S QA-create-busy | PASS |
| A1 | A11y | Focus giữ trong hộp thoại | 25 Tab, Esc | focus luôn trong `[role=dialog]`, Esc xoá upload đã lưu | S dev | PASS |
| A2 | A11y | Focus khi mở, mở lại sạch | mở, chọn file, Cancel, mở lại | focus trong dialog; lần mở sau không có sheet, Create disabled | S QA-focus | PASS |
| A3 | A11y | Nhãn ô chọn | 8 combobox | mỗi ô có accessible name | S dev | PASS |
| R1 | Hồi quy | `Content-Type` upload/JSON | request FormData / JSON / header tường minh | multipart có boundary; JSON có `application/json`; giữ header tự đặt | U dev (3 test) | PASS |
| R2 | Hồi quy | JSON có body qua :3000 | dev r2: `POST /api/v1/checklists` 201 rồi 200 idempotent | đúng | L (dev r2; QA tạo checklist qua UI cũng dùng JSON, 201) | PASS |
| R3 | Hồi quy | Sidebar | `/checklists` active; app-shell test | aria-current=page | S dev + U | PASS |
| R4 | Hồi quy | Toàn bộ test dashboard | `node --experimental-strip-types --test` | 92/92 | U | PASS |
| R5 | Hồi quy | Luồng dashboard cũ | `vision-dashboard.spec.ts` trên :3000 | 88/88, 0 bỏ qua | S | PASS |
| R6 | Hồi quy | tsc dashboard, tsc worker, eslint | | exit 0 | T | PASS |
| R7 | Hồi quy | `dashboard-auth.spec.ts` | | tự bỏ qua (2 skipped, cần tài khoản thật; không thuộc phase 4) | S | N/A (không chạy được) |
| X1 | Acc 9 spec | Số bỏ qua = 0 | 2 lượt chạy spec dev | 24 chạy / 0 bỏ qua | S | PASS |
| X2 | Không tái hiện bug cũ | "Boundary 400" nếu gắn JSON header | U R1 + L H4 (upload thật 201) | upload không 400 | U + L | PASS |
