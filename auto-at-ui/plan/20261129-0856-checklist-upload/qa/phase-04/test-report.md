STATUS: PASS

# Phase 4 — test report (QA r1)

Môi trường: Windows 11, node v24.12, chromium của Playwright trên máy, dashboard `http://127.0.0.1:3000` (image đã rebuild với bản chặn 5 MiB), control plane thật phase 1–3. Không docker compose, không container tạm.

## Output thật
Spec dev, hai lượt (chập chờn: không thấy):
```
24 passed (14.9s)
24 passed (13.8s)
```
Spec QA mới `checklist-upload-qa.spec.ts`. Lượt đầu 24 passed / 2 failed: do test QA sai (khẳng định tên file ở preview, mà mock luôn trả `checklist.xlsx`), không phải lỗi sản phẩm; đã sửa test, rồi hai lượt:
```
26 passed (21.9s)
26 passed (20.7s)
```
Test dashboard (`node --experimental-strip-types --test`): `tests 92 / pass 92 / fail 0 / skipped 0`. tsc dashboard exit 0; tsc worker exit 0; eslint dashboard exit 0; eslint spec QA exit 0.
`vision-dashboard.spec.ts` trên :3000: `88 passed (2.3m)`. `dashboard-auth.spec.ts`: 2 skipped (cần tài khoản thật).

## Thử tay qua :3000 (script `scratchpad/p4qa/manual.mjs`, 1280x720 và 390x844, header auth local chèn bằng route, `/auth/me` giả)
- File 6 MB (`sample-over-limit-6mb.xlsx`): alert "File too large / The file is larger than the upload limit."; `newApiRequests: []` và `newResponses: []` ở cả hai viewport (0 request).
- `not-a-workbook.xlsx`: `POST /api/v1/checklists/uploads -> 422`, alert "File or column map rejected / The file is neither an .xlsx workbook nor a UTF-8 .csv." (reject_reason `not_zip_or_csv`).
- `sample-with-results.xlsx` (đã tải từ r2): `-> 409`, alert "Request conflicts with the current state / This file was already uploaded to the project."; không có form map.
- File mới `qa-copy-desktop.xlsx` / `qa-copy-mobile.xlsx` (nội dung của sample-with-results, zip đóng lại, sha khác): `-> 201`, map gợi ý "Column 2: Trang, 3: Khu vực, 4: Item, 5: Nội dung, 6: Label, 7: Kết quả desktop, 8: Kết quả mobile", `POST /api/v1/checklists -> 201`, chuyển tới `/checklists/{id}`.
- Ảnh: `qa/phase-04/screens/{desktop,mobile}-{0-list,1-too-large,2-bad-format,2b-duplicate,3-map,4-after-create}.png`. Đã xem `mobile-3-map` và `desktop-1-too-large`: đúng, không tràn.

Dữ liệu đã tạo (qua UI/API, tổng hợp):
| Việc | Checklist | Upload |
| --- | --- | --- |
| desktop | `57603401-eae5-4fb4-b0f5-d360fd567cc9` (40 dòng, `parsed`, target mongchiton.vn, created_by `qa-p4`) | `da75929e-c52b-4ce6-99de-bbd187a1d942` |
| mobile | `ae8cd8ae-fe38-4e84-b2ea-1b109cb5bc4e` | `2fde98ec-5914-4930-a61e-5ce62c2493bf` |
Một upload mồ côi `a4a5d835-...` (bị bỏ lại khi script lỗi giữa chừng) đã `DELETE` 204. Hai checklist trên giữ lại; cùng checklist `62de0b43-...` của dev r2.

## Quan sát (không phải FAIL)
- Trang `/checklists/{id}` chưa có (phase 8): lần chuyển trang sau khi tạo và prefetch link trong danh sách ra 404 của Next. Đúng phạm vi phase 4.
- Hộp thoại không tự xoá upload khi tạo xong chỉ vì đóng tab/ngữ cảnh; kịch bản bị bỏ giữa chừng để lại upload mồ côi (đã thấy khi script QA dừng). Phase 1 có `DELETE /uploads/{id}`; chưa có job dọn: ghi cho phase sau.
- Ngưỡng 5 MiB là hằng ở client (junior đã ghi), server vẫn quyết định.
- Lỗi 500 ngẫu nhiên khi file quá cỡ qua proxy Next (r2): UI giờ chặn trước nên không gặp; gửi trực tiếp bằng API vẫn có thể gặp. Không kiểm lại ở đây.

## Phủ và chưa test được
- Stress test: không cần — không có vòng lặp tập lớn, query, job hàng loạt hay transaction ở phase này.
- Phiên đăng nhập cookie thật chưa thử (không có mật khẩu); dùng header auth.
- "Chưa có tài khoản thiếu quyền thật": 404 không quyền chỉ kiểm bằng API giả, không có thử thật.
- `dashboard-auth.spec.ts` bỏ qua vì cần tài khoản; không liên quan thay đổi phase 4.
- Nội dung ở 1280x720: hàng nút cuối của hộp thoại map có thể nằm dưới mép (cuộn trong hộp thoại) — chấp nhận theo r2.

## Cổng graph
`hgraph check --changed`: `✖ [uncovered-changed]` (59 file đổi, gồm toàn bộ file phase 1–4 và `checklist-upload-qa.spec.ts`); không có drift/stale ở phần mở. Theo `phase-04` mục "Graph liên quan", graph `checklist-dashboard` lập ở phase 11, nên đây là nợ đã định trước của plan, không phải lỗi phase 4. Nếu leader coi cổng là chặn thì lệnh là `hgraph add checklist-dashboard <file>` sau khi lập graph.
