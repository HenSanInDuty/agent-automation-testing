import asyncio
from uuid import uuid4

from application.runs import PublishOutbox
from config import Settings
from domain.runs import OutboxEvent
from infrastructure.workflows import run_dispatch
from infrastructure.workflows.run_dispatch import HttpRunCanceller


def cancelled_event(run_id: str = "run-1") -> OutboxEvent:
    return OutboxEvent(
        id=uuid4(),
        tenant_id="tenant-a",
        event_type="test.run.cancelled.v1",
        schema_version="v1",
        correlation_id=uuid4(),
        causation_id=None,
        idempotency_key=f"cancel:{uuid4()}",
        payload={"run_id": run_id},
    )


def fake_worker(monkeypatch, notified: list[tuple[str, str]]) -> None:
    class Transport:
        def __init__(self, worker_url, timeout_seconds=90, progress_tenant_id=None) -> None:
            self.worker_url = worker_url

        def cancel(self, run_id) -> None:
            notified.append((self.worker_url, run_id))

    monkeypatch.setattr(run_dispatch, "HttpPlaywrightTransport", Transport)


def test_cancellation_reaches_the_playwright_worker_with_the_run_id(monkeypatch) -> None:
    notified: list[tuple[str, str]] = []
    fake_worker(monkeypatch, notified)

    asyncio.run(HttpRunCanceller(Settings()).cancel_run(cancelled_event("run-1")))

    assert notified == [(Settings().playwright_worker_url, "run-1")]


def test_cancelling_twice_tells_the_worker_twice_without_an_error(monkeypatch) -> None:
    notified: list[tuple[str, str]] = []
    fake_worker(monkeypatch, notified)
    canceller = HttpRunCanceller(Settings())
    event = cancelled_event("run-1")

    asyncio.run(canceller.cancel_run(event))
    asyncio.run(canceller.cancel_run(event))

    assert [run_id for _, run_id in notified] == ["run-1", "run-1"]


def test_a_published_cancellation_goes_to_the_worker_for_exactly_its_run(monkeypatch) -> None:
    """The path the process takes: `PublishOutbox` hands the event to the HTTP canceller."""
    notified: list[tuple[str, str]] = []
    fake_worker(monkeypatch, notified)
    event = cancelled_event("run-7")
    published: dict[object, object] = {}

    class Outbox:
        def list_unpublished(self, limit):
            return [event] if event.id not in published else []

        def mark_published(self, event_id, published_at):
            published[event_id] = published_at

    publisher = PublishOutbox(Outbox(), HttpRunCanceller(Settings()))
    assert asyncio.run(publisher.execute()) == 1
    assert asyncio.run(publisher.execute()) == 0

    assert [run_id for _, run_id in notified] == ["run-7"]
    assert event.id in published
