STATUS: DONE

# Phase 06 — PM r2: cập nhật ADR-047 theo 9 quyết định của user

Nguồn quyết định: `reports/phase-06/user-answers-r1.md` (user chọn phương án khuyến nghị cả 9 câu, ngày 2026-11-26;
chưa phải lời duyệt toàn bộ thiết kế). Chỉ sửa `docs/adr/047-assessment-to-playwright-draft.md` và ghi báo cáo này.
Không sửa ADR-002 (hay ADR khác), plan.md, source/test/migration/contract; không commit; không mở tiến trình.

## Đã làm trong ADR-047
- Trạng thái giữ `proposed`; đầu file ghi rõ 9 câu đã chốt nhưng user chưa duyệt toàn bộ.
- Thêm mục "Quyết định của user (chốt 2026-11-26)": bảng 9 dòng, mỗi dòng có quyết định, một dòng phương án đã loại và
  lý do, hệ quả thiết kế. Xoá ba bảng ma trận "phương án theo quyết định đang chờ" (Q4/Q5/Q6), thay bằng mục ngắn "Hệ
  quả của việc giữ chính sách redaction (Q4, Q5)".
- "Câu hỏi mở" nay ghi: không còn câu hỏi mở chặn thiết kế.
- Contract 4 trường, Business flow, Data flow, Dùng lại/mới, Nhiều phiên, Ranh giới duyệt, Rủi ro, Hệ quả, phase code:
  cập nhật khớp quyết định.

### Điều chỉnh thiết kế theo từng quyết định
- Q1 (literal trong source, project bật cờ, người duyệt xác nhận): nêu rõ phần ADR-002 phải sửa
  (`docs/adr/002-generated-test-authority.md:16-20`, hai câu "Raw requests and credentials are not persisted or sent to
  a model" và "Login and supplied credentials are outside v1 scope") thành đoạn ngoại lệ có phạm vi; việc sửa nằm ở
  phase B6, chữ do user duyệt lúc đó, ADR-047 KHÔNG tự sửa. Thêm trường `acknowledge_disposable_credentials` vào
  `DecisionRequest` (additive).
- Q2: renderer chỉ dùng locator `verified`; bước thiếu locator thì từ chối `locator_unavailable`.
- Q3: một phiên nguồn + báo cáo nhất quán; ngưỡng cấu hình, khởi điểm 90%; báo cáo không tự chạy thêm phiên.
- Q4, Q5: không đổi redaction; ô "Password" chặn bước; giá trị không bao giờ trích từ chữ task.
- Q6: thành phase B5 độc lập (audit `project_policy.owned_test_target.enabled/disabled` và `project_policy.updated`;
  `set_policy` trả giá trị trước vì cần phân loại; `audit_events` không có cột payload nên không đổi schema).
- Q7: draft có `provenance.agent_trace_source` đòi `DECIDE_PROPOSAL` (đúng `reviewer`/`project_admin`/`tenant_admin`,
  người thật, `domain/authorization.py:44,50,61,110-114`) thay cho `DECIDE_GENERATION` (`routes/generation.py:350`), và
  `decided_by != requested_by`; không đổi ma trận vai; các loại draft khác giữ nguyên.
- Q8: phase B3, controller kiểm chứng trích dẫn check `met` với chữ trang/tên control đã thấy.
- Q9: `not_achieved` không sinh draft.

### Hai lựa chọn kỹ thuật của PM phát sinh khi áp quyết định (ghi trong ADR, không chặn)
1. **Giá trị test do người yêu cầu nhập trong request tạo draft**, kiểm độ dài khớp `text_chars`, chỉ đi vào source của
   draft/test case. Lý do: Q5 giữ nguyên nên không trích được từ chữ task; hệ thống không có giá trị đã gõ
   (`application/vision_agent_loop.py:216-223`); Q1 loại phương án người duyệt điền (chỉ người yêu cầu nhập, người
   duyệt xác nhận). Nếu user muốn nguồn khác, phải mở lại vì xung đột Q5.
2. **Draft dựng đồng bộ trong một transaction** (request `completed` + draft + audit), không qua outbox/processor
   `generation_events.py`, vì bộ dựng xác định không gọi model và giá trị test không được đi qua cột request hay hàng
   đợi. Idempotency theo (`agent_trace_id`, hash gói), không bao giờ băm hay so giá trị test.

Hệ quả cần user biết khi duyệt: vì người duyệt phải khác người yêu cầu, một actor duy nhất (tenant local chỉ có một
`tenant_admin`) không hoàn tất được vòng này; test E2E dùng hai actor (header local `X-Actor-Id`). Người yêu cầu cần
`SUBMIT_GENERATION`, vai `reviewer` không có quyền này (`authorization.py:44`), nên hai việc tự tách vai.

## Câu hỏi mở
Không còn câu hỏi thật sự chặn thiết kế. Không có `NEEDS_USER_INPUT`. Tiêu chí xong 4 (user duyệt bằng lời toàn bộ
ADR-047) còn mở.

## Bảng phase code đề xuất cho plan.md (CHƯA ghi vào plan.md, CHƯA tạo file phase)

Chỉ thêm nếu user duyệt ADR-047. Số phase tiếp theo sau phase 06; ánh xạ B0-B9 của ADR sang 07-16. Tên file gợi ý
`phase-NN-<slug>.md`. Cột Phụ thuộc theo số phase của plan.md (06 = ADR-047 được duyệt).

| Phase | Tên | Owner | QA | Phụ thuộc | Ghi chú (ADR) |
| --- | --- | --- | --- | --- | --- |
| 07 | Kiểm chứng giả định: handoff cây so với chuỗi agent, locator `type`, trace chứa giá trị gõ (spike, không đổi code) | none | skip | 06 | B0 |
| 08 | Gói vết task `AgentTaskTrace` v1: contract, dựng tuyến tính, bảng + migration, repository, bất biến; lập graph `agent-task-draft` | be-developer | required | 07 | B1 |
| 09 | Báo cáo nhất quán giữa các phiên (nhóm `project`, `target_url`, `intent_hash`; ngưỡng cấu hình khởi điểm 90%), endpoint đọc | be-developer | required | 08 | B2 |
| 10 | Ứng viên assertion do controller kiểm chứng (trích dẫn check `met` khớp chữ trang/tên control) | be-developer | required | 08 | B3 |
| 11 | Renderer tuyến tính + provenance additive (`agent_trace_source`, `contains_test_values`, `owned_test_target`, `requested_by`) | be-developer | required | 08, 10 | B4 |
| 12 | Audit event cho route policy (`PUT .../policy`), độc lập | be-developer | required | 06 | B5 (Q6) |
| 13 | Ranh giới duyệt (`DECIDE_PROPOSAL`, khác người yêu cầu, xác nhận tài khoản dùng một lần) + sửa ADR-002 (user duyệt chữ) | be-developer | required | 11, 12 | B6 (Q1, Q7) |
| 14 | API tạo draft (CSRF, `SUBMIT_GENERATION`, idempotency, nhập giá trị test, một transaction, cột `agent_trace_id` + migration) | be-developer | required | 09, 11, 13 | B7 |
| 15 | Dashboard: panel duyệt, form nhập giá trị theo bước `type`, hộp xác nhận | fe-developer | required | 14 | B8 |
| 16 | End-to-end trên fixture `task-ui` với hai actor + ca âm + đo độ ổn định của test | both | required | 15 | B9 |

Gợi ý chạy: 07 -> 08 -> (09, 10 song song; 12 chạy song song từ khi duyệt) -> 11 -> 13 -> 14 -> 15 -> 16. Phase 05 (FE
thật) không phải điều kiện của 07-16.

## Graph
- Không tạo hay sửa graph trong phase này. Lập mới `agent-task-draft` ở phase 08 (như r1); `vision-exploration` cập
  nhật ở phase 08, 12, 14; `vision-agent-loop` ở phase 10; đọc `vision-dashboard` ở 15 và `task-ui-stability` ở 16.
- `hgraph check --changed` không chạy (chỉ tài liệu).

## Việc cho phiên chính
1. Hỏi user duyệt toàn bộ ADR-047 (đặc biệt hai lựa chọn kỹ thuật của PM ở trên và hệ quả hai actor).
2. Nếu duyệt: đổi trạng thái ADR-047 thành accepted, thêm bảng phase 07-16 vào plan.md, tạo file phase; phase 06
   `completed`.
3. Nếu không duyệt hoặc muốn nguồn giá trị khác: gọi lại PM sửa ADR.
