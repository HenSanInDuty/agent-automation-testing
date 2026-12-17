STATUS: DONE

Đã sửa `plan/20261125-2140-agent-loop-task-testing/progress.html` (chỉ Edit, không publish):
- Bảng trạng thái: thêm dòng `row-17` (Hoàn thành, phụ thuộc 16); tiêu đề "18 phase" thành "19 phase".
- Thêm `<section id="phase-17">` trước `<!-- PHASE-SECTIONS-END -->`, theo khuôn phase 16 (eyebrow, block, bảng diff, pre, pill, note).
- Số +/- lấy từ `git diff --ignore-cr-at-eol --numstat` (file tracked: vision_agent_loop.py +63/-5, graph vision-agent-loop +102/-57) và `wc -l` (file untracked, số dòng toàn file). Ghi rõ là gộp phase 02-16; báo cáo developer không có số riêng nên không bịa.
- Chỉ F4/F5 và giới hạn đã biết theo nguồn. Không có comment `ponytail:` hay dòng `net:` trong báo cáo.
- Lưu ý: ADR-047 và graph agent-task-draft là file untracked (báo cáo dev ghi "sửa").
