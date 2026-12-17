STATUS: DONE (khảo sát chỉ đọc; chưa đo trên stack đang chạy, xem "Cần đo thêm")

CONTEXT_CHECK
- conventions: AGENTS.md (đã đọc, do hook nạp); docs/code-standards.md (hgraph brief báo 3 mục; không có quy tắc nào ràng buộc việc khảo sát này; chưa đọc từng mục vì không sửa code)
- graphs: không graph nào phủ `apps/dashboard` theo hgraph brief (brief báo "không graph nào phủ vùng này" khi hỏi cả thư mục). `docs/graphs/vision-dashboard.md` và `checklist-dashboard.md` chưa mở lại: các file dưới đây đọc trực tiếp từ source.
- blast radius: hgraph brief trên thư mục báo 0 file bị phụ thuộc / 0 phụ thuộc (hỏi theo thư mục nên không có số thật; chưa chạy `hgraph impact` từng file)

Quy ước đường dẫn: mọi `file:line` dưới đây tính từ `apps/dashboard/app/`.

## 1. Polling / luồng lặp (tất cả chỗ tìm thấy bằng grep setInterval/setTimeout/EventSource/visibilityState)

Không có SWR / react-query / refetchInterval. Không có `console.*` ở code sản phẩm (chỉ test, xem mục 5). Không có `visibilitychange` ở bất kỳ nơi nào, và `visibilityState` chỉ được kiểm ở đúng MỘT chỗ (checklist watch).

| # | Chỗ | Endpoint | Chu kỳ | Điều kiện dừng | Trang |
|---|---|---|---|---|---|
| P1 | `vision-dashboard.tsx:112-121` | `GET /api/v1/vision/providers` (`getVisionProviders`) | 5 s | CHỈ dừng khi provider đang chọn không phải bridge (`isBridgeProvider`, `components/vision-provider-model.ts:6`: `codex_cli`/`claude_cli`). KHÔNG phụ thuộc có session đang chạy hay không; không dừng khi tab ẩn | trang Vision (`page.tsx` render `vision-dashboard`) |
| P2 | `components/vision-session-detail.tsx:44-72` | 3 GET song song mỗi vòng: `getVisionResult`, `getVisualTrace`, `getVisualLocators` (`generation-api.ts:84,87,106`) | 5 s (`:68`) | lặp khi `shouldPollVisionResult` đúng (`components/vision-operation-model.ts:19-22`: exploration queued/running, hoặc generation queued/generating, hoặc report pending). Dừng khi xong / 401-403-404. Không dừng khi tab ẩn. Tải lại TOÀN BỘ trace + locator trang đầu mỗi lần | session v4 đang chọn |
| P3 | `components/vision-progress-timeline.tsx:33-74` | mount: `GET .../explorations/{id}/activities` (toàn bộ, không con trỏ, `generation-api.ts:79`); sau đó SSE `.../activities/stream` | SSE khi `live`; nếu SSE lỗi hoặc không có EventSource: `setInterval` 5 s (`:45`) gọi lại danh sách đầy đủ | `live=false` -> đọc một lần rồi thôi. Interval fallback KHÔNG tự dừng khi `live` đổi thành false cho tới khi effect chạy lại (deps có `live`, nên dừng ở lần chạy lại) | session v4 (trong "Technical details"), và session không phải v4 (`vision-dashboard.tsx:298`) |
| P4 | `components/vision-progress-timeline.tsx:58-64` + `vision-dashboard.tsx:164,284,298` | mỗi event SSE gọi `onActivity` -> `refreshSelected` (`vision-dashboard.tsx:141-161`) = 4 GET: `getVisualExploration`, `listVisualActions`, `getVisualTrajectory`, `getVisionResult` | một lượt 4 request cho MỖI event nhận được (chỉ chặn chồng lượt bằng `refreshing` ref `:143`, không gom/debounce) | chỉ khi có event | như P3 |
| P5 | `components/vision-live-screen.tsx:115-192` | `GET .../screen/stream` (một kết nối dài, multipart JPEG); dự phòng `GET .../screen` mỗi 1 s (`:145`), cứ 10 lần thử lại stream; stream lỗi tức thời -> thử lại mỗi 1 s tối đa 5 lần (`:174`); stream tự đóng sau vài phút thì nối lại sau 300 ms (`:187`) | 1 s ở chế độ dự phòng | dừng khi `live=false` (effect chạy lại) hoặc unmount; không dừng khi tab ẩn | session đang chạy |
| P6 | `components/activity-timeline.tsx:25-59` | mount: `GET /api/v1/activities?run_id= | correlation_id=` (toàn bộ, `run-api.ts:28`); SSE `/api/v1/activities/stream` khi `live` | không setInterval. Khi SSE lỗi: gọi `refresh()` lại ở MỖI lần `onerror` (`:52-57`) và EventSource tự nối lại -> có thể thành vòng lặp tải toàn bộ danh sách | `live=false` -> một lần duy nhất (`activity-timeline-model.ts:20`, `usesPollingFallback` trả true khi `!live`; nhãn hiện "polling" dù KHÔNG có poll nào, gây hiểu nhầm) | `generation-dashboard.tsx:200,226`, `runs/[id]/page.tsx:155` |
| P7 | `generation-dashboard.tsx:109-116` | `GET generation request` | 2 s | chỉ khi `shouldPollGeneration` (queued/generating, `generation-polling.ts:4`) | trang Generation |
| P8 | `runs/[id]/page.tsx:48-56` | `getGenerationRequest` | 2 s | chỉ khi revisionRequest queued/generating | trang chi tiết run |
| P9 | `checklists/[id]/page.tsx:230-265` | endpoint tổng hợp theo state (`getAnalysis` / `getResolve` / `getChecklistResults`) | 2 s (`:37 pollMs`) | chỉ khi `shouldPollChecklist(state, resolving)`; chống chồng bằng `polling.current` | trang checklist đang analyzing/resolving/running |
| P10 | `checklists/[id]/page.tsx:313-326` | `getChecklist` | 15 s (`:38 watchMs`) | chỉ khi `waitingOnSomeoneElse`; DUY NHẤT chỗ bỏ qua tick khi tab ẩn (`:316`) | trang checklist |

Trang không có polling nào: danh sách run, projects, reviews, admin, agent (grep không thấy interval), login. `app-shell` không poll.

### Ước lượng request/phút (dashboard mở, ĐỌC TỪ CODE, chưa đo)
- Nhàn rỗi, đang ở trang Vision, provider là bridge (codex_cli / claude_cli): P1 = 12 req/phút, mãi mãi, kể cả tab ẩn (trình duyệt chỉ giảm tốc timer nền xuống ~1/s, không chặn chu kỳ 5 s). Một tab như vậy ~ 720 req/giờ ~ 5 800 req/8 giờ, cùng bậc với ~4 300 request đo được ở control-plane. Đây là nghi phạm số 1 (cần xác nhận bằng log: đếm path `/api/v1/vision/providers` trong log `api.request.completed`).
- Nhàn rỗi ở trang khác: 0 (trừ checklist chờ người khác: 4 req/phút khi tab hiện).
- Một phiên vision đang chạy, tab Vision mở: P1 12 + P2 36 (3 req / 5 s) + P4 (4 req x số event; phiên trung bình 63 event, đỉnh 971, event đến dồn từng loạt, mỗi lượt không chồng nhau nên thực tế bị chặn bởi thời gian đáp, ước 4-10 lượt/phút = 16-40 req) + P5 (1 kết nối stream, hoặc 60 req/phút nếu rơi vào dự phòng 1 s) + 1 SSE activities + ảnh frame (mục 3). Tổng ~60-110 req/phút bình thường, ~170 req/phút nếu live screen rơi về dự phòng.

## 2. Activity events

Endpoint và client:
- Run/generation: `GET /api/v1/activities?run_id=|correlation_id=` (`run-api.ts:28`, kiểu `Activity` chỉ có `id, source, stage, status, safe_summary, occurred_at`, `run-api.ts:8` -> dashboard KHÔNG nhận `metadata`/`progress_key` cho loại này). SSE `/api/v1/activities/stream` dựng tay trong `components/activity-timeline.tsx:37-40`.
- Vision: `GET /api/v1/vision/explorations/{id}/activities` (`generation-api.ts:79`) và SSE `.../activities/stream` (`generation-api.ts:80`), kiểu `VisionProgressActivity` có `metadata` (`generation-types.ts:121`).
- Không phân trang, không con trỏ, không `since`. Mỗi lần gọi danh sách = tải hết. Ở P3 chế độ fallback, mỗi 5 s tải lại toàn bộ rồi gộp theo id (`vision-progress-timeline.tsx:38`, `orderedVisionProgress` khử trùng, `vision-progress-timeline-model.ts:100`): phí băng thông tăng theo số event (phiên 971 dòng -> tải 971 dòng mỗi 5 s).
- Ở `runs/[id]/page.tsx:43` activities cũng được tải một lần, nhưng chỉ để lọc `source === "triage"` (`:44`) lấy trạng thái triage (`:74`); phần còn lại vứt.

Component render:
- `ActivityTimeline` ("Pipeline timeline", `components/activity-timeline.tsx:62-107`): mỗi event một dòng: badge status, giờ, `safe_summary`, `source / stage`. Không lọc, không gộp, không tràn-cuộn (không giới hạn chiều cao).
- `VisionProgressTimeline` ("Advisory session progress", `components/vision-progress-timeline.tsx:79-84`): `role="log"`, max-h-96 cuộn, mỗi event một dòng: badge status + nhãn `visionProgressLabel(stage)`, `safe_summary` / giờ, số liệu codex, và với `origin.observed` hiện `metadata.origin` + `metadata.request_kind`, nếu có `metadata.reason_code` thì dịch.
- Nguồn không-render: `latestVisionProgress` / `isVisionModelPending` (`vision-progress-timeline-model.ts:3-6,66-72`) dùng stage để hiện "Agent is thinking" ở live screen (`vision-live-screen.tsx:37,64`).

Trường event thực sự được đọc: `id` (khử trùng + key), `occurred_at` (sắp xếp + giờ), `stage`, `status` (badge), `safe_summary` (chỉ hiện ở hai timeline), `source` (chỉ ActivityTimeline và lọc "triage"), `metadata.origin`, `metadata.request_kind`, `metadata.reason_code`, `metadata.job_id` (ghép cặp codex), `metadata.mode` (== "image"), `metadata.call_sequence`, `metadata.elapsed_ms` (`vision-progress-timeline-model.ts:48-49,60-69`; `vision-progress-timeline.tsx:82`). `progress_key` và `run_id`/`correlation_id` của vision event: không dùng để hiển thị (`correlation_id`/`run_id` chỉ đi qua parser `:80-90`). Mọi `metadata` khác: không đọc.

Từng stage trong danh sách (hiển thị thế nào):
Cả hai timeline KHÔNG lọc nên MỌI stage nào server gửi đều thành một dòng riêng, không gộp. Dưới đây ghi thêm vai trò phụ:
- `origin.observed` (6 510 dòng, nhiều nhất): dòng riêng "External origin recorded" + `origin · request_kind` (`vision-progress-timeline.tsx:82`, nhãn `vision-progress-timeline-model.ts:21`). Là dòng nhiễu: không giúp chẩn đoán hỏng; phiên 971 dòng gần như chắc chắn do loại này.
- `operation.prepared`, `operation.executing`, `operation.completed` (5 364/5 364/5 327): ba dòng riêng cho MỖI thao tác ("Browser action prepared" / "Performing browser action" / "Browser operation recorded"). Cùng thông tin đã có ở ledger/steps (`vision-operation-ledger.tsx`, live screen `Step N`) lấy từ `visual_operations`, không từ activity. Trùng lặp.
- `edge.proposed` (2 372): dòng riêng "Candidate branch proposed". Không dùng để tính gì khác.
- `locator.verified` (1 752): dòng riêng "Locator verified". Catalog locator có màn riêng (`vision-locator-catalog.tsx`, từ `getVisualLocators`) -> trùng.
- `codex.queued/started/validating/completed` (~1 700 mỗi loại): dòng riêng cho mỗi bước, VÀ được dùng để tính "Agent is thinking" (`isVisionModelPending`, `:3-6`) và `latestVisionProgress` (gộp job đã kết thúc, `:66-72`). Chỉ `queued/started/image_requested/validating` + `candidate.requested` là tín hiệu thật; `codex.completed` chỉ dùng như "đã kết thúc".
- `agent.step` (1 148): KHÔNG có trong bảng nhãn `stages` -> dòng riêng với nhãn chung "Advisory progress updated" (`vision-progress-timeline-model.ts:78`), tức người dùng thấy dòng vô nghĩa + `safe_summary`.
- `state.restore_started/restored` (1 032/999): dòng riêng ("Returning to the previous state" / "Previous state verified").
- `candidate.requested/received` (753/712): dòng riêng; `candidate.requested` cũng là điều kiện "thinking".
- Stage của workflow (`dispatch`, `completed`, source workflow) chạy qua `ActivityTimeline` hiển thị thô dạng `workflow / dispatch`.

Kết luận mục 2: không stage nào bị bỏ qua hoàn toàn; không stage nào bị gộp. Chỉ ~8 stage thật sự được logic dùng ngoài việc hiển thị (`codex.queued/started/image_requested/validating/completed/failed`, `candidate.requested/received`, `completed/unavailable/cancelled`).

## 3. Frame / ảnh / live view (nguồn của `vision.operation_frame_read`)

- Tất cả frame operation đi qua MỘT hàm: `getOperationFrameBlob` (`generation-api.ts:111`, `fetch ... cache: "no-store"`), gọi duy nhất từ `ScreenImage` (`components/vision-live-screen.tsx:128`). Mỗi lần gọi = 1 request GET = 1 dòng audit `vision.operation_frame_read` (nếu server audit theo request).
- Không có cache phía client: `cache: "no-store"` + blob URL tạo/thu hồi mỗi lần (`:131-132`). `ScreenImage` có `key` gồm `selectedId:role:saved:availability` (`:75`) nên đổi bước hoặc bấm Before/After remount và tải lại; effect phụ thuộc `[apiUrl, sessionId, live, saved, label]` (`:192`) nên đổi `label` cũng tải lại cùng frame.
- Mỗi lúc một session đang chạy có tối đa 3 `ScreenImage`: ảnh chính (live), ảnh "Recent click" (`:77-79`, tải frame `recent.before.id` mỗi khi có click mới) và ảnh "Last confirmed click" (`:80-85`, cùng frame cho click đó). Một click xác nhận -> cùng `before.id` có thể bị tải hai lần (recent + lastClick) và tải lại khi `recent` hết sau 3 s rồi lastClick đã có sẵn. Không dùng chung blob.
- Live view: stream multipart một kết nối (`vision-live-screen.tsx:164-189`, `generation-api.ts:122`), vẽ canvas; không phải request mỗi frame. Dự phòng 1 s/ảnh qua `getVisionScreen` (`:127`, `generation-api.ts:116`), đây không ghi frame operation nhưng là 60 req/phút.
- Replay (session đã xong): `getVisualReplayFrameBlob` (`generation-api.ts:72`) từ `vision-dashboard.tsx:195-205`, tải một ảnh khi chọn frame, `listVisualReplayFrames` một lần (`:188-199`). Không tải trước tất cả.
- Chưa xác minh phía server là chính xác endpoint nào ghi audit (việc của agent backend); chỉ khẳng định từ phía client: số lượng request frame = số lần `ScreenImage` đổi `saved`/key, không phải theo chu kỳ poll.
- Không thấy poll nào tải lại frame đã có: poll P2/P4 chỉ lấy JSON; frame chỉ đổi khi `saved`/key đổi. Rủi ro là remount (đổi bước, đổi role, `selectedFrame`), không phải polling.

## 4. Bằng chứng worker hiển thị ở đâu

- `runs/[id]/page.tsx` + `runs/_components/artifacts-section.tsx`: liệt kê MỌI artifact của run (`GET /api/v1/runs/{id}/artifacts`, `run-api.ts:22`), hiển thị `file.kind` (`artifacts-section.tsx:57`); xem trước ảnh/video/text (`previewType` `:10-15`, `<img>` `:96`, `<video>` `:98-99`); tải qua `artifactDownloadUrl`; zip có liệt kê entry và nút "Download archive" (`runs/[id]/page.tsx:79,106`; `api-client.ts` `artifactArchive*`). Do đó trace (zip), video, `runner-log`, `playwright-output`, `artifact-manifest` đều xuất hiện như một dòng trong danh sách; không có kind nào bị lọc ở client (theo grep: không thấy kiểm `kind ===`). Nói cách khác UI không phân biệt: hiển thị tất cả artifact do server trả. Hỏi lại backend nên trả gì thì UI theo.
- Cần xác nhận sau: `runner-log` (1 492 file, <1.2 KB) và `playwright-output` (1 433) có được người dùng mở không. Vì xem trước text có hỗ trợ, người dùng mở được, nhưng không có chỗ nào ưu tiên chúng hay trích dòng lỗi.
- Vision: `getVisionDebugEvidence`/`listVisionDebugEvidence` (`generation-api.ts:81`) có hàm nhưng grep chỉ thấy import ở `vision-dashboard.tsx:28`; chưa xác minh chỗ render (cần kiểm trước khi đề nghị bỏ).
- Ảnh replay / frame operation: mục 3. Không màn hình nào cho tải trace/video của phiên vision.

## 5. Log phía dashboard

- `console.*` ở code sản phẩm: grep không có kết quả (chỉ `agent-task-draft-model.test.ts:66` và `generation-api.test.ts:229` ghi đè `console` để khẳng định "không đụng" - test bảo vệ chống rò rỉ, xem mục 7).
- Không có `app/api/**`, không `middleware.ts`, không `instrumentation`; `next.config.mjs` không cấu hình logging. Đường nóng của dashboard server không ghi gì. Log container dashboard chỉ 10 dòng (`measurements.md`) khớp điều này.
- Mọi gọi API đi thẳng từ trình duyệt tới control-plane (`apiUrl` + `credentials: "include"`); do đó mọi request poll là request thật vào control-plane, không qua lớp trung gian của Next, nên log request của control-plane là toàn bộ chi phí.

## 6. Người dùng thấy gì là "log" + nhận xét

1. "Pipeline timeline" (`components/activity-timeline.tsx`; trang run, generation): danh sách dọc mọi activity. Dòng cuối là `source / stage` thô (ví dụ `workflow / dispatch`). Ít event nên ngắn; không giới hạn chiều cao; trạng thái "polling" hiện khi KHÔNG có poll (run đã xong), gây hiểu nhầm. Không chỉ ra nguyên nhân hỏng: run failed cũng chỉ là dòng `workflow / completed` trạng thái failed; chi tiết nằm ở báo cáo/ artifact.
2. "Advisory session progress" (`components/vision-progress-timeline.tsx`): `role="log"`, cuộn tối đa 384 px, tự cuộn theo. Phiên trung bình 63 dòng, tối đa 971: dài, lặp ba dòng mỗi thao tác (prepared/executing/completed), thêm origin.observed, locator.verified, codex x4 mỗi lượt. Khó đọc, ẩn trong "Technical details" (v4); chỉ thấy lý do hỏng khi `metadata.reason_code` có (`:82`). Người dùng thật sự cần thấy: dòng nào hỏng đầu tiên + lý do, không phải 971 dòng.
3. Dòng trạng thái ở live screen (`vision-live-screen.tsx:53-70`): "Agent is thinking / acting / Latest action / Exploration stopped" + `visionFailureMessage(completionReason)`. Đây là phần "tiến độ" hữu ích nhất và tự rút từ operations + vài stage codex. Tốt, ngắn.
4. Ledger thao tác / steps (`components/vision-operation-ledger.tsx`, `vision-trajectory.tsx`): bước theo `visual_operations`; thay thế được 3 dòng activity operation.*.
5. Báo cáo kết quả (`vision-result-summary.tsx`, `vision-conclusion.tsx`) và trang run: nơi lý do hỏng thực sự nằm.
6. Danh sách artifact ở trang run (`runs/_components/artifacts-section.tsx`): người dùng gọi là "log" khi mở `runner-log`/`playwright-output`; hiện tên `kind` thô, không tóm tắt lỗi.

## 7. Test ghim hình dạng

Đổi những thứ này sẽ vỡ test (đã chạy grep, chưa chạy test):
- `components/vision-progress-timeline-model.test.ts`: ghim `isVisionModelPending` với các stage `codex.*`, `candidate.requested/received`, `unavailable`; `latestVisionProgress` với `completed/unavailable`, `codex.completed/failed`, `metadata.job_id`; `orderedVisionProgress`; `parseVisionProgress` (id, stage, status, safe_summary, occurred_at, `source:"vision"`, `metadata` object); `visionProgressLabel` nhãn.
- `components/activity-timeline-model.test.ts` (dòng 10, 22): thứ tự ổn định + nhãn kết nối, `usesPollingFallback` fallback.
- `components/vision-operation-model.test.ts:22-26`: `shouldPollVisionResult` theo `exploration_state`, `links.generation.state`, `links.report.state`.
- `generation-dashboard.test.ts:4-11`: `shouldPollGeneration` (queued/generating true, completed/failed false).
- `components/vision-screen-stream.test.ts`: parser stream multipart (đổi giao thức stream sẽ vỡ).
- `checklist-review-model.test.ts`, `components/app-shell.test.ts`: khớp grep "polling/activity" nhưng chưa mở; coi là cần kiểm trước khi đổi.
- `agent-task-draft-model.test.ts:66`, `generation-api.test.ts:229`: khẳng định hàm không gọi `console.*`.
Không test nào ghim chu kỳ 5 s / 2 s / 15 s (hằng số nằm trong component, không test).

## Đề xuất (LADDER: tái dùng -> native -> dependency có sẵn -> viết mới)

(a) Bỏ được vì UI không dùng / trùng:
- Stage không có vai trò logic và trùng nguồn khác: `origin.observed` (có thể chỉ giữ số đếm/gộp hoặc ghi bảng riêng), `operation.prepared`, `operation.executing` (ledger/steps lấy từ `visual_operations`; chỉ cần `operation.completed/failed/rejected/unknown`), `locator.verified` (catalog đã có), `edge.proposed`, `state.restore_started`. Trường event UI đọc thực sự: id, occurred_at, stage, status, safe_summary, và 7 khoá metadata ở mục 2; `progress_key` và các `metadata` khác có thể bỏ khỏi payload gửi dashboard mà không đổi UI (chưa kiểm backend có dùng `progress_key` để khử trùng hay không).
- Nếu backend bỏ các stage trên: sửa `vision-progress-timeline-model.ts` bảng `stages` (xoá nhãn) và test mục 7 liên quan `latestVisionProgress/isVisionModelPending` (không ghim các stage trên, nên an toàn).
- `agent.step` hiện hiển thị dưới nhãn chung vô nghĩa: hoặc thêm nhãn (một dòng trong `stages`) hoặc bỏ hẳn.
- Gọi `activities(...)` ở `runs/[id]/page.tsx:43` để chỉ lấy triage: có thể thay bằng endpoint đã lọc `source=triage`, không tải cả danh sách.

(b) Polling giảm hoặc dừng (tái dùng mẫu có sẵn ở `checklists/[id]/page.tsx:316`, `document.visibilityState !== "visible"`, đã có trong repo):
1. P1 (`vision-dashboard.tsx:112-121`): chỉ poll khi tab hiện VÀ khi người dùng đang cần (đang tạo session / chưa `configured`); `bridge_readiness` hiếm đổi -> tăng chu kỳ 30-60 s hoặc bỏ nếu đã `configured`. Đây khả năng cao là nguồn của ~4 300 request nhàn rỗi.
2. P2 (`vision-session-detail.tsx:68`): thêm điều kiện tab hiện; tăng 5 s -> 10-15 s; P2 nên lấy trace/locators chỉ khi session còn chạy, và dừng khi SSE đang live (SSE đã báo thay đổi).
3. P4: gom (debounce ~1-2 s) việc `onActivity -> refreshSelected` thay vì 4 request mỗi event; đây là hệ số nhân lớn nhất với phiên nhiều event. Có thể chỉ refresh khi gặp stage đổi trạng thái thật (`operation.completed/failed`, `completed`...).
4. P3 fallback: `?since=`/con trỏ thay vì tải đủ danh sách mỗi 5 s (cần backend).
5. P5 dự phòng 1 s: tăng 1 s lên 2-3 s hoặc dừng khi tab ẩn; stream `ReadableStream` đã có.
6. `ActivityTimeline`: không `refresh()` ở mỗi `onerror` SSE (`activity-timeline.tsx:52-57`); sửa nhãn "polling" khi `!live`.
7. Mọi interval: một hook dùng chung `useVisiblePoll` thay vì viết tay lần thứ sáu. Đã tìm chỗ tái dùng: logic ở `checklists/[id]/page.tsx:313-326` (mẫu tick + visibility + khoá chồng); không có hook dùng chung sẵn trong `apps/dashboard/**` (grep `use[A-Z]\w*Poll` không có - chưa chạy lệnh này, cần xác nhận). Nếu cần thì viết mới nhỏ, không thêm thư viện.

(c) Thứ UI đang thiếu để chẩn đoán run hỏng nhanh:
- Một dòng "Vì sao hỏng" ở đầu timeline: stage `failed/unavailable/*_failed/rejected` đầu tiên + `metadata.reason_code` (đã có `visionFailureMessage`, `vision-provider-model`) - tái dùng, không cần dữ liệu mới.
- Với run thường: trích vài dòng lỗi từ `runner-log`/`playwright-output` ngay trên trang run thay vì phải mở từng artifact (backend cần cung cấp phần tóm tắt, hiện chỉ có file thô).
- Lọc "chỉ hiện lỗi/mốc quan trọng" trên `VisionProgressTimeline` (mặc định gập các stage kỹ thuật) thay vì cuộn 971 dòng. Không thay đổi giao diện tổng thể.
- Gộp ba dòng `operation.*` thành một dòng theo thao tác với badge cuối cùng.

## Cần đo thêm (phiên chính đo; tôi không chạy docker/curl)
1. Trong log control-plane (`api.request.completed`) đếm theo path trong 8 giờ nhàn rỗi: `/api/v1/vision/providers` so với tổng 4 296; đếm `/api/v1/vision/explorations/*/screen*`, `.../operation-frames/*`, `/activities`.
2. Trình duyệt người dùng có tab Vision/ run đang mở khi đo không, và provider đã lưu có phải `codex_cli`/`claude_cli` không (chính sách vision của tenant).
3. Với MỘT phiên vision chạy, đếm request theo path trong khoảng đó để kiểm ước lượng mục 1 (P2/P4/P5 và frame).
4. Backend: `vision.operation_frame_read` được ghi cho request nào (`operation-frames` hay cả replay/screen); và số frame đọc trên một phiên so với số click.
5. Xác nhận chỗ render của `listVisionDebugEvidence` (`generation-api.ts:81`, import ở `vision-dashboard.tsx:28`).

GRAPH_UPDATE
- graph đã cập nhật: không cần — khảo sát chỉ đọc, không thêm/xoá file, không đổi quan hệ import
- file mới đã đưa vào graph: (không có)
- hgraph check --changed: không chạy (không sửa code; chỉ tạo file báo cáo trong plan/)
