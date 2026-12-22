"""ADR-052: which lines of a session the log tab may read, and for which window (pure rules).

The session repository and the log store are fakes here; the real repository is exercised in
`test_vision_logs_routes.py` and the real SQL in the QA of phase 3.
"""

import asyncio
import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from application.session_logs import LOOKBACK, SessionLogs
from application.vision_replay import VisionReplayNotFoundError
from domain.authorization import Principal, Role
from domain.log_lines import (
    LOG_MAX_LINES,
    LOG_RETENTION_DAYS,
    LogLine,
    LogPage,
    LogStoreTimeout,
    LogStoreUnconfigured,
)
from infrastructure.observability.clickhouse import ClickHouseLogReader

NOW = datetime(2026, 12, 17, 12, 0, 0, tzinfo=UTC)
TENANT, PROJECT, SESSION = "tenant-a", uuid4(), uuid4()
OPERATIONS = [str(uuid4()) for _ in range(3)]
JOBS = [str(uuid4()) for _ in range(2)]
VIEWER = Principal("reader", {}, {(TENANT, PROJECT): frozenset({Role.VIEWER})})
HOUR = timedelta(hours=1)


class Store:
    """A fake log store: remembers what it was asked and answers a prepared page."""

    def __init__(self, page=None, error=None, on_read=None):
        self.page, self.error = page or LogPage([], False), error
        self.on_read, self.calls = on_read, []

    async def read(self, **kwargs):
        self.calls.append(kwargs)
        if self.on_read:
            self.on_read()
        if self.error:
            raise self.error
        return self.page


class Sessions:
    """`sessions()` as the dependency provides it: one short transaction around a repository."""

    def __init__(self, record="default", ids=(OPERATIONS, JOBS)):
        self.record = (
            SimpleNamespace(project_id=PROJECT, state="completed", created_at=NOW - HOUR,
                            updated_at=NOW - HOUR + timedelta(minutes=5))
            if record == "default" else record
        )
        self.ids, self.open, self.entered, self.asked = ids, False, 0, []

    @contextmanager
    def __call__(self):
        self.open = True
        self.entered += 1
        try:
            yield SimpleNamespace(get=self._get, log_scope_ids=self._ids)
        finally:
            self.open = False

    def _get(self, tenant_id, session_id):
        self.asked.append(("get", tenant_id, session_id))
        return self.record if tenant_id == TENANT and session_id == SESSION else None

    def _ids(self, tenant_id, session_id):
        self.asked.append(("ids", tenant_id, session_id))
        return self.ids


def run(store=None, *, sessions=None, now=NOW, principal=VIEWER, tenant=TENANT, session=SESSION,
        limit=500, after=None, min_level=None, **record):
    store = store or Store()
    sessions = sessions or Sessions()
    for key, value in record.items():
        setattr(sessions.record, key, value)
    logs = SessionLogs(sessions, store, now=lambda: now)
    result = asyncio.run(logs.read(tenant_id=tenant, principal=principal, session_id=session,
                                   limit=limit, after=after, min_level=min_level))
    return result, store


def window(**record):
    result, store = run(**record)
    call = store.calls[0]
    return call["start"], call["end"]


# ------------------------------------------------------------------ the window by state


@pytest.mark.parametrize("state", ["completed", "failed", "cancelled", "stopped", "unavailable",
                                   "something_new", ""])
def test_a_finished_or_unknown_state_ends_two_minutes_after_the_last_update(state):
    created, updated = NOW - HOUR, NOW - HOUR + timedelta(minutes=7)
    start, end = window(state=state, created_at=created, updated_at=updated)
    assert start == created - timedelta(seconds=30)
    assert end == updated + timedelta(minutes=2)


@pytest.mark.parametrize("state", ["queued", "running"])
def test_a_live_state_ends_now(state):
    created = NOW - timedelta(minutes=10)
    start, end = window(state=state, created_at=created, updated_at=NOW - timedelta(minutes=1))
    assert (start, end) == (created - timedelta(seconds=30), NOW)


def test_the_window_is_in_utc_whatever_zone_the_session_dates_come_in():
    zone = timezone(timedelta(hours=7))
    created = (NOW - HOUR).astimezone(zone)
    start, end = window(created_at=created, updated_at=created + timedelta(minutes=1))
    assert start.utcoffset() == timedelta(0) and start == created - timedelta(seconds=30)


def test_dates_without_a_zone_are_taken_as_utc():
    start, _ = window(created_at=(NOW - HOUR).replace(tzinfo=None),
                      updated_at=(NOW - HOUR).replace(tzinfo=None))
    assert start == NOW - HOUR - timedelta(seconds=30)


def test_a_session_updated_before_it_was_created_still_gets_a_window_after_its_start():
    created = NOW - HOUR
    start, end = window(created_at=created, updated_at=created - timedelta(minutes=10))
    assert end == created + timedelta(minutes=2) and start < end


# ------------------------------------------------------------------ the 24 hour cut


def finishing(created, span):
    """`updated_at` that makes a finished session's window exactly `span` long."""
    return created - timedelta(seconds=30) + span - timedelta(minutes=2)


def test_a_window_of_exactly_24_hours_is_whole():
    created = NOW - timedelta(days=3)
    start, end = window(created_at=created, updated_at=finishing(created, timedelta(hours=24)))
    assert end - start == timedelta(hours=24) and start == created - timedelta(seconds=30)


def test_one_millisecond_over_24_hours_keeps_the_newest_24_hours():
    created = NOW - timedelta(days=3)
    updated = finishing(created, timedelta(hours=24, milliseconds=1))
    start, end = window(created_at=created, updated_at=updated)
    assert end - start == timedelta(hours=24)
    assert end == updated + timedelta(minutes=2)
    assert start == created - timedelta(seconds=30) + timedelta(milliseconds=1)


def test_a_forgotten_running_session_reads_only_the_last_24_hours():
    start, end = window(state="running", created_at=NOW - timedelta(days=10),
                        updated_at=NOW - timedelta(days=10))
    assert end == NOW and start == NOW - timedelta(hours=24)


# ------------------------------------------------------------------ the retention


def test_a_window_that_starts_before_the_retention_is_clipped_to_it():
    created = NOW - timedelta(days=LOG_RETENTION_DAYS) - timedelta(minutes=10)
    updated = NOW - timedelta(days=LOG_RETENTION_DAYS) + timedelta(minutes=5)
    result, store = run(created_at=created, updated_at=updated)
    start, end = store.calls[0]["start"], store.calls[0]["end"]
    assert start == NOW - timedelta(days=LOG_RETENTION_DAYS)
    assert end == updated + timedelta(minutes=2) and result.retention_exceeded is False


def test_a_session_that_ended_beyond_the_retention_is_empty_and_never_asks_the_store():
    old = NOW - timedelta(days=LOG_RETENTION_DAYS + 1)
    result, store = run(created_at=old, updated_at=old)
    assert result.retention_exceeded is True and result.lines == [] and result.truncated is False
    assert store.calls == []


def test_a_session_ending_just_inside_the_retention_is_still_read():
    updated = NOW - timedelta(days=LOG_RETENTION_DAYS) - timedelta(minutes=2) + timedelta(seconds=1)
    result, store = run(created_at=updated - timedelta(minutes=1), updated_at=updated)
    assert result.retention_exceeded is False and len(store.calls) == 1


def test_a_live_session_is_never_beyond_the_retention():
    result, store = run(state="running", created_at=NOW - timedelta(days=90),
                        updated_at=NOW - timedelta(days=90))
    assert result.retention_exceeded is False and len(store.calls) == 1


# ------------------------------------------------------------------ `after`


def test_after_moves_the_start_later_and_looks_back_five_seconds():
    created = NOW - HOUR
    after = created + timedelta(minutes=20)
    start, end = window(created_at=created, updated_at=created + timedelta(minutes=30), after=after)
    assert start == after - LOOKBACK == after - timedelta(seconds=5)


def test_after_earlier_than_the_start_changes_nothing():
    created = NOW - HOUR
    for after in (created - timedelta(days=5), created - timedelta(seconds=30),
                  created - timedelta(seconds=25),
                  datetime.min.replace(tzinfo=UTC) + timedelta(days=2)):
        start, _ = window(created_at=created, updated_at=created, after=after)
        assert start == created - timedelta(seconds=30)


def test_after_never_widens_the_window_past_the_24_hours_or_the_retention():
    created = NOW - timedelta(days=10)
    start, end = window(state="running", created_at=created, updated_at=created,
                        after=NOW - timedelta(days=9))
    assert start == NOW - timedelta(hours=24)


def test_after_later_than_the_end_is_an_empty_answer_without_asking_the_store():
    result, store = run(after=NOW + timedelta(days=1))
    assert result.lines == [] and result.retention_exceeded is False and store.calls == []


def test_after_without_a_zone_is_utc_and_with_another_zone_is_converted():
    created = NOW - HOUR
    kept = dict(created_at=created, updated_at=created + timedelta(minutes=30))
    naive = (created + timedelta(minutes=10)).replace(tzinfo=None)
    zoned = (created + timedelta(minutes=10)).astimezone(timezone(timedelta(hours=-5)))
    assert window(after=naive, **kept)[0] == window(after=zoned, **kept)[0]
    assert window(after=naive, **kept)[0] == created + timedelta(minutes=10) - LOOKBACK


def test_after_at_the_edge_of_representable_dates_does_not_crash():
    tz = timezone(timedelta(hours=14))
    west = timezone(-timedelta(hours=14))
    for after in (datetime.min.replace(tzinfo=tz), datetime.max.replace(tzinfo=west)):
        run(after=after)


def test_the_window_reported_is_the_one_queried():
    created = NOW - HOUR
    result, store = run(created_at=created, updated_at=created + timedelta(minutes=30),
                        after=created + timedelta(minutes=20))
    asked = store.calls[0]
    assert (result.window_from, result.window_to) == (asked["start"], asked["end"])


# ------------------------------------------------------------------ what the store is asked


def test_the_ids_of_this_session_are_passed_and_only_those():
    other_ops = [str(uuid4())]
    sessions = Sessions(ids=(OPERATIONS, JOBS))
    result, store = run(sessions=sessions)
    call = store.calls[0]
    assert call["session_id"] == str(SESSION)
    assert call["operation_ids"] == OPERATIONS and call["job_ids"] == JOBS
    assert other_ops[0] not in call["operation_ids"]
    assert ("ids", TENANT, SESSION) in sessions.asked


@pytest.mark.parametrize("limit", [1, 500, LOG_MAX_LINES])
def test_the_limit_is_passed_through(limit):
    _, store = run(limit=limit)
    assert store.calls[0]["limit"] == limit


@pytest.mark.parametrize("limit", [0, -1, LOG_MAX_LINES + 1, 2000])
def test_a_limit_out_of_range_is_refused_before_any_work(limit):
    sessions, store = Sessions(), Store()
    with pytest.raises(ValueError):
        run(store, sessions=sessions, limit=limit)
    assert sessions.entered == 0 and store.calls == []


@pytest.mark.parametrize("level,expected", [
    (None, None), ("debug", None), ("info", ("info", "warn", "warning", "error", "critical")),
    ("warn", ("warn", "warning", "error", "critical")), ("error", ("error", "critical")),
])
def test_min_level_becomes_the_levels_asked_for(level, expected):
    _, store = run(min_level=level)
    assert store.calls[0]["levels"] == expected


def test_what_the_store_returns_is_passed_on_with_its_truncation():
    line = LogLine("id1", NOW, "info", "svc", "vision.x", "m")
    result, _ = run(Store(LogPage([line], True)))
    assert result.lines == [line] and result.truncated is True


def test_a_store_failure_reaches_the_caller_untouched():
    with pytest.raises(LogStoreTimeout):
        run(Store(error=LogStoreTimeout()))


# ------------------------------------------------------------------ who may read


@pytest.mark.parametrize("who", ["other_tenant", "other_project", "service", "unknown_session"])
def test_a_reader_without_access_gets_not_found_and_the_store_is_never_asked(who):
    principal = {
        "other_tenant": Principal("r", {"elsewhere": frozenset({Role.TENANT_ADMIN})}, {}),
        "other_project": Principal("r", {}, {(TENANT, uuid4()): frozenset({Role.VIEWER})}),
        "service": Principal("w", {TENANT: frozenset({Role.TENANT_ADMIN})}, {}, is_service=True),
        "unknown_session": VIEWER,
    }[who]
    store = Store()
    with pytest.raises(VisionReplayNotFoundError):
        run(store, principal=principal, session=uuid4() if who == "unknown_session" else SESSION,
            tenant="elsewhere" if who == "other_tenant" else TENANT)
    assert store.calls == []


def test_the_scope_ids_are_not_read_for_a_reader_without_access():
    sessions = Sessions()
    with pytest.raises(VisionReplayNotFoundError):
        foreign = Principal("r", {}, {(TENANT, uuid4()): frozenset({Role.VIEWER})})
        run(sessions=sessions, principal=foreign)
    assert [entry[0] for entry in sessions.asked] == ["get"]


def test_an_unset_store_is_reported_only_to_someone_who_may_read():
    logs = SessionLogs(Sessions(), None, now=lambda: NOW)
    with pytest.raises(LogStoreUnconfigured):
        asyncio.run(logs.read(tenant_id=TENANT, principal=VIEWER, session_id=SESSION, limit=5))
    with pytest.raises(VisionReplayNotFoundError):
        asyncio.run(logs.read(tenant_id=TENANT, principal=VIEWER, session_id=uuid4(), limit=5))


def test_the_database_transaction_is_closed_before_the_store_is_asked():
    sessions = Sessions()
    during = []
    store = Store(on_read=lambda: during.append(sessions.open))
    run(store, sessions=sessions)
    assert during == [False] and sessions.entered == 1


def test_the_transaction_is_closed_when_the_reader_is_refused():
    sessions = Sessions()
    with pytest.raises(VisionReplayNotFoundError):
        run(sessions=sessions, principal=Principal("w", {}, {}, is_service=True))
    assert sessions.open is False


# ------------------------------------------------------------------ with the real reader


def answer(rows):
    return httpx.Response(200, content="\n".join(rows).encode())


def ch_row(session, ts, stage, event="vision.request_completed"):
    body = {"timestamp": ts.replace(" ", "T") + "Z", "level": "info", "service": "auto-at-x",
            "event": event, "message": "m", "session_id": session, "stage": stage}
    return json.dumps({"ts": ts, "service": "auto-at-x", "level": "info", "event": event,
                       "message": "m", "body": json.dumps(body)})


def with_reader(rows, **kwargs):
    seen = []

    def handler(request):
        seen.append(request)
        return answer(rows)

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            reader = ClickHouseLogReader(client, "http://ch.test", "log_reader", "pw")
            logs = SessionLogs(Sessions(), reader, now=lambda: NOW)
            return await logs.read(tenant_id=TENANT, principal=VIEWER, session_id=SESSION,
                                   limit=kwargs.pop("limit", 500), **kwargs)

    return asyncio.run(go()), seen


def test_a_line_that_arrived_late_is_still_returned_when_after_is_the_newest_line_seen():
    seen_up_to = NOW - HOUR + timedelta(minutes=2)
    rows = [ch_row(str(SESSION), "2026-12-17 11:02:00.000", "newest"),
            ch_row(str(SESSION), "2026-12-17 11:01:57.500", "late")]  # 2.5 s older, stored later
    result, requests = with_reader(rows, after=seen_up_to)
    assert [line.fields["stage"] for line in result.lines] == ["late", "newest"]
    form = requests[0].content.decode()
    assert "2026-12-17 11:01:55.000" in form  # after - 5 s


def test_two_lines_with_the_same_millisecond_and_content_have_different_ids():
    row = ch_row(str(SESSION), "2026-12-17 10:02:00.000", "same")
    result, _ = with_reader([row, row])
    assert len({line.id for line in result.lines}) == 2


def test_the_newest_lines_are_the_ones_kept_when_there_are_more_than_the_limit():
    rows = [ch_row(str(SESSION), f"2026-12-17 10:00:{n:02d}.000", str(n)) for n in range(9, -1, -1)]
    result, _ = with_reader(rows, limit=9)
    assert result.truncated is True
    assert [line.fields["stage"] for line in result.lines] == [str(n) for n in range(1, 10)]


@pytest.mark.parametrize("count,truncated", [(1000, False), (1001, True)])
def test_truncated_is_exact_at_the_maximum(count, truncated):
    rows = [ch_row(str(SESSION), f"2026-12-17 10:{n // 60:02d}:{n % 60:02d}.000", str(n))
            for n in range(count - 1, -1, -1)]
    result, _ = with_reader(rows, limit=LOG_MAX_LINES)
    assert result.truncated is truncated and len(result.lines) == 1000
