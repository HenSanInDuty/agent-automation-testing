STATUS: ESCALATE (chưa sửa file nào; lý do: chữ ký hàm có nhiều caller và phải đổi, nằm ngoài phạm vi "chỉ runs.py + file test")

CONTEXT_CHECK: ok
- conventions: `AGENTS.md` (đọc nguyên văn: mục "Code organization rules", "Required checks"); `docs/code-standards.md` (chỉ là chỉ mục trỏ về AGENTS.md). `docs/api-conventions.md` không có trong repo (không liên quan tới việc này).
- graphs: không graph nào phủ `application/runs.py` (hgraph: "chưa thuộc graph nào"). Graph liên quan đến vùng gọi: `vision-agent-loop`, `vision-exploration` (không phải vùng triage/report).
- blast radius: hgraph brief báo "bị phụ thuộc 0" nhưng KHÔNG khớp với grep thật (xem mục 2). Caller thật: 5 chỗ (xem mục 2).

## 1. Việc được giao và kết quả kiểm tra
Yêu cầu: trong `runs.py`, `RequestFailureTriage.execute` và `RequestRunReport.execute` bỏ qua khi test case của run có `specification.purpose` ∈ {`checklist_resolve`, `checklist_score`}.

Kết quả: KHÔNG làm được trong phạm vi cho phép, vì `execute(run: TestRun)` không nhìn thấy purpose.
- `apps/control-plane/domain/runs.py:36-48` — `TestRun` chỉ có `test_case_id`, `revision`, `request`, `result`…; không có purpose hay specification.
- `apps/control-plane/infrastructure/persistence/repositories.py:109-124` — purpose nằm ở `test_cases.specification` (`models.py:95`), chỉ đọc được qua `RunRepository`/`TestCaseRepository`, không qua `TestRun`.
- `apps/control-plane/application/checklist_resolve.py:281-292` — `runner_config` của run resolve chỉ có `mode`, `playwright_test_source`, `source_hash`, `allowed_origins`; purpose không đi theo run.
- Vì vậy điều kiện "purpose" cần một lần tra cứu test case trong use case, hoặc truyền purpose từ ngoài vào.

## 2. Caller phải đổi nếu làm theo cách đúng (grep thật)
- `apps/control-plane/infrastructure/workflows/temporal.py:109-118` — `RequestFailureTriage(...)` và `RequestRunReport(...)` gọi trong `session` (có sẵn repository test case qua `SqlAlchemyRepository`).
- `apps/control-plane/api/v1/routes/runs.py:21, 879` — `RequestFailureTriage(...)` (route này gọi use case trực tiếp; phải đổi cùng).
- `tests/test_run_use_cases.py:124, 164` — `RequestFailureTriage(outbox, audits)`, `RequestRunReport(outbox, Audits())`.
- `tests/test_vision_locator_pipeline.py:122` — `RequestRunReport(outbox, SqlAlchemyAuditEventRepository(session))`.
Nếu thêm tham số bắt buộc, cả 5 chỗ đổi; nếu thêm kwarg tùy chọn (mặc định None) thì 2 file production vẫn phải truyền giá trị, nếu không điều kiện không bao giờ chạy trên stack thật. Đây là đổi chữ ký có nhiều caller + đụng `temporal.py` và `routes/runs.py` (ngoài phạm vi), nên dừng.

## 3. Trạng thái file (không đụng gì thêm)
- `git diff -- apps/control-plane/application/runs.py`: đã có sẵn 7 dòng chưa commit của phase khác (thêm `checklist_analysis` vào `PublishOutbox`, `runs.py:408, 416, 455-459`). KHÔNG revert, KHÔNG sửa phần đó.
- Không sửa `runs.py` và không sửa file test. Không tạo container, không chạy pytest (không có thay đổi để kiểm).
- Hằng `PURPOSE = "checklist_resolve"` đã có ở `apps/control-plane/application/checklist_resolve.py:61`. Chưa có hằng nào cho `checklist_score` (chưa thấy trong `apps/control-plane`; phase 6 `checklist_execution.py` chưa có). Nếu làm, nên đặt hai hằng ở một module chung (ví dụ `domain/checklist` hoặc `application/checklist_resolve.py`) rồi `runs.py` import, tránh khai trùng.

## 4. Ghi chú kiểm chứng plan (quan trọng cho phiên chính)
- `plan/20261129-0856-checklist-upload/reports/phase-05/be-developer-r1.md` mục 3.2 đã nêu đúng rủi ro này: run resolve `passed` vẫn sinh `RequestRunReport` (`agent.run_report.requested`) nên gửi evidence (có đoạn HTML) tới model khi bật reporting. Hiện chưa có điều kiện chặn nào trên stack.
- Phase 6 (`phase-06-approve-run-results.md:27-28`) cũng giả định việc sửa này ở `runs.py` "đã làm ở phase 5". Giả định này chưa đúng.

## 5. Đề xuất (chờ quyết định, KHÔNG làm)
Phương án A (đề xuất, ít rủi ro nhất): thêm tham số tùy chọn `purpose: str | None = None` cho `RequestFailureTriage.execute(run, purpose)` và `RequestRunReport.execute(run, purpose)`; trong `runs.py` chặn khi `purpose in {"checklist_resolve", "checklist_score"}`. Hai caller production (`temporal.py`, `routes/runs.py`) tra `test_cases.specification["purpose"]` theo `run.test_case_id` rồi truyền vào. Test: thêm ca trong `tests/test_run_use_cases.py` (purpose resolve/score → không có event; thường → có). Phạm vi: `runs.py`, `temporal.py`, `routes/runs.py`, `tests/test_run_use_cases.py`. Cần leader/user duyệt vì đụng `temporal.py` và `routes/runs.py`.
Phương án B: đưa purpose vào `TestRun` lúc `CreateRun` (đổi entity + mapping, có thể cần cột/migration) — tốn hơn, không khuyến nghị.
Phương án C: đưa purpose vào `runner_config` của run resolve (đổi `checklist_resolve.py` + contract runner) — không khuyến nghị.

## 6. Output test
Không chạy: không có thay đổi code để kiểm. Container `jr-p5-pg` chưa tạo (không cần dọn).

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import.
- file mới đã đưa vào graph: không có.
- hgraph check --changed: không chạy (không có thay đổi của phase này).

ESCALATE
- lý do: đổi chữ ký hàm có nhiều caller (`RequestFailureTriage`, `RequestRunReport`: 5 chỗ ở `infrastructure/workflows/temporal.py:109,114`, `api/v1/routes/runs.py:21,879`, `tests/test_run_use_cases.py:124,164`, `tests/test_vision_locator_pipeline.py:122`); blast radius đụng `temporal.py` và `routes/runs.py` ngoài phạm vi "runs.py + file test".
- đã tìm được: `application/runs.py:191-309` (hai use case nhận `TestRun`); `domain/runs.py:36-48` (`TestRun` không có purpose); `infrastructure/persistence/repositories.py:109-124` (purpose ở `test_cases.specification`); `application/checklist_resolve.py:61, 281-292` (`PURPOSE` và `runner_config` không có purpose); uncommitted sẵn có ở `runs.py:408-459` (không đụng).
- đề xuất: chuyển cho be-developer (có phạm vi 4 file, phương án A ở mục 5) sau khi leader duyệt đổi chữ ký và phạm vi.
