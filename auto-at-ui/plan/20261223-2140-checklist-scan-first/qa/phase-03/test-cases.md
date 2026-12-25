# QA phase 03 - test cases

| ID | Nhóm | Bước | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|---|
| P3-01 | Hồi quy | chạy 6 file test hợp đồng (map, analysis_contract, renderer, page, analyzer, checks_dynamic) | tất cả qua, 0 skip | 464 passed, 1 warning (httpx deprecation) | PASS |
| P3-02 | Hồi quy (tiêu chí 8) | tự băm dict kế hoạch v6 trong `STORED_PLANS` bằng `plan_hash` lấy từ `git show HEAD:.../domain/checklist.py` | `697ac114...00315` | đúng chuỗi đó | PASS |
| P3-03 | Biên | đổi tên target trong dict v6, băm lại | hash khác | `1b3e1650...b1878` | PASS (test không rỗng) |
| P3-04 | Hồi quy | `domain/checklist.py` không bị sửa | git diff rỗng | rỗng | PASS |
| P3-05 | Đường lỗi | `request_ok`, `link_ok`, `image_loaded`, `api_text_match` qua `render_checklist` (test dev: `test_a_row_of_a_new_kind_is_left_out_of_the_specs_without_an_error`, 4 tham số) | `unrendered == {row: kind_not_supported}`, không ném | qua | PASS |
| P3-06 | Mutation M1 | `_expanded` giữ trường thừa của Claude | test đỏ | `test_a_known_code_becomes_the_target_the_map_built_whatever_the_model_sent_with_it` đỏ | PASS |
| P3-07 | Mutation M2 | mã lạ không bị hạ (trả target nguyên) | đỏ | 3 test đỏ (unknown code x2, locator mismatch) | PASS |
| P3-08 | Mutation M3 | `_same_target` luôn True | đỏ | `test_a_target_a_person_changed_after_expansion_is_not_found` đỏ | PASS |
| P3-09 | Mutation M4 | `_id_like` luôn False | đỏ | `test_safe_field_names_drops_id_like_keys`, `test_sanitise_scan_keeps_no_value...` đỏ | PASS |
| P3-10 | Mutation M5 | bỏ kiểm `locator_ok` | đỏ | `test_a_code_whose_locator_does_not_match_one_element_is_no_target` đỏ | PASS |
| P3-11 | Khôi phục | so `checklist_map.py` với bản sao lưu và sha256 | giống hệt | `cmp` và sha256 khớp | PASS |
| P3-12 | Điều tra | `test_checklist_phase10_qa.py::test_qa_dump_sources_for_the_worker_check` chạy riêng | xác định nguyên nhân | OSError 22 ghi vào `.pytest-artifacts/phase-10/sources/` (thư mục dựng 2026-12-13, ghi file nào vào cũng lỗi, kể cả file thăm dò; thư mục cha ghi được). Chuyển `OUT` sang thư mục Temp thì qua (80 file). Renderer không bị sửa. | PASS: không liên quan phase 03 |
