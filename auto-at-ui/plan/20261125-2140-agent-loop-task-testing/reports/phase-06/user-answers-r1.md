# Phase 06 — trả lời của user cho NEEDS_USER_INPUT trong pm-r1.md

Ngày 2026-11-26, qua AskUserQuestion ở phiên chính. User chọn phương án khuyến nghị của PM cho cả 9 câu.
Đây là quyết định cho từng câu hỏi, **chưa phải** lời duyệt toàn bộ thiết kế (tiêu chí xong 4 vẫn mở).

| Câu | Quyết định của user |
| --- | --- |
| Q1 Giá trị test lưu ở đâu | A — literal trong `playwright_test_source`, chỉ cho project bật cờ FE test, người duyệt xác nhận tài khoản dùng một lần; phải sửa ADR-002. Phương án B (bộ dữ liệu test mã hoá, runner tiêm) để sau |
| Q2 Selector | A — locator đã bind/xác minh của worker; ô có nhãn nhạy cảm bị chặn |
| Q3 Số phiên | A — một phiên nguồn + báo cáo nhất quán của các phiên cùng (project, target_url, intent_hash); từ chối dưới ngưỡng cấu hình (khởi điểm 90%) |
| Q4 Nhãn "Password" | A — giữ nguyên chính sách redaction; xem lại khi phase 05 trên FE thật cho thấy cần |
| Q5 Task `password=...` | A — giữ từ chối |
| Q6 Audit route policy | A — thêm audit event cho route policy (cả trường mới lẫn cũ), thành một phase code |
| Q7 Người duyệt | B — người duyệt khác người yêu cầu và có vai reviewer/project_admin/tenant_admin cho loại bản nháp này (theo ADR-004) |
| Q8 Chữ kỳ vọng assertion | A — controller đối chiếu trích dẫn trong check `met` với chữ trang/tên control đã thấy trong phiên, chỉ giữ cái khớp |
| Q9 Phiên `not_achieved` | A — không sinh bản nháp "kỳ vọng fail" ở bản đầu |
| Q10 Source có tài khoản test ở test_runs.request / outbox_events.payload / workflow Temporal (hỏi sau leader-r1, 2026-11-26) | A — chấp nhận lưu nguyên văn ở các nơi đó; chặn đường gửi source có tài khoản tới model; ghi đủ danh sách nơi lưu vào đoạn ngoại lệ ADR-002. Không thêm phase che source ở dispatch |

## Duyệt thiết kế (2026-11-26, sau leader-r2 PASS)

- User **duyệt ADR-047** bằng AskUserQuestion: "Duyệt, thêm phase 07–16 vào plan". ADR chuyển `accepted`.
- User **chấp nhận** lựa chọn của PM: người yêu cầu nhập giá trị test trong request tạo bản nháp (qua HTTP body); cần hai actor (yêu cầu và duyệt) cho một vòng.
