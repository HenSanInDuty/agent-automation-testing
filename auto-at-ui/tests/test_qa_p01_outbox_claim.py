"""QA gap tests for phase 1 of the run dispatch plan (claim/lease queue on `outbox_events`).

Complements tests/test_outbox_claim.py: boundaries, unicode/long worker ids, races that the
developer file does not cover (expired-lease race, queue drain, concurrent fail_dispatch,
cancel vs fail_dispatch), other lanes of `list_unpublished`, and migration with legacy data.
Real PostgreSQL on isolated databases only; nothing touches application storage.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from types import SimpleNamespace
from uuid import UUID, uuid4

import config
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from auto_at.contracts.events import EventType
from domain.runs import (
    DISPATCH_REJECTED,
    RUNNER_UNAVAILABLE,
    OutboxEvent,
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
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

pytest_plugins = ["vision_trace_fixtures"]

REQUESTED = EventType.TEST_RUN_REQUESTED.value
TENANT = "tenant-qa-p01"
T0 = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
PREVIOUS_HEAD = "e2a4c6d8f0b1"
OTHER_LANES = [
    "test.run.cancelled.v1",
    "agent.triage.requested.v1",
    "agent.run_report.requested.v1",
    "agent.test_generation.requested.v1",
    "agent.visual_exploration.requested.v1",
    "agent.checklist_analysis.requested.v1",
    "proposal.review-branch.requested.v1",
]


@pytest.fixture
def factory(disposable_database):
    Base.metadata.create_all(disposable_database)
    return sessionmaker(disposable_database, expire_on_commit=False)


def add_event(factory, event_type=REQUESTED, **columns) -> UUID:
    event_id = uuid4()
    with factory.begin() as session:
        session.add(
            OutboxEventModel(
                id=event_id,
                tenant_id=columns.pop("tenant_id", TENANT),
                event_type=event_type,
                schema_version="v1",
                correlation_id=uuid4(),
                idempotency_key=columns.pop("idempotency_key", f"key-{event_id}"),
                payload={"run_id": str(uuid4())},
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
    with factory.begin() as session:
        return getattr(SqlAlchemyOutboxEventRepository(session), method)(*args)


def row(factory, event_id) -> OutboxEventModel:
    with factory() as session:
        return session.get(OutboxEventModel, event_id)


def claim_together(factory, claimers, now=T0):
    barrier = Barrier(claimers)

    def one(index: int):
        with factory() as session:
            repository = SqlAlchemyOutboxEventRepository(session)
            barrier.wait(timeout=10)
            item = repository.claim_next_run_event(f"qa-worker-{index}", 60, now)
            session.commit()
            return None if item is None else item.event.id

    with ThreadPoolExecutor(claimers) as pool:
        return list(pool.map(one, range(claimers)))


# --- lease / backoff boundaries -----------------------------------------------------------------


def test_qa_lease_expiring_exactly_now_is_not_yet_claimable_but_one_microsecond_later_is(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0, 60)
    expiry = T0 + timedelta(seconds=60)

    assert claim(factory, "worker-b", expiry) is None  # strict `<`
    taken = claim(factory, "worker-b", expiry + timedelta(microseconds=1))

    assert taken is not None and taken.event.id == event_id and taken.attempts == 2


def test_qa_next_attempt_at_equal_to_now_is_claimable(factory):
    event_id = add_event(factory, next_attempt_at=T0, last_error="OSError", attempts=1)

    assert claim(factory, "worker-a", T0 - timedelta(microseconds=1)) is None
    assert claim(factory, "worker-a", T0).event.id == event_id


def test_qa_zero_second_lease_is_reclaimable_right_after_but_not_at_the_same_instant(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0, 0)

    assert claim(factory, "worker-b", T0) is None
    assert claim(factory, "worker-b", T0 + timedelta(microseconds=1)).event.id == event_id
    assert row(factory, event_id).attempts == 2


def test_qa_a_lease_that_is_both_expired_and_delayed_waits_for_the_later_of_the_two(factory):
    event_id = add_event(
        factory,
        claimed_by="dead",
        lease_expires_at=T0 - timedelta(hours=1),
        next_attempt_at=T0 + timedelta(seconds=30),
        attempts=1,
    )

    assert claim(factory, "worker-a", T0 + timedelta(seconds=29)) is None
    assert claim(factory, "worker-a", T0 + timedelta(seconds=30)).event.id == event_id


# --- worker id: length and unicode ------------------------------------------------------------


def test_qa_worker_id_of_exactly_100_characters_works_and_101_is_refused_without_side_effects(
    factory,
):
    event_id = add_event(factory)

    with pytest.raises(DBAPIError):
        claim(factory, "w" * 101)
    untouched = row(factory, event_id)
    assert untouched.claimed_by is None and untouched.attempts == 0

    assert claim(factory, "w" * 100).event.id == event_id
    assert row(factory, event_id).claimed_by == "w" * 100


def test_qa_vietnamese_worker_ids_are_matched_exactly(factory):
    event_id = add_event(factory)
    owner = "công-nhân-Ư-01"
    claim(factory, owner)

    for impostor in ("cong-nhan-Ư-01", "CÔNG-NHÂN-Ư-01", "công-nhân-Ư-0", owner + " ", ""):
        assert call(factory, "renew_lease", event_id, impostor, 60, T0) is False
        assert call(factory, "complete", event_id, impostor, T0) is False
        assert call(factory, "release_for_retry", event_id, impostor, T0, "OSError") is False
    stored = row(factory, event_id)
    assert stored.claimed_by == owner and stored.published_at is None and stored.last_error is None
    assert call(factory, "complete", event_id, owner, T0 + timedelta(seconds=1)) is True


@pytest.mark.parametrize(
    "bad_name",
    ["", " ", "Runner Error", "RuntimeError: boom", "a.b", "http://x/execute", "x\n", "0Error"],
)
def test_qa_last_error_rejects_anything_that_is_not_a_bare_class_name(factory, bad_name):
    event_id = add_event(factory)
    claim(factory, "worker-a")

    with pytest.raises(ValueError, match="class name"):
        call(factory, "release_for_retry", event_id, "worker-a", T0, bad_name)

    stored = row(factory, event_id)
    assert stored.claimed_by == "worker-a" and stored.last_error is None


def test_qa_a_second_release_overwrites_last_error_with_the_new_class_name(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0)
    call(factory, "release_for_retry", event_id, "worker-a", T0, "RunnerUnavailableError")
    claim(factory, "worker-a", T0)

    call(factory, "release_for_retry", event_id, "worker-a", T0, "ConcurrentRunUpdateError")

    stored = row(factory, event_id)
    assert stored.last_error == "ConcurrentRunUpdateError" and stored.attempts == 2


# --- isolation between rows and between workers ------------------------------------------------


def test_qa_operations_on_one_event_never_touch_another_workers_event(factory):
    first = add_event(factory, created_at=T0 - timedelta(minutes=2))
    second = add_event(factory, created_at=T0 - timedelta(minutes=1))
    claim(factory, "worker-a", T0)
    claim(factory, "worker-b", T0)

    assert call(factory, "complete", second, "worker-a", T0) is False
    assert call(factory, "renew_lease", second, "worker-a", 999, T0) is False
    assert call(factory, "release_for_retry", second, "worker-a", T0, "OSError") is False

    b_row = row(factory, second)
    assert b_row.claimed_by == "worker-b" and b_row.published_at is None
    assert b_row.lease_expires_at == T0 + timedelta(seconds=60) and b_row.last_error is None
    assert row(factory, first).claimed_by == "worker-a"
    assert call(factory, "complete", first, "worker-a", T0) is True
    assert row(factory, second).published_at is None


@pytest.mark.parametrize("event_type", OTHER_LANES)
def test_qa_claim_operations_do_not_complete_or_claim_other_lanes(factory, event_type):
    event_id = add_event(factory, event_type)

    assert claim(factory) is None
    assert call(factory, "complete", event_id, "worker-a", T0) is False
    assert call(factory, "renew_lease", event_id, "worker-a", 60, T0) is False
    stored = row(factory, event_id)
    assert stored.published_at is None and stored.claimed_by is None and stored.attempts == 0


# --- concurrency (AC 9) beyond the developer file ----------------------------------------------


def test_qa_two_claimers_racing_for_an_expired_lease_produce_exactly_one_new_owner(factory):
    for round_number in range(40):
        event_id = add_event(factory, created_at=T0 - timedelta(seconds=round_number))
        claim(factory, "dead-worker", T0, 60)
        later = T0 + timedelta(seconds=61)

        winners = [w for w in claim_together(factory, 2, later) if w is not None]

        assert winners == [event_id], round_number
        stored = row(factory, event_id)
        assert stored.attempts == 2 and stored.claimed_by.startswith("qa-worker-")
        call(factory, "complete", event_id, stored.claimed_by, later)  # keep the next round clean


def test_qa_six_claimers_draining_a_queue_get_every_event_exactly_once_oldest_first(factory):
    total = 40
    ids = [add_event(factory, created_at=T0 - timedelta(seconds=total - n)) for n in range(total)]
    barrier = Barrier(6)

    def drain(index: int):
        taken = []
        with factory() as session:
            repository = SqlAlchemyOutboxEventRepository(session)
            barrier.wait(timeout=10)
            while True:
                item = repository.claim_next_run_event(f"drain-{index}", 600, T0)
                session.commit()
                if item is None:
                    return taken
                taken.append((item.created_at, item.event.id, item.attempts))

    with ThreadPoolExecutor(6) as pool:
        per_worker = list(pool.map(drain, range(6)))

    everything = [entry for taken in per_worker for entry in taken]
    assert sorted(event_id for _, event_id, _ in everything) == sorted(ids)
    assert len({event_id for _, event_id, _ in everything}) == total
    assert {attempts for _, _, attempts in everything} == {1}
    for taken in per_worker:
        stamps = [created for created, _, _ in taken]
        assert stamps == sorted(stamps)  # each worker saw its events oldest first
    with factory() as session:
        assert (
            session.scalar(text("SELECT sum(attempts) FROM outbox_events")) == total
        )  # no event was claimed twice


def test_qa_concurrent_claim_and_complete_by_the_old_owner_cannot_resurrect_a_lost_event(factory):
    event_id = add_event(factory)
    claim(factory, "worker-a", T0, 60)
    barrier = Barrier(2)

    def old_owner_completes():
        with factory() as session:
            barrier.wait(timeout=10)
            done = SqlAlchemyOutboxEventRepository(session).complete(
                event_id, "worker-a", T0 + timedelta(seconds=62)
            )
            session.commit()
            return done

    def new_owner_claims():
        with factory() as session:
            barrier.wait(timeout=10)
            item = SqlAlchemyOutboxEventRepository(session).claim_next_run_event(
                "worker-b", 60, T0 + timedelta(seconds=61)
            )
            session.commit()
            return item

    with ThreadPoolExecutor(2) as pool:
        completed, claimed = [
            f.result() for f in (pool.submit(old_owner_completes), pool.submit(new_owner_claims))
        ]

    stored = row(factory, event_id)
    # either order is legal; the invariant is that the two results agree with the stored row
    if completed:
        assert claimed is None and stored.published_at is not None
    else:
        assert claimed is not None and stored.claimed_by == "worker-b"
        assert stored.published_at is None


# --- runs: fail_dispatch -----------------------------------------------------------------------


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


def stored_run(factory, run_id) -> TestRunModel:
    with factory() as session:
        return session.get(TestRunModel, run_id)


def activity(factory, run_id):
    with factory() as session:
        return list(
            session.scalars(select(ActivityEventModel).where(ActivityEventModel.run_id == run_id))
        )


def fail_dispatch_together(factory, run_id):
    barrier = Barrier(2)

    def attempt(reason):
        with factory() as session:
            repository = SqlAlchemyRunRepository(session)
            run = repository.get(TENANT, run_id)
            barrier.wait(timeout=10)
            try:
                repository.fail_dispatch(run, reason, T0)
                session.commit()
                return "ok"
            except (ConcurrentRunUpdateError, RunStateError) as error:
                session.rollback()
                return type(error).__name__

    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(attempt, [RUNNER_UNAVAILABLE, DISPATCH_REJECTED]))


def test_qa_two_workers_failing_the_same_run_at_once_write_exactly_one_outcome(factory):
    for _ in range(10):
        run_id = add_run(factory)

        outcomes = fail_dispatch_together(factory, run_id)

        assert outcomes.count("ok") == 1, outcomes
        assert stored_run(factory, run_id).status == "errored"
        assert stored_run(factory, run_id).version == 2
        assert len(activity(factory, run_id)) == 1


def test_qa_fail_dispatch_with_a_run_read_before_a_cancel_does_not_overwrite_the_cancel(factory):
    run_id = add_run(factory)
    with factory.begin() as session:
        stale = SqlAlchemyRunRepository(session).get(TENANT, run_id)
    with factory.begin() as session:
        repository = SqlAlchemyRunRepository(session)
        repository.cancel(repository.get(TENANT, run_id))

    with pytest.raises(ConcurrentRunUpdateError):
        with factory.begin() as session:
            SqlAlchemyRunRepository(session).fail_dispatch(stale, RUNNER_UNAVAILABLE, T0)

    assert stored_run(factory, run_id).status == "cancelled"
    assert activity(factory, run_id) == []


def test_qa_cancel_after_fail_dispatch_with_a_stale_run_is_rejected_and_run_stays_errored(factory):
    run_id = add_run(factory)
    with factory.begin() as session:
        stale = SqlAlchemyRunRepository(session).get(TENANT, run_id)
    with factory.begin() as session:
        repository = SqlAlchemyRunRepository(session)
        repository.fail_dispatch(repository.get(TENANT, run_id), RUNNER_UNAVAILABLE, T0)

    with pytest.raises(ConcurrentRunUpdateError):
        with factory.begin() as session:
            SqlAlchemyRunRepository(session).cancel(stale)

    assert stored_run(factory, run_id).status == "errored"


def test_qa_fail_dispatch_and_its_activity_event_roll_back_together(factory):
    run_id = add_run(factory)

    with factory() as session:
        repository = SqlAlchemyRunRepository(session)
        repository.fail_dispatch(repository.get(TENANT, run_id), RUNNER_UNAVAILABLE, T0)
        session.rollback()

    assert stored_run(factory, run_id).status == "queued"
    assert activity(factory, run_id) == []


def test_qa_fail_dispatch_does_not_fabricate_a_result_or_touch_other_runs(factory):
    run_id, bystander = add_run(factory), add_run(factory)

    with factory.begin() as session:
        repository = SqlAlchemyRunRepository(session)
        repository.fail_dispatch(repository.get(TENANT, run_id), DISPATCH_REJECTED, T0)

    assert stored_run(factory, run_id).result is None
    assert stored_run(factory, bystander).status == "queued"
    assert stored_run(factory, bystander).version == 1
    assert activity(factory, bystander) == []
    (event,) = activity(factory, run_id)
    assert event.event_metadata == {"reason_code": DISPATCH_REJECTED}
    assert "Traceback" not in event.safe_summary and "http" not in event.safe_summary


# --- other lanes: list_unpublished / idempotency lookup regression ------------------------------


def test_qa_every_other_event_type_is_still_listed_and_claim_columns_do_not_hide_them(factory):
    expected = {add_event(factory, event_type) for event_type in OTHER_LANES}
    # an old-style requested row must never come back, even though it looks unclaimed
    add_event(factory, REQUESTED)
    # claim columns on a different lane must not make list_unpublished skip it
    leased_other = add_event(
        factory,
        "agent.triage.requested.v1",
        claimed_by="stray",
        lease_expires_at=T0 + timedelta(days=1),
        attempts=3,
    )
    expected.add(leased_other)

    with factory() as session:
        listed = SqlAlchemyOutboxEventRepository(session).list_unpublished(100)

    assert {event.id for event in listed} == expected
    assert [event.id for event in listed] == sorted(event.id for event in listed)  # id order kept


def test_qa_list_unpublished_limit_counts_only_non_requested_events(factory):
    for _ in range(30):
        add_event(factory, REQUESTED)
    others = [add_event(factory, "agent.triage.requested.v1") for _ in range(5)]

    with factory() as session:
        listed = SqlAlchemyOutboxEventRepository(session).list_unpublished(3)

    assert len(listed) == 3 and {event.id for event in listed} <= set(others)


def test_qa_mark_published_still_finishes_other_lanes_and_they_leave_the_list(factory):
    event_id = add_event(factory, "agent.run_report.requested.v1")

    with factory.begin() as session:
        repository = SqlAlchemyOutboxEventRepository(session)
        assert [event.id for event in repository.list_unpublished(10)] == [event_id]
        repository.mark_published(event_id, T0)

    with factory() as session:
        assert SqlAlchemyOutboxEventRepository(session).list_unpublished(10) == []
    assert row(factory, event_id).published_at == T0


def test_qa_get_by_idempotency_key_still_returns_requested_events_with_every_field(factory):
    event = OutboxEvent(
        uuid4(), TENANT, REQUESTED, "v1", uuid4(), uuid4(), "create-run:nên-có-dấu:1", {"k": "v"}
    )
    with factory.begin() as session:
        SqlAlchemyOutboxEventRepository(session).append(event)

    with factory() as session:
        repository = SqlAlchemyOutboxEventRepository(session)
        assert repository.get_by_idempotency_key(TENANT, event.idempotency_key) == event
        assert repository.get_by_idempotency_key("other-tenant", event.idempotency_key) is None
        assert repository.get_by_idempotency_key(TENANT, "missing") is None


# --- migration (AC 11) ---------------------------------------------------------------------------


@pytest.fixture
def alembic_config(disposable_database, monkeypatch):
    url = disposable_database.url.render_as_string(hide_password=False)
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(database_url=url))
    return Config("alembic.ini")


def test_qa_migration_keeps_legacy_rows_and_legacy_unpublished_runs_are_claimable_after(
    disposable_database, alembic_config
):
    command.upgrade(alembic_config, PREVIOUS_HEAD)
    with disposable_database.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO outbox_events (id, tenant_id, event_type, schema_version, "
                "correlation_id, idempotency_key, payload, published_at) "
                "SELECT gen_random_uuid(), 't', :type, 'v1', gen_random_uuid(), 'legacy-' || n, "
                "'{}'::jsonb, CASE WHEN n <= 30 THEN now() ELSE NULL END "
                "FROM generate_series(1, 80) AS n"
            ),
            {"type": REQUESTED},
        )

    command.upgrade(alembic_config, "head")

    with disposable_database.connect() as connection:
        counts = connection.execute(
            text(
                "SELECT count(*), count(*) FILTER (WHERE published_at IS NULL), "
                "count(*) FILTER (WHERE attempts = 0 AND claimed_by IS NULL "
                "AND lease_expires_at IS NULL AND next_attempt_at IS NULL "
                "AND last_error IS NULL AND created_at IS NOT NULL) FROM outbox_events"
            )
        ).one()
    assert tuple(counts) == (80, 50, 80)
    session_factory = sessionmaker(disposable_database, expire_on_commit=False)
    claimed = [claim(session_factory, f"w{n}") for n in range(51)]
    assert [item is not None for item in claimed] == [True] * 50 + [False]
    assert len({item.event.id for item in claimed if item}) == 50

    command.downgrade(alembic_config, PREVIOUS_HEAD)
    command.upgrade(alembic_config, "head")
    with disposable_database.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM outbox_events")) == 80


def test_qa_migrated_outbox_schema_has_no_drift_against_the_models(
    disposable_database, alembic_config
):
    command.upgrade(alembic_config, "head")

    with disposable_database.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert [str(item) for item in diff if "outbox_events" in str(item)] == []

    # negative control: the comparison must notice a missing index and a widened column
    with disposable_database.begin() as connection:
        connection.execute(text("DROP INDEX ix_outbox_events_dispatchable"))
        connection.execute(text("ALTER TABLE outbox_events ALTER COLUMN claimed_by TYPE text"))
    with disposable_database.connect() as connection:
        drifted = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    text_diff = " ".join(str(item) for item in drifted if "outbox_events" in str(item))
    assert "ix_outbox_events_dispatchable" in text_diff and "claimed_by" in text_diff


def test_qa_head_is_unique_and_chains_from_the_previous_head(alembic_config):
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(alembic_config)

    # Later migrations sit on top of this one, so the head itself is not pinned here.
    assert len(script.get_heads()) == 1
    assert script.get_revision("c7d9e1f3a5b8").down_revision == PREVIOUS_HEAD
