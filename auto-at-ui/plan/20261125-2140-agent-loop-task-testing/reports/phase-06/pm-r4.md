STATUS: DONE

# Phase 06 — PM r4: ghi Q10 = A vào ADR-047

Chỉ sửa `docs/adr/047-assessment-to-playwright-draft.md` và ghi báo cáo này. Không sửa ADR-002/ADR khác, plan.md,
source/test/migration/contract; không commit; không mở tiến trình. Trạng thái ADR giữ `proposed`.

## Đã làm trong ADR-047
- Bảng "Quyết định của user (chốt 2026-11-26)" thêm dòng Q10: quyết định A (chấp nhận lưu nguyên văn ở `test_runs.request`,
  `outbox_events.payload`, workflow Temporal; chặn đường gửi source có tài khoản tới model; ghi đủ nơi lưu vào ngoại lệ
  ADR-002), phương án đã loại (B che bằng tham chiếu, C placeholder giải mã lúc gửi; vì đổi dispatch, thêm phase, nặng; Q1
  đã chấp nhận tài khoản dùng một lần), hệ quả (bảng 12 nơi, guard nơi 11-12, AC3).
- "Câu hỏi mở": gỡ khối Q10; nay ghi "không còn câu hỏi mở chặn thiết kế", mười câu đã chốt. Đầu file cập nhật tương ứng.
- Gỡ các chỗ viết "tuỳ Q10": đoạn "Phần chưa quyết" (nay ghi Q10 = A); đoạn ngoại lệ ADR-002 (bỏ câu "nếu user chọn
  che...", ghi danh sách đã được user chấp nhận); AC3 (outbox, `test_runs.request`, workflow nằm trong tập cho phép, bỏ nhánh
  "nếu che"); Redaction; phase B6 (không che source, Q10 = A); Rủi ro; Hệ quả (không có phase che source ở dispatch).
- Không đổi gì khác. Không có phase 17.

Còn lại cho user: duyệt bằng lời toàn bộ ADR-047 (tiêu chí xong 4), nên nêu riêng hai lựa chọn kỹ thuật của PM (giá trị
test do người yêu cầu nhập trong request tạo draft; dựng đồng bộ một transaction). Retention của outbox và history
Temporal chưa rõ, B0 đo; không đổi quyết định Q10.

## Bảng phase code đề xuất, bản cuối (CHƯA ghi vào plan.md, CHƯA tạo file phase)
Chỉ thêm nếu user duyệt ADR-047. Ánh xạ: B0-B9 của ADR tương ứng phase 07-16 của plan.md.

| Phase | Tên | Owner | QA | Phụ thuộc | Ghi chú (ADR) |
| --- | --- | --- | --- | --- | --- |
| 07 | Kiểm chứng giả định (spike, không đổi code): handoff cây so với chuỗi agent; locator cho `type`; trace/video/`playwright-output` có chứa giá trị gõ, excerpt tới model; retention outbox và history Temporal | none | skip | 06 | B0 |
| 08 | Gói vết task `AgentTaskTrace` v1: contract + hàm dựng tuyến tính thuần (không bảng, không migration); lập graph `agent-task-draft` | be-developer | required | 07 | B1 |
| 09 | Báo cáo nhất quán giữa các phiên (nhóm `project`, `target_url`, `intent_hash`; chỉ tỉ lệ đồng thuận; ngưỡng cấu hình khởi điểm 90%), endpoint đọc | be-developer | required | 08 | B2 |
| 10 | Ứng viên assertion do controller kiểm chứng (trích dẫn check `met` khớp chữ trang/tên control) | be-developer | required | 08 | B3 |
| 11 | Renderer tuyến tính + provenance additive (`agent_trace_source{session_id, trace_hash}`, `contains_test_values`, `owned_test_target`, `requested_by`) | be-developer | required | 08, 10 | B4 |
| 12 | Audit event cho route policy (`PUT .../policy`), độc lập | be-developer | required | 06 | B5 (Q6) |
| 13 | Ranh giới duyệt (`DECIDE_PROPOSAL`, khác người yêu cầu, xác nhận tài khoản dùng một lần) + guard `credentials_in_source` (sửa preflight, revised-draft) + sửa ADR-002 với danh sách đủ nơi lưu (user duyệt chữ) | be-developer | required | 11, 12 | B6 (Q1, Q7, Q10) |
| 14 | API tạo draft (CSRF, `SUBMIT_GENERATION`, idempotency theo `session_id` + hash gói, nhập giá trị test, một transaction, không migration) + test quét nơi lưu | be-developer | required | 09, 11, 13 | B7 |
| 15 | Dashboard: panel duyệt, form nhập giá trị theo bước `type`, hộp xác nhận | fe-developer | required | 14 | B8 |
| 16 | End-to-end trên fixture `task-ui` với hai actor + ca âm + đo độ ổn định của test | both | required | 15 | B9 |

Gợi ý chạy: 07 -> 08 -> (09, 10 song song; 12 song song từ khi duyệt) -> 11 -> 13 -> 14 -> 15 -> 16. Phase 05 (FE thật)
không phải điều kiện của 07-16.
## Graph
Không tạo/sửa graph (chỉ tài liệu). `hgraph check --changed` không chạy.

## Không còn câu hỏi mở
Không có `NEEDS_USER_INPUT`.
