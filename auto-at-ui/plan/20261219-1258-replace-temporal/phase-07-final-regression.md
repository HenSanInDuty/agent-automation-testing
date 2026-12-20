---
phase: 7
title: "Hồi quy cuối"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [6]
---

## Mục tiêu

Chứng minh toàn bộ 13 tiêu chí của `plan.md` trên cây cuối cùng, sau khi đổi tên và sửa tài liệu. Phase này không có file sản phẩm mới: `qa` kiểm, `be-developer` chỉ sửa lỗi QA tìm ra (trong vòng review tối đa 2 lần).

## Database Impact

Không đụng. Migration chạy lên/xuống/lên trên DB tạm (AC 11) do phiên chính dựng Postgres fixture.

## File liên quan

**Tạo (báo cáo):** `qa/phase-07/test-cases.md`, `qa/phase-07/test-report.md`, `reports/phase-07/*`, `reports/phase-07/grep-and-allowlist.md` (nếu phase 6 chưa tạo hoặc cần cập nhật).

**Sửa:** chỉ file sản phẩm có lỗi do QA tìm ra, ghi rõ trong báo cáo; mọi sửa phải giữ nguyên phạm vi các phase trước.

**Cấm:** thêm tính năng; sửa tài liệu ngoài chỗ lỗi do QA nêu.

## Luồng dữ liệu của phase này

Phiên chính rebuild `job-worker` và `control-plane` trên cây cuối (đã đổi tên), rồi chạy lại các kịch bản thử sống của phase 4 (AC 2 đến 8, 10) với service tên mới, cộng kiểm AC 1, 9, 11, 12, 13.

## Convention áp dụng

`AGENTS.md`: Required checks before helping (`ruff`, `pytest` nhóm bị ảnh hưởng, `git status`).

## Graph liên quan

`hgraph check` exit 0 (không `--changed`); mọi file mới có trong graph; graph `run-dispatch` đã có.

## Các bước thực hiện

1. Phiên chính: rebuild `job-worker`, `control-plane` (và các service có đổi), `up -d --remove-orphans`; dựng Postgres fixture; ghi vào `reports/phase-07/ops.md`.
2. `qa`: viết `test-cases.md` ánh xạ AC 1 đến 13 → lệnh/kiểm chứng/kết quả mong đợi; chạy phần không cần docker (AC 1, 9, 11, 12, 13); phần cần docker do phiên chính chạy lệnh, `qa` đối chiếu bằng chứng.
3. AC 12: chạy `uv run ruff check .`; pytest nhóm: các file mới/sửa của plan (`tests/test_outbox_claim.py`, `test_run_dispatch.py`, `test_run_dispatch_cancel.py`, `test_job_worker_concurrency.py`, `test_outbox_publishing.py`, `test_checklist_analyzer.py`, `test_telemetry.py`, `test_artifact_retention.py`, `test_checklist_execution.py`, `test_observability_compose.py`, `test_clickhouse_log_reader.py`) cộng `tests/test_codex_bridge_benchmark.py` và các file test trong `hgraph impact` của `config.py`, `application/runs.py`, `repositories.py`; đếm `skipped`.
4. `qa` ra `QA VERDICT`; có FAIL thì giao `be-developer` sửa theo `file:line`, chạy lại đúng mục FAIL (tối đa 2 vòng).
5. Báo cáo cuối gom: số liệu trước/sau, nợ còn lại (chạy trùng ở Playwright, Redis chưa dùng, khoá `TEMPORAL_*` trong `.env` thật), danh sách thay đổi đang nằm trên máy (chưa commit) và bước áp dụng cho môi trường khác (rebuild, `alembic upgrade head`, bỏ `TEMPORAL_*`).

## Unit test phải viết

Không thêm test mới trừ khi QA phát hiện lỗ hổng cần test hồi quy; khi đó test nằm cùng bản sửa.

## Tiêu chí xong (checklist)

- [ ] `QA VERDICT: PASS` cho cả 13 tiêu chí, mỗi tiêu chí có bằng chứng (lệnh + output hoặc truy vấn DB/log).
- [ ] `skipped = 0` ở nhóm pytest của AC 12 (trừ 3 test đã biết).
- [ ] `hgraph check` exit 0; `git status --short` không có file lạ ngoài phạm vi plan.
- [ ] Không còn container hay Postgres fixture của phiên QA chạy ngầm.

## Rủi ro & tín hiệu nhận biết hỏng

- Hồi quy do đổi tên (log service, overlay compose) chỉ lộ khi chạy thật: bắt buộc chạy lại AC 8 và AC 10 ở phase này dù phase 4 đã đạt.
- Kết quả đẹp nhờ chạy trên DB sạch: AC 2 đến 8 phải chạy trên DB local đang có dữ liệu cũ (outbox cũ chưa có `claimed_by`).
