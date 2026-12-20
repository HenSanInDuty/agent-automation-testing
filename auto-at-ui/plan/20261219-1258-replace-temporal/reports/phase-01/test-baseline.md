# Baseline test (trước phase 1, cây sạch `fc11b15`, stack Temporal đang chạy)

Phạm vi: 128 file test trong `test-baseline-files.txt` = test của `hgraph impact` cho `config.py`, `application/runs.py`, `infrastructure/persistence/repositories.py` (125, bỏ `tests/fixtures/codex_bridge_mount_probe.py` không phải test) + các file ở mục 2f của khảo sát và 4 file plan chỉ định. Chạy 2026-12-19, 4 nhóm song song trên host:

`CODEX_BRIDGE_ENABLED=false PYTHONPATH=<scratchpad> uv run pytest --basetemp=.pytest-artifacts/<mới> -p no:cacheprovider -p pgredirect -rs -q <file...>`

## Postgres fixture trên máy này (quan trọng cho agent và QA)
- Cổng 55437 nằm trong dải loại trừ của Windows (`netsh int ipv4 show excludedportrange protocol=tcp`: 55358-55457) và Kiri không chuyển tiếp cổng mới ra host. Không có `skipped` nào do fixture nếu làm đúng như dưới.
- Phiên chính chạy container `agent-task-fixture-postgres` **không publish cổng** và một proxy host `pgproxy.py` (cổng 55800 → `docker exec nc`), cộng plugin `pgredirect.py` đổi `:55437/` thành `:55800/` trong `sqlalchemy.create_engine`. Cả hai nằm ngoài repo (bản sao: `pgproxy.py.txt`, `pgredirect.py.txt` cạnh file này; bản chạy ở scratchpad của phiên). Agent chỉ cần thêm `-p pgredirect` và `PYTHONPATH=C:/Users/hen/AppData/Local/Temp/claude/s/395320579562/scratchpad`.
- Nếu proxy chết thì DB test bị skip (kiểm: `-rs` hiện "isolated PostgreSQL fixture unavailable"). Phiên chính bật lại.

## Kết quả
| Nhóm | Kết quả |
|---|---|
| 00 | 1116 passed, 15 skipped, 2 xfailed |
| 01 | 795 passed, 21 skipped, 2 xfailed |
| 02 | 657 passed, 1 failed, 5 skipped |
| 03 | 558 passed, 0 skipped |

Cách đọc chính xác từng nhóm nằm ở `out-*.txt` của phiên (không lưu). Tổng skip và nguồn skip: bảng dưới.

**1 fail, không do plan:** `tests/test_vision_agent_loop.py::test_twenty_calls_of_ten_actions_run_inside_the_worker_budget_then_stop` fail khi chạy song song 4 nhóm (`unavailable` thay vì `completed`, "outcome could not be proven"), **pass khi chạy riêng** (59 s). Coi là flake theo tải; khi chạy lại ở phase 7 chạy riêng nếu nó fail.

## Test bị skip ở baseline (node id theo file:dòng) — danh sách cho AC 12
Mọi skip dưới đây có sẵn từ trước, không do plan, và AC 12 cho phép đúng các dòng này:

| File:dòng | Lý do |
|---|---|
| tests/test_agent_loop_bridge.py:363,376,388,401 (10 test) | bridge process chỉ chạy trong container Linux |
| tests/test_agent_loop_bridge_qa.py:264,278 (3) | như trên |
| tests/test_checklist_bridge.py:346 (1) | `claude -p` chỉ có trên Linux |
| tests/test_checklist_xlsx.py:430 (1) | `CHECKLIST_SAMPLE_XLSX` chưa đặt |
| tests/test_codex_bridge_benchmark.py:59, :145 (x2) (3) | "run in offline harness image" (3 node đã biết) |
| tests/test_codex_bridge_process.py:76,129,154 (16) | bridge process chỉ chạy trong container Linux |
| tests/test_codex_bridge_service.py:210 (1) | Linux Compose flock |
| tests/test_codex_bridge_spool.py:240 (1) | symlink adversary chỉ kiểm trong image Linux |
| tests/test_qa_p3_page_text_snapshot.py:219 (4) | contract từ chối payload trước renderer |
| tests/test_rustfs_read_after_write.py:103 (1) | cần `RUSTFS_STRESS=1` |

**Lưu ý với AC 12 của plan.md:** câu "hiện biết 3" là thiếu. Danh sách thật (trên 128 file) là bảng trên (41 test instance ở 10 file). Không file nào trong số này nằm trong phạm vi sửa của plan trừ `tests/test_codex_bridge_benchmark.py` (đọc `docker-compose.codex.yml`). "skipped = 0" áp dụng cho mọi test còn lại.
