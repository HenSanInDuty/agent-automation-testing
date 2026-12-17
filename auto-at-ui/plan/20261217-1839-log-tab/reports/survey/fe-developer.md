STATUS: DONE

Khảo sát FE cho tab "Log" của phiên vision (và run). Chỉ đọc code + chạy test/tsc/eslint; không sửa file sản phẩm, không mở trình duyệt, không đụng container hay localhost:1000. Mọi "UI sẽ trông thế nào" dưới đây là suy luận từ code: **chưa xác minh bằng mắt**.

CONTEXT_CHECK
- conventions: AGENTS.md (đọc nguyên văn), docs/code-standards.md (chỉ là mục lục trỏ về AGENTS.md; không có luật UI riêng). Không có docs/design-guidelines.md; token/style lấy từ `apps/dashboard/app/globals.css` và component sẵn có. docs/adr/051-log-design.md đọc (ADR-050 chỉ về live view, không liên quan tab log).
- graphs: vision-dashboard (đọc cả phần prose và bảng quan hệ). checklist-dashboard chỉ liên quan vì `api-client.ts` / `generation-api.ts` nằm trong cả hai graph.
- blast radius (hgraph brief/impact, không dùng --changed): `vision-session-detail.tsx` bị 1 file phụ thuộc trực tiếp (`vision-dashboard.tsx`) và phụ thuộc 24 file; `generation-api.ts` bị 16 file phụ thuộc (kể cả checklist). Chưa thuộc graph nào: `components/activity-timeline.tsx`, `runs/[id]/page.tsx`, `agent/page.tsx`, `reviews/reviews-dashboard.tsx`.

Cây làm việc đang bẩn (`git status`: `vision-session-detail.tsx`, `vision-progress-timeline.tsx`, `generation-api.ts`, `activity-timeline*.ts(x)`, `vision-dashboard.tsx`... đều `M`). Mọi trích dẫn dòng dưới đây là theo trạng thái trên đĩa lúc khảo sát. Người cook phải đọc `git diff` của từng file trước khi sửa chồng.

---------------------------------------------------------------------

## Impact inventory (cho phần frontend, nếu cook theo đề xuất bên dưới)

Màn hình / route
- `/agent?vision=<id>` (`app/agent/page.tsx:4-6` -> `GenerationDashboard` -> tab "Vision Agent" `generation-dashboard.tsx:173-181` -> `VisionDashboard` -> `VisionSessionDetail`): thêm tab Log. Chính.
- `/runs/[id]` (`runs/[id]/page.tsx:133-142`): thêm tab Log, phase sau, tuỳ chọn.

Component
- TẠO `components/log-panel.tsx` (UI dùng chung cho phiên và run; nhận `load` là hàm, không import API).
- TẠO `components/log-model.ts` (+ `log-model.test.ts`): hàm thuần, là nơi duy nhất có test (xem câu 4).
- SỬA `components/vision-session-detail.tsx`: bọc timeline và log trong `Tabs` bên trong "Technical details" (dòng 104-113), thêm link mở nhanh cạnh dòng 100.
- SỬA `generation-types.ts` (thêm `LogLine`, `LogPage`), `generation-api.ts` (thêm `getVisionLog`), `generation-api.test.ts`.
- Phase run (tuỳ chọn): `run-api.ts` (`getRunLog`), `runs/[id]/page.tsx` (thêm `TabsTrigger` + `TabsContent`).
- KHÔNG đụng: `vision-progress-timeline.tsx`, `vision-progress-timeline-model.ts`, `vision-dashboard.tsx`, thuật toán vision.

State & data
- Không dùng store/context/query key toàn cục (repo dùng `useState`/`useEffect` cục bộ). State mới nằm trong `LogPanel`: `lines`, `loading`, `error`, `truncated`, bộ lọc, `lastFetchedAt`. Trong `VisionSessionDetail` chỉ thêm 1 state `diagTab: "progress" | "log"` và 1 ref cho Disclosure "Technical details".
- Shape mới từ BE: `LogPage` (câu 5).

Contract với BE
- `GET /api/v1/vision/explorations/{id}/logs?limit&after&min_level` (đề xuất tên; phiên chính chốt với BE). Auth/tenant: không gửi header nào thêm; cookie `credentials: "include"` + CSRF chỉ cho method không phải GET (`api-client.ts:21-22`).

Design token / style
- Section/Notice/Code/CodeBlock/Disclosure/Hint (`section.tsx`, `agent-ui.tsx`), `StatusBadge` với `tone` override (`status-badge.tsx:18-21`), `Tabs` (`components/ui/tabs.tsx`), `Input`, `NativeSelect`, `Button`, `Skeleton`, `sonner` toast. Màu chỉ dùng token `--success/--warning/--destructive/--muted` đã có ở cả sáng và tối (`globals.css:59-122`). Không thêm màu mới.

Trạng thái phải xử lý
- loading đầu, loading làm mới (giữ dòng cũ), empty (3 nghĩa khác nhau, câu 3), lỗi Loki (503/504), không quyền (401/403/404), cắt bớt (`truncated`), phiên đang chạy / vừa kết thúc, lọc ra 0 dòng, dòng rất dài, sao chép thất bại.

Responsive: dưới 640 px dòng log xếp 2 tầng; ≥640 px một hàng. A11y: câu 3.

---------------------------------------------------------------------

## 1. Cấu trúc trang phiên / run

Trang phiên vision
- Route `/agent` render `GenerationDashboard` (`agent/page.tsx:6`). Tab trên cùng chỉ có "Playwright test" và "Vision Agent" (`generation-dashboard.tsx:179-181`). Chọn phiên qua `?vision=<id>` (`vision-dashboard.tsx:~196`, đồng bộ bằng `history.replaceState`).
- `VisionDashboard` mount `<VisionSessionDetail key=...>` cho **mọi** phiên đã chọn, v4 hay legacy (`vision-dashboard.tsx:257`).
- `VisionSessionDetail` hiện **không có tab nào**: nó là một cột `grid` các khối chồng nhau (`vision-session-detail.tsx:91-115`): TaskAssessment (92) -> live workspace (màn hình + ledger, 93-96, chỉ v4) -> kết quả (97) -> lỗi (98) -> page inventory (99) -> link "View exploration report" (100) -> Disclosure "Exploration report" (101) -> Disclosure "Technical details" (104-113) -> ConfirmDialog (114).
- Timeline tiến trình của phiên v4 nằm **trong** Disclosure "Technical details" (đóng mặc định), ở `vision-session-detail.tsx:110` (`<VisionProgressTimeline ... onProgress={setProgress}/>`). Phiên legacy (không phải v4) có timeline riêng ở `vision-dashboard.tsx:318` trong khối "Advisory session", không liên quan `VisionSessionDetail` (graph `vision-dashboard.md` mục 9 xác nhận).
- Ràng buộc quan trọng: timeline không được unmount. Nó đẩy `onProgress` -> `progress` (`vision-session-detail.tsx:23`) -> `terminalProgress` và `live` (`:24-25`), và gọi `onActivity` -> làm mới bảng thao tác (`vision-dashboard.tsx:143-180`). Nó đang luôn được mount kể cả khi Disclosure đóng (`<details>` vẫn giữ con trong DOM).
- Spec Playwright hiện click `summary` "Technical details" rồi tìm region "Advisory session progress" (`workers/playwright/src/vision-dashboard.spec.ts:335, 412, 627-628`) và có dòng `not.toBeVisible` (`:813`). Tab mặc định phải vẫn là timeline.

Vị trí đề xuất cho tab Log: **thay dòng 110 bằng `Tabs` hai tab ("Progress" mặc định, "Log")**, vẫn bên trong "Technical details", đúng nghĩa "cạnh timeline".
- Vì sao: (a) đúng yêu cầu contract (log cạnh timeline) và không đổi layout phần còn lại của trang; (b) trang không có sẵn thanh tab nào để thêm, và gói cả trang vào `Tabs` sẽ đổi bố cục live workspace mà Playwright đang phủ (vi phạm non-goal "không đổi timeline ngoài chỗ gắn tab"); (c) `Tabs` Radix sẵn có ở `components/ui/tabs.tsx` và đang dùng cùng kiểu ở `runs/[id]/page.tsx:134-142` (`TabsList ... className="h-auto w-full flex-wrap justify-start sm:w-fit"`), cho role tablist/tab/tabpanel và phím mũi tên miễn phí.
- Chi tiết bắt buộc: `TabsContent` của "Progress" phải có `forceMount` kèm `className="data-[state=inactive]:hidden"`. Đã đối chiếu mã Radix 1.2.1: `forceMount` làm `Presence present` luôn true nên **không** tự `hidden` (`@radix-ui/react-tabs/dist/index.mjs:168-175`), phải tự ẩn bằng CSS. Tab "Log" dùng mặc định (Radix chỉ mount khi được chọn) để **không có request nào khi chưa mở tab**.
- Khả năng tìm thấy: Technical details đóng mặc định, nên thêm một nút/link "View session log" cạnh "View exploration report" (`:100`), cùng mẫu: mở Disclosure bằng ref (`reportRef.current.open = true` ở `:100`; `Disclosure` nhận `ref`, `:101` đang dùng), rồi đặt `diagTab = "log"`.
- Phương án đã loại: (B) Tabs bao cả trang (đổi bố cục, rủi ro Playwright); (C) thêm Disclosure thứ ba "Session log" (không phải "tab" như user nói, và `<details>` mount con khi đóng nên phải gắn `onToggle` để chặn fetch; nhưng là phương án dự phòng rẻ nhất nếu `Tabs` gây rắc rối).

Trang run riêng
- Có: `/runs/[id]` (`runs/[id]/page.tsx`), `Tabs defaultValue="overview"` gồm Overview / Evidence / Activity (`:133-142`); Activity render `<ActivityTimeline ... live={cancellable}/>` (`:166-168`), `cancellable = status queued|running` (`:94`). Thêm tab "Log" ở đây là một `TabsTrigger` + một `TabsContent` (hợp lý, cùng mẫu). Mỗi lượt xem run rẻ như phiên. Đề xuất làm sau phase phiên (cần BE có route log theo run). Trang này chưa thuộc graph nào.
- Ngoài phạm vi: timeline run/generation ở `generation-dashboard.tsx:200, 226` (không đụng).

Trạng thái phiên ảnh hưởng thế nào (state ở `generation-types.ts:89`: queued | running | completed | unavailable | cancelled; `live` tính ở `vision-session-detail.tsx:25`)
- queued: chưa có dòng nào dự kiến; empty kèm "dòng log tới sau vài giây"; tự làm mới (live = true).
- running: tự làm mới 15 s khi tab đang hiện (câu 2).
- completed / unavailable (hỏng) / cancelled: tải một lần + một lần tải lại trễ ~8 s sau khi `live` chuyển true -> false, để bắt dòng `vision.session.finished` và dòng cuối của worker (fluent-bit tail `Refresh_Interval 5`, `observability/fluent-bit/fluent-bit.conf:16`; `Flush 1` ở `:2`). Sau đó không tự làm mới nữa.
- Phiên cũ: Loki giữ 720 h (`observability/loki/loki-config.yaml:25`, ADR-051 dòng 40) và trước 2026-12-13 pipeline không đẩy gì lên Loki trên máy này (ADR-051 mục Context: dòng cuối trong Loki là 2026-11-22). Phiên quá 30 ngày hoặc nằm trong khoảng đó sẽ **luôn rỗng**: empty state phải nói "không còn/không có log của phiên này" chứ không nói "chờ độ trễ".
- Phiên legacy (không v4): đề xuất **không** hiện tab Log (cùng điều kiện `session.trace_version === "v4"` như timeline, `:110`); nếu PM muốn hiện cho cả legacy thì render panel đứng riêng (không `Tabs`) trong Technical details. Xem ASK_PM.

---------------------------------------------------------------------

## 2. Mẫu lấy dữ liệu

api-client / generation-api
- `apiRequest<T>(apiUrl, path, init)` (`api-client.ts:16-30`): `Accept: application/json`, `credentials: "include"` (cookie phiên; **không có** header tenant, kiểm ở test `generation-api.test.ts` `X-Tenant-Id == null`), CSRF chỉ cho method ghi (`:21`). Lỗi -> `ControlPlaneError(status, message, code?, detail?)` (`:1-7, :23-28`), `code` lấy từ `detail.code`.
- Mẫu hàm gần nhất: `listVisionProgress(apiUrl, id, after?)` (`generation-api.ts:79`) và `getVisionResult(apiUrl, sessionId, signal?)` (`:84-86`, có `signal`, `cache: "no-store"`). Hàm mới `getVisionLog` theo mẫu `getVisionResult` + query `URLSearchParams` như `getVisualLocators` (`:106-110`).
- Mã lỗi dịch bằng map trong model: mẫu `failureMessages` / `visionFailureMessage` (`vision-provider-model.ts:73, :136-137`); lỗi 401/403/404 được coi là "bị từ chối" ở `vision-session-detail.tsx:54, :67`.

Timeline hiện lấy dữ liệu thế nào
- `VisionProgressTimeline`: tải lần đầu `listVisionProgress` (`vision-progress-timeline.tsx:46,57`); phiên `live` mở SSE `EventSource(... /activities/stream)` (`:66`); SSE lỗi -> poll 5 s với `after = newest - 10 s` (`resumeAfter` `:16-19`, `:55`); không `live` -> tải một lần (`:58-61`). Gộp theo id bằng `orderedVisionProgress` (`vision-progress-timeline-model.ts:54`).
- `createHeldCache` (`vision-operation-model.ts:52`) là cache refcount cho blob URL ảnh frame; **không áp dụng** cho log (dữ liệu là JSON, không có tài nguyên cần thu hồi).
- Gom làm mới `nextRefresh` (`vision-operation-model.ts:34`) áp cho 4 GET của bảng thao tác, cũng không liên quan.
- Mẫu "làm mới thưa, chỉ khi tab đang thấy, không chồng lượt" đã có: checklist `watchMs = 15000` (`checklists/[id]/page.tsx:38`), vòng `setInterval` có `document.visibilityState !== "visible"` và cờ `watching.current` chống chồng (`:312-326`), dọn bằng `clearInterval` ở cleanup.

Đề xuất cho "log của phiên" (đồng ý với hướng trong prompt, chốt số):
1. Chưa mở tab Log: **0 request** (Radix không mount).
2. Mở tab: tải 1 lần (`limit=500`), AbortController; hiện skeleton.
3. Nút "Refresh" thủ công luôn có (vô hiệu trong lúc đang tải).
4. Tự làm mới **chỉ khi** `live` = true (prop `live` từ `vision-session-detail.tsx:25`) **và** tab đang hiện **và** `document.visibilityState === "visible"`: mỗi **15 s** (cùng `watchMs` của checklist), không chồng lượt (cờ in-flight), huỷ khi unmount. Lần làm mới dùng `after = newest.timestamp - 10 s` và gộp theo `id` (cùng cách `resumeAfter`), để một lượt chỉ tải phần đuôi.
5. Khi `live` chuyển true -> false lúc tab đang hiện: đúng **1** lần tải lại sau ~8 s rồi dừng.
6. Không SSE/WebSocket, không polling vô hạn: ngoài phạm vi và Loki tail không nằm trong contract.
- Chi phí: phiên đang chạy mở tab = 4 request/phút (+1 lần lúc mở, +1 lần cuối). Nền hiện tại của một phiên đang chạy đo ở QA phase 5 r2 là 77 request `/api/v1/` trong ~61 s (providers 13, result 12, trace 9, locators 9, stream 5; `plan/20261213-1039-log-redesign/reports/phase-05/qa-r2.md`) -> thêm 4/phút là khoảng +5%, và 0 khi tab Log đóng hoặc phiên đã kết thúc. Nếu dùng 10 s sẽ là 6/phút (+8%); khuyến nghị 15 s vì độ trễ fluent-bit đã vài giây nên 10 s không cho thêm thông tin.
- Chuyển tab đi/về làm Log unmount/mount lại (mất bộ lọc, 1 request khi quay lại). Chấp nhận để đơn giản; nếu thấy khó chịu thì mount `forceMount` + prop `active` (không cần ở v1).

---------------------------------------------------------------------

## 3. UI

Thành phần sẵn có để tái dùng
- Khung: `Section` (`components/section.tsx:10-24`), tiêu đề `h2`, `actions` cho nút Refresh/Copy; `Notice` tone info/warning/danger (`agent-ui.tsx` `Notice`); `Hint`, `Code`, `CodeBlock` (`max-h-96 overflow-auto`, `whitespace-pre-wrap [overflow-wrap:anywhere]`), `Disclosure variant="plain"`.
- Badge level: `StatusBadge status={level} tone={...}` (override `tone` có ở `status-badge.tsx:18`; `StatusTone` = neutral|success|danger|warning|muted ở `status-model.ts:1`). Map: error/critical -> danger, warn/warning -> warning, info -> neutral, debug -> muted. Không có tone "info" riêng, `neutral` đủ.
- Ô lọc: `Input type="search"` (mẫu `admin/page.tsx:186`, `checklists/_components/review-table.tsx:27`), `NativeSelect` + `FormField` (`agent-ui.tsx`, dùng ở `vision-dashboard.tsx` form tạo phiên).
- Trạng thái: `LoadingState/EmptyState/ErrorState` (`states.tsx`) là khung `py-12` dạng thẻ, quá to cho một tab con; đề xuất `Skeleton` (mẫu `runs/[id]/page.tsx:79-83`, `aria-busy`) cho loading, `Notice` cho lỗi/empty. Sao chép: `navigator.clipboard.writeText` + `toast` của sonner, thất bại thì `toast.error` (mẫu `admin/page.tsx:102-109`; `checklists/[id]/page.tsx:466`).
- Bảng: `DataTable` (`data-table.tsx`, có chế độ `stacked` dưới 640 px) có sẵn nhưng không hợp để mở rộng JSON trong hàng; đề xuất danh sách `<ol>/<li>` kiểu timeline (`vision-progress-timeline.tsx:93`) thay vì bảng.

Bố cục dòng log (đề xuất)
- Hàng: `time` (`HH:MM:SS.mmm` local, `<time dateTime>` kèm `title` = ISO đầy đủ) | badge level (có chữ, không chỉ màu) | `service` (muted, mono) | `event` (mono, đậm) | `message` (ngắt dòng `[overflow-wrap:anywhere]`). Viền trái 2 px theo level như `border-l-2 pl-3` của timeline (`:93`), thêm `border-l-destructive` cho error. Nút "Copy" nhỏ ở cuối hàng.
- Mở rộng: dòng có `fields` khác rỗng thì có `Disclosure variant="plain"` "Fields" -> `CodeBlock` `JSON.stringify(fields, null, 2)`. Bàn phím: `summary` là phần tử focus được sẵn.
- Container cuộn: `max-h-[28rem] overflow-y-auto scrollbar-thin` (class đã dùng ở `:92`), `role="region" aria-label="Log lines" tabIndex={0}` (vùng cuộn phải focus được); sắp xếp theo thời gian tăng dần; giữ vị trí đáy như timeline (`follow` nếu còn cách đáy <40 px, `:92`, `:86`). **Không** đặt `aria-live` trên danh sách (timeline có `aria-live="polite"` ở `:92`; với log tự làm mới 15 s sẽ đọc từng dòng, gây ồn). Đặt riêng một `role="status"` cho dòng tóm tắt đếm.
- Lọc phía client trên dòng đã tải: level (ngưỡng "All / Warn+ / Error"), service (`NativeSelect`, giá trị lấy từ các dòng đang có), ô tìm (không phân biệt hoa/thường trên `event + message + service + fields` đã stringify, dùng `useDeferredValue`; tối đa ~1000 dòng nên không cần debounce/virtualization). Nút "Clear filters" khi có lọc.
- Tóm tắt: "Showing 42 of 500 loaded lines" (N = sau lọc, M = đã tải; `role="status"`). Khi `truncated`: Notice info "Showing the newest 500 lines; older lines were not loaded." kèm nút "Show warnings and errors only" gọi lại với `min_level=warn` (cần BE hỗ trợ; vì lọc client chỉ thấy phần đã tải).
- Giới hạn hiển thị: FE xin `limit=500` (mặc định), BE giới hạn trần (<= 1000; Loki `max_entries_limit_per_query: 5000`, `loki-config.yaml:27`). Không virtualization (không thêm dependency); 1000 hàng nhẹ chấp nhận được.
- "Copy shown lines": ghép NDJSON các dòng đang hiển thị (sau lọc), để dán vào ticket.

Trạng thái
- loading (lần đầu): Skeleton + `aria-busy`. Làm mới: giữ dòng cũ, nút Refresh đổi nhãn "Refreshing...".
- empty, ba nghĩa (hàm thuần `emptyReason`): (a) phiên `live` hoặc vừa kết thúc <2 phút: "No log lines yet. Lines reach the log store a few seconds after they are written."; (b) phiên kết thúc đã lâu, trong hạn giữ: "No log lines were stored for this session."; (c) phiên quá `retention_hours`: "Logs are kept for 30 days; this session is older." (dùng `window` + `retention_hours` BE trả).
- lọc ra 0 dòng: "No lines match the filters." + Clear filters.
- lỗi: 503 `log_store_unavailable` -> `Notice tone="danger" role="alert"` "The log store is unavailable. The session itself is not affected." + nút Retry; 504 `log_store_timeout` tương tự; lỗi khi **làm mới** thì giữ dòng đang có và chỉ hiện Notice warning. Mã chưa biết -> chuỗi chung (như `visionFailureMessage`).
- không quyền: 401/403/404 -> "You do not have access to this session's log." và xoá dòng đang có (mẫu `vision-session-detail.tsx:54, :67`).
- Ngôn ngữ UI: toàn bộ màn Vision dùng tiếng Anh inline (`vision-dashboard.tsx`, `vision-session-detail.tsx`); giữ tiếng Anh, không tạo file "words" như checklist.

Responsive / A11y / theme
- >=640 px: hàng ngang. <640 px: tầng 1 `time · level · service`, tầng 2 `event` rồi `message`; thanh lọc `grid gap-2 sm:grid-cols-[1fr_auto_auto]`; nút Copy luôn có (không phụ thuộc hover). Cha đã có `min-w-0` và `[overflow-wrap:anywhere]` (`vision-dashboard.tsx:~214`).
- ARIA tab: từ Radix (role tablist/tab/tabpanel, `aria-controls`, mũi tên trái/phải); `TabsList aria-label="Session diagnostics"`.
- Contrast: chỉ dùng tổ hợp `StatusBadge` đã có (`status-badge.tsx:8-14`) và token trong `globals.css`; **chưa đo contrast bằng công cụ**, QA nên đo ở cả sáng/tối.
- Thông tin không chỉ truyền bằng màu (chữ level + viền).

---------------------------------------------------------------------

## 4. Test

- Framework: `node --experimental-strip-types --test` (`apps/dashboard/package.json:10`). Không vitest, không React Testing Library, không jsdom. Hệ quả: chỉ test được file `.ts` (không `.tsx`); import trong file test/model phải có đuôi `.ts` hoặc chỉ là `import type` (bị xoá) — xem `generation-api.test.ts:4-5`, `activity-timeline-model.test.ts:5-9`. Graph `vision-dashboard.md` mục "Test unit" cũng ghi: component `.tsx` chưa có test riêng, UI được phủ bởi Playwright `workers/playwright/src/vision-dashboard.spec.ts` (chạy khi có `VISION_DASHBOARD_URL`, `:5`).
- Mẫu test model thuần: `activity-timeline-model.test.ts` (assert/strict + node:test). Mẫu test API: `generation-api.test.ts:6-22` (gán `globalThis.fetch`, dựng `Request`, kiểm URL/headers/body, `finally` khôi phục).
- Lệnh (trong `apps/dashboard`, hoặc `pnpm --filter @auto-at/dashboard <script>`): `npm test`, `npx tsc --noEmit` (script `typecheck`), `npx eslint .` (script `lint`).
- **Baseline đã chạy lại hôm nay** (cây bẩn như hiện tại): `npm test` -> tests 249, pass 249, fail 0, 1.5 s, exit 0; `npx tsc --noEmit` -> exit 0; `npx eslint .` -> exit 0. Khớp con số 249 của phase 7. Cảnh báo `"type": "module"` của node là không liên quan, đã có từ trước.
- Test cần viết:
  - `log-model.test.ts`: chuẩn hoá level (`warning`/`warn`/`critical`/lạ -> info), tone theo level, lọc (level, service, tìm trong `fields`, kết hợp, không phân biệt hoa thường), gộp theo `id` + sắp xếp ổn định + khử trùng với phần chồng 10 s, nhãn tóm tắt "N of M" và `truncated`, `emptyReason` (live/vừa xong/đã lâu/quá hạn), `nextAutoRefresh` (live+tab+visible -> 15 000; thiếu một điều kiện -> null; vừa hết live -> 1 lần trễ 8 000 rồi null), `logFailureMessage` (503/504/mã lạ/401/403/404), `logLineText` (chuỗi để copy, không rò khoá thừa), dòng không có `fields`, dòng message rất dài.
  - `generation-api.test.ts`: `getVisionLog` dựng đúng URL + query (`limit`, `after`, `min_level`), `credentials: "include"`, không header tenant, truyền `signal`, lỗi 503 giữ `status` và `code` chứ không giữ phần dư của `detail`.
  - Playwright (spec fixture, chạy khi có server fixture): route mock `**/vision/explorations/*/logs` — danh sách có error, lọc theo level, mở fields, empty live, lỗi 503 + Retry. Lưu ý spec hiện có route chung `**/api/v1/**` (`:73`) và nhiều route riêng; mock mới phải đăng ký sau route chung. Không chạy được ở khảo sát này.
- Không thể test component bằng render ở repo này; đây là hạn chế đã biết, báo cáo cook phải nói rõ phần nào "chỉ model được test, UI chưa xem".

---------------------------------------------------------------------

## 5. Danh sách file đề xuất và hợp đồng BE

| Đường dẫn | Tạo/Sửa | Lý do | Ladder (file tạo mới) |
|---|---|---|---|
| `apps/dashboard/app/components/log-model.ts` | TẠO | Logic thuần: level/tone, lọc, gộp, empty/error/auto-refresh, text để copy. Tên trung lập vì phiên và run dùng chung | Tái dùng mẫu `vision-progress-timeline-model.ts:54` (`orderedVisionProgress`: sắp xếp + khử trùng theo id), `vision-provider-model.ts:73,136` (map mã lỗi -> chuỗi), `status-model.ts:1` (`StatusTone`), `vision-operation-model.ts:34` (kiểu hàm thuần trả "bước tiếp"). Không có hàm lọc/tìm log nào sẵn để dùng: viết mới, nhỏ |
| `apps/dashboard/app/components/log-model.test.ts` | TẠO | Bắt buộc theo AGENTS.md ("thay đổi hành vi kèm test"); mẫu `activity-timeline-model.test.ts` | Theo mẫu test sẵn, không framework mới |
| `apps/dashboard/app/components/log-panel.tsx` | TẠO | Một panel dùng chung cho phiên và run; nhận `load(params, signal)` và `live` từ cha nên không import API, dễ thêm run | Ghép từ `Section`, `Notice`, `Hint`, `Code`, `CodeBlock`, `Disclosure` (`agent-ui.tsx`), `StatusBadge` tone override, `Input`, `NativeSelect`, `Button`, `Skeleton`, sonner. Vòng làm mới theo `checklists/[id]/page.tsx:312-326`. Viết mới chỉ phần ghép và vòng refresh; **không** tạo hook/thư viện chung, không thêm dependency |
| `apps/dashboard/app/components/vision-session-detail.tsx` | SỬA | Bọc dòng 110 trong `Tabs` (Progress mặc định, `forceMount` + `data-[state=inactive]:hidden`; Log), thêm link ở `:100`, state `diagTab` + ref cho Disclosure "Technical details" (`:104`) | Cây đang bẩn: đọc `git diff` trước. Không đổi props của `VisionProgressTimeline` |
| `apps/dashboard/app/generation-types.ts` | SỬA | Thêm `LogLine`, `LogPage` cạnh `VisionProgressActivity` (`:121`) | File chung 16 import: chỉ thêm export, không đổi type cũ |
| `apps/dashboard/app/generation-api.ts` | SỬA | Thêm `getVisionLog(apiUrl, sessionId, {limit, after, minLevel}, signal)` sau `:81` | Theo `getVisionResult` (`:84`) + `getVisualLocators` (`:106`) |
| `apps/dashboard/app/generation-api.test.ts` | SỬA | Test hàm mới | Mẫu `:6-22` |
| `workers/playwright/src/vision-dashboard.spec.ts` | SỬA | Case UI có mock `/logs` (không chạy được ở khảo sát) | Mẫu `page.route` ở `:143, :280, :291` |
| `docs/graphs/vision-dashboard.md` | SỬA | Thêm mô tả Log tab ở mục "Vì sao..."/"Chạm vào đây..." + `hgraph add vision-dashboard` cho 3 file mới | `hgraph add` rồi `hgraph sync vision-dashboard --apply` |
| (phase run) `apps/dashboard/app/run-api.ts` + `runs/[id]/page.tsx` | SỬA | `getRunLog`, tab Log cạnh Activity (`:133-142`) | Dùng lại `LogPanel`; `runs/[id]/page.tsx` chưa thuộc graph: nên `/h-graph` đặt tên "run-dashboard" thay vì nhồi vào graph khác |

Không đụng: `vision-progress-timeline.tsx`, `vision-dashboard.tsx`, `api-client.ts`.

Hợp đồng dữ liệu cần từ BE (đề xuất để phiên chính chốt)

`GET /api/v1/vision/explorations/{session_id}/logs?limit=500&after=<ISO>&min_level=<debug|info|warn|error>[&service=<name>]`
- Tenant/quyền: BE kiểm phiên thuộc tenant của người gọi trước khi chạm Loki. Lưu ý: dòng log **không có tenant** (`JsonFormatter` chỉ gắn `correlation_id`, `trace_id`, `span_id`, `run_id`, `attempt`, `infrastructure/observability/logging.py:63-80`; nhãn Loki chỉ `service,environment,level`, `fluent-bit.conf:42`), nên lọc tenant **chỉ** có thể làm bằng cách tra phiên của tenant rồi truy vấn theo `session_id`/`correlation_id` của phiên đó. FE không thể và không nên lọc tenant.
- Trần: `limit` mặc định 500, tối đa 1000; BE tự giới hạn khoảng thời gian (từ lúc tạo phiên đến lúc kết thúc + đệm).
- Response 200:
```
{
  "session_id": "uuid",
  "items": [
    {
      "id": "string",              // ổn định: dùng làm key React và để khử trùng (vd Loki ts ns + hash stream)
      "timestamp": "2026-12-17T11:02:03.123456Z",   // ISO UTC, từ Loki entry (Fluent Bit đã gỡ khoá timestamp, nhãn level/service nằm ở stream)
      "level": "debug|info|warning|error|critical", // formatter phát "warning" (logging.py:64), FE chuẩn hoá cả "warn"
      "service": "control-plane|temporal-worker|playwright-worker|...",
      "event": "vision.session.finished",
      "message": "string (đã redact)",
      "fields": { }                // phần còn lại của JSON dòng log, chỉ các khoá cho phép, đã redact; có thể {}
    }
  ],
  "returned": 500,
  "truncated": false,              // còn dòng cũ hơn chưa trả (BE lấy limit+1)
  "window": { "from": "ISO", "to": "ISO" },  // khoảng thực sự đã truy vấn
  "retention_hours": 720
}
```
- `items` sắp tăng dần theo `timestamp` rồi `id`; BE chọn `limit` dòng **mới nhất** khi vượt. `after` (ISO): chỉ trả dòng `timestamp > after` (FE trừ 10 s tự lo). `min_level`: chọn theo nhãn `level` của Loki (rẻ).
- Lỗi: 401/403/404 như các route vision khác (`detail` chuỗi); 503 `detail.code = "log_store_unavailable"`; 504 `"log_store_timeout"`; 422 tham số sai; (tuỳ chọn) 429 `"log_rate_limited"`. `apiRequest` đã đọc `detail.code` (`api-client.ts:26`).
- Đừng đưa vào `fields`: bất kỳ giá trị người dùng gõ, URL có query, header, token. ADR-051 đã nói `vision.dom.page_text` chỉ mang số đếm (`workers/playwright/src/vision-dom.ts:491-493`: `page_text_items/filtered/truncated`), không có nội dung trang. BE nên dùng allowlist thay vì blacklist.
- Phase run: `GET /api/v1/runs/{run_id}/logs` cùng schema (đổi `session_id` thành `run_id`).

---------------------------------------------------------------------

## 6. Dấu vết Grafana

- **Phía dashboard: không có.** `grep -ri "grafana|:3001|run-investigation|loki" apps/dashboard` (trừ node_modules, .next) -> rỗng. Không có link "mở Grafana" nào trong UI. `docs/graphs/vision-dashboard.md` cũng không nhắc Grafana. Việc bỏ Grafana **không đòi sửa mã dashboard**.
- Ngoài dashboard (không thuộc FE; liệt kê để phiên chính giao):
  - `README.md:307-316` (đoạn "Project logs also go to Loki (Grafana, `GRAFANA_PORT`, dashboard "run investigation")" và hướng dẫn truy vấn Loki trong container).
  - `docs/operations.md:3, 7, 19, 27` ("Grafana is local-only at http://localhost:3001; product users have no..."; câu "choose Grafana authentication/RBAC"). Mô tả này đổi nghĩa: người dùng sản phẩm sẽ đọc log của phiên mình qua dashboard.
  - `docs/vision-agent-operations.md:272-305` (mục "Investigate worker failures in Grafana": chỉ dẫn mở "Auto-AT Run Investigation"), cùng `:362, :420, :433`.
  - `docs/adr/051-log-design.md:40` (cột "reader" của layer 1: "an operator, in Grafana/Loki or `docker logs`") và `:178` ("No change of Loki or Grafana"). ADR đã `accepted`: nên ghi ADR mới supersede một phần thay vì sửa nội dung cũ.
  - `.env.example:145-148` (`GRAFANA_PORT/ADMIN_USER/ADMIN_PASSWORD`), `docker-compose.yml:320-345` (service `grafana`, volume `grafana-data`), `observability/grafana/` (Dockerfile, provisioning, `dashboards/run-investigation.json`).
  - `tests/test_observability_compose.py:30-34, 57-62` đang **khẳng định** compose có grafana, Dockerfile grafana và provisioning; sẽ đỏ khi bỏ Grafana nếu không sửa cùng lúc.
- Lưu ý ngược: dashboard "Run Investigation" cho người vận hành lọc theo id (session/operation/correlation/trace/run) và hiện panel "top failure" (`docs/vision-agent-operations.md:298-305`); tab Log theo phiên không thay thế các truy vấn xuyên phiên này. Đề xuất ghi vào ADR mới rằng người vận hành dùng `docker compose exec loki` / `docker logs` (cách README đã mô tả).

---------------------------------------------------------------------

## 7. Đề xuất chia phase FE và rủi ro

Phase FE-1 — Model + API + types (không UI)
- Mục tiêu: `log-model.ts` + test, `LogLine`/`LogPage`, `getVisionLog` + test.
- File sở hữu: `components/log-model.ts`, `components/log-model.test.ts`, `generation-types.ts`, `generation-api.ts`, `generation-api.test.ts`.
- Phụ thuộc BE: chỉ cần **schema chốt** (câu 5), không cần endpoint chạy. Làm song song với BE. QA: không (chạy unit/tsc/eslint, báo output thật).

Phase FE-2 — Panel + tab trong trang phiên
- Mục tiêu: `log-panel.tsx`, bọc `Tabs` trong Technical details, link "View session log", làm mới theo câu 2.
- File sở hữu: `components/log-panel.tsx`, `components/vision-session-detail.tsx`, `docs/graphs/vision-dashboard.md` (+ `hgraph add`).
- Phụ thuộc BE: endpoint thật (hoặc fixture của harness ở cổng 3108 như phase 5). **Cần QA**: xem bằng agent-browser ở 3 chiều rộng (~400, ~768, ~1280), sáng/tối; phiên đang chạy, thành công, thất bại, đã huỷ, phiên cũ; đếm request 60 s ở tab Log mở/đóng (kỳ vọng +4/phút / 0); Loki tắt -> 503; phiên rất nhiều dòng; kiểm tra tab Progress vẫn mount khi chuyển sang Log (timeline vẫn nhận SSE); đo contrast level badge. Cập nhật Playwright spec.

Phase FE-3 — Tab Log cho run (tuỳ chọn, sau khi BE có route run)
- File sở hữu: `run-api.ts`, `runs/[id]/page.tsx`, graph mới cho trang run (đề xuất `/h-graph`, tên "run-dashboard"). Phụ thuộc BE: `GET /runs/{id}/logs`. QA: nhẹ (một lượt xem ở 2 chiều rộng).

Phase dọn dấu vết Grafana: không phải FE (dashboard sạch); giao BE/ops cùng phase bỏ compose (danh sách ở câu 6), và phải làm **sau** khi FE-2 qua QA để không có thời điểm nào người dùng không có chỗ đọc log.

Rủi ro
- Phiên rất nhiều dòng: trần 500/1000 + `truncated` + lọc `min_level` phía BE; không virtualization nên đừng nâng trần quá 1000 mà không đo. Nếu một phiên có 10 000 dòng, người dùng chỉ thấy 500 dòng mới nhất và dễ bỏ sót dòng lỗi sớm: nút "Show warnings and errors only" là lối thoát; cần BE hỗ trợ `min_level`.
- Log trống do độ trễ: fluent-bit `Refresh_Interval 5` + `Flush 1` + Loki -> vài giây; dòng `vision.session.finished` có thể tới sau khi `live` đã false (lý do có lượt tải lại trễ 8 s). Phiên cũ trước 2026-12-13 và phiên quá 30 ngày rỗng vĩnh viễn: empty state phải phân biệt (câu 3).
- Làm tăng tải nền: nếu cook quên điều kiện "tab đang hiện" hoặc "visible" thì interval chạy ngầm cho mọi phiên đang mở; Radix không mount tab Log khi chưa chọn nên điều kiện đầu có sẵn, cần test cho `nextAutoRefresh`.
- Lỡ unmount timeline: nếu `forceMount` thiếu `data-[state=inactive]:hidden` timeline hiện cả hai tab; nếu bỏ `forceMount` thì `progress`/`live` ngừng cập nhật (phiên có thể bị coi là còn chạy mãi, đóng SSE) — tín hiệu hỏng: phiên xong mà ledger còn "đang chạy" khi đứng ở tab Log.
- Lộ thông tin nhạy cảm: log chứa `path` có id, `error_type`, id phiên/hoạt động, tên service; đều đã qua `redact` ở nguồn và `redact.lua`. Không nên coi FE là lớp bảo vệ: BE phải allowlist `fields` và kiểm tenant; FE hiển thị nguyên văn nên ảnh chụp màn hình QA có thể chứa id nội bộ, không được đính vào báo cáo công khai. Tab Log mở dữ liệu vận hành cho người dùng sản phẩm, đối lập với `docs/operations.md:3` ("product users have no (Grafana access)"): đây là thay đổi tư thế bảo mật cần ADR và quyết định ai được xem (ASK_PM).
- Clipboard: `navigator.clipboard` chỉ có ở ngữ cảnh an toàn (https/localhost); thất bại phải có toast, không im lặng.
- Cây bẩn: `vision-session-detail.tsx` và `generation-api.ts` đang có thay đổi chưa commit của plan trước; sửa chồng phải đọc `git diff`. `hgraph check --changed` có false positive với file tracked chưa commit (theo ghi chú đã có): chạy `hgraph check` rồi đọc exit code trực tiếp.

---------------------------------------------------------------------

ASK_PM
- question: Ai được xem tab Log của phiên: mọi thành viên có quyền đọc project (như màn hình phiên hiện nay), hay chỉ `tenant_admin` (vai trò đọc từ `/api/v1/auth/me`, `vision-dashboard.tsx:99`, đang dùng cho `canDelete`)?
  context: log có `path`, id nội bộ, `error_type`; trước đây chỉ người vận hành xem qua Grafana (`docs/operations.md:3`). Nếu chọn `tenant_admin`, FE ẩn tab (đã có `canDelete`-style prop) và BE vẫn phải kiểm quyền.
  blocked_on: FE-2 (có hiện tab cho mọi người hay không); không chặn FE-1.
- question: Phiên legacy (không phải v4) có cần tab Log không?
  context: timeline của legacy nằm ở chỗ khác (`vision-dashboard.tsx:318`); phiên legacy rất cũ nên hầu như chắc chắn rỗng (quá 30 ngày hoặc trước 2026-12-13). Mặc định đề xuất: chỉ v4.
  blocked_on: FE-2 (một điều kiện render).
- question: Có làm tab Log cho trang run (`/runs/[id]`) trong plan này không, hay để plan sau?
  context: cần BE thêm `GET /runs/{id}/logs`; FE chỉ thêm ~1 tab nhờ `LogPanel` dùng chung. Mặc định đề xuất: FE-3 tuỳ chọn.
  blocked_on: FE-3.

---------------------------------------------------------------------

GRAPH_UPDATE
- graph đã cập nhật: không cần — đây là khảo sát, không thêm/xoá file, không đổi quan hệ import.
- file mới đã đưa vào graph: không có.
- hgraph check --changed: không chạy (không dùng --changed theo yêu cầu; không có thay đổi sản phẩm). Đã chạy `hgraph brief` và `hgraph impact` (exit 0). Khi cook: `hgraph add vision-dashboard components/log-model.ts components/log-model.test.ts components/log-panel.tsx`, `hgraph sync vision-dashboard --apply`, rồi `hgraph check` (đọc exit code, không qua pipe). Đề xuất lập graph mới "run-dashboard" nếu làm FE-3 (trang run chưa thuộc graph).

Kiểm chứng đã chạy (output thật, `apps/dashboard`, cây bẩn)
- `npm test`: tests 249, pass 249, fail 0, duration 1515 ms, exit 0.
- `npx tsc --noEmit`: exit 0.
- `npx eslint .`: exit 0.
- Chưa mở trình duyệt, chưa xác minh bằng mắt, chưa đo request thật cho tab Log (chưa tồn tại). Con số 77 request/phút là từ QA phase 5 r2, không phải đo lại hôm nay.
- Không có tiến trình/container nào do tôi mở; không cần dọn.
