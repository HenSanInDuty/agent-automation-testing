import asyncio
import logging
from datetime import datetime
from uuid import uuid4

import pytest
from application.runs import PublishOutbox
from config import Settings
from domain.runs import OutboxEvent
from infrastructure.persistence.models import Base, OutboxEventModel
from infrastructure.persistence.repositories import SqlAlchemyOutboxEventRepository
from infrastructure.workflows import job_worker, run_dispatch
from sqlalchemy.orm import sessionmaker

pytest_plugins = ["vision_trace_fixtures"]


class InMemoryOutbox:
    def __init__(self, events: list[OutboxEvent]) -> None:
        self.events = events
        self.published: dict[object, datetime] = {}

    def list_unpublished(self, limit: int) -> list[OutboxEvent]:
        return [event for event in self.events if event.id not in self.published][:limit]

    def mark_published(self, event_id: object, published_at: datetime) -> None:
        self.published[event_id] = published_at


class RecordingCanceller:
    def __init__(self) -> None:
        self.cancelled: list[OutboxEvent] = []

    async def cancel_run(self, event: OutboxEvent) -> None:
        self.cancelled.append(event)


class RecordingTriageHandler:
    def __init__(self) -> None:
        self.events: list[OutboxEvent] = []

    async def execute(self, event: OutboxEvent) -> None:
        self.events.append(event)


class RecordingGenerationHandler(RecordingTriageHandler):
    pass


class RecordingReportingHandler(RecordingTriageHandler):
    pass


def test_deferred_v4_vision_does_not_get_marked_published_or_block_other_events():
    event = OutboxEvent(
        id=uuid4(),
        tenant_id="tenant-a",
        event_type="agent.visual_exploration.requested.v1",
        schema_version="v1",
        correlation_id=uuid4(),
        causation_id=None,
        idempotency_key="vision-fixture",
    )
    cancelled = cancelled_event()
    outbox, canceller = InMemoryOutbox([event, cancelled]), RecordingCanceller()

    class Deferred:
        async def execute(self, event):
            return "deferred"

    assert asyncio.run(PublishOutbox(outbox, canceller, vision=Deferred()).execute()) == 1
    assert canceller.cancelled == [cancelled] and event.id not in outbox.published


def requested_event() -> OutboxEvent:
    run_id = uuid4()
    return OutboxEvent(
        id=uuid4(),
        tenant_id="tenant-a",
        event_type="test.run.requested.v1",
        schema_version="v1",
        correlation_id=uuid4(),
        causation_id=None,
        idempotency_key=f"run:{run_id}",
        payload={"run_id": str(run_id), "request": {"run_id": str(run_id)}},
    )


def cancelled_event(run_id: str | None = None) -> OutboxEvent:
    return OutboxEvent(
        id=uuid4(),
        tenant_id="tenant-a",
        event_type="test.run.cancelled.v1",
        schema_version="v1",
        correlation_id=uuid4(),
        causation_id=None,
        idempotency_key=f"cancel:{uuid4()}",
        payload={"run_id": run_id or str(uuid4())},
    )


def test_publisher_never_takes_a_requested_run_even_when_it_is_handed_one() -> None:
    event = requested_event()
    outbox = InMemoryOutbox([event])
    canceller = RecordingCanceller()
    triage = RecordingTriageHandler()

    assert asyncio.run(PublishOutbox(outbox, canceller, triage).execute()) == 0
    assert event.id not in outbox.published
    assert canceller.cancelled == [] and triage.events == []


def test_publisher_leaves_other_event_types_unpublished() -> None:
    event = requested_event()
    ignored = OutboxEvent(
        id=uuid4(),
        tenant_id="tenant-a",
        event_type="agent.triage.requested.v1",
        schema_version="v1",
        correlation_id=uuid4(),
        causation_id=None,
        idempotency_key="triage:one",
    )
    outbox = InMemoryOutbox([ignored, event])

    assert asyncio.run(PublishOutbox(outbox, RecordingCanceller()).execute()) == 0
    assert ignored.id not in outbox.published
    assert event.id not in outbox.published


def test_publisher_delivers_triage_events_when_a_triage_handler_is_configured() -> None:
    event = OutboxEvent(
        id=uuid4(),
        tenant_id="tenant-a",
        event_type="agent.triage.requested.v1",
        schema_version="v1",
        correlation_id=uuid4(),
        causation_id=None,
        idempotency_key="triage:one",
        payload={"run_id": str(uuid4())},
    )
    outbox = InMemoryOutbox([event])
    canceller = RecordingCanceller()
    triage = RecordingTriageHandler()

    assert asyncio.run(PublishOutbox(outbox, canceller, triage).execute()) == 1
    assert triage.events == [event]
    assert event.id in outbox.published
    assert asyncio.run(PublishOutbox(outbox, canceller, triage).execute()) == 0


def test_publisher_delivers_a_run_cancellation_once_with_the_right_run_id() -> None:
    event = cancelled_event("run-1")
    outbox = InMemoryOutbox([event])
    canceller = RecordingCanceller()

    assert asyncio.run(PublishOutbox(outbox, canceller).execute()) == 1
    assert [item.payload["run_id"] for item in canceller.cancelled] == ["run-1"]
    assert event.id in outbox.published
    assert asyncio.run(PublishOutbox(outbox, canceller).execute()) == 0
    assert len(canceller.cancelled) == 1


def test_publisher_delivers_generation_events_only_when_a_handler_is_configured() -> None:
    event = OutboxEvent(
        id=uuid4(),
        tenant_id="tenant-a",
        event_type="agent.test_generation.requested.v1",
        schema_version="v1",
        correlation_id=uuid4(),
        causation_id=None,
        idempotency_key="generation:one",
        payload={"request_id": str(uuid4())},
    )
    outbox = InMemoryOutbox([event])
    handler = RecordingGenerationHandler()

    assert asyncio.run(PublishOutbox(outbox, RecordingCanceller()).execute()) == 0
    publisher = PublishOutbox(outbox, RecordingCanceller(), generation=handler)
    assert asyncio.run(publisher.execute()) == 1
    assert handler.events == [event]


def test_publisher_delivers_reporting_events_only_when_a_handler_is_configured() -> None:
    event = OutboxEvent(
        id=uuid4(),
        tenant_id="tenant-a",
        event_type="agent.run_report.requested.v1",
        schema_version="v1",
        correlation_id=uuid4(),
        causation_id=None,
        idempotency_key="run-report:one",
        payload={"run_id": str(uuid4())},
    )
    outbox = InMemoryOutbox([event])
    handler = RecordingReportingHandler()

    assert asyncio.run(PublishOutbox(outbox, RecordingCanceller()).execute()) == 0
    publisher = PublishOutbox(outbox, RecordingCanceller(), reporting=handler)
    assert asyncio.run(publisher.execute()) == 1
    assert handler.events == [event]


@pytest.fixture
def factory(disposable_database):
    Base.metadata.create_all(disposable_database)
    return sessionmaker(disposable_database, expire_on_commit=False)


def add_row(factory, event_type: str, payload: dict) -> OutboxEvent:
    event_id = uuid4()
    with factory.begin() as session:
        session.add(
            OutboxEventModel(
                id=event_id,
                tenant_id="tenant-a",
                event_type=event_type,
                schema_version="v1",
                correlation_id=uuid4(),
                idempotency_key=f"{event_type}:{event_id}",
                payload=payload,
            )
        )
    return event_id


def published_at(factory, event_id):
    with factory() as session:
        return session.get(OutboxEventModel, event_id).published_at


def test_publisher_on_the_real_repository_leaves_a_requested_run_to_the_dispatch_lane(factory):
    requested_id = add_row(factory, "test.run.requested.v1", {"run_id": "run-1"})
    cancelled_id = add_row(factory, "test.run.cancelled.v1", {"run_id": "run-2"})
    triage_id = add_row(factory, "agent.triage.requested.v1", {"run_id": "run-3"})
    canceller, triage = RecordingCanceller(), RecordingTriageHandler()

    with factory.begin() as session:
        count = asyncio.run(
            PublishOutbox(SqlAlchemyOutboxEventRepository(session), canceller, triage).execute()
        )

    assert count == 2
    assert published_at(factory, requested_id) is None
    assert published_at(factory, cancelled_id) is not None
    assert published_at(factory, triage_id) is not None
    assert [item.payload["run_id"] for item in canceller.cancelled] == ["run-2"]


def test_a_real_publish_forever_round_cancels_over_http_and_skips_the_requested_run(
    factory, monkeypatch
):
    """No dispatch client in the publisher: one real round of the loop, real handlers."""
    requested_id = add_row(factory, "test.run.requested.v1", {"run_id": "run-1"})
    cancelled_id = add_row(factory, "test.run.cancelled.v1", {"run_id": "run-2"})
    cancelled_runs: list[str] = []

    class Transport:
        def __init__(self, worker_url, timeout_seconds=90, progress_tenant_id=None) -> None:
            pass

        def cancel(self, run_id):
            cancelled_runs.append(run_id)

    class Stop(Exception):
        pass

    async def stop_after_one_round(_seconds):
        raise Stop

    monkeypatch.setattr(run_dispatch, "HttpPlaywrightTransport", Transport)
    monkeypatch.setattr(job_worker, "create_session_factory", lambda _settings: factory)
    monkeypatch.setattr(job_worker.asyncio, "sleep", stop_after_one_round)

    with pytest.raises(Stop):
        asyncio.run(job_worker.publish_forever(Settings()))

    assert cancelled_runs == ["run-2"]
    assert published_at(factory, cancelled_id) is not None
    assert published_at(factory, requested_id) is None


def report_event() -> OutboxEvent:
    return OutboxEvent(
        id=uuid4(),
        tenant_id="tenant-a",
        event_type="agent.run_report.requested.v1",
        schema_version="v1",
        correlation_id=uuid4(),
        causation_id=None,
        idempotency_key=f"run-report:{uuid4()}",
        payload={"run_id": str(uuid4())},
    )


def test_an_event_that_cannot_be_handled_does_not_stop_the_others(caplog) -> None:
    """A run report whose evidence cannot be built used to undo every event of every pass."""
    broken, cancelled = report_event(), cancelled_event("run-9")
    outbox, canceller = InMemoryOutbox([broken, cancelled]), RecordingCanceller()

    class Broken:
        async def execute(self, event):
            raise ValueError("https://private.example/page?token=secret")

    caplog.set_level(logging.ERROR)
    assert asyncio.run(PublishOutbox(outbox, canceller, reporting=Broken()).execute()) == 1
    assert broken.id not in outbox.published and cancelled.id in outbox.published
    name = "workflow.outbox.event_failed"
    records = [r for r in caplog.records if getattr(r, "event", "") == name]
    assert [(r.outbox_event_id, r.error_type) for r in records] == [(str(broken.id), "ValueError")]
    assert "private.example" not in repr(records[0].__dict__)


def test_on_the_real_repository_a_failed_event_loses_only_its_own_writes(factory):
    broken_id = add_row(factory, "agent.run_report.requested.v1", {"run_id": "run-1"})
    cancelled_id = add_row(factory, "test.run.cancelled.v1", {"run_id": "run-2"})
    half_written = uuid4()
    canceller = RecordingCanceller()

    with factory.begin() as session:

        class WritesThenFails:
            async def execute(self, event):
                session.add(
                    OutboxEventModel(
                        id=half_written,
                        tenant_id="tenant-a",
                        event_type="test.half_written.v1",
                        schema_version="v1",
                        correlation_id=uuid4(),
                        idempotency_key="half-written",
                        payload={},
                    )
                )
                session.flush()
                raise ValueError("the evidence bundle cannot be built")

        count = asyncio.run(
            PublishOutbox(
                SqlAlchemyOutboxEventRepository(session),
                canceller,
                reporting=WritesThenFails(),
                isolate=session.begin_nested,
            ).execute()
        )

    assert count == 1
    assert published_at(factory, broken_id) is None
    assert published_at(factory, cancelled_id) is not None
    with factory() as session:
        assert session.get(OutboxEventModel, half_written) is None
