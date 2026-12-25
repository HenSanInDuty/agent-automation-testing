STATUS: PASS

VERDICT: PASS (vòng 1, không có BLOCKING)
CONVENTION: auto-at-ui/AGENTS.md — khớp. analyzer.py không import application/infrastructure (grep rỗng + test AST); route checklists.py gọi `ChecklistAnalyses.page_map`, không đọc ORM; không có prompt mới trong code ngoài agents/prompts/; test đi cùng. Không có docs/api-conventions.md. Không dependency mới.
GRAPH: `hgraph check` — 12 graph, 816 file source, "Không có vấn đề", exit 0. Không có file sản phẩm mới trong phase 5. (`--changed` không chạy lại vì dương tính giả đã biết với file tracked chưa commit.)

BLOCKING: không có.

Đối chiếu điểm cần soi
- analyzer.py không import application/: đúng (analyzer.py:9-30 chỉ import contracts/domain/agents). `transform` là Callable tiêm từ checklist_analysis_events.py (lambda expand).
- Giao dịch: resolve_from_map gọi trong `_complete_if_last` cùng giao dịch (events.py cuối diff) và trong `edit_rows`; không tạo run (test đếm TestRunModel==1, resolve cases==0).
- set_page_map idempotent: checklist_repository.py:412-422 trả sớm khi cùng `run_id`; có test hai lô cùng scan.
- expand phía server trước plan_problem: checklist_analysis.py edit_rows (expand -> plan_problem -> harden); analyzer gọi transform ngay trước harden. Mã lạ/không có bản đồ -> target rỗng -> PlanRejected, có test, không tạo run.
- plan_hash / TestExecutionRequest không đổi: domain/checklist.py không bị sửa; test hash ghi cứng của kế hoạch v6.
- Không lộ giá trị: dòng phần tử/request qua `redact_value` + `_plain` (gộp xuống dòng); request chỉ có tên trường, `fields: unknown` khi body_read false; route page-map không có locator/box/facts thô (chỉ `present` suy ra từ khoá box, không toạ độ). Test sentinel ở analyzer và route.
- Route page-map: 404 khi chưa quét, khi khác tenant, khi không có quyền (`_refusals` + AuthorizationError) — có test.
- Tự khai "xoá bản đồ cũ khi quét hỏng": ĐÁNH GIÁ CHẤP NHẬN. Nếu giữ, resolve_from_map sẽ dùng bản đồ cũ: dòng mức trang và `network_state` của kế hoạch mới (không mang mã, Claude không thấy bản đồ) được coi là "đã tìm" theo trang/request cũ, tức checklist sang `resolved` dựa trên dữ liệu không thuộc request này. Xoá đúng với tiêu chí 9 ("như v6"). Đánh đổi: một lần quét hỏng làm mất bản đồ cũ; chấp nhận được, nên ghi vào D22.
- JSONB mất thứ tự DOM: xác nhận. Mã phần tử là hash (`e_` + 8 hex, checklist_map.py:136) nên thứ tự đọc từ DB là thứ tự khoá JSONB, không có nghĩa. Payload gửi Claude vẫn theo thứ tự DOM vì dựng từ bản đồ vừa quét; chỉ route page-map bị ảnh hưởng. Không chặn phase 5 (tiêu chí không đòi thứ tự); phase 08 cần trường thứ tự trong MapElement hoặc sắp theo `region`.

OPTIONAL (không chặn)
- checklist_analysis_events.py `_read_page`: request `read_page: false` giữ bản đồ cũ của cùng checklist (target_url cố định) rồi `resolve_from_map` vẫn chạy sau lô cuối với kế hoạch không có mã: dòng mức trang/`network_state` có thể sang "đã tìm" theo bản đồ cũ, trong khi `scan.state` báo `none`. Nên ghi vào D22, hoặc phase sau quyết định có xoá/bỏ qua bản đồ khi `read_page` false.
- Ponytail: `checklist_analysis.py` (resolve_from_map): `transition(ChecklistState.ANALYZED, ChecklistState.RESOLVED)` với hằng số là kiểm tra luôn đúng (chỉ có tác dụng nếu máy trạng thái bị đổi); `_scan` dùng biến `state` rò ra khỏi for-else, đọc hơi khó. Không cần sửa.
- Phase 5 QA bước thật (Chromium /scan, /scan-changed, đếm sentinel trên bản đồ thật, real-run/) chưa làm theo báo cáo dev: là việc của QA, không phải của review này.
- Dev tự khai dùng heredoc trong Bash 3 lần (vi phạm quy trình, không ảnh hưởng kết quả; đã được ruff/pytest kiểm).
- Dòng `phase5_qa.py:210` đổi `page-`->`scan-` đã được phiên chính ghi sổ; test đó nay qua.

EVIDENCE
- `uv run ruff check .` -> All checks passed!
- pytest (CODEX_BRIDGE_ENABLED=false, --basetemp): test_checklist_analyzer, execution, phase5_qa, routes -> `127 passed, 4 warnings in 30.61s`
- pytest: test_checklist_analysis_routes, test_checklist_resolve -> `149 passed, 6 warnings in 298.58s`, 0 skip
- `hgraph check` -> 12 graph, 816 file, không có vấn đề, exit 0
- Diff đọc đủ: analyzer.py, checklist_analysis.py, checklist_analysis_events.py, checklist_resolve.py, routes checklists.py / checklist_analysis.py, checklist_repository.set_page_map, checklist_map.expand / mapped_resolve (phần được gọi).
