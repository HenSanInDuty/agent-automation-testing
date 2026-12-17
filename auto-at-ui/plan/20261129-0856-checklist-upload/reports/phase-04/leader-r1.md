STATUS: PASS

# Phase 4 — leader r1

VERDICT: PASS
CONVENTION: AGENTS.md + docs/code-standards.md (mục lục, không có luật FE riêng) — khớp; so thêm với pattern projects/page.tsx, *-model.ts + node --test.
GRAPH: `hgraph check --changed` chỉ báo `[uncovered-changed]` (file dashboard/worker mới, được phép; graph checklist-dashboard lập ở phase 11), không drift/stale-file. File mới đã vào graph: không (chấp nhận theo prompt).

## BLOCKING
Không có.

## Đối chiếu
1. Client khớp bảng API plan: đủ 14 dòng (uploads, delete, create, list, get, rows, analysis POST/GET, PUT rows, resolve POST/GET, decision, runs, results, export) tại `checklist-api.ts:11-26`; Idempotency-Key ở analysis/resolve/runs; `accept_text_transfer: true` cứng. Kiểu phase 5-7 là phỏng đoán, khớp bảng plan.
2. Upload không gắn JSON: `api-client.ts:19` bỏ Content-Type khi `body instanceof FormData`; r2 xác nhận trình duyệt gửi `multipart/form-data; boundary=`; spec kiểm `contentType`. Caller cũ không đổi (tham số thứ 4 của `ControlPlaneError` tuỳ chọn; `detail` chỉ thêm); test dashboard 92/92 gồm cả test cũ.
3. Mã lỗi: 404/413/422+reject_reason/409+code/5xx/mất kết nối đều có lời (`checklist-model.ts` `describeError`), spec phủ.
4. Model map cột: item/content/result_desktop/result_mobile bắt buộc, không trùng cột (`columnProblems`), cột 0-based, `header_row` lấy nguyên từ preview của server (1-based, khớp `ColumnMap` contract `checklist.py:46` ge=1); `page/area/label` null khi không dùng (contract cho phép). Server vẫn kiểm lại. r2 tạo checklist thật 201 qua :3000.
5. Component sẵn có (DataTable, Dialog, NativeSelect, Input, Alert, Spinner, states, StatusBadge). A11y: mỗi select/input có Label + aria-describedby, `aria-invalid`, `role=alert`; spec kiểm 8 combobox có accessible name và Tab 25 lần không rời dialog (Radix).
6. Trạng thái: loading, rỗng (không project, không checklist), lỗi, 404 "Not available", sheet rỗng chặn nút tạo.
7. `router.push('/checklists/{id}')` khi trang chưa có (phase 8): chấp nhận, không cần fallback — checklist đã tạo xong, 404 tạm thời tới phase 8; đã nêu trong báo cáo dev. Link trong bảng danh sách cũng tới URL đó (cùng lý do).
8. Ngưỡng 5 MiB: `checklist-model.ts` `5 * 1024 * 1024` = `config.py:148` (`5 * 1024 * 1024`); đúng ngưỡng cho qua (`>` chứ không `>=`); server vẫn giữ 413. Hard-code hai nơi, đã ghi nhận ở báo cáo junior.
9. Spec: `test.skip(!dashboard)` có điều kiện theo env, theo khuôn spec sẵn có của repo; chạy với env thật 23 chạy / 0 bỏ qua (r2); mỗi test tự `open` với state mới nên không phụ thuộc thứ tự.
10. Scope: file đổi đều nằm trong "File liên quan" (dashboard: api-client, app-shell*, checklist-*, checklists/*; worker: 2 file mới). Không dependency mới. CRLF: file đã có là CRLF trong working tree; dùng `git diff --ignore-cr-at-eol`, diff nhỏ như báo cáo.

## Ponytail
Không có `delete:`/`yagni:`/`stdlib:`/`native:` đáng chặn; không dependency mới.
- `checklist-model.ts` (`isTooLarge`): shrink: tham số `maxBytes` mặc định chỉ để test. Bỏ tham số, so với hằng trực tiếp.
- `checklist-api.ts:19-26`: shrink: các hàm phase 5-7 chưa có caller (plan yêu cầu viết sẵn, nên giữ).

## OPTIONAL / lưu ý cho QA
- Ca spec thứ 24 (file > 5 MB bị chặn ở trình duyệt, junior r1) và test `isTooLarge` mới chưa chạy trên dashboard thật; `app` image :3000 cần rebuild. Tôi chỉ xác nhận tsc/eslint qua; QA chạy lại spec, kỳ vọng 24/0.
- Báo cáo r2 còn mở: 500 ngẫu nhiên khi file > trần đi qua proxy (backend đóng kết nối sớm). Dashboard nay chặn ở trình duyệt nên người dùng không gặp; gọi thẳng API vẫn còn, ngoài phạm vi phase 4.
- CORS backend thiếu DELETE (chỉ ảnh hưởng gọi thẳng :7000), ngoài phạm vi.

## EVIDENCE
- `node --experimental-strip-types --test` (apps/dashboard): tests 92, pass 92, fail 0, skipped 0.
- `tsc --noEmit` dashboard exit 0; workers/playwright exit 0.
- eslint dashboard `.` exit 0; eslint spec + fixture exit 0.
- `hgraph check --changed`: chỉ `uncovered-changed`.
- Không chạy Playwright (cần dashboard rebuild).
