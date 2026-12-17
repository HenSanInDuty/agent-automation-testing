---
phase: 3
title: "Ống thu log tới Loki"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [1, 2]
---

## Mục tiêu

Log của bốn service dự án tới được Loki trên máy này, file log container có giới hạn kích thước, và các service hạ tầng không tự ghi ở mức info.

Số đo nền: Loki không nhận dòng nào từ 2026-11-22. `docker info` cho `Name: kiri`, `Docker Root Dir: /var/lib/kiri`; `docker inspect` cho đường dẫn log của container là `/var/lib/kiri-daemon/.local/share/kiri/containers/<id>/container.log`, trong khi fluent-bit mount và tail `/var/lib/docker/containers/*/*-json.log`. Log của fluent-bit không có dòng `inotify_fs_add` nào. Loki tự ghi 210 nghìn dòng info và Temporal 25 nghìn dòng trong 9 giờ; không service nào có tuỳ chọn `logging`.

## Database Impact

Không đụng.

## File liên quan

Sửa:
- `observability/fluent-bit/fluent-bit.conf` — `[INPUT] Path`.
- `observability/loki/loki-config.yaml` — thêm `server.log_level: warn`.
- `docker-compose.yml` — mount thư mục log cho `fluent-bit`; tuỳ chọn `logging` cho mọi service; mức log của `temporal`.
- `docker-compose.codex.yml` (**đang có thay đổi chưa commit**), `docker-compose.agent-loop.yml`, `docker-compose.spool-volume.yml` — tuỳ chọn `logging` cho các service chỉ khai báo ở đó: `codex-bridge`, `claude-bridge`, `task-target`, `spool-init`. Anchor YAML không dùng được xuyên file, nên mỗi file có khối `logging` riêng.
- `docker-compose.dev.yml` — chỉ khi nó ghi đè service liên quan.
- `.env.example` — khai báo biến đường dẫn log (đang có thay đổi chưa commit, sửa chồng lên).
- `README.md` hoặc `docs/` mục chạy local — một đoạn về biến mới cho Kiri (đang có thay đổi chưa commit).
- `tests/test_observability_compose.py` — test này ghim nguyên văn cấu hình (dòng 7-43).

Không tạo file mới. Không sửa `observability/fluent-bit/redact.lua`, `parsers.conf`, dashboard Grafana.

## Luồng dữ liệu của phase này

stdout của container → file log của engine (Docker: `<root>/containers/<id>/<id>-json.log`; Kiri: `…/containers/<id>/container.log`) → fluent-bit `tail` → parser `docker` → parser `first_party_json` → `redact.lua` (loại mọi record không có `service`, `environment`, `level`) → Loki (label `service`, `environment`, `level`) → Grafana "run investigation". Bất đồng bộ, ngoài tiến trình của service.

## Convention áp dụng

`AGENTS.md`:
- "Code organization rules": biến môi trường của ứng dụng chỉ đọc ở `config.py`. Biến ở phase này là biến thay thế của **compose** (không phải của ứng dụng), nên không thêm vào `config.py`.
- "Boundaries requiring user direction": thời hạn giữ dữ liệu — không đổi `retention` của Loki (720 giờ, theo ADR-006).

## Graph liên quan

- Không graph nào phủ `observability/**` và các file compose. Không thêm hay xoá file. Chạy `hgraph check` sau khi xong, đọc exit code trực tiếp.

## Các bước thực hiện

1. Xác nhận lại trên máy: `docker inspect auto-at-ui-control-plane-1 -f '{{.LogPath}}'` và định dạng một dòng trong file đó (JSON kiểu Docker `{"log":…,"stream":…,"time":…}` hay dạng khác). Nếu agent không đọc được file trong VM của engine thì ghi `NEEDS_PERMISSION` kèm lệnh; phiên chính sẽ chạy và đưa lại kết quả. **Định dạng dòng quyết định parser**: nếu không phải JSON kiểu Docker thì parser `docker` ở `[INPUT]` phải đổi theo, và việc đó nằm trong phase này (`parsers.conf` khi ấy được phép sửa; ghi rõ trong báo cáo).
2. `docker-compose.yml`, service `fluent-bit`: thay mount cứng `/var/lib/docker/containers` bằng `${CONTAINER_LOG_DIR:-/var/lib/docker/containers}` (chỉ đọc), và truyền `CONTAINER_LOG_GLOB` (mặc định `*/*-json.log`) vào môi trường của fluent-bit.
3. `fluent-bit.conf`: `Path /var/lib/docker/containers/${CONTAINER_LOG_GLOB}` (fluent-bit hỗ trợ `${VAR}` trong file cấu hình). Giữ `Read_from_Head On`, `Refresh_Interval 5`, `DB /buffers/tail.db`, `Tag`, label — test đang ghim các chuỗi này.
4. `.env.example`: thêm hai biến kèm giá trị cho Docker (mặc định) và ví dụ cho Kiri lấy từ bước 1.
5. `docker-compose.yml`: thêm một anchor `x-logging` (`driver: json-file`, `options: max-size: "10m", max-file: "3"`) và gắn cho mọi service. Trong ba file overlay, gắn cùng tuỳ chọn cho các service chỉ khai báo ở đó (`codex-bridge`, `claude-bridge`, `task-target`, `spool-init`); service đã có ở `docker-compose.yml` thừa hưởng qua cơ chế gộp của compose, không khai lại. Nếu engine Kiri bỏ qua tuỳ chọn này thì ghi rõ trong báo cáo (kiểm bằng `docker inspect -f '{{.HostConfig.LogConfig}}'` sau khi dựng lại một service).
6. `loki-config.yaml`: `server: log_level: warn` (gộp vào khối `server` sẵn có nếu có).
7. Service `temporal`: đặt mức log `warn` bằng biến môi trường mà image đang dùng hỗ trợ (xem tài liệu của đúng image và tag trong compose trước khi đặt; nếu image không hỗ trợ thì bỏ bước này và ghi vào báo cáo, không đổi image).
8. `tests/test_observability_compose.py`: cập nhật các khẳng định về `Path` và mount theo cấu hình mới; thêm khẳng định mọi service khai báo lần đầu trong `docker-compose.yml`, `docker-compose.codex.yml`, `docker-compose.agent-loop.yml`, `docker-compose.spool-volume.yml` có khối `logging` với `max-size` (test hiện chỉ đọc `docker-compose.yml`, dòng 20).
9. Viết đoạn hướng dẫn ngắn (README hoặc doc chạy local sẵn có): hai biến, cách lấy giá trị bằng `docker inspect`, và câu lệnh kiểm tra ở mục QA.
10. `uv run pytest tests/test_observability_compose.py` rồi cả bộ.

## Unit test phải viết

- `fluent-bit.conf` có `Path` dùng `${CONTAINER_LOG_GLOB}` và vẫn giữ `Read_from_Head On`, `DB /buffers/tail.db`, dòng `Labels` như cũ.
- `docker-compose.yml`: service `fluent-bit` mount `${CONTAINER_LOG_DIR:-/var/lib/docker/containers}`.
- Bốn file compose: mọi service khai báo lần đầu ở file nào thì có `logging.options.max-size` ở file đó.
- `loki-config.yaml` có `server.log_level == "warn"`.
- `.env.example` có `CONTAINER_LOG_DIR` và `CONTAINER_LOG_GLOB`.

## Tiêu chí xong (checklist)

- [ ] Với biến đặt cho Kiri, log fluent-bit có dòng theo dõi file (`inotify_fs_add` hoặc tương đương) cho container của dự án.
- [ ] Truy vấn Loki `sum by (service) (count_over_time({service=~"auto-at-.+"}[15m]))` trả số > 0 cho control-plane sau khi gọi vài API.
- [ ] Không đặt biến nào thì cấu hình giống hệt trước đây trên Docker (đường dẫn mặc định).
- [ ] Mọi service có giới hạn file log, hoặc báo cáo ghi rõ engine không hỗ trợ.
- [ ] Loki không còn ghi dòng mức info.
- [ ] `tests/test_observability_compose.py` và cả bộ pytest qua.

QA (bắt buộc), sau khi phiên chính dựng lại `fluent-bit`, `loki` (và `temporal` nếu đổi). Phiên chính xoá volume `fluent-bit-buffer` trước khi dựng lại để `tail.db` cũ không giữ vị trí của đường dẫn cũ:
- **Chứng cứ dương trước:** gọi 3 request API có `X-Correlation-Id` tự đặt; trong 30 giây truy vấn Loki theo id đó (chạy `wget` trong container `loki`; cổng 3100 trên host thuộc dự án khác) phải thấy dòng `api.request.completed`.
- Chạy một phiên agent loop ngắn trên fixture task-ui; truy vấn `{service=~"auto-at-.+"} |= "<id phiên>"` phải ra dòng của `auto-at-control-plane` (trường `path` chứa id) và `auto-at-playwright-worker` (trường `session_id`). Dòng của `auto-at-temporal-worker` mang id phiên chỉ có sau phase 4; ở đây chỉ cần `count_over_time({service="auto-at-temporal-worker"}[15m]) > 0`. Tiêu chí 4 đầy đủ do phase 7 kiểm.
- Mở panel "Session / correlation / trace / run search" trong Grafana với id đó, chụp ảnh làm bằng chứng.
- **Sau khi đã có chứng cứ dương:** `count_over_time({service!~"auto-at-.+"}[15m])` rỗng (log của container ngoài dự án như makemoney, lore-admin không vào Loki).
- `docker inspect -f '{{.HostConfig.LogConfig}}'` trên hai container vừa dựng lại: ghi kết quả. Nếu Kiri bỏ qua `max-size`, tiêu chí 10 ghi "đạt ở mức cấu hình, không đo được trên Kiri".
- Engine Docker thường không có trong môi trường này: hành vi mặc định (không đặt biến) chỉ kiểm bằng test cấu hình; ghi KHÔNG ĐO trên Docker.

## Rủi ro & tín hiệu nhận biết hỏng

- `Read_from_Head On` với `tail.db` rỗng cho đường dẫn mới: lần đầu fluent-bit đọc lại toàn bộ file log hiện có của mọi container trên máy (vài chục MB). Record ngoài dự án bị `redact.lua` loại, nhưng log cũ của dự án sẽ vào Loki một lần với timestamp cũ; Loki có thể từ chối dòng quá cũ (`reject_old_samples`). Tín hiệu: lỗi 400 trong log fluent-bit ngay sau khi dựng lại. Chấp nhận được; ghi lại trong báo cáo.
- File log của Kiri nằm trong VM của engine; mount từ compose chỉ hoạt động nếu engine cho phép mount đường dẫn đó (hiện `/var/lib/docker/containers` mount được nhưng rỗng). Tín hiệu: thư mục mount rỗng. Khi đó dừng, ghi `STATUS: BLOCKED` kèm bằng chứng; không đổi sang cách thu log khác khi chưa hỏi user.
- Đường dẫn của Kiri có thể đổi sau khi Kiri cập nhật: vì vậy là biến, không viết cứng.
- Thêm `logging` cho mọi service buộc dựng lại container khi `up`; phiên chính làm việc này, agent không tự `docker compose up`.
