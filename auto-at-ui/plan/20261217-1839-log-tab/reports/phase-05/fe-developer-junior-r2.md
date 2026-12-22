STATUS: DONE

# Sửa F-1 (contrast nhãn level "error", chế độ sáng) — phase 5, vòng 2

CONTEXT_CHECK
- conventions: docs/code-standards.md (chỉ là chỉ mục) -> AGENTS.md (đã đọc; không có luật riêng về CSS/UI, mục prompt/Python không liên quan)
- graphs: vision-dashboard (log-panel.tsx và status-badge.tsx đều thuộc graph này; status-badge.tsx cũng thuộc checklist-dashboard)
- blast radius: 22 file phụ thuộc (hgraph brief, depth 2). Không đụng file nào ngoài log-panel.tsx.

## Thay đổi

Chỉ một file: `apps/dashboard/app/components/log-panel.tsx`.

1. Thêm hằng số (dòng 28-29):
   `const levelLabelText: Partial<Record<LogLevel, string>> = { error: "text-red-700 dark:text-destructive" };`
   kèm một dòng chú thích lý do.
2. Dòng render `StatusBadge` trong `LogRow`: `className="justify-self-start"` -> `className={cn("justify-self-start", levelLabelText[level])}`. `cn` đã được import sẵn.

Không đổi: `status-badge.tsx`, spec Playwright, `benchmark/vision/codex/manifest.json`, các file khác. Không thêm import mới, không đổi hành vi.

Lý do thiết kế: `cn` dùng `twMerge`, nên `text-red-700` (không có variant) ghi đè `text-destructive` của tone `danger` ở chế độ sáng; `dark:text-destructive` giữ đúng token cũ ở chế độ tối (tối đa 4,59:1 như QA đo). Cùng kiểu với convention `dark:text-warning` đang dùng trong `status-badge.tsx:12`. Tailwind v4 của repo vẫn có bảng màu mặc định (`globals.css` không có `--color-*: initial`).

## Tính tương phản (công thức WCAG 2.x: L = 0,2126R + 0,7152G + 0,0722B với R/G/B đã tuyến tính hoá; tỉ lệ = (L_sáng + 0,05)/(L_tối + 0,05))

Nền badge sáng: rgb(252,233,233) (đo của QA, tương đương destructive 10% trên thẻ trắng).

| Màu chữ | Giá trị | Tỉ lệ trên (252,233,233) |
|---|---|---|
| Hiện tại (token destructive) | rgb(220,38,40) | 4,13 (khớp số QA, FAIL) |
| text-red-700 (dùng) | rgb(185,28,28) | **5,54** (PASS) |
| text-red-800 (phương án dự phòng) | rgb(153,27,27) | 7,11 |

Các mức khác, tính lại bằng cùng công thức từ `contrast-light.json` / `contrast-dark.json` (không đổi code, chỉ để xác nhận không cần sửa):

| Mức | Sáng | Tối |
|---|---|---|
| error | 5,54 (sau sửa; trước 4,13) | 4,59 (không đổi, dùng token destructive) |
| warn | 13,85 | 6,76 |
| info | 14,23 | 13,85 |
| debug | 5,38 | 5,84 |

Tất cả đều >= 4,5:1 sau sửa. Chỉ có error sáng cần sửa. Chế độ tối không đổi (class `dark:` giữ nguyên token cũ).

Lưu ý: tôi chưa tự kiểm bằng browser, nên không khẳng định ảnh đã đổi màu đúng trên màn hình. QA chạy lại Playwright để xác nhận computed style.

## Kiểm tra (output thật)

- `npm test` (apps/dashboard): tests 287, pass 287, fail 0, skipped 0, exit 0.
- `npx tsc --noEmit`: exit 0, không output.
- `npx eslint .`: exit 0, không output.
- `hgraph check` (auto-at-ui, exit code trực tiếp, không pipe, không --changed):
  ```
  hgraph check — 11 graph, 767 file source
  ✔ Không có vấn đề.
  ```
  exit=0.

## GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import.
- file mới đã đưa vào graph: không có
- hgraph check --changed: không chạy (theo yêu cầu prompt dùng `hgraph check` không --changed)

## Ngoài phạm vi (không làm)
- F-2 (cột message ép hẹp ở 768 px, `log-panel.tsx:39`) chưa sửa: QA ghi là nhẹ, không chặn, và prompt chỉ yêu cầu sửa contrast.
