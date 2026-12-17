---
phase: 2
title: "Worker Playwright: log và mặc định bằng chứng"
status: completed
priority: P1
owner: both
qa: required
dependencies: []
---

## Mục tiêu

1. Worker Playwright không ghi cùng một sự kiện ở hai nơi (stdout và file runner-log).
2. Từ chối do phiên bận hoặc đã đóng của luồng màn hình live không còn là cảnh báo.
3. Run pass với policy mặc định không giữ trace và video (quyết định của user 2026-12-13); run hỏng vẫn giữ đủ; ảnh chụp cuối vẫn giữ khi pass.

Số đo nền: trace khi pass trung bình 3,8 MB mỗi run (181 file, 671 MB); 85 dòng `vision.request_rejected` trong 9 giờ đều là `live_screen_stream` 422 (`session_busy` 54, `session_unavailable` 31).

## Database Impact

Không đụng schema. Số dòng `artifacts` mới cho mỗi run pass giảm (không còn trace, video).

## File liên quan

Sửa (backend / worker):
- `workers/playwright/src/execute.ts` — **đang có thay đổi chưa commit, sửa chồng lên.** Các dòng `logEvent("info", "runner.step.completed" …)` (~510), `runner.evidence.collection_started` (~540), `runner.evidence.collection_completed` (~571); mặc định `?? true` của trace và video (~385, 386, 491, 554).
- `workers/playwright/src/server.ts` — `runner.execution.completed` nằm ở dòng 80: thêm `duration_ms`. Giữ `runner.request.accepted` và dòng lỗi.
- `workers/playwright/src/vision-http.ts` — chọn mức log trong `response.once("finish")` (~dòng 31-46).
- `workers/playwright/src/observability.spec.ts`, `workers/playwright/src/vision-observability.spec.ts`, `workers/playwright/src/contract.spec.ts` (đang sửa dở) — test.
- `packages/contracts/src/auto_at/contracts/execution.py` — `ArtifactPolicy` (dòng 53-62): `trace_on_success`, `video_on_success` mặc định thành `False`; sửa comment ở dòng 57-58 cho đúng hành vi mới.
- `apps/control-plane/application/generation.py` — dòng 377 (`CreateRunCommand` của run kiểm chứng bản nháp) đang dùng `ArtifactPolicy()`. Dòng 316 chỉ là `preflight`, không chạy run, không cần đổi.
- Test Python liên quan tới policy mặc định (tìm bằng grep `ArtifactPolicy(` và `on_success` trong `tests/`).

Sửa (frontend):
- `apps/dashboard/app/projects/page.tsx` — dòng 19, hằng `artifactPolicy` gửi kèm khi tạo run đang đặt cứng `trace_on_success: true, video_on_success: true`.

Không sửa: `packages/contracts/fixtures/execution-v1/*.json` (fixture truyền rõ giá trị, vẫn hợp lệ); `apps/control-plane/application/checklist_execution.py`, `checklist_resolve.py` (đã truyền rõ policy).

## Luồng dữ liệu của phase này

Run thường: control-plane dựng `TestExecutionRequest.artifact_policy` → worker `execute.ts` đọc policy → quyết định bật `recordVideo`, giữ `trace.zip`, video → danh sách artifact → control-plane tải lên RustFS và ghi bảng `artifacts`.

Log: `execute.ts` gọi `runnerLog.record(…)` (vào `runner-log.jsonl`, artifact của run) và `logEvent(…)` (stdout). Sau phase này sự kiện mức info theo từng bước chỉ còn ở runner-log.

## Convention áp dụng

`AGENTS.md`:
- "Required checks", điểm 4: thay đổi ảnh hưởng thực thi phải giữ contract `TestExecutionRequest` / `TestExecutionResult`. Ở đây chỉ đổi **giá trị mặc định**, không thêm bớt trường, không đổi `contract_version`.
- "Code organization rules": contract dùng chung nằm ở `packages/contracts/`, không nhân bản.

## Graph liên quan

- Đọc trước: `docs/graphs/playwright-vision-worker.md`, `docs/graphs/vision-dashboard.md`.
- Không thêm hay xoá file → sau khi xong chỉ chạy `hgraph check` trong `auto-at-ui/`, đọc exit code trực tiếp.

## Các bước thực hiện

Backend / worker (`be-developer`):
1. `execute.ts`: xoá các lời gọi `logEvent` mức info trùng với `runnerLog.record` cho `runner.step.completed`, `runner.evidence.collection_started`, `runner.evidence.collection_completed`. Giữ nguyên `runnerLog.record`. Giữ mọi `logEvent` mức warn / error. Ở `server.ts:80`, thêm `duration_ms` (từ lúc nhận request tới lúc trả kết quả) vào `runner.execution.completed`.
2. `vision-http.ts`: khi `rejected` và `fields.stage === "live_screen_stream"` và `failureCode` là `session_busy` hoặc `session_unavailable` thì ghi ở mức `info`; tên event `vision.request_rejected` và các trường giữ nguyên. Mọi từ chối khác vẫn `warn`.
3. `execution.py`: `trace_on_success: bool = False`, `video_on_success: bool = False`; `screenshot_on_success` giữ `True`. Viết lại comment: ảnh chụp cuối giữ khi pass, trace và video chỉ giữ khi hỏng trừ khi policy bật rõ. Các nơi dùng `ArtifactPolicy()` mặc định sẽ theo giá trị mới: `api/v1/routes/runs.py:63` (`default_factory`) và `application/runs.py:112`.
4. `execute.ts`: đổi giá trị dự phòng `?? true` thành `?? false` cho trace và video (bốn chỗ ở trên) để worker và contract cùng một mặc định khi trường vắng. `screenshot_on_success ?? true` giữ nguyên.
5. `generation.py:377`: run kiểm chứng bản nháp do người duyệt xem lại trước khi phê duyệt. Truyền rõ `ArtifactPolicy(trace_on_success=True)` để người duyệt vẫn xem được trình duyệt đã làm gì; video theo mặc định mới (tắt khi pass). Đây là **ngoại lệ** so với quyết định "chỉ giữ khi run hỏng"; phiên chính đã nêu với user khi bàn giao plan. Nếu user không đồng ý ngoại lệ thì bỏ bước này (run kiểm chứng theo mặc định mới).
6. Chạy `uv run ruff check .`, `uv run pytest`, và test của worker (`pnpm --filter` theo `package.json` của `workers/playwright`).

Frontend (`fe-developer`):
7. `projects/page.tsx:19`: đổi hằng `artifactPolicy` thành `trace_on_success: false, video_on_success: false`; giữ `screenshot_on_success: true` và ba trường `*_on_failure: true`. Nếu có chỗ hiển thị mô tả policy cho người dùng thì sửa câu chữ cho khớp.

## Unit test phải viết

- `ArtifactPolicy()` có `trace_on_success is False`, `video_on_success is False`, `screenshot_on_success is True`, ba `*_on_failure is True`.
- Worker, chế độ steps: run pass với policy vắng trường `*_on_success` → danh sách artifact không có trace và video, có ảnh chụp; run hỏng → có trace và video.
- Worker, chế độ `playwright_test_source`: cấu hình sinh ra dùng `retain-on-failure` cho trace và video khi trường vắng; `on` khi policy bật rõ.
- Worker: một run không phát `runner.step.completed` ra stdout nhưng `runner-log.jsonl` vẫn có sự kiện đó.
- `vision-http`: từ chối `live_screen_stream` với `session_busy` → mức `info`; từ chối với mã khác (ví dụ `authentication_failed`) → `warn`.
- `generation`: request dựng cho run kiểm chứng bản nháp có `trace_on_success == True`.
- Dashboard: nếu `projects/page.tsx` có test cho payload tạo run thì cập nhật; nếu không có, thêm một khẳng định ở test gần nhất về payload.

## Tiêu chí xong (checklist)

- [ ] Run pass mặc định: không có artifact trace, video; có ảnh chụp, runner-log, manifest.
- [ ] Run hỏng mặc định: có trace, video, ảnh chụp.
- [ ] Run kiểm chứng bản nháp (generation) vẫn có trace khi pass.
- [ ] Run tạo từ dashboard gửi `trace_on_success: false`, `video_on_success: false`.
- [ ] stdout của worker không còn `runner.step.completed`, `runner.evidence.*` mức info.
- [ ] `vision.request_rejected` của `live_screen_stream` do `session_busy` / `session_unavailable` ở mức info.
- [ ] `contract_version` không đổi; fixture `execution-v1` vẫn qua test contract.
- [ ] Test Python, worker, dashboard qua.

QA (bắt buộc): phiên chính soạn trước hai payload run kiểu steps trên fixture task-ui và lưu vào `reports/phase-02/payloads/`: một run pass (mở `http://task-target:7300/todos`, khẳng định một dòng chữ có thật trên trang) và một run hỏng có chủ đích (cùng các bước, khẳng định một dòng chữ không tồn tại). Cả hai không truyền `artifact_policy`. Chạy hai run đó qua stack local sau khi phiên chính rebuild `playwright-worker`, `control-plane`, `dashboard`; đối chiếu danh sách artifact của hai run với tiêu chí 11 của plan; mở trang chi tiết run kiểm rằng phần bằng chứng hiển thị đúng khi thiếu trace và video (không lỗi, không ô trống vỡ bố cục). Kiểm thêm: sau run pass, thư mục staging của run trong volume `execution-artifacts` không còn file video tạm; `docker logs auto-at-ui-playwright-worker-1` của hai run không có `runner.step.completed`.

## Rủi ro & tín hiệu nhận biết hỏng

- Trang chi tiết run hoặc luồng duyệt bản nháp có thể giả định luôn có trace / video. Tín hiệu: ô xem bằng chứng lỗi hoặc liên kết chết khi run pass.
- `recordVideo` bật ngay từ đầu run (`execute.ts:~492`) vì chưa biết run pass hay hỏng; với mặc định mới video vẫn phải được quay khi `video_on_failure` bật, chỉ **không giữ** khi pass. Đừng tắt quay.
- Benchmark vision (`benchmark/vision/**`) có kind `*-trace`, `*-video` riêng; kiểm xem harness có dựa vào policy mặc định không trước khi đổi (grep `ArtifactPolicy` và `on_success` trong `benchmark/` và `scripts/`). Nếu có, truyền rõ policy ở đó và ghi vào báo cáo. Nếu nguồn của `benchmark/vision/codex/manifest.json` đổi thì phải đóng dấu lại manifest.
- `execute.ts` và `contract.spec.ts` đang có thay đổi chưa commit: đọc diff hiện có (`git diff -- <file>`) trước khi sửa.
