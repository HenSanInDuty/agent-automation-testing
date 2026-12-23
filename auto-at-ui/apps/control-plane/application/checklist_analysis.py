"""Ask the model to classify a checklist's rows, and let people correct the table afterwards.

Requesting an analysis only records intent (batches, outbox events, audit) in one transaction; the
model runs later, in the event processor. The same request also creates the one read-only run
that reads the target page (`application.checklist_page`, decision D20), unless that is off.
Nothing here promotes a row: the model's proposal and a person's edit both go through
`plan_problem` / `harden`, which can only demote to `manual`.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from agents.shared.runtime import AGENT_RUNTIME_CONFIG_KEY, VisionPolicy, resolve_agent_runtime
from auto_at.contracts.checklist import ChecklistState
from auto_at.contracts.checklist_analysis import (
    ANALYSIS_MODEL,
    ANALYSIS_PROVIDER,
    PROMPT_VERSION,
    RowPlan,
    harden,
    plan_problem,
)
from config import Settings
from domain.authorization import (
    Actor,
    AuthorizationError,
    Permission,
    Principal,
    actor_for_tenant,
    require,
)
from domain.checklist import ChecklistConflict, plan_hash, transition
from domain.ports import AuditEventRepository, ConfigurationRepository, RunRepository
from domain.runs import AuditEvent, OutboxEvent
from pydantic import ValidationError

from application.checklist_page import page_off_reason, request_page_run

if TYPE_CHECKING:
    from infrastructure.persistence.checklist_repository import SqlAlchemyChecklistRepository
    from infrastructure.persistence.models import ChecklistModel, ChecklistRowModel

EVENT_TYPE = "agent.checklist_analysis.requested.v1"
TEXT_COLUMNS = ("page", "area", "item", "content", "label")
_NOT_FOUND = "resource not found"


class ConsentRefused(Exception):
    """A condition for sending checklist text to the model is not met; `code` names it."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class PlanRejected(Exception):
    """A person's edit that cannot be stored; `reason` is a stable code, never row content."""

    def __init__(self, row_no: int, reason: str) -> None:
        super().__init__(reason)
        self.row_no = row_no
        self.reason = reason


@dataclass(frozen=True)
class AnalysisBatch:
    batch_no: int
    state: str
    rows: int
    failure_reason: str | None
    attempts: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    classes: dict[str, int] | None = None  # counts per row_class once the batch finished
    page: str | None = None  # read / missing once the batch finished, when the page was asked for


@dataclass(frozen=True)
class AnalysisStatus:
    state: str  # none / running / completed / failed
    checklist_state: str
    failure_reason: str | None
    provider: str | None
    model: str | None
    prompt_version: str | None
    requested_by: str | None
    batches: list[AnalysisBatch]
    rows_total: int
    rows_done: int
    replan: bool = False  # the latest request planned an already-planned checklist again
    # The target page for this request: off / pending / read / partial / missing. `page_reason`
    # says why it is off (disabled / not_asked / target_origin_not_allowed / source_rejected).
    page: str = "off"
    page_reason: str | None = None


@dataclass(frozen=True)
class RowEdit:
    row_no: int
    plan: RowPlan


@dataclass(frozen=True)
class EditResult:
    plan_hash: str
    state: str
    updated: int


def consent_failure(
    settings: Settings, tenant_id: str, policy: VisionPolicy, readiness
) -> str | None:
    """The first unmet condition for sending checklist text to `claude_cli`, or None.

    Reuses the tenant's Vision DOM-transfer consent for this provider (decided by the user,
    2026-11-29); the per-request acknowledgement is checked by the caller.
    """
    if not settings.codex_bridge_enabled:
        return "bridge_disabled"
    if tenant_id != settings.codex_bridge_allowed_tenant:
        return "bridge_tenant_mismatch"
    if not policy.enabled:
        return "vision_policy_disabled"
    if policy.provider != ANALYSIS_PROVIDER:
        return "provider_not_claude_cli"
    codex = policy.codex
    if not (
        codex and codex.dom_transfer_accepted and codex.dom_transfer_provider == ANALYSIS_PROVIDER
    ):
        return "dom_transfer_not_accepted"
    if readiness.provider != ANALYSIS_PROVIDER or not readiness.ready:
        return "bridge_offline"
    return None


def read_vision_policy(
    settings: Settings, configs: ConfigurationRepository, tenant_id: str
) -> VisionPolicy | None:
    try:
        return resolve_agent_runtime(
            settings, configs.get(tenant_id, AGENT_RUNTIME_CONFIG_KEY)
        ).vision
    except ValidationError:
        return None


def source_texts(row: "ChecklistRowModel") -> list[str]:
    return [getattr(row, name) for name in TEXT_COLUMNS]


def checklist_plan_hash(checklist: "ChecklistModel", rows: Sequence["ChecklistRowModel"]) -> str:
    """The domain hash over every row's plan; raises ValueError while any row has none."""
    plans = [row.plan for row in rows]
    if any(plan is None for plan in plans):
        raise ValueError("every row needs a plan")
    return plan_hash(
        [plan for plan in plans if plan is not None], checklist.target_url, checklist.column_map
    )


def _digest(plan: dict[str, object] | None) -> str:
    if plan is None:
        return "none"
    canonical = json.dumps(plan, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


class ChecklistAnalyses:
    def __init__(
        self,
        repository: "SqlAlchemyChecklistRepository",
        audits: AuditEventRepository,
        outbox,
        configs: ConfigurationRepository,
        readiness,
        settings: Settings,
        correlation_id: UUID,
        runs: RunRepository,
    ) -> None:
        self._repository = repository
        self._audits = audits
        self._outbox = outbox
        self._configs = configs
        self._readiness = readiness
        self._settings = settings
        self._correlation_id = correlation_id
        self._runs = runs

    # -- request ---------------------------------------------------------------------------------

    def request_analysis(
        self, *, tenant_id: str, principal: Principal, checklist_id: UUID,
        accept_text_transfer: bool, idempotency_key: str, read_page: bool = True,
    ) -> AnalysisStatus:
        checklist, actor = self._writable(tenant_id, principal, checklist_id)
        request_key = hashlib.sha256(f"{checklist.id}\n{idempotency_key}".encode()).hexdigest()
        if self._repository.analysis_by_hash(
            tenant_id, checklist.id, self._batch_hash(request_key, 0), 0
        ):
            return self._status(tenant_id, checklist)  # the same request again
        policy = read_vision_policy(self._settings, self._configs, tenant_id)
        code = (
            "vision_policy_disabled" if policy is None
            else consent_failure(
                self._settings, tenant_id, policy,
                self._readiness.read(tenant_id, datetime.now(UTC)),
            )
        )
        if code is not None:
            raise ConsentRefused(code)
        if accept_text_transfer is not True:
            raise ConsentRefused("transfer_not_acknowledged")
        state = ChecklistState(checklist.state)
        if state is ChecklistState.RUNNING:
            raise ChecklistConflict("checklist_running")
        transition(state, ChecklistState.ANALYZING)
        rows = self._repository.list_rows(tenant_id, checklist.id)
        replan = state is not ChecklistState.PARSED
        if replan:
            # Planning again keeps what a person decided: only the model's rows go back to it.
            rows = [row for row in rows if row.plan_source != "human"]
            if not rows:
                raise ChecklistConflict("nothing_to_replan")
        page_off = self._request_page(tenant_id, checklist, request_key, read_page)
        page = {"page": "requested"} if page_off is None else {"page_off": page_off}
        size = self._settings.checklist_analysis_batch_rows
        for batch_no, start in enumerate(range(0, len(rows), size)):
            batch = rows[start:start + size]
            numbers = [row.row_no for row in batch]
            analysis = self._repository.add_analysis(
                tenant_id=tenant_id, checklist_id=checklist.id, batch_no=batch_no,
                provider=ANALYSIS_PROVIDER, model=ANALYSIS_MODEL, prompt_version=PROMPT_VERSION,
                input_hash=self._batch_hash(request_key, batch_no),
                output={"request_id": request_key, "row_nos": numbers}
                | ({"replan": True} if replan else {}) | page,
                created_by=actor.subject,
            )
            self._outbox.append(
                OutboxEvent(
                    id=uuid4(), tenant_id=tenant_id, event_type=EVENT_TYPE, schema_version="v1",
                    correlation_id=self._correlation_id, causation_id=None,
                    idempotency_key=f"checklist-analysis:{analysis.id}",
                    payload={"analysis_id": str(analysis.id), "checklist_id": str(checklist.id)},
                )
            )
        self._repository.set_checklist_state(checklist, ChecklistState.ANALYZING.value)
        self._audit(
            actor,
            f"checklist.analysis.requested:{ANALYSIS_PROVIDER}:{ANALYSIS_MODEL}:{len(rows)}"
            + (":replan" if replan else ""),
            "checklist", checklist.id,
        )
        if page_off is None:
            self._audit(actor, "checklist.page.requested", "checklist", checklist.id)
        return self._status(tenant_id, checklist)

    def _request_page(
        self, tenant_id: str, checklist: "ChecklistModel", request_key: str, asked: bool
    ) -> str | None:
        """Create the run that reads the target page; the reason when the page is not read."""
        project_id = self._repository.project_of(tenant_id, checklist.upload_id)
        origins = (
            self._repository.allowed_origins(tenant_id, project_id) if project_id else None
        )
        reason = page_off_reason(self._settings, asked, checklist.target_url, origins)
        if reason is not None or project_id is None:
            return reason or "target_origin_not_allowed"
        return request_page_run(
            self._repository, self._runs, self._outbox, self._audits,
            tenant_id=tenant_id, checklist=checklist, project_id=project_id,
            origins=list(origins or []), request_id=request_key,
            correlation_id=self._correlation_id,
        )

    # -- status ----------------------------------------------------------------------------------

    def status(
        self, *, tenant_id: str, principal: Principal, checklist_id: UUID
    ) -> AnalysisStatus:
        checklist = self._repository.get_checklist(tenant_id, checklist_id)
        project_id = (
            None if checklist is None
            else self._repository.project_of(tenant_id, checklist.upload_id)
        )
        if checklist is None or project_id is None:
            raise AuthorizationError(_NOT_FOUND)
        require(actor_for_tenant(principal, tenant_id, project_id), Permission.READ)
        return self._status(tenant_id, checklist)

    # -- edit ------------------------------------------------------------------------------------

    def edit_rows(
        self, *, tenant_id: str, principal: Principal, checklist_id: UUID,
        edits: Sequence[RowEdit],
    ) -> EditResult:
        checklist, actor = self._writable(tenant_id, principal, checklist_id)
        state = ChecklistState(checklist.state)
        if state is ChecklistState.RUNNING:
            raise ChecklistConflict("checklist_running")
        if state in (ChecklistState.PARSED, ChecklistState.ANALYZING):
            raise ChecklistConflict("not_analyzed")
        numbers = [edit.row_no for edit in edits]
        for edit in edits:
            if numbers.count(edit.row_no) > 1:
                raise PlanRejected(edit.row_no, "duplicate_row")
            if edit.plan.row_no != edit.row_no:
                raise PlanRejected(edit.row_no, "row_no_mismatch")
        stored = {
            row.row_no: row
            for row in self._repository.rows_by_numbers(tenant_id, checklist.id, numbers)
        }
        accepted: list[tuple[ChecklistRowModel, RowPlan]] = []
        for edit in edits:
            row = stored.get(edit.row_no)
            if row is None:
                raise PlanRejected(edit.row_no, "unknown_row")
            problem = plan_problem(edit.plan, source_texts(row), min_confidence=None)
            if problem is not None:
                raise PlanRejected(edit.row_no, problem)
            accepted.append((row, harden(edit.plan, source_texts(row), min_confidence=None)))
        for row, plan in accepted:
            before = _digest(row.plan)
            document = plan.model_dump(mode="json")
            self._repository.set_row_plan(row, document, "human", actor.subject)
            self._audit(
                actor, f"checklist.row.edited:{row.row_no}:{before}:{_digest(document)}",
                "checklist_row", row.id,
            )
        try:
            digest = checklist_plan_hash(
                checklist, self._repository.list_rows(tenant_id, checklist.id)
            )
        except ValueError:
            raise ChecklistConflict("not_analyzed") from None
        if state is not ChecklistState.ANALYZED:
            transition(state, ChecklistState.ANALYZED)
        self._repository.set_checklist_state(
            checklist, ChecklistState.ANALYZED.value, plan_hash=digest
        )
        return EditResult(digest, ChecklistState.ANALYZED.value, len(accepted))

    # -- helpers ---------------------------------------------------------------------------------

    def _writable(
        self, tenant_id: str, principal: Principal, checklist_id: UUID
    ) -> tuple["ChecklistModel", Actor]:
        found = self._repository.get_checklist(tenant_id, checklist_id)
        project_id = (
            None if found is None else self._repository.project_of(tenant_id, found.upload_id)
        )
        if found is None or project_id is None:
            raise AuthorizationError(_NOT_FOUND)
        actor = actor_for_tenant(principal, tenant_id, project_id)
        require(actor, Permission.SUBMIT_GENERATION)
        # The lock serializes concurrent requests and edits of one checklist.
        locked = self._repository.lock_checklist(tenant_id, checklist_id)
        if locked is None:
            raise AuthorizationError(_NOT_FOUND)
        return locked, actor

    @staticmethod
    def _batch_hash(request_key: str, batch_no: int) -> str:
        """Identifies one batch of one request; the first batch is what a replay looks up."""
        return hashlib.sha256(f"{request_key}\n{batch_no}".encode()).hexdigest()

    def _status(self, tenant_id: str, checklist: "ChecklistModel") -> AnalysisStatus:
        analyses = self._repository.list_analyses(tenant_id, checklist.id)
        if not analyses:
            return AnalysisStatus(
                "none", checklist.state, checklist.failure_reason, None, None, None, None, [], 0, 0
            )
        latest = analyses[-1].output.get("request_id") if analyses[-1].output else None
        group = [a for a in analyses if (a.output or {}).get("request_id") == latest]
        batches = [self._batch(a) for a in group]
        pending = any(a.state in ("queued", "running") for a in group)
        if pending:
            state = "running"
        elif (
            checklist.state == ChecklistState.PARSED.value and checklist.failure_reason
        ) or any((a.output or {}).get("aborted") for a in group):
            # A request stopped in the middle; a batch whose answer was bad (its rows went
            # `manual`) is not an abort and stays `completed`.
            state = "failed"
        else:
            state = "completed"
        first = group[0]
        return AnalysisStatus(
            state, checklist.state, checklist.failure_reason, first.provider, first.model,
            first.prompt_version, first.created_by, batches,
            sum(batch.rows for batch in batches),
            sum(batch.rows for batch in batches if batch.state not in ("queued", "running")),
            bool((first.output or {}).get("replan")),
            *self._page(group),
        )

    @staticmethod
    def _page(group) -> tuple[str, str | None]:
        """What became of the target page for one request, from what its batches recorded."""
        values = [(analysis.output or {}).get("page") for analysis in group]
        if not any(values):
            reason = (group[0].output or {}).get("page_off")
            return "off", reason if isinstance(reason, str) else None
        if any(
            value == "requested" and analysis.state in ("queued", "running")
            for value, analysis in zip(values, group, strict=True)
        ):
            return "pending", None
        if "read" not in values:
            return "missing", None
        # A batch that was cancelled before it ran recorded nothing and does not count.
        return ("partial" if "missing" in values else "read"), None

    @staticmethod
    def _batch(analysis) -> AnalysisBatch:
        output = analysis.output or {}
        classes = output.get("classes")
        return AnalysisBatch(
            analysis.batch_no, analysis.state, len(list(output.get("row_nos", []))),
            analysis.failure_reason, int(output.get("attempts", 0)),
            int(output.get("input_tokens", 0)), int(output.get("output_tokens", 0)),
            dict(classes) if isinstance(classes, dict) else None,
            page if (page := output.get("page")) in ("read", "missing") else None,
        )

    def _audit(self, actor: Actor, action: str, entity_type: str, entity_id: UUID) -> None:
        self._audits.append(
            AuditEvent(
                id=uuid4(), tenant_id=actor.tenant_id, actor=actor.subject, action=action,
                entity_type=entity_type, entity_id=entity_id,
                correlation_id=self._correlation_id,
            )
        )
