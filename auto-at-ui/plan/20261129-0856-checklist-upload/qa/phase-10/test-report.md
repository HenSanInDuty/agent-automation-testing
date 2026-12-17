QA VERDICT: FAIL

# Phase 10 — báo cáo QA (r1, 2026-11-30)

## Phán quyết
FAIL vì một lỗi hợp đồng (F1) chặn đường tạo plan cho `network_state` qua PUT /rows và qua phân tích. Renderer, kho mẫu và oracle 80 ô đều đạt.

### F1 (FAIL) — `network_state` không có `target` bị hợp đồng coi là `target_missing`
- Vị trí: `packages/contracts/src/auto_at/contracts/checklist_analysis.py:60` (`PAGE_LEVEL_KINDS = {"url_slug", "seo_meta"}`) và `:193` (`plan_problem`).
- Renderer khai báo `network_state` là `page_level=True` (không dùng target) và oracle dòng 17-20 không có target. Hợp đồng vẫn đòi target.
- Tái hiện (stack, bước thật): `PUT /api/v1/checklists/{id}/rows` với plan dòng 17 của oracle → `422 {"code":"plan_rejected","row_no":18,"reason":"target_missing"}`.
- Tái hiện offline: với `RowPlan(**oracle.rows[16..19].plan)`, `plan_problem(..., min_confidence=None)` trả `target_missing` cho cả 4 dòng (`items-empty`, `items-error`, `items-loading`, `items-unmatched`); `promo-carousel` trả None.
- Hệ quả: model phân tích (prompt chỉ nói `url_slug`/`seo_meta` không cần target) hoặc người sửa dòng mà không điền target thì `network_state` bị hạ xuống `manual`/bị từ chối, nên acceptance 6 cho các dòng 17-20 không đi được bằng luồng thật. Cách tránh duy nhất: điền một target giả (tôi đã dùng `{"text":"Danh sách sản phẩm"}` để đi tiếp).
- Test giữ lỗi này: `tests/test_checklist_phase10_qa.py::test_qa_f1_a_network_state_plan_without_target_is_not_demoted_to_manual` (xfail strict; khi sửa xong, đổi thành test thường).
- Trả về: be-developer. Sửa gợi ý: thêm `network_state` vào `PAGE_LEVEL_KINDS` (file phase 3, cần user cho phép đổi ngoài phạm vi) và cập nhật câu trong prompt `checklist_analysis.py:34` cùng `prompt_version`.

### F2 (môi trường, không tính FAIL của phase) — chạy qua nền tảng trên stack không ổn định
- Với tải đồng thời (mọi lô của resolve/run phát cùng lúc) worker `auto-at-ui-playwright-worker-1` (1 GiB, shm 64 MiB; cgroup `memory.events max` 333789) cho `errored` "Generated source blocked by execution policy." sau 65 s hoặc `failed`. Đã gặp F-W1 ở QA phase 8 và OBS-3 ở phase 9.
- Chứng cứ cô lập: 22 run → ~7 run có kết quả; 12 run → 1-2; chỉ 2 run đồng thời (carousel desktop + mobile) vẫn hỏng một run. Cùng nguồn của run lỗi (`r17@mobile`, `r17@desktop`) chạy riêng trong container worker bằng Playwright 1.50.1: `1 passed (2.1s)`. Cùng 22 nguồn qua `assertAllowedGeneratedSource` của repo: 22 passed. Không rebuild/restart stack nên không thử giảm tải.
- Hệ quả: không đối chiếu được từng ô qua `POST /runs` (S-7). Thay bằng chạy tuần tự trong chính container worker (S-1).
- Ghi nhận khác: cùng `plan_hash` thì `POST /resolve` trả kết quả cũ trong 0,1 s (không chạy lại); muốn resolve lại phải đổi plan.

## Môi trường
Windows 11, node v24.12. Test DB: `postgres:17-alpine` tạm `q10-pg` (cổng 55437) + `q10-pytest` (image `auto-at-ui-control-plane`, mã chép bằng `docker cp` vì mount `/d/...` của Docker này không thấy repo). Đã xoá (`docker ps -a --filter name=q10-` = 0). Stack: API :7000, `task-target` mới, `playwright-worker` Playwright 1.50.1 (image cũ 2026-11-29; `workers/playwright/src/execute.ts` trong working tree đã đổi so với image, không liên quan phase 10), Claude bridge chạy. Header `X-Tenant-Id: demo-tenant`, `X-Actor-Roles: tenant_admin`, actor `qa-p10-uploader` (tải lên/sửa/resolve) và `qa-p10-reviewer` (duyệt). Không chạm mongchiton.vn hay origin ngoài.

## Bằng chứng
- QA pytest: `59 passed, 1 xfailed` (`tests/test_checklist_phase10_qa.py`, host, 1.5 s).
- Spec worker: `checklist-phase10-qa.spec.ts` + `checklist-spec-corpus.spec.ts`: `146 passed (3.6s)`, 0 skip.
- Nhóm DB trong container: `1 failed, 782 passed, 4 skipped, 2 xfailed in 258.72s`. Fail duy nhất `test_checklist_bridge.py::test_a_real_claude_process_returns_a_checklist_answer_without_the_vision_log_fields` (`bridge_malformed_output`; cần tiến trình `claude` thật, đã có từ phase 9, file không đổi ở phase 10). 3 skip `node is not installed` chạy lại trên host: `tests/test_checklist_fixture.py tests/test_checklist_checks_dynamic.py tests/test_checklist_renderer.py tests/test_checklist_phase10_qa.py`: `166 passed`. Skip còn lại: `test_checklist_xlsx.py:430` `CHECKLIST_SAMPLE_XLSX` (phase 1).
- ruff: `Found 11 errors` = `benchmark/vision/accuracy/run.py:292` + 10 ở `plan/.../survey/input/dump_xlsx.py` (có sẵn); file QA sạch.
- Oracle trên stack (`oracle-compare.txt`): 80/80 ô khớp (dòng 1-15 giữ nguyên; carousel đúng pass, hỏng `slide did not change` fail; 3 dòng network đúng pass, hỏng fail; mẫu URL không khớp `error`).
- Thời gian lô (tuần tự, `oracle-*-times.txt`): carousel 11.8 s (đúng) / 7.3 s (hỏng), lô lớn nhất 12.1 s, network 3.2-5.5 s; đều dưới 65 s. Trường hợp xấu (interval 15 s) = 44 s tính từ hằng số, kiểm bằng unit (B-5).
- Stack resolve: dòng `network_state` ghi `resolve.requests = ["http://task-target:7300/api/checklist/items"]`, `count 1`; carousel ghi `slides=3 active=0`. Phân tích Claude: 22 dòng, 1 lô, đạt. Cổng duyệt: `409 {"code":"unresolved_rows","row_nos":[22]}`.
- Run id thật (resolve): `4fc53264-40ac-4a25-bebf-04753270d605` (carousel desktop, failed do F2), `5e36500b-a70c-476e-bda8-0f08b1dd3f95` (carousel desktop, passed), `aed1ab94-6d13-44fa-b9c1-c9735617255e` (carousel mobile, errored do F2), `b95f814d-8157-470f-851a-9028d6c0cf25` / `049994c6-88a6-411b-8f12-8b592cfa994c` (items-empty desktop/mobile, passed). Checklist `b4f2e6b1-9789-42f3-835a-198b45512320` (trang đúng). Trang hỏng chưa tạo checklist riêng vì hết thời gian; trang hỏng được kiểm bằng S-1.

## Chưa test được
- `POST /runs` theo oracle qua nền tảng, cả hai trang, và đo thời gian lô qua nền tảng — F2.
- Cổng duyệt chặn `count = 0` của dòng thiếu `url_pattern` ở kết quả resolve thật — resolve của dòng đó ra `resolve_missing` (F2); phủ bằng unit của developer (`test_a_row_without_url_pattern_...`, `test_checklist_execution` `unresolved_rows [2,3,4,5,6,9]`) và case E-1/E-4.
- Chưa chạy trên mongchiton.vn (phase 12).
- Stress test: không cần — không đổi transaction/lock; vòng lặp bị chặn bởi trần 4 test/lô và 20 mục `requests`.

## Cổng graph
`hgraph check --changed` chỉ báo `uncovered-changed` (đa số file checklist; graph `checklist-upload` do phase 11 lập theo plan; phase 8/9 cũng PASS với cùng trạng thái). Không có `drift`/`stale-file`. File QA mới (`tests/test_checklist_phase10_qa.py`, `workers/playwright/src/checklist-phase10-qa.spec.ts`) cũng chưa vào graph; để phase 11.

## Dọn
`q10-pg`, `q10-pytest` đã xoá. Trong container worker còn thư mục `/tmp/p10` (spec nhỏ, thuộc root, xoá bị từ chối; mất khi container tạo lại). Checklist QA (`b4f2e6b1…`, và checklist trang hỏng chưa tạo) còn trong DB local. Không commit/stash.

## Tài liệu
`qa/phase-10/test-cases.md`, `qa/phase-10/test-report.md`, `qa/phase-10/oracle-compare.txt`, `qa/phase-10/oracle-*-times.txt`; script ở `.pytest-artifacts/phase-10/` (`p10.py`, `gen.py`, `classify.py`, `oracle-run.sh`).

## r2 (2026-11-30) — kiểm lại F1
F1 đã sửa (network_state thêm vào PAGE_LEVEL_KINDS). Host: 179 pass, 2 skip (DB). Stack: PUT /rows network_state dòng 17-20 không target -> 200; carousel không target -> 422 target_missing. Resolve có ô resolve_missing do F-W1 nên không chạy được run chấm điểm; oracle 80 ô đã đạt ở r1. Graph: uncovered-changed chờ phase 11. Chi tiết: reports/phase-10/qa-r2.md.

QA VERDICT: PASS (gộp r1 + r2; F1 đóng, F2/F-W1 là môi trường)
