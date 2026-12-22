"""Run dispatch on a claim/lease queue in `outbox_events` (ADR-053).

`DispatchLane` claims `test.run.requested.v1` events, sends each run to the Playwright worker,
and decides the outcome: done, retry later (infrastructure errors only, K3), or the run ends
`errored` with a safe reason code (K1). Ownership of an event is its lease; a worker that dies
stops renewing it and another worker picks the event up.
"""

import asyncio
import logging
import socket
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Literal, Protocol
from uuid import UUID, uuid4

from application.runs import (
    DispatchRun,
    GetRun,
    RecordDeterministicResult,
    RequestFailureTriage,
    RequestRunReport,
)
from auto_at.contracts.execution import TestExecutionRequest
from config import Settings
from domain.activity import ActivityEvent
from domain.runs import (
    DISPATCH_DEADLINE_EXCEEDED,
    DISPATCH_REJECTED,
    RUNNER_UNAVAILABLE,
    TERMINAL_STATUSES,
    ClaimedRunEvent,
    OutboxEvent,
    TestRun,
)
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.orm import Session

from infrastructure.artifacts.rustfs import ArtifactStorageError, RustFSArtifactStore
from infrastructure.observability import log_event
from infrastructure.persistence.repositories import (
    ConcurrentRunUpdateError,
    SqlAlchemyActivityEventRepository,
    SqlAlchemyArtifactRepository,
    SqlAlchemyAuditEventRepository,
    SqlAlchemyCatalogRepository,
    SqlAlchemyOutboxEventRepository,
    SqlAlchemyRunRepository,
)
from infrastructure.persistence.session import transactional_session
from infrastructure.runners import (
    HttpPlaywrightTransport,
    RunnerUnavailableError,
    VerifiedArtifactPromotion,
)

logger = logging.getLogger(__name__)

RETRYABLE = "retryable"
TERMINAL = "terminal"

# K3: only these are infrastructure failures worth another attempt. A `failed`/`errored` verdict
# from the runner is a normal result and never reaches this table.
_RETRYABLE_ERRORS = (
    RunnerUnavailableError,
    ConcurrentRunUpdateError,
    OperationalError,
    InterfaceError,
    PoolTimeoutError,
    OSError,  # connection reset/refused and timeouts
)
# `ValueError` covers `RunStateError` and pydantic's `ValidationError`; `LookupError` covers
# `RunNotFoundError`. They describe a request or state that another attempt cannot fix.
_TERMINAL_ERRORS = (ValueError, LookupError)


def classify(error: BaseException) -> Literal["retryable", "terminal"]:
    """K3 table. The terminal families win; an error nobody listed is terminal, never retried."""
    if isinstance(error, _TERMINAL_ERRORS):
        return TERMINAL
    if isinstance(error, _RETRYABLE_ERRORS):
        return RETRYABLE
    return TERMINAL


def backoff_seconds(attempt: int, settings: Settings) -> int:
    """Seconds to wait after the failed `attempt` (1-based): initial, doubled, capped."""
    delay = settings.run_dispatch_retry_initial_seconds * 2 ** min(attempt - 1, 32)
    return min(delay, settings.run_dispatch_retry_maximum_seconds)


class LeaseLostError(RuntimeError):
    """The worker no longer owns the event, so it must not write the run's result."""


class Clock(Protocol):
    def now(self) -> datetime: ...

    async def sleep(self, seconds: float) -> None: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _run_id_of(event: OutboxEvent) -> UUID | None:
    try:
        return UUID(str(event.payload["run_id"]))
    except (KeyError, ValueError):
        return None


def dispatch_one_attempt(
    settings: Settings,
    session_factory: Callable[[], Session],
    event: OutboxEvent,
    attempt: int,
    *,
    lease_fence: Callable[[Session], bool] | None = None,
) -> dict[str, str]:
    """One send of a run to the runner; only the observed runner result becomes the verdict.

    Blocking (HTTP and database), so the lane runs it in a thread. The `dispatch/running`
    activity event commits first and so survives a failed attempt; the result, artifact
    promotion and follow-up events share one transaction. `lease_fence` runs in that transaction
    right after the runner answered and returns False when the lease is gone: nothing is written.
    """
    request = TestExecutionRequest.model_validate(event.payload.get("request"))
    if str(request.run_id) != str(event.payload.get("run_id")):
        raise ValueError("request run_id does not match the event")
    with transactional_session(session_factory) as session:
        queued = GetRun(SqlAlchemyRunRepository(session)).execute(event.tenant_id, request.run_id)
        if queued.status in TERMINAL_STATUSES:
            # Cancelled (or finished) while it waited: send nothing, leave no `dispatch` event.
            raise ValueError("a terminal run cannot be dispatched")
        if attempt > 1:
            # Only now is it a retry: a run that already ended is not sent again.
            log_event(
                logger,
                logging.WARNING,
                "run.retry",
                "Retrying the run dispatch after an infrastructure failure.",
                run_id=request.run_id,
                correlation_id=request.correlation_id,
                attempt=attempt,
            )
        SqlAlchemyActivityEventRepository(session).append(
            ActivityEvent.create(
                tenant_id=event.tenant_id,
                run_id=request.run_id,
                correlation_id=request.correlation_id,
                source="workflow",
                stage="dispatch",
                status="running",
                safe_summary="The run dispatcher sent the browser run.",
                occurred_at=datetime.now(UTC),
                metadata={"attempt": attempt},
            )
        )
    with transactional_session(session_factory) as session:
        runs = SqlAlchemyRunRepository(session)
        activities = SqlAlchemyActivityEventRepository(session)
        run, result = DispatchRun(
            runs,
            HttpPlaywrightTransport(
                settings.playwright_worker_url, progress_tenant_id=event.tenant_id
            ),
        ).execute(event.tenant_id, request)
        if lease_fence is not None and not lease_fence(session):
            raise LeaseLostError("the event lease was lost while the run was dispatched")
        try:
            VerifiedArtifactPromotion(
                settings.artifact_root,
                SqlAlchemyArtifactRepository(session),
                RustFSArtifactStore(settings),
                settings.artifact_upload_max_bytes,
            ).persist_result_artifacts(
                event.tenant_id, result, request.artifact_policy.retain_days
            )
        except (ArtifactStorageError, ValueError) as error:
            # Evidence promotion is observational and retriable; it cannot replace
            # the runner verdict.
            log_event(
                logger,
                logging.ERROR,
                "artifact.promotion_failed",
                "Artifact promotion failed; staging evidence is retained for retry.",
                run_id=request.run_id,
                correlation_id=request.correlation_id,
                error_type=type(error).__name__,
            )
        run = RecordDeterministicResult(runs).execute(event.tenant_id, result)
        # ponytail: `domain/activity.py` accepts no `skipped` activity status, and the earlier
        # dispatch activity died on it, leaving the run queued. The verdict stays `skipped`; the
        # event says `info`. Drop this once `_STATUSES` there includes `skipped` (outside phase 2).
        activities.append(
            ActivityEvent.create(
                tenant_id=event.tenant_id,
                run_id=request.run_id,
                correlation_id=request.correlation_id,
                source="workflow",
                stage="completed",
                status="info" if result.status.value == "skipped" else result.status.value,
                safe_summary="Runner returned its deterministic result.",
                occurred_at=datetime.now(UTC),
            )
        )
        RequestFailureTriage(
            SqlAlchemyOutboxEventRepository(session),
            SqlAlchemyAuditEventRepository(session),
            activities,
            SqlAlchemyCatalogRepository(session),
        ).execute(run)
        RequestRunReport(
            SqlAlchemyOutboxEventRepository(session),
            SqlAlchemyAuditEventRepository(session),
            activities,
            SqlAlchemyCatalogRepository(session),
        ).execute(run)
    return {"run_id": str(run.id), "status": result.status.value}


class HttpRunCanceller:
    """Tells the Playwright worker to stop a run. The run's own state is already `cancelled`."""

    def __init__(self, settings: Settings) -> None:
        self._worker_url = settings.playwright_worker_url

    async def cancel_run(self, event: OutboxEvent) -> None:
        run_id = str(event.payload["run_id"])
        log_event(
            logger,
            logging.INFO,
            "run.cancellation.requested",
            "Cancelling the run on the Playwright worker.",
            run_id=run_id,
            correlation_id=event.correlation_id,
        )
        # `urlopen` blocks for up to the transport timeout, longer than a lease: never on the loop.
        await asyncio.to_thread(HttpPlaywrightTransport(self._worker_url).cancel, run_id)


class DispatchLane:
    """`run_dispatch_max_concurrent_runs` claim loops, each handling one event at a time."""

    def __init__(
        self,
        settings: Settings,
        session_factory: Callable[[], Session],
        clock: Clock | None = None,
    ) -> None:
        self._settings = settings
        self._factory = session_factory
        self._clock = clock or SystemClock()

    async def run_forever(self, stop: asyncio.Event) -> None:
        """Run until `stop` is set; an attempt already in flight is finished first."""
        # One owner id per loop: ownership is compared by `claimed_by`. A restarted process gets
        # new ids, so it never mistakes a previous life's claim for its own.
        prefix = f"{socket.gethostname()[:40]}-{uuid4().hex[:8]}"
        loops = [
            self._loop(f"{prefix}-{index}", stop)
            for index in range(self._settings.run_dispatch_max_concurrent_runs)
        ]
        await asyncio.gather(*loops)

    async def run_once(self, worker_id: str) -> bool:
        """Claim and handle one event; False when nothing was due."""
        claimed = await asyncio.to_thread(self._claim, worker_id)
        if claimed is None:
            return False
        await self._handle(worker_id, claimed)
        return True

    async def _loop(self, worker_id: str, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                handled = await self.run_once(worker_id)
            except Exception as error:  # noqa: BLE001 - a dead loop would strand the queue
                # A database that is briefly down must not end the loop; the lease brings the
                # event back to whoever claims next.
                log_event(
                    logger,
                    logging.ERROR,
                    "run.dispatch.loop_failed",
                    "The dispatch loop failed; it will poll again.",
                    error_type=type(error).__name__,
                )
                handled = False
            if not handled:
                await self._idle(stop)

    async def _idle(self, stop: asyncio.Event) -> None:
        sleeper = asyncio.ensure_future(
            self._clock.sleep(self._settings.run_dispatch_poll_interval_seconds)
        )
        stopper = asyncio.ensure_future(stop.wait())
        try:
            await asyncio.wait({sleeper, stopper}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            sleeper.cancel()
            stopper.cancel()

    async def _handle(self, worker_id: str, claimed: ClaimedRunEvent) -> None:
        event = claimed.event
        if self._clock.now() > self._deadline_at(claimed):
            await asyncio.to_thread(
                self._finish_failed, worker_id, event, DISPATCH_DEADLINE_EXCEEDED
            )
            return
        renewer = asyncio.create_task(self._renew_until_lost(worker_id, event.id))
        failure: Exception | None = None
        try:
            await asyncio.to_thread(
                partial(
                    dispatch_one_attempt,
                    self._settings,
                    self._factory,
                    event,
                    claimed.attempts,
                    lease_fence=partial(self._holds_lease, worker_id, event.id),
                )
            )
        except LeaseLostError:
            log_event(
                logger,
                logging.WARNING,
                "run.dispatch.lease_lost",
                "The event lease was lost before the result was written; nothing was written.",
                run_id=_run_id_of(event),
            )
            return
        except Exception as error:  # noqa: BLE001 - every error is classified below
            failure = error
        finally:
            renewer.cancel()
            await asyncio.gather(renewer, return_exceptions=True)
        if failure is None:
            await asyncio.to_thread(self._complete, worker_id, event)
        else:
            await self._after_failure(worker_id, claimed, failure)

    async def _after_failure(
        self, worker_id: str, claimed: ClaimedRunEvent, error: Exception
    ) -> None:
        event = claimed.event
        if await asyncio.to_thread(self._run_has_ended, event):
            # Cancelled, or its result was written before a crash: the error is that ending seen
            # from here (an aborted send, a refused late result), not a fault. No retry, no warning.
            log_event(
                logger,
                logging.INFO,
                "run.dispatch.run_already_ended",
                "The run had already ended; its dispatch event was only completed.",
                run_id=_run_id_of(event),
                attempt=claimed.attempts,
                error_type=type(error).__name__,
            )
            await asyncio.to_thread(self._complete, worker_id, event)
            return
        if classify(error) == TERMINAL:
            log_event(
                logger,
                logging.WARNING,
                "run.dispatch.rejected",
                "The run dispatch failed with an error another attempt cannot fix.",
                run_id=_run_id_of(event),
                error_type=type(error).__name__,
            )
            await asyncio.to_thread(self._finish_failed, worker_id, event, DISPATCH_REJECTED)
            return
        now = self._clock.now()
        delay = timedelta(seconds=backoff_seconds(claimed.attempts, self._settings))
        if (
            claimed.attempts >= self._settings.run_dispatch_retry_maximum_attempts
            or now + delay > self._deadline_at(claimed)
        ):
            log_event(
                logger,
                logging.WARNING,
                "run.dispatch.gave_up",
                "The run dispatch ran out of attempts or time.",
                run_id=_run_id_of(event),
                attempt=claimed.attempts,
                error_type=type(error).__name__,
            )
            await asyncio.to_thread(self._finish_failed, worker_id, event, RUNNER_UNAVAILABLE)
            return
        await asyncio.to_thread(
            self._release, worker_id, event, now + delay, type(error).__name__
        )

    async def _renew_until_lost(self, worker_id: str, event_id: UUID) -> None:
        while True:
            await self._clock.sleep(self._settings.run_dispatch_lease_renew_seconds)
            try:
                renewed = await asyncio.to_thread(self._renew, worker_id, event_id)
            except Exception as error:  # noqa: BLE001 - try again on the next tick
                log_event(
                    logger,
                    logging.WARNING,
                    "run.dispatch.lease_renew_failed",
                    "Renewing the event lease failed.",
                    error_type=type(error).__name__,
                )
                continue
            if not renewed:
                log_event(
                    logger,
                    logging.WARNING,
                    "run.dispatch.lease_lost",
                    "Another worker took over the event.",
                )
                return

    def _deadline_at(self, claimed: ClaimedRunEvent) -> datetime:
        started = _parse_time(claimed.event.payload.get("requested_at")) or claimed.created_at
        return started + timedelta(seconds=self._settings.run_dispatch_deadline_seconds)

    # -- blocking database steps, each its own short transaction (run in a thread) ----------

    def _claim(self, worker_id: str) -> ClaimedRunEvent | None:
        with transactional_session(self._factory) as session:
            return SqlAlchemyOutboxEventRepository(session).claim_next_run_event(
                worker_id, self._settings.run_dispatch_lease_seconds, self._clock.now()
            )

    def _renew(self, worker_id: str, event_id: UUID) -> bool:
        with transactional_session(self._factory) as session:
            return self._holds_lease(worker_id, event_id, session)

    def _holds_lease(self, worker_id: str, event_id: UUID, session: Session) -> bool:
        return SqlAlchemyOutboxEventRepository(session).renew_lease(
            event_id, worker_id, self._settings.run_dispatch_lease_seconds, self._clock.now()
        )

    def _complete(self, worker_id: str, event: OutboxEvent) -> None:
        with transactional_session(self._factory) as session:
            owned = SqlAlchemyOutboxEventRepository(session).complete(
                event.id, worker_id, self._clock.now()
            )
        if not owned:
            self._log_not_owner(event)

    def _release(
        self, worker_id: str, event: OutboxEvent, next_attempt_at: datetime, error_type: str
    ) -> None:
        with transactional_session(self._factory) as session:
            owned = SqlAlchemyOutboxEventRepository(session).release_for_retry(
                event.id, worker_id, next_attempt_at, error_type
            )
        if not owned:
            self._log_not_owner(event)

    def _finish_failed(self, worker_id: str, event: OutboxEvent, reason_code: str) -> None:
        """End the event and, if the run is still open, the run (`errored`, `reason_code`).

        A run that already ended (cancelled, or its result was written before a crash) is left
        alone: the event is only completed. Both writes share a transaction, and the event is
        completed first, so a worker that lost its lease changes nothing.
        """
        for _ in range(2):
            try:
                with transactional_session(self._factory) as session:
                    now = self._clock.now()
                    if not SqlAlchemyOutboxEventRepository(session).complete(
                        event.id, worker_id, now
                    ):
                        self._log_not_owner(event)
                        return
                    run = self._load_run(session, event)
                    if run is not None and run.status not in TERMINAL_STATUSES:
                        SqlAlchemyRunRepository(session).fail_dispatch(run, reason_code, now)
                        log_event(
                            logger,
                            logging.WARNING,
                            "run.dispatch.errored",
                            "The run ended errored before any runner verdict.",
                            run_id=run.id,
                            reason_code=reason_code,
                        )
                return
            except ConcurrentRunUpdateError:
                continue  # the run changed meanwhile (a cancel): read it again
        raise ConcurrentRunUpdateError("test run kept changing while ending its dispatch")

    def _run_has_ended(self, event: OutboxEvent) -> bool:
        with transactional_session(self._factory) as session:
            run = self._load_run(session, event)
        return run is not None and run.status in TERMINAL_STATUSES

    @staticmethod
    def _load_run(session: Session, event: OutboxEvent) -> TestRun | None:
        run_id = _run_id_of(event)
        if run_id is None:
            return None
        return SqlAlchemyRunRepository(session).get(event.tenant_id, run_id)

    @staticmethod
    def _log_not_owner(event: OutboxEvent) -> None:
        log_event(
            logger,
            logging.WARNING,
            "run.dispatch.lease_lost",
            "The event now belongs to another worker; this outcome was dropped.",
            run_id=_run_id_of(event),
        )
