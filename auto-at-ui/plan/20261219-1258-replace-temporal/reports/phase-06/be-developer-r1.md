STATUS: DONE (kèm một CONVENTION_CHANGE và một câu hỏi cho leader về AC 1, xem cuối)

# Phase 6: ADR-053, tài liệu, graph (be-developer, vòng 1)

```
CONTEXT_CHECK
- conventions: AGENTS.md (đọc nguyên văn; sửa đúng hai chỗ K5), docs/code-standards.md (chỉ mục; sửa đúng `:15`); mẫu ADR `docs/adr/052-clickhouse-log-store.md`
- graphs: run-dispatch, vision-exploration, checklist-upload, playwright-vision-worker, observability-logs, codex-bridge, vision-agent-loop, agent-task-draft (đọc phần liên quan; `hgraph sync`)
- blast radius: phase chỉ tài liệu và graph; ngoại lệ là bốn comment/docstring và hai tham số test vô nghĩa (mục 4). hgraph: các file nguồn mới `??` đều đã có graph (mục 6)
```

## 1. Impact inventory

- Database: không đụng. Không migration, không docker, không commit.
- File tạo: `docs/adr/053-postgres-run-dispatch.md`, `reports/phase-06/grep-and-allowlist.md`.
- File sửa: xem mục 3 và mục 4. Không đụng vùng cấm (`docs/adr/002-generated-test-authority.md`, `plan/**` ngoài báo cáo của mình, `benchmark/**`, `docs/milestone/phase-03-durable-orchestration.md`, `docs/plans/**`, `docs/hoppscotch/*.json`).

## 2. ADR-053 (`docs/adr/053-postgres-run-dispatch.md`)

Cấu trúc theo ADR-052: Status, Context, Decision, Consequences, Known debt, Measurements. Mỗi khẳng định hành vi lấy từ code đã viết, không chép từ plan:

| Mục yêu cầu | Chỗ trong ADR | Nguồn code |
|---|---|---|
| Nghĩa mới của `published_at` (đã xong dispatch, không còn "đã giao cho Temporal"); `list_unpublished` loại `test.run.requested.v1` | Decision 2 | `repositories.py:571-584`, `:646` |
| Lease 60 s, gia hạn 20 s, không reaper, fence ghi kết quả | Decision 3 | `config.py:182-183,198`; `run_dispatch.py:184,326,394` |
| Bảng phân loại lỗi retry/không retry (K3) | Decision 4 | `run_dispatch.py:61-85`; backoff `:88` |
| `errored` + `runner_unavailable`/`dispatch_rejected`/`dispatch_deadline_exceeded`, nơi lưu mã (activity event `dispatch/errored`, không cột mới, không `TestExecutionResult` giả) | Decision 5 | `domain/runs.py:36-45,113`; `repositories.py:470-505`; `run_dispatch.py:456` |
| Deadline từ `requested_at` gồm chờ slot, mốc thay `created_at` | Decision 7 | `config.py:186`; `application/runs.py:168`; `run_dispatch.py:417` |
| Nợ đã biết: chạy trùng trên Playwright, Redis chưa dùng, không có `running`; thêm: crash chỉ bị chặn bởi deadline, `last_error` không ghi lần cuối, hủy tốn một retry, `run.retry` nhiễu, `skipped` ánh xạ `info` | Known debt, Consequences | QA phase 4; phase 2 mục 2 điểm 6; `run_dispatch.py:208` |
| Celery đã cân nhắc và loại, kèm lý do | "Considered and rejected: Celery" | `plan.md` K1 (quyết định 1) |
| Bước đặt lại `published_at` một lần cho môi trường đã có run `queued` giao cho Temporal (SQL nguyên văn; kết quả local: 7 dòng, 7 run `errored`) | "One-time step ..." | `reports/phase-04/ops.md` mục 4 |
| Số đo | Measurements | `reports/phase-04/qa-r2.md` (115 phép khẳng định, 0 fail) |

Chỗ tôi đã kiểm trước khi viết: đọc lại `run_dispatch.py` (503 dòng), `repositories.py:465-696`, `application/runs.py:415-481`, `config.py:176-200`, `domain/runs.py:24-46`. Hai điểm tôi suy ra từ code chứ không có số đo: (1) "crash không bị chặn bởi 3 attempts, chỉ bởi deadline" (`_handle` chỉ kiểm deadline lúc nhận; `attempts` tăng ở mỗi claim, giới hạn kiểm trong `_after_failure`); (2) lý do loại Celery về `visibility_timeout` mặc định một giờ của Redis là kiến thức về Celery, không đo trong repo.

Ngoài ra: `docs/adr/002-local-temporal-workflow-backend.md` đổi `Status` thành `Superseded by ADR-053 (2026-12-19)`, kèm một câu; toàn bộ nội dung còn nguyên. Chín ADR lịch sử (`005, 029, 038, 040, 041, 044, 047, 049, 051`) mỗi file thêm đúng một dòng ghi chú ngay dưới tiêu đề, không sửa gì khác (giữ CRLF ở file CRLF; `tests/test_qa_p15c_fixes.py` đọc ADR-047 và vẫn xanh).

## 3. Tài liệu

| File | Việc |
|---|---|
| `README.md` | bảng stack `:27` (dòng "Run dispatch" thay "Workflow engine"); đoạn Temporal UI 8080 thay bằng mô tả `job-worker`, truy vấn xem run đang ở đâu, mã lý do; `build`/`stop`/`logs` dùng `job-worker`; ghi chú backup volume; `:365` dùng `RUN_DISPATCH_MAX_CONCURRENT_RUNS`; hai chỗ tên service trong đoạn log |
| `docs/operations.md`, `architecture.md`, `architecture-implementation.md`, `system-flow.md`, `system-flow.html` | bảng "Workflow plane", nguyên tắc nguồn sự thật, cây thư mục, mục ADR cần user, hai sơ đồ mermaid |
| `docs/vision-agent-operations.md` (8 chỗ), `claude-local-bridge.md` (2), `codex-local-bridge.md` (4) | `temporal-worker` thành `job-worker`; bỏ `temporal-postgres` khỏi `up -d --wait`; `:227` đổi tên service trong truy vấn ClickHouse; `:238` LogQL Loki cũ thành `SELECT ... FROM logs.app_logs WHERE service IN ('auto-at-job-worker','auto-at-codex-bridge') AND job_id = '<job-id>'` (cột `job_id` có trong `observability/clickhouse/init.sql`; rõ ràng nên sửa luôn) |
| `AGENTS.md` | đúng hai chỗ: `:76` bỏ "managed-vs-self-hosted Temporal deployment"; `:82` viết lại câu trạng thái (migrations đã có, dispatch là hàng đợi Postgres, không còn workflow engine ngoài). `git diff` là một hunk gộp (hai dòng cách nhau 6 dòng) với đúng hai dòng đổi |
| `docs/code-standards.md` | `:15` bỏ chữ Temporal |
| `docs/graphs/{agent-task-draft,checklist-upload,codex-bridge,observability-logs,playwright-vision-worker,vision-agent-loop,vision-exploration,run-dispatch}.md`, `README.md` | `hgraph sync <slug> --apply` (tay không đụng danh sách `path:`; `--apply` chỉ làm mới bảng quan hệ và danh sách "file ngoài gọi vào", đã thử trên `vision-agent-loop` trước, so diff, bản sao lưu ở scratchpad); rồi sửa tay mô tả còn tên cũ |

`README.md` không còn chữ "temporal" nào; không còn lệnh hay hướng dẫn dùng Temporal, cổng 8080, hay `temporal-worker`.

## 4. Sửa ngoài danh sách phase (để AC 1 đạt), chỉ comment/docstring/tham số vô nghĩa

Chữ "Temporal" còn trong năm file nguồn/test ngoài danh sách cố định của AC 1; AC 1 buộc sửa chứ không thêm vào danh sách. Không đổi hành vi; `ruff check` các file này sạch; không file nào nằm trong băm của `benchmark/vision/codex/manifest.json` (đã grep).

- `apps/control-plane/config.py:177` (comment), `apps/control-plane/infrastructure/workflows/run_dispatch.py:1,208` (docstring, comment `ponytail:`), `tests/test_outbox_publishing.py:252` (docstring), `tests/test_qa_p01_outbox_claim.py:1` (docstring).
- `tests/test_run_dispatch.py:1092-1093`: bỏ hai tham số `temporal_max_concurrent_runs=...` (đề nghị của phase 4 và leader-r1 phase 4; `Settings` có `extra="ignore"` nên chúng không làm gì).

## 5. Grep và allowlist (AC 1)

Chi tiết từng file và lý do ở `reports/phase-06/grep-and-allowlist.md`. Tóm tắt: 20 file còn lại; 19 file khớp danh sách cố định (ADR lịch sử, ADR-053, `docs/milestone`, `docs/plans/**`, `docs/hoppscotch`, test khẳng định vắng mặt). Một file không khớp: `tests/test_run_dispatch.py` (xem câu hỏi dưới).

## 6. Graph và test

```
GRAPH_UPDATE
- graph đã cập nhật: vision-exploration, checklist-upload, playwright-vision-worker, observability-logs, codex-bridge, vision-agent-loop (chỉ phần mô tả + bảng sinh lại), agent-task-draft, run-dispatch; docs/graphs/README.md
- file mới đã đưa vào graph (đã có từ phase 1 và 2; xác nhận bằng `hgraph which` hôm nay): run_dispatch.py -> run-dispatch; tests/test_run_dispatch.py -> run-dispatch; tests/test_outbox_claim.py, tests/test_qa_p01_outbox_claim.py, migrations/versions/c7d9e1f3a5b8_outbox_claim_lease.py -> vision-exploration; job_worker.py, tests/test_job_worker_concurrency.py -> run-dispatch + vision-exploration; tests/test_run_dispatch_cancel.py -> run-dispatch. Mọi file `??` là source đều có trong graph.
- hgraph check (không --changed, không pipe): "hgraph check — 12 graph, 775 file source / ✔ Không có vấn đề.", exit 0 (chạy sau mọi sửa, kể cả sửa comment trong code)
```

Test đã chạy (không có docker nên không có Postgres fixture; `CODEX_BRIDGE_ENABLED=false`, `-rs`):
`uv run --offline --frozen pytest --basetemp=.pytest-artifacts/p6-docs -p no:cacheprovider -rs -q tests/test_qa_p15c_fixes.py tests/test_qa_p13_review_guards.py tests/test_config.py tests/test_observability_compose.py <hai test của test_run_dispatch.py> tests/test_codex_bridge_benchmark.py`
```
79 passed, 30 skipped, 6 warnings in 104.72s
```
Skip: 27 do thiếu fixture Postgres ở `127.0.0.1:55437` (host này không có docker; không phải thay đổi của phase này, phase 7 chạy lại với fixture), 3 là ba test đã biết của `test_codex_bridge_benchmark.py` ("run in offline harness image"). Test đọc ADR (`test_qa_p15c_fixes.py` đọc ADR-047; `test_qa_p13_review_guards.py:422`) chạy và xanh.
`uv run ruff check` trên năm file đã sửa code: `All checks passed!` (lần đầu có hai lỗi E501 do chính tôi viết dòng quá dài, đã sửa).

## 7. Ngoài phạm vi, cần biết

1. `benchmark/vision/accuracy/round_v4.py:53,109,181` còn `temporal-worker` và `auto-at-ui-temporal-worker-1` (vùng cấm). Script này sẽ hỏng khi chạy lại trên stack mới. Đã ghi từ phase 5.
2. `AGENTS.md:80-81` ("FastAPI control-plane exposes `/healthz` and `/api/v1/platform`", "Local backing services are PostgreSQL, Redis, and RustFS") cũng đã lỗi thời (control-plane có nhiều route, stack có ClickHouse, fluent-bit, RustFS...). K5 chỉ duyệt `:76` và `:82`, nên tôi không sửa:

```
CONVENTION_CHANGE
- file: AGENTS.md:80-81 (mục "Current scaffold status")
- vấn đề: hai dòng mô tả khung ban đầu, không còn đúng hiện trạng (nhiều route ngoài `/healthz` và `/api/v1/platform`; stack còn có ClickHouse, fluent-bit, job-worker, playwright-worker, dashboard). `:82` tôi đã viết để trỏ về README và `docs/adr/` thay vì liệt kê lại.
- tôi cần làm gì: không cần gì để xong phase 6; nếu muốn, user duyệt xoá hoặc viết lại cả mục "Current scaffold status" thành một câu trỏ về README.
```

3. `hgraph check --changed` không chạy (dương tính giả đã biết với cây chưa commit).
4. `uv.lock` đang `M` do phase 4 (`uv run` tự khoá lại); không phải của phase này.

## 8. Câu hỏi cho leader (AC 1)

```
ASK_PM
- question: Danh sách cố định của AC 1 chưa có `tests/test_run_dispatch.py`. File này còn hai dòng chữ "temporal" (`:1099` tên test, `:1102` giá trị "temporalio") thuộc đúng một test khẳng định `run_dispatch.py` không import `temporalio` (phase 2). Thêm vào danh sách, hay xoá test này?
  context: AC 1 cấm developer tự thêm file vào danh sách. Test không thể viết mà không có chữ đó. Ý của nó đã được bảo vệ ở chỗ khác (`pyproject.toml` và `uv.lock` không còn `temporalio`; `tests/test_config.py` khẳng định không còn khoá `temporal*`).
  blocked_on: grep AC 1 thành "đúng danh sách cố định" (hiện lệch một file).
```

## 9. Checklist của phase

- [x] ADR-053 tồn tại, đủ các mục; ADR-002-local-temporal ghi Superseded, nội dung còn.
- [x] `README.md` không còn lệnh hay hướng dẫn dùng Temporal hay `temporal-worker`.
- [x] `reports/phase-06/grep-and-allowlist.md` liệt kê mỗi file còn nhắc `temporal` cùng lý do.
- [x] `AGENTS.md`: chỉ hai dòng đổi (`git diff`: một hunk, 2 dòng xoá 2 dòng thêm). `docs/code-standards.md`: một dòng.
- [x] `hgraph check` exit 0.
- [ ] AC 1 đúng từng chữ: lệch một file (`tests/test_run_dispatch.py`), chờ leader.

Dọn dẹp: không mở tiến trình nào, không docker. `/tmp/grep_final.txt` là file tạm của shell (ngoài repo). Nhịp tim: `be-developer-r1.md.log`.
