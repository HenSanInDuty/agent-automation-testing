"""Log lines of one Vision session for a viewer who may read it (ADR-052).

Postgres decides who may read the session and which time window and ids its lines can carry; the
log store holds no tenant, so nothing a caller sends widens that window. The database transaction
is closed before the log store is asked.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from domain.authorization import Permission, Principal
from domain.log_lines import (
    LOG_MAX_LINES,
    LOG_RETENTION_DAYS,
    LogLine,
    LogStoreUnconfigured,
    levels_at_least,
)
from domain.ports import LogReader

from application.vision_replay import VisionReplay

LEAD = timedelta(seconds=30)
TAIL = timedelta(minutes=2)
MAX_WINDOW = timedelta(hours=24)
# A line reaches the store 0.6 to 3 s after it was written, so an `after` from the newest line
# seen must look back a little; the client drops what it already has by `id`.
LOOKBACK = timedelta(seconds=5)
LIVE_STATES = frozenset({"queued", "running"})


@dataclass(frozen=True)
class SessionLogResult:
    lines: list[LogLine]
    truncated: bool
    window_from: datetime
    window_to: datetime
    retention_exceeded: bool


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class SessionLogs:
    """`sessions` yields the repository in one short transaction; `reader` is None when unset."""

    def __init__(
        self,
        sessions: Callable[[], AbstractContextManager],
        reader: LogReader | None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._sessions, self._reader, self._now = sessions, reader, now

    async def read(
        self,
        *,
        tenant_id: str,
        principal: Principal,
        session_id: UUID,
        limit: int,
        after: datetime | None = None,
        min_level: str | None = None,
    ) -> SessionLogResult:
        if not 1 <= limit <= LOG_MAX_LINES:
            raise ValueError("limit is out of range")
        with self._sessions() as sessions:
            record = VisionReplay(sessions, None, None)._session(
                tenant_id, principal, session_id, Permission.READ
            )
            created, updated, state = _utc(record.created_at), _utc(record.updated_at), record.state
            operation_ids, job_ids = sessions.log_scope_ids(tenant_id, session_id)
        if self._reader is None:
            raise LogStoreUnconfigured
        now = self._now()
        start, end = self._window(created, updated, state, now)
        if end < now - timedelta(days=LOG_RETENTION_DAYS):
            return SessionLogResult([], False, min(start, end), end, True)
        start = self._narrow(start, after)
        if start > end:
            return SessionLogResult([], False, start, end, False)
        page = await self._reader.read(
            session_id=str(session_id), operation_ids=operation_ids, job_ids=job_ids,
            start=start, end=end, limit=limit, levels=levels_at_least(min_level),
        )
        return SessionLogResult(page.lines, page.truncated, start, end, False)

    @staticmethod
    def _window(created, updated, state, now) -> tuple[datetime, datetime]:
        """`[created - 30 s, end]` within the retention and at most 24 h, newest part kept."""
        start = created - LEAD
        end = now if state in LIVE_STATES else max(updated, created) + TAIL
        start = max(start, now - timedelta(days=LOG_RETENTION_DAYS))
        if end - start > MAX_WINDOW:
            start = end - MAX_WINDOW
        return start, end

    @staticmethod
    def _narrow(start: datetime, after: datetime | None) -> datetime:
        """`after` only moves the start later (and looks back a little); never earlier."""
        if after is None:
            return start
        try:
            after = _utc(after)
        except OverflowError:
            return start
        return after - LOOKBACK if after > start + LOOKBACK else start
