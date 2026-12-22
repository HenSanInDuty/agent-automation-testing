STATUS: ESCALATE
CONTEXT_CHECK: ok

```
CONTEXT_CHECK
- conventions: docs/code-standards.md (chỉ mục) -> AGENTS.md; ADR-002, ADR-004, ADR-047 đã đọc
- graphs: agent-task-draft, vision-exploration
- blast radius: generation.py/routes/generation.py/runs.py/evidence.py: hgraph báo 0 file bị phụ thuộc (depth 2), 15 file nền
```

Phạm vi: mục tiêu 1-4, tiêu chí 1-5 và 7. Không đụng ADR-002 (tiêu chí 6 để pm/user).

## Cần quyết định (ESCALATE) — dây nối cờ vào báo cáo run, phải xong trước phase 14

```
ESCALATE
- vấn đề: evidence.py đã có tham số `contains_test_values`, nhưng nơi gọi duy nhất là
  `application/reporting_events.py:84` (`ReportingEventProcessor.execute`), chưa truyền cờ. File đó và
  `infrastructure/workflows/temporal_worker.py:70` (nơi dựng processor) ngoài danh sách file của phase 13 nên tôi không sửa.
  Hiện chưa có run `contains_test_values` nào (phase 14 mới tạo), nên chưa rò, nhưng guard nơi 10 chưa có hiệu lực
  trên đường thật cho tới khi nối.
- phát hiện thêm: `_review_result` (`reporting_events.py:137-155`) chép NGUYÊN source đã duyệt vào
  `runner_metadata.review_context.approved_playwright_test_source`, và `build_evidence_bundle` đưa metadata đó tới model
  (`include_metadata` mặc định True). Đây là đường thứ ba tới model ngoài ba đường ADR-047 liệt kê; nó rò giá trị gõ nguyên văn
  ngay cả khi không có excerpt. evidence.py đã bỏ `review_context` khi cờ bật, nhưng cũng cần nối cờ.
- đề xuất: mở rộng phạm vi phase 13 sang `application/reporting_events.py` và `infrastructure/workflows/temporal_worker.py`:
  thêm tham số tuỳ chọn `test_cases` (mặc định None) vào `ReportingEventProcessor`, đọc `test_cases.get(tenant, run.request.test_case_id)`
  và truyền `contains_test_values=spec.get("contains_test_values") is True`; temporal_worker truyền `SqlAlchemyCatalogRepository(session)`.
  Thêm 1 test ở `tests/test_reporting_event_processor.py` (file ngoài phạm vi, cần duyệt). Hoặc để phase 14 làm kèm.
- ảnh hưởng nếu không làm: phase 14 tạo draft có giá trị thì báo cáo AI sau chạy sẽ gửi source (kèm giá trị) tới model.
```

Không có test có sẵn nào vỡ vì thay đổi của tôi. Hai lỗi có từ trước, không liên quan (xem "Test").

## Impact inventory

- Database: không đụng. Không migration, không backfill, không bảng/cột mới. Khoá mới `contains_test_values` chỉ nằm trong JSONB
  `test_cases.specification` (chỉ khi `true`, bản ghi cũ giữ nguyên hình dạng).
- File sửa:
  - `apps/control-plane/application/generation.py`: `is_agent_task_draft`, `draft_contains_test_values`; `DecideGeneratedDraft.execute` thêm
    `acknowledge_disposable_credentials=False`, quy tắc người duyệt/xác nhận/cờ project, guard preflight, khoá `contains_test_values` vào specification.
  - `apps/control-plane/api/v1/routes/generation.py`: `DecisionRequest.acknowledge_disposable_credentials` (additive, mặc định false);
    `decide` đòi `DECIDE_PROPOSAL` cho draft agent, còn lại `DECIDE_GENERATION`. Giữ nguyên audit `set_policy` của phase 12.
  - `apps/control-plane/api/v1/routes/runs.py`: `revised-draft` trả 409 `credentials_in_source` nếu `specification.contains_test_values is True`.
  - `apps/control-plane/agents/shared/evidence.py`: `build_run_report_evidence_bundle(..., *, contains_test_values=False)`.
  - `docs/graphs/agent-task-draft.md`, `docs/graphs/vision-exploration.md`.
- File mới: `tests/test_agent_task_review_guards.py` (27 ca).
- Caller của hàm đổi chữ ký: tham số thêm đều có mặc định. `DecideGeneratedDraft.execute` chỉ gọi ở `routes/generation.py` và các test
  (grep); `build_run_report_evidence_bundle` chỉ gọi ở `reporting_events.py:84` (không đổi, xem ESCALATE).
- Public contract: `DecisionRequest` thêm trường tuỳ chọn; mã lỗi 409 mới (`reviewer_must_differ_from_requester`, `disposable_credentials_ack_required`,
  `owned_test_target_disabled`, `credentials_in_source`). Không đổi ma trận vai, không Permission mới, không dependency.

## Hành vi

- Draft có `provenance.agent_trace_source`: quyền `DECIDE_PROPOSAL` (service bị `require` từ chối, kể cả khi kèm vai khác) cho cả duyệt lẫn từ chối;
  duyệt thì `decided_by != requested_by`, thiếu `requested_by` thì từ chối (fail closed). Từ chối (approved=false) không áp quy tắc "khác người".
- Draft `contains_test_values`: duyệt phải có xác nhận và project còn `vision_owned_test_target` (kiểm lại lúc duyệt). Mọi từ chối xảy ra trước
  `add_test_case`/`CreateRun`/`add_decision`, và route dùng `transactional_session` nên không có hàng nào đổi.
- Preflight lỗi của draft `contains_test_values`: `GenerationStateError("credentials_in_source")` (409), không gọi `SubmitGeneration`. Draft loại khác giữ nguyên
  (sửa tự do, hoặc chặn với `vision_handoff_id`). Lưu ý: draft agent KHÔNG có giá trị gõ (`contains_test_values=false`) vẫn được sửa tự do bằng model;
  source của nó chỉ có chữ trang/locator, không có giá trị gõ.
- Provenance/policy đọc bằng `getattr`/`dict.get` để test cũ dùng SimpleNamespace không vỡ.

## Quyết định `worker-result`

Loại luôn (không đo): khi `contains_test_values`, evidence không có excerpt nào (cả `playwright-output` lẫn `worker-result`; hai loại này là toàn bộ
`REPORT_TEXTUAL_KINDS`) và không có `review_context`. Lý do: chưa đo nội dung `worker-result` ở phase 07; redaction theo mẫu không biết giá trị literal;
chi phí của việc loại là mất excerpt chẩn đoán cho đúng loại draft này. Test ghim: `test_values_run_sends_no_artifact_excerpt_and_no_source_to_the_model`
(đầu ra fail kiểu `line` reporter, `fill('<giá trị>')` cách dòng lỗi 1 dòng, như phase 07; giá trị cũng nằm trong `worker-result` mẫu) và test đối chứng
`test_run_without_values_keeps_the_old_evidence` (chứng minh `redact_value` không bắt được giá trị và hành vi cũ giữ nguyên).
Còn lại chưa bao phủ: `result.summary` và `runner_metadata` khác do worker sinh (không đo giá trị trong đó).

## Ladder cho helper mới

- Quyền/vai: dùng lại `require`/`Permission.DECIDE_PROPOSAL` (`domain/authorization.py:44,50,61,107-115`); không thêm quyền.
- Lỗi: dùng lại `GenerationStateError` -> 409 (`routes/generation.py` khối `except`); không thêm lớp lỗi.
- Hai hàm nhỏ `is_agent_task_draft`/`draft_contains_test_values`: tìm `agent_trace_source`/`contains_test_values` trong `apps/` chỉ thấy
  `contracts/generation.py:140-141` và `agent_task_renderer.py:227` (không có predicate trên dict JSONB đã lưu), nên thêm ở `application/generation.py`.
- Test DB: dùng lại fixture `disposable_database` (`tests/vision_trace_fixtures.py:28`, PostgreSQL 127.0.0.1:55437, `Base.metadata.create_all`).

## Tiêu chí

1. Đạt: cùng người yêu cầu -> 409; contributor -> 404; reviewer/project_admin/tenant_admin -> 200; `service`, `reviewer,service`, `tenant_admin,service` -> 404;
   đếm hàng `test_cases`, `test_runs`, `generated_test_decisions`, `generation_requests`, `outbox_events`, `audit_events` không đổi sau mỗi từ chối.
2. Đạt: thiếu/false ack -> 409; có ack + cờ tắt -> 409; draft cũ duyệt như trước (contributor, specification đúng 3 khoá); hồi quy `test_generation_preflight.py`, `test_generation_provider_routes.py` qua.
3. Đạt: preflight lỗi -> 409 `credentials_in_source`, `generation_requests` không đổi, không có chuỗi giá trị; draft cũ vẫn xếp hàng sửa (+1 hàng); `revised-draft` 409 và không hàng mới; ca đối chứng loại khác 202.
4. Đạt: `test_no_path_of_this_phase_stores_the_value_in_generation_requests` (giá trị có ở outbox sau duyệt, đúng theo Q10, không có ở `generation_requests`).
5. Đạt ở mức evidence.py (xem ESCALATE về nối dây).
6. Không thuộc phạm vi của tôi.
7. ruff sạch; test nhóm chỉ định qua; hgraph check sạch.

## Test (output thật)

`uv run ruff check .`:
```
All checks passed!
```
`CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_agent_task_review_guards.py tests/test_generation_provider_routes.py tests/test_generation_preflight.py tests/test_proposal_use_cases.py tests/test_run_routes.py tests/test_reporting_executor.py tests/test_agent_boundaries.py tests/test_generation_policy_audit.py tests/test_agent_task_renderer.py -q --basetemp <scratchpad>/bt2`:
```
113 passed, 5 warnings in 23.66s
```
(riêng file mới: `28 passed` trước khi bỏ một ca thừa, còn 27 ca; nằm trong 113.)

Chạy rộng `pytest tests -k "generation or reporting or run or evidence or draft or proposal or triage or agent_task"`: `848 passed, 2 failed, 2 xfailed` (đã deselect 1 ca, xem dưới).
Lỗi có từ trước, không do thay đổi này (không file nào của chúng chạm vào code tôi sửa), KHÔNG sửa:
- `tests/test_qa_r8_agent_evidence.py::test_worker_dom_skips_private_inputs_and_redacts_sensitive_names`: assert chuỗi `type === "password" || type === "hidden"` trong `workers/playwright/src/vision-dom.ts`; file này đang sửa chưa commit (phase 02). Nguyên nhân: thay đổi worker, đề xuất leader xem lại.
- `tests/test_vision_target_preflight.py::test_changed_video_copy_retires_proposal_and_requires_new_approval[swap|replacement]`: `initial_capture_failed ... invalid_step_deadline`; liên quan quyết định `step_deadline` đang chờ user (plan.md "Quyết định còn chờ").

## GRAPH_UPDATE

```
GRAPH_UPDATE
- graph đã cập nhật: agent-task-draft (thêm 4 file + mục "Ranh giới duyệt và guard (phase 13)"), vision-exploration (ghi chú phase 13); sync --apply đã chạy
- file mới đã đưa vào graph: tests/test_agent_task_review_guards.py (role test); runs.py, agents/shared/evidence.py, routes/generation.py (cũng thuộc vision-exploration)
- hgraph check: "8 graph, 547 file source — Không có vấn đề."
- hgraph check --changed: còn danh sách file với tiền tố `auto-at-ui/` (false positive đã biết); các file của tôi
  (evidence.py, routes/generation.py, routes/runs.py, application/generation.py) có trong danh sách chỉ do tiền tố đó,
  `hgraph check` (không --changed) xác nhận chúng đã thuộc graph; test mới không có trong danh sách.
```

Tiến trình đã mở: không (PostgreSQL fixture có sẵn không đụng; DB tạm của test tự xoá). Không commit.
