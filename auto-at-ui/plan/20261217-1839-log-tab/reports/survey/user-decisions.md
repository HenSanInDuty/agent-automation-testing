# Quyết định của user trong lúc lập plan (2026-12-17)

1. Hướng B: tab "Log" trong dashboard, bỏ Grafana. (user: "B")
2. Về nguyên nhân hỏng: "log có thể mất, nhưng khi hỏi runner bị gì thì cần biết nguyên nhân" → chọn: **nguyên nhân lấy từ DB, không từ log** (đã có `visual_exploration_sessions.safe_failure_reason`, dashboard dịch bằng `visionFailureMessage`; `test_runs.result` / `status` cho run).
3. "log thì log vào clickhouse" → chọn: **ClickHouse thay Loki, giữ fluent-bit** (bỏ Loki và Grafana). ClickHouse chưa có trong repo hay trên máy này (không có image/container).
4. Artifact phạm vi cũ (https://claude.ai/artifact/Esv5pGC2V6pZw7YCzUHt7y) CHƯA được duyệt: viết dựa trên Loki, phải sửa lại sau khi khảo sát ClickHouse. Không viết plan.md trước khi user duyệt bản mới.
5. Đính chính của phiên chính: dòng log không mang tenant_id, chỉ một số dòng mang session_id (xem reports/survey/be-developer.md mục 2); "cột tenant/session thật" chỉ có nếu trích id lúc ghi.
