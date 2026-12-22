STATUS: DONE

# Phase 1 — Tải lên, đọc file, sáu bảng (be-developer, vòng 1)

CONTEXT_CHECK: ok
- conventions: `AGENTS.md` (Code organization rules, Required checks, Boundaries) và `docs/code-standards.md` (mục lục trỏ về AGENTS.md; repo không có `docs/api-conventions.md`). Đã đọc nguyên văn.
- graphs: `hgraph brief rustfs.py` + `hgraph impact models.py` đã chạy. `rustfs.py` và `models.py` thuộc graph `vision-exploration` (đã đọc brief; blast radius của rustfs.py: 10 file phụ thuộc depth 1, 20 depth 2; models.py: 0/0 theo hgraph). Không graph nào phủ "checklist" (graph lập ở phase 11) nên không `hgraph add`.
- blast radius: các file chung tôi chạm đều chỉ THÊM (xem "Chạm vào đâu"); `uv run pytest` các test phụ thuộc (rustfs, persistence_schema, config, authorization, catalog, health, create_run, codex_bridge_migrations): 76 passed, 1 skipped.

Không có CONVENTION_ISSUE, không có ASK_PM.

## Kết quả theo tiêu chí xong

| Tiêu chí | Kết quả |
| --- | --- |
| Acceptance 1 bằng oracle tổng hợp | Đạt: workbook 196 dòng kiểm, 35 dòng nhận nội dung từ ô gộp dọc, 1000 hàng trống cuối (tổng 1197 `<row>`) ra đúng 196 dòng, `row_no` gốc, so với danh sách kỳ vọng do generator tính độc lập (`rows == fixture.expected`) |
| Ca file thật (`CHECKLIST_SAMPLE_XLSX`) | **BỎ QUA** (biến không đặt; tìm `*.xlsx` dưới `D:\Person\CaoHoc` không thấy file checklist). Test `test_real_home_sheet_reads_196_rows_and_35_merged_contents` có sẵn, giả định layout B page, C area, D content, E item, F desktop, G mobile; chưa từng chạy với file thật |
| Migration upgrade + downgrade sạch | Đạt trên PostgreSQL dùng một lần: upgrade c8d0e2f4a6b8 → head, `compare_metadata` không lệch cho sáu bảng, downgrade về c8d0e2f4a6b8 xoá đủ sáu bảng và giữ bảng cũ, upgrade lại được |
| Không dependency mới | Đạt: `git status` không đổi `pyproject.toml`, `uv.lock`; `python-multipart 0.0.32` import được (qua `fastapi[standard]`) |
| Route không mở session DB | Đạt: test đọc source route kiểm không có `create_session_factory`, `sqlalchemy`, `persistence`, `Session(`; session mở ở `api/v1/dependencies/checklists.py` mẫu `dependencies/vision.py` |
| ruff / test xanh | Xem mục "Output thật" |

## Database (Impact inventory, đã thực hiện đúng phase)

- Bảng mới (PostgreSQL `auto_at`, đều có `tenant_id` + index theo `TenantRecord`): `checklist_uploads`, `checklists`, `checklist_rows`, `checklist_analyses`, `checklist_approvals`, `checklist_results`. Cột, FK, unique đúng bảng trong phase file. Sáu model ở cuối `infrastructure/persistence/models.py`.
- Index/unique từng phần: `uq_checklist_uploads_live_sha256` (tenant_id, project_id, sha256) `WHERE state <> 'deleted'`; `uq_checklist_approvals_approved_hash` (checklist_id, plan_hash) `WHERE approved`; `uq_checklists_sheet`, `uq_checklist_rows_no`, `uq_checklist_analyses_batch`, `uq_checklist_results_cell`; index `ix_checklist_uploads_project_created`, `ix_checklist_approvals_checklist_id`, `ix_checklist_results_checklist_id`.
- Migration: `migrations/versions/d1f3a5c7e9b2_add_checklist_tables.py`, `down_revision = "c8d0e2f4a6b8"`. `uv run alembic heads` → `d1f3a5c7e9b2 (head)`, một head.
- **Rollback:** `uv run alembic downgrade c8d0e2f4a6b8` (`downgrade()` drop `checklist_results`, `checklist_approvals`, `checklist_analyses`, `checklist_rows`, `checklists`, `checklist_uploads`). File trong RustFS dưới `tenants/*/checklists/` xoá riêng.
- Backfill: không. Lock/downtime: không (chỉ bảng mới, không ALTER bảng cũ). Consumer khác: không (chỉ code mới).
- Đã chạy migration ở đâu: chỉ trên database dùng một lần do test tạo (`CREATE DATABASE vision_trace_<uuid>` trong container PostgreSQL tôi mở, xoá ngay sau test). Không đụng DB thật hay stack đang chạy (`auto-at-ui-postgres-1` không bị kết nối).
- Lệch nhỏ so với phase: hash dùng `String(64)` (convention của repo, ví dụ `request_hash`) thay vì `char(64)`; `content_type` NOT NULL (mặc định `application/octet-stream`).

## File tạo / sửa

Tạo (12):
- `packages/contracts/src/auto_at/contracts/checklist.py` — `ColumnRole`, `ColumnMap`, `ChecklistRow`, `ChecklistState`, `ResultStatus`, `Viewport`.
- `apps/control-plane/domain/checklist.py` — `RawSheet`, `build_rows` (điền ô gộp, giữ dòng có ô kết quả), bảng chuyển trạng thái đủ cạnh của plan, `plan_hash`, các lỗi `ChecklistRejected/TooLarge/Conflict`.
- `apps/control-plane/application/checklist_xlsx.py` — chỉ phần đọc (docstring ghi lý do đặt ở `application/`).
- `apps/control-plane/application/checklist_upload.py` — use case `ChecklistUploads` (upload, delete_upload, create, list_checklists, get, rows).
- `apps/control-plane/infrastructure/persistence/checklist_repository.py` — `SqlAlchemyChecklistRepository` (uploads, checklists, rows, đếm theo lớp/trạng thái).
- `apps/control-plane/api/v1/dependencies/checklists.py`, `apps/control-plane/api/v1/routes/checklists.py`.
- `migrations/versions/d1f3a5c7e9b2_add_checklist_tables.py`.
- `tests/checklist_workbook.py`, `tests/test_checklist_xlsx.py`, `tests/test_checklist_upload.py`, `tests/test_checklist_routes.py`.

Sửa (4, chỉ THÊM; `git diff --stat`: 206 insertions, 0 deletions):
- `infrastructure/artifacts/rustfs.py` (+61): `checklist_source_key`, `put_/read_/delete_checklist_source`, mẫu `write_replay_frame`; không đụng `put_verified`.
- `infrastructure/persistence/models.py` (+131): sáu model + import `text`.
- `api/v1/router.py` (+2): import và đăng ký `checklists_router`.
- `config.py` (+12): tám khoá `checklist_*` với giá trị plan (5 MiB, 500, 50 MiB, 100, 500, 0.6, 35, 600).

Caller của hàm đổi chữ ký: không có (chỉ thêm). Contract public đụng tới: thêm contract `checklist.py`, thêm 8 config key; `TestExecutionRequest/Result` không đổi.

## API đã hiện thực (cho phase 4 viết client)

| Route | Quyền | Trả |
| --- | --- | --- |
| `POST /api/v1/checklists/uploads` multipart `project_id`, `file` | `SUBMIT_GENERATION` + CSRF | 201 `{upload_id, filename, sheets:[{name, hidden, header_row, header[], row_count}]}` |
| `DELETE /checklists/uploads/{id}` | `SUBMIT_GENERATION` + CSRF | 204 (lặp lại cũng 204, không audit lần 2) |
| `POST /checklists` `{upload_id, sheet_name, column_map, target_url}` | `SUBMIT_GENERATION` + CSRF | 201 checklist; **200** với checklist cũ khi gọi lại cùng (`upload_id`, `sheet_name`) |
| `GET /checklists?project_id=` | `READ` | `{items:[{id, upload_id, sheet_name, target_url, state, created_by, created_at, row_count}], total}` |
| `GET /checklists/{id}` | `READ` | như trên + `column_map, plan_hash, resolved_plan_hash, failure_reason, class_counts, status_counts` |
| `GET /checklists/{id}/rows` | `READ` | `{items:[{id,row_no,page,area,item,content,label,orig_desktop,orig_mobile,plan,plan_source,edited_by,resolve}], total}` |

Lỗi: không quyền hoặc tenant khác → 404; `409 {"detail":{"code":"duplicate_upload","upload_id":...}}`, `{"code":"source_deleted"}`; file/sheet bị từ chối → `422 {"detail":{"reject_reason":...}}`; quá cỡ → `413 {"detail":{"reject_reason":"too_large"}}`; kho file hỏng → 503; body sai schema (thiếu vai trò, trùng cột, vai trò lạ) → 422 mặc định của FastAPI.

`reject_reason` hiện có: `too_large`, `not_zip_or_csv`, `zip_corrupt`, `zip_encrypted`, `zip_duplicate_entry`, `zip_too_many_entries`, `zip_too_large_uncompressed`, `zip_bomb_ratio`, `macro_workbook`, `external_links`, `xml_doctype`, `xml_malformed`, `not_a_workbook`, `csv_not_utf8`, `csv_malformed`, và khi tạo checklist: `sheet_not_found`, `column_out_of_range`, `no_check_rows`, `too_many_rows`, `invalid_target_url`, `target_origin_not_allowed`.

## Quyết định thực hiện (plan chưa chốt; ghi để QA và phase sau đối chiếu)

1. `ColumnMap` địa chỉ cột bằng chỉ số **0-based** vào mảng `header` của preview (không dùng chữ cột). Bắt buộc `header_row` (1-based): các dòng `<= header_row` không bao giờ là dòng kiểm. Vai trò bắt buộc: `item`, `content`, `result_desktop`, `result_mobile`; tuỳ chọn: `page`, `area`, `label`. **Không có vai trò `note`** (bảng `checklist_rows` không có cột ghi chú; extra bị `forbid`). Nếu user muốn cột ghi chú lưu lại thì phải thêm cột — hiện không cần vì ghi chú không được gửi đi đâu.
2. `header_row` của preview = dòng đầu tiên có ô không rỗng; `header` = chuỗi chuẩn hoá cắt 200 ký tự, đệm tới số cột; `row_count` = số dòng không rỗng bên dưới header (chưa lọc theo cột kết quả vì chưa có `column_map`).
3. Điền ô gộp chỉ cho vai trò `page`, `area`, `item`, `content`; chỉ điền dòng được giữ; trong vùng gộp dùng giá trị ô trên-trái (kể cả khi ô con có chữ); chi phí tỉ lệ số dòng được giữ, không tỉ lệ kích thước vùng gộp (test với `B2:B1048576`).
4. Tỉ lệ nén áp **từng entry** (`file_size > max(compress_size,1) × 100`). Sheet tổng hợp có tỉ lệ cao nhất 13,7:1 nên qua; nếu workbook thật có entry lặp cực đều có thể chạm 100 (chưa đo được vì không có file thật).
5. csv: chỉ dấu phẩy; UTF-8 (BOM được bỏ); tên sheet cố định `csv`; `row_no` = số bản ghi. csv dùng `;` hoặc tab sẽ ra một cột và bị `column_out_of_range`.
6. Audit của file bị từ chối: `checklist.upload_rejected:<reason>` (bảng `audit_events` không có cột chi tiết nên lý do nằm trong `action`). Use case `commit` ngay trước khi ném lỗi, vì transaction của route rollback khi có HTTPException. Hệ quả: 413 do `Content-Length` / vượt khi đang nhận body bị cắt ở route nên **không có audit**; 413 do use case (file ≤ cap + 64 KiB nhưng > cap) có audit.
7. `GET /{id}` trả `class_counts` theo `plan->>'row_class'` (dòng chưa có plan = `unclassified`) và `status_counts` theo approval `approved` mới nhất. **Phase 3 phải đặt tên trường là `row_class` trong `RowPlan`** (đúng với plan.md acceptance 2) thì đếm mới khớp.
8. Quyền đọc theo project của checklist (join `checklist_uploads.project_id`); `DELETE` dùng `SUBMIT_GENERATION` (plan ghi "tải lên" cùng nhóm).
9. Đọc multipart có chặn: route đọc body qua `Request` bọc `receive` (dừng khi quá `cap + 64 KiB`, 413) thay vì để Starlette ghi cả body ra đĩa; có thêm kiểm `Content-Length` sớm. Test cả ba đường (use case, `Content-Length`, chunked không `Content-Length`).

## Output thật

`git status --short pyproject.toml uv.lock` → rỗng (không đổi).

Test của phase, DB dùng một lần **tới được** (xem "Môi trường test" bên dưới):
```
tests/test_checklist_xlsx.py tests/test_checklist_upload.py tests/test_checklist_routes.py
SKIPPED [1] tests\test_checklist_xlsx.py:430: CHECKLIST_SAMPLE_XLSX is not set
104 passed, 1 skipped, 5 warnings in 44.12s
```
(chia: xlsx 47 passed + 1 skipped; upload 39 passed; routes 18 passed.)

Cùng lệnh nhưng **không** có plugin trỏ cổng (cổng fixture mặc định 55437 không tới được trên máy này):
```
55 passed, 50 skipped, 1 warning in 103.52s (0:01:43)
```
50 test DB-backed tự bỏ qua; một lượt xanh "0 skip" chỉ có khi cổng 55437 tới được.

Test phụ thuộc đã có (config, persistence_schema, agent_boundaries, rustfs x3, dashboard_route_contracts, authorization, catalog_routes, codex_bridge_migrations, health, create_run):
```
76 passed, 1 skipped, 5 warnings in 16.10s
```
Toàn bộ `uv run pytest` **chưa chạy** (hơn 40 phút trên máy này theo ghi chú trước; phạm vi phase này là `tests/test_checklist_*.py` + các test phụ thuộc ở trên). `pnpm`/dashboard không đụng.

`uv run ruff check .` (toàn repo):
```
Found 11 errors.
     1 benchmark\vision\accuracy\run.py              (sẵn có, đúng lỗi đã liệt kê ở acceptance 11: :292 E501)
    10 plan\20261129-0856-checklist-upload\reports\survey\input\dump_xlsx.py  (file khảo sát chưa commit, không phải của phase này; nên thêm vào .gitignore hoặc chuyển ra ngoài repo, như qa.md mục 12)
     0 file của phase 1
```
`uv run basedpyright --level error` trên các file mới: 0 lỗi ở `apps/`, `packages/`; 8 lỗi ở `tests/` đều là `No parameter named "_env_file"` (cùng mẫu `Settings(_env_file=None)` đã có ở `tests/test_agent_task_draft_routes.py:119`). `rustfs.py:118` có một lỗi kiểu sẵn có, không thuộc đoạn tôi thêm.

`uv run alembic heads` → `d1f3a5c7e9b2 (head)`.

## Môi trường test (cần nói rõ)

- Cổng 55437 của fixture DB nằm trong dải loại trừ của Windows (`netsh int ipv4 show excludedportrange` → 55434-55533), nên host không kết nối được. Tôi mở một container tạm `postgres:17-alpine` publish `127.0.0.1:55760` và dùng plugin pytest **ngoài repo** (`.../scratchpad/dbplugin.py`) chỉ đổi `vision_trace_fixtures.TEST_DATABASE_URL` sang cổng đó. Không sửa file nào trong repo cho việc này. Container đã `docker rm -f`; `docker ps -a | grep checklist-p1` → 0.
- Lệnh có plugin: `PYTHONPATH=<scratchpad> CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_checklist_*.py --basetemp=.pytest-artifacts/tmp-s1 -p no:cacheprovider -p dbplugin`.

## hgraph

```
hgraph which: rustfs.py, models.py, config.py → vision-exploration (+codex-bridge, vision-agent-loop cho config.py)
              router.py, checklist_upload.py, domain/checklist.py → chưa thuộc graph nào
hgraph check          → "✔ Không có vấn đề."  (exit 0; 8 graph, 577 file; không drift sau khi tôi thêm vào rustfs/models/config)
hgraph check --changed → exit 1, chỉ có [uncovered-changed]: 13 file mới/đổi chưa thuộc graph
```
`--changed` exit 1 vì hai lý do đã biết: (a) file mới chưa thuộc graph nào (đúng plan: graph `checklist-upload` lập ở phase 11; không nhồi vào graph sẵn có); (b) false positive với file đã track chưa commit (`auto-at-ui/...config.py`, `rustfs.py`, `models.py`, `router.py`, `benchmark/vision/accuracy/run.py` bị báo "uncovered" dù `hgraph which` nói `rustfs.py/models.py/config.py` thuộc graph). Không có `drift` hay `stale-file`.

GRAPH_UPDATE
- graph đã cập nhật: không cần ở phase này — không đổi import/kiến trúc của file trong graph hiện có; file mới chưa có graph phủ.
- file mới đã đưa vào graph: không (chờ phase 11). Gợi ý: lập graph `checklist-upload` phủ `contracts/checklist.py`, `domain/checklist.py`, `application/checklist_xlsx.py`, `application/checklist_upload.py`, `infrastructure/persistence/checklist_repository.py`, `api/v1/routes/checklists.py`, `api/v1/dependencies/checklists.py`, migration và bốn file test; thêm `rustfs.py`/`models.py` vào danh sách "chạm vào đây thì kiểm tra thêm".
- hgraph check --changed: exit 1 (chỉ `uncovered-changed`, xem trên); `hgraph check`: exit 0.

## Sự cố trong lúc làm (phải nêu)

Ở một lệnh kiểm kiểu, tôi lỡ gắn thêm `git stash -q` vào cuối dòng lệnh. Nó cất toàn bộ thay đổi đã track (gồm cả thay đổi chưa commit sẵn có của user ở `benchmark/vision/accuracy/run.py`). Tôi phát hiện ngay ở thông báo "file changed on disk" và chạy `git stash pop` trong lượt kế tiếp: stash đã `Dropped`, `git stash list` rỗng, `git diff --stat` trước và sau giống hệt (5 file, 222 insertions, kể cả `run.py` +16). `benchmark/vision/visual-buttons/offline-result.json` lúc đầu hiện ` M` nhưng `git diff --stat` trước sự cố đã không liệt kê nó (chỉ lệch dòng cuối/stat), và sau pop `git status` không còn liệt kê nó; nội dung không đổi so với trước. Nếu user muốn chắc, so lại hash file này với bản sao lưu của mình. Không có commit nào được tạo.

## Phát hiện ngoài phạm vi (không sửa vì ngoài file phase)

- `apps/control-plane/main.py` CORS `allow_methods` chỉ có `GET, POST, PUT, OPTIONS`: `DELETE /checklists/uploads/{id}` gọi chéo origin từ trình duyệt sẽ bị chặn preflight. Nếu dashboard đi qua proxy Next cùng origin (như plan phase 4 giả định) thì không ảnh hưởng; nếu gọi thẳng :7000 thì phase 4 phải xin thêm `DELETE`.
- Chưa có docs `docs/api-examples.md` cho nhóm route mới (không nằm trong "File liên quan" của phase 1); phase 11 (tài liệu) nên bổ sung.
- `application/checklist_upload.py` khai báo `ChecklistUploads` với kiểu repository qua `TYPE_CHECKING` (không import hạ tầng lúc chạy), kho file qua `Protocol` `SourceStorage`; các use case cũ của repo import thẳng hạ tầng, tôi không bắt chước.

## Rủi ro còn lại

- Ca file thật chưa chạy (xem trên): quy tắc "dòng kiểm", vai trò cột và ngưỡng tỉ lệ nén 100 chưa được kiểm trên workbook thật 13 sheet / 47 entry; kiểm lần đầu khi có `CHECKLIST_SAMPLE_XLSX`.
- `python-multipart` chỉ có qua `fastapi[standard]` (không khai trong `pyproject.toml`) — đúng như phase mô tả; đã import được, không thêm dependency.
- Nếu DB lỗi sau khi object đã lên RustFS, use case xoá object (best effort); nếu cả xoá cũng lỗi thì còn một object mồ côi dưới `tenants/*/checklists/<uuid>/` (key chứa uuid mới nên không đụng ai; dọn bằng tay hoặc job sau).
