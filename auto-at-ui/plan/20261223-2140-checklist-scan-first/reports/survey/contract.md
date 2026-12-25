# Contract: quét trang trước, rồi mới đọc checklist (scan-first)

Ngày 2026-12-23. User: "vẫn khó xài quá. có thể nào cho agent quét 1 lần qua web -> build locator tree -> sau đó đọc checklist. Có thể kết hợp cả phần thông tin của API để check nữa đc k", rồi "đồng ý theo đề xuất của bạn, viết plan đi".

Ba điều user đã đồng ý:

1. Phạm vi quét: lần tải đầu của trang đích ở hai khung desktop và mobile, không bấm gì.
2. Dữ liệu API gửi cho Claude: chỉ địa chỉ, trạng thái, tên trường JSON. Giá trị thật ở lại trong hệ thống.
3. Viết plan chia phase cho user duyệt trước; checklist cũ vẫn chạy được trong lúc chuyển.

## Outcome

Sau khi tải file và nhập địa chỉ trang, một thao tác ("quét và lập kế hoạch") cho ra kế hoạch trong đó mỗi dòng kiểm tra tự động trỏ vào một phần tử đã quét (bằng mã phần tử), phần tử đó có locator đã được kiểm là khớp đúng một ở từng khung. Người duyệt thấy ảnh cắt của phần tử ngay trên màn hình duyệt và chỉ phải xem các dòng Claude không chắc hoặc không gắn được. Bước "Find the elements" không còn là bước riêng cho các dòng đã gắn vào bản đồ. Các request trang gọi lúc quét được ghi lại và dùng cho dòng kiểu đang tải / rỗng / lỗi và cho kiểm tra mới.

## Constraints

- Quét bằng script Playwright tất định, chỉ đọc: không bấm, không điền form, không gửi gì. Hover được phép (các check hiện nay đã hover). Không dùng AI agent để quét.
- Trang đích ngoài danh sách origin được phép của project thì không quét. Tắt được bằng setting và theo từng yêu cầu.
- Gửi cho Claude: bản đồ phần tử (mã, loại, tên, vùng, hiện/ẩn) và bản đồ request (method, đường dẫn, trạng thái, kiểu nội dung, tên trường JSON). Không bao giờ gửi giá trị JSON, cookie, header, query có giá trị.
- Cổng duyệt của ADR-049 giữ nguyên. Kết quả đạt / không đạt chỉ đến từ check tất định lúc chạy; dữ kiện lúc quét chỉ là xem trước.
- `harden` chỉ hạ cấp, không bao giờ nâng. Mã phần tử không có trong bản đồ thì dòng bị hạ.
- Checklist cũ (kế hoạch tả phần tử bằng `TargetRef`) vẫn tìm phần tử, duyệt, chạy như trước; hash kế hoạch đã lưu không đổi.
- Hợp đồng `TestExecutionRequest` / `TestExecutionResult` giữ nguyên hoặc đổi có phiên bản. Prompt nằm trong `apps/control-plane/agents/prompts/`, đổi hành vi thì tăng phiên bản. Ba service Python build lại cùng nhau.
- Một lần quét có giới hạn thời gian và kích thước; trang không quét được thì vẫn lập kế hoạch được như hiện nay (D20/D21).
- mongchiton.vn là production: chỉ đọc. Máy host ít RAM: mỗi lúc một việc nặng.

## Non-goals

- Dòng so với thiết kế (không có nguồn thiết kế), dòng cần tài khoản.
- Thứ chỉ hiện sau khi bấm: tab, slide, pop-up, kết quả tìm kiếm. Không quét trang khác của site.
- Nhận diện phần tử bằng vision hay LLM.
- Bỏ cách sửa tay hiện có (tả phần tử, ô "Part of the page"): vẫn giữ cho dòng không gắn được.
- Thay đổi dòng loại agent và luật 2.

## Acceptance criteria

1. Một yêu cầu lập kế hoạch trên trang fixture tạo đúng một lần quét (desktop và mobile) và lưu bản đồ: mỗi phần tử có mã, loại, tên, vùng, locator khớp đúng một ở khung đó khi chạy lại, hiện/ẩn, ảnh cắt.
2. Câu trả lời của Claude dùng mã phần tử; mã không có trong bản đồ bị từ chối và dòng bị hạ cấp, không bao giờ được nâng.
3. Dòng check gắn với mã phần tử sinh ra spec dùng đúng locator của bản đồ; chạy trên fixture cho đúng kết quả mong đợi (có ca đạt và ca không đạt).
4. Checklist mà mọi dòng check đều đã gắn đi từ "đã lập kế hoạch" tới "chờ duyệt" mà không cần bước tìm phần tử; dòng tả tay vẫn cần bước đó.
5. Màn hình duyệt hiện ảnh cắt cho từng dòng đã gắn, có bộ lọc "cần xem", ở cả desktop và mobile.
6. Bản đồ request được ghi; payload gửi Claude không chứa giá trị JSON nào (kiểm bằng một giá trị đánh dấu).
7. Kiểm tra mới (request lỗi, link hỏng, ảnh không tải, chữ trên trang so với trường của API) có ca đạt và ca không đạt trên fixture.
8. Checklist cũ, kế hoạch không có mã phần tử, vẫn tìm phần tử, duyệt, chạy như trước (hồi quy).
9. Quét hỏng hoặc quá giờ: vẫn lập kế hoạch được, màn hình nói rõ trang không quét được.
10. Trang đổi sau khi quét (locator không còn khớp đúng một lúc chạy): dòng báo không tìm thấy, không bao giờ báo đạt.
11. Đo trên checklist `437f7a10`: số dòng đã gắn, số dòng cần xem, so với mốc D21 (54 check, 49 dòng mọi target khớp đúng một theo ước lượng).
