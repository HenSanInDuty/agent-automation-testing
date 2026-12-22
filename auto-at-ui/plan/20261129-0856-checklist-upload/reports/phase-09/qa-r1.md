STATUS: PASS

QA VERDICT: PASS

Phase 9 (dòng agent), QA r1. Bản đầy đủ: `plan/20261129-0856-checklist-upload/qa/phase-09/test-report.md` và `test-cases.md`.

GRAPH: `hgraph check --changed` chỉ báo `uncovered-changed` (file checklist mọi phase, gồm `application/checklist_agent_rows.py`); không drift/stale. Plan hoãn graph checklist tới phase 11 (giống phase 8); leader quyết nếu coi là chặn.

Đã test: 9 ca stack (A1–A9) + 7 ca biên/lỗi/đối chứng (B1–B7) + 48 ca pytest có DB (40 của developer + 8 QA, 0 skip) + hồi quy 682 pass — pass tất cả; 1 FAIL môi trường (`test_checklist_bridge.py::test_a_real_claude_process_returns_a_checklist_answer_without_the_vision_log_fields`: container pytest không có CLI `claude`).

Số đo chính (stack thật, 3 checklist, 8 phiên agent):
- Không chồng thời gian: `overlaps: none` ở cả 3 lần (khoảng cách 0,13–5 s), bảng thời điểm từng phiên ở `test-cases.md`.
- Dòng agent desktop = `agent_advisory` (`achieved`) hoặc `error`; mobile = `manual`.
- `counts.pass` 3 = dashboard "3 of 12 cells passed. Agent suggestions are not counted." = 3 chữ "Đạt" ở xlsx; checklist chỉ agent: "0 of 6".
- `done` chỉ sau khi phiên cuối kết thúc; link `/agent?vision=` mở được.
- Trước duyệt: 409, số phiên không đổi; POST lại: không phiên trùng.

Quan sát cần leader quyết (không FAIL):
- OBS-3: phiên agent chạy cùng run check hay `unavailable` (3/5): worker Playwright 1 GiB/shm 64 MiB, `browserType.launch` lỗi ở `session_open`; không có run check thì 6/6 `completed`. Cùng gốc với F-W1 (phase 8). Cần xử lý trước phase 12.
- OBS-1: dòng agent `unavailable` không chạy lại được trong cùng quyết định duyệt ("Run failed batches again" 409 `no_failed_batches` khi batch check đều đạt).
- OBS-2: phiên bắt đầu không theo thứ tự `row_no` (không trái hợp đồng).

Chưa test được: `not_achieved`/`blocked`/`inconclusive`, `rate_limited`, cờ/policy/bridge tắt trên stack (phủ bằng unit); cookie đăng nhập thật; nhiều replica `temporal-worker`. Stress test: không cần (không vòng lặp tập lớn, không query không index, không đổi transaction/lock).

Tài liệu: `qa/phase-09/{test-cases.md,test-report.md,hgraph.txt,intervals-run*.txt}`, ảnh 1280x720 và xlsx cùng thư mục; automation `tests/test_checklist_phase9_qa.py`; script tạm `.pytest-artifacts/phase-09/`. Dọn: `q9-pg`, `q9-pytest` đã xoá; không tiến trình nền.
