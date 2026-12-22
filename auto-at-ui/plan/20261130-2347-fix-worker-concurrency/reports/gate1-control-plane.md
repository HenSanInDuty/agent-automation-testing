STATUS: DONE

# Gate 1 — F-W1 phía control-plane (chỉ điều tra, không sửa code sản phẩm)

CONTEXT_CHECK
- conventions: docs/code-standards.md (brief), AGENTS.md, ADR 049 (resolve/score, dòng 29-30, 66-71, 97-106). `docs/api-conventions.md` không có trong brief.
- graphs: vision-exploration (temporal_worker.py); `checklist_execution.py`, `checklist_resolve.py`, `checklist_renderer.py`, `checklist_repository.py` chưa thuộc graph nào.
- blast radius: hgraph brief cho temporal_worker.py/checklist_execution.py: 9 file phụ thuộc (checklist_runs.py, checklist_agent_rows.py, checklist_export.py, dependencies/checklists.py, 5 test); checklist_resolve.py: 0 file phụ thuộc theo hgraph (nhưng grep thấy `routes/checklist_resolve.py`, `dependencies/checklists.py` gọi trực tiếp).

Dữ liệu: DB local (SELECT), checklist QA `b4f2e6b1-9789-42f3-835a-198b45512320` (state `resolved`, `resolved_plan_hash=15e0c8af...`, 66 run resolve, 0 `checklist_results`). Không tạo run mới.

## Kết luận tóm tắt

| | Kết luận |
|---|---|
| a | Giới hạn 2 CÓ thật và đang giữ: tối đa 2 run đồng thời từ control-plane (đo 102 run/24 h: max đồng thời = 2). "10-12 run gửi cùng lúc" là 10-12 run được TẠO cùng lúc, không phải gửi cùng lúc. Nhưng giới hạn là ngầm (`ThreadPoolExecutor(max_workers=2)`), không phải cấu hình; phiên `agent_loop` đi đường khác và KHÔNG tính vào. Lỗi 65 s xảy ra cả khi chỉ 2 run đồng thời, tức nguyên nhân nằm phía worker (phần fe-developer). |
| b | Đúng thiết kế (idempotency) nhưng thiếu đường thoát khi lô hỏng do hạ tầng: coi là lỗ hổng chức năng, không phải lỗi của lệnh gọi lần 2. |
| c | Lỗi thật: retry chỉ nhìn ô có `test_name`; dòng agent không có. Cộng thêm khoá phiên agent cố định nên gửi lại cũng trả về phiên `unavailable` cũ. |
| d | Run bị kill 65 s được ghi `errored` (không bao giờ `failed`/`fail`), nên không bị chấm nhầm là assertion fail; nhưng control-plane bỏ qua `policy_blocked`/`policy_reason`, nên ô chỉ hiện `run_errored`/`resolve_missing`, không phân biệt hạ tầng và lỗi khác. |

## a. Giới hạn đồng thời

1. Triệu chứng. Plan (plan.md:33,121) nói tối đa 2 run đồng thời "giới hạn sẵn có". QA phase 10 (qa-r1.md:22-23, qa-r1.md.log:18-19) thấy 12-22 run hỏng khi "chạy đồng thời". DB, 10 run resolve tạo 15:53:20 (một lô QA): `activity_events` stage `dispatch` rơi theo cặp 15:55:32 x2, 15:55:58 x2, 15:56:14 x2, 15:56:36/38, ...; run đầu `37214e42` dispatch 15:54:26, completed 15:55:32 = 66 s, `result.runner_metadata.policy_reason="Browser run exceeded 65000ms."`, `policy_blocked=true`. Truy vấn tự-nối trên 102 run 24 h: `maxconc = 2`. Khoảng 66 s giữa tạo run (15:53:20) và dispatch đầu (15:54:26) không giải thích được từ DB (`outbox_events` không có cột `created_at`); log `temporal-worker` 24 h chỉ còn lỗi kết nối DNS/refused lúc 16:07-16:47 (worker khởi động lại), không còn log QA.
2. Tái hiện ngắn nhất: đọc `temporal_worker.py:206-212` + truy vấn khoảng dispatch/completed ở trên. Không cần chạy lại.
3. Mong đợi vs thực tế. Mong đợi: "2 run đồng thời" là giới hạn có chủ đích, áp cho mọi run kể cả resolve/score. Thực tế: đúng với run đi qua workflow `TestRunWorkflow` (resolve và score đều qua `CreateRun` -> outbox -> `TemporalWorkflowStarter.start_run`, `temporal.py:131-157`), nhưng (i) giới hạn chỉ là kích cỡ pool, (ii) phiên `agent_loop` không nằm trong đó.
4. Root cause:
   - `infrastructure/workflows/temporal_worker.py:211` `ThreadPoolExecutor(max_workers=2)` là cơ chế duy nhất. `Worker(...)` (dòng 206-212) không đặt `max_concurrent_activities` (mặc định 100 trong temporalio 1.30, `worker/_worker.py:116`), SDK chỉ cảnh báo khi `max_workers < max_concurrent_activities` (`_worker.py:992-1004`). Hệ quả: Temporal giao tới 100 activity, chỉ 2 chạy, phần còn lại xếp hàng trong executor; đồng hồ `start_to_close_timeout` 600 s (`definitions.py:42`, `config.py:172`) chạy từ lúc worker nhận task, tức tính cả thời gian xếp hàng. Rủi ro đã ghi ở plan.md:224 (hạn 600 s, sheet 196 dòng ~100 run); `checklist_run_deadline_seconds=600` (`config.py:158`) tính từ lúc tạo run (`checklist_execution.py:~190`, `checklist_resolve.py:~120`) nên lô cuối bị chốt `run_timeout`/`resolve_missing` dù chưa tới lượt. Chưa đo trên 100 run; lập luận từ cấu hình, chưa có lần chạy tái hiện.
   - Phiên agent: `vision_publisher.py:32-51` chạy tuần tự trong vòng `publish_forever` (`temporal_worker.py:71-135`), gọi `HttpVisualWorker` tới cùng `playwright_worker_url` (`vision_publisher.py:27`); không dùng pool 2 luồng và không có semaphore dùng chung. Vậy tối đa 2 run check + 1 phiên agent (hoặc hơn nếu vision_events xử lý song song) cùng lúc trên một worker 1 GiB / shm 64 MiB: khớp phase 9 OBS-3 (`session_open` `browserType.launch` lỗi -> `unavailable`). Control-plane không thể chặn điều này hôm nay vì không biết số browser đang mở của worker.
   - Phát hiện kèm: `runners.py:31` `timeout_seconds=90` (HTTP) > 65 s kill của worker, nên timeout HTTP không bao giờ xảy ra trước kill; kill trả 200 `errored` nên workflow không retry (`definitions.py:50-52` chỉ retry exception).
5. Vì sao bây giờ: `max_workers=2` có từ `97c88c26` (2026-07-24), chưa đổi. Phase checklist (chưa commit: `checklist_*.py` là `??`, `temporal.py`/`temporal_worker.py` có sửa uncommitted nhưng không đụng dòng 211) đưa tải 10-22 run/lô vào, lần đầu làm lộ giới hạn ngầm và tương tác với phiên agent.
6. Blast radius: `hgraph impact temporal_worker.py`: chỉ nền (54 file), không file nào import nó (entrypoint `python -m`). Grep `ThreadPoolExecutor|max_workers` trong apps: duy nhất dòng 211. Config key mới (nếu thêm) chưa tồn tại: grep `temporal_.*concurr` trống.

Hướng sửa (tối đa 3):
- A (khuyến nghị, nhỏ nhất đúng gốc): thêm `temporal_max_concurrent_runs: int = Field(default=2, ge=1, le=10)` ở `config.py` cạnh dòng 176; trong `temporal_worker.py` dùng một giá trị cho cả `ThreadPoolExecutor(max_workers=n)` và `Worker(max_concurrent_activities=n)`. Server giữ hàng chờ nên `start_to_close` chỉ tính từ lúc thật sự chạy. Giả định: temporalio 1.30 tôn trọng `max_concurrent_activities` (đã thấy tham số, chưa chạy thử). Vỡ trước nếu worker chạy nhiều tiến trình. DB: không đụng. Caller: `Settings()` ở `main()`. Test: tách `build_worker(client, settings)` hoặc kiểm tra tham số; unit test khẳng định `max_concurrent_activities == executor._max_workers == settings...` (cần trích hàm nhỏ để test được).
- B: thêm semaphore dùng chung trong `vision_publisher.py` và `dispatch_test_run` để tính cả phiên agent vào cùng giới hạn. Lớn hơn, vỡ ở ranh giới async/thread; chỉ làm nếu fe-developer kết luận 2 run + 1 phiên vượt tài nguyên worker.
- C: tách hạn 600 s của resolve/score thành "từ lúc bắt đầu chạy" (dùng `activity_events` `dispatch`). Đụng `read_run`/`read_batch` và cả 2 bộ test; chỉ khi A không đủ cho sheet ~100 run.

Không phải lỗi: số "2" trong plan là đúng với dòng workflow; chỉ chỗ dẫn `temporal_worker.py:176-182` đã lệch (nay là 206-212 do sửa uncommitted).

## b. Resolve lần 2 trả kết quả cũ

1. Triệu chứng: qa-r2.md:13: `POST /checklists/{id}/resolve` lần 2 trả kết quả cũ trong 0,1 s, không chạy lại, dù nhiều ô `resolve_missing`.
2. Tái hiện: đọc `checklist_resolve.py:190-197`; DB: checklist `b4f2e6b1...` state `resolved`.
3. Mong đợi vs thực tế: mong đợi (người dùng) có đường chạy lại lô hỏng; thực tế mọi đường đều idempotent.
4. Root cause (đúng thiết kế, ADR 049:105-106, test `test_checklist_resolve.py:333`):
   - `checklist_resolve.py:195-197` (state khác `ANALYZED` và `resolved_plan_hash == digest`) trả bản chiếu cũ.
   - Kể cả ở `ANALYZED`, `_create_run` trả 0 khi khoá `checklist-resolve:{id}:{plan_hash}:{lô}:{viewport}` đã có run (`checklist_resolve.py:278-279`); khoá không có số lần thử.
   - `_project` đặt `RESOLVED` khi `done == total` (`checklist_resolve.py:338-340`) mà `read_batch` coi run `errored` là "đã đọc, `resolve_missing`" (`:123-127`): lô hỏng hạ tầng vẫn được đóng thành `resolved`.
   - Đường duy nhất còn lại: sửa một dòng của plan (đổi `plan_hash`, tạo resolve mới bên cạnh, test dòng 333) hoặc duyệt với `accept_unresolved` (`checklist_execution.py:295-303`). Cả hai không phải "chạy lại".
5. Vì sao bây giờ: file `checklist_resolve.py` (untracked) từ phase 5; chưa gặp vì trước phase 8 chưa có lô hỏng do hạ tầng.
6. Blast radius: callers `routes/checklist_resolve.py:55-81`, `dependencies/checklists.py`, `test_checklist_resolve.py`, `test_checklist_phase5_qa.py`; dashboard `app/api-client.ts`/`checklist-review-model.ts:124` (nhãn "Needs d..."). Chuỗi `resolve_missing` chỉ ở 2 chỗ Python + 1 TS.

Có phải bug cần sửa? Lệnh gọi lần 2 trả bản cũ: KHÔNG phải bug (đúng thiết kế). Thiếu đường chạy lại khi hạ tầng hỏng: lỗ hổng, để user quyết có đưa vào bản fix không.

Hướng sửa:
- A (khuyến nghị nếu làm): thêm tham số `retry_failed: bool=False` trong body `POST /resolve`. Khi bật và state `RESOLVED|ANALYZED` có `resolved_plan_hash==digest`: với mỗi lô có run ở `_FAILED` hoặc `policy_blocked` (khoá cũ), tạo run mới với khoá thêm hậu tố `:a{n}` (giống `_attempt_key`/`attempt` ở `checklist_execution.py:243,591-600`), `RESOLVED -> ANALYZED` (domain cho phép, `domain/checklist.py:138`), xoá `resolved_plan_hash`; `_project` đọc run mới nhất theo lô. Đụng `checklist_resolve.py:176-197,270-300,310-330`, `routes/checklist_resolve.py` (model body), dashboard 1 nút. DB: không đụng (khoá là chuỗi trong `test_runs`/`outbox`; `test_case_id` đã có `batch_no-viewport`, cần thêm attempt để khỏi trùng, cột dài 200: đủ). Contract: body request mới, tương thích ngược (mặc định false). Test: lô errored -> `retry_failed` tạo run mới, ô chuyển từ `resolve_missing` sang giá trị; không retry lô đã tốt; không đổi `plan_hash`.
- B: không sửa gì ở control-plane, chỉ sửa worker để lô không hỏng nữa và để người dùng sửa 1 dòng khi cần. Rẻ nhất, nhưng không có đường thoát khi hạ tầng hỏng.
- C: coi lô `errored` là "chưa đọc" (không đóng thành `resolved`, giữ `ANALYZED`) và để `request` tự tạo lại: đổi ngữ nghĩa trạng thái, dễ vòng lặp vô hạn; không khuyến nghị.

## c. Dòng agent `unavailable` không chạy lại được

1. Triệu chứng: phase 9 qa-r1.md:20 OBS-1: "Run failed batches again" trả 409 `no_failed_batches` khi mọi batch check đạt, dù dòng agent `unavailable`. Code `no_failed_batches` hiện ở `checklist_execution.py:400`.
2. Tái hiện: đọc `checklist_execution.py:393-400`; test `tests/test_checklist_phase9_qa.py:56` có đúng kịch bản.
3. Mong đợi vs thực tế: mong đợi nút gửi lại phiên agent hỏng; thực tế 409.
4. Root cause, hai tầng:
   - `checklist_execution.py:394-399`: `retry` chỉ gồm ô `ERROR` có `cell.test_name`; ô agent có `run_id=None`, `test_name=None` (phiên, không phải run; `checklist_agent_rows.py:224-229`, `link_session`). Danh sách lô rỗng nên 409 trước khi tới `AFTER_APPROVAL_STEPS` (dòng 422).
   - Ngay cả khi vượt qua (gọi `POST /runs` đầy đủ với khoá mới): `checklist_agent_rows.py:81-82,183-184` khoá phiên cố định `checklist-agent:{approval_id}:{row_no}`; `SubmitVisualExploration.execute` gặp khoá đã có thì trả phiên cũ (`application/vision.py:92-110`), `_read`/`assessed` lại đọc `unavailable` -> `ERROR session_unavailable` (`checklist_agent_rows.py:113-116`). Tức không có đường nào tạo phiên mới.
5. Vì sao bây giờ: phase 9 (`checklist_agent_rows.py`, untracked); phase 6 đặt `only_failed_batches` khi chưa có dòng agent.
6. Blast radius: `checklist_execution.py:353-431` được `routes/checklist_runs.py:170-183`, dashboard `checklists/[id]/page.tsx:177-199` (nút "Run failed batches again"), `checklist_agent_rows.py:168-205`; test `test_checklist_runs_routes.py:654`, `test_checklist_phase6_qa.py:332`, `test_checklist_phase9_qa.py:56`, `test_checklist_agent_rows.py`. Grep `only_failed_batches`: 7 chỗ, đã liệt kê.

Hướng sửa:
- A (khuyến nghị, điểm mọi caller cùng đi qua là `AgentRows.submit`): trong `submit()` (`checklist_agent_rows.py:183-205`) khi `known` là phiên đã kết thúc ở `unavailable|cancelled` thì dùng khoá `session_key(approval_id,row_no)+":a{n}"` (n = số lần thử, đếm bằng `get_by_key` lặp như `_create_run`), gửi phiên mới và `link_session`. Ở `start_runs` (`:393-400`) tính thêm `agent_retry = any(ô agent ERROR session_unavailable|cancelled)`; chỉ 409 `no_failed_batches` khi cả `batches` rỗng và `agent_retry` sai. Để `submit` biết không gửi lại cả dòng agent đã `agent_advisory`: nó chỉ gửi lại khi phiên cũ ở trạng thái lỗi (điều kiện đã nằm trong code mới). DB: không đụng. Contract: không đổi (409 chỉ còn khi thật sự không có gì để thử). Test: `unavailable` agent + mọi batch check đạt + `only_failed_batches` -> 202 và phiên mới; `completed` không gửi lại; vượt `max_requests_per_minute` vẫn `rate_limited`.
- B: chỉ nới `start_runs` (không đụng khoá phiên) — vô dụng vì submit trả phiên cũ (tầng 2); không khuyến nghị.
- C: thêm endpoint riêng `POST /checklists/{id}/agent-rows/retry`. Thêm mặt API; chỉ khi muốn tách hẳn khỏi nút "failed batches".

## d. Run bị kill 65 s được ghi thế nào

1. Triệu chứng: 32/102 run 24 h `status=errored`, cả 32 có `summary="Generated source blocked by execution policy."`, `runner_metadata.policy_blocked=true`, `policy_reason="Browser run exceeded 65000ms."` (ví dụ `37214e42`, 66 s). Worker trả 200 với kết quả `errored`, không phải ngoại lệ; control-plane lưu nguyên (`temporal.py:~95-105`, `RecordDeterministicResult`).
2. Tái hiện: truy vấn `select result->>'summary', count(*) from test_runs where status='errored'` -> chỉ một nhóm.
3. Mong đợi vs thực tế: mong đợi phân biệt "hạ tầng/worker kill" với lỗi assertion/target; thực tế: về trạng thái thì phân biệt được một phần (`errored` khác `failed`; `fail` chỉ khi `failed` + `AUTOAT_ASSERT`, `classify_test` `checklist_execution.py:152-184`), về lý do thì không.
4. Root cause: `checklist_execution.py:198-200` mọi run `errored/cancelled/skipped` thành `error` với mã `run_errored|run_cancelled|run_skipped`; `checklist_resolve.py:123-127` thành `resolve_missing`. `grep policy_blocked|policy_reason` trong `apps/control-plane` Python: 0 kết quả, tức control-plane không đọc hai trường này. `run_timeout` (`checklist_execution.py:~190`) là hạn 600 s của control-plane, khác kill 65 s. Ngoài ra nhãn "blocked by execution policy" cho một timeout là gán sai ở worker (`execute.ts:149` ném `ExecutionTimeoutError` rồi chốt cùng nhãn chính sách), thuộc phần fe-developer.
5. Vì sao bây giờ: cùng nguồn (phase 5/6 viết `read_run`/`read_batch`), lộ ra khi F-W1 làm lô hỏng thật.
6. Blast radius: `read_run` chỉ dùng ở `checklist_execution._project` (`:484`); `read_batch` ở `checklist_resolve._project`; `checklist-review-model.ts:253` map mã -> chữ (thêm mã mới cần thêm nhãn, nếu không UI hiện mã thô: cần kiểm tra khi sửa).

Có phải bug? Một phần: không chấm nhầm `fail` là đúng; thiếu phân biệt lý do là cải tiến, nên cho user quyết.

Hướng sửa:
- A (khuyến nghị, nhỏ): trong `read_run` (`:198-200`) và `read_batch`, đọc `run.result["runner_metadata"]["policy_blocked"/"policy_reason"]`; nếu run `errored` và `policy_blocked` thì mã `run_blocked_by_worker` (score) kèm `detail.reason` rút gọn từ `policy_reason`; resolve giữ `resolve_missing` thêm `"cause":"worker"`. Thêm nhãn trong `checklist-review-model.ts`. DB: không đụng; contract JSON `detail.code` thêm giá trị mới (tuỳ chọn trường). Test: run errored có `policy_blocked` -> mã mới, không phải `fail`.
- B: chỉ sửa worker để nhãn đúng ("run_timeout" thay vì "blocked by execution policy"), control-plane thấy `run_errored` kèm summary. Cần phối hợp fe-developer.
- C: không phân biệt, chỉ cho phép retry (mục b, c) cho mọi `run_errored`. Rẻ nhất; bỏ qua phân loại.

## Thứ tự và đề xuất tổng

Nhỏ nhất đúng gốc cho F-W1: sửa phía worker (fe-developer) + a-A (cấu hình hoá giới hạn 2 và `max_concurrent_activities`). b, c, d là các việc độc lập về khả năng chạy lại/chẩn đoán; user quyết đưa vào bản fix: c (lỗi thật, hẹp, độc lập) nên làm; b-A và d-A là cải tiến, nên xếp sau. Không thêm dependency. Không có migration cho bất kỳ mục nào ("Database: không đụng").

Việc chưa kiểm chứng: (1) thời lượng hàng chờ thực của ~100 run trên pool 2 luồng (suy từ cấu hình, chưa đo); (2) khoảng chờ 66 s trước dispatch đầu của lô 15:53:20 (không có `created_at` trong `outbox_events`, log worker đã bị xoay); (3) `max_concurrent_activities=2` đủ giữ `start_to_close` (chưa thử với temporalio 1.30 thực).

GRAPH_UPDATE
- graph đã cập nhật: không cần — chỉ điều tra, không thêm/xoá file sản phẩm.
- file mới đã đưa vào graph: không có (nhắc: `checklist_execution.py`, `checklist_resolve.py`, `checklist_renderer.py`, `checklist_repository.py`, `checklist_checks_dynamic.py` vẫn chưa thuộc graph nào).
- hgraph check --changed: không chạy (không sửa file).
