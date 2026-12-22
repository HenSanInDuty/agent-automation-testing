STATUS: PASS

# Leader review, phase 6 (r1): ADR-053, tài liệu, graph

VERDICT: PASS
CONVENTION: `AGENTS.md` (sửa cần user duyệt; K5 duyệt đúng `:76`, `:82`), `docs/code-standards.md` (chỉ mục), mẫu `docs/adr/052-clickhouse-log-store.md` — khớp, không lệch mục nào.
GRAPH: `hgraph check` (không `--changed`, không pipe) -> "12 graph, 775 file source / Không có vấn đề.", exit=0. File `??` là source đều có graph: run_dispatch.py, tests/test_run_dispatch.py -> run-dispatch; tests/test_outbox_claim.py, tests/test_qa_p01_outbox_claim.py, migrations/versions/c7d9e1f3a5b8_outbox_claim_lease.py -> vision-exploration (`hgraph which`). Báo cáo developer có khối CONTEXT_CHECK và GRAPH_UPDATE.

BLOCKING: không có.

## 1. ADR-053 khớp code thật (đã mở từng chỗ)
- Lease 60 s / renew 20 s / validator "renew*2 >= lease" bị từ chối: `config.py:182-183,197-199`; renewer `run_dispatch.py:326,394`; `lease_fence` `:184` gọi cùng session với ghi kết quả (`:178-207`). Khớp.
- Phân loại lỗi: `run_dispatch.py:61-85` (retry: RunnerUnavailable, ConcurrentRunUpdate, OperationalError, InterfaceError, PoolTimeout, OSError; terminal: ValueError, LookupError; không liệt kê -> terminal). Backoff `:88-91`, mặc định 1/30/3 ở `config.py:187-189`. Khớp bảng.
- Mã lý do: `domain/runs.py:36-38`, `fail_dispatch` `:113`; repo `repositories.py:470-505` (activity `dispatch/errored`, `metadata.reason_code`, không cột mới, `result` để trống); `_finish_failed` `run_dispatch.py:456-486` (complete trước, đọc lại run, run terminal thì không ghi). Khớp.
- Deadline: `config.py:186` (1200), `requested_at` ghi ở `application/runs.py:168`, fallback `created_at` ở `run_dispatch.py:417-419`; kiểm lúc claim (`:321`) và trước retry (`:377`); biên 1199/1201 ở `tests/test_run_dispatch.py:614,626,635`. Khớp.
- `published_at` nghĩa mới + `list_unpublished` loại `test.run.requested.v1`: `repositories.py:571-584`; claim `:593-633`; `_update_owned` `:673-683`. Migration: `c7d9e1f3a5b8`, down `e2a4c6d8f0b1`, 6 cột + index một phần `ix_outbox_events_dispatchable`, có downgrade. Khớp.
- Temporal cũ (600 s, `schedule_to_close`, `non_retryable_error_types=["ValueError"]`): đối chiếu `git show HEAD:./apps/control-plane/infrastructure/workflows/definitions.py:16,42-48`. Khớp.
- Số đo: `plan/…/qa/phase-04/evidence/ac3/ac4/ac6/ac8a` có các số được trích (81.3 s / 116.6 s, 6.05 / 7.04 s, max_overlap 2, 1198/1201 s); `UPDATE 7` và việc xoá volume/image khớp `reports/phase-04/ops.md:21-26`. ADR-052 TTL 30 ngày khớp câu "30 days" cho dòng log tên cũ.
- Đủ mục phase yêu cầu: published_at, lease 60/20, bảng K3, errored + mã (K1), deadline từ requested_at gồm chờ slot, nợ đã biết (chạy trùng trên Playwright, Redis chưa dùng, không `running`), Celery đã loại kèm lý do. Hai điểm developer tự nhận là suy ra từ code (crash chỉ bị chặn bởi deadline; `visibility_timeout` Redis mặc định 1 giờ) được nói rõ là suy luận, chấp nhận được.
- Không bịa. Lệch nhỏ: ADR dẫn "`DispatchLane` (`run_dispatch.py:271`)" nhưng `:271` là `run_forever`, class ở `:258` (Optional).

## 2. ADR lịch sử
`git diff --stat docs/adr`: ADR-002-local-temporal chỉ đổi dòng Status (1 xoá, 2 thêm, nội dung còn nguyên); chín ADR (005, 029, 038, 040, 041, 044, 047, 049, 051) mỗi file +2 dòng (một ghi chú + dòng trống), không xoá gì. `docs/adr/002-generated-test-authority.md` không có trong diff.

## 3. AGENTS.md, code-standards, vùng cấm
- `git diff AGENTS.md`: một hunk, 2 dòng xoá 2 dòng thêm, đúng `:76` (bỏ cụm Temporal) và `:82` (câu trạng thái; claim "migrations có, auth/agent/runner/dashboard đã vượt khung" đúng: có `api/v1/routes/auth.py`, `api/v1/dependencies/authorization.py`). `:80-81` không bị sửa (xác nhận).
- `docs/code-standards.md`: chỉ `:15`.
- Vùng cấm: `git diff --stat -- benchmark docs/milestone docs/plans docs/hoppscotch docs/adr/002-generated-test-authority.md plan` chỉ thấy `benchmark/vision/codex/manifest.json` (2 băm: `docker-compose.codex.yml`, `domain/ports.py`, đều là file của phase 4/5; năm file sửa comment của phase 6 không có trong manifest) và `plan/20261219-…/` (thư mục của chính plan). Không có sửa nào của phase 6 trong vùng cấm.

## 4. README và tài liệu
- `grep -n -i "temporal|8080|7233"` trên README, operations, architecture(+implementation), system-flow(.md/.html), vision-agent-operations, claude-local-bridge, codex-local-bridge, `docs/graphs/*.md`, AGENTS.md, code-standards.md: không còn kết quả.
- Lệnh/khoá/cổng khớp thật: service `job-worker` ở `docker-compose.yml:136`, command `infrastructure.workflows.job_worker`, nhận `.env` qua `env_file` (nên `RUN_DISPATCH_*` ở `.env.example:128-138` có hiệu lực); `psql -U auto_at -d auto_at` khớp mặc định compose; `docker compose exec -T postgres` đúng tên service.
- `codex-local-bridge.md:227,238`: `logs.app_logs` có cột `service`, `session_id`, `event`, `message`, `job_id` (`observability/clickhouse/init.sql:12-21`); `auto-at-job-worker` (`job_worker.py:217`) và `auto-at-codex-bridge` (`codex_bridge_cli.py:96`) là tên service thật. Đúng.

## 5. Allowlist AC 1 (tự chạy lại)
`grep -rIl -i temporal` đúng lệnh ở plan -> 20 file, trùng 20 file trong `grep-and-allowlist.md`: 12 ADR (002-local, 002-generated, 005, 029, 038, 040, 041, 044, 047, 049, 051, 053), `docs/milestone/phase-03-*`, 2 file `docs/plans/**`, 1 hoppscotch json, `tests/test_config.py`, `tests/test_observability_compose.py`, `tests/test_qa_p13_review_guards.py`, `tests/test_run_dispatch.py`. Bảng trung thực, không giấu file.
Ý kiến về `tests/test_run_dispatch.py:1099,1102`: hợp lý xếp vào nhóm "test khẳng định vắng mặt". Test `test_the_dispatch_core_has_no_temporal_import_and_reads_no_environment` chỉ khẳng định `temporalio` không có trong `run_dispatch.py`, cùng loại với hai test đã nêu tên ở AC 1, không viết được nếu thiếu chuỗi đó, và bảo vệ đúng module mới. AC 1 nêu hai file trong ngoặc như ví dụ; đề nghị chủ plan ghi thêm tên file này vào danh sách cố định, không xoá test.

## 6. Năm sửa code chỉ là comment/docstring
Đọc tại chỗ: `config.py:177` (comment), `run_dispatch.py:1` (docstring), `:208` (comment `ponytail:`), `test_outbox_publishing.py:252` (docstring), `test_qa_p01_outbox_claim.py:1` (docstring), `test_run_dispatch.py:1085-1093` (bỏ hai tham số `temporal_max_concurrent_runs`; `Settings` có `extra="ignore"` ở `config.py:14` nên không đổi hành vi; `grep temporal_max_concurrent tests apps` rỗng). Diff riêng của phase 6 không tách được khỏi phase 1-5 trong cây chưa commit, nên đối chiếu bằng nội dung hiện tại. Không thấy thay đổi logic.

## 7. Ponytail (over-engineering) trên diff phase
Không có `delete:`, `yagni:`, `stdlib:`, `native:`. Ghi chú `shrink:` (không chặn): `docs/adr/053-postgres-run-dispatch.md` dài (~170 dòng, 11 điểm Decision + bảng Measurements) so với ADR-052; các mục phase yêu cầu đều có nên giữ, nhưng bảng Measurements trùng nội dung `qa/phase-04/evidence` và có thể chỉ trỏ đường dẫn.

## Ghi nhận (không FAIL)
- `benchmark/vision/accuracy/round_v4.py:53,109,181` còn `temporal-worker`/`auto-at-ui-temporal-worker-1` (vùng cấm); script hỏng nếu chạy lại trên stack mới. Cần sửa nhỏ riêng nếu còn dùng.
- `AGENTS.md:80-81` lỗi thời nhưng ngoài K5; không sửa. Đề nghị CONVENTION_CHANGE của developer hợp lệ, để user quyết (khối dưới).
- Đường dẫn trong ADR `qa/phase-04/evidence/…` và `reports/phase-04/ops.md` tương đối so với thư mục plan; ADR không nói rõ (Optional).

EVIDENCE
```
hgraph check            -> hgraph check — 12 graph, 775 file source / Không có vấn đề.   exit=0
uv run --offline --frozen ruff check <5 file sửa>  -> All checks passed!  exit=0
CODEX_BRIDGE_ENABLED=false uv run --offline --frozen pytest --basetemp=.pytest-artifacts/leader-p6 -p no:cacheprovider -q tests/test_qa_p15c_fixes.py tests/test_qa_p13_review_guards.py tests/test_config.py
                        -> 58 passed, 27 skipped, 6 warnings in 102.98s
   (không đặt CODEX_BRIDGE_ENABLED=false: ValidationError lúc collect test_qa_p15c_fixes.py do .env của máy, giống chỗ developer nêu; không liên quan phase 6. 27 skip = thiếu fixture Postgres, không có docker.)
git diff AGENTS.md docs/code-standards.md -> 1 hunk 2 dòng (AGENTS) + 1 dòng (code-standards)
grep -rIl -i temporal ... -> 20 file, khớp allowlist
```

CONVENTION_CHANGE
- file: AGENTS.md
- mục: Current scaffold status, `:80-81` ("FastAPI control-plane exposes `/healthz` and `/api/v1/platform`", "Local backing services are PostgreSQL, Redis, and RustFS via `docker-compose.yml`.")
- hiện đang quy định: hai dòng trên
- tôi đề nghị đổi thành: xoá hai dòng, giữ `:82` trỏ về README và `docs/adr/`
- vì sao: control-plane có nhiều route ngoài hai route đó; stack còn có ClickHouse, fluent-bit, job-worker, playwright-worker, dashboard (`docker-compose.yml`)
- ảnh hưởng: chỉ tài liệu; không code phụ thuộc
- nếu user không duyệt: giữ nguyên, không chặn phase 6 (K5 chỉ duyệt `:76`, `:82`)
