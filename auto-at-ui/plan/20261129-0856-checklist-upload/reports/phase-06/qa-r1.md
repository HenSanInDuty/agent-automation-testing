STATUS: PASS
QA VERDICT: PASS

GRAPH: `hgraph check` = "Không có vấn đề". `hgraph check --changed` = 117 file vừa đổi, chỉ `[uncovered-changed]` (graph `checklist-upload` / `checklist-dashboard` dời tới phase 11 theo plan; giống phase 5); không drift, không stale-file. Đầu ra: `qa/phase-06/hgraph-check.txt`.

Đã test: 75 ca automation mới của QA + 63 ca dev = 138 ca có DB, pass 138 / fail 0; 22 nhóm case về phân loại, 19 về cổng duyệt, 9 về `accept_unresolved`, 6 về `plan_snapshot`, 7 về oracle stack (`qa/phase-06/test-cases.md`).

Đầu ra thật:
- QA file có DB: `75 passed in 33.09s`
- Ba file phase 6 có DB: `138 passed in 78.23s`; không DB: `83 passed, 55 skipped in 116.24s`
- Hồi quy `-k "checklist or run_use_cases or outbox or migration or handoff"` có DB: `605 passed, 2 skipped, 3165 deselected, 2 xfailed in 255.99s`
- `uv run ruff check .`: 11 lỗi, đều sẵn có (`run.py:292` và 10 ở `dump_xlsx.py`); 0 lỗi ở file phase 6 và file QA
- Stack `/checklist` (checklist `27bbd9f0-a232-422b-ba39-6b017d80e888`): `oracle mismatches: 0` (30 ô)
- Stack `/checklist-broken` (checklist `bfe67e87-9d40-4eab-a0c5-545c418760f8`): `oracle mismatches: 0` (30 ô)
- Thời lượng lô: score max 23,7 s, resolve max 17,2 s; mọi lô dưới 60 s. Lần kill 65 s của dev KHÔNG lặp lại trong 40 run của QA (một run duy nhất trong 3 giờ qua: `a619b1df-6073-446a-8367-ed8b7418920a`, của dev, 14:20 UTC); log worker không còn dòng `65000` nên không có gì để thu.

Dev phủ "Unit test phải viết" gần đủ; QA bổ sung: ma trận 1134 tổ hợp cho acceptance 5; 17 dạng `AUTOAT_ASSERT` ở giữa chuỗi (không có dạng nào thành `fail`); người sửa chỉ dòng cuối; đổi URL / column_map sau duyệt và sau chạy; 10 dạng body `accept_unresolved` xấu; snapshot tự kiểm hash và không đổi sau sửa dòng; 6 luồng `POST /runs` song song và đọc `GET /results` song song khi run xong giữa chừng; đọc lại từng ô bằng SQL từ `test_runs`.

FAIL: không có.

Chưa test được:
- Dòng `agent` trên stack: oracle không có dòng agent (phase 9); chỉ có test đơn vị.
- Đổi `target_url` qua API: không có route; ca này sửa thẳng DB.
- Mongchiton (phase 12), xuất xlsx, dashboard: ngoài phạm vi, không chạy.
- `git_sha` thật trong snapshot: stack chưa đặt `GIT_SHA` (null kèm lý do, đã kiểm bằng test đơn vị với giá trị giả).

Rủi ro cho phase 12 (không chặn phase 6): `checklist_run_deadline_seconds` = 600 s tính từ lúc tạo run, mọi lô tạo cùng lúc, worker chạy 2 đồng thời; ~100 run cho 196 dòng ở 8 đến 24 s/run có thể vượt 600 s, khi đó các lô cuối bị chốt `error run_timeout` dù chưa tới lượt, ô đã chốt không tính lại. Cần đo và nâng hạn hoặc chia đợt trước khi chạy đủ sheet Home.

Dọn: container `qa-p6-pg` đã dừng và tự xoá (`docker ps -a --filter name=qa-p6` = 0); không tiến trình nền; dữ liệu stack: thêm 2 checklist QA, 20 run resolve + 20 run chấm điểm.

Tài liệu: 
- `plan/20261129-0856-checklist-upload/qa/phase-06/test-cases.md`
- `plan/20261129-0856-checklist-upload/qa/phase-06/test-report.md`
- tệp thô cùng thư mục: `run-qa-db.txt`, `run-db.txt`, `run-nodb.txt`, `run-regress.txt`, `run-ruff.txt`, `stack-correct.txt`, `stack-broken.txt`, `stack-db-more.txt`, `hgraph-check.txt`
- automation: `tests/test_checklist_phase6_qa.py`; plugin DB tạm ngoài repo: scratchpad `p6-stack\qa_p6db.py`

NEEDS_PERMISSION: không cần.
