---
phase: 5
title: "Panel và tab Log trong trang phiên"
status: completed
priority: P1
owner: fe-developer
qa: required
dependencies: [3, 4]
---

## Mục tiêu

Người dùng mở phiên vision v4, mở "Technical details", chọn tab Log và thấy log của đúng phiên cạnh timeline. Phiên đang chạy thì tự làm mới. Không còn cần Grafana hay `docker exec` để xem log một phiên.

## Database Impact

Không đụng.

## File liên quan

Tạo:
- `apps/dashboard/app/components/log-panel.tsx` — Panel: thanh lọc (level, service, ô tìm, "Clear filters", đếm "Showing N of M loaded lines"), danh sách dòng, "Fields" mở được, nút Copy (NDJSON các dòng đang hiện), vòng tự làm mới theo `refreshPlan`. Ladder: ghép từ `Section`, `Notice`, `Disclosure`, `CodeBlock`, `StatusBadge`, `Input`, `NativeSelect`, `Skeleton`; vòng làm mới theo `checklists/[id]/page.tsx:313-320` (`setInterval` + kiểm `document.visibilityState`; trang đó **không có** listener `visibilitychange`, `LogPanel` tự thêm listener này và dọn trong cleanup). Không hook chung, không thư viện.

Sửa:
- `apps/dashboard/app/components/vision-session-detail.tsx` (cây bẩn: đọc `git diff`) — bọc dòng timeline (`:110`, trong Disclosure "Technical details" `:104-113`) bằng `Tabs` (Progress mặc định, Log); link "View session log" cạnh "View exploration report" (`~:100`) mở Disclosure và chọn tab Log. Chỉ phiên v4 có tab **và** link. Nếu phase 1 kết luận cần truyền `visionStopMessage` cho `VisionResultSummary`/`completionNote` (`:26-30`), làm ở đây. Tab Progress dùng `forceMount` kèm `data-[state=inactive]:hidden`: **bắt buộc**, vì timeline cấp `progress` và `live` cho cả trang; Radix không tự ẩn khi `forceMount`.
- `workers/playwright/src/vision-dashboard.spec.ts` — case UI với route `/logs` giả (`page.route`). Spec hiện click "Technical details" rồi tìm "Advisory session progress" (`:335`, `:412`, `:627`): tab mặc định phải giữ nguyên để các case cũ không đổi.
- `docs/graphs/vision-dashboard.md` — `hgraph add` file mới.
- `benchmark/vision/codex/manifest.json` — **restamp**: `:31` băm `workers/playwright/src/vision-dashboard.spec.ts` và `tests/test_codex_bridge_benchmark.py:40` (`test_offline_manifest_provenance_and_explicit_live_boundary`) so sha256 từng file; sửa spec làm test này đỏ. Tính băm bằng `read_text` (chuẩn hoá CRLF), không dùng `sha256sum` thô (cho kết quả khác). Tiền lệ: commit `b372abc`. Thêm `tests/test_codex_bridge_benchmark.py` vào danh sách pytest của phase.

Không đụng: `vision-progress-timeline*.ts(x)`, `vision-dashboard.tsx`, `api-client.ts`, backend.

## Luồng dữ liệu của phase này

Chọn tab Log (Radix mount nội dung) → `LogPanel` gọi `getVisionLog` (phase 4) → `/api/v1/vision/explorations/{id}/logs` (qua Next rewrite) → `LogPage` → `mergeLines`/`filterLines` → render. Tự làm mới: `refreshPlan` quyết định có hẹn lần gọi kế tiếp không; mỗi lượt huỷ lượt cũ bằng `AbortController`, không chồng lượt; lỗi làm mới giữ dòng cũ và chỉ báo cảnh báo. Tab Log chưa chọn thì không mount nên 0 request.

## Convention áp dụng

- `AGENTS.md` mục "Code organization rules"; dashboard chưa có luật UI riêng.
- Chuỗi giao diện tiếng Anh inline như toàn màn Vision. Nhãn level có chữ, không chỉ màu. A11y: role tablist/tab/tabpanel và phím mũi tên từ Radix; vùng cuộn focus được (`tabIndex=0`); **không** đặt `aria-live` trên danh sách (tự làm mới sẽ đọc từng dòng), chỉ `role="status"` cho dòng đếm.
- Bố cục: một hàng giờ | level | service | event | message; viền trái theo level; dưới 640 px xếp hai tầng; chữ mono cho event/fields; dark mode theo token hiện có (không màu cứng).

## Graph liên quan

- Đọc trước: `docs/graphs/vision-dashboard.md` (mục "Chạm vào đây thì phải kiểm tra thêm"), `hgraph brief apps/dashboard/app/components/vision-session-detail.tsx`.
- Sau: `hgraph add vision-dashboard <log-panel.tsx>`, `hgraph sync vision-dashboard --apply`, `hgraph check` và đọc exit code trực tiếp.

## Các bước thực hiện

1. Đọc `vision-session-detail.tsx`, Disclosure, `Tabs` trong `components/ui` (`radix-ui` 1.8.1), `checklists/[id]/page.tsx:300-330`, spec playwright liên quan.
2. Viết `LogPanel` với đủ trạng thái: loading (Skeleton), rỗng (3 nghĩa từ `emptyReason`), lỗi (Notice đỏ + Retry; 503 "log store unavailable, the session is not affected"), không quyền (xoá dòng đang có, thông báo 403/404), bị cắt bớt ("showing the latest 1000 lines" + nút "Warnings and errors only" gọi lại với `min_level=warn`), làm mới thất bại (giữ dòng cũ + cảnh báo).
3. Bọc `Tabs` trong `vision-session-detail.tsx`; thêm link "View session log".
4. Thêm case Playwright (tab chọn được; 0 request khi chưa mở; route giả trả dòng; lọc; 503; Progress vẫn mount khi đứng ở Log).
5. `npm test`, `tsc`, `eslint`; graph.
6. (Phiên chính) Rebuild `dashboard`; QA.

## Unit test phải viết

- Logic nằm ở `log-model.test.ts` (phase 4). Phase này thêm test cho bất cứ hàm thuần mới nào tách ra khỏi component (nếu có).
- Spec Playwright mới trong `vision-dashboard.spec.ts`. Lệnh (từ `workers/playwright`): `npx.cmd playwright test --config qa-vision-dashboard.config.cjs` (harness: `next dev` cổng 3108, upstream chết `127.0.0.1:9`); dev server do agent mở thì agent tự dừng (theo PID). Các case: tab Log chọn được; 0 request `/logs` khi chưa mở tab (kể cả đã mở Technical details); nhịp bằng `page.clock` (tối đa 5 request kể cả lần mở trong 60 giây) và dừng khi `visibilitychange` ẩn; dọn timer khi rời trang; không chồng lượt khi phản hồi giả trễ 20 giây; lọc; mỗi trạng thái (loading, rỗng x3, 503, 403/404 xoá dòng đang có, truncated + nút "Warnings and errors only" gửi `min_level=warn`, làm mới thất bại giữ dòng cũ); Copy NDJSON (giả `navigator.clipboard`); phiên không phải v4 không có tab và không có link; link "View session log" mở Disclosure và chọn tab; timeline đổi nội dung khi đứng ở tab Log (không chỉ "còn mount"); các case cũ không đổi.
- Lệnh: `npm test`, `npx tsc --noEmit`, `npx eslint .` trong `apps/dashboard`.

## Tiêu chí xong (checklist)

- [ ] Tab Log chỉ xuất hiện ở phiên v4; chưa chọn tab thì 0 request tới `/logs` (đo ở QA).
- [ ] Phiên đang chạy mở tab Log: 1 request khi mở rồi cách nhau ít nhất 15 giây (đếm 60 giây bằng `page.clock`: tối đa 5 request kể cả lần mở); một lần tải cuối khoảng 8 giây sau khi phiên kết thúc rồi dừng; tab hoặc document ẩn thì không gọi.
- [ ] Timeline vẫn cập nhật khi đứng ở tab Log; phiên xong vẫn hiện "đã xong" (Progress còn mount).
- [ ] Đủ trạng thái: loading, rỗng (3 nghĩa), lỗi 503, không quyền, bị cắt bớt, làm mới thất bại.
- [ ] Lọc level, service, tìm kiếm; sao chép NDJSON các dòng đang hiện.
- [ ] Các case Playwright cũ vẫn xanh (tab mặc định giữ nguyên).
- [ ] `npm test`, `tsc`, `eslint`, `hgraph check` sạch; manifest benchmark đã restamp và `tests/test_codex_bridge_benchmark.py` xanh.

QA (bắt buộc), phiên chính dựng `dashboard` và harness:
- Ảnh ở 3 độ rộng (400, 768, 1280), sáng và tối, cho: có dòng, rỗng (cả 3 nghĩa), lỗi 503, không quyền, bị cắt bớt, dòng có "Fields" mở.
- 5 loại phiên: đang chạy, xong, hỏng, quá hạn 30 ngày (mock), phiên không phải v4 (không có tab).
- Đếm request tới `/logs` trong 60 giây với tab đóng (kỳ vọng 0) và tab mở trên phiên đang chạy (kỳ vọng tối đa 5 kể cả lần mở: t=0, 15, 30, 45, 60); dùng `read_network_requests` hoặc đếm log của control-plane, lọc đúng đường dẫn `/logs` (các route khác đã tạo khoảng 55 request/phút từ trước).
- Tắt `clickhouse` thật (phiên chính làm) rồi mở tab: thấy thông báo 503 đúng, trang phiên vẫn dùng được.
- Bàn phím: Tab tới danh sách tab, mũi tên đổi tab, vùng cuộn focus được.
- Đo contrast ở sáng và tối cho nhãn level bằng computed style (ngưỡng 4,5:1); ghi số đo. Ảnh: bắt buộc đủ trạng thái ở 400 px (chỗ dễ vỡ), 768 và 1280 chỉ cho trạng thái có dòng và lỗi; sáng và tối cho mỗi cỡ.

## Rủi ro & tín hiệu nhận biết hỏng

- Unmount tab Progress làm phiên xong vẫn hiện "đang chạy": test Playwright "Progress vẫn mount khi đứng ở Log".
- Tự làm mới chồng lượt hoặc không dừng khi rời trang: tín hiệu là số request vượt 4/phút; dọn timer và `AbortController` trong cleanup.
- Cây bẩn: `vision-session-detail.tsx` có thay đổi chưa commit của plan trước; đọc `git diff` trước khi sửa.
- Sửa spec làm băm trong `benchmark/vision/codex/manifest.json` lệch: restamp (xem File liên quan).
- Radix: `radix-ui` 1.8.1 (không phải `@radix-ui/react-tabs` 1.2.1 như ghi chú khảo sát cũ); đối chiếu hành vi `forceMount` trên phiên bản đang cài.
- Tab Log trống vài giây đầu phiên (độ trễ ống ghi): thông báo "logs arrive a few seconds after events", không coi là lỗi.
- Chữ có thể làm tràn bố cục ở 400 px: kiểm ảnh.
