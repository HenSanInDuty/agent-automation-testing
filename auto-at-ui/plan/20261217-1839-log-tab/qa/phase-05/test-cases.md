# Phase 5 QA — test cases (viết trước khi chạy)

Môi trường: harness mock `qa/phase-05/harness.config.cjs` (next dev cổng 3108, upstream chết 127.0.0.1:9, mọi `/api/v1` bị `page.route` trả giả). Không đụng stack docker thật.
Automation: `qa/phase-05/log-tab-qa.spec.ts` (tag trong tên test) + bộ dev `workers/playwright/src/vision-dashboard.spec.ts` (hồi quy) + `npm test`/`tsc`/`eslint`.

Kết quả thực tế được điền ở `test-report.md` (bảng "Kết quả từng case"); cột "Kết quả" ở đây ghi PENDING trước khi chạy.

| ID | Nhóm | Tiền điều kiện | Bước | Dữ liệu | Mong đợi | Tag/Spec |
|---|---|---|---|---|---|---|
| S-01..S-11 x {light,dark} | Ảnh 400 px | phiên v4 | mở Technical details, tab Log | trạng thái: lines, fields-open, empty-arriving, empty-none-stored, empty-expired, empty-filtered, 503, denied, truncated, refresh-failed, loading | đúng chữ của trạng thái; không tràn ngang trang; không đoạn nội dung vượt mép phải vùng danh sách; không chữ bị cắt (overflow hidden/ellipsis) | `[shots]` |
| S-12..S-15 x {light,dark} | Ảnh 768, 1280 | như trên | như trên | lines, 503 | như trên | `[shots]` |
| K-01 | 5 loại phiên | running | mở trang, link, tab Log | | có link "View session log", tab Progress mặc định, 0 request tới khi chọn Log, sau đó có dòng + hint "Refreshes every 15 seconds" | `[kinds]` |
| K-02 | completed | | | | có dòng, không có hint làm mới | `[kinds]` |
| K-03 | failed (`unavailable` + `model_output_invalid`) | | | | màn hình "Exploration stopped"; tab Log có dòng `failure_stage` | `[kinds]` |
| K-04 | quá hạn 30 ngày (`retention_exceeded`) | | | | "Logs are kept for 30 days, and this session is older than that."; Copy NDJSON bị khoá | `[kinds]` |
| K-05 | không phải v4 | trace_version legacy | mở Technical details | | không tablist, không tab Log, không link, 0 request /logs | `[kinds]` |
| K-06 | link | v4 running | bấm "View session log" | | Disclosure mở, tab Log chọn, đúng 1 request | `[kinds]` |
| C-01 | Đếm request | clock cài, tab chưa mở | 60 s đóng Technical details + 60 s mở Technical details (Progress) | | 0 request (route và fetch) | `[count]` |
| C-02 | Đếm request | running, tab Log mở | 60 s từ lần mở | | ≤5 request kể cả lần mở, khoảng cách giữa 2 lần bắt đầu ≥15 s, không chồng lượt | `[count]` |
| C-03 | Ẩn | running, tab Log mở | visibilityState=hidden 60 s; rồi visible; rồi chuyển Progress 60 s | | ẩn: 0 request thêm; visible: 1 request bù ngay; Progress: 0 thêm | `[count]` |
| C-04 | Chuyển sang xong | running → completed | giữ tab Log, đổi state mock, chạy clock | | đúng 1 request cuối ~8 s sau khi thấy dừng, rồi 0 thêm trong 60 s | `[count]` |
| C-05 | Rời trang | running, tab Log mở | bấm link /projects (điều hướng phía client), 60 s | | 0 request thêm | `[count]` |
| C-06 | Không chồng lượt | phản hồi giữ 20 s thời gian trang | | | 1 request trong lúc chờ; maxInflight=1; khoảng cách bắt đầu ≥15 s | `[count]` |
| T-01 | Timeline | đứng ở tab Log, 3 mẫu lệch pha | thêm sự kiện mới vào mock | | nội dung timeline có sự kiện trong ≤5 s (chu kỳ poll 5 s; đo ở tab Progress làm đối chứng) | `[timeline]` |
| T-02 | Timeline kết thúc | tab Log | sự kiện terminal + state completed | | "Session stopped · last saved screen", nhãn "Saved progress", tab Log vẫn chọn | `[timeline]` |
| B-01 | Bàn phím | v4 | Tab tới tablist; ArrowRight/Left/Home/End; Tab tới vùng cuộn; PageDown | 60 dòng | tab nhận focus theo thứ tự; mũi tên đổi tab; vùng cuộn focus được, có vòng focus, cuộn được; không `aria-live`/`role=log` trong panel hay tổ tiên của danh sách; đúng 1 `role=status` "Showing…" | `[kbd]` |
| X-01 | Contrast sáng | 4 level | đo computed style (canvas, ghép nền) | | nhãn level ≥4,5:1, ghi từng cặp (kèm giờ, service, message) | `[contrast]` |
| X-02 | Contrast tối | | | | như trên | `[contrast]` |
| F-01 | Lọc | 7 dòng tiếng Việt | level / service / kết hợp / Clear filters | | đếm "Showing N of 7" đúng (3, 2, 4, 2, 7); danh sách service đúng | `[filter]` |
| F-02 | Tìm kiếm | | 15 truy vấn (NFC, NFD, hoa/thường, khoảng trắng, ký tự regex, `\`, không khớp, trường fields) | | khớp đúng số dòng; ký tự đặc biệt là chuỗi thường; không khớp ra "No log line matches the current filters." | `[filter]` |
| F-03 | Copy NDJSON | | sao chép tất cả; lọc rồi sao chép; rỗng | giả clipboard | đúng dòng đang hiện, đúng thứ tự, đủ fields; nút khoá khi rỗng | `[filter]` |
| F-04 | Copy lỗi | clipboard ném lỗi | | | "Copy failed", panel vẫn dùng được | `[filter]` |
| F-05 | min_level | trang bị cắt | bấm "Warnings and errors only", rồi "Load all levels" | | request 2: `min_level=warn`, không `after`, `limit=1000`; request 3 không `min_level` | `[filter]` |
| E-01 | 403 khi làm mới | | | | xoá dòng, báo không quyền, dừng tự tải (2 request tổng) | `[edge]` |
| E-02 | Lỗi mạng lần đầu | | | | "Could not reach the server…" + Retry hoạt động | `[edge]` |
| E-03 | 504 / 500 / 422 | | | | chữ đúng; 422 không có Retry | `[edge]` |
| E-04 | 1000 dòng + dòng rất dài | 400 px | mở tab, lọc | | render <10 s, "Showing 999 of 1000", không tràn ngang | `[edge]` |
| R-01 | Hồi quy | | `vision-dashboard.spec.ts` bằng `qa-vision-dashboard.config.cjs --grep-invert "QA phase 15"` | | 103 passed, 0 fail | — |
| U-01 | Unit/lint | | `npm test`, `npx tsc --noEmit`, `npx eslint .` trong `apps/dashboard` | | 287 pass (≥ baseline), tsc 0, eslint 0 | — |
| G-01 | Graph | | `hgraph check` (từ `auto-at-ui/`) | | exit 0 | — |

Stress test: không cần. Phase 5 chỉ thêm UI; một danh sách tối đa 1 000 dòng/lượt, 5 000 dòng giữ trong bộ nhớ (cắt bằng `mergeLines`), không có query hay job hàng loạt phía server. Case E-04 đo 1 000 dòng như kiểm tải nhẹ của giao diện.
