STATUS: DONE

# Gate 3 - Gói 1 (worker Playwright) F-W1

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (qua hgraph brief)
- graphs: playwright-vision-worker
- blast radius: execute.ts có 5 file bị phụ thuộc (contract.spec, execute-results.spec/.qa.spec, fixtures/vision-integration-server, observability.spec), phụ thuộc 2 file (contract.ts, observability.ts)

## File tạo / sửa
- `workers/playwright/src/run-gate.ts` (MỚI): cổng FIFO `createGate(limit)`, `acquire(maxWaitMs, signal)`, `WorkerBusyError`, `GateCancelledError`, `maxConcurrentRuns()` đọc `WORKER_MAX_CONCURRENT_RUNS` (mặc định 2, giá trị sai -> 2). Không thêm dependency.
- `workers/playwright/src/execute.ts`: `executionGate` bao `preflightPlaywrightTestSource` và `executePlaywrightTestSource` (giữ slot tới sau `rm workspace`); trần 65 s (`RUN_TIMEOUT_MS`) chỉ bắt đầu sau khi có slot; `infraResult` + `infraKindOf` thay catch-all cho timeout/spawn; policy thật vẫn qua `policyResult`.
- `workers/playwright/src/server.ts`: `/preflight` gặp `WorkerBusyError` -> 503 `{detail:"Worker busy."}` + `retry-after`.
- `workers/playwright/src/run-gate.spec.ts` (MỚI, 11 test).
- `docker-compose.yml:99-100` `playwright-worker`: `pids_limit 256 -> 512`, `mem_limit 1g -> 1536m` (xem quyết định 4).
- `workers/playwright/README.md`: mục "Concurrency" (env, số liệu, hành vi).
- `docs/graphs/playwright-vision-worker.md`: hgraph sinh.
- `vision-operations.ts` KHÔNG sửa (phiên vision không vào hàng đợi).
- Contract `ExecutionResultV1` giữ nguyên: chỉ thêm khoá tuỳ ý trong `runner_metadata` (`infra_error`, `infra_reason`), `policy_blocked: false`.

## Quyết định bước 2 (hàng đợi và thời gian chờ)
- Chờ tối đa `WORKER_QUEUE_WAIT_MS` = 20 s (mặc định). Lý do: control-plane timeout 90 s trên `/execute`; 20 s chờ + 65 s trần run = 85 s < 90 s, nên control-plane không bao giờ timeout vì hàng đợi. Quá 20 s -> `200`, `status: errored`, summary "Worker busy: no browser execution slot became free in time; retry the run.", `infra_error: "worker_busy"`.
- `/preflight` chờ tối đa 4 s (control-plane timeout 15 s, preflight chạy tối đa ~10 s) và trả 503 thay vì `accepted:false` (tránh đổ lỗi cho source; control-plane đã map HTTPError thành "preflight is unavailable").
- `/cancel` khi run đang chờ: abort signal gỡ run khỏi hàng đợi, `executeRequest` ném `ExecutionCancelledError` như cũ (test có).
- Timeout 65 s: `errored`, "Worker infrastructure error: the browser run exceeded the worker time limit.", `infra_error: "timeout"`. Spawn/launch (code EAGAIN/ENOMEM/EMFILE/ENFILE hoặc `pthread_create`/`EAGAIN`/`Failed to launch`/`spawn .. E..`): "...browser process could not be started (worker resources exhausted).", `infra_error: "spawn"`. Lưu ý: exit code khác 0 của `playwright test` (launch fail bên trong child) vẫn là `failed` như trước, không thuộc phạm vi tách này.

## Quyết định bước 4 và số đo (container tạm, ràng buộc như compose: --read-only, tmpfs /tmp 512m, cap-drop ALL, cpus 1; mã mới; run thật vào server cục bộ 127.0.0.1:9100 trong container; vision mô phỏng bằng 1 Chromium headless giữ mở có context+page)

| Giới hạn | Kịch bản | Kết quả | pids peak | mem peak | pids.events max |
|---|---|---|---|---|---|
| 256 / 1g (cũ) | 2 run + 1 vision | 1 failed, 1 errored timeout 65 s (nhãn đúng), 65 s | 256 | 828 MB | 0 -> 432 |
| 256 / 1g | 2 run | 2 pass 7,8 s | 252 | 892 MB | +2 (sát trần) |
| 384 / 1536m | 2 run + 1 vision | 2 pass 8,6 s | 328 | 1000 MB | 0 |
| 512 / 2g | 2 run + 1 vision | 2 pass 8,3 s | 351 | 980 MB | 0 |
| 512 / 1536m (chọn) | 2 run + 1 vision | 2 pass 8,6 s | 349 | 994 MB | 0 |

Chọn (ii): phiên vision KHÔNG vào semaphore (giữ browser nhiều phút sẽ làm run chờ > 20 s), nâng `pids_limit` 512 và `mem_limit` 1536m. Số đo chứng minh: 256 pids không đủ cho 2 run + 1 phiên vision (đạt trần, 432 sự kiện max, run treo 65 s); 349 pids/994 MB ở giới hạn mới, dư ~32% pids và 35% bộ nhớ so với trần. `cpus: 1.0` giữ nguyên. Chưa đo 2 phiên vision mở đồng thời (mỗi phiên idle ~120 pids/360 MB), nên headroom chỉ đảm bảo cho 1 phiên cạnh 2 run; nhiều phiên vision cần xem lại (ghi nợ).

## Số đo sau sửa (bước 6; 512/1536m, N lời gọi /execute đồng thời, 1 CPU)
- N=4: 4/4 passed, 15,9 s (7,9 / 15,9), pids peak 292, `pids.events max` 0.
- N=8: 6 passed + 2 `errored` "Worker busy..." (đúng nhãn) tại 20,1 s, tổng 24,3 s, pids 289.
- N=12: 6 passed + 6 `errored` "Worker busy..." tại 20,1 s, tổng 23,3 s, pids 290.
- Không có `pthread_create`/EAGAIN (grep server.log = 0), `pids.events max` 0, `memory.events max` 0, oom_kill 0.
- Giải thích: 1 CPU cho thông lượng ~6 run mỗi 20 s (mỗi cặp ~8 s); lô 8-12 run đồng thời vượt 20 s thì phần dư nhận lỗi busy có nhãn. Gói 2 (giới hạn 2 ở control-plane) mới làm lô lớn không bị busy.

## Test thật
Trong image `auto-at-ui-playwright-worker`, mount `src` và `packages/contracts` (đường dẫn dạng `D:/...`, `MSYS_NO_PATHCONV=1`):
`npx playwright test src/run-gate.spec.ts src/contract.spec.ts src/execute-results.spec.ts src/observability.spec.ts` -> `43 passed (13.5s)`, 0 skipped, 0 failed (gồm `contract.spec.ts:143` policy blocked vẫn xanh).
Các test mới (run-gate.spec.ts): N=12 caller không vượt 2 và tất cả được chạy; waiter nhận slot theo thứ tự; chờ quá hạn -> `WorkerBusyError` và rời hàng; abort khi chờ gỡ khỏi hàng và không chiếm slot; release hai lần không nhả slot thứ hai; env mặc định/sai; executeRequest khi hết slot -> errored/`worker_busy`/`policy_blocked:false`; cancel khi chờ; preflight chờ rồi chạy / busy; run lỗi nhả slot; `infraResult`; `infraKindOf` (timeout, spawn, EAGAIN/pthread_create, lỗi khác -> undefined).
`npm run typecheck` (host): exit 0, không lỗi. `npm run lint` (`eslint src`): 23 lỗi `no-explicit-any` sẵn có, không thêm (file mới/sửa sạch riêng lẻ).
Dọn dẹp: container tạm `fixw-measure` chạy `--rm`, đã thoát, `docker ps -a` không còn; /tmp/art, server.log trong container đã xoá; không đụng stack `auto-at-ui-*`.

## Ghi chú / rủi ro
- `docker-compose.yml` đã sửa nhưng container `auto-at-ui-playwright-worker-1` đang chạy bản cũ (limits 256/1g, code cũ); phiên chính cần rebuild + recreate service `playwright-worker` để có hiệu lực.
- Đường cũ (mode steps `web_ui` ở `executeRequest`, `chromium.launch` trực tiếp) không bị gate, đúng phạm vi.
- `hgraph sync --apply` tự gỡ 5 file khỏi graph vì không còn quan hệ import (apps/control-plane/infrastructure/vision_worker.py, packages/contracts/.../vision_worker.py, tests/test_vision_worker_contracts.py, vision-tsx-runtime.qa.spec.ts, vision-tsx-runtime.spec.ts); đây là hành vi sync, không phải chủ ý của tôi.

GRAPH_UPDATE
- graph đã cập nhật: playwright-vision-worker (add execute.ts, contract.ts, run-gate.ts, run-gate.spec.ts; sync --apply; tổng 46 file)
- file mới đã đưa vào graph: workers/playwright/src/run-gate.ts, workers/playwright/src/run-gate.spec.ts
- hgraph check --changed: còn `uncovered-changed`: các file `checklist-*.spec.ts`, `execute-results*.spec.ts`, `fixtures/checklist-api-mock.ts` (của phase checklist, không phải của tôi), file control-plane checklist (đã biết), và `auto-at-ui/workers/playwright/src/{contract.spec.ts,execute.ts,server.ts}` là false positive tiền tố đường dẫn `auto-at-ui/` (3 file này đã có trong graph sau `hgraph add`/sync).
