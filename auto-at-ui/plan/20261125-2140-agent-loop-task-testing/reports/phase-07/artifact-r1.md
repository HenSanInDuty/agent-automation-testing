STATUS: DONE

# Phase 07 — cập nhật progress.html (artifact-r1)

Chỉ sửa `plan/20261125-2140-agent-loop-task-testing/progress.html` bằng Edit. Không publish, không commit. Đã đọc lại vùng cần sửa trước khi Edit (ghi chú leader vòng 2 ở phase 06 đã đổi; không đụng).

## Đã sửa
- Hàng 07 trong bảng trạng thái: Hoàn thành, link `#phase-07`.
- Thêm section `#phase-07` trước `<!-- PHASE-SECTIONS-END -->`: mục tiêu và người làm, sáu kết luận (kèm phạm vi đo và ghi chú 4c của leader), quyết định của user (Q11 và job retention, nguyên văn), diff thật, DB, kiểm thử, convention và graph, ponytail, kết luận leader, nợ ghi nhận, phase kế tiếp.
- Section phase 06 không sửa.

## Số liệu thật
- reports/phase-07: 253 dòng .md (runner 159, leader 51, pm 35, user-answers 8) + 16 dòng .log = 269.
- Số dòng hiện tại: phase-07 77, ADR-047 548, phase-08 86, phase-13 96, phase-16 77; plan.md numstat so HEAD +48 −19. Các file ADR và phase 07–16 chưa track nên không tách được +/− riêng của phase 07; trang ghi rõ và nêu số đo cũ ở phase 06 để so.
- hgraph check: exit 0, "✔ Không có vấn đề." (7 graph, 530 file). hgraph check --changed: exit 1, "File vừa đổi: 18", `uncovered-changed` liệt kê 15 file của phase 02–04, không file nào của phase 07.

## NEEDS_PERMISSION
Không có.
