STATUS: DONE (bước 1, 2, 3, 5; bước 4 chờ rebuild stack — script đã sẵn)

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md` (chỉ mục trỏ về AGENTS.md), `docs/adr/049-checklist-driven-testing.md` — đọc nguyên văn.
- graphs: không graph nào phủ file checklist (graph `checklist-upload` / `checklist-dashboard` lập ở phase 11, đã biết). Đã đọc brief hgraph cho `runs.py`, `router.py`, `dependencies/checklists.py`, `checklist_repository.py` (4 file mục tiêu, "chưa thuộc graph nào"); `runs.py` thuộc blast radius lớn nhưng KHÔNG sửa trong lượt này.
- blast radius: 40 file phụ thuộc (hgraph); phần phase này chạm chỉ THÊM (router một dòng, provider, phương thức repository). Hồi quy `-k "checklist or run_use_cases or outbox"` phủ vùng đó.

## Impact inventory
Database: không đụng schema, không migration. Dùng bảng có sẵn từ phase 1: `checklist_approvals`, `checklist_results`, `checklists.state`; tạo `test_cases` (`specification.purpose = "checklist_score"`), `test_runs`, `outbox_events`, `audit_events` qua `CreateRun`/audit sẵn có. Không migration nên không có lệnh rollback.
- Index/unique dùng: `uq_checklist_approvals_approved_hash` (một approval `approved` mỗi `plan_hash`), `uq_checklist_results_cell` (approval,row,viewport).
- Consumer khác của bảng: `status_counts` ở `checklist_repository.py` (phase 1) đọc `checklist_results` theo approval mới nhất; nay có dữ liệu thật.
- Số `test_runs` mỗi lần chạy: = số (lô, viewport). Với 6 dòng fixture trộn: 2 run. Với sheet 196 dòng: ước tính ~100 run (N=4, theo phase 5), tạo cùng lúc, worker giữ 2 đồng thời.

## File
Tạo:
- `apps/control-plane/application/checklist_execution.py` (use case duyệt / chạy / chiếu kết quả; hàm thuần `classify_test`, `read_run`, `unresolved_rows`) — 635 dòng
- `apps/control-plane/api/v1/routes/checklist_runs.py` (`POST /decision`, `POST /runs`, `GET /results`)
- `tests/test_checklist_execution.py` (31 ca, không DB), `tests/test_checklist_runs_routes.py` (26 ca, PostgreSQL)
Sửa (chỉ thêm, theo ngoại lệ plan):
- `apps/control-plane/api/v1/router.py` (+2 dòng: import + include)
- `apps/control-plane/api/v1/dependencies/checklists.py` (+provider `checklist_executions`)
- `apps/control-plane/infrastructure/persistence/checklist_repository.py` (+ mục "approval, runs, results (phase 6)": `set_state`, `approved_for_hash`, `add_approval`, `latest_run_approval`, `audit_exists`, `results_of`, `upsert_result`, `set_result`, `run_views`, `screenshot_artifacts`; import `ArtifactModel`, `AuditEventModel`, `UTC`)
KHÔNG đụng: `runs.py`, `routes/runs.py`, `temporal*.py`, `config.py`, `benchmark/vision/accuracy/run.py`, `offline-result.json`.
Diff stat thật: `git diff --stat` cho `router.py` = 8 insertions (gồm 6 dòng của phase 1/3/5 chưa commit + 2 dòng phase 6); các file còn lại đều untracked (chưa commit) nên không có diff stat.

Contract công khai thêm (API, tiền tố `/api/v1/checklists`):
- `POST /{id}/decision` body `{approved, reason?, plan_hash}` (extra=forbid) -> `{id, checklist_id, plan_hash, approved, decided_by, reason, created_at, replayed}`
- `POST /{id}/runs` header `Idempotency-Key` bắt buộc, body tuỳ chọn `{only_failed_batches}` -> 202 `{checklist_state, approval_id, run_ids, batches_created, replayed}`
- `GET /{id}/results` -> `{checklist_state, approval_id, plan_hash, plan_current, runs_total, runs_done, counts, rows:[{row_no,row_class,check_kind,cells:{desktop|mobile:{status,run_id,test_name,session_id,artifact_id,detail}}}]}`
- Mô tả theo plan: `GET /{id}` hiển thị state cũ tới khi `GET /results` được gọi (chiếu khi đọc).

## Hành vi đã làm (đối chiếu plan)
- Thứ tự kiểm của `decide`: quyền (404, service bị chặn bởi `require`) -> khoá hàng `checklists` (`FOR UPDATE`) -> `reviewer_is_author` (bốn nhóm: `checklist_uploads.created_by`, `checklists.created_by`, `checklist_analyses.created_by`, mọi `checklist_rows.edited_by`; áp cho cả duyệt lẫn từ chối) -> `plan_changed` -> (duyệt) quyết định cũ cùng hash thì trả lại `replayed: true` -> `resolve_stale` -> `unresolved_rows` (kèm `row_nos`, trừ `attribute_literal`, trừ ô `na` của hover mobile, trừ loại không có renderer). Từ chối chỉ nhận khi state `analyzed`/`resolved` (`running` -> `checklist_running`, còn lại `invalid_transition`).
- `start_runs`: `CREATE_RUN` (+ `SUBMIT_GENERATION` khi có dòng `agent`), khoá hàng, cần approval `approved` khớp hash hiện tại (không thì 409 `plan_changed`). Idempotency header key: ghi audit `checklist.run.requested:{approval8}:{sha256(key)[:24]}`; cùng key -> trả lại run cũ (`replayed`), khác key khi `running` -> 409 `checklist_running`. Id test case `checklist-{uuid}-score-{approval8}-{lô}-{lần}`, `lô = "{batch_no}-{viewport}"`; khoá `checklist-run:{approval_id}:{lô}:{lần}`; `artifact_policy`: trace/video khi đạt tắt, ảnh khi đạt bật. Ô: `not_run` (có test, mang `run_id` + `test_name`), `manual` (dòng manual, `kind_not_supported`, mobile của dòng agent), `na` (hover × mobile), agent × desktop `not_run` mã `agent_rows_not_enabled`. Gọi `AFTER_APPROVAL_STEPS` (danh sách rỗng) rồi state `running`. `only_failed_batches` chỉ tạo lại lô có ô `error` (`{lần}` tăng; không có thì 409 `no_failed_batches`); chạy lại cả bộ từ `done` đặt lại ô, không tạo ô mới.
- `results`: khoá hàng, chiếu từng run (ô còn `not_run` có run), ô đã `pass/fail/error` không bị tính lại, gọi `PROJECTION_STEPS` (rỗng), mọi run xong hoặc quá hạn -> `done`. Quy tắc phân loại theo plan; `AUTOAT_ASSERT` chấp nhận tiền tố tuỳ chọn `Error: ` (xem rủi ro 2).
- Hai danh sách bước (`AFTER_APPROVAL_STEPS`, `PROJECTION_STEPS`) là biến module trong `checklist_execution.py`; phase 9 đăng ký từ `routes/checklist_runs.py` bằng `append`. Chữ ký `(checklist_id, approval_id, principal)`; callable chạy trong cùng transaction của request nhưng không nhận session (phase 9 sẽ phải tự dựng repository nếu cần — ghi nhận).
- Bước 3 (chỉ kiểm): `CHECKLIST_SCORE_PURPOSE`/`MODEL_FREE_PURPOSES` ở `application/runs.py` được dùng đúng: test case chấm điểm do `_create_run` đặt `purpose = CHECKLIST_SCORE_PURPOSE`; test `test_a_failed_scoring_run_queues_no_triage_or_report_and_a_plain_one_would` chạy thật `RequestFailureTriage` + `RequestRunReport` trên run chấm điểm `failed` (0 outbox mới), rồi bỏ `purpose` khỏi chính test case đó thì ra đúng 2 event (triage + report). `tests/test_run_use_cases.py::test_checklist_runs_never_queue_triage_or_report` (phase 5) vẫn xanh. Không sửa `runs.py`.

## Ladder (file/helper mới)
Dùng lại: `CreateRun`, `checklist_plan_hash`, `render_checklist`, `lock_checklist`, mẫu audit/provider/route của phase 5. Viết mới vì phải: `checklist_execution.py` (nghiệp vụ mới), `checklist_runs.py` (plan chỉ định), 10 phương thức repository (không có sẵn). Không thêm dependency, config, abstraction. `_create_run` trùng khoảng 20 dòng với `checklist_resolve._create_run` — không gộp vì sửa file phase 5 ngoài phạm vi (ghi nhận).

## Test (output thật)
```
Phase 6 có DB (p6-pg, postgres:17-alpine, cổng 55821):
  tests/test_checklist_execution.py tests/test_checklist_runs_routes.py
  57 passed, 4 warnings in 40.60s
Phase 6 không DB:
  31 passed, 26 skipped, 3 warnings in 56.63s        (26 skipped = ca cần PostgreSQL)
Hồi quy có DB: pytest tests -k "checklist or run_use_cases or outbox"
  507 passed, 2 skipped, 3182 deselected, 2 xfailed, 33 warnings in 212.46s (0:03:32)
uv run ruff check . --output-format concise
  Found 11 errors  (run.py:292 + 10 ở dump_xlsx.py — sẵn có; 0 lỗi ở file phase 6)
hgraph check            : ✔ Không có vấn đề.
hgraph check --changed  : chỉ [uncovered-changed] (115 file; file checklist chờ graph phase 11 — đã biết); không drift, không stale-file.
```
Bộ ca phủ mục "Unit test phải viết": trước duyệt (đếm `test_runs` khác resolve = 0, results = 0, sessions = 0, có run resolve để phân biệt); bốn nhóm tác giả; 404 (thiếu quyền, service, người ngoài tenant); hash cũ; resolve cũ; `count` 0/2 kèm `row_nos`; `kind_not_supported`/hover/`attribute_literal` không chặn; từ chối rồi duyệt; duyệt hai lần; sửa sau duyệt -> 409 tới khi resolve + duyệt lại; đua `PUT rows` × `POST decision` (hai luồng thật, không có approval gắn hash mới); phân loại từng ca (pass, thiếu annotation, flaky, fail, target unresolved, timedOut/skipped/interrupted, thiếu bản ghi, trùng title, run errored, thiếu tests, tests_truncated, quá hạn); bất biến pass/fail có `run_id`+`test_name`; chiếu hai lần và 4 luồng song song không đổi/không trùng; hover × mobile `na`, dòng manual `manual`; idempotency và `checklist_running`; run lại lô lỗi; triage.

## Rủi ro / mục tồn đọng
1. ASK_PM (chặn bước 4 đúng nghĩa của acceptance 6): xem khối dưới.
2. Playwright JSON thường có `Error: ` đầu `error_message` của một `throw new Error(...)`. Plan chỉ nói "bắt đầu bằng AUTOAT_ASSERT". Tôi nhận tiền tố tuỳ chọn `Error: `; chưa kiểm trên worker thật. Bước 4 sẽ xác nhận (nếu mọi `fail` ra `error test_failed` thì đây là nguyên nhân).
3. Acceptance 10 "kế hoạch đã duyệt (RowPlan JSON, plan_hash, prompt_version, model, SHA git) được lưu để chạy lại": `checklist_approvals` chỉ có `plan_hash`; `RowPlan` bị ghi đè khi sửa dòng. Phase 6 không có migration nên chưa làm; cần quyết định (cột snapshot JSON ở phase sau hoặc phase 11/12).
4. Plan nhắc `renderer_version` trong `detail`; renderer chưa có hằng này. Tôi đặt `RENDERER_VERSION = "1"` trong `checklist_execution.py` (sửa file renderer ngoài phạm vi). Ai đổi renderer theo cách đổi verdict phải tăng nó.
5. Mã lỗi thêm ngoài danh sách plan: `unresolved_rows` (plan có), `no_failed_batches`, `not_analyzed`, `invalid_transition`, `target_origin_not_allowed` (tái dùng của phase 5), `source_rejected`.
6. `artifact_id` được ghi lúc chiếu và đóng băng; nếu artifact tới sau kết quả thì ô mất `artifact_id`. Chưa thấy trường hợp này (artifact lưu cùng lúc kết quả) nhưng chưa đo trên stack.
7. Ô run quá hạn bị chốt `error run_timeout` kể cả khi run hoàn tất muộn hơn (bảo thủ, không lật thành pass). Chạy lại lô bằng `only_failed_batches`.
8. `GET /results` có ghi dưới quyền `READ` (plan đã nêu); khoá hàng `checklists` suốt lúc chiếu.

## Bước 4 (oracle trên stack) — chuẩn bị, CHƯA chạy
Cần: phiên chính rebuild `control-plane` + `temporal-worker` (route mới + `AUTOAT_*` đã có từ phase 5), stack local header auth.
Script: `C:\Users\hen\AppData\Local\Temp\claude\920469b1ee901aec\69186dfd-f28c-4478-b9ba-08f8dec58470\scratchpad\p6-stack\stack_oracle.py` (không trong repo; dùng `stack_resolve.py` của phase 5). Luồng: dựng checklist từ oracle (upload, phân tích consent, `PUT rows` bằng actor tải lên), resolve + poll, `POST /decision` bằng actor KHÁC (`p6-reviewer`, `X-Actor-Roles: tenant_admin`), kiểm actor tác giả bị 409, `POST /runs` hai lần cùng key, poll `GET /results` tới `done`, so từng ô dòng × viewport với `expected.<page>`; in id checklist/run; exit 1 nếu lệch bất kỳ ô (kể cả ô GATE).
Lệnh (từ `auto-at-ui/`, project fixture `377156b4-b507-4b19-b8c1-2e51f0bfbbc2` của phase 5):
```
PYTHONIOENCODING=utf-8 uv run python "C:\Users\hen\AppData\Local\Temp\claude\920469b1ee901aec\69186dfd-f28c-4478-b9ba-08f8dec58470\scratchpad\p6-stack\stack_oracle.py" --project-id 377156b4-b507-4b19-b8c1-2e51f0bfbbc2 --page correct
PYTHONIOENCODING=utf-8 uv run python "C:\Users\hen\AppData\Local\Temp\claude\920469b1ee901aec\69186dfd-f28c-4478-b9ba-08f8dec58470\scratchpad\p6-stack\stack_oracle.py" --project-id 377156b4-b507-4b19-b8c1-2e51f0bfbbc2 --page broken
```
Tuỳ chọn: `--gate stop` (dừng ở 409 `unresolved_rows`), `--reviewer-id`, `--url`. Mỗi lần: resolve ~60 s + chấm điểm ~60 s (8 run, 2 đồng thời) và, nếu gate chặn, một lần resolve nữa.

## Dọn
Container `p6-pg` đã `docker stop` (`--rm`); `docker ps -a --filter name=p6-` = 0. Không tiến trình nền. Không đụng `.env`, compose, mongchiton.vn, DB thật; không commit.

ASK_PM
- question: Oracle có các dòng cố ý ra `error` ở bước chấm điểm: dòng đối chứng `two-matches` (resolve count 2), `absent-element` (count 0), và `menu-promotions` trên `/checklist-broken` (count 0). Nhưng cổng duyệt của phase 6 (plan, "Luồng dữ liệu") trả 409 `unresolved_rows` cho mọi dòng `check` có renderer mà `resolve.count` khác 1 ở viewport sẽ chạy. Vậy một kế hoạch có các dòng đó không bao giờ duyệt được, nên acceptance 6 ("dòng khớp 2 phần tử ra error, dòng không thấy phần tử ra error") không thể đo trên stack theo cổng hiện tại. Chọn: (A) giữ cổng, các dòng đó phải sửa thành `manual` trước khi duyệt, và sửa oracle/acceptance 6 để mong đợi `manual` cho chúng (kết quả `error` do chấm điểm chỉ còn từ hiện tượng trang đổi sau resolve); hoặc (B) thêm cờ trong body `decision` kiểu `accept_unresolved: [row_no...]` để người duyệt chủ động giữ các dòng đó (chúng chạy và ra `error`); hoặc (C) cổng chỉ cảnh báo, không chặn.
  context: `phase-06-approve-run-results.md` dòng 36-39 (cổng) và `plan.md` acceptance 6 dòng 74-77; oracle `benchmarks/targets/task-ui/checklist-oracle.json` các dòng id `two-matches`, `absent-element`, `menu-promotions`; cài đặt: `application/checklist_execution.py` `unresolved_rows`.
  blocked_on: bước 4. Script đang mặc định `--gate demote` (đổi các dòng bị chặn thành `manual`, báo ô của chúng là `GATE` và tính là lệch) để ít nhất đo được phần còn lại; lệch GATE sẽ làm exit code 1 cho tới khi PM chọn.
