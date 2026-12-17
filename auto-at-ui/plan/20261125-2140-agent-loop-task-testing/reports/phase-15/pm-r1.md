STATUS: DONE

# PM r1 - ASK_PM phase 15: độ dài mong đợi (`text_chars`) của bước `type`

## Bằng chứng
- Phase 15 mục tiêu (`phase-15-dashboard-draft-review.md:20`) và ADR-047 (`:153-154`) đều nói form liệt kê "tên locator và độ dài mong đợi". Nhưng 6 tiêu chí xong của phase 15 (`:28-39`) không có tiêu chí nào đòi độ dài; "Không làm" (`:59`) cấm sửa Python/contract.
- `GET /explorations/{id}/trace` (`api/v1/routes/vision.py:768`) là replay trace phân trang chung, không có `text_chars`; `text_chars` chỉ nằm trong step log (`vision_agent_loop.py:216-223`) và gói vết nội bộ phase 08. Phase 14 không có route đọc gói vết. FE không có cách hợp lệ để lấy giá trị này; đúng là thiếu hợp đồng BE, không phải lỗi FE.

## (a) Phase 15 có đạt khi chỉ hiện tên locator + bộ đếm ký tự không?
Có, **đạt có nợ**. Lý do: mọi tiêu chí kiểm chứng được (1-6) đều thoả; phần thiếu là một vế của câu mục tiêu mà luật "Không làm" chặn FE tự bù. FE không được suy đoán độ dài (không đọc từ chữ task, không đoán), không dựng route giả. Điều kiện để đóng phase 15 kiểu này:
1. Báo cáo FE ghi rõ nợ: "form chưa hiện độ dài mong đợi; người nhập chỉ biết sai sau `input_value_mismatch`".
2. Form hiển thị thông báo lỗi `input_value_mismatch` đủ rõ chỉ ra bước nào sai (nếu API trả step index; nếu không, nói chung). Đã có theo báo cáo FE.
3. Không hiển thị chữ nào ngụ ý độ dài (không placeholder giả).
Hệ quả chấp nhận được: UX kém (thử-sai), không phải lỗi an toàn; draft không bao giờ chứa giá trị suy đoán (ADR-047 `:298`).

## (b) Phần BE thiếu nên đi đâu
Khuyến nghị: **phase mới nhỏ "15b" (be-developer, additive), chạy sau phase 15 và TRƯỚC phase 16**; ghi nợ vào plan.md bảng phase. Không gộp vào phase 16.
- Vì sao không gộp 16: phase 16 là end-to-end trên fixture (file phạm vi: tests, scripts); nhét thay đổi contract vào đó trộn hai mối quan tâm và làm e2e chạy trên API chưa ổn định. Nhưng phase 16 nên *dùng* trường mới (ca e2e: form hiện đúng độ dài), nên 15b phải chặn 16.
- Vì sao không để thành nợ vô thời hạn: ADR-047 đã được user duyệt với "độ dài mong đợi" là một phần thiết kế (Q1), bỏ im lặng là lệch ADR.
- Phạm vi 15b (nhỏ nhất): thêm trường additive `type_steps: [{step_index, locator_name, text_chars}]` (đúng thứ tự gói vết) vào response mà FE đã gọi để dựng báo cáo nhất quán/điều kiện tạo draft của phase 14 nếu response đó có sẵn; nếu không có chỗ tự nhiên thì một route GET riêng dưới `/vision/explorations/{id}/test-draft/inputs`. Không thêm vào `/trace` (phân trang, replay chung, đổi shape sẽ chạm contract replay). Cập nhật `contracts/generation.py` (additive, không đổi version nếu chỉ thêm trường tuỳ chọn; nếu contract có version thì nêu rõ), test route, graph `agent-task-draft` và `vision-exploration`; FE sau đó thêm vài dòng ở `typeSteps` + hiển thị (do fe-developer, một vòng ngắn, có thể nằm cùng 15b).
- Tiêu chí xong 15b: (1) response trả đúng số bước và thứ tự bằng với bước mà POST tạo draft kiểm (cùng nguồn dữ liệu, không hai cách suy ra); (2) trường không chứa giá trị gõ, ref `version:n`, toạ độ (giữ test quét của phase 08); (3) cùng quyền và tenant với tạo draft; (4) form hiện "tối đa/đúng N ký tự" và test FE cho trạng thái này.

Việc plan cần ghi (do leader/PM làm khi được giao sửa plan, tôi không sửa): thêm dòng phase 15b vào bảng phase của plan.md, chặn 16; thêm câu nợ vào phase 15 phần "Rủi ro".

## (c) Rủi ro khi lộ `text_chars` ra client
Rủi ro thấp, kèm điều kiện:
- Giá trị không bị lộ: chỉ là độ dài số nguyên. ADR-047 `:356` chỉ cấm giá trị gõ, không cấm độ dài; ADR `:152-154` còn yêu cầu hiện nó.
- Độ dài đã lộ qua oracle: API hiện từ chối `input_value_mismatch` cho người có quyền; người đó thử-sai được. Lộ trực tiếp không thêm khả năng đáng kể.
- Điều kiện bắt buộc: (1) cùng kiểm quyền với tạo draft (`SUBMIT_GENERATION`) và tenant, không rộng hơn endpoint trace hiện hành; (2) `Cache-Control: private, no-store` như `vision.py:793`; (3) không đưa vào log/audit chứa body; (4) không trả cho phiên chưa đủ điều kiện (không có draft thì không có form).
- Lưu ý nghiệp vụ: độ dài của mật khẩu thật mà agent đã gõ trên site thật có thể làm lộ độ dài mật khẩu cho người xem. ADR Q1 chấp nhận tài khoản dùng một lần và chỉ site có cờ owned test target; vẫn nên chỉ trả khi project bật cờ (`input_value_not_allowed` đã dùng cờ này). Nếu cờ tắt, không trả `type_steps` (trả rỗng + lý do) - thống nhất với hành vi POST.
- Không cần user quyết: không có lựa chọn nghiệp vụ chưa trả lời. Phân phase là quyết định kế hoạch của PM.
