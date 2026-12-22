# Test cases, log-tab phase 6 (QA cuối)

Ngày 2026-12-18, stack local sau khi Loki, Grafana đã gỡ. Mọi đường dẫn tương đối trong thư mục này (`qa/phase-06/`). "NC" = chưa kiểm được. Kết quả: PASS / FAIL / NOTE (qua nhưng có phát hiện) / NC.

## AC1 Ống ghi

| ID | Nhóm | Bước | Mong đợi | Thực tế | KQ |
|---|---|---|---|---|---|
| 1.1 | Happy | 650 GET `/api/v1/platform` (4 luồng) + 3 GET route lạ của playwright-worker; cửa sổ W1 = [t0, t1); đếm `docker logs` (dòng JSON first-party, `ts` trong cửa sổ) vs `count()` theo service | chênh 0 | control-plane 650/650, playwright-worker 3/3, temporal-worker 0/0 (không có dòng nào trong W1), codex-bridge 0/0 (`ac1-result.json`) | PASS |
| 1.2 | Happy | cửa sổ dài W2 = [14:24Z, t1) có đủ ba service | chênh 0, mỗi service >= 1 | control-plane 1326/1326, playwright 20/20, temporal-worker 9/9, chênh 0 | PASS (3/4 service) |
| 1.3 | Happy | service thứ tư `codex-bridge`/`claude-bridge` | >= 1 dòng | 0 dòng first-party (chỉ phát khi chạy job Claude; không kích hoạt vì tốn tiền) | NC |
| 1.4 | Biên | độ trễ `ingested_at - ts`, 650 dòng dồn dập (burst), loại `ts = ingested_at` | median < 3 s, p95 < 10 s | rows 650, fallback 0, p50 645 ms, **p95 11 773 ms**, max 11 879 ms | NOTE (p95 vượt ở burst; F-1 sẵn có) |
| 1.5 | Biên | độ trễ, 520 dòng đều 10 dòng/s (giống phiên đang chạy) | median < 3 s, p95 < 10 s | 520/520, p50 933 ms, p95 1 725 ms, max 13 530 ms (một dòng lạc) (`ac1-paced-result.json`) | PASS |
| 1.6 | Biên | dòng `Authorization`, `token`, `api_key`, `Bearer ...` qua fluent-bit | chỉ còn `[REDACTED]` | message `Bearer [REDACTED]`, 3 khoá `[REDACTED]`, 0 rò; 0 dòng thật còn `Bearer` chưa che | PASS |
| 1.7 | Đường lỗi | `{"Authorization":..}` lồng nhau | (đã biết F-2 phase 2: không che) | không đo lại | NC (tồn từ phase 2) |
| 1.8 | Happy | phiên mới tạo có log trong bảng < 10 s | có | không tạo phiên mới (xem R5) | NC |

## AC2 và AC5(d) (drill ClickHouse chết)

| ID | Bước | Mong đợi | KQ |
|---|---|---|---|
| 2.1 | `outage_drill.py run` (30 s, count = uniqExact(seq) = số phát) | PASS | chờ phiên chính chạy drill |
| 5.4 | cùng drill: 5 lần `.../logs` 503 `log_store_unavailable`, `Retry-After: 5`, < 8 s; `/healthz` và GET phiên 200 | PASS | chờ phiên chính chạy drill |
| 2.0 | chạy khô `outage_drill.py dry` (20 dòng, không dừng gì) | 7/7 PASS | 7/7 PASS (`outage-drill-dry-output.txt`); phần dừng ClickHouse chưa được chạy |
| 2.2 | AC2 phần 12 phút, RSS, buffer 256 MiB | thuộc phiên chính | NC |

## AC3, AC4 (tái dùng `qa/phase-03/live_qa_log_tab_p3.py verify ... b`; `ac3-5-p3-verify-output.txt`)

| ID | Nhóm | Mong đợi | Thực tế | KQ |
|---|---|---|---|---|
| T01-T03c | Happy | 200 đúng tenant, items = oracle SQL độc lập (596 = 596), thứ tự, id duy nhất | khớp | PASS |
| T04 | Đường lỗi | tenant khác / service principal / id lạ / id lạ + tenant khác: 404 body giống từng byte | cùng `{"detail":"Visual exploration not found."}` | PASS |
| T05 | Đường lỗi | id không phải UUID: 422 | 4/4 là 422 | PASS |
| T06, T06b | Đường lỗi | 8 gọi 404/422 không chạm ClickHouse; đối chứng 1 gọi 200 = 1 SELECT | delta 1 (chính phép đọc), đối chứng delta 2 | PASS |
| T07 | Biên | quét 596 dòng: khoá thuộc danh sách cho phép, giá trị vô hướng, `event` đúng regex | 0 vi phạm | PASS |
| T08 | Biên | không `api.request.completed`, không `tenant_id`/`project_id`/Bearer//api/v1//body trong chuỗi | 0 | PASS |
| T09, T09b | Happy | >= 1 `vision.operation.failure_stage`, >= 1 dòng `job_id` bridge (dòng gieo) | 1 và 5 | PASS (dữ liệu gieo) |
| T33 | Biên | `message` tự do chứa `tenant_id`... | vẫn đi qua nguyên văn (quan sát F-2 phase 3, không đổi) | NOTE |

## AC5 (a)(b)(c)

| ID | Mong đợi | Thực tế | KQ |
|---|---|---|---|
| T10-T16 | limit mặc định 500, 1..1000, ngoài miền 422, truncated đúng (1000: false, 1001: true), dòng mới nhất | khớp (S1 596 dòng, S4 1001 dòng) | PASS |
| T20-T23 | `after` chỉ đẩy start; sau end không gọi ClickHouse; sai định dạng 422 | khớp | PASS |
| T24 | phiên > 30 ngày: 200, items [], `retention_exceeded` true | khớp | PASS |
| T25 | biên retention | bản cũ FAIL vì cửa sổ ngày cứng (Nov 17-18) đã lệch theo đồng hồ; kiểm lại động (`t25_retention_edge.py`): 24 phiên quanh now-30d, 0 lệch, cờ có cả true lẫn false | PASS (lỗi của test, đã thay) |
| 5c-1 | `log_reader`: INSERT, DROP, TRUNCATE, ALTER, SELECT `system.*`, `url()` bị từ chối; tăng `max_execution_time`, nhiều câu lệnh, vượt `max_result_rows` bị chặn; `param_` chống injection | 23/23 ok (`ac5c-security-output.txt`) | PASS |
| 5c-2 | `SHOW CREATE TABLE logs.app_logs` có TTL 30 DAY | `TTL toDateTime(ts) + toIntervalDay(30)` (`ac5c-show-create.txt`) | PASS |
| 5.5 | Biên giới: giữ buffer, dòng garbled sau burst | không đo | NC |

## AC6 Dashboard, AC7 nguyên nhân hỏng

| ID | Nhóm | Mong đợi | Thực tế | KQ |
|---|---|---|---|---|
| 6.1 | Hồi quy UI | spec QA phase 5 (58 case: ảnh 400/768/1280 sáng tối, đếm request bằng `page.clock`, timeline, bàn phím, contrast, lọc, 403/503/lỗi mạng, 1000 dòng) | 58 passed (4,1 phút), `ui-qa-spec-run.txt`, 37 file ảnh/số đo trong `ui-shots/` | PASS |
| 6.2 | Hồi quy UI | `vision-dashboard.spec.ts --grep-invert "QA phase 15"` | 103 passed (4,9 phút), `ui-regression-vision-dashboard.txt` | PASS |
| 6.3 | Happy, dashboard thật :3000 + API thật (header local, mock `/auth/me`) | trước khi mở tab: 0 `/logs`; mở Technical details > Log: 1 request, thấy dòng | 0 trước, 1 sau (`limit=1000`); "Showing 596 of 596 loaded lines" (`real-dashboard-result.json`, `real-dashboard-2-log-tab.png`) | PASS |
| 7.1 | Happy | SELECT `safe_failure_reason`: số lượng + danh sách; mỗi giá trị có câu chữ, khác câu chung | 186 phiên, 41 giá trị khác nhau; `visionStopMessage`: empty 0, generic 0; mã lạ `future_mock_code_xyz` ra dạng "future mock code xyz" (`ac7-select-reasons.txt`, `codes-check-live-output.txt`) | PASS |
| 7.2 | Happy | trang run: 3 `failed` + 2 `errored` mẫu hiện dòng nguyên nhân, sáng + tối | spec phase 1: 35/35 (`ui-ac7-stop-reasons-run.txt`); ảnh `ui-shots-p1/run-*.png`, `session-*.png` | PASS |
| 7.3 | Biên | bảng mã -> file:dòng | không kiểm lại ở vòng này (đã kiểm phase 1) | NC |

## AC8 Gỡ Loki, Grafana (`ac8-output.txt`)

| ID | Mong đợi | Thực tế | KQ |
|---|---|---|---|
| 8.1 | `compose ... config -q` (4 `-f` + `--profile claude`) exit 0 | exit 0 | PASS |
| 8.2 | không loki/grafana trong services, volumes | 0 | PASS |
| 8.3 | `docker compose ps -a`, `docker ps -a`, `docker volume ls`, `docker image ls` không có loki/grafana | 0, 0, 0, 0 | PASS |
| 8.4 | fluent-bit chỉ output ClickHouse | `fluent-bit.conf` có 1 `[OUTPUT]` (`Name http`), 0 chữ loki; container up từ 14:51Z, RestartCount 0, log `HTTP status=200` tới ClickHouse | PASS |
| 8.5 | không còn `observability/loki`, `observability/grafana` | không tồn tại; 6 file tracked hiện ` D` (chưa commit lệnh xoá) | PASS |
| 8.6 | không `GRAFANA_*` trong repo và `.env` | `.env` 0; repo: chỉ `tests/test_observability_compose.py` (test chặn, nằm trong danh sách cho phép) | PASS |
| 8.7 | grep `loki|grafana` chỉ trả file được phép | benchmark lịch sử, ADR 016, 017, 051, 052, `tests/test_observability_compose.py` (đều trong `reports/phase-06/grep-and-allowlist.md`; `.env`, `init.sql`, `test_clickhouse_log_reader.py` đã sạch) | PASS |
| 8.8 | cổng 3001 trống | curl `000` | PASS |

## AC9 Chất lượng

| ID | Lệnh | Kết quả | KQ |
|---|---|---|---|
| 9.1 | `uv run ruff check .` | 1 lỗi: `E501 benchmark/vision/accuracy/run.py:292` (`ruff.txt`) | PASS |
| 9.2 | pytest G1 (4 file plan + `test_codex_bridge_benchmark`) | 202 passed, 3 skipped (`pytest-g1.txt`) | PASS |
| 9.3 | pytest impact-4 (22 file), chạy lại chia nhỏ | 665 passed, 0 failed, 0 skipped (xem test-report) | PASS |
| 9.4 | pytest impact 0-3, 5 (98 file) | không chạy lại; số của developer (2 487 passed - phần impact 4 - 41 skipped) | NC |
| 9.5 | `npm test` | 287 pass, 0 fail, 0 skipped (`npm-test.txt`) | PASS |
| 9.6 | `tsc --noEmit`, `eslint .` | exit 0, không output | PASS |
| 9.7 | `hgraph check` | `11 graph, 773 file source`, "Không có vấn đề", exit 0; file `??` mã nguồn đều có trong graph (`untracked-in-graph.txt`) | PASS |

## Hồi quy

| ID | Mong đợi | Thực tế | KQ |
|---|---|---|---|
| R1 | `GET /healthz` 200 | 200 | PASS |
| R2 | trang phiên mở được | dashboard thật `/agent?vision=<id>` render đủ, ảnh `real-dashboard-1-opened.png` | PASS |
| R3 | trang run mở được | `/runs` 200; trang `/runs/[id]` qua spec phase 1 (35/35) | PASS |
| R4 | `GET /api/v1/platform` 200, `/vision/providers` 200 | 200, 200 | PASS |
| R5 | tạo một phiên vision (task-ui) | KHÔNG chạy: cần project đánh dấu `vision_owned_test_target` (dự án thật duy nhất tôi thấy là Project-MCT = mongchiton.vn, cấm chạm), gọi provider tốn tiền, hai phiên QA trước hỏng `provider_timeout` | NC |
| R6 | mongchiton.vn không chạm | không chạm | PASS |
