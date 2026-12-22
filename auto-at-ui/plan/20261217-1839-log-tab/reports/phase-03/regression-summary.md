# Hồi quy phase 3 (phiên chính)

Lệnh: pytest trên 68 file của `hgraph impact` (config.py, router.py, repositories.py + tests/test_codex_bridge_benchmark.py, `impact-tests.txt`) cộng 4 file test của phase, với `-p pgport_rewrite` (Postgres fixture 55900). Kết quả thô: `regression-68.txt`.

- 1 failed, 1 524 passed, 4 skipped, 3 xfailed. (Tổng thời gian ghi 6 giờ 15 phút vì máy ngủ giữa chừng; chạy thật khoảng 1 giờ.)
- Fail duy nhất: `tests/test_codex_bridge_end_to_end.py::test_codex_browser_jobs_bindings_and_safe_stops[invalid]` — "stale or expired visual session lease" (repositories.py:971). Đồng hồ máy nhảy hàng giờ lúc đang chạy nên lease hết hạn. Chạy lại riêng file này: 2 passed. Coi là nhiễu do giờ máy, không phải lỗi của phase.
- 4 skip đều không phải do thiếu Postgres fixture: `test_codex_bridge_benchmark.py:59,145` ("run in offline harness image"), `test_codex_bridge_service.py:210` ("Linux Compose producer flock contention"). Không ảnh hưởng 4 file của phase (skipped = 0).
- Một phần các file chạy khi dev vòng 2 đang sửa `clickhouse.py`: pytest 4 file của phase đã chạy lại sau bản sửa (194 passed, 0 skipped; leader r2 và QA r2 xác nhận).
