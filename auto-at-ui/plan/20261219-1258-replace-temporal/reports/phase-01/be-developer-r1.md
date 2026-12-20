STATUS: DONE (kèm NEEDS_PERMISSION cho phiên chính: một test cũ cần DB local đã migrate; xem mục 7)

# Phase 1 — Schema và repository claim/lease (be-developer, vòng 1)

```
CONTEXT_CHECK
- conventions: docs/code-standards.md (chỉ mục) + AGENTS.md (đọc nguyên văn; mục "Code organization rules": domain không import infrastructure, port ở domain/ports.py, đổi hành vi kèm test)
- graphs: vision-exploration, checklist-upload (đọc qua hgraph brief; repositories.py/ports.py/models.py thuộc vision-exploration; domain/runs.py "chưa thuộc graph nào")
- blast radius: 86 file bị phụ thuộc, 5 file nền (hgraph brief, depth 2)
```

## 1. Impact inventory (đã nộp trước khi sửa, kết quả thật)

Database: bảng `outbox_events` (DB chính, schema public). Migration `migrations/versions/c7d9e1f3a5b8_outbox_claim_lease.py`, `down_revision="e2a4c6d8f0b1"`.

| Cột | Kiểu | Null | Default |
|---|---|---|---|
| created_at | timestamptz | NOT NULL | CURRENT_TIMESTAMP |
| attempts | integer | NOT NULL | 0 |
| claimed_by | varchar(100) | NULL | - |
| lease_expires_at | timestamptz | NULL | - |
| next_attempt_at | timestamptz | NULL | - |
| last_error | varchar(200) | NULL | - |

Index mới `ix_outbox_events_dispatchable ON outbox_events (created_at) WHERE published_at IS NULL AND event_type = 'test.run.requested.v1'`. Không bỏ index nào.
- Rollback: `alembic downgrade e2a4c6d8f0b1` (bỏ index rồi 6 cột). Mất số đếm attempt, chấp nhận.
- Backfill: không (default/nullable). Dòng cũ: `created_at` = lúc ALTER, `attempts=0`. Bảng local 2485 dòng (`outbox-size.md`) nên `CREATE INDEX` thường, không `CONCURRENTLY`; ghi comment trong migration.
- Lock: `ADD COLUMN` default hằng chỉ đổi metadata (PG 17); `CREATE INDEX` khoá ghi dưới 1 giây ở 2485 dòng.
- Consumer khác của `outbox_events`: `PublishOutbox`/`list_unpublished` (đã đổi, mục 3), `publish_vision_once`, `get_by_idempotency_key` (giờ dùng chung `_to_domain`, hành vi như cũ), `checklist_repository.py:381`, `repositories.py` đọc `published_at IS NULL` của `run-report:*`. Không đổi nghĩa `published_at` của event không phải run (kiểm bằng test hồi quy).

File tạo: `migrations/versions/c7d9e1f3a5b8_outbox_claim_lease.py`, `tests/test_outbox_claim.py`.
File sửa: `domain/runs.py`, `domain/ports.py`, `infrastructure/persistence/models.py`, `infrastructure/persistence/repositories.py` (đúng danh sách phase). Ngoài ra `docs/graphs/vision-exploration.md` và `docs/graphs/README.md` do `hgraph add` tự sinh (bắt buộc theo phase file).
Không file nào ngoài danh sách bị sửa; không migration nào chạy lên DB thật.

Caller của chữ ký đổi: chỉ có `list_unpublished` đổi hành vi (không đổi chữ ký); caller duy nhất `PublishOutbox.execute` (`application/runs.py:443`, `temporal_worker.py`). Bốn hàm claim và `fail_dispatch` là mới, chưa ai gọi. `SqlAlchemyOutboxEventRepository` là implementer duy nhất của Protocol; fake `InMemoryOutbox` ở `tests/test_outbox_publishing.py` không bị ảnh hưởng (Protocol cấu trúc, không kiểm lúc chạy).

## 2. Nơi ghi lý do `errored` (bước 2): KHÔNG cần cột mới trên `test_runs`

`test_runs` (`models.py` `TestRunModel`) không có cột lý do; `result` JSONB bị `_to_domain` ép qua `TestExecutionResult.model_validate` nên không nhét mã lý do vào đó được. Chọn: run đổi `status=errored` (+`version`), còn mã lý do nằm ở **activity event `source="workflow", stage="dispatch", status="errored", metadata={"reason_code": <mã>}`**, do chính `SqlAlchemyRunRepository.fail_dispatch` ghi cùng transaction (`repositories.py:470-505`). Lý do để repository ghi (thay vì để phase 2 ghi): (a) nguyên tử với đổi trạng thái, phase 2 không thể quên; (b) cần đọc lại mã lý do để idempotent "cùng lý do". `result` giữ NULL, không `TestExecutionResult` giả. Không cần `NEEDS_USER_INPUT`.

Mã lý do là hằng ở domain: `RUNNER_UNAVAILABLE`, `DISPATCH_DEADLINE_EXCEEDED`, `DISPATCH_REJECTED` và bảng `DISPATCH_FAILURE_REASONS` (mã → safe_summary) tại `domain/runs.py:24-37`.

## 3. Thay đổi code (file:line)

- `domain/runs.py:113` `TestRun.fail_dispatch(reason_code)`: mã lạ hoặc run đã kết thúc → `RunStateError`; còn lại `errored`, `version+1`. `ClaimedRunEvent(event, attempts, created_at)` frozen dataclass ở cuối file (kết quả của claim; phase 2 cần `attempts` cho `metadata.attempt` và `created_at` làm mốc deadline khi thiếu `requested_at`).
- `domain/ports.py:143` `RunRepository.fail_dispatch(run, reason_code, now)`; `:359-372` `OutboxEventRepository.claim_next_run_event / renew_lease / complete / release_for_retry`. `WorkflowStarter` không đụng.
- `models.py` `OutboxEventModel`: 6 cột + index một phần (khớp migration; test so khớp).
- `repositories.py`:
  - `list_unpublished` (`:571`) thêm `event_type != 'test.run.requested.v1'` ở SQL. `mark_published` nguyên vẹn.
  - `claim_next_run_event` (`:593`): một câu `UPDATE ... WHERE id = (SELECT id ... ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING`; điều kiện `published_at IS NULL`, lease NULL hoặc `< now`, `next_attempt_at` NULL hoặc `<= now`; `attempts+1`; không đụng `last_error`.
  - `renew_lease` (`:635`), `complete` (`:646`), `release_for_retry` (`:655`) cùng đi qua `_update_owned` (`:673`): luôn `WHERE claimed_by = :worker AND published_at IS NULL`, trả `bool`.
  - `fail_dispatch` (`:470`), `_dispatch_failure_recorded` (`:507`).
  - `_to_domain` tĩnh dùng chung cho `get_by_idempotency_key`, `list_unpublished`, claim (bỏ 3 bản sao dựng `OutboxEvent`).

### Quyết định thiết kế phase 2 cần biết (lệch/chi tiết so với phase file)
1. `fail_dispatch` thêm tham số `now` (`fail_dispatch(run, reason_code, now)`) để có `occurred_at` cho activity event và để test đồng hồ giả. Chữ ký trong phase file không có `now`.
2. `renew_lease`/`complete`/`release_for_retry` trả `bool` (False = không còn là chủ), phase file không nêu kiểu trả về.
3. Quyền sở hữu = `claimed_by == worker_id AND published_at IS NULL`, **không** kiểm lease đã hết hạn: lease hết hạn mà chưa ai nhận lại thì chủ cũ vẫn gia hạn/hoàn tất được (an toàn vì claim của worker mới đổi `claimed_by` nguyên tử). Phase file viết "claimed_by khác hoặc hết hạn"; test "hết hạn và bị worker khác nhận → False" pass, test ngược lại ghi rõ hành vi (`test_an_expired_lease_nobody_took_stays_renewable_by_its_owner`). Nếu phiên chính muốn nghiêm ngặt hơn thì thêm `lease_expires_at > now` vào `_update_owned` (1 dòng) và sửa 1 test.
4. `worker_id` phải **khác nhau cho mỗi task claim** (không dùng chung một id cho N task trong cùng process), vì quyền sở hữu so bằng `claimed_by`.
5. `release_for_retry` từ chối (`ValueError`) `error_type` không phải định danh (`str.isidentifier()`) hoặc dài hơn 200: chặn thông điệp lọt vào `last_error`; truyền `type(error).__name__`.
6. `claim_next_run_event` phải commit ngay sau khi gọi (khoá hàng chỉ sống trong câu lệnh; lease là chủ sở hữu).
7. `fail_dispatch` trên run `errored` do **runner** trả (không có event `dispatch/errored` cùng lý do) hoặc lý do khác → `RunStateError`. Phase 2 phải đọc trạng thái run trước: đã kết thúc thì chỉ `complete` (đúng AC 5).
8. `PublishOutbox.execute` vẫn còn nhánh `start_run` cho `test.run.requested.v1` nhưng nhánh đó không bao giờ chạy nữa (SQL đã loại). Phase 3 gỡ.

## 4. Test thật (output)

`CODEX_BRIDGE_ENABLED=false PYTHONPATH=<scratchpad> uv run pytest --basetemp=.pytest-artifacts/p1-claim-1 -p no:cacheprovider -p pgredirect -rs -q tests/test_outbox_claim.py`
```
.......................................   [100%]
39 passed, 8 warnings in 47.24s        (skipped = 0, không có dòng SKIPPED với -rs)
```
Phủ: FIFO/tie-break, chỉ nhận `test.run.requested.v1`, owner/lease/attempts, lease sống không nhận lại, lease hết hạn nhận lại (+attempts), dòng gieo `claimed_by='dead'`, renew (chủ / không phải chủ / đã bị nhận / hết hạn chưa ai nhận / sau complete / không tồn tại), release_for_retry (next_attempt_at chặn claim, không phải chủ, chỉ lưu tên lớp, thông điệp bị từ chối), complete (published_at, không claim lại, không phải chủ, giữ last_error), **hai vòng claim đồng thời 60 vòng** và 4 claimer/3 event 25 vòng (AC 9), `list_unpublished` không bao giờ trả requested ở mọi trạng thái, 150 requested không làm đói các loại khác, claim/renew/complete không bị chặn khi `PublishOutbox` giữ `FOR UPDATE` (kiểm chứng khoá thật bằng `NOWAIT` + `lock_timeout 1s`), `append` để dòng mới chưa claim, `fail_dispatch` (3 mã, idempotent cùng mã, từ chối mã khác, passed/failed/cancelled/skipped, errored do runner, mã lạ, version lệch → `ConcurrentRunUpdateError` không ghi event), domain `fail_dispatch`, EXPLAIN, migration.

Kiểm tra test có răng: bỏ `.with_for_update(skip_locked=True)` khỏi câu claim làm hai test đồng thời fail (`assert 4 == 3`, hai worker cùng nhận một event); đã khôi phục. Chạy lặp 3 lần bộ test đồng thời: 3/3 pass.

Test hiện có chạy lại (cùng cách chạy, `-rs`, tất cả `skipped = 0`):
| Nhóm | Kết quả |
|---|---|
| outbox_publishing, persistence_schema, create_run, vision_migration_compatibility, codex_bridge_migrations, temporal_cancellation, checklist_analyzer, checklist_execution, checklist_resolve, qa_p15c_fixes, vision_handoff_repository, run_routes | 192 passed, **1 failed** (xem mục 7) |
| agent_runtime, catalog_routes, generation_event_processor, reporting_routes, run_report_repository, run_repository, telemetry, checklist_analysis_routes, checklist_routes, checklist_upload | 147 passed |
| checklist_runs_routes, checklist_phase3_qa, checklist_phase5_qa, checklist_agent_rows, outbox_publishing | 169 passed, 2 xfailed (xfail có sẵn ở baseline) |
| agent_task_consistency/draft_routes/review_guards/trace, codex_bridge_repository, codex_bridge_end_to_end, vision_results, vision_provider_submission | 214 passed |
| vision_live_persistence, locator_pipeline, operation_repository, policy_persistence, reload, tenant_selection, qa_p15c_fixes, run_domain, run_use_cases | 123 passed |

Chưa chạy lại (không đủ trần 60 phút để chạy cả 128 file; baseline 4 nhóm song song tốn 8-39 phút): các file còn lại của `test-baseline-files.txt` không đụng `outbox_events`/`TestRun`/`repositories.py` trực tiếp (test_vision_agent_loop*, codex_bridge_process/service/spool, ...). Phiên chính/QA nên chạy lại cả danh sách baseline sau khi DB local được migrate (mục 7).

## 5. Migration up/down/up (bằng alembic CLI trên DB tạm `p1_alembic_r1` của Postgres fixture, đã DROP sau khi dùng)

```
$ alembic upgrade head      -> Running upgrade e2a4c6d8f0b1 -> c7d9e1f3a5b8, outbox claim and lease columns for the run dispatch queue
$ alembic current           -> c7d9e1f3a5b8 (head)
$ alembic downgrade e2a4c6d8f0b1 -> Running downgrade c7d9e1f3a5b8 -> e2a4c6d8f0b1
$ alembic current           -> e2a4c6d8f0b1
$ alembic upgrade head      -> Running upgrade e2a4c6d8f0b1 -> c7d9e1f3a5b8
$ alembic current           -> c7d9e1f3a5b8 (head)
$ alembic heads             -> c7d9e1f3a5b8 (head)        (đúng 1 dòng; trước khi thêm: e2a4c6d8f0b1 (head))
```
Schema sau upgrade (information_schema/pg_indexes): `created_at timestamptz NOT NULL CURRENT_TIMESTAMP`, `attempts integer NOT NULL 0`, `claimed_by varchar NULL`, `lease_expires_at/next_attempt_at timestamptz NULL`, `last_error varchar NULL`; `CREATE INDEX ix_outbox_events_dispatchable ON public.outbox_events USING btree (created_at) WHERE ((published_at IS NULL) AND ((event_type)::text = 'test.run.requested.v1'::text))`.
Cùng chuỗi up/down/up cũng nằm trong test `test_migration_adds_and_removes_the_claim_columns_and_keeps_old_rows` (có chèn một dòng cũ ở `e2a4c6d8f0b1`, sau upgrade `attempts=0`, `claimed_by IS NULL`, `created_at` có giá trị; sau downgrade dòng vẫn còn). Lệnh CLI cần `CODEX_BRIDGE_ENABLED=false` và `DATABASE_URL=...:55800/<db tạm>`.

## 6. EXPLAIN (12 000 dòng requested, 60 chưa publish, `ANALYZE` rồi; test `test_the_dispatchable_index_serves_the_claim_query_on_a_large_table`)
```
Limit  (cost=0.38..0.66 rows=1 width=30)
  ->  LockRows  (cost=0.38..17.09 rows=60 width=30)
        ->  Incremental Sort  (cost=0.38..16.49 rows=60 width=30)
              Sort Key: created_at, id
              Presorted Key: created_at
              ->  Index Scan using ix_outbox_events_dispatchable on outbox_events
                    Filter: ((published_at IS NULL) AND (event_type = 'test.run.requested.v1') AND (... lease ...) AND (... next_attempt_at ...))
```
Planner dùng index một phần, không Seq Scan.

## 7. Điểm cần phiên chính xử lý

```
NEEDS_PERMISSION
- lệnh: (trong auto-at-ui, đặt CLAUDE_BRIDGE_TOKEN_DIR / DB local như môi trường của bạn)  CODEX_BRIDGE_ENABLED=false uv run alembic upgrade head   -- trỏ vào DB local `auto_at` (container auto-at-ui-postgres-1)
- vì sao cần: tests/test_run_routes.py::test_create_run_commits_run_audit_and_outbox_atomically dùng `Settings()` nên chạy trên DB local thật (127.0.0.1:5432), chưa có 6 cột mới. Sau khi model đổi, truy vấn `outbox_events` ném `ProgrammingError` -> POST /api/v1/runs trả 500. Baseline đã pass; đây là fail do chưa migrate, không phải lỗi code.
- mở khoá việc gì: test đó (và mọi test dùng Settings() trên DB local) pass lại; phase 4 vốn cũng phải migrate. Migration thêm cột cộng tính (default/nullable), code build cũ đang chạy trong stack vẫn chạy bình thường sau khi migrate; ngược lại code mới trên DB chưa migrate thì lỗi.
- đã làm tới đâu: migration kiểm up/down/up trên DB tạm; agent không chạm DB local.
```
Cùng lý do: image build từ code phase 1 mà DB chưa migrate sẽ lỗi ở `list_unpublished`/`get_by_idempotency_key` (đúng như plan.md đã cảnh báo "không rebuild giữa phase 1 và 3").

Lưu ý khác:
- Các test khác dùng `Settings()` trên DB local ngoài `test_run_routes` (agent_runtime, catalog_routes, generation_event_processor, reporting_routes, run_report_repository, run_repository, telemetry) đều pass: không đụng `outbox_events` trên DB thật.
- `uv run ruff check .`: chỉ còn `benchmark/vision/accuracy/run.py:292` E501 (lỗi cũ). Ruff trên 6 file đổi/tạo: `All checks passed!`.
- Không có `mypy`/typecheck được cấu hình trong repo (không chạy).

## 8. Convention
Không có `CONVENTION_ISSUE`. Theo `AGENTS.md`: domain không import infrastructure (`runs.py` chỉ thêm `datetime`), port ở `ports.py`, truy vấn có tham số, hành vi mới kèm test.

```
GRAPH_UPDATE
- graph đã cập nhật: vision-exploration (80 -> 81 file; README.md của graphs tự cập nhật)
- file mới đã đưa vào graph: migrations/versions/c7d9e1f3a5b8_outbox_claim_lease.py, tests/test_outbox_claim.py; thêm packages/contracts/src/auto_at/contracts/events.py vì repositories.py nay import `EventType` (hgraph báo drift)
- hgraph check (không --changed): exit 0, "Không có vấn đề."
- hgraph check --changed: exit 1, false positive đã biết (báo 4 file ports.py/runs.py/models.py/repositories.py "chưa thuộc graph" do tiền tố đường dẫn `auto-at-ui/` khi cây chưa commit); thật sự chưa có graph chỉ `domain/runs.py` (brief cũng báo) -> phase 2 thêm vào graph `run-dispatch` khi tạo graph đó (đề xuất: `hgraph add run-dispatch apps/control-plane/domain/runs.py`). Tôi không tạo graph mới ở phase này theo yêu cầu.
- Lưu ý: `hgraph sync vision-exploration` (không --apply) muốn BỎ models.py và cả migration mới khỏi graph (không có cạnh import tới); tôi không chạy `--apply` vì sẽ làm mất file thuộc phạm vi.
- Lưu ý: `hgraph add` sinh lại cả file `docs/graphs/vision-exploration.md` (diff lớn do định dạng/sắp xếp của tool), không sửa tay.
```
