# Phase 8 — test cases (QA r1)

Loại: U = unit dashboard (`node --test`), S = spec Playwright với API giả (next dev :3108, 1280x720 và 390x844, mỗi ca chạy cả hai), L = thử thật qua :3000 vào control plane :7000 (không API giả; header auth local chèn bằng route, actor `qa-p8-uploader`), T = tsc/eslint.
Spec dev = `workers/playwright/src/checklist-dashboard.spec.ts` (31 test); spec phase 4 = `checklist-upload.spec.ts` (24 test). QA không thêm spec mới: spec dev đã phủ từng mục "Spec UI" của phase; phần QA thêm là lượt đi thật (L).

| ID | Nhóm | Tiêu chí | Bước / dữ liệu | Mong đợi | Loại | Kết quả |
| --- | --- | --- | --- | --- | --- | --- |
| H1 | Happy | Acc 9: mọi bước không tràn ngang | mở từng trạng thái (parsed, analyzing, analyzed, resolved, approved, running, done), hộp xác nhận, sheet, hộp duyệt, lỗi, ma trận | `scrollWidth <= innerWidth` ở cả hai viewport | S | PASS (55/55) |
| H2 | Happy | Bảng 196 dòng giả | mở trang với 196 dòng | bảng hiện, lọc lớp/khu vực/"needs a look" thu hẹp, đếm "Showing n of 196" | S + U | PASS |
| H3 | Happy | Hộp xác nhận phân tích | bấm "Analyse rows" | nêu provider, model, số dòng, nói cái gì không gửi; `POST /analysis {accept_text_transfer:true}` + Idempotency-Key | S | PASS |
| H4 | Happy | Đổi lớp một dòng rồi lưu | đổi select `Class of row n`, "Save changes" | body `PUT /rows` chỉ gồm dòng đổi | S | PASS |
| H5 | Happy | Đổi lớp phản hồi < 200 ms | đo trong trang | < 200 ms | S | PASS |
| H6 | Happy | Poll không ghi đè thay đổi chưa lưu | đổi dòng, để poll resolve chạy | "n unsaved change" còn nguyên | S | PASS |
| H7 | Happy | Xem phần tử đã khớp | "See matched elements", poll tới resolved, mở sheet | tag/tên/đoạn HTML dạng chữ, nhãn theo dòng | S | PASS |
| H8 | Happy | Duyệt gửi đúng `plan_hash` | "Approve plan" → xác nhận | `POST /decision {approved:true, reason:null, plan_hash}` | S | PASS |
| H9 | Happy | Chạy, ma trận, tải xlsx | "Run on desktop and mobile", poll results, lọc ma trận, link tải | bảy trạng thái có chữ; link `/export.xlsx` đúng; chữ "Both result columns..." | S | PASS |
| H10 | Happy | Thật: tải lên + map + tạo checklist trên fixture | `/checklists` → chọn project Task UI fixture → file `p8-fixture.xlsx` (15 dòng) → target `http://task-target:7300/checklist` | 201 upload, 201 tạo, chuyển `/checklists/{id}`, 15 dòng, state Parsed | L | PASS (checklist `85d56474-0557-4c6f-80df-712896f556d2`) |
| H11 | Happy | Thật: phân tích qua bridge | "Analyse rows" → "Send and analyse" (r1: bridge chết; r2 sau khi export token) | `analyzed`, bảng có lớp/plan | L | PASS ở r2 (r1: `failed / bridge_model_unavailable`, xem E-L1) |
| H12 | Happy | Thật: sửa dòng 6 → manual, lưu, resolve, sheet dòng 12 | ảnh 11-17 | "1 unsaved change", lưu OK, resolve xong, dòng 12 "Needs description fix (2 matched)" | L | PASS (log r1 resume) |
| H13 | Happy | Thật: người tạo duyệt chính plan | "Approve plan" bằng `qa-p8-uploader` | 409 `reviewer_is_author` + thông báo riêng | L | PASS (ảnh 18) |
| H14 | Happy | Thật: duyệt bằng actor thứ hai, dòng không khớp | `qa-p8-reviewer`; hộp duyệt; `unresolved_rows` "Rows: 12, 13" → "Approve and keep these rows" | 409 `unresolved_rows` liệt kê dòng; sau đó 200 | L | PASS (ảnh 19-21) |
| H15 | Happy | Thật: hộp duyệt nói "10 runs" khớp số run thật | `POST /runs` 202 | `run_ids` = 10, `batches_created` 10, `/results` `runs_total` 10 | L | PASS (leader đề nghị) |
| H16 | Happy | Thật: ma trận 15 dòng x 2 viewport | `/checklists/{id}` state done | đủ trạng thái có trong dữ liệu: pass 20, error 7, na 1, manual 2 (fail 0, not-run 0, advisory 0 không có trong dữ liệu) + nhãn chữ | L | PASS (ảnh desktop/mobile-24) |
| H17 | Happy | Thật: số "đạt" không gồm `agent_advisory` | đọc `passed-count` | "20 of 30 cells passed. Agent suggestions are not counted." = đúng bằng `counts.pass` 20 | L | PASS (dữ liệu thật không có advisory; phần loại advisory phủ bởi B4 + spec) |
| H18 | Happy | Thật: link "Mở run" | 27 link `Open run of row n on desktop|mobile`; bấm cái đầu | href `/runs/{run_id}`, mở `/runs/d334a3c6…` "Errored" | L | PASS (ảnh 25) |
| H19 | Happy | Thật: ảnh chụp | 24 thẻ `<img>` tới `/api/v1/runs/{run}/artifacts/{id}` | tải được, `naturalWidth` 390 (mobile) / 1280 (desktop) | L | PASS: 24/24 hiện. Response: 200, `content-type: application/octet-stream`, KHÔNG có `Content-Disposition` → trình duyệt hiển thị inline (không phải attachment); đúng với ghi chú `.png` của phase |
| H20 | Happy | Thật: tải xlsx | bấm "Download filled xlsx" | href `/api/v1/checklists/{id}/export.xlsx`, tải về `p8-fixture-ket-qua.xlsx`, 200, là zip xlsx hợp lệ (có `xl/worksheets/sheet1.xml`) | L | PASS; chữ "Both result columns in the file will be written again with these results." |
| H21 | Happy | Thật: "Run failed batches again" | trạng thái done có 3 lô lỗi, bấm nút | `POST /runs` 202 `batches_created` 3, UI vào Running, poll tới Done, số đạt 20→21 | L | PASS về UI (ảnh 26, 27). Dữ liệu: lô mới 1 passed, 1 failed (dòng 12/13 mobile, đúng dự kiến), 1 errored (xem F-W1) |
| F-W1 | Phát hiện (ngoài phase 8) | worker: run errored "Generated source blocked by execution policy." chập chờn | desktop lô dòng 2-4 lần 1 (`d334a3c6`) và desktop lô dòng 10-13 lần chạy lại (`1d073970`); mã nguồn của `2ed7527d` và `1d073970` giống hệt (diff rỗng), lần trước pass, lần sau errored; log worker: chạy 65 s rồi `errored` | pass ổn định | L | LỖI backend/worker, không phải UI. `workers/playwright/src/execute.ts:401` catch-all gọi `policyResult` nên mọi lỗi runtime (timeout, crash) bị ghi là "blocked by execution policy". Chạy lại còn làm 2 ô từng pass (dòng 10, 11 desktop) thành error |
| B1 | Biên | Dữ liệu dài / script | `html_excerpt`, `detail.message` chứa `<script>` | hiện như chữ, cắt 200 ký tự, `window.__pwned` undefined | S + U | PASS |
| B2 | Biên | Undo đổi lớp hết "unsaved" | đổi rồi đổi lại | 0 thay đổi | S + U | PASS |
| B3 | Biên | Rỗng "No rows match" | lọc ra 0 | có chữ (dev ghi: chưa có assertion riêng) | S | KHÔNG KIỂM RIÊNG (xem report) |
| B4 | Biên | Số "đạt" không gồm `agent_advisory` | ma trận có dòng advisory | `pass` chỉ đếm `pass` | U | PASS |
| B5 | Biên | aria-label kèm số dòng (checklist phase 8) | mọi select/nút trong bảng | `Class of row n`, `Open row n` | S + đọc code `review-table.tsx:60,76` | PASS |
| E1 | Lỗi | 409 `plan_changed`, `reviewer_is_author`, `unresolved_rows` | mock | mỗi mã một thông báo; `unresolved_rows` liệt kê "Rows: 3, 9" và gửi lại với `accept_unresolved` | S + U (18 mã) | PASS |
| E2 | Lỗi | 404 không quyền, 5xx, loading, 413/422 | mock | có chữ | S + U | PASS |
| E3 | Lỗi | Phân tích bị từ chối chỉ chỗ bật | mock | mã + link "Open Vision settings" | S | PASS |
| E-L1 | Lỗi | Thật: lỗi điều kiện phân tích | bấm phân tích khi bridge không dùng được model | UI hiện lý do server trả | L | PASS: alert "The last analysis failed / Reason: bridge model unavailable. You can analyse again."; `GET /analysis` = `failed`, `failure_reason: bridge_model_unavailable`, claude_cli / claude-opus-5-5; bấm lại cho cùng kết quả (ảnh 07, 09) |
| E-L2 | Lỗi | Thật: checklist không có | `/checklists/0000...0000` | 404 → "Not available" + "Back to checklists" | L | PASS (ảnh 10) |
| E-L3 | Lỗi | Thật: PUT /rows khi chưa phân tích | `PUT /rows` ở state `parsed` | 409 `not_analyzed` | L (API) | PASS (hành vi đúng của backend) |
| R1 | Hồi quy | Phase 4 `/checklists` (upload, map, danh sách, lỗi) | `checklist-upload.spec.ts` | 24 xanh | S | PASS |
| R2 | Hồi quy | Phase 4 trên stack thật | list + dialog + map + tạo (H10) | như phase 4 | L | PASS |
| R3 | Hồi quy | Dashboard unit | `node --test` | 112 pass, 0 skip | U | PASS (112/112) |
| R4 | Hồi quy | Kiểu và lint | tsc dashboard + worker, eslint dashboard | exit 0 | T | PASS |
| R5 | Hồi quy | Trang cũ trong blast radius của file sửa (`api-client`, `app-shell`) | không đổi bởi phase 8; spec phase 4 đã đi qua shell | xanh | S | PASS |
| X1 | Poll | Dừng poll khi rời trang, dừng ở analyzed/resolved/approved/done | mock đếm request | không còn request sau khi rời | S + U | PASS |
| A1 | Acc 9 | Spec phase 4 + phase 8 số bỏ qua = 0 | chạy cả hai | skipped 0 | S | PASS (55 passed, không có dòng skipped) |
| A2 | Acc 9 | Thật: `scrollWidth` từng bước đã đi | 60 lần đo (30 bước x 2 viewport), r1 + r2 | không vượt | L | PASS: 60/60 `scrollWidth == innerWidth` (1280 và 390), kể cả ma trận done, trang run, đang chạy lại (`.pytest-artifacts/phase-08/state.json` `widths`) |
| G1 | Cổng graph | `hgraph check --changed` | — | 7 file phase 8 trong graph, không drift | T | 7 file phase 8 đã có trong graph; còn `uncovered-changed` 128 file của phase khác (xem report) |

Stress test: không cần — dashboard chỉ poll 2 giây một endpoint tổng hợp; không có vòng lặp trên tập lớn ở backend, không đổi transaction/lock.
