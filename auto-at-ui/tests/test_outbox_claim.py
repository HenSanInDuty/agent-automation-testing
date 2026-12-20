"""Claim/lease queue on `outbox_events` for run dispatch, on a real PostgreSQL (ADR-053).

Every test runs against an isolated, UUID-named database; none touches application storage.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from types import SimpleNamespace
from uuid import UUID, uuid4

import config
import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from auto_at.contracts.events import EventType
from domain.runs import (
    DISPATCH_DEADLINE_EXCEEDED,
    DISPATCH_FAILURE_REASONS,
    DISPATCH_REJECTED,
    RUNNER_UNAVAILABLE,
    OutboxEvent,
    RunLifecycleStatus,
    RunStateError,
)
from infrastructure.persistence.models import (
    ActivityEventModel,
    Base,
    OutboxEventModel,
    ProjectModel,
    TestCaseModel,
    TestRunModel,
)
from infrastructure.persistence.repositories import (
    ConcurrentRunUpdateError,
    SqlAlchemyOutboxEventRepository,
    SqlAlchemyRunRepository,
)
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

pytest_plugins = ["vision_trace_fixtures"]

REQUESTED = EventType.TEST_RUN_REQUESTED.value
CANCELLED = EventType.TEST_RUN_CANCELLED.value
TRIAGE = EventType.AGENT_TRIAGE_REQUESTED.value
TENANT = "tenant-claim"
T0 = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
PREVIOUS_HEAD = "e2a4c6d8f0b1"


@pytest.fixture
def factory(disposable_database):
    Base.metadata.create_all(disposable_database)
    return sessionmaker(disposable_database, expire_on_commit=False)


def add_event(factory, event_type=REQUESTED, created_at=None, **columns) -> UUID:
    event_id = uuid4()
    with factory.begin() as session:
        session.add(
            OutboxEventModel(
                id=event_id,
                tenant_id=TENANT,
                event_type=event_type,
                schema_version="v1",
                correlation_id=uuid4(),
                idempotency_key=f"key-{event_id}",
                payload={"run_id": str(uuid4())},
                **({} if created_at is None else {"created_at": created_at}),
                **columns,
            )
        )
    return event_id


def claim(factory, worker="worker-a", now=T0, lease_seconds=60):
    with factory.begin() as session:
        return SqlAlchemyOutboxEventRepository(session).claim_next_run_event(
            worker, lease_seconds, now
        )


def call(factory, method, *args):
    """Run one repository method in its own committed transaction."""
    with factory.begin() as session:
        return getattr(SqlAlchemyOutboxEventRepository(session), method)(*args)


def row(factory, event_id) -> OutboxEventModel:
    with factory() as session:
        return session.get(OutboxEventModel, event_id)


def test_claim_takes_the_oldest_requested_event_first(factory):
    newest = add_event(factory, created_at=T0 - timedelta(minutes=1))
    oldest = add_event(factory, created_at=T0 - timedelta(hours=3))
    middle = add_event(factory, created_at=T0 - timedelta(hours=1))

    claimed = [claim(factory, f"w{index}") for index in range(4)]

    assert [item.event.id for item in claimed[:3]] == [oldest, middle, newest]
    assert claimed[3] is None
    assert claimed[0].created_at == T0 - timedelta(hours=3)
    assert claimed[0].event.event_type == REQUESTED and claimed[0].event.tenant_id == TENANT


def test_claim_breaks_a_created_at_tie_by_id(factory):
    ids = sorted(add_event(factory, created_at=T0) for _ in range(3))

    claimed = [claim(factory, f"w{index}").event.id for index in range(3)]

    assert claimed == ids


def test_claim_only_takes_run_requested_events(factory):
    old = T0 - timedelta(days=1)
    add_event(factory, CANCELLED, created_at=old)
    add_event(factory, TRIAGE, created_at=old)
    add_event(factory, "proposal.review-branch.requested.v1", created_at=old)
    requested = add_event(factory, REQUESTED, created_at=T0)

    assert claim(factory).event.id == requested
    assert claim(factory, "worker-b") is None


def test_claim_records_the_owner_lease_and_attempt(factory):
    event_id = add_event(factory)

    claimed = claim(factory, "worker-a", T0, lease_seconds=45)

    stored = row(factory, event_id)
    assert claimed.attempts == 1 and stored.attempts == 1
    assert stored.claimed_by == "worker-a"
    assert stored.lease_expires_at == T0 + timedelta(seconds=45)
    assert stored.published_at is None and stored.last_error is None


def test_an_event_with_a_live_lease_is_not_claimed_again(factory):
    add_event(factory)
    assert claim(factory, "worker-a", T0, 60) is not None

    assert claim(factory, "worker-b", T0 + timedelta(seconds=59), 60) is None


def test_an_expired_lease_makes_the_event_claimable_and_counts_the_attempt(factory):
    event_id = add_event(factory)
    claim(factory, "dead-worker", T0, 60)

    reclaimed = claim(factory, "worker-b", T0 + timedelta(seconds=61), 60)

    stored = row(factory, event_id)
    assert reclaimed.event.id == event_id and reclaimed.attempts == 2
    assert stored.claimed_by == "worker-b" and stored.attempts == 2
    assert stored.lease_expires_at == T0 + timedelta(seconds=121)


def test_a_seeded_dead_claim_is_taken_over_after_its_lease(factory):
    event_id = add_event(
        factory, claimed_by="dead", lease_expires_at=T0 + timedelta(seconds=5), attempts=1
    )

    assert claim(factory, "worker-b", T0 + timedelta(seconds=1)) is None
    reclaimed = claim(factory, "worker-b", T0 + timedelta(seconds=6))

    assert reclaimed.event.id == event_id and reclaimed.attempts == 2


def test_renew_lease_extends_only_for_the_owner(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0, 60)

    later = T0 + timedelta(seconds=10)
    assert call(factory, "renew_lease", event_id, "worker-b", 60, later) is False
    assert row(factory, event_id).lease_expires_at == T0 + timedelta(seconds=60)

    later = T0 + timedelta(seconds=20)
    assert call(factory, "renew_lease", event_id, "worker-a", 60, later) is True
    stored = row(factory, event_id)
    assert stored.lease_expires_at == T0 + timedelta(seconds=80)
    assert stored.claimed_by == "worker-a" and stored.attempts == 1


def test_renew_lease_is_false_once_another_worker_took_the_expired_event(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0, 60)
    claim(factory, "worker-b", T0 + timedelta(seconds=61), 60)

    later = T0 + timedelta(seconds=62)
    assert call(factory, "renew_lease", event_id, "worker-a", 60, later) is False
    stored = row(factory, event_id)
    assert stored.claimed_by == "worker-b"
    assert stored.lease_expires_at == T0 + timedelta(seconds=121)


def test_an_expired_lease_nobody_took_stays_renewable_by_its_owner(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0, 60)

    later = T0 + timedelta(seconds=90)
    assert call(factory, "renew_lease", event_id, "worker-a", 60, later) is True
    assert claim(factory, "worker-b", T0 + timedelta(seconds=100)) is None


def test_renew_lease_is_false_after_complete_or_for_an_unknown_event(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a")
    call(factory, "complete", event_id, "worker-a", T0)

    assert call(factory, "renew_lease", event_id, "worker-a", 60, T0) is False
    assert call(factory, "renew_lease", uuid4(), "worker-a", 60, T0) is False


def test_release_for_retry_delays_the_next_claim(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0)
    retry_at = T0 + timedelta(seconds=2)

    released = call(
        factory, "release_for_retry", event_id, "worker-a", retry_at, "RunnerUnavailableError"
    )

    assert released is True
    stored = row(factory, event_id)
    assert stored.claimed_by is None and stored.lease_expires_at is None
    assert stored.next_attempt_at == retry_at
    assert stored.last_error == "RunnerUnavailableError"
    assert stored.published_at is None and stored.attempts == 1
    assert claim(factory, "worker-b", retry_at - timedelta(milliseconds=1)) is None
    retried = claim(factory, "worker-b", retry_at)
    assert retried.event.id == event_id and retried.attempts == 2
    assert row(factory, event_id).last_error == "RunnerUnavailableError"


def test_release_for_retry_by_a_worker_that_lost_the_event_changes_nothing(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0)
    claim(factory, "worker-b", T0 + timedelta(seconds=61))

    released = call(
        factory, "release_for_retry", event_id, "worker-a", T0 + timedelta(hours=1), "OSError"
    )

    stored = row(factory, event_id)
    assert released is False
    assert stored.claimed_by == "worker-b" and stored.next_attempt_at is None
    assert stored.last_error is None


def test_last_error_keeps_the_class_name_and_never_a_message(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a")
    secret = RuntimeError("POST http://worker:3001/execute failed: token=s3cr3t " + "x" * 400)

    with pytest.raises(ValueError, match="class name"):
        call(factory, "release_for_retry", event_id, "worker-a", T0, str(secret))
    with pytest.raises(ValueError, match="class name"):
        call(factory, "release_for_retry", event_id, "worker-a", T0, "x" * 201)
    assert row(factory, event_id).last_error is None

    assert call(factory, "release_for_retry", event_id, "worker-a", T0, type(secret).__name__)
    stored = row(factory, event_id)
    assert stored.last_error == "RuntimeError"
    assert "s3cr3t" not in stored.last_error


def test_complete_sets_published_at_and_the_event_is_never_claimed_again(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0)

    assert call(factory, "complete", event_id, "worker-a", T0 + timedelta(seconds=3)) is True

    stored = row(factory, event_id)
    assert stored.published_at == T0 + timedelta(seconds=3)
    assert stored.claimed_by is None and stored.lease_expires_at is None
    assert stored.attempts == 1
    assert claim(factory, "worker-b", T0 + timedelta(days=1)) is None
    assert call(factory, "complete", event_id, "worker-a", T0 + timedelta(days=1)) is False
    assert row(factory, event_id).published_at == T0 + timedelta(seconds=3)


def test_complete_by_a_worker_that_is_not_the_owner_does_nothing(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0)
    claim(factory, "worker-b", T0 + timedelta(seconds=61))

    assert call(factory, "complete", event_id, "worker-a", T0 + timedelta(seconds=62)) is False

    stored = row(factory, event_id)
    assert stored.published_at is None and stored.claimed_by == "worker-b"
    assert call(factory, "complete", event_id, "nobody", T0) is False
    assert call(factory, "complete", uuid4(), "worker-a", T0) is False


def test_complete_keeps_the_last_error_of_the_failed_attempts(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0)
    call(factory, "release_for_retry", event_id, "worker-a", T0, "RunnerUnavailableError")
    claim(factory, "worker-a", T0 + timedelta(seconds=1))

    call(factory, "complete", event_id, "worker-a", T0 + timedelta(seconds=2))

    stored = row(factory, event_id)
    assert stored.attempts == 2 and stored.last_error == "RunnerUnavailableError"


def claim_together(factory, claimers):
    barrier = Barrier(claimers)

    def one(index: int):
        with factory() as session:
            repository = SqlAlchemyOutboxEventRepository(session)
            barrier.wait(timeout=10)
            item = repository.claim_next_run_event(f"worker-{index}", 60, T0)
            session.commit()
            return None if item is None else item.event.id

    with ThreadPoolExecutor(claimers) as pool:
        return list(pool.map(one, range(claimers)))


def test_two_claim_loops_never_receive_the_same_event(factory):
    for round_number in range(60):
        event_id = add_event(factory, created_at=T0 - timedelta(seconds=round_number))

        winners = [item for item in claim_together(factory, 2) if item is not None]

        assert winners == [event_id], round_number
        assert row(factory, event_id).attempts == 1


def test_concurrent_claimers_split_several_events_without_overlap(factory):
    for round_number in range(25):
        created = {add_event(factory, created_at=T0 - timedelta(seconds=n)) for n in range(3)}

        results = claim_together(factory, 4)

        winners = [item for item in results if item is not None]
        assert len(winners) == 3 and set(winners) == created, round_number
        with factory.begin() as session:
            session.query(OutboxEventModel).delete()


def test_a_claim_is_not_blocked_by_publish_outbox_holding_other_rows(factory):
    cancelled = add_event(factory, CANCELLED, created_at=T0 - timedelta(hours=1))
    requested = add_event(factory, created_at=T0)
    claimed_through = add_event(factory, created_at=T0 + timedelta(seconds=1))
    with factory() as publisher, factory() as dispatcher:
        # PublishOutbox keeps its FOR UPDATE until the whole batch commits.
        listed = SqlAlchemyOutboxEventRepository(publisher).list_unpublished(100)
        assert [event.id for event in listed] == [cancelled]
        with pytest.raises(OperationalError):
            dispatcher.execute(
                select(OutboxEventModel.id)
                .where(OutboxEventModel.id == cancelled)
                .with_for_update(nowait=True)
            )
        dispatcher.rollback()

        dispatcher.execute(text("SET LOCAL lock_timeout = '1s'"))
        repository = SqlAlchemyOutboxEventRepository(dispatcher)
        item = repository.claim_next_run_event("worker-a", 60, T0)
        assert item.event.id == requested
        assert repository.renew_lease(requested, "worker-a", 60, T0) is True
        assert repository.complete(requested, "worker-a", T0) is True
        assert repository.claim_next_run_event("worker-a", 60, T0).event.id == claimed_through
        dispatcher.commit()
        publisher.rollback()


def test_list_unpublished_never_returns_run_requested_events_in_any_state(factory):
    add_event(factory)  # never claimed
    add_event(factory, claimed_by="w", lease_expires_at=T0 + timedelta(hours=1), attempts=1)
    add_event(factory, claimed_by="w", lease_expires_at=T0 - timedelta(hours=1), attempts=1)
    add_event(factory, next_attempt_at=T0 + timedelta(hours=1), last_error="OSError", attempts=1)
    add_event(factory, published_at=T0)
    cancelled = add_event(factory, CANCELLED)
    triage = add_event(factory, TRIAGE)

    with factory() as session:
        listed = SqlAlchemyOutboxEventRepository(session).list_unpublished(100)

    assert sorted(event.id for event in listed) == sorted([cancelled, triage])
    assert {event.event_type for event in listed} == {CANCELLED, TRIAGE}


def test_a_backlog_of_run_requests_does_not_starve_the_other_lanes(factory):
    with factory.begin() as session:
        session.add_all(
            OutboxEventModel(
                tenant_id=TENANT,
                event_type=REQUESTED,
                schema_version="v1",
                correlation_id=uuid4(),
                idempotency_key=f"backlog-{index}",
                payload={},
            )
            for index in range(150)
        )
    others = {add_event(factory, TRIAGE) for _ in range(3)} | {add_event(factory, CANCELLED)}

    with factory() as session:
        listed = SqlAlchemyOutboxEventRepository(session).list_unpublished(100)

    assert {event.id for event in listed} == others


def test_append_leaves_a_new_event_unclaimed_and_oldest_first(factory):
    first, second = (
        OutboxEvent(uuid4(), TENANT, REQUESTED, "v1", uuid4(), None, f"append-{index}", {})
        for index in range(2)
    )
    with factory.begin() as session:
        SqlAlchemyOutboxEventRepository(session).append(first)
    with factory.begin() as session:
        SqlAlchemyOutboxEventRepository(session).append(second)

    stored = row(factory, first.id)
    assert stored.attempts == 0 and stored.claimed_by is None and stored.last_error is None
    assert stored.lease_expires_at is None and stored.next_attempt_at is None
    assert stored.created_at is not None
    assert claim(factory).event.id == first.id


def add_run(factory, status="queued") -> UUID:
    project_id, run_id = uuid4(), uuid4()
    with factory.begin() as session:
        session.add(
            ProjectModel(id=project_id, tenant_id=TENANT, name="p", default_target="web_ui")
        )
        session.flush()
        case_id = f"case-{run_id}"
        session.add(
            TestCaseModel(
                id=case_id,
                tenant_id=TENANT,
                project_id=project_id,
                target_type="web_ui",
                revision="a" * 40,
            )
        )
        session.flush()
        session.add(
            TestRunModel(
                id=run_id,
                tenant_id=TENANT,
                project_id=project_id,
                test_case_id=case_id,
                revision="a" * 40,
                status=status,
                correlation_id=uuid4(),
                version=1,
            )
        )
    return run_id


def fail_dispatch(factory, run_id, reason, now=T0):
    with factory.begin() as session:
        runs = SqlAlchemyRunRepository(session)
        runs.fail_dispatch(runs.get(TENANT, run_id), reason, now)


def dispatch_events(factory, run_id):
    with factory() as session:
        return list(
            session.scalars(
                select(ActivityEventModel).where(
                    ActivityEventModel.run_id == run_id, ActivityEventModel.stage == "dispatch"
                )
            )
        )


def stored_run(factory, run_id) -> TestRunModel:
    with factory() as session:
        return session.get(TestRunModel, run_id)


@pytest.mark.parametrize(
    "reason", [RUNNER_UNAVAILABLE, DISPATCH_DEADLINE_EXCEEDED, DISPATCH_REJECTED]
)
def test_fail_dispatch_marks_the_run_errored_with_a_safe_reason(factory, reason):
    run_id = add_run(factory)

    fail_dispatch(factory, run_id, reason, T0)

    stored = stored_run(factory, run_id)
    assert stored.status == "errored" and stored.version == 2
    assert stored.result is None  # no invented runner verdict
    (event,) = dispatch_events(factory, run_id)
    assert (event.source, event.status) == ("workflow", "errored")
    assert event.event_metadata == {"reason_code": reason}
    assert event.safe_summary == DISPATCH_FAILURE_REASONS[reason]
    assert event.occurred_at == T0 and event.tenant_id == TENANT


def test_fail_dispatch_is_idempotent_for_the_same_reason(factory):
    run_id = add_run(factory)
    fail_dispatch(factory, run_id, RUNNER_UNAVAILABLE)

    fail_dispatch(factory, run_id, RUNNER_UNAVAILABLE, T0 + timedelta(seconds=5))

    assert stored_run(factory, run_id).version == 2
    assert len(dispatch_events(factory, run_id)) == 1


def test_fail_dispatch_refuses_to_replace_a_different_reason(factory):
    run_id = add_run(factory)
    fail_dispatch(factory, run_id, RUNNER_UNAVAILABLE)

    with pytest.raises(RunStateError, match="terminal"):
        fail_dispatch(factory, run_id, DISPATCH_REJECTED)

    assert [event.event_metadata for event in dispatch_events(factory, run_id)] == [
        {"reason_code": RUNNER_UNAVAILABLE}
    ]


@pytest.mark.parametrize("status", ["passed", "failed", "cancelled", "skipped"])
def test_fail_dispatch_refuses_a_run_that_already_has_an_outcome(factory, status):
    run_id = add_run(factory, status)

    with pytest.raises(RunStateError, match="terminal"):
        fail_dispatch(factory, run_id, RUNNER_UNAVAILABLE)

    stored = stored_run(factory, run_id)
    assert stored.status == status and stored.version == 1
    assert dispatch_events(factory, run_id) == []


def test_fail_dispatch_refuses_an_errored_run_that_has_a_runner_verdict(factory):
    run_id = add_run(factory, "errored")  # errored by the runner, not by dispatch

    with pytest.raises(RunStateError, match="terminal"):
        fail_dispatch(factory, run_id, RUNNER_UNAVAILABLE)

    assert dispatch_events(factory, run_id) == []


def test_fail_dispatch_rejects_an_unknown_reason(factory):
    run_id = add_run(factory)

    for reason in ("boom", "", "http://worker/execute: connection refused"):
        with pytest.raises(RunStateError, match="reason"):
            fail_dispatch(factory, run_id, reason)

    assert stored_run(factory, run_id).status == "queued"
    assert dispatch_events(factory, run_id) == []


def test_fail_dispatch_with_a_stale_version_raises_and_changes_nothing(factory):
    run_id = add_run(factory)
    with factory.begin() as session:
        stale = SqlAlchemyRunRepository(session).get(TENANT, run_id)
    with factory.begin() as session:
        session.execute(
            text("UPDATE test_runs SET version = version + 1 WHERE id = :id"), {"id": run_id}
        )

    with pytest.raises(ConcurrentRunUpdateError):
        with factory.begin() as session:
            SqlAlchemyRunRepository(session).fail_dispatch(stale, RUNNER_UNAVAILABLE, T0)

    stored = stored_run(factory, run_id)
    assert stored.status == "queued" and stored.version == 2
    assert dispatch_events(factory, run_id) == []


def test_domain_fail_dispatch_moves_a_queued_run_to_errored():
    from domain.runs import TestRun

    run = TestRun.create(
        tenant_id=TENANT,
        project_id=uuid4(),
        test_case_id="case",
        revision="a" * 40,
        correlation_id=uuid4(),
    )

    run.fail_dispatch(DISPATCH_DEADLINE_EXCEEDED)

    assert run.status is RunLifecycleStatus.ERRORED and run.version == 2 and run.result is None


def test_the_dispatchable_index_serves_the_claim_query_on_a_large_table(
    factory, disposable_database
):
    with factory.begin() as session:
        session.execute(
            text(
                "INSERT INTO outbox_events (id, tenant_id, event_type, schema_version, "
                "correlation_id, idempotency_key, payload, created_at, published_at) "
                "SELECT gen_random_uuid(), 't', :type, 'v1', gen_random_uuid(), 'k-' || n, "
                "'{}'::jsonb, now() - (n || ' seconds')::interval, "
                "CASE WHEN n % 200 = 0 THEN NULL ELSE now() END "
                "FROM generate_series(1, 12000) AS n"
            ),
            {"type": REQUESTED},
        )
        session.execute(text("ANALYZE outbox_events"))
    with Session(disposable_database) as session:
        plan = "\n".join(
            session.scalars(
                text(
                    "EXPLAIN SELECT id FROM outbox_events WHERE event_type = :type "
                    "AND published_at IS NULL AND (lease_expires_at IS NULL OR "
                    "lease_expires_at < now()) AND (next_attempt_at IS NULL OR "
                    "next_attempt_at <= now()) ORDER BY created_at, id LIMIT 1 "
                    "FOR UPDATE SKIP LOCKED"
                ),
                {"type": REQUESTED},
            )
        )
    print(plan)
    assert "ix_outbox_events_dispatchable" in plan and "Seq Scan" not in plan


@pytest.fixture
def alembic_config(disposable_database, monkeypatch):
    url = disposable_database.url.render_as_string(hide_password=False)
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(database_url=url))
    return Config("alembic.ini")


def outbox_schema(engine):
    inspector = inspect(engine)
    columns = {column["name"]: column for column in inspector.get_columns("outbox_events")}
    indexes = {index["name"]: index for index in inspector.get_indexes("outbox_events")}
    return columns, indexes


NEW_COLUMNS = {
    "created_at",
    "attempts",
    "claimed_by",
    "lease_expires_at",
    "next_attempt_at",
    "last_error",
}


def test_migration_adds_and_removes_the_claim_columns_and_keeps_old_rows(
    disposable_database, alembic_config
):
    heads = ScriptDirectory.from_config(alembic_config).get_heads()
    assert len(heads) == 1
    command.upgrade(alembic_config, PREVIOUS_HEAD)
    old_id = uuid4()
    with disposable_database.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO outbox_events (id, tenant_id, event_type, schema_version, "
                "correlation_id, idempotency_key, payload) "
                "VALUES (:id, 't', :type, 'v1', gen_random_uuid(), 'legacy', '{}'::jsonb)"
            ),
            {"id": old_id, "type": REQUESTED},
        )
    columns, indexes = outbox_schema(disposable_database)
    assert not NEW_COLUMNS & set(columns) and "ix_outbox_events_dispatchable" not in indexes

    command.upgrade(alembic_config, "head")

    columns, indexes = outbox_schema(disposable_database)
    assert NEW_COLUMNS <= set(columns)
    assert columns["created_at"]["nullable"] is False and columns["attempts"]["nullable"] is False
    assert all(columns[name]["nullable"] for name in NEW_COLUMNS - {"created_at", "attempts"})
    assert columns["claimed_by"]["type"].length == 100
    assert columns["last_error"]["type"].length == 200
    assert indexes["ix_outbox_events_dispatchable"]["column_names"] == ["created_at"]
    predicate = indexes["ix_outbox_events_dispatchable"]["dialect_options"]["postgresql_where"]
    assert "published_at IS NULL" in predicate and "test.run.requested.v1" in predicate
    with disposable_database.connect() as connection:
        legacy = connection.execute(
            text("SELECT attempts, claimed_by, created_at, published_at FROM outbox_events")
        ).one()
        assert legacy.attempts == 0 and legacy.claimed_by is None
        assert legacy.created_at is not None and legacy.published_at is None
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == heads[0]

    command.downgrade(alembic_config, PREVIOUS_HEAD)

    columns, indexes = outbox_schema(disposable_database)
    assert not NEW_COLUMNS & set(columns) and "ix_outbox_events_dispatchable" not in indexes
    with disposable_database.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(text("outbox_events"))) == 1
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == PREVIOUS_HEAD

    command.upgrade(alembic_config, "head")

    columns, indexes = outbox_schema(disposable_database)
    assert NEW_COLUMNS <= set(columns) and "ix_outbox_events_dispatchable" in indexes


def test_the_model_and_the_migrated_schema_agree_on_the_claim_columns(
    disposable_database, alembic_config
):
    command.upgrade(alembic_config, "head")
    migrated, migrated_indexes = outbox_schema(disposable_database)
    modelled = OutboxEventModel.__table__

    for name in NEW_COLUMNS:
        assert migrated[name]["nullable"] == modelled.c[name].nullable, name
    assert {index.name for index in modelled.indexes} >= {"ix_outbox_events_dispatchable"}
    assert "ix_outbox_events_dispatchable" in migrated_indexes
