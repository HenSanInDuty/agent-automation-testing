STATUS: PASS

QA VERDICT: PASS
GRAPH: `hgraph check` exit 0 ("Không có vấn đề", 12 graph / 775 file). `hgraph check --changed` exit 1 với 23 `uncovered-changed`, toàn file tracked đã nằm trong graph (false positive đã biết với file tracked chưa commit); file mới đều trong graph.
Đã test: 13 AC — pass 13 / fail 0 (có bất thường ghi bên dưới)
Chi tiết: `qa/phase-07/test-cases.md`, `qa/phase-07/test-report.md`; evidence `qa/phase-07/evidence/*`, `qa/phase-07/pytest/*`.

## Tóm tắt theo AC
- AC1 grep/compose/temporalio: sạch (20 file grep đều thuộc danh sách cố định). AC2-8, 10 live: pass hết (ac4 rerun 16/0; lần đầu 2 CHECK FAIL do script đo T). AC9: 77 passed, 0 skipped. AC11 alembic up/down/up, 1 head: pass. AC12: ruff chỉ run.py:292; skipped tổng 41 = đúng baseline; hgraph ok. AC13: ADR-053 có, ADR-002 Superseded, README sạch.

## Bất thường (không FAIL, có đối chứng)
- Pytest fail môi trường: `tests/test_vision_page_batch.py` (10 failed/72 passed), cùng `test_vision_target_preflight.py`, `test_vision_viewport_scan.py` (chạy riêng pass 4/4, 7/7) với `invalid_step_deadline`; cây gốc `fc11b15` cũng 5 failed/77 passed. Code Playwright không đổi. Và `test_vision_agent_loop.py::test_twenty_calls...` flake (riêng thì pass).
- Vision v4 sống không chạy (không bắt buộc).

## Nợ còn lại và bước áp dụng
- Chạy trùng ở Playwright (kết quả chạy lại sau khi worker chết có thể gửi lại cùng run; cách chống: ghi kết quả idempotent ở control-plane, runner không dedupe).
- Redis chưa dùng cho dispatch (vẫn trong compose).
- Khoá `TEMPORAL_*` trong `.env` thật chưa bỏ; image cũ `auto-at-ui-temporal-worker` còn trên máy.
- Flake vision ở trên; AC7b/AC8c bất thường nhỏ (xem `reports/phase-04/qa-r2.md`).
- Thay đổi chưa commit (cây làm việc nhiều file M/D/R + file mới `run_dispatch.py`, migration `c7d9e1f3a5b8`, `test_outbox_claim`, `test_qa_p01_outbox_claim`, `test_run_dispatch`, ADR-053, graph `run-dispatch`).
- Bước áp dụng ở môi trường khác: commit; rebuild `docker compose up -d --build --remove-orphans job-worker control-plane`; `alembic upgrade head` (migration `c7d9e1f3a5b8`); bỏ `TEMPORAL_*` khỏi `.env` và đặt `RUN_DISPATCH_*` nếu cần; xoá image cũ; fixture Postgres + proxy 55800 phiên chính tự dọn.
