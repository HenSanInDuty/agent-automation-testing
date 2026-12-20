---
phase: 6
title: "ADR-053, tài liệu, graph"
status: completed
priority: P2
owner: be-developer
qa: skip
dependencies: [5]
---

## Mục tiêu

Ghi lại quyết định (ADR-053), đánh dấu ADR-002-local-temporal là Superseded, bỏ mọi hướng dẫn dùng Temporal khỏi tài liệu đang dùng, sửa hai chỗ đã duyệt ở `AGENTS.md`, đồng bộ graph. Chỉ tài liệu và graph; không code.

## Database Impact

Không đụng.

## File liên quan

**Tạo**
- `docs/adr/053-postgres-run-dispatch.md` (Context, Decision, Consequences: nghĩa mới của `published_at` cho `test.run.requested.v1`; lease 60/20 s; bảng phân loại lỗi retry/không retry (K3); `errored` + mã lý do (K1); deadline tính từ `requested_at` gồm thời gian chờ slot; nợ đã biết: chạy trùng trên Playwright worker khi nhận lại sau worker chết, Redis chưa dùng, không có trạng thái `running`; Celery đã cân nhắc và loại, kèm lý do)

**Sửa**
- `docs/adr/002-local-temporal-workflow-backend.md` (Status: Superseded by ADR-053; **không xoá** nội dung)
- ADR có nhắc Temporal làm ngữ cảnh lịch sử (`005`, `029`, `038`, `040`, `041`, `044`, `047`, `049`, `051`): chỉ thêm một dòng ghi chú "Temporal đã bị thay, xem ADR-053" ở chỗ nhắc, **không viết lại**
- `README.md` (bảng stack `:27`; `:57-59`, `:68`, `:143`, `:160`, `:304`, `:317`, `:324`, `:365`: lệnh dùng `job-worker`, khoá `RUN_DISPATCH_MAX_CONCURRENT_RUNS`, bỏ Temporal UI cổng 8080)
- `docs/operations.md`, `docs/architecture.md`, `docs/architecture-implementation.md`, `docs/system-flow.md`, `docs/system-flow.html`, `docs/vision-agent-operations.md`, `docs/claude-local-bridge.md`, `docs/codex-local-bridge.md` (mục 2g của khảo sát liệt kê dòng; `codex-local-bridge.md:238` còn LogQL Loki cũ: sửa luôn thành truy vấn ClickHouse nếu rõ ràng, nếu không thì ghi vào báo cáo)
- `docs/graphs/{vision-exploration,checklist-upload,playwright-vision-worker,observability-logs,codex-bridge,vision-agent-loop,agent-task-draft}.md` và `docs/graphs/README.md` (tên service, file đã đổi; do `hgraph sync` sinh, chỉ sửa tay phần mô tả)
- `AGENTS.md` (**chỉ hai chỗ đã duyệt**: `:76` bỏ cụm "managed-vs-self-hosted Temporal deployment"; `:82` sửa câu trạng thái cho đúng hiện trạng: migrations đã có, không còn Temporal) và `docs/code-standards.md` (`:15` bỏ chữ Temporal khỏi bảng mục lục)

**Cấm (không sửa):** `docs/adr/002-generated-test-authority.md`, `plan/**`, `benchmark/**`, `docs/milestone/phase-03-durable-orchestration.md`, `docs/plans/**`, `docs/hoppscotch/*.json` (lịch sử). Mọi dòng khác của `AGENTS.md`.

## Luồng dữ liệu của phase này

Không có.

## Convention áp dụng

`AGENTS.md`: sửa `AGENTS.md` cần user duyệt; user đã duyệt đúng hai chỗ ở `plan.md` mục K5, không hơn. Gặp chỗ thứ ba cần sửa trong `AGENTS.md` → ghi `CONVENTION_CHANGE` vào báo cáo, không tự sửa.

## Graph liên quan

Đọc `docs/graphs/README.md`. Chạy `hgraph sync <slug> --apply` cho từng graph liệt kê ở trên khi import đổi, `hgraph check` exit 0 (không `--changed`); mọi file mới của plan (`git status --short`, mục `??`) phải có trong graph: `docs/adr/053-…` không cần (không phải source), `run_dispatch.py`, `test_run_dispatch.py`, `test_outbox_claim.py`, migration phải có.

## Các bước thực hiện

1. Đọc `reports/phase-0[1-5]/*` để lấy số liệu và quyết định thật (đừng chép từ plan: lấy từ code đã viết, `file:line`).
2. Viết ADR-053 theo mẫu `docs/adr/052-clickhouse-log-store.md` (cùng thư mục).
3. Sửa tài liệu theo danh sách; mỗi file sửa xong chạy `grep -n -i temporal <file>` để chắc chỉ còn chỗ có chủ ý (ADR lịch sử, ghi chú Superseded).
4. Sửa `AGENTS.md` (hai chỗ), `docs/code-standards.md`.
5. `hgraph sync … --apply`, `hgraph check`.
6. Lập danh sách cho phép cho AC 1 ở `reports/phase-06/grep-and-allowlist.md`: chạy `grep -rIl -i temporal` (loại `.git node_modules .venv .next .pytest_cache .pytest-artifacts plan benchmark qa tmp`) và ghi từng file còn lại cùng lý do (ADR lịch sử…). File còn lại ngoài lý do chính đáng thì sửa tiếp.

## Unit test phải viết

Không có. Kiểm tự động bằng `grep` ở bước 6 và `hgraph check`.

## Tiêu chí xong (checklist)

- [ ] ADR-053 tồn tại, nêu đủ các mục ở trên; ADR-002-local-temporal ghi Superseded.
- [ ] `README.md` không còn lệnh hay hướng dẫn nào dùng Temporal hay `temporal-worker`.
- [ ] `reports/phase-06/grep-and-allowlist.md` có danh sách file còn nhắc `temporal`, mỗi file một lý do.
- [ ] `AGENTS.md` chỉ đổi đúng 2 chỗ (`git diff AGENTS.md` chỉ hai hunk).
- [ ] `hgraph check` exit 0.

## Rủi ro & tín hiệu nhận biết hỏng

- Sửa `docs/adr/002-generated-test-authority.md` làm vỡ `tests/test_qa_p13_review_guards.py:422`: không động vào; nếu `grep` thấy chữ Temporal ở đó, đó là lịch sử, ghi vào allowlist.
- Viết lại lịch sử ADR (xoá nội dung cũ) làm mất lý do quyết định: chỉ thêm ghi chú, không xoá.
