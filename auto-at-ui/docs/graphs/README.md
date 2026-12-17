# docs/graphs — bản đồ quan hệ file

Mỗi file dưới đây là **một chức năng lớn**: danh sách file ảnh hưởng lẫn nhau, ranh giới blast radius, và sơ đồ.
File này do `hgraph` tự sinh — đừng sửa tay.

> Trước khi code: `hgraph brief <file...>` · Sau khi thêm file: `hgraph add <slug> <file...>` · Kiểm tra: `hgraph check --changed`

| Graph | Chức năng | Owner | Số file | Cập nhật |
|---|---|---|---|---|
| [`agent-task-draft`](agent-task-draft.md) | Bản nháp test Playwright từ phiên agent-loop (ADR-047) | be | 38 | 2026-12-12 |
| [`checklist-dashboard`](checklist-dashboard.md) | Dashboard chạy test theo checklist xlsx/csv: tải lên, map cột, xem bảng, duyệt, kết quả (ADR-049) | fe | 58 | 2026-12-02 |
| [`checklist-upload`](checklist-upload.md) | Chạy test theo checklist xlsx/csv: tải lên, phân tích bằng Claude, duyệt, chạy, xuất (ADR-049) | be | 130 | 2026-11-30 |
| [`codex-bridge`](codex-bridge.md) | Bridge Codex/Claude local | be | 37 | 2026-12-07 |
| [`playwright-vision-worker`](playwright-vision-worker.md) | Worker Playwright Vision | be | 52 | 2026-12-12 |
| [`task-ui-stability`](task-ui-stability.md) | Fixture task-ui và bộ đo ổn định agent loop theo task (ADR-046) | be | 6 | 2026-11-29 |
| [`vision-accuracy-harness`](vision-accuracy-harness.md) | Harness chấm điểm benchmark độ chính xác Vision (collect, ground, evaluate) | be | 7 | 2026-11-21 |
| [`vision-agent-loop`](vision-agent-loop.md) | Vòng agent loop Vision | be | 35 | 2026-11-28 |
| [`vision-dashboard`](vision-dashboard.md) | Dashboard Vision | fe | 42 | 2026-12-12 |
| [`vision-exploration`](vision-exploration.md) | Khám phá Vision (control-plane) | be | 69 | 2026-11-30 |
