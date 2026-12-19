# Baseline phase 2 (2026-12-17, phiên chính)

- Cây git: file của phase 2 (`fluent-bit.conf`, `docker-compose.yml`, `.env.example`, `tests/test_observability_compose.py`) sạch so với HEAD 7f51706; chỉ có 3 file dashboard + 2 file graph + 1 spec playwright của phase 1 là mới.
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_observability_compose.py`: 5 passed, 0 skipped (0.18 s).
- Image `clickhouse/clickhouse-server:26.8.51` (281 MB) còn trên máy.
- `docker stats` (stack đang chạy, lúc rảnh): control-plane 178.9 MiB, grafana 129.2 MiB, fluent-bit 19.9 MiB, loki 81.5 MiB.
- Baseline pytest cho phase 3 (`config.py`, `router.py`, `repositories.py`) sẽ lưu ở `reports/phase-03/test-baseline.md`.
