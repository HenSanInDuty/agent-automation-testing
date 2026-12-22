"""Run dispatch lane (ADR-053): claim, send, retry, deadline, cancel, lease; real PostgreSQL.

The Playwright worker is a fake behind `HttpPlaywrightTransport`; the clock is fake. Time moves
only when a test moves it (`FakeClock.jump`/`advance`), so nothing waits for a real backoff or
lease. The only real waiting is `until`, which yields to the event loop while a thread finishes.
"""

import asyncio
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from auto_at.contracts import execution
from auto_at.contracts.events import EventType
from config import Settings
from domain.runs import (
    DISPATCH_DEADLINE_EXCEEDED,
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
from infrastructure.runners import RunnerUnavailableError
from infrastructure.workflows import run_dispatch
from infrastructure.workflows.run_dispatch import (
    DispatchLane,
    HttpRunCanceller,
    backoff_seconds,
    classify,
)
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

pytest_plugins = ["vision_trace_fixtures"]

TENANT = "tenant-dispatch"
T0 = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
REQUESTED = EventType.TEST_RUN_REQUESTED.value
CANCELLED = EventType.TEST_RUN_CANCELLED.value


class FakeClock:
    """`jump` moves time silently; `advance` also wakes the sleepers whose time has come."""

    def __init__(self, start: datetime = T0) -> None:
        self._now = start
        self._sleepers: list[tuple[datetime, asyncio.Future[None]]] = []

    def now(self) -> datetime:
        return self._now

    async def sleep(self, seconds: float) -> None:
        future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._sleepers.append((self._now + timedelta(seconds=seconds), future))
        await future

    def jump(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)

    def advance(self, seconds: float) -> None:
        self.jump(seconds)
        due = [item for item in self._sleepers if item[0] <= self._now]
        self._sleepers = [item for item in self._sleepers if item[0] > self._now]
        for _, future in due:
            if not future.done():
                future.set_result(None)


class Runner:
    """The Playwright worker. `outcomes` go one per send; the default verdict is passed."""

    def __init__(self) -> None:
        self.sent: list[UUID] = []
        self.cancelled: list[str] = []
        self.urls: list[str] = []
        self.outcomes: list[object] = []
        self.gate: threading.Event | None = None
        self.cancel_gate: threading.Event | None = None
        self.cancel_started = threading.Event()
        self.active = 0
        self.peak = 0
        self._lock = threading.Lock()

    def execute(self, request: execution.TestExecutionRequest) -> execution.TestExecutionResult:
        with self._lock:
            self.sent.append(request.run_id)
            self.active += 1
            self.peak = max(self.peak, self.active)
            outcome = self.outcomes.pop(0) if self.outcomes else "passed"
        try:
            if self.gate is not None:
                assert self.gate.wait(20), "the fake runner was never released"
            if isinstance(outcome, BaseException):
                raise outcome
            if callable(outcome):
                outcome = outcome(request)
            return execution.TestExecutionResult(
                run_id=request.run_id,
                correlation_id=request.correlation_id,
                status=execution.RunStatus(outcome),
                started_at="2026-12-19T12:00:00Z",
                completed_at="2026-12-19T12:00:01Z",
                summary="fake runner",
            )
        finally:
            with self._lock:
                self.active -= 1

    def cancel(self, run_id: str) -> None:
        self.cancelled.append(run_id)
        self.cancel_started.set()
        if self.cancel_gate is not None:
            assert self.cancel_gate.wait(5), "cancel blocked: it ran on the event loop thread"


@pytest.fixture
def runner(monkeypatch):
    fake = Runner()

    class Transport:
        def __init__(self, worker_url, timeout_seconds=90, progress_tenant_id=None) -> None:
            fake.urls.append(worker_url)

        def execute(self, request):
            return fake.execute(request)

        def cancel(self, run_id):
            fake.cancel(run_id)

    monkeypatch.setattr(run_dispatch, "HttpPlaywrightTransport", Transport)
    monkeypatch.setattr(run_dispatch, "RustFSArtifactStore", MagicMock())
    return fake


@pytest.fixture
def factory(disposable_database):
    Base.metadata.create_all(disposable_database)
    return sessionmaker(disposable_database, expire_on_commit=False)


@dataclass(frozen=True)
class Seeded:
    run_id: UUID
    event_id: UUID
    correlation_id: UUID
    project_id: UUID


def seed(
    factory,
    *,
    status: str = "queued",
    requested_at: datetime | None = T0,
    created_at: datetime = T0,
    mutate: Callable[[dict], None] | None = None,
    **columns,
) -> Seeded:
    """A run plus the `test.run.requested.v1` event `CreateRun` would have committed with it."""
    project_id, run_id, correlation_id, event_id = uuid4(), uuid4(), uuid4(), uuid4()
    case_id, revision = f"case-{run_id}", "a" * 40
    request = execution.TestExecutionRequest(
        run_id=run_id,
        correlation_id=correlation_id,
        project_id=project_id,
        test_case_id=case_id,
        target_type=execution.TargetType.WEB_UI,
        revision=revision,
    )
    payload: dict = {"run_id": str(run_id), "request": request.model_dump(mode="json")}
    if requested_at is not None:
        payload["requested_at"] = requested_at.isoformat()
    if mutate is not None:
        mutate(payload)
    with factory.begin() as session:
        session.add(
            ProjectModel(id=project_id, tenant_id=TENANT, name="p", default_target="web_ui")
        )
        session.flush()
        session.add(
            TestCaseModel(
                id=case_id,
                tenant_id=TENANT,
                project_id=project_id,
                target_type="web_ui",
                revision=revision,
            )
        )
        session.flush()
        session.add(
            TestRunModel(
                id=run_id,
                tenant_id=TENANT,
                project_id=project_id,
                test_case_id=case_id,
                revision=revision,
                status=status,
                correlation_id=correlation_id,
                version=1,
            )
        )
        session.flush()
        session.add(
            OutboxEventModel(
                id=event_id,
                tenant_id=TENANT,
                event_type=REQUESTED,
                schema_version="v1",
                correlation_id=correlation_id,
                idempotency_key=f"run:{run_id}",
                payload=payload,
                created_at=created_at,
                **columns,
            )
        )
    return Seeded(run_id, event_id, correlation_id, project_id)


def make_lane(factory, clock: FakeClock, **overrides) -> DispatchLane:
    return DispatchLane(Settings(**overrides), factory, clock)


def once(lane: DispatchLane, worker: str = "worker-a") -> bool:
    return asyncio.run(lane.run_once(worker))


def outbox(factory, seeded: Seeded) -> OutboxEventModel:
    with factory() as session:
        return session.get(OutboxEventModel, seeded.event_id)


def run_of(factory, seeded: Seeded) -> TestRunModel:
    with factory() as session:
        return session.get(TestRunModel, seeded.run_id)


def activity(factory, seeded: Seeded, stage: str | None = None) -> list[ActivityEventModel]:
    statement = select(ActivityEventModel).where(ActivityEventModel.run_id == seeded.run_id)
    if stage is not None:
        statement = statement.where(ActivityEventModel.stage == stage)
    with factory() as session:
        return list(
            session.scalars(
                statement.order_by(ActivityEventModel.occurred_at, ActivityEventModel.id)
            )
        )


def attempts_logged(factory, seeded: Seeded) -> list[int]:
    return [
        event.event_metadata["attempt"]
        for event in activity(factory, seeded, "dispatch")
        if event.status == "running"
    ]


def reason_codes(factory, seeded: Seeded) -> list[str]:
    return [
        event.event_metadata["reason_code"]
        for event in activity(factory, seeded, "dispatch")
        if event.status == "errored"
    ]


def queued_follow_ups(factory, seeded: Seeded) -> set[str]:
    with factory() as session:
        return set(
            session.scalars(
                select(OutboxEventModel.idempotency_key).where(
                    OutboxEventModel.idempotency_key.in_(
                        [f"triage:{seeded.run_id}:v1", f"run-report:{seeded.run_id}:v1"]
                    )
                )
            )
        )


def cancel_run(factory, seeded: Seeded) -> None:
    with factory.begin() as session:
        runs = SqlAlchemyRunRepository(session)
        runs.cancel(runs.get(TENANT, seeded.run_id))


def mark_run(factory, seeded: Seeded, status: str) -> None:
    with factory.begin() as session:
        session.get(TestRunModel, seeded.run_id).status = status


async def until(condition: Callable[[], object], timeout: float = 30.0) -> None:
    """Yield to the loop until a worker thread has done its part (real, but only milliseconds)."""
    limit = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < limit, "the expected state was never reached"
        await asyncio.sleep(0.001)


async def drive(clock: FakeClock, condition: Callable[[], object], step: float = 0.1) -> None:
    """Like `until`, but also wakes the lane's poll sleepers by moving the fake clock."""
    limit = time.monotonic() + 30
    while not condition():
        assert time.monotonic() < limit, "the lane never reached the expected state"
        clock.advance(step)
        await asyncio.sleep(0.001)


def events_named(caplog, name: str) -> list[logging.LogRecord]:
    return [record for record in caplog.records if getattr(record, "event", None) == name]


# -- the happy path and runner verdicts ------------------------------------------------------


def test_a_run_is_sent_once_recorded_and_its_event_completed(factory, runner):
    seeded = seed(factory)
    lane = make_lane(factory, FakeClock())

    assert once(lane) is True

    assert runner.sent == [seeded.run_id]
    run = run_of(factory, seeded)
    assert run.status == "passed" and run.result["status"] == "passed"
    event = outbox(factory, seeded)
    assert event.attempts == 1 and event.published_at is not None
    assert event.claimed_by is None and event.lease_expires_at is None
    assert [(item.stage, item.status) for item in activity(factory, seeded, "dispatch")] == [
        ("dispatch", "running")
    ]
    assert attempts_logged(factory, seeded) == [1]
    completed = activity(factory, seeded, "completed")
    assert [item.status for item in completed] == ["passed"]
    assert queued_follow_ups(factory, seeded) == {f"run-report:{seeded.run_id}:v1"}
    assert once(lane) is False  # nothing is due any more


@pytest.mark.parametrize(
    ("verdict", "triage"),
    [("failed", True), ("errored", True), ("skipped", False)],
)
def test_a_runner_verdict_other_than_passed_is_recorded_and_never_retried(
    factory, runner, verdict, triage
):
    seeded = seed(factory)
    runner.outcomes = [verdict]
    clock = FakeClock()
    lane = make_lane(factory, clock)

    assert once(lane) is True

    assert run_of(factory, seeded).status == verdict
    assert len(runner.sent) == 1
    event = outbox(factory, seeded)
    assert event.attempts == 1 and event.published_at is not None and event.last_error is None
    assert reason_codes(factory, seeded) == []
    # `skipped` is not an activity status (domain/activity.py), so that event reads `info`.
    announced = "info" if verdict == "skipped" else verdict
    assert [item.status for item in activity(factory, seeded, "completed")] == [announced]
    follow_ups = queued_follow_ups(factory, seeded)
    assert (f"triage:{seeded.run_id}:v1" in follow_ups) is triage
    clock.jump(3_600)
    assert once(lane) is False and len(runner.sent) == 1


# -- retry (K3) and the end of retries (K1) ---------------------------------------------------


def test_an_unavailable_runner_is_retried_after_1_then_2_seconds_and_then_the_run_errors(
    factory, runner, caplog
):
    caplog.set_level(logging.INFO)
    seeded = seed(factory)
    runner.outcomes = [RunnerUnavailableError("down")] * 3
    clock = FakeClock()
    lane = make_lane(factory, clock)

    assert once(lane) is True  # attempt 1
    event = outbox(factory, seeded)
    assert event.attempts == 1 and event.published_at is None and event.claimed_by is None
    assert event.next_attempt_at == T0 + timedelta(seconds=1)
    assert event.last_error == "RunnerUnavailableError"
    clock.jump(0.9)
    assert once(lane) is False  # not due yet

    clock.jump(0.1)
    assert once(lane) is True  # attempt 2
    event = outbox(factory, seeded)
    assert event.attempts == 2 and event.next_attempt_at == T0 + timedelta(seconds=3)
    clock.jump(1.9)
    assert once(lane) is False

    clock.jump(0.1)
    assert once(lane) is True  # attempt 3 is the last
    event = outbox(factory, seeded)
    assert event.attempts == 3 and event.published_at is not None
    assert event.last_error == "RunnerUnavailableError"
    run = run_of(factory, seeded)
    assert run.status == "errored" and run.result is None
    assert reason_codes(factory, seeded) == [RUNNER_UNAVAILABLE]
    assert attempts_logged(factory, seeded) == [1, 2, 3]  # each failed attempt left its event
    assert activity(factory, seeded, "completed") == []
    assert len(runner.sent) == 3
    assert [record.attempt for record in events_named(caplog, "run.retry")] == [2, 3]
    assert once(lane) is False


def test_the_backoff_doubles_and_stops_at_the_maximum():
    settings = Settings(run_dispatch_retry_maximum_attempts=10)

    assert [backoff_seconds(attempt, settings) for attempt in range(1, 11)] == [
        1, 2, 4, 8, 16, 30, 30, 30, 30, 30,
    ]
    assert backoff_seconds(10_000, settings) == 30
    slower = Settings(run_dispatch_retry_initial_seconds=5, run_dispatch_retry_maximum_seconds=12)
    assert [backoff_seconds(attempt, slower) for attempt in (1, 2, 3, 4)] == [5, 10, 12, 12]


def test_a_concurrent_run_update_is_retried(factory, runner):
    seeded = seed(factory)
    runner.outcomes = [ConcurrentRunUpdateError("version moved"), "passed"]
    clock = FakeClock()
    lane = make_lane(factory, clock)

    assert once(lane) is True
    assert outbox(factory, seeded).published_at is None
    assert run_of(factory, seeded).status == "queued"
    clock.jump(1)
    assert once(lane) is True

    assert run_of(factory, seeded).status == "passed"
    assert outbox(factory, seeded).attempts == 2
    assert len(runner.sent) == 2


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (RunnerUnavailableError("x"), "retryable"),
        (ConcurrentRunUpdateError("x"), "retryable"),
        (OperationalError("SELECT 1", {}, Exception("db down")), "retryable"),
        (ConnectionResetError("x"), "retryable"),
        (TimeoutError("x"), "retryable"),
        (ValueError("x"), "terminal"),
        (RunStateError("x"), "terminal"),
        (LookupError("x"), "terminal"),
        (KeyError("x"), "terminal"),
        (UnicodeError("x"), "terminal"),
        (RuntimeError("x"), "terminal"),
        (Exception("x"), "terminal"),
    ],
)
def test_the_error_table_retries_only_infrastructure_errors(error, expected):
    assert classify(error) == expected
    with pytest.raises(ValidationError) as invalid:
        execution.TestExecutionRequest.model_validate({})
    assert classify(invalid.value) == "terminal"


def test_the_activity_event_of_a_failed_attempt_stays_in_the_database(factory, runner):
    seeded = seed(factory)
    runner.outcomes = [RunnerUnavailableError("down")]
    lane = make_lane(factory, FakeClock())

    once(lane)

    assert attempts_logged(factory, seeded) == [1]
    assert activity(factory, seeded, "completed") == []
    assert run_of(factory, seeded).status == "queued"


# -- errors another attempt cannot fix --------------------------------------------------------


def invalid_request() -> ValidationError:
    with pytest.raises(ValidationError) as caught:
        execution.TestExecutionRequest.model_validate({})
    return caught.value


@pytest.mark.parametrize(
    "error",
    [
        ValueError("bad request"),
        RunStateError("bad state"),
        LookupError("missing"),
        invalid_request(),
        RuntimeError("something nobody listed"),
    ],
    ids=["ValueError", "RunStateError", "LookupError", "ValidationError", "unlisted"],
)
def test_a_terminal_error_ends_the_run_errored_without_any_retry(factory, runner, error):
    seeded = seed(factory)
    runner.outcomes = [error]
    clock = FakeClock()
    lane = make_lane(factory, clock)

    assert once(lane) is True

    assert len(runner.sent) == 1
    event = outbox(factory, seeded)
    assert event.published_at is not None and event.claimed_by is None
    assert event.attempts == 1 and event.next_attempt_at is None
    run = run_of(factory, seeded)
    assert run.status == "errored" and run.result is None
    assert reason_codes(factory, seeded) == [DISPATCH_REJECTED]
    clock.jump(3_600)
    assert once(lane) is False


def request_for_another_correlation(payload: dict) -> None:
    payload["request"]["correlation_id"] = str(uuid4())


def request_for_another_run(payload: dict) -> None:
    payload["request"]["run_id"] = str(uuid4())


def request_without_a_body(payload: dict) -> None:
    del payload["request"]


@pytest.mark.parametrize(
    "mutate",
    [request_for_another_correlation, request_for_another_run, request_without_a_body],
)
def test_a_request_that_does_not_match_its_run_is_rejected_before_anything_is_sent(
    factory, runner, mutate
):
    seeded = seed(factory, mutate=mutate)
    lane = make_lane(factory, FakeClock())

    once(lane)

    assert runner.sent == []
    assert run_of(factory, seeded).status == "errored"
    assert reason_codes(factory, seeded) == [DISPATCH_REJECTED]
    assert outbox(factory, seeded).published_at is not None


def test_an_event_without_a_usable_run_id_is_completed_and_nothing_else_happens(factory, runner):
    seeded = seed(factory, mutate=lambda payload: payload.pop("run_id"))

    assert once(make_lane(factory, FakeClock())) is True

    assert runner.sent == []
    assert outbox(factory, seeded).published_at is not None
    assert run_of(factory, seeded).status == "queued"


def test_an_error_log_carries_the_class_only_never_the_message(factory, runner, caplog):
    caplog.set_level(logging.INFO)
    seed(factory)
    runner.outcomes = [RuntimeError("https://private-host.example/secret-path")]

    once(make_lane(factory, FakeClock()))

    record = events_named(caplog, "run.dispatch.rejected")[0]
    assert record.error_type == "RuntimeError"
    assert "private-host" not in repr(record.__dict__)


@pytest.mark.parametrize("status", ["cancelled", "passed", "failed"])
def test_a_terminal_error_for_a_run_that_already_ended_only_completes_the_event(
    factory, runner, status
):
    seeded = seed(factory)

    def end_the_run_then_fail(request):
        mark_run(factory, seeded, status)
        raise ValueError("a terminal run cannot receive a different result")

    runner.outcomes = [end_the_run_then_fail]

    once(make_lane(factory, FakeClock()))

    assert run_of(factory, seeded).status == status
    assert reason_codes(factory, seeded) == []
    assert len(runner.sent) == 1
    assert outbox(factory, seeded).published_at is not None


def test_a_terminal_error_for_a_run_still_queued_is_dispatch_rejected(factory, runner):
    seeded = seed(factory)
    runner.outcomes = [ValueError("rejected")]

    once(make_lane(factory, FakeClock()))

    assert run_of(factory, seeded).status == "errored"
    assert reason_codes(factory, seeded) == [DISPATCH_REJECTED]


# -- deadline --------------------------------------------------------------------------------


def test_a_run_past_its_deadline_when_claimed_is_not_sent(factory, runner):
    seeded = seed(factory, requested_at=T0 - timedelta(seconds=1_201))

    assert once(make_lane(factory, FakeClock())) is True

    assert runner.sent == []
    assert run_of(factory, seeded).status == "errored"
    assert reason_codes(factory, seeded) == [DISPATCH_DEADLINE_EXCEEDED]
    assert attempts_logged(factory, seeded) == []
    assert outbox(factory, seeded).published_at is not None


def test_a_run_just_inside_its_deadline_is_still_sent(factory, runner):
    seeded = seed(factory, requested_at=T0 - timedelta(seconds=1_199))

    once(make_lane(factory, FakeClock()))

    assert runner.sent == [seeded.run_id]
    assert run_of(factory, seeded).status == "passed"


@pytest.mark.parametrize(("age", "sent"), [(1_199, True), (1_201, False)])
def test_an_event_without_requested_at_is_timed_from_its_created_at(factory, runner, age, sent):
    seeded = seed(factory, requested_at=None, created_at=T0 - timedelta(seconds=age))

    once(make_lane(factory, FakeClock()))

    assert (runner.sent == [seeded.run_id]) is sent
    assert run_of(factory, seeded).status == ("passed" if sent else "errored")


def test_the_deadline_counts_the_wait_for_a_free_slot(factory, runner):
    """Claimed 1 000 s after it was requested, the run has 200 s left, not 1 200."""
    seeded = seed(factory, requested_at=T0 - timedelta(seconds=1_000))
    runner.outcomes = [RunnerUnavailableError("down")] * 10
    clock = FakeClock()
    lane = make_lane(
        factory,
        clock,
        run_dispatch_retry_maximum_attempts=10,
        run_dispatch_retry_maximum_seconds=300,
    )

    while outbox(factory, seeded).published_at is None:
        assert once(lane) is True
        due = outbox(factory, seeded).next_attempt_at
        if due is not None:
            clock.jump((due - clock.now()).total_seconds())

    # Attempts at +0, 1, 3, 7, 15, 31, 63 and 127 s; the next is due at +255 s, past +200 s.
    event = outbox(factory, seeded)
    assert event.attempts == 8 and event.attempts < 10
    assert clock.now() <= T0 + timedelta(seconds=200)
    assert run_of(factory, seeded).status == "errored"
    assert reason_codes(factory, seeded) == [RUNNER_UNAVAILABLE]


def test_a_retry_that_would_land_past_the_deadline_is_not_scheduled(factory, runner):
    seeded = seed(factory, requested_at=T0 - timedelta(seconds=1_199.5))  # 0.5 s left
    runner.outcomes = [RunnerUnavailableError("down")]

    once(make_lane(factory, FakeClock()))

    event = outbox(factory, seeded)
    assert event.published_at is not None and event.attempts == 1 and event.next_attempt_at is None
    assert run_of(factory, seeded).status == "errored"
    assert reason_codes(factory, seeded) == [RUNNER_UNAVAILABLE]
    assert len(runner.sent) == 1


# -- cancel ----------------------------------------------------------------------------------


def cancel_event(run_id: UUID) -> OutboxEvent:
    return OutboxEvent(
        id=uuid4(),
        tenant_id=TENANT,
        event_type=CANCELLED,
        schema_version="v1",
        correlation_id=uuid4(),
        causation_id=None,
        idempotency_key=f"cancel:{run_id}",
        payload={"run_id": str(run_id)},
    )


def test_a_run_cancelled_before_it_is_claimed_is_never_sent_and_the_worker_is_told(
    factory, runner
):
    seeded = seed(factory, status="cancelled")

    asyncio.run(HttpRunCanceller(Settings()).cancel_run(cancel_event(seeded.run_id)))
    assert once(make_lane(factory, FakeClock())) is True

    assert runner.cancelled == [str(seeded.run_id)]
    assert runner.sent == []
    assert run_of(factory, seeded).status == "cancelled"
    assert activity(factory, seeded) == []  # no misleading dispatch event, no errored event
    assert outbox(factory, seeded).published_at is not None


@pytest.mark.parametrize("status", ["cancelled", "passed", "failed", "errored", "skipped"])
def test_a_run_that_already_ended_is_only_completed_and_its_state_is_untouched(
    factory, runner, status
):
    seeded = seed(factory, status=status)

    once(make_lane(factory, FakeClock()))

    assert runner.sent == []
    assert run_of(factory, seeded).status == status
    assert activity(factory, seeded) == []
    assert outbox(factory, seeded).published_at is not None


def test_a_cancel_during_the_send_keeps_the_late_result_out(factory, runner):
    seeded = seed(factory)

    def cancelled_while_running(request):
        cancel_run(factory, seeded)
        return "passed"

    runner.outcomes = [cancelled_while_running]

    once(make_lane(factory, FakeClock()))

    run = run_of(factory, seeded)
    assert run.status == "cancelled" and run.result is None
    assert activity(factory, seeded, "completed") == []
    assert reason_codes(factory, seeded) == []
    assert queued_follow_ups(factory, seeded) == set()
    event = outbox(factory, seeded)  # "a terminal run cannot receive a different result": done
    assert event.published_at is not None and event.attempts == 1 and event.next_attempt_at is None
    assert len(runner.sent) == 1


def test_a_send_that_fails_because_the_run_was_cancelled_is_not_retried(factory, runner, caplog):
    """The worker aborts a cancelled run, so its send fails like an unavailable runner."""
    caplog.set_level(logging.INFO)
    seeded = seed(factory)

    def cancelled_then_aborted(request):
        cancel_run(factory, seeded)
        raise RunnerUnavailableError("Playwright worker did not return a valid result")

    runner.outcomes = [cancelled_then_aborted]
    clock = FakeClock()
    lane = make_lane(factory, clock)

    assert once(lane) is True

    event = outbox(factory, seeded)
    assert event.published_at is not None and event.attempts == 1
    assert event.next_attempt_at is None and event.last_error is None
    assert run_of(factory, seeded).status == "cancelled"
    assert reason_codes(factory, seeded) == []
    clock.jump(3_600)
    assert once(lane) is False and len(runner.sent) == 1
    ended = events_named(caplog, "run.dispatch.run_already_ended")
    assert [(record.levelno, record.error_type) for record in ended] == [
        (logging.INFO, "RunnerUnavailableError")
    ]
    assert not [record for record in caplog.records if record.levelno >= logging.WARNING]


def test_cancelling_twice_tells_the_worker_twice_without_an_error(factory, runner):
    seeded = seed(factory, status="cancelled")
    canceller = HttpRunCanceller(Settings(playwright_worker_url="http://worker.test:7100"))

    asyncio.run(canceller.cancel_run(cancel_event(seeded.run_id)))
    asyncio.run(canceller.cancel_run(cancel_event(seeded.run_id)))

    assert runner.cancelled == [str(seeded.run_id)] * 2
    assert runner.urls == ["http://worker.test:7100"] * 2


# -- lease and recovery -----------------------------------------------------------------------


def test_an_event_of_a_dead_worker_is_taken_over_once_its_lease_has_run_out(factory, runner):
    seeded = seed(
        factory,
        claimed_by="dead",
        lease_expires_at=T0 + timedelta(seconds=10),
        attempts=1,
    )
    clock = FakeClock()
    lane = make_lane(factory, clock)

    clock.jump(5)
    assert once(lane, "worker-b") is False  # still leased
    clock.jump(10)
    assert once(lane, "worker-b") is True

    assert runner.sent == [seeded.run_id]
    event = outbox(factory, seeded)
    assert event.attempts == 2 and event.published_at is not None
    assert run_of(factory, seeded).status == "passed"
    assert len(activity(factory, seeded, "completed")) == 1


def test_a_run_that_passed_before_the_worker_died_is_only_completed_when_reclaimed(
    factory, runner
):
    seeded = seed(
        factory,
        status="passed",
        claimed_by="dead",
        lease_expires_at=T0 - timedelta(seconds=1),
        attempts=1,
    )

    once(make_lane(factory, FakeClock()), "worker-b")

    assert runner.sent == []
    assert activity(factory, seeded, "completed") == []
    event = outbox(factory, seeded)
    assert event.published_at is not None and event.attempts == 2
    assert run_of(factory, seeded).status == "passed"


def test_reclaiming_a_run_that_already_passed_logs_no_retry_and_no_warning(factory, runner, caplog):
    caplog.set_level(logging.INFO)
    seed(
        factory,
        status="passed",
        claimed_by="dead",
        lease_expires_at=T0 - timedelta(seconds=1),
        attempts=1,
    )

    once(make_lane(factory, FakeClock()), "worker-b")

    assert events_named(caplog, "run.retry") == []
    assert [
        record.attempt for record in events_named(caplog, "run.dispatch.run_already_ended")
    ] == [2]
    assert not [record for record in caplog.records if record.levelno >= logging.WARNING]


def test_a_worker_that_lost_its_lease_writes_no_result(factory, runner, caplog):
    caplog.set_level(logging.INFO)
    seeded = seed(factory)
    runner.gate = threading.Event()
    clock = FakeClock()
    lane = make_lane(factory, clock)

    async def scenario() -> None:
        attempt = asyncio.create_task(lane.run_once("worker-a"))
        await until(lambda: runner.active == 1)
        clock.jump(61)  # worker A goes silent: its renewer never wakes, the lease runs out
        with factory.begin() as session:
            taken = SqlAlchemyOutboxEventRepository(session).claim_next_run_event(
                "worker-b", 60, clock.now()
            )
        assert taken is not None and taken.attempts == 2
        runner.gate.set()  # worker A wakes up with a result in hand
        await asyncio.wait_for(attempt, 20)

    asyncio.run(scenario())

    assert run_of(factory, seeded).status == "queued"
    assert activity(factory, seeded, "completed") == []
    event = outbox(factory, seeded)
    assert event.claimed_by == "worker-b" and event.published_at is None
    assert events_named(caplog, "run.dispatch.lease_lost")


def test_the_lease_is_renewed_while_a_cancel_call_hangs(factory, runner):
    """`urlopen` can block for 90 s, longer than the lease; it must not run on the event loop."""
    seeded = seed(factory)
    runner.gate = threading.Event()
    runner.cancel_gate = threading.Event()
    clock = FakeClock()
    settings = Settings()
    lane = DispatchLane(settings, factory, clock)

    async def scenario() -> None:
        attempt = asyncio.create_task(lane.run_once("worker-a"))
        await until(lambda: runner.active == 1)
        assert outbox(factory, seeded).lease_expires_at == T0 + timedelta(seconds=60)
        cancel = asyncio.create_task(
            HttpRunCanceller(settings).cancel_run(cancel_event(seeded.run_id))
        )
        await until(runner.cancel_started.is_set)  # the cancel call is now hanging in its thread
        clock.advance(20)
        await until(
            lambda: outbox(factory, seeded).lease_expires_at == T0 + timedelta(seconds=80)
        )
        runner.gate.set()
        runner.cancel_gate.set()
        await asyncio.wait_for(asyncio.gather(attempt, cancel), 20)

    asyncio.run(scenario())

    assert outbox(factory, seeded).published_at is not None


# -- the lane itself --------------------------------------------------------------------------


def test_six_events_never_run_more_than_two_at_once_and_all_finish(factory, runner):
    seeds = [seed(factory, created_at=T0 + timedelta(seconds=index)) for index in range(6)]
    runner.gate = threading.Event()
    clock = FakeClock()
    lane = make_lane(
        factory, clock, run_dispatch_poll_interval_seconds=0.1, run_dispatch_deadline_seconds=7_200
    )

    def finished() -> int:
        with factory() as session:
            return session.scalar(
                select(func.count()).select_from(OutboxEventModel).where(
                    OutboxEventModel.published_at.is_not(None)
                )
            )

    async def scenario() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(lane.run_forever(stop))
        await drive(clock, lambda: runner.active == 2)
        for _ in range(100):  # time passes; a third send would show up here
            clock.advance(0.1)
            await asyncio.sleep(0.001)
        assert runner.active == 2 and runner.peak == 2
        runner.gate.set()
        await drive(clock, lambda: finished() == 6)
        stop.set()
        await asyncio.wait_for(task, 10)

    asyncio.run(scenario())

    assert runner.peak == 2
    assert sorted(runner.sent) == sorted(item.run_id for item in seeds)
    assert all(run_of(factory, item).status == "passed" for item in seeds)


def test_a_wider_cap_does_run_more_at_once(factory, runner):
    """The control for the cap test: the cap, not the fake, is what holds the count at 2."""
    for index in range(6):
        seed(factory, created_at=T0 + timedelta(seconds=index))
    runner.gate = threading.Event()
    clock = FakeClock()
    lane = make_lane(
        factory,
        clock,
        run_dispatch_max_concurrent_runs=6,
        run_dispatch_poll_interval_seconds=0.1,
        run_dispatch_deadline_seconds=7_200,
    )

    async def scenario() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(lane.run_forever(stop))
        await drive(clock, lambda: runner.active == 6)
        runner.gate.set()
        stop.set()
        await asyncio.wait_for(task, 20)

    asyncio.run(scenario())

    assert runner.peak == 6


def test_a_database_error_while_claiming_does_not_stop_the_lane(
    factory, runner, monkeypatch, caplog
):
    caplog.set_level(logging.INFO)
    seeded = seed(factory)
    original = SqlAlchemyOutboxEventRepository.claim_next_run_event
    calls: list[int] = []

    def flaky(self, *args):
        calls.append(1)
        if len(calls) == 1:
            raise OperationalError("SELECT", {}, Exception("db is down at private-host"))
        return original(self, *args)

    monkeypatch.setattr(SqlAlchemyOutboxEventRepository, "claim_next_run_event", flaky)
    clock = FakeClock()
    lane = make_lane(
        factory, clock, run_dispatch_max_concurrent_runs=1, run_dispatch_poll_interval_seconds=0.1
    )

    async def scenario() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(lane.run_forever(stop))
        await drive(clock, lambda: outbox(factory, seeded).published_at is not None)
        stop.set()
        await asyncio.wait_for(task, 10)

    asyncio.run(scenario())

    assert run_of(factory, seeded).status == "passed"
    record = events_named(caplog, "run.dispatch.loop_failed")[0]
    assert record.error_type == "OperationalError"
    assert "private-host" not in repr(record.__dict__)


def test_a_database_error_while_completing_leaves_the_event_to_its_lease(
    factory, runner, monkeypatch
):
    first = seed(factory, created_at=T0)
    second = seed(factory, created_at=T0 + timedelta(seconds=1))
    original = SqlAlchemyOutboxEventRepository.complete
    calls: list[int] = []

    def flaky(self, *args):
        calls.append(1)
        if len(calls) == 1:
            raise OperationalError("UPDATE", {}, Exception("db is down"))
        return original(self, *args)

    monkeypatch.setattr(SqlAlchemyOutboxEventRepository, "complete", flaky)
    clock = FakeClock()
    lane = make_lane(
        factory,
        clock,
        run_dispatch_max_concurrent_runs=1,
        run_dispatch_poll_interval_seconds=0.1,
        run_dispatch_deadline_seconds=7_200,
    )

    async def scenario() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(lane.run_forever(stop))
        # The first event's result is written but its `complete` failed; the lane carries on.
        await drive(clock, lambda: outbox(factory, second).published_at is not None)
        assert outbox(factory, first).published_at is None
        clock.jump(61)  # its lease runs out and it is claimed again
        await drive(clock, lambda: outbox(factory, first).published_at is not None)
        stop.set()
        await asyncio.wait_for(task, 10)

    asyncio.run(scenario())

    assert runner.sent == [first.run_id, second.run_id]  # the passed run is not sent again
    assert outbox(factory, first).attempts == 2
    assert len(activity(factory, first, "completed")) == 1
    assert run_of(factory, first).status == "passed"


def test_an_unexpected_error_in_one_run_does_not_stop_the_next(factory, runner):
    first = seed(factory, created_at=T0)
    second = seed(factory, created_at=T0 + timedelta(seconds=1))
    runner.outcomes = [RuntimeError("x"), "passed"]
    clock = FakeClock()
    lane = make_lane(
        factory, clock, run_dispatch_max_concurrent_runs=1, run_dispatch_poll_interval_seconds=0.1
    )

    async def scenario() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(lane.run_forever(stop))
        await drive(clock, lambda: outbox(factory, second).published_at is not None)
        stop.set()
        await asyncio.wait_for(task, 10)

    asyncio.run(scenario())

    assert run_of(factory, first).status == "errored"
    assert reason_codes(factory, first) == [DISPATCH_REJECTED]
    assert run_of(factory, second).status == "passed"


def test_a_stopped_lane_returns_without_claiming(factory, runner):
    seeded = seed(factory)

    async def scenario() -> None:
        stop = asyncio.Event()
        stop.set()
        await asyncio.wait_for(make_lane(factory, FakeClock()).run_forever(stop), 5)

    asyncio.run(scenario())

    assert runner.sent == [] and outbox(factory, seeded).claimed_by is None


# -- settings and layering --------------------------------------------------------------------


def test_the_run_dispatch_defaults_keep_todays_behaviour():
    settings = Settings()

    assert settings.run_dispatch_max_concurrent_runs == 2
    assert settings.run_dispatch_lease_seconds == 60
    assert settings.run_dispatch_lease_renew_seconds == 20
    assert settings.run_dispatch_poll_interval_seconds == 1.0
    assert settings.run_dispatch_deadline_seconds == 1_200
    assert settings.run_dispatch_retry_initial_seconds == 1
    assert settings.run_dispatch_retry_maximum_seconds == 30
    assert settings.run_dispatch_retry_maximum_attempts == 3


@pytest.mark.parametrize("value", [0, 11])
def test_the_concurrency_cap_outside_1_to_10_is_refused(value):
    with pytest.raises(ValidationError):
        Settings(run_dispatch_max_concurrent_runs=value)


@pytest.mark.parametrize("value", [1, 10])
def test_the_concurrency_cap_edges_are_accepted(value):
    settings = Settings(run_dispatch_max_concurrent_runs=value)
    assert settings.run_dispatch_max_concurrent_runs == value


@pytest.mark.parametrize(
    ("lease", "renew", "valid"),
    [
        (60, 29, True),
        (60, 30, False),
        (60, 45, False),
        (10, 4, True),
        (10, 5, False),
        (10, 20, False),
    ],
)
def test_the_lease_renewal_must_stay_under_half_the_lease(lease, renew, valid):
    if valid:
        Settings(run_dispatch_lease_seconds=lease, run_dispatch_lease_renew_seconds=renew)
    else:
        with pytest.raises(ValidationError):
            Settings(run_dispatch_lease_seconds=lease, run_dispatch_lease_renew_seconds=renew)


def test_the_checklist_deadline_follows_the_run_dispatch_cap_only():
    narrow = Settings(run_dispatch_max_concurrent_runs=2)
    wide = Settings(run_dispatch_max_concurrent_runs=4)

    assert narrow.checklist_deadline_seconds(20) == 600 + 10 * 30
    assert wide.checklist_deadline_seconds(20) == 600 + 5 * 30


def test_the_dispatch_core_has_no_temporal_import_and_reads_no_environment():
    source = Path(run_dispatch.__file__).read_text(encoding="utf-8")

    assert "temporalio" not in source
    assert "os.environ" not in source and "getenv" not in source
