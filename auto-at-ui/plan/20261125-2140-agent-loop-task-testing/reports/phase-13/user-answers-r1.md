# Phase 13 — Quyết định của user (2026-11-27)

## 1. ESCALATE r1 (đường rò `review_context`)
User chọn: **mở rộng phạm vi phase 13**. Được sửa thêm `apps/control-plane/application/reporting_events.py`,
`apps/control-plane/infrastructure/workflows/temporal_worker.py`, `tests/test_reporting_event_processor.py`, chỉ để
`ReportingEventProcessor` đọc test case và truyền `contains_test_values` vào evidence (đề xuất trong `be-developer-r1.md`).

## 2. Chữ sửa ADR-002
User chọn: **duyệt bản PM (`pm-adr002-r1.md`, mục 3 diff) kèm 3 chỉnh sửa**, giữ dòng `- Amended: 2026-11-27 (...)`:

(a) Thay bullet cuối của danh sách "Paths to a model stay closed" (đoạn `run evidence sent to a model excludes the
`playwright-output` excerpt ... and the `worker-result` excerpt as decided in phase 13.`) bằng:

    - run evidence sent to a model carries no excerpts (neither
      `playwright-output`, which prints the `fill` line when a test fails, nor
      `worker-result`), and the approved source is dropped from the report's
      review context.

(b) Trong danh sách "Where the values may appear verbatim", thêm sau dòng `Temporal workflow input and history;`:

    - the HTTP request body sent to the worker during execution (transient,
      not stored);

(c) Ngoài hai chỗ trên, giữ nguyên chữ PM. Không sửa ADR nào khác.
