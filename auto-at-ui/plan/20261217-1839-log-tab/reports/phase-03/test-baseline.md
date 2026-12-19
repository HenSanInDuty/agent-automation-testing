# Baseline phase 3 (2026-12-17, phiên chính)

## Môi trường: test cần Postgres bị skip im lặng trên host
- `tests/vision_trace_fixtures.py:25` (và 17 file khác) cứng cổng `127.0.0.1:55437`. Cổng này nằm trong dải loại trừ của Windows (`netsh int ipv4 show excludedportrange protocol=tcp`: 55358-55457), nên container chạy nhưng host không kết nối được: `pytest` skip toàn bộ test DB mà vẫn xanh (đã gặp: lần chạy 68 file đầu tiên hết 1500 giây, đầy dấu `s`).
- Cách chạy được (đã kiểm: `tests/test_agent_task_consistency.py` 24 passed, 0 skipped; không có plugin thì 8 skipped): 
  1. `docker run --rm -d --name agent-task-fixture-postgres -e POSTGRES_PASSWORD=vision-fixture-only -p 127.0.0.1:55900:5432 postgres:17-alpine` (đang chạy; phiên chính dừng khi hết phase 3)
  2. `PYTHONPATH=D:/Person/CaoHoc/KhoaLuanTotNghiep/agent-at/auto-at-ui/plan/20261217-1839-log-tab/qa/tools CODEX_BRIDGE_ENABLED=false uv run pytest -p pgport_rewrite <file test> --basetemp=.pytest-artifacts/<mới> -p no:cacheprovider -q -rs`
  Plugin `qa/tools/pgport_rewrite.py` nằm ngoài code sản phẩm, chỉ đổi 55437 → 55900 trong URL engine và socket connect.

## Baseline
- Dashboard: xem `reports/phase-01/test-baseline.md`.
- `tests/test_observability_compose.py`: 5 passed (trước phase 2), 10 passed (sau phase 2).
- 68 file test của `hgraph impact` (config.py, router.py, repositories.py + `tests/test_codex_bridge_benchmark.py`): danh sách ở `impact-tests.txt`. KHÔNG chạy baseline trọn bộ trước khi dev sửa (cây đang sửa chồng sẽ lẫn, và chạy trọn bộ mất > 25 phút). Thay vào đó: sau khi dev xong, chạy 68 file này một lần; file nào fail thì chạy lại file đó trên HEAD (git worktree) để tách lỗi sẵn có.
