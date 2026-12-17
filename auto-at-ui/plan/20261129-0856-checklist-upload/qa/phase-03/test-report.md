STATUS: FAIL

QA VERDICT: FAIL

# Phase 3 — báo cáo QA r1

Chi tiết từng ca: `qa/phase-03/test-cases.md`. Đầu ra thô: `reports/phase-03/qa-r1-*.txt`. Báo cáo tổng: `reports/phase-03/qa-r1.md` (cùng nội dung).

## Môi trường
Windows 11, `uv run pytest`, PostgreSQL 17-alpine tạm `qa-p3-pg` cổng 55793 (plugin ngoài repo `scratchpad/qadb3.py`), `CODEX_BRIDGE_ENABLED=false`, `--basetemp=.pytest-artifacts/tmp-qa3 -p no:cacheprovider`. Container đã `docker rm -f` (kiểm: 0 container `qa-p3*`). Stack `auto-at-ui-*` chỉ gọi API (cổng 7000, header local `demo-tenant`) và một `psql` chỉ đọc; không đổi compose/env.

## Kết quả chạy

Test dev, có DB (`qa-r1-dev-db.txt`):
```
129 passed, 1 skipped (claude -p is Linux-only), 2 warnings in 39.73s
```
File QA mới `tests/test_checklist_phase3_qa.py`, có DB (`qa-r1-qa-file-run2.txt`):
```
7 failed, 39 passed, 2 xfailed, 2 warnings in 35.66s
FAILED ...::test_qa_concurrent_requests_queue_exactly_one_set_of_batches   (AssertionError: [202,202,202,202]; 6 hàng thay vì 2)
FAILED ...::test_qa_the_checklist_lock_returns_the_row_as_locked_not_as_first_loaded  (assert 'parsed' == 'analyzing')
FAILED ...::test_qa_the_acknowledgement_must_be_the_boolean_true[true|yes|1|1|on]  (202 thay vì 4xx)
XFAIL ...::test_qa_unaccented_mutating_tasks_are_refused (2 ca, quan sát)
```
Không DB (`qa-r1-nodb.txt`, 5 file phase 3): `110 passed, 66 skipped, 2 xfailed in 138.18s` (66 skip là ca cần PostgreSQL).

Hồi quy `-k "bridge or generation or outbox or claude or codex"` toàn `tests/`, có DB (`qa-r1-regress-db.txt`):
```
D:\...\tests\test_codex_bridge_benchmark.py:41: AssertionError: assert '66452ba7ffe6...d18dfbf1acaf5' == 'e07c769b5f8e...62e2819085af8'
FAILED tests/test_codex_bridge_benchmark.py::test_offline_manifest_provenance_and_explicit_live_boundary
1 failed, 571 passed, 33 skipped, 2904 deselected, 50 warnings in 247.80s (0:04:07)
```
Ruff (`qa-r1-ruff.txt`): `uv run ruff check . --output-format concise` còn 11 lỗi: `benchmark/vision/accuracy/run.py:292` và 10 lỗi trong `plan/.../survey/input/dump_xlsx.py` (cả hai được loại theo yêu cầu). Không lỗi nào ở file phase 3 hay file QA.

hgraph (`qa-r1-hgraph.txt`): `hgraph check --changed` → `uncovered-changed` (45 file đổi, kể cả mọi file checklist và `application/codex_bridge.py`, `codex_bridge_cli.py`, `runs.py`). Giống phase 1: graph `checklist-upload` lập ở phase 11; `docs/graphs/codex-bridge.md` đã được dev cập nhật nhưng chưa `hgraph sync`/`add`. Tính là chưa sạch.

## FAIL (trả về be-developer)

F-1 (trung bình) — khoá checklist không đọc lại hàng sau khi khoá, hai yêu cầu phân tích song song cùng qua kiểm tra state.
- `application/checklist_analysis.py` `_writable` gọi `get_checklist` (nạp hàng vào session) rồi `lock_checklist` (`infrastructure/persistence/checklist_repository.py:229-235`, `SELECT ... FOR UPDATE`); SQLAlchemy không làm mới thuộc tính của đối tượng đã nạp, nên `locked.state` vẫn là giá trị đọc trước khoá.
- Tái hiện tất định: `test_qa_the_checklist_lock_returns_the_row_as_locked_not_as_first_loaded` (get → writer khác commit `analyzing` → lock; mong đợi `analyzing`, thực tế `parsed`).
- Hậu quả thật: `test_qa_concurrent_requests_queue_exactly_one_set_of_batches` (4 POST, key a, a, b, c, checklist 40 dòng) cho 4 × 202 và 6 hàng `checklist_analyses` (3 request × 2 lô) thay vì 2, tức mỗi key khác nhau tạo bộ lô riêng, gọi model nhiều lần (tốn chi phí, event lặp). Cùng lỗ hổng ảnh hưởng `edit_rows` (state `running` đọc cũ → có thể sửa trong lúc chạy).
- Gợi ý: `.execution_options(populate_existing=True)` trong `lock_checklist` (hoặc khoá trước khi đọc). Không sửa bởi QA.

F-2 (thấp) — cờ đồng ý nhận cả giá trị không phải boolean.
- `api/v1/routes/checklist_analysis.py:AnalysisRequest.accept_text_transfer: bool` (chế độ lax của pydantic): "true", "yes", "on", 1, "1" → 202 và ghi lô. Plan: "`accept_text_transfer` khác `true`" → 4xx. Gợi ý `StrictBool` (cùng chỗ `consent`: `application` chỉ kiểm `is not True` nhưng giá trị đã bị ép trước đó).
- Test: `test_qa_the_acknowledgement_must_be_the_boolean_true` (5 ca).

F-3 — hồi quy pin Vision.
- `tests/test_codex_bridge_benchmark.py:41` `test_offline_manifest_provenance_and_explicit_live_boundary`: `benchmark/vision/codex/manifest.json` ghim sha256 của `apps/control-plane/application/codex_bridge.py`; phase 3 sửa file này (thêm tham số `checklist`, vòng phục vụ) nên hash lệch. Ở HEAD hash khớp (đã kiểm từng nguồn trong `sources`: chỉ file này lệch, 70+ file còn lại khớp). Diff hành vi Vision không đổi (đã đọc diff, +9/-… chỉ thêm dịch vụ thứ hai). Cần cập nhật hash trong `manifest.json` (đường phát hành của benchmark codex) hoặc chọn cách không sửa file được ghim; developer quyết định.

F-4 — cổng graph: xem hgraph ở trên (`hgraph add checklist-upload ...` / `hgraph sync codex-bridge --apply` cho `application/codex_bridge.py`, `codex_bridge_cli.py`, `runs.py`, `claude_process.py`). Theo phase 1 nhận định, lập graph checklist ở phase 11; riêng các file bridge đã thuộc graph `codex-bridge` thì cần sync ngay.

## Quan sát (không chặn)
- OBS-1: từ khoá thay đổi dữ liệu chỉ có dạng có dấu; câu không dấu ("Dang nhap...", "Gui form...") lọt qua hậu kiểm (2 ca xfail). Prompt yêu cầu tác vụ chỉ đọc; không có chặn thứ hai. Cân nhắc thêm dạng bỏ dấu (so sánh sau khi bỏ dấu) vì agent chạy sau duyệt người.
- OBS-2: không có đường phân tích lại sau khi `analyzed` (mọi state trừ `parsed` → 409 `invalid_transition`); đúng máy trạng thái hiện tại nhưng một lô thất bại một phần (`manual`/`analysis_failed`) chỉ sửa được bằng tay. Báo để quyết định phase sau.
- Số đo thật (từ dev r2, GET trên stack khớp): một lô 35 dòng 16,5 s, 5 296/1 829 token, check 7 / agent 8 / manual 20; `skewed=false`.

## Chưa test được
- Sáu mã consent còn lại trên stack thật (`bridge_disabled`, `bridge_tenant_mismatch`, `vision_policy_disabled`, `provider_not_claude_cli`, `dom_transfer_not_accepted`, `bridge_offline`): cần đổi policy/env của stack (cấm). Đã phủ bằng test DB (P3-22).
- `PUT /rows` ở state `resolved/approved/done/running` trên stack: stack chưa có đường tới các state đó (phase 5-6 chưa có). Phủ bằng test DB bằng cách ép state.
- Lô mới qua bridge thật: không chạy thêm (dev r2 đã có một lô đo; số liệu GET khớp).
- `test_a_real_claude_process...` (skip, Linux-only). Toàn repo không chạy lại (theo yêu cầu).
- Stress test: không cần thêm — mỗi event một lô 35 dòng tuần tự, không có vòng lặp trên tập lớn; điểm đồng thời đã được thử bằng F-1.

## Tài liệu / automation
- `D:\...\auto-at-ui\plan\20261129-0856-checklist-upload\qa\phase-03\test-cases.md`, `test-report.md`
- `D:\...\auto-at-ui\tests\test_checklist_phase3_qa.py` (47 ca; 7 đỏ có chủ đích F-1, F-2)

## Vòng r2

Môi trường: PostgreSQL 17-alpine tạm `qa2-p3-pg`. Cổng 55437 bị Windows loại trừ (kết nối không tới được, nên 148 ca skip ở lần chạy đầu và đã bỏ lần đó), nên dùng cổng 55794. Container đã `docker rm -f` (0 container `qa2*`). `CODEX_BRIDGE_ENABLED=false`, `--basetemp` riêng, `-p no:cacheprovider`.

| Kiểm | Kết quả |
|---|---|
| F-1 khoá: `test_qa_the_checklist_lock_returns_the_row_as_locked_not_as_first_loaded`, `test_qa_concurrent_requests_queue_exactly_one_set_of_batches` | PASS |
| F-1 `edit_rows` khi `running` bị đọc cũ (ca mới `test_qa_r2_an_edit_racing_a_run_started_after_the_first_read_conflicts`): chạy bắt đầu giữa lần đọc đầu và khoá | PASS, 409 `checklist_running`, plan_hash và plan không đổi |
| F-2 `test_qa_the_acknowledgement_must_be_the_boolean_true` (`"true"`, `"yes"`, 1, `"1"`, `"on"`) | PASS, 5/5 |
| F-3 `tests/test_codex_bridge_benchmark.py` | PASS (có DB: `7 passed, 3 skipped`); diff manifest chỉ 1 dòng sha256 của `codex_bridge.py` |
| `tests/test_checklist_*.py` + benchmark, có DB | `316 passed, 5 skipped, 2 xfailed` (156,9 s) |
| Sau khi thêm ca r2, `test_checklist_phase3_qa.py` có DB | `47 passed, 2 xfailed` (không tính ca r2; ca r2 `1 passed`) |
| `tests/test_checklist_*.py` không DB | `166 passed, 146 skipped, 2 xfailed` |
| Hồi quy `-k "bridge or generation or outbox or claude or codex"`, có DB | `572 passed, 33 skipped, 2911 deselected` (hết lỗi F-3) |
| `uv run ruff check .` | 11 lỗi, đúng lỗi sẵn có (`accuracy/run.py:292` + 10 ở `dump_xlsx.py`); 0 lỗi ở file phase 3/QA |
| Stack: `POST /checklists/{parsed}/analysis`, body `accept_text_transfer` = `"yes"`, `"true"`, 1, `"1"`, `"on"`, `[true]`, `{"a":1}` | 7/7 → 422 `{"detail":{"code":"transfer_not_acknowledged"}}`; checklist vẫn `parsed`, không gửi lô tới model |
| `hgraph check` | sạch (8 graph); `--changed` chỉ còn `uncovered-changed` (file checklist, graph phase 11, và false positive file tracked chưa commit) |

Ghi chú: ca r2 mới thêm vào `tests/test_checklist_phase3_qa.py`; chưa chạy nó trên code trước sửa (không được đổi code sản phẩm), nhưng nó dùng cùng cơ chế với ca khoá tất định đã đỏ ở r1. Hai xfail không dấu là nợ đã ghi. Trên stack, checklist `parsed` đã có một bản ghi phân tích `failed` (`bridge_model_unavailable`) từ trước, không do QA tạo.
