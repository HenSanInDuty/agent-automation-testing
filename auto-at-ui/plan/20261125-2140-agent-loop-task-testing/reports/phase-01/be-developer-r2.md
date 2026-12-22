STATUS: DONE (hgraph check --changed vẫn exit 1 trước commit do lỗi đường dẫn của chính hgraph; mọi file đã nằm trong graph, `hgraph check` đầy đủ exit 0)

CONTEXT_CHECK
- conventions: auto-at-ui/AGENTS.md, docs/code-standards.md (vòng 1)
- graphs: docs/graphs/* (đã sửa vòng này)
- blast radius: không sửa source

## Graph đã đổi (đều trong `auto-at-ui/docs/graphs/`)
- `vision-agent-loop`: `sync --apply` (thêm `vision_task_assessment.py`, `test_vision_agent_task_assessment.py`; sync cũng bỏ `vision_coverage.py` và `contracts/vision.py` vì không còn import).
- `vision-dashboard`: `sync --apply` (thêm `agent-ui.tsx`, `section.tsx`, `vision-task-assessment.tsx`, `vision-task-assessment-model.ts`) + `add` `vision-task-assessment-model.test.ts`.
- `vision-exploration`: `add` `routes/generation.py`, `domain/ports.py`, `tests/test_vision_handoff_repository.py`, `tests/test_vision_tree_capacity.py`, `tests/test_vision_operation_transport.py`, migration `c8d0e2f4a6b8` (cạnh `models.py` đã có trong graph).
- `codex-bridge`: `add` `tests/test_codex_bridge_qualification.py`, `tests/test_codex_bridge_spool.py`.
- `task-ui-stability` (MỚI, owner be): `scripts/run_task_stability.py`, `benchmark/task_ui/stability.py`, `benchmarks/targets/task-ui/server.mjs`, `tests/test_task_stability.py`; đã điền 3 mục mô tả. Dùng graph mới vì chức năng fixture + bộ đo không thuộc graph nào.
- `README.md` (mục lục graph) được hgraph tự cập nhật.
Không dùng cơ chế loại trừ (hgraph không có).

## Kết quả
```
$ hgraph check
hgraph check — 7 graph, 527 file source
✔ Không có vấn đề.        (exit 0)

$ hgraph check --changed        (exit 1)
File vừa đổi: 49
✖ [uncovered-changed] ... 39 mục dạng `auto-at-ui/apps/...`, `auto-at-ui/tests/...` (toàn bộ file M đã tracked)
```
Không còn `[drift]`, không còn file mới nào chưa vào graph. Nguyên nhân 39 mục còn lại: `gitChanged()` trong `~/.claude/skills/h-graph/tools/hgraph.mjs:781` dùng `git diff --name-only` (đường dẫn tính từ git root = `agent-at/`, có tiền tố `auto-at-ui/`) trong khi graph lưu đường dẫn tính từ `auto-at-ui/`. `ls-files -o` thì đúng đường dẫn, nên chỉ file đã tracked bị báo. Kiểm chứng: `hgraph check --changed --max 0 | grep auto-at-ui/ | sed 's#^  auto-at-ui/##' | xargs hgraph which` cho 39 ✔ / 0 ✖. Mọi file này đều thuộc graph. Sau khi commit xong thì `git diff HEAD` rỗng và lệnh sẽ exit 0; trước commit thì không thể exit 0 nếu không sửa tool (ngoài phạm vi). Đề xuất: sửa hgraph dùng `git diff --relative` hoặc chạy `--root` ở git root.

## commit-05 cập nhật
Thêm 6 file graph (`README.md`, `codex-bridge.md`, `task-ui-stability.md`, `vision-agent-loop.md`, `vision-dashboard.md`, `vision-exploration.md`); `commit-05.msg` thêm dòng "Update the hgraph graphs and add task-ui-stability for the new files."

## Tự kiểm lại
```
commit-01 6 | commit-02 30 | commit-03 11 | commit-04 9 | commit-05 16
total 72 unique 72 union==expected True diff []
missing []
```
File còn lại sau 5 commit: chỉ `plan/20261125-2140-agent-loop-task-testing/reports/` (cố ý).
