# Phase 11 — test cases (QA r1, 2026-12-01)

Kết quả: PASS / FAIL / — (không chạy, ghi lý do). Bằng chứng tự động của phase trước dẫn theo tên test; bằng chứng chạy tay trong
`.pytest-artifacts/phase-11/` (driver `p11.py`, `big.py`, `rej.py`, `ui11.mjs`, `xl.py`, `reg1.py`, `reg3.py`) và `qa/phase-11/`.
Checklist trên stack: correct = `1a4137ea-dac8-442d-b2ef-dc25c9de55bc`, broken = `ce697034-9f6a-4a3f-9b17-67aacb588ef3`,
big (196 dòng) = `a940def6-7ae8-49e5-89a9-4f76d5d5855e`. Actor: tải lên `qa-p11-uploader`, duyệt `qa-p11-reviewer`.

## Acceptance 1 — Đọc file
| ID | Loại | Bước / dữ liệu | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|---|
| A1-P1 | dương | Workbook tổng hợp 196 dòng, 35 dòng nhận nội dung từ ô gộp, 1000 hàng trống | 196 dòng, giữ `row_no`, 35 dòng đúng ô gộp, dòng trống ngoài vùng gộp không điền | pass | `tests/test_checklist_xlsx.py::test_home_like_workbook_gives_196_rows_with_original_numbers_and_35_merged_contents`, `::test_empty_rows_outside_a_merged_range_are_not_filled_and_spacers_are_not_rows`; stack: checklist big `row_count` 196 (`home_workbook`, fe phase 11) | PASS |
| A1-P2 | dương | Stack: tải workbook 22 dòng (`make`) → `POST /uploads` → `POST /checklists` | 201, 22 dòng, state `parsed` | 201/201, `row_count` 22 | `p11.py create` (correct, broken) | PASS |
| A1-P3 | dương | File thật `CHECKLIST_SAMPLE_XLSX` sheet Home = 196 dòng | 196 | KHÔNG chạy: biến chưa đặt, ca bị skip (1 skip) | `be-developer-r1.md` mục "Skip còn lại" | — |
| A1-N1 | âm | Không phải zip (đuôi .xlsx) | 422 `not_zip_or_csv`, 0 dòng DB | 422 `not_zip_or_csv` | `rej.txt` | PASS |
| A1-N2 | âm | Có `xl/vbaProject.bin` | 422 `macro_workbook` | đúng | `rej.txt` | PASS |
| A1-N3 | âm | `<!DOCTYPE`+`<!ENTITY` trong sheet; UTF-16 `<!DOCTYPE`; `<!ENTITY` trong sharedStrings | 422 `xml_doctype` | cả 3 đúng | `rej.txt` | PASS |
| A1-N4 | âm | Nén 4 MB số 0 (tỉ lệ > 100:1) | 422 `zip_bomb_ratio` | đúng | `rej.txt` | PASS |
| A1-N5 | âm | 523 entry | 422 `zip_too_many_entries` | đúng | `rej.txt` | PASS |
| A1-N6 | âm | 5 MB + 10 byte | 413 `too_large` | 413 `too_large` | `rej.txt` | PASS |
| A1-N7 | âm | CSV nhị phân | 422 `csv_not_utf8` | đúng | `rej.txt`; DB `checklist_uploads/rows/checklists` 38/723/26 trước = sau 9 lần từ chối | PASS |

## Acceptance 2 — Phân tích
| ID | Loại | Bước / dữ liệu | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|---|
| A2-P1 | dương | `POST /analysis` `accept_text_transfer:true` + Idempotency-Key, 22 dòng (Claude bridge) | 202 → `completed`, mỗi dòng đúng một `row_class` | correct 16,4 s: agent 1/check 16/manual 5; broken 16,4 s: agent 1/check 18/manual 3; 1 lô, 1 attempt | `analyse-correct.txt`, `analyse-broken.txt` | PASS |
| A2-P2 | dương | 196 dòng (6 lô) | `completed` | 65,1 s; 196 `manual` (nội dung tổng hợp chung chung — hợp lệ) | `p11.py analyse big` (log trong báo cáo) | PASS |
| A2-P3 | dương | Sửa bảng cho khớp oracle: `PUT /rows` 22 dòng | 200, `plan_hash` mới, state `analyzed` | 200 | `p11.py fix` | PASS |
| A2-N1 | âm | Thiếu `accept_text_transfer` / `false` | 422 `transfer_not_acknowledged`, không ghi job | 422 cả hai; `checklist_analyses` = 0 dòng | lệnh trong báo cáo mục 3 | PASS |
| A2-N2 | âm | Thiếu `Idempotency-Key` | 422 (header bắt buộc) | 422 `missing header` | idem | PASS |
| A2-N3 | âm | Output sai schema / thiếu-trùng `row_no` → thử lại 1 lần → `manual analysis_failed` | theo contract | không tạo được trên stack thật (cần model hỏng) → test tự động | `test_checklist_analyzer.py::test_a_missing_duplicate_or_extra_row_is_a_bad_answer_that_is_retried`, `::test_two_bad_answers_turn_the_whole_batch_into_manual_analysis_failed` | PASS (tự động) |
| A2-N4 | âm | confidence < 0,6; `agent_task` đổi dữ liệu (kể cả Unicode phân rã, không dấu) | `manual` | test tự động | `test_checklist_phase3_qa.py::test_qa_a_decomposed_unicode_mutating_task_is_still_refused`, `::test_qa_unaccented_mutating_tasks_are_refused`, `::test_qa_vietnamese_and_english_mutating_tasks_are_refused_in_any_case` | PASS (tự động) |
| A2-N5 | âm | Bytes gửi model chỉ có 5 cột; không ghi chú/kết quả/tên file/URL | đúng | test tự động | `test_checklist_analyzer.py::test_the_payload_and_the_prompt_hold_only_the_five_text_columns`, `test_checklist_phase3_qa.py::test_qa_bytes_in_the_spool_hold_no_note_result_filename_or_url` | PASS (tự động) |
| A2-N6 | âm | Mỗi điều kiện consent thiếu → mã riêng, không ghi job | 4xx riêng | test tự động (không đổi chính sách trên stack) | `test_checklist_analysis_routes.py::test_each_missing_condition_has_its_own_code_and_writes_no_job`, `::test_consent_failure_names_the_first_unmet_condition_in_the_documented_order` | PASS (tự động) |
| A2-R | đo | Số dòng model phân loại khác oracle phải sửa | ghi nhận | correct: 17/22 dòng khác (so sánh chặt; 4 dòng sai lớp: 3, 7, 8, 17 → `manual`; 1 dòng khác loại check: dòng 13; 12 dòng khác dạng target/params: khoá null, thiếu `**/` ở `url_pattern`, text thay role+name); broken: 18/22 (3 dòng sai lớp) | `diff-correct.txt`, `diff-broken.txt` | thông tin |

## Acceptance 3 — Cổng duyệt
| ID | Loại | Bước / dữ liệu | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|---|
| A3-P1 | dương | Đếm trước duyệt (sau resolve): `test_runs` theo purpose, `checklist_results`, phiên agent | resolve = 20, score = 0, results = 0, sessions = 0 | correct `checklist_resolve|20`, results 0, sessions 0; broken sau 2 lần resolve `checklist_resolve|40`, results 0, sessions 0 | `p11.py counts` (báo cáo mục 4) | PASS |
| A3-P2 | dương | Sau duyệt, trước chạy | vẫn score = 0, results = 0, sessions = 0 | đúng cả hai trang | idem | PASS |
| A3-P3 | dương | Sau chạy | score 20, results 44, 1 phiên (correct) | `checklist_score|20`, results 44; broken sessions 0 | idem | PASS |
| A3-N1 | âm | `POST /runs` khi chưa duyệt | 409 | 409 `plan_changed` (mã chung với "kế hoạch đổi") | `p11.py norun_before_approval` (lần đầu trước duyệt) | PASS |
| A3-N2 | âm | Người duyệt = người tải lên/tạo/yêu cầu phân tích | 409 `reviewer_is_author` | 409 `reviewer_is_author` | `p11.py negatives` | PASS |
| A3-N3 | âm | Actor `contributor` (không `DECIDE_PROPOSAL`) duyệt | 404 | 404 | idem | PASS |
| A3-N4 | âm | `plan_hash` sai | 409 `plan_changed` | đúng | idem | PASS |
| A3-N5 | âm | Duyệt khi dòng có `resolve.count`≠1 chưa chấp nhận | 409 `unresolved_rows` (broken: dòng 5); `accept_unresolved` sai dòng → 422 `accept_unresolved_invalid` (correct: dòng 21) | đúng cả hai | `p11.py approve` | PASS |
| A3-N6 | âm | Sửa 1 dòng SAU duyệt → `POST /runs` | 409 `plan_changed`, state → `analyzed`, `plan_hash` đổi | đúng; 0 `checklist_score` run mới | `p11.py edit_after_approve broken` | PASS |
| A3-N7 | âm (tái hiện lỗi) | Sau N6 đưa dòng về cũ (`plan_hash` về giá trị đã duyệt) → resolve (0,3 s) → duyệt lại → `POST /runs` | duyệt lại mở cổng, chạy được | `decision` 200 `replayed:true`, checklist vẫn `resolved`, `POST /runs` 409 `plan_changed`: không còn đường nào ngoài đổi kế hoạch sang hash mới | báo cáo F-1; `checklist_execution.py:289-291`, `:374-375` | FAIL |

## Acceptance 4 — Spec sinh ra
| ID | Loại | Bước | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|---|
| A4-P1 | dương | Marker ở item/nội dung/nhãn/ghi chú không vào source | 0 | test tự động | `test_checklist_phase5_qa.py::test_qa_markers_in_item_content_label_and_note_reach_no_source`, `test_checklist_renderer.py::test_a_marker_outside_the_typed_fields_never_reaches_the_source`, `test_checklist_phase10_qa.py::test_qa_marker_in_area_agent_task_and_unread_params_never_reaches_a_dynamic_source` | PASS (tự động) |
| A4-P2 | dương | Mọi spec qua Python và worker | pass | 65 + 81 ca worker 0 skip trong image; corpus qua `validate_playwright_test_source` | `qa/phase-11/worker-image-specs.txt`; `test_checklist_renderer.py::test_every_corpus_file_passes_the_python_source_check` | PASS |
| A4-P3 | dương | Stack: 500 source đã lưu (260 resolve + 240 score) | không có `route.continue`/`test.skip|fixme|fail|only`, không `click/fill/press/check/type` | 0 / 0 | SQL (báo cáo mục 8) | PASS |
| A4-N1 | âm | Marker trong trường có kiểu chỉ xuất hiện trong literal | đúng 1 lần, đã escape | test tự động | `test_checklist_phase5_qa.py::test_qa_a_marker_in_a_typed_field_is_in_every_source_of_that_row_inside_a_literal`, `test_checklist_phase10_qa.py::test_qa_hostile_expect_text_and_url_pattern_stay_inside_a_json_literal` | PASS (tự động) |

## Acceptance 5 — Kết quả theo dòng
| ID | Loại | Bước | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|---|
| A5-P1 | dương | Chạy correct, broken | mỗi dòng check có đúng 1 kết quả/viewport; `pass`/`fail` có `run_id` và `test_name` | 44 ô/trang (22 dòng × 2); 0 ô pass/fail thiếu `run_id`/`test_name` (SQL, cả `checklist_results`) | `compare-*.txt`; SQL | PASS |
| A5-N1 | âm | flaky, skipped, interrupted, trùng tên, thiếu test, run errored/quá hạn | `error` | test tự động; quá hạn quan sát thật trên big (170 ô `run_timeout` = `error`) | `test_checklist_execution.py::test_a_flaky_test_is_an_error_even_when_it_passed_in_the_end`, `::test_timed_out_skipped_and_interrupted_tests_are_errors`, `::test_a_missing_or_duplicated_record_is_an_error`, `test_checklist_runs_routes.py::test_a_run_that_errored_a_run_without_tests_and_a_late_run_error_the_whole_batch`; `big-summary.txt` | PASS |

## Acceptance 6 — Oracle trên stack (từng ô)
| ID | Loại | Bước | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|---|
| A6-P1 | dương | `/checklist`: 20 dòng oracle × 2 viewport | 40/40 khớp (hover mobile `na`; dòng 11, 12, 20 `error`) | 40/40 khớp; 0 ô `worker_busy`; tổng 32 pass, 6 error, 2 na | `compare-correct.txt` | PASS |
| A6-N1 | âm | `/checklist-broken`: lỗi cố ý ra `fail`; dòng 4 (thiếu phần tử) `error`; dòng 7 (id sai) `fail` | 40/40 khớp | 40/40; 14 pass, 16 fail, 8 error, 2 na | `compare-broken.txt` | PASS |

## Acceptance 7 — Dòng agent
| ID | Loại | Bước | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|---|
| A7-P1 | dương | Dòng 22 (correct) là `agent`, chạy sau duyệt | desktop `agent_advisory`; không cộng vào pass | desktop `agent_advisory`, 1 phiên; `GET /results` pass 32 (không tính); dashboard "32 of 44 cells passed. Agent suggestions are not counted."; xuất xlsx ghi `Cần kiểm tay` | `compare-correct.txt`; ảnh `qa-390x844-matrix-correct.png`; `xl-out.txt` | PASS |
| A7-N1 | âm | Mobile của dòng agent | `manual` `agent_desktop_only` | đúng | `compare-correct.txt` (extra 21) | PASS |
| A7-N2 | âm | Không bao giờ `pass`/`fail`; mọi `task_assessment.status` | advisory | toàn DB: 7 ô `agent_advisory`, đều desktop, đều có `session_id`; 0 `pass/fail` từ phiên | SQL; `test_checklist_agent_rows.py::test_every_assessment_status_is_an_advisory_cell_and_never_pass_or_fail`, `test_checklist_phase9_qa.py::test_q4_no_advisory_session_ever_writes_a_pass_or_fail_result_row` | PASS |
| A7-N3 | âm | Hai phiên cùng checklist không chạy đồng thời | tuần tự | chỉ có 1 dòng agent trên stack nên chưa đo chồng lấn trực tiếp; test tự động | `test_checklist_agent_rows.py::test_each_agent_row_is_one_agent_loop_session_in_row_order_with_its_idempotency_key` | PASS (tự động) |

## Acceptance 8 — Xuất xlsx
| ID | Loại | Bước | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|---|
| A8-P1 | dương | `GET /export.xlsx` từ correct và broken; so với file gốc đã tải lên | cùng danh sách và thứ tự entry (7); mọi entry trừ `xl/worksheets/sheet1.xml` giống byte; bỏ `<c>` cột F, G dòng ≥ 2 thì sheet giống byte; ô giữ `s="1"`; XML hợp lệ; ô tăng dần theo cột | đúng cả hai | `xl-out.txt` | PASS |
| A8-P2 | dương | Chuỗi trong ô kết quả | đúng 6 chuỗi cố định | correct: Đạt 32, Lỗi chạy 6, Cần kiểm tay 4, Không áp dụng 2; broken: Đạt 14, Không có/Sai 16, Lỗi chạy 8, Cần kiểm tay 4, Không áp dụng 2 (khớp tổng `GET /results`) | `xl-out.txt` | PASS |
| A8-P3 | dương | Nút "Download filled xlsx" trên dashboard | file giống byte với API | 1280 và 390: sha256 bằng nhau | `ui11.txt`, `dl390.txt` | PASS |
| A8-N1 | âm | Checklist chưa có kết quả (`parsed`) | 409 `no_results` | 409 `no_results` | lệnh trong báo cáo mục 7 | PASS |
| A8-N2 | âm | Người ngoài / kế hoạch đổi | 404 / không xuất | test tự động | `test_checklist_export.py::test_an_outsider_is_told_404_and_a_changed_plan_has_no_results_to_export` | PASS (tự động) |
| A8-M1 | thủ công | Mở bằng LibreOffice/Excel không báo sửa lỗi; `soffice --convert-to csv` | thành công | KHÔNG chạy: `soffice`/`libreoffice` không có trên máy; chưa có người mở tay | — | — |

## Acceptance 9 — Dashboard (stack thật, 1280×720 và 390×844)
| ID | Loại | Bước | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|---|
| A9-P1 | dương | Danh sách rỗng, hộp tải lên, map cột, bảng 196 dòng, 404, không quyền, hộp duyệt, trang `resolved` | `scrollWidth` ≤ bề rộng viewport | 1280/1280 và 390/390 mọi bước | `fe-developer-r1.md` mục 3; `qa/phase-11/live-a9*.json` | PASS |
| A9-P2 | dương | Ma trận kết quả của correct (44 ô), broken (44), big (392 ô, 392 dòng bảng) + hộp duyệt + tải xlsx | `scrollWidth` ≤ viewport, có chữ trạng thái | 1280/1280 và 390/390 cả 4 màn; huy hiệu chữ Pass/Fail/Run error/…; chữ "The run did not finish in time." ở ô quá hạn; 0 request ghi khi mở hộp duyệt | `ui11.txt`, ảnh `qa-*-matrix-*.png`, `qa-*-approve-dialog.png` | PASS |
| A9-N1 | âm | Lỗi 404/409/413/5xx, đang tải, rỗng, không quyền có chữ | có chữ | 404 + không quyền trên stack thật; 409/413/5xx/loading/rỗng bằng API giả (81 ca spec UI, 0 skip) | `qa/phase-11/ui-specs-next-dev.txt` | PASS |
| A9-N2 | âm | Spec UI phase 4 + 8, số skip = 0 | 0 skip | 81/0/0 | `ui-specs-next-dev.txt` | PASS |
| A9-N3 | ghi chú | Đăng nhập cookie thật; thứ tự focus bàn phím | — | chưa kiểm (auth giả `/auth/me`, như phase 4/8) | `fe-developer-r1.md` | — |

## Acceptance 10 — chờ phase 12.

## Acceptance 11 — Cổng chất lượng
| ID | Loại | Bước | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|---|
| A11-1 | dương | `uv run ruff check .` | không thêm lỗi so với HEAD (`run.py:292` được liệt kê) | 11 lỗi: 1 ở `benchmark/vision/accuracy/run.py:292` (liệt kê), 10 ở `reports/survey/input/dump_xlsx.py` (file chưa track của plan này, không có ở HEAD) | `be-developer-r1.md`; QA chạy lại: Found 11 errors | FAIL |
| A11-2 | dương | `uv run pytest --basetemp=.pytest-artifacts/tmp-s1` | xanh, chập chờn ghi rõ | dùng lại số của be-developer (nhóm g1–g9, A/B ở HEAD): không hồi quy do plan; chập chờn `test_vision_page_batch`, `test_vision_target_preflight/viewport_scan` ghi rõ | `be-developer-r1.md` | PASS (dùng lại) |
| A11-3 | dương | Dashboard test / typecheck / lint | xanh | 112/0/0; tsc exit 0; eslint exit 0 | `fe-developer-r1.md` mục 2 | PASS (dùng lại) |
| A11-4 | dương | Spec worker liên quan, 0 skip | 0 skip | 196 passed / 0 skip trong image worker | `qa/phase-11/worker-image-specs.txt` | PASS (dùng lại) |
| A11-5 | dương | Hai graph + `hgraph check` | không lệch | `hgraph check`: 10 graph, 707 file, "Không có vấn đề" | `hgraph.txt` | PASS |
| A11-6 | âm | `hgraph check --changed` | sạch | báo `uncovered-changed`: 164 file đổi, `hgraph which` xác nhận 71 file thật chưa thuộc graph (64 spec trong `packages/contracts/fixtures/checklist-specs/`, `application/runs.py`, `workflows/temporal.py`, `tests/test_run_use_cases.py`, `workers/playwright/src/contract.spec.ts`, 3 file `components/app-shell*`); phần còn lại là cảnh báo giả của file tracked | `hgraph-changed.txt`, `listed.txt` | FAIL |

## Hồi quy (bước 7)
| ID | Loại | Bước | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|---|
| R1 | hồi quy | Run thường `failed` (spec cố ý hỏng trên `/checklist`, test case `generated-81267bb8…`, `POST /runs` có `runner_config`) | vẫn sinh triage + báo cáo | run `850614b8-2fa1-487c-82af-9d943802fb60` `failed` sau 8 s; audit `triage.requested` + `run_report.requested`; outbox `agent.triage.requested.v1`; activity `triage started → unavailable`, `reporting started → unavailable` ("model provider unavailable": provider HF không cấu hình cục bộ); 1 dòng `run_reports`. Cùng DB: 0 triage/báo cáo cho run checklist | `reg1.py`; SQL | PASS (đường đi chạy; nội dung `unavailable` do provider cục bộ) |
| R2 | hồi quy | Draft ADR-047: phiên → yêu cầu draft → duyệt → chạy | chạy được | phiên `fd85d7a5…` `achieved` 25,6 s; draft `749be362…` 201 → duyệt 200 → run `51eee76e-77c3-414d-8a22-11900e8a4f31` `passed` | `draft-e2e/events.jsonl` | PASS |
| R3 | hồi quy | Phiên Vision qua bridge Claude | chạy được | phiên `agent_loop` `claude_cli/claude-opus-5-5` `completed` (`fd85d7a5…`, R2). Phiên engine `planner` (`d399f275…` trên `/checklist`, `cd3fde4a…` trên `/login`) kết thúc <1 s `unavailable/exploration_coverage_incomplete`; trong DB chưa có phiên `planner|claude_cli` nào `completed` (6 `unavailable` hôm nay + 3 cũ) — không A/B được ở HEAD (không build lại) | `reg3.py`; SQL | PASS (agent_loop) / ghi chú planner |
| R4 | hồi quy | `run_task_stability.py --help`, rồi vòng nhỏ nhất (`--task login-success --repeat 1`) | STABLE | `login-success #1: completed achieved (20.3s)`, "Runs that did not complete: none", `STABLE` | `.pytest-artifacts/phase-11/stability/` | PASS |

## Rủi ro chung — hạn 600 s (đo)
| ID | Bước | Mong đợi | Thực tế | Bằng chứng | KQ |
|---|---|---|---|---|---|
| RK1 (r1; xem RK1-r2 bên dưới) | Checklist big 196 dòng: resolve rồi chạy | không lô nào `run_timeout` | resolve 200 run: state `completed` sau khoảng 600 s khi còn ~66 run `queued`, cuối cùng cả 200 xong sau ~16 phút; chạy 200 run: `done` ở 610,5 s với 103 run xong, ghi 170 ô `error run_timeout`, 162 pass, 22 na, 38 `target_unresolved` (dòng đối chứng); các run quá hạn vẫn chạy tiếp ~9 phút sau khi checklist `done` | `big-summary.txt`, báo cáo mục 5 | FAIL (chặn phase 12) |
