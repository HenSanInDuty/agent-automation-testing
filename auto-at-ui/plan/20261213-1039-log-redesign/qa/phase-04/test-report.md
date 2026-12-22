# Phase 4 — test report (QA r1)

QA VERDICT: PASS (15 case: 14 pass, 0 fail, 1 không đo live — TC-10)

Môi trường: stack local đã rebuild control-plane + temporal-worker (13:49Z), compose 4 file + `--profile claude`, auth header local `demo-tenant`; bridge `claude_cli` còn hoạt động (4 phiên agent_loop thật chạy xong `achieved`). Chỉ project "Task UI fixture" và fixture `task-target:7300`; không chạm mongchiton / app khác.

## Kết quả theo mục QA của phase
1. Chạy lại bước 0 (`--repeat 3`, `--out .pytest-artifacts/task-stability/log-redesign-after`): 3 phiên x 21 dòng; trung vị 31 -> 21 = giảm 32,3% (>= 25%); 0 dòng thuộc 5 stage đã bỏ. Hạn chế: nền "before" là 1 phiên cũ cùng task (`0013dff4…`, 31 dòng) cộng nền 7 ngày của baseline.md (median 31); không chạy được 3 phiên trước khi sửa vì stack đã rebuild. Fixture không phát `origin.observed`, nên phần gộp origin không góp vào mức giảm đo được (21 = 31 − 10: 3 prepared + 3 executing + 2 edge + 2 locator).
2. Hai luồng SSE đồng thời trong lúc phiên chạy: mỗi luồng 21 id, mỗi id đúng một lần, tập bằng DB (`.pytest-artifacts/log-redesign-p4/live.json`).
3. 5 frame tải 200; `audit_events` `vision.operation_frame_read` 6039 -> 6039.
4. Hai phiên cũ: API activities 200, 31 dòng, gồm cả stage đã bỏ; `?after=` trả 26 dòng mới hơn mốc.
5. `docker logs`: mỗi phiên QA đúng một `vision.session.started` và một `vision.session.finished` (5 phiên, 10 dòng).
6. Huỷ giữa lúc đang thao tác: xem dưới.

## Huỷ phiên — timeline và bảng thao tác (cho phase 5)
Cách huỷ: không có route huỷ vision qua HTTP; QA đặt `visual_exploration_sessions.state='cancelled'` cho phiên `653fdb83-991b-47ff-8a42-4af9d05fcd86` đúng lúc `visual_operations` có `1:executing` (13:55:12Z). Đây là mô phỏng bằng DB, chưa chắc giống huỷ thật qua UI nếu sau này có.

| Thành phần | Thấy gì |
|---|---|
| `…/activities` | `queued` 13:55:11.58, `started` 11.93, `operation.completed` 14.28 (`duration_ms` 1375, operation_sequence 1), `unavailable` 14.32 (`reason_code=policy_disabled`). Không có `operation.prepared` / `operation.executing`. |
| `…/explorations/{id}` | state `cancelled`, `safe_failure_reason=policy_disabled`. |
| `…/trace` items (bảng thao tác) | 1 thao tác `setup` / `navigate`, `completed` (có `started_at`, `ended_at`); thao tác đang `executing` lúc huỷ vẫn chạy xong (1:executing -> 1:completed trong DB) và không có thao tác thứ 2. |
| `…/result` | `exploration_state=cancelled`, `completion_reason=policy_disabled`, `counts.operations=1 completed=1 executing=0`. |
| `…/actions` | `[]` (không có action đề xuất). |
| log worker | `vision.session.finished state=cancelled reason_code=policy_disabled duration_ms=2740 operation_count=1`. |

Cho phase 5: (a) timeline vừa có dòng `unavailable` vừa không có dòng huỷ trong khi state phiên là `cancelled`: trên timeline phiên huỷ trông như "unavailable policy_disabled"; (b) thao tác dở chỉ có dòng kết thúc `operation.completed` sau khi huỷ, trạng thái trung gian (đang chạy) chỉ thấy ở bảng thao tác/trace khi đang chạy; (c) timeline model dashboard `vision-progress-timeline-model.ts` còn tham chiếu 5 stage đã gỡ (dev r2 đã nêu).

## Stress test
Không cần — thay đổi bớt INSERT và đổi truy vấn SSE sang `after` có chỉ mục theo thời gian; không thêm vòng lặp trên tập lớn, job hàng loạt, lock hay transaction mới. Hai viewer đồng thời đã đo.

## Chưa test được / hạn chế
- `origin.observed` dạng gộp (`origins`) không phát sinh trên fixture; chỉ có unit test (test_vision_origins: pass trong 125). Phiên có origin ngoài thật cần site ngoài (không dùng).
- Test cần DB (`test_vision_results`, `test_vision_live_persistence`, ...) không chạy lại ở QA; dùng báo cáo dev r2 (49 passed). Chỉ chạy lại nhóm không cần DB: 125 passed.
- Toàn bộ `uv run pytest` không chạy (> 40 phút).
- Nền "trước khi sửa" 3 phiên: không thực hiện được (xem TC-02); dùng 1 phiên + nền 7 ngày.
- Phiên đang chạy dở lúc rebuild (trộn `origin.observed` cũ/mới): không dựng lại; phase 5.
- Người không có quyền đọc frame: chỉ dựa test DB của dev.

## Quan sát ngoài phạm vi
- `artifact.retention.failed` (`AttributeError`) một lần lúc worker khởi động 13:49:44Z, job hàng giờ chưa chạy lại tới lúc kết thúc QA. Không dính vision/activity; nghi liên quan thay đổi `rustfs.py` chưa commit của việc khác. Nên kiểm khi job chạy lần tiếp.
- `hgraph check --changed` exit 1 `uncovered-changed` (230 file tracked chưa commit: false positive đã biết với file sửa chưa commit; phase file dặn không dùng `--changed`). `hgraph check` exit 0 "✔ Không có vấn đề.". Không có file mới được thêm bởi phase này; chỉ file QA mới `tests/live_qa_log_redesign_p4.py` (không thuộc graph).

## Tài liệu và automation
- `plan/20261213-1039-log-redesign/qa/phase-04/test-cases.md`, file này.
- `tests/live_qa_log_redesign_p4.py` (live, cancel). Dữ liệu: `.pytest-artifacts/log-redesign-p4/{live,cancel}.json`, `.pytest-artifacts/task-stability/log-redesign-after/`.
- Dọn dẹp: không còn tiến trình `curl -N`/Python của QA; stack giữ nguyên chạy.
