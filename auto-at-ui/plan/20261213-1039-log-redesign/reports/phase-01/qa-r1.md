STATUS: PASS
QA VERDICT: PASS

# Phase 1 (B3) — QA vòng 1

```
QA VERDICT: PASS
GRAPH: hgraph check (không --changed) exit 0 "10 graph, 745 file source / Không có vấn đề."
       hgraph check --changed exit 1: uncovered-changed cho 202 file sửa chưa commit của cả nhánh (false positive đã biết với file tracked chưa commit; logging.py đã nằm trong 6 graph). File thật sự chưa thuộc graph nào: apps/control-plane/main.py (phase doc quyết định không thêm graph ở phase này; phase doc cấm dùng --changed).
Đã test: 16 request + 8 tiêu chí — pass 22 / fail 0 (2 tiêu chí chưa kiểm được live, không tính)
FAIL: không có
Chưa test được:
- phiên vision ngắn để có lưu lượng httpx ở temporal-worker (không có phiên đang chạy, không được chạy trên mongchiton.vn); 0 dòng httpx chỉ chứng minh lúc rảnh
- 403 thật (dùng 401), api.request.failed live (không gây được exception mà không sửa code), artifact.retention.completed (vòng đầu lỗi, chờ phase 6), bridge (không rebuild), ruff/pytest toàn bộ
Tài liệu: plan/20261213-1039-log-redesign/qa/phase-01/test-cases.md, test-report.md
```

## Kết quả chính (số đo thật, giờ UTC)

- Idle: control-plane khởi động 12:20:29Z; từ đó tới 12:31:10Z (10 phút 40 giây) không ai gọi API: 0 dòng mới (tổng log 6 dòng, đều lúc khởi động). Không thấy request nào từ dashboard (không mở/poll).
- `/healthz`: healthcheck mỗi 10 giây (~65 lần) + 1 lần curl thủ công: `grep -c healthz` = 0.
- `uvicorn.access`: 0 dòng.
- 16 request (14 GET + SSE + 1 POST; chi tiết ở test-cases.md): mỗi request đúng một dòng `api.request.completed`; 14/14 dòng đủ `method`, `route`, `path`, `status_code`, `duration_ms` (int), `correlation_id`, 14 correlation_id khác nhau.
  - `/api/v1/runs/{run_id}` và `/api/v1/runs/{run_id}/artifacts` (tiền tố đầy đủ); 404 không có route -> `unmatched`; 404 từ handler giữ mẫu route.
  - Query `?limit=5&token=SECRETQUERY` không lọt vào log (`path=/api/v1/runs`).
  - SSE `curl --max-time 4` (exit 28, 4.011 s): một dòng, 200, `duration_ms` 37 (tới khi trả header).
  - Từ chối quyền: 401 (`/api/v1/auth/me`, `/api/v1/runs` không header): có dòng, status 401.
- temporal-worker: `"event":"httpx"` = 0.

## Giá trị cho phase 6

`artifact.retention.failed` → `"error_type":"AttributeError"` (ghi lúc khởi động 12:20:28Z, 1 dòng duy nhất, không lặp). Log không chứa tên thuộc tính (phase 1 không ghi message); phase 6 phải tái hiện vòng retention để biết thuộc tính nào thiếu.

## Điều phiên chính cần biết

- Không có lỗi. Một điểm cần quyết định riêng, không phải lỗi hành vi: `main.py` chưa thuộc graph nào, nên `hgraph check --changed` sẽ luôn báo `uncovered-changed` cho nó (cộng với false positive của 200 file tracked khác).
- Cần xác nhận sau này: httpx = 0 dưới tải thật ở worker (lần chạy vision tiếp theo), và hai test bridge posix-only trong container Linux.
- Mọi request QA, bằng chứng thô: log lọc sao lưu ở `C:\Users\hen\AppData\Local\Temp\claude\s\425717187429\scratchpad\cp_logs.txt` (ngoài repo, có thể bị dọn).
- Không có tiến trình/stack nào QA mở; không rebuild, không docker compose.
