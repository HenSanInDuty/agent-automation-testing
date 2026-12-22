STATUS: DONE

# Gate 1 - F-W1 phía worker Playwright (chỉ điều tra, không sửa code/compose)

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (qua hgraph brief)
- graphs: playwright-vision-worker (mục "Chạm vào đây thì phải kiểm tra thêm": dòng 124 nêu service `playwright-worker` ở docker-compose.yml)
- blast radius: execute.ts có 6 file bị phụ thuộc (server.ts, contract.spec.ts, execute-results.spec.ts, execute-results.qa.spec.ts, observability.spec.ts, fixtures/vision-integration-server.ts), phụ thuộc 2 file (contract.ts, observability.ts); execute.ts chưa thuộc graph nào

## 1. Triệu chứng nguyên văn
- Run `7236c6d2-b65e-470f-862f-93c24387b7d1` và `37214e42-4d5c-4276-8b87-ae2f65ec1c09`: `GET /api/v1/runs/{id}` trả `status: "errored"`, `terminal_summary: "Generated source blocked by execution policy."`, `blocked_external_origins: []` (không có origin nào bị chặn). Log worker: `runner.execution.completed ... "status":"errored"` (14:50:27 và 15:55:32), trong khi các run cùng lô khác ra `failed` và 3 run ra `passed`.
- API không lộ `runner_metadata.policy_reason` nên không đọc được thông điệp gốc của hai run đó. Thông điệp gốc tái hiện được ở mục 2.
- stderr tái hiện (4 run song song, 3 run hỏng):
  `Error: browserType.launch: Target page, context or browser has been closed` kèm `[pid=2199][err] ... platform_thread_posix.cc(160)] pthread_create: Resource temporarily unavailable (11)`.
- 12 run song song: `Error: browserType.launch: Failed to launch: Error: spawn /ms-playwright/chromium_headless_shell-1155/chrome-linux/headless_shell EAGAIN` (1 run), shell của container báo `Cannot fork` (6 lần), và 1 run treo quá 80 s (`rc=124`).

## 2. Cách tái hiện ngắn nhất
Trong container worker, chạy N tiến trình `node /worker/node_modules/@playwright/test/cli.js test` song song với đúng config của `execute.ts:341` (workers 1, timeout 60000, trace/video/screenshot ở chế độ retain-on-failure như policy của run checklist), spec `plan/.../.pytest-artifacts/phase-10/sources/r1-resolve-desktop.spec.ts`, cùng một sampler 1 s đọc `pids.current`, `memory.current`, `memory.events`, `cpu.stat`. Kết quả (container vừa khởi động lại: `pids.events max` đầu là 0 và `memory.events max` là 0 trước khi đo):

| N song song | kết quả | thời gian | pids peak (max 256) | memory peak (max 1 GiB) |
|---|---|---|---|---|
| 1 | 1/1 pass | 4,0-5,0 s | 138-171 | 859-975 MB |
| 2 | 2/2 pass | 9,6-9,9 s (gấp 2) | 236-243 | 1 073 741 824 (chạm trần; `memory.events max` 1734 -> 2474) |
| 4 | 1/4 pass, 3 rc=1 | 15-17 s | 196 mẫu 1 s (EAGAIN xảy ra giữa hai mẫu) | chạm trần, `max` -> 4608 |
| 8 | 0/8 pass (6 `pthread_create EAGAIN`, 2 `worker process exited unexpectedly SIGABRT`) | 22-34 s | 245 | chạm trần; `pids.events max` 23 -> 77 |
| 12 | 4/12 pass, 1 treo tới 80 s, 1 `spawn ... EAGAIN` | 30-80 s | 256 (chạm trần) | chạm trần; `pids.events max` 77 -> 184 |

`oom_kill` luôn 0 (kernel trả bộ nhớ bằng cách reclaim page cache, không giết). Một run đơn tới 171 pids và 975 MB. Đo thêm: `cpu.max 100000 100000` (1 CPU) và `nr_throttled` tăng 81 -> 476, `throttled_usec` 154 s; `/dev/shm` 64 MB, mức dùng đọc ra 0 (không phải điểm nghẽn). Dọn xong: `/tmp/gate1` đã xoá (rm bằng user `pwuser`; `docker exec -u root` bị từ chối do `cap_drop: ALL`), `ps` không còn headless_shell, `pids.current` về 52.

## 3. Mong đợi vs thực tế
- Mong đợi: nhiều run đồng thời hoặc xếp hàng chờ và pass (mỗi run 2-5 s đơn lẻ), hoặc lỗi hạ tầng được gắn nhãn là lỗi hạ tầng.
- Thực tế: worker nhận mọi `/execute` và chạy ngay, mỗi lệnh sinh một cây tiến trình Chromium riêng; từ N=2 đã chạm trần 256 pids và 1 GiB, từ N=4 trở lên đa số run lỗi launch. Lỗi launch ra `failed` (exit code khác 0); lỗi `spawn EAGAIN` hoặc treo quá 65 s ra `errored` với nhãn "blocked by execution policy".

## 4. Root cause
1. Không có giới hạn đồng thời trong worker: `workers/playwright/src/server.ts:55-72` (nhánh `/execute`) gọi `executeRequest` ngay cho mọi request, chỉ giữ `activeExecutions` (Map để huỷ, dòng 9) và không có hàng đợi hay bộ đếm. `executePlaywrightTestSource` spawn một `playwright test` mỗi request (`execute.ts:348`); `preflight` (`execute.ts:292`, `server.ts:50`) và các phiên vision (`vision-operations.ts:154`, `vision.ts:129,162`, `execute.ts:436`) đều `chromium.launch` trong cùng tiến trình/container, cũng không được đếm.
2. Ngân sách tài nguyên của container cố định và nhỏ so với tải: `docker-compose.yml:99-101` `pids_limit: 256`, `mem_limit: 1g`, `cpus: 1.0` (thêm `shm` mặc định 64 MB, tmpfs /tmp 512m ở dòng 91-92). Một run đơn đã dùng tới 171 pids (pids_limit đếm cả thread) và ~975 MB; hai run đã chạm 236-243 pids và 1 GiB; bằng chứng: `pids.events max` 0 -> 184, `pthread_create ... (11)` và `spawn EAGAIN` ở ngưỡng 256.
3. Nhãn sai: `execute.ts:400-401` catch-all `policyResult(request, startedAt, error.message)` (định nghĩa `execute.ts:171-178`, summary cố định "Generated source blocked by execution policy.", `policy_blocked: true`) áp cho mọi ngoại lệ ngoài `ExecutionCancelledError`, kể cả `ExecutionTimeoutError` từ trần 65 s (`execute.ts:365-367`) và lỗi `spawn` (`execute.ts:348`, `child.once("error")`). Lỗi hạ tầng bị trình bày như vi phạm chính sách; reason chỉ nằm trong `runner_metadata.policy_reason`, API run không lộ.
4. Trần 65 s vs timeout test 60 s (`execute.ts:341` `timeout: 60000`): với CPU 1 core và 12 tiến trình, run bị bão hoà cho tới khi vượt 65 s thì `child.kill("SIGKILL")` (`execute.ts:367`); tái hiện: run 4 ở N=12 treo tới 80 s mà không có Error.

## 5. Vì sao bây giờ
- `docker-compose.yml` các giới hạn trên có từ commit `57e6054` (2026-07-28), không đổi từ đó; `execute.ts` trần 65 s, catch-all và `policyResult` cũng từ `57e6054`. Không có thay đổi nào của mã worker gây ra lỗi mới; `git diff` hiện tại trên worker chỉ thêm 94 dòng trong `execute.ts` (báo cáo từng test) và 28 dòng `contract.spec.ts`, không đụng đường spawn.
- Tải mới đến từ phase checklist-upload: resolve phát một lô cho mỗi dòng desktop/mobile cùng lúc (QA phase 10: "mọi lô của resolve/run phát cùng lúc"), và phase 9 chạy phiên agent vision (browser launch ở `session_open`) cùng lúc với run check; trước đó chưa có luồng nào đẩy 12 run vào một worker. Log: 7 run `failed` liên tiếp cách nhau vài giây ở 14:43-14:44 và 8 run (2 `errored`, 5 `failed`, 3 `passed`) ở 15:55-15:56.
- Control-plane: log worker cho thấy nhiều run cùng correlation_id đến trong vài giây (chưa soi `temporal_worker.py`, phần của be-developer); `grep` Semaphore/max_concurrent trong `apps/` và `packages/` (`*.py`) không có kết quả, nên chưa thấy giới hạn đồng thời nào ở control-plane.

## 6. Blast radius
- `hgraph impact workers/playwright/src/execute.ts --depth 2`: phụ thuộc vào `contract.ts`, `observability.ts`; bị phụ thuộc `server.ts`, `fixtures/vision-integration-server.ts`, `contract.spec.ts`, `execute-results.spec.ts`, `execute-results.qa.spec.ts`, `observability.spec.ts`. `execute.ts` và `contract.ts` chưa thuộc graph nào.
- Chuỗi "blocked by execution policy": chỉ có trong `execute.ts:175` và `contract.spec.ts:149` (kỳ vọng đúng chuỗi và `policy_blocked: true` cho trường hợp `source_hash` sai); tài liệu plan/QA nhắc lại. Không có code control-plane hay dashboard đọc chuỗi này hay `policy_blocked`/`policy_reason` (grep `apps`, `packages`, `tests` rỗng ngoài worker).
- `status: errored` được đọc ở: `agents/reporting/service.py:16`, `domain/runs.py:19`, `persistence/repositories.py:1422` (coi là terminal), `apps/dashboard/app/runs/page.tsx:17` và `runs/[id]/page.tsx:94` (hiển thị lỗi). Đổi nhãn summary không ảnh hưởng logic; đổi `status` (errored -> thứ khác) sẽ ảnh hưởng các chỗ này và lô resolve của checklist.
- Đường vision dùng chung tài nguyên: `vision-operations.ts:154` (`session_open`, `launch` timeout 30 s), `vision.ts:129,162`, `execute.ts:436` (mode cũ); cùng container nên cùng pids/mem/CPU với `/execute` và `/preflight`.
- Control-plane gọi worker qua `infrastructure/runners.py:31-33` (timeout 90 s, `/execute`, `/preflight`, `/cancel`); `apps/control-plane/infrastructure/vision_worker.py:237` gọi `/visual-explorations/...`.

## Hướng sửa (tối đa 3)
A. Bộ giới hạn đồng thời trong worker (khuyến nghị): một semaphore trong `execute.ts` (hoặc `server.ts`) bao quanh thân `executePlaywrightTestSource` và `preflightPlaywrightTestSource` (cùng đường mọi caller đi qua), kích thước cấu hình bằng env (mặc định 2, đo ở N=2 vẫn vừa 256 pids/1 GiB). Run chờ trong hàng đợi, không tính thời gian chờ vào trần 65 s. Giả định dựa vào nhiều nhất: control-plane chấp nhận được độ trễ hàng đợi (`runners.py` timeout HTTP 90 s phải lớn hơn chờ + chạy; 12 run x ~5 s / 2 = ~30 s thì còn vừa) và phiên vision không tranh quá nhiều (cần cùng semaphore cho `session_open` hoặc dành chỗ riêng). Vỡ trước tiên: hàng đợi dài hơn 90 s (batch lớn hoặc run chậm) làm control-plane báo timeout; và phiên vision không qua semaphore vẫn đẩy pids qua 256.
B. Nâng tài nguyên compose (`pids_limit`, `mem_limit`, `cpus`, `shm_size`) cho `playwright-worker`. Giả định: máy chủ còn dư tài nguyên và tải đồng thời có trần biết trước. Vỡ trước tiên: chỉ dời ngưỡng (CPU 1 core đã làm N=2 chậm gấp đôi, N=12 vẫn vượt); chạm file compose, ngoài phạm vi nhỏ nhất.
C. Chỉ sửa nhãn lỗi: tách `ExecutionTimeoutError`/lỗi spawn khỏi `policyResult` thành lỗi hạ tầng. Giả định: bản thân lỗi chỉ cần báo đúng. Vỡ trước tiên: không giảm số run hỏng; chỉ đúng khi ghép với A.

Khuyến nghị: A, kèm sửa nhãn nhỏ của C (phân biệt timeout/spawn khỏi policy) tại cùng điểm catch.

## Phạm vi sửa A + C (nếu duyệt)
| File:dòng | Thay đổi |
|---|---|
| `workers/playwright/src/execute.ts` quanh 289-313, 315-402 | hàng đợi/semaphore bao `preflightPlaywrightTestSource` và `executePlaywrightTestSource`; tách catch-all dòng 401 theo loại lỗi (timeout, spawn) |
| `workers/playwright/src/vision-operations.ts:154` | dùng chung giới hạn cho `session_open` (nếu chọn cùng bộ đếm) |
| `workers/playwright/src/contract.spec.ts` (hoặc spec mới `concurrency.spec.ts`) | test tái hiện: N lời gọi `executeRequest` giả (spawn thay bằng stub) không bao giờ chạy quá giới hạn; lỗi timeout không mang `policy_blocked: true`; test dòng 149 giữ nguyên |
| `docs/graphs/playwright-vision-worker.md` | thêm `execute.ts`, `contract.ts` vào graph (`hgraph add playwright-vision-worker ...`) |

| Trường | Caller | Contract |
|---|---|---|
| `status: errored`, `summary`, `runner_metadata.policy_blocked/policy_reason` | `reporting/service.py:16`, `repositories.py:1422`, dashboard `runs/page.tsx:17`, `runs/[id]/page.tsx:94` | `ExecutionResultV1` (`contract.ts`, `packages/contracts/fixtures`); giữ nguyên status `errored`, không thêm trường bắt buộc; thêm key env mới (vd. `WORKER_MAX_CONCURRENT_RUNS`), không đổi compose bắt buộc (mặc định trong code) |

Test dùng framework có sẵn: `playwright test` (workers/playwright/package.json `test`), lint `eslint src`, `tsc --noEmit`. Không thêm dependency.

## Ghi chú
- Chưa xác minh bằng chạy lại sau sửa (Gate 1 chỉ điều tra).
- Không có file sản phẩm/compose nào bị sửa; chỉ tạo/dọn `/tmp/gate1` trong container và thư mục scratchpad.
- Kết luận về hành vi treo 65 s dựa trên mô phỏng 80 s (`timeout 80` của tôi) chứ không phải chạy qua `executeRequest`; hai run errored thật không có `policy_reason` đọc được qua API.

GRAPH_UPDATE
- graph đã cập nhật: không cần — Gate 1 không thêm/xoá file, không đổi quan hệ import (đề xuất: `hgraph add playwright-vision-worker workers/playwright/src/execute.ts workers/playwright/src/contract.ts` ở bước sửa)
- file mới đã đưa vào graph: không
- hgraph check --changed: không chạy (không sửa file)
