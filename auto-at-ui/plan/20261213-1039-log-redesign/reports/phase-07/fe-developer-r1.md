STATUS: DONE

# Phase 7 bước 4 — rà docs/graphs/vision-dashboard.md theo timeline và nhịp làm mới mới

Thời điểm: 2026-12-13. Repo: auto-at-ui (nhánh feat/agent-live-display). Chỉ sửa một file: `docs/graphs/vision-dashboard.md`. Không sửa code, không sửa README (thuộc be-developer), không commit/push/checkout/stash/reset.

## CONTEXT_CHECK
- conventions: `docs/code-standards.md` (chỉ mục trỏ về `AGENTS.md`; đã đọc). `AGENTS.md` đã đọc qua hook. Không có `docs/design-guidelines.md` cho phần này; không liên quan vì không đổi UI.
- graphs: `vision-dashboard` (file đích). Đọc thêm mục "Chạm vào đây thì phải kiểm tra thêm" và bảng auto của graph.
- blast radius: 4 file phụ thuộc (depth 2) theo `hgraph brief` (`activity-timeline-model.test.ts`, `activity-timeline.tsx`, `generation-dashboard.tsx`, `runs/[id]/page.tsx`). Không đổi code nên không ảnh hưởng runtime; chỉ đổi mô tả trong graph.

## Ghi chú về brief
- `hgraph brief` báo `apps/dashboard/app/components/vision-dashboard.tsx` là file chưa có graph. Đường dẫn đó không tồn tại; file thật là `apps/dashboard/app/vision-dashboard.tsx`, và file này ĐÃ nằm trong graph `vision-dashboard` (bảng auto, dòng `vision-dashboard.tsx`). Không cần `hgraph add`.
- `apps/dashboard/app/components/activity-timeline-model.ts` chưa thuộc graph nào và không thuộc Vision: `activity-timeline.tsx` chỉ được dùng ở `generation-dashboard.tsx:200` và `:226` (timeline của run và generation). Không thêm vào graph Vision; không đưa vào `files:`.
- Không chạy `hgraph add`/`sync`: prompt chỉ cho sửa mô tả chữ, và phần auto của graph đã khớp với danh sách file hiện tại.

## Đối chiếu code (đã đọc, không sửa)
- `apps/dashboard/app/components/activity-timeline-model.ts`: `timelineConnectionLabel("polling")` trả "Reconnecting - polling fallback active". Nhãn "polling" chỉ xuất hiện khi `connection === "polling"`. `activity-timeline.tsx:33-34` đặt `complete` khi `live` là false, còn `:54` đặt `polling` chỉ khi SSE lỗi lúc đang live. Vậy phiên đã xong không hiện nhãn "polling" (khớp phase-05 bước 6).
- `apps/dashboard/app/vision-dashboard.tsx:143-180`: `requestRefresh` gọi `nextRefresh` (gom tối đa 1 lượt/giây, có lượt chờ sau khi lượt đang chạy xong). Mỗi lượt `refreshSelected` gọi 4 GET: `getVisualExploration`, `listVisualActions`, `getVisualTrajectory`, `getVisionResult`.
- `apps/dashboard/app/components/vision-operation-model.ts:30-41`: `RefreshGate`, `idleRefreshGate`, `nextRefresh(gate, event, now, gapMs = 1000)`. Có test ở `vision-operation-model.test.ts`.
- `apps/dashboard/app/components/vision-progress-timeline.tsx`: SSE `activity` gọi `onActivity`. Khi SSE lỗi hoặc không có `EventSource`, poll mỗi 5 s (`:55`) với `after` từ `resumeAfter` (`:16`, trừ 10 s). `live=false` thì chỉ tải một lần (`:58-61`). Có prop `failureReason` (`:21-26`, hiện ở `:91`).
- `apps/dashboard/app/components/vision-progress-timeline-model.ts:105`: `visionFailureLine` chỉ trả chuỗi khi state là `unavailable` hoặc `cancelled`.
- `apps/dashboard/app/components/vision-session-detail.tsx:45-69`: poll result/trace/locators mỗi 5 s (`setTimeout(load, 5_000)` ở `:69`) khi `shouldPollVisionResult` còn pending.
- `apps/dashboard/app/components/vision-live-screen.tsx`: `ScreenImage` ở `:106`. Khi live, stream vào canvas; `<img>` poll `getVisionScreen` mỗi 1 s làm dự phòng và cứ 10 lần lại thử stream (`:167`). Frame đã lưu dùng `frameCache` (`:93-103`, `createHeldCache`, giữ 5 s sau khi hết người giữ). Revoke blob URL ở `:137`, `:213`.
- `apps/dashboard/app/vision-dashboard.tsx:197-207`: revoke blob URL của frame replay.

## Thay đổi trong docs/graphs/vision-dashboard.md
1. Mục 5 "Vì sao các file này ảnh hưởng lẫn nhau": số dòng cập nhật `vision-session-detail.tsx:42-65` → `:45-69`; `VisionLiveScreen` `:86` → `:94`; `VisionOperationLedger` `:87` → `:95`. Mô tả poll 5 s giữ nguyên (đúng với code).
2. Mục 6: mô tả live screen được sửa cho đúng với code hiện tại. Trước đây ghi "poll getVisionScreen mỗi 1s khi live". Nay: khi live nhận frame qua stream vào canvas; `<img>` poll 1 s là dự phòng và thử stream lại mỗi 10 lần; frame đã lưu dùng `frameCache` chung một blob URL theo frame id. `ScreenImage` `:57` → `:106`; `onFollow/selectedId` `:66` → `vision-session-detail.tsx:35-36`.
3. Mục 9 (mới, sau mục 8): mô tả `VisionProgressTimeline`: nguồn SSE, `onActivity` → `requestRefresh` gom tối đa 1 lượt/giây (`nextRefresh`, `gapMs` 1000), sự kiện cuối luôn có một lượt, 4 GET mỗi lượt; poll dự phòng 5 s với `after`; `live=false` chỉ tải một lần; dòng lý do lỗi đầu timeline (`visionFailureLine`); ghi chú rằng `activity-timeline*` là timeline của run/generation, không phải Vision.
4. Dòng "Cần xem lại bằng tay": cập nhật số dòng và danh sách chỗ cần kiểm tay (poll 5 s, 1 s, gom làm mới `:143-180`, revoke blob URL). Thêm: logic thuần gom làm mới có test ở `vision-operation-model.test.ts`.

Không sửa phần auto (`<!-- hgraph:begin auto -->`) và frontmatter.

## Chưa làm / ngoài phạm vi
- Số dòng khác trong mục "Chức năng" và mục 1-4, 7 (ví dụ `vision-dashboard.tsx:99`, `:168`, `:227`, `:243-252`, `vision-session-detail.tsx:84-100`) chưa đối chiếu lại; phần này không thuộc timeline/nhịp làm mới nên không sửa.
- README: không đụng (thuộc be-developer).
- Không chạy test/lint của dashboard: không đổi code.
- Chưa xác minh bằng browser: không cần, vì chỉ sửa mô tả graph.

## Kiểm tra
- `hgraph check` (chạy trong auto-at-ui, đọc exit code trực tiếp, không pipe): exit=0, output: `hgraph check — 10 graph, 748 file source` / `✔ Không có vấn đề.`
- Output được ghi ra `plan/20261213-1039-log-redesign/reports/phase-07/fe-developer-r1.hgraph-check.txt` bằng redirect shell (không phải heredoc). Nếu cần giữ đúng quy tắc chỉ ghi bằng Write/Edit thì xoá file này.

## GRAPH_UPDATE
- graph đã cập nhật: vision-dashboard (chỉ mô tả chữ; không thêm/xoá file, không đổi quan hệ import)
- file mới đã đưa vào graph: không có
- hgraph check --changed: không chạy (prompt yêu cầu `hgraph check`, không dùng `--changed`). `hgraph check`: exit 0, "Không có vấn đề."

## Đề xuất cho phiên chính
- Nếu be-developer sửa README về dashboard, đối chiếu lại với mục 9 của graph (nhịp 1 giây và 5 giây).
- Không cần lập graph mới cho timeline run/generation ở phase này.
