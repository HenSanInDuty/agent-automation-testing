STATUS: PASS (hành vi) — cổng `hgraph check --changed` còn một lệnh cho phiên chính, xem dưới

QA VERDICT: PASS
GRAPH: `hgraph check --changed` exit 1: `uncovered-changed` cho ports.py/runs.py/models.py/repositories.py (4 false positive đã biết khi cây chưa commit; `hgraph check` không `--changed` exit 0 "Không có vấn đề") và `tests/test_qa_p01_outbox_claim.py` (file QA mới, thật). Lệnh phải chạy: `hgraph add vision-exploration tests/test_qa_p01_outbox_claim.py` (trong `auto-at-ui/`), rồi `hgraph check`.
Đã test: 467 test instance (QA 38, DEV 39, 36 bốn file yêu cầu, 151 + 203 hồi quy DB) — pass 467 / fail 0 / skipped 0
FAIL: không có
Chưa test được:
- 128 file baseline đầy đủ — thời gian; chạy 31 file chạm outbox/TestRun/repositories; phase 7 chạy hết
- đường chính end-to-end (API, Playwright worker, activity event) — phase 1 chưa nối process (AC 2-8, phase 3-4)
- docker/rebuild/EXPLAIN trên DB `auto_at` thật — QA không có docker và không được đụng DB thật
Tài liệu:
- `plan/20261219-1258-replace-temporal/qa/phase-01/test-cases.md`
- `plan/20261219-1258-replace-temporal/qa/phase-01/test-report.md` (đủ output, mục 2, 3, 5, 6)
- `tests/test_qa_p01_outbox_claim.py`

## Tóm tắt kiểm chứng
- Claim FIFO, tie-break theo id, chỉ nhận requested, lease sống/hết hạn nhận lại, biên chính xác (`lease == now` chưa nhận, `next_attempt_at == now` nhận), lease 0 giây, worker id 100/101 ký tự và tiếng Việt có dấu.
- AC 9: 60 vòng hai claimer, 25 vòng bốn claimer/ba event (DEV); thêm 40 vòng tranh lease hết hạn (đúng một chủ mới, `attempts = 2`), xả hàng đợi 40 event bằng 6 thread (mỗi event đúng một lần, `sum(attempts)=40`, mỗi thread thấy event cũ trước), `complete` của chủ cũ đua với claim của worker mới.
- `renew_lease`/`complete`/`release_for_retry` không đụng dòng của worker khác (cả ba thao tác, hai event, bảy loại lane khác); `last_error` từ chối 8 dạng chuỗi không phải tên lớp.
- `list_unpublished`: không trả requested ở mọi trạng thái; trả đủ 7 loại khác kể cả dòng mang cột claim; `LIMIT` chỉ đếm dòng không phải requested; `mark_published` và `get_by_idempotency_key` không đổi.
- `fail_dispatch`: `errored` + activity event `dispatch/errored` có `reason_code`, `result` NULL, idempotent, từ chối run đã kết thúc (kể cả `errored` do runner), version lệch, hai worker đồng thời (đúng một thắng, đúng một event), race với `cancel` hai chiều, rollback nguyên tử.
- Migration (CLI, DB tạm `p1_alembic_qa1`, đã drop): `heads` 1 dòng; `upgrade head` → `downgrade e2a4c6d8f0b1` → `upgrade head` đều exit 0, `current` đúng; dữ liệu legacy 80 dòng giữ nguyên và 50 dòng chưa published claim được sau migrate; model và schema khớp (`compare_metadata`, có đối chứng âm).
- Chạy lặp bộ QA 5 lần: 38/38 mỗi lần, không flaky. `ruff check` sạch trên file mới và `apps migrations`.
- `tests/test_run_routes.py::test_create_run_commits_run_audit_and_outbox_atomically` (developer báo fail do DB local chưa migrate) pass sau khi phiên chính migrate.

## Ghi chú không chặn (chi tiết ở `test-report.md` mục 6)
1. Quyền sở hữu không kiểm hạn lease (khác chữ "hết hạn" của phase file); an toàn vì claim mới đổi `claimed_by` nguyên tử; developer đã ghi và có test.
2. `fail_dispatch` idempotent chỉ nhìn trạng thái run trong bộ nhớ; phase 2 phải đọc lại run ngay trước khi gọi.
3. `ruff format --check tests/test_outbox_claim.py` báo chưa format (file của developer; `ruff check` sạch).

## Dọn dẹp
Không mở server/process nền. DB tạm `p1_alembic_qa1` đã drop ("drop p1_alembic_qa1 ok"); DB `vision_trace_*` do fixture tự drop. Hai task nền do harness tự chuyển (pytest nhóm C) đã kết thúc exit 0. Không sửa file sản phẩm; file duy nhất thêm: `tests/test_qa_p01_outbox_claim.py`.
