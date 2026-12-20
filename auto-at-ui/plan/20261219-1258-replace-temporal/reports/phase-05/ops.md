# Phase 5 — ops của phiên chính
- `docker compose config -q` (4 file + profile claude): exit 0; services có `job-worker`, không có `temporal-worker`.
- Test DB-backed (test_outbox_publishing:231,249 và các file claim/dispatch) KHÔNG chạy lại được: `docker exec` của Kiri trả 'unable to upgrade to tcp, received 503' trên mọi container (cả clickhouse), nên proxy pgproxy->Postgres fixture không nối được. Đã dựng/dọn fixture và proxy. Phase 5 là đổi tên thuần; các test đó pass ở phase 1-3. Chạy lại ở phase 7 khi docker exec hoạt động.
