# Phase 4: báo cáo QA (giai đoạn 2)

Ngày 2026-12-19. Bằng chứng: `qa/phase-04/evidence/*.txt` (bản chạy cuối của từng AC; `summary.txt` còn lịch sử các lần chạy trước khi sửa script). Số dòng bên dưới là số dòng trong file bằng chứng.

## Môi trường

- Stack local `auto-at-ui` đã rebuild ở phase 4 (control-plane + service `temporal-worker`, module `infrastructure.workflows.temporal_worker`, `RUN_DISPATCH_MAX_CONCURRENT_RUNS` không đặt = 2), không còn container Temporal (`preflight.txt:28,33-34`). `alembic_version = c7d9e1f3a5b8` (`preflight.txt:27`). 7 service cần thiết đều running (`preflight.txt:19-25`).
- Đo trên DB `auto_at` local qua `psql` trong container `postgres`, log từ `docker compose logs` và ClickHouse `logs.app_logs`. Run tạo bằng HTTP API (header auth local `demo-tenant`).
- QA không chạy docker; phiên chính chạy `run-live.sh`, QA đọc bằng chứng.

## Kết quả theo AC

| AC | Kết quả | Số liệu chính | Bằng chứng |
|---|---|---|---|
| 2 Đường chính | PASS | Run nhanh: created đến completed 1,58 s (< 10 s), `attempts=1`, `published_at` đặt, không lease, đúng 1 `dispatch/running` (attempt 1) và 1 `completed` (source `workflow`). Hai payload baseline: pass summary `All configured browser steps passed.`, fail summary `Browser step failed: expect_text.`; dãy event `workflow` đúng `dispatch:running,completed:passed|failed` như `verdict-baseline.md`; 1,77 s và 5,04 s | `ac2.txt:104-109,114-129` |
| 3 Đồng thời | PASS | Cap 2: 6 run (mỗi run 7,3 đến 8,0 s) `max_overlap == 2`, cả 6 `passed`, `max(attempts)=1`, đỉnh số dòng đang giữ lấy mẫu = 2. Đối chứng cap 6 (qua `override-cap6.yml`, container thấy biến = 6): `max_overlap = 6`, cả 6 `passed`. Cap trả về mặc định (biến không còn trong container) | `ac3.txt:24-33` (khoảng thời gian), `:46-52`, `:76-88`, `:94-98` |
| 4 Retry hạ tầng | PASS (có lưu ý 1) | Dừng `playwright-worker`: đúng 3 `dispatch/running` attempt 1,2,3 (`ac4.txt:36-38`); outbox `attempts=3`, `last_error=RunnerUnavailableError`, `published_at` đặt, không lease (`:46`); run `errored`, không có result thật; một `dispatch/errored` `reason_code=runner_unavailable`; không `completed` (`:39,64-78`). Khoảng cách 6,05 s và 7,04 s (`:50-53,66-67`); mỗi lần thử tới runner đã dừng tốn ~5,0 s (`:68`), lần 3 được nhận 0,03 s sau `next_attempt_at` (`:71`). Runner trả `failed` thì `attempts=1`, `last_error` rỗng, một `dispatch/running` (`:113-116`) | `ac4.txt` |
| 5 Lỗi không retry | PASS (đơn vị cho `RunStateError`) | Event có `request.run_id` lệch: `attempts=1`, `published_at` đặt, không lease, run `errored` với `dispatch_rejected` (một event), không `dispatch/running`/`completed`, Playwright không thấy run, không dòng nào bị giữ. `RunStateError`/run đã kết thúc: chỉ ở mức đơn vị theo plan (`tests/test_run_dispatch.py:510,582,716,786`) | `ac5.txt:25-30,47,61-68` |
| 6 Deadline | PASS | Tuổi lúc nhận >= 1201 s (A: `requested_at`, C: thiếu `requested_at` dùng `created_at` của dòng outbox): `errored` `dispatch_deadline_exceeded`, không gửi (0 `dispatch/running`, 0 `completed`, Playwright không thấy), `attempts=1`, `published_at` đặt. Trong hạn (B, D: tuổi lúc `dispatch` 1198,8 s và 1198,7 s): vẫn gửi, `passed`, có `dispatch/running` và `completed` | `ac6.txt:139-144,147-162` |
| 7 Hủy | PASS (có lưu ý 2) | (a) Hủy run `queued` khi worker dừng: HTTP 200, `cancelled` ngay; sau khi worker bật: 0 event `dispatch`/`completed`, Playwright 0 `accepted`, có `runner.request.cancelled` đúng `run_id` và log worker `run.cancellation.requested` đúng `run_id`, cả hai event outbox `published_at`. (c) Hủy hai lần cùng key: 200, vẫn đúng 1 event `cancelled`; khác key: 409 (hành vi sẵn có). (b) Hủy sau 3 s khi đang chạy: 200, `cancelled`, `result` JSON null, 0 `completed`, Playwright nhận `/cancel` đúng `run_id` | `ac7.txt:22-23,47-63` (a), `:66-68` (c), `:70-119` (b) |
| 8a Kill worker | PASS | Mốc kill `14:40:08.718` (`SELECT now()`), `published_at` `14:41:30.019`: **81,3 s <= bound 116,6 s** (60 + 30 + 26,6 s thời lượng lần thử 2). `attempts=2`, đúng 1 `completed`, `version=2` (một lần ghi kết quả), attempt 1 rồi 2, lần 2 bắt đầu 0,14 s sau khi lease 60 s hết hạn (`03.235` + 60 s = `03.373`), không lease còn lại | `ac8a.txt:20,46-47,66-79` |
| 8b Lease chết | PASS | Seed `claimed_by='dead'`, lease hết `14:37:11.303`: ngay sau khi worker khởi động dòng vẫn `dead` (chưa bị cướp); `dispatch/running` attempt 2 lúc `11.699` (0,4 s sau lease), `published_at` `12.570` > lease; `attempts=2`, run `passed` | `ac8b.txt:21-31,32-65` |
| 8c Chết trước `complete` | PASS | Run đã `passed`, đặt lại `published_at=NULL`: được nhận lại, `attempts=2`, run vẫn `passed` `version=2` (không đổi), vẫn đúng 1 `completed`, không `dispatch/running` thứ hai, không `dispatch/errored`, Playwright chỉ `accepted` 1 lần | `ac8c.txt:20-24,55-60` |
| 10 Lane khác | PASS một phần (xem "Chưa test được") | Run `failed`: `agent.triage.requested.v1` và `agent.run_report.requested.v1` đều `published_at` do `PublishOutbox` (attempts 0, không dùng cột claim), có activity `triage`/`reporting`. ClickHouse `logs.app_logs`: service `auto-at-temporal-worker` có 133 dòng trong 6 giờ, 54 dòng trong 10 phút; đúng 2 dòng `run.retry` cho run AC4 (cùng `gave_up`, `errored`) đã vào ClickHouse. Event vision/checklist/generation đã qua lane: 701 + 40 + 16, 0 chưa publish | `ac10.txt:22-54,56-85,88-99` |

Tổng số phép khẳng định của bản chạy cuối: preflight 13, ac2 14, ac3 10, ac4 16, ac5 7, ac6 17, ac7 16, ac8a 6, ac8b 5, ac8c 6, ac10 5 = 115 PASS, 0 FAIL (`summary.txt`, tính bản chạy sau cùng của từng AC).

## Đánh giá các sửa của phiên chính trong script

Mục đích: xem có sửa nào làm tiêu chí nhẹ đi để che lỗi sản phẩm không.

1. `true/false` thay `t/f`: chỉ là định dạng in của psql khi nối chuỗi. Không đổi ý nghĩa. Hợp lý.
2. `result IS NULL OR result::text='null'`: hợp lý. `repositories.py:412` ghi `result=None` khi tạo run và cột JSONB lưu thành JSON `null` cho mọi run chưa có kết quả, từ trước phase này; điều cần chứng minh là không có kết quả giả. Hai bằng chứng độc lập: `result->>'status'`/`summary` rỗng trong các bảng `test_runs` (`ac4.txt:24-26`, `ac5.txt:33-36`, `ac7.txt:104-107`) và không có event `completed`.
3. AC4 chuyển sang `gap >= T + backoff - 0.5` và nhận lần 3 trong <= 1,5 s sau `next_attempt_at`: hợp lý, không che lỗi. Kiểm "dung sai 1 s" ban đầu giả định một lần thử tới runner đã dừng là tức thời; thực tế DNS/kết nối tới service đã dừng tốn ~5,0 s (HTTP của client runner, không phải code dispatcher). Số liệu khớp mô hình backoff 1 s rồi 2 s: lần 3 bắt đầu `14:35:40.854`, `next_attempt_at` của dòng outbox là `40.824` (bằng lúc lần 2 thất bại `38.82` + 2 s), cách nhau 0,03 s (`ac4.txt:46,71`). Chỗ yếu của bằng chứng: kiểm này chỉ chặn dưới cho khoảng cách; thời gian một lần thử chỉ đo trực tiếp ở lần 3 (5,01 s) và suy ra cho lần 1, 2 (gap 6,05 = 5,0 + 1 + 0,05; gap 7,04 = 5,0 + 2 + 0,04). Chấp nhận được, nhưng ghi lại là suy luận.
4. AC6 dùng 1198 s thay 1199 s: hợp lý, đã nêu từ giai đoạn 1. Số đo thực: tuổi lúc `dispatch` 1198,7 và 1198,8 s (còn gửi), tuổi lúc nhận >= 1201 s (không gửi). Biên đúng 1199/1201 chỉ có ở đơn vị (`test_run_dispatch.py:614,626`); không có bằng chứng sống ở 1199 s (xem "Chưa test được").

Không có sửa nào làm tiêu chí của sản phẩm yếu đi. Lần chạy đầu của ac4, ac5, ac6, ac7, ac8a có FAIL (xem `summary.txt`), nguyên nhân đều ở script (kỳ vọng boolean, JSON null, thời gian một lần thử, lỗi dùng biến); bản chạy cuối xanh.

## Điều bất thường và quan sát (không làm FAIL)

1. **AC7b, `attempts=2` cho run bị hủy lúc đang chạy** (`ac7.txt:70-119`). Sau khi hủy, Playwright dừng run đang chạy và lần gửi thứ nhất kết thúc bằng lỗi (không phải một kết quả), dispatcher phân loại là `RunnerUnavailableError` (`last_error` ghi vậy, `:102`), thử lại sau 1 s (`next_attempt_at`), lần 2 thấy run đã `cancelled`, `dispatch_one_attempt` ném `ValueError`, vậy chỉ `complete` (không `fail_dispatch`, không event `dispatch/errored`). Playwright chỉ `accepted` đúng 1 `/execute` (`:113-114`). Kết quả đúng (run `cancelled`, không `completed`), nhưng: (i) đường "kết quả muộn không ghi đè" (`RecordDeterministicResult` ném vì run đã terminal) **không được kích hoạt ở lần chạy sống này** vì runner không trả kết quả; đường đó chỉ được phủ bởi đơn vị; (ii) có một vòng retry thừa, một dòng `run.retry` (WARNING) và một `run.dispatch.rejected` (WARNING) cho một run bị hủy chủ ý, gây nhiễu log. Không vi phạm AC, ghi cho phase 6 (ADR) nếu muốn ghi hành vi này.
2. **AC8c, log `run.retry` sai ngữ cảnh:** khi nhận lại event của run đã `passed`, worker vẫn ghi `run.retry` "Retrying the run dispatch after an infrastructure failure." (`ac8c.txt`, log) trước khi phát hiện run đã terminal, vì chỉ dựa vào `attempt > 1` (`run_dispatch.py:147-156`). Nhiễu log, hành vi đúng.
3. **AC4, mỗi lần thử tới runner đã dừng tốn ~5 s** nên run `errored` sau ~18 s (27,3 đến 45,9) chứ không chỉ 1 + 2 s backoff. Đây là thời gian HTTP của client, không phải lỗi dispatcher.
4. **AC8a, chạy trùng trên Playwright** (nợ có sẵn, plan đã ghi): worker cũ chạy xong ở `14:40:29.7` trong lúc dispatcher đã chết, lần thử 2 chạy lại từ `14:41:03.4` (2 dòng `accepted`, `ac8a.txt:67-70`). Không sửa theo plan. Sau `docker kill` 3 giây trạng thái service rỗng (container đang khởi động lại), script đã `start` (`ac8a.txt:23-25`).
5. ClickHouse còn 2 dòng `temporalio.workflow` lúc `14:12` từ tiến trình trước khi rebuild (`ac10.txt:74`); không phải dấu hiệu Temporal còn chạy.
6. Run QA còn lại trong DB local (actor `qa-p4`), kèm hai run `errored` do AC6 và hai do AC4/AC5 theo thiết kế.

## Chưa test được và lý do

- **Phiên vision v4 sống (AC10):** không chạy. Điều kiện tiên quyết đủ (`claude-bridge`, `task-target`, `playwright-worker` đều running, `VISION_TRACE_V4_ENABLED=true`, `VISION_AGENT_LOOP_ENABLED=true`, `ac10.txt:88-99`) nhưng cần người lái phiên trên dashboard và gọi model qua bridge (tốn phí). Theo plan "không chạy được kèm lý do, không tính FAIL". Lane vision chỉ gián tiếp có bằng chứng: 701 event `agent.visual_exploration.requested.v1`, 0 chưa publish (`ac10.txt:96`), và test đơn vị phase 3 (`test_vision_agent_loop`, `test_vision_live_persistence`, skipped = 0).
- **AC10, các file test lane (skipped = 0):** không chạy lại ở phase này (không có docker/fixture cho QA); dựa vào báo cáo phase 3 (420 test, không SKIPPED) và phase 7 sẽ chạy lại.
- **AC5 `RunStateError`** ở mức sống: chỉ đơn vị, theo plan.
- **AC6 biên đúng 1199 s/1201 s ở mức sống:** sống chỉ có 1198,8 s (gửi) và >= 1201,7 s (không gửi); biên chính xác chỉ ở đơn vị.
- **AC7b "kết quả muộn không ghi đè" ở mức sống:** xem quan sát 1.
- **AC4, thời gian một lần thử của lần 1 và 2** không đo trực tiếp (suy ra).
- AC1, AC9, AC11, AC12, AC13: thuộc phase khác. Stress test: không cần, phase này không thêm vòng lặp trên tập lớn hay endpoint gọi dày; trần đồng thời đã đo ở AC3.

## Cổng graph

`hgraph check` (không `--changed`, như plan): exit 0, "12 graph, 775 file source / Không có vấn đề". `hgraph which`: `run_dispatch.py` -> run-dispatch, `test_run_dispatch.py` -> run-dispatch, `test_outbox_claim.py` và `test_qa_p01_outbox_claim.py` -> vision-exploration (đã có trong graph). Không chạy `--changed` vì đã biết dương tính giả trên cây chưa commit.

QA VERDICT: PASS
