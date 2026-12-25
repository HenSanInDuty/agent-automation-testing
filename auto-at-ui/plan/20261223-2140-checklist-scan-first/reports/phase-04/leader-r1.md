STATUS: PASS

# Leader r1, phase 4 (quét trang và lưu bản đồ)

CONVENTION: AGENTS.md (docs/code-standards.md là chỉ mục; không có api-conventions.md) - khớp. config.py là nơi duy nhất đọc env (chỉ đổi default 90->150); application không import FastAPI; prompt không đổi trong phase này; hợp đồng TestExecutionRequest/Result không đổi; test đi cùng thay đổi.
GRAPH: `hgraph check` exit 0 ("12 graph, 801 file source, không có vấn đề"). `--changed` bị dương tính giả đã biết (file tracked chưa commit), dev đã khai. File mới (checklist_scan.py, migration, checklist-scan.spec.ts, test_checklist_scan.py, scan-page.spec.ts) đã vào checklist-upload: có. Có khối CONTEXT_CHECK và GRAPH_UPDATE.

## Kiểm theo yêu cầu
- Phạm vi: file trong "File liên quan" đúng. Sửa ngoài danh sách (dev đã khai, đều hợp lý): checklist_map.py bỏ import vòng (VIEWPORTS cục bộ; file này untracked của phase 3, giá trị đúng); test_checklist_analysis_routes.py chỉ đổi 2 literal "page@desktop"->"scan@desktop" (TEST_NAME đổi theo phase); test_checklist_renderer.py + xoá `page-desktop.spec.ts`, thêm `scan-page.spec.ts` (kho spec mẫu); docs 90->150; plan.md quyết định 10. Không thấy file nào khác lạc vào.
- Tiêu chí 6 (1)(2) và nửa page_map của (3): `parse_scan` không đọc error_message/output; `_view_of` chỉ nhận test `passed`, mọi thứ qua `sanitise_scan`; `lý do` là mã cố định (run_missing, not_in_time, run_failed, no_scan, nothing_scanned, map_invalid) (checklist_page.py read_page). Spec chỉ ghi tên khoá (không giá trị), path request thay id bằng :id, href chỉ host+path, mọi lỗi đọc thân bị nuốt (`catch {}` không chép message), không header/cookie/query. Ảnh ghép chỉ qua `tests[].attachments` và kind `scan@<khung>-` có trong danh sách artifact; `run_by_key` lọc `kind LIKE 'scan@%'`. Chính sách artifact: ba cờ tắt, retain 30 (SCAN_ARTIFACT_POLICY).
- Từ cấm bộ kiểm nguồn: loại request so bằng `('f' + 'etch')` (checklist_scan.py:120,144); test `test_the_scan_spec_passes_the_workers_own_source_check` chạy cả `validate_playwright_test_source` và `assertAllowedGeneratedSource` phía worker, kể cả URL chứa process/net/dấu nháy; không skip.
- Ngân sách thời gian: test 26 s, vòng đếm+chụp dừng ở 18 s tính từ đầu test (gồm load/idle/body/snapshot), goto không bắt lỗi, cắt 200 phần tử/40 request/120 ảnh, `truncated`+`dropped`. Đúng spike. Đo Bước 0 (120 ảnh/khung): 485 artifact, 0 promotion_failed, lease dư 37% > 30%, giữ 120 (đã ghi vào quyết định 10 của plan.md). Phần tử không tên chỉ đếm `unnamed`.
- Migration a3c5e7f9b1d2: down_revision c7d9e1f3a5b8 (head duy nhất), ADD COLUMN JSONB NULL không default/index (chỉ catalog), downgrade drop_column; test lên-xuống-lên trên Postgres fixture qua.
- Đổi hành vi "run không passed thì không có dàn ý D20": khớp tiêu chí 6 (run hỏng giữ trace/video, không là nguồn dữ liệu cho Claude) và 9 (quét hỏng/quá giờ -> không bản đồ, vẫn lập kế hoạch, đường cũ; planning không fail vì read_page chỉ trả "missing"). Run passed mà không khung nào quét được vẫn giữ dàn ý (D20 không đổi). Đã nêu rõ trong báo cáo dev và có test `test_a_failed_or_late_run_gives_no_map_and_no_outline_whatever_it_holds`. Chấp nhận. Lưu ý cho phase 05: caller `checklist_analysis_events.py:173` không truyền request_id (mặc định None), phase 05 phải truyền.
- Blast radius: `RunView.artifacts`, `PageRead` thêm trường đều có default; `read_page` thêm tham số có default; caller hiện có không vỡ (test routes 128 passed theo dev).

## Test chạy lại
- `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/leader-p4 -p no:cacheprovider -q tests/test_checklist_scan.py tests/test_checklist_page.py` -> `75 passed` (0 skip).
- `uv run ruff check apps tests` -> All checks passed.
- Không chạy Playwright (QA đang chạy); số liệu 90 passed của dev chấp nhận làm bằng chứng của dev.
- Chưa có: nạp kết quả thật qua execute.ts vào parse_scan (dev khai "chưa", đẩy sang phase 10 bước 5; đúng điều khoản "nếu không thì ghi rõ").

## BLOCKING
Không có.

## OPTIONAL / over-engineering (ponytail)
- apps/control-plane/application/checklist_scan.py:L54: shrink ScanLimits 14 trường; chỉ dùng mặc định, một test dùng max_crops. Có thể là hằng số cấp module; không chặn vì đã dùng chung để sinh const TS.
- apps/control-plane/application/checklist_page.py:L48-53: shrink bí danh ANNOTATION/TEST_NAME/TEST_TIMEOUT_MS/RECORD_CHARS chỉ để test cũ import được; có thể import thẳng từ checklist_scan khi dọn.
- apps/control-plane/application/checklist_scan.py:L466: shrink `stubs=[{"name": ""}]*count` để chuyển số unnamed qua sanitise_scan; hơi vòng, nhưng có trần MAX_UNNAMED; để nguyên.
- apps/control-plane/infrastructure/persistence/checklist_repository.py:L412: yagni nhẹ `set_page_map` chưa có caller (phase 05 gọi); plan yêu cầu rõ, giữ.
Không có delete/stdlib/native/dependency mới -> không FAIL vì ponytail.

CONVENTION_CHANGE: không.
