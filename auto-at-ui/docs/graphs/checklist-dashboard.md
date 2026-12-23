---
graph: checklist-dashboard
feature: "Dashboard chạy test theo checklist xlsx/csv: tải lên, map cột, xem bảng, duyệt, kết quả (ADR-049)"
owner: fe
entrypoints:
  - apps/dashboard/app/checklists/page.tsx
  - apps/dashboard/app/checklists/[id]/page.tsx
conventions:
  - docs/code-standards.md
db: []
related_graphs:
  - checklist-upload
  - vision-dashboard
files:
  - path: apps/dashboard/app/api-client.ts
    role: other
  - path: apps/dashboard/app/checklist-agent-rule.test.ts
    role: test
  - path: apps/dashboard/app/checklist-api.ts
    role: other
  - path: apps/dashboard/app/checklist-focus.test.ts
    role: test
  - path: apps/dashboard/app/checklist-focus.ts
    role: other
  - path: apps/dashboard/app/checklist-leave.ts
    role: other
  - path: apps/dashboard/app/checklist-model.test.ts
    role: test
  - path: apps/dashboard/app/checklist-model.ts
    role: model
  - path: apps/dashboard/app/checklist-multitarget.test.ts
    role: test
  - path: apps/dashboard/app/checklist-pageread.test.ts
    role: test
  - path: apps/dashboard/app/checklist-replan.test.ts
    role: test
  - path: apps/dashboard/app/checklist-results.test.ts
    role: test
  - path: apps/dashboard/app/checklist-review-model.test.ts
    role: test
  - path: apps/dashboard/app/checklist-review-model.ts
    role: model
  - path: apps/dashboard/app/checklist-review-rules.test.ts
    role: test
  - path: apps/dashboard/app/checklist-second-person.test.ts
    role: test
  - path: apps/dashboard/app/checklist-storage.test.ts
    role: test
  - path: apps/dashboard/app/checklist-storage.ts
    role: other
  - path: apps/dashboard/app/checklist-types.ts
    role: other
  - path: apps/dashboard/app/checklist-words.ts
    role: other
  - path: apps/dashboard/app/checklists/[id]/page.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/approve-dialog.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/bulk-bar.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/file-preview.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/hinted-checkbox.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/journey.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/map-columns.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/next-step-card.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/plan-dialog.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/plan-overview.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/plan-tab.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/result-matrix.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/results-tab.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/review-table.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/row-sheet.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/screenshot-dialog.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/tri-checkbox.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/unsaved-bar.tsx
    role: other
  - path: apps/dashboard/app/checklists/_components/upload-dialog.tsx
    role: other
  - path: apps/dashboard/app/checklists/page.tsx
    role: other
  - path: apps/dashboard/app/components/agent-ui.tsx
    role: ui
  - path: apps/dashboard/app/components/confirm-dialog-model.ts
    role: model
  - path: apps/dashboard/app/components/confirm-dialog.tsx
    role: ui
  - path: apps/dashboard/app/components/data-table-rows.ts
    role: ui
  - path: apps/dashboard/app/components/data-table.test.ts
    role: test
  - path: apps/dashboard/app/components/data-table.tsx
    role: ui
  - path: apps/dashboard/app/components/page-header.tsx
    role: ui
  - path: apps/dashboard/app/components/section.tsx
    role: ui
  - path: apps/dashboard/app/components/state-model.ts
    role: model
  - path: apps/dashboard/app/components/states.tsx
    role: ui
  - path: apps/dashboard/app/components/status-badge.tsx
    role: ui
  - path: apps/dashboard/app/components/status-model.ts
    role: model
  - path: apps/dashboard/app/generation-api.ts
    role: other
  - path: apps/dashboard/app/generation-types.ts
    role: other
  - path: apps/dashboard/app/run-api.ts
    role: other
  - path: workers/playwright/src/checklist-dashboard.spec.ts
    role: test
  - path: workers/playwright/src/checklist-phase10-qa.spec.ts
    role: test
  - path: workers/playwright/src/checklist-spec-corpus.spec.ts
    role: test
  - path: workers/playwright/src/checklist-upload-qa.spec.ts
    role: test
  - path: workers/playwright/src/checklist-upload.spec.ts
    role: test
  - path: workers/playwright/src/fixtures/checklist-api-mock.ts
    role: job
updated: 2026-12-23
generated_by: hgraph 1.0.0
---

# Dashboard chạy test theo checklist xlsx/csv: tải lên, map cột, xem bảng, duyệt, kết quả (ADR-049)

## Chức năng này làm gì

Người dùng (contributor tải lên, reviewer khác duyệt) làm việc với một checklist xlsx/csv trên dashboard: `/checklists` liệt kê và mở hộp tải lên (chọn file, map cột, URL đích); `/checklists/[id]` đi tiếp theo `state` của checklist: `parsed` -> phân tích bằng Claude (hộp xác nhận consent) -> `analyzed` (bảng dòng, sửa lớp/tham số, lưu) -> resolve phần tử -> `resolved` -> duyệt (hộp tóm tắt, gửi `plan_hash`) -> `approved` -> chạy desktop + mobile -> ma trận kết quả bảy trạng thái và tải xlsx đã điền. Dashboard không tự quyết kết quả: chỉ hiển thị và gửi quyết định lên control plane (graph `checklist-upload`).

## Vì sao các file này ảnh hưởng lẫn nhau

`checklist-types.ts` là kiểu của contract API (phản chiếu `contracts/checklist*.py` của graph `checklist-upload`); `checklist-api.ts` gọi qua `api-client.ts`; `checklist-model.ts` (phase 4: parse/map cột/kiểm file) và `checklist-review-model.ts` (phase 8: lọc, diff, điều kiện nút, thông báo từng mã 409, tóm tắt duyệt, nhãn bảy trạng thái) là hàm thuần có unit test, dùng chung cho `page.tsx` và các component trong `checklists/_components/`. Từ bản làm lại UX (plan `20261201-2152-checklist-ux`): mọi câu chữ người dùng thấy nằm trong `checklist-words.ts` (spec UI so khớp từng chuỗi, đổi một câu là đổi spec); `checklist-storage.ts` giữ dấu "tìm phần tử sau khi lập kế hoạch" trong `sessionStorage` (hết hạn sau 30 phút, chỉ đúng người yêu cầu; quy tắc an toàn: mở trang không bao giờ tự POST, chỉ một dấu hợp lệ mới tự bắt đầu tìm phần tử); `checklist-focus.ts` và `checklist-leave.ts` là hàm thuần cho trả focus và hộp hỏi khi rời trang. Trang `[id]/page.tsx` ghép các component `next-step-card`, `journey`, `plan-tab`, `results-tab`, `approve-dialog`, `plan-dialog`, `unsaved-bar`... Đổi một mã lỗi hay trường ở backend là đổi `checklist-types.ts`, `checklist-review-model.ts` (bảng mã 409), và `fixtures/checklist-api-mock.ts` (API giả mà mọi spec UI dùng); hỏng một trong ba là spec UI hỏng. Các component dùng chung (`data-table`, `states`, `status-badge`, `confirm-dialog`, `section`, `page-header`) cũng nằm trong `vision-dashboard`: đổi chúng phải chạy cả hai nhóm spec. Các file checklist đã chuyển hẳn từ `vision-dashboard` sang graph này (phase 11) để mỗi file có một chủ; chỉ file dùng chung mới nằm ở cả hai graph.

## Chạm vào đây thì phải kiểm tra thêm

- Backend: graph `checklist-upload` (routes `checklists.py`, `checklist_analysis.py`, `checklist_resolve.py`, `checklist_runs.py`, `checklist_export.py`): mã 409/422, `plan_hash`, hình dạng `GET /results`.
- Spec UI dùng API giả và dựng `next dev` qua `webServer` (không có config trong repo): phải chạy `checklist-dashboard.spec.ts` + `checklist-upload.spec.ts` sau mỗi sửa; `checklist-spec-corpus.spec.ts` và `checklist-phase10-qa.spec.ts` không dựng UI: chúng chạy `assertAllowedGeneratedSource` (`contract.ts`) trên mã spec do backend sinh ra (kho `packages/contracts/fixtures/checklist-specs/`, thư mục `.pytest-artifacts/phase-10/sources/`).
- `apps/dashboard/app/components/app-shell*` (mục điều hướng Checklists) và `vision-dashboard` (component chung).
- Bố cục 1280x720 và 390x844: `document.documentElement.scrollWidth` không vượt bề rộng viewport ở mọi bước (acceptance 9).

<!-- hgraph:begin auto -->

## Quan hệ file — hgraph tự sinh, ĐỪNG sửa tay

Cập nhật: 2026-12-23 · `hgraph sync checklist-dashboard --apply` để tạo lại.

| File | Vai trò | Import (trong graph) | Bị import bởi (trong graph) |
|---|---|---|---|
| `apps/dashboard/app/api-client.ts` | other | — | `apps/dashboard/app/checklist-api.ts`<br>`apps/dashboard/app/checklist-model.test.ts`<br>`apps/dashboard/app/checklist-results.test.ts`<br>`apps/dashboard/app/checklist-review-model.test.ts`<br>`apps/dashboard/app/checklists/_components/screenshot-dialog.tsx`<br>`apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/run-api.ts` |
| `apps/dashboard/app/checklist-agent-rule.test.ts` | test | `apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | — |
| `apps/dashboard/app/checklist-api.ts` | other | `apps/dashboard/app/api-client.ts`<br>`apps/dashboard/app/checklist-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | `apps/dashboard/app/checklist-pageread.test.ts`<br>`apps/dashboard/app/checklist-model.test.ts`<br>`apps/dashboard/app/checklists/[id]/page.tsx`<br>`apps/dashboard/app/checklists/_components/upload-dialog.tsx`<br>`apps/dashboard/app/checklists/page.tsx` |
| `apps/dashboard/app/checklist-focus.test.ts` | test | `apps/dashboard/app/checklist-focus.ts`<br>`apps/dashboard/app/checklist-leave.ts`<br>`apps/dashboard/app/checklist-model.ts` | — |
| `apps/dashboard/app/checklist-focus.ts` | other | — | `apps/dashboard/app/checklist-focus.test.ts`<br>`apps/dashboard/app/checklists/_components/approve-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/plan-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/row-sheet.tsx`<br>`apps/dashboard/app/checklists/_components/screenshot-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/upload-dialog.tsx` |
| `apps/dashboard/app/checklist-leave.ts` | other | — | `apps/dashboard/app/checklist-focus.test.ts`<br>`apps/dashboard/app/checklists/[id]/page.tsx` |
| `apps/dashboard/app/checklist-model.test.ts` | test | `apps/dashboard/app/api-client.ts`<br>`apps/dashboard/app/checklist-api.ts`<br>`apps/dashboard/app/checklist-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | — |
| `apps/dashboard/app/checklist-model.ts` | model | `apps/dashboard/app/checklist-types.ts` | `apps/dashboard/app/checklist-api.ts`<br>`apps/dashboard/app/checklist-focus.test.ts`<br>`apps/dashboard/app/checklist-model.test.ts`<br>`apps/dashboard/app/checklist-results.test.ts`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-second-person.test.ts`<br>`apps/dashboard/app/checklist-words.ts`<br>`apps/dashboard/app/checklists/_components/map-columns.tsx`<br>`apps/dashboard/app/checklists/_components/upload-dialog.tsx`<br>`apps/dashboard/app/checklists/page.tsx` |
| `apps/dashboard/app/checklist-multitarget.test.ts` | test | `apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | — |
| `apps/dashboard/app/checklist-pageread.test.ts` | test | `apps/dashboard/app/checklist-api.ts`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | — |
| `apps/dashboard/app/checklist-replan.test.ts` | test | `apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | — |
| `apps/dashboard/app/checklist-results.test.ts` | test | `apps/dashboard/app/api-client.ts`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | — |
| `apps/dashboard/app/checklist-review-model.test.ts` | test | `apps/dashboard/app/api-client.ts`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | — |
| `apps/dashboard/app/checklist-review-model.ts` | model | `apps/dashboard/app/checklist-model.ts`<br>`apps/dashboard/app/checklist-words.ts`<br>`apps/dashboard/app/checklist-types.ts`<br>`apps/dashboard/app/generation-types.ts` | `apps/dashboard/app/checklist-pageread.test.ts`<br>`apps/dashboard/app/checklist-agent-rule.test.ts`<br>`apps/dashboard/app/checklist-multitarget.test.ts`<br>`apps/dashboard/app/checklist-replan.test.ts`<br>`apps/dashboard/app/checklist-results.test.ts`<br>`apps/dashboard/app/checklist-review-model.test.ts`<br>`apps/dashboard/app/checklist-review-rules.test.ts`<br>`apps/dashboard/app/checklist-second-person.test.ts`<br>`apps/dashboard/app/checklists/[id]/page.tsx`<br>`apps/dashboard/app/checklists/_components/approve-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/bulk-bar.tsx`<br>`apps/dashboard/app/checklists/_components/file-preview.tsx`<br>`apps/dashboard/app/checklists/_components/journey.tsx`<br>`apps/dashboard/app/checklists/_components/next-step-card.tsx`<br>`apps/dashboard/app/checklists/_components/plan-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/plan-overview.tsx`<br>`apps/dashboard/app/checklists/_components/plan-tab.tsx`<br>`apps/dashboard/app/checklists/_components/result-matrix.tsx`<br>`apps/dashboard/app/checklists/_components/results-tab.tsx`<br>`apps/dashboard/app/checklists/_components/review-table.tsx`<br>`apps/dashboard/app/checklists/_components/row-sheet.tsx`<br>`apps/dashboard/app/checklists/_components/screenshot-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/unsaved-bar.tsx`<br>`apps/dashboard/app/checklists/_components/upload-dialog.tsx`<br>`apps/dashboard/app/checklists/page.tsx` |
| `apps/dashboard/app/checklist-review-rules.test.ts` | test | `apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts`<br>`apps/dashboard/app/generation-types.ts` | — |
| `apps/dashboard/app/checklist-second-person.test.ts` | test | `apps/dashboard/app/checklist-model.ts`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | — |
| `apps/dashboard/app/checklist-storage.test.ts` | test | `apps/dashboard/app/checklist-storage.ts` | — |
| `apps/dashboard/app/checklist-storage.ts` | other | — | `apps/dashboard/app/checklist-storage.test.ts`<br>`apps/dashboard/app/checklists/[id]/page.tsx`<br>`apps/dashboard/app/checklists/_components/upload-dialog.tsx`<br>`apps/dashboard/app/checklists/page.tsx` |
| `apps/dashboard/app/checklist-types.ts` | other | — | `apps/dashboard/app/checklist-pageread.test.ts`<br>`apps/dashboard/app/checklist-agent-rule.test.ts`<br>`apps/dashboard/app/checklist-api.ts`<br>`apps/dashboard/app/checklist-model.test.ts`<br>`apps/dashboard/app/checklist-model.ts`<br>`apps/dashboard/app/checklist-multitarget.test.ts`<br>`apps/dashboard/app/checklist-replan.test.ts`<br>`apps/dashboard/app/checklist-results.test.ts`<br>`apps/dashboard/app/checklist-review-model.test.ts`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-review-rules.test.ts`<br>`apps/dashboard/app/checklist-second-person.test.ts`<br>`apps/dashboard/app/checklist-words.ts`<br>`apps/dashboard/app/checklists/[id]/page.tsx`<br>`apps/dashboard/app/checklists/_components/bulk-bar.tsx`<br>`apps/dashboard/app/checklists/_components/file-preview.tsx`<br>`apps/dashboard/app/checklists/_components/map-columns.tsx`<br>`apps/dashboard/app/checklists/_components/plan-overview.tsx`<br>`apps/dashboard/app/checklists/_components/plan-tab.tsx`<br>`apps/dashboard/app/checklists/_components/result-matrix.tsx`<br>`apps/dashboard/app/checklists/_components/results-tab.tsx`<br>`apps/dashboard/app/checklists/_components/review-table.tsx`<br>`apps/dashboard/app/checklists/_components/row-sheet.tsx`<br>`apps/dashboard/app/checklists/_components/screenshot-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/upload-dialog.tsx`<br>`apps/dashboard/app/checklists/page.tsx`<br>`workers/playwright/src/checklist-dashboard.spec.ts`<br>`workers/playwright/src/fixtures/checklist-api-mock.ts` |
| `apps/dashboard/app/checklist-words.ts` | other | `apps/dashboard/app/checklist-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | `apps/dashboard/app/checklist-review-model.ts` |
| `apps/dashboard/app/checklists/[id]/page.tsx` | other | `apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/confirm-dialog.tsx`<br>`apps/dashboard/app/components/page-header.tsx`<br>`apps/dashboard/app/components/states.tsx`<br>`apps/dashboard/app/components/status-badge.tsx`<br>`apps/dashboard/app/checklist-api.ts`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-leave.ts`<br>`apps/dashboard/app/checklist-storage.ts`<br>`apps/dashboard/app/checklist-types.ts`<br>`apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/checklists/_components/approve-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/file-preview.tsx`<br>`apps/dashboard/app/checklists/_components/journey.tsx`<br>`apps/dashboard/app/checklists/_components/next-step-card.tsx`<br>`apps/dashboard/app/checklists/_components/plan-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/plan-tab.tsx`<br>`apps/dashboard/app/checklists/_components/results-tab.tsx`<br>`apps/dashboard/app/checklists/_components/row-sheet.tsx`<br>`apps/dashboard/app/checklists/_components/unsaved-bar.tsx` | — |
| `apps/dashboard/app/checklists/_components/approve-dialog.tsx` | other | `apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/confirm-dialog-model.ts`<br>`apps/dashboard/app/checklist-focus.ts`<br>`apps/dashboard/app/checklist-review-model.ts` | `apps/dashboard/app/checklists/[id]/page.tsx` |
| `apps/dashboard/app/checklists/_components/bulk-bar.tsx` | other | `apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/checklists/_components/tri-checkbox.tsx`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | `apps/dashboard/app/checklists/_components/plan-tab.tsx` |
| `apps/dashboard/app/checklists/_components/file-preview.tsx` | other | `apps/dashboard/app/components/data-table.tsx`<br>`apps/dashboard/app/components/section.tsx`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | `apps/dashboard/app/checklists/[id]/page.tsx` |
| `apps/dashboard/app/checklists/_components/hinted-checkbox.tsx` | other | `apps/dashboard/app/components/agent-ui.tsx` | `apps/dashboard/app/checklists/_components/plan-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/upload-dialog.tsx` |
| `apps/dashboard/app/checklists/_components/journey.tsx` | other | `apps/dashboard/app/checklist-review-model.ts` | `apps/dashboard/app/checklists/[id]/page.tsx` |
| `apps/dashboard/app/checklists/_components/map-columns.tsx` | other | `apps/dashboard/app/checklist-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | `apps/dashboard/app/checklists/_components/upload-dialog.tsx` |
| `apps/dashboard/app/checklists/_components/next-step-card.tsx` | other | `apps/dashboard/app/checklist-review-model.ts` | `apps/dashboard/app/checklists/[id]/page.tsx` |
| `apps/dashboard/app/checklists/_components/plan-dialog.tsx` | other | `apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/checklists/_components/hinted-checkbox.tsx`<br>`apps/dashboard/app/components/confirm-dialog-model.ts`<br>`apps/dashboard/app/checklist-focus.ts`<br>`apps/dashboard/app/checklist-review-model.ts` | `apps/dashboard/app/checklists/[id]/page.tsx` |
| `apps/dashboard/app/checklists/_components/plan-overview.tsx` | other | `apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/section.tsx`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | `apps/dashboard/app/checklists/_components/plan-tab.tsx` |
| `apps/dashboard/app/checklists/_components/plan-tab.tsx` | other | `apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/section.tsx`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts`<br>`apps/dashboard/app/checklists/_components/bulk-bar.tsx`<br>`apps/dashboard/app/checklists/_components/plan-overview.tsx`<br>`apps/dashboard/app/checklists/_components/review-table.tsx` | `apps/dashboard/app/checklists/[id]/page.tsx` |
| `apps/dashboard/app/checklists/_components/result-matrix.tsx` | other | `apps/dashboard/app/components/data-table.tsx`<br>`apps/dashboard/app/components/states.tsx`<br>`apps/dashboard/app/components/status-badge.tsx`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts`<br>`apps/dashboard/app/checklists/_components/screenshot-dialog.tsx` | `apps/dashboard/app/checklists/_components/results-tab.tsx` |
| `apps/dashboard/app/checklists/_components/results-tab.tsx` | other | `apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/confirm-dialog.tsx`<br>`apps/dashboard/app/components/states.tsx`<br>`apps/dashboard/app/components/section.tsx`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts`<br>`apps/dashboard/app/checklists/_components/result-matrix.tsx` | `apps/dashboard/app/checklists/[id]/page.tsx` |
| `apps/dashboard/app/checklists/_components/review-table.tsx` | other | `apps/dashboard/app/components/data-table.tsx`<br>`apps/dashboard/app/components/states.tsx`<br>`apps/dashboard/app/components/status-badge.tsx`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | `apps/dashboard/app/checklists/_components/plan-tab.tsx` |
| `apps/dashboard/app/checklists/_components/row-sheet.tsx` | other | `apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/status-badge.tsx`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-focus.ts`<br>`apps/dashboard/app/checklist-types.ts` | `apps/dashboard/app/checklists/[id]/page.tsx` |
| `apps/dashboard/app/checklists/_components/screenshot-dialog.tsx` | other | `apps/dashboard/app/api-client.ts`<br>`apps/dashboard/app/checklist-focus.ts`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-types.ts` | `apps/dashboard/app/checklists/_components/result-matrix.tsx` |
| `apps/dashboard/app/checklists/_components/tri-checkbox.tsx` | other | — | `apps/dashboard/app/checklists/_components/bulk-bar.tsx` |
| `apps/dashboard/app/checklists/_components/unsaved-bar.tsx` | other | `apps/dashboard/app/checklist-review-model.ts` | `apps/dashboard/app/checklists/[id]/page.tsx` |
| `apps/dashboard/app/checklists/_components/upload-dialog.tsx` | other | `apps/dashboard/app/checklist-focus.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/checklists/_components/hinted-checkbox.tsx`<br>`apps/dashboard/app/checklist-api.ts`<br>`apps/dashboard/app/checklist-model.ts`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-storage.ts`<br>`apps/dashboard/app/checklist-types.ts`<br>`apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/checklists/_components/map-columns.tsx` | `apps/dashboard/app/checklists/page.tsx` |
| `apps/dashboard/app/checklists/page.tsx` | other | `apps/dashboard/app/components/data-table.tsx`<br>`apps/dashboard/app/components/page-header.tsx`<br>`apps/dashboard/app/components/states.tsx`<br>`apps/dashboard/app/components/status-badge.tsx`<br>`apps/dashboard/app/checklist-api.ts`<br>`apps/dashboard/app/checklist-model.ts`<br>`apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-storage.ts`<br>`apps/dashboard/app/checklist-types.ts`<br>`apps/dashboard/app/run-api.ts`<br>`apps/dashboard/app/checklists/_components/upload-dialog.tsx` | — |
| `apps/dashboard/app/components/agent-ui.tsx` | ui | — | `apps/dashboard/app/checklists/[id]/page.tsx`<br>`apps/dashboard/app/checklists/_components/approve-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/bulk-bar.tsx`<br>`apps/dashboard/app/checklists/_components/hinted-checkbox.tsx`<br>`apps/dashboard/app/checklists/_components/plan-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/plan-overview.tsx`<br>`apps/dashboard/app/checklists/_components/plan-tab.tsx`<br>`apps/dashboard/app/checklists/_components/results-tab.tsx`<br>`apps/dashboard/app/checklists/_components/row-sheet.tsx`<br>`apps/dashboard/app/checklists/_components/upload-dialog.tsx` |
| `apps/dashboard/app/components/confirm-dialog-model.ts` | model | — | `apps/dashboard/app/checklists/_components/approve-dialog.tsx`<br>`apps/dashboard/app/checklists/_components/plan-dialog.tsx`<br>`apps/dashboard/app/components/confirm-dialog.tsx` |
| `apps/dashboard/app/components/confirm-dialog.tsx` | ui | `apps/dashboard/app/components/confirm-dialog-model.ts` | `apps/dashboard/app/checklists/[id]/page.tsx`<br>`apps/dashboard/app/checklists/_components/results-tab.tsx` |
| `apps/dashboard/app/components/data-table-rows.ts` | ui | — | `apps/dashboard/app/components/data-table.test.ts`<br>`apps/dashboard/app/components/data-table.tsx` |
| `apps/dashboard/app/components/data-table.test.ts` | test | `apps/dashboard/app/components/data-table-rows.ts` | — |
| `apps/dashboard/app/components/data-table.tsx` | ui | `apps/dashboard/app/components/data-table-rows.ts` | `apps/dashboard/app/checklists/_components/file-preview.tsx`<br>`apps/dashboard/app/checklists/_components/result-matrix.tsx`<br>`apps/dashboard/app/checklists/_components/review-table.tsx`<br>`apps/dashboard/app/checklists/page.tsx` |
| `apps/dashboard/app/components/page-header.tsx` | ui | — | `apps/dashboard/app/checklists/[id]/page.tsx`<br>`apps/dashboard/app/checklists/page.tsx` |
| `apps/dashboard/app/components/section.tsx` | ui | — | `apps/dashboard/app/checklists/_components/file-preview.tsx`<br>`apps/dashboard/app/checklists/_components/plan-overview.tsx`<br>`apps/dashboard/app/checklists/_components/plan-tab.tsx`<br>`apps/dashboard/app/checklists/_components/results-tab.tsx` |
| `apps/dashboard/app/components/state-model.ts` | model | — | `apps/dashboard/app/components/states.tsx` |
| `apps/dashboard/app/components/states.tsx` | ui | `apps/dashboard/app/components/state-model.ts` | `apps/dashboard/app/checklists/[id]/page.tsx`<br>`apps/dashboard/app/checklists/_components/result-matrix.tsx`<br>`apps/dashboard/app/checklists/_components/results-tab.tsx`<br>`apps/dashboard/app/checklists/_components/review-table.tsx`<br>`apps/dashboard/app/checklists/page.tsx` |
| `apps/dashboard/app/components/status-badge.tsx` | ui | `apps/dashboard/app/components/status-model.ts` | `apps/dashboard/app/checklists/[id]/page.tsx`<br>`apps/dashboard/app/checklists/_components/result-matrix.tsx`<br>`apps/dashboard/app/checklists/_components/review-table.tsx`<br>`apps/dashboard/app/checklists/_components/row-sheet.tsx`<br>`apps/dashboard/app/checklists/page.tsx` |
| `apps/dashboard/app/components/status-model.ts` | model | — | `apps/dashboard/app/components/status-badge.tsx` |
| `apps/dashboard/app/generation-api.ts` | other | `apps/dashboard/app/api-client.ts`<br>`apps/dashboard/app/generation-types.ts` | `apps/dashboard/app/checklists/[id]/page.tsx`<br>`apps/dashboard/app/checklists/_components/upload-dialog.tsx` |
| `apps/dashboard/app/generation-types.ts` | other | — | `apps/dashboard/app/checklist-review-model.ts`<br>`apps/dashboard/app/checklist-review-rules.test.ts`<br>`apps/dashboard/app/generation-api.ts` |
| `apps/dashboard/app/run-api.ts` | other | `apps/dashboard/app/api-client.ts` | `apps/dashboard/app/checklists/page.tsx` |
| `workers/playwright/src/checklist-dashboard.spec.ts` | test | `apps/dashboard/app/checklist-types.ts`<br>`workers/playwright/src/fixtures/checklist-api-mock.ts` | — |
| `workers/playwright/src/checklist-phase10-qa.spec.ts` | test | — | — |
| `workers/playwright/src/checklist-spec-corpus.spec.ts` | test | — | — |
| `workers/playwright/src/checklist-upload-qa.spec.ts` | test | `workers/playwright/src/fixtures/checklist-api-mock.ts` | — |
| `workers/playwright/src/checklist-upload.spec.ts` | test | `workers/playwright/src/fixtures/checklist-api-mock.ts` | — |
| `workers/playwright/src/fixtures/checklist-api-mock.ts` | job | `apps/dashboard/app/checklist-types.ts` | `workers/playwright/src/checklist-dashboard.spec.ts`<br>`workers/playwright/src/checklist-upload-qa.spec.ts`<br>`workers/playwright/src/checklist-upload.spec.ts` |

### Ranh giới (blast radius ra ngoài graph)

- **File ngoài graph đang gọi vào** (53): `apps/dashboard/app/admin/page.tsx`, `apps/dashboard/app/components/activity-timeline-model.ts`, `apps/dashboard/app/components/activity-timeline.tsx`, `apps/dashboard/app/components/agent-task-draft-model.test.ts`, `apps/dashboard/app/components/agent-task-draft-model.ts`, `apps/dashboard/app/components/agent-task-draft-panel.tsx`, `apps/dashboard/app/components/app-shell.test.ts`, `apps/dashboard/app/components/fixtures/vision-trajectory.ts`, `apps/dashboard/app/components/generation-provider-settings.tsx`, `apps/dashboard/app/components/log-model.test.ts`, `apps/dashboard/app/components/log-model.ts`, `apps/dashboard/app/components/log-panel.tsx`, `apps/dashboard/app/components/vision-click-model.test.ts`, `apps/dashboard/app/components/vision-click-model.ts`, `apps/dashboard/app/components/vision-click-overlay.tsx`, `apps/dashboard/app/components/vision-conclusion.tsx`, `apps/dashboard/app/components/vision-live-screen.tsx`, `apps/dashboard/app/components/vision-locator-catalog.tsx`, `apps/dashboard/app/components/vision-operation-ledger.tsx`, `apps/dashboard/app/components/vision-operation-model.ts`, `apps/dashboard/app/components/vision-page-inventory.tsx`, `apps/dashboard/app/components/vision-progress-timeline-model.test.ts`, `apps/dashboard/app/components/vision-progress-timeline-model.ts`, `apps/dashboard/app/components/vision-progress-timeline.tsx`, `apps/dashboard/app/components/vision-provider-model.test.ts`, `apps/dashboard/app/components/vision-provider-model.ts`, `apps/dashboard/app/components/vision-provider-settings.tsx`, `apps/dashboard/app/components/vision-replay-model.ts`, `apps/dashboard/app/components/vision-result-summary.tsx`, `apps/dashboard/app/components/vision-session-detail.tsx`, `apps/dashboard/app/components/vision-task-assessment-model.test.ts`, `apps/dashboard/app/components/vision-task-assessment-model.ts`, `apps/dashboard/app/components/vision-task-assessment.tsx`, `apps/dashboard/app/components/vision-trajectory.tsx`, `apps/dashboard/app/generation-api.test.ts`, `apps/dashboard/app/generation-dashboard.tsx`, `apps/dashboard/app/generation-polling.ts`, `apps/dashboard/app/page.tsx`, `apps/dashboard/app/projects/page.tsx`, `apps/dashboard/app/reviews/page.tsx`, `apps/dashboard/app/reviews/reviews-dashboard.tsx`, `apps/dashboard/app/run-api.test.ts`, `apps/dashboard/app/runs/[id]/page.tsx`, `apps/dashboard/app/runs/_components/action-ledger.tsx`, `apps/dashboard/app/runs/_components/artifacts-section.tsx`, `apps/dashboard/app/runs/_components/run-sections.tsx`, `apps/dashboard/app/runs/_components/run-summary.tsx`, `apps/dashboard/app/runs/page.tsx`, `apps/dashboard/app/select-tenant/page.tsx`, `apps/dashboard/app/vision-dashboard.tsx`, `plan/20261201-2152-checklist-ux/harness/screens.spec.ts`, `plan/20261217-1839-log-tab/qa/phase-05/log-tab-qa.spec.ts`, `workers/playwright/src/vision-dashboard.spec.ts`
- **File ngoài graph bị graph này gọi** (1): `workers/playwright/src/contract.ts`

```mermaid
graph LR
  n0["checklist-agent-rule.test.ts<br/><small>apps/dashboard/app</small>"]
  n1["checklist-review-model.ts<br/><small>apps/dashboard/app</small>"]
  n2["checklist-types.ts<br/><small>apps/dashboard/app</small>"]
  n3["checklist-api.ts<br/><small>apps/dashboard/app</small>"]
  n4["api-client.ts<br/><small>apps/dashboard/app</small>"]
  n5["checklist-model.ts<br/><small>apps/dashboard/app</small>"]
  n6["checklist-focus.test.ts<br/><small>apps/dashboard/app</small>"]
  n7["checklist-focus.ts<br/><small>apps/dashboard/app</small>"]
  n8["checklist-leave.ts<br/><small>apps/dashboard/app</small>"]
  n9["checklist-model.test.ts<br/><small>apps/dashboard/app</small>"]
  n10["checklist-multitarget.test.ts<br/><small>apps/dashboard/app</small>"]
  n11["checklist-pageread.test.ts<br/><small>apps/dashboard/app</small>"]
  n12["checklist-replan.test.ts<br/><small>apps/dashboard/app</small>"]
  n13["checklist-results.test.ts<br/><small>apps/dashboard/app</small>"]
  n14["checklist-review-model.test.ts<br/><small>apps/dashboard/app</small>"]
  n15["checklist-words.ts<br/><small>apps/dashboard/app</small>"]
  n16["generation-types.ts<br/><small>apps/dashboard/app</small>"]
  n17["checklist-review-rules.test.ts<br/><small>apps/dashboard/app</small>"]
  n18["checklist-second-person.test.ts<br/><small>apps/dashboard/app</small>"]
  n19["checklist-storage.test.ts<br/><small>apps/dashboard/app</small>"]
  n20["checklist-storage.ts<br/><small>apps/dashboard/app</small>"]
  n21["page.tsx<br/><small>apps/dashboard/app/checklists/[id]</small>"]
  n22["agent-ui.tsx<br/><small>apps/dashboard/app/components</small>"]
  n23["confirm-dialog.tsx<br/><small>apps/dashboard/app/components</small>"]
  n24["page-header.tsx<br/><small>apps/dashboard/app/components</small>"]
  n25["states.tsx<br/><small>apps/dashboard/app/components</small>"]
  n26["status-badge.tsx<br/><small>apps/dashboard/app/components</small>"]
  n27["generation-api.ts<br/><small>apps/dashboard/app</small>"]
  n28["approve-dialog.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n29["file-preview.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n30["journey.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n31["next-step-card.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n32["plan-dialog.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n33["plan-tab.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n34["results-tab.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n35["row-sheet.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n36["unsaved-bar.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n37["confirm-dialog-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n38["bulk-bar.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n39["tri-checkbox.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n40["data-table.tsx<br/><small>apps/dashboard/app/components</small>"]
  n41["section.tsx<br/><small>apps/dashboard/app/components</small>"]
  n42["hinted-checkbox.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n43["map-columns.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n44["plan-overview.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n45["review-table.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n46["result-matrix.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n47["screenshot-dialog.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n48["upload-dialog.tsx<br/><small>apps/dashboard/app/checklists/_components</small>"]
  n49["page.tsx<br/><small>apps/dashboard/app/checklists</small>"]
  n50["run-api.ts<br/><small>apps/dashboard/app</small>"]
  n51["data-table.test.ts<br/><small>apps/dashboard/app/components</small>"]
  n52["data-table-rows.ts<br/><small>apps/dashboard/app/components</small>"]
  n53["state-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n54["status-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n55["checklist-dashboard.spec.ts<br/><small>workers/playwright/src</small>"]
  n56["checklist-api-mock.ts<br/><small>workers/playwright/src/fixtures</small>"]
  n57["checklist-upload-qa.spec.ts<br/><small>workers/playwright/src</small>"]
  n58["checklist-upload.spec.ts<br/><small>workers/playwright/src</small>"]
  n59["checklist-phase10-qa.spec.ts<br/><small>workers/playwright/src</small>"]
  n60["checklist-spec-corpus.spec.ts<br/><small>workers/playwright/src</small>"]
  n0 --> n1
  n0 --> n2
  n3 --> n4
  n3 --> n5
  n3 --> n2
  n6 --> n7
  n6 --> n8
  n6 --> n5
  n9 --> n4
  n9 --> n3
  n9 --> n5
  n9 --> n2
  n5 --> n2
  n10 --> n1
  n10 --> n2
  n11 --> n3
  n11 --> n1
  n11 --> n2
  n12 --> n1
  n12 --> n2
  n13 --> n4
  n13 --> n1
  n13 --> n5
  n13 --> n2
  n14 --> n4
  n14 --> n1
  n14 --> n2
  n1 --> n5
  n1 --> n15
  n1 --> n2
  n1 --> n16
  n17 --> n1
  n17 --> n2
  n17 --> n16
  n18 --> n5
  n18 --> n1
  n18 --> n2
  n19 --> n20
  n15 --> n5
  n15 --> n2
  n21 --> n22
  n21 --> n23
  n21 --> n24
  n21 --> n25
  n21 --> n26
  n21 --> n3
  n21 --> n1
  n21 --> n8
  n21 --> n20
  n21 --> n2
  n21 --> n27
  n21 --> n28
  n21 --> n29
  n21 --> n30
  n21 --> n31
  n21 --> n32
  n21 --> n33
  n21 --> n34
  n21 --> n35
  n21 --> n36
  n28 --> n22
  n28 --> n37
  n28 --> n7
  n28 --> n1
  n38 --> n22
  n38 --> n39
  n38 --> n1
  n38 --> n2
  n29 --> n40
  n29 --> n41
  n29 --> n1
  n29 --> n2
  n42 --> n22
  n30 --> n1
  n43 --> n5
  n43 --> n2
  n31 --> n1
  n32 --> n22
  n32 --> n42
  n32 --> n37
  n32 --> n7
  n32 --> n1
  n44 --> n22
  n44 --> n41
  n44 --> n1
  n44 --> n2
  n33 --> n22
  n33 --> n41
  n33 --> n1
  n33 --> n2
  n33 --> n38
  n33 --> n44
  n33 --> n45
  n46 --> n40
  n46 --> n25
  n46 --> n26
  n46 --> n1
  n46 --> n2
  n46 --> n47
  n34 --> n22
  n34 --> n23
  n34 --> n25
  n34 --> n41
  n34 --> n1
  n34 --> n2
  n34 --> n46
  n45 --> n40
  n45 --> n25
  n45 --> n26
  n45 --> n1
  n45 --> n2
  n35 --> n22
  n35 --> n26
  n35 --> n1
  n35 --> n7
  n35 --> n2
  n47 --> n4
  n47 --> n7
  n47 --> n1
  n47 --> n2
  n36 --> n1
  n48 --> n7
  n48 --> n22
  n48 --> n42
  n48 --> n3
  n48 --> n5
  n48 --> n1
  n48 --> n20
  n48 --> n2
  n48 --> n27
  n48 --> n43
  n49 --> n40
  n49 --> n24
  n49 --> n25
  n49 --> n26
  n49 --> n3
  n49 --> n5
  n49 --> n1
  n49 --> n20
  n49 --> n2
  n49 --> n50
  n49 --> n48
  n23 --> n37
  n51 --> n52
  n40 --> n52
  n25 --> n53
  n26 --> n54
  n27 --> n4
  n27 --> n16
  n50 --> n4
  n55 --> n2
  n55 --> n56
  n57 --> n56
  n58 --> n56
  n56 --> n2
```

<!-- hgraph:end auto -->
