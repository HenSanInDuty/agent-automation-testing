# Phase 5 — test cases (QA r1)

Automation: `tests/test_checklist_phase5_qa.py` (QA, 32 ca có DB), cộng test dev `tests/test_checklist_renderer.py`, `test_checklist_resolve.py`, `test_checklist_fixture.py`, `test_run_use_cases.py`, spec worker `workers/playwright/src/checklist-spec-corpus.spec.ts`. Stack: `qa_stack_resolve.py` (scratchpad). Kết quả thật: `run-*.txt`, `stack-*.txt` cùng thư mục.

| ID | Yêu cầu | Bước / dữ liệu | Mong đợi | Thực tế | KQ |
|---|---|---|---|---|---|
| P5-01 | AC4 marker | Marker ở `RenderRow.area` và `agent_task` của dòng check, mọi `check_kind` x desktop/mobile x resolve/score (`test_qa_a_marker_in_the_area_or_untyped_plan_fields...`) | Marker không có trong source nào | Không có | PASS |
| P5-02 | AC4 marker, 4 ô | Workbook có marker ở item, nội dung, nhãn, cột ghi chú (cột H không map); upload, phân tích, `POST resolve` (`test_qa_markers_in_item_content_label_and_note_reach_no_source`) | Không có marker trong `playwright_test_source` đã lưu, cũng không trong spec chấm điểm dựng từ cùng plan; marker có thật trong các hàng (không rỗng giả) | Đúng | PASS |
| P5-03 | AC4 marker trong trường có kiểu | 10 trường (text, role+name, alt, label, literal_id, text/href/value/slug param) x resolve/score | Marker nằm trong literal nháy kép, tối đa 2 lần | Đúng | PASS |
| P5-04 | AC4 | Plan đưa marker vào `target.text` (DB, stored source) | Marker xuất hiện đúng bằng số test của source | Đúng | PASS |
| P5-05 | Biên | Giá trị 200 ký tự dựng được; 201 bị hợp đồng từ chối (hoặc `source_rejected`) | Đúng giới hạn | Đúng | PASS |
| P5-06 | Biên | Tiếng Việt, nháy, xuống dòng, `net fetch process Worker`, `${y}`, `\` | Qua `validate_playwright_test_source` | Đúng | PASS |
| P5-07 | AC4 kho mẫu | Regex QA trên 40 file: `route.continue`, `test.skip/fixme/fail/only`, `click(`, `fill(`, `press(`, `type(`, `check(`, `tap(`, `.only`... | 0 khớp | 0 | PASS |
| P5-08 | AC4 | Spec resolve không có `AUTOAT_ASSERT`, `expect(`, `asserted(`; spec chấm điểm có `AUTOAT_ASSERTED` | Đúng với từng file | Đúng | PASS |
| P5-09 | AC4 | Mỗi file kho qua `validate_playwright_test_source` (Python) | Qua | Qua 40/40 | PASS |
| P5-10 | AC4 | Mỗi file kho qua `assertAllowedGeneratedSource` (worker), số bỏ qua = 0 | 41 test, 0 skipped | 41 passed, skipped 0, flaky 0 | PASS |
| P5-11 | Phủ kho | Mỗi kind x viewport x (resolve, score); hover x mobile không có file | Đúng | Đúng | PASS |
| P5-12 | Chia lô | 8 seed ngẫu nhiên (1 đến 120 dòng, gồm loại chưa hỗ trợ), cả hai mode | Mỗi dòng x viewport đúng 1 lần; lô ≤ N=4 test và trọng số ≤ 8000 (trừ lô 1 test); tên `r{n}@{vp}` khớp; hover x mobile và `carousel_autoplay`/`network_state` không có test; `kind_not_supported` đúng | Đúng 8/8 | PASS |
| P5-13 | Resolve use case | `POST resolve` 2 lần khoá khác nhau (tuần tự) và 2 luồng đồng thời | Một bộ run, không `checklist_results`, mọi test case `purpose = checklist_resolve` | Đúng | PASS |
| P5-14 | Bỏ triage/báo cáo | Run resolve thật trong DB, kết quả `FAILED`/`ERRORED`/`PASSED`, chạy `RequestFailureTriage` + `RequestRunReport` với `SqlAlchemyCatalogRepository` (cách temporal.py nối) | 0 event `triage:`/`run-report:` | 0 | PASS |
| P5-15 | Run thường vẫn có | Cùng run, bỏ `purpose` khỏi test case | FAILED/ERRORED: 2 event; PASSED: 1 (báo cáo) | 2/2/1 | PASS |
| P5-16 | Dev: `count` 0/1/2, `resolve_missing`, quá hạn, `source_rejected`, `not_applicable` | `test_checklist_resolve.py` | Đúng | Chạy trong 129 | PASS |
| P5-17 | Wiring | Route: người đọc xem được không khởi chạy được, người ngoài 404, thiếu khoá 422, URL ngoài allowlist bị từ chối | Đúng | Dev test, chạy xanh | PASS |
| P5-18 | AC6 nền, stack `/checklist` | N=4 mới: 15 dòng, POST 2 lần | Khớp oracle 28 ô; `count` 2 cho "two-matches"; 0 cho "absent-element"; `late-banner` = 1; hover x mobile `not_applicable` | 0 lệch; 10 run, cùng `run_ids` khi POST lần 2 | PASS |
| P5-19 | AC6 nền, stack `/checklist-broken` | Như trên, oracle dùng `broken_count` | `menu-promotions` và `download-android-href` = 0, còn lại như oracle | 0 lệch; 10 run | PASS |
| P5-20 | DB stack | psql chỉ đọc 2 checklist | `checklist_results` = 0; 0 triage/báo cáo; 20 run, 20 test case khác nhau, `purpose = checklist_resolve`; state `resolved` | Đúng | PASS |
| P5-21 | Thời gian | Thời lượng từng run (result.completed_at − started_at) | Dưới 60 s | Lớn nhất 18,56 s; tổng chờ 67 s và 61 s do hàng đợi (2 run đồng thời) | PASS |
| P5-22 | Hồi quy | `test_task_stability`, `test_agent_task_renderer`, `test_qa_p15c_fixes`, `test_agent_task_draft_e2e`, `test_vision_source_renderer`, `test_qa_p11_agent_task_renderer`, `test_agent_task_consistency`, `test_qa_p09_agent_task_consistency` (có DB) | Xanh | 420 passed, 2 xfailed (có sẵn) | PASS |
| P5-23 | Lint | `ruff check .` | Không thêm lỗi | 11 lỗi sẵn có (`run.py:292` + 10 `dump_xlsx.py`); file QA 0 lỗi | PASS |
| P5-24 | Graph | `hgraph check`; `hgraph check --changed` | Sạch | `hgraph check` sạch; `--changed` chỉ `uncovered-changed` (111 file, 80 thuộc checklist; graph checklist lập ở phase 11, đã chấp nhận từ phase 1; còn lại là file tracked chưa commit), không drift/stale | PASS có ghi chú |

Stress test: không cần thêm — không có vòng lặp trên tập lớn mới, không query không index; chia lô đã kiểm bằng thuộc tính tới 120 dòng và stack chạy 10 run đồng thời hai checklist.
