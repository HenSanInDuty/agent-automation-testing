---
phase: 12
title: "Chạy thật trên mongchiton.vn"
status: pending
priority: P1
owner: both
qa: required
dependencies: [11]
---
## Mục tiêu
Đi hết luồng bằng file checklist thật (sheet Home) trên mongchiton.vn, chỉ đọc, và đo chất lượng thật: phân bố lớp, tỉ
lệ dòng người phải sửa, tỉ lệ kết quả sai khi kiểm tay. Phủ acceptance 10.

**Điều kiện bắt đầu:** bảng "Đồng ý chạy production" trong `plan.md` có dòng phase 12 ở trạng thái đã đồng ý, ghi ngày,
số run tối đa và số phiên agent tối đa. Chưa có thì phiên điều phối phải hỏi user (nêu số run dự kiến từ cỡ lô của
phase 5, số dòng agent và danh sách `agent_task` của chúng) rồi ghi câu trả lời vào bảng. Agent chạy nền gặp bảng chưa
ghi đồng ý thì trả `STATUS: BLOCKED` ngay, không chạy gì.

## Database Impact
Không đụng schema. Dữ liệu chạy thật nằm trong DB cục bộ.

## File liên quan
Tạo:
- `plan/20261129-0856-checklist-upload/reports/phase-12/` — báo cáo, số đo, kế hoạch đã duyệt (`RowPlan` JSON,
  `plan_hash`, `prompt_version`, model, SHA git), danh sách dòng kiểm tay. Báo cáo chỉ ghi số đếm và `row_no`, không dán
  nguyên văn nội dung dòng.
Sửa:
- `plan.md` — bảng đồng ý, trạng thái phase, mục kết quả.

Không sửa code sản phẩm.

## Luồng dữ liệu của phase này
File thật (đường dẫn ngoài repo) → tải lên qua dashboard → sheet `Home`, map cột A–G, URL `https://mongchiton.vn/` →
phân tích (Claude) → người xem bảng, sửa dòng sai → resolve → tài khoản thứ hai duyệt → chạy → kết quả → xuất xlsx.

## Convention áp dụng
`AGENTS.md` mục "Boundaries requiring user direction": chạm hệ thống production bên ngoài cần đồng ý của user. Memory
"mongchiton is the reference target": production, cờ `vision_owned_test_target` tắt, chỉ đọc; không đăng ký, nạp thẻ,
tải game, gửi form. Mục "Assistant token budget": theo dõi bằng một tiến trình, log trên đĩa.

## Graph liên quan
Không đổi graph. Đọc `docs/graphs/checklist-upload*` để biết đường chạy.

## Các bước thực hiện
1. Kiểm điều kiện bắt đầu. Xác nhận project mongchiton: allowlist chỉ có `https://mongchiton.vn`, cờ owned tắt.
2. Tải lên, phân tích. Ghi: phân bố lớp theo `check_kind`, số dòng `manual` theo lý do, thời gian và số lần gọi model.
3. Xem bảng: liệt kê `agent_task` của mọi dòng agent cho user xem trước; chuyển `manual` mọi dòng agent có ý định bấm
   đăng ký / nạp / tải. Ghi số dòng người phải sửa và loại sửa.
4. Resolve. Ghi số dòng `count` khác 1 theo viewport và số dòng phải sửa mô tả.
5. Duyệt bằng tài khoản thứ hai. Lưu kế hoạch đã duyệt ra JSON.
6. Chạy. Theo dõi tới `done`. Ghi: số run, thời gian tổng, kết quả từng trạng thái theo viewport,
   `blocked_external_origins` của mọi run, số phiên agent và trạng thái của chúng.
7. Lô có `fail` hoặc `error`: chạy lại đúng một lần bằng `only_failed_batches` cho `error`; với `fail`, tạo một lần chạy
   thứ hai của cả checklist và ghi cả hai kết quả, không chọn kết quả đẹp hơn.
8. Kiểm tay: 20 dòng `pass` chọn ngẫu nhiên (ghi hạt giống) và mọi dòng `fail`; với mỗi dòng xem ảnh chụp và trang
   thật. Ghi số `pass` sai, `fail` sai, `error` nhầm.
9. Xuất xlsx; mở bằng Excel hoặc LibreOffice; so entry với bản gốc.
10. Viết báo cáo; cập nhật `plan.md`.

## Unit test phải viết
Không có. QA lập bảng ca cho acceptance 10: ca dương (đi hết luồng) và các ca âm quan sát được (request ra ngoài
allowlist bị chặn và có trong `blocked_external_origins`; spec không chứa `click` / `fill` / `press`; không phiên agent
nào có operation gửi form).

## Tiêu chí xong (checklist)
- [ ] Bảng đồng ý trong `plan.md` có dòng phase 12 đã ghi trước khi chạy.
- [ ] Acceptance 10 có kết quả kèm bằng chứng: `run_id`, `blocked_external_origins`, kế hoạch đã duyệt dạng JSON.
- [ ] 0 dòng `pass` sai trong mẫu kiểm tay; nếu khác 0 thì phase FAIL và ghi nguyên nhân từng dòng.
- [ ] Số đo có trong báo cáo: phân bố lớp, tỉ lệ dòng phải sửa, tỉ lệ `fail` sai và `error` nhầm, thời gian tổng.
- [ ] Bản xuất mở được, không báo sửa lỗi.

## Rủi ro & tín hiệu nhận biết hỏng
- Trang production đổi trong lúc chạy (carousel, bài viết mới): kết quả dao động giữa hai lần; ghi cả hai.
- Tỉ lệ khớp nhầm phần tử cao: đây là phát hiện phải báo user nguyên trạng, kèm ví dụ; không sửa plan để che.
- Site chặn hoặc chậm bất thường khi có 2 run đồng thời: dừng, báo user, không tăng thử lại.
- Phiên agent `unavailable` hàng loạt: kiểm bộ nhớ worker và bridge Claude trước khi kết luận về code.
