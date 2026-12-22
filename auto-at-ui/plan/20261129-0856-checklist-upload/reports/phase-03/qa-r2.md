STATUS: PASS

QA VERDICT: PASS

# Phase 3 — QA r2

Chi tiết: mục "Vòng r2" trong `plan/20261129-0856-checklist-upload/qa/phase-03/test-report.md`. Đầu ra thô: `qa-r2-checklist-db.txt`, `qa-r2-targeted.txt`, `qa-r2-regress-db.txt`, `qa-r2-nodb.txt`, `qa-r2-ruff.txt`, `qa-r2-stack.txt` (cùng thư mục).

Môi trường: PostgreSQL tạm `qa2-p3-pg` cổng 55794 (cổng 55437 bị Windows loại trừ, kết nối không tới được; lần chạy đầu toàn skip nên bỏ). Đã xoá container (0 `qa2*`). `CODEX_BRIDGE_ENABLED=false`.

## Ba FAIL r1
- (a) Khoá song song: `test_qa_the_checklist_lock_returns_the_row_as_locked_not_as_first_loaded` và `test_qa_concurrent_requests_queue_exactly_one_set_of_batches` PASS. Ca mới `test_qa_r2_an_edit_racing_a_run_started_after_the_first_read_conflicts`: lần đọc đầu thấy `analyzed`, một request khác chuyển `running` trước khoá → `edit_rows` trả 409 `checklist_running`, plan và plan_hash không đổi. PASS.
- (b) `accept_text_transfer`: 5 ca QA (`"true"`, `"yes"`, 1, `"1"`, `"on"`) PASS. Dev bổ sung `[true]`, `{"a":1}` đã nằm trong bộ chạy.
- (c) `tests/test_codex_bridge_benchmark.py` PASS; `git diff benchmark/vision/codex/manifest.json` chỉ một dòng sha256 (`codex_bridge.py`).

## Kết quả chạy (output thật)
```
tests/test_checklist_*.py + test_codex_bridge_benchmark.py, có DB: 316 passed, 5 skipped, 2 xfailed in 156.88s
tests/test_checklist_phase3_qa.py (sau khi thêm ca r2), có DB:      47 passed, 2 xfailed in 42.06s
tests/test_checklist_*.py, không DB:                                166 passed, 146 skipped, 2 xfailed in 302.72s
-k "bridge or generation or outbox or claude or codex", có DB:      572 passed, 33 skipped, 2911 deselected in 276.06s
ruff: 11 lỗi = accuracy/run.py:292 + 10 ở dump_xlsx.py (sẵn có); 0 lỗi ở file phase 3/QA
hgraph check: ✔ Không có vấn đề; hgraph check --changed: chỉ uncovered-changed (file checklist chờ graph phase 11 + false positive tracked chưa commit, đã biết)
```

## Stack local (đã rebuild r3)
Checklist `0701615a-c25b-4a0c-bad7-c70344102e1f` (state `parsed`, có sẵn). POST `/api/v1/checklists/{id}/analysis` với `accept_text_transfer` = `"yes"`, `"true"`, 1, `"1"`, `"on"`, `[true]`, `{"a":1}` → cả 7 đều 422 `{"detail":{"code":"transfer_not_acknowledged"}}`; checklist vẫn `parsed`; không gửi lô nào tới model.

## Chưa test được / lưu ý
- Ca r2 mới chưa chạy trên code trước sửa (QA không đổi code sản phẩm); cùng cơ chế với ca khoá tất định đã đỏ ở r1.
- 2 xfail từ khoá không dấu: nợ đã ghi, không tính.
- Lệnh `hgraph check --changed` vẫn báo `uncovered-changed` như r1/r3 (đã chấp nhận ở phase 1: graph checklist lập ở phase 11).
- Mã consent còn lại trên stack và các state sau `analyzed`: như r1 (phủ bằng test DB).
- Stress test: không cần thêm (lý do như r1).

Tài liệu: `qa/phase-03/test-report.md` (mục Vòng r2), `tests/test_checklist_phase3_qa.py` (thêm 1 ca r2; 49 ca).
