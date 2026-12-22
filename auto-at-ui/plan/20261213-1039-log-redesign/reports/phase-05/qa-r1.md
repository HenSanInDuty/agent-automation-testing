STATUS: FAIL

QA VERDICT: FAIL
GRAPH: `hgraph check` exit 0 (10 graph, 747 file, không vấn đề); `hgraph check --changed` exit 1, 242 file uncovered-changed do cây bẩn (false positive đã biết)
Đã test: 14 — pass 12 / fail 1 (TC-09) / 1 chỉ thông tin (TC-08)

FAIL:
- TC-09 — mở phiên đang chạy, đếm request frame → 1 request/frame vs thực tế frame `4f65588e-ec04-4206-a352-0644c4554799` 4 request (14:10:35.688, :35.707, :38.787, :46.006), `d3746d4b-9bc4-47d5-b07e-b9e80cb5c1b2` 2 request, trong log control-plane (phiên `88433c62-a2c7-4c11-90df-b821b15c0ef3`); phiên huỷ `653fdb83…` 2 request cách 4 ms. Tải mới phiên xong: 1 request (5/5). Nghi `release?.()` trước `holdFrame` trong effect của `ScreenImage` (`vision-live-screen.tsx` ~166-168) làm refs về 0 rồi tải lại (suy luận, chưa debug). Repro: `.venv/Scripts/python.exe tests/live_qa_log_redesign_p5.py submit "Task UI fixture"`, mở `/agent?vision=<id>`, đếm `docker logs auto-at-ui-control-plane-1 | grep operation-frames/<frameId>`.

Đo (chi tiết ở qa/phase-05/test-report.md):
- 59 s phiên đang chạy: 54 request (~55/phút; ~70/phút ở 25 s đầu). Baseline trước sửa: KHÔNG ĐO (không có build cũ). 21 sự kiện → 8-9 lượt làm mới, phiên cuối hiện `completed`, không kẹt. `vision/providers` 12 lần/59 s là nguồn còn lại lớn nhất.
- 400 px: không tràn (scrollWidth 400, Notice 271 px); chưa xem ảnh bằng mắt.
- Trang v4: 1 timeline, 1 EventSource.
- Huỷ giữa thao tác: mô phỏng bằng DB (phiên của QA phase 4, không có route huỷ HTTP): dòng đỏ lý do ở đầu timeline, bảng thao tác còn 1 thao tác "Open page Performed", không có thao tác dở biến mất.
- Phiên cũ, thành công, lỗi, đang chạy, huỷ: ảnh trong qa/phase-05/. Unit 247/247 pass, tsc exit 0.

Chưa test được: nhãn "polling" trang run (chỉ unit), lint chạy lại, `origins` dạng mới (chỉ unit), huỷ thật qua UI, baseline trước sửa. Đăng nhập dashboard vượt bằng mock `/auth/me` trong trình duyệt; harness 3108 không dùng được (của plan checklist).

Tài liệu: qa/phase-05/test-cases.md, qa/phase-05/test-report.md, tests/live_qa_log_redesign_p5.py. Đã đóng agent-browser.
