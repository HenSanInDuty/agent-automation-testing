STATUS: DONE

CONTEXT_CHECK
- conventions: docs/code-standards.md (qua brief), AGENTS.md, ADR 049; docs/api-conventions.md khong co trong brief
- graphs: vision-exploration (temporal_worker.py); checklist_* chua thuoc graph nao
- blast radius: 9 file bi phu thuoc (checklist_execution.py), tu hgraph brief

## Database: khong dung
Khong doi schema/migration. Khoa phien agent la chuoi trong cot `idempotency_key` String(200); `checklist-agent:{uuid}:{row}:a{n}` ngan hon nhieu.

## Goi 2
- `apps/control-plane/config.py`: `temporal_max_concurrent_runs: int = Field(default=2, ge=1, le=10)`.
- `infrastructure/workflows/temporal_worker.py`: ham moi `build_worker(client, settings)`; mot gia tri vao ca `ThreadPoolExecutor(max_workers=n)` va `Worker(max_concurrent_activities=n)`; `main()` goi `build_worker(...).run()`. Chu ky `Worker.max_concurrent_activities` da kiem trong temporalio 1.30.0 (uv.lock). Mac dinh van 2 run dong thoi.
- `.env.example`: `TEMPORAL_MAX_CONCURRENT_RUNS=2`.
- Test moi `tests/test_temporal_worker_concurrency.py` (3 test, 4 ca): mac dinh 2/2; 4 vao ca hai; bien 0 va 11 bi tu choi.

## Goi 3
- `application/checklist_execution.py` (start_runs, nhanh `only_failed_batches`): chi 409 `no_failed_batches` khi khong co lo loi VA khong co o agent `error` (o thuoc dong `row_class == agent`). Dong agent van khong bao gio pass/fail, khong cong vao so dat.
- `application/checklist_agent_rows.py`: `session_key(approval, row, attempt=1)` (attempt 1 giu khoa cu, n>1 them `:a{n}`); `AgentRows._next_key` tim lan thu moi nhat; phien moi nhat o `unavailable|cancelled` thi gui lai bang khoa lan sau; `completed`/dang chay thi dung lai phien do. `submit` dung `_next_key` thay khoa co dinh. Idempotent mot lan bam: `POST /runs` cung `Idempotency-Key` tra `_replay` truoc khi toi submit nen khong tao phien thu hai (co test). Khong co hai phien dong thoi: chi gui lai khi phien truoc da ket thuc, va checklist `running` bi chan o `start_runs`.
- Hanh vi di kem co chu y: mot lan chay day du (khong chi lo loi) cung gui lai phien da `unavailable|cancelled` (cung logic o submit). Phien da `completed` khong bao gio gui lai.

## Test cu da sua (ghim hanh vi da doi co chu y)
- `tests/test_checklist_phase9_qa.py::test_q1_...` (cu: `never_resubmits`, ghim 409 + khong phien moi): doi thanh `..._resubmits_an_unavailable_agent_row_under_a_new_key` — truoc sua: 409 no_failed_batches; sau sua: 202, `batches_created=0`, dung 1 phien moi khoa `...:{row}:a2`, o cu duoc thay (`session_id` moi, `not_run/agent_queued`), o hoan tat khong doi, replay cung key khong them phien, chay day du sau khi phien moi lai `unavailable` tao `a3`.
- Them `test_q1b_..._still_refused_when_nothing_failed`: moi o dat/agent hoan tat -> van 409, khong phien moi.
- Khong test cu nao khac phai doi.

## Test (output that; postgres:17-alpine tam `fcp-pg` + container `fcp-pytest` image auto-at-ui-control-plane, DB that)
Chay tu cwd scratch (`/tmp/cwd` co symlink alembic.ini + migrations) vi `.env` o repo root lam Settings() loi trong container.
```
nhom A: test_temporal_worker_concurrency, test_temporal_cancellation, test_checklist_runs_routes, _upload, _phase9_qa, _agent_rows, _phase6_qa
201 passed, 11 warnings in 128.67s
nhom B: moi test_checklist_*.py con lai (gom test_checklist_bridge.py)
1 failed, 788 passed, 4 skipped, 2 xfailed in 255.16s
FAILED test_checklist_bridge.py::test_a_real_claude_process_returns_a_checklist_answer_without_the_vision_log_fields  (da biet tu phase 9, can tien trinh claude that)
SKIPPED: 3 x test_checklist_fixture.py (node khong co trong container), 1 x test_checklist_xlsx.py (CHECKLIST_SAMPLE_XLSX) -> 0 skip do DB
```
(Lan chay dau, truoc khi dua cwd scratch, `test_the_snapshot_migration_goes_down_and_up_again` loi vi alembic.ini tuong doi; da pass o nhom A.)
Ruff: `Found 11 errors` = dung 11 loi san co (run.py:292 + 10 dump_xlsx.py); mot loi E501 moi toi gay ra da sua.

## Don
`fcp-pytest`, `fcp-pg` da `docker rm -f` (`docker ps -a --filter name=fcp-` = 0). Khong dung/restart stack, khong commit, khong them dependency.

GRAPH_UPDATE
- graph da cap nhat: khong can — khong them/xoa file san pham, khong doi import (chi them ham trong temporal_worker.py; file test moi khong thuoc graph)
- file moi: tests/test_temporal_worker_concurrency.py (khong dua vao graph)
- hgraph check --changed: exit 1, chi `uncovered-changed` (file checklist chua co graph + file tracked sua chua commit, gom temporal_worker.py - false positive da biet); khong drift/stale.
