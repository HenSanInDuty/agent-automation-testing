"""Agent rows of an approved checklist: one `agent_loop` Vision session each (phase 9).

`submit_agent_rows` runs inside `POST /runs`, after the approval gate (ADR-049): nothing here exists
before a decision for the current `plan_hash`. `project_agent_rows` runs inside `GET /results`. A
finished session is a suggestion (`agent_advisory`), never `pass` or `fail` (ADR-046: the assessment
is advisory and `business_outcome` stays `unverified`).

The sessions run one after another because the Vision publisher awaits one outbox event at a time
(`vision_publisher.publish_vision_once`); this module adds no queue of its own. The two steps are
module-level callables because phase 6 keeps its hooks as plain lists; the request binds the
collaborators of its transaction for the duration of the call (`AgentRows.bound`). Without a
binding both steps do nothing, so the cell keeps `agent_rows_not_enabled`.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from agents.shared.runtime import VisionPolicy
from agents.shared.vision_providers import is_bridge_provider
from auto_at.contracts.checklist import ChecklistState, ResultStatus
from config import Settings
from domain.authorization import Principal
from domain.codex_bridge import input_fingerprint
from domain.vision_task_assessment import ASSESSMENT_STATUSES
from infrastructure.persistence.repositories import (
    SqlAlchemyActivityEventRepository,
    SqlAlchemyAuditEventRepository,
    SqlAlchemyCatalogRepository,
    SqlAlchemyConfigurationRepository,
    SqlAlchemyGenerationRepository,
    SqlAlchemyOutboxEventRepository,
    SqlAlchemyVisionRepository,
)

from application.vision import (
    RequestVisualExploration,
    SubmitVisualExploration,
    VisionPolicyChanged,
    VisionStateError,
)
from application.vision_policy import VisionPolicies, VisionPolicyError

if TYPE_CHECKING:
    from infrastructure.persistence.checklist_repository import SqlAlchemyChecklistRepository
    from infrastructure.persistence.models import (
        ChecklistResultModel,
        VisualExplorationSessionModel,
    )

    from application.checklist_execution import ChecklistExecutions, Results

QUEUED = "agent_queued"
NOT_ENABLED = "agent_rows_not_enabled"  # the code phase 6 gives the cell before this phase runs
POLICY_OFF = "vision_policy_disabled"
BRIDGE_OFFLINE = "bridge_offline"
RATE_LIMITED = "rate_limited"
SUMMARY_LIMIT = 500

_ACTIVE: ContextVar["AgentRows | None"] = ContextVar("checklist_agent_rows", default=None)


def submit_agent_rows(checklist_id: UUID, approval_id: UUID, principal: Principal) -> None:
    active = _ACTIVE.get()
    if active is not None:
        active.submit(checklist_id, approval_id, principal)


def project_agent_rows(
    checklist_id: UUID, approval_id: UUID, principal: Principal | None = None
) -> None:
    active = _ACTIVE.get()
    if active is not None:
        active.project(checklist_id, approval_id)


def session_key(approval_id: UUID, row_no: int, attempt: int = 1) -> str:
    """The idempotency key of one attempt; attempt 1 keeps the original key."""
    base = f"checklist-agent:{approval_id}:{row_no}"
    return base if attempt == 1 else f"{base}:a{attempt}"


RETRYABLE_SESSION_STATES = ("unavailable", "cancelled")


def refusal_code(error: VisionStateError) -> str:
    """A stable code for a session the submit use case refused (never the raw message)."""
    text = str(error)
    if text == "bridge_offline":
        return BRIDGE_OFFLINE
    if "credentials" in text:
        return "task_rejected"
    if "origin is not allowed" in text:
        return "target_origin_not_allowed"
    if "disabled by tenant policy" in text:
        return POLICY_OFF
    return "submit_rejected"


def assessed(session: "VisualExplorationSessionModel") -> tuple[str, dict[str, object]]:
    """`(status, detail fields)` of a session that ended; `not_run` while it is still going."""
    if session.state == "completed":
        found = session.task_assessment
        status = found.get("status") if isinstance(found, dict) else None
        if status not in ASSESSMENT_STATUSES or not isinstance(found, dict):
            return ResultStatus.ERROR.value, {"code": "assessment_missing"}
        summary = found.get("summary")
        checks = found.get("checks")
        return ResultStatus.AGENT_ADVISORY.value, {
            "assessment_status": status,
            "summary": summary[:SUMMARY_LIMIT] if isinstance(summary, str) else "",
            "check_count": len(checks) if isinstance(checks, list) else 0,
        }
    if session.state == "unavailable":
        return ResultStatus.ERROR.value, {
            "code": "session_unavailable", "safe_failure_reason": session.safe_failure_reason,
        }
    if session.state == "cancelled":
        return ResultStatus.ERROR.value, {"code": "session_cancelled"}
    return ResultStatus.NOT_RUN.value, {}


class AgentRows:
    def __init__(
        self, repository: "SqlAlchemyChecklistRepository", sessions: SqlAlchemyVisionRepository,
        request: RequestVisualExploration, policies: VisionPolicies, settings: Settings,
        readiness, tenant_id: str,
    ) -> None:
        self._repository = repository
        self._sessions = sessions
        self._request = request
        self._policies = policies
        self._settings = settings
        self._readiness = readiness
        self._tenant_id = tenant_id

    @classmethod
    def share(
        cls, service: "ChecklistExecutions", settings: Settings, readiness, tenant_id: str
    ) -> "AgentRows":
        """Compose on the transaction `service` already writes in (one commit for both)."""
        repository: SqlAlchemyChecklistRepository = service._repository  # noqa: SLF001
        session = repository.session
        configs = SqlAlchemyConfigurationRepository(session)
        audits = SqlAlchemyAuditEventRepository(session)
        sessions = SqlAlchemyVisionRepository(session)
        submit = SubmitVisualExploration(
            sessions, configs, SqlAlchemyCatalogRepository(session),
            SqlAlchemyGenerationRepository(session), audits,
            SqlAlchemyActivityEventRepository(session), SqlAlchemyOutboxEventRepository(session),
            readiness=readiness,
        )
        return cls(
            repository, sessions, RequestVisualExploration(submit, configs, settings),
            VisionPolicies(settings, configs, audits, readiness=readiness), settings, readiness,
            tenant_id,
        )

    @contextmanager
    def bound(self) -> Iterator[None]:
        token = _ACTIVE.set(self)
        try:
            yield
        finally:
            _ACTIVE.reset(token)

    # -- submit ----------------------------------------------------------------------------------

    def submit(self, checklist_id: UUID, approval_id: UUID, principal: Principal) -> None:
        cells = self._repository.agent_cells(self._tenant_id, approval_id)
        checklist = self._repository.get_checklist(self._tenant_id, checklist_id)
        project_id = (
            None if checklist is None
            else self._repository.project_of(self._tenant_id, checklist.upload_id)
        )
        if not cells or checklist is None or project_id is None:
            return
        reason, policy = self._preflight(principal)
        sent = 0
        for row, cell in cells:
            if reason is not None or policy is None:
                self._mark(cell, ResultStatus.NOT_RUN.value, {"code": reason or POLICY_OFF})
                continue
            key, known = self._next_key(approval_id, row.row_no)
            if known is None and sent >= policy.max_requests_per_minute:
                self._mark(cell, ResultStatus.NOT_RUN.value, {"code": RATE_LIMITED})
                continue
            try:
                record = self._request.execute(
                    tenant_id=self._tenant_id, principal=principal, project_id=project_id,
                    correlation_id=None, target_url=checklist.target_url,
                    task_intent=str((row.plan or {}).get("agent_task") or ""),
                    idempotency_key=key, engine="agent_loop", expected_provider=policy.provider,
                    expected_model=policy.model,
                    expected_input_policy_fingerprint=input_fingerprint(policy),
                )
            except VisionPolicyChanged:
                self._mark(cell, ResultStatus.ERROR.value, {"code": "vision_policy_changed"})
                continue
            except VisionStateError as error:
                self._mark(cell, ResultStatus.ERROR.value, {"code": refusal_code(error)})
                continue
            sent += 0 if known is not None else 1
            self._mark(cell, ResultStatus.NOT_RUN.value, {"code": QUEUED})
            self._repository.link_session(cell, record.id)

    def _next_key(
        self, approval_id: UUID, row_no: int
    ) -> tuple[str, "VisualExplorationSessionModel | None"]:
        """The key to submit under and its session. A session that ended `unavailable` or
        `cancelled` is replaced by a new attempt (new key); one request never submits twice
        because `POST /runs` replays before this runs."""
        attempt = 1
        known = self._sessions.get_by_key(self._tenant_id, session_key(approval_id, row_no))
        while known is not None:
            newer = self._sessions.get_by_key(
                self._tenant_id, session_key(approval_id, row_no, attempt + 1)
            )
            if newer is None:
                break
            attempt, known = attempt + 1, newer
        if known is not None and known.state in RETRYABLE_SESSION_STATES:
            attempt, known = attempt + 1, None
        return session_key(approval_id, row_no, attempt), known

    def _preflight(self, principal: Principal) -> tuple[str | None, VisionPolicy | None]:
        """Why no session may be sent at all, or None; the policy it was read from."""
        settings = self._settings
        if not (settings.vision_agent_loop_enabled and settings.vision_trace_v4_enabled):
            return NOT_ENABLED, None
        try:
            policy = self._policies.read(self._tenant_id, principal)
        except VisionPolicyError:
            return POLICY_OFF, None
        consented = policy.codex is not None and policy.codex.dom_transfer_accepted
        if not policy.enabled or not is_bridge_provider(policy.provider) or not consented:
            return POLICY_OFF, policy
        ready = self._readiness.read(self._tenant_id, datetime.now(UTC))
        if not ready.ready or ready.provider != policy.provider:
            return BRIDGE_OFFLINE, policy
        return None, policy

    def _mark(self, cell: "ChecklistResultModel", status: str, fields: dict[str, object]) -> None:
        """Replace the outcome of the cell, keeping what the run recorded (`renderer_version`)."""
        kept = {key: value for key, value in cell.detail.items() if key == "renderer_version"}
        self._repository.set_result(cell, status, {**kept, **fields})

    # -- project ---------------------------------------------------------------------------------

    def project(self, checklist_id: UUID, approval_id: UUID) -> None:
        """Turn every ended session of the approval into its cell; running ones stay `not_run`."""
        del checklist_id  # the approval already names the checklist
        for _, cell in self._repository.agent_cells(self._tenant_id, approval_id):
            if self._waiting(cell):
                self._read(cell)

    def _read(self, cell: "ChecklistResultModel") -> None:
        session = self._sessions.get(self._tenant_id, cell.session_id)  # type: ignore[arg-type]
        if session is None:
            self._mark(cell, ResultStatus.ERROR.value, {"code": "session_missing"})
            return
        status, fields = assessed(session)
        if status != ResultStatus.NOT_RUN.value:
            self._mark(cell, status, fields)

    @staticmethod
    def _waiting(cell: "ChecklistResultModel") -> bool:
        return (
            cell.session_id is not None and cell.status == ResultStatus.NOT_RUN.value
            and cell.detail.get("code") == QUEUED
        )

    def hold_done(self, results: "Results", checklist_id: UUID) -> "Results":
        """The checklist is `done` only when every session of the approval ended (plan 'done' rule).

        Phase 6 decides `done` from the cells that have a run; a session has none, so a checklist
        whose sessions still run would read `done`. Put it back to `running` in this transaction.
        """
        if results.checklist_state != ChecklistState.DONE.value:
            return results
        cells = self._repository.agent_cells(self._tenant_id, results.approval_id)
        if not any(self._waiting(cell) for _, cell in cells):
            return results
        checklist = self._repository.get_checklist(self._tenant_id, checklist_id)
        if checklist is not None:
            self._repository.set_state(checklist, ChecklistState.RUNNING.value)
        return replace(results, checklist_state=ChecklistState.RUNNING.value)
