STATUS: DONE (kèm mục "Cần quyết định" bên dưới; chưa đo trên stack thật)

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (chỉ mục trỏ về AGENTS.md); ADR-046/047 qua phase file + plan.md
- graphs: vision-agent-loop, vision-exploration, agent-task-draft (đọc theo brief); không graph nào phủ file checklist (phase 11 lập)
- blast radius: checklist_runs.py 22 file bị phụ thuộc (hgraph brief); checklist_repository.py dùng chung với các phase 1-7

## File
Tạo
- `apps/control-plane/application/checklist_agent_rows.py` — `submit_agent_rows`, `project_agent_rows`, lớp `AgentRows` (submit / project / hold_done / bound / share), hàm thuần `assessed`, `refusal_code`, `session_key`.
- `tests/test_checklist_agent_rows.py` — 40 test.
Sửa (chỉ thêm)
- `apps/control-plane/api/v1/routes/checklist_runs.py` — đăng ký hai hàm vào `AFTER_APPROVAL_STEPS` / `PROJECTION_STEPS` (hai danh sách là biến module trong `application/checklist_execution.py`, không phải trong routes; phase 6 để sẵn đúng điểm đăng ký nên không ESCALATE); dependency `agent_rows`; `start_runs` và `get_results` bọc `rows.bound()`; `get_results` gọi `rows.hold_done`.
- `apps/control-plane/infrastructure/persistence/checklist_repository.py` — thuộc tính `session`, `agent_cells`, `link_session`.
Không đụng `checklist_execution.py`, `dependencies/checklists.py`, `application/vision.py`.

## DB
Database: không đụng (không migration). Ghi `checklist_results` (`status`, `session_id`, `detail`) và tạo `visual_exploration_sessions` + outbox qua `SubmitVisualExploration` trong cùng transaction của request. Không có cột/index mới. Consumer khác của `checklist_results`: dashboard và export đọc `status`/`detail` qua `GET /results`; contract tương thích (`agent_advisory` đã có trong `ResultStatus` và `checklist-types.ts`).

## Hành vi
- Submit (sau cổng duyệt, trong `POST /runs`): tiền kiểm theo thứ tự `vision_agent_loop_enabled` + `vision_trace_v4_enabled` (không đạt: `agent_rows_not_enabled`, mã phase 6 giữ nguyên) → `VisionPolicies.read` + enabled + provider cầu nối + consent DOM (`vision_policy_disabled`) → readiness của bridge cùng provider (`bridge_offline`). Không đạt: mọi dòng agent `not_run` kèm mã, 0 lời gọi submit, lô check vẫn tạo. Đạt: từng dòng theo `row_no`, `engine=agent_loop`, `Idempotency-Key = checklist-agent:{approval_id}:{row_no}`, `expected_provider/model/fingerprint` lấy từ policy; ô `not_run` mã `agent_queued` + `session_id`. Bị từ chối lúc gửi: `error` kèm mã ổn định (`task_rejected`, `target_origin_not_allowed`, `vision_policy_changed`, `submit_rejected`...), dòng khác vẫn gửi.
- Chiếu (`GET /results`): `completed` + `task_assessment.status` hợp lệ → `agent_advisory`, `detail = {assessment_status, summary[:500], check_count, renderer_version}`; `unavailable` → `error` (`session_unavailable` + `safe_failure_reason`); `cancelled` → `error`; completed thiếu assessment → `error assessment_missing`; chưa xong → giữ `not_run`. Không có đường nào ra `pass`/`fail`; `counts` có khoá `agent_advisory` riêng, `pass` không đổi.
- `done` chỉ khi mọi phiên của approval đã kết thúc: xem "Khoảng trống phase 6" dưới đây.

## Quyết định / lệch so với phase file (cần leader biết)
1. Chữ ký `project_agent_rows(checklist_id, approval_id, principal=None)`: phase file ghi hai tham số nhưng `PROJECTION_STEPS` gọi ba đối số (`Step`), nên thêm tham số thứ ba có mặc định.
2. Bước phase 6 không nhận session. Giải pháp: `AgentRows.share(service, ...)` dựng từ `service._repository.session` (truy cập thành viên riêng, có `noqa: SLF001`) và `ContextVar` do route gắn (`rows.bound()`), đúng cùng transaction, không mở transaction thứ hai (mở thứ hai sẽ deadlock với khoá hàng checklist). Không có binding (vd. `ChecklistExports` gọi `results()`) thì hai bước không làm gì, ô giữ `agent_rows_not_enabled`.
3. Khoảng trống phase 6: luật `done` của `results()` chỉ xét ô có `run_id`; ô phiên agent không có, nên checklist có phiên đang chạy sẽ bị đọc là `done`. Vì không được sửa `checklist_execution.py`, `rows.hold_done` (trong route `get_results`) đặt lại `running` trong cùng transaction và trả `checklist_state: running` khi còn ô `agent_queued`. Nếu leader muốn luật này nằm trong `ChecklistExecutions`, đó là sửa phase 6.
4. Hạn mức: `vision_max_requests_per_minute` (policy `max_requests_per_minute`, mặc định 5) trong code là tốc độ gọi model của một phiên, KHÔNG phải hạn mức gửi phiên. Phase file buộc dùng nó làm trần số phiên mỗi `POST /runs`; làm đúng như vậy (phần dư `not_run` mã `rate_limited`, gửi tiếp ở `POST /runs` sau; phiên đã tồn tại với cùng key không tính vào trần). Số 5 là con số tuỳ ý với mục đích này: sheet Home có bao nhiêu dòng agent thì phase 12 nên nêu khi hỏi user.
5. Mã `agent_queued`, `rate_limited` mới; dashboard hiện chỉ có chuỗi cho `agent_rows_not_enabled`, `bridge_offline`, `vision_policy_disabled`... nên hai mã mới hiện mã thô (không sửa dashboard theo yêu cầu).

## Kết quả xác minh publisher tuần tự (bước 1 phase)
Đã đọc `vision_publisher.py` và hai processor.
- `publish_vision_once` lấy tối đa 100 event, duyệt tuần tự và `await` từng `execute` (không `gather`), nên trong MỘT tiến trình hai phiên không chồng nhau, kể cả khác tenant. `publish_forever` (`temporal_worker.py:~124`) là một vòng đơn; `docker-compose.yml` chỉ có một service `temporal-worker`, không `replicas`/`scale`.
- Nhánh `busy`: `uow.claim` là hợp đồng thuê (lease) theo TỪNG PHIÊN (`repositories.py:920-947`, điều kiện `lease_expires_at` null/hết hạn), không phải theo tenant. `busy` chỉ xảy ra khi chính phiên đó đang được tiến trình khác giữ; publisher bỏ qua event đó và đi tiếp event sau (không đánh dấu đã publish).
- Kết luận: với triển khai hiện tại (một `temporal-worker`) hai phiên cùng checklist/tenant KHÔNG chạy đồng thời. Điều kiện: chỉ một tiến trình publisher. Nếu sau này chạy từ hai bản sao `temporal-worker` trở lên thì mỗi bản sao sẽ lấy một phiên khác nhau (claim theo phiên) và hai phiên cùng tenant CÓ THỂ chồng nhau; khi đó cần khoá theo tenant/checklist (việc của phase khác, không tự thêm hàng đợi). Tôi không coi đây là ESCALATE vì cấu hình hiện hành thoả điều kiện; leader hãy xác nhận cách đọc này.
- Test (DB tạm): `test_the_publisher_handles_the_sessions_of_one_checklist_one_after_another` chạy `publish_vision_once` thật với handler giả `sleep 0.05s` trên 3 phiên của một checklist: khoảng thời gian không chồng nhau (`ended <= next began`); `test_a_busy_session_is_left_for_the_next_pass...`: event trả `busy` không bị đánh dấu publish và được đưa lại ở lượt sau.
- Chưa làm: bước 3 (đo trên stack, 2 dòng agent trên `task-ui`, thời điểm operation đầu/cuối của từng phiên). Lý do: yêu cầu của lượt này cấm gọi Claude thật, mà phiên agent_loop cần bridge Claude; không có số liệu thời gian phiên thật. Khoảng thời gian hai phiên trên stack: CHƯA CÓ (tiêu chí xong "khoảng thời gian của hai phiên có trong báo cáo" chưa đạt, cần QA/leader chạy với bridge thật).

## Test (output thật)
Môi trường: postgres:17-alpine tạm (`p9-pg`, cổng 55437 trong network namespace) + container pytest (`p9-pytest`, image `auto-at-ui-control-plane`) dùng chung namespace; `uv sync --frozen --group dev --no-install-package nodejs-wheel-binaries` (tải nodejs-wheel quá lâu, gói này không dùng cho test).
```
tests/test_checklist_agent_rows.py (có DB):
  40 passed, 1 warning in 31.74s        (0 skip)
Hồi quy: tests/test_checklist_*.py tests/test_vision_provider_submission.py (có DB):
  1 failed, 682 passed, 4 skipped, 2 xfailed, 15 warnings in 310.47s
  FAILED tests/test_checklist_bridge.py::test_a_real_claude_process_returns_a_checklist_answer_without_the_vision_log_fields
    (bridge_malformed_output: test chạy tiến trình `claude` thật; container không có CLI, không liên quan thay đổi này)
uv run ruff check <4 file của phase>:  All checks passed!
uv run ruff check . :  Found 11 errors  (benchmark/vision/accuracy/run.py:292 + 10 ở plan/.../survey/input/dump_xlsx.py; sẵn có, 0 lỗi mới)
```
4 skip của lượt hồi quy không được tra nguyên nhân (không phải test phase 9: file phase 9 0 skip); cần cân nhắc nếu leader đòi "0 DB skip" cho cả lượt hồi quy.
Test phase 9 phủ: không phiên trước duyệt; thiếu `SUBMIT_GENERATION` → 404 và không tạo gì; ánh xạ 4 trạng thái → `agent_advisory`, `unavailable`/`cancelled`/thiếu assessment → `error`, chưa xong → `not_run`; cờ tắt / policy tắt / thiếu consent / bridge offline / bridge sai provider → mọi dòng agent `not_run` kèm mã, 0 lời gọi submit, 2 run check vẫn tạo; replay cùng key và chạy lại cùng approval không tạo phiên trùng; vượt hạn mức → `rate_limited` rồi gửi ở lượt sau; dòng bị từ chối lúc gửi (`token:`) → `error task_rejected` và dòng kia vẫn gửi; `GET /results` không cộng `agent_advisory` vào `pass` (`counts == {pass:2, agent_advisory:1, manual:1}`); không `done` khi còn phiên chạy, `409 checklist_running` khi chạy lại giữa chừng; đọc lại không đổi ô; publisher tuần tự và `busy`.
Không test: trên stack (xem trên).

## Dọn
`p9-pytest` và `p9-pg` đã xoá (`docker ps -a --filter name=p9-` = 0). Không tiến trình nền còn lại; không đụng stack `auto-at-ui-*`, `.env`, mongchiton, DB thật; không commit; không thêm dependency.

GRAPH_UPDATE
- graph đã cập nhật: không có graph phù hợp: `application/checklist_agent_rows.py` và `tests/test_checklist_agent_rows.py` thuộc nhóm checklist, graph do phase 11 lập (nên gom vào graph checklist đó; không nhồi vào vision-exploration dù có import `application.vision`).
- file mới đã đưa vào graph: không
- hgraph check --changed: chỉ báo `uncovered-changed` (file checklist của các phase, gồm 2 file mới của phase 9, và file ngoài phase sẵn có); không drift/stale từ phase này.
