---
phase: 8
title: "Dashboard: ảnh cắt và bộ chọn phần tử"
status: completed
priority: P1
owner: fe-developer
qa: required
dependencies: [5, 7]
---

## Mục tiêu

Người duyệt nhìn thấy phần tử thay vì đọc mô tả: bảng duyệt có ảnh cắt hai khung, bảng sửa một dòng có bộ chọn phần tử kèm ảnh, và bộ lọc "Needs a look" chỉ còn những dòng thật sự cần người xem. Sửa một dòng là chọn, không phải gõ; phần gõ tay vẫn còn trong mục mở rộng.

## Database Impact

Không đụng.

## File liên quan

Đường dẫn tính từ `apps/dashboard/app/` trừ khi ghi khác.

- Tạo: `checklists/_components/element-picker.tsx`
- Sửa: `checklists/_components/review-table.tsx`, `checklists/_components/plan-tab.tsx`, `checklists/_components/plan-overview.tsx`
- Sửa: `checklists/_components/screenshot-dialog.tsx` (nhận `src`, `alt`, `title` thay vì ô kết quả) và nơi gọi duy nhất `checklists/_components/result-matrix.tsx`
- Sửa: `checklist-scan-model.ts` và `checklist-scan.test.ts` (thêm ứng viên cho bộ chọn; file do phase 07 tạo, phase này mở rộng)
- File dùng chung, phần được sửa trong phase này:
  - `checklists/_components/row-sheet.tsx`: khối `Found` (`:31-57`) và `ElementFields` (`:96-165`, `:194-202`); không đụng `Setting` (`:63-90`, phase 09);
  - `checklist-words.ts`: chữ của ảnh cắt, bộ chọn, các loại cần xem mới;
  - `checklist-review-model.ts`: `attentionItems` và `AttentionKind` (thêm `unbound`, `unsure_bind`), `planGap`/`targetWay`/`withTargetWay` (sửa loại, tên hoặc vùng của target đã gắn thì xoá `element`), `foundSentence`, `partViews`;
  - `workers/playwright/src/fixtures/checklist-api-mock.ts`: ứng viên, ảnh lỗi, phần tử một khung;
  - `workers/playwright/src/checklist-dashboard.spec.ts`: nhóm 249 đến 336, 424 đến 440, 1166 đến 1190, 1570 đến 1700 và test mới.
- Chỉ tạo `checklists/_components/element-crop.tsx` nếu tách `screenshot-dialog.tsx` không gọn; nêu lý do trong báo cáo.

## Luồng dữ liệu của phase này

Bảng: `row.resolve[khung].crop` → URL ảnh → `<img loading="lazy">`; lỗi tải thì hiện tên phần tử (mẫu `onError` của `screenshot-dialog.tsx:19-23`). Giả định cần biết: worker gắn `content_type = application/octet-stream` cho ảnh đính kèm (`execute.ts:448`) và route tải trả đúng loại đó; ảnh chụp kết quả hiện nay đi cùng đường và vẫn hiện trong `<img>`. Phase 10 kiểm lại bằng một ảnh cắt thật.

Bộ chọn: bản đồ (`getPageMap`, phase 07) → ứng viên cho dòng = phần tử Claude đã chọn + phần tử cùng loại cùng vùng + kết quả ô tìm theo tên → người dùng chọn → `target.element = <mã>` và loại, tên, vùng lấy từ phần tử đó → lưu qua đường sửa dòng hiện có. Backend tính lại và trả `resolve` mới; checklist ở lại `resolved` nếu mọi dòng đã gắn (phase 05), nên dashboard không gọi tìm lại.

Gõ tay trong "Describe it yourself": xoá `element` của target đó; sau khi lưu dòng thành tự tả tay và thẻ hướng dẫn hiện nút tìm (phase 07).

## Convention áp dụng

Như phase 07. Bộ chọn là nhóm radio gốc (`<fieldset>`, `<legend>`, `<input type="radio">`) cộng `Input type="search"`; không tự dựng combobox, không thêm thư viện. Ảnh có `alt` theo mẫu `resultWords.screenshotAlt` (`checklist-words.ts:718`). Theo `design/decisions.md` cho cỡ ảnh và bố cục.

## Graph liên quan

Đọc `checklist-dashboard`. `hgraph add checklist-dashboard apps/dashboard/app/checklists/_components/element-picker.tsx` (và `element-crop.tsx` nếu tạo), `hgraph sync checklist-dashboard --apply`, `hgraph check --changed` thoát 0.

## Các bước thực hiện

1. Đọc `design/decisions.md`, `reports/survey/fe-developer.md` mục 2, 3, 6, 8, báo cáo phase 05 (hình dạng thật của route và `resolve`) và phase 07.
2. `screenshot-dialog.tsx`: tách phần chung nhận `src`, `alt`, `title`; `result-matrix.tsx` gọi theo cách mới, màn hình Results không đổi.
3. Bảng duyệt: trong cột "On the page" thêm ảnh hai khung (theo cỡ đã chốt, `object-cover`, `max-w-full`, lazy). Dòng chỉ chạy desktop hiện một ảnh. Phần tử chỉ có ở một khung: ô khung kia là ô trống có chữ. Dòng không có ảnh (hết hạn, không chụp, checklist cũ): chỉ nhãn chữ như hiện nay.
4. Loại cần xem mới: `unbound` (mức phải sửa: dòng check có bản đồ nhưng không gắn và chưa có kết quả tìm) và `unsure_bind` (mức nên xem: đã gắn, độ tin cậy dưới 0,6). Dòng đã gắn chắc không vào bộ lọc. Thẻ số "Needs a look" và sắp xếp "Needs a look first" dùng lại không đổi cách tính.
5. Bảng sửa dòng: khối "Element on the page" với bộ chọn; mỗi lựa chọn có ảnh (khung đang có), loại, tên, vùng, nhãn "Only on desktop/mobile" khi cần. Dòng nhiều phần tử: một bộ chọn cho mỗi phần tử. Mục mở rộng "Describe it yourself" chứa `ElementFields` hiện có. Khối `Found` hiện ảnh thay đoạn chữ khi có ảnh, giữ "Technical details" và thêm vào đó các dữ kiện xem trước khi có (`preview`: kiểu con trỏ, mở tab mới hay không, host và đường dẫn của link), ghi rõ là ghi nhận lúc quét, không phải kết quả kiểm tra.
6. Chế độ chỉ xem: khi dòng bị khoá (`planLock`, `editOffReason`), bộ chọn hiện lựa chọn hiện tại và ảnh, không cho đổi.
7. Bản đồ rỗng hoặc không có ứng viên: `EmptyState` nhỏ trong bộ chọn và mục gõ tay mở sẵn.
8. Bàn phím: mũi tên đổi lựa chọn, Space chọn, Tab ra khỏi nhóm; tiêu điểm nhìn thấy được; không bẫy tiêu điểm trong sheet.
9. API giả và spec: sửa các nhóm ở mục File. Test mới: ảnh trong bảng ở cả hai khung nhìn; ảnh lỗi thành chữ; chọn phần tử khác rồi lưu thì không có lần gọi tìm nào và checklist vẫn `resolved`; gõ tay thì hiện nút tìm; bộ chọn chỉ xem; dòng nhiều phần tử; bộ lọc "Needs a look" hiện đúng tập dòng chưa chắc và chưa gắn và số dòng khớp số trên thẻ; ở 1280 px và 390 px `document.documentElement.scrollWidth <= innerWidth` với 150 dòng có ảnh; mọi ảnh có `alt`.
10. Chạy `npm test`, typecheck, lint; spec qua harness: các nhóm đã sửa, rồi toàn bộ file. Chụp ảnh màn hình ở 1280 và 390 (biến `CHECKLIST_SHOTS=<thư mục>`) vào `plan/20261223-2140-checklist-scan-first/screens/`: bảng duyệt, bảng sửa dòng với bộ chọn, chế độ chỉ xem.

**QA của phase:** ngoài spec, QA mở harness bằng trình duyệt ở 1280 và 390, đi hết luồng xem dòng cần xem → đổi phần tử → lưu, dùng chỉ bàn phím một lượt, và so ảnh chụp với mockup đã duyệt.

## Unit test phải viết

- `checklist-scan.test.ts`: danh sách ứng viên (thứ tự, không trùng, giới hạn số lượng, lọc theo ô tìm không phân biệt hoa thường và dấu).
- Test của `checklist-review-model.ts`: hai loại cần xem mới và mức của chúng; dòng đã gắn chắc không cần xem; sửa loại, tên hoặc vùng của target đã gắn thì `element` bị xoá, chọn từ bộ chọn thì `element` được đặt; `targetPhrase` và `planSentence` của dòng đã gắn đọc như dòng thường; checklist cũ cho kết quả cũ.

## Tiêu chí xong (checklist)

- [ ] Tiêu chí 5 của plan: ảnh và bộ lọc ở 1280 và 390, không cuộn ngang, có ảnh chụp trong `screens/`.
- [ ] Đổi phần tử bằng bộ chọn rồi lưu không gọi tìm lại (test đếm lời gọi).
- [ ] Mọi trạng thái: ảnh lỗi, một khung, bản đồ rỗng, chỉ xem, checklist cũ.
- [ ] Dùng được chỉ bằng bàn phím; mọi ảnh có `alt`.
- [ ] `npm test`, typecheck, lint sạch; toàn bộ `checklist-dashboard.spec.ts` qua trừ các test thuộc phase 09 (liệt kê).
- [ ] `hgraph check --changed` thoát 0.

## Rủi ro & tín hiệu nhận biết hỏng

- 100 đến 300 ảnh trong một bảng: lazy load là bắt buộc; tín hiệu hỏng là spec 150 dòng chậm hẳn hoặc harness hết bộ nhớ.
- Sửa `screenshot-dialog.tsx` làm vỡ Results: chạy nhóm test Results ngay sau bước 2.
- `row-sheet.tsx` bị phase 09 sửa tiếp phần `Setting`: không đổi cấu trúc ngoài hai khối được giao.
- Dòng bị khoá với người duyệt (D16): bộ chọn phải chỉ xem; sai là người duyệt vô tình thành tác giả. Có test giao diện; bộ chọn lưu qua đúng đường sửa dòng hiện có (không gọi route mới), nên luật khoá phía backend vẫn áp dụng; nêu tên test backend hiện có về khoá sửa trong báo cáo.
