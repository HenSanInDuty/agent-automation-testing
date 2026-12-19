# Pinned minor line (26.8 is the LTS line). Docker Hub rebuilds a tag every day, so the digest is in ADR-052.
FROM clickhouse/clickhouse-server:26.8.51

COPY config.xml /etc/clickhouse-server/config.d/log-store.xml
COPY users.xml /etc/clickhouse-server/users.d/log-store-users.xml
# Runs once, on an empty data directory (the image's entrypoint). The statements are idempotent.
COPY init.sql /docker-entrypoint-initdb.d/init.sql
