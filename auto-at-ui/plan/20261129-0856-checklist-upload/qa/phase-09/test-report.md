STATUS: PASS

# Phase 9 — test report (QA r1)

QA VERDICT: PASS

Điều cần leader biết: (1) cổng graph báo `uncovered-changed` cho file checklist (kể cả `application/checklist_agent_rows.py`), plan hoãn lập graph tới phase 11 như ở phase 8; (2) ba quan sát OBS-1..3 ở `test-cases.md`, đáng chú ý nhất là OBS-3 (phiên agent chạy cùng run check hay `unavailable` do worker Playwright không mở được trình duyệt, 3/5).

## Môi trường
Windows 11, node v24.12, chromium Playwright. Stack local do phiên chính dựng lại với mã phase 9 (control-plane, temporal-worker; không rebuild/restart bởi QA). Dashboard :3000, API :7000, `playwright-worker`, `claude-bridge`, `task-target` trong mạng docker; fixture `http://task-target:7300/checklist`, không chạm mongchiton.vn hay origin ngoài. Auth header local (`demo-tenant`, `tenant_admin`), uploader `qa-p9-uploader`, người duyệt `qa-p9-reviewer`. Bridge Claude hoạt động (phân tích 3 lần OK, không gặp `bridge_model_unavailable`). Test DB: `postgres:17-alpine` tạm (`q9-pg`, cổng 55437) + container pytest `q9-pytest` (image `auto-at-ui-control-plane`, venv `uv sync --frozen --group dev`); đã xoá cả hai (`docker ps -a --filter name=q9-` = 0). Không `git add/commit/stash`.

## Kết quả (bằng chứng thật)
- `tests/test_checklist_agent_rows.py`: `40 passed` (0 skip). Thêm `tests/test_checklist_phase9_qa.py`: `8 passed`; chạy chung: `48 passed, 1 warning in 88.74s`.
- Hồi quy `tests/test_checklist_*.py` + `tests/test_vision_provider_submission.py` (không kể file phase 9): `3 failed, 680 passed, 4 skipped, 2 xfailed in 321.05s`. 2 fail migration do QA chạy sai cwd (không có `alembic.ini`), tạo liên kết rồi chạy lại: `2 passed`. 1 fail còn lại `test_checklist_bridge.py::test_a_real_claude_process_returns_a_checklist_answer_without_the_vision_log_fields` (`bridge_malformed_output`, container không có CLI `claude`; trùng báo cáo developer, không liên quan phase 9). 4 skip: `test_checklist_fixture.py:156,174,188` ("node is not installed"), `test_checklist_xlsx.py:430` (`CHECKLIST_SAMPLE_XLSX` chưa đặt); không skip nào là skip DB.
- `ruff check tests/test_checklist_phase9_qa.py`: All checks passed (file developer cũng sạch).
- Stack: ba checklist, 8 phiên agent + 3 phiên đối chứng. Bảng khoảng thời gian từng phiên và `overlaps: none` ở cả ba lần: `test-cases.md` mục A, `intervals-run{1,2,3}.txt`.

Tóm tắt acceptance 7 trên stack:
1. Chỉ desktop: 8/8 ô mobile của dòng agent là `manual` `agent_desktop_only`.
2. `agent_advisory` với `assessment_status` (`achieved` thấy ở 5 phiên; `not_achieved`/`blocked`/`inconclusive` phủ bằng unit vì agent trên fixture không sinh ra), không ô nào `pass`/`fail`; phiên hỏng -> `error`.
3. Không cộng vào số đạt: `counts.pass` 3 = dashboard "3 of 12 cells passed. Agent suggestions are not counted." = 3 chữ "Đạt" ở xlsx; R3 toàn agent: "0 of 6 cells passed".
4. Không chồng thời gian: xem bảng; khoảng cách giữa hai phiên liên tiếp từ 0,13 s tới 5 s. Phiên hỏng không có operation nào (chết ở `session_open`), nên "operation đầu/cuối" chỉ đo được cho phiên thành công; mốc `started` và kết thúc vẫn không chồng.
5. `hold_done`: `running` suốt lúc còn phiên, `done` sau khi phiên cuối kết thúc (R1: phiên cuối kết thúc 19:21:30, `done` 19:21:39; R3: tương tự).
6. Link "Agent suggestion" mở `/agent?vision={id}`; ảnh `r1-agent-session.png`, `r3-agent-session.png`.
7. Trước duyệt: `POST /runs` 409 `plan_changed`, số phiên không đổi.

Ảnh dashboard 1280x720: `r1-done-top.png`, `r1-matrix.png`, `r3-done-top.png`, `r3-matrix.png`, và hai ảnh trang phiên; bản xuất `r1-export.xlsx`, `r3-export.xlsx`.

## Cổng graph
`hgraph check --changed` (đầy đủ ở `hgraph.txt`): chỉ `✖ [uncovered-changed]` (131 file đổi, trong đó file checklist mọi phase gồm `apps/control-plane/application/checklist_agent_rows.py`); không `drift`, không `stale-file`. Developer đã nêu graph checklist do phase 11 lập; giống phase 8. Theo quy tắc cổng cuối đây là điều kiện phase 11 phải đóng; leader quyết nếu muốn coi là chặn phase 9.

## Phát hiện (không FAIL, cần leader quyết)
- OBS-3 (quan trọng nhất): trên stack, khi phiên agent và run check cùng chạy, log `playwright-worker`: `vision.request_rejected` ở `session_open`, `error_origin: browserType.launch` (worker bị đặt 1 GiB bộ nhớ, shm 64 MiB); sau đó phiên `unavailable` (`step_timeout` hay `visual_exploration_unavailable`). R1 1/2 phiên hỏng, R2 2/3 hỏng; R3 (không run check) và đối chứng 3 phiên Vision thường: 6/6 `completed`. Mã phase 9 xử lý đúng (ô `error` có lý do, checklist vẫn kết thúc), nhưng với sheet Home thật có nhiều dòng agent cạnh run check thì nhiều dòng agent sẽ ra `error`. Cùng nguyên nhân với F-W1 của phase 8 (`run_errored` chập chờn). Đề nghị phase 12 xử lý trước khi chạy mongchiton.vn (tăng tài nguyên worker hoặc tuần tự hoá agent với run check); phase 9 không sửa được trong phạm vi.
- OBS-1: dòng agent đã `unavailable` không có đường chạy lại trong cùng một quyết định duyệt (khoá `checklist-agent:{approval}:{row}`; "Run failed batches again" bị 409 `no_failed_batches` khi mọi batch check đã đạt). Test `test_q1_...` ghi lại hành vi này. Nên chốt hành vi mong muốn (phase 12/dashboard) hoặc ghi vào tài liệu.
- OBS-2: phiên không bắt đầu theo `row_no` (xem bảng); không trái hợp đồng.
- Mã `agent_queued`, `rate_limited` hiển thị mã thô ở dashboard (developer đã nêu). Nhãn lỗi trên dashboard cho phiên hỏng ("session unavailable") đọc được.
- Ghi chú sạch: QA vô tình tạo thư mục `C:/` trong repo (đường dẫn venv bị Git Bash đổi) và đã xoá; `git status` không có file lạ ngoài file của plan.

## Chưa test được và vì sao
- `not_achieved` / `blocked` / `inconclusive` trên stack: agent trên fixture chỉ ra `achieved`; phủ bằng 4 unit parametrize.
- Hạn mức `rate_limited` và hạn mức `max_requests_per_minute` trên stack: không đặt policy; phủ bằng unit.
- Phiên cookie đăng nhập thật (dùng header local, giống phase 8).
- Dòng agent bị tắt cờ / policy / bridge offline trên stack: không đổi cấu hình dùng chung; phủ bằng 5 unit parametrize.
- "Operation đầu/cuối" của phiên `unavailable`: không có operation (xem trên).
- Nhiều replica `temporal-worker` (điều kiện tuần tự của developer): chỉ có một bản sao trên stack; không thử chạy hai bản.
- Stress test: không cần — không vòng lặp trên tập lớn, không query không index, không đổi transaction/lock; tải mỗi `POST /runs` bị chặn bởi hạn mức đã có unit.

## Tài liệu
`qa/phase-09/test-cases.md`, file này, `hgraph.txt`, `intervals-run{1,2,3}.txt`, ảnh và xlsx cùng thư mục. Automation: `tests/test_checklist_phase9_qa.py` (8 ca). Script tạm: `.pytest-artifacts/phase-09/{api.py,create.mjs,ui.mjs,control.py,replay.py,timing.py,intervals.py,make_workbook.py,state*.json}`.
