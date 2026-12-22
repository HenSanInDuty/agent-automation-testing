# Phase 7 — ops của phiên chính (2026-12-19)
- Mở đầu: `docker exec` / `docker compose exec` / `docker run --rm` (attach) trả `unable to upgrade to tcp, received 503` trên mọi container (đã có từ phase 5).
- User duyệt "tôi restart Kiri giúp": chạy `kiri engine restart` (16:21-16:23). Mọi container (auto-at-ui, makemoney, lore-admin) lên lại, healthy. `docker exec` vẫn 503.
- Sau đó `docker compose build job-worker` và `up --build` lỗi: `Kiri's engine did not start: No file descriptors available (os error 24)` (engine báo cạn file descriptor; `docker ps` vẫn chạy). `kiri start` xong vẫn lặp lại.
- Stack hiện chạy: build CŨ (service `temporal-worker`, chưa phải `job-worker`). Chưa rebuild, chưa chạy AC nào của phase 7. Không có thay đổi sản phẩm nào trong phase 7.
- Chưa thể: rebuild tên mới (AC 8, 10 sau đổi tên), fixture Postgres (AC 9, 11, test DB), ClickHouse client (AC 10 log).

## Cập nhật 2026-12-20 (sau khi user tắt/bật lại Kiri; exec chạy lại)
- `up -d --build --remove-orphans job-worker control-plane`: xong; `temporal-worker` cũ bị gỡ (orphan). Stack: job-worker-1 + control-plane-1 chạy bản cây cuối.
- Postgres fixture `agent-task-fixture-postgres` (không publish cổng) + proxy host `pgproxy.py` cổng 55800 (đã chạy sẵn từ phase trước, dùng lại, đi qua `docker exec nc`); plugin `pgredirect.py`, bản sao ở scratchpad `C:/Users/hen/AppData/Local/Temp/claude/s/011962314484/scratchpad` (PYTHONPATH). Dọn sau phase.
- Kịch bản live: `qa/phase-07/run-live.sh all` (bản sao phase 4, đổi tên service sang job-worker, preflight không còn temporal*). Evidence: `qa/phase-07/evidence/*`.
- Lần chạy đầu: ac4 2 CHECK FAIL (gap >= T + backoff - 0.5) vì T đo ở lần thử 3 = 10,01 s (lần này kết nối tới runner đã dừng treo 10 s thay vì 5 s) trong khi lần 1-2 chỉ ~5 s: lỗi đo của script, không phải của sản phẩm (gap 6,09 / 7,04 s, poll lag 0,04 s, attempts=3). Giữ bản đó ở `evidence/ac4-first-run.txt`; chạy lại ac4: 16 pass / 0 fail (T = 5,01 s; gap 6,05 / 7,05 s; `evidence/ac4.txt`, `ac4-rerun.log`).
- Tất cả AC khác lần chạy đầu: pass hết (preflight 13, ac2 14, ac3 10, ac5 7, ac6 17, ac7 16, ac8a 6, ac8b 5, ac8c 6, ac10 5).
- AC 1 phần docker: `reports/phase-07/compose-ac1.txt`.
