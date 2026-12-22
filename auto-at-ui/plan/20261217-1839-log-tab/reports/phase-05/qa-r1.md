STATUS: FAIL

# QA phase 5 (Panel và tab Log) — vòng 1

QA VERDICT: FAIL
GRAPH: `hgraph check` (từ `auto-at-ui/`, không --changed, đọc exit code trực tiếp) -> "hgraph check — 11 graph, 767 file source / Không có vấn đề." exit 0
Đã test: 58 case QA độc lập (spec `qa/phase-05/log-tab-qa.spec.ts`) + 103 case hồi quy + 287 unit. Case QA: 57 pass / 1 fail (contrast sáng); 3 case phải sửa lỗi của chính test của tôi rồi chạy lại (ghi ở "Ghi chú trung thực").

Đường dẫn (tất cả trong `D:\Person\CaoHoc\KhoaLuanTotNghiep\agent-at\auto-at-ui\plan\20261217-1839-log-tab\qa\phase-05\`): `test-cases.md`, `test-report.md`, `harness.config.cjs`, `log-tab-qa.spec.ts`, `run-*.txt` (output thật từng lệnh), `data/*.json` (số đo), 30 ảnh `light|dark-<400|768|1280>-<trạng thái>.png`, 5 ảnh `kind-*.png`, `kbd-scroller-focused-light-1280.png`. Ảnh có thể chứa id nội bộ (mock): không đính vào báo cáo công khai.

## Lỗi

1. **F-1 (chặn) — contrast nhãn level "error" ở chế độ sáng = 4,13:1 < 4,5:1.** Nhãn 12 px, chữ `rgb(220,38,40)` trên nền `rgb(252,233,233)`. Nguồn: lớp tone `danger` dùng chung ở `apps/dashboard/app/components/status-badge.tsx:11` (`border-destructive/25 bg-destructive/10 text-destructive`); `log-panel.tsx:41` gọi `StatusBadge tone="danger"` cho level error. Tái hiện: `data/contrast-light.json` (mục `level label "error"`) hoặc chạy `--grep "\[contrast\]"` (case sáng fail: `Expected >= 4.5, Received 4.13`, run-kbd-contrast-filter-2.txt). Tối đạt 4,59 (sát ngưỡng). Hướng sửa cho dev: ở log-panel dùng lớp riêng cho nhãn error (chữ đậm hơn token `destructive`) thay vì đổi badge dùng chung (badge này còn dùng ở nơi khác; đổi sẽ ảnh hưởng ngoài phạm vi phase), rồi đo lại cả hai theme.
2. **F-2 (nhẹ, UX, không chặn) — ở 768 px cột message bị ép hẹp.** `log-panel.tsx:39` dùng lưới 5 cột `sm:grid-cols-[7rem_4.75rem_7rem_minmax(0,14rem)_minmax(0,1fr)]` từ 640 px; ở 768 px còn khoảng 80 px cho message nên "Lỗi nghiêm trọng: không thể tiếp tục" xuống 3-4 dòng, đoạn token dài thành cột chữ x cao, trong khi cột event 14 rem trống. Không tràn ngang, không cắt chữ, nhưng khó đọc. Xem `light-768-lines.png`, `dark-768-lines.png`. Gợi ý: đổi điểm gãy sang `md`/`lg` hoặc thu cột event. Ở 400 và 1280 không có vấn đề.

## Bảng tiêu chí (AC 6 và mục "Tiêu chí xong" / "QA (bắt buộc)" của phase 5)

| Tiêu chí | Kết quả | Bằng chứng |
|---|---|---|
| Tab Log chỉ ở phiên v4; chưa chọn tab thì 0 request (kể cả đã mở Technical details) | PASS | `data/count-closed.json`: 0/0/0/0 (route và fetch, 60 s đóng + 60 s mở Technical details); `[kinds] not-v4`: không tablist, không tab, không link, 0 request |
| Đang chạy, mở tab Log: tối đa 5 request kể cả lần mở trong 60 s, cách nhau >= 15 s | PASS | `data/count-open-running.json`: offsets 0/15 000/30 000/45 000/60 000 ms, gaps 15 000, maxInflight 1 |
| Tab/document ẩn = 0 request thêm | PASS | `data/count-hidden.json`: ẩn 60 s = 1 tổng; trở lại = 2 (bù ngay); sang tab Progress 60 s = 2 |
| Phiên xong = đúng 1 request cuối ~8 s sau rồi dừng | PASS | `data/count-completed.json`: 1 request, trễ 8 000 ms sau lúc thấy dừng, 0 thêm trong 60 s |
| Rời trang dọn timer | PASS | `data/count-leave.json`: before 2, after 2 sau 60 s trên /projects (điều hướng phía client) |
| Không chồng lượt khi phản hồi trễ | PASS | `data/count-slow.json`: 1 request khi chờ 20 s, maxInflight 1, các lần bắt đầu cách 21,0/15,0/15,0 s |
| Timeline vẫn đổi nội dung < 5 s khi đứng ở tab Log; phiên xong vẫn hiện đã xong | PASS | `data/timeline-log.json` trễ 3,75/2,25/0,75 s (chu kỳ poll 5 s của timeline, đo chia lưới 250 ms) và `timeline-progress.json` đối chứng cùng số; case terminal: "Session stopped · last saved screen" + "Saved progress" + tab Log vẫn chọn |
| Đủ trạng thái: loading, rỗng x3 + filtered, 503, không quyền, cắt bớt, làm mới thất bại | PASS | ảnh 400 px sáng+tối + assert chữ cụ thể trong `[shots]` (30/30 pass); chữ lỗi 504/500/422/mạng/403 ở `[edge]` |
| Lọc level/service/tìm kiếm (tiếng Việt), Clear filters, đếm Showing N of M | PASS | `data/filter-results.json`: level 3/2, service 4, kết hợp 2, tìm "đăng nhập" = "ĐĂNG NHẬP" = NFD = "Đăng Nhập" = 2; ký tự regex/ngoặc/`\` là chuỗi thường; Clear filters về 7/7 |
| Copy NDJSON đúng các dòng đang hiện | PASS | `data/filter-copy.json`; tất cả = 7 dòng nguyên văn; lọc worker + "đăng nhập" = ids qa-2, qa-3 kèm fields; rỗng thì nút khoá; clipboard lỗi báo "Copy failed" |
| "Warnings and errors only" gửi `min_level=warn` | PASS | `data/filter-server-level.json`: request 2 `?limit=1000&min_level=warn` không `after`; "Load all levels" bỏ min_level |
| 5 loại phiên: đang chạy, xong, hỏng, quá hạn 30 ngày, không phải v4 | PASS | `[kinds]` 6/6; `kind-*.png`; link "View session log" mở Disclosure + chọn tab Log + đúng 1 request |
| Ảnh 400/768/1280 sáng+tối, nhận xét thật: tràn ngang, chữ cắt, viền level | PASS có F-2 | Đã Read từng ảnh (30 + 5 + 1). 400 px: bố cục hai tầng đúng, token 220 ký tự xuống dòng trong khung, không tràn ngang (`docOverflowsX=false` mọi ảnh), viền trái theo level đúng (info xanh, warn cam, error đỏ, debug xám nhạt), Fields mở đọc được. Debug ở sáng có viền xám rất nhạt (chỉ trang trí, nhãn có chữ). 768: F-2. 1280: đẹp. Chấm tròn "N" góc trái là dấu của next dev, không phải sản phẩm |
| Bàn phím: Tab tới danh sách tab, mũi tên đổi tab, vùng cuộn focus được, không aria-live | PASS | `data/kbd-trail-to-tabs.json` (1 lần Tab từ summary tới tab Progress), mũi tên/Home/End đổi tab; `kbd-trail-to-scroller.json`: tabpanel -> 2 select -> ô tìm -> Copy -> vùng cuộn; focus ring `box-shadow` 3 px; PageDown cuộn được; không `[aria-live]`/`role=log` trong panel và không tổ tiên live của danh sách; đúng 1 `role=status` "Showing…"; `kbd-scroller-focused-light-1280.png` |
| Contrast nhãn level >= 4,5:1 sáng và tối | **FAIL (F-1)** | bảng dưới |
| Hồi quy `vision-dashboard.spec.ts` (loại QA phase 15): 103 pass | PASS | `run-regression.txt`: `103 passed (5.6m)` |
| `npm test` / `tsc` / `eslint` | PASS | `run-npm-test.txt`: tests 287, pass 287, fail 0, skipped 0; tsc exit 0; eslint exit 0 |
| `hgraph check` | PASS | exit 0 |

### Contrast nhãn level (computed style, ghép nền, canvas)

| Level | Sáng (chữ / nền) | Tỉ lệ | Tối (chữ / nền) | Tỉ lệ |
|---|---|---|---|---|
| info | 29,34,43 / 240,242,245 | 14,23 | 240,242,245 / 33,36,43 | 13,85 |
| debug | 93,99,111 / 240,242,245 | 5,38 | 154,159,168 / 33,36,43 | 5,84 |
| warn | 49,29,3 / 248,237,217 | 13,85 | 235,169,65 / 51,44,34 | 6,76 |
| error | 220,38,40 / 252,233,233 | **4,13 (FAIL)** | 241,77,76 / 42,28,34 | 4,59 |

Giờ và service (muted) 6,03 sáng / 6,81 tối; message 17,74 sáng / 16,14 tối: đều đạt. Chi tiết ở `data/contrast-light.json`, `contrast-dark.json`.

## Ghi chú trung thực

- Ba lỗi nằm ở test của tôi, không phải sản phẩm, đã sửa rồi chạy lại: (1) dữ liệu mock không có dòng "Log message 1"; (2) chuỗi NFD "nha\u0323p" sai (phải "nha\u0302\u0323p"); (3) đọc `scrollTop` khi Chrome còn đang cuộn mượt bằng phím (thêm chờ 900 ms). Các output của lần chạy đầu vẫn nằm ở `run-kinds.txt` (bị ghi đè lần chạy lại), `run-kbd-contrast-filter-edge.txt`.
- Quan sát (không tính là lỗi): tìm "dang nhap" không khớp "Đăng nhập" (không bỏ dấu); đúng với mô tả `filterLines` (so khớp chuỗi sau NFC + lowercase), plan không yêu cầu bỏ dấu.
- Nút Copy NDJSON bị khoá nhìn như "sáng" ở một số ảnh 400 px tối: đó là chuyển tiếp opacity lúc chụp; đo computed style cho opacity 0,5 ở cả hai theme (`data/disabled-copy-*.json`).
- Timeline "dưới 5 giây" đo trong harness (luồng SSE bị chặn nên timeline dùng poll 5 s). Kết quả 0,75–3,75 s, tab Log và tab Progress cho cùng số, nên tab Log không làm chậm timeline. Với luồng SSE thật độ trễ nhỏ hơn.
- Dev chạy 5,6 phút cho bộ 103 case (không bị ngắt); phiên chạy thành tác vụ nền do hệ thống tự chuyển, tôi chờ nó xong, không chạy bản thứ hai.
- Dọn dẹp: mọi dev server do Playwright mở đã tự tắt; `netstat` không còn LISTEN 3108. Không đụng docker, không localhost:1000.

## Chưa kiểm được

- **Tắt ClickHouse thật rồi mở tab** (503 thật, trang phiên vẫn dùng được): ngoài phần của tôi theo yêu cầu (phiên chính làm). Tôi dùng mock 503 `log_store_unavailable`; chưa chứng minh được `Retry-After` hay thời gian phản hồi thật phía server.
- **Dashboard thật/đóng gói (build production, container `dashboard`) và đếm request /logs trên control-plane thật**: không dùng stack docker. Số đo đếm lấy từ `next dev` + mock + `page.clock` (đồng hồ trang giả), không phải thời gian thật 60 giây.
- **Dòng log thật** (tiếng Việt thật, đường dẫn, fields thật từ ClickHouse): chỉ dữ liệu mock.
- **Trình duyệt khác** (Firefox/Safari), trình đọc màn hình thật (chỉ kiểm thuộc tính ARIA và thứ tự focus), ẩn tab thật (đã giả `visibilityState` + sự kiện `visibilitychange`).
- **Hơn 5 000 dòng giữ trong bộ nhớ / cắt `mergeLines`**: không kiểm ở tầng UI (đã có unit ở `log-model.test.ts` của phase 4); UI chỉ kiểm 1 000 dòng (dựng 1,2 s, lọc 0,17 s).
- Stress test: không cần (chỉ UI, tối đa 1 000 dòng mỗi lượt, 1 request mỗi 15 s).

REPORT: D:\Person\CaoHoc\KhoaLuanTotNghiep\agent-at\auto-at-ui\plan\20261217-1839-log-tab\reports\phase-05\qa-r1.md
