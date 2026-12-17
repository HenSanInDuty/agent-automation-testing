# Phase 5 — test report (QA r2: TC-09 + đếm request + phiên kết thúc)

QA VERDICT r2: PASS (TC-09 pass, phiên kết thúc đúng; các mục khác giữ kết quả r1)

- TC-09 (dashboard rebuild có `createHeldCache`): 2 phiên fixture mới, mở trang ngay khi gửi. Phiên `51aad247…`: 2 frame, mỗi frame 1 request (`ae005396…`, `b44eb1f0…`). Phiên `…` trong `r2-sid2.txt`: 2 frame, mỗi frame 1 request (`7eda9d4a…`, `7f3dd9e5…`). Kiểm hai nguồn: `agent-browser network requests` và `docker logs auto-at-ui-control-plane-1 | grep operation-frames/<id>` (4 id, mỗi id đúng 1 dòng). r1: 4 và 2 request/frame.
- Đếm request phiên đang chạy (phiên 2, mở 21:20:12, đo tới 21:21:13, ~61 s, phiên chạy xong trong khoảng này): 113 request tổng gồm tài nguyên trang, 77 request `/api/v1/` (providers 13, result 12, trace 9, locators 9, screen/stream 5). r1: 54 request/59 s theo cách đếm khác (không rõ có tính tài nguyên trang không) nên KHÔNG so sánh được; baseline trước sửa: KHÔNG ĐO (không có build cũ). Số này chỉ báo cáo, không phải tiêu chí pass.
- Phiên kết thúc: API `state=completed` ở cả hai phiên; trang hiện "3 thao tác hoàn tất · 0 lỗi …", không kẹt "đang chạy". Chưa chụp ảnh r2.
- KHÔNG ĐO: ảnh chụp r2; lint/unit (developer báo 249/249, tsc 0, eslint 0, không chạy lại); `hgraph check --changed` (false positive cây bẩn như r1, không đổi).
- Dữ liệu: `r2-req-all.txt`, `r2-req-t60.txt`, `r2-sid*.txt` trong thư mục này. Đã đóng agent-browser (`close --all`).

---

# Phase 5 — test report (QA r1)

QA VERDICT: FAIL (14 mục: 12 pass, 1 fail TC-09, 1 chỉ thông tin TC-08)

Fail: checklist "Cùng một frame không tải hai lần". Log control-plane: phiên đang chạy tải frame `4f65588e…` 4 lần trong 11 s, `d3746d4b…` 2 lần; phiên huỷ và một lần tải khác 2 request cách nhau 4-13 ms. Tải mới phiên đã xong: 1 request (5/5). Nghi do `release?.()` chạy trước `holdFrame` cho cùng frame trong effect của `ScreenImage` (`vision-live-screen.tsx` ~dòng 166-168): refs về 0 thì abort + xoá Map rồi tải lại; chưa chứng minh bằng debug, chỉ là suy luận từ mã và log. Hậu quả: ảnh vẫn hiện đúng, chỉ thừa request. Không thấy ảnh "lần bấm cuối" trắng.

## Đo
- 59 s trong phiên đang chạy (21:10:12-21:11:11): 54 request hoàn tất (~55/phút; 29 trong 25 s đầu = ~70/phút). Ước tính trước sửa 60-110/phút (khảo sát): không dựng lại được bản cũ, KHÔNG ĐO baseline. Số lượt làm mới: result 9, trace 8, locators 8 cho 21 sự kiện (trước sửa mỗi sự kiện 1 lượt 4 GET theo khảo sát, tức ước tính ~21 lượt). `vision/providers` 12 lần trong 59 s là nguồn lớn nhất còn lại.
- 400 px: không tràn ngang (xem TC-06), chưa xem ảnh dài bằng mắt.
- Hai timeline/hai SSE ở trang v4: 1 timeline, 1 EventSource.
- Huỷ giữa lúc thao tác: không có route huỷ HTTP; dùng phiên `653fdb83…` do QA phase 4 đặt `state='cancelled'` trong DB (mô phỏng). Người dùng thấy: timeline "Queued, Starting, Browser operation recorded (Took 1.4s), Advisory exploration unavailable" cộng dòng đỏ lý do ở đầu; bảng thao tác 1 thao tác "Open page Performed". Thao tác dở chạy xong trước khi huỷ có hiệu lực nên không còn thao tác dở nào để biến mất; chưa kiểm huỷ thật.

## Không đo / chưa test
- Phiên cũ "trước sửa" dùng phiên cũ trong DB, không phải build cũ.
- Nhãn "polling" trên trang run: chỉ unit test.
- Lint không chạy lại; `origin.observed` dạng `origins`: chỉ unit test.
- Mock `/auth/me` trong trình duyệt là cách vượt đăng nhập, không phản ánh đăng nhập thật.
- Harness 3108 không dùng (thuộc plan checklist, không có màn vision).

## Graph
`hgraph check`: exit 0, "10 graph, 747 file source, Không có vấn đề". `hgraph check --changed`: exit 1, 242 file `uncovered-changed` do cây bẩn (false positive đã biết, trong đó file QA mới `tests/live_qa_log_redesign_p5.py` không thuộc graph).

## Tài liệu
`qa/phase-05/test-cases.md`, ảnh `qa/phase-05/*.png`, request log `req-t25.txt`/`req-t55.txt`, automation vận hành `tests/live_qa_log_redesign_p5.py`. Đã đóng agent-browser; không còn tiến trình QA.
