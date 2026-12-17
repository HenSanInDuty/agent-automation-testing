STATUS: DONE (bước 4 vẫn chờ rebuild stack)

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md`, ADR-049 (đã đọc ở r1); `config.py` là nơi duy nhất đọc env (thêm `git_sha` ở đó).
- graphs: không graph nào phủ file checklist (graph phase 11); `hgraph check` sạch ở r1, không thêm/xoá file import mới ngoài migration + test.
- blast radius: thêm cột vào `checklist_approvals` (consumer: `status_counts` đọc `checklist_results`, không đọc cột mới), `Settings.git_sha` mới, `decide()` thêm tham số có mặc định.

## Thay đổi r2
1. `POST /decision` thêm `accept_unresolved: [row_no...]` (int >= 1, tối đa 500).
   - Dòng `check` chưa resolve (count != 1, trừ `attribute_literal`, hover × mobile, loại không renderer) không nằm trong danh sách vẫn 409 `unresolved_rows` + `row_nos` còn lại.
   - Dòng trong danh sách thì duyệt, chạy, và ra `error` (`target_unresolved`) theo phân loại.
   - `row_no` trong danh sách mà KHÔNG phải dòng chưa resolve (không tồn tại, đã resolve 1 phần tử, hover, kind không renderer, dòng manual) -> 422 `accept_unresolved_invalid` kèm `row_nos` các số sai (mã tự đặt). Từ chối (`approved: false`) mà kèm danh sách khác rỗng cũng 422. Số 0 bị schema chặn (422 của FastAPI).
   - Danh sách đầy đủ nằm trong `plan_snapshot.accept_unresolved`; audit ghi `checklist.approved:accept_unresolved={n}:{sha256 12 ký tự của danh sách}` (cột `action` tối đa 200 ký tự nên không chép cả danh sách).
2. `checklist_approvals.plan_snapshot` (JSONB, nullable), ghi lúc duyệt (từ chối: null). Nội dung: `plan_hash`, `target_url`, `column_map`, `renderer_version`, `rows[{row_no, area, plan_source, plan}]` (mọi `RowPlan`; `area` cần để chia lô y hệt), `analysis{provider, model, prompt_version}` (lần phân tích mới nhất của checklist; null nếu không có), `git_sha`, `git_sha_missing_reason`, `accept_unresolved`.
   - SHA git: `Settings.git_sha` (env `GIT_SHA`, mặc định None). Không có thì `git_sha: null` và `git_sha_missing_reason: "GIT_SHA is not set for the control plane"`. Compose hiện chưa đặt `GIT_SHA` (không sửa compose/.env); muốn có SHA thật phải truyền `GIT_SHA` cho `control-plane` khi build/chạy.
3. Migration `migrations/versions/e2a4c6d8f0b1_add_checklist_plan_snapshot.py` (revises `d1f3a5c7e9b2`): `upgrade` = `ADD COLUMN plan_snapshot JSONB NULL`; `downgrade` = `DROP COLUMN plan_snapshot`. Không backfill (chưa có approval nào ngoài test), không khoá đáng kể (thêm cột nullable, không default). Chạy upgrade -> downgrade về `d1f3a5c7e9b2` -> upgrade chỉ trên DB tạm `p6-pg` (test `test_the_snapshot_migration_goes_down_and_up_again`); test sẵn có `test_migration_upgrades_matches_the_models_and_downgrades_cleanly` (phase 1) so metadata model với migration và downgrade về `c8d0e2f4a6b8` rồi lên head, vẫn xanh. KHÔNG chạy lên DB stack.
   - Test ghim head sẵn có: `tests/test_vision_handoff_repository.py` so với `ScriptDirectory.get_current_head()` — nằm trong nhóm hồi quy, xanh.

File sửa: `application/checklist_execution.py` (`AcceptRejected`, `decide(..., accept_unresolved)`, `_snapshot`), `api/v1/routes/checklist_runs.py` (body + 422), `infrastructure/persistence/checklist_repository.py` (`add_approval(plan_snapshot=)`), `infrastructure/persistence/models.py` (cột), `config.py` (`git_sha`). File ngoài danh sách r1: `models.py`, `config.py` (cần cho cột/SHA, theo yêu cầu của phiên chính). File mới: migration, và 6 test thêm vào `tests/test_checklist_runs_routes.py`.
Script (scratchpad, không trong repo): `...\scratchpad\p6-stack\stack_oracle.py` đã sửa: gửi `accept_unresolved` = dòng `control` của oracle (và trên `--page broken` các dòng có `resolve.broken_count` khác 1, tức `menu-promotions`); in kết quả khi KHÔNG gửi danh sách (kỳ vọng 409); bỏ `--gate`/`demote`; mọi ô lệch oracle là exit 1.

## Test mới (đều chạy trên DB tạm)
- `test_a_listed_unresolved_row_is_approved_runs_and_ends_as_an_error`: danh sách thiếu -> 409 còn lại đúng dòng; danh sách đủ (có số trùng) -> 200, snapshot + audit; chạy xong 2 ô ra `error target_unresolved`, ô lân cận vẫn `pass`.
- `test_a_listed_row_that_is_not_unresolved_is_refused_with_422` (dòng đã resolve, số không tồn tại, dòng carousel, số 0, từ chối kèm danh sách).
- `test_a_clean_plan_with_a_list_is_refused_because_the_row_is_not_unresolved`.
- `test_the_approval_keeps_a_snapshot_that_renders_the_same_specs_without_the_model`: đủ trường; dựng lại spec từ snapshot bằng `render_checklist` ra đúng tập `playwright_test_source` của các test case chấm điểm đã tạo (không gọi model).
- `test_a_rejection_stores_no_snapshot_and_the_git_sha_comes_from_settings`.
- `test_the_snapshot_migration_goes_down_and_up_again`.

## Output thật
```
Phase 6 có DB (p6-pg, cổng 55821): tests/test_checklist_execution.py tests/test_checklist_runs_routes.py
  63 passed, 7 warnings in 48.06s
Phase 6 không DB:
  31 passed, 32 skipped, 3 warnings in 68.96s     (32 skip = ca cần PostgreSQL)
Hồi quy có DB: pytest tests -k "checklist or run_use_cases or outbox or alembic or migration or handoff"
  530 passed, 2 skipped, 3165 deselected, 2 xfailed, 48 warnings in 231.76s (0:03:51)
uv run ruff check . --output-format concise
  Found 11 errors   (run.py:292 + 10 ở dump_xlsx.py — sẵn có; 0 lỗi ở file phase 6)
```
Lưu ý khi chạy: tôi chạy `ruff --select I001,F401 --fix` trên `tests apps migrations`; `git status --short` chỉ tăng 1 (migration mới), không có file lạ bị sửa.

## Mục còn mở
- `Error: ` đầu `error_message` (r1 mục 2) vẫn cần xác nhận ở bước 4.
- Bước 4: lệnh như r1 (`stack_oracle.py --page correct` / `--page broken`, project `377156b4-b507-4b19-b8c1-2e51f0bfbbc2`); cần rebuild `control-plane` + `temporal-worker`; entrypoint sẽ áp migration `e2a4c6d8f0b1`.
- Muốn `git_sha` thật trong snapshot: đặt env `GIT_SHA` cho `control-plane` (ngoài phạm vi lượt này).

## Dọn
`p6-pg` đã dừng (`docker ps -a --filter name=p6-` = 0), không tiến trình nền, không đụng compose/.env/mongchiton/DB thật, không commit.

GRAPH_UPDATE
- graph đã cập nhật: không cần — file checklist chưa thuộc graph (lập ở phase 11).
- file mới đã đưa vào graph: không (`migrations/versions/e2a4c6d8f0b1_add_checklist_plan_snapshot.py`, chờ phase 11).
- hgraph check --changed: chỉ `uncovered-changed` đã biết (như r1); không drift.
