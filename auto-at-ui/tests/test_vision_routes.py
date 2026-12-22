"""Session-scoped Vision activity route behavior."""

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from api.v1.routes import vision as vision_routes
from api.v1.routes.activities import ActivityResponse


def _activity(session_id, *, stage: str = "state.captured", at=None) -> ActivityResponse:
    return ActivityResponse(
        id=uuid4(),
        run_id=None,
        correlation_id=uuid4(),
        source="vision",
        stage=stage,
        status="running",
        safe_summary="Safe browser state was captured.",
        metadata={"state_sequence": 1},
        occurred_at=at or datetime.now(UTC),
    )


def test_session_stream_resumes_and_uses_named_safe_activity_events(monkeypatch) -> None:
    session_id = uuid4()
    first, second = _activity(session_id), _activity(session_id, stage="candidate.received")
    calls = []

    def activities(*args):
        calls.append(args)
        return [first, second]

    monkeypatch.setattr(vision_routes, "_session_activities", activities)

    async def collect() -> list[str]:
        response = await vision_routes.stream_exploration_activities(
            session_id=session_id,
            last_event_id=str(first.id),
            tenant_id="tenant-a",
            principal=None,
            settings=None,
        )
        iterator = response.body_iterator
        messages = [await anext(iterator), await anext(iterator)]
        await iterator.aclose()
        return messages

    event, keepalive = asyncio.run(collect())
    assert f"id: {second.id}" in event
    assert "event: activity" in event
    assert str(first.id) not in event
    assert "typed-text" not in event
    assert keepalive == ": keepalive\n\n"
    assert calls[0][0] == session_id


def test_session_stream_ends_when_a_later_authorized_refresh_fails(monkeypatch) -> None:
    session_id = uuid4()
    calls = 0

    def activities(*args):
        nonlocal calls
        calls += 1
        if calls == 1:
            return []
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(vision_routes, "_session_activities", activities)

    async def collect() -> list[str]:
        response = await vision_routes.stream_exploration_activities(
            session_id=session_id, tenant_id="tenant-a", principal=None, settings=None
        )
        iterator = response.body_iterator
        result = [item async for item in iterator]
        await iterator.aclose()
        return result

    assert asyncio.run(collect()) == []


def test_session_stream_polls_with_a_lookback_cursor_and_sends_each_row_once(monkeypatch) -> None:
    session_id = uuid4()
    base = datetime.now(UTC)
    first = _activity(session_id, at=base)
    late = _activity(session_id, stage="candidate.received", at=base - timedelta(seconds=4))
    fresh = _activity(session_id, stage="completed", at=base + timedelta(seconds=3))
    afters = []

    def activities(sid, tenant, principal, settings, after=None):
        afters.append(after)
        if len(afters) == 1:
            return [first]
        if len(afters) == 2:  # `late` committed after its occurred_at, inside the lookback
            return [first, late, fresh]
        return [first, late, fresh]

    async def no_wait(_seconds):
        await real_sleep(0)

    real_sleep = asyncio.sleep
    monkeypatch.setattr(vision_routes, "_session_activities", activities)
    monkeypatch.setattr(vision_routes.asyncio, "sleep", no_wait)

    async def collect() -> list[str]:
        response = await vision_routes.stream_exploration_activities(
            session_id=session_id, tenant_id="tenant-a", principal=None, settings=None
        )
        iterator = response.body_iterator
        messages = [await anext(iterator) for _ in range(1 + 3 + 1)]  # initial, 2 rows + ka, ka
        await iterator.aclose()
        return messages

    messages = asyncio.run(collect())
    body = "".join(messages)
    assert body.count(f"id: {first.id}") == 1
    assert body.count(f"id: {late.id}") == 1
    assert body.count(f"id: {fresh.id}") == 1
    assert afters[0] is None
    assert afters[1] == base - vision_routes.STREAM_CURSOR_LOOKBACK
    assert afters[2] == fresh.occurred_at - vision_routes.STREAM_CURSOR_LOOKBACK


def test_list_route_passes_after_and_old_stage_rows_are_still_readable(monkeypatch) -> None:
    session_id = uuid4()
    old = _activity(session_id, stage="operation.prepared")
    seen = []

    def activities(sid, tenant, principal, settings, after=None):
        seen.append(after)
        return [old]

    monkeypatch.setattr(vision_routes, "_session_activities", activities)
    mark = datetime.now(UTC)
    rows = vision_routes.list_exploration_activities(
        session_id=session_id, tenant_id="tenant-a", principal=None, settings=None, after=mark
    )
    assert rows == [old] and rows[0].stage == "operation.prepared"
    assert seen == [mark]


def test_session_activities_forwards_after_to_the_repository(monkeypatch) -> None:
    session_id, mark = uuid4(), datetime.now(UTC)
    calls = {}

    class Repo:
        def __init__(self, _session):
            pass

        def get(self, tenant, sid):
            return SimpleNamespace(project_id=uuid4())

        def list(self, tenant, **kwargs):
            calls.update(kwargs)
            return []

    class Factory:
        def __call__(self):
            return self

        def __enter__(self):
            return object()

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(vision_routes, "create_session_factory", lambda settings: Factory())
    monkeypatch.setattr(vision_routes, "SqlAlchemyVisionRepository", Repo)
    monkeypatch.setattr(vision_routes, "SqlAlchemyActivityEventRepository", Repo)
    monkeypatch.setattr(vision_routes, "actor_for_tenant", lambda *a: None)
    monkeypatch.setattr(vision_routes, "require", lambda *a: None)
    assert vision_routes._session_activities(session_id, "t", None, None, mark) == []
    assert calls == {"visual_exploration_session_id": session_id, "after": mark}
