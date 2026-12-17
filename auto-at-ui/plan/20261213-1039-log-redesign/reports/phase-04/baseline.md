# Phase 4 baseline (từ dữ liệu có sẵn, KHÔNG chạy run_task_stability)

Nguồn: SELECT trên Postgres của stack đang chạy (`docker exec auto-at-ui-postgres-1 psql -U auto_at -d auto_at`), 7 ngày gần nhất, `activity_events` có `visual_exploration_session_id`. Không phân biệt được phiên task-ui nên lấy toàn bộ 7 ngày. Chỉ đọc.

Lệnh chính: group theo `visual_exploration_session_id`; "origin.observed gộp" ước lượng = số giây khác nhau (`date_trunc('second', occurred_at)`) có `origin.observed` trong mỗi phiên (mỗi lần `capture()` ghi N dòng gần như cùng lúc → 1 dòng).

## Số dòng theo stage (234 phiên, 7 258 dòng)

| stage | dòng |
|---|---|
| origin.observed | 2139 |
| codex.started / validating / queued / completed | 526 / 526 / 526 / 524 |
| operation.executing | 491 |
| operation.prepared | 491 |
| operation.completed | 478 |
| agent.step | 451 |
| queued | 234 |
| started | 234 |
| completed | 218 |
| edge.proposed | 151 |
| locator.verified | 151 |
| codex.image_requested | 73 |
| unavailable | 16 |
| operation.failed / rejected | 13 / 12 |
| codex.failed | 2 |
| origin.observation_unavailable | 2 |

## Kết quả

- Trung vị dòng mỗi phiên hiện nay: 31. Sau thay đổi (ước lượng): 17.
- Dòng thuộc 5 stage bỏ (operation.prepared, operation.executing, edge.proposed, locator.verified, state.restore_started): 1 284.
- origin.observed: 2 139 dòng gộp thành khoảng 357 lần capture: giảm 1 782.
- **Mức giảm kỳ vọng** = (1 284 + 1 782) / 7 258 = **42,2%** (>= 25%, cổng qua).
- Lưu ý: bốn stage `codex.*` (2 104 dòng) không nằm trong tập bỏ của phase này; mức giảm tính chỉ từ phạm vi phase 4.
- Số audit `vision.operation_frame_read`: không đo được theo thời gian (bảng `audit_events` không có cột `created_at`); số liệu toàn bộ đã có trong phase file (6 039 / 9 937).
