---
graph: playwright-vision-worker
feature: Worker Playwright Vision
owner: be
entrypoints:
  - workers/playwright/src/vision-http.ts
  - workers/playwright/src/vision.ts
  - workers/playwright/src/vision-operations.ts
conventions: []
db: []
related_graphs:
  - vision-exploration
files:
  - path: apps/control-plane/infrastructure/vision_worker.py
    role: other
  - path: packages/contracts/src/auto_at/contracts/vision_worker.py
    role: other
  - path: tests/test_vision_worker_contracts.py
    role: test
  - path: workers/playwright/src/checklist-spec-corpus.spec.ts
    role: test
  - path: workers/playwright/src/contract.spec.ts
    role: test
  - path: workers/playwright/src/contract.ts
    role: job
  - path: workers/playwright/src/execute-results.qa.spec.ts
    role: test
  - path: workers/playwright/src/execute-results.spec.ts
    role: test
  - path: workers/playwright/src/execute.ts
    role: job
  - path: workers/playwright/src/fixtures/agent-loop-target.ts
    role: job
  - path: workers/playwright/src/fixtures/settle-animated-control.ts
    role: job
  - path: workers/playwright/src/fixtures/vision-integration-server.ts
    role: job
  - path: workers/playwright/src/fixtures/vision-tsx-runtime-flow-probe.ts
    role: job
  - path: workers/playwright/src/fixtures/vision-tsx-runtime-probe.ts
    role: job
  - path: workers/playwright/src/observability.ts
    role: job
  - path: workers/playwright/src/qa-debt-li-text.spec.ts
    role: test
  - path: workers/playwright/src/qa-page-text.spec.ts
    role: test
  - path: workers/playwright/src/qa-screen-stream.spec.ts
    role: test
  - path: workers/playwright/src/qa-text-blocks.spec.ts
    role: test
  - path: workers/playwright/src/run-gate.spec.ts
    role: test
  - path: workers/playwright/src/run-gate.ts
    role: job
  - path: workers/playwright/src/run-ledger.spec.ts
    role: test
  - path: workers/playwright/src/run-ledger.ts
    role: job
  - path: workers/playwright/src/server.ts
    role: job
  - path: workers/playwright/src/vision-agent-evidence.spec.ts
    role: test
  - path: workers/playwright/src/vision-agent-mode.qa.spec.ts
    role: test
  - path: workers/playwright/src/vision-agent-mode.spec.ts
    role: test
  - path: workers/playwright/src/vision-button-semantics.ts
    role: job
  - path: workers/playwright/src/vision-checkpoints.ts
    role: job
  - path: workers/playwright/src/vision-click-evidence.ts
    role: job
  - path: workers/playwright/src/vision-contract.generated.ts
    role: job
  - path: workers/playwright/src/vision-contract.ts
    role: job
  - path: workers/playwright/src/vision-display.ts
    role: job
  - path: workers/playwright/src/vision-dom.spec.ts
    role: test
  - path: workers/playwright/src/vision-dom.ts
    role: job
  - path: workers/playwright/src/vision-history.ts
    role: job
  - path: workers/playwright/src/vision-http.ts
    role: job
  - path: workers/playwright/src/vision-locators.ts
    role: job
  - path: workers/playwright/src/vision-observability.spec.ts
    role: test
  - path: workers/playwright/src/vision-observability.ts
    role: job
  - path: workers/playwright/src/vision-operations.spec.ts
    role: test
  - path: workers/playwright/src/vision-operations.ts
    role: job
  - path: workers/playwright/src/vision-outcome-capture.spec.ts
    role: test
  - path: workers/playwright/src/vision-revalidation.ts
    role: job
  - path: workers/playwright/src/vision-screen.ts
    role: job
  - path: workers/playwright/src/vision-settle-animation.qa.spec.ts
    role: test
  - path: workers/playwright/src/vision-settle-animation.spec.ts
    role: test
  - path: workers/playwright/src/vision-settle-suppression.spec.ts
    role: test
  - path: workers/playwright/src/vision-settle-switcher.spec.ts
    role: test
  - path: workers/playwright/src/vision-target-preflight.spec.ts
    role: test
  - path: workers/playwright/src/vision-tsx-runtime.qa.spec.ts
    role: test
  - path: workers/playwright/src/vision-tsx-runtime.spec.ts
    role: test
  - path: workers/playwright/src/vision.spec.ts
    role: test
  - path: workers/playwright/src/vision.ts
    role: job
updated: 2026-12-22
generated_by: hgraph 1.0.0
---




# Worker Playwright Vision

## Chức năng này làm gì

Đây là trình duyệt Chromium headless mà control-plane (actor duy nhất, xác thực bằng secret) điều khiển qua HTTP nội bộ `/visual-explorations/*` trong lúc khám phá Vision. Worker mở phiên trên URL đích, quan sát DOM, chụp ảnh before/after, chạy đúng một thao tác (click, gõ, cuộn...) rồi trả kết quả có checksum. Worker không giữ DB: phiên nằm trong RAM (`Map` ở `vision-operations.ts:47`), ảnh tạm nằm dưới `ARTIFACT_ROOT/vision-v4` đến khi control-plane xác nhận đã lưu (`vision-operations.ts:312-317,916-929`). Control-plane quyết định bước nào chạy tiếp. Đường dẫn bên dưới tính từ `workers/playwright/src/`.

## Vì sao các file này ảnh hưởng lẫn nhau

1. `server.ts:36-40` chuyển mọi URL bắt đầu bằng `/visual-explorations` cho `visualHttpHandler` (`vision-http.ts:9`). `server.ts` cũng phục vụ `/execute`, `/preflight`, `/cancel` của runner kiểm thử (`:42-45`), nên sửa `server.ts` chạm cả hai chức năng.
2. `vision-http.ts` kiểm secret (`:45-50`), giới hạn body 64 KB (`:8,53-55`), tách identity từ header `x-auto-at-vision-*` rồi định tuyến (`:64-125`). Mã lỗi 422 `{detail: code}` khớp với `HttpVisualWorker._request` phía Python (`apps/control-plane/infrastructure/vision_worker.py:71-116`). Đổi tên route hoặc mã lỗi thì control-plane vỡ. Phiên không phải v4 rơi xuống `vision.ts` (legacy, `:68-76`), nhưng bị chặn bằng `legacy_fallback_forbidden` nếu id đã là phiên v4.
3. Mọi payload đi qua `validateVision` (`vision-contract.ts:86`) với schema trong `vision-contract.generated.ts`, sinh từ model Python. Hai bên phải cùng sửa, vì file `.generated.ts` chỉ được sinh, không sửa tay.
4. `VisualOperationWorker.open` (`vision-operations.ts:113`) mở trình duyệt và trả `capabilities` (`:185`) cùng `operation_budget = 1 + max_states*(2*max_hops+3)` (`:189`). Control-plane yêu cầu đúng các giá trị này (`vision_worker.py:118-134`). Thêm capability phía Python mà worker chưa khai báo thì `open` thất bại.
5. Mỗi lệnh sau đó đi qua `identity()` (`:57-66`, so tenant, project, session và `fencing_token`) rồi `serialized()` (`:72`, từ chối `session_busy`). `prepare` (`:441`) chụp ảnh before, `execute` (`:584`) khoá click bằng `prepared_handle` và checksum, `acknowledge` (`:916`) xoá thư mục ảnh tạm. Dưới đó là các helper: `vision-dom.ts` (quan sát DOM), `vision-locators.ts` (định vị), `vision-checkpoints.ts` và `vision-history.ts` (khôi phục trạng thái), `vision-revalidation.ts` (kiểm target còn đúng), `vision-click-evidence.ts`, `vision-screen.ts`, `vision-button-semantics.ts`. Đổi chữ ký ở helper thì `vision-operations.ts` vỡ trước, rồi mới tới HTTP.

## Chạm vào đây thì phải kiểm tra thêm

- **Contract sinh tự động**: sửa model Python (`packages/contracts/src/auto_at/contracts/vision.py`, `vision_worker.py`, chưa thuộc graph) rồi chạy `uv run python packages/contracts/export_vision_worker.py` (có `--check` cho CI). `tests/test_vision_worker_contracts.py:15` so file `vision-contract.generated.ts` với bản render mới. Fixture dùng chung ở `packages/contracts/fixtures/vision-worker-v4/` và `vision-locator-v1/` (xem `vision.spec.ts:30-48`). Đừng sửa tay `vision-contract.generated.ts`.
- **Chữ trang (`collectPageText` trong `vision-dom.ts`)**: trần 48 mục (từ 2026-12-07, trước là 24; quét tối đa 96) / 160 ký tự / 4096 byte và bộ lọc nhạy cảm phải khớp `PAGE_TEXT_*` trong `codex_bridge.py` và `samples.json`; kind `item` (`li`, `role=listitem`, ưu tiên thấp nhất, bỏ `li` trong nav/header/footer/menu) là kind thêm vào `CodexPageTextItem`, đổi kind thì sinh lại `vision-contract.generated.ts` và cập nhật `VerifiedTextItem.kind`. Thứ tự nhóm: alert, status, heading, `p`, `li`, rồi nhóm cuối "khối chữ khác" (kind `paragraph`: mỗi text node hiển thị, không nằm trong control/`script`/`style`/`svg`/`iframe`/`aria-hidden`, lấy tổ tiên không-inline gần nhất và đọc đúng dòng inline của nó; con block là mục riêng; không bỏ nav/header/footer; ngân sách riêng 400 text node, vượt thì `page_text_truncated`). Tests: `qa-text-blocks.spec.ts`, `fixtures/qa-text-blocks-positive.json`, `tests/test_qa_text_blocks_contract.py`.
- **Phía Python gọi vào**: `apps/control-plane/infrastructure/vision_worker.py`, `application/vision_operations.py`, `application/vision_trace_events.py` (graph `vision-exploration`; `vision_worker.py` chưa thuộc graph nào). Đổi bất kỳ header, route hay mã lỗi nào ở đây thì sửa cả hai bên.
- **Cờ config và compose**: biến `VISION_WORKER_SECRET` (`vision-http.ts` nhận qua `server.ts:7`; Python: `config.py:97`), `ARTIFACT_ROOT`, `PORT`; service `playwright-worker` ở `docker-compose.yml:78-90`; `workers/playwright/Dockerfile` ghim Playwright 1.50.1 (`package.json`). Không có job nền hay migration DB.
- **Không đổi hành vi giữa lease**: phiên mất RAM thì control-plane chỉ đối soát chứ không click lại (`vision_trace_events.py:178-205`), nên đừng thêm trạng thái chỉ sống trong RAM mà control-plane cần đọc sau khi worker restart.
- **Chẩn đoán `state_mismatch`**: `logStateMismatch` (`vision-checkpoints.ts`) phát `vision.state.mismatch` với `failure_stage` ∈ `prepare_start`, `observe_start`, `dom_collection`, `state_age_ms` và đếm/tag HTML của control đổi (`interaction_content_added/removed`, `interaction_geometry_only`, `interaction_changed_tags`); `RuntimeState.privateInteractions` chỉ chứa digest, không lộ ra transport/log. Từ r14 (ADR 042) `equivalentState` là so sánh có dung sai hình học (tâm <= 3 px, IoU >= 0.8; hộp layout cho animation vô hạn scale/rotate/opacity) dùng chung cho settle và mọi cổng trước dispatch (vision-dom, vision-history, vision-operations); fingerprint lưu trữ không đổi. Di chuyển/đổi label/xuất hiện/biến mất vẫn bị từ chối. Chạm `equivalentState` hay `privateInteractions` thì chạy `vision-settle-animation.spec.ts`. Hash lưu trữ chỉ so với state worker đang giữ (`session.state`) cộng `equivalentState`, không so inspect mới với hash trên wire; dispatch click dùng `force` chỉ khi `isPresentationOnlyAnimated` (checkpoints) đúng, chạm thì chạy thêm `vision-settle-animation.qa.spec.ts`.
- **Đồng hồ trang đóng băng (ADR 048, capability `agent-frozen-clock-v1`)**: chỉ phiên `agent_mode` có yêu cầu capability mới cài `context.clock` (trước trang đầu), dừng giữa các thao tác, chạy lại ngay trước dispatch trong `execute` và dừng lại sau settle + ở `finally` (`setClock`, cờ `Session.frozenClock/clockRunning`). Chạm `execute`/`open` thì giữ nguyên: mọi cổng kiểm tra chạy khi đồng hồ dừng; mọi đường thoát để đồng hồ dừng; `wait` phải chạy đồng hồ; phiên không yêu cầu không được cài đồng hồ giả. Chạy `vision-agent-mode.spec.ts` (ca carousel).
- **Log stdout và bằng chứng (ADR-051)**: `runner.step.completed`, `runner.evidence.collection_started/completed` không còn ra stdout (vẫn nằm trong `runner-log.jsonl`); `runner.execution.completed` có `duration_ms`; `vision.request_rejected` của `live_screen_stream` với `session_busy` / `session_unavailable` ghi mức info (`isExpectedStreamRefusal` trong `vision-http.ts`). `execute.ts` mặc định không giữ trace và video khi run pass (`playwrightEvidenceModes`, theo `ArtifactPolicy` mới) nên test khẳng định danh sách artifact của run pass phải truyền `trace_on_success` / `video_on_success` rõ ràng.
- **Chạy kiểm tra**: `pnpm --filter @auto-at/playwright-worker typecheck`, `lint`, `test` (`vision-operations.spec.ts`, `vision-dom.spec.ts`, `vision-outcome-capture.spec.ts`, `vision-target-preflight.spec.ts`, `vision-observability.spec.ts`, `vision.spec.ts`; fixture server `fixtures/vision-integration-server.ts`). Phía Python: `tests/test_vision_worker_contracts.py`, `test_vision_operation_transport.py`, `test_vision_locator_pipeline.py`, `test_vision_dom_transport.py`, `test_vision_target_preflight.py`.

<!-- hgraph:begin auto -->

## Quan hệ file — hgraph tự sinh, ĐỪNG sửa tay

Cập nhật: 2026-12-22 · `hgraph sync playwright-vision-worker --apply` để tạo lại.

| File | Vai trò | Import (trong graph) | Bị import bởi (trong graph) |
|---|---|---|---|
| `apps/control-plane/infrastructure/vision_worker.py` | other | — | — |
| `packages/contracts/src/auto_at/contracts/vision_worker.py` | other | — | — |
| `tests/test_vision_worker_contracts.py` | test | — | — |
| `workers/playwright/src/checklist-spec-corpus.spec.ts` | test | `workers/playwright/src/contract.ts` | — |
| `workers/playwright/src/contract.spec.ts` | test | `workers/playwright/src/contract.ts`<br>`workers/playwright/src/execute.ts` | — |
| `workers/playwright/src/contract.ts` | job | — | `workers/playwright/src/checklist-spec-corpus.spec.ts`<br>`workers/playwright/src/contract.spec.ts`<br>`workers/playwright/src/execute.ts`<br>`workers/playwright/src/server.ts` |
| `workers/playwright/src/execute-results.qa.spec.ts` | test | `workers/playwright/src/execute.ts` | — |
| `workers/playwright/src/execute-results.spec.ts` | test | `workers/playwright/src/execute.ts` | — |
| `workers/playwright/src/execute.ts` | job | `workers/playwright/src/contract.ts`<br>`workers/playwright/src/observability.ts`<br>`workers/playwright/src/run-gate.ts` | `workers/playwright/src/contract.spec.ts`<br>`workers/playwright/src/execute-results.qa.spec.ts`<br>`workers/playwright/src/execute-results.spec.ts`<br>`workers/playwright/src/fixtures/vision-integration-server.ts`<br>`workers/playwright/src/run-gate.spec.ts`<br>`workers/playwright/src/server.ts` |
| `workers/playwright/src/fixtures/agent-loop-target.ts` | job | — | `workers/playwright/src/vision-agent-mode.spec.ts` |
| `workers/playwright/src/fixtures/settle-animated-control.ts` | job | — | `workers/playwright/src/fixtures/vision-tsx-runtime-flow-probe.ts`<br>`workers/playwright/src/fixtures/vision-tsx-runtime-probe.ts`<br>`workers/playwright/src/vision-settle-animation.qa.spec.ts`<br>`workers/playwright/src/vision-settle-animation.spec.ts` |
| `workers/playwright/src/fixtures/vision-integration-server.ts` | job | `workers/playwright/src/execute.ts`<br>`workers/playwright/src/vision-http.ts`<br>`workers/playwright/src/vision-operations.ts` | — |
| `workers/playwright/src/fixtures/vision-tsx-runtime-flow-probe.ts` | job | `workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-http.ts`<br>`workers/playwright/src/fixtures/settle-animated-control.ts` | — |
| `workers/playwright/src/fixtures/vision-tsx-runtime-probe.ts` | job | `workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-checkpoints.ts`<br>`workers/playwright/src/fixtures/settle-animated-control.ts` | — |
| `workers/playwright/src/observability.ts` | job | — | `workers/playwright/src/execute.ts`<br>`workers/playwright/src/server.ts`<br>`workers/playwright/src/vision-http.ts`<br>`workers/playwright/src/vision-observability.ts` |
| `workers/playwright/src/qa-debt-li-text.spec.ts` | test | `workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-contract.ts` | — |
| `workers/playwright/src/qa-page-text.spec.ts` | test | `workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-contract.ts` | — |
| `workers/playwright/src/qa-screen-stream.spec.ts` | test | `workers/playwright/src/vision-http.ts`<br>`workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-contract.ts` | — |
| `workers/playwright/src/qa-text-blocks.spec.ts` | test | `workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-contract.ts` | — |
| `workers/playwright/src/run-gate.spec.ts` | test | `workers/playwright/src/execute.ts`<br>`workers/playwright/src/run-gate.ts` | — |
| `workers/playwright/src/run-gate.ts` | job | — | `workers/playwright/src/execute.ts`<br>`workers/playwright/src/run-gate.spec.ts` |
| `workers/playwright/src/run-ledger.spec.ts` | test | `workers/playwright/src/run-ledger.ts` | — |
| `workers/playwright/src/run-ledger.ts` | job | — | `workers/playwright/src/run-ledger.spec.ts`<br>`workers/playwright/src/server.ts` |
| `workers/playwright/src/server.ts` | job | `workers/playwright/src/contract.ts`<br>`workers/playwright/src/execute.ts`<br>`workers/playwright/src/observability.ts`<br>`workers/playwright/src/run-ledger.ts`<br>`workers/playwright/src/vision-display.ts`<br>`workers/playwright/src/vision-http.ts` | — |
| `workers/playwright/src/vision-agent-evidence.spec.ts` | test | `workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-contract.ts` | — |
| `workers/playwright/src/vision-agent-mode.qa.spec.ts` | test | `workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-contract.ts` | — |
| `workers/playwright/src/vision-agent-mode.spec.ts` | test | `workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-contract.ts`<br>`workers/playwright/src/fixtures/agent-loop-target.ts` | — |
| `workers/playwright/src/vision-button-semantics.ts` | job | — | `workers/playwright/src/vision-checkpoints.ts`<br>`workers/playwright/src/vision-dom.ts`<br>`workers/playwright/src/vision-operations.ts` |
| `workers/playwright/src/vision-checkpoints.ts` | job | `workers/playwright/src/vision-button-semantics.ts`<br>`workers/playwright/src/vision-contract.ts`<br>`workers/playwright/src/vision-observability.ts` | `workers/playwright/src/fixtures/vision-tsx-runtime-probe.ts`<br>`workers/playwright/src/vision-dom.spec.ts`<br>`workers/playwright/src/vision-dom.ts`<br>`workers/playwright/src/vision-history.ts`<br>`workers/playwright/src/vision-observability.spec.ts`<br>`workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-settle-animation.qa.spec.ts`<br>`workers/playwright/src/vision-settle-animation.spec.ts`<br>`workers/playwright/src/vision-settle-suppression.spec.ts`<br>`workers/playwright/src/vision-settle-switcher.spec.ts`<br>`workers/playwright/src/vision-target-preflight.spec.ts` |
| `workers/playwright/src/vision-click-evidence.ts` | job | — | `workers/playwright/src/vision-operations.ts` |
| `workers/playwright/src/vision-contract.generated.ts` | job | — | `workers/playwright/src/vision-contract.ts` |
| `workers/playwright/src/vision-contract.ts` | job | `workers/playwright/src/vision-contract.generated.ts` | `workers/playwright/src/qa-debt-li-text.spec.ts`<br>`workers/playwright/src/qa-page-text.spec.ts`<br>`workers/playwright/src/qa-screen-stream.spec.ts`<br>`workers/playwright/src/qa-text-blocks.spec.ts`<br>`workers/playwright/src/vision-agent-evidence.spec.ts`<br>`workers/playwright/src/vision-agent-mode.qa.spec.ts`<br>`workers/playwright/src/vision-agent-mode.spec.ts`<br>`workers/playwright/src/vision-checkpoints.ts`<br>`workers/playwright/src/vision-display.ts`<br>`workers/playwright/src/vision-dom.spec.ts`<br>`workers/playwright/src/vision-dom.ts`<br>`workers/playwright/src/vision-history.ts`<br>`workers/playwright/src/vision-http.ts`<br>`workers/playwright/src/vision-locators.ts`<br>`workers/playwright/src/vision-observability.ts`<br>`workers/playwright/src/vision-operations.spec.ts`<br>`workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-revalidation.ts`<br>`workers/playwright/src/vision-screen.ts`<br>`workers/playwright/src/vision.spec.ts` |
| `workers/playwright/src/vision-display.ts` | job | `workers/playwright/src/vision-contract.ts` | `workers/playwright/src/server.ts`<br>`workers/playwright/src/vision-http.ts`<br>`workers/playwright/src/vision-operations.ts` |
| `workers/playwright/src/vision-dom.spec.ts` | test | `workers/playwright/src/vision-dom.ts`<br>`workers/playwright/src/vision-checkpoints.ts`<br>`workers/playwright/src/vision-contract.ts`<br>`workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-revalidation.ts` | — |
| `workers/playwright/src/vision-dom.ts` | job | `workers/playwright/src/vision-button-semantics.ts`<br>`workers/playwright/src/vision-contract.ts`<br>`workers/playwright/src/vision-checkpoints.ts`<br>`workers/playwright/src/vision-locators.ts`<br>`workers/playwright/src/vision-observability.ts`<br>`workers/playwright/src/vision-revalidation.ts` | `workers/playwright/src/vision-dom.spec.ts`<br>`workers/playwright/src/vision-observability.spec.ts`<br>`workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-revalidation.ts` |
| `workers/playwright/src/vision-history.ts` | job | `workers/playwright/src/vision-contract.ts`<br>`workers/playwright/src/vision-checkpoints.ts` | `workers/playwright/src/vision-operations.ts` |
| `workers/playwright/src/vision-http.ts` | job | `workers/playwright/src/vision.ts`<br>`workers/playwright/src/vision-contract.ts`<br>`workers/playwright/src/vision-display.ts`<br>`workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/observability.ts`<br>`workers/playwright/src/vision-observability.ts` | `workers/playwright/src/fixtures/vision-integration-server.ts`<br>`workers/playwright/src/fixtures/vision-tsx-runtime-flow-probe.ts`<br>`workers/playwright/src/qa-screen-stream.spec.ts`<br>`workers/playwright/src/server.ts`<br>`workers/playwright/src/vision-observability.spec.ts`<br>`workers/playwright/src/vision-operations.spec.ts` |
| `workers/playwright/src/vision-locators.ts` | job | `workers/playwright/src/vision-contract.ts` | `workers/playwright/src/vision-dom.ts`<br>`workers/playwright/src/vision-operations.ts` |
| `workers/playwright/src/vision-observability.spec.ts` | test | `workers/playwright/src/vision-http.ts`<br>`workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-screen.ts`<br>`workers/playwright/src/vision-observability.ts`<br>`workers/playwright/src/vision-checkpoints.ts`<br>`workers/playwright/src/vision-dom.ts` | — |
| `workers/playwright/src/vision-observability.ts` | job | `workers/playwright/src/observability.ts`<br>`workers/playwright/src/vision-contract.ts` | `workers/playwright/src/vision-checkpoints.ts`<br>`workers/playwright/src/vision-dom.ts`<br>`workers/playwright/src/vision-http.ts`<br>`workers/playwright/src/vision-observability.spec.ts`<br>`workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-screen.ts`<br>`workers/playwright/src/vision-settle-animation.qa.spec.ts`<br>`workers/playwright/src/vision-settle-animation.spec.ts` |
| `workers/playwright/src/vision-operations.spec.ts` | test | `workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-http.ts`<br>`workers/playwright/src/vision-contract.ts` | — |
| `workers/playwright/src/vision-operations.ts` | job | `workers/playwright/src/vision-button-semantics.ts`<br>`workers/playwright/src/vision-contract.ts`<br>`workers/playwright/src/vision-locators.ts`<br>`workers/playwright/src/vision-dom.ts`<br>`workers/playwright/src/vision-revalidation.ts`<br>`workers/playwright/src/vision-screen.ts`<br>`workers/playwright/src/vision-display.ts`<br>`workers/playwright/src/vision-click-evidence.ts`<br>`workers/playwright/src/vision-observability.ts`<br>`workers/playwright/src/vision-checkpoints.ts`<br>`workers/playwright/src/vision-history.ts` | `workers/playwright/src/fixtures/vision-integration-server.ts`<br>`workers/playwright/src/fixtures/vision-tsx-runtime-flow-probe.ts`<br>`workers/playwright/src/fixtures/vision-tsx-runtime-probe.ts`<br>`workers/playwright/src/qa-debt-li-text.spec.ts`<br>`workers/playwright/src/qa-page-text.spec.ts`<br>`workers/playwright/src/qa-screen-stream.spec.ts`<br>`workers/playwright/src/qa-text-blocks.spec.ts`<br>`workers/playwright/src/vision-agent-evidence.spec.ts`<br>`workers/playwright/src/vision-agent-mode.qa.spec.ts`<br>`workers/playwright/src/vision-agent-mode.spec.ts`<br>`workers/playwright/src/vision-dom.spec.ts`<br>`workers/playwright/src/vision-http.ts`<br>`workers/playwright/src/vision-observability.spec.ts`<br>`workers/playwright/src/vision-operations.spec.ts`<br>`workers/playwright/src/vision-outcome-capture.spec.ts`<br>`workers/playwright/src/vision-settle-animation.qa.spec.ts`<br>`workers/playwright/src/vision-target-preflight.spec.ts`<br>`workers/playwright/src/vision.ts` |
| `workers/playwright/src/vision-outcome-capture.spec.ts` | test | `workers/playwright/src/vision-operations.ts` | — |
| `workers/playwright/src/vision-revalidation.ts` | job | `workers/playwright/src/vision-contract.ts`<br>`workers/playwright/src/vision-dom.ts` | `workers/playwright/src/vision-dom.spec.ts`<br>`workers/playwright/src/vision-dom.ts`<br>`workers/playwright/src/vision-operations.ts` |
| `workers/playwright/src/vision-screen.ts` | job | `workers/playwright/src/vision-contract.ts`<br>`workers/playwright/src/vision-observability.ts` | `workers/playwright/src/vision-observability.spec.ts`<br>`workers/playwright/src/vision-operations.ts` |
| `workers/playwright/src/vision-settle-animation.qa.spec.ts` | test | `workers/playwright/src/vision-checkpoints.ts`<br>`workers/playwright/src/vision-observability.ts`<br>`workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/fixtures/settle-animated-control.ts` | — |
| `workers/playwright/src/vision-settle-animation.spec.ts` | test | `workers/playwright/src/vision-checkpoints.ts`<br>`workers/playwright/src/vision-observability.ts`<br>`workers/playwright/src/fixtures/settle-animated-control.ts` | — |
| `workers/playwright/src/vision-settle-suppression.spec.ts` | test | `workers/playwright/src/vision-checkpoints.ts` | — |
| `workers/playwright/src/vision-settle-switcher.spec.ts` | test | `workers/playwright/src/vision-checkpoints.ts` | — |
| `workers/playwright/src/vision-target-preflight.spec.ts` | test | `workers/playwright/src/vision-operations.ts`<br>`workers/playwright/src/vision-checkpoints.ts` | — |
| `workers/playwright/src/vision-tsx-runtime.qa.spec.ts` | test | — | — |
| `workers/playwright/src/vision-tsx-runtime.spec.ts` | test | — | — |
| `workers/playwright/src/vision.spec.ts` | test | `workers/playwright/src/vision.ts`<br>`workers/playwright/src/vision-contract.ts` | — |
| `workers/playwright/src/vision.ts` | job | `workers/playwright/src/vision-operations.ts` | `workers/playwright/src/vision-http.ts`<br>`workers/playwright/src/vision.spec.ts` |

### Ranh giới (blast radius ra ngoài graph)

- **File ngoài graph đang gọi vào** (23): `apps/control-plane/api/v1/routes/runs.py`, `apps/control-plane/infrastructure/runners.py`, `apps/control-plane/infrastructure/workflows/job_worker.py`, `apps/control-plane/infrastructure/workflows/run_dispatch.py`, `apps/control-plane/main.py`, `tests/test_clickhouse_log_reader.py`, `tests/test_qa_p15c_fixes.py`, `tests/test_runner_transport.py`, `tests/test_telemetry.py`, `workers/playwright/src/checklist-phase10-qa.spec.ts`, `workers/playwright/src/fixtures/exploration-strategy-benchmark.ts`, `workers/playwright/src/fixtures/vision-capture-probe.ts`, `workers/playwright/src/fixtures/vision-revalidation-probe.ts`, `workers/playwright/src/fixtures/visual-buttons-audit.ts`, `workers/playwright/src/observability.spec.ts`, `workers/playwright/src/vision-click-evidence.spec.ts`, `workers/playwright/src/vision-display.spec.ts`, `workers/playwright/src/vision-history.spec.ts`, `workers/playwright/src/vision-locators.spec.ts`, `workers/playwright/src/vision-readiness.spec.ts`, `workers/playwright/src/vision-sample-guard.spec.ts`, `workers/playwright/src/vision-settle-observability.spec.ts`, `workers/playwright/src/vision-visual-buttons.spec.ts`
- **File ngoài graph bị graph này gọi** (3): `apps/control-plane/infrastructure/observability/logging.py`, `apps/control-plane/infrastructure/observability/telemetry.py`, `workers/playwright/src/fixtures/vision-target.ts`

```mermaid
graph LR
  n0["checklist-spec-corpus.spec.ts<br/><small>workers/playwright/src</small>"]
  n1["contract.ts<br/><small>workers/playwright/src</small>"]
  n2["contract.spec.ts<br/><small>workers/playwright/src</small>"]
  n3["execute.ts<br/><small>workers/playwright/src</small>"]
  n4["execute-results.qa.spec.ts<br/><small>workers/playwright/src</small>"]
  n5["execute-results.spec.ts<br/><small>workers/playwright/src</small>"]
  n6["observability.ts<br/><small>workers/playwright/src</small>"]
  n7["run-gate.ts<br/><small>workers/playwright/src</small>"]
  n8["vision-integration-server.ts<br/><small>workers/playwright/src/fixtures</small>"]
  n9["vision-http.ts<br/><small>workers/playwright/src</small>"]
  n10["vision-operations.ts<br/><small>workers/playwright/src</small>"]
  n11["vision-tsx-runtime-flow-probe.ts<br/><small>workers/playwright/src/fixtures</small>"]
  n12["settle-animated-control.ts<br/><small>workers/playwright/src/fixtures</small>"]
  n13["vision-tsx-runtime-probe.ts<br/><small>workers/playwright/src/fixtures</small>"]
  n14["vision-checkpoints.ts<br/><small>workers/playwright/src</small>"]
  n15["qa-debt-li-text.spec.ts<br/><small>workers/playwright/src</small>"]
  n16["vision-contract.ts<br/><small>workers/playwright/src</small>"]
  n17["qa-page-text.spec.ts<br/><small>workers/playwright/src</small>"]
  n18["qa-screen-stream.spec.ts<br/><small>workers/playwright/src</small>"]
  n19["qa-text-blocks.spec.ts<br/><small>workers/playwright/src</small>"]
  n20["run-gate.spec.ts<br/><small>workers/playwright/src</small>"]
  n21["run-ledger.spec.ts<br/><small>workers/playwright/src</small>"]
  n22["run-ledger.ts<br/><small>workers/playwright/src</small>"]
  n23["server.ts<br/><small>workers/playwright/src</small>"]
  n24["vision-display.ts<br/><small>workers/playwright/src</small>"]
  n25["vision-agent-evidence.spec.ts<br/><small>workers/playwright/src</small>"]
  n26["vision-agent-mode.qa.spec.ts<br/><small>workers/playwright/src</small>"]
  n27["vision-agent-mode.spec.ts<br/><small>workers/playwright/src</small>"]
  n28["agent-loop-target.ts<br/><small>workers/playwright/src/fixtures</small>"]
  n29["vision-button-semantics.ts<br/><small>workers/playwright/src</small>"]
  n30["vision-observability.ts<br/><small>workers/playwright/src</small>"]
  n31["vision-contract.generated.ts<br/><small>workers/playwright/src</small>"]
  n32["vision-dom.spec.ts<br/><small>workers/playwright/src</small>"]
  n33["vision-dom.ts<br/><small>workers/playwright/src</small>"]
  n34["vision-revalidation.ts<br/><small>workers/playwright/src</small>"]
  n35["vision-locators.ts<br/><small>workers/playwright/src</small>"]
  n36["vision-history.ts<br/><small>workers/playwright/src</small>"]
  n37["vision.ts<br/><small>workers/playwright/src</small>"]
  n38["vision-observability.spec.ts<br/><small>workers/playwright/src</small>"]
  n39["vision-screen.ts<br/><small>workers/playwright/src</small>"]
  n40["vision-operations.spec.ts<br/><small>workers/playwright/src</small>"]
  n41["vision-click-evidence.ts<br/><small>workers/playwright/src</small>"]
  n42["vision-outcome-capture.spec.ts<br/><small>workers/playwright/src</small>"]
  n43["vision-settle-animation.qa.spec.ts<br/><small>workers/playwright/src</small>"]
  n44["vision-settle-animation.spec.ts<br/><small>workers/playwright/src</small>"]
  n45["vision-settle-suppression.spec.ts<br/><small>workers/playwright/src</small>"]
  n46["vision-settle-switcher.spec.ts<br/><small>workers/playwright/src</small>"]
  n47["vision-target-preflight.spec.ts<br/><small>workers/playwright/src</small>"]
  n48["vision.spec.ts<br/><small>workers/playwright/src</small>"]
  n49["vision_worker.py<br/><small>apps/control-plane/infrastructure</small>"]
  n50["vision_worker.py<br/><small>packages/contracts/src/auto_at/contracts</small>"]
  n51["test_vision_worker_contracts.py<br/><small>tests</small>"]
  n52["vision-tsx-runtime.qa.spec.ts<br/><small>workers/playwright/src</small>"]
  n53["vision-tsx-runtime.spec.ts<br/><small>workers/playwright/src</small>"]
  n0 --> n1
  n2 --> n1
  n2 --> n3
  n4 --> n3
  n5 --> n3
  n3 --> n1
  n3 --> n6
  n3 --> n7
  n8 --> n3
  n8 --> n9
  n8 --> n10
  n11 --> n10
  n11 --> n9
  n11 --> n12
  n13 --> n10
  n13 --> n14
  n13 --> n12
  n15 --> n10
  n15 --> n16
  n17 --> n10
  n17 --> n16
  n18 --> n9
  n18 --> n10
  n18 --> n16
  n19 --> n10
  n19 --> n16
  n20 --> n3
  n20 --> n7
  n21 --> n22
  n23 --> n1
  n23 --> n3
  n23 --> n6
  n23 --> n22
  n23 --> n24
  n23 --> n9
  n25 --> n10
  n25 --> n16
  n26 --> n10
  n26 --> n16
  n27 --> n10
  n27 --> n16
  n27 --> n28
  n14 --> n29
  n14 --> n16
  n14 --> n30
  n16 --> n31
  n24 --> n16
  n32 --> n33
  n32 --> n14
  n32 --> n16
  n32 --> n10
  n32 --> n34
  n33 --> n29
  n33 --> n16
  n33 --> n14
  n33 --> n35
  n33 --> n30
  n33 --> n34
  n36 --> n16
  n36 --> n14
  n9 --> n37
  n9 --> n16
  n9 --> n24
  n9 --> n10
  n9 --> n6
  n9 --> n30
  n35 --> n16
  n38 --> n9
  n38 --> n10
  n38 --> n39
  n38 --> n30
  n38 --> n14
  n38 --> n33
  n30 --> n6
  n30 --> n16
  n40 --> n10
  n40 --> n9
  n40 --> n16
  n10 --> n29
  n10 --> n16
  n10 --> n35
  n10 --> n33
  n10 --> n34
  n10 --> n39
  n10 --> n24
  n10 --> n41
  n10 --> n30
  n10 --> n14
  n10 --> n36
  n42 --> n10
  n34 --> n16
  n34 --> n33
  n39 --> n16
  n39 --> n30
  n43 --> n14
  n43 --> n30
  n43 --> n10
  n43 --> n12
  n44 --> n14
  n44 --> n30
  n44 --> n12
  n45 --> n14
  n46 --> n14
  n47 --> n10
  n47 --> n14
  n48 --> n37
  n48 --> n16
  n37 --> n10
```

<!-- hgraph:end auto -->
