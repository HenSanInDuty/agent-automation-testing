STATUS: PASS

VERDICT: PASS
CONVENTION: docs/code-standards.md (index of AGENTS.md; has no dashboard rules) — khớp; so với pattern lân cận (words trong checklist-words.ts, luật thuần trong *-model.ts) và design/decisions.md: khớp. Dùng fieldset/legend/radio gốc + Input type=search, không combobox, không thêm dependency (package.json không đổi).
GRAPH: `hgraph check --changed` exit 1, chỉ có lỗi uncovered-changed giả đã biết (file tracked chưa commit của phase trước); element-picker/element-crop không nằm trong danh sách (grep 0); 3 file mới đã vào checklist-dashboard (66 file).

BLOCKING: không có.

Kiểm theo các điểm được dặn:
- CRLF/LF: git diff --stat theo từng file là 958+/360- trên 24 file (không phải diff cả file); cảnh báo "LF will be replaced by CRLF" là autocrlf của repo, không phải đổi cuối dòng. Không có file nào bị viết lại toàn bộ.
- getPageMap nối ở [id]/page.tsx:176 (ngoài danh sách file nhưng cần thiết, dev đã nêu): đọc một lần theo scanned_at, chỉ khi hasPageMap; lỗi thì null. OK.
- GET /analysis đọc thêm ở approved (page.tsx:117): đã nêu trong Deviations, không đổi contract, hợp lý để bảng giữ ảnh.
- D16: bộ chọn disabled={!editable} chỉ hiện phần tử đã chọn + ảnh, không ô tìm; test "a person who may not edit..." (element-picker.tsx, spec :528). Lưu qua PUT /rows hiện có, không route mới.
- Không gọi route tìm khi chọn: spec :423 khẳng định resolveRequests rỗng + checklist ở resolved; withPicked/withTarget xoá/đặt element đúng (review-model.ts withTarget, withPicked).
- alt mọi ảnh: ImageButton luôn truyền alt/largeAlt; spec :345 kiểm tất cả img có alt; ảnh lỗi thành tên phần tử (element-crop.tsx fallback).
- Bàn phím: native radio; test :559.
- Scope: các file phase khác trong git status (upload-dialog, plan-dialog, checklist-storage, backend...) là phần của phase trước, không tách được từ diff nhưng không thấy dấu hiệu phase 8 đụng `Setting` (phase 09) hay checkKindSpec.

OPTIONAL:
- screenshot-dialog.tsx ImageButton: `failed` không reset khi `src` đổi (sau lưu ảnh cắt đổi artifact thì vẫn hiện chữ). Nếu cần, thêm key={src} ở chỗ gọi. Không chặn.
- row-sheet.tsx ElementFields: `picks` + `key={picks}` để remount HandFields là mẹo; chấp nhận được, đã chú thích.
- checklist-scan-model.ts bindingOf trả "unbound" khi mọi target đã có element nhưng chưa có resolve scan: hiếm, backend luôn trả resolve sau khi lưu.

OVER-ENGINEERING (ponytail-review):
- element-crop.tsx:1: shrink — file riêng hợp lý (3 nơi dùng: bảng, bộ chọn, Found), dev đã nêu lý do theo yêu cầu phase. Ghi chú, không chặn.
- checklist-review-model.ts attentionItems/planCounts/...: shrink — tham số `map = false` rải qua 6 hàm; có thể gom về một ngữ cảnh nhưng giữ tương thích test cũ. Ghi chú.
- Không có delete/yagni/stdlib/native, không có dependency mới.

EVIDENCE:
- npm test (apps/dashboard): tests 354, pass 354, fail 0.
- npm run typecheck: tsc --noEmit exit 0.
- npm run lint: eslint . không lỗi.
- hgraph check --changed: exit 1, chỉ false positive đã biết (xem trên).
- Không tự chạy Playwright (dev báo: 90+91 passed, nhóm mới 34 passed, upload 60 passed); ảnh chụp có trong screens/ (review-table, row-picker, row-picker-locked, 1280 và 390). Ảnh row-picker dev chưa tự xem sau lần sửa cuối: QA nên xem; ảnh cắt thật (octet-stream, cao 64px) để phase 10.
