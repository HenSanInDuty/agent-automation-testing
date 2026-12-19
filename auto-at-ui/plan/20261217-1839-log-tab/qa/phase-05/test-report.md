STATUS: FAIL

# Phase 5 QA — test report

Phán quyết: **FAIL** (1 lỗi chặn: contrast nhãn "error" ở chế độ sáng 4,13:1 < 4,5:1). Mọi tiêu chí hành vi khác PASS.
Báo cáo đầy đủ (bảng AC, lỗi, chưa kiểm được): `../../reports/phase-05/qa-r1.md`.

Môi trường: Windows 11, Chromium của Playwright, `next dev` cổng 3108 do Playwright mở/đóng (upstream chết 127.0.0.1:9, mọi `/api/v1` bị mock trong trình duyệt). Không đụng docker, không `localhost:1000`. Cây bẩn, chưa commit. Sau chạy: không còn LISTEN 3108.

## Kết quả từng nhóm (output thật nằm trong các file run-*.txt cùng thư mục)

| Nhóm | Số case | Kết quả | Bằng chứng |
|---|---|---|---|
| `[shots]` ảnh (400 x 11 trạng thái, 768 x 2, 1280 x 2, sáng+tối) | 30 | 30 pass (assert không tràn ngang trang, không nội dung vượt mép phải, không chữ bị cắt) | run-shots.txt, `data/layout-*.json`, 30 ảnh `light-*/dark-*.png` |
| `[kinds]` 5 loại phiên + link | 6 | 6 pass | run-kinds.txt, `kind-*.png` |
| `[count]` đếm /logs bằng page.clock | 6 | 6 pass | run-count-timeline.txt, `data/count-*.json` |
| `[timeline]` | 3 | 3 pass | run-count-timeline.txt, `data/timeline-*.json` |
| `[kbd]` | 1 | pass (lần chạy lại; lần đầu fail do test đọc scrollTop khi Chrome còn đang cuộn mượt, đã sửa test) | run-kbd-contrast-filter-2.txt, `data/kbd-*.json` |
| `[contrast]` | 2 | sáng FAIL (error 4,13), tối pass | run-kbd-contrast-filter-2.txt, `data/contrast-*.json` |
| `[filter]` | 4 | 4 pass (lần đầu fail do test viết sai chuỗi NFD "nhạp", đã sửa test) | run-filter-2.txt, `data/filter-*.json` |
| `[edge]` | 6 | 6 pass | run-kbd-contrast-filter-edge.txt, run (disabled Copy) |
| Hồi quy `vision-dashboard.spec.ts` | 103 | 103 passed (5,6 phút), 0 fail | run-regression.txt |
| `npm test` | 287 | 287 pass, 0 fail, 0 skipped | run-npm-test.txt |
| `tsc --noEmit` / `eslint .` | | exit 0 / exit 0, không in gì | run-tsc.txt, run-eslint.txt |
| `hgraph check` | | "11 graph, 767 file source / Không có vấn đề.", exit 0 | |

Tổng case của spec QA: 58 (57 pass, 1 fail = contrast sáng, lỗi sản phẩm). Hai case kbd và filter fail ở lần chạy đầu vì lỗi của test, đã sửa và chạy lại pass.

## Số đo chính

- Đếm 60 s, tab Log mở, phiên đang chạy: lần bắt đầu tại t = 0, 15, 30, 45, 60 s (5 request kể cả lần mở), khoảng cách 15 000 ms mỗi lần, maxInflight 1, `after` = timestamp dòng cuối.
- Tab chưa mở: 0 request qua cả route lẫn fetch, cả khi Technical details đã mở, 2 x 60 s.
- Ẩn document 60 s: 0 request thêm; trở lại: 1 request bù ngay; chuyển sang tab Progress 60 s: 0 thêm.
- Phiên chuyển sang xong: 1 request cuối đúng 8 000 ms sau khi thấy dừng, sau đó 0 request trong 60 s.
- Rời trang (điều hướng phía client sang /projects): 0 request thêm trong 60 s.
- Phản hồi giữ 20 s: 1 request trong lúc chờ, các lần bắt đầu cách nhau 21,0 / 15,0 / 15,0 s.
- Timeline khi đứng ở tab Log: 3 mẫu lệch pha, trễ 3,75 / 2,25 / 0,75 s (≤ chu kỳ poll 5 s); đối chứng tab Progress cho đúng cùng số đo.
- Contrast (ngưỡng 4,5): xem bảng trong qa-r1.md. Chỉ nhãn "error" ở sáng: 4,13.
- 1 000 dòng ở 400 px: dựng và lọc xong trong vài giây (`data/edge-1000-lines.json`), không tràn ngang.

## Chưa kiểm được

Xem qa-r1.md mục "Chưa kiểm được".

## Vòng 2 (kiểm lại sau sửa F-1, 2026-12-18)

Bản sửa: `apps/dashboard/app/components/log-panel.tsx:29,43` (`levelLabelText`, error sáng dùng `text-red-700`, tối giữ `dark:text-destructive`). Môi trường như vòng 1 (Chromium Playwright, `next dev` cổng 3108 do Playwright mở/đóng, upstream chết, mock trong trình duyệt). Sau chạy: không còn LISTEN 3108. Dữ liệu vòng 1 không bị ghi đè; số đo vòng 2 có hậu tố `-r2`.

| Hạng mục | Kết quả | Bằng chứng |
|---|---|---|
| Contrast nhãn level, sáng, 4 mức | error 5,49 (vòng 1: 4,13); warn 13,85; info 14,23; debug 5,38. Tất cả >= 4,5 | `data/contrast-light-r2.json` |
| Contrast nhãn level, tối, 4 mức | error 4,59; warn 6,76; info 13,85; debug 5,84. Tất cả >= 4,5 (không đổi so với vòng 1) | `data/contrast-dark-r2.json` |
| Contrast mọi phần khác (time/service/message) | min toàn bộ hàng: sáng 5,38, tối 4,59 | như trên |
| Ảnh sáng 400 px "có dòng" (thấy nhãn Error màu đỏ đậm, đọc rõ) và "503" | đã xem bằng Read | `light-400-lines-r2.png`, `light-400-503-r2.png` |
| Spec QA phase 5 (58 case) | 58 pass, 0 fail (48 + 10 hai lệnh) | `run-r2-shots-contrast-filter-kinds-edge.txt`, `run-r2-count-timeline-kbd.txt` |
| `vision-dashboard.spec.ts` với `--grep-invert "QA phase 15"` | 103 passed, 0 fail (5,2 phút) | `run-r2-regression.txt` |
| `hgraph check` (không --changed) | "11 graph, 767 file source / Không có vấn đề.", exit 0 | chạy trực tiếp |

Ghi chú:
- Số đo thật của error sáng là 5,49 (chữ rgb(193,0,7) trên nền rgb(252,233,233)), thấp hơn 5,54 mà dev tính tay từ giá trị sRGB hex của red-700 (trình duyệt hiển thị màu oklch hơi khác); vẫn >= 4,5 nên PASS. Số đo của trình duyệt là số có giá trị.
- Ảnh "503" chỉ có khung lỗi + Retry, không có dòng log nên không có nhãn level; nhãn error được xác nhận trên ảnh "có dòng" (hai dòng Error: vision.fatal) và trên số đo.
- `hgraph check --changed` báo `uncovered-changed` cho 20 file đã theo dõi nhưng chưa commit (thay đổi từ các phase trước và spec QA; không có `log-panel.tsx`, không có file mới do bản sửa này). Đây là false positive đã biết của `--changed` trên cây bẩn; `hgraph check` đầy đủ sạch. Bản sửa không thêm/xoá file hay import.

Còn lại (ghi nhận, không chặn, nợ UX): ở 768 px lưới 5 cột chỉ còn khoảng 80 px cho cột message (F-2, `log-panel.tsx:39`); dev chưa sửa, cần xem xét sau.

QA VERDICT: PASS
