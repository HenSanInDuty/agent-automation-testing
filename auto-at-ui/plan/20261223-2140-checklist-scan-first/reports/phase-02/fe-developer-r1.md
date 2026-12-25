STATUS: DONE

CONTEXT_CHECK
- conventions: docs/code-standards.md (chỉ là mục lục) + AGENTS.md; không có docs/design-guidelines.md. Bám token thật của apps/dashboard/app/globals.css và tên component thật (journey.tsx, review-table.tsx, data-table.tsx)
- graphs: checklist-dashboard (qua survey fe-developer.md); `hgraph brief` cho thư mục design: không graph nào phủ (file plan, không phải source)
- blast radius: 0 file bị phụ thuộc / 0 file phụ thuộc (chỉ file tĩnh trong plan/design)

## Đã làm (chỉ trong design/)
- design/mockup.html: bốn khung, sáng + tối (nút trên đầu, hoặc ?theme=dark). Khung 1 bảng 1280 (6 cột, 6 dòng: gắn chắc, Claude chưa chắc 48%, không có trên trang, chỉ ở mobile, tự tả tay chưa tìm, gắn chắc; 2 ảnh cắt 112x64 + nhãn dưới ảnh). Khung 2 cùng markup trong khung 390 (container query, xếp khối). Khung 3: 3a một phần tử (3 ứng viên radio + ô tìm + "Describe it yourself" mở), 3b nhiều phần tử, 3c chỉ xem bị khoá. Khung 4: hộp một ô, hai thẻ hướng dẫn, sáu trạng thái quét, hai phương án hành trình (6 và 5 bước, mỗi cái một câu ưu/nhược), cỡ và trạng thái ảnh cắt. Mỗi phần tử có chip tên component thật; cái phải viết mới tô cam.
- design/decisions.md: Q1-Q5 + ASK_PM 1-6 của survey, mỗi câu có lý do một dòng và nhãn "AFK tự chốt 2026-12-25, user chưa xem"; bảng phần tử mockup -> component thật (mới: ElementCrop hoặc tổng quát hoá ScreenshotButton, ElementPicker, checklist-scan-model.ts).
- Ảnh: design/mockup-1280.png, design/mockup-390.png (playwright 1.50.1 + chromium có sẵn trong repo, file://; script ở thư mục tạm ngoài repo).

## Số đo (Playwright, file tĩnh)
- 1280: scrollWidth 1280, innerWidth 1280.
- 390: scrollWidth 390, innerWidth 390 (<= đạt). Phần tử vượt phải duy nhất là TH của thead đã ẩn kiểu sr-only (không tạo cuộn).
- Khung 2: vùng chứa ảnh 246 px, hai ảnh 112 + 8 vừa một hàng (sau khi sửa lỗi lưới ban đầu làm ảnh xếp dọc).
- Đã xem bằng mắt: ảnh khung 2 ở 390 (6 khối) và bảng khung 1 ở giao diện tối. Ảnh 1280 toàn trang chỉ xem thu nhỏ (cao 6504 px); các khung 3 và 4 chưa kiểm sát từng pixel, chưa xem tối cho khung 3 và 4.

## Quyết định AFK chính (chi tiết trong decisions.md)
Ảnh bảng 112x64, picker 150x84; nhãn dưới ảnh, badge trên ảnh; bộ chọn radio native; giữ sáu bước; một ô "Scan the page first"; bỏ ô find và sessionStorage; chọn phần tử khác trong bản đồ vẫn ở `resolved`; chỉ-một-khung là `look` khi kind cho phép; ảnh do tác giả xem, người duyệt xem chỉ-đọc.

## Không làm
Không đụng apps/ hay workers/; không code sản phẩm; không artifact; không commit; không test (phase ghi không có).

GRAPH_UPDATE
- graph đã cập nhật: không cần — theo prompt, không cập nhật graph; chỉ thêm file tĩnh trong plan/
- file mới đã đưa vào graph: không có
- hgraph check --changed: không chạy (chỉ file plan, theo prompt)
