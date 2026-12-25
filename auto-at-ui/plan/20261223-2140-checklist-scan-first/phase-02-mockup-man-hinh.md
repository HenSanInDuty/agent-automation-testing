---
phase: 2
title: "Mockup màn hình"
status: completed
priority: P1
owner: fe-developer
qa: skip
dependencies: []
---

## Chạy không người trực (user cho phép 2026-12-25)

User đã nói "chạy afk cho xong plan luôn đi, không cần hỏi tôi". Mục này thắng các bước bên dưới khi hai bên mâu thuẫn.

- Không chờ user duyệt mockup. `fe-developer` tự trả lời từng câu hỏi ở bước 5 trong `design/decisions.md`, mỗi câu kèm một dòng lý do và nhãn "AFK tự chốt 2026-12-25, user chưa xem".
- Mặc định khi không có lý do mạnh để đổi: giữ thanh sáu bước hiện nay; giữ mọi chữ giao diện bằng tiếng Anh như dashboard; chọn phương án ít thay đổi bố cục nhất.
- Không đưa mockup lên artifact trong lượt này. File `design/mockup.html` và hai ảnh chụp để lại cho user xem khi quay lại.
- Tiêu chí xong: thay "user đã duyệt" bằng "`decisions.md` có câu trả lời và lý do cho mọi câu hỏi, có nhãn AFK".

## Mục tiêu

Cho user nhìn màn hình mới trước khi viết code giao diện, vì user đã nói "vẫn khó xài" sau nhiều vòng sửa chữ. Cái mới ở đây là hình ảnh và bố cục (ảnh cắt trong bảng, bộ chọn phần tử), nên duyệt bằng mắt rẻ hơn viết rồi sửa. Kết quả là một trang mockup và một file quyết định mà phase 07 đến 09 làm theo.

Không viết code sản phẩm trong phase này.

## Database Impact

Không đụng.

## File liên quan

- Tạo: `plan/20261223-2140-checklist-scan-first/design/mockup.html` (một trang, bốn khung).
- Tạo: `plan/20261223-2140-checklist-scan-first/design/decisions.md` (điều user chốt).
- Không sửa file nào trong `apps/` hay `workers/`.

## Luồng dữ liệu của phase này

Không có. Mockup dùng dữ liệu giả lấy từ `fixtures/checklist-api-mock.ts` và ví dụ thật đã biết của checklist `437f7a10` (footer có FANPAGE, GROUP, YOUTUBE; không có TikTok).

## Convention áp dụng

Chữ trên màn hình là tiếng Anh như dashboard hiện nay. Dùng đúng component và lớp sẵn có để mockup giống thật: `DataTable stacked` (`components/data-table.tsx`), `StatusBadge`, `Notice` (`components/agent-ui.tsx:51`), `Sheet`, `Disclosure`, `NativeSelect`. Không vẽ component không có trong repo trừ bộ chọn phần tử.

## Graph liên quan

Đọc `checklist-dashboard`. Không cập nhật graph.

## Các bước thực hiện

1. Đọc `reports/survey/fe-developer.md` mục 1 đến 3 và 6, và hai ảnh hiện trạng đã có trong `plan/20261222-2110-checklist-replan/screens/`.
2. Dựng `design/mockup.html`, HTML và CSS tĩnh, mở được bằng file, có cả giao diện sáng và tối, bốn khung:
   - **Khung 1, bảng duyệt ở 1280 px:** sáu cột hiện có, cột "On the page" có hai ảnh cắt (desktop, mobile) cao 64 px và nhãn. Ít nhất năm dòng: đã gắn chắc, đã gắn nhưng Claude chưa chắc, không có trên trang, chỉ có ở một khung, dòng tự tả tay chưa tìm.
   - **Khung 2, cùng bảng ở 390 px:** kiểu xếp khối, không cuộn ngang.
   - **Khung 3, bảng sửa một dòng:** khối "Element on the page" là nhóm radio có ảnh (ba ứng viên và ô tìm), mục mở rộng "Describe it yourself" chứa các ô gõ tay hiện nay; một biến thể cho dòng nhiều phần tử; một biến thể chỉ xem cho người duyệt bị khoá.
   - **Khung 4, hộp lập kế hoạch một ô và dòng trạng thái quét** ở sáu trạng thái: đang quét, quét xong (số phần tử, số request, thời điểm), quét hỏng, site không được phép, bản đồ rỗng, checklist cũ. Kèm thẻ hướng dẫn mới "Check the N uncertain rows, then approve" và nút "Find the other N elements".
3. Trong khung 4 vẽ hai phương án thanh hành trình cạnh nhau: giữ sáu bước, và gộp Review với Approve thành năm bước. Ghi một câu ưu nhược cho mỗi phương án.
4. Tự xem mockup bằng trình duyệt ở 1280 và 390 (file tĩnh, không cần stack), chụp hai ảnh vào `design/`.
5. Viết `design/decisions.md` với các câu hỏi user cần chốt: cỡ ảnh, vị trí nhãn, bộ chọn, sáu hay năm bước, chữ của ô quét và của thẻ hướng dẫn.
6. Trả về. Phiên chính đưa mockup lên artifact riêng tư, đưa link cho user và hỏi duyệt. User chốt xong thì phiên chính ghi câu trả lời vào `design/decisions.md`.

## Unit test phải viết

Không có.

## Tiêu chí xong (checklist)

- [ ] `design/mockup.html` có đủ bốn khung và sáu trạng thái quét, đọc được ở giao diện sáng và tối.
- [ ] Hai ảnh chụp ở 1280 và 390; ở 390 không có cuộn ngang.
- [ ] `design/decisions.md` có câu trả lời của user cho từng câu hỏi ở bước 5.
- [ ] User đã duyệt mockup (ghi ngày duyệt trong `decisions.md`).

## Rủi ro & tín hiệu nhận biết hỏng

- Mockup đẹp hơn thứ làm được bằng component sẵn có: mọi thứ trong mockup phải chỉ ra được component thật sẽ dùng; cái nào không có thì ghi là phải viết mới.
- User đổi phạm vi khi nhìn mockup (ví dụ muốn chạy một khung): ghi vào `decisions.md` và báo phiên chính, không tự thêm vào phase sau.
