STATUS: DONE

CONTEXT_CHECK
- conventions: AGENTS.md (code organization: application phụ thuộc domain/ports; api/infrastructure chỉ nối dây), docs/code-standards.md (chỉ mục). Không có docs/api-conventions.md.
- graphs: không graph nào phủ application/runs.py.
- blast radius: hgraph báo 0, lệch grep; dùng grep thật (5 caller, xem dưới).

## Giải pháp
Không đổi chữ ký `execute(run)`. Hai use case `RequestFailureTriage` và `RequestRunReport` nhận thêm tham số constructor TUỲ CHỌN `test_cases: TestCaseLookup | None = None` (cuối danh sách, mặc định None = hành vi cũ). Khi có, tra test case theo `(run.tenant_id, run.test_case_id)`; `specification["purpose"]` ∈ {checklist_resolve, checklist_score} thì return sớm (không outbox, không audit, không activity). Test case không tồn tại hoặc không có purpose thì giữ hành vi cũ.

Vì sao phải đụng 2 caller production: chỗ phát event (use case) không biết test case, run không mang purpose; không caller nào truyền repository thì chặn không bao giờ chạy trên stack thật. Caller test cũ (`tests/test_vision_locator_pipeline.py`, 2 ca cũ trong test_run_use_cases) không đổi (tham số tuỳ chọn).

Hằng: `PURPOSE` ở `checklist_resolve.py` import `application.runs`, nên `runs.py` không thể import ngược (vòng). Khai `CHECKLIST_RESOLVE_PURPOSE`, `CHECKLIST_SCORE_PURPOSE`, `MODEL_FREE_PURPOSES` trong `runs.py`; `checklist_resolve.PURPOSE = CHECKLIST_RESOLVE_PURPOSE` (tên cũ giữ nguyên, không khai trùng chuỗi). Phase 6 dùng `CHECKLIST_SCORE_PURPOSE` từ `application.runs`.

Repository: dùng `SqlAlchemyCatalogRepository.get_test_case(tenant_id, test_case_id)` sẵn có (khớp Protocol `TestCaseLookup` khai trong runs.py). 7 dòng `checklist_analysis` trong runs.py không đụng.

## File đã đụng
- apps/control-plane/application/runs.py — hằng, Protocol `TestCaseLookup`, `_is_model_free`, tham số + guard ở hai use case (+ `ruff --fix` sắp xếp import của chính nó).
- apps/control-plane/application/checklist_resolve.py — `PURPOSE` lấy từ hằng của runs.py (1 dòng import + 1 dòng gán).
- apps/control-plane/infrastructure/workflows/temporal.py — import `SqlAlchemyCatalogRepository`, truyền vào 2 use case.
- apps/control-plane/api/v1/routes/runs.py — truyền `test_cases=SqlAlchemyCatalogRepository(session)` vào `RequestFailureTriage` (import đã có sẵn).
- tests/test_run_use_cases.py — ca mới `test_checklist_runs_never_queue_triage_or_report` (5 tham số: resolve=0, score=0, purpose khác=2, spec rỗng=2, không có test case=2; mỗi ca gọi cả triage lẫn report trên run FAILED).
Database: không đụng. Contract/event schema: không đổi.

Diff của temporal.py và routes/runs.py: mỗi chỗ thêm 1 đối số `SqlAlchemyCatalogRepository(session)` (temporal.py 2 lần, routes 1 lần; xem `git diff`).

## Test (output thật)
PostgreSQL tạm `p5s-pg` cổng 55811 (55437 bị Windows loại trừ như qa-r2); fixture hardcode cổng nên dùng plugin vá trong scratchpad (ngoài repo). Đã `docker rm -f p5s-pg`, 0 container p5s còn lại.
```
Không DB:  tests/test_run_use_cases.py tests/test_vision_locator_pipeline.py tests/test_checklist_resolve.py
           34 passed, 13 skipped
Có DB:     cùng 3 file: 47 passed, 4 warnings in 39.05s
Có DB:     tests -k "outbox or run_report or triage": 26 passed, 3578 deselected in 12.51s
ruff check (5 file đã sửa): All checks passed!
ruff check . (toàn repo): 11 lỗi, tất cả sẵn có (accuracy/run.py, dump_xlsx.py; như qa-r2), 0 lỗi ở file đụng
```
Lưu ý: sau `ruff --fix` import tôi chỉ chạy lại ruff, không chạy lại pytest (thay đổi chỉ là thứ tự import).

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file; thêm quan hệ gọi (temporal.py, routes/runs.py -> SqlAlchemyCatalogRepository) nhưng không graph nào phủ runs.py.
- file mới đã đưa vào graph: không có.
- hgraph check --changed: không chạy (false positive đã biết với file tracked chưa commit).
