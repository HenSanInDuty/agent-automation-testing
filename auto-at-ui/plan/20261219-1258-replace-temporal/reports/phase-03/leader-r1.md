STATUS: PASS

# Review phase 3 (leader, vong 1)

VERDICT: PASS
CONVENTION: AGENTS.md (docs/code-standards.md tro ve AGENTS.md) - khop: layer mot chieu (application/runs.py chi import domain.ports; RunCanceller nam o domain), config.py la noi doc env (temporal_worker.py chi doc settings.run_dispatch_*), doi hanh vi kem test.
GRAPH: `hgraph check` (khong --changed) -> "12 graph, 775 file source / Khong co van de", exit=0. File nguon moi cua phase 3: khong co. temporal.py da roi khoi checklist-upload; definitions.py chua tung thuoc graph nao.

BLOCKING: khong co.

OPTIONAL (khong chan):
- tests/test_outbox_publishing.py: hai test voi DB that (repository va mot vong publish_forever) co phan chong cheo; giu duoc vi test thu hai phu `publish_forever` that khong client.
- apps/control-plane/infrastructure/workflows/temporal_worker.py:main: khong bat SIGTERM rieng (nhu truoc); lease 60 s tra event cho lane sau. Dung voi ghi chu cua developer.

## Doi chieu 6 trong tam

1. Event requested/cancelled.
   - repositories.py:571-584 `list_unpublished` loai `test.run.requested.v1` (phase 1); runs.py:444-451 chi con nhanh cancelled -> `canceller.cancel_run`, event requested neu lot vao di xuong `else: continue`, khong `mark_published`. `publish_forever` chi goi `PublishOutbox` + `publish_vision_once` (chi nhan phien vision v4), khong co duong nao khac danh dau requested.
   - cancel goi dung `run_id`: run_dispatch.py:244-255 lay `event.payload["run_id"]`, test_temporal_cancellation.py + test_outbox_publishing.py kiem `run-1`/`run-2`/`run-7`.
   - Cac loai event khac (triage/generation/report/vision/checklist) giu nguyen nhanh, chi doi ten tham so thu hai (van o vi tri thu hai, moi noi goi theo vi tri).
   - Bo `sorted` an toan: sorted chi de dua requested len truoc cancelled. Gio cancelled co the di truoc khi lane nhan requested; `dispatch_one_attempt` (run_dispatch.py:157-161) nem ValueError khi run da terminal -> phan loai TERMINAL -> `_finish_failed` chi `complete` event, khong de run cancelled bi ghi de (run_dispatch.py:~410 docstring). Khong gui gi sang runner.
2. `main()` (temporal_worker.py:215-233): tao 4 task (lane.run_forever(stop), publish_forever, expire_artifacts_forever, expire_vision_debug_evidence_forever), `gather`, `finally` -> `stop.set()`, huy ca 4, `gather(return_exceptions=True)`. Moi task tu mo session: lane nhan `create_session_factory` rieng, publish_forever tu tao factory, `transactional_session` mot lan moi vong. Loi mot vong khong giet vong sau: publish_forever co `except Exception` + sleep (test moi `test_a_failed_outbox_round_does_not_stop_the_next_round`), lane `_loop` co `except Exception` (run_dispatch.py:290-306). Test `main()` voi lane gia: khoi dong dung 4 task, huy ca 4, `stop` duoc set.
3. grep `temporalio|temporal_address|TemporalWorkflowStarter|settings.temporal_|WorkflowStarter|start_run` trong apps/tests/scripts (*.py): chi con `config.py:177` (khai bao, phase 4 xoa) va `tests/test_run_dispatch.py:1102` (assert vang temporalio, phase 2); `start_runs` cua checklist la ten khac. Khong settings.temporal_* trong apps. Pham vi: `git status` = 26 muc, deu thuoc danh sach phase 3 hoac phase 1-2 (test_checklist_execution.py la cua phase 2); config.py, compose, pyproject, uv.lock khong bi phase 3 sua (khong thay compose/pyproject/uv.lock trong status).
4. Test. Viet lai co rang: requested tren repository that giu `published_at IS NULL`, cancelled/triage duoc danh dau; mot vong `publish_forever` that (khong client, khong khoa temporal_*) cancel qua HttpPlaywrightTransport gia dung `run-2`; developer bao dot bien (them nhanh requested vao PublishOutbox) lam 3 test do. Ha do phu: cac test cu cua Worker/ThreadPoolExecutor/WorkflowAlreadyStartedError/thu tu requested-truoc-cancelled mat cung voi code bi xoa; tran dong thoi thuc (peak==2, doi chung 6) da co o test_run_dispatch.py (phase 2), test moi kiem so vong claim = `run_dispatch_max_concurrent_runs` (1,4,10, mac dinh 2) va bien 0/11. Chap nhan duoc.
5. Graph. checklist-upload.md/vision-exploration.md: `git diff --ignore-cr-at-eol` van 419/430 dong, nhung do la hgraph sinh lai so thu tu node mermaid (xoa n29 temporal.py doi chieu so cac node sau) va bang phu thuoc (sap xep lai ten file, them file phase 1) - hop le, khong phai noise do tay. Phan chu viet tay chi vai dong: bo `temporal.py` khoi muc "Ngoai graph" va doi `TEMPORAL_MAX_CONCURRENT_RUNS` -> `RUN_DISPATCH_MAX_CONCURRENT_RUNS` (checklist-upload.md:317-318); so dong `temporal_worker.py:114-130`, `:80`, `:183-212` (vision-exploration.md:233,242) doi chieu voi file that: VisionEventProcessor o dong 114, publish_vision_once o 130, publish_forever o 80, expire_vision_debug_evidence_forever o 183: dung. run-dispatch.md:67,87 cap nhat dung. Khong mat thong tin; dong ket thuc file khong doi (diff stat khong doi khi bo qua CR).
6. Ponytail tren diff phase 3: khong delete:/yagni:/stdlib:/native:, khong dependency moi, khong helper/lop moi; phep `sorted` va `build_worker`/ThreadPoolExecutor bi xoa (giam). `stop = asyncio.Event()` can cho `DispatchLane.run_forever(stop)`. shrink: khong co ghi chu.

## EVIDENCE
```
$ hgraph check   (trong auto-at-ui/)
hgraph check - 12 graph, 775 file source
Khong co van de.      exit=0

$ CODEX_BRIDGE_ENABLED=false PYTHONPATH=<scratchpad>/pgplug uv run pytest --basetemp=.pytest-artifacts/p3-leader-1 -p no:cacheprovider -p pgredirect -rs -q tests/test_outbox_publishing.py tests/test_checklist_analyzer.py tests/test_telemetry.py tests/test_temporal_cancellation.py tests/test_temporal_worker_concurrency.py tests/test_artifact_retention.py
64 passed in 6.07s     (khong dong SKIPPED)

$ uv run ruff check .
Found 1 error.   (benchmark/vision/accuracy/run.py:292 E501 - loi cu)
```
Khong chay lai nhom lon (vision_agent_loop, vision_live_persistence, checklist_agent_rows...): developer bao 420 passed skipped=0 trong 505 s; cac file do khong bi diff phase 3 cham toi. Khong tien trinh nao do toi mo con chay.
