"""Durable consumer of `agent.checklist_analysis.requested.v1`: one batch of rows per event.

The processor never raises for a model or bridge problem: the outbox event would then be retried
forever and block the publisher. Every outcome is written down instead (batch state, row plans,
checklist state, audit). A bridge that cannot be used at all aborts the whole analysis and returns
the checklist to `parsed` (when planning again: to `analyzed`, every plan kept); a model that
merely answers badly turns that batch into `manual` rows.

When the request asked for the target page (`page: requested` in the batch), the batch first waits
for that run, at most `checklist_page_wait_seconds` from the run's creation, and sends the outline
with its rows. A page that could not be read is recorded as `missing` and the batch is planned from
the text alone. When a request ends (its last batch, an abort, a superseded request) a page run
that is still queued is cancelled, so the page is never opened for a plan nobody is waiting for.

A scan that passed gives the page map: each batch stores it (the same scan twice changes nothing),
sends its element and request lines with its rows and turns the element codes of the answer into
targets before `harden`. When the last batch is done and the checklist has a map, the rows the
map finds get their "found" document and, if no check row is left unfound, the checklist goes to
`resolved` without any run (`checklist_analysis.resolve_from_map`).
"""

import asyncio
import logging
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from agents.checklist.analyzer import AnalysisModel, BatchResult, analyze_batch
from agents.shared.runtime import VisionPolicy
from auto_at.contracts.checklist import ChecklistState
from auto_at.contracts.checklist_analysis import manual_plan
from auto_at.contracts.codex_bridge import FailureCode
from config import Settings
from domain.checklist import transition
from domain.runs import AuditEvent, OutboxEvent

from application.checklist_analysis import (
    EVENT_TYPE,
    checklist_plan_hash,
    consent_failure,
    resolve_from_map,
)
from application.checklist_map import expand
from application.checklist_page import PageRead, page_key, read_page

if TYPE_CHECKING:
    from infrastructure.persistence.checklist_repository import (
        RunView,
        SqlAlchemyChecklistRepository,
    )
    from infrastructure.persistence.models import ChecklistAnalysisModel, ChecklistModel

logger = logging.getLogger(__name__)
ACTOR = "checklist-analyzer"
_PENDING = ("queued", "running")
PAGE_POLL_SECONDS = 2.0

# (tenant_id, project_id, correlation_id, check) -> the model used for one batch.
ModelFactory = Callable[[str, UUID, UUID, Callable[[], FailureCode | None]], AnalysisModel]
# (tenant_id, idempotency key of the page run) -> the run as it is now, read outside the
# processor's own transaction, so a run that finishes while a batch waits is seen.
PageRunReader = Callable[[str, str], "RunView | None"]


class ChecklistAnalysisEventProcessor:
    def __init__(
        self,
        repository: "SqlAlchemyChecklistRepository",
        audits,
        settings: Settings,
        *,
        read_policy: Callable[[str], VisionPolicy | None],
        readiness,
        model_factory: ModelFactory,
        read_page_run: PageRunReader,
        cancel_page_run: Callable[[str, str], None],
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._repository = repository
        self._audits = audits
        self._settings = settings
        self._read_policy = read_policy
        self._readiness = readiness
        self._model_factory = model_factory
        self._read_page_run = read_page_run
        self._cancel_page_run = cancel_page_run
        self._sleep = sleep

    async def execute(self, event: OutboxEvent) -> str:
        if event.event_type != EVENT_TYPE:
            raise ValueError("unexpected event type for checklist analysis processor")
        tenant_id, correlation_id = event.tenant_id, event.correlation_id
        analysis = self._repository.claim_analysis(
            tenant_id, UUID(str(event.payload["analysis_id"]))
        )
        if analysis is None:
            return "already_processed"
        checklist = self._repository.lock_checklist(tenant_id, analysis.checklist_id)
        if checklist is None or checklist.state != ChecklistState.ANALYZING.value:
            self._finish(analysis, "cancelled", "checklist_not_analyzing")
            self._release_page(analysis)
            return "already_processed"
        latest = self._repository.list_analyses(tenant_id, checklist.id)[-1]
        if (latest.output or {}).get("request_id") != (analysis.output or {}).get("request_id"):
            # A newer request took the checklist while this event waited: it must write nothing.
            self._finish(analysis, "cancelled", "superseded_request")
            self._release_page(analysis)
            return "already_processed"
        replan = bool((analysis.output or {}).get("replan"))
        numbers = [int(number) for number in (analysis.output or {}).get("row_nos", [])]
        rows = self._repository.rows_by_numbers(tenant_id, checklist.id, numbers)
        if replan:
            # A person's row is never overwritten, even when `row_nos` was fixed before the edit.
            rows = [row for row in rows if row.plan_source != "human"]
            if not rows:
                self._finish(analysis, "completed", None)
                self._complete_if_last(checklist, analysis, correlation_id)
                return "completed"
        project_id = self._repository.project_of(tenant_id, checklist.upload_id)
        check = self._check(tenant_id)
        code = check() if project_id is not None and rows else "analysis_unavailable"
        if code or project_id is None:
            self._abort(checklist, analysis, code or "analysis_unavailable", correlation_id)
            return "failed"
        read = await self._read_page(tenant_id, checklist, analysis)
        outline = read.outline if read is not None else None
        # The map of this scan, as a plain dict for the payload and as the model that turns the
        # codes in the answer into targets (a code is never trusted, only looked up here).
        page_map = read.page_map if read is not None else None
        model = self._model_factory(tenant_id, project_id, correlation_id, check)
        try:
            result = await analyze_batch(
                model, rows, job_id=analysis.id,
                min_confidence=self._settings.checklist_min_confidence, page=outline,
                page_map=None if page_map is None else page_map.model_dump(mode="json"),
                transform=None if page_map is None else lambda plan: expand(plan, page_map),
            )
        except Exception as error:  # noqa: BLE001 - a bug must not wedge the outbox; batch goes manual
            # `application` does not import `infrastructure.observability.log_event`, so the same
            # event shape goes through `extra`. The exception text is left out on purpose: it can
            # carry row content.
            logger.error(
                "Checklist analysis batch crashed; its rows go manual.",
                extra={
                    "event": "checklist.analysis.batch_crashed",
                    "analysis_id": str(analysis.id),
                    "error_type": type(error).__name__,
                },
            )
            result = BatchResult(
                [manual_plan(row.row_no, 0.0, "analysis_failed") for row in rows],
                completed=False, failure_reason="analysis_error",
            )
        if result.fatal is not None:
            self._abort(checklist, analysis, result.fatal, correlation_id, result)
            return "failed"
        if replan and not result.completed:
            # A bad answer while planning again keeps the plans the rows already have.
            self._finish(analysis, "failed", result.failure_reason)
            self._complete_if_last(checklist, analysis, correlation_id)
            return "batch_failed"
        by_number = {plan.row_no: plan for plan in result.plans}
        for row in rows:
            self._repository.set_row_plan(
                row, by_number[row.row_no].model_dump(mode="json"), "model", None
            )
        self._finish(
            analysis, "completed" if result.completed else "failed", result.failure_reason,
            result,
        )
        self._complete_if_last(checklist, analysis, correlation_id)
        return "completed" if result.completed else "batch_failed"

    # -- the target page -------------------------------------------------------------------------

    async def _read_page(
        self, tenant_id: str, checklist: "ChecklistModel", analysis: "ChecklistAnalysisModel"
    ) -> PageRead | None:
        """What the page run gave this batch, after waiting for it; None when it was not asked.

        Records `page: read` or `page: missing`, and how the scan went (`scan`, with a fixed
        `scan_reason` code when it failed), on the batch. The map is stored on the checklist
        here, under the lock the batch holds; a second batch of the same scan stores nothing
        again. A run that is still queued when the wait ends is cancelled, so the page is not
        opened for nothing later.
        """
        output = analysis.output or {}
        if output.get("page") != "requested":
            return None
        request_id = str(output.get("request_id"))
        key = page_key(checklist.id, request_id)
        while True:
            read = read_page(
                self._read_page_run(tenant_id, key), now=datetime.now(UTC),
                wait_seconds=self._settings.checklist_page_wait_seconds, request_id=request_id,
            )
            if read.state != "pending":
                break
            await self._sleep(PAGE_POLL_SECONDS)
        if read.state == "missing":
            self._cancel_page_run(tenant_id, key)
        analysis.output = {
            **output, "page": read.state, "scan": read.scan, "scan_reason": read.scan_reason,
        }
        if read.page_map is not None:
            self._repository.set_page_map(checklist, read.page_map.model_dump(mode="json"))
        elif (checklist.page_map or {}).get("request_id") != request_id:
            # The page was asked for and no map came of it: a map of an older request does not
            # describe what this request planned, so the checklist goes on without one.
            self._repository.set_page_map(checklist, None)
        self._repository.flush()
        return read

    def _release_page(self, analysis: "ChecklistAnalysisModel") -> None:
        """The request of this batch is over: its page run, if still queued, is cancelled."""
        output = analysis.output or {}
        if "page" in output:
            self._cancel_page_run(
                analysis.tenant_id, page_key(analysis.checklist_id, str(output.get("request_id")))
            )

    # -- outcomes --------------------------------------------------------------------------------

    def _finish(
        self, analysis: "ChecklistAnalysisModel", state: str, reason: str | None,
        result: BatchResult | None = None,
    ) -> None:
        """Record the batch outcome: counts only, never row text or model output."""
        output = dict(analysis.output or {})
        if result is not None:
            output |= {
                "attempts": result.attempts,
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "classes": dict(Counter(plan.row_class for plan in result.plans)),
                "manual_reasons": dict(
                    Counter(plan.manual_reason for plan in result.plans if plan.manual_reason)
                ),
            }
        analysis.state, analysis.failure_reason, analysis.output = state, reason, output
        self._repository.flush()

    def _complete_if_last(
        self, checklist: "ChecklistModel", analysis: "ChecklistAnalysisModel",
        correlation_id: UUID,
    ) -> None:
        if any(other.state in _PENDING for other in self._siblings(checklist, analysis)):
            return
        self._release_page(analysis)
        rows = self._repository.list_rows(checklist.tenant_id, checklist.id)
        try:
            digest = checklist_plan_hash(checklist, rows)
        except ValueError:
            self._abort(checklist, analysis, "analysis_incomplete", correlation_id)
            return
        transition(ChecklistState.ANALYZING, ChecklistState.ANALYZED)
        self._repository.set_checklist_state(
            checklist, ChecklistState.ANALYZED.value, plan_hash=digest
        )
        self._audit(checklist, "checklist.analysis.completed", correlation_id)
        # With a page map the rows it finds need no find-the-elements run; when all of them are
        # found the checklist is resolved here (decision D22). Nothing runs, nothing is created.
        if resolve_from_map(self._repository, checklist, rows, digest):
            self._audit(checklist, "checklist.resolve.from_map", correlation_id)

    def _abort(
        self, checklist: "ChecklistModel", analysis: "ChecklistAnalysisModel", reason: str,
        correlation_id: UUID, result: BatchResult | None = None,
    ) -> None:
        """The bridge cannot be used: stop this request.

        A first analysis drops partial plans and goes back to `parsed`. Planning again
        (`replan` in the batch output) keeps every plan, old or new, and goes to `analyzed`
        with the hash of what is stored, so the table stays usable.
        """
        analysis.output = {**(analysis.output or {}), "aborted": True}
        self._finish(analysis, "failed", reason, result)
        self._release_page(analysis)
        for other in self._siblings(checklist, analysis):
            if other.state == "queued":
                self._finish(other, "cancelled", reason)
        if (analysis.output or {}).get("replan"):
            try:
                digest = checklist_plan_hash(
                    checklist, self._repository.list_rows(checklist.tenant_id, checklist.id)
                )
            except ValueError:
                digest = None  # a row without a plan: fall through to the first-analysis path
            if digest is not None:
                transition(ChecklistState.ANALYZING, ChecklistState.ANALYZED)
                self._repository.set_checklist_state(
                    checklist, ChecklistState.ANALYZED.value, plan_hash=digest,
                    failure_reason=reason,
                )
                self._audit(checklist, f"checklist.analysis.failed:{reason}", correlation_id)
                return
        self._repository.clear_model_plans(checklist.tenant_id, checklist.id)
        transition(ChecklistState.ANALYZING, ChecklistState.PARSED)
        self._repository.set_checklist_state(
            checklist, ChecklistState.PARSED.value, failure_reason=reason
        )
        self._audit(checklist, f"checklist.analysis.failed:{reason}", correlation_id)

    def _siblings(
        self, checklist: "ChecklistModel", analysis: "ChecklistAnalysisModel"
    ) -> list["ChecklistAnalysisModel"]:
        request_id = (analysis.output or {}).get("request_id")
        return [
            other
            for other in self._repository.list_analyses(checklist.tenant_id, checklist.id)
            if other.id != analysis.id and (other.output or {}).get("request_id") == request_id
        ]

    # -- helpers ---------------------------------------------------------------------------------

    def _check(self, tenant_id: str) -> Callable[[], FailureCode | None]:
        """Consent and readiness as the bridge client sees them: a failure code, or None."""

        def check() -> FailureCode | None:
            policy = self._read_policy(tenant_id)
            reason = (
                "vision_policy_disabled"
                if policy is None
                else consent_failure(
                    self._settings, tenant_id, policy,
                    self._readiness.read(tenant_id, datetime.now(UTC)),
                )
            )
            if reason is None:
                return None
            return "bridge_offline" if reason == "bridge_offline" else "bridge_policy_revoked"

        return check

    def _audit(self, checklist: "ChecklistModel", action: str, correlation_id: UUID) -> None:
        self._audits.append(
            AuditEvent(
                id=uuid4(), tenant_id=checklist.tenant_id, actor=ACTOR, action=action[:200],
                entity_type="checklist", entity_id=checklist.id, correlation_id=correlation_id,
            )
        )
