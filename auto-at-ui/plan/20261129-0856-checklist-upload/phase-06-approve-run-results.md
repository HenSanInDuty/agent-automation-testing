---
phase: 6
title: "Duyệt, chạy lô, gom kết quả"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [5]
---
## Mục tiêu
Quyết định duyệt bất biến gắn `plan_hash`; chỉ sau đó mới tạo run chấm điểm theo lô; chiếu kết quả từng test về dòng ×
viewport. Phủ acceptance 3, 5, 6.


> **2026-11-29:** điều kiện bỏ qua triage/báo cáo cho run checklist ở `runs.py` đã làm ở phase 5 (user duyệt). Phase này không làm lại; chỉ kiểm nó còn đúng với `purpose = "checklist_score"`.

> **2026-11-29 (user chốt khi cook):** (1) body `decision` thêm `accept_unresolved: [row_no...]`; dòng chưa resolve chỉ bị 409 `unresolved_rows` khi không nằm trong danh sách, dòng được giữ chạy và ra `error`. (2) `checklist_approvals` thêm cột JSON `plan_snapshot` ghi lúc duyệt (migration + rollback). Xem bảng quyết định `plan.md`.

## Database Impact
Không migration. Ghi `checklist_approvals`, `checklist_results`, `checklists.state` (`approved` / `running` / `done`);
tạo `test_cases` (`specification.purpose = "checklist_score"`), `test_runs`, `outbox_events`, `audit_events` qua đường sẵn có.

## File liên quan
Tạo:
- `apps/control-plane/application/checklist_execution.py`
- `apps/control-plane/api/v1/routes/checklist_runs.py`
- `tests/test_checklist_execution.py`, `tests/test_checklist_runs_routes.py`
Sửa:
- `apps/control-plane/application/runs.py` — `RequestFailureTriage` (`:195-230`) và `RequestRunReport` (`:255-290`):
  bỏ qua khi test case của run có `specification.purpose` là `checklist_resolve` hoặc `checklist_score` (user chốt).
- `apps/control-plane/api/v1/router.py`, `api/v1/dependencies/checklists.py`,
  `infrastructure/persistence/checklist_repository.py` — thêm phần của phase.

## Luồng dữ liệu của phase này
**Duyệt.** `POST /checklists/{id}/decision` → thiếu `DECIDE_PROPOSAL` → 404; service identity → từ chối → người duyệt
trùng `checklist_uploads.created_by`, `checklists.created_by`, người yêu cầu phân tích (`checklist_analyses.created_by`)
hoặc bất kỳ `checklist_rows.edited_by` → 409 `reviewer_is_author` → `plan_hash` trong body khác hash hiện tại → 409
`plan_changed` → `resolved_plan_hash` khác `plan_hash` hoặc state khác `resolved` → 409 `resolve_stale` → còn dòng
`check` thuộc loại có renderer mà `resolve.count` khác 1 ở viewport sẽ chạy (trừ `attribute_literal`) → 409
`unresolved_rows` kèm danh sách `row_no` → ghi `checklist_approvals` + audit `checklist.approved` / `checklist.rejected`
+ state `approved` (một transaction, khoá hàng `checklists` bằng `SELECT … FOR UPDATE`).

**Chạy.** `POST /checklists/{id}/runs` → `CREATE_RUN` (và `SUBMIT_GENERATION` nếu kế hoạch có dòng `agent`) → khoá hàng
`checklists`, kiểm có quyết định `approved` khớp `plan_hash` hiện tại (không thì 409 `plan_changed`) → renderer dựng
spec chấm điểm theo lô → mỗi lô: `TestCaseModel` id `checklist-{uuid}-score-{approval8}-{lô}-{lần}` (theo khuôn id resolve của phase 5: uuid đầy đủ),
`specification.purpose = "checklist_score"`, run qua `CreateRun` với khoá idempotency
`checklist-run:{approval_id}:{lô}:{lần}`, `artifact_policy` tắt trace và video khi đạt, bật ảnh chụp → ghi sẵn
`checklist_results`: `not_run` cho dòng × viewport có test; `manual` cho dòng `manual`, cho dòng `check` thuộc loại
`kind_not_supported`, và cho cột mobile của dòng `agent`; `na` cho hover × mobile; dòng `agent` × desktop là `not_run`
với lý do `agent_rows_not_enabled` → gọi lần lượt các "bước sau duyệt" đã đăng ký (callable nhận `checklist_id`,
`approval_id`, `principal`; phase này đăng ký danh sách rỗng) → state `running` → 202. Mọi lô được tạo ngay; worker
giới hạn 2 run đồng thời.
`only_failed_batches: true`: chỉ tạo lại các lô có dòng `error`, với `{lần}` tăng.

**Chiếu kết quả (khi đọc).** `GET /checklists/{id}/results` gọi `project_results(checklist_id)` — idempotent, khoá hàng
`checklists` — rồi trả ma trận. Với mỗi run của approval hiện hành:
- chưa có kết quả và chưa quá `checklist_run_deadline_seconds` kể từ lúc tạo → giữ `not_run`;
- quá hạn mà chưa có kết quả → mọi dòng của lô `error` (`run_timeout`);
- run `errored`, hoặc `runner_metadata` không có `tests`, hoặc `tests_truncated` → mọi dòng của lô `error`;
- còn lại, với từng `r{row_no}@{viewport}`: không có bản ghi hoặc có hơn một bản ghi → `error`; `status = passed` và
  không `flaky` và có annotation `AUTOAT_ASSERTED` → `pass`; `status = failed` và `error_message` bắt đầu bằng
  `AUTOAT_ASSERT` (sau tiền tố tuỳ chọn `Error: ` mà Playwright thêm; xác nhận trên worker thật 2026-11-29) → `fail`; mọi trường hợp khác (`timedOut`, `skipped`, `interrupted`, flaky, `passed` thiếu annotation,
  `AUTOAT_TARGET_UNRESOLVED`, lỗi khác) → `error`.
`detail` giữ mã lỗi, `renderer_version`, `artifact_id` của ảnh chụp (tra `artifacts` theo `run_id` và `kind`; worker
gán `content_type` là `application/octet-stream`, nhận ảnh qua đuôi `.png`). Sau đó gọi các "bước chiếu" đã đăng ký
(phase 9). Mọi run của approval đã kết thúc hoặc quá hạn → state `done`.

## Convention áp dụng
`AGENTS.md` mục "Product direction" (agent không âm thầm cho qua, không đổi suite khi chưa duyệt) và "Required checks" 4.
ADR-047 Q7 cho quy tắc người duyệt. Audit theo mẫu `application/generation.py:119-126`, actor là người thật. Route gọi
use case qua provider.

## Graph liên quan
Đọc trước: `docs/graphs/agent-task-draft*` (đoạn duyệt → test case → run, `application/generation.py:356-379`),
`hgraph impact apps/control-plane/application/runs.py`. Sau phase: `hgraph check --changed`.

## Các bước thực hiện
1. Hàm thuần phân loại (bản ghi test → trạng thái dòng) trong `checklist_execution.py`, test trước.
2. Use case duyệt (đủ các kiểm ở trên), khởi chạy, `project_results`; provider; route.
3. Điều kiện bỏ qua triage và báo cáo trong `runs.py`; test hồi quy cho run thường (vẫn sinh triage và báo cáo).
4. Trên stack: chạy oracle của fixture, cả hai trang, hai viewport; so từng ô với `checklist-oracle.json`.
5. Test, `ruff`.

## Unit test phải viết
- **Trước duyệt:** `POST runs` → 409; số `test_runs` thuộc checklist có `purpose` khác `checklist_resolve` bằng 0; số
  `checklist_results` bằng 0; số `visual_exploration_sessions` bằng 0. (Run resolve có thể đã tồn tại: test tạo sẵn một
  run resolve để chứng minh bộ đếm phân biệt được.)
- Duyệt: từng người trong bốn nhóm tác giả → 409 `reviewer_is_author`; thiếu quyền → 404; `plan_hash` cũ → 409; resolve
  cũ → 409; còn dòng `count` 0 hoặc 2 → 409 kèm `row_no`; dòng `kind_not_supported` không chặn; service identity bị từ chối.
- Từ chối rồi duyệt cùng `plan_hash` → được (unique từng phần); duyệt hai lần → lần hai trả quyết định cũ.
- Sửa dòng sau duyệt → `POST runs` 409 tới khi resolve và duyệt lại.
- Đua: `PUT rows` và `POST decision` đồng thời → một bên thua với 409, không có approval gắn hash cũ.
- Phân loại, mỗi ca một test: `passed` + annotation → `pass`; `passed` thiếu annotation → `error`; flaky → `error`;
  `failed` + `AUTOAT_ASSERT` → `fail`; `failed` + `AUTOAT_TARGET_UNRESOLVED` → `error`; `timedOut`, `skipped`,
  `interrupted` → `error`; thiếu bản ghi, trùng title → `error`; run `errored`, thiếu `tests`, quá hạn → cả lô `error`.
- Bất biến: mọi hàng `pass` / `fail` có `run_id` và `test_name` khác null.
- `project_results` gọi hai lần liên tiếp và gọi song song: cùng kết quả, không hàng trùng, không `pass` nào đổi.
- Hover × mobile là `na` và cột desktop của cùng dòng vẫn được chấm; dòng manual là `manual`.
- Idempotency: `POST runs` hai lần cùng key không tạo run trùng; khác key khi đang `running` → 409 `checklist_running`.
- Triage: run `failed` của checklist không tạo event triage và báo cáo; run `failed` thường vẫn tạo.
- Trên stack: mọi ô của hai trang fixture khớp `checklist-oracle.json`.

## Tiêu chí xong (checklist)
- [ ] Acceptance 3, 5, 6 đạt; kết quả so oracle từng ô có trong báo cáo.
- [ ] Run của checklist không sinh triage hay báo cáo model; run thường không đổi hành vi.
- [ ] `artifact_policy` của run checklist tắt trace và video khi đạt; `GET /results` trả `artifact_id` của ảnh.
- [ ] `ruff` không thêm lỗi; test của phase xanh.

## Rủi ro & tín hiệu nhận biết hỏng
- Có dòng `pass` mà không có run tương ứng hoặc thiếu annotation: lỗi nghiêm trọng, dừng.
- Checklist kẹt ở `running` khi không ai đọc kết quả: chấp nhận (chiếu khi đọc); `GET /{id}` hiển thị state cũ cho tới
  khi `GET /results` được gọi. Ghi rõ trong mô tả API.
- Bảng `test_runs` phình: ghi số run thực tế của một lần chạy vào báo cáo.
- Sửa `runs.py` ảnh hưởng mọi run: test hồi quy triage là bắt buộc.
