STATUS: DONE

# Phase 06 — PM r5: ADR-047 accepted, 10 file phase 07-16, cập nhật plan.md

Không sửa source/test/migration/contract, ADR khác (kể cả ADR-002), file phase 01-06, frontmatter plan.md, dòng phase 06 trong
bảng; không commit; không mở tiến trình. Các file ` M` khác trong `git status` (phase 01-04/06, ADR-046) có từ trước, không phải của lượt này.

## File đã sửa
- `docs/adr/047-assessment-to-playwright-draft.md`: trạng thái `proposed` → `accepted` (user duyệt 2026-11-26); lựa chọn "người
  yêu cầu nhập giá trị test trong request, cần hai actor" và "dựng đồng bộ một transaction" ghi là đã được user chấp nhận (đầu file,
  mục Q1, Rủi ro, Câu hỏi mở, mục dựng đồng bộ); thêm mặc định cho OPTIONAL của leader-r2 (xem dưới). Không đổi nội dung thiết kế khác.
- `plan/20261125-2140-agent-loop-task-testing/plan.md`: thêm 10 dòng phase 07-16 (`pending`) vào bảng Phase; "Việc tiếp theo" số 5 ghi
  đã thiết kế (ADR-047) và phase 07-16; câu về số phase và ánh xạ cập nhật; thêm ADR-047 vào "Tài liệu liên quan"; "Quyết định còn chờ
  người dùng" chỉ còn giới hạn container và `step_deadline`; thêm mục "Quyết định đã chốt (user, 2026-11-26)" ghi Password giữ nguyên
  (xem lại ở phase 05), `password=...` giữ từ chối, audit route policy thêm (phase 12), và các quyết định ADR-047. Frontmatter và
  dòng phase 06 giữ nguyên.

## Mặc định cho OPTIONAL của leader-r2 (nơi 10): ĐỒNG Ý
Đã ghi vào bảng nơi 10 (ADR-047), đoạn ngoại lệ ADR-002, mục Rủi ro và hàng B6: nếu B0 (phase 07) thấy giá trị gõ nằm trong
`playwright-output` thì loại excerpt của run `contains_test_values` khỏi evidence gửi model. Lý do: cùng tinh thần guard nơi 11-12 và
cam kết "không gửi tới model" không nên tuỳ kết quả đo. Phase 13 tiêu chí 4-5 thực hiện (có nhánh "không cần, ghi bằng chứng").

## File phase đã tạo (10) — đường dẫn đầy đủ trong `plan/20261125-2140-agent-loop-task-testing/`
`phase-07-verify-trace-assumptions-spike.md`, `phase-08-agent-task-trace.md`, `phase-09-session-consistency-report.md`,
`phase-10-verified-assertion-candidates.md`, `phase-11-linear-renderer-provenance.md`, `phase-12-audit-project-policy-route.md`,
`phase-13-review-boundary-adr002-guards.md`, `phase-14-create-draft-api.md`, `phase-15-dashboard-draft-review.md`,
`phase-16-end-to-end-fixture.md`. Định dạng theo phase-02/03 (frontmatter `phase,title,status: pending,owner,qa,dependencies`; mục
Mục tiêu / Tiêu chí xong / File liên quan / Không làm / Rủi ro). Đường dẫn file hiện có đã kiểm tồn tại bằng `ls`; file mới ghi rõ "Mới".
Mỗi phase dẫn mục ADR-047, nêu convention (`AGENTS.md`, `docs/code-standards.md`) và graph phải đọc/cập nhật; phase 08 lập graph
`agent-task-draft`; phase 13 ghi chữ sửa ADR-002 phải được user duyệt trong phase đó; phase 07 là spike không đổi code.
Lưu ý đã kiểm: repo không có `docs/api-conventions.md` (phase 09 ghi rõ), `agent_steps` đã có ở `repositories.py:1278`.

## Owner `-junior`
- **Phase 12 = `be-developer-junior`**: sửa một hàm trong một route (`routes/generation.py:154-177`), một file test mới, không đổi
  schema/migration/contract/response; repository không đổi chữ ký (đọc giá trị cờ trước bằng `get_policy`); có mẫu audit sẵn
  (`application/vision_policy.py`). Đáp ứng điều kiện "≤ ~5 file, không schema/public contract".
- Các phase khác giữ `be-developer`/`fe-developer`/`both`: 08, 11 thêm contract chung hoặc đổi contract (additive); 09, 14 thêm route
  công khai; 10 đụng vòng agent; 13 siết quyền duyệt và sửa ADR; 15 nhiều file dashboard; 16 chạy stack và hai actor.

## Quyết định thiết kế nhỏ trong file phase (PM nêu để phiên chính biết, không đổi ADR)
- Phase 10: chữ ứng viên lưu bằng khoá phụ cộng thêm (đề xuất `verified_text`) trong dict `task_assessment` ngay trước
  `uow.finish(...)`, không sửa `domain/vision_task_assessment.py` (ADR-047 mục "Không thay đổi"), không migration; nếu không khả thi thì
  ESCALATE, không tự thêm cột. ADR chỉ nói "lưu ứng viên", chưa nêu nơi; đây là chi tiết thực thi.
- Phase 11: giá trị làm `validate_playwright_test_source` từ chối (ví dụ chứa từ `process`) trả mã `input_value_rejected_by_source_policy`.
- Phase 13: guard `revised-draft`/evidence nhận biết qua khoá `contains_test_values` thêm vào `test_cases.specification` lúc duyệt
  (không đổi schema bảng).

## Bảng phase code (bản cuối, đã ghi vào plan.md)

| Phase | Tên | Owner | QA | Phụ thuộc | ADR-047 |
| --- | --- | --- | --- | --- | --- |
| 07 | Spike kiểm chứng giả định (không đổi code) | none | skip | 06 | B0 |
| 08 | Gói vết `AgentTaskTrace` v1 (không bảng/migration); lập graph `agent-task-draft` | be-developer | required | 07 | B1 |
| 09 | Báo cáo nhất quán giữa các phiên (endpoint đọc) | be-developer | required | 08 | B2 |
| 10 | Ứng viên assertion do controller kiểm chứng | be-developer | required | 08 | B3 |
| 11 | Renderer tuyến tính + provenance additive | be-developer | required | 08, 10 | B4 |
| 12 | Audit event route policy | be-developer-junior | required | 06 | B5 |
| 13 | Ranh giới duyệt, guard, sửa ADR-002 (user duyệt chữ) | be-developer | required | 11, 12 | B6 |
| 14 | API tạo bản nháp (một transaction) | be-developer | required | 09, 11, 13 | B7 |
| 15 | Dashboard yêu cầu và duyệt | fe-developer | required | 14 | B8 |
| 16 | End-to-end trên fixture, hai actor, ca âm | both | required | 15 | B9 |

## Graph
Không tạo/sửa graph trong lượt này (chỉ tài liệu và plan). `hgraph check --changed` không chạy. Graph `agent-task-draft` do phase 08 lập.

## Không còn câu hỏi mở
Không có `NEEDS_USER_INPUT`. Việc còn lại cho phiên chính: chốt phase 06 (`completed`) sau khi xem báo cáo này.
