STATUS: DONE (bước 6 và spec đã chạy trên dashboard thật; 1 phát hiện cần quyết định: file quá cỡ qua proxy Next đôi khi ra 500 thay vì 413)

# Phase 4 — fe-developer r2 (bước 6, spec, nhìn render thật)

Không sửa code ở vòng này, nên không cần rebuild dashboard. Không docker compose, không sửa `.env`/backend.
CONTEXT_CHECK: như r1 (AGENTS.md, graph vision-dashboard, blast radius 28 file).

## 1. Bước 6 qua `http://127.0.0.1:3000` (curl, header auth local, project Project-MCT `8f2d5531-...`)

| File | Cỡ gửi | Kết quả |
| --- | --- | --- |
| sample-0.5mb.xlsx | 515.775 B | 201, sheet Home, 40 dòng |
| sample-5mb.xlsx | 4.903.773 B | 201, sheet Home, 40 dòng (không bị cắt, rewrite Next không chặn) |
| sample-over-limit-6mb.xlsx | 6.295.240 B | **500 "Internal Server Error"** qua :3000; cùng file gọi thẳng :7000 ra **413 `too_large`** |
| not-a-workbook.xlsx | 412 B | 422 `{reject_reason: "not_zip_or_csv"}` |
| gửi lại sample-0.5mb | — | 409 `{code: duplicate_upload, upload_id}` |

JSON có body qua cùng cổng: `POST /api/v1/checklists` với `Content-Type: application/json` ra 201 (lần 1) và 200 cùng checklist (lần 2, idempotent), nên header JSON vẫn đúng. Trong trình duyệt, request tải lên có `content-type: multipart/form-data; boundary=----WebKit...` (không bị gắn JSON).

**Phát hiện (cần quyết định, không tự sửa):** file vượt trần qua proxy Next không ổn định. Control plane trả 413 ngay khi vượt trần rồi đóng kết nối trong lúc proxy còn đang ghi body, dashboard log `ECONNRESET`, và client nhận 500. Chạy lại trong trình duyệt: desktop ra 413, mobile (lần chạy khác) ra 500, tức là ngẫu nhiên theo thời điểm. Hệ quả: người dùng đôi khi thấy "The control plane is unavailable" thay vì "File too large". Hướng sửa nằm ngoài phạm vi phase 4 (backend đọc/bỏ hết body trước khi trả 413, hoặc cấu hình proxy); theo plan tôi không tự thêm middleware. Cần user/leader chọn.

Dữ liệu ghi vào DB (chỉ qua API, tổng hợp):
- Checklist tạo: `62de0b43-3664-4bf3-86be-e78c2ef2c970` (upload `df530f5e-1965-46ed-b2a5-20cfe9a4aade`, file `sample-with-results.xlsx`, sheet Home, 40 dòng, target `https://mongchiton.vn/`, project Project-MCT, state `parsed`). Giữ lại, không có run/phân tích.
- Lần đầu tạo bị 422 `no_check_rows`: dòng kiểm cần ít nhất một ô kết quả không trống, file mẫu đầu của tôi để trống hai cột đó. Đã thêm `sample-with-results.xlsx` (có "Đạt"). Ghi chú cho phase 11/QA: luật này nằm ở `domain/checklist.py:83-90`.
- Upload mồ côi `29f47d08-...` và `6db20165-...` đã xoá bằng `DELETE /uploads/{id}` (204). Các upload 5 MB tạo bởi thử trình duyệt đã bị hộp thoại tự xoá khi thay file (DELETE 204 trong log).

## 2. Spec trên dashboard thật
```
VISION_DASHBOARD_URL=http://127.0.0.1:3000 node node_modules/@playwright/test/cli.js test checklist-upload --reporter=line   (cwd workers/playwright)
23 passed (19.4s)
```
**Số chạy 23, bỏ qua 0, thất bại 0**, đạt ngay lần đầu, không cần sửa selector. Chạy bằng chromium của máy, không cần container tạm.

## 3. Nhìn render thật
Ảnh ở `plan/20261129-0856-checklist-upload/reports/phase-04/screens/`:
- API giả: `desktop|mobile-1-empty`, `-2-dialog-map`, `-3-clash-missing`, `-4-rejected`, `-5-list` (.png).
- Control plane thật (header auth, `/auth/me` giả vì header auth không cho phiên cookie): `real-desktop|mobile-0-list`, `real-*-sample-5mb`, `real-*-sample-over-limit-6mb`, `real-*-not-a-workbook`.

Đã xem: desktop-3, mobile-3, desktop-4, mobile-5, real-desktop-sample-5mb, real-mobile-sample-over-limit-6mb.
- Map cột đúng gợi ý (Trang, Khu vực, Item, Nội dung, Label, desktop, mobile); lỗi trùng cột tô đỏ kèm chữ; URL trống có chữ lỗi.
- 390x844: lưới map cột về 1 cột, nút Create/Cancel xếp dọc. Bảng danh sách cuộn ngang bên trong thẻ bảng (cột Target URL/Created bị che sau mép), không làm tràn trang; `scrollWidth <= innerWidth` đã được spec kiểm ở cả hai viewport, các bước đều đạt.
- 1280x720: hộp thoại cao hơn viewport thì cuộn trong hộp thoại; hàng nút cuối có thể nằm dưới mép cho tới khi cuộn. Chấp nhận được, chưa làm footer dính.
- 6 MB qua proxy khi ra 500 hiển thị "The control plane is unavailable" (xem phát hiện ở trên).

## 4. Kiểm tra chất lượng
Không đổi code trong vòng này (hai spec chụp ảnh tạm `p4-screens.tmp.spec.ts`, `p4-real.tmp.spec.ts` đã xoá khỏi `src/`). Kết quả r1 vẫn hiệu lực: test dashboard 91/91, tsc, eslint dashboard exit 0.

## Chưa xác minh / còn lại
- Phiên đăng nhập bằng cookie thật chưa thử (không có mật khẩu): ảnh `real-*` dùng header auth cộng `/auth/me` giả.
- Lỗi 500 ngẫu nhiên của file quá cỡ qua proxy (ở trên) chưa có hướng xử lý được chọn.
- Trang `/checklists/{id}` chưa có (phase 8).

Tiến trình/container đã mở: không còn (chỉ chạy chromium của Playwright, đã thoát; không container tạm).
