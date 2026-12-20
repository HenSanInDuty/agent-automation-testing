# Phase 4 ops (phiên chính, DB local của stack dev; không production)

Compose = `docker compose -f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml -f docker-compose.spool-volume.yml --profile claude`, `CLAUDE_BRIDGE_TOKEN_DIR=C:/Users/hen/.auto-at/claude-bridge-secrets`, chạy trong `auto-at-ui/`.
DB: `$C exec -T postgres psql -U auto_at -d auto_at`.

## 1. Kiểm compose sau khi dev sửa
- `$C config -q` -> exit 0.
- `$C config --services | grep -i temporal` -> chỉ `temporal-worker` (đúng kế hoạch, phase 5 đổi tên). `--volumes | grep temporal` -> trống.
- `grep -c temporalio pyproject.toml uv.lock` -> 0 / 0. `git diff --stat uv.lock` -> 57 dòng xoá, 0 thêm (do `uv run` tự khoá lại; dev đã kiểm `uv lock --check --offline` exit 0).

## 2. Trạng thái DB trước rebuild
- `select count(*), count(*) filter (where published_at is null) from outbox_events` -> 2507 | 0
- `alembic_version` -> `c7d9e1f3a5b8` (migration phase 1 đã áp từ trước trên DB local; không cần áp lại)
- `test_runs` theo status: failed 280, cancelled 2, errored 43, queued 7, passed 1204
- Run `queued` mà event `test.run.requested.v1` đã có `published_at`: 7

## 3. Rebuild
`$C up -d --build --remove-orphans control-plane temporal-worker` -> `temporal-1`, `temporal-ui-1`, `temporal-postgres-1` bị Removed (orphans); `control-plane` và `temporal-worker` Recreated, Started. Volume `auto-at-ui_temporal-postgres-data` và image `temporalio/*` CHƯA xoá (chờ hỏi user).

## 4. Đặt lại published_at một lần (lệnh trong plan.md)
`UPDATE outbox_events SET published_at = NULL WHERE event_type='test.run.requested.v1' AND published_at IS NOT NULL AND payload->>'run_id' IN (SELECT id::text FROM test_runs WHERE status='queued')` -> `UPDATE 7` (trước: 7 dòng đã published cho run queued; sau: 0 run queued).
Sau ~10 giây: test_runs errored 43 -> 50, queued 7 -> 0 (7 run cũ quá deadline 1200 s nên worker ghi `errored`, đúng AC6).

## 5. Xoá không hoàn tác (user duyệt 2026-12-19 qua AskUserQuestion)
- `docker volume rm auto-at-ui_temporal-postgres-data` -> đã xoá.
- `docker image rm temporalio/auto-setup:1.29.7` -> Untagged/Deleted; `docker image rm temporalio/ui:2.40.0` -> Untagged/Deleted.
- Không prune; không đụng postgres-data, clickhouse-data, redis-data, fluent-bit-buffer, makemoney, lore-admin.

## 6. `.env` thật (user bảo dọn 2026-12-19)
Xoá khối liền 14 dòng `TEMPORAL_*` (dòng 57-70, kèm dòng chú thích "Temporal and durable workflow policy"). Bản sao lưu ở scratchpad (`env.bak-phase4`). `docker compose config -q` sau đó exit 0.
