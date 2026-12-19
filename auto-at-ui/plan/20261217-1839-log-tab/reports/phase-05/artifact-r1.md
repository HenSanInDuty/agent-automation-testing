STATUS: DONE

Đã cập nhật `progress.html` bằng Edit (không viết lại trang, không publish):
- Bảng "Trạng thái 6 phase": phase 5 = xong, leader PASS, QA PASS vòng 2 (có link `#phase-5`); đoạn dưới bảng đổi thành ĐIỂM DỪNG BẮT BUỘC; sub-title và meta cập nhật.
- Thêm `<section id="phase-5">` sau phase 4: mục tiêu và ai làm, diff thật (log-panel.tsx +179 bằng wc -l; vision-session-detail.tsx +20/-3; spec +361/-1; manifest +2/-2 với 1 dòng của phase này; graph +152/-120 có ghi rõ phần lẫn của phase trước), DB, test, chênh skipped=3, đếm request, bảng contrast, convention, graph, ponytail, quyết định thiết kế, kết luận leader/QA, hộp "Nợ ghi nhận", chưa kiểm được, điểm dừng, link qa/phase-05/test-report.md.

Số liệu lấy từ git diff --stat/--numstat và wc -l chạy lại lúc viết, và từ các báo cáo trong reports/phase-05 và qa/phase-05. Không chạy lại test.
