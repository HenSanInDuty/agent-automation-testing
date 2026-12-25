# QA phase 06 - test cases

Rerun độc lập: bản sao specs/run.mjs/classify.py của dev chạy lại trên fixture `PORT=7390 node benchmarks/targets/task-ui/server.mjs` (PID 10920, đã kill). Output: `rerun/out/`, `rerun/verdicts.json`. 68 ô (34 spec x 2 khung), 0 lệch, 0 rò marker.

| ID | Loại | Case | Mong đợi | Thực tế (desktop = mobile) | KQ |
|---|---|---|---|---|---|
| T1 | request_ok đạt | /scan-clean | pass | pass | PASS |
| T2 | request_ok không đạt | /scan | fail assertion_failed, nêu 2 request lỗi, đường dẫn bỏ query | fail, "2 request(s) failed: 404 /scan-assets/missing.png, 500 /api/scan/broken" | PASS |
| T3 | request_ok pattern đạt / không đạt | url_pattern loại / chọn 500 | pass / fail (1 request) | pass / fail | PASS |
| T4 | image_loaded đạt, lazy dưới màn hình, nhóm 3 ảnh | | pass | pass x3 | PASS |
| T5 | image_loaded không đạt (đơn, nhóm) | ảnh hỏng | fail "image is not loaded" / "1 of 2 elements failed" | khớp | PASS |
| T6 | link_ok 200, anchor, href có query sentinel | | pass | pass x3 | PASS |
| T7 | link_ok 404 / rỗng / # / javascript: | | fail, thông báo tự dựng | "answered 404", "no href", "goes nowhere (#)", "not a web page" | PASS |
| T8 | link_ok ra site khác | | error test_failed, không pass/fail | error test_failed "goes to another site, so it was not opened" | PASS |
| T9 | api_text_match đạt: trường thường, trong mảng, giá trị dài >300 | | pass | pass x3 | PASS |
| T10 | api_text_match không đạt: slogan, giá trị dài, trường ẩn | | fail, chỉ có tên trường + độ dài | "differs from the field data.shop.X (page N chars, 1 value(s))" | PASS |
| T11 | api_text_match không có reply khớp | | error target_unresolved | error target_unresolved "no reply matches the pattern" | PASS |
| T12 | api_text_match thân không đọc được / không phải JSON | | error target_unresolved "body was not readable" | khớp | PASS |
| T13 | marker (5 SENTINEL-*) trong run.txt, report.json, message | không có | 0 / 0 leaks | PASS |
| T14 | 4 dòng oracle 21-24 x 2 trang | pass | pass (8 ô) | PASS |
| T15 | kho spec cũ không đổi byte | `git status/diff` thư mục corpus | chỉ file mới; file cũ không đổi | chỉ có `page-desktop.spec.ts` bị xoá (phase 04, thay bằng scan-page.spec.ts, đã khai); 28 file phase 06 mới, không file cũ sửa | PASS |
| T16 | pytest bước 11 (9 file kể cả test_checklist_map.py) | | xanh trừ lỗi Errno 22 có sẵn | 666 passed, 1 failed (phase10_qa::test_qa_dump_sources_for_the_worker_check, Errno 22), 0 skip | PASS (lỗi có sẵn) |
| T17 | worker corpus `checklist-spec-corpus.spec.ts` | pass | 108 passed | PASS |
| T18 | ruff | sạch | All checks passed | PASS |
| T19 | hgraph check | thoát 0 | `hgraph check` thoát 0; `--changed` thoát 1 (dương tính giả đã biết cho file tracked chưa commit, cộng 3 bản sao script QA trong `qa/phase-06/rerun/`) | PASS (xem báo cáo) |
| T20 | Stress | không cần: không vòng lặp tập lớn, không query, không job hàng loạt | n/a | n/a |
