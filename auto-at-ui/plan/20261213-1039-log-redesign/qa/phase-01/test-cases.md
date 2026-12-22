# Phase 1 (B3) — test cases QA

Môi trường: control-plane `auto-at-ui-control-plane-1` (cổng 7000) và `auto-at-ui-temporal-worker-1`, khởi động lại 2026-12-13 12:20 UTC (19:20 giờ máy) với code phase 1. Header auth: `X-Tenant-Id: demo-tenant`, `X-Actor-Id: qa`, `X-Actor-Roles: tenant_admin`. Mốc request: 12:31:14Z.

Cột "Dòng log" là số dòng `api.request.completed` tìm thấy trong `docker logs --since 2026-12-13T12:31:10Z auto-at-ui-control-plane-1` cho đúng request đó (xác định bằng `path` + thời điểm).

## A. Request (yêu cầu: 10, đã gửi 15 + 1 POST)

| ID | Nhóm | Request | Mong đợi | Thực tế | Dòng log | KQ |
|---|---|---|---|---|---|---|
| R01 | Happy | GET /api/v1/platform | 200; route `/api/v1/platform` | 200; route `/api/v1/platform`, duration_ms 184, correlation_id a8dc0a77-... | 1 | PASS |
| R02 | Happy (tham số id) | GET /api/v1/runs/960f9868-07b7-4519-bd97-f9f15bda4848 | 200; route `/api/v1/runs/{run_id}` (có tiền tố), path là đường dẫn thật | route `/api/v1/runs/{run_id}`, path thật, 200, duration_ms 31 | 1 | PASS |
| R03 | Happy (tham số id, lồng sâu) | GET /api/v1/runs/960f.../artifacts | route `/api/v1/runs/{run_id}/artifacts` | đúng, 200, 29 ms | 1 | PASS |
| R04 | Biên (404 route) | GET /api/v1/does-not-exist | 404; route `unmatched`; path đã gọi | route `unmatched`, path `/api/v1/does-not-exist`, 404 | 1 | PASS |
| R05 | Đường lỗi (404 nghiệp vụ, route có id) | GET /api/v1/runs/00000000-0000-0000-0000-000000000001 | 404 từ handler; route vẫn là mẫu `{run_id}` (không phải `unmatched`) | route `/api/v1/runs/{run_id}`, 404 | 1 | PASS |
| R06 | Biên (query string) | GET /api/v1/runs?limit=5&token=SECRETQUERY | 200; path không có query; chuỗi `SECRETQUERY` không ở đâu trong log | path `/api/v1/runs`; `grep -c SECRETQUERY` = 0 | 1 | PASS |
| R07 | Happy | GET /api/v1/projects | 200 | 200, 26 ms | 1 | PASS |
| R08 | Happy | GET /api/v1/operations/summary | 200 | 200, 63 ms | 1 | PASS |
| R09 | Đường lỗi (validation) | GET /api/v1/activities (thiếu run_id/correlation_id) | 422, vẫn một dòng | 422, 3 ms | 1 | PASS |
| R10 | Đường lỗi (từ chối quyền) | GET /api/v1/auth/me, header đủ nhưng server trả 401 | 401, một dòng, đủ trường | 401, route `/api/v1/auth/me`, 1 ms | 1 | PASS |
| R11 | Đường lỗi (từ chối quyền) | GET /api/v1/runs không gửi header auth | 401 | 401, route `/api/v1/runs`, 1 ms | 1 | PASS |
| R12 | SSE | GET /api/v1/activities/stream?run_id=960f... với `curl --max-time 4` | 200 mở luồng, bị ngắt sau 4 s (curl exit 28); đúng một dòng; duration_ms ≈ thời gian tới header, không phải 4000 | curl exit 28, 4.011 s; một dòng, status 200, duration_ms 37 | 1 | PASS |
| R13 | Đường lỗi (SSE thiếu tham số) | GET /api/v1/activities/stream (không tham số) | 422 | 422, 2 ms | 1 | PASS |
| R14 | Biên (route không tồn tại, tiền tố admin) | GET /api/v1/admin/tenants | 404, `unmatched` | 404, `unmatched`, path `/api/v1/admin/tenants` | 1 | PASS |
| R15 | Healthz | GET /healthz (thủ công, 12:31:28) | 200, không có dòng | 200; không có dòng nào chứa `healthz` | 0 | PASS |
| R16 | Đường lỗi (POST, 422) | POST /api/v1/vision/explorations, vai trò viewer, body `{}` | 422 (thiếu Idempotency-Key và project_id); đủ trường với method POST | method POST, route `/api/v1/vision/explorations`, 422, 21 ms | 1 | PASS |

Ghi chú: không tạo được 403 thật qua route đọc không có tác dụng phụ; 401 được dùng cho "bị từ chối quyền" (R10, R11). Xem "Chưa test được" trong test-report.md.

Mỗi dòng có đủ `method`, `route`, `path`, `status_code`, `duration_ms` (số nguyên), `correlation_id`: kiểm bằng script Python (xem test-report.md), 14/14 dòng của R01-R14 đủ trường, kiểu đúng, 14 correlation_id khác nhau, không có `?` trong path; dòng POST (R16) cũng đủ trường.

## B. Tiêu chí phase

| ID | Tiêu chí | Cách kiểm | Kết quả | KQ |
|---|---|---|---|---|
| C01 | Không có `uvicorn.access` | `docker logs ... \| grep -c uvicorn.access` toàn bộ log container | 0 | PASS |
| C02 | `/healthz` thành công không ghi dòng | Healthcheck compose gọi `/healthz` mỗi 10 s (Interval 10 s; 5 lần liền thấy exit 0 trong `State.Health.Log`) trong 11 phút (khoảng 65 lần) + 1 lần thủ công; `grep -c healthz` toàn log | 0 | PASS |
| C03 | `httpx` không ra INFO ở temporal-worker | `docker logs auto-at-ui-temporal-worker-1 \| grep -c '"event":"httpx"'` | 0 (nhưng worker không có phiên vision nào trong thời gian đo, xem report) | PASS một phần |
| C04 | `artifact.retention.failed` có `error_type` | `docker logs auto-at-ui-temporal-worker-1 \| grep artifact.retention` | có, `error_type":"AttributeError"` | PASS |
| C05 | Idle 10 phút không quá 1 dòng info | Không gọi API từ 12:20:30Z tới 12:31:10Z (10 phút 40 giây); đếm dòng mới | 0 dòng mới (tổng log chỉ 6 dòng, đều của lúc khởi động trước 12:20:30) | PASS |
| C06 | `api.request.completed` đủ trường, route có tiền tố | R01-R16 | đúng | PASS |
| C07 | `artifact.retention.completed` mỗi vòng | job chạy mỗi giờ, vòng đầu lỗi | không quan sát được vòng thành công | CHƯA TEST |
| C08 | Bridge không còn JSON lồng trong message | cần container bridge rebuild | không phải phạm vi lượt QA này (bridge không rebuild) | CHƯA TEST |

## Hồi quy / tái hiện bug

Phase này là cải tiến log, không phải fix. Hồi quy hành vi API: status code và body của mọi request trong bảng A khớp với hành vi mong đợi (không có 500 do middleware); `/api/v1/runs/{id}` 404 vẫn trả `{"detail":"Run not found."}`; SSE vẫn mở luồng và chạy ổn tới khi client ngắt.
