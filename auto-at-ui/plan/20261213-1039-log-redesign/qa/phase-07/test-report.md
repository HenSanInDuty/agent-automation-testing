# Phase 7 — test report (QA r1)

QA VERDICT (r2, 2026-12-14): PASS. Tiêu chí 12 nay ĐẠT (ruff chỉ còn lỗi sẵn run.py:292; test_playwright_worker_compose.py 3 passed; hgraph check exit 0; xem reports/phase-07/qa-r2.md). Các mục KHÔNG ĐO khác giữ nguyên như r1.
(r1: FAIL một tiêu chí 12; 11/12 tiêu chí ĐẠT hoặc ĐẠT có hạn chế; tiêu chí 6 thiếu ảnh.)

## Môi trường

Stack local 4 compose file + `--profile claude`, engine Kiri; control-plane, temporal-worker, playwright-worker, claude-bridge không rebuild trong lượt này. Postgres fixture `agent-task-fixture-postgres` (đã dừng, đã kiểm). Giờ UTC, 2026-12-13, 15:10Z–17:15Z.

## pytest theo nhóm (so `reports/phase-01/test-baseline.md`: 3 failed, 4261 passed, 39 skipped, 4 xfailed)

| Nhóm (file thứ tự tên) | Kết quả | Thời gian | Ghi chú |
|---|---|---|---|
| c1: file 1–24 | 582 passed, 13 skipped | 164 s | |
| c2: 25–50 | 1087 passed, 1 failed, 5 skipped, 2 xfailed | 361 s | hỏng `test_qa_dump_sources_for_the_worker_check` (hỏng sẵn) |
| c3: 51–75 | 363 passed, 18 skipped | 140 s | |
| c4: 76–105 | 845 passed, 1 failed, 4 skipped, 2 xfailed | 252 s | hỏng MỚI `test_playwright_worker_compose.py::test_compose_worker_reports_a_deterministic_pass` |
| c5: 106–140 | 622 passed, 1 skipped | 223 s | |
| c6: 141–160 + 38 test đầu của `test_vision_page_batch` | 347 passed, 1 failed | quá 530 s, dừng giữa `test_vision_page_batch` | hỏng `test_gehihi_manifest_provenance_and_mocked_response_gates` (hỏng sẵn) |
| c7+c9: `test_vision_page_batch.py` | 67/82 passed | hai lượt quá 500 s | 15 test cuối (từ `[visual_delayed]`) KHÔNG ĐO |
| c8: 162–189 | 418 passed | 331 s | |

Tổng 4 293 passed (không trùng), 3 failed, ~41 skipped, 4 xfailed, 15 không chạy. So với mốc: `test_a_job_outside_the_closed_envelope_is_rejected[changes0]` hỏng ở mốc nay pass (không rõ nguyên nhân, có thể thất thường); hỏng mới: 1.

Nguyên nhân hỏng mới: `tests/test_playwright_worker_compose.py:197` kỳ vọng tập `artifact_kinds` có `trace` và `video` cho run pass mặc định; mặc định phase 2 bỏ hai loại này. Test gọi control-plane trong stack (`docker compose exec`), nên cần phase 2 cập nhật test (hoặc payload test truyền `trace_on_success` / `video_on_success`). Chủ sở hữu: phase 2 (be-developer).

## Lint và test khác

| Bộ | Kết quả |
|---|---|
| `uv run ruff check .` | 7 lỗi: 1 sẵn (`benchmark/vision/accuracy/run.py:292` E501), 6 mới trong file QA phase 6 (`qa/phase-06/s3ro-readonly-probe.py`: E501, E401, I001, F401, E501) và phase 5 (`tests/live_qa_log_redesign_p5.py` I001). Không phải code sản phẩm. Chủ sở hữu: QA phase 5/6 (dọn hoặc loại khỏi phạm vi ruff). |
| `apps/dashboard` `npm test` / `typecheck` / `lint` | 249 pass / 0 / 0 (mốc 236 pass; 13 test mới) |
| `workers/playwright` `tsc` | 0 |
| `workers/playwright` `eslint` | 22 lỗi, tất cả ở file không thuộc plan (`fixtures/*`, `origin-guard.cjs`, `vision-contract.ts`, `vision-dom.spec.ts`, `vision-outcome-capture.spec.ts`); mốc không có lint nên không so được |
| `workers/playwright` `playwright test` | 619 passed, 1 failed (`execute-results.spec.ts:79`, hỏng sẵn), 337 skipped. `checklist-phase10-qa.spec.ts` không chạy được: thư mục `.pytest-artifacts/phase-10/sources` không đọc được (`scandir UNKNOWN` trên Windows; test pytest `dump_sources` hỏng sẵn đã xoá dở các file khi tôi chạy c2). Ảnh hưởng ~76 test KHÔNG ĐO; mốc: 695 passed gồm cả spec này, mốc hỏng thứ hai `vision-agent-mode.qa.spec.ts:217` lần này pass. |

## Phần chưa test được

- Ảnh bốn loại phiên của timeline (tiêu chí 6): không chụp lại; unit test của model (249) pass.
- 15 test cuối của `tests/test_vision_page_batch.py` và spec phase 10 của worker (xem trên).
- Xoay vòng log `max-size` trên Kiri và hành vi mặc định trên Docker thật.
- `/healthz` trả >= 400 và `api.request.failed` trên stack thật; dòng `level=error` thật để kiểm `error_type` (chỉ có unit test).
- 3 phiên "trước" cùng task cho tiêu chí 5 (stack đã rebuild); dùng nền 7 ngày (31 dòng) và `reports/phase-04/baseline.md`.
- mongchiton.vn: không chạy (production; guard cấm ghi; mặc định bỏ).
- Stress test: không cần — không đổi vòng lặp trên tập lớn, truy vấn không index hay lock; job dọn giữ trần 100 dòng/giờ.

## Tiến trình còn lại

Fixture Postgres đã dừng. Không mở agent-browser. Dữ liệu QA còn trong DB local: 33 phiên vision fixture, 2 run (`a27b8a76-…`, `93235958-…`).
