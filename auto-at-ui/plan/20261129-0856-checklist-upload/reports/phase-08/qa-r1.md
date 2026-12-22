STATUS: BLOCKED
QA VERDICT: FAIL

Phase 8 QA r1. Chi tiết đầy đủ: `plan/20261129-0856-checklist-upload/qa/phase-08/test-report.md` và `test-cases.md` (cùng thư mục có ảnh 1280x720 và 390x844).

Tóm tắt
- Unit dashboard 112/112 (skipped 0); tsc dashboard + worker exit 0; eslint dashboard exit 0.
- Spec phase 8 + phase 4 với API giả: 55 passed, 0 skipped, 0 failed (31 + 24). Cổng 3108 đã dừng.
- hgraph: 7 file phase 8 thuộc graph `vision-dashboard` (check sạch); `check --changed` còn 128 `uncovered-changed` của phase khác (không drift/stale), chờ graph phase 11.
- Stack thật (:3000 / :7000, fixture `http://task-target:7300/checklist`): tải lên, map, tạo checklist OK (`85d56474-0557-4c6f-80df-712896f556d2`, 15 dòng, Parsed). Phân tích: server trả `failed / bridge_model_unavailable` (claude_cli / claude-opus-5-5; bridge `online:false`, `model_access: unverified`), UI hiện "The last analysis failed — Reason: bridge model unavailable"; bấm lại cùng kết quả. `PUT /rows` khi state `parsed` = 409 `not_analyzed` nên không có đường vòng hợp lệ; các bước sửa dòng, resolve, duyệt bằng actor thứ hai, chạy, ma trận, ảnh chụp, tải xlsx chưa đi được. `/checklists/<id lạ>` = 404 "Not available". `scrollWidth` 20/20 lần đo không tràn.
- Không phát hiện lỗi code phase 8.

NEEDS_USER_INPUT
- Việc cần: export lại token cho Claude bridge (phiên chính lo) để analysis qua `claude_cli` dùng được.
- Mở khoá: QA chạy tiếp từ `node .pytest-artifacts/phase-08/drive.mjs analyse` trên checklist `85d56474-0557-4c6f-80df-712896f556d2` rồi đi resolve/duyệt/chạy/ma trận/xlsx (script cần thêm các stage này), sau đó ra PASS.
