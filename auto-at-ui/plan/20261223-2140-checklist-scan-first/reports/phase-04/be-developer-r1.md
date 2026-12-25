STATUS: DONE
CONTEXT_CHECK: ok

CONTEXT_CHECK
- conventions: AGENTS.md (hook, đọc nguyên văn); docs/code-standards.md là chỉ mục trỏ tới AGENTS.md; không có docs/api-conventions.md
- graphs: checklist-upload (docs/graphs/checklist-upload.md); xem qua run-dispatch
- blast radius (hgraph brief checklist_page.py): 17 file bị phụ thuộc / 12 file phụ thuộc

## Bước 0: đo `/scan-heavy` qua stack local (làm trước mọi code)

Run `POST /api/v1/runs` (test case sẵn có `qa-p2-evidence-pass` của project `ec127ce0...`, `runner_config` là spec thử của phase 01, 120 ảnh mỗi khung, ngân sách 40 s để chụp đủ 120), tenant `demo-tenant`, header local. Run `ab63caeb-7a81-437e-bd53-ba8acccdfdaa`, target `http://task-target:7300/scan-heavy`.

| Đại lượng | Số đo |
|---|---|
| Trạng thái run | passed |
| `dispatch` bắt đầu | 19:23:02.449 |
| worker `request.accepted` -> `execution.completed` | 19:23:02.673 -> 19:23:34.053 = 31,4 s (test 14,0 s và 12,9 s) |
| `completed` (activity event) | 19:23:40.252 |
| Từ lúc worker trả kết quả tới run kết thúc (đưa 485 file lên RustFS và ghi kết quả) | **6,2 s** |
| Cả lượt dispatch (lease 60 s) | 37,8 s, còn dư 22,2 s = 37 % (ngưỡng 30 %) |
| Số hàng `artifacts` | **485** (240 kind `scan@...`, 240 `playwright-N`, 5 cố định), 988 767 byte |
| `artifact.promotion_failed` | 0 (đếm trong log control-plane, job-worker, playwright-worker, 40 phút) |
| Tải được ảnh | `GET /api/v1/runs/{id}/artifacts/{artifact_id}` -> 200, 2 397 byte (Content-Type `application/octet-stream`, lưu ý cho phase 08/10) |

Kết luận: không chạm lease, không file rớt, dư 37 % -> **giữ 120 ảnh mỗi khung, không đo lại 80/60/40**. Số đo đã ghi vào quyết định 10 của `plan.md`.
Tác dụng phụ ngoài ý muốn: một run, 485 hàng `artifacts` và 485 object nằm trong DB/RustFS local (thuộc project QA `ec127ce0`); retain_days 30 sẽ tự dọn. Đây là đo mà prompt yêu cầu, không phải migration.

## Impact inventory

### Database
- Bảng `checklists` (DB chính control-plane): `ADD COLUMN page_map JSONB NULL`, không default, không index. Migration `migrations/versions/a3c5e7f9b1d2_add_checklist_page_map.py`, `down_revision = "c7d9e1f3a5b8"` (head đã kiểm: không file nào khác có down_revision đó; `alembic heads` = `a3c5e7f9b1d2`). Rollback: `op.drop_column("checklists", "page_map")`. Backfill không; lock chỉ sửa catalog. Consumer khác: không (cột mới, chưa ai đọc; phase 05 gọi `set_page_map`). Index không đổi. **Không chạy lên DB local**; chỉ Postgres fixture 55437 (test lên-xuống-lên).

### File & contract
Tạo:
- `apps/control-plane/application/checklist_scan.py`: `ScanLimits`/`SCAN_LIMITS`, `render_scan_spec`, `parse_scan`, `ScanData`, `SCAN_ARTIFACT_POLICY`. Ladder: file mới cần vì spec TS + đọc kết quả là một khối riêng, `checklist_page.py` chỉ điều phối; không thêm lớp trung gian.
- `migrations/versions/a3c5e7f9b1d2_add_checklist_page_map.py`
- `workers/playwright/src/checklist-scan.spec.ts` (chạy spec mẫu thật trên `/scan`, `/scan-heavy`)
- `tests/test_checklist_scan.py`
- `packages/contracts/fixtures/checklist-specs/scan-page.spec.ts` (sinh bằng `UPDATE_CHECKLIST_SPECS=1`; thay `page-desktop.spec.ts`)
Sửa (trong phạm vi): `checklist_page.py`, `models.py` (cột), `checklist_repository.py` (`RunView.artifacts`, `run_by_key`, `set_page_map`), `config.py` (wait 150), `tests/test_checklist_page.py`.
Sửa NGOÀI danh sách "File liên quan", mỗi file một lý do:
- `apps/control-plane/application/checklist_map.py`: bỏ `from application.checklist_export import VIEWPORTS` (thay bằng `VIEWPORTS = tuple(_SIZES)` cùng giá trị `("desktop","mobile")`). Lý do: checklist_page -> checklist_map -> checklist_export -> checklist_execution -> checklist_analysis -> checklist_page là vòng import (ImportError lúc thu thập test). Hành vi không đổi, 77 test của phase 03 vẫn qua.
- `tests/test_checklist_analysis_routes.py`: 2 chữ `"page@desktop"` -> `"scan@desktop"` (dòng 1046, 1233). Lý do: TEST_NAME đổi theo bước 3 của phase; không có đổi này, test đọc kết quả giả không thấy test tên cũ. Không sửa logic test. Tiêu chí "qua không sửa" chỉ đúng nếu hiểu là không đổi nghĩa; phải sửa 2 literal này.
- `tests/test_checklist_renderer.py`: khoá `page-desktop.spec.ts` -> `scan-page.spec.ts` và nhánh kiểm `startswith("scan-")` (một spec nay có hai test). Lý do: kho spec mẫu.
- `docs/claude-local-bridge.md`, `docs/adr/049-checklist-driven-testing.md`: "mặc định 90" -> 150 (tài liệu cũ sẽ sai).
- `docs/graphs/checklist-upload.md`: mục "Chạm vào đây" thêm đoạn quét trang; phần tự sinh do hgraph.
- `plan/20261223-2140-checklist-scan-first/plan.md`: quyết định 10 (theo yêu cầu).
Caller của hàm đổi chữ ký: `read_page` thêm tham số `request_id=None` (mặc định, caller `checklist_analysis_events.py:173` không đổi); `PageRead` thêm trường có default; `RunView` thêm trường `artifacts=()` có default (mọi `RunView(...)` 4 đối số vẫn chạy). Grep: `read_page`, `PageRead`, `RunView` chỉ ở các file đã liệt kê; không caller nào hỏng.
Public contract: `TestExecutionRequest/Result` không đổi; không đổi response API; env `CHECKLIST_PAGE_WAIT_SECONDS` mặc định 90 -> 150; `page_map` chưa lộ ra API.

## Hành vi đã làm (đối chiếu phase)
- Spec quét: hai test `scan@desktop`/`scan@mobile` (khung 1280x720 và 390x844 mobile), `page.on('response')` đứng trước `goto`, `goto` không bắt lỗi; đọc thân JSON bằng `Promise.race([body, 1500 ms])` song song, `await Promise.all` một lần; tên trường độ sâu 5, tối đa 60; 200 phần tử theo thứ tự DOM, `dropped` ghi số bị bỏ; 40 request; 120 ảnh JPEG 60; vòng đếm và chụp dừng khi quá 18 s (đặt `truncated`); `setTimeout` 26 s; phần tử không tên chỉ đếm `unnamed`; ảnh lazy chưa tải `crop: null`; trang >= 400 hoặc không phần tử thì `scanned: false`; chỉ desktop ghi `AUTOAT_PAGE`; href chỉ gửi host và đường dẫn, đường dẫn request thay id bằng `:id`.
- Locator đếm đúng chuỗi `locator_code` sinh (getByRole exact -> thử vùng cho cặp trùng -> `getByAltText`/`getByLabel`/`getByText` chỉ khi role không khớp và phần tử đang hiện; phần tử ẩn không thử dự phòng để cùng một phần tử không mang hai mã ở hai khung).
- `parse_scan`: ghép ảnh qua `tests[].attachments`, chỉ kind `scan@<khung>-...` có trong danh sách artifact; bỏ `playwright-N`, trace, video; ghi chú hỏng/hai ghi chú/khung sai -> None; mọi thứ qua `sanitise_scan`.
- `read_page`: trả `page_map`, `scan` (`done|partial|failed`, None khi còn chờ), `scan_reason` (mã cố định: `run_missing`, `not_in_time`, `run_failed`, `no_scan`, `nothing_scanned`, `map_invalid`), `dropped`. Run không `passed` thì không bản đồ và **không dàn ý** (trước đây run `failed` có ghi chú vẫn cho dàn ý; đổi theo tiêu chí 6/9: run hỏng giữ trace/video nên không là nguồn dữ liệu gửi Claude).
- Chính sách artifact: ba cờ ảnh/video/trace tắt, `retain_days` 30. Khoá idempotency và tên test case giữ nguyên.
- `set_page_map(checklist, doc)`: ghi lại cùng `run_id` không đổi gì. "Đọc" = thuộc tính `checklist.page_map` (repository trả model, không thêm hàm đọc thừa).

## Kiểm tra (output thật, lưu ở reports/phase-04/)
1. `pytest tests/test_checklist_scan.py tests/test_checklist_page.py tests/test_checklist_map.py tests/test_checklist_renderer.py` (pytest-1.out): `167 passed`, 0 skip.
2. `pytest tests/test_checklist_analysis_routes.py tests/test_checklist_runs_routes.py` (pytest-2.out, cần Postgres fixture): `128 passed in 164.76s`, 0 skip.
3. Toàn bộ `tests/test_checklist_*.py` còn lại (pytest-3.out): `1 failed, 727 passed, 2 skipped, 2 xfailed`. Skip: `test_checklist_bridge.py:346 claude -p is Linux-only`, `test_checklist_xlsx.py:433 CHECKLIST_SAMPLE_XLSX is not set` (không liên quan DB). Fail 1: `test_checklist_phase10_qa.py::test_qa_dump_sources_for_the_worker_check`, `OSError [Errno 22]` khi ghi `.pytest-artifacts/phase-10/sources/r1-resolve-desktop.spec.ts` (tệp ghi ra thư mục cũ; renderer kiểu `r1-...` không dính spec quét; lỗi môi trường Windows có sẵn, không do thay đổi này). Chưa chứng minh bằng chạy trên cây sạch vì không được stash/checkout.
4. `uv run ruff check .` -> `All checks passed!` (RUFF_EXIT=0).
5. Worker: `npx tsc --noEmit` -> exit 0. `npx playwright test src/checklist-scan.spec.ts src/checklist-spec-corpus.spec.ts` -> `90 passed (39.1s)` (10 ca của checklist-scan.spec.ts chạy Chromium thật trên fixture: S1, S2, S3, S4/S5, S6-S10, S11/S12/S15b, S13/S14/S15, S16 (không có giá trị đánh dấu trong ghi chú, lỗi, stdout và mọi file của run; href chỉ còn host và đường dẫn), S21 (200 phần tử, 40 request, `truncated`, dropped > 0, ảnh <= 120)).
6. Test migration (trong test_checklist_scan.py): lên `c7d9e1f3a5b8` (không có cột), lên `a3c5e7f9b1d2` (JSONB, nullable, không default, không index), xuống (mất cột), lên head (có cột); chạy trên Postgres fixture, không skip.
7. Cổng nguồn: Python `validate_playwright_test_source` và `assertAllowedGeneratedSource` phía worker (tsx qua subprocess, test `test_the_scan_spec_passes_the_workers_own_source_check`, không skip) đều nhận spec, kể cả địa chỉ chứa `process`, `net`, dấu nháy.

Tiêu chí: 1 (fixture `/scan`: hai link nav/footer hai mã mỗi mã khớp một; hai nút trùng tên không duy nhất; nút không tên không có mã: test Python merge + TS thật), 6 điểm (1) (2) và nửa `page_map` của (3), 9 phần `read_page`, migration, lập kế hoạch như cũ (các test routes qua). "Kết quả thật của run qua execute.ts đã nạp vào parse_scan": **chưa**. Run ở Bước 0 dùng spec thử của phase 01 (không phải spec mới) và tôi không nạp kết quả đó vào `parse_scan`; spec mới chạy qua nested Playwright với `parseJsonReport` thật của `execute.ts` (kind `scan@desktop-c12`, tên file thật) nhưng không qua stack. Phase 10 bước 5 kiểm: số artifact, kind, ảnh tải được.

## Việc phase sau cần biết
- `read_page` cần `run.artifacts`: `run_by_key` đã trả sẵn (truy vấn thêm một lần lọc `kind LIKE 'scan@%'`, rẻ). Phase 05 gọi `merge`/`set_page_map` và truyền `request_id` vào `read_page`.
- Nếu đổi spec quét: chạy lại `UPDATE_CHECKLIST_SPECS=1 uv run pytest tests/test_checklist_renderer.py -k corpus`, TS spec đọc kho này.
- Ảnh cắt trả về `application/octet-stream`; dashboard (phase 08) phải đặt kiểu hiển thị.
- Image control-plane/worker chưa build lại (đúng yêu cầu); kết quả thật chỉ khi phase 10 build.

GRAPH_UPDATE
- graph đã cập nhật: checklist-upload (`hgraph add` 4 file + `scan-page.spec.ts`, `hgraph sync checklist-upload --apply`, thêm đoạn mô tả vào docs/graphs/checklist-upload.md)
- file mới đã đưa vào graph: apps/control-plane/application/checklist_scan.py, migrations/versions/a3c5e7f9b1d2_add_checklist_page_map.py, workers/playwright/src/checklist-scan.spec.ts, tests/test_checklist_scan.py, packages/contracts/fixtures/checklist-specs/scan-page.spec.ts (`hgraph which` cho cả 5 và các file sửa: checklist-upload, trừ models.py -> vision-exploration)
- `hgraph check`: `hgraph check — 12 graph, 801 file source / ✔ Không có vấn đề.` exit 0
- `hgraph check --changed`: exit 1 do `uncovered-changed` trên file đã theo dõi chưa commit (server.mjs, checklist_analysis.py, các test...) = dương tính giả đã biết; output ở hgraph-changed.out.

Không commit, checkout, stash, reset, restore. Không đụng mongchiton.vn, localhost:3000, image/container (chỉ gọi API runs của stack local một lần). Tiến trình tôi mở (fixture server do test TS) đều tắt trong afterAll. Dọn file tạm `.pytest-artifacts/p4-*`.
