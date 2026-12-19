STATUS: PASS (có điều kiện: drill ClickHouse chờ phiên chính; ba mục chưa kiểm được ghi ở dưới)

# QA cuối phase 6, log-tab (2026-12-18)

Chi tiết từng case: `qa/phase-06/test-cases.md`. Báo cáo ngắn này giữ cả `test-report`. Mọi file bằng chứng nằm trong `plan/20261217-1839-log-tab/qa/phase-06/`.

## Môi trường

Kiri engine, project compose `auto-at-ui`, Loki và Grafana đã gỡ (container, volume, image), fluent-bit up từ 14:51Z (RestartCount 0) chỉ output ClickHouse, control-plane có route /logs, dashboard :3000 đã rebuild. Auth API: header local. Postgres fixture: 3 container `qa-p6-pg-5590x` (đã dừng, `--rm`). Không dừng/khởi động container nào của stack. Không chạm localhost:1000, không chạm mongchiton.vn.

## Phán quyết theo AC

| AC | KQ | Bằng chứng |
|---|---|---|
| 1 Ống ghi | PASS (3/4 service) + NOTE | `ac1-result.json`: W1 control-plane 650/650, playwright 3/3; W2 control-plane 1326/1326, playwright 20/20, temporal-worker 9/9: chênh 0. Redaction: `Bearer [REDACTED]`, 3 khoá `[REDACTED]`, 0 rò. Độ trễ đều tay (`ac1-paced-result.json`): 520 dòng p50 933 ms, p95 1 725 ms. Burst 650 dòng (`ac1-output.txt`): p50 645 ms nhưng **p95 11 773 ms (> 10 s)**: đuôi burst bị trễ phía engine (F-1 phase 2, không phải lỗi mới). codex-bridge: 0 dòng, không kích hoạt (NC). Phiên mới < 10 s: NC |
| 2 ClickHouse chết | chờ phiên chính | `outage_drill.py` + chạy khô 7/7 (`outage-drill-dry-output.txt`) |
| 3 Route, tenant | PASS | `ac3-5-p3-verify-output.txt` T01-T06b: 404 byte-giống, 422, ClickHouse SelectQuery delta 0 |
| 4 Trường, nội dung | PASS (dữ liệu gieo cho failure_stage và job_id bridge) | T07-T09b: 596 dòng, 0 vi phạm |
| 5 Giới hạn, lỗi | (a)(b)(c) PASS; (d) chờ drill | T10-T26 (T25 xem lỗi 3), `ac5c-security-output.txt` 23/23, `ac5c-show-create.txt` TTL 30 ngày |
| 6 Dashboard | PASS | `ui-qa-spec-run.txt` 58/58; `ui-regression-vision-dashboard.txt` 103 passed; dashboard thật: 0 `/logs` trước tab, 1 sau, 596 dòng hiện (`real-dashboard-result.json`, `real-dashboard-2-log-tab.png`) |
| 7 Nguyên nhân hỏng | PASS | 186 phiên, 41 giá trị `safe_failure_reason` (`ac7-select-reasons.txt`): rỗng 0, câu chung 0 (`codes-check-live-output.txt`); spec trang run 3 failed + 2 errored: 35/35 (`ui-ac7-stop-reasons-run.txt`, ảnh `ui-shots-p1/`) |
| 8 Gỡ Loki, Grafana | PASS | `ac8-output.txt` |
| 9 Chất lượng | PASS (có phần dùng số của developer) | ruff 1 lỗi cũ (`ruff.txt`); G1 202 passed 3 skipped; impact-4 665 passed 0 skipped; npm test 287/287; tsc, eslint exit 0; hgraph check exit 0 (`hgraph-check.txt`, 773 file) |

## Số liệu pytest

- G1 (`test_observability_compose`, `test_clickhouse_log_reader`, `test_session_logs`, `test_vision_logs_routes`, `test_codex_bridge_benchmark`): `202 passed, 3 skipped in 65.54s`. 3 skip = `test_codex_bridge_benchmark.py:59` và `:145` x2 "run in offline harness image" (đã biết). Không skip nào do thiếu Postgres.
- Impact-4 (22 file), chạy lại chia nhỏ, mỗi lệnh có dòng tổng: a (5 file) 300 passed; b (5) 72 passed; c: 3 file nhỏ 38 passed + `test_vision_page_batch.py` 82 passed (chia 4 lệnh theo tên test vì riêng file này chạy 6 đến 10 phút: 27 + 12 + 21 + 22); d (4) 87 passed; e (4) 86 passed. Tổng 665 passed, 0 failed, 0 skipped. Nguyên nhân hai lần timeout trước của developer: `test_vision_page_batch.py` (82 test, mỗi test 8 đến 20 s), không phải treo.
- Impact 0-3 và 5 (98 file): KHÔNG chạy lại; dùng số của developer (689, 572, 726, 192, 106 passed; 41 skipped do nền tảng Linux, RUSTFS_STRESS, CHECKLIST_SAMPLE_XLSX...). Danh sách đầy đủ 123 file: `impact-tests-all.txt`.
- Dùng plugin `pgport_env.py` (cổng fixture lấy từ `PGPORT_NEW`, vì 55437 nằm trong dải loại trừ của Windows).

## Lỗi và phát hiện

1. NOTE (F-1, không mới): burst 650 request liên tiếp làm p95 độ trễ ingest 11,8 s, vượt ngưỡng 10 s của AC1 nếu coi burst là mẫu. Với tải đều (phiên đang chạy) p95 1,7 s; max 13,5 s có một dòng lạc ở mẫu đều. Cần quyết định: AC1 đo theo tải đều hay burst.
2. NOTE: `message` tự do không bị lọc (T33, F-2 phase 3) và khoá lồng nhau không bị che (F-2 phase 2): không đổi, không thuộc phase 6.
3. Test cũ `live_qa_log_tab_p3.py` T25 có ngày cứng (Nov 17-18) nên FAIL theo thời gian; đã kiểm lại động bằng `t25_retention_edge.py` (24 phiên quanh now-30d, 0 lệch). Lỗi của test, không phải sản phẩm.
4. 6 file `observability/loki|grafana` hiện ` D` (xoá chưa commit): user quyết commit.

## Chưa kiểm được (nói thật)

- AC2 (30 s, 12 phút, RSS, trần buffer 256 MiB) và AC5(d): cần dừng ClickHouse, việc của phiên chính. Chạy: `uv run python plan/20261217-1839-log-tab/qa/phase-06/outage_drill.py run` (ghi `outage-drill-output.txt`). Phần dừng/bật và nhánh 503 của script chưa từng được chạy thật (chỉ chạy khô): nếu drill báo FAIL ở D1-D6, kiểm script trước (đọc header đã hạ chữ thường).
- Dịch vụ thứ tư codex-bridge không có dòng nào trong bảng (không có job Claude); ống ghi của nó chỉ kiểm bằng dòng gieo ở phase 3.
- Tạo phiên vision mới (task-ui) và "phiên mới có log < 10 s": KHÔNG chạy. Dự án duy nhất tôi thấy là Project-MCT (mongchiton.vn, cấm chạm); tạo phiên tốn provider và ghi Postgres; hai phiên QA trước hỏng `provider_timeout`. Không báo PASS cho mục này. Thay bằng: dashboard thật mở phiên có sẵn, tab Log 1 request, 596 dòng.
- Bảng mã -> file:dòng của AC7 (đã kiểm phase 1), pytest impact 0-3 và 5 (số của developer), `ts` rơi về `ingested_at` với bridge thật.
- Dữ liệu log của phiên thật trong dashboard là dòng gieo (phase 3); phiên thật gần đây không có log trong ClickHouse (kho chỉ có từ 2026-12-17).

## Dọn

3 container Postgres fixture dừng; không còn `qa-p6-*`. Dòng thử còn trong ClickHouse (TTL 30 ngày): service `qa-p6` (1), `qa-p6-drill` (20), plus 1 170 dòng control-plane từ mẫu đo. Không có dev server nào còn chạy (Playwright tự đóng 3108). Không đụng `.env`, không commit.

QA VERDICT: PASS có điều kiện (phiên chính chạy `outage_drill.py run` và quyết định hai NOTE trên; mục tạo phiên mới chưa kiểm được)
GRAPH: `hgraph check` exit 0, "11 graph, 773 file source, Không có vấn đề."
Đã test: xem test-cases.md (khoảng 80 case, 0 FAIL của sản phẩm; NC liệt kê ở trên)
Tài liệu: `qa/phase-06/test-cases.md`, file này, automation `qa/phase-06/{outage_drill.py, live_qa_ac1.py, pgport_env.py, t25_retention_edge.py, codes-check-live.mts, real-dashboard.mjs}`
