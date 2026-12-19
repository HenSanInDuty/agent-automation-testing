"""Log lines of one Vision session as the log tab shows them (ADR-052).

Pure values and limits: the store (ClickHouse) and the HTTP shape live elsewhere. The limits are
constants, not settings, so there is one source for each; `LOG_RETENTION_DAYS` is checked against
the table definition in `observability/clickhouse/init.sql` by a test.
"""

from dataclasses import dataclass, field
from datetime import datetime

LOG_MAX_LINES = 1000
LOG_DEFAULT_LINES = 500
LOG_RETENTION_DAYS = 30
# Read timeout of one query; the store's `max_execution_time` (4 s) is lower, so it answers first.
LOG_QUERY_TIMEOUT_SECONDS = 5
# Operation and job ids of one session are passed to the store; a session holds at most ~1 000.
LOG_MAX_SCOPE_IDS = 2000

_LEVELS = {
    "debug": None,
    "info": ("info", "warn", "warning", "error", "critical"),
    "warn": ("warn", "warning", "error", "critical"),
    "error": ("error", "critical"),
}


def levels_at_least(min_level: str | None) -> tuple[str, ...] | None:
    """Level names a `min_level` lets through; `None` means no filter at all."""
    return None if min_level is None else _LEVELS[min_level]


@dataclass(frozen=True)
class LogLine:
    id: str
    timestamp: datetime
    level: str
    service: str
    event: str
    message: str
    fields: dict[str, str | int | float | bool | None] = field(default_factory=dict)


@dataclass(frozen=True)
class LogPage:
    """The newest lines of a query in ascending order; `truncated` when older ones were left out."""

    lines: list[LogLine]
    truncated: bool


class LogStoreError(RuntimeError):
    """The log store cannot answer; `code` is the stable, safe reason (never store output)."""

    code = "log_store_unavailable"


class LogStoreUnavailable(LogStoreError):
    code = "log_store_unavailable"


class LogStoreTimeout(LogStoreError):
    code = "log_store_timeout"


class LogQueryTooHeavy(LogStoreError):
    code = "log_query_too_heavy"


class LogStoreMisconfigured(LogStoreError):
    code = "log_store_misconfigured"


class LogStoreUnconfigured(LogStoreError):
    code = "log_store_unconfigured"
