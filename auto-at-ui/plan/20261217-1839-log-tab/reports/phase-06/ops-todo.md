# Phase 6: việc phiên chính phải làm tay (agent be-developer không làm)

Chạy trong `auto-at-ui/`. Hai container loki, grafana đã được `docker rm -f` (bước 2, phiên chính). Mọi `docker compose exec` dùng `-T`.

## A. Cần user đồng ý riêng, ngay trước lệnh (không hoàn tác) — bước 7

1. Kiểm tên thật, không dùng `prune`:
   `docker volume ls --format '{{.Name}}' | grep -E 'loki|grafana'`
   (kỳ vọng đúng hai dòng: `auto-at-ui_loki-data`, `auto-at-ui_grafana-data`; có tên khác thì dừng và hỏi.)
2. Hỏi user (AskUserQuestion), rồi:
   `docker volume rm auto-at-ui_loki-data auto-at-ui_grafana-data`
3. `docker image ls --format '{{.Repository}}:{{.Tag}}' | grep -E 'auto-at-(loki|grafana)'` rồi
   `docker image rm auto-at-loki:local auto-at-grafana:local`
4. Ghi từng lệnh và kết quả vào `reports/phase-06/ops.md`.
5. Không động `auto-at-ui_fluent-bit-buffer` (xoá sẽ nhân đôi dòng) và `auto-at-ui_clickhouse-data` (kho log duy nhất từ giờ).

## B. `.env` thật (không vào git, agent không sửa): xoá 3 khoá, hỏi user trước

`.env` còn đúng 3 dòng cho Grafana (tên khoá; không in giá trị): `GRAFANA_PORT`, `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`.
Compose đã không đọc chúng nữa, nên giữ lại không hỏng gì; chỉ làm `grep -rIl -i grafana .` (AC8) còn trả `.env`. Dọn bằng tay hoặc ghi vì sao giữ:
`grep -n GRAFANA_ .env | cut -d= -f1` (xem dòng), rồi xoá ba dòng đó trong editor.
Các khoá `CLICKHOUSE_*`, `CONTAINER_LOG_*` giữ nguyên.

## C. Dựng lại fluent-bit (bước 8) — fluent-bit đang chạy cấu hình cũ có output Loki

```
export CLAUDE_BRIDGE_TOKEN_DIR=C:/Users/hen/.auto-at/claude-bridge-secrets
F="-f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml -f docker-compose.spool-volume.yml --profile claude"
docker compose $F up -d --build fluent-bit
```

`depends_on` của fluent-bit chỉ còn `clickhouse`. Nếu compose than phiền "orphan" cho loki/grafana thì kệ (container đã bị xoá), không dùng `--remove-orphans` khi chưa đọc danh sách nó định xoá.
Không dựng lại `fluent-bit-buffer`. Image control-plane, dashboard không đổi code ở phase 6 (chỉ đổi `docker-compose.yml`): không cần rebuild.

## D. Lệnh kiểm sau khi dựng lại

```
docker compose $F ps                                  # không có loki, grafana; fluent-bit Up
docker compose $F logs --since 2m fluent-bit | grep -i -E "error|loki|warn" | head    # kỳ vọng: không có "loki", không [error] lặp
docker inspect auto-at-ui-fluent-bit-1 -f '{{.RestartCount}}'                           # 0
docker compose $F exec -T clickhouse clickhouse-client -q "SELECT service, count(), max(ingested_at) FROM logs.app_logs WHERE ingested_at > now() - INTERVAL 2 MINUTE GROUP BY service"
                                                      # có dòng mới của ít nhất control-plane sau khi gọi một API (curl http://localhost:7000/api/v1/platform)
docker volume ls --format '{{.Name}}' | grep -c -E 'loki|grafana'                         # 0 (sau bước A)
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:7000/healthz                    # 200
docker compose $F config -q; echo $?                  # 0 (agent đã chạy: exit 0)
```

Cổng 3001 (Grafana) trống sau bước A/C: `curl -s -m 3 -o /dev/null -w '%{http_code}\n' http://localhost:3001` kỳ vọng `000`.

## E. QA cuối (phiên chính, theo phase file)

AC1/AC2/AC5 một mẫu đo lại (dừng ClickHouse 30 giây: `count()` = `uniqExact(seq)`; 503 dưới 8 giây), AC3/4, AC6/7 trên trình duyệt, hồi quy trang phiên/run, task-ui một phiên, bộ Playwright `vision-dashboard.spec.ts` qua harness. Còn nợ từ phase 2: thử chạm trần buffer 256 MiB (chưa làm), khung nhìn 12 phút chỉ có một mẫu buffer.
Dừng container Postgres fixture nếu còn: `docker ps --filter name=agent-task-fixture-postgres`.
