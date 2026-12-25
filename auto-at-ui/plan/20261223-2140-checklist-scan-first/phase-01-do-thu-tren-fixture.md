---
phase: 1
title: "Đo thử trên fixture"
status: completed
priority: P1
owner: be-developer
qa: skip
dependencies: []
---

## Mục tiêu

Trả lời bằng số đo, trước khi viết code sản phẩm: một run hai test (desktop, mobile) quét phần tử, đếm locator, chụp ảnh cắt và ghi request có vừa trần 65 giây của worker không, và các giả định kỹ thuật trong `reports/survey/be-developer.md` (mục 1.2, 1.4, 4.1, 6.2) có đúng không. Dựng luôn trang fixture mà các phase sau dùng để test.

Phase này không sửa code sản phẩm ngoài trang fixture. Script đo nằm trong scratchpad, không vào repo.

## Database Impact

Không đụng.

## File liên quan

- Sửa: `benchmarks/targets/task-ui/server.mjs` (thêm trang quét và các endpoint của nó).
- Sửa: `tests/test_checklist_fixture.py` (thêm test cho các trang mới; không đổi test cũ).
- Không sửa `checklist-oracle.json` (thuộc phase 06).
- Tạo: `plan/20261223-2140-checklist-scan-first/reports/phase-01/spike.md` (bảng số đo và kết luận).

## Luồng dữ liệu của phase này

Script đo (ngoài repo) → Playwright của `workers/playwright` → trang fixture local. Một lần chạy qua stack local (nếu có API tạo run từ source sẵn có) để xem tên artifact thật và thời gian đưa ảnh lên RustFS.

## Convention áp dụng

`AGENTS.md`: Python qua `uv`; test đi cùng thay đổi (ở đây là test của fixture nếu `tests/test_checklist_fixture.py` có kiểm danh sách trang). Luật chung trong `plan.md`.

## Graph liên quan

Đọc `checklist-upload` (`hgraph brief benchmarks/targets/task-ui/server.mjs`). Không thêm file sản phẩm nên không cần `hgraph add`; `hgraph check --changed` vẫn phải thoát 0.

## Các bước thực hiện

1. Đọc `reports/survey/be-developer.md` mục 1 đến 6 và trang `/checklist` hiện có trong `server.mjs` (dòng 296 đến 330, 412 đến 418).
2. Thêm các trang sau vào fixture. Mỗi ca có một mã (`S1`, `S2`...) ghi trong `spike.md` kèm đường dẫn và phần tử tương ứng; phase 04 đến 06 và 10 trích mã đó.
   - **`/scan` (trang chính):**
     - hai link cùng tên ở `nav` và `footer`; hai nút cùng tên trong cùng `main` (không tách được); hai nút không có tên (chỉ icon);
     - một phần tử chỉ hiện ở desktop, một chỉ hiện ở mobile; một phần tử nằm dưới màn hình đầu (phải cuộn mới thấy);
     - ảnh: một ảnh tải được, một ảnh hỏng (404), một ảnh `loading=lazy` nằm dưới màn hình đầu, một nhóm ba ảnh cho dòng nhiều phần tử;
     - request: một XHR 200 trả JSON lồng ba cấp có mảng; một XHR trả 500; một XHR trả thân không phải JSON hợp lệ dù kiểu nội dung là JSON; một JSON lớn hơn 200 000 byte; một JSON có khoá dạng mã định danh (toàn số, UUID, hex dài) và khoá có ký tự lạ;
     - giá trị đánh dấu `SENTINEL-…`: nằm trong một trường JSON **không hiện trên trang**, trong thân không phải JSON ở trên, trong query của một request, trong một cookie, và trong query của một `href`. Chữ hiển thị trên trang không bao giờ chứa giá trị này;
     - `api_text_match`: một đoạn chữ bằng đúng một trường (chữ thường, không phải giá trị đánh dấu) của JSON (ca đạt), một đoạn không bằng (ca không đạt), một trường nằm trong mảng, một giá trị dài hơn 300 ký tự;
     - link: một link cùng site tới trang trả 200, một tới đường dẫn trả 404, một ra site khác, một `href` rỗng, một `#`, một `javascript:`.
   - **`/scan-clean`:** như `/scan` nhưng không có request lỗi và không có ảnh hỏng (ca đạt của `request_ok`).
   - **`/scan-heavy`:** khoảng 200 phần tử tương tác và hơn 40 request.
   - **`/scan-changed?mode=dup|gone|hidden`:** như `/scan` nhưng một phần tử có mã cố định bị nhân đôi tên, bị bỏ, hoặc bị ẩn (tiêu chí 10).
   - **`/scan-slow`:** trả lời chậm hơn trần của một test (ca quét quá giờ).
3. Viết spec thử trong scratchpad, đúng hình dạng sẽ dùng: hai test `scan@desktop` và `scan@mobile` với `test.use` như `spec_header` (`checklist_renderer.py:440-448`); `page.on('response')` đăng ký trước `goto`; `page.evaluate` liệt kê ứng viên; `getByRole(...).count()` cho từng cặp (loại, tên) và các biến thể theo vùng; `page.screenshot({clip, fullPage: true, type: 'jpeg', quality: 60})` ghi vào `testInfo.outputPath`, `testInfo.attach`; ghi chú `AUTOAT_SCAN`.
4. Cho spec thử qua cả hai bộ kiểm nguồn (`validate_playwright_test_source` ở `packages/contracts/.../execution.py`, `assertAllowedGeneratedSource` ở `workers/playwright/src/contract.ts`). Ghi lại từ nào phải viết lách (`'f' + 'etch'`) và tên biến nào phải tránh.
5. Đo trên `/scan` và `/scan-heavy`, mỗi trang ba lần, ghi trung vị, kèm công thức ngân sách cho phase 04 (worker chạy hai test lần lượt trong trần 65 giây của cả run, gồm khởi động trình duyệt và khoảng 7 giây cố định mỗi test trên trang thật):
   - tổng thời gian hai test; thời gian riêng của liệt kê, đếm (ms mỗi lần `count()`), chụp (ms mỗi ảnh), đọc tên trường từ `res.json()`;
   - `page.screenshot` với `clip` + `fullPage` có làm trang cuộn hoặc bắn request mới không;
   - cỡ ghi chú với 200 phần tử; ghi chú 150 KB có đi nguyên vẹn vào kết quả không;
   - file đính kèm bằng `path` có nằm trong `outputDir` và có `path` trong JSON report không (`execute.ts:285`);
   - `page.goto(href)` trả `Response` có `status()` dùng được cho `link_ok` không, với 200, 404 và site ngoài danh sách.
6. Nếu stack local nhận run từ source qua API sẵn có: chạy một run thật với 120 ảnh mỗi khung, ghi tên `kind` thật của artifact và bản ghi `tests[].attachments` `{name, kind}` trong báo cáo (worker đặt `kind` bằng `slug(tiêu đề)-slug(tên đính kèm)`, đổi ký tự ngoài `[a-z0-9@]` thành `-` và cắt 60 ký tự, `execute.ts:251-253, 285-291`, nên `_` trong mã phần tử sẽ thành `-`: phase 04 ghép ảnh với phần tử qua bản ghi `attachments`, không tự dựng chuỗi), thời gian đưa lên, và có ảnh nào mất không. Nếu không có đường nào mà không sửa code sản phẩm: ghi rõ "chưa đo được, chuyển sang phase 04" và nêu phép đo còn thiếu.
7. Viết `reports/phase-01/spike.md`: bảng số đo, các giả định đúng hay sai, đề xuất trần (số phần tử, số ảnh, ngân sách thời gian trong spec), và mọi điều khiến phase 03 đến 06 phải đổi.
8. **Điểm dừng:** nếu `/scan-heavy` với 120 ảnh mỗi khung mất hơn 45 giây cho cả hai test, trả `STATUS: ESCALATE` kèm các phương án (giảm trần ảnh, chỉ chụp phần tử Claude chọn ở một run thứ hai, bỏ ảnh mobile) để phiên chính hỏi user. Không tự chọn.

## Unit test phải viết

Trong `tests/test_checklist_fixture.py`, test mới khẳng định từng trang phục vụ đúng các ca ở bước 2 (đếm link ở `nav` và `footer`, nút trùng, nút không tên, ảnh 404, request 500, thân không phải JSON, sáu loại `href`, ba chế độ của `/scan-changed`), và chữ hiển thị của `/scan` không chứa giá trị đánh dấu. Các phase sau đỏ vì fixture sai sẽ lộ ở đây trước.

## Tiêu chí xong (checklist)

- [ ] `/scan`, `/scan-clean`, `/scan-heavy`, `/scan-changed` (ba chế độ), `/scan-slow` phục vụ được, đủ các ca ở bước 2, mỗi ca có mã trong `spike.md`.
- [ ] `tests/test_checklist_fixture.py` qua, gồm test mới.
- [ ] `spike.md` có số đo cho mọi dòng ở bước 5, mỗi số kèm cách đo.
- [ ] Spec thử qua cả hai bộ kiểm nguồn; danh sách từ phải tránh được ghi lại.
- [ ] Kết luận rõ: vừa trần hay phải đổi thiết kế; trần đề xuất.
- [ ] Không file sản phẩm nào ngoài fixture bị sửa; `hgraph check --changed` thoát 0.
- [ ] Không tiến trình nào còn chạy sau khi trả lời.

## Rủi ro & tín hiệu nhận biết hỏng

- Đo trên máy đang bận cho số xấu giả: ghi tải của máy lúc đo, đo lại khi một lần lệch hơn 50 % so với hai lần kia.
- Fixture nhẹ hơn trang thật nhiều: số đo chỉ chứng minh cơ chế, ghi rõ chi phí cố định khoảng 7 giây mỗi test trên mongchiton (`checklist_renderer.py:35-38`) vào phép tính trần.
- Trang fixture mới làm vỡ test fixture cũ: chạy `tests/test_checklist_fixture.py` trước khi báo xong.
