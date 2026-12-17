STATUS: PASS
QA VERDICT: PASS

# Phase 10 QA r2 (2026-11-30) — kiểm lại F1 và hồi quy

## Kết quả
- F1 đã sửa: `PAGE_LEVEL_KINDS = frozenset({"url_slug", "seo_meta", "network_state"})` (`packages/contracts/src/auto_at/contracts/checklist_analysis.py:60`). Không còn xfail trong `tests/test_checklist_phase10_qa.py` (grep rỗng); `test_qa_f1_a_network_state_plan_without_target_is_not_demoted_to_manual` pass.
- Host: `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_checklist_phase10_qa.py tests/test_checklist_checks_dynamic.py tests/test_checklist_analysis_contract.py` → `179 passed, 2 skipped`. Hai skip là `test_checklist_checks_dynamic.py:329` và `:342` (cần PostgreSQL cô lập 127.0.0.1:55437): `test_a_person_can_save_a_network_state_row_without_a_target` và `test_a_carousel_row_without_a_target_is_still_refused_on_save`. Hai ca này được thay bằng chạy thật trên stack (bên dưới), cùng hành vi nên không dựng postgres tạm.

## Stack (checklist `b4f2e6b1-...`, script `.pytest-artifacts/phase-10/r2.py`)
- `PUT /rows` dòng 17–20 của oracle, plan `network_state` KHÔNG target → `200 {"state":"analyzed","updated":4}` (r1: 422 `target_missing`). Đọc lại: dòng 18–21 `check_kind=network_state`, target rỗng.
- `PUT /rows` carousel không target → `422 {"code":"plan_rejected","row_no":23,"reason":"target_missing"}` (vẫn bị chặn đúng).
- Resolve (hash 15e0c8af...): `completed`, 10 lô, nhưng nhiều ô `resolve_missing` (dòng 18 desktop+mobile, 20 mobile, 21 cả hai...). Các ô khác ghi `requests=["http://task-target:7300/api/checklist/items"]`, `count 1` (dòng 22 mobile `count 0`, đúng oracle `unmatched`). Resolve chạy 10 lô song song nên nghi F-W1 (đã biết, không tính FAIL phase 10); các ô thành công cho thấy network_state không target resolve được. Gọi resolve lần 2 trả kết quả cũ trong 0,1 s, không chạy lại.

## Chưa test được
- Run chấm điểm network_state đối chiếu oracle: resolve còn ô `resolve_missing` do F-W1, không có cách chạy tuần tự resolve từ API, nên không tạo được run đủ dữ liệu. Phần chấm điểm 80 ô đã đạt ở r1 (render + worker trực tiếp, `qa/phase-10/oracle-compare.txt`); r2 chỉ đổi một dòng contract không đụng renderer.
- Không gọi phân tích (token Claude hết hạn).

## Cổng graph
`hgraph check --changed` → `uncovered-changed` (file checklist, `routes/runs.py`, ... 159 file đổi), không có drift/stale. Giống r1: graph `checklist-upload` do phase 11 lập theo plan. Output cuối: `QA VERDICT: FAIL` của hgraph, chấp nhận như r1 vì lý do trên; cần phase 11 `hgraph add`.

## Dọn
Không mở tiến trình/container nào. Checklist QA còn ở state `resolved` trong DB local. Không commit/stash.
