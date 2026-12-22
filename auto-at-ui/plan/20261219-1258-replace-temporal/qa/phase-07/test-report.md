# Phase 7 — test report

Môi trường: host Windows, uv venv, Postgres fixture qua proxy 127.0.0.1:55800 + plugin pgredirect, `--basetemp` trong repo; stack docker bản cuối (job-worker + control-plane). Chi tiết từng AC: `test-cases.md`.

## Pytest AC 12 (`-rs`)
| Nhóm | Kết quả | Skipped |
|---|---|---|
| g00 | 1116 passed, 2 xfailed | 15 |
| g01 | 799 passed, 2 xfailed | 21 |
| g02 | 662 passed, 1 failed | 5 |
| g03 | 690 passed, 15 failed | 0 |
| **Tổng skipped** | | **41** = đúng 41 instance của baseline (`reports/phase-01/test-baseline.md`, 10 file); không skip mới |

AC 9 riêng: 77 passed, 0 skipped.

## Pytest fail (không do plan, có đối chứng)
- g02: `test_vision_agent_loop.py::test_twenty_calls_of_ten_actions_run_inside_the_worker_budget_then_stop` fail khi chạy nhóm; chạy riêng 1 passed (`pytest/out-sep-agent-loop.txt`). Flake đã ghi ở baseline.
- g03: 15 fail, đều trong `test_vision_page_batch.py` / `test_vision_target_preflight.py` / `test_vision_viewport_scan.py`, lỗi `invalid_step_deadline` / `initial_capture_failed` (test mở browser Playwright thật, host chậm). Chạy riêng: preflight 4/4, viewport_scan 7/7, page_batch 10 failed/72 passed; chạy lại cả ba 18 failed (tập test lỗi đổi theo lần chạy). Đối chứng cây gốc `fc11b15` (còn Temporal): page_batch 5 failed/77 passed (`out-control-baseline-page-batch.txt`). `workers/` và code Playwright không có trong `git status` → không thuộc phạm vi plan. Kết luận: flake môi trường (thời gian), không phải hồi quy. Phía Postgres/dispatch (outbox, run_dispatch, job_worker) không có fail nào.
- Hạn chế: không chạy lại được trên host nhanh hơn; số fail page_batch (10 vs 5) cao hơn đối chứng nhưng cùng một dạng lỗi thời gian.

## Live AC 2-8, 10
Preflight 13/0, ac2 14/0, ac3 10/0, ac4 16/0 (rerun; lần đầu 14/2 do script đo T), ac5 7/0, ac6 17/0, ac7 16/0, ac8a 6/0, ac8b 5/0, ac8c 6/0, ac10 5/0. Evidence ở `evidence/*.txt`, `all-run.log`, `ac4-rerun.log`.

## Cổng
- ruff: chỉ `benchmark/vision/accuracy/run.py:292:101` (cũ).
- `hgraph check`: exit 0 (12 graph, 775 file). `hgraph check --changed`: exit 1 báo 23 `uncovered-changed` — đều là file đã tracked (runs.py, config.py, job_worker.py, test_*...) vốn có trong 2-8 graph (grep xác nhận); đây là false positive đã biết của `--changed` với file tracked chưa commit. File mới `run_dispatch.py`, migration `c7d9e1f3a5b8`, `test_outbox_claim`, `test_qa_p01_outbox_claim`, `test_run_dispatch` đều có trong graph.

## Chưa test được
- Vision v4 sống (bridge/Kiri/target) — không bắt buộc, không chạy.
- Stress test: không cần thêm — AC3/AC8 đã phủ đồng thời và claim.
- Không có image build mới sau lượt này (cấm).
