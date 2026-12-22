STATUS: DONE

# Khảo sát FE + worker Playwright: checklist upload

```
CONTEXT_CHECK
- conventions: AGENTS.md (đọc nguyên văn), docs/code-standards.md (chỉ là mục lục trỏ về AGENTS.md; không có luật FE riêng), docs/architecture.md mục "Governed generation experience" (:36-45). docs/api-conventions.md, docs/design-guidelines.md: không đọc, brief không liệt kê.
- graphs: vision-dashboard (mục "Chạm vào đây"), playwright-vision-worker (:113-120). agent-task-draft chỉ đọc mục "Chạm vào đây". hgraph brief phủ app-shell.tsx, execute.ts, next.config.mjs: cả 3 CHƯA thuộc graph nào.
- blast radius: execute.ts có 5 file phụ thuộc (server.ts, contract.spec.ts, observability.spec.ts, fixtures/vision-integration-server.ts, app/layout.tsx qua app-shell). app-shell.tsx phụ thuộc app-shell-state.ts và theme-provider.tsx.
```

Không có CONVENTION_ISSUE: AGENTS.md không có luật FE riêng. Convention FE lấy từ pattern 2-3 file cùng loại (projects/page.tsx, runs/[id]/page.tsx, generation-dashboard.tsx) và graph `vision-dashboard`.

Không chạy browser/stack nên chưa xác minh bằng mắt, và chưa chạy thử proxy upload thật.

## 2. Dashboard

### 2a. API / CSRF / upload / proxy
- Mẫu gọi API: `apps/dashboard/app/api-client.ts:14-27` (`apiRequest`).
  - Tự thêm header `X-CSRF-Token` từ cookie `auto_at_csrf` cho mọi method khác GET/HEAD (`:18`).
  - `credentials: "include"`, lỗi ném `ControlPlaneError` (`:1-5`).
  - `idempotencyKey()` (`:12`) dùng cho POST có `Idempotency-Key` (mẫu `run-api.ts:26`).
  - Wrapper theo miền ở `run-api.ts`, `generation-api.ts`; `apiUrl` lấy từ `NEXT_PUBLIC_CONTROL_PLANE_URL` (rỗng trong compose, `docker-compose.yml:66,69`, nên đi same-origin qua rewrite).
- **Chưa có upload file nào**: grep `type="file"` / `FormData` trong `apps/dashboard` (không tính node_modules) không có kết quả.
- **BẪY: `apiRequest` không dùng được cho FormData nguyên trạng.** `api-client.ts:17` tự đặt `Content-Type: application/json` khi có `init.body`. Với `FormData` header này làm hỏng boundary multipart. Phải sửa thêm điều kiện bỏ qua khi `init.body instanceof FormData` (sửa 1 dòng, file đã có test gián tiếp qua `run-api.test.ts`).
- Proxy: `next.config.mjs:3-6` chỉ có `rewrites` `/api/:path*` tới `CONTROL_PLANE_INTERNAL_URL`. Không có `middleware.ts` (kiểm tra bằng `ls`). Next 15.5.21 (`node_modules/next/package.json`). Theo hiểu biết của tôi, giới hạn body mặc định ~10MB chỉ áp khi có middleware, nên rewrite thuần không chặn. **Chưa xác minh bằng chạy thật.** Phase smoke phải upload thử file lớn hơn file thật (5MB) qua `:3000`. Phía control plane chưa có route upload, `python-multipart` chưa xuất hiện trong repo (grep). Đó là việc BE, nhưng FE phụ thuộc.
- Tải xlsx đã điền: dùng `<a href={apiUrl + ...}>` như `artifactArchiveDownloadUrl` (`api-client.ts:33`), không cần fetch.
- Thêm vào `run-api.ts` hay file mới? Đề xuất file mới `app/checklist-api.ts` + `app/checklist-types.ts` (cùng kiểu `generation-api.ts` / `generation-types.ts`), để không phình `run-api.ts` và graph.

### 2b. Chỗ đặt màn mới
Đề xuất **trang mới `/checklists` (danh sách + tạo) và `/checklists/[id]` (chi tiết)**, không nhồi vào tab của `/agent` hay `/projects`.
- Lý do:
  - `/agent` (`generation-dashboard.tsx` 236 dòng + `vision-dashboard.tsx` 312 dòng) đã đông.
  - `/projects` (204 dòng) là luồng "chọn test và chạy một run".
  - Checklist có vòng đời riêng: parse, review, duyệt, chạy, kết quả.
- Sidebar: sửa `navigationItems` ở `components/app-shell-state.ts:1-8` (tuple `as const`) và thêm icon vào `Record<NavHref, LucideIcon>` ở `app-shell.tsx:22-29` (kiểu chặt, thiếu là lỗi typecheck). Đưa vào nhóm "Workspace" (`app-shell.tsx:31-34`).
- `isActiveRoute` đã xử lý prefix `/checklists/...` (`app-shell-state.ts:10-12`). `app-shell.test.ts` cần thêm 1 assert.
- Chi tiết `[id]` là client page dùng `useParams` giống `runs/[id]/page.tsx:27`. Một trang, nội dung theo trạng thái:
  1. `parsing`: LoadingState + poll.
  2. `needs_review`: bảng phân tích có sửa được + nút Duyệt.
  3. `running`: tiến độ + poll.
  4. `completed`: ma trận kết quả + nút tải xlsx.
- Setup (upload): form trong dialog `components/ui/dialog.tsx` hoặc Section ở trang danh sách. Các bước:
  1. Chọn project (pattern `projects/page.tsx:41-47`).
  2. Chọn file (`Input type=file`, accept `.xlsx,.csv`).
  3. Chọn sheet: lấy từ response của bước "preview" phía BE, **FE không parse xlsx** (không có lib xlsx trong `package.json`, và đúng nguyên tắc client mỏng).
  4. Map cột: 8 `NativeSelect`, pre-fill theo header do BE gợi ý.
  5. Nhập target URL.
- Trạng thái phải xử lý:
  - loading: `LoadingState` / `Skeleton` (mẫu `runs/[id]/page.tsx:62-70`).
  - empty: `EmptyState` (`states.tsx:11`).
  - error: `ErrorState` / `Alert` destructive (`projects/page.tsx:111`).
  - không quyền: 403 từ `ControlPlaneError.status`, hiển thị `ErrorState` "không có quyền", nút duyệt disabled. **FE không tự đoán quyền** (architecture.md:40-41): chỉ phản ánh mã BE trả. Hiện `AppShell` có `account.role` (`app-shell.tsx:122`) nhưng không nên dùng để ẩn.
  - dữ liệu dài: `truncate` + tooltip (`components/ui/tooltip.tsx`) cho câu kiểm dài.
  - file sai định dạng / quá lớn: lỗi từ BE hiện ở Alert.
  - offline: lỗi fetch hiện Alert, poll tiếp tục.
- Responsive: bảng 200 dòng ở mobile cuộn ngang trong container `overflow-x-auto` (`ui/table.tsx:8-11`). Cột chính (câu kiểm + lớp) giữ trên cùng. Chỉnh tham số mở trong `Sheet` (`components/ui/sheet.tsx`) thay vì inline, để dùng được ở 390 px. Yêu cầu `document.documentElement.scrollWidth <= 390` như `vision-dashboard.spec.ts:199`.
- A11y:
  - `<caption sr-only>` có sẵn trong `DataTable` (`data-table.tsx:10`).
  - Mỗi select / input trong hàng phải có `aria-label` kèm số dòng (ví dụ "Lớp của dòng 17").
  - Kết quả không chỉ bằng màu: `StatusBadge` có label chữ.
  - Thao tác bằng bàn phím: `Dialog` / `Sheet` của radix đã xử lý focus.

### 2c. Bảng lớn
- Sẵn có: `components/data-table.tsx` (`DataColumn.render`, `rows` cần `id`, không sticky header, không sort, không virtual, không selection) bọc `ui/table.tsx`; `ui/native-select.tsx`, `ui/select.tsx`, `ui/checkbox.tsx`, `ui/input.tsx`, `ui/sheet.tsx`, `ui/dialog.tsx`, `ui/tabs.tsx`, `ui/progress.tsx`, `status-badge.tsx` + `status-model.ts`.
- 196 dòng × (select + input + checkbox) render một lượt là chấp nhận được, không cần virtualization. Cần lọc client-side: ô tìm kiếm, lọc theo lớp, theo khu vực (cột B), "chỉ dòng cần xem". Phân trang chỉ cần nếu đo thấy chậm; hiện không có component pagination trong `components/ui/`.
- Sửa: dùng `NativeSelect` (đổi lớp), `Checkbox` (bỏ dòng), nút "Sửa tham số" mở `Sheet`. Lưu theo lô: nút "Lưu thay đổi" gửi diff, hoặc PATCH từng dòng. **Cần BE chốt** (xem câu hỏi Q3).
- Polling: pattern hiện có là `window.setInterval` 2000 ms, dừng khi trạng thái cuối:
  - `generation-dashboard.tsx:110-117` + `generation-polling.ts` (hàm thuần `shouldPollGeneration`).
  - `runs/[id]/page.tsx:50-58`.
  - `vision-dashboard.tsx:106`.
  - Mẫu cần theo: hàm thuần `shouldPollChecklist(state)` trong file model riêng, để test bằng `node --test`.
  - Kết quả theo dòng chỉ poll một endpoint tổng hợp; không poll từng run từ browser.
- Chọn "duyệt": dùng `components/confirm-dialog.tsx` (+ `confirm-dialog-model.ts`, focus mặc định ở nút Hủy, không đóng khi busy) giống luồng duyệt draft. Nút Duyệt gửi `Idempotency-Key`. Verdict và duyệt do control plane quyết; FE chỉ gọi.

### 2d. Bằng chứng
- Artifact run: type `Artifact` (`run-api.ts:5`: `id, kind, uri, checksum, size, content_type`), `artifactDownloadUrl(apiUrl, runId, artifactId)` (`api-client.ts:29`), `artifacts(apiUrl, runId)` (`run-api.ts:22`). Trang run `/runs/{id}` đã có Preview/Download (`runs/_components/artifacts-section.tsx`, `previewType()` `:10-16` export được).
- `ArtifactsSection` là component của riêng trang run (state preview nâng ở page, props dài), không tái dùng nguyên khối được. Đề xuất ô kết quả có:
  - link "Mở run" tới `/runs/{runId}` (tái dùng 100%), và
  - link ảnh trực tiếp `artifactDownloadUrl` mở tab mới. Cần BE xác nhận header trả inline (image) hay attachment; nếu attachment thì phải dùng preview `<img>` dựa trên `previewType`, như `artifacts-section.tsx:86-88`.
- Link phiên agent: `/agent?vision=<session_id>` theo `generation-dashboard.tsx:210` (`Link href={`/agent?vision=${…}`}`).
- Vì run phía worker gộp nhiều test (xem 3c), link bằng chứng theo dòng cần artifact có định danh dòng. Xem 3c.

### 2e. Test dashboard
- Unit (`pnpm --filter @auto-at/dashboard test` = `node --experimental-strip-types --test`, `package.json:9`): chỉ test logic thuần trong `*-model.ts` / `*.test.ts` (`app-shell.test.ts`, `vision-*-model.test.ts`, `generation-api.test.ts`). **Không có jsdom / React Testing Library**. Muốn test được thì tách logic ra file `checklist-model.ts`:
  - lọc / nhóm dòng,
  - nhãn kết quả → tone (Đạt / Không có/Sai / lỗi chạy / cần người / chưa chạy),
  - diff chỉnh sửa,
  - `shouldPollChecklist`,
  - validate map cột,
  - build FormData.
- E2E UI: `workers/playwright/src/vision-dashboard.spec.ts` (1394 dòng). Cách làm:
  - bị skip nếu thiếu env `VISION_DASHBOARD_URL` (`:4-5`);
  - mock toàn bộ API bằng `page.route("**/api/v1/**")` + `route.fulfill({json})` (`:73-80`, kèm header CORS);
  - có test 390×844 (`:198-199`).
  - Tên env hơi lệch nhưng dùng chung. Spec mới `checklist-dashboard.spec.ts` theo đúng khuôn: mock `auth/me`, projects, upload (`page.setInputFiles` + fulfill preview), danh sách dòng, polling, 403.
  - `workers/playwright` **không có `playwright.config.*`** (ls), dùng cấu hình mặc định.
  - Test không gọi backend thật nên tuân "không chạm production".
- Chạy test cần dashboard đang chạy: không làm trong khảo sát này.

## 3. Worker Playwright

### 3a. Spec sinh ra có dùng được các API cần không
Hai lớp kiểm. Cả hai đọc từ source: **Python regex** (`execution.py:13-37`) và **TS AST** (`contract.ts:106-149`) cho cùng nội dung.

| Cần dùng | Kết luận | Căn cứ |
|---|---|---|
| `test.use({ viewport })` | Dùng được | Không có trong danh sách cấm. Fixture `page` tạo context qua `browser.newContext` đã bị bọc guard (`origin-guard.cjs:40-44`). Không dùng `devices[...]` kèm `defaultBrowserType` trong `describe`; dùng `{ viewport:{width:390,height:844}, isMobile:true, hasTouch:true }` |
| `page.hover`, `expect(loc).toHaveCSS('cursor','pointer')` | Dùng được | Không bị cấm |
| `page.route(...).fulfill` (giả lập loading / `[]` / lỗi) | Dùng được, **có điều kiện** | Page-level route chạy trước route của guard (`origin-guard.cjs:32`). `fulfill` / `abort` không rò. **`route.continue()` ở page-level sẽ bỏ qua guard** của context, nên spec chỉ được dùng `fulfill` / `abort` / `fallback()` (fallback chuyển xuống guard). Renderer nên không bao giờ sinh `continue()` |
| `page.clock` | Dùng được | Playwright 1.50.1 (`@playwright/test/package.json`) có `page.clock` |
| `context.waitForEvent('page')` (tab mới) | Dùng được | Popup thừa kế route guard của context. Tab mới sang origin ngoài `allowed_origins` bị `abort` và ghi vào `origin-policy.json` (`blocked_external_origins`, `execute.ts:~296`). Kiểm "link mở tab mới" nên kiểm `target=_blank` + `href` + URL popup, không cần tải trang ngoài. Origin của link ngoài phải nằm trong `allowed_origins` nếu muốn kiểm URL cuối |
| `{ request }` fixture / `page.request` | **Cấm** | `contract.ts:132-139`: `PropertyAssignment`/`BindingElement` tên `request` bị chặn. Spec không gọi API trực tiếp |

**Bẫy regex (Python) bắt nhầm chữ trong chuỗi**:
- `_DISALLOWED_SOURCE_PATTERNS` (`execution.py:13-17`) là regex trên toàn văn bản, **kể cả trong chuỗi và comment**: `require, eval, Function, fetch, XMLHttpRequest, WebSocket, Worker, process, Buffer, __dirname, __filename, child_process, cluster, dgram, dns, fs, net, tls, vm, worker_threads`, và `import(`.
  - `\bnet\b` khớp tên miền `.net`. File thật có URL `https://tpl-vn.atlassian.net/...` (4 chỗ trong dump), nên spec chứa URL ghi chú hay tên miền `.net` bị từ chối.
  - Các từ như "process", "fetch", "Worker", "Function" trong tên test hoặc nội dung câu kiểm tiếng Anh cũng bị chặn. Dump Home không có ngoài `.net`, nhưng sheet khác chưa kiểm (xlsx có 13 sheet).
- Mức TS (AST) chỉ bắt **identifier**, không bắt chuỗi (`contract.ts:128`). Nên hai lớp **không đồng nhất**: Python chặt hơn. Bất kỳ nội dung do người dùng / LLM đưa vào source đều có nguy cơ.
- `_IMPORT_PATTERN` (`execution.py:18-20`) có phần `[\s\S]*?\s+from\s+` quét xuyên cả file; chuỗi "export ... from 'x'" trong text người dùng có thể gây từ chối. Khả năng thấp nhưng có.
- **Cách giảm rủi ro (đề xuất, thuộc thiết kế renderer BE)**:
  - source sinh ra **không chứa chữ tự do của người dùng**; tên test chỉ là mã dòng (ví dụ `R012 desktop`);
  - tham số lấy từ danh sách kiểm đóng kiểu số / slug, hoặc escape/encode chuỗi (ví dụ `nt`... không an toàn, tốt hơn là tách chuỗi ra khỏi source bằng cách nội suy từ mảng đã kiểm);
  - URL `.net` hay giá trị chứa từ cấm phải có đường xử lý (ghép chuỗi `'ne'+'t'`, hoặc `new URL` với hằng số tách);
  - kiểm tra `validate_playwright_test_source` ở **bước duyệt**, trả lỗi theo dòng cho người duyệt thay vì lỗi cả file.

### 3b. Kết quả từng dòng
- Hiện chỉ có một verdict cho cả file: `status: exit === 0 ? "passed" : "failed"` (`execute.ts:~291-296`). Reporter `--reporter=line` (`execute.ts:~270`) ghi vào `playwright-output.txt` (`addEvidence "playwright-output"`, `:~300`), không có cấu trúc.
- Cần reporter JSON. Với `@playwright/test` ghim **1.50.1**, có hai cách:
  1. CLI `--reporter=line,json` + env `PLAYWRIGHT_JSON_OUTPUT_NAME=<workspace>/results.json` (đặt vào env trong `spawn` hiện có, `execute.ts:~272-283`).
  2. Viết `reporter: [['line'],['json',{outputFile}]]` vào config sinh ra (`execute.ts:265`).
- Sau khi child thoát: đọc `results.json` (có mẫu đọc file `readFile(policyEvidence)` ngay bên dưới, `:~291`). Rút ra cho mỗi test `{title, status, duration, error.message, attachments[].path}` và đưa vào `runner_metadata.tests` (`TestExecutionResult.runner_metadata` là `dict[str, Any]`, `execution.py:125`). **Không đổi contract Python**, chỉ thêm khoá trong dict.
  - `validateExecutionResultV1` (`contract.ts:~151`) chỉ yêu cầu `runner_metadata` là object, nên không cần sửa.
  - `vision-contract.generated.ts` **không liên quan** (nó chỉ cho contract Vision v4), không bị ảnh hưởng.
- Tách "Không có/Sai" (assertion fail) khỏi "lỗi chạy" (goto timeout, `net::ERR`): JSON báo `error.message`. Heuristic "bắt đầu bằng `expect(` hoặc có `matcherResult`" là mong manh. Đề xuất cho spec tự đánh dấu bằng `test.info().annotations.push({type:'verdict', description:'fail'})` hoặc `expect.soft` + helper. `testInfo` không nằm trong danh sách cấm. **Cần BE chốt cách phân loại (Q4)**.
- **Giới hạn thời gian là vấn đề thực**:
  - Timeout 60000 (`execute.ts:265`) là cho **mỗi test**, không phải cả file.
  - Giới hạn tổng của cả file là `withinTimeout(..., 65_000)` ở `execute.ts:288`. Quá 65 s thì `child.kill("SIGKILL")` và trả `policyResult` (lỗi), mất cả kết quả (JSON reporter chỉ ghi khi kết thúc).
  - `workers: 1` (`:265`). 100+ test × 2 viewport không thể xong trong 65 s.
  - Preflight `--list` có `10_000` (`:~222`).
- Phương án (chọn một, cần user quyết, Q1):
  - **(A) Chia nhiều run theo khu vực × viewport**, mỗi run ≤ ~8-10 check, đặt `test.setTimeout(15000)` trong spec để một test treo không ăn 60 s. Không đổi runner, tái dùng đúng "một run = một source". Cái giá: vài chục run mỗi checklist, cần BE điều phối và gom.
  - **(B) Nâng trần**: thay `65_000` và `timeout` bằng giá trị tính từ số test trong spec hoặc env của worker, không đổi `runner_config` (vì `hasExactKeys` ở `contract.ts:92` cố định 4 khoá, thêm khoá là đổi contract Python + TS ở cả `execution.py:84-90` lẫn `contract.ts:92`). Rủi ro: Python phía control plane cũng có thể có deadline riêng (BE kiểm). Một lần treo tốn cả file.
  - **(C) `workers: N` song song** trong config sinh ra: đẩy tải lên production mongchiton, và `HOME`/`TMPDIR` dùng chung workspace; không khuyến nghị khi target là production chỉ đọc.
  - Tôi nghiêng về **(A) kết hợp `setTimeout` ngắn**, vì không chạm contract. (B) là phương án khi user chấp nhận đổi giới hạn thời gian của worker.
- Trace/video/screenshot đang để **"on" cho mọi test** theo policy mặc định (`execute.ts:~262-264`, `trace_on_success` default true, `execution.py:56-62`). 200+ test × 3 loại bằng chứng làm artifact phình lớn. Policy đã truyền được qua `artifact_policy` nên BE có thể đặt `trace_on_success=false` và chỉ giữ screenshot. Không cần đổi worker.

### 3c. Bằng chứng theo test
- Hiện `execute.ts:~302-305` lặp qua `filesBelow(resultDirectory)` và đặt `kind = playwright-${artifacts.length}`, mất tên test (`addEvidence`, `:94-106`).
- Cách map:
  1. JSON reporter đã liệt kê `attachments[].path` cho từng test (trace, video, screenshot). Trong vòng lặp tạo artifact, tra path → test title → mã dòng.
  2. Đổi `kind` thành `<mã-dòng>-<viewport>-<loại>` ví dụ `R012-desktop-screenshot` (vẫn ASCII, an toàn). Tên file `kind.ext` (`:100`) trở thành duy nhất và dễ đọc trên trang run (`artifacts-section.tsx:57` hiện `file.kind`).
  3. Ghi map `{rowKey: [artifactKind,...]}` vào `runner_metadata.tests[]`. BE dựa vào map này gắn artifact id thật (chỉ BE biết id khi lưu).
- `evidence` đã là map `uri → {checksum,size}`; không đổi.
- Test dùng `page.screenshot()` có chủ đích (trong spec: `testInfo.attach('shot', {body: await page.screenshot(), contentType: 'image/png'})`) thì xuất hiện ở `attachments` có tên, dễ map hơn file auto `test-failed-1.png`.
- Test liên quan: `contract.spec.ts` (kiểm validate source), `observability.spec.ts` (thực thi), chạy thật cần `/ms-playwright` (phase-07 ghi chú "1 skipped" khi thiếu Docker image). Cần thêm test cho: parse JSON → `runner_metadata.tests`, map attachment → kind, và vài ca spec dùng hover/route/clock/popup qua `assertAllowedGeneratedSource`.

## 4. File bị ảnh hưởng

| Đường dẫn | T/S | Lý do | Ladder (tái dùng) |
|---|---|---|---|
| `apps/dashboard/app/api-client.ts` | Sửa | Bỏ `Content-Type: json` khi body là FormData (`:17`) | Sửa 1 dòng, không viết helper mới |
| `apps/dashboard/app/components/app-shell-state.ts` | Sửa | Thêm `/checklists` vào `navigationItems` (`:1-8`) | Sẵn có |
| `apps/dashboard/app/components/app-shell.tsx` | Sửa | Icon + nhóm Workspace (`:22-34`) | Sẵn có |
| `apps/dashboard/app/components/app-shell.test.ts` | Sửa | Assert route mới | Sẵn có |
| `apps/dashboard/app/checklists/page.tsx` | Tạo | Danh sách + tạo | `projects/page.tsx` (PageHeader, Section, EmptyState, Alert) |
| `apps/dashboard/app/checklists/[id]/page.tsx` | Tạo | Chi tiết theo trạng thái, polling | `runs/[id]/page.tsx:27,50-70`, `useParams` |
| `apps/dashboard/app/checklists/_components/*` (upload-dialog, map-columns, review-table, result-matrix, row-sheet) | Tạo | Thành phần màn | `DataTable`, `ui/table|select|native-select|sheet|dialog|checkbox|input|progress|tabs`, `status-badge`, `confirm-dialog`; đều có sẵn |
| `apps/dashboard/app/checklist-api.ts`, `checklist-types.ts` | Tạo | Hàm gọi + type | `generation-api.ts`, `generation-types.ts`, `apiRequest` |
| `apps/dashboard/app/checklist-model.ts` (+ `.test.ts`) | Tạo | Logic thuần test được | `*-model.ts` + `node --test` |
| `apps/dashboard/app/components/status-model.ts` | Sửa (có thể) | Thêm nhãn "Không có/Sai", "cần người", "chưa chạy" nếu `statusTone` chưa có (hiện test `app-shell.test.ts:9-19` có passed/failed/errored/queued/skipped/cancelled) | Sẵn có |
| `workers/playwright/src/execute.ts` | Sửa | JSON reporter, đọc JSON, map artifact, `runner_metadata.tests`, (phương án B) trần thời gian | Mở rộng đúng hàm hiện có |
| `workers/playwright/src/contract.ts` | Không đổi (phương án A) | Giữ `hasExactKeys` 4 khoá | n/a |
| `workers/playwright/src/checklist-dashboard.spec.ts` | Tạo | Test UI mock API | `vision-dashboard.spec.ts:73-80,198` |
| `workers/playwright/src/contract.spec.ts` / `observability.spec.ts` | Sửa | Ca test JSON/map/kiểm source | Sẵn có |
| `docs/graphs/*` | Sửa/Tạo | Nên tạo graph mới `checklist-dashboard` (`apps/dashboard/app/checklists/**`, `checklist-*.ts`); `execute.ts` và `app-shell*.tsx` hiện chưa thuộc graph, nên `hgraph add playwright-vision-worker workers/playwright/src/execute.ts` và đưa shell vào `vision-dashboard` hoặc graph mới | |

`workers/playwright/src/vision-contract.generated.ts`: **không đổi** (đã kiểm: chỉ cho Vision v4).
`packages/contracts/.../execution.py`: không phải của tôi; FE/worker không cần đổi nếu giữ phương án A.

## 5. Chia phase FE/worker (phụ thuộc BE)

1. **P-W1 Worker: kết quả theo test.** JSON reporter, `runner_metadata.tests`, kind artifact có mã dòng, `test.setTimeout` mẫu. Sở hữu: `execute.ts`, spec liên quan. Phụ thuộc BE: chốt mã dòng trong tên test và cách phân loại fail vs errored (Q4). Làm độc lập được bằng source mẫu.
2. **P-W2 Worker: bộ spec mẫu.** Không phải việc FE. Nhưng cần một source mẫu hover / route fulfill / clock / popup / viewport để kiểm chứng `assertAllowedGeneratedSource` + Python regex trên file thật (đặc biệt `.net`). Đây là rào BE renderer phải qua.
3. **P-F1 Dashboard: khung + API client.** Route `/checklists`, nav, `apiRequest` FormData, types. Phụ thuộc BE: hợp đồng endpoint (upload/preview/sheets, tạo checklist, danh sách, chi tiết, PATCH dòng, duyệt, kết quả, tải xlsx) và mã lỗi.
4. **P-F2 Màn upload + map cột + target URL** (bước preview sheet, FormData).
5. **P-F3 Màn review** (bảng lớp, tham số, bỏ dòng, lọc, duyệt qua `ConfirmDialog`, 403).
6. **P-F4 Màn kết quả** (polling, ma trận dòng × viewport, link bằng chứng, tải xlsx).
7. **P-F5 Test + graph.** Unit model + Playwright mock + responsive 390; `hgraph add`, `hgraph check --changed`.
   P-F1..F4 có thể test dần bằng mock song song với BE.

## Câu hỏi cần user / PM quyết (chỉ câu đổi ranh giới / contract)

- **Q1 Trần thời gian run.** Chọn (A) chia nhiều run theo khu vực × viewport (không đổi contract, nhiều run) hay (B) nâng trần 65 s / timeout trong worker (một run lớn, nhưng một lần treo hỏng cả file). Gắn với số run trên dashboard.
- **Q2 Origin ngoài.** Kiểm "link mở tab mới" tới domain ngoài (mạng xã hội, v.v.): chỉ kiểm thuộc tính + URL, hay cho phép origin ngoài trong `allowed_origins` để mở tab thật? Hiện policy per-project (`generation-dashboard.tsx:~100` `getPolicy`).
- **Q3 Lưu chỉnh sửa.** Theo lô ("Lưu thay đổi") hay từng dòng (PATCH)? Ảnh hưởng thiết kế BE và FE.
- **Q4 Phân loại "Không có/Sai" vs "lỗi chạy"** (spec tự gắn annotation hay worker suy từ lỗi). Ảnh hưởng nghĩa của cột F/G trong xlsx đã điền.
- **Q5 Bằng chứng theo dòng.** Mỗi dòng giữ screenshot mọi test (nặng) hay chỉ khi fail? Gắn với `artifact_policy` và retention (AGENTS.md mục "Boundaries").
- **Q6 Chưa xác minh**: proxy Next có chặn upload lớn không (xem 2a), và response `GET artifacts/{id}` là inline hay attachment (xem 2d). Hai việc này cần chạy thật ở phase smoke.

## Dọn dẹp
Không mở tiến trình, không ghi file ngoài báo cáo và `.log`. Không chạy `hgraph check --changed` vì khảo sát không sửa code.

```
GRAPH_UPDATE
- graph đã cập nhật: không cần (khảo sát, không sửa code). Đề xuất khi làm: graph mới `checklist-dashboard`; `execute.ts`, `app-shell.tsx`, `next.config.mjs` đang chưa thuộc graph nào.
- file mới đã đưa vào graph: không có
- hgraph check --changed: không chạy (không có thay đổi code)
```
