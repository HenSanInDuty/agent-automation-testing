STATUS: PASS
VERDICT: PASS
CONVENTION: AGENTS.md / docs/code-standards.md (api-conventions.md không tồn tại) — khớp; config chỉ ở config.py.
GRAPH: hgraph check = "10 graph, 707 file source - Không có vấn đề" (chạy lại). File mới vào graph: có (F-4 qua hgraph add; checklist_resolve import execution đã sync). 3 file plan/ (live-a9.mjs, live-b.mjs, dump_xlsx.py) ngoài graph là chủ ý, không phải code sản phẩm.

BLOCKING: không có.

Kiểm theo yêu cầu:
1. F-1 (checklist_execution.py:310-320): replay chỉ chuyển RESOLVED->APPROVED khi có approval cũ cùng digest, state RESOLVED và resolved_plan_hash == digest; reviewer_is_author (305) và plan_hash (308) kiểm trước; không add_approval; audit `checklist.approved:replayed`; transition() kiểm hợp lệ. Lách (sửa -> resolve plan khác -> hoàn tác): resolved_plan_hash khác digest nên không replay, rơi vào resolve_stale; không lách được.
2. F-2: Settings.checklist_deadline_seconds = 600 + ceil(n/slot)*30 (config.py:183); execution tính n trên toàn bộ run của approval (521-523), resolve theo số lô (321). cancel_queued (193-207) chỉ huỷ run status queued, run lấy từ results của đúng approval / run_by_key theo tenant; dùng CancelRun có sẵn, khoá `checklist-overdue:{run_id}` idempotent; running giữ nguyên; ô quá hạn là ERROR + `run_timeout` (không pass/fail). GET /results giữ lock_checklist (480) nên GET song song tuần tự hoá. Env CHECKLIST_RUN_SECONDS_EACH không có trong .env.example: chấp nhận (file đó không có mục checklist nào).
3. Lý do không tăng test/run: khớp checklist_renderer.py:42 (MAX_BATCH_TESTS=4, ghi chú đo mongchiton lô 6/8 bị kill ở 65 s) và báo cáo phase 5.
4. F-3: dump_xlsx.py chỉ đổi import/f-string/tên biến thừa, ruff sạch; file untracked trong plan.
5. Test: 5 test mới có tên đúng hành vi (test_checklist_execution.py:232,242; test_checklist_runs_routes.py:368,628; test_checklist_resolve.py:315); dev báo fail khi tắt sửa. Tôi không chạy được test DB (không dựng container); chạy tests/test_config.py: 18 passed.
Ponytail: không có delete/yagni/stdlib/native, không dependency mới.

OPTIONAL:
- checklist_execution.py:203 — cancel_queued không bắt ConcurrentRunUpdateError (repositories.py:377): nếu worker chuyển run queued->running đúng lúc huỷ, GET /results có thể 500 một lần; lần sau tự lành. Cân nhắc bắt thêm.
- Resolve: run bị huỷ quá hạn dùng lại khoá `checklist-resolve:...` nên resolve lại cùng hash đọc run đã huỷ -> resolve_missing cho lô đó (trước đây run treo vẫn có thể chạy xong). Chỉ xảy ra khi quá hạn 600+ s.
- F-1 replay không đòi accept_unresolved lại nếu resolve lần sau ra nhiều dòng chưa resolve hơn; cùng plan_hash nên chấp nhận.

EVIDENCE:
- uv run ruff check (execution, resolve, config, dump_xlsx): All checks passed!
- hgraph check: không có vấn đề
- CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_config.py: 18 passed in 0.37s
