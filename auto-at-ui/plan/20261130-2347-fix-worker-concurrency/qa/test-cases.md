# F-W1 — test cases (QA r1, 2026-12-01)

Môi trường: stack local (API :7000, worker `auto-at-ui-playwright-worker-1` pids 512 / mem 1536m / cpus 1 / WORKER_MAX_CONCURRENT_RUNS mặc định 2, control-plane + temporal-worker bản Gói 2+3). Fixture `task-target:7300`. Script: `.pytest-artifacts/fw1/` (`exec.mjs`, `run_n.sh`, `vision.mjs`, `run_v.sh`, `p.py`).

| ID | Nhóm | Bước / dữ liệu | Mong đợi | Thực tế | KQ |
|---|---|---|---|---|---|
| S-1 | Tự động worker | `playwright test` run-gate, contract, execute-results, execute-results.qa, observability (image worker, mount src) | 0 skip, 0 fail | 53 passed, 1 failed (`execute-results.qa.spec.ts:157` QA-R03) | FAIL |
| S-2 | Tự động worker | `tsc --noEmit`; `eslint` file mới/sửa (run-gate*, execute.ts, server.ts) | 0 lỗi | typecheck sạch; eslint 4 file exit 0 (23 lỗi `no-explicit-any` sẵn có ở file khác) | PASS |
| S-3 | DB control-plane | `test_temporal_worker_concurrency`, `test_temporal_cancellation`, `test_checklist_{runs_routes,upload,phase9_qa,agent_rows,phase6_qa}` với postgres tạm | 0 DB skip | 201 passed | PASS |
| S-4 | DB control-plane | toàn bộ `test_checklist_*.py` còn lại | chỉ fail đã biết | 788 passed, 2 xfailed, 4 skipped (3 `node` thiếu trong container, 1 `CHECKLIST_SAMPLE_XLSX`; 0 DB skip), 1 failed `test_checklist_bridge.py::test_a_real_claude_process...` (cần claude thật, đã biết từ phase 9) | PASS (ngoại lệ đã biết) |
| S-5 | Lint | `ruff check apps/control-plane` + 2 file test | sạch | All checks passed | PASS |
| B-0 | Tái hiện bug gốc | container tạm cùng ràng buộc compose nhưng limit cũ 256/1g, `WORKER_MAX_CONCURRENT_RUNS=100` (cổng tắt), 8 `/execute` song song | hỏng như bug cũ | 7/8 `failed`, 1 passed, 36 s; `pids.events max` 102, `memory.events max` 2575 | PASS (tái hiện) |
| B-1 | Stack 3a | worker thật, N=1 | passed | passed 3,9 s | PASS |
| B-2 | Stack 3a | N=4 | 4 passed, không EAGAIN | 4 passed, 16,0 s, pids peak 257, mem 915 MB, pids.events 0, memory.events 0 | PASS |
| B-3 | Stack 3a | N=8 | 6 passed + phần dư "Worker busy" có nhãn | 6 passed + 2 `errored`/`worker_busy`/`policy_blocked:false` ở 20,0 s, tổng 24 s, pids 261, events 0 | PASS |
| B-4 | Stack 3a | N=12 | như trên | 6 passed + 6 `worker_busy`, 23,5 s, pids 243, events 0 | PASS |
| B-5 | Stack 3a | `docker logs` worker grep `pthread_create|EAGAIN|blocked by execution policy` sau cả 4 lô + checklist | 0 | 0 | PASS |
| B-6 | Nhãn lỗi | timeout 65 s phải là lỗi hạ tầng, không `policy_blocked:true` | `policy_blocked:false`, `infra_error:timeout` | `execute-results.qa.spec.ts:157` vẫn đòi `policy_blocked:true` (test cũ ghim hành vi bug) | FAIL (spec cũ chưa cập nhật) |
| C-1 | Checklist trang đúng | PUT /rows theo oracle (network_state KHÔNG target) -> resolve 22 batch | mọi dòng resolve, không `resolve_missing` hạ tầng | PUT 200; resolve `completed` 22/22 trong 103,8 s; count đúng (two-matches 2, absent 0) | PASS |
| C-2 | Checklist trang đúng | duyệt actor 2 (accept 11,12,21,22) -> `POST /runs` -> 22 run | oracle 40 ô khớp | 40/40 khớp; `pass` 32, `na` 2, `error` 10 (4 ô control oracle + 4 `target_unresolved` + 2 `source_rejected` của 2 dòng phụ thiếu tham số); ~100 s; 0 `worker_busy`; không lô nào > 600 s | PASS |
| C-3 | Checklist trang hỏng | tạo checklist `f0c37a0f-...` từ upload, phân tích Claude, PUT, resolve, run | 40 ô khớp oracle broken | KHÔNG CHẠY: `POST /analysis` -> 409 `bridge_offline` (container `auto-at-ui-claude-bridge-1` Exited 255) | BLOCKED |
| C-4 | Gói 3 | dòng agent `unavailable` -> "chạy lại lô lỗi" 202 + phiên mới | 202, phiên `...:a2` | KHÔNG CHẠY: bridge tắt nên dòng agent ra `not_run`/`bridge_offline`, không tạo phiên; phủ bằng DB test `test_q1_..._resubmits_an_unavailable_agent_row_under_a_new_key` (S-3) | BLOCKED (stack) / PASS (DB) |
| C-5 | Gói 3 biên | không có gì lỗi -> vẫn 409 `no_failed_batches` | 409 | `test_q1b_...` pass (S-3) | PASS |
| C-6 | Gói 2 | `build_worker`: mặc định 2/2, 4 vào cả hai, biên 0 và 11 bị từ chối | đúng | 4 ca pass (S-3); image temporal-worker có `build_worker` + `max_concurrent_activities=runs` | PASS |
| R-1 | Hồi quy | 1 run một-test qua `POST /runs` (Temporal) | passed | passed 6,1 s | PASS |
| R-2 | Hồi quy vision | giữ 1 phiên vision mở (v1, worker thật) + 2 run song song | 2 passed, không unavailable | 2 passed 8,5 s; pids peak 341/512, mem 1023 MB; events 0; đóng phiên 200 | PASS |
| R-3 | Hồi quy vision | 2 phiên mở + 2 run | (dev chưa đo) | 2 passed 8,7 s; pids peak 406/512, mem 1121 MB/1536; events 0 | PASS (thông tin) |
| R-4 | Hồi quy vision đầy đủ | phiên v4 qua control-plane + planner Claude cùng 2 run check | không `unavailable` | KHÔNG CHẠY: bridge tắt | BLOCKED |
