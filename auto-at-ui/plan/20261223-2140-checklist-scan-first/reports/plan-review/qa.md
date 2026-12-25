STATUS: FAIL

# Soi plan `checklist-scan-first` từ góc kiểm thử

Chỉ đọc: `plan.md`, `phase-01` đến `phase-10`, vài điểm trong repo (`checklist_page.py:48-51`, `tests/test_checklist_fixture.py` có tồn tại, các route artifact). Không chạy gì. `reports/survey/*` chỉ đọc qua tham chiếu trong các phase, không đọc lại từng dòng.

FAIL nghĩa là có mục BLOCKING phải sửa chữ trong plan trước khi cook. Phần lớn plan rất tốt: mỗi phase có "Unit test phải viết", có tiêu chí xong, có rủi ro. Các lỗi dưới đây là chỗ tiêu chí hoặc test không khép kín.

---

## BLOCKING

### B1. Tiêu chí 11 không có ngưỡng đạt/không đạt
- File: `plan.md`, bảng tiêu chí, dòng 11; `phase-10` bước 8 và tiêu chí xong.
- Vấn đề: "Đo ... so với mốc D21: 54 dòng check, 49 dòng ..., 21 dòng dưới 0,6" không nói phải >=, <= hay chỉ ghi lại. 49 là "ước lượng ngoại tuyến", 21 là mốc cũ của Claude cũ; Claude thật không tất định, chạy một lần trên production, user có thể từ chối. Với câu này QA không ra được PASS hay FAIL.
- Viết lại đề xuất:
  > 11 | Đo một lần trên `437f7a10` (chỉ sau khi user đồng ý ở phase 10). Báo cáo `measure.md` ghi số thực của 6 đại lượng (dòng check, dòng đã gắn mọi phần tử khớp đúng một, dòng dưới 0,6, dòng bị hạ và lý do, dòng rơi vào ba giới hạn, thời gian quét) cạnh mốc D21. Mốc đạt: số dòng đã gắn >= 40 và số dòng dưới 0,6 <= 21; không đạt thì báo cáo ghi nguyên nhân, không chặn phase 10. Chưa được user đồng ý thì ghi "chờ user", không tính là fail. | 10
  (Con số 40 là gợi ý: ~80 % của 49, người quyết định chọn.)
- Gạch rõ trong phase 10: tiêu chí 11 là tiêu chí duy nhất được phép ở trạng thái "chờ user" mà vẫn cho phase 10 xong.

### B2. "Dòng check đã gắn" chưa định nghĩa cho dòng mức trang và checklist không có dòng check
- File: `phase-05` luồng dữ liệu bước 4; `phase-03` bước 3 (`mapped_resolve`); `plan.md` tiêu chí 4.
- Vấn đề 1: bước 4 phase 05 nói `mark_resolved` khi "mọi dòng check ... đã có tài liệu resolve từ bản đồ (hoặc không có dòng check nào cần tìm)". Vế trong ngoặc làm checklist toàn dòng làm tay, hoặc checklist không có bản đồ (quét tắt, quét hỏng) mà không có dòng check, tự sang `resolved`. Hôm nay hành vi đó là gì thì không có test nêu tên; đây chính là rủi ro hồi quy của tiêu chí 8 và 9 (hai tiêu chí "chạy như trước").
- Vấn đề 2: `mapped_resolve` trả tài liệu "chỉ khi mọi target có `element`". Dòng `request_ok`, `page_title`-kiểu mức trang không có target thì "mọi" đúng rỗng: có thành "đã gắn" không? `network_state` không có request khớp thì `None` và phải đi qua run tìm: tiêu chí 4 "mà không có run tìm phần tử" sai cho checklist có dòng mạng không khớp.
- Đề xuất câu chữ thay thế cho tiêu chí 4:
  > 4 | Checklist CÓ bản đồ mà mọi dòng check thuộc một trong ba nhóm (target đã gắn mã và `unique` ở mọi khung sẽ chạy; dòng mức trang không cần target; dòng `network_state` có request khớp trong bản đồ) đi từ `analyzing` sang `resolved` với số run tìm phần tử tạo ra = 0 và `resolved_plan_hash` = hash hiện tại. Có một dòng tự tả tay hoặc một `network_state` không khớp thì ở `analyzed`. Checklist KHÔNG có bản đồ không bao giờ tự sang `resolved`, kể cả không có dòng check nào (giữ hành vi hiện nay). | 05
- Phase 05 luồng dữ liệu bước 4: bỏ vế "hoặc không có dòng check nào cần tìm", hoặc thay bằng "chỉ khi có `page_map`".
- Test phải đặt tên thêm trong `test_checklist_analysis_routes.py`: (a) có bản đồ + toàn dòng mức trang; (b) có bản đồ + một `network_state` không khớp; (c) không bản đồ + không dòng check, trạng thái cuối bằng trạng thái trước nâng cấp.

### B3. Phase 03 `qa: skip` vi phạm quy tắc "public contract" và giữ test hồi quy chủ chốt của tiêu chí 8
- File: `phase-03` frontmatter và đoạn "qa: skip vì ...".
- Ý kiến: phase đổi `TargetRef` (thêm `element`), `CheckKind`, `PARAM_RULES`, `PROMPT_VERSION` và literal `ChecklistAnalysisJob.prompt_version` (hợp đồng gửi cho bridge, ghim version giữa ba service). Quy tắc nói đây là `required`. Lý do "QA ở phase 05" không đúng vì:
  1. Test "kế hoạch đã lưu từ trước đọc được và cho cùng `plan_hash`" (tiêu chí xong của phase 03) là test hồi quy quan trọng nhất của tiêu chí 8 mà không ai khác kiểm lại; phase 05 nói "không đổi cách tính `plan_hash`" nhưng không có test riêng.
  2. Prompt v7 "viết có điều kiện để vẫn đúng khi không có bản đồ": test chỉ so chuỗi (phase 03) và không có lần chạy Claude không bản đồ nào trước phase 10, mà phase 10 bước 6 cũng chỉ so `plan_hash`, không lập lại bằng Claude.
  3. Giữa 03 và 06, hợp đồng có bốn loại mà `CHECK_RENDERERS` chưa có (chính phase 03 nhận rủi ro này). Phase 05 phụ thuộc 03 và 04, không phụ thuộc 06, nên QA phase 05 chạy với bridge giả có thể trả `request_ok` và `render_test` không có bộ sinh: chưa ai nêu test cho ca này.
- Sửa: `phase-03`: `qa: required` (QA nhẹ, chỉ chạy lại các test hợp đồng cộng một test chéo), hoặc chuyển ba mục trên thành mục "QA của phase 05" có tên test. Tối thiểu cần thêm vào phase 05 `Unit test phải viết`: "kế hoạch v6 đã lưu (fixture JSON cố định, không khoá `element`) nạp vào, `plan_hash` bằng đúng chuỗi ghi cứng" và "dòng bốn loại mới mà chưa có bộ sinh (sửa `CHECK_RENDERERS` giả) hạ làm tay hoặc `render_test` ném lỗi có tên, không làm sập lô". Hoặc đổi bảng phase: 05 phụ thuộc cả 06.

### B4. Phép thử riêng tư (tiêu chí 6) có hai chỗ mù và một xung đột fixture
- File: `plan.md` tiêu chí 6; `phase-01` bước 2; `phase-04` unit test; `phase-06` thông báo.
- (a) Xung đột fixture: phase 01 bước 2 đặt giá trị `SENTINEL-…` trong JSON, và "một đoạn chữ trên trang bằng đúng một trường của JSON" (ca đạt của `api_text_match`). Nếu trường đó chính là trường mang giá trị đánh dấu thì chữ hiển thị trên trang chứa SENTINEL, và `page_map` (tên phần tử, `text`) và dữ liệu gửi Claude có SENTINEL chính đáng: test tiêu chí 6 sẽ đỏ vô lý hoặc bị ai đó sửa để lỏng. Phase 01 cần ghi: giá trị đánh dấu nằm ở trường khác, KHÔNG hiển thị trên trang; trường dùng cho `api_text_match` mang chữ thường.
- (b) Tên trường là dữ liệu: `safe_field_names` giữ `[A-Za-z0-9_.$-]` tối đa 40 ký tự, nên khoá toàn số (`{"12345": ...}`), uuid, hex dài, email không có `@` ... đều lọt. Phase 03 unit test chỉ nói "loại tên lạ". Thêm ca: khoá toàn số, uuid, hex >= 16, chuỗi base64 40 ký tự bị loại hoặc đổi thành `:id` như `normalise_path`.
- (c) Đường ra khác ngoài ba chỗ tiêu chí kể: (i) thông báo lỗi của Node khi `res.json()` hoặc `JSON.parse` hỏng thường chép một đoạn thân phản hồi (`Unexpected token ... "...SENTINEL..." is not valid JSON`) và nó đi vào kết quả test/lỗi của run; (ii) chính sách artifact của run quét (`checklist_page.py:48-51` hiện tắt trace/video/screenshot, `retain_days=7`) phải vẫn tắt trace, video, ảnh toàn trang khi sửa thành "cho phép ảnh": một trace hay HAR chứa cookie và thân phản hồi; (iii) `crop` là ảnh của phần tử có chữ, nhưng ảnh không vào Claude, ghi chú rõ; (iv) `href_path` và `href_host` trong `facts`: href của link có thể mang query/token: kiểm query bị bỏ.
- Viết lại tiêu chí 6:
  > 6 | Trên fixture có giá trị đánh dấu SENTINEL đặt trong thân JSON (kể cả khi thân không phải JSON hợp lệ), query của request, cookie, và href có query: chuỗi SENTINEL không có trong (1) mọi ghi chú và thông báo lỗi trong kết quả run quét, (2) mọi dòng `artifacts` của run quét (chỉ có loại `scan@*-crop-*`, không trace/video/HAR), (3) JSON `page_map` đã lưu và JSON trả về của route `page-map`, (4) các byte gửi tới Claude (`build_payload`), (5) DOM của dashboard khi mở màn hình với bản đồ đó, (6) thông báo của `api_text_match` không đạt. | 04, 05, 06, 09
- Test phải nêu tên (hiện chưa có): `test_scan_artifacts_only_crops` (04), `test_scan_non_json_body_error_has_no_body` (04, chạy thật trong `checklist-scan.spec.ts`), `test_page_map_route_no_sentinel` (05, `test_checklist_routes.py`), `test_safe_field_names_drops_id_like_keys` (03), `test_api_text_match_failure_message` (06: chạy thật trên Chromium và so output), DOM no-sentinel (09; có, nhưng cần dữ liệu mock có SENTINEL trong thân thật, không chỉ trong `fields`).

### B5. Tiêu chí 2 và 10 chưa nêu test cho đường người dùng tự đặt mã sai và cho "không bao giờ chạy"
- File: `phase-05` bước 5 luồng dữ liệu, `edit_rows`; tiêu chí 2, 10.
- Tiêu chí 2: "mã lạ làm dòng bị hạ xuống làm tay, không bao giờ chạy". Test hiện tả: analyzer hạ dòng. Thiếu: (i) khẳng định dòng bị hạ không vào bất kỳ spec nào (không có `render_test`, không có run) và không nằm trong tập `unresolved_rows`; (ii) đường người sửa: client `PUT` rows gửi `element` không có trong bản đồ, hoặc `element` của checklist khác, hoặc bản đồ không tồn tại: `expand` phía server phải đổi thành rỗng và trả 422 hay hạ (chọn một). Bước 5 chỉ nói "bản đồ thắng", không nói mã lạ thì sao.
- Tiêu chí 10 chỉ mô phỏng ở unit (locator khớp hai phần tử) và QA chạy `/scan-changed`. `/scan-changed` mới chỉ có ca "tên nhân đôi". Thiếu ca phần tử biến mất (count 0) và hiện thành ẩn, và ca người chạy spec cho dòng đã gắn trên khung mà bản đồ ghi `unique` đúng nhưng trang thật khác.
- Đề xuất:
  > 2 | ... mã không có trong bản đồ (từ Claude, hoặc từ client sửa dòng) không bao giờ thành target; dòng bị hạ làm tay với lý do `target_missing`; dòng đó không có trong spec nào sinh ra và không đếm vào `unresolved_rows`.
  > 10 | Với ba biến thể của trang sau khi quét: tên bị nhân đôi, phần tử biến mất, phần tử bị ẩn, spec `score` của dòng đã gắn kết thúc `target_unresolved` (hoặc `error`), kết quả khác `pass` ở cả ba.
- Phase 01: thêm `/scan-changed` thêm hai biến thể (hoặc query `?mode=dup|gone|hidden`); xem mục "Fixture".

### B6. Phase 10 bước 6 (hồi quy checklist cũ) không thể thực hiện theo thứ tự đã viết
- File: `phase-10` bước 3 đến 6.
- Bước 6 cần "một checklist tạo trước khi nâng", nhưng bước 4 đã nâng (build, migration) và không có bước nào tạo checklist cũ trước đó. Sau nâng, checklist mới luôn có đường v7. Ngoài ra checklist đó phải trỏ vào fixture local mà worker trong container phải với tới được, và host fixture phải nằm trong danh sách site được phép của stack (ràng buộc "chỉ quét site trong danh sách được phép") — không dòng nào của phase 10 nói cả hai điều này.
- Sửa: thêm trước bước 4 một bước "3b. Tạo trên stack hiện đang chạy (v6) một checklist nhỏ trỏ fixture: lập kế hoạch, duyệt, ghi `plan_hash`, kết quả tìm phần tử, kết quả chạy vào `reports/phase-10/before.md`" và một dòng điều kiện: "ghi cách worker container với tới fixture (host, cổng) và host đó có trong danh sách được phép; nếu chưa có, thêm bằng setting, không sửa code". Bước 6 so lại với `before.md`.

---

## NÊN SỬA

N1. Tiêu chí 1: gộp ba ý khó đo. Viết lại: "Mỗi lần gọi `POST .../analysis` có `read_page: true` tạo đúng 1 run `scan` (Plan again tạo 1 run mới, không tạo 0 hoặc 2); mỗi phần tử trong bản đồ có đủ các khoá `id, kind, role, name, within, visible{d,m}, unique{d,m}, locator_ok, crop{d,m}`; trên `/scan`: link trùng tên ở `nav` và `footer` có 2 mã khác nhau mỗi mã `unique` = true; hai nút trùng trong `main` `unique` = false; nút không tên `locator_ok` = false". Phase 04 đã có phần lớn; chỉ cần ghi ca "Plan again = đúng một run".

N2. Tiêu chí 3 chạy thật chỉ ở QA phase 05 bằng spec tạm. Đề xuất: giữ ba ca (đạt, không đạt, không tìm thấy) thành spec worker commit được, ví dụ `workers/playwright/src/checklist-scan-score.spec.ts`, để phase 10 và các lần sửa sau chạy lại. Tương tự phase 06 bước 10 ("thư mục tạm ... xoá sau"): tám lần chạy thật của tiêu chí 7 sẽ không còn lại gì để hồi quy. Đổi thành spec commit được hoặc phần mở rộng của `checklist-spec-corpus.spec.ts`.

N3. Chuỗi quét -> kết quả -> `parse_scan` chỉ được thử bằng dữ liệu mẫu viết tay (phase 04) và bằng Playwright chạy thẳng (phase 05 QA), không qua `execute.ts` của worker (nơi biến file đính kèm thành artifact, tên `kind`, giới hạn 100 ký tự, 240 dòng, `retain_days`, trần 65 giây). Phase 01 bước 6 chỉ đo "nếu có đường API". Đề xuất: phase 04 thêm một test lấy kết quả thật từ `execute.ts` trên host (nếu worker có điểm vào chạy được không cần stack) rồi nạp vào `parse_scan`; không chạy được thì ghi vào "Chưa test được" và chuyển thành bước đầu của phase 10 bước 5 (kiểm nêu tên: số artifact, `kind` đúng, ảnh tải về được).

N4. `<img src>` tới `GET /api/v1/runs/{run_id}/artifacts/{artifact_id}`: harness chỉ trả PNG giả. Chưa ai kiểm (i) route đó trả inline (Content-Type ảnh, không `Content-Disposition: attachment`; hai chỗ `attachment` tìm thấy ở `checklist_export.py` và `vision.py`, không phải route artifact, nên có thể ổn, nhưng cần kiểm), (ii) auth qua thẻ `<img>` (không gửi header tuỳ chọn), (iii) quyền: người của project khác nhận 404. Thêm vào phase 05 `test_checklist_routes.py` hoặc phase 10 bước 5: tải một ảnh cắt thật bằng cùng đường mà dashboard dùng.

N5. Hình dạng route `page-map` và `scan` được ba nơi định nghĩa riêng (phase 05 test, `checklist-api-mock.ts`, `checklist-types.ts`), và phase 07 làm xong khi phase 05 chưa xong. Thêm một bước ở phase 10: lấy JSON thật của `page-map` và `analysis status` từ bước 5, so tập khoá với mock (một script nhỏ hay một test dashboard đọc file JSON mẫu). Nếu không, mock chuẩn mà dashboard vỡ trên thật.

N6. Phase 05 QA "kiểm thủ công dữ liệu gửi đi bằng mắt: không có giá trị đánh dấu" không phải bằng chứng. Thay bằng test tự động trên byte thô của `build_payload` với bản đồ thật từ `/scan` (đã có trong unit test, chỉ cần dùng bản đồ thật thay vì viết tay) và dán đếm `SENTINEL` = 0 vào báo cáo.

N7. Một khung hỏng (tiêu chí 9, "một khung hỏng khung kia vẫn dùng được"): phase 04 có `parse_scan` ca này. Thiếu test hệ quả ở phase 05: khi mobile quét hỏng, dòng chạy ở hai khung có `mapped_resolve` = `None` (khung hỏng không phải "phần tử không có ở khung đó" của quyết định 7) và đi về run tìm; dòng chỉ chạy desktop vẫn gắn được. Thêm hai test.

N8. Ảnh mất: phase 04 có `crop: null` ở `parse_scan`. Thiếu: dòng đã gắn có ảnh mất vẫn `resolved` và không báo lỗi; ảnh hết hạn 30 ngày (route artifact trả 404/410) hiện tên phần tử (có, phase 08: "ảnh lỗi thành chữ"). Thêm test backend "mất ảnh không đổi trạng thái" ở phase 05.

N9. Phase 08 tiêu chí "người duyệt thấy ảnh cắt" (quyết định 8) và "bộ chọn chỉ xem" (D16) có test chỉ xem, nhưng không có test "người duyệt không gọi được lệnh sửa" ở backend. D16 hiện chắc đã có route test; ghi tên test hiện có (`edit_off_reason`) làm hồi quy vào phase 05 hay 08 để chắc không bị bộ chọn mở đường mới (ví dụ nếu bộ chọn gọi route mới).

N10. Tiêu chí 5: "lọc được dòng cần xem" mơ hồ. Viết lại: "Chọn bộ lọc 'Needs a look' hiển thị đúng tập dòng gồm `unbound` và `unsure_bind` (đếm khớp với số trên thẻ), ở 1280 px và 390 px `document.documentElement.scrollWidth <= innerWidth` với 150 dòng có ảnh; mọi ảnh có `alt`, ảnh lỗi thay bằng tên phần tử." Phase 08 đã có gần hết, chỉ cần ghi lại vào tiêu chí.

N11. Phase 01 `qa: skip` hợp lý (không code sản phẩm), nhưng "Nếu `tests/test_checklist_fixture.py` kiểm danh sách trang" là điều kiện; file đó tồn tại. Đổi thành bắt buộc: thêm test khẳng định `/scan`, `/scan-heavy`, `/scan-changed` phục vụ đủ các ca nêu ở bước 2 (đếm link `nav`/`footer`, nút trùng, nút không tên, ảnh 404, request 500, ba loại href). Nếu không, phase 04 đến 06 đỏ vì lỗi fixture mà không biết.

N12. Phase 04 bước 6 và 5 QA: ghi cách bật fixture server (`node benchmarks/targets/task-ui/server.mjs`, cổng nào) và cổng cố định cho nhiều lượt chạy, vì máy ít RAM: một việc nặng mỗi lúc, mà pytest, Playwright worker và fixture server chạy chung nhau trong QA phase 05.

N13. `plan.md` "Luật chung" cấm `grep -r` nhưng phase 03 yêu cầu tìm 38 file `RowPlan|TargetRef`: ghi luôn "dùng Grep tool với `glob` giới hạn thư mục `apps/`, `packages/`, `tests/`" để developer không vấp.

N14. Phase 05 nêu "Hai lô cùng ghi bản đồ" và "lập lại" nhưng không nêu test song song: một test hai lô cùng `run_id` gọi `set_page_map` hai lần không đổi gì; một test `Plan again` khi run quét cũ còn đang chạy (idempotency key mới).

---

## Câu trả lời cho từng câu hỏi

### 1. Bảng tiêu chí

| # | Tiêu chí | Phase | Test/bước nêu trong file phase | Kiểm được | Ghi chú |
|---|---|---|---|---|---|
| 1 | Một lần quét mỗi lần lập kế hoạch; bản đồ đủ trường | 04 | `test_checklist_page.py` (đúng một run); `test_checklist_scan.py` (đủ trường); `checklist-scan.spec.ts` trên `/scan` | Có | Thêm ca "Plan again = đúng một run mới" (N1). Ảnh cắt cho phần tử ẩn/không duy nhất chưa nói rõ có/không có |
| 2 | Mã lạ bị hạ, không chạy | 03, 05 | `test_checklist_map.py` (mã lạ, `locator_ok` sai); `test_checklist_analyzer.py` (mã lạ thành làm tay) | Một phần | Thiếu "không bao giờ chạy" (không vào spec/`unresolved_rows`) và đường client sửa dòng (B5) |
| 3 | Dòng đã gắn sinh spec bằng locator bản đồ; ca đạt và không đạt | 05 | `test_checklist_execution.py` (chuỗi locator); QA bước "ba spec `score` chạy Chromium" | Có | Chạy thật chỉ là spec tạm, nên commit (N2) |
| 4 | `analyzing` -> `resolved` không run tìm; tả tay vẫn cần | 05 | `test_checklist_analysis_routes.py`; `test_checklist_resolve.py` | Một phần | "Đã gắn" mơ hồ cho dòng mức trang, `network_state`, checklist không có dòng check (B2) |
| 5 | Ảnh cắt và lọc, 1280/390, không cuộn ngang | 08 | spec harness (ảnh hai khung, 150 dòng `scrollWidth`, bộ lọc), ảnh chụp `screens/`, QA mở bằng trình duyệt | Một phần | "Lọc được dòng cần xem" mơ hồ (N10); ảnh thật qua `<img>` thật chưa kiểm (N4) |
| 6 | Không giá trị đánh dấu trong ghi chú, `page_map`, dữ liệu gửi Claude | 04, 05 (09 cho DOM) | `test_checklist_scan.py` (dữ liệu mẫu), `checklist-scan.spec.ts` (ghi chú thật), `test_checklist_analyzer.py` (byte gửi) | Một phần | Xung đột fixture, tên trường là dữ liệu, thông báo JSON.parse, artifact trace, route `page-map`, DOM (B4) |
| 7 | Bốn loại: đạt và không đạt trên fixture | 06 | Bước 10: tám lần chạy Chromium; corpus; `test_checklist_renderer.py` | Có | Tám lần chạy là spec tạm, xoá sau (N2). Có thêm ca `link_ok` 404, ngoài site, href rỗng; nên liệt vào tiêu chí |
| 8 | Checklist không bản đồ chạy như trước | 05, 07, 10 | 05: "không bản đồ đi đúng đường cũ"; 07: so chuỗi thẻ/nút; 10 bước 6 | Một phần | Bước 6 phase 10 không làm được theo thứ tự (B6); ca "không dòng check" (B2); hash chỉ test ở phase 03 skip (B3); chưa có ca Plan again lên checklist cũ |
| 9 | Quét hỏng/quá giờ vẫn lập kế hoạch, đường cũ | 04, 05 | `test_checklist_page.py` (`missing` khi quá giờ/hỏng); `test_checklist_analysis_routes.py` (quét hỏng như v6) | Có | Thêm hệ quả khi chỉ một khung hỏng (N7); thời gian chờ 150 giây cần đồng hồ giả/tham số chỉnh |
| 10 | Trang đổi sau quét: `target_unresolved`, không bao giờ `pass` | 05 | unit (`test_checklist_execution.py`, hai khớp), QA trên `/scan-changed` | Một phần | Chỉ một biến thể "nhân đôi tên"; thêm biến mất, ẩn (B5) |
| 11 | Đo trên `437f7a10` so mốc D21 | 10 | bước 7 đến 9 (`measure.md`) | Không | Không ngưỡng, phụ thuộc user, Claude không tất định (B1) |

### 2. Trường `qa:`

| Phase | Hiện tại | Ý kiến |
|---|---|---|
| 01 | skip | Chấp nhận (chỉ fixture và đo), nhưng cần test fixture bắt buộc (N11) |
| 02 | skip (user duyệt) | Hợp lý |
| 03 | skip | Nên `required` (B3): đổi hợp đồng giữa service, giữ test hash của checklist cũ |
| 04 | required | Đúng (migration, hợp đồng run) |
| 05 | required | Đúng; thêm các ca ở B2, B3, B5, N7, N8 |
| 06 | required | Đúng (sinh spec chạy trình duyệt, tiêu chí cần hành vi) |
| 07 | required | Đúng (luồng UI) |
| 08 | required | Đúng |
| 09 | required | Đúng |
| 10 | required | Đúng; phase cuối bắt buộc |

### 3. Lỗ hổng kiểm thử (hành vi plan mô tả mà chưa có test nêu tên)

- Riêng tư: có test cho ghi chú và byte gửi, thiếu thông báo lỗi `JSON.parse`, artifact chỉ có ảnh cắt (không trace), route `page-map`, DOM có SENTINEL thật, `href` có query, tên trường kiểu id (B4); `api_text_match` không đạt có test nêu ở phase 06 nhưng chạy thật chỉ nói "kiểm trên output".
- Checklist cũ không hồi quy: hash ở phase 03 (skip QA), thứ tự phase 10 (B6), ca không dòng check (B2), Plan again lên checklist cũ.
- Trang đổi không bao giờ `pass`: thiếu hai biến thể (B5).
- Không lần tìm phần tử nào tự chạy: có (phase 05 "không run tìm nào được tạo ngoài `request()`" và phase 07 "không lần tìm nào tự bắt đầu"). Đủ; nên thêm ca `edit_rows` không tạo run.
- Người duyệt bị khoá không sửa được qua bộ chọn: phase 08 có test chỉ xem; thiếu ca backend (N9).
- Quét hỏng/quá giờ: có ở phase 04, 05; thiếu ca một khung hỏng (N7).
- Ảnh mất: `crop: null` có; thiếu hệ quả trạng thái (N8).
- Chưa nêu test nào: `ESCALATE` của phase 01 bước 8 (điểm dừng 45 giây) là quy trình, không phải tiêu chí; ổn.

### 4. Chạy được trên máy này?

- Phase 01 đến 06: tuân luật (host pytest + Postgres fixture, Playwright host, không build image). Hai việc nặng không chạy chung: phase 05 QA yêu cầu pytest + Playwright + fixture server trong cùng một đợt: phải ghi tuần tự (N12).
- Phase 07 đến 09: harness cổng 3108 với API giả, đúng luật; "chạy toàn bộ `checklist-dashboard.spec.ts`" ở mỗi phase là việc nặng, ghi là không chạy cùng build/pytest (đã ghi ở phase 07).
- Phase 08 QA "mở harness bằng trình duyệt ở 1280 và 390" đúng luật (không mở 3000).
- Cần thứ có sau: (i) phase 07 dùng hình dạng route từ phase 05 khi 05 chưa xong (đã ghi rủi ro, nhưng không có bước đối chiếu thật: N5); (ii) phase 05 QA chạy với hợp đồng có bốn loại mà phase 06 chưa chắc xong (B3); (iii) phase 09 phụ thuộc `PARAM_RULES` phase 03 và "mã kết quả thật" phase 06: đã ghi.
- Phase 10: đúng luật production (dừng hỏi ở bước 7). Hai việc không làm được: bước 6 (B6) và mở dashboard thật để thấy ảnh cắt (cấm mở `localhost:3000`): phần này nên ghi vào "Chưa test được" của phase 10: *đường `<img>` tới route artifact qua dashboard thật chưa được trình duyệt kiểm*; thay bằng N4 (tải ảnh qua API bằng curl cùng đường).
- Phase 10 bước 5 cần user đã đăng nhập bridge (đã ghi dừng hỏi); cần worker container với tới fixture (B6).

### 5. Fixture phase 01 có đủ ca không?

Có (tốt): link trùng nav/footer, nút trùng trong `main`, hai nút không tên, ẩn theo khung, ảnh 404, XHR 200 lồng ba cấp, request 500, giá trị đánh dấu ở JSON, query, cookie, hai ca `api_text_match`, ba loại link, `/scan-heavy` 200 phần tử, `/scan-changed`.

Thiếu theo từng phase:
- Phase 04 (riêng tư): thân phản hồi KHÔNG phải JSON mà có SENTINEL (cho lỗi parse); khoá JSON dạng id (số, uuid); `href` có query chứa SENTINEL; khoá JSON không an toàn (có dấu cách hay ký tự lạ); JSON lớn hơn 200 000 byte (ngưỡng bỏ qua); hơn 40 request (cắt); phần tử cuộn ra ngoài khung (chụp `fullPage`); phần tử trùng tên khác vùng (`nav` và `footer`) có rồi, nhưng cần một cặp trùng ở cùng vùng khác thứ tự (kiểm "số thứ tự trong nhóm trùng" ổn định); ảnh `loading=lazy`.
- Phase 05 (tiêu chí 10): thêm biến thể `gone` (phần tử mất) và `hidden` (phần tử ẩn) bên cạnh `dup`; một trang trả 404 hay treo để thử quét hỏng/quá giờ trên đường thật (`/scan-slow` chờ lâu hơn trần), một trang có chỉ phần tử desktop để thử `not_applicable`.
- Phase 06: `request_ok` cần ca đạt (trang không có request lỗi) và ca không đạt (có 500): hiện `/scan` có request 500 nên chỉ có ca không đạt; cần thêm một trang sạch (hoặc `/scan?clean`) cho ca đạt. `image_loaded` cần ảnh `lazy` ngoài khung nhìn và ca nhiều ảnh (multi-target). `link_ok` cần href rỗng, `#`, `javascript:`. `api_text_match` cần JSON có mảng (lấy mọi phần tử), response không khớp `url_pattern` (ca `AUTOAT_TARGET_UNRESOLVED`), và giá trị dài hơn 300 ký tự (cắt).
- Phase 10: một trang `/scan` đủ cho bước 5 với 15 dòng; cần thêm "phần tử không có trên trang" (có thể chỉ là dòng viết về thứ không có) và đảm bảo cả 3 trang truy cập được từ container (B6).

Phase 01 nên có một danh sách ca có ID (ví dụ `S1..S20`) rồi từng phase 04 đến 06 trích ID: tránh lệch tên giữa các phase.
