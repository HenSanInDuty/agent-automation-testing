
## 2026-12-20 10:23 · phase 7 · environment
- Quyết định: dừng container fixture agent-task-fixture-postgres; để proxy host cổng 55800 chạy (không biết PID, không kill theo tên).
- Vì sao: fixture QA do phiên trước tạo (reports/phase-07/ops.md); kill tiến trình theo mẫu tên bị cấm.
- Đảo lại bằng cách: docker start agent-task-fixture-postgres.
