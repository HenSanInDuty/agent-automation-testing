# Kích thước outbox_events (DB local `auto_at`, 2026-12-19 06:35 UTC)

`SELECT count(*), count(*) FILTER (WHERE published_at IS NULL) FROM outbox_events` → **2485 dòng, 0 chưa publish.**

Theo loại: test.run.requested.v1 1526 · agent.visual_exploration.requested.v1 701 · agent.run_report.requested.v1 159 · agent.triage.requested.v1 41 · agent.checklist_analysis.requested.v1 40 · agent.test_generation.requested.v1 16 · test.run.cancelled.v1 2.

Kết luận: rất xa ngưỡng 1 triệu dòng → `CREATE INDEX` thường trong transaction alembic, không cần `CONCURRENTLY`.

Run đang `queued` trên DB local: **7** (test_runs: passed 1199, failed 276, errored 43, cancelled 2, queued 7). Đây là các run phase 4 phải xử lý bằng câu UPDATE đặt lại `published_at` (xem plan.md "Điểm dừng").
