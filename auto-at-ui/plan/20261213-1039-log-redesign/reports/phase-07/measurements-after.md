# Số đo sau plan (QA phase 7, 2026-12-13, giờ UTC)

Stack local (4 compose file + `--profile claude`), không rebuild trong lượt này. Bằng chứng thô cùng thư mục (`reports/phase-07/`).
Mọi `psql` là SELECT qua `docker exec -i auto-at-ui-postgres-1 psql -U auto_at -d auto_at -At -c ...`.

## Bảng so với số đo nền (`reports/survey/measurements.md`)

| Mục | Nền | Sau | Lệnh / nguồn | Khoảng thời gian, số phiên |
|---|---|---|---|---|
| Dòng info control-plane khi yên | ~700 dòng/giờ | **0 dòng / 60 phút** | `docker logs --since 2026-12-13T15:54:34Z auto-at-ui-control-plane-1 \| grep -c '"level":"info"'` và `--since 60m` | 15:54:34Z–16:54:46Z (60 phút 12 giây), 0 phiên, control-plane đã chạy hơn 10 phút trước đó, không tab dashboard do QA mở |
| `uvicorn.access` | 4 296 dòng | 0 | `crit3.txt` (quét toàn bộ log JSON hiện có) | 729 dòng control-plane; 71 dòng sau các phiên QA |
| `httpx` ở temporal-worker | 590 dòng (81%) | 0 | `crit3.txt` | 10 dòng log của worker hiện có (lúc rảnh) + log vòng đời 33 phiên (`vision.session.*`) |
| Dòng JSON `level=error` thiếu `error_type` | không có `error_type` | 0 dòng error hiện có ở cả hai service (kiểm vô nghĩa về mặt live; đường lỗi chỉ có unit test) | `crit3.txt` | toàn bộ log hiện có |
| `api.request.completed` | chỉ `correlation_id`, `status_code` | đủ `method`, `route`, `path`, `status_code`, `duration_ms`, `correlation_id` (71/71 dòng); 7 request đã biết (2 `/healthz`) cho đúng 5 dòng | `log-cp-active.jsonl`, `crit2-known.txt` | 16:54:50Z–17:00Z |
| `activity_events` mỗi phiên (trung vị) | 31 (233 phiên, 7 ngày) | **21** cho 3 phiên `modal-open-close` đầu (-32%); **17** cho 33 phiên (3 + 30 phiên hồi quy, đủ 10 task) (-45%) | `activity-after.jsonl`, `timing-after.txt` (SELECT từ `activity_events` từ 16:55Z) | 33 phiên, 585 dòng, min 15 / max 21 |
| Stage đã bỏ (`operation.prepared`, `operation.executing`, các stage khác của 5 stage) | 5 364 / 5 364 | 0 | `stages-after.txt`, `timing-after.txt` | 33 phiên |
| `audit_events` `vision.operation_frame_read` | 6 039 (61%) | 6 039 trước và sau 15 lần đọc frame | `p7-live-{1,2,3}.json` (`audit_before`/`audit_after`) | 3 phiên × 5 frame, tất cả HTTP 200 |
| Dòng quá hạn trong `artifacts` | 3 703 | 3 415 → 3 315 qua một vòng (`deleted_count=100`) | `crit9-before.txt`, `crit9-after.txt`, `docker logs auto-at-ui-temporal-worker-1 \| grep artifact.retention` | vòng 16:56:07Z |
| `artifact.retention.failed` | 9 dòng/8 giờ | 0 (3 giờ log) | như trên | |
| Chu kỳ `operation.completed` → `operation.completed` | p50 11.37 s, p95 25.23 s (n 253) | **p50 5.90 s, p95 11.59 s** (n 78) | `timing-after.txt` | 33 phiên fixture task-ui (khác nền: nền gồm phiên mongchiton và nhiều site; không so tuyệt đối) |
| `codex.queued` → `codex.completed` | p50 6.55 s, p95 10.36 s (n 521) | **p50 4.82 s, p95 6.52 s** (n 75) | như trên | như trên |
| `duration_ms` của `operation.completed` | `operation_execute` ở worker p50 5.8 s (n 9) | **p50 1.41 s, p95 2.06 s** (n 111); worker `operation_execute` p50 1.14 s, p95 1.79 s (n 111) | `timing-after.txt`, `worker-stages-after.txt` | như trên; nền khác mix, chỉ kết luận "không dài hơn" |
| Loki theo id phiên | Loki không nhận log từ 22/11 | 3 service đều có dòng | `crit4.txt` | 2 phiên |
| Dòng 3 bảng log trong DB | n/a | không đo thêm; không có job dọn (ngoài phạm vi) | | |

## 12 tiêu chí

| # | Kết quả | Bằng chứng |
|---|---|---|
| 1 | **ĐẠT** | 0 dòng info trong 60 phút 12 giây (15:54:34Z–16:54:46Z), cả `--since` theo mốc và `--since 60m`. Lần đầu (bắt đầu 15:15Z) bị làm hỏng lúc 15:28:07Z–15:28:16Z bởi `tests/test_playwright_worker_compose.py` (test này gọi API thật của control-plane), nên đã đo lại từ 15:54:34Z. Các `GET /healthz` của docker không ghi dòng. |
| 2 | **ĐẠT** | `crit2-known.txt`: 7 request (2 `/healthz` 200, 1 request 404 route lạ, 1 401, 3 200) cho đúng 5 dòng `api.request.completed`, `route` mẫu (`unmatched` cho 404), `path` không có `?token=SECRETQ`; `uvicorn.access` 0; endpoint stream `duration_ms` 48–80 ms (thời gian tới khi trả header). 71/71 dòng thật đủ trường. Không đo: `/healthz` trả >= 400 (không có cách tạo mà không sửa code). |
| 3 | **ĐẠT** (httpx), **ĐẠT có hạn chế** (error_type) | `crit3.txt`: httpx 0. Không có dòng `level=error` nào trong log hiện tại của hai service, nên "mọi dòng error có `error_type`" đúng vì không có dòng nào, không có mẫu live; các test `error_type` (tests/test_telemetry.py, test_health.py, test_workflow_definitions.py) đều pass trong lần chạy pytest. |
| 4 | **ĐẠT** | `crit4.txt`: phiên `62bd2ffb-…` và `4ca3a578-…`: control-plane 20 dòng (có `path`), temporal-worker 2 dòng (`vision.session.started` 1 và `vision.session.finished` 1), playwright-worker 28 và 27 dòng (có `session_id`). Truy vấn `query_range` `{service=~"auto-at-.+"} \|= "<id>"` qua `docker exec auto-at-ui-loki-1 wget`. |
| 5 | **ĐẠT, nền không phải 3 phiên cùng task** | 3 phiên `modal-open-close` sau: 21, 21, 21 dòng, nền 31 (7 ngày, 233 phiên; `reports/phase-04/baseline.md`, ba phiên "trước" không chạy được vì stack đã rebuild) → -32%; trong khoảng 25%–40%. 33 phiên: trung vị 17. 0 dòng thuộc stage đã bỏ. |
| 6 | **ĐẠT phần unit, ảnh KHÔNG ĐO lại** | `apps/dashboard`: `npm test` 249 pass / 0 fail, `typecheck` 0, `lint` 0 (`dashboard-test.txt`, `dashboard-tsc.txt`, `dashboard-lint.txt`). Ảnh bốn loại phiên không chụp lại trong lượt này (cần đăng nhập mock + trình duyệt); ảnh của phase 5 nằm ở `qa/phase-05/*.png`. |
| 7 | **ĐẠT** | 3 phiên × 2 người xem cùng lúc: mỗi luồng 21 id, 21 id khác nhau, bằng tập id trong DB (`p7-live-{1,2,3}.json`); test `test_activity_stream_resumes_after_last_event_id` pass. |
| 8 | **ĐẠT** | 15 lần đọc frame (3 phiên × 5), HTTP 200, `audit_events` `vision.operation_frame_read` 6 039 → 6 039; `test_read_frame_loads_one_frame_and_writes_no_audit` pass. |
| 9 | **ĐẠT** | Vòng 16:56:07Z: đúng một `artifact.retention.completed` `deleted_count=100`, `failed_count=0`, `failed_by={}`; không `artifact.retention.failed`; quá hạn 3 415 → 3 315 (trừ 100). |
| 10 | **ĐẠT ở mức cấu hình; không đo được trên Kiri** | `compose-merged-logging.txt`: 19/19 service trong cấu hình gộp có `max-size=10m`, `max-file=3`; `compose-maxsize.txt`: mọi service gốc có `max-size`, 8 dòng ở overlay kế thừa qua gộp; `docker inspect` 16 container đang chạy: `{max-file:3 max-size:10m}`. Kiri có ghi lại cấu hình nhưng QA không đo được xoay vòng thật; mặc định trên Docker thật cũng chưa chạy. |
| 11 | **ĐẠT** | `crit11.txt`: run pass `a27b8a76-…` 9 loại (không `trace`, không `video`, có `screenshot`); run hỏng `93235958-…` 11 loại (có `trace`, `video`, `screenshot`). |
| 12 | **ĐẠT (QA r2, 2026-12-14)** | Sau bản sửa be-developer r2: `uv run ruff check .` chỉ còn 1 lỗi sẵn (`benchmark/vision/accuracy/run.py:292`); `tests/test_playwright_worker_compose.py` 3 passed; `hgraph check` exit 0. Các mục KHÔNG ĐO khác giữ nguyên. Ghi chú vòng 1 (đã xử lý ở 2 mục trên, các test hỏng sẵn/không chạy kịp khác không đo lại): pytest: 3 test hỏng (so mốc 3): `test_compose_worker_reports_a_deterministic_pass` là hỏng MỚI (kỳ vọng còn `trace` và `video` cho run pass, phase 2 đã đổi mặc định); `test_qa_dump_sources_for_the_worker_check` và `test_gehihi_manifest_provenance_and_mocked_response_gates` là hỏng sẵn; `test_a_job_outside_the_closed_envelope_is_rejected[changes0]` hỏng ở mốc nay pass. Ruff: 7 lỗi, 1 sẵn (`benchmark/vision/accuracy/run.py:292`) + 6 mới trong file QA (`qa/phase-06/s3ro-readonly-probe.py`, `tests/live_qa_log_redesign_p5.py`). Test worker: xem `test-report.md`. 15 test của `test_vision_page_batch.py` không chạy kịp. |

## Hồi quy trên fixture task-ui

`uv run python scripts/run_task_stability.py run --project "Task UI fixture" --base-url http://task-target:7300 --repeat 3 --out .pytest-artifacts/task-stability/log-redesign-final` (chạy làm hai lượt vì giới hạn 540 giây, lượt hai tự nối tiếp) rồi `report`.
Kết quả (`regression-summary.md`): STABLE, 30 run, completed 100%, agreement 100%, expected match 100%; giống lần r5 trước plan (`.pytest-artifacts/task-stability/r5/summary.md`).

## mongchiton.vn

KHÔNG ĐO. Prompt mặc định bỏ; guard AFK cấm ghi và production.
