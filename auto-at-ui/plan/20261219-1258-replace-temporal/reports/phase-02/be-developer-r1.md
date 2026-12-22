STATUS: DONE (lõi dispatch + test xanh; 1 test cũ đỏ do phase 1 đổi `domain/ports.py`, ngoài phạm vi, cần phiên chính restamp manifest ở phase 3/7; `test_vision_page_batch.py` quá chậm để chạy hết trong 530 s)

# Phase 2: Lõi dispatch (be-developer, vòng 1)

```
CONTEXT_CHECK
- conventions: AGENTS.md (đọc nguyên văn: layer một chiều, config.py là nơi duy nhất đọc env, đổi hành vi kèm test) + docs/code-standards.md (chỉ mục trỏ về AGENTS.md)
- graphs: checklist-upload, vision-exploration (config.py thuộc 5 graph; hgraph brief), plan/survey mục 0, 2b, 2d, báo cáo phase 1
- blast radius: config.py bị 197-200 file phụ thuộc (hgraph brief), nhưng chỉ cộng thêm khoá + 1 validator; run_dispatch.py là file mới, 0 file phụ thuộc (chưa ai import); tests/test_checklist_execution.py không file nào phụ thuộc
```

## 1. Impact inventory

- Database: **không đụng** (dùng cột phase 1). Không migration, không chạm DB local.
- File tạo: `apps/control-plane/infrastructure/workflows/run_dispatch.py`, `tests/test_run_dispatch.py`, `docs/graphs/run-dispatch.md` (graph mới theo phase file).
- File sửa: `apps/control-plane/config.py` (8 khoá `run_dispatch_*`, validator, `checklist_deadline_seconds` đọc khoá mới, sửa 1 comment `:158`), `tests/test_checklist_execution.py:235,239` (đổi khoá, tách 1 dòng vì E501). `docs/graphs/README.md` do `hgraph new` tự sinh.
- Không đụng: `temporal.py`, `definitions.py`, `temporal_worker.py`, `application/runs.py`, mọi file phase 1. Khoá `temporal_*` còn nguyên.
- Caller của chữ ký đổi: `checklist_deadline_seconds` giữ chữ ký; hai caller `application/checklist_execution.py:526`, `checklist_resolve.py:321` không đổi. `temporal_max_concurrent_runs` vẫn dùng ở `temporal_worker.py:225` và `tests/test_temporal_worker_concurrency.py` (phase 3 xử lý); từ nay hạn chờ của checklist theo `run_dispatch_max_concurrent_runs`, không theo khoá Temporal (phase 2-3 hai khoá có thể lệch nhau nếu ai chỉnh).
- Public contract: thêm env `RUN_DISPATCH_*` (8 khoá, mặc định giữ hành vi hôm nay: 2 / lease 60 / gia hạn 20 / poll 1,0 / deadline 1200 / backoff 1 → 30 / 3 lần). Không đổi `TestExecutionRequest/Result`, route, schema event.

## 2. Thiết kế đã làm (`run_dispatch.py`, 503 dòng)

- `classify(error)`: bảng K3. Terminal trước: `ValueError` (gồm `RunStateError`, pydantic `ValidationError`), `LookupError` (gồm `RunNotFoundError`). Rồi retryable: `RunnerUnavailableError`, `ConcurrentRunUpdateError`, SQLAlchemy `OperationalError`/`InterfaceError`/`TimeoutError` của pool, `OSError`. Lỗi lạ = terminal.
- `backoff_seconds(attempt, settings)`: `min(initial * 2^(attempt-1), maximum)`.
- `dispatch_one_attempt(settings, session_factory, event, attempt, *, lease_fence=None)`: thân `temporal.py:42-123`. Transaction 1 (riêng, commit trước): kiểm run chưa kết thúc rồi ghi activity `dispatch/running` (`metadata.attempt`). Transaction 2: `DispatchRun`, (fence), promotion (lỗi chỉ log), `RecordDeterministicResult`, activity `completed`, triage, report. Log `run.retry` từ lần 2.
- `DispatchLane(settings, session_factory, clock)`: `run_forever(stop)` chạy N vòng (mỗi vòng có `worker_id` riêng, có `uuid` theo tiến trình), `run_once(worker_id)` cho test. Mỗi bước DB là transaction ngắn trong `to_thread`; renewer là task riêng, gia hạn mỗi `lease_renew_seconds` qua `to_thread`. Vòng lặp có catch-all quanh `run_once` (log `run.dispatch.loop_failed` chỉ có tên lớp lỗi, ngủ `poll_interval`).
- Kết quả một lần thử: thành công → `complete`; retryable còn lượt và còn trong deadline → `release_for_retry(next = now + backoff, error_type)`; hết lượt/quá deadline → `fail_dispatch(runner_unavailable)`; terminal → `fail_dispatch(dispatch_rejected)`; deadline khi nhận → `fail_dispatch(dispatch_deadline_exceeded)`. Mọi nhánh `fail_dispatch` đi qua `_finish_failed`: **gọi `complete` trước** (chủ sở hữu mới được ghi), đọc lại run từ DB, run đã kết thúc thì chỉ `complete`, còn mở thì `fail_dispatch`, cả hai trong **một transaction**.
- `HttpRunCanceller(settings).cancel_run(event)`: `to_thread(HttpPlaywrightTransport(url).cancel, run_id)`; log `run.cancellation.requested`.
- `Clock` (Protocol: `now()`, `async sleep()`), `SystemClock`.

### Lệch hoặc bổ sung so với phase file (cần phiên chính biết)
1. `dispatch_one_attempt` có thêm tham số keyword `lease_fence` (phase file chỉ nêu 4 tham số). Lý do: renewer không dừng được thread đang gửi (như Temporal không heartbeat) nên chốt chặn thật là kiểm lease **trong transaction ghi kết quả**, ngay sau khi runner trả lời (`renew_lease`, chủ sở hữu theo `claimed_by`). Mất lease thì ném `LeaseLostError`, không ghi gì. Test "worker mất lease không ghi kết quả" đỏ khi bỏ fence (đã thử).
2. Tên phương thức là `cancel_run` (khớp `WorkflowStarter.cancel_run` để phase 3 nối), không phải `cancel`.
3. Mất lease giữa chừng: lane **không huỷ** lần thử; chờ thread chạy hết (trần là socket 90 s) rồi fence chặn ghi. Cách này giữ đúng trần đồng thời N. Renewer chỉ log `run.dispatch.lease_lost` rồi dừng.
4. Thêm kiểm `request.run_id == payload.run_id` (nếu không, `DispatchRun` có thể gửi request của run khác). Ném `ValueError` (terminal).
5. Run đã kết thúc khi được nhận (đã hủy trong lúc chờ): bắt ở transaction đầu, **trước** khi ghi `dispatch/running`, nên không có event `dispatch` gây hiểu nhầm.
6. `last_error` của dòng outbox chỉ được ghi khi `release_for_retry`; lần thử cuối (hết lượt) và nhánh terminal đi qua `complete` (phase 1 không có tham số `last_error`), nên `last_error` là lỗi của lần **released** gần nhất. AC 4 vẫn đúng (`RunnerUnavailableError` ở cả 3 lần). Muốn ghi cả lỗi cuối: thêm tham số tuỳ chọn vào `complete` (file phase 1, phase sau).
7. `fail_dispatch` bắt `ConcurrentRunUpdateError` (huỷ chen ngang) và đọc lại một lần trước khi ném.

## 3. Phát hiện ngoài phạm vi (cần quyết)

```
ASK_PM
- question: Thêm trạng thái "skipped" vào `_STATUSES` của `apps/control-plane/domain/activity.py:13` (file phase khác), hay chấp nhận ánh xạ tạm?
  context: Runner trả verdict `skipped` thì `ActivityEvent.create(status="skipped")` ném ValueError (domain/activity.py:213). Activity Temporal cũ chết ở đó (lỗi không retry), run kẹt `queued` mãi (lỗi có sẵn). Plan phase 2 đòi "skipped ghi đúng verdict". Tôi để verdict `skipped` trên run, còn event `completed` ghi `status="info"`, kèm comment `ponytail:` ở run_dispatch.py (trước `activities.append(... stage="completed")`), test `test_a_runner_verdict_other_than_passed_is_recorded_and_never_retried[skipped-False]` khoá hành vi này.
  blocked_on: không chặn phase 2; chỉ để bỏ ánh xạ sau này.
```

```
NOTE_CHO_PHIEN_CHINH (không phải BLOCKING của phase 2)
- tests/test_codex_bridge_benchmark.py::test_offline_manifest_provenance_and_explicit_live_boundary ĐỎ: `benchmark/vision/codex/manifest.json` có băm `apps/control-plane/domain/ports.py`, file này đã đổi ở phase 1 (không phải do phase 2; chưa ai restamp). Đã so băm tất cả 70+ nguồn trong manifest: chỉ `domain/ports.py` lệch. Phase 3 sẽ sửa `ports.py` lần nữa, nên restamp một lần sau phase 3 (hoặc phase 7). `manifest.json` không thuộc phạm vi phase 2, tôi không sửa.
- `application/` hiện đã có file import `infrastructure` từ trước (vd `application/agent_task_draft.py:35`, `authentication.py:13`, `checklist_agent_rows.py:30`); phase 2 không sửa file nào trong `application/` nên không thêm vi phạm mới.
```

## 4. Test thật

`CODEX_BRIDGE_ENABLED=false PYTHONPATH=<scratchpad> uv run pytest --basetemp=.pytest-artifacts/p2-dispatch-final -p no:cacheprovider -p pgredirect -rs -q tests/test_run_dispatch.py tests/test_checklist_execution.py`
```
104 passed, 2 warnings in 58.22s      (71 test của test_run_dispatch.py + 33 của test_checklist_execution.py; không có dòng SKIPPED)
```
Postgres fixture dùng thật (không skip): `disposable_database` qua proxy `:55800`.

Phủ (đủ mọi mục "Unit test phải viết"): đường chính (1 event `dispatch`, 1 `completed`, `attempts=1`, `published_at`); `failed/errored/skipped` ghi đúng verdict, không retry; 3 lần `RunnerUnavailableError` (`next_attempt_at` = +1 s rồi +2 s trên đồng hồ giả, chưa tới hạn thì `run_once` trả False, lần 3 `errored` + `runner_unavailable`, activity `attempt` 1,2,3, log `run.retry` chỉ ở lần 2,3); backoff chặn ở 30 s; terminal `ValueError/RunStateError/LookupError/ValidationError/RuntimeError` → 0 retry, `dispatch_rejected`, dòng outbox kết thúc; request không khớp (correlation, run_id, thiếu body); `ConcurrentRunUpdateError` retry; deadline (1 199 gửi, 1 201 không; thiếu `requested_at` lấy `created_at`; tính cả thời gian chờ slot; retry kế tiếp vượt deadline thì dừng ngay); hủy trước khi gửi (transport không gọi, `/cancel` đúng `run_id`, 5 trạng thái đã kết thúc chỉ `complete`); hủy giữa lúc gửi (kết quả muộn không ghi đè, `attempts=1`); event `dispatch/running` của lần thử thất bại còn trong DB; `ValueError` khi run `cancelled/passed/failed` chỉ `complete`, khi còn `queued` thì `dispatch_rejected`; lỗi lạ + lỗi DB từ `claim`/`complete`: lane vẫn sống và nhận event kế (kịch bản `complete` hỏng rồi lease hết hạn cũng là AC 8c: không gửi lại, không có `completed` thứ hai); gia hạn lease không bị chặn khi `cancel_run` treo (cổng 5 s thật, thua nếu chạy trên event loop); `HttpRunCanceller` gọi đúng `run_id` và URL; lease (worker chết `claimed_by='dead'` được nhận lại sau khi hết hạn; worker A mất lease không ghi kết quả); 6 event với N=2 (`peak == 2`, `active == 2` được thấy, cả 6 xong) và đối chứng N=6; `Settings` (biên 0/11/1/10, gia hạn ≥ lease/2 raise, `checklist_deadline_seconds` chỉ theo khoá mới); không `temporalio`, không `os.environ` trong `run_dispatch.py`.

Kiểm tra test có răng (đột biến, đã khôi phục từng lần, `diff` với bản gốc rỗng): (1) bỏ fence → `test_a_worker_that_lost_its_lease_writes_no_result` đỏ; (2) gọi `cancel` thẳng trên event loop → `test_the_lease_is_renewed_while_a_cancel_call_hangs` đỏ; (3) đưa `ValueError` vào bảng retryable → 19 test đỏ.

Đồng hồ giả: `FakeClock` (`jump` đổi giờ lặng lẽ, `advance` còn đánh thức sleeper). Không có `sleep` thật để chờ backoff/lease; chỉ có `until`/`drive` nhường event loop 1 ms một lần trong lúc thread DB kết thúc.

### Test của `config.py` theo `hgraph impact` (128 file, `test-baseline-files.txt`), chia 13 nhóm, mỗi lệnh dưới 540 s
| Nhóm | Kết quả |
|---|---|
| 00 | 260 passed, 13 skipped |
| 01 | 367 passed, 1 skipped |
| 02 | 331 passed, 2 xfailed |
| 03 | **1 failed**, 280 passed, 20 skipped (fail: manifest băm `domain/ports.py`, xem NOTE) |
| 04 | 178 passed, 2 skipped |
| 05 | 105 passed |
| 06 | 549 passed, 4 skipped, 2 xfailed |
| 07 | 125 passed |
| 08 | 46 passed, 1 skipped |
| 09 | 388 passed (412 s) |
| 10 (trừ page_batch) | 163 passed |
| 11 | 179 passed |
| 12 | 73 passed |
Tổng các nhóm trên: 3 044 passed, 41 skipped, 1 failed. Mọi dòng SKIPPED đều nằm trong danh sách 41 test instance của `reports/phase-01/test-baseline.md` (bridge cần container Linux, `CHECKLIST_SAMPLE_XLSX`, harness image, `RUSTFS_STRESS`, ...), không có skip nào do fixture Postgres.
- `tests/test_vision_page_batch.py` (82 test, mỗi test hàng chục giây): chạy riêng vượt 530 s hai lần (lần 1: 48 chấm pass, lần 2 chỉ `-k "restored_tabs or restore_wait"`: 22 chấm pass) rồi bị `timeout` cắt, **không có test nào fail** nhưng chưa chạy hết file. Baseline ghi nhóm chứa file này mất 8-39 phút. File chỉ gọi `Settings(_env_file=None, vision_worker_secret=...)`, không đụng khoá mới. Phiên chính/QA nên chạy cả file một lần với thời gian dài hơn.
- Mọi test `temporal_*` (`test_temporal_worker_concurrency.py`, `test_temporal_cancellation.py`, `test_telemetry.py`, `test_workflow_definitions.py`) vẫn pass vì khoá `temporal_*` còn nguyên.

Ruff: `uv run ruff check .` → `Found 1 error.` chỉ `benchmark\vision\accuracy\run.py:292:101: E501` (lỗi cũ). Không có typecheck cấu hình trong repo.

## 5. Ladder (mọi thứ mới ngoài plan)
- `Clock` + `SystemClock` trong `run_dispatch.py`: repo chưa có lớp Clock; chỗ gần nhất là tham số `now`/`sleep` rời nhau (`vision_agent_loop.py:374`, `codex_candidates.py:79`, `session_logs.py:55`). Dùng một Protocol hai phương thức để một đối tượng giả điều khiển cả `now()` lẫn `sleep()`, và test không phải truyền hai hàm.
- `LeaseLostError`, `lease_fence`: xem mục 2 (lệch 1).
- Không file/helper/dependency mới nào khác; không `pip`/dependency; `tests/test_run_dispatch.py` dùng lại `disposable_database` từ `vision_trace_fixtures` như `tests/test_outbox_claim.py`.
- Comment `ponytail:` có đúng 1 chỗ: `run_dispatch.py`, trước `activities.append(... stage="completed" ...)`, ánh xạ `skipped` → `info` (xem ASK_PM).

## 6. Diff stat (file phase 2 sửa/tạo)
```
 apps/control-plane/config.py                 | 23 +++++++++++++++++++++--
 tests/test_checklist_execution.py            |  5 +++--
 apps/control-plane/infrastructure/workflows/run_dispatch.py   (mới, 503 dòng)
 tests/test_run_dispatch.py                                    (mới, 71 test)
 docs/graphs/run-dispatch.md                                   (mới, graph)
 docs/graphs/README.md                                         (hgraph tự sinh)
```
Các file `M` còn lại trong `git status` (`domain/ports.py`, `domain/runs.py`, `models.py`, `repositories.py`, `docs/graphs/vision-exploration.md`) là của phase 1, tôi không sửa.

```
GRAPH_UPDATE
- graph đã cập nhật: run-dispatch (mới, 19 file)
- file mới đã đưa vào graph: apps/control-plane/infrastructure/workflows/run_dispatch.py (entry), tests/test_run_dispatch.py; thêm tay apps/control-plane/application/runs.py, domain/runs.py, domain/ports.py (hgraph không tự dò được import của chúng; domain/runs.py đúng đề xuất của báo cáo phase 1); đã điền 3 mục mô tả
- hgraph check (không --changed): exit 0, "12 graph, 778 file source · Không có vấn đề."
- hgraph check --changed: báo 6 file sửa (config.py, ports.py, runs.py, models.py, repositories.py, test_checklist_execution.py) "chưa thuộc graph nào" do tiền tố `auto-at-ui/` khi cây chưa commit (false positive đã biết); `hgraph which` xác nhận config.py thuộc 6 graph kể cả run-dispatch, run_dispatch.py và test_run_dispatch.py thuộc run-dispatch.
- models.py không đưa vào run-dispatch (hgraph sync báo không có cạnh import tới graph); nó vẫn ở vision-exploration.
```

Dọn dẹp: không mở tiến trình/docker nào; các `uv run pytest` đã kết thúc (`ps` không còn pytest); database tạm do fixture tự DROP.
