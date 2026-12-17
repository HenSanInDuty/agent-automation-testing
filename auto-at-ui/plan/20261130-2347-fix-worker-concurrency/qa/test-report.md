QA VERDICT: FAIL

# F-W1 — báo cáo QA (r1, 2026-12-01)

## Phán quyết
FAIL vì một test thật trong blast radius còn ghim hành vi bug cũ, và vì một phần mục tiêu stack không chạy được do `claude-bridge` đang tắt (xem "Chưa test được"). Phần cốt lõi của fix hoạt động đúng trên stack thật.

### F1 (FAIL) — `execute-results.qa.spec.ts:157` còn đòi `policy_blocked: true` cho timeout
- Tái hiện: trong image worker, mount `workers/playwright/src`, chạy `npx playwright test src/execute-results.qa.spec.ts`. Test `QA-R03 real run: a test over the 65 s ceiling is killed` (dòng 145) kết thúc với:
  `expect(out.runner_metadata).toMatchObject({ policy_blocked: true })` -> Expected `true`, Received `false` (`execute-results.qa.spec.ts:157`).
- Nguyên nhân: fix cố ý đổi timeout thành lỗi hạ tầng (`policy_blocked:false`, `infra_error:"timeout"`, `execute.ts:197`); đây chính là hành vi bug gốc mà test ghim. Developer chỉ chạy 4 spec (`run-gate`, `contract`, `execute-results`, `observability`) nên bỏ sót file `.qa.spec.ts` có trong impact (`execute-results.qa.spec.ts` được liệt kê trong blast radius của báo cáo fix).
- Trả về: be-developer/worker. Sửa gợi ý: đổi dòng 157 thành `toMatchObject({ policy_blocked: false, infra_error: "timeout" })`, giữ `tests` undefined. 53 test còn lại trong 5 file đều xanh (tổng 54).

### F2 (không phải lỗi code; chặn kiểm chứng) — `claude-bridge` Exited (255)
`docker ps -a`: `auto-at-ui-claude-bridge-1` thoát 2026-11-30T16:06Z, không chạy. Hệ quả: phân tích checklist `/checklist-broken` trả 409 `bridge_offline`; dòng agent ra `not_run`/`bridge_offline` (không tạo phiên); phiên vision v4 qua control-plane không mở được. Tôi không khởi động lại bridge (đề bài cấm restart stack).

## Bằng chứng (đã chạy thật)
- Spec worker (image worker): `53 passed, 1 failed` (F1), 0 skip. `tsc --noEmit` sạch; eslint trên `run-gate.ts`, `run-gate.spec.ts`, `execute.ts`, `server.ts` exit 0 (23 lỗi `any` nằm ở file khác, có sẵn).
- DB control-plane (postgres:17-alpine tạm + container pytest, mount sao chép): nhóm A `201 passed in 107.30s`; nhóm B `1 failed, 788 passed, 4 skipped, 2 xfailed in 214.31s`; fail duy nhất là `test_checklist_bridge.py::test_a_real_claude_process_...` (cần claude thật, có từ phase 9); 4 skip = 3 thiếu `node` + 1 `CHECKLIST_SAMPLE_XLSX`, 0 skip do DB. `ruff check` sạch. Container `fw1-*` đã xoá (`docker ps -a --filter name=fw1-` = 0).
- Tái hiện bug gốc (B-0): limit cũ 256 pids / 1 GiB + cổng tắt, 8 `/execute` song song -> 7 failed + 1 passed trong 36 s; `pids.events max` 102, `memory.events max` 2575.
- Sau fix, worker thật (pids 512, 1536m): N=4: 4 passed 16,0 s, pids peak 257, mem 915 MB; N=8: 6 passed + 2 `worker_busy` (20,0 s, "Worker busy: no browser execution slot became free in time; retry the run.", `policy_blocked:false`), 24 s; N=12: 6 passed + 6 `worker_busy`, 23,5 s. `pids.events max` 0, `memory.events max` 0, `oom_kill` 0 cả bốn lô; `docker logs` worker: 0 dòng `pthread_create`/`EAGAIN`/`blocked by execution policy`.
- Checklist trang đúng `/checklist` (`b4f2e6b1-9789-42f3-835a-198b45512320`, PUT /rows theo oracle, `network_state` không cần target -> P10-F1 đã hết): resolve 22 batch trong 103,8 s, `completed` 22/22, không `resolve_missing`; duyệt bằng actor thứ hai (`qa-fw1-reviewer`, phải accept dòng 11,12 = control và 21,22 = dòng phụ thiếu tham số); `POST /runs` 202 -> `done` sau ~100 s; đối chiếu từng ô: 40/40 khớp oracle, `MISMATCHES 0`, counts `{pass 32, na 2, error 10}`; 10 ô error = 4 ô control đúng oracle + 6 ô của 2 dòng phụ (`target_unresolved` / `source_rejected`, lý do dữ liệu, không phải "Worker busy"). Không lô nào gần hạn 600 s (lớn nhất ~104 s).
- Hồi quy: run một-test qua `POST /runs` passed 6,1 s. Phiên vision (v1 trực tiếp worker, giữ mở) + 2 run: 2 passed 8,5 s, pids 341/512, mem 1023/1536 MB, events 0; 2 phiên + 2 run: 2 passed, pids 406, mem 1121 MB, events 0 (vượt phạm vi dev đã đo, vẫn dư).
- `hgraph check --changed`: chỉ `uncovered-changed` (162 file đổi, không `drift`/`stale-file`). `run-gate.ts` đã vào graph. Chưa vào graph: `tests/test_temporal_worker_concurrency.py` (mới), `checklist_agent_rows.py`, `checklist_execution.py` (graph checklist chưa lập), và `temporal_worker.py`/`execute.ts`/`config.py` là false positive tiền tố `auto-at-ui/` đã biết. Developer control-plane đã ghi nhận.

## Ghi nhận phụ (không FAIL)
- `workers/playwright/src/run-gate.ts:2-3` comment đầu file còn nói "pids_limit 256, mem_limit 1g" trong khi compose đã 512/1536m.
- Dòng agent: khi bridge tắt, `POST /runs` không tạo phiên mà đặt ô `not_run` `bridge_offline`; ô này không phải `error` nên "chạy lại lô lỗi" có thể không nhặt (chưa kiểm vì bridge tắt).
- Stress test: đã làm (N=4/8/12 vào worker; 22 batch vào control-plane).

## Chưa test được
- `/checklist-broken` từng ô (C-3): bridge tắt, phân tích 409 `bridge_offline`; checklist `f0c37a0f-d4b3-450f-bc2c-4fc73a16f176` đã tạo, trạng thái `parsed`, sẵn để tiếp tục.
- Gói 3 trên stack (C-4): cần phiên agent ra `unavailable`; bridge tắt không tạo phiên. Đã phủ bằng test DB (201 pass, gồm `test_q1_*`, `test_q1b_*`).
- Phiên vision v4 + planner qua control-plane cùng 2 run check (R-4): thay bằng phiên v1 trực tiếp trên worker (cùng cách giữ Chromium + context + page).

## NEEDS_PERMISSION
- lệnh: `docker start auto-at-ui-claude-bridge-1`
- vì sao cần: bridge Exited (255) nên không phân tích/agent/vision v4 được; đề bài cấm restart stack nên tôi không chạy.
- mở khoá việc gì: C-3 (trang hỏng 40 ô), C-4 (Gói 3 trên stack), R-4.
- đã làm tới đâu: mọi thứ còn lại; checklist hỏng đã tạo sẵn; script `.pytest-artifacts/fw1/p.py analyse broken` rồi `plans broken first`, `resolve`, `approve broken 11 12 21 22`, `run`, `watch`, `compare`.

## Tài liệu
`qa/test-cases.md`, `qa/test-report.md`, `reports/qa-r1.md`; script `.pytest-artifacts/fw1/` (không thêm file test vào repo).

## Vòng r2
Chi tiết: reports/qa-r2.md. Trang hỏng 40 ô: 0 lệch oracle; Gói 3: rerun lô 202 -> agent_advisory; preflight không còn 503 (quan sát: timeout 10 s khi tải rất cao, vẫn 200); spec QA-R03 11 pass/0 fail/0 skip.

QA VERDICT (gộp r1+r2): PASS
