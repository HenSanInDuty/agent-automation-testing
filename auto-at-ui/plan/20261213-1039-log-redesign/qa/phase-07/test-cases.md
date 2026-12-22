# Phase 7 — test cases (QA r1, 2026-12-13)

Bằng chứng thô: `reports/phase-07/`. Số đo chi tiết: `reports/phase-07/measurements-after.md`.

| ID | Tiêu chí | Nhóm | Bước / dữ liệu | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|---|---|
| P7-01 | 1 | Happy | Control-plane yên, `docker logs --since 2026-12-13T15:54:34Z ... \| grep -c '"level":"info"'` sau 60 phút 12 giây | <= 5 | 0 (và 0 với `--since 60m`) | PASS |
| P7-01b | 1 | Đường lỗi | Lần đo đầu từ 15:15Z | không bị nhiễu | nhiễu bởi `test_playwright_worker_compose.py` (POST/GET API 15:28:07Z–15:28:16Z), đo lại | Ghi nhận, đã đo lại |
| P7-02 | 2 | Happy | 7 request đã biết (5 thật + 2 `/healthz`) | 5 dòng, mỗi dòng 1 request | 5 dòng | PASS |
| P7-02b | 2 | Biên | `?limit=3&token=SECRETQ` | `path` không có query | `path=/api/v1/projects` | PASS |
| P7-02c | 2 | Đường lỗi | route không có, thiếu header | `route=unmatched` 404, 401 có dòng | đúng | PASS |
| P7-02d | 2 | Happy | SSE `activities/stream` ×(2 viewer ×3 phiên) | 200, `duration_ms` nhỏ (tới header) | 48–80 ms | PASS |
| P7-02e | 2 | Biên | 71 dòng thật | đủ 6 trường, không `uvicorn.access` | 71/71, 0 | PASS |
| P7-02f | 2 | Đường lỗi | `/healthz` >= 400 | có dòng | KHÔNG ĐO (không tạo được không sửa code) | KHÔNG ĐO |
| P7-03 | 3 | Happy | quét log JSON control-plane (729) và temporal-worker (10) | httpx 0; error không `error_type` = 0 | 0; 0 (không có dòng error nào) | PASS (hạn chế) |
| P7-04 | 4 | Happy | 2 phiên fixture task-ui, Loki `{service=~"auto-at-.+"} \|= "<sid>"` | cả 3 service, đúng trường | cp 20 (path), tw started/finished mỗi 1, pw 27–28 (session_id) | PASS |
| P7-05 | 5 | Happy | 3 phiên `modal-open-close` | trung vị giảm >= 25% so với 31 | 21 (-32%); 33 phiên: 17 | PASS (nền 7 ngày, không phải 3 phiên cùng task) |
| P7-05b | 5 | Biên | stage đã bỏ | 0 dòng | 0 (33 phiên) | PASS |
| P7-06a | 6 | Happy | `apps/dashboard` `npm test` | không hỏng | 249/249 | PASS |
| P7-06b | 6 | Hồi quy | tsc, eslint dashboard | sạch | 0, 0 | PASS |
| P7-06c | 6 | Happy | ảnh bốn loại phiên | không vỡ | không chụp lại | KHÔNG ĐO |
| P7-07 | 7 | Happy | 2 viewer SSE × 3 phiên, so id với DB | mỗi id một lần, bằng DB | 21/21/21 | PASS |
| P7-08 | 8 | Happy | 5 GET `operation-frames/{id}` ×3 phiên | audit không đổi | 6 039 → 6 039, HTTP 200 | PASS |
| P7-09 | 9 | Happy | một vòng 16:56:07Z | 1 `completed`, `failed_count=0`, trừ đúng | `deleted_count=100`, 3 415 → 3 315 | PASS |
| P7-10 | 10 | Happy | `docker compose config` gộp 4 file + `--profile claude` | mọi service có `max-size` | 19/19 | PASS (mức cấu hình) |
| P7-10b | 10 | Biên | xoay vòng thật trên Kiri | đo | không đo được | KHÔNG ĐO |
| P7-11a | 11 | Happy | run pass fixture task-ui | không trace/video | 9 loại, không trace/video | PASS |
| P7-11b | 11 | Happy | run hỏng | có trace, video, screenshot | 11 loại | PASS |
| P7-12a | 12 | Hồi quy | pytest cả bộ theo nhóm | không hỏng mới | 1 hỏng MỚI: `test_compose_worker_reports_a_deterministic_pass` | FAIL |
| P7-12b | 12 | Hồi quy | `uv run ruff check .` | không lỗi mới | 7 lỗi, 6 mới trong file QA của phase 5, 6 | FAIL |
| P7-12c | 12 | Hồi quy | worker `tsc`, `playwright test` | không hỏng mới | tsc 0; 619 pass, 1 hỏng sẵn (`execute-results.spec.ts:79`), spec phase10 không chạy được | PASS (hạn chế) |
| P7-13 | Hồi quy | Hồi quy | `run_task_stability run --repeat 3` 10 task | STABLE như r5 | 30/30, STABLE | PASS |
| P7-14 | Đo chu kỳ | Hồi quy | chu kỳ, `codex.queued`→`completed`, `duration_ms` | không dài hơn nền | p50 5.90 / 4.82 / 1.41 s so nền 11.37 / 6.55 / 5.8 s | PASS |
| P7-15 | graph | Hồi quy | `hgraph check` | sạch | exit 0 | PASS |
| P7-15b | graph | Hồi quy | `hgraph check --changed` | sạch | exit 1: 246 `uncovered-changed` (cây bẩn chưa commit, false positive đã biết; không drift/stale) | Ghi nhận |
| P7-16 | mongchiton | Hồi quy | chạy production chỉ đọc | — | không chạy | KHÔNG ĐO |
