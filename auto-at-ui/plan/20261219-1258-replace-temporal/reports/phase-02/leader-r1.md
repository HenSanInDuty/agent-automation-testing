STATUS: PASS

# Review phase 2 (leader, vong 1): loi dispatch

VERDICT: PASS
CONVENTION: AGENTS.md (layer mot chieu, config.py la noi duy nhat doc env, doi hanh vi kem test) + docs/code-standards.md (chi muc tro ve AGENTS.md) - khop. run_dispatch.py nhan Settings, khong os.environ (grep rong), khong temporalio; application/ khong bi sua. Log theo ADR-051: log_event, chi type(error).__name__ (run_dispatch.py:302,369,386,405); test test_an_error_log_carries_the_class_only_never_the_message.
GRAPH: hgraph check exit 0 ("12 graph, 778 file source - Khong co van de."). File moi da vao graph: co (run_dispatch.py la entry, tests/test_run_dispatch.py; docs/graphs/run-dispatch.md + README tu sinh). Developer co CONTEXT_CHECK va GRAPH_UPDATE.

BLOCKING: khong co.

## Checklist theo thu tu yeu cau

1. Phan loai loi (K3) - dung.
   - run_dispatch.py:66-85: ValueError (gom RunStateError, pydantic ValidationError) va LookupError xet truoc, thanh terminal. RunnerUnavailableError, ConcurrentRunUpdateError, OperationalError, InterfaceError, pool TimeoutError, OSError la retryable. Loi la la terminal. Da xac minh: RunnerUnavailableError va ConcurrentRunUpdateError ke thua RuntimeError (runners.py:23, repositories.py:387), khong roi vao ho terminal.
   - Verdict failed/errored/skipped cua runner khong di qua bang loi (duong thanh cong); test tham so hoa khang dinh attempts=1.
   - Truoc fail_dispatch doc lai run tu DB: _finish_failed (:456-486) goi complete truoc (chi chu lease moi di tiep), _load_run, run da ket thuc (TERMINAL_STATUSES gom ca skipped, domain/runs.py:30) thi chi complete; cung mot transaction. Phan biet bang trang thai run, khong bang thong diep loi.
2. Mang dong bo va lease - dung.
   - Gui: asyncio.to_thread(partial(dispatch_one_attempt...)) (:329-338); cancel: to_thread(HttpPlaywrightTransport.cancel) (:255); renewer la task rieng, moi lan gia han qua to_thread (:398). Test test_the_lease_is_renewed_while_a_cancel_call_hangs dung cong 5 s that nen do neu cancel chay tren event loop.
   - renew_lease false: renewer chi log roi dung (:408-415). Developer khong huy thread (khong huy duoc) ma chan ghi bang lease_fence chay ngay sau khi runner tra loi, trong transaction ghi ket qua (:184-185), nem LeaseLostError (khong ghi gi, rollback). Phu hop rui ro ghi o phase file ("moi ghi ket qua deu kiem lease"). renew_lease la UPDATE co WHERE claimed_by = worker, giu khoa hang den commit nen claim cua worker khac khong chen giua luc ghi.
   - complete/release deu qua _update_owned (kiem claimed_by, published_at IS NULL), tra bool; false thi log run.dispatch.lease_lost va bo ket qua. Idempotent.
3. Activity event, deadline, backoff - dung.
   - dispatch/running + metadata.attempt o transaction rieng, commit truoc (:157-174), tach khoi transaction ghi ket qua (:175). Test test_the_activity_event_of_a_failed_attempt_stays_in_the_database.
   - Deadline tu requested_at, thieu hoac khong parse duoc thi created_at cua dong outbox (:417-419); kiem luc nhan (:321, tinh ca thoi gian cho slot) va truoc khi hen retry (:377: now + delay > deadline thi fail_dispatch(runner_unavailable)). Backoff min(initial*2^(n-1), max) co chan (:88-91). Test bien 1 199/1 201 s.
4. Catch-all - dung. _loop (:290-306) boc run_once bang except Exception, log run.dispatch.loop_failed (chi ten lop), ngu poll_interval. Loi complete/claim lam event nam lai voi lease, het han thi nhan lai; lan nhan lai thay run da ket thuc nen chi complete (AC 8c). claim_next_run_event chay trong transactional_session nen commit ngay (:423-427). Renewer cung co catch-all (:399-407).
5. Layer - dung (xem CONVENTION). Cach run_dispatch.py import application.runs giong temporal.py hien co.
6. Hai lech cua developer:
   - (a) last_error: chap nhan duoc, khong lam AC 4 hong. Lan released 1 va 2 ghi last_error='RunnerUnavailableError' qua release_for_retry (repositories.py:655-671); complete khong dung last_error (docstring :646-651, co test o phase 1), nen sau lan 3 van la RunnerUnavailableError voi attempts=3 (dung doan AC 4). Cho last_error thieu la cac nhanh chua tung release (terminal, lan thu dau da het luot, qua deadline luc nhan): AC 5 va 6 khong doi last_error. Khong can cho phep dung them file nao. Neu sau nay muon ghi loi cuoi: them tham so tuy chon last_error vao complete cua repositories.py/ports.py (file phase 1) va truyen tu _finish_failed.
   - (b) skipped thanh activity info (:208-218): chap nhan. domain/activity.py:13 _STATUSES khong co skipped nen ActivityEvent.create se nem ValueError; Temporal cu chet dung cho do (run ket queued), mapping tam giu verdict skipped tren run va co comment ponytail: neu ro dieu kien go. Khong doi contract, co test khoa hanh vi. Quyet dinh co sua domain/activity.py hay khong la cua user (xem ben duoi), khong chan phase 2.
   - (c) lease_fence keyword, mac dinh None: chu ky 4 tham so cua phase file van goi duoc; can thiet cho rui ro "moi ghi ket qua kiem lease". Chap nhan.
7. Ponytail-review (diff phase 2):
   - Khong co delete:/yagni:/stdlib:/native:; khong dependency moi ngoai plan.
   - run_dispatch.py:L98-109: shrink: Clock Protocol + SystemClock. Plan bat buoc "nhan Clock de test dong ho gia"; giu nguyen. Khong phai loi.
   - run_dispatch.py:L463-486: shrink: vong retry hai lan o _finish_failed bat ConcurrentRunUpdateError (cancel chen ngang). Hop ly, co test. Khong phai loi.
8. Test - du moi muc "Unit test phai viet" (doi chieu ten test voi tung gach dau dong: duong chinh; failed/errored/skipped khong retry; 3 lan RunnerUnavailableError voi 1 s roi 2 s, attempt 1-3, log run.retry; backoff chan 30 s; ValueError/RunStateError/LookupError/ValidationError 0 retry + dispatch_rejected; ConcurrentRunUpdateError retry; deadline gom cho slot va retry vuot deadline; huy truoc/giua; event dispatch/running con lai; ValueError khi run da ket thuc vs queued; loi la va loi DB o claim/complete; renew khi cancel treo; HttpRunCanceller dung run_id; lease worker chet va worker A tinh lai; 6 event N=2 cong doi chung N=6; bien Settings). Dung Postgres that (disposable_database), dong ho gia, assert that (trang thai run, hang outbox, activity event, log), khong assert rong. Kiem dot bien cua developer (bo fence, cancel tren loop, dua ValueError vao retryable) co trong bao cao; toi khong chay lai dot bien (chi doc).
9. Lint/type/build - ruff chi con loi cu; hgraph sach (xem EVIDENCE). Repo khong cau hinh typecheck.
10. Scope - diff phase 2 gom dung: run_dispatch.py, config.py, tests/test_run_dispatch.py, tests/test_checklist_execution.py, docs/graphs/run-dispatch.md, docs/graphs/README.md. Khong dung temporal.py, definitions.py, temporal_worker.py, application/runs.py, file phase 1. Phan cay ban con lai (ports.py, domain/runs.py, models.py, repositories.py, vision-exploration.md, migration, test_outbox_claim.py, test_qa_p01_outbox_claim.py) thuoc phase 1.
    - config.py: 8 khoa run_dispatch_* voi mac dinh va bien dung phase file (2/1..10, 60/10..600, 20, 1.0/0.1..60, 1200/1..7200, 1, 30, 3/1..10); validator renew*2 >= lease raise; checklist_deadline_seconds doc khoa moi; khoa temporal_* con nguyen. Sua them mot comment o config.py:159 (doi ten khoa), vo hai (plan phase 5 von dinh sua dong nay, phase 2 lam som). Hai caller cua checklist_deadline_seconds (checklist_execution.py:526, checklist_resolve.py:321) khong doi chu ky. Giua phase 2 va 3 han cho checklist theo khoa moi trong khi temporal_worker.py:225 con dung khoa cu: lech chi khi ai chinh mot trong hai, plan da chu y va developer da ghi.
    - Public contract: them env RUN_DISPATCH_* (da neu), khong doi route/schema event/TestExecutionRequest. Summary cua activity dispatch doi chu ("The run dispatcher sent the browser run."), grep khong thay test hay UI nao bam chu cu.
11. Database - phase nay khong dung schema.

## OPTIONAL (khong chan)
- run_dispatch.py:329,284,398: moi buoc dung executor mac dinh cua asyncio (min(32, cpu+4) thread). Khi run_dispatch_max_concurrent_runs lon (toi da 10) tren may it nhan, N thread gui (toi 90 s) co the chiem het pool va renewer cua vong khac phai xep hang, lease het han du worker con song; o N=2 mac dinh khong xay ra. Khi noi vao process o phase 3 (nhieu lane cung dung to_thread), can nhac ThreadPoolExecutor rieng co 2N+2 cho lane nay.
- run_dispatch.py:72: OSError lam retryable kha rong, vi du FileNotFoundError khi doc artifact (runners.py:128,212) se gui lai mot run da chay xong. Temporal cu retry moi loi tru ValueError nen khong te hon truoc; K3 noi "loi DB/mang". Chi ghi nhan.
- last_error chi co o dong tung duoc release_for_retry (xem 6a); ghi ten lop loi cuoi o cac nhanh ket thuc la viec tuy chon cho phase sau.

## NEEDS_USER_INPUT (khong chan phase 2)
```
NEEDS_USER_INPUT
- cau hoi: anh xa verdict `skipped` -> activity status `info` (run_dispatch.py:208-218) giu tam, hay them `skipped` vao `_STATUSES` cua apps/control-plane/domain/activity.py:13 (file ngoai pham vi plan)?
- boi canh: runner tra `skipped` thi ActivityEvent.create(status="skipped") nem ValueError; Temporal cu chet o do va run ket `queued` (loi co san). Giu mapping thi dashboard thay event completed/info kem verdict `skipped` tren run.
- mac dinh neu khong tra loi: giu anh xa `info` (comment `ponytail:` ghi ro cach go).
```

## Ghi chu da biet (khong tinh loi phase 2)
- tests/test_codex_bridge_benchmark.py:41 do do manifest bam domain/ports.py lech tu phase 1; restamp sau phase 3. tests/test_vision_page_batch.py qua cham, de phase 7.

## EVIDENCE
```
$ CODEX_BRIDGE_ENABLED=false PYTHONPATH=<scratchpad> uv run pytest --basetemp=.pytest-artifacts/leader-p2-r1 -p no:cacheprovider -p pgredirect -rs -q tests/test_run_dispatch.py tests/test_checklist_execution.py
104 passed, 2 warnings in 58.00s      (khong co dong SKIPPED; 2 warning la PytestCollectionWarning cua TestCaseModel/TestRunModel, co san)

$ uv run ruff check .
Found 1 error.       (chi benchmark/vision/accuracy/run.py:292 E501, loi cu)   exit 1 do loi cu

$ hgraph check
hgraph check - 12 graph, 778 file source
Khong co van de.      exit 0

$ grep "import os|os.environ|temporalio" run_dispatch.py   -> khong co ket qua
```
Khong NEEDS_PERMISSION: Postgres fixture hoat dong qua proxy, khong test nao skip. Khong mo tien trinh hay container nao; thu muc .pytest-artifacts/leader-p2-r1 la basetemp cua lan chay.
(Ghi chu: bao cao viet khong dau vi stdin cua python tren may nay khong nhan UTF-8; noi dung khong doi.)
