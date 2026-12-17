import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from api.v1.routes import activities as activity_routes
from api.v1.routes.activities import ActivityResponse
from domain.activity import ActivityEvent


def test_activity_rejects_sensitive_metadata() -> None:
    with pytest.raises(ValueError, match="sensitive"):
        ActivityEvent.create(
            tenant_id="tenant-a", correlation_id=uuid4(), source="worker",
            stage="browser.launch", status="running", safe_summary="Launching browser.",
            occurred_at=datetime.now(UTC), metadata={"authorization": "Bearer secret"},
        )


def test_activity_is_append_only_safe_record() -> None:
    event = ActivityEvent.create(
        tenant_id="tenant-a", correlation_id=uuid4(), source="worker",
        stage="browser.launch", status="running", safe_summary="Launching browser.",
        occurred_at=datetime.now(UTC), metadata={"attempt": 1},
    )
    assert event.metadata == {"attempt": 1}


def test_activity_stream_resumes_after_last_event_id(monkeypatch: pytest.MonkeyPatch) -> None:
    first = ActivityResponse(
        id=uuid4(), run_id=uuid4(), correlation_id=uuid4(), source="workflow",
        stage="dispatch", status="running", safe_summary="Dispatching.",
        metadata={}, occurred_at=datetime.now(UTC),
    )
    second = ActivityResponse(
        id=uuid4(), run_id=first.run_id, correlation_id=first.correlation_id,
        source="worker", stage="browser.launch", status="running",
        safe_summary="Launching browser.", metadata={}, occurred_at=datetime.now(UTC),
    )

    monkeypatch.setattr(activity_routes, "list_activities", lambda *args: [first, second])

    async def collect() -> list[str]:
        response = await activity_routes.stream_activities(
            run_id=first.run_id, last_event_id=str(first.id), tenant_id="tenant-a",
            principal=None, settings=None,
        )
        iterator = response.body_iterator
        messages = [await anext(iterator), await anext(iterator)]
        await iterator.aclose()
        return messages

    events, keepalive = asyncio.run(collect())
    assert f"id: {second.id}" in events
    assert str(first.id) not in events
    assert keepalive == ": keepalive\n\n"


def test_activity_stream_polls_from_a_cursor_in_a_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    run_id, base = uuid4(), datetime.now(UTC)

    def row(at):
        return ActivityResponse(
            id=uuid4(), run_id=run_id, correlation_id=uuid4(), source="worker", stage="x",
            status="running", safe_summary="s", metadata={}, occurred_at=at,
        )

    first, second = row(base), row(base + timedelta(seconds=2))
    afters = []

    def listing(run, correlation, after, *rest):
        afters.append(after)
        return [first] if len(afters) == 1 else [first, second]

    real_sleep = asyncio.sleep

    async def no_wait(_seconds):
        await real_sleep(0)

    monkeypatch.setattr(activity_routes, "list_activities", listing)
    monkeypatch.setattr(activity_routes.asyncio, "sleep", no_wait)

    async def collect() -> str:
        response = await activity_routes.stream_activities(
            run_id=run_id, tenant_id="tenant-a", principal=None, settings=None
        )
        iterator = response.body_iterator
        messages = [await anext(iterator) for _ in range(3)]
        await iterator.aclose()
        return "".join(messages)

    body = asyncio.run(collect())
    assert body.count(f"id: {first.id}") == 1 and body.count(f"id: {second.id}") == 1
    assert afters == [None, base - activity_routes.STREAM_CURSOR_LOOKBACK]
