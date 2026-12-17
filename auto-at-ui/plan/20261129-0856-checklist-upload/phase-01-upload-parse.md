---
phase: 1
title: "Tải lên, đọc file, sáu bảng"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: []
---
## Mục tiêu
Nhận file xlsx/csv qua API, kiểm an toàn, lưu file gốc, đọc sheet thành dòng kiểm có vai trò cột, lưu DB. Không gọi model.
Phủ acceptance 1.

## Database Impact
Sáu bảng mới (PostgreSQL `auto_at`, đều có `tenant_id` theo `TenantRecord`), tạo cả sáu ở phase này để các phase sau
không cần migration:

| Bảng | Cột |
| --- | --- |
| `checklist_uploads` | id uuid PK; project_id FK `projects.id`; filename varchar(255); content_type varchar(100); size int; sha256 char(64); storage_key text; state varchar(32) (`stored`/`parsed`/`deleted`); created_by varchar(200); created_at timestamptz. Index (tenant_id, project_id, created_at); **unique từng phần** (tenant_id, project_id, sha256) `WHERE state <> 'deleted'` |
| `checklists` | id; upload_id FK; sheet_name varchar(200); column_map JSONB; target_url text; state varchar(32) (`parsed`/`analyzing`/`analyzed`/`resolved`/`approved`/`running`/`done`); plan_hash char(64) null; resolved_plan_hash char(64) null; failure_reason text null; created_by; created_at. Unique (upload_id, sheet_name) |
| `checklist_rows` | id; checklist_id FK; row_no int; page, area, item, content, label text; orig_desktop, orig_mobile text; plan JSONB null; plan_source varchar(16) null (`model`/`human`); edited_by varchar(200) null; resolve JSONB null. Unique (checklist_id, row_no) |
| `checklist_analyses` | id; checklist_id FK; batch_no int; provider; model; prompt_version; input_hash char(64); output JSONB null; state varchar(32); failure_reason text null; created_by; created_at. Unique (checklist_id, input_hash, batch_no) |
| `checklist_approvals` | id; checklist_id FK; plan_hash char(64); approved bool; decided_by varchar(200); reason text null; created_at. **Unique từng phần** (checklist_id, plan_hash) `WHERE approved` |
| `checklist_results` | id; checklist_id FK; approval_id FK; row_id FK; viewport varchar(8); status varchar(16); run_id FK `test_runs.id` null; test_name varchar(100) null; session_id FK `visual_exploration_sessions.id` null; detail JSONB; updated_at. Unique (approval_id, row_id, viewport) |

- File bị từ chối không tạo hàng nào (lý do chỉ ở response 422 và audit).
- Migration: `migrations/versions/<rev>_add_checklist_tables.py`, `down_revision = "c8d0e2f4a6b8"` (kiểm lại bằng
  `uv run alembic heads` trước khi viết).
- Rollback: `uv run alembic downgrade c8d0e2f4a6b8`; `downgrade()` drop theo thứ tự `checklist_results`,
  `checklist_approvals`, `checklist_analyses`, `checklist_rows`, `checklists`, `checklist_uploads`. File trong RustFS
  dưới `tenants/*/checklists/` xoá riêng.
- Backfill: không. Lock: không (bảng mới). Không service nào khác đọc.

## File liên quan
Tạo:
- `packages/contracts/src/auto_at/contracts/checklist.py` — `ColumnRole`, `ColumnMap`, `ChecklistRow`, `ChecklistState`,
  `ResultStatus` (`pass`/`fail`/`error`/`na`/`manual`/`not_run`/`agent_advisory`), `Viewport`.
- `apps/control-plane/domain/checklist.py` — điền ô gộp, bỏ hàng trống, chuẩn hoá dòng, bảng chuyển trạng thái (đủ các
  cạnh ở mục "Máy trạng thái" của `plan.md`), hàm `plan_hash(plans, target_url, column_map)`.
- `apps/control-plane/application/checklist_xlsx.py` — chỉ phần đọc: kiểm zip, liệt kê sheet, đọc sheet, đọc csv. Đặt ở
  `application/` vì là hàm thuần bytes → dòng bằng stdlib, không gọi dịch vụ ngoài (ghi lý do này ở docstring).
- `apps/control-plane/application/checklist_upload.py` — use case: tải lên + xem trước sheet, tạo checklist, liệt kê, chi tiết, dòng, xoá file.
- `apps/control-plane/infrastructure/persistence/checklist_repository.py` — phương thức cho uploads, checklists, rows.
- `apps/control-plane/api/v1/dependencies/checklists.py` — provider dựng use case cho route (mẫu
  `api/v1/dependencies/vision.py:52-63`).
- `apps/control-plane/api/v1/routes/checklists.py`
- `migrations/versions/<rev>_add_checklist_tables.py`
- `tests/checklist_workbook.py` — hàm dựng workbook xlsx bằng stdlib, dùng chung cho phase 1, 3, 7 (tham số: số dòng,
  vùng gộp, shared string, inline, công thức, ô tự đóng, ô thiếu).
- `tests/test_checklist_xlsx.py`, `tests/test_checklist_upload.py`, `tests/test_checklist_routes.py`

Sửa:
- `apps/control-plane/infrastructure/artifacts/rustfs.py` — `put_checklist_source` / `read_checklist_source` /
  `delete_checklist_source`, key `tenants/{tenant}/checklists/{upload_id}/source.bin`, theo mẫu `write_replay_frame` (`:84`).
- `apps/control-plane/infrastructure/persistence/models.py` — sáu model.
- `apps/control-plane/api/v1/router.py` — một dòng đăng ký.
- `apps/control-plane/config.py` — `checklist_upload_max_bytes` (5 MB), `checklist_zip_max_entries` (500),
  `checklist_zip_max_uncompressed_bytes` (50 MB), `checklist_zip_max_ratio` (100), `checklist_max_rows` (500),
  `checklist_min_confidence` (0.6), `checklist_analysis_batch_rows` (35), `checklist_run_deadline_seconds` (600).

## Luồng dữ liệu của phase này
`POST /checklists/uploads` (multipart) → đọc theo khối, dừng khi vượt hạn (413) → kiểm chữ ký `PK\x03\x04` hoặc csv →
`infolist()` trước khi giải nén (số entry, tổng kích thước, tỉ lệ nén, `xl/vbaProject.bin`, `xl/externalLinks/`,
content type macro) → từ chối XML có `<!DOCTYPE` / `<!ENTITY` (kiểm cả khi entry mã hoá UTF-16) → lưu RustFS kèm
sha256 → ghi `checklist_uploads` + audit `checklist.uploaded` (một transaction) → trả danh sách sheet kèm dòng tiêu đề.
File bị từ chối: 422 kèm `reject_reason`, audit `checklist.upload_rejected`, không lưu.
`POST /checklists` → kiểm origin của `target_url` bằng `ProjectExecutionPolicy.allows` → kiểm `column_map` (cột trong
phạm vi sheet, vai trò bắt buộc đủ) → đọc sheet đã chọn, điền ô gộp theo `<mergeCells>` cho các cột trang / khu vực /
item / nội dung → giữ dòng có cột kết quả desktop hoặc mobile không rỗng → quá `checklist_max_rows` thì từ chối → ghi
`checklists` + `checklist_rows` + audit `checklist.parsed`. Gọi lại cùng (`upload_id`, `sheet_name`) trả checklist đã có.
`DELETE /uploads/{id}` → xoá object RustFS, state `deleted`, audit `checklist.upload_deleted`.

## Convention áp dụng
`AGENTS.md` mục "Code organization rules": route chỉ kiểm input, gọi use case lấy qua `Depends`, trả response (không mở
session DB trong route như `routes/generation.py:330`); `domain/` thuần; `config.py` là nơi duy nhất đọc env; contract
chung ở `packages/contracts/`. Mục "Required checks" 3: chỉ `uv`.

## Graph liên quan
Đọc trước: `hgraph brief apps/control-plane/infrastructure/artifacts/rustfs.py`,
`hgraph impact apps/control-plane/infrastructure/persistence/models.py`. Chưa có graph phủ; graph mới lập ở phase 11.
Sau phase: `hgraph check --changed`.

## Các bước thực hiện
1. Parser trước (không phụ thuộc DB): contract `checklist.py`, `domain/checklist.py`, phần đọc của `checklist_xlsx.py`,
   `tests/checklist_workbook.py`. Đọc sharedStrings (nối mọi `<t>`), `inlineStr`, `t="str"` (lấy giá trị đã lưu, không
   bao giờ tính công thức), tên sheet → đường dẫn qua `workbook.xml.rels`, cờ sheet ẩn, cắt ở hàng cuối có dữ liệu.
   Tham khảo `reports/survey/input/dump_xlsx.py`. Mọi entry đọc bằng `z.open().read(limit + 1)`.
2. `uv run alembic heads`; model, repository, migration; chạy upgrade rồi downgrade trên DB cục bộ.
3. Method RustFS, use case, provider, route, cấu hình.
4. Test; `uv run ruff check .`; `uv run pytest tests/test_checklist_*.py --basetemp=.pytest-artifacts/tmp-s1`.

## Unit test phải viết
- **Oracle chính:** workbook tổng hợp 196 dòng kiểm, 35 dòng nhận nội dung từ ô gộp dọc, 1000 hàng trống ở cuối → đúng
  196 dòng, `row_no` gốc, 35 dòng có nội dung đúng, dòng trống ngoài vùng gộp không bị điền.
- Đọc: shared string, rich text, `inlineStr`, ô có công thức (lấy giá trị đã lưu, không tính), sheet ẩn có cờ.
- Từ chối, mỗi ca một `reject_reason` và 0 hàng DB: `.xlsm`, `vbaProject.bin`, `externalLinks`, zip bomb (tỉ lệ > 100),
  trên 500 entry, `DOCTYPE` UTF-8, `DOCTYPE` UTF-16, vượt 5 MB (413), không phải zip, xlsx và csv vượt `checklist_max_rows`.
- `column_map`: thiếu vai trò bắt buộc, trùng cột, cột ngoài phạm vi.
- csv: BOM, UTF-8 tiếng Việt, dấu phẩy trong ô.
- Route: thiếu quyền → 404; project của tenant khác → 404; tải lại cùng sha256 → 409; xoá rồi tải lại cùng sha256 →
  thành công; URL ngoài allowlist bị từ chối; CSRF bắt buộc; `POST /checklists` gọi hai lần trả cùng một checklist.
- Test dùng hai tài khoản khác nhau trong fixture (phase 6 cần ca "khác người").
- Ca phụ: khi `CHECKLIST_SAMPLE_XLSX` trỏ tới file thật ngoài repo, sheet `Home` ra 196 dòng và 35 dòng nhận nội dung
  từ ô gộp; bỏ qua khi biến không có. Báo cáo phase phải ghi ca này "chạy" hay "bỏ qua".

## Tiêu chí xong (checklist)
- [ ] Acceptance 1 đạt bằng oracle tổng hợp; ca file thật có kết quả hoặc ghi rõ bị bỏ qua.
- [ ] Migration upgrade và downgrade sạch.
- [ ] Không dependency mới trong `pyproject.toml` / `uv.lock`.
- [ ] Route không mở session DB trực tiếp.
- [ ] `ruff` không thêm lỗi mới; test của phase xanh.

## Rủi ro & tín hiệu nhận biết hỏng
- Đếm ra khác 196 dòng trên file thật: quy tắc "dòng kiểm" sai (kiểm lại điều kiện cột kết quả).
- Kéo xuống mù thay vì theo `mergeCells`: dòng trống thật bị điền nội dung của dòng trên.
- `python-multipart` chỉ có qua `fastapi[standard]`; nếu import lỗi thì dừng, báo, không tự thêm dependency.
- Phase lớn: nếu quá trần thời gian của agent thì dừng sau bước 1 (parser có test) và báo, không làm dở DB.
