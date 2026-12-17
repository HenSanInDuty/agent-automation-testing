STATUS: DONE
CONTEXT_CHECK: ok

# Phase 2 (B1) — phần frontend, bước 7 — fe-developer r1

Ngày: 2026-12-13. Repo: `auto-at-ui`, nhánh `feat/agent-live-display`. Không commit, không đụng backend/worker/contract/generation, không thêm file mới, không đổi graph.

## CONTEXT_CHECK

- conventions: `docs/code-standards.md` (chỉ mục, trỏ về `AGENTS.md`), `AGENTS.md` ("Required checks", "Code organization rules"). `docs/api-conventions.md` không đọc vì thay đổi không đụng API. Không có `docs/design-guidelines.md` trong brief.
- graphs: `docs/graphs/vision-dashboard.md` (đọc). `docs/graphs/checklist-dashboard.md` có trong brief nhưng không liên quan tới file này. `apps/dashboard/app/projects/page.tsx` chưa thuộc graph nào (brief báo, giữ nguyên theo prompt: không đổi graph).
- blast radius: 0 file phụ thuộc vào `projects/page.tsx` (depth 2); 6 file nền nó phụ thuộc (`api-client.ts`, `components/page-header.tsx`, `components/section.tsx`, `components/states.tsx`, `run-api.ts`, `components/state-model.ts`), không đổi file nào trong số đó.

## Impact inventory

- Màn hình / route: `/projects` (tạo run từ test case). Không đổi route.
- Component: `apps/dashboard/app/projects/page.tsx` sửa một hằng (dòng 19). Không component nào tạo/xoá.
- State & data: không đổi store, query key, shape response. Payload `POST /api/v1/runs` chỉ đổi giá trị `artifact_policy.trace_on_success` và `video_on_success` từ `true` sang `false`.
- Contract backend: `artifact_policy` (`trace_on_failure`, `video_on_failure`, `screenshot_on_failure`, `trace_on_success`, `video_on_success`, `screenshot_on_success`, `retain_days`). Không đổi trường nào; `Run["artifact_policy"]` trong `run-api.ts` giữ nguyên.
- Design token / style: không đổi.
- Trạng thái phải xử lý: không đổi (chỉ đổi giá trị trong payload).
- Responsive / A11y: không đổi (không đổi markup).
- Mô tả policy cho người dùng: tìm trong `apps/dashboard` không có chỗ nào hiển thị chữ về trace/video cho người dùng trên trang này. Không sửa câu chữ nào.

## Thay đổi

1. `apps/dashboard/app/projects/page.tsx:19` — hằng `artifactPolicy`:
   - trước: `trace_on_success: true, video_on_success: true, screenshot_on_success: true, retain_days: 30`
   - sau: `trace_on_success: false, video_on_success: false, screenshot_on_success: true, retain_days: 30`
   - giữ nguyên `trace_on_failure`, `video_on_failure`, `screenshot_on_failure` đều `true`.
2. `apps/dashboard/app/run-api.test.ts` — thêm một test: "a run created from the projects screen keeps only the final screenshot on success and the diagnostics on failure".
   - Lý do không test payload bằng cách gọi hàm: hằng nằm trong file page của Next (không export được từ `page.tsx`), `createRun` nhận policy từ bên ngoài. Vì vậy test đọc source `projects/page.tsx` bằng `readFileSync` (cùng cách với `checklist-agent-rule.test.ts` và `generation-dashboard.test.ts`), lấy literal `artifactPolicy` và khẳng định 6 cờ.
   - Chọn `run-api.test.ts` vì đây là test gần nhất về API tạo run/project của dashboard; không tạo file mới.

## Kết quả kiểm tra (output thật)

`apps/dashboard` — `npm test` (log đầy đủ: `plan/20261213-1039-log-redesign/reports/phase-02/npm-test-r1.txt`):

```
✔ project creation sends only the user-facing name and target (32.4179ms)
✔ run reporting is read through the dedicated immutable report route (0.8168ms)
✔ a run created from the projects screen keeps only the final screenshot on success and the diagnostics on failure (0.9424ms)
✔ artifact archive download uses the run-scoped ZIP route (0.2942ms)
ℹ tests 237
ℹ pass 237
ℹ fail 0
ℹ skipped 0
ℹ duration_ms 1618.5779
```

Mốc trước là 236 pass 0 fail; sau thay đổi là 237 pass 0 fail (236 cũ + 1 test mới). Test mới đọc giá trị `false` nên sẽ đỏ nếu quay về `true`.

`npm run typecheck` (`tsc --noEmit`), exit 0 (log: `typecheck-r1.txt`):

```
> @auto-at/dashboard@0.1.0 typecheck
> tsc --noEmit
```

`npx eslint app/projects/page.tsx app/run-api.test.ts`, exit 0, không có cảnh báo (log: `lint-r1.txt`). Đây là lint trên hai file đã sửa; `npm run lint` toàn bộ không chạy.

`hgraph check` (không `--changed`) từ `auto-at-ui/`, exit 0 (log: `hgraph-check-r1.txt`):

```
hgraph check — 10 graph, 745 file source
✔ Không có vấn đề.
```

`git diff --stat` hai file:
```
 apps/dashboard/app/projects/page.tsx |  2 +-
 apps/dashboard/app/run-api.test.ts  | 14 ++++++++++++++
```

## Chưa xác minh bằng mắt

- Không mở browser / không chạy stack (prompt cấm docker, và thay đổi chỉ là một giá trị trong payload, không đổi markup). Không có khẳng định nào về UI trong báo cáo này.
- Chưa chạy run thật để xác nhận artifact không còn trace/video: phần đó là QA của phiên chính (phase-02 mục QA), không thuộc bước 7.

## GRAPH_UPDATE

- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import.
- file mới đã đưa vào graph: không có.
- `hgraph check --changed`: không chạy (prompt yêu cầu `hgraph check`); `hgraph check`: exit 0, xem trên.
- Ghi chú: `apps/dashboard/app/projects/page.tsx` vẫn "chưa thuộc graph nào" theo brief. Không sửa vì prompt cấm đổi graph; nếu cần đưa vào `vision-dashboard` hoặc `checklist-dashboard`, để phiên chính quyết.

## Ngoài phạm vi (không đụng)

- Không sửa backend, worker, `packages/contracts`, `generation.py`, `execution.py`, fixture.
- Không sửa file dirty khác trong cây làm việc (không hoàn tác, không stage).

## Ghi chú

- Không có ESCALATE, NEEDS_PERMISSION hay CONVENTION_ISSUE.
- Không có lệnh nào bị từ chối.
