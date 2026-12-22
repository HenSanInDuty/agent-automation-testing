STATUS: PASS

# Phase 1 (B3) — test report QA

QA VERDICT: PASS (với các phần chưa test được liệt kê bên dưới)

## Môi trường

- Máy Windows 11, Docker (Kiri). Ngày 2026-12-13, giờ máy 19:20-19:32 (UTC+7).
- `auto-at-ui-control-plane-1`: StartedAt 2026-12-13T12:20:23Z, healthy, cổng host 7000. `auto-at-ui-temporal-worker-1`: StartedAt 12:20:23Z. Cả hai chạy code phase 1 do phiên chính rebuild. QA không rebuild, không chạy `docker compose`.
- Không chạm localhost:1000, không chạy gì trên mongchiton.vn. Chỉ dùng `docker logs/ps/port/inspect` và `curl` tới `localhost:7000`.
- Dashboard không mở/poll trong thời gian đo: không có request nào ngoài request của QA (tất cả 15 dòng sau 12:31:10Z đều khớp một request QA theo path và thời điểm).

## Bằng chứng

### 1. Idle 10 phút (không ai gọi API)

Control-plane khởi động 12:20:29Z. Không gọi API tới 12:31:10Z (10 phút 40 giây). Lệnh và kết quả:

```
$ docker logs auto-at-ui-control-plane-1 2>&1 | wc -l      # lúc 19:31:08
6
$ docker logs --since 2026-12-13T12:20:30Z auto-at-ui-control-plane-1 2>&1
(không có dòng nào)
```

6 dòng là của lúc khởi động (2 dòng alembic, 4 dòng `uvicorn.error`: "Started server process", "Waiting for application startup.", "Application startup complete.", "Uvicorn running on ..."), tất cả trước 12:20:30. Sau đó 0 dòng info trong hơn 10 phút. Đạt (ngưỡng: không quá 1).

### 2. `/healthz` không ghi dòng

Healthcheck của container gọi `/healthz` mỗi 10 giây:

```
$ docker inspect -f '{{json .Config.Healthcheck}}' auto-at-ui-control-plane-1
{"Test":["CMD","python","-c","import urllib.request; urllib.request.urlopen('http://localhost:7000/healthz')"],"Interval":10000000000,...}
$ docker inspect ... .State.Health.Log   (5 lần cuối, đều ExitCode 0)
2026-12-13 12:31:19 0 / 12:31:29 0 / 12:31:39 0 / 12:31:49 0
$ docker logs auto-at-ui-control-plane-1 2>&1 | grep -c healthz
0
```

Khoảng 65 lần healthcheck trong 11 phút, thêm một lần `curl /healthz` thủ công lúc 12:31:28 (trả 200): không có dòng nào chứa `healthz`. Mốc cũ: 2 dòng mỗi lần.

### 3. Không có `uvicorn.access`

```
$ docker logs auto-at-ui-control-plane-1 2>&1 | grep -c 'uvicorn.access'
0
```

Dòng `uvicorn.error` lúc khởi động vẫn còn (đúng như dự kiến, phase doc giữ nguyên).

### 4. Các request

Bảng chi tiết ở `test-cases.md`. Trích log thật (rút gọn bằng script chỉ in các trường chẩn đoán, thời điểm UTC):

```
12:31:15.058 api.request.completed GET  /api/v1/platform                         path=/api/v1/platform                      200 184ms
12:31:15.336 api.request.completed GET  /api/v1/runs/{run_id}                    path=/api/v1/runs/00000000-0000-0000-0000-000000000001  404 190ms
12:31:15.528 api.request.completed GET  unmatched                                path=/api/v1/does-not-exist                404 104ms
12:31:16.433 api.request.completed GET  /api/v1/runs                             path=/api/v1/runs  (gửi kèm ?limit=5&token=SECRETQUERY)  200 809ms
12:31:16.528 api.request.completed GET  /api/v1/activities                       422 3ms
12:31:16.654 api.request.completed GET  /api/v1/projects                         200 26ms
12:31:16.817 api.request.completed GET  /api/v1/operations/summary               200 63ms
12:31:16.903 api.request.completed GET  /api/v1/auth/me                          401 1ms
12:31:16.988 api.request.completed GET  /api/v1/activities/stream                422 2ms
12:31:17.035 api.request.completed GET  unmatched   path=/api/v1/admin/tenants   404 1ms
12:31:24.649 api.request.completed GET  /api/v1/activities/stream                200 37ms   (SSE, curl --max-time 4, exit 28, 4.011 s)
12:31:28.695 api.request.completed GET  /api/v1/runs/{run_id}                    200 31ms
12:31:28.770 api.request.completed GET  /api/v1/runs/{run_id}/artifacts          200 29ms
12:31:28.820 api.request.completed GET  /api/v1/runs                             401 1ms    (không có header auth)
(POST) api.request.completed POST /api/v1/vision/explorations                    422 21ms
```

Một dòng thô đầy đủ (POST), để thấy cấu trúc:

```
{"timestamp":"2026-12-13T12:31:42.823790+00:00","level":"info","service":"auto-at-control-plane","environment":"local","event":"api.request.completed","message":"HTTP request completed.","correlation_id":"34ec9579-a09f-4fe0-9b84-8672e37c9573","trace_id":"1418a3b3caed416c8210caf115601fc3","span_id":"c137f8e73f2b4c3a","method":"POST","route":"/api/v1/vision/explorations","path":"/api/v1/vision/explorations","status_code":422,"duration_ms":21}
```

Kiểm bằng script Python (`python -I`) trên 14 dòng của R01-R14: đủ `method`, `route`, `path`, `status_code`, `duration_ms`, `correlation_id`; `duration_ms` và `status_code` là `int`; không có `?` trong `path`; `route` bắt đầu bằng `/api/v1` hoặc là `unmatched`; 14 correlation_id khác nhau. Kết quả: `lines 14 unique_corr 14 bad 0`.

Điểm đáng chú ý:
- Route có tham số id lồng trong router có tiền tố: `/api/v1/runs/{run_id}` và `/api/v1/runs/{run_id}/artifacts`, đúng mẫu đầy đủ.
- 404 do không có route: `route == "unmatched"`; 404 do handler (Run not found): vẫn là mẫu `/api/v1/runs/{run_id}` (đúng).
- Query string (kể cả `token=SECRETQUERY`) không xuất hiện ở bất kỳ trường nào: `grep -c SECRETQUERY` = 0.
- SSE: kết nối kéo 4,0 giây nhưng `duration_ms` = 37 (tới khi trả header), đúng thiết kế phase doc.
- Mỗi request đúng một dòng; không dòng thừa nào cho request QA.

### 5. temporal-worker

```
$ docker logs auto-at-ui-temporal-worker-1 2>&1 | wc -l
1
$ docker logs auto-at-ui-temporal-worker-1 2>&1 | grep -c '"event":"httpx"'
0
$ docker logs auto-at-ui-temporal-worker-1 2>&1 | grep artifact.retention
{"timestamp":"2026-12-13T12:20:28.403032+00:00","level":"error","service":"auto-at-temporal-worker","environment":"local","event":"artifact.retention.failed","message":"Artifact expiry batch failed.","error_type":"AttributeError"}
```

**Giá trị cho phase 6: `error_type` của `artifact.retention.failed` là `AttributeError`.** Lỗi xảy ra ngay lúc khởi động (12:20:28Z), trước khi uvicorn lên. Vì `ExpireArtifacts.execute` bắt lỗi từng artifact, `AttributeError` này đến từ phần dựng/gọi ngoài vòng từng artifact (ví dụ truy cập thuộc tính trên đối tượng store/settings hoặc repository). Tên thuộc tính và dòng code không có trong log vì phase 1 cố ý không ghi message; phase 6 cần tái hiện bằng cách chạy trực tiếp vòng retention (hoặc tạm bật traceback trong môi trường dev) để biết thuộc tính nào thiếu.

Sau 11 phút worker vẫn chỉ có 1 dòng (không spam lỗi, vòng lặp theo giờ).

### 6. Graph

```
$ hgraph check          (cwd auto-at-ui)  -> exit 0
hgraph check — 10 graph, 745 file source
✔ Không có vấn đề.

$ hgraph check --changed -> exit 1
File vừa đổi: 202
✖ [uncovered-changed] ... 37 file (router.py, runs.py, logging.py, main.py, process.py, claude_process.py, temporal.py, temporal_worker.py, tests/test_health.py, tests/test_telemetry.py, ... )
```

Đánh giá: `--changed` báo `uncovered-changed` cho 202 file đang sửa chưa commit của cả nhánh `feat/agent-live-display`, trong đó có cả file đã có trong graph (ví dụ `logging.py` nằm trong 6 graph: codex-bridge, vision-exploration, agent-task-draft, checklist-upload, playwright-vision-worker, vision-agent-loop). Đó là false positive đã biết với file tracked chưa commit (ghi trong memory của dự án), không phải do phase 1 thêm file. File thật sự chưa thuộc graph nào trong phạm vi phase 1 là `apps/control-plane/main.py` (developer đã nêu, phase doc quyết định không thêm graph ở phase này và chạy `hgraph check` không có `--changed`). Phase 1 không thêm/xoá file source nên không có `hgraph add` bắt buộc. Tôi theo phase doc: dùng `hgraph check` (sạch). Nếu phiên chính muốn tuân thủ cổng `--changed` nghiêm ngặt thì cần quyết định riêng về graph cho `main.py`; QA không coi đó là lỗi hành vi.

## Coverage so với tiêu chí xong của phase

| Tiêu chí | Kết quả |
|---|---|
| Không còn `uvicorn.access` | PASS (live) |
| `api.request.completed` đủ trường, route có tiền tố | PASS (live, 15 request) |
| `/healthz` thành công không ghi dòng | PASS (live, ~65 lần healthcheck + 1 thủ công) |
| `httpx`/`httpcore` không ghi INFO | PASS một phần: 0 dòng ở worker, nhưng không có hoạt động HTTP nào của worker trong lúc đo (xem dưới) |
| Mọi dòng error có `error_type` | PASS cho dòng quan sát được (`artifact.retention.failed`); các dòng còn lại dựa vào unit test của developer, QA không tái hiện live |
| `artifact.retention.completed` mỗi vòng | CHƯA kiểm live (xem dưới) |
| Log bridge không JSON lồng | CHƯA kiểm live (bridge không được rebuild) |
| Chữ ký không đổi, ruff/pytest | ngoài phạm vi lượt QA nhẹ này; dựa vào báo cáo developer |
| Request bị từ chối quyền | 401 (R10, R11) |

## Chưa test được và vì sao

- **Phiên vision ngắn để tạo lưu lượng httpx ở temporal-worker**: chạy phiên vision cần một target và tiêu tốn model; prompt giao việc không cho chạy gì trên mongchiton.vn, và không có phiên vision nào đang chạy. Kết quả `"event":"httpx"` = 0 chỉ chứng minh worker không phát dòng httpx khi rảnh; kiểm chứng đầy đủ dựa vào unit test của developer (httpx/httpcore ở WARNING, kiểm qua stdout thật bằng capsys). Đề xuất: phase 7 hoặc lần chạy vision kế tiếp của phiên chính kiểm lại `grep -c '"event":"httpx"'` ở worker.
- **403 thật**: không có route đọc nào có tác dụng phụ bằng không mà trả 403 với vai trò sai (vai trò viewer ở `/api/v1/vision/explorations` vẫn dừng ở 422 do validate trước), nên dùng 401 (thiếu/hỏng xác thực) cho "bị từ chối quyền". Nhánh 4xx của middleware dùng chung đường code với 403, rủi ro thấp.
- **`api.request.failed` (route ném exception)**: không có cách gây exception chưa bắt ở control-plane đang chạy mà không phải sửa code hay phá dependency (phiên chính cấm `docker compose`). Chỉ có unit test của developer (`test_health.py`).
- **`artifact.retention.completed`**: job chạy theo giờ, vòng đầu lỗi (`AttributeError`) nên chưa có vòng thành công; phải chờ phase 6 sửa lỗi.
- **Bridge (`claude-bridge`, `codex-bridge`)**: container không được rebuild (`auto-at-ui-claude-bridge-1` Up 7 giờ) và không nằm trong danh sách được phép; hai test bridge là posix-only và bị skip trên máy Windows của developer (developer chạy bản giả lập, cần xác nhận trong container Linux).
- **ruff/pytest toàn bộ, `workers/playwright`, `apps/dashboard`**: không chạy lại trong lượt QA này (prompt giới hạn lệnh được dùng); số liệu của developer: nhóm A 256 passed, nhóm B 214 passed, 174 skipped do không có Postgres host.
- **60 phút đo tiêu chí 1**: thuộc phase 7.

## Flaky / lưu ý khác

- Không có test flaky. Vòng đầu tiên tôi gửi 10 request có 2 request sai tham số (activities, activities/stream trả 422), đã bổ sung request đúng (R12); cả hai 422 vẫn được ghi đúng một dòng nên giữ làm case đường lỗi.
- Giá trị `duration_ms` của `GET /api/v1/runs` là 809 ms (route chậm nhất, lần đầu sau khi khởi động); không thuộc phạm vi phase.
- `Stress test: không cần` — thay đổi chỉ thêm một lần `perf_counter` và một lần format log mỗi request, không có vòng lặp trên tập lớn, truy vấn, lock hay transaction.
