CREATE DATABASE IF NOT EXISTS logs;

-- fluent-bit writes only `body`; every other column is derived from it on INSERT. A new log field is
-- `ALTER TABLE logs.app_logs ADD COLUMN ... MATERIALIZED JSONExtractString(body, '...')` (old rows included).
CREATE TABLE IF NOT EXISTS logs.app_logs
(
    -- JSON of the log line after redact.lua.
    body           String CODEC(ZSTD(3)),
    ingested_at    DateTime64(3, 'UTC') DEFAULT now64(3),

    -- `ts` is when the line was emitted (body.timestamp); ingested_at only when it cannot be parsed.
    ts             DateTime64(3, 'UTC') MATERIALIZED coalesce(parseDateTime64BestEffortOrNull(JSONExtractString(body, 'timestamp'), 3, 'UTC'), ingested_at),
    service        LowCardinality(String) MATERIALIZED JSONExtractString(body, 'service'),
    environment    LowCardinality(String) MATERIALIZED JSONExtractString(body, 'environment'),
    level          LowCardinality(String) MATERIALIZED JSONExtractString(body, 'level'),
    event          LowCardinality(String) MATERIALIZED JSONExtractString(body, 'event'),
    message        String MATERIALIZED JSONExtractString(body, 'message'),
    session_id     String MATERIALIZED JSONExtractString(body, 'session_id'),
    run_id         String MATERIALIZED JSONExtractString(body, 'run_id'),
    operation_id   String MATERIALIZED JSONExtractString(body, 'operation_id'),
    job_id         String MATERIALIZED JSONExtractString(body, 'job_id'),
    correlation_id String MATERIALIZED JSONExtractString(body, 'correlation_id'),

    -- Only the columns a query filters by (run_id and correlation_id are for the operator).
    INDEX idx_session   session_id   TYPE bloom_filter(0.01) GRANULARITY 1,
    INDEX idx_operation operation_id TYPE bloom_filter(0.01) GRANULARITY 1,
    INDEX idx_job       job_id       TYPE bloom_filter(0.01) GRANULARITY 1
)
ENGINE = MergeTree
PARTITION BY toDate(ts)
ORDER BY (toStartOfHour(ts), service, ts)
-- Logs are kept 30 days (720h); whole day-partitions are dropped.
TTL toDateTime(ts) + INTERVAL 30 DAY DELETE
SETTINGS ttl_only_drop_parts = 1, index_granularity = 8192;
