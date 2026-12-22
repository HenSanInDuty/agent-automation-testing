STATUS: DONE

# Phase 2 (B1) - backend / worker - be-developer r1

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (chỉ là chỉ mục sang AGENTS.md); plan.md, phase-02-worker-evidence.md
- graphs: playwright-vision-worker (có execute.ts, server.ts, vision-http.ts, các spec); vision-dashboard đã đọc (phần FE, không đụng); execution.py nằm trong checklist-upload / vision-agent-loop / vision-exploration; generation.py trong agent-task-draft
- blast radius: execution.py bị 141 file phụ thuộc (depth 2) theo `hgraph brief`; thay đổi chỉ là giá trị mặc định, không thêm/bớt trường, `contract_version` giữ "v1"

## Impact inventory

Database: không đụng (không schema, không migration). Số dòng `artifacts` mới cho mỗi run pass giảm (hết `trace`, `video`).

Public contract: chỉ đổi giá trị mặc định của `ArtifactPolicy` (`trace_on_success`, `video_on_success`: True -> False). Fixture `execution-v1/*.json` không đổi (truyền rõ giá trị), vẫn qua test contract.

Caller của `ArtifactPolicy()` mặc định (grep): `api/v1/routes/runs.py:63` (default_factory), `application/runs.py:112`, `generation.py:316` (preflight, không chạy run, giữ nguyên). `checklist_execution.py`, `checklist_resolve.py` truyền rõ, không đổi.

Rủi ro "harness benchmark dựa vào mặc định": grep `ArtifactPolicy`, `artifact_policy`, `on_success` trong `benchmark/`, `benchmarks/`, `scripts/`, `qa/`, `tests/`: không có harness nào dựa vào mặc định. `scripts/run_agent_task_draft_e2e.py:512` chỉ chép `request["artifact_policy"]` từ request có sẵn. `benchmark/` không nhắc tới. Không cần truyền rõ policy ở đó.

Manifest `benchmark/vision/codex/manifest.json`: danh sách `sources` có `workers/playwright/src/vision-http.ts` và `workers/playwright/src/vision-observability.spec.ts`; cả hai tôi đã sửa, nên hash nguồn trong manifest lệch. Tôi KHÔNG sửa manifest. Phase 7 phải đóng dấu lại (`execute.ts`, `server.ts`, `execution.py`, `generation.py`, `contract.spec.ts`, `observability.spec.ts` không nằm trong `sources`).

## File sửa

| File | Thay đổi |
|---|---|
| `workers/playwright/src/execute.ts` (đã có thay đổi chưa commit, sửa chồng, không hoàn tác) | Xoá 3 `logEvent` info: `runner.step.completed`, `runner.evidence.collection_started`, `runner.evidence.collection_completed` (`runnerLog.record` giữ nguyên; mọi `logEvent` warn/error giữ). Mặc định `?? true` -> `?? false` cho trace/video (config chế độ source, `retainVisualEvidence`, nhánh giữ trace). Tách `playwrightEvidenceModes(policy)` (export, thuần) từ ba dòng dựng `trace/video/screenshot` của config chế độ source. `recordVideo` vẫn bật khi `video_on_failure` bật (điều kiện `video_on_failure \|\| retainVisualEvidence` không đổi), file video tạm bị `rm` khi pass |
| `workers/playwright/src/server.ts` | `runner.execution.completed` thêm `duration_ms` (từ lúc handler nhận request tới lúc có kết quả) |
| `workers/playwright/src/vision-http.ts` | Thêm `isExpectedStreamRefusal(fields, failureCode)` (export); `vision.request_rejected` của `live_screen_stream` với `session_busy` / `session_unavailable` ghi mức `info`, tên event và trường giữ nguyên; từ chối khác vẫn `warn` |
| `packages/contracts/src/auto_at/contracts/execution.py` | `trace_on_success=False`, `video_on_success=False`, `screenshot_on_success=True` giữ; viết lại comment |
| `apps/control-plane/application/generation.py` | Dòng 377 (nay 377-379): `ArtifactPolicy(trace_on_success=True)` kèm comment ngoại lệ |
| `workers/playwright/src/observability.spec.ts` | 4 test mới (steps mode, chạy Chromium thật) |
| `workers/playwright/src/vision-observability.spec.ts` | 2 test mới |
| `workers/playwright/src/contract.spec.ts` (đang sửa dở, thêm 1 test cuối, import thêm `playwrightEvidenceModes`) | 1 test mới |
| `tests/test_execution_contract_fixtures.py` | 2 test mới |
| `tests/test_agent_task_review_guards.py` | 1 test mới (không cần Postgres) |

Không tạo, không xoá file. Không sửa: `apps/dashboard/**` (fe-developer), fixture `execution-v1`, `checklist_*`.

### Ngoại lệ chờ user xác nhận
Bước 5: run kiểm chứng bản nháp (`generation.py` `DecideGeneratedDraft`, run tạo khi duyệt) giữ **trace** khi pass (`trace_on_success=True`); video tắt khi pass theo mặc định mới. Đây là ngoại lệ so với quyết định "chỉ giữ khi run hỏng". Nếu user không đồng ý: xoá `trace_on_success=True` (về `ArtifactPolicy()`) và xoá test `test_the_verification_run_keeps_its_trace_when_it_passes`.

### Ladder cho helper mới
- `playwrightEvidenceModes` (execute.ts): rung "dùng lại / tách hàm có sẵn". Config sinh ra bị `rm` ngay khi run xong và host Windows không chạy được chế độ source (cần `/ms-playwright`), nên không có cách khác để khẳng định `retain-on-failure` vs `on`; tách ba dòng sẵn có thành hàm thuần 6 dòng, hành vi không đổi, dùng đúng một chỗ.
- `isExpectedStreamRefusal` (vision-http.ts): rung "điều kiện nhỏ, đặt tên". Giữ điều kiện ngoài khối `finish`, test được trực tiếp cho `session_busy` (dựng `session_busy` qua HTTP cần phiên Chromium thật, đã được `qa-screen-stream.spec.ts` phủ phần trạng thái 422).
- Không file mới, không abstraction nào khác.

## Test (output thật)

Mọi file output lưu ở `plan/20261213-1039-log-redesign/reports/phase-02/`.

`npx tsc --noEmit` (workers/playwright): exit 0, không in gì.

Worker, nhóm 1 (`worker-test-1.txt`): `npx playwright test src/observability.spec.ts src/vision-observability.spec.ts src/contract.spec.ts --reporter=line`
-> `1 skipped, 38 passed (9.8s)`, exit 0. Skip duy nhất: "runs generated source with the browser bundled in the worker image" (cần `/ms-playwright`, có trong container, không có trên host; hành vi này vẫn bị skip ở mốc).
Bốn test steps mode chạy Chromium thật trên host (không skip): pass mặc định không có `trace`/`video`, có `screenshot`, `step-history`, `runner-log`, `artifact-manifest`, không còn file `.webm` tạm; fail mặc định có `trace`, `video`, `screenshot`; policy bật rõ `trace_on_success`/`video_on_success` thì có cả hai; stdout không có `runner.step.completed` và `runner.evidence.*`, `runner-log.jsonl` có đủ ba sự kiện, `runner.step.failed` vẫn là warn trên stdout.

Worker, nhóm 2 (`worker-test-2.txt`): `execute-results.spec.ts execute-results.qa.spec.ts qa-screen-stream.spec.ts run-gate.spec.ts`
-> `1 failed, 7 skipped, 31 passed (33.5s)`. Lỗi duy nhất: `execute-results.spec.ts:79 names attachment kinds after the test, slugged and numbered when they repeat` = lỗi sẵn có trong mốc `test-baseline.md`. Các test skip trong `execute-results.spec.ts` chạy chế độ source cần `/ms-playwright`: test "one-test spec keeps legacy artifact kinds" khẳng định danh sách kind gồm trace/video khi pass với policy vắng trường. Khi chạy trong container (QA), danh sách đó sẽ khác (không còn `trace`, `video`) vì mặc định mới; test này **sẽ hỏng trong container** và cần được sửa kỳ vọng ở phase QA (ngoài danh sách file được phép tôi sửa? `execute-results.spec.ts` không thuộc "File liên quan" nên tôi không sửa). Xem mục "Việc cho phiên chính".

pytest (host, `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/tmp-p2 -p no:cacheprovider`):
- `test_execution_contract_fixtures.py test_agent_task_review_guards.py test_generation_preflight.py test_generation_contracts.py test_runner_transport.py test_telemetry.py` -> `57 passed, 21 skipped` (`pytest-1.txt`). Skip là test cần Postgres tạm 55437, không có trên host (không đụng docker theo yêu cầu).
- `test_playwright_worker_compose.py test_run_report_contract.py test_artifact_retention.py test_checklist_resolve.py test_checklist_execution.py test_checklist_runs_routes.py test_agent_task_draft_e2e.py test_agent_task_draft.py test_dashboard_route_contracts.py` -> `152 passed, 72 skipped` (`pytest-2.txt`).
- Ba test mới chạy thật: `test_default_artifact_policy_keeps_trace_and_video_only_for_a_failing_run`, `test_fixtures_that_state_their_policy_keep_it`, `test_the_verification_run_keeps_its_trace_when_it_passes` -> 3 passed.
- Không chạy cả bộ.

`uv run ruff check .` -> 1 lỗi duy nhất `E501 benchmark/vision/accuracy/run.py:292` = lỗi sẵn có trong mốc; file tôi sửa: `All checks passed!` (`ruff.txt`, `ruff-all.txt`).

`hgraph check` (không `--changed`) -> exit 0, "Không có vấn đề." (`hgraph.txt`).

## Việc chưa làm / lưu ý cho phiên chính
1. `execute-results.spec.ts` (test "one-test spec keeps the legacy artifact kinds", dòng ~197-203; chỉ chạy trong container có `/ms-playwright`): kỳ vọng hiện có `playwright-2..5` ứng với trace, video, screenshot và `.last-run.json`; với mặc định mới run pass chỉ còn screenshot + `.last-run.json` nên danh sách sẽ ngắn hơn (khả năng cao: `playwright-output, origin-policy, playwright-2, playwright-3, runner-log, artifact-manifest`). Ngoài phạm vi file tôi được sửa; cần cho phép sửa hoặc truyền `trace_on_success`/`video_on_success: true` trong test đó. Tương tự `execute-results.qa.spec.ts` / `contract.spec.ts:169` nếu khẳng định có trace/video. Chưa xác nhận bằng chạy thật vì host không có `/ms-playwright`.
2. `server.ts` `duration_ms` không có unit test riêng: `server.ts` mở cổng ngay khi import và `executeRequest` cần Chromium; sẽ kiểm trong QA bằng `docker logs auto-at-ui-playwright-worker-1` (dòng `runner.execution.completed` có `duration_ms`).
3. `runner.browser.started` (execute.ts, mức info, `logEvent`) vẫn còn song song với `runnerLog.record` cùng tên. Phase doc chỉ liệt kê ba sự kiện, nên tôi giữ. Muốn đạt mục tiêu 1 triệt để thì xoá nốt dòng đó (một dòng).
4. Nhắc: `benchmark/vision/codex/manifest.json` cần đóng dấu lại ở phase 7 (vision-http.ts, vision-observability.spec.ts).
5. `apps/dashboard/app/run-api.ts:6` chỉ là kiểu TypeScript có `*_on_success`; không phải giá trị cứng, không đổi.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import
- file mới đã đưa vào graph: không có
- hgraph check: exit 0, "✔ Không có vấn đề." (10 graph, 745 file source)

Tiến trình đã mở: không (không docker, không server nền). Không commit.
