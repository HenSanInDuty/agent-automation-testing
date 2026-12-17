STATUS: DONE

Cập nhật `progress.html` (chỉ dùng Edit, không publish, không nạp skill artifact-design):
- Bảng trạng thái: dòng 08 thành "Hoàn thành", thêm link `#phase-08`, ghi leader PASS r1, QA FAIL r1 rồi PASS r2 (199 passed).
- Thêm một section `phase-08` trước `<!-- PHASE-SECTIONS-END -->`, cùng cấu trúc/class với phase 07: mục tiêu và người làm, diff thật, DB, kiểm thử (199/0/0, replay DB 217 = 169/3/45), diễn biến review, quyết định, convention và graph, ponytail, nợ/việc chờ user, kết luận, phase kế tiếp.
- Kiểm cân thẻ trong section mới: section, div, table, tbody, thead, tr, td, th, ul, ol, li, pre, p, h3, a, strong, code đều khớp mở/đóng.

Số liệu diff lấy từ `wc -l` và `git diff --stat -- docs/graphs/README.md` (README +4 −3; 3 dòng đếm file khác do hgraph sync). Báo cáo không có dòng `net:` và không có gợi ý ngoài phạm vi; trong code có đúng 1 comment `ponytail:` (domain/agent_task_trace.py:73).
Không có tiến trình/stack nào được mở. Không ghi được `.log` bằng append (chỉ Write/Edit): các bước ghi gộp ở `artifact-r1.log`.
