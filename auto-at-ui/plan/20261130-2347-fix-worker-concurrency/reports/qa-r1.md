STATUS: FAIL
QA VERDICT: FAIL

Báo cáo đầy đủ: `plan/20261130-2347-fix-worker-concurrency/qa/test-report.md`; bảng case: `qa/test-cases.md`.

Đã test: 27 case — pass 21 / fail 2 (S-1 và B-6 cùng một nguyên nhân F1) / blocked 3 (C-3, C-4 stack, R-4).

FAIL:
- `workers/playwright/src/execute-results.qa.spec.ts:157` (QA-R03) — timeout 65 s mong đợi `policy_blocked: true`, thực tế `false` (fix cố ý đổi thành lỗi hạ tầng, `execute.ts:197`); test cũ chưa cập nhật. Tái hiện: `npx playwright test src/execute-results.qa.spec.ts` trong image worker. Trả worker developer: đổi thành `{ policy_blocked: false, infra_error: "timeout" }`.

BLOCKED (không phải lỗi code): `auto-at-ui-claude-bridge-1` Exited (255) -> `/checklist-broken`, Gói 3 trên stack, vision v4 qua control-plane không chạy được.

NEEDS_PERMISSION
- lệnh: docker start auto-at-ui-claude-bridge-1
- vì sao cần: bridge tắt; analysis trả 409 bridge_offline, dòng agent ra not_run/bridge_offline
- mở khoá việc gì: C-3 (trang hỏng 40 ô), C-4 (Gói 3 trên stack), R-4
- đã làm tới đâu: checklist hỏng f0c37a0f-d4b3-450f-bc2c-4fc73a16f176 đã tạo (parsed); script .pytest-artifacts/fw1/p.py (analyse/plans/resolve/approve/run/watch/compare broken)

PASS (chứng cứ thật, chi tiết trong test-report.md):
- Tái hiện bug gốc (limit cũ 256/1g + cổng tắt, N=8): 7/8 failed, pids.events max 102, memory.events max 2575.
- Sau fix, worker thật: N=4 4 pass (pids peak 257); N=8 6 pass + 2 worker_busy có nhãn (policy_blocked false); N=12 6 pass + 6 worker_busy; pids.events/memory.events/oom = 0; 0 dòng pthread_create/EAGAIN/blocked by execution policy.
- `/checklist`: resolve 22/22 trong 103,8 s, run ~100 s, 40/40 ô khớp oracle, 0 worker_busy, không lô nào gần 600 s.
- Hồi quy: run một-test passed 6,1 s; 1 phiên vision (v1 trực tiếp) + 2 run: 2 passed, pids 341/512, mem 1023 MB; 2 phiên + 2 run: pids 406, mem 1121 MB, events 0.
- Spec worker 53 pass (+1 fail F1), typecheck sạch, eslint file mới/sửa sạch; DB control-plane 201 + 788 pass (1 fail đã biết cần claude thật; 0 DB skip); ruff sạch.

GRAPH: `hgraph check --changed` chỉ `uncovered-changed` (162 file; không drift/stale-file). `run-gate.ts` đã vào graph; chưa vào: `tests/test_temporal_worker_concurrency.py` (mới), `checklist_agent_rows.py`, `checklist_execution.py`; `temporal_worker.py`/`execute.ts`/`config.py` là false positive tiền tố đã biết. Với verdict FAIL sẵn, không ảnh hưởng thêm.

Ghi nhận phụ: `run-gate.ts:2-3` comment còn ghi 256/1g; dòng agent khi bridge tắt ra `not_run` (không phải `error`) nên khả năng "chạy lại lô lỗi" nhặt được chưa kiểm.

Dọn dẹp: container `fw1-*` đã xoá (0), không tệp tạm trong worker, không restart stack. Dữ liệu QA còn trong DB: checklist b4f2e6b1-... (agent plan hiện tại) và f0c37a0f-....
