STATUS: DONE (cần rebuild image `control-plane` và `temporal-worker`; không tự build)

# Phase 3 — sửa sau FAIL của leader r1 và QA r1 (be-developer, vòng 3)

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md` (đã đọc ở r1); đọc nguyên văn `leader-r1.md`, `qa-r1.md`, `tests/test_checklist_phase3_qa.py`.
- graphs: `codex-bridge` (sync lại), không thêm/xoá file.
- blast radius: 4 file nguồn phase 3 + 1 file test + `benchmark/vision/codex/manifest.json` (user đã duyệt mở phạm vi, chỉ một mục).

## Đã sửa
1. **Bốn mục `delete:` (leader)**: xoá `_Text` và `ANALYSIS_STAGE` (`contracts/checklist_analysis.py`), xoá `get_analysis`, bỏ tham số `keep_hash` và nhánh `if not keep_hash` của `set_checklist_state` (`checklist_repository.py`; `plan_hash` luôn được gán, các caller đều dùng mặc định).
2. **Khoá song song (QA)**: `lock_checklist` thêm `.execution_options(populate_existing=True)`, nên `state` của hàng đã nạp trong session được làm mới theo hàng đã khoá (ghi comment giải thích). Sửa gốc cho cả `request_analysis` và `edit_rows` (cùng đi qua `_writable`). Hai test QA `test_qa_the_checklist_lock_returns_the_row_as_locked_not_as_first_loaded` và `test_qa_concurrent_requests_queue_exactly_one_set_of_batches` xanh; hai test này vốn không có dấu xfail/skip (không có gì để gỡ). Hai ca còn xfail là ca quan sát từ khoá không dấu (ghi nợ, xem dưới).
3. **`accept_text_transfer` phải là JSON `true`**: `AnalysisRequest.accept_text_transfer: object = False` và route truyền `payload.accept_text_transfer is True`. Chọn `object` thay `StrictBool` vì `StrictBool` cho FastAPI ra 422 mặc định, không có mã `transfer_not_acknowledged`. Test mới `test_only_the_json_true_counts_as_the_acknowledgement` (`"true"`, `"yes"`, `1`, `"1"`, `"on"`, `[true]`, `{"a":1}`) → 422 `{"code":"transfer_not_acknowledged"}`, 0 hàng `checklist_analyses`, 0 outbox; test QA `test_qa_the_acknowledgement_must_be_the_boolean_true` xanh. Lưu ý: schema OpenAPI của trường không còn là boolean (hiện `{}`); nếu phase 4 sinh client từ OpenAPI cần biết.
4. **`benchmark/vision/codex/manifest.json`**: chỉ mục `apps/control-plane/application/codex_bridge.py`: `e07c769b...` → `66452ba7ffe600fcb20f3cc554e12698ac0caaab29a7870371ad18dfbf1acaf5` (sha256 của văn bản đọc theo `read_text` như test, nên khác `sha256sum` của byte CRLF). `git diff` chỉ một dòng. `tests/test_codex_bridge_benchmark.py`: `7 passed, 3 skipped`.
5. **Graph**: `hgraph sync codex-bridge --apply` rồi `hgraph check` → `✔ Không có vấn đề` (8 graph, 596 file). `hgraph check --changed` chỉ còn `uncovered-changed` (file checklist chờ graph phase 11 và false positive đã biết).

## Nợ ghi nhận (không sửa theo yêu cầu)
- Từ khoá đổi dữ liệu không dấu ("Dang nhap", "Gui form") lọt hậu kiểm; 2 test QA đánh dấu xfail. Prompt đã yêu cầu tác vụ chỉ đọc.
- `confidence` không áp cho dòng người sửa: user đã chốt giữ.

## Output thật
Test checklist có PostgreSQL (container tạm `p3r3-pg`, cổng 55790 vì 55437 nằm trong dải loại trừ của Windows; plugin ngoài repo; đã `docker rm -f`, `docker ps -a --filter name=p3r3` → 0):
```
tests/test_checklist_*.py
SKIPPED [1] tests\test_checklist_bridge.py:346: claude -p is Linux-only
SKIPPED [1] tests\test_checklist_xlsx.py:430: CHECKLIST_SAMPLE_XLSX is not set
XFAIL test_qa_unaccented_mutating_tasks_are_refused[...] x2 (quan sát từ khoá không dấu)
309 passed, 2 skipped, 2 xfailed in 210.18s
```
`CODEX_BRIDGE_ENABLED=false uv run pytest -k "bridge or generation or outbox or claude or codex"` có DB:
```
572 passed, 33 skipped, 2911 deselected, 50 warnings in 259.87s
```
Không DB (`tests/test_checklist_*.py`, cổng 55437 không tới được):
```
166 passed, 145 skipped, 2 xfailed, 1 warning in 298.36s
```
145 skip gồm các test DB-backed tự bỏ qua; một lượt xanh "0 skip" cần DB tới được (lượt có DB ở trên).
`uv run ruff check .`: `Found 11 errors` = đúng 11 lỗi có sẵn (1 ở `benchmark/vision/accuracy/run.py:292`, 10 ở `plan/.../survey/input/dump_xlsx.py`); 0 lỗi ở file của phase.

## Cần rebuild
Code đổi ở `checklist_repository.py`, `checklist_analysis.py` (route), contract: stack local còn image cũ. Phiên chính cần build lại `control-plane` và `temporal-worker` (không cần `claude-bridge`: không file bridge nào đổi). Lệnh gợi ý: `docker compose -f docker-compose.yml -f docker-compose.codex.yml [-f docker-compose.spool-volume.yml] build control-plane temporal-worker` rồi `up -d` hai service đó. Tôi không build hay restart.

GRAPH_UPDATE
- graph đã cập nhật: `codex-bridge` (`hgraph sync codex-bridge --apply`).
- file mới đã đưa vào graph: không có file mới.
- hgraph check: `✔ Không có vấn đề`; `hgraph check --changed`: chỉ `uncovered-changed`.
