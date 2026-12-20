STATUS: PASS

VERDICT: PASS (phase 7, không có code sản phẩm mới)
CONVENTION: không áp dụng (không diff mới). Over-engineering: không áp dụng.
GRAPH: tin QA (hgraph check exit 0; --changed false positive đã biết); file mới run_dispatch.py -> docs/graphs/run-dispatch.md có.

BLOCKING: không có.

Kiểm tra:
1. git status --short: 66 dòng; toàn bộ thuộc phạm vi plan (control-plane runs/ports/models/repositories/config, workflows xoá/đổi tên, compose, pyproject/uv.lock, docs/ADR, tests đổi tên/mới, migration c7d9e1f3a5b8, plan/ dir). Không có workers/ hay code Playwright. Không thấy file lạ; phase 7 không sửa file sản phẩm (qa file-list-changes.txt khớp).
2. Kiểm chéo QA:
 - skipped 41: out-g00 15 + g01 21 + g02 5 + g03 0 = 41; baseline phase-01 (15/21/5/0) = 41. Khớp.
 - page_batch flake: out-control-baseline-page-batch.txt (cây fc11b15) "5 failed, 77 passed" lỗi invalid_step_deadline; cây hiện tại 10 failed/72 passed, cùng dạng lỗi thời gian; preflight 4/4 và viewport_scan 7/7 pass khi chạy riêng; agent_loop chạy riêng 1 passed. QA tự ghi hạn chế (10 vs 5). Chấp nhận: code Playwright không đổi, phía dispatch/outbox không có fail.
 - g00 exit 0, g01 exit 0; ac4/ac8a/8b/8c/ac10 trong summary.txt đều fail=0.
3. docker ps (chỉ đọc): stack auto-at-ui (job-worker, control-plane, ...) là stack chuẩn, không có container temporal. Còn `agent-task-fixture-postgres` (postgres:17-alpine, tạo 2026-12-19T17:50Z) là fixture QA; qa-r1.md ghi phiên chính tự dọn. Không dừng gì.

OPTIONAL:
- Phiên chính dọn agent-task-fixture-postgres + proxy 55800 sau khi chốt; bỏ TEMPORAL_* khỏi .env, xoá image auto-at-ui-temporal-worker cũ; commit thay đổi.
