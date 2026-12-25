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
from dataclasses import dataclass, field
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

from application.checklist_map import PageMap, expand, mapped_resolve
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
class ScanStatus:
    """What the scan of the page for the latest request came to.

    `state` is none (no scan was asked for, or none ran) / running / done / partial (one viewport
    could not be scanned) / failed. `reason` is a fixed code, never text of a run. The counts
    come from the stored map and only when that map is the one of this request.
    """

    state: str = "none"
    scanned_at: datetime | None = None
    elements: int = 0
    requests: int = 0
    viewports: dict[str, bool] = field(default_factory=dict)  # scanned or not, per viewport
    truncated: bool = False
    reason: str | None = None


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
    scan: ScanStatus = field(default_factory=ScanStatus)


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


# -- the page map as the source of "found" documents -------------------------------------------


def stored_page_map(checklist: "ChecklistModel") -> PageMap | None:
    """The map stored on the checklist, or None when there is none (or it cannot be read)."""
    if not checklist.page_map:
        return None
    try:
        return PageMap.model_validate(checklist.page_map)
    except ValidationError:
        return None


def mapped_documents(
    rows: Sequence["ChecklistRowModel"], page_map: PageMap | None
) -> dict[int, dict[str, object]]:
    """`{row_no: found document}` of the check rows the map can say are found (never a guess:
    see `checklist_map.mapped_resolve`). Empty without a map."""
    found: dict[int, dict[str, object]] = {}
    for row in rows if page_map is not None else ():
        try:
            plan = RowPlan.model_validate(row.plan) if row.plan is not None else None
        except ValidationError:
            continue
        document = None if plan is None else mapped_resolve(plan, page_map)
        if document is not None:
            found[row.row_no] = document
    return found


def from_scan(document: object) -> bool:
    """A found document that the map wrote (a run's document has no `source: "scan"`)."""
    return isinstance(document, dict) and any(
        isinstance(entry, dict) and entry.get("source") == "scan" for entry in document.values()
    )


def resolve_from_map(
    repository: "SqlAlchemyChecklistRepository", checklist: "ChecklistModel",
    rows: Sequence["ChecklistRowModel"], digest: str, *, keep_documents: bool = False,
) -> bool:
    """Write the found documents the map gives and, when no check row is left unfound, move the
    checklist `analyzed` -> `resolved` for `digest`. True when it moved.

    Without a map nothing is resolved (a checklist with none keeps the find-the-elements step) and
    only the documents an earlier map left are removed. A document of the map that the map no
    longer gives is always removed. After a planning, where
    plans may all have changed, only the map is trusted: a row it does not find loses any
    document it had, so it cannot count as found by accident. After a person's save
    (`keep_documents`) the other rows keep theirs. No run is created: the rows still unfound go
    through the find-the-elements run as before.
    """
    # Imported here: `checklist_execution` imports this module for `checklist_plan_hash`.
    from application.checklist_execution import unresolved_rows

    page_map = stored_page_map(checklist)
    if page_map is None:
        for row in rows:  # a map that is gone leaves no document of its own behind
            if from_scan(row.resolve):
                repository.set_row_resolve(row, None)
        return False
    found = mapped_documents(rows, page_map)
    for row in rows:
        document = found.get(row.row_no)
        if document is not None or not keep_documents or from_scan(row.resolve):
            repository.set_row_resolve(row, document)
    if unresolved_rows(rows):
        return False
    transition(ChecklistState.ANALYZED, ChecklistState.RESOLVED)
    repository.mark_resolved(checklist, digest)
    return True


def page_map_view(page_map: PageMap) -> dict[str, object]:
    """The map as the dashboard may see it: names, parts of the page, which viewport shows what,
    the pictures (as `run_id` + `artifact_id`) and the at-rest facts. Never a locator, a position
    on the page or any value of a reply; request addresses are the stored ones, without a query."""
    elements = []
    for code, element in page_map.elements.items():
        screens = {
            view: {
                "present": view in element.box or element.visible[view] or element.unique[view],
                "visible": element.visible[view], "unique": element.unique[view],
            }
            for view in element.visible
        }
        elements.append({
            "id": code, "kind": element.kind, "role": element.role or element.kind,
            "name": element.name, "region": element.region, "within": element.within,
            "screens": screens, "selectable": element.locator_ok,
            "crop": {
                view: None if crop is None
                else {"run_id": page_map.run_id, "artifact_id": crop.artifact_id}
                for view, crop in element.crop.items()
            },
            "preview": {
                "cursor": element.facts.cursor, "opens_new_tab": element.facts.target == "_blank",
                "href_host": element.facts.href_host, "href_path": element.facts.href_path,
            },
        })
    return {
        "scanned_at": page_map.scanned_at, "truncated": page_map.truncated,
        "viewports": {
            view: {"w": info.w, "h": info.h, "scanned": info.scanned, "count": info.count,
                   "unnamed": info.unnamed}
            for view, info in page_map.viewports.items()
        },
        "elements": elements,
        "requests": [
            {
                "id": item.id, "method": item.method, "path": item.path, "status": item.status,
                "content_type": item.content_type, "kind": item.kind, "screens": item.screens,
                "fields": item.fields, "body_read": item.body_read,
            }
            for item in page_map.requests
        ],
    }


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

    def page_map(
        self, *, tenant_id: str, principal: Principal, checklist_id: UUID
    ) -> dict[str, object] | None:
        """The page map for the dashboard (`page_map_view`); None when the page was never
        scanned. Reading needs the read permission on the project, like the status."""
        checklist = self._repository.get_checklist(tenant_id, checklist_id)
        project_id = (
            None if checklist is None
            else self._repository.project_of(tenant_id, checklist.upload_id)
        )
        if checklist is None or project_id is None:
            raise AuthorizationError(_NOT_FOUND)
        require(actor_for_tenant(principal, tenant_id, project_id), Permission.READ)
        page_map = stored_page_map(checklist)
        return None if page_map is None else page_map_view(page_map)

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
        page_map = stored_page_map(checklist)
        accepted: list[tuple[ChecklistRowModel, RowPlan]] = []
        for edit in edits:
            row = stored.get(edit.row_no)
            if row is None:
                raise PlanRejected(edit.row_no, "unknown_row")
            # A target that carries an element code is rebuilt from the map first: the map wins,
            # and a code the map does not know (or any code without a map) is an empty target,
            # which `plan_problem` refuses like every target that is missing.
            plan = expand(edit.plan, page_map)
            problem = plan_problem(plan, source_texts(row), min_confidence=None)
            if problem is not None:
                raise PlanRejected(edit.row_no, problem)
            accepted.append((row, harden(plan, source_texts(row), min_confidence=None)))
        for row, plan in accepted:
            before = _digest(row.plan)
            document = plan.model_dump(mode="json")
            self._repository.set_row_plan(row, document, "human", actor.subject)
            if page_map is not None:
                # A changed plan needs a new "found" document, from the map or from a run.
                self._repository.set_row_resolve(row, None)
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
        if resolve_from_map(
            self._repository, checklist, self._repository.list_rows(tenant_id, checklist.id),
            digest, keep_documents=True,
        ):
            return EditResult(digest, ChecklistState.RESOLVED.value, len(accepted))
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
            scan=self._scan(checklist, group, latest),
        )

    @staticmethod
    def _scan(checklist: "ChecklistModel", group, request_id) -> ScanStatus:
        """The scan of this request from what its batches recorded; the counts from the stored
        map, and only when that map belongs to this request (an older one says nothing here)."""
        outputs = [analysis.output or {} for analysis in group]
        if not any(output.get("page") for output in outputs):
            return ScanStatus()
        if any(
            output.get("page") == "requested" and analysis.state in ("queued", "running")
            for output, analysis in zip(outputs, group, strict=True)
        ):
            return ScanStatus("running")
        seen = {output.get("scan"): output.get("scan_reason") for output in outputs}
        for state in ("done", "partial", "failed"):
            if state in seen:
                break
        else:
            return ScanStatus()
        page_map = stored_page_map(checklist)
        if state == "failed" or page_map is None or page_map.request_id != request_id:
            return ScanStatus(state, reason=seen[state] if state == "failed" else None)
        return ScanStatus(
            state, page_map.scanned_at, len(page_map.elements), len(page_map.requests),
            {view: info.scanned for view, info in page_map.viewports.items()},
            page_map.truncated,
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
