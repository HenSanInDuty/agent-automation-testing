STATUS: PASS

QA VERDICT: PASS

GRAPH: `hgraph check --changed` -> `✖ [uncovered-changed]` 59 file (toàn bộ file checklist phase 1–4, gồm `checklist-upload-qa.spec.ts`); không drift/stale. Plan phase 4 hoãn graph `checklist-dashboard` tới phase 11, nên ghi là nợ đã định, không tính FAIL phase này. Nếu leader muốn chặn: `hgraph add checklist-dashboard <file>` khi graph có.

Đã test: 36 case (xem test-cases.md) — pass 35 / fail 0 / 1 không chạy được (dashboard-auth, cần tài khoản).

- Spec dev `checklist-upload.spec.ts` x2: `24 passed (14.9s)`, `24 passed (13.8s)`; 24 chạy / 0 bỏ qua, không chập chờn.
- Spec QA mới `checklist-upload-qa.spec.ts` (26 ca: 409 duplicate_upload, 403, 5xx, mất mạng, tạo 409/502, trạng thái đang tạo, gợi ý map Archive, thay file, trả lời muộn, biên 5 MiB đúng/+1, tên Việt dài, focus mở/mở lại): x2 `26 passed (21.9s)`, `26 passed (20.7s)`. Lượt đầu 2 ca fail do lỗi test QA (khẳng định tên file ở preview mà mock luôn trả `checklist.xlsx`); đã sửa test.
- Test dashboard 92/92 (0 skipped), tsc dashboard + worker exit 0, eslint dashboard exit 0, `vision-dashboard.spec.ts` trên :3000 `88 passed (2.3m)` (api-client không phá luồng cũ).
- Thử tay qua :3000 ở 1280x720 và 390x844: 6 MB -> "File too large", 0 request; file sai định dạng -> 422 `not_zip_or_csv` hiện chữ; file đã tải -> 409 chữ "already uploaded"; file mới -> 201, map gợi ý đúng, tạo checklist 201. Ảnh: `plan/20261129-0856-checklist-upload/qa/phase-04/screens/`.
- Dữ liệu tạo: checklist `57603401-eae5-4fb4-b0f5-d360fd567cc9` (upload `da75929e-c52b-4ce6-99de-bbd187a1d942`), checklist `ae8cd8ae-fe38-4e84-b2ea-1b109cb5bc4e` (upload `2fde98ec-5914-4930-a61e-5ce62c2493bf`); upload mồ côi `a4a5d835-...` đã xoá (204).

Chưa test được: phiên cookie thật (không có mật khẩu); 404 không quyền chỉ kiểm bằng API giả; `dashboard-auth.spec.ts` bỏ qua (2 skipped); trang `/checklists/{id}` 404 vì thuộc phase 8. Stress test: không cần (không có vòng lặp lớn/query/job/transaction).

Quan sát: bỏ dở hộp thoại (đóng ngữ cảnh) để lại upload mồ côi, chưa có job dọn (gợi ý cho phase sau).

Tài liệu: `plan/20261129-0856-checklist-upload/qa/phase-04/test-cases.md`, `.../qa/phase-04/test-report.md`, `workers/playwright/src/checklist-upload-qa.spec.ts`.
Không còn tiến trình/container do QA mở (chỉ chromium đã thoát).
