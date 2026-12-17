STATUS: DONE (bước 1-5 và 7; bước 6 và chạy spec trên dashboard thật còn lại cho vòng sau, chưa xác minh bằng mắt)

# Phase 4 — fe-developer r1

```
CONTEXT_CHECK
- conventions: AGENTS.md (đọc nguyên văn), docs/code-standards.md (chỉ là mục lục trỏ về AGENTS.md; không có luật FE riêng nên bám pattern projects/page.tsx, runs/page.tsx, generation-api.ts, *-model.ts + node --test)
- graphs: vision-dashboard (api-client.ts thuộc graph này); app-shell.tsx, app-shell-state.ts chưa thuộc graph nào; plan.md + phase-04
- blast radius: hgraph brief cho api-client/app-shell*: 28 file bị phụ thuộc (depth 2), 1 file nền (theme-provider.tsx)
```

Không có CONVENTION_ISSUE, không ASK_PM.

## Impact inventory (đã áp dụng)
- Route: `/checklists` (mới), mục "Checklists" trong sidebar nhóm Workspace. `/checklists/{id}` chưa có trang (phase 8); sau khi tạo, dashboard `router.push` tới đó nên hiện 404 của Next cho tới phase 8.
- State/data: không store toàn cục; state cục bộ trong trang và hộp thoại. Không query key.
- Contract với BE (đã đối chiếu route thật): `POST /checklists/uploads` (multipart `project_id`, `file`) trả `{upload_id, filename, sheets:[{name, hidden, header_row|null, header[], row_count}]}`; `POST /checklists` body `{upload_id, sheet_name, column_map, target_url}` với `column_map` 0-based và `header_row` bắt buộc, không có vai trò `note`; `GET /checklists?project_id=`; 422 `{reject_reason}`, 413 `{reject_reason:"too_large"}`, 409 `{code}`, 404.
- Style: component sẵn có (`PageHeader`, `DataTable`, `StatusBadge`, `EmptyState/LoadingState/ErrorState`, `ui/dialog`, `ui/native-select`, `ui/input`, `ui/alert`, `Spinner`). Không thêm bảng nhãn trạng thái: `StatusBadge` tự có tone mặc định "neutral" cho trạng thái chưa có trong `status-model.ts`.
- Trạng thái: loading (projects, danh sách, đọc file, tạo), rỗng (không project, không checklist), lỗi (404 "Not available", 413, 422 + lý do, 409, 5xx, mất kết nối), sheet rỗng (nút tạo bị khoá), cột thiếu/trùng, URL trống.
- Responsive: dialog `max-h-[90svh] overflow-y-auto`, lưới map cột 1 cột ở mobile, 2 cột từ `sm`; cột bảng truncate. Chưa đo bằng browser.
- A11y: mỗi select/input có `Label` + `aria-describedby`; lỗi cột `aria-invalid`; Radix giữ focus trong dialog; lỗi dùng `role="alert"`.

## Việc đã làm
1. `api-client.ts`: bỏ `Content-Type: application/json` khi `body instanceof FormData`; `ControlPlaneError` thêm trường `detail` (dạng object của `detail`) để đọc `reject_reason`. Thêm tham số thứ 4 tuỳ chọn nên mọi chỗ gọi cũ không đổi.
2. `checklist-types.ts`, `checklist-api.ts`: client cho mọi endpoint ở bảng API của plan (uploads, delete upload, create, list, get, rows, analysis POST/GET, PUT rows, resolve POST/GET, decision, runs, results, export url). Phase 5-7 viết theo hợp đồng plan (kiểu `ResolveStatus`, `ChecklistDecision`, `ChecklistResults` là phỏng đoán tối thiểu, phase 8 tinh chỉnh). `accept_text_transfer` khai `true` cứng.
3. `checklist-model.ts`: bảng vai trò cột, gợi ý map từ tiêu đề (bỏ dấu, không phân biệt hoa thường; "Trạng thái desktop" là cột kết quả chứ không phải cột Page), kiểm map (thiếu 4 vai trò bắt buộc item/content/result_desktop/result_mobile, trùng cột), `toColumnMap`, `uploadForm` (đúng 2 trường), `errorView/describeError` (lời cho 404/413/422/409/5xx).
4. `checklists/page.tsx`, `_components/upload-dialog.tsx`, `_components/map-columns.tsx`, nav (`app-shell-state.ts`, `app-shell.tsx` icon `ListChecks`, nhóm Workspace).
   - Chọn file là tải lên ngay (không nút riêng). Đổi file hoặc đóng hộp thoại khi chưa tạo thì gọi `DELETE /uploads/{id}` (best effort) để không để file mồ côi; trả lời muộn của file cũ bị bỏ.
   - Dashboard không đọc xlsx, không suy quyền, không đặt giới hạn kích thước ở client (server là nơi quyết định, 413).
   - `header_row` lấy từ preview của sheet (là dòng không trống đầu tiên); sheet rỗng (`header_row = null`) bị chặn.
5. `workers/playwright/src/fixtures/checklist-api-mock.ts` (API giả dùng chung, phase 8 thêm) và `checklist-upload.spec.ts` (23 test = 11 ca x 2 viewport + 1 ca sidebar).

Ladder cho file/helper mới: `checklist-api/types/model` là file plan đã ghi; `map-columns.tsx` plan đã ghi; không thêm file ngoài danh sách. Test của `api-client` (Content-Type) đặt trong `checklist-model.test.ts` vì thêm `api-client.test.ts` nằm ngoài "File liên quan".

## Output thật

Lưu ý: `pnpm` không có trên PATH trong phiên này. Chạy đúng các script của `apps/dashboard/package.json` bằng node trực tiếp trong `apps/dashboard`:

```
$ node --experimental-strip-types --test      # = pnpm --filter @auto-at/dashboard test
ℹ tests 91
ℹ pass 91
ℹ fail 0
ℹ skipped 0
```
(80 test sẵn có + 11 test mới của `checklist-model.test.ts`; `app-shell.test.ts` thêm 3 assert; trước đó chạy riêng 2 file: 17 pass.)

```
$ node node_modules/typescript/bin/tsc --noEmit        # dashboard   -> exit 0
$ node ../../node_modules/eslint/bin/eslint.js .        # dashboard   -> exit 0, không in gì
$ node node_modules/typescript/bin/tsc --noEmit        # workers/playwright -> exit 0
$ eslint src/checklist-upload.spec.ts src/fixtures/checklist-api-mock.ts   -> exit 0
```
`eslint src` toàn worker báo 23 lỗi `no-explicit-any`/khác trong file có sẵn (vision-dom.spec.ts, vision-outcome-capture.spec.ts, qa-page-text.spec.ts, vision-contract.ts, origin-guard.cjs, fixtures/exploration-strategy-benchmark.ts, fixtures/vision-integration-server.ts), không file nào của phase này.

Spec (chưa chạy được):
```
$ VISION_DASHBOARD_URL=http://127.0.0.1:3000 node node_modules/@playwright/test/cli.js test checklist-upload --list
Total: 23 tests in 1 file
$ node node_modules/@playwright/test/cli.js test checklist-upload      # không đặt env
23 skipped
```
Số chạy / bỏ qua: **0 chạy / 23 bỏ qua** (spec cần dashboard thật ở `VISION_DASHBOARD_URL`; API đã giả nhưng trang vẫn phải do server dashboard phục vụ; cổng 3000 là image cũ nên không chạy ở vòng này). Chưa có nhìn thấy UI render, nên chưa khẳng định bố cục, focus trap, hay selector của spec đúng; có thể cần chỉnh selector khi chạy lần đầu.

## Diff stat (file đã có; file mới là untracked)
```
 apps/dashboard/app/api-client.ts                   |  9 ++-
 apps/dashboard/app/components/app-shell-state.ts   |  1 +
 apps/dashboard/app/components/app-shell.test.ts    |  5 +-
 apps/dashboard/app/components/app-shell.tsx        |  5 +-
```
File mới: `apps/dashboard/app/checklist-api.ts`, `checklist-types.ts`, `checklist-model.ts`, `checklist-model.test.ts`, `checklists/page.tsx`, `checklists/_components/upload-dialog.tsx`, `checklists/_components/map-columns.tsx`; `workers/playwright/src/checklist-upload.spec.ts`, `workers/playwright/src/fixtures/checklist-api-mock.ts`. File mới lưu LF. File đã có trong working tree là CRLF (autocrlf, HEAD là LF) nên diff không phình; `contract.spec.ts`, `execute.ts` trong `git diff` là của phase 2, không phải của tôi.

## Chuẩn bị cho bước 6 (thử thật qua cổng 3000)
Thư mục mẫu (ngoài repo): `C:\Users\hen\AppData\Local\Temp\claude\920469b1ee901aec\69186dfd-f28c-4478-b9ba-08f8dec58470\scratchpad\p4\`

| File | Cỡ | Kỳ vọng |
| --- | --- | --- |
| `sample-0.5mb.xlsx` | 515.413 B | tạo được upload; 1 sheet `Home`, 40 dòng |
| `sample-5mb.xlsx` | 4.903.413 B (dưới trần 5 MiB = 5.242.880) | như trên; đây là ca "5 MB qua proxy" |
| `sample-over-limit-6mb.xlsx` | 6.294.869 B | 413 `too_large` (dashboard: "File too large") |
| `not-a-workbook.xlsx` | 48 B (văn bản thuần) | 422 `not_zip_or_csv` |

Workbook tổng hợp dựng bằng stdlib (`scratchpad\make_samples.py`), có entry `docProps/padding.bin` (byte ngẫu nhiên, lưu không nén) để cỡ trên đường truyền đúng như tên. Đã kiểm bằng chính reader của control plane (read-only, `scratchpad\check_samples.py`): hai file hợp lệ ra `Home, header_row=1, 40 dòng`; file 6 MB `TOO_LARGE`; file văn bản `not_zip_or_csv`.

Các bước (sau khi phiên chính rebuild dashboard và giao lại):
1. Đăng nhập `http://127.0.0.1:3000`, mở `/checklists`, chọn project, bấm "Upload checklist".
2. Chọn lần lượt 4 file trên. Ghi: trạng thái HTTP (DevTools Network, request `POST /api/v1/checklists/uploads`), `Content-Type` phải là `multipart/form-data; boundary=...` (nếu 400 "boundary": header JSON vẫn bị gắn), kích thước body tới control plane (file 5 MB có bị cắt hoặc 413 do rewrite Next không). Nếu 5 MB bị chặn ở proxy: báo lại, không tự thêm middleware.
3. Với file hợp lệ: sheet `Home`, các ô map được gợi ý sẵn (STT/Trang/Khu vực/Item/Nội dung/Label/desktop/mobile); nhập Target URL một origin mà project cho phép (mặc định phải là origin có trong allowlist của project; nếu lỗi `target_origin_not_allowed` thì đổi URL), bấm "Create checklist" và ghi checklist được tạo (đi tới `/checklists/{id}`, hiện 404 là bình thường tới phase 8). Gọi lại với cùng file trả 409 `duplicate_upload`.
4. Kiểm header JSON vẫn đúng qua cùng cổng: tạo một project ở `/projects` (POST JSON), hoặc mở lại `/checklists` sau khi tạo (danh sách có checklist vừa tạo).
5. Chạy spec trên dashboard thật (dashboard phải là image mới có trang `/checklists`):
   `cd workers/playwright; $env:VISION_DASHBOARD_URL='http://127.0.0.1:3000'; node node_modules/@playwright/test/cli.js test checklist-upload` (hoặc `pnpm --filter @auto-at/playwright-worker test checklist-upload`). Kỳ vọng 23 chạy, 0 bỏ qua. Spec chặn `**/api/v1/**` bằng API giả nên không cần đăng nhập thật.
6. Có thể thử curl cùng cổng (cần cookie phiên và `X-CSRF-Token` = cookie `auto_at_csrf`): `curl -b cookies.txt -H "X-CSRF-Token: <token>" -F project_id=<uuid> -F file=@<đường dẫn>\sample-5mb.xlsx -w "\n%{http_code} up=%{size_upload}\n" http://127.0.0.1:3000/api/v1/checklists/uploads`.

## Việc còn tồn
- CORS backend thiếu `DELETE` (`apps/control-plane/main.py`): chỉ ảnh hưởng khi gọi thẳng `:7000`; dashboard đi qua rewrite Next nên không dính. Không sửa (ngoài phạm vi).
- Trang `/checklists/{id}` chưa có (phase 8): tạo xong dashboard điều hướng tới URL 404.
- Kiểu phase 5-7 trong `checklist-types.ts` là phỏng đoán theo plan.

```
GRAPH_UPDATE
- graph đã cập nhật: không cần ở phase này; graph `checklist-dashboard` lập ở phase 11 (theo phase-04 "Graph liên quan"). api-client.ts đã thuộc `vision-dashboard`; app-shell.tsx và app-shell-state.ts chưa thuộc graph nào (như trước phase này).
- file mới đã đưa vào graph: không (chờ graph checklist-dashboard); đề xuất gom: checklist-api.ts, checklist-types.ts, checklist-model.ts(+test), checklists/page.tsx, checklists/_components/*, checklist-upload.spec.ts, fixtures/checklist-api-mock.ts, kèm app-shell.tsx + app-shell-state.ts
- hgraph check --changed: exit khác 0 chỉ vì [uncovered-changed] cho 15 file mới/đổi (trong đó 7 file dashboard + 2 file worker của phase này, còn lại là của phase 1-3); không có drift hay stale-file.
```

Tiến trình đã mở: không còn. Hai tiến trình python treo do một lệnh nhầm của tôi (PID 22728, 18892) đã dừng.
