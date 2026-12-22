STATUS: DONE

CONTEXT_CHECK: ok
- conventions: docs/code-standards.md, AGENTS.md
- graphs: vision-exploration (chứa temporal_worker.py), agent-task-draft, vision-agent-loop
- blast radius: reporting_events.py -> 2 test (test_reporting_event_processor, test_vision_locator_pipeline)

## Việc 1 — nối cờ
- `apps/control-plane/application/reporting_events.py`: thêm Protocol `TestCaseReader` (`get_test_case`), tham số tuỳ chọn `test_cases=None`, method `_contains_test_values(run)` (đọc test case của run, `specification.get("contains_test_values") is True`), truyền `contains_test_values=` vào `build_run_report_evidence_bundle`. None hoặc không có test case -> False (hành vi cũ).
- `apps/control-plane/infrastructure/workflows/temporal_worker.py`: truyền `test_cases=SqlAlchemyCatalogRepository(session)` (import thêm). Không có caller khác của ReportingEventProcessor ngoài test và worker.
- `tests/test_reporting_event_processor.py`: +4 test (payload gửi model bắt qua CapturingModel): cờ true -> không có excerpt, không có `approved_playwright_test_source`; test case thường giữ cả hai; repository None / không có test case giữ hành vi cũ; cờ `"true"` (không phải True) không chặn.
- Database: không đụng. Contract public: chỉ thêm kwarg tuỳ chọn.

## Việc 2 — ADR-002
Áp mục 3 pm-adr002-r1.md + (a) bullet cuối đường tới model, (b) dòng "HTTP request body sent to the worker" sau dòng Temporal, (c) giữ nguyên chữ PM còn lại; giữ dòng Amended.

```diff
@@ -2,6 +2,7 @@
 - Status: Accepted
 - Date: 2026-07-27
+- Amended: 2026-11-27 (scoped exception for disposable test-account values, ADR-047)
@@ -15,8 +16,8 @@
-  credentials are not persisted or sent to a model. Login and supplied
-  credentials are outside v1 scope.
+  credentials are not persisted or sent to a model, and login and supplied
+  credentials are outside v1 scope, except for the scoped exception below.
@@ -28,6 +29,66 @@
+ ## Scoped exception: disposable test-account values  (toàn bộ mục như mục 3 PM,
+ thêm bullet "the HTTP request body sent to the worker during execution (transient, not stored);"
+ sau "Temporal workflow input and history;", và bullet cuối "Paths to a model stay closed" =
+ "run evidence sent to a model carries no excerpts (neither `playwright-output`, which prints the
+ `fill` line when a test fails, nor `worker-result`), and the approved source is dropped from the
+ report's review context.")
```
(Diff đầy đủ: `git diff -- docs/adr/002-generated-test-authority.md`, +62/-2 dòng; đã xem toàn bộ, khớp.)

## Kết quả chạy thật
- `uv run ruff check .` -> `All checks passed!`
- pytest nhóm yêu cầu (10 file): `119 passed, 8 warnings in 27.33s` (gồm 6 test của test_reporting_event_processor).
- `tests/test_vision_locator_pipeline.py` (dựng ReportingEventProcessor): `1 passed`.
- Không chạy lại hai lỗi có từ trước (test_vision_target_preflight changed_video_copy, test_qa_r8 worker_dom) — chỉ ghi nhận.
- Lưu ý: `ruff format --check` báo 3 file sửa "would reformat"; không phải điều kiện của repo (ruff check sạch), HEAD temporal_worker.py cũng không bị format-check chặn rõ ràng; không format để khỏi nhiễu diff.

GRAPH_UPDATE
- graph đã cập nhật: vision-exploration (hgraph add reporting_events.py; sync --apply)
- file mới đưa vào graph: apps/control-plane/application/reporting_events.py
- LƯU Ý: `sync --apply` cũng bỏ 4 file khỏi vision-exploration (models.py, 2 migration, contracts/codex_bridge.py) và đổi nhiều dòng graph (diff docs/graphs đã có sẵn từ các phase trước, chưa commit). Là hành vi của công cụ, không phải chủ ý.
- `hgraph check`: "8 graph, 547 file source — Không có vấn đề."; `--changed`: chỉ false positive tiền tố `auto-at-ui/` đã biết.
