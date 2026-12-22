---
phase: 9
title: "Dòng agent"
status: completed
priority: P2
owner: be-developer
qa: required
dependencies: [6]
---
## Mục tiêu
Khi người có quyền bấm "Chạy" sau duyệt, mỗi dòng lớp `agent` thành một phiên `agent_loop` (chỉ desktop); kết quả là
gợi ý, không phải verdict. Không có tiến trình nền riêng. Phủ acceptance 7.

## Database Impact
Không migration. Ghi `checklist_results` (`status = agent_advisory` / `not_run` / `error`, `session_id`, `detail`).

## File liên quan
Tạo:
- `apps/control-plane/application/checklist_agent_rows.py` — hai hàm: `submit_agent_rows(checklist_id, approval_id,
  principal)` và `project_agent_rows(checklist_id, approval_id)`.
- `tests/test_checklist_agent_rows.py`
Sửa (chỉ thêm, theo ngoại lệ trong `plan.md`):
- `apps/control-plane/api/v1/routes/checklist_runs.py` — đăng ký `submit_agent_rows` vào danh sách "bước sau duyệt" và
  `project_agent_rows` vào danh sách "bước chiếu" mà phase 6 để sẵn. Nếu phase 6 chưa để sẵn hai điểm này thì trả `ESCALATE`.
- `apps/control-plane/infrastructure/persistence/checklist_repository.py` — phương thức đọc / ghi kết quả dòng agent.

## Luồng dữ liệu của phase này
**Gửi (trong request `POST /checklists/{id}/runs`, có `principal` của người chạy).** Người chạy phải có
`SUBMIT_GENERATION` (phase 6 đã kiểm khi kế hoạch có dòng agent). Kiểm trước: cờ `vision_agent_loop_enabled`, policy
Vision và bridge sẵn sàng (đọc bằng `VisionPolicies.read`, lấy `expected_provider`, `expected_model`,
`expected_input_policy_fingerprint` từ đó); không đạt → mọi dòng agent `not_run` kèm lý do, không gửi phiên nào. Đạt →
với từng dòng theo thứ tự `row_no`: gọi `RequestVisualExploration.execute` (`application/vision.py:38+`) với
`engine = "agent_loop"`, `task_intent = plan.agent_task`, `target_url` của checklist, `Idempotency-Key` =
`checklist-agent:{approval_id}:{row_no}` → ghi `session_id` vào `checklist_results` (`not_run`, lý do `agent_queued`).
Phiên bị từ chối lúc gửi (task quá dài, chứa `password=`, origin ngoài allowlist) → `error` kèm mã, các dòng khác vẫn gửi.

**Tuần tự.** Dựa vào publisher Vision (`infrastructure/workflows/vision_publisher.py`, vòng xử lý event lần lượt).
Bước 1 của phase phải đọc và xác nhận nhánh `busy` của publisher: nếu hai phiên cùng tenant có thể chạy đồng thời thì
DỪNG và trả `ESCALATE` (không tự thêm hàng đợi).

**Chiếu (khi `GET /results`).** Với từng dòng có `session_id`: phiên `completed` có `task_assessment` →
`status = agent_advisory`, `detail` = {`assessment_status` (`achieved` / `not_achieved` / `blocked` / `inconclusive`),
summary cắt 500 ký tự, số check}; phiên `unavailable` → `error` kèm `safe_failure_reason`; phiên chưa xong → giữ
`not_run`. Checklist chỉ sang `done` khi mọi phiên của approval đã kết thúc. Cột mobile của dòng agent đã là `manual`
từ phase 6.

## Convention áp dụng
ADR-046: assessment là advisory, `business_outcome` giữ `unverified`. Target production: Target mode giữ `read-only`
(cờ `vision_owned_test_target` không được bật cho project mongchiton); phase này không đổi cờ nào. Hậu kiểm
`agent_task` chứa từ khoá thay đổi dữ liệu đã ép dòng về `manual` ở phase 3.

## Graph liên quan
Đọc trước: `docs/graphs/vision-agent-loop*`, `docs/graphs/vision-exploration*` (đường submit),
`hgraph brief apps/control-plane/application/vision.py`. Sau phase: `hgraph check --changed`.

## Các bước thực hiện
1. Đọc đường submit (`api/v1/routes/vision.py:363-394`, `application/vision.py`), giới hạn (`vision_max_requests_per_minute`
   — 5 mỗi phút: nếu số dòng agent vượt hạn mức thì gửi phần trong hạn mức, phần còn lại `not_run` với lý do
   `rate_limited`, gửi tiếp ở lần `POST /runs` sau), và nhánh `busy` của publisher.
2. Hai hàm; đăng ký trong `checklist_runs.py`; phương thức repository.
3. Trên stack: fixture `task-ui` với 2 dòng agent; đo thời gian mỗi phiên; lấy thời điểm operation đầu và cuối của từng
   phiên để chứng minh không chồng nhau.
4. Test, `ruff`.

## Unit test phải viết
- Trước duyệt không phiên nào được tạo (bảng `visual_exploration_sessions`).
- Người chạy thiếu `SUBMIT_GENERATION` khi kế hoạch có dòng agent → 404, không run nào được tạo.
- Ánh xạ: `achieved`, `not_achieved`, `blocked`, `inconclusive` → `agent_advisory`; `unavailable` → `error`; không trường
  hợp nào ra `pass` hoặc `fail`.
- Cờ tắt / policy tắt / bridge offline → mọi dòng agent `not_run` kèm lý do; 0 lời gọi submit; các lô check vẫn được tạo.
- `POST /runs` gọi lại (cùng approval) không tạo phiên trùng (cùng `Idempotency-Key`).
- Vượt hạn mức gửi → phần dư `not_run` (`rate_limited`).
- Tổng hợp: `GET /results` không cộng `agent_advisory` vào số đạt.
- Trên stack: hai phiên của cùng checklist không chồng thời gian.

## Tiêu chí xong (checklist)
- [ ] Acceptance 7 đạt; khoảng thời gian của hai phiên có trong báo cáo.
- [ ] Nhánh `busy` của publisher đã được đọc và kết luận ghi trong báo cáo.
- [ ] `ruff` không thêm lỗi; test của phase xanh.

## Rủi ro & tín hiệu nhận biết hỏng
- Nhiều dòng agent: mỗi phiên vài phút, tuần tự. Ghi số dòng agent của sheet Home; phase 12 nêu con số này khi hỏi user.
- Container worker bị đặt lại 1 GiB bộ nhớ, bridge Claude tự thoát (memory "agent-loop-task-testing"): phiên
  `unavailable` hàng loạt là tín hiệu môi trường, không phải lỗi code.
- Phiên agent chạy đồng thời với tối đa 2 run check trên cùng site: nằm trong giới hạn user đã chốt.
