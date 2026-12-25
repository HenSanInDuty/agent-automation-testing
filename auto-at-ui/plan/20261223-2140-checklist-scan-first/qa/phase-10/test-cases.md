# QA phase 10: test cases

"Chạy lại" = tôi chạy ở lượt này. "Dẫn" = kết quả phase trước, code không đổi kể từ đó (chỉ `checklist_map.py` `_match`/`_element_entry` đổi ở be-developer-r2, đã chạy lại bên dưới).

## A. Stack thật

| ID | Kiểm | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|
| S1 | `docker ps` | control-plane healthy; job-worker, claude-bridge Up | control-plane `Up (healthy)`, job-worker `Up`, claude-bridge `Up` (không có healthcheck trong docker ps), dashboard Up (docker-ps.out) | PASS |
| S2 | `localhost:7000/healthz` | 200 | `healthz 200` (healthz.out) | PASS |
| S3 | PROMPT_VERSION ở 3 container | `checklist-analysis-v7` | cả ba in `checklist-analysis-v7` (prompt-version.out) | PASS |
| S4 | cột `checklists.page_map` | jsonb có | `page_map|jsonb`, alembic `a3c5e7f9b1d2` (db.out) | PASS |
| S5 | dump sao lưu | file có | `auto-at-backup/auto_at-before-scan-20261225.dump` 10 751 888 byte (dump.out; thư mục nằm trong auto-at-ui/) | PASS |
| S6 | ruff | sạch | `All checks passed!` (ruff.out) | PASS |
| S7 | `hgraph check` | exit 0 | exit 0, "12 graph, 995 file source / Không có vấn đề" (hgraph.out) | PASS |
| S8 | `hgraph check --changed` | không drift/stale | exit 1, chỉ `uncovered-changed` (dương tính giả đã biết: file tracked chưa commit); không drift, không stale-file; `checklist_map.py` không có trong danh sách (hgraph-changed.out) | PASS có ghi chú |

## B. Bản sửa crop run_id (tái hiện bug cũ)

| ID | Kiểm | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|
| R1 | `tests/test_checklist_map.py` dòng 340-341: crop của dòng resolve == `{"run_id": "run-1", "artifact_id": ...}` cả desktop và mobile | pass; code cũ (`crop.model_dump()` không run_id) sẽ làm assert đỏ | `42 passed in 0.28s` (pytest-map.out) | PASS |
| R2 | `tests/test_checklist_analysis_routes.py` (hai chỗ run_id = run quét) | pass | `108 passed, 4 warnings in 275.77s`, 0 skip (pytest-routes.out) | PASS |

Test tái hiện bug: R1 (assert `run_id` có trong crop). Tôi không hoàn nguyên code sản phẩm để thấy đỏ trên code cũ (cấm sửa code); lập luận: code cũ ghi đúng `crop.model_dump()` mà `Crop` chỉ có `artifact_id`, nên so bằng dict có `run_id` chắc chắn đỏ.

## C. 11 tiêu chí nghiệm thu

| # | Bằng chứng | Nguồn | Kết quả |
|---|---|---|---|
| 1 | Quét thật trên stack: run `908ed603`, 26 phần tử, 9 request, hai khung, 42 ảnh cắt; phase 04 QA: nav/footer hai mã mỗi mã duy nhất, hai "Thêm vào giỏ" không duy nhất, nút không tên không chọn được (phase-05 qa real-run/page-map.json) | be-dev r1 bước 5; qa phase 04, 05 | PASS (dẫn + stack thật) |
| 2 | Phase 03 QA 464 passed + mutation M1-M5; phase 05 QA: mã lạ -> manual `target_missing`; route lưu từ chối. Nay chạy lại 150 test map/routes | qa phase 03, 05; R1, R2 | PASS (dẫn + chạy lại) |
| 3 | Phase 05 QA: Chromium thật /scan pass x4, fail x2; stack thật: 16 dòng, dòng ảnh lỗi/link 404/request lỗi fail ở cả hai khung, các dòng còn lại pass | qa phase 05; results-scan-fixture.json | PASS |
| 4 | Stack thật: checklist `e0131e76` tự sang `resolved`, 0 run tìm, `plan_hash` = `resolved_plan_hash`; có dòng tả tay -> analyzed; không bản đồ không tự resolved (phase 05 QA) | be-dev r1 bước 5; qa phase 05 | PASS |
| 5 | Phase 08 QA: 40 spec harness, 150 dòng ở 1280/390 không tràn ngang, alt, ảnh lỗi -> tên, thẻ Needs a look khớp số dòng. Phase 10 harness `scrollWidth - innerWidth = 0` cả hai khung. Lỗi URL ảnh (`runs/undefined`) đã sửa bằng R1/R2 | qa phase 08; be-dev r1 bước 9; r2 | PASS (ảnh qua dashboard thật trên stack không kiểm lại: xem chưa phủ) |
| 6 | Phase 05 QA: giá trị đánh dấu 0 ở build_payload, byte gửi model, route page-map, output 12 run; phase 06 QA 68 ô 0 rò; phase 09 QA DOM; stack thật: 0 SENTINEL trong page-map, page_map cột, run quét, output | qa phase 05, 06, 09; be-dev r1 | PASS |
| 7 | Phase 06 QA: tám ca đạt/không đạt chạy thật (request_ok, image_loaded, link_ok, api_text_match) + corpus `108 passed`; stack thật dòng 10, 12, 13 fail đúng | qa phase 06; results-scan-fixture.json | PASS |
| 8 | Stack v7: checklist `ca7b43ce` không bản đồ: `plan_hash` và `resolved_plan_hash` bằng mốc v6, 10 run mới 24 pass / 4 error / 2 na giống từng dòng; `page-map` 404 đúng thiết kế | be-dev r1 bước 6 (before.md, after-*.json) | PASS (mốc là kế hoạch v1, không phải v6: ghi trong chưa phủ) |
| 9 | Phase 04/05 QA: quét hỏng/quá giờ -> đường cũ; khung tự ghi không quét được -> dòng ở cả hai khung đi đường cũ | qa phase 04, 05 | PASS (dẫn) |
| 10 | Phase 05 QA: /scan-changed dup x2, gone x2, hidden x2 đều error/target_unresolved, không lần nào pass | qa phase 05 | PASS (dẫn) |
| 11 | `measure.md`: "chờ user", không đo trên mongchiton.vn; đây là tiêu chí duy nhất được phép | measure.md | CHỜ USER (cho phép, không chặn) |
