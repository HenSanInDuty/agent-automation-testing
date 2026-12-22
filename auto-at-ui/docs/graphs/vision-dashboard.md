---
graph: vision-dashboard
feature: Dashboard Vision
owner: fe
entrypoints:
  - apps/dashboard/app/vision-dashboard.tsx
conventions: []
db: []
related_graphs:
  - vision-exploration
files:
  - path: apps/dashboard/app/api-client.ts
    role: other
  - path: apps/dashboard/app/components/agent-task-draft-model.test.ts
    role: test
  - path: apps/dashboard/app/components/agent-task-draft-model.ts
    role: model
  - path: apps/dashboard/app/components/agent-task-draft-panel.tsx
    role: ui
  - path: apps/dashboard/app/components/agent-ui.tsx
    role: ui
  - path: apps/dashboard/app/components/app-shell-state.ts
    role: ui
  - path: apps/dashboard/app/components/app-shell.test.ts
    role: test
  - path: apps/dashboard/app/components/app-shell.tsx
    role: ui
  - path: apps/dashboard/app/components/confirm-dialog-model.ts
    role: model
  - path: apps/dashboard/app/components/confirm-dialog.tsx
    role: ui
  - path: apps/dashboard/app/components/log-model.test.ts
    role: test
  - path: apps/dashboard/app/components/log-model.ts
    role: model
  - path: apps/dashboard/app/components/log-panel.tsx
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
  - path: apps/dashboard/app/components/vision-live-screen.tsx
    role: ui
  - path: apps/dashboard/app/components/vision-locator-catalog.tsx
    role: ui
  - path: apps/dashboard/app/components/vision-operation-ledger.tsx
    role: ui
  - path: apps/dashboard/app/components/vision-operation-model.ts
    role: model
  - path: apps/dashboard/app/components/vision-page-inventory.tsx
    role: ui
  - path: apps/dashboard/app/components/vision-progress-timeline-model.ts
    role: model
  - path: apps/dashboard/app/components/vision-progress-timeline.tsx
    role: ui
  - path: apps/dashboard/app/components/vision-provider-model.test.ts
    role: test
  - path: apps/dashboard/app/components/vision-provider-model.ts
    role: model
  - path: apps/dashboard/app/components/vision-provider-settings.tsx
    role: ui
  - path: apps/dashboard/app/components/vision-replay-model.ts
    role: model
  - path: apps/dashboard/app/components/vision-result-summary.tsx
    role: ui
  - path: apps/dashboard/app/components/vision-screen-stream.test.ts
    role: test
  - path: apps/dashboard/app/components/vision-screen-stream.ts
    role: ui
  - path: apps/dashboard/app/components/vision-session-detail.tsx
    role: ui
  - path: apps/dashboard/app/components/vision-task-assessment-model.test.ts
    role: test
  - path: apps/dashboard/app/components/vision-task-assessment-model.ts
    role: model
  - path: apps/dashboard/app/components/vision-task-assessment.tsx
    role: ui
  - path: apps/dashboard/app/components/vision-trajectory.tsx
    role: ui
  - path: apps/dashboard/app/generation-api.test.ts
    role: test
  - path: apps/dashboard/app/generation-api.ts
    role: other
  - path: apps/dashboard/app/generation-dashboard.test.ts
    role: test
  - path: apps/dashboard/app/generation-dashboard.tsx
    role: other
  - path: apps/dashboard/app/generation-types.ts
    role: other
  - path: apps/dashboard/app/run-api.ts
    role: other
  - path: apps/dashboard/app/vision-dashboard.tsx
    role: other
  - path: workers/playwright/src/vision-dashboard.spec.ts
    role: test
  - path: workers/playwright/src/vision-stop-reasons.spec.ts
    role: test
updated: 2026-12-17
generated_by: hgraph 1.0.0
---

# Dashboard Vision

## Chức năng này làm gì

Actor là người dùng tenant (xem session, tạo exploration) và `tenant_admin` (lưu Vision policy, xoá replay/evidence; vai trò đọc từ `/api/v1/auth/me` ở `vision-dashboard.tsx:99`, kiểm tra tại `:168`, `:227`). Màn Vision nằm trong tab "vision" của `generation-dashboard.tsx:143`. Người dùng chọn project, nhập target URL và intent để tạo một exploration tư vấn (advisory) bằng provider đã được đồng ý chuyển dữ liệu (`vision-dashboard.tsx:243-252`), hoặc Reload một session cũ (`:180-184`). Sau đó xem session: live screen của browser, ledger các operation ("Browser steps"), kết quả/báo cáo, page inventory, locator catalog (`vision-session-detail.tsx:84-100`), và đổi provider/model/consent trong Vision settings (`vision-provider-settings.tsx:5`). Kết quả là bằng chứng và draft test chờ duyệt, không phải verdict kiểm thử (`vision-dashboard.tsx:223`, `:254`).

## Vì sao các file này ảnh hưởng lẫn nhau

Đi theo hành động "Start advisory exploration":
1. `vision-dashboard.tsx:84` nạp policy + providers qua `getVisionPolicy`/`getVisionProviders`. `enabled` (`:77`) lấy từ `hasVisionConsent`/`isBridgeProvider` trong `vision-provider-model.ts:6,54`. Đổi tên hoặc ngữ nghĩa các hàm này là nút Start và `vision-provider-settings.tsx:26-29` đổi hành vi cùng lúc.
2. Submit form gọi `requestExploration` (`:174`), rồi `visionConfirmation` (`vision-provider-model.ts:68`) tạo `expected_provider/model/fingerprint`. `submitExploration` (`:185-193`) gửi các field đó qua `submitVisualExploration` (`generation-api.ts:48`), dùng `apiRequest` thêm CSRF cookie và `Idempotency-Key` (`api-client.ts:14-19`). Đổi field ở đây mà không đổi `SubmitExplorationRequest` ở BE là 422.
3. Lỗi `409 vision_policy_changed` làm `:199` tải lại settings. Mã lỗi được dịch bởi `failureMessages` (`vision-provider-model.ts:73`); thêm `reason_code` mới ở BE mà không thêm vào map thì UI chỉ hiện chuỗi chung.
4. Session trả về gắn vào URL `?vision=` (`:196`) và mount `VisionSessionDetail` với `key` theo apiUrl/project/session (`:257`). Đổi `key` là mất toàn bộ state con.
5. `vision-session-detail.tsx:45-69` poll result/trace/locators mỗi 5s tới khi `shouldPollVisionResult` (`vision-operation-model.ts:19`) hết pending. Trace v4 đi vào `VisionLiveScreen` (`:94`) và `VisionOperationLedger` (`:95`), cả hai dùng `operationLabel/operationStatus` (`vision-operation-model.ts:3,11`) và type `VisualOperation/VisualLocator`. Đổi các hàm này là cả live screen lẫn ledger đổi chữ.
6. `ScreenImage` (`vision-live-screen.tsx:106`) khi live nhận frame qua stream vào canvas (`openVisionScreenStream` trong `generation-api.ts`); `<img>` dùng `getVisionScreen` mỗi 1s làm đường dự phòng và cứ 10 lần poll lại thử stream (`vision-live-screen.tsx:167`). Frame đã lưu tải bằng `getOperationFrameBlob` qua `frameCache` (`vision-live-screen.tsx:93-103`): một blob URL cho mỗi frame id, dùng chung giữa các ảnh và giữ `graceMs` 5 s sau khi không còn ai giữ. `onFollow/selectedId` do detail giữ (`vision-session-detail.tsx:35-36`), sửa `selectedOperation` (`vision-operation-model.ts:15`) làm đổi follow-live.
7. `generation-types.ts` được cả 16 file trong graph import, trong đó có `generation-dashboard.tsx:17` (GenerationRequest, GeneratedDraft, Run). Đổi `VisualExploration/VisualOperation/VisualTrace/VisionResult/VisionPolicy` làm vỡ typecheck ở nhiều component; đổi type chung của generation làm vỡ ngược lại tab Generation. Vision tab chỉ nhận `onProjectChange`/`projectPolicy` từ `generation-dashboard.tsx:143`, đổi props này thì cả hai màn vỡ.
8. Session cũ không phải v4 dùng nhánh legacy: `VisionTrajectory` + `vision-replay-model.ts` (`vision-dashboard.tsx:16,258`).
9. Timeline tiến trình `VisionProgressTimeline` (`components/vision-progress-timeline.tsx`; dựng ở `vision-session-detail.tsx:110` và `vision-dashboard.tsx:318`; model ở `vision-progress-timeline-model.ts`) nghe SSE `/activities/stream`. Mỗi sự kiện gọi `onActivity` → `requestRefresh` (`vision-dashboard.tsx:143-180`), gom tối đa một lượt làm mới mỗi giây qua `nextRefresh` (`vision-operation-model.ts:34`, `gapMs` mặc định 1000): sự kiện tới lúc đang làm mới được ghi nhớ và chạy đúng một lượt sau khi lượt đó xong; sự kiện cuối luôn có một lượt. Một lượt gọi 4 GET (session, actions, trajectory, result), nên đổi số lượt hoặc cách gom ảnh hưởng tải của cả bảng thao tác lẫn live screen. Khi SSE lỗi hoặc không có `EventSource`, timeline hỏi lại `/activities` mỗi 5 s với `after` = `occurred_at` mới nhất trừ 10 s (`resumeAfter`, `vision-progress-timeline.tsx:16`, `:55`); phiên đã kết thúc (`live` = false) chỉ tải một lần. Dòng đầu của timeline khi phiên lỗi là `failureReason` = `visionFailureLine(...)` (`vision-progress-timeline-model.ts:105`): chỉ có khi trạng thái là `unavailable` hoặc `cancelled` và mã lỗi map được sang chuỗi; còn lại không hiện dòng nào. `activity-timeline.tsx` / `activity-timeline-model.ts` là timeline của run và generation (`generation-dashboard.tsx:200`, `:226`), không thuộc Vision; nhãn "polling" chỉ hiện khi `live` là true.

## Chạm vào đây thì phải kiểm tra thêm

- **API control-plane**: `apps/control-plane/api/v1/routes/vision.py`, router prefix `/vision` (`:58`). FE phụ thuộc `GET/PUT /policy` (`:276`, `:306`), `GET /providers` (`:292`), `POST /explorations` (`:330`, cần header `Idempotency-Key`), `POST /explorations/{id}/reload` (`:362`), `GET /explorations`, `/trajectory`, `/actions`, `/replay-frames`, `/activities/stream`, `/trace` (`:735`), `/locators` (`:763`), `/result` (`:790`), `/screen` (`:61`), `/operation-frames` (`:815`, DELETE `:838`). Danh sách URL FE gọi nằm ở `generation-api.ts:45-111`. Đổi route, response field hay error `detail.code` ở BE phải đối chiếu `generation-types.ts` và `failureMessages`.
- **Bản nháp test từ phiên agent-loop (ADR-047, phase 15)**: `components/agent-task-draft-panel.tsx` (+ `agent-task-draft-model.ts`) gọi `GET /vision/explorations/{id}/consistency`, `GET .../test-draft/inputs` (phase 15b) và `POST /vision/explorations/{id}/test-draft` (`generation-api.ts`: `getAgentTaskConsistency`, `getAgentTaskDraftInputs`, `createAgentTaskDraft`; body `{values}` chỉ đi trong request, không vào URL/storage/log; xoá khỏi state khi gửi). `vision-dashboard.tsx` gắn panel trên `VisionSessionDetail`; `generation-dashboard.tsx` gắn `AgentTaskDraftReview` + hộp `acknowledge_disposable_credentials` cho `decideDraft`. Hình dạng response/mã lỗi lấy từ graph `agent-task-draft` (routes `vision.py`, `generation.py`); đổi mã lỗi ở đó phải đối chiếu `draftFailureMessage`/`decisionFailureMessage`. Danh sách bước `type` và độ dài mong đợi (`text_chars`) lấy từ một nguồn là `/test-draft/inputs` (`draftInputs` trong model; không còn suy từ `/trace`); `step_index` có thể lặp nên khoá là vị trí trong mảng. `owned_test_target:false` hoặc answer sai hình dạng thì form không mở (chỉ hiện thông báo), dashboard không tự chặn gửi theo độ dài. Đổi shape route này ở BE phải đối chiếu `AgentTaskDraftInputs` (`generation-types.ts`) và `draftInputs`.
- **Tab Log của phiên (plan log-tab)**: `components/log-panel.tsx` (chỉ mount khi tab Log được chọn; tab Progress `forceMount` + `data-[state=inactive]:hidden` vì timeline cấp `progress`/`live` cho cả trang, đừng bỏ) gọi `getVisionLog` → `GET /vision/explorations/{id}/logs` (graph `vision-exploration`, route `vision_logs.py`); logic thuần ở `log-model.ts` (`refreshPlan`, `mergeLines`, `emptyReason`, `logErrorMessage`). `vision-session-detail.tsx` truyền `live`, `detailsOpen` (sự kiện `toggle` của Technical details) và `finishedAt` (lúc client thấy phiên dừng) cho panel; đổi cách tính `live` ở đó là đổi nhịp tải log. Đổi code lỗi/field của route log ở BE phải đối chiếu `logErrorMessage` và `LogLine/LogPage` trong `generation-types.ts`.
- **Graph liên quan**: `vision-exploration` (phía BE/worker), `agent-task-draft` (API tạo/duyệt draft). Auth `/api/v1/auth/me` được gọi trực tiếp ở `vision-dashboard.tsx:99`.
- **Type dùng chung**: `generation-types.ts` (type Vision và Generation chung một file) còn được `generation-dashboard.tsx:17` và `generation-polling.ts` import; `generation-dashboard.tsx` mount `VisionDashboard` (`:143`), nên đổi props của `VisionDashboard` phải sửa cả file đó. `SubmitExplorationRequest` ở BE dùng `extra="forbid"` (`vision.py:99-100`), field thừa từ FE bị từ chối.
- **Test unit** (`apps/dashboard/app/**/*.test.ts`): `components/vision-provider-model.test.ts`, `vision-operation-model.test.ts`, `vision-replay-model.test.ts`, `vision-progress-timeline-model.test.ts`, `vision-click-model.test.ts`, `generation-api.test.ts`, `generation-dashboard.test.ts`. Các component `.tsx` chưa có test riêng; hành vi UI được phủ bởi Playwright `workers/playwright/src/vision-dashboard.spec.ts` (live screen, report, inventory).
- **Lệnh kiểm tra** (package `@auto-at/dashboard`, `apps/dashboard/package.json:9-11`): `pnpm --filter @auto-at/dashboard test`, `pnpm --filter @auto-at/dashboard typecheck`, `pnpm --filter @auto-at/dashboard lint`.
- **Cần xem lại bằng tay**: nhịp poll 5s (`vision-session-detail.tsx:69`, `vision-progress-timeline.tsx:55`), 1s (`vision-live-screen.tsx:167`), gom làm mới tối đa 1 lượt/giây (`vision-dashboard.tsx:143-180`), và cleanup `URL.revokeObjectURL` (`vision-live-screen.tsx:137`, `:213`; `vision-dashboard.tsx:197-207`); chưa có test tự động cho các luồng này ngoài Playwright. Logic thuần của gom làm mới có test ở `vision-operation-model.test.ts`.

<!-- hgraph:begin auto -->

## Quan hệ file — hgraph tự sinh, ĐỪNG sửa tay

Cập nhật: 2026-12-17 · `hgraph sync vision-dashboard --apply` để tạo lại.

| File | Vai trò | Import (trong graph) | Bị import bởi (trong graph) |
|---|---|---|---|
| `apps/dashboard/app/api-client.ts` | other | — | `apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/run-api.ts` |
| `apps/dashboard/app/components/agent-task-draft-model.test.ts` | test | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/agent-task-draft-model.ts` | — |
| `apps/dashboard/app/components/agent-task-draft-model.ts` | model | `apps/dashboard/app/generation-types.ts` | `apps/dashboard/app/components/agent-task-draft-model.test.ts`<br>`apps/dashboard/app/components/agent-task-draft-panel.tsx`<br>`apps/dashboard/app/generation-dashboard.test.ts`<br>`apps/dashboard/app/generation-dashboard.tsx` |
| `apps/dashboard/app/components/agent-task-draft-panel.tsx` | ui | `apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/section.tsx`<br>`apps/dashboard/app/components/vision-task-assessment.tsx`<br>`apps/dashboard/app/components/vision-task-assessment-model.ts`<br>`apps/dashboard/app/components/agent-task-draft-model.ts`<br>`apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/generation-types.ts` | `apps/dashboard/app/generation-dashboard.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/agent-ui.tsx` | ui | — | `apps/dashboard/app/components/log-panel.tsx`<br>`apps/dashboard/app/components/agent-task-draft-panel.tsx`<br>`apps/dashboard/app/components/vision-live-screen.tsx`<br>`apps/dashboard/app/components/vision-locator-catalog.tsx`<br>`apps/dashboard/app/components/vision-operation-ledger.tsx`<br>`apps/dashboard/app/components/vision-page-inventory.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline.tsx`<br>`apps/dashboard/app/components/vision-provider-settings.tsx`<br>`apps/dashboard/app/components/vision-result-summary.tsx`<br>`apps/dashboard/app/components/vision-session-detail.tsx`<br>`apps/dashboard/app/components/vision-task-assessment.tsx`<br>`apps/dashboard/app/components/vision-trajectory.tsx`<br>`apps/dashboard/app/generation-dashboard.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/app-shell-state.ts` | ui | — | `apps/dashboard/app/components/app-shell.test.ts`<br>`apps/dashboard/app/components/app-shell.tsx` |
| `apps/dashboard/app/components/app-shell.test.ts` | test | `apps/dashboard/app/components/confirm-dialog-model.ts`<br>`apps/dashboard/app/components/app-shell-state.ts`<br>`apps/dashboard/app/components/state-model.ts`<br>`apps/dashboard/app/components/status-model.ts` | — |
| `apps/dashboard/app/components/app-shell.tsx` | ui | `apps/dashboard/app/components/app-shell-state.ts` | — |
| `apps/dashboard/app/components/confirm-dialog-model.ts` | model | — | `apps/dashboard/app/components/app-shell.test.ts`<br>`apps/dashboard/app/components/confirm-dialog.tsx` |
| `apps/dashboard/app/components/confirm-dialog.tsx` | ui | `apps/dashboard/app/components/confirm-dialog-model.ts` | `apps/dashboard/app/components/vision-session-detail.tsx`<br>`apps/dashboard/app/generation-dashboard.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/log-model.test.ts` | test | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/log-model.ts` | — |
| `apps/dashboard/app/components/log-model.ts` | model | `apps/dashboard/app/generation-types.ts` | `apps/dashboard/app/components/log-model.test.ts`<br>`apps/dashboard/app/components/log-panel.tsx`<br>`apps/dashboard/app/generation-api.test.ts` |
| `apps/dashboard/app/components/log-panel.tsx` | ui | `apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/log-model.ts`<br>`apps/dashboard/app/components/status-badge.tsx`<br>`apps/dashboard/app/components/status-model.ts` | `apps/dashboard/app/components/vision-session-detail.tsx` |
| `apps/dashboard/app/components/section.tsx` | ui | — | `apps/dashboard/app/components/agent-task-draft-panel.tsx`<br>`apps/dashboard/app/components/vision-locator-catalog.tsx`<br>`apps/dashboard/app/components/vision-page-inventory.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline.tsx`<br>`apps/dashboard/app/components/vision-result-summary.tsx`<br>`apps/dashboard/app/generation-dashboard.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/state-model.ts` | model | — | `apps/dashboard/app/components/app-shell.test.ts`<br>`apps/dashboard/app/components/states.tsx` |
| `apps/dashboard/app/components/states.tsx` | ui | `apps/dashboard/app/components/state-model.ts` | `apps/dashboard/app/generation-dashboard.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/status-badge.tsx` | ui | `apps/dashboard/app/components/status-model.ts` | `apps/dashboard/app/components/log-panel.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline.tsx`<br>`apps/dashboard/app/components/vision-task-assessment.tsx`<br>`apps/dashboard/app/generation-dashboard.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/status-model.ts` | model | — | `apps/dashboard/app/components/log-panel.tsx`<br>`apps/dashboard/app/components/app-shell.test.ts`<br>`apps/dashboard/app/components/status-badge.tsx`<br>`apps/dashboard/app/components/vision-task-assessment-model.ts` |
| `apps/dashboard/app/components/vision-live-screen.tsx` | ui | `apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/vision-provider-model.ts`<br>`apps/dashboard/app/components/vision-operation-model.ts`<br>`apps/dashboard/app/components/vision-progress-timeline-model.ts`<br>`apps/dashboard/app/components/vision-screen-stream.ts` | `apps/dashboard/app/components/vision-session-detail.tsx` |
| `apps/dashboard/app/components/vision-locator-catalog.tsx` | ui | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/section.tsx` | `apps/dashboard/app/components/vision-session-detail.tsx` |
| `apps/dashboard/app/components/vision-operation-ledger.tsx` | ui | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/vision-operation-model.ts`<br>`apps/dashboard/app/components/vision-provider-model.ts` | `apps/dashboard/app/components/vision-session-detail.tsx` |
| `apps/dashboard/app/components/vision-operation-model.ts` | model | `apps/dashboard/app/generation-types.ts` | `apps/dashboard/app/components/vision-live-screen.tsx`<br>`apps/dashboard/app/components/vision-operation-ledger.tsx`<br>`apps/dashboard/app/components/vision-result-summary.tsx`<br>`apps/dashboard/app/components/vision-session-detail.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/vision-page-inventory.tsx` | ui | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/section.tsx` | `apps/dashboard/app/components/vision-session-detail.tsx` |
| `apps/dashboard/app/components/vision-progress-timeline-model.ts` | model | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/vision-provider-model.ts` | `apps/dashboard/app/components/vision-live-screen.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline.tsx`<br>`apps/dashboard/app/components/vision-session-detail.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/vision-progress-timeline.tsx` | ui | `apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/section.tsx`<br>`apps/dashboard/app/components/status-badge.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline-model.ts`<br>`apps/dashboard/app/components/vision-provider-model.ts` | `apps/dashboard/app/components/vision-session-detail.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/vision-provider-model.test.ts` | test | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/vision-provider-model.ts` | — |
| `apps/dashboard/app/components/vision-provider-model.ts` | model | `apps/dashboard/app/generation-types.ts` | `apps/dashboard/app/components/vision-live-screen.tsx`<br>`apps/dashboard/app/components/vision-operation-ledger.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline-model.ts`<br>`apps/dashboard/app/components/vision-progress-timeline.tsx`<br>`apps/dashboard/app/components/vision-provider-model.test.ts`<br>`apps/dashboard/app/components/vision-provider-settings.tsx`<br>`apps/dashboard/app/components/vision-result-summary.tsx`<br>`apps/dashboard/app/components/vision-session-detail.tsx`<br>`apps/dashboard/app/components/vision-task-assessment-model.test.ts`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/vision-provider-settings.tsx` | ui | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/vision-provider-model.ts` | `apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/vision-replay-model.ts` | model | `apps/dashboard/app/generation-types.ts` | `apps/dashboard/app/components/vision-trajectory.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/vision-result-summary.tsx` | ui | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/components/vision-operation-model.ts`<br>`apps/dashboard/app/components/vision-provider-model.ts`<br>`apps/dashboard/app/components/vision-task-assessment-model.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/section.tsx` | `apps/dashboard/app/components/vision-session-detail.tsx` |
| `apps/dashboard/app/components/vision-screen-stream.test.ts` | test | `apps/dashboard/app/components/vision-screen-stream.ts` | — |
| `apps/dashboard/app/components/vision-screen-stream.ts` | ui | — | `apps/dashboard/app/components/vision-live-screen.tsx`<br>`apps/dashboard/app/components/vision-screen-stream.test.ts` |
| `apps/dashboard/app/components/vision-session-detail.tsx` | ui | `apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/confirm-dialog.tsx`<br>`apps/dashboard/app/components/log-panel.tsx`<br>`apps/dashboard/app/components/vision-locator-catalog.tsx`<br>`apps/dashboard/app/components/vision-operation-model.ts`<br>`apps/dashboard/app/components/vision-operation-ledger.tsx`<br>`apps/dashboard/app/components/vision-result-summary.tsx`<br>`apps/dashboard/app/components/vision-provider-model.ts`<br>`apps/dashboard/app/components/vision-task-assessment-model.ts`<br>`apps/dashboard/app/components/vision-task-assessment.tsx`<br>`apps/dashboard/app/components/vision-live-screen.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline.tsx`<br>`apps/dashboard/app/components/vision-page-inventory.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline-model.ts` | `apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/vision-task-assessment-model.test.ts` | test | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/vision-task-assessment-model.ts`<br>`apps/dashboard/app/components/vision-provider-model.ts` | — |
| `apps/dashboard/app/components/vision-task-assessment-model.ts` | model | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/status-model.ts` | `apps/dashboard/app/components/agent-task-draft-panel.tsx`<br>`apps/dashboard/app/components/vision-result-summary.tsx`<br>`apps/dashboard/app/components/vision-session-detail.tsx`<br>`apps/dashboard/app/components/vision-task-assessment-model.test.ts`<br>`apps/dashboard/app/components/vision-task-assessment.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/vision-task-assessment.tsx` | ui | `apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/status-badge.tsx`<br>`apps/dashboard/app/components/vision-task-assessment-model.ts` | `apps/dashboard/app/components/agent-task-draft-panel.tsx`<br>`apps/dashboard/app/components/vision-session-detail.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/components/vision-trajectory.tsx` | ui | `apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/vision-replay-model.ts` | `apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/generation-api.test.ts` | test | `apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/components/log-model.ts` | — |
| `apps/dashboard/app/generation-api.ts` | other | `apps/dashboard/app/api-client.ts`<br>`apps/dashboard/app/generation-types.ts` | `apps/dashboard/app/components/log-panel.tsx`<br>`apps/dashboard/app/components/agent-task-draft-panel.tsx`<br>`apps/dashboard/app/components/vision-live-screen.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline.tsx`<br>`apps/dashboard/app/components/vision-result-summary.tsx`<br>`apps/dashboard/app/components/vision-session-detail.tsx`<br>`apps/dashboard/app/components/vision-trajectory.tsx`<br>`apps/dashboard/app/generation-api.test.ts`<br>`apps/dashboard/app/generation-dashboard.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/generation-dashboard.test.ts` | test | `apps/dashboard/app/components/agent-task-draft-model.ts` | — |
| `apps/dashboard/app/generation-dashboard.tsx` | other | `apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/section.tsx`<br>`apps/dashboard/app/components/confirm-dialog.tsx`<br>`apps/dashboard/app/components/states.tsx`<br>`apps/dashboard/app/components/status-badge.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx`<br>`apps/dashboard/app/components/agent-task-draft-panel.tsx`<br>`apps/dashboard/app/components/agent-task-draft-model.ts`<br>`apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/run-api.ts` | — |
| `apps/dashboard/app/generation-types.ts` | other | — | `apps/dashboard/app/components/log-model.test.ts`<br>`apps/dashboard/app/components/log-model.ts`<br>`apps/dashboard/app/components/log-panel.tsx`<br>`apps/dashboard/app/components/agent-task-draft-model.test.ts`<br>`apps/dashboard/app/components/agent-task-draft-model.ts`<br>`apps/dashboard/app/components/agent-task-draft-panel.tsx`<br>`apps/dashboard/app/components/vision-live-screen.tsx`<br>`apps/dashboard/app/components/vision-locator-catalog.tsx`<br>`apps/dashboard/app/components/vision-operation-ledger.tsx`<br>`apps/dashboard/app/components/vision-operation-model.ts`<br>`apps/dashboard/app/components/vision-page-inventory.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline-model.ts`<br>`apps/dashboard/app/components/vision-progress-timeline.tsx`<br>`apps/dashboard/app/components/vision-provider-model.test.ts`<br>`apps/dashboard/app/components/vision-provider-model.ts`<br>`apps/dashboard/app/components/vision-provider-settings.tsx`<br>`apps/dashboard/app/components/vision-replay-model.ts`<br>`apps/dashboard/app/components/vision-result-summary.tsx`<br>`apps/dashboard/app/components/vision-session-detail.tsx`<br>`apps/dashboard/app/components/vision-task-assessment-model.test.ts`<br>`apps/dashboard/app/components/vision-task-assessment-model.ts`<br>`apps/dashboard/app/components/vision-task-assessment.tsx`<br>`apps/dashboard/app/components/vision-trajectory.tsx`<br>`apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/generation-dashboard.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx`<br>`workers/playwright/src/vision-dashboard.spec.ts` |
| `apps/dashboard/app/run-api.ts` | other | `apps/dashboard/app/api-client.ts` | `apps/dashboard/app/generation-dashboard.tsx`<br>`apps/dashboard/app/vision-dashboard.tsx` |
| `apps/dashboard/app/vision-dashboard.tsx` | other | `apps/dashboard/app/components/agent-ui.tsx`<br>`apps/dashboard/app/components/section.tsx`<br>`apps/dashboard/app/components/vision-session-detail.tsx`<br>`apps/dashboard/app/components/vision-provider-settings.tsx`<br>`apps/dashboard/app/components/vision-provider-model.ts`<br>`apps/dashboard/app/generation-api.ts`<br>`apps/dashboard/app/generation-types.ts`<br>`apps/dashboard/app/components/confirm-dialog.tsx`<br>`apps/dashboard/app/components/states.tsx`<br>`apps/dashboard/app/components/status-badge.tsx`<br>`apps/dashboard/app/components/vision-task-assessment.tsx`<br>`apps/dashboard/app/components/vision-task-assessment-model.ts`<br>`apps/dashboard/app/components/agent-task-draft-panel.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline.tsx`<br>`apps/dashboard/app/components/vision-progress-timeline-model.ts`<br>`apps/dashboard/app/components/vision-operation-model.ts`<br>`apps/dashboard/app/components/vision-trajectory.tsx`<br>`apps/dashboard/app/components/vision-replay-model.ts`<br>`apps/dashboard/app/run-api.ts` | `apps/dashboard/app/generation-dashboard.tsx` |
| `workers/playwright/src/vision-dashboard.spec.ts` | test | `apps/dashboard/app/generation-types.ts` | — |
| `workers/playwright/src/vision-stop-reasons.spec.ts` | test | — | — |

### Ranh giới (blast radius ra ngoài graph)

- **File ngoài graph đang gọi vào** (49): `apps/dashboard/app/admin/page.tsx`, `apps/dashboard/app/agent/page.tsx`, `apps/dashboard/app/change-password/page.tsx`, `apps/dashboard/app/checklist-api.ts`, `apps/dashboard/app/checklist-model.test.ts`, `apps/dashboard/app/checklist-results.test.ts`, `apps/dashboard/app/checklist-review-model.test.ts`, `apps/dashboard/app/checklist-review-model.ts`, `apps/dashboard/app/checklist-review-rules.test.ts`, `apps/dashboard/app/checklists/[id]/page.tsx`, `apps/dashboard/app/checklists/_components/approve-dialog.tsx`, `apps/dashboard/app/checklists/_components/bulk-bar.tsx`, `apps/dashboard/app/checklists/_components/file-preview.tsx`, `apps/dashboard/app/checklists/_components/hinted-checkbox.tsx`, `apps/dashboard/app/checklists/_components/plan-dialog.tsx`, `apps/dashboard/app/checklists/_components/plan-overview.tsx`, `apps/dashboard/app/checklists/_components/plan-tab.tsx`, `apps/dashboard/app/checklists/_components/result-matrix.tsx`, `apps/dashboard/app/checklists/_components/results-tab.tsx`, `apps/dashboard/app/checklists/_components/review-table.tsx`, `apps/dashboard/app/checklists/_components/row-sheet.tsx`, `apps/dashboard/app/checklists/_components/screenshot-dialog.tsx`, `apps/dashboard/app/checklists/_components/upload-dialog.tsx`, `apps/dashboard/app/checklists/page.tsx`, `apps/dashboard/app/components/activity-timeline-model.ts`, `apps/dashboard/app/components/activity-timeline.tsx`, `apps/dashboard/app/components/fixtures/vision-trajectory.ts`, `apps/dashboard/app/components/generation-provider-settings.tsx`, `apps/dashboard/app/components/vision-click-model.test.ts`, `apps/dashboard/app/components/vision-click-model.ts`, `apps/dashboard/app/components/vision-click-overlay.tsx`, `apps/dashboard/app/components/vision-conclusion.tsx`, `apps/dashboard/app/components/vision-operation-model.test.ts`, `apps/dashboard/app/components/vision-progress-timeline-model.test.ts`, `apps/dashboard/app/components/vision-replay-model.test.ts`, `apps/dashboard/app/generation-polling.ts`, `apps/dashboard/app/layout.tsx`, `apps/dashboard/app/login/page.tsx`, `apps/dashboard/app/page.tsx`, `apps/dashboard/app/projects/page.tsx`, `apps/dashboard/app/reviews/reviews-dashboard.tsx`, `apps/dashboard/app/run-api.test.ts`, `apps/dashboard/app/runs/[id]/page.tsx`, `apps/dashboard/app/runs/_components/action-ledger.tsx`, `apps/dashboard/app/runs/_components/artifacts-section.tsx`, `apps/dashboard/app/runs/_components/run-sections.tsx`, `apps/dashboard/app/runs/_components/run-summary.tsx`, `apps/dashboard/app/runs/page.tsx`, `apps/dashboard/app/select-tenant/page.tsx`
- **File ngoài graph bị graph này gọi** (8): `apps/dashboard/app/components/activity-timeline.tsx`, `apps/dashboard/app/components/agent-workspace-model.ts`, `apps/dashboard/app/components/generation-provider-settings.tsx`, `apps/dashboard/app/components/theme-provider.tsx`, `apps/dashboard/app/components/vision-click-model.ts`, `apps/dashboard/app/components/vision-click-overlay.tsx`, `apps/dashboard/app/components/vision-conclusion.tsx`, `apps/dashboard/app/generation-polling.ts`

```mermaid
graph LR
  n0["agent-task-draft-model.test.ts<br/><small>apps/dashboard/app/components</small>"]
  n1["generation-types.ts<br/><small>apps/dashboard/app</small>"]
  n2["agent-task-draft-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n3["agent-task-draft-panel.tsx<br/><small>apps/dashboard/app/components</small>"]
  n4["agent-ui.tsx<br/><small>apps/dashboard/app/components</small>"]
  n5["section.tsx<br/><small>apps/dashboard/app/components</small>"]
  n6["vision-task-assessment.tsx<br/><small>apps/dashboard/app/components</small>"]
  n7["vision-task-assessment-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n8["generation-api.ts<br/><small>apps/dashboard/app</small>"]
  n9["app-shell.test.ts<br/><small>apps/dashboard/app/components</small>"]
  n10["confirm-dialog-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n11["app-shell-state.ts<br/><small>apps/dashboard/app/components</small>"]
  n12["state-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n13["status-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n14["app-shell.tsx<br/><small>apps/dashboard/app/components</small>"]
  n15["confirm-dialog.tsx<br/><small>apps/dashboard/app/components</small>"]
  n16["log-model.test.ts<br/><small>apps/dashboard/app/components</small>"]
  n17["log-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n18["log-panel.tsx<br/><small>apps/dashboard/app/components</small>"]
  n19["status-badge.tsx<br/><small>apps/dashboard/app/components</small>"]
  n20["states.tsx<br/><small>apps/dashboard/app/components</small>"]
  n21["vision-live-screen.tsx<br/><small>apps/dashboard/app/components</small>"]
  n22["vision-provider-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n23["vision-operation-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n24["vision-progress-timeline-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n25["vision-screen-stream.ts<br/><small>apps/dashboard/app/components</small>"]
  n26["vision-locator-catalog.tsx<br/><small>apps/dashboard/app/components</small>"]
  n27["vision-operation-ledger.tsx<br/><small>apps/dashboard/app/components</small>"]
  n28["vision-page-inventory.tsx<br/><small>apps/dashboard/app/components</small>"]
  n29["vision-progress-timeline.tsx<br/><small>apps/dashboard/app/components</small>"]
  n30["vision-provider-model.test.ts<br/><small>apps/dashboard/app/components</small>"]
  n31["vision-provider-settings.tsx<br/><small>apps/dashboard/app/components</small>"]
  n32["vision-replay-model.ts<br/><small>apps/dashboard/app/components</small>"]
  n33["vision-result-summary.tsx<br/><small>apps/dashboard/app/components</small>"]
  n34["vision-screen-stream.test.ts<br/><small>apps/dashboard/app/components</small>"]
  n35["vision-session-detail.tsx<br/><small>apps/dashboard/app/components</small>"]
  n36["vision-task-assessment-model.test.ts<br/><small>apps/dashboard/app/components</small>"]
  n37["vision-trajectory.tsx<br/><small>apps/dashboard/app/components</small>"]
  n38["generation-api.test.ts<br/><small>apps/dashboard/app</small>"]
  n39["api-client.ts<br/><small>apps/dashboard/app</small>"]
  n40["generation-dashboard.test.ts<br/><small>apps/dashboard/app</small>"]
  n41["generation-dashboard.tsx<br/><small>apps/dashboard/app</small>"]
  n42["vision-dashboard.tsx<br/><small>apps/dashboard/app</small>"]
  n43["run-api.ts<br/><small>apps/dashboard/app</small>"]
  n44["vision-dashboard.spec.ts<br/><small>workers/playwright/src</small>"]
  n45["vision-stop-reasons.spec.ts<br/><small>workers/playwright/src</small>"]
  n0 --> n1
  n0 --> n2
  n2 --> n1
  n3 --> n4
  n3 --> n5
  n3 --> n6
  n3 --> n7
  n3 --> n2
  n3 --> n8
  n3 --> n1
  n9 --> n10
  n9 --> n11
  n9 --> n12
  n9 --> n13
  n14 --> n11
  n15 --> n10
  n16 --> n1
  n16 --> n17
  n17 --> n1
  n18 --> n8
  n18 --> n1
  n18 --> n4
  n18 --> n17
  n18 --> n19
  n18 --> n13
  n20 --> n12
  n19 --> n13
  n21 --> n8
  n21 --> n1
  n21 --> n4
  n21 --> n22
  n21 --> n23
  n21 --> n24
  n21 --> n25
  n26 --> n1
  n26 --> n4
  n26 --> n5
  n27 --> n1
  n27 --> n4
  n27 --> n23
  n27 --> n22
  n23 --> n1
  n28 --> n1
  n28 --> n4
  n28 --> n5
  n24 --> n1
  n24 --> n22
  n29 --> n8
  n29 --> n1
  n29 --> n4
  n29 --> n5
  n29 --> n19
  n29 --> n24
  n29 --> n22
  n30 --> n1
  n30 --> n22
  n22 --> n1
  n31 --> n1
  n31 --> n4
  n31 --> n22
  n32 --> n1
  n33 --> n1
  n33 --> n8
  n33 --> n23
  n33 --> n22
  n33 --> n7
  n33 --> n4
  n33 --> n5
  n34 --> n25
  n35 --> n8
  n35 --> n1
  n35 --> n4
  n35 --> n15
  n35 --> n18
  n35 --> n26
  n35 --> n23
  n35 --> n27
  n35 --> n33
  n35 --> n22
  n35 --> n7
  n35 --> n6
  n35 --> n21
  n35 --> n29
  n35 --> n28
  n35 --> n24
  n36 --> n1
  n36 --> n7
  n36 --> n22
  n7 --> n1
  n7 --> n13
  n6 --> n1
  n6 --> n4
  n6 --> n19
  n6 --> n7
  n37 --> n8
  n37 --> n1
  n37 --> n4
  n37 --> n32
  n38 --> n8
  n38 --> n17
  n8 --> n39
  n8 --> n1
  n40 --> n2
  n41 --> n4
  n41 --> n5
  n41 --> n15
  n41 --> n20
  n41 --> n19
  n41 --> n42
  n41 --> n3
  n41 --> n2
  n41 --> n8
  n41 --> n1
  n41 --> n43
  n43 --> n39
  n42 --> n4
  n42 --> n5
  n42 --> n35
  n42 --> n31
  n42 --> n22
  n42 --> n8
  n42 --> n1
  n42 --> n15
  n42 --> n20
  n42 --> n19
  n42 --> n6
  n42 --> n7
  n42 --> n3
  n42 --> n29
  n42 --> n24
  n42 --> n23
  n42 --> n37
  n42 --> n32
  n42 --> n43
  n44 --> n1
```

<!-- hgraph:end auto -->
