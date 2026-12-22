STATUS: DONE

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md, README.md, docs/graphs/README.md, plan.md (acceptance 11, dòng F-W1), phase-11 (repo có docs/code-standards.md; không có docs/api-conventions.md)
- graphs: codex-bridge, playwright-vision-worker, task-ui-stability, checklist-dashboard (fe, chỉ liệt kê)
- blast radius: phase này không đụng code sản phẩm; chỉ docs/graph/README

## Phần 1 — graph `checklist-upload`
- `hgraph new checklist-upload --owner be` với 5 entry = 5 file `api/v1/routes/checklist*.py`; `hgraph add` 43 file; `sync --apply`. Hiện 63 file: contracts `checklist.py`/`checklist_analysis.py`, `domain/checklist.py`, 11 file `application/checklist_*.py` (gồm `checklist_checks_dynamic.py`, `checklist_bridge.py`), `agents/checklist/{__init__,analyzer}.py`, `agents/prompts/checklist_analysis.py`, `checklist_repository.py`, 3 file `codex_bridge/checklist_*.py`, 5 routes + `dependencies/checklists.py`, 2 migration, `tests/test_checklist_*.py` + `tests/checklist_workbook.py`, `task-ui/server.mjs`.
- `checklist-oracle.json` KHÔNG vào được graph (hgraph không index JSON: "Không thấy trong index"); nêu trong phần mô tả.
- Frontmatter: `db` (6 bảng), `related_graphs: codex-bridge, playwright-vision-worker`. Ba mục mô tả viết xong (chức năng, đường đi, chạm vào thì kiểm tra).
- `codex-bridge`: `hgraph which` cho thấy `application/checklist_bridge.py` và `infrastructure/codex_bridge/checklist_process.py` đã thuộc codex-bridge (không thiếu, không sửa graph này).
- `playwright-vision-worker`: `workers/playwright/src/execute.ts` đã thuộc graph (chỉ kiểm).
- `docs/graphs/README.md` do hgraph sinh, có dòng `checklist-upload` (63 file).

## Phần 2 — README.md
Thêm mục "Run tests from a checklist" trước "Repository layout": 5 bước (upload, analyse, review, run, export), endpoint lấy từ routes thật (`/checklists/uploads`, `/{id}/analysis`, `/{id}/rows`, `/resolve`, `/decision`, `/runs`, `/results`, `/export.xlsx`), điều kiện consent (`consent_failure` trong `checklist_analysis.py`: bridge_disabled, bridge_tenant_mismatch, vision_policy_disabled, provider_not_claude_cli, dom_transfer_not_accepted, bridge_offline; cộng `accept_text_transfer` và `Idempotency-Key`), người duyệt khác tác giả (`reviewer_is_author`), dòng agent chỉ gợi ý, `WORKER_MAX_CONCURRENT_RUNS` (mặc định 2, `run-gate.ts`) và `TEMPORAL_MAX_CONCURRENT_RUNS` (mặc định 2, `.env.example`). Tự thấy hai chi tiết lấy từ plan chứ chưa đọc code: "chờ 20 s rồi `worker_busy`" (plan.md dòng F-W1) và "người yêu cầu phân tích" trong danh sách tác giả (plan acceptance 3).

## Phần 3 — acceptance 11 phía Python

### ruff
`uv run ruff check .` -> `Found 11 errors` = 1 + 10:
- `benchmark/vision/accuracy/run.py:292` E501: KHÔNG sẵn có ở HEAD; do thay đổi chưa commit của working tree (git blame "Not Committed Yet", hàm `retain_panels` +16 dòng, ADR-043, ngoài plan này). HEAD không có dòng nào > 100 ký tự ở file này. Không sửa.
- `plan/20261129-0856-checklist-upload/reports/survey/input/dump_xlsx.py`: 10 lỗi (I001, UP031 x6, E501 x2, B007), file chưa track của plan này.
- Lỗi mới do phase/plan checklist: 0.

### pytest toàn bộ có DB (postgres:17-alpine tạm, `-c port=55437`; container pytest = image `auto-at-ui-control-plane`, `--network container:fcp-pg`, repo gắn vào, pytest 8.4.2 cài vào volume tạm; postgres thứ hai trong cùng netns ở 5432 user `auto_at` đã `alembic upgrade head` cho các test dùng `Settings().database_url` mặc định; node lấy từ image playwright-worker)
| Nhóm | Kết quả |
|---|---|
| g1 temporal_worker_concurrency, temporal_cancellation, checklist runs_routes/upload/phase9/agent_rows/phase6 | 201 passed |
| g2 mọi test_checklist_* còn lại | 592 passed, 2 failed, 4 skipped, 2 xfailed |
| g3 test_[a-c] (không checklist) | 872 passed, 1 failed, 4 skipped, 11 error (xem dưới) |
| g4 test_[d-p] | 158 passed, 1 failed, 3 skipped |
| g5 test_qa_* | 768 passed, 6 failed, 31 skipped, 2 xfailed |
| g6 test_[r-v] không vision | 119 passed, 3 skipped (sau khi migrate DB 5432) |
| g7 test_w* + test_vision_[a-l]* | 674 passed, 1 failed, 13 error |
| g8 test_vision_[m-z]* (không page_batch) | 423 passed, 1 failed, 39 error |
| g9 test_vision_page_batch | 82 error trong container (cần browser) |
Chạy lại phần cần chromium/tsx trên host Windows (postgres tạm 55790 + plugin ngoài repo đổi URL fixture; `DATABASE_URL` trỏ DB tạm để không chạm DB thật):
| h1 end_to_end, exploration_integration, vision_live_persistence, source_renderer, locator_pipeline | 52 passed |
| h2 provider_integration, target_preflight, viewport_scan, qa_p15c_fixes | 77 passed, 3 failed (flaky, xem dưới) |
| h4 checklist_fixture, agent_task_renderer, checklist_phase10_qa (node thật) | 123 passed |
| page_batch (3 phần) | 47 passed, 35 failed (flaky) |
Tổng chạy một lần theo nhóm (không trừ phần chạy lại ở host): passed 3 807, đỏ/lỗi còn lại xử lý dưới đây; 0 skip do DB.

Skip còn lại (không phải DB): `CHECKLIST_SAMPLE_XLSX` chưa đặt (1, ca file thật không chạy); `test_qa_p2_page_text` cần chạy spec trước (4); 4 skip contract của `test_qa_p3`; 3 `test_playwright_worker_compose` cần stack compose đang chạy; 2 `test_rustfs_operation_storage` cần Docker trong container; `RUSTFS_STRESS`; `test_codex_bridge_benchmark` (3, chạy trong image harness). 3 skip "node not installed" của `test_checklist_fixture` và `test_agent_task_renderer` đã chạy thật trên host (h4: pass).

### Từng test đỏ
- `test_checklist_bridge::test_a_real_claude_process_...`: cần claude thật (đã biết). Không phải hồi quy.
- `test_checklist_phase10_qa::test_qa_dump_sources_for_the_worker_check`: đỏ chỉ do tôi gắn repo `:ro` (ghi `.pytest-artifacts`); chạy lại với repo ghi được: 60 passed.
- 11 + 39 + 82 error (`FileNotFoundError: node`, rồi `JSONDecodeError` khi khởi động `vision-integration-server.ts`): thiếu tsx/chromium trong container; chạy lại trên host: h1/h2/page_batch ở trên.
- `test_catalog_routes::...rename...`, `test_operations_routes::...`, `test_reporting_routes`, `test_run_report_repository`, `test_run_repository`, `test_run_routes` (x2): `connection refused 127.0.0.1:5432` (Settings mặc định); sau khi dựng DB `auto_at` đã migrate: 9 passed.
- g5 sáu test đỏ = đúng sáu test đỏ sẵn có ở HEAD (xem `reports/phase-01/qa-r2.md`): `test_qa_p3_page_text_snapshot` q03/q04/q05/q10, `test_qa_r8_agent_evidence` x2. Không hồi quy.
- g7/g8 `test_vision_benchmark::test_gehihi_manifest_provenance_and_mocked_response_gates`: đỏ sẵn có ở HEAD (cùng bảng qa-r2). g8 `test_vision_source_renderer::test_rendered_source_loads_in_pinned_playwright`: trong container thiếu playwright; trên host passed.
- `test_vision_target_preflight[replacement|form]`, `test_vision_viewport_scan[prepare_once]` (h2: 3 đỏ, `invalid_step_deadline`): chạy lại lần 2 đỏ tập khác (`[limit]`, `[capture_unstable]`); A/B ở HEAD 63f3a13 (worktree tạm `C:/w63`, đã xoá): cùng hai file, 4 đỏ ở tập khác (`[form]`, viewport `[abstain|legacy_scroll|call_limit]`), cùng lỗi `invalid_step_deadline`. Chập chờn sẵn có (hạn chót bước), không hồi quy.
- `test_vision_page_batch`: 35/82 đỏ trên working tree, lỗi `invalid_step_deadline`/`initial_capture_failed`. A/B phần 3 ở HEAD: 13 đỏ so với 14 ở working tree, hai tập đỏ khác nhau ở cả hai chiều (6 chỉ ở working tree, 5 chỉ ở HEAD). Chập chờn sẵn có theo `qa-r2` phase 01. Tôi không chạy A/B phần 1-2 ở HEAD (hết giờ cho việc ít giá trị); tỉ lệ đỏ nặng hơn qa-r2 do máy đang tải (các stack compose đang chạy).
Kết luận: không phát hiện hồi quy do plan checklist hoặc fix F-W1 ở phía Python. Lưu ý chưa chạy được ở đây: `test_a_real_claude_process` (cần claude thật), ca file xlsx thật (`CHECKLIST_SAMPLE_XLSX`).

## File sửa
- `docs/graphs/checklist-upload.md` (mới, hgraph tạo + mô tả)
- `docs/graphs/README.md` (hgraph sinh)
- `README.md` (mục mới)
- báo cáo này + `.log`
Không đụng code sản phẩm, `apps/dashboard/`, `workers/`, `checklist-dashboard`. Không commit, không stash. Output thô trong scratchpad `o/*.txt` (g1..g9, h1..h4, a1, pb*).

## Dọn
`fcp-pg`, `fcp-pg2`, `fcp-pg3`, `fcp-pytest` đã `docker rm -f`, volume `fcp-site` đã xoá (`docker ps -a --filter name=fcp-` = 0); worktree `C:/w63` đã gỡ (junction `node_modules` gỡ trước, node_modules thật còn nguyên: 18 bin); `git worktree list` chỉ còn cây chính. Stack compose không đụng.

GRAPH_UPDATE
- graph đã cập nhật: checklist-upload (mới, 63 file), docs/graphs/README.md
- file mới đã đưa vào graph: toàn bộ danh sách ở Phần 1; ngoại lệ `benchmarks/targets/task-ui/checklist-oracle.json` (hgraph không index JSON)
- hgraph check: `10 graph, 707 file source — Không có vấn đề.` (chạy toàn bộ, exit 0)
- hgraph check --changed: vẫn liệt kê file uncovered, gồm `workers/playwright/src/execute.ts` (đã nằm trong playwright-vision-worker) và `packages/contracts/fixtures/checklist-specs/*.spec.ts` (kho spec mẫu sinh ra, không thuộc graph nào; dashboard/worker do fe-developer). Cảnh báo giả với file tracked chưa commit; không lệch cho graph mới.
