---
phase: 7
title: "Dashboard: quét trong hộp lập kế hoạch"
status: completed
priority: P1
owner: fe-developer
qa: required
dependencies: [2, 3]
---

## Mục tiêu

Người dùng thấy một ô "Scan the page first" thay cho hai ô, thấy trạng thái quét, và không còn ô tự tìm sau khi lập kế hoạch. Checklist mà mọi dòng đã gắn hiện thẻ "xem dòng chưa chắc rồi duyệt"; checklist còn dòng tự tả tay hoặc checklist cũ vẫn có nút tìm phần tử. Phase này cũng đặt nền dữ liệu phía dashboard (kiểu, API, model thuần, API giả) cho phase 08 và 09.

Làm trên API giả; không cần backend thật.

## Database Impact

Không đụng.

## File liên quan

Đường dẫn tính từ `apps/dashboard/app/` trừ khi ghi khác.

- Tạo: `checklist-scan-model.ts`, `checklist-scan.test.ts`
- Sửa: `checklist-types.ts` (chỉ kiểu `ScanStatus`, `PageMap`, `ScanElement`, `ScanRequest`, `TargetRef.element`, các khoá mới của `ResolveEntry`; kiểu trường cài đặt thuộc phase 09), `checklist-api.ts`, `checklist-model.ts`, `checklist-storage.ts`
- Sửa test vì bỏ ô tự tìm (`GuideInput.findAfterPlan` ở `checklist-review-model.ts:947, 1010`): mọi file `checklist-*.test.ts` có tham chiếu `findAfterPlan`, `findWords.box` hoặc `boxHint`; lúc soi plan là `checklist-multitarget.test.ts`, `checklist-results.test.ts`, `checklist-review-rules.test.ts`, `checklist-second-person.test.ts`, `checklist-model.test.ts`, `checklist-storage.test.ts`
- Không đụng trong phase này: `checkKinds` và `checkKindSpec` trong `checklist-words.ts` (phase 09)
- Sửa: `checklists/_components/plan-dialog.tsx`, `checklists/_components/upload-dialog.tsx`, `checklists/[id]/page.tsx`
- Sửa nếu mockup chốt gộp bước: `checklists/_components/journey.tsx`
- File dùng chung, phần được sửa trong phase này:
  - `checklist-words.ts`: chữ của hộp lập kế hoạch và hộp tải file, `pageReadWords` (dòng trạng thái quét), chữ thẻ hướng dẫn, `stateWords` nếu gộp bước;
  - `checklist-review-model.ts`: `guideFor`, `pageReadLine`, `journey`, và việc xoá tham chiếu tới ô tự tìm;
  - `workers/playwright/src/fixtures/checklist-api-mock.ts`: trạng thái `scan`, route `page-map`, ảnh PNG giả dưới 5 KB, `resolve` điền sẵn cho dòng đã gắn, một biến thể 150 dòng, một biến thể checklist cũ không có bản đồ;
  - `workers/playwright/src/checklist-dashboard.spec.ts`: các nhóm test ở dòng 81, 104 đến 190, 574 đến 660, 651, 674 đến 706, 845 đến 950 (số dòng lúc khảo sát);
  - `workers/playwright/src/checklist-upload.spec.ts`: chỗ kỳ vọng "Looking on the page" (dòng 329) và mọi test dùng `tickPrefix = "auto-at.checklists.find-after-plan."` (dòng 40).
- Không sửa: `row-sheet.tsx`, `review-table.tsx` (phase 08).

## Luồng dữ liệu của phase này

`requestAnalysis(..., readPage)` giữ nguyên chữ ký và cờ `read_page`. Trạng thái phân tích trả thêm `scan` → `pageReadLine` chọn câu → `<p data-testid="page-read-line">` sẵn có (`page.tsx:523`). `getPageMap(id)` gọi route mới và được nạp một lần khi checklist có bản đồ. `row.resolve` do backend điền sẵn nên `resolveTag`, `attentionItems`, `approvalSummary`, `cardFoundCounts` chạy tiếp không sửa.

Hình dạng (khớp phase 05): `ScanStatus`, `PageMap { scanned_at, truncated, viewports, elements: ScanElement[], requests: ScanRequest[] }`, `TargetRef.element?: string | null`, `ResolveEntry.source?`, `.element?`, `.crop?`, `.facts?`. Ảnh cắt: URL dựng từ `{run_id, artifact_id}` bằng hàm như `artifactDownloadUrl` (`api-client.ts:32`).

## Convention áp dụng

Repo không có luật riêng cho dashboard; theo pattern của file cùng loại. Mọi chữ người dùng thấy nằm trong `checklist-words.ts` và spec giao diện so từng chuỗi. Theo `design/decisions.md` của phase 02 cho chữ và bố cục. Không thêm thư viện.

## Graph liên quan

Đọc `checklist-dashboard`. Sau khi tạo file: `hgraph add checklist-dashboard apps/dashboard/app/checklist-scan-model.ts apps/dashboard/app/checklist-scan.test.ts`, `hgraph sync checklist-dashboard --apply`, `hgraph check --changed` thoát 0.

## Các bước thực hiện

1. Đọc `design/decisions.md`, `reports/survey/fe-developer.md` mục 2 đến 4 và 7, mục Luồng dữ liệu của `phase-05-lap-ke-hoach-theo-ban-do.md` (hình dạng route).
2. Kiểu và API: thêm kiểu ở trên vào `checklist-types.ts`; `checklist-api.ts` thêm `getPageMap` và hàm dựng URL ảnh cắt.
3. `checklist-scan-model.ts` (hàm thuần): chọn câu trạng thái quét từ `scan`; phân loại dòng (đã gắn, chưa chắc, chưa gắn, tự tả tay) từ `row.plan` và `row.resolve`; đếm số dòng cho thẻ hướng dẫn; nhãn request; có bản đồ hay không (checklist cũ).
4. Hộp lập kế hoạch và hộp tải file: một ô "Scan the page first" mặc định bật, một dòng giải thích; bỏ ô tìm và ô "find after". Gửi `read_page` như hiện nay.
5. Bỏ D3 phía dashboard: phần nhớ ô tự tìm trong `checklist-storage.ts`, `rememberFindAfterPlan`, `findAfterPlan` và các chỗ dùng trong `page.tsx` (khoảng 17 dòng), chữ `findWords.box` và `boxHint` trong `checklist-model.ts`. Giữ `findElements` và việc hỏi kết quả tìm cho đường cũ.
6. Thẻ hướng dẫn (`guideFor`):
   - `resolved` và có bản đồ: "Check the N uncertain rows, then approve" (N = dòng chưa chắc; N = 0 thì câu chỉ còn duyệt);
   - `analyzed` và có bản đồ: nút "Find the other N elements" với N = số dòng check chưa có kết quả tìm;
   - không có bản đồ: thẻ và nút hiện nay, không đổi một chữ.
7. Dòng trạng thái quét: đang quét, quét xong (số phần tử, số request, thời điểm), quét một phần, quét hỏng (lý do `timeout`, `load_failed`, `too_large`), site không được phép, đã tắt, bản đồ rỗng. Checklist cũ: không hiện dòng nào mới.
8. Hành trình: làm theo điều mockup đã chốt (giữ sáu bước, hoặc gộp).
9. API giả và spec: cập nhật các nhóm test liệt kê ở mục File; xoá các test của ô tự tìm (nhóm 574 đến 660 và hai test ở 928, 939), thay bằng test "không có lần tìm nào tự bắt đầu". Thêm test: một ô; từng trạng thái quét; checklist cũ hiện y như trước.
10. Chạy: `npm test`, `npm run typecheck`, `npm run lint` trong `apps/dashboard`; spec giao diện qua harness cổng 3108 (API giả), chỉ các nhóm đã sửa cộng một lượt toàn bộ `checklist-dashboard.spec.ts` ở cuối; `npx tsc --noEmit` trong `workers/playwright`.

## Unit test phải viết

`checklist-scan.test.ts`: câu trạng thái cho mọi giá trị `scan.state` và mọi lý do; phân loại dòng (đã gắn chắc, đã gắn chưa chắc dưới 0,6, chưa gắn, tự tả tay, dòng không phải check); đếm N cho hai thẻ; checklist không có `scan` là checklist cũ.

Sửa các test hiện có tham chiếu `guideFor`, `pageReadLine`, `findWords` (các file `checklist-*.test.ts`): kỳ vọng mới cho checklist có bản đồ, kỳ vọng cũ giữ nguyên cho checklist không có bản đồ. `checklist-storage.test.ts`: bỏ ca của ô tự tìm.

## Tiêu chí xong (checklist)

- [ ] Hộp lập kế hoạch và hộp tải file chỉ còn một ô; gửi đúng `read_page` true hoặc false.
- [ ] Đủ bảy trạng thái của dòng quét, mỗi trạng thái có test spec.
- [ ] Tiêu chí 8 của plan phía màn hình: checklist không có bản đồ cho cùng thẻ, cùng nút, cùng chữ như trước (test so chuỗi).
- [ ] Không còn code hay chữ nào của ô tự tìm; không lần tìm nào tự bắt đầu khi mở trang hay sau khi lưu (test).
- [ ] `npm test`, typecheck, lint, `tsc` của worker sạch; toàn bộ `checklist-dashboard.spec.ts` chạy xong, các test còn đỏ (nếu có) được liệt kê kèm lý do thuộc phase 08 hoặc 09.
- [ ] `hgraph check --changed` thoát 0.

## Rủi ro & tín hiệu nhận biết hỏng

- Spec 1739 dòng: sửa theo nhóm, chạy nhóm đó ngay; không sửa hàng loạt bằng tìm và thay.
- Số dòng trong phase file là lúc khảo sát; tìm test theo tên, không theo số dòng.
- Hình dạng route lệch với backend: phase 05 có thể chưa xong khi phase này chạy. Nguồn đúng là mục Luồng dữ liệu của phase 05; lệch thì báo phiên chính, không tự đổi một bên.
- Máy ít RAM: không chạy `next dev` của harness cùng lúc với build hay pytest.
