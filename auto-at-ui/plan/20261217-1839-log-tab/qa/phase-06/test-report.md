STATUS: PASS có điều kiện

Báo cáo đầy đủ (phán quyết, bảng AC, số pytest, lỗi, chưa kiểm được): `../../reports/phase-06/qa-r1.md`.
Từng case: `test-cases.md` (cùng thư mục). Chờ phiên chính: `outage_drill.py run` (AC2 30 s và AC5d).

## Kết quả drill của phiên chính (2026-12-18)

Phiên chính chạy `outage_drill.py run` (output: `outage-drill-output.txt`, batch `drill-6a662e5b`). ClickHouse (`auto-at-ui-clickhouse-1`) dừng 30,3 s.

| Mục | Kết quả |
|---|---|
| Phát, lưu, trùng (A1-A3) | 240 phát = 240 `count()` = 240 `uniqExact(seq)`: không mất, không trùng |
| fluent-bit (A4) | `RestartCount` 0 |
| `/logs` khi ClickHouse chết (D1-D5) | 503 `log_store_unavailable`, `Retry-After: 5`, 2,06 đến 2,09 s; `/healthz` 200, GET phiên 200 |
| Chậm nhất (D6) | 2,09 s (ngưỡng < 8 s) |
| Sau khi bật lại (U1-U2) | ClickHouse trả lời sau 13,2 s; `/logs` 200 sau 0,10 s |
| Tổng | 15/15 PASS (P1-P3, D1-D6, U1-U2, A1-A4) |

Điều kiện của QA (AC2 30 s và AC5d) đã đóng. Trạng thái cuối của QA: **PASS**, kèm các mục chưa kiểm được ở `qa-r1.md`: tạo phiên task-ui mới và "phiên mới có log < 10 s", trần buffer 256 MiB, pytest impact nhóm 0 đến 3 và 5 (số của developer), trình đọc màn hình thật, dịch vụ codex-bridge 0 dòng. Hai NOTE (p95 burst 11,8 s so với ngưỡng 10 s; skip nền tảng nên "skipped = 0" không đạt nguyên văn) chờ user quyết.

QA VERDICT: PASS
