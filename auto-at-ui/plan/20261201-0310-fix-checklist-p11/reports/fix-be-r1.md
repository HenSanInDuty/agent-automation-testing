STATUS: DONE

CONTEXT_CHECK
- conventions: AGENTS.md (qua docs/code-standards.md); docs/api-conventions.md không tồn tại -> bám pattern checklist_*.py
- graphs: checklist-upload
- blast radius: checklist_execution.py/checklist_resolve.py: 9 file bị phụ thuộc (route checklist_runs, dependencies/checklists, agent_rows, export, 3 test), 6 file nền (từ hgraph brief)

## Root cause

### F-1 — duyệt lại sau sửa-rồi-hoàn-tác là ngõ cụt
1. Triệu chứng: `POST /decision` cùng hash trả 200 `replayed:true` nhưng state vẫn `resolved`; `POST /runs` 409 `plan_changed` mãi.
2. Tái hiện: duyệt -> `PUT /rows` đổi dòng (state `analyzed`) -> `PUT /rows` đưa về plan cũ -> `POST /resolve` (dùng lại run, `resolved`) -> `POST /decision` -> `POST /runs`.
3. Mong đợi: gate mở lại (`approved`) vì quyết định cũ ứng với đúng hash này. Thực tế: kẹt `resolved`.
4. Root cause: `application/checklist_execution.py:289-291` (cũ) trả approval cũ ở nhánh replay mà không chuyển state; `:374-375` `start_runs` chỉ chấp nhận `approved/done` nên ném `plan_changed`.
5. Vì sao bây giờ: chỉ lộ khi có ca "hoàn tác về hash đã duyệt"; test cũ chỉ phủ đổi sang hash mới.
6. Blast radius: chỉ `decide` (route `checklist_runs.py`, test execution/phase6/runs_routes); `start_runs` không đổi.

### F-2 — hạn 600 s cố định + run quá hạn không bị huỷ
1. Triệu chứng: 196 dòng/200 run: 170 ô `run_timeout`, resolve báo xong khi còn 66 run `queued`; run quá hạn chạy thêm ~8 phút.
2. Tái hiện: checklist `a940def6-...` (QA r1), 2 run đồng thời.
3. Mong đợi: 0 ô hết hạn giả; chốt quá hạn thì không gửi thêm request. Thực tế: như trên.
4. Root cause: (a) `read_run` (`checklist_execution.py:195` cũ) và `read_batch` (`checklist_resolve.py:123`) so `now - created_at` với `checklist_run_deadline_seconds` cố định (`config.py:158`) trong khi mọi run tạo cùng lúc và xếp hàng qua 2 slot (`temporal_max_concurrent_runs`) nên run thứ 200 chờ ~n/2 lượt; (b) khi quá hạn, `_project`/resolve chỉ ghi ô lỗi, không gọi cancel -> workflow vẫn chạy run `queued`.
5. Vì sao bây giờ: F-W1 giới hạn worker 2 run đồng thời; checklist nhỏ (20 run) chưa chạm 600 s.
6. Blast radius: `Settings` (thêm 1 field + 1 method), `checklist_execution._project`, `checklist_resolve._project`; `CancelRun` có sẵn dùng lại, không đổi.

## Quyết định F-2 (tổ hợp nhỏ nhất)
- Chọn: (1) hạn theo khối lượng: `Settings.checklist_deadline_seconds(n_runs) = checklist_run_deadline_seconds(600) + ceil(n_runs / temporal_max_concurrent_runs) * checklist_run_seconds_each(30, field mới, config.py)`; (2) chốt quá hạn thì huỷ run còn `queued` bằng `CancelRun` (khoá idempotency `checklist-overdue:{run_id}`, lặp lại không tạo thêm event; run `running` để nguyên, trần 65 s của worker áp dụng).
- Không chọn (3) tăng test/run: `MAX_BATCH_TESTS=4` (`checklist_renderer.py:42`) là trần đã đo trên mongchiton (44 s xấu nhất, 6 test bị kill ở 65 s); `render_checklist` không trộn khu vực trong một lô và test `test_rows_of_one_area_share_a_batch_and_areas_do_not_mix` ghim đúng thiết kế đó. ~2 test/run của oracle 196 dòng do plan oracle xoay vòng nhiều khu vực, không phải do cỡ lô; checklist thật gom theo khu vực có lô đầy hơn. Không đụng renderer nên spec kho mẫu không đổi byte (không chạy lệnh cập nhật). Gợi ý ngoài phạm vi: trộn khu vực nhỏ vào lô cần quyết định thiết kế riêng.
- Số n tính trên toàn bộ run của approval (không chỉ run còn chờ) để hạn không co lại khi các run xong dần; resolve dùng tổng số lô.
- Ước lượng 196 dòng (mô phỏng, KHÔNG đo trên stack): n=200 -> hạn = 600 + 100*30 = 3600 s; QA r1 đo 200 run xong ~16 phút (~960 s) -> dư gấp ~3,7, 0 ô `run_timeout` (test `test_a_196_row_checklist_does_not_time_out...` ghim: tuổi 960 s chưa hết hạn, hạn cũ 600 s thì hết). Checklist 22 dòng (20 run): 600+10*30 = 900 s (cũ 600). Số run không đổi (200). Phép đo thật để QA vòng 2.
- Bất lợi: run kẹt thật trong checklist lớn mất lâu hơn mới bị chốt (đổi lại không có timeout giả); chỉnh bằng `CHECKLIST_RUN_SECONDS_EACH` nếu cần (env lấy từ Settings, không thêm vào `.env.example`; file đó không có mục checklist nào).

## Sửa F-1
`checklist_execution.py` `decide`: nhánh replay, nếu `state is RESOLVED` và `resolved_plan_hash == digest` -> `transition(RESOLVED, APPROVED)` + `set_state` + audit `checklist.approved:replayed`; vẫn trả approval cũ `replayed:true`. Bất biến duyệt (không tạo dòng approval mới, test đếm =1), `reviewer_is_author` và khớp `plan_hash` kiểm trước nhánh này nên giữ nguyên (test thêm kiểm tác giả vẫn 409).

## File
- sửa `apps/control-plane/application/checklist_execution.py`: F-1 ở `decide`; hàm mới `cancel_queued`; `_project` dùng hạn theo khối lượng + huỷ queued.
- sửa `apps/control-plane/application/checklist_resolve.py`: `_project` dùng hạn theo số lô + `cancel_queued` (import mới từ checklist_execution; ruff đã sắp import).
- sửa `apps/control-plane/config.py`: field `checklist_run_seconds_each` (30, 1..600) + method `checklist_deadline_seconds`.
- test: `tests/test_checklist_execution.py` (+2: hạn theo khối lượng, ca 196 dòng), `tests/test_checklist_runs_routes.py` (+2: F-1 đầy đủ qua route; F-2 huỷ queued, run `running` không bị huỷ, đọc lại không tạo thêm event), `tests/test_checklist_resolve.py` (+1: resolve quá hạn huỷ queued).
- Không đụng: checklist_renderer.py, checklist_checks_dynamic.py, checklist_repository.py, .env.example, kho mẫu spec.
- Test cũ đổi có chủ ý: không có (mọi test cũ giữ nguyên và pass; hạn mặc định chỉ lớn hơn).
- Public contract: v1 giữ nguyên; thêm 1 config key `CHECKLIST_RUN_SECONDS_EACH`.

Database: không đụng.

## Tái hiện trước/sau
Tạm vô hiệu hai sửa (F-1 nhánh `if False`, bỏ `cancel_queued` ở execution): `test_editing_away_and_back_to_the_approved_plan_reopens_the_gate` và `test_a_checklist_closed_past_its_deadline_cancels_the_runs_still_queued` FAILED; khôi phục rồi pass.

## Test thật (postgres:17-alpine tạm `fcp-pg` cổng 55437 + container `fcp-pytest` mount repo, venv uv; DB thật, 0 DB skip)
```
test_checklist_runs_routes + execution + resolve:  99 passed in 67.24s   (lần đầu, sau khi thêm test)
nhóm A (runs_routes, phase6_qa, phase9_qa, agent_rows, upload, resolve): 229 passed in 156.46s
test_temporal_cancellation, test_run_use_cases, test_temporal_worker_concurrency, test_config: 39 passed in 16.54s
nhóm B (execution, renderer, checks_dynamic, phase1/3/5/7/10_qa, export, routes, xlsx, analysis_*, analyzer, fixture, bridge):
  1 failed, 564 passed, 4 skipped, 2 xfailed in 149.51s
  FAILED: test_checklist_bridge::test_a_real_claude_process... (đã biết, cần tiến trình claude thật; không liên quan)
  SKIPPED: 3x test_checklist_fixture (node không có trong container), 1x test_checklist_xlsx (CHECKLIST_SAMPLE_XLSX) — không phải skip do DB
```
Sau ruff reorder import resolve.py không chạy lại nhóm; chỉ đổi thứ tự import.
`uv run ruff check .`: `Found 1 error` = `benchmark/vision/accuracy/run.py:292` có sẵn (10 lỗi dump_xlsx do junior đã sửa); không thêm lỗi.

## Dọn dữ liệu local — xong
`POST http://localhost:7000/api/v1/runs/{id}/cancel` (header tenant/actor/roles + `Idempotency-Key`, thân `{}`): cả `e8e122bf-...` và `3a6ae002-...` trả `status: cancelled`.

## Dọn
`fcp-pytest`, `fcp-pg` đã `docker rm -f` (0 container `fcp-*`). Thư mục venv tạm vô tình tạo trong repo (`C:/Users/hen/AppData/Local/Temp/venv`) đã xoá; thư mục `C:/` rỗng ở gốc repo có từ trước, không đụng.

GRAPH_UPDATE
- graph đã cập nhật: checklist-upload (`hgraph sync checklist-upload --apply` vì checklist_resolve.py nay import checklist_execution)
- file mới đưa vào graph: không có file mới
- hgraph check: `10 graph, 707 file source ✔ Không có vấn đề.`
