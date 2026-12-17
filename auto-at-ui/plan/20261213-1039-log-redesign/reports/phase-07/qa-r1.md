STATUS: FAIL

# Phase 7 — QA vòng 1

```
QA VERDICT: FAIL
GRAPH: `hgraph check` exit 0 "10 graph, 748 file source / Không có vấn đề". `hgraph check --changed` exit 1: 246 uncovered-changed (cây bẩn chưa commit, false positive đã biết; không drift/stale; phase doc cấm dùng --changed).
Đã test: 32 case — pass 27 / fail 2 / không đo 3 (kèm ghi nhận hgraph --changed)
FAIL:
- P7-12a (tiêu chí 12) — `uv run pytest tests/test_playwright_worker_compose.py` → run pass không còn trace/video mặc định; test kỳ vọng tập `artifact_kinds` có `trace`, `video` (tests/test_playwright_worker_compose.py:197) vs không có → hỏng MỚI so mốc. Phase sở hữu: 2 (be-developer) — cập nhật kỳ vọng. Bằng chứng: reports/phase-07/pytest-c4.txt
- P7-12b (tiêu chí 12) — `uv run ruff check .` → 1 lỗi sẵn vs 7 lỗi; 6 mới ở `qa/phase-06/s3ro-readonly-probe.py` và `tests/live_qa_log_redesign_p5.py` (file QA, không phải sản phẩm). Phase sở hữu: QA phase 5/6 (sửa hoặc loại khỏi ruff). Bằng chứng: reports/phase-07/ruff.txt
Chưa test được:
- Tiêu chí 6 ảnh bốn loại phiên: không chụp lại (unit 249/249 pass).
- 15 test cuối của test_vision_page_batch.py: quá thời gian; spec phase 10 của worker (~76 test): thư mục .pytest-artifacts/phase-10/sources không đọc được.
- max-size trên Kiri, mặc định trên Docker thật; /healthz >= 400; dòng level=error thật; 3 phiên "trước" cùng task; mongchiton.vn (không chạy, theo chỉ dẫn).
Tài liệu: plan/20261213-1039-log-redesign/qa/phase-07/test-cases.md, test-report.md; reports/phase-07/measurements-after.md
```

## Tiêu chí

| # | Kết quả |
|---|---|
| 1 | ĐẠT: 0 dòng info trong 60 phút 12 giây (15:54:34Z–16:54:46Z). Lần đo đầu bị test compose của pytest làm nhiễu lúc 15:28Z, đo lại. |
| 2 | ĐẠT (không đo `/healthz` >= 400) |
| 3 | ĐẠT; không có dòng error live để kiểm `error_type` |
| 4 | ĐẠT (hai phiên, ba service) |
| 5 | ĐẠT: 21 so 31 (-32%); 33 phiên trung vị 17; nền là 7 ngày, không phải 3 phiên cùng task |
| 6 | ĐẠT phần unit; ảnh KHÔNG ĐO |
| 7 | ĐẠT |
| 8 | ĐẠT |
| 9 | ĐẠT: 100 xoá, 3 415 → 3 315, failed 0 |
| 10 | ĐẠT ở mức cấu hình; Kiri không đo được |
| 11 | ĐẠT |
| 12 | KHÔNG ĐẠT (xem FAIL) |
| Hồi quy task-ui | STABLE 30/30 giống r5 |
| Thời gian một bước | không dài hơn nền: chu kỳ p50 5.90 s (nền 11.37), `codex` p50 4.82 s (6.55), `duration_ms` p50 1.41 s |

## Điều phiên chính cần biết

- Test `test_playwright_worker_compose` ghi vào DB và gọi API của stack đang chạy; chạy pytest trong lúc đo tiêu chí 1 sẽ làm hỏng phép đo.
- ADR-051 mục "Hệ quả" nên ghi số thật: 0 dòng info/giờ khi yên, 17 `activity_events`/phiên trung vị trên fixture.
- Chưa dọn dữ liệu QA trong DB local. Fixture Postgres đã dừng.
