---
phase: 9
title: "Dashboard: request, kiểm tra mới, hộp duyệt"
status: completed
priority: P2
owner: fe-developer
qa: required
dependencies: [6, 8]
---

## Mục tiêu

Dòng về mạng chọn request từ bản đồ ngay sau khi lập kế hoạch (hiện phải chờ tìm phần tử xong), và bốn loại kiểm tra mới chọn được, đọc được và sửa được trên màn hình. Không nơi nào hiện giá trị của dữ liệu API. Phase này cũng làm hai chỗ cuối của màn hình, chỉ cần API giả: câu về thời điểm quét trong hộp duyệt và câu "phần tử đã đổi từ lúc quét" ở kết quả chạy.

## Database Impact

Không đụng.

## File liên quan

Đường dẫn tính từ `apps/dashboard/app/` trừ khi ghi khác.

- File dùng chung, phần được sửa trong phase này:
  - `checklists/_components/row-sheet.tsx`: chỉ `Setting` (`:63-90`);
  - `checklist-words.ts`: `checkKinds` (`:31`) và `checkKindSpec` (`:42-83`) cho bốn loại, `multiTargetKinds` (`:100`), chữ của request, câu về thời điểm quét trong hộp duyệt, câu "The element on the page changed since the scan";
  - `checklist-review-model.ts`: nhánh `network` của `foundSentence` (`:572`), câu mô tả kế hoạch cho bốn loại, `approvalSummary` (chỉ thêm thời điểm quét);
  - `checklist-scan-model.ts` và `checklist-scan.test.ts`: nhãn request, danh sách tên trường của một request;
  - `workers/playwright/src/fixtures/checklist-api-mock.ts`: request trong bản đồ, dòng mẫu của bốn loại;
  - `workers/playwright/src/checklist-dashboard.spec.ts`: hai test ở 1087 và 1109 và test mới.
- Sửa: `checklist-types.ts` (chỉ kiểu trường cài đặt: thêm `request` và `request_field`), `checklists/_components/approve-dialog.tsx`.
- Không tạo file mới.

## Luồng dữ liệu của phase này

Bản đồ (`requests`) → `Setting` của `url_pattern`: `NativeSelect` với mỗi lựa chọn là `GET /api/items · 200 · json`, lọc loại `xhr` và fetch → lưu `url_pattern` (đường dẫn). Với `api_text_match`: chọn request rồi `field` lấy từ `fields` của request đó. Không có bản đồ (checklist cũ): danh sách lấy từ `row.resolve.desktop.requests` như hiện nay (`row-sheet.tsx:68-79`); rỗng thì ô gõ.

## Convention áp dụng

Như phase 07. `checkKindSpec` phải khớp `PARAM_RULES` của hợp đồng (phase 03): tên loại, tham số, loại nào cần phần tử (`request_ok` không; ba loại kia có), loại nào chỉ desktop, loại nào nhận nhiều phần tử (`image_loaded`).

## Graph liên quan

Đọc `checklist-dashboard`. Không file mới; `hgraph check --changed` thoát 0.

## Các bước thực hiện

1. Đọc `reports/survey/fe-developer.md` mục 5, báo cáo phase 06 (tham số và mã kết quả thật), `PARAM_RULES` trong file hợp đồng.
2. `checkKindSpec`: bốn loại với nhãn, câu mô tả, trường cài đặt. Câu mô tả theo lời người dùng, ví dụ "No request fails when the page loads", "The image has loaded", "The link opens a page that works", "The text matches the data from the server".
3. `Setting`: hai kiểu trường mới. `request`: danh sách từ bản đồ, `optgroup` theo trạng thái (thành công, lỗi). `request_field`: phụ thuộc request đã chọn; đổi request thì xoá `field`.
4. `network_state`: nguồn danh sách là bản đồ khi có, là `resolve` khi không; bỏ câu "The list appears after the elements were looked for" cho checklist có bản đồ.
5. Dòng trạng thái quét (phase 07) đã có số request; không thêm gì ở đó.
6. Hộp duyệt thêm một câu "N rows were matched against a scan of the page from <thời điểm>" khi checklist có bản đồ. Kết quả chạy: dòng đã gắn có mã `target_unresolved` hiện câu "The element on the page changed since the scan"; dòng tự tả tay giữ câu cũ. Link ra site khác của `link_ok` hiện bằng đường lỗi sẵn có kèm thông báo của spec; không thêm mã mới.
7. API giả và spec: sửa hai test request; test mới: chọn request từ bản đồ ngay sau lập kế hoạch; chọn trường; đổi request xoá trường; bốn loại hiện đúng câu trong bảng và trong sheet; checklist cũ vẫn dùng danh sách sau khi tìm; câu thời điểm quét trong hộp duyệt (có và không có bản đồ); câu "phần tử đã đổi"; API giả mang giá trị đánh dấu trong một khoá thừa của bản đồ và của request (mô phỏng backend lỡ trả thừa), và không chuỗi nào của giá trị đó xuất hiện trong DOM ở bảng duyệt, bảng sửa dòng, hộp duyệt và trang kết quả.
8. Chạy `npm test`, typecheck, lint; spec qua harness: nhóm đã sửa rồi toàn bộ `checklist-dashboard.spec.ts` (lúc này phải qua hết).

## Unit test phải viết

- `checkKindSpec` của bốn loại khớp bảng tham số của hợp đồng (test so với một bản sao hằng số như các loại hiện có đang làm).
- Nhãn request; lọc loại; danh sách trường của request; đổi request xoá `field`.
- `planGap` cho `api_text_match` thiếu `url_pattern` hoặc `field`.
- Câu mô tả kế hoạch cho bốn loại, một và nhiều phần tử.
- `approvalSummary` có và không có bản đồ.

## Tiêu chí xong (checklist)

- [ ] Dòng `network_state` trên checklist có bản đồ chọn được request khi chưa có lần tìm nào.
- [ ] Bốn loại mới: chọn, đọc, sửa, lưu được; thiếu tham số thì nút lưu bị chặn với lý do.
- [ ] Tiêu chí 6 điểm (5): không giá trị API nào trong DOM (test).
- [ ] Hộp duyệt có câu thời điểm quét; kết quả chạy có câu "phần tử đã đổi" cho dòng đã gắn.
- [ ] Toàn bộ `checklist-dashboard.spec.ts` và `checklist-upload.spec.ts` qua; `npm test`, typecheck, lint sạch.
- [ ] `hgraph check --changed` thoát 0.

## Rủi ro & tín hiệu nhận biết hỏng

- `checkKindSpec` lệch hợp đồng: lưu bị backend từ chối 422. Test so tham số bắt được.
- Nhiều request (trên 40): bản đồ đã giới hạn 40; `NativeSelect` đủ dùng.
- Đường dẫn request dài làm vỡ sheet ở 390 px: cắt giữa bằng CSS, có `title` đầy đủ.
