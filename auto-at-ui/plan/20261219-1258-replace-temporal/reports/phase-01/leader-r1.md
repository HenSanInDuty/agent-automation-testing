STATUS: PASS

# Phase 1 - review cua leader (vong 1)

VERDICT: PASS
CONVENTION: AGENTS.md (qua docs/code-standards.md), muc "Code organization rules" - khop. Domain khong import infrastructure (domain/runs.py chi them `datetime`), port o domain/ports.py, truy van co tham so, hanh vi moi kem test.
GRAPH: `hgraph check` exit 0 ("Khong co van de", 11 graph, 775 file). `hgraph check --changed` bao 4 file ports/runs/models/repositories "chua thuoc graph": false positive da biet do tien to `auto-at-ui/` cua cay chua commit (3 file da thuoc vision-exploration); that su chua co graph chi `domain/runs.py` (developer da neu, de xuat graph `run-dispatch` o phase 2). File moi (migration, tests/test_outbox_claim.py) da vao graph: co. Khoi CONTEXT_CHECK va GRAPH_UPDATE co trong bao cao developer.

## BLOCKING
Khong co.

## Kiem tra theo yeu cau

Logic claim/lease (repositories.py):
- Claim (`:593-635`) la mot cau `UPDATE ... WHERE id = (scalar subquery ... ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED)`. Dung mau `=` scalar (InitPlan chay mot lan), khong dinh bay cua `IN`/join. Dieu kien `published_at IS NULL`, lease NULL hoac `< now`, `next_attempt_at` NULL hoac `<= now`; `attempts+1`; khong dung `last_error` (dung phase file). RETURNING lay `created_at`, `attempts` dung.
- So huu: `_update_owned` (`:673`) luon `claimed_by = :worker AND published_at IS NULL`; `claimed_by` NULL khong khop, nen worker mat lease (da bi nhan lai hoac da nha) khong ghi de duoc. Toi di bo cac xen ke: A het lease, B claim, A complete/renew/release -> False; A va B cung luc: row lock tuan tu hoa, claim dung SKIP LOCKED nen B khong nhan dong A dang giu; READ COMMITTED re-check WHERE sau cho -> ket qua dung o ca hai thu tu.
- `list_unpublished` loai `event_type != 'test.run.requested.v1'` o SQL (`:571-584`), dung `EventType.TEST_RUN_REQUESTED.value` (= "test.run.requested.v1", events.py:12), khop literal trong index/migration (test so khop model voi schema da migrate). `mark_published` giu nguyen. Caller duy nhat `PublishOutbox.execute`; nhanh `start_run` cho requested thanh ma chet, phase 3 go (developer da ghi).
- `fail_dispatch` (`:470`): doi trang thai (optimistic `version`) va ghi activity event `dispatch/errored` cung mot session/transaction; idempotent khi da errored cung ma (doc lai event); errored do runner hoac ma khac -> `RunStateError`; version lech -> `ConcurrentRunUpdateError` truoc khi ghi event. Domain `TestRun.fail_dispatch` chan trang thai ket thuc va ma la. Khong co cho nao dat `RUNNING` trong code nen viec domain cho phep `running -> errored` chua gay hai.
- Layer mot chieu: domain/runs.py khong import infrastructure; ports.py chi import `ClaimedRunEvent` tu domain; `WorkflowStarter` khong dung.
- Migration: `down_revision = e2a4c6d8f0b1`, `alembic heads` = 1 (theo bao cao developer; phien chinh da upgrade DB local). 6 cot deu default hang hoac nullable -> metadata-only tren PG 17; `CREATE INDEX` thuong hop ly o 2485 dong (comment ghi ro). `downgrade` bo index roi 6 cot dung thu tu. Backfill khong can. Index mot phan khop model. EXPLAIN 12 000 dong dung index (test).
- Public contract: khong doi chu ky ham cu; `list_unpublished` doi hanh vi co chu y (da neu trong phase file). Them phuong thuc vao Protocol: chi `SqlAlchemy*` implement; fake `InMemoryOutbox` o test_outbox_publishing.py la Protocol cau truc, khong vo.
- Pham vi file: dung danh sach. `docs/graphs/README.md` (1 dong: 78->81 file, ngay) va `docs/graphs/vision-exploration.md` la he qua hop le cua `hgraph add`: so sanh theo tap dong, phan them chi gom 3 file moi (migration, tests/test_outbox_claim.py, events.py do `repositories.py` nay import `EventType`), danh so lai node `nNN`, va cac cot caller/callee cua vai dong bang duoc tool tinh lai; khong co sua tay. Diff lon (415 dong) la do danh so lai node. Khong ngoai pham vi.

## Bon dieu lech phase-file (chap nhan duoc cho phase 2)
1. `fail_dispatch(run, reason_code, now)` them `now`: chap nhan, nhat quan voi cac ham khac nhan `now`, can cho `occurred_at` va dong ho gia. Phase 2 truyen dong ho cua worker.
2. `renew_lease/complete/release_for_retry` tra `bool`: chap nhan, can thiet de phat hien mat lease. Dieu kien cho phase 2: False phai dan toi hanh vi ro (dung gia han, khong ghi tiep, rollback `fail_dispatch` neu `complete` tra False cung transaction); nen thanh AC cua phase 2.
3. So `claimed_by` khong kiem han lease: chap nhan. Lease het han ma chua ai nhan thi chu cu van hoan tat duoc; an toan vi claim cua worker khac doi `claimed_by` nguyen tu (da xet xen ke o tren) va test `test_an_expired_lease_nobody_took_stays_renewable_by_its_owner` ghi nhan hanh vi. Khong can them `lease_expires_at > now`.
4. `worker_id` khac nhau moi task: chap nhan, nhung day la rang buoc an ma sai la am tham (hai task cung id ghi de nhau). Phase 2 nen sinh id kem uuid cho moi lan claim va co mot test danh vao dung cho nay.
Ngoai ra developer ghi nhan dung: phase 2 phai doc trang thai run truoc (run da ket thuc do runner thi chi `complete`, vi `fail_dispatch` se nem `RunStateError`); `claim_next_run_event` phai commit ngay.

## Over-engineering (dinh dang ponytail-review)
Khong co `delete:`, `yagni:`, `stdlib:`, `native:`; khong co dependency moi. Ghi chu `shrink:`:
- apps/control-plane/infrastructure/persistence/repositories.py:L682: shrink: `_to_domain(model: Any)` nhan ca model ORM lan Row, mat kieu. Co the dung `Protocol` nho; khong dang chan, va doi mot ban sao dung `OutboxEvent` ba cho thanh mot la loi rong.
- apps/control-plane/infrastructure/persistence/repositories.py:L661: shrink: guard `isidentifier()` trong `release_for_retry` la phong thu ADR-051 (khong de thong diep lot vao `last_error`); dang giu, vi khong co no caller truyen `str(exc)` la ro thong tin. Ghi nhan, khong doi.
- tests/test_outbox_claim.py: shrink: 702 dong/39 test; phan lon phu dung tieu chi phase file (co test co rang: bo `skip_locked` lam hai test dong thoi fail). Khong cat.
Ngoai diff / goi y: docstring model va comment nhac "ADR-053" nhung ADR-053 chua ton tai (docs/adr dung o 052; plan de phase 6 viet). Can chac phase 6 tao, keo comment treo.

## OPTIONAL
- `ruff format --check` bao 18 file (gom models.py, repositories.py, test_outbox_claim.py) can format lai, nhung ban HEAD cua models.py/repositories.py cung khong qua format, nen day la no co san; `ruff check` moi la chuan cua repo.

## EVIDENCE
- `CODEX_BRIDGE_ENABLED=false PYTHONPATH=<scratchpad> uv run pytest --basetemp=.pytest-artifacts/p1-leader -p no:cacheprovider -p pgredirect -rs -q tests/test_outbox_claim.py` -> `39 passed, 8 warnings in 52.48s` (khong co dong SKIPPED; skipped = 0).
- `uv run ruff check .` -> `Found 1 error.` chi `benchmark/vision/accuracy/run.py:292` E501 (loi cu, dung nhu phase file).
- `hgraph check` -> "Khong co van de", exit 0. `hgraph check --changed` -> 4 uncovered (false positive tien to, xem GRAPH).
- `git status --short`: 4 file `M` dung pham vi + 2 graph + 2 file moi + thu muc plan; khong file la.
- Khong chay lai cac nhom test khac: dua vao bang cua developer va `tests/test_run_routes.py` pass do phien chinh da xac nhan.
