# Migrate DB local (user duyệt 2026-12-19, phiên chính)
$ CODEX_BRIDGE_ENABLED=false uv run alembic upgrade head
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade e2a4c6d8f0b1 -> c7d9e1f3a5b8, outbox claim and lease columns for the run dispatch queue
exit=0
c7d9e1f3a5b8
id payload published_at created_at attempts lease_expires_at next_attempt_at correlation_id causation_id event_type schema_version last_error tenant_id idempotency_key claimed_by 