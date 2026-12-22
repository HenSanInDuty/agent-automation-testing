STATUS: DONE (code + unit test + typecheck + lint xanh; chưa xác minh bằng mắt/browser, chưa đo request — để QA sau khi rebuild dashboard)

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (chỉ mục, trỏ về AGENTS.md: thay đổi hành vi kèm test, TS chỉ cho dashboard)
- graphs: docs/graphs/vision-dashboard.md (đã đọc; graph phủ vision-live-screen, vision-dashboard, vision-progress-timeline*, vision-operation-model, vision-session-detail, generation-api)
- blast radius: hgraph brief trả 0 phụ thuộc cho file tôi hỏi (brief lấy sai đường dẫn `components/vision-dashboard.tsx`; file thật ở `app/vision-dashboard.tsx`). Blast radius thật lấy từ graph: `VisionProgressTimeline` được dựng ở đúng hai nơi (session-detail, vision-dashboard), đã sửa cả hai.

## Impact inventory (đã làm)
- Màn hình: trang Vision (session v4 và không phải v4), live screen, trang run/generation (nhãn polling).
- State/data: không đổi store; thêm ref gom làm mới trong `VisionDashboard`; cache blob frame cấp module trong live-screen. Contract: `GET .../activities?after=<ISO>` (phase 4); đọc `metadata.origins` (mảng), `metadata.duration_ms`, `metadata.origin` (cũ).
- Trạng thái: phiên lỗi/huỷ có dòng lý do; lý do rỗng/không ánh xạ thì không hiện dòng.
- Responsive: dòng lý do dùng `Notice` (đã có `[overflow-wrap:anywhere]`), chưa kiểm mắt ở 400 px.

## Thay đổi theo bước
1. Model timeline (`vision-progress-timeline-model.ts`): nhãn `agent.step` = "Agent step"; `visionDurationLabel` ("Took 1.4s", chỉ stage `operation.*` có `duration_ms` hợp lệ); `visionOriginDetail` (mảng `origins` → "N external origin(s)"; dạng cũ `origin` + `request_kind` giữ host trong `<Code>`; không hợp lệ → null); giữ nguyên nhãn 5 stage đã ngừng ghi. Render ở `vision-progress-timeline.tsx` (dòng cũ `origin` chuỗi đọc ở dòng 82 được thay bằng hàm `originDetail` gọi model).
2. Dòng lý do hỏng: prop tuỳ chọn `failureReason?: string` ở `VisionProgressTimeline`, hiện `Notice tone="danger"` trước vùng log. Hàm thuần `visionFailureLine(state, reasonCode)` = `visionFailureMessage(reason)` nếu state `unavailable` hoặc `cancelled` (QA phase 4 cho thấy phiên huỷ có `policy_disabled`), ngược lại undefined. Hai nơi dựng: `vision-session-detail.tsx` (dùng `completionReason`, vốn đã null khi phiên có assessment) và `vision-dashboard.tsx` (`selected.safe_failure_reason`).
3. Gom làm mới: `nextRefresh` + `idleRefreshGate` (hàm thuần, `vision-operation-model.ts`); trạng thái `{running, pending, startedAt}`, khoảng 1000 ms; sự kiện `request | finished | timer` → `{gate, run, wait}`. `vision-dashboard.tsx`: `requestRefresh` dùng nó; `refreshSelected` nay trả Promise và lưu `inflight`; khi lượt đang chạy (kể cả lượt khởi từ effect chọn phiên), lượt mới chờ nó xong rồi mới gọi lại, nên sự kiện không bị nuốt bởi chốt `refreshing`. Cả hai `onActivity` đều đi qua `requestRefresh`. Timer được dọn khi unmount. Chốt cũ vẫn giữ nguyên cho lần gọi từ effect.
4. `vision-live-screen.tsx`: `holdFrame` (đếm tham chiếu, Map cấp module khoá `apiUrl|sessionId|frameId`): một lần tải + một blob URL cho mọi `ScreenImage` cùng frame; URL chỉ thu hồi (và tải dở bị abort) khi ảnh cuối cùng nhả; lỗi tải xoá khỏi Map để lần sau tải lại. Nhánh live (`getVisionScreen`, stream, canvas của feat/agent-live-display) giữ nguyên.
5. `listVisionProgress(apiUrl, id, after?)` (`generation-api.ts`) + `resumeAfter` ở timeline: `after` = occurred_at mới nhất − 10 s (ISO), lần tải đầu không có `after`; gộp theo id như cũ.
6. `activity-timeline-model.ts`: thêm trạng thái `"complete"` nhãn "Saved activity"; `activity-timeline.tsx` đặt `live ? "polling" : "complete"`.
7. Phiên huỷ giữa lúc thao tác (QA phase 4, phiên `653fdb83…`, DB mô phỏng): thao tác đang `executing` lúc huỷ vẫn chạy xong thành `completed` và hiện ở bảng thao tác (trace items); timeline có `operation.completed` (có thời lượng) rồi `unavailable policy_disabled`; không có dòng nào nói "cancelled" ngoài state phiên. Sau phase này, phiên huỷ hiện dòng lý do đỏ ở đầu timeline (vì `cancelled` được tính là hỏng). Thao tác dở vẫn thấy: ở bảng thao tác (ledger) sau khi chạy xong; trạng thái "đang chạy" trung gian chỉ thấy khi live. Không có thao tác dở nào biến mất, nên không đề xuất thêm dòng timeline. Quyết định còn lại cho user: có muốn timeline nói rõ "huỷ" thay vì "unavailable" — không tự thêm.
8. Test/lint: dưới đây.

## Ladder cho helper mới
- `nextRefresh`: tái dùng (không có thư viện debounce trong repo; không thêm dependency) → viết hàm thuần nhỏ trong model đã có, để test được.
- `holdFrame`: không có cache sẵn → Map + đếm tham chiếu, ~25 dòng trong file đã có; không tạo file/component mới.
- `visionFailureLine`: tái dùng `visionFailureMessage` (vision-provider-model).
- `visionDurationLabel`, `visionOriginDetail`, `resumeAfter`: viết mới, vài dòng, đặt cạnh nơi dùng.

## Phạm vi — lệch cần báo
- `components/activity-timeline.tsx` KHÔNG nằm trong danh sách "File liên quan" nhưng bước 6 không thực hiện được nếu chỉ sửa model (model không biết `live`). Tôi sửa đúng 1 dòng (`setConnection(live ? "polling" : "complete")`). Hoàn tác được bằng cách đổi dòng đó về `"polling"`. Nếu bị coi là vượt phạm vi, báo để hoàn tác.
- `generation-api.test.ts` không sửa (ngoài danh sách); tham số `after` chưa có test riêng ở lớp API.
- `vision-dashboard.tsx`: sửa chồng; phần chưa commit của feat/agent-live-display (`projectSettingsRef`, `requestedSettings`) giữ nguyên.
- pnpm không có trên PATH trong shell này; chạy trực tiếp lệnh script của `apps/dashboard/package.json`.

## Output thật
`node --experimental-strip-types --test` (trong apps/dashboard):
```
ℹ tests 247
ℹ pass 247
ℹ fail 0
```
Test mới: 5 trong vision-progress-timeline-model.test.ts (dòng lý do, agent.step/duration, origin hai dạng, stage đã gỡ, isVisionModelPending), 4 trong vision-operation-model.test.ts (10 sự kiện/1 s ≤ 2 lượt, sự kiện cuối luôn có lượt sau, sự kiện trong lúc chạy → đúng một lượt thêm, chờ khoảng cách 1 s), 1 trong activity-timeline-model.test.ts (không còn nhãn polling khi `live=false`).
`tsc --noEmit`: exit 0, không có dòng nào.
`eslint .` (gọi `node ../../node_modules/.pnpm/eslint@10.8.0_jiti@2.7.0/node_modules/eslint/bin/eslint.js .` vì `.bin/eslint` trong apps/dashboard hỏng): exit 0, không output.

## Chưa làm được / để QA
- Chưa mở browser: chưa xác minh dòng lý do không tràn ở ~400 px, chưa chụp 4 loại phiên, chưa đếm request trong 60 s (ước tính trước sửa: 60–110 req/phút; mục tiêu: P4 từ 16–40 req/phút xuống tối đa 4 req/s·1 lượt → ≤ 4 req mỗi giây khi có sự kiện, thực tế thấp hơn).
- Kiểm hai timeline cùng phiên: đọc code — `vision-session-detail.tsx` dựng timeline chỉ khi `trace_version === "v4"`, `vision-dashboard.tsx:~318` chỉ khi `!== "v4"` (hai nhánh loại trừ nhau), nên không có hai SSE do chính hai chỗ này. QA vẫn nên xác nhận ở tab Network.
- Rủi ro cần QA nhìn: trạng thái cuối của phiên không bị kẹt "đang chạy" (lượt chót bị gom); ảnh "lần bấm cuối" không trắng sau thao tác kế (blob dùng chung).
- `origin.observed` dạng `origins` chưa từng phát sinh trên fixture: chỉ có unit test.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import giữa các file trong graph (chỉ thêm import `vision-progress-timeline-model` → `vision-provider-model` và `vision-dashboard.tsx` → hai model, đều đã trong graph vision-dashboard; chưa chạy `hgraph sync`).
- file mới đã đưa vào graph: không có
- `hgraph check`: exit 0, "10 graph, 746 file source — Không có vấn đề."
- `hgraph check --changed`: exit 1 (false positive do cây bẩn: liệt kê ~70 file đã sửa/untracked của feat/agent-live-display và các phase khác, cả file backend; trong đó `activity-timeline.tsx`, `activity-timeline-model(.test).ts`, `vision-operation-model.test.ts` "chưa thuộc graph nào" từ trước, không do tôi tạo). Khuyến nghị lập graph cho activity-timeline (run/generation) khi có dịp.

File đã sửa (đường dẫn dưới auto-at-ui/apps/dashboard/app/): vision-dashboard.tsx, generation-api.ts, components/{vision-progress-timeline.tsx, vision-progress-timeline-model.ts, vision-progress-timeline-model.test.ts, vision-session-detail.tsx, vision-live-screen.tsx, vision-operation-model.ts, vision-operation-model.test.ts, activity-timeline-model.ts, activity-timeline-model.test.ts, activity-timeline.tsx}.
