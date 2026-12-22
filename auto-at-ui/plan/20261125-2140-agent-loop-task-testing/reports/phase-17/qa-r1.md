STATUS: PASS

QA VERDICT: PASS
GRAPH: `hgraph check` -> `8 graph, 562 file source / Không có vấn đề.`; `hgraph check --changed` -> chỉ `uncovered-changed` do tiền tố `auto-at-ui/` (false positive đã biết), không `drift`/`stale-file`.
Đã test: 22 ca (21 PASS, 1 không kiểm chứng trực tiếp: "fail trên code cũ", vì file phase 08-16 chưa commit); 21 test tự động mới `tests/test_qa_p17_typed_flag.py`.
FAIL: không có.

- Nhóm DB (4 file, gồm 2 test loop mới): 197 passed, DB skip = 0 (container postgres tạm).
- Hồi quy container 789 + 49 passed; host 243 passed; ruff sạch.
- E2E stack thật: marker `passed`, không assertion `hoàn thành: ...`, stop_conditions có ghi chú; 3 test chính `passed` + 6/6 rerun `passed`; scan sạch.
- Quan sát: NFD/NFC không chuẩn hoá (đã ghim), pos-search lượt này 0 ứng viên (F4, phase worker).

Chi tiết: `qa/phase-17/test-report.md`, `qa/phase-17/test-cases.md`. Container tạm `qa17-*` đã xoá.
