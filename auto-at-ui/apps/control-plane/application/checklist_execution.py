"""Approve a checklist plan, run it in batches, and read the results back onto rows x viewports.

The gate (ADR-049): until an `approved` decision for the current `plan_hash` exists, nothing here
creates a scoring run, an agent session or a `checklist_results` row. A verdict exists only when a
finished, deterministic test says so (`classify_test`); every other outcome is `error`, never a
silent `pass`.

`results` projects the runs onto the cells when it is read (idempotent, under the checklist row
lock); a cell that already has a final status is not recomputed.
"""

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from auto_at.contracts.checklist import ChecklistState, ResultStatus
from auto_at.contracts.checklist_analysis import RowPlan
from auto_at.contracts.execution import (
    ArtifactPolicy,
    PlaywrightTestSourceMode,
    TargetType,
    sha256_text,
)
from auto_at.contracts.generation import origin_for_url
from config import Settings
from domain.authorization import (
    Actor,
    AuthorizationError,
    Permission,
    Principal,
    actor_for_tenant,
    require,
)
from domain.checklist import ChecklistConflict, transition
from domain.ports import AuditEventRepository, OutboxEventRepository, RunRepository
from domain.runs import TERMINAL_STATUSES, AuditEvent, RunLifecycleStatus, RunStateError
from infrastructure.persistence.models import ChecklistResultModel, TestCaseModel
from pydantic import ValidationError

from application.checklist_analysis import checklist_plan_hash
from application.checklist_renderer import (
    CHECK_RENDERERS,
    VIEWPORTS,
    Batch,
    RenderRow,
    render_checklist,
)
from application.checklist_upload import checklist_authors
from application.runs import (
    CHECKLIST_SCORE_PURPOSE,
    CancelRun,
    CreateRun,
    CreateRunCommand,
    RunNotFoundError,
)

if TYPE_CHECKING:
    from infrastructure.persistence.checklist_repository import (
        RunView,
        SqlAlchemyChecklistRepository,
    )
    from infrastructure.persistence.models import (
        ChecklistApprovalModel,
        ChecklistModel,
        ChecklistRowModel,
    )

PURPOSE = CHECKLIST_SCORE_PURPOSE
# The renderer has no version constant of its own; it is bumped here when a change to it can change
# a verdict (the plan allows renderer upgrades without re-approval, so results record the version).
RENDERER_VERSION = "1"
ASSERTED = "AUTOAT_ASSERTED"
_ASSERT_FAILED = re.compile(r"^(?:Error:\s*)?AUTOAT_ASSERT\b")
_NOT_FOUND = "resource not found"
_RUN_FAILED = frozenset({
    RunLifecycleStatus.ERRORED.value, RunLifecycleStatus.CANCELLED.value,
    RunLifecycleStatus.SKIPPED.value,
})
_ARTIFACTS = ArtifactPolicy(
    trace_on_success=False, video_on_success=False, screenshot_on_success=True,
    screenshot_on_failure=True,
)

# Steps other phases register (phase 9: send the agent rows, project their sessions). Called in
# order, inside the request's transaction, with `(checklist_id, approval_id, principal)`.
Step = Callable[[UUID, UUID, Principal], None]
AFTER_APPROVAL_STEPS: list[Step] = []
PROJECTION_STEPS: list[Step] = []


class AcceptRejected(Exception):
    """`accept_unresolved` names rows that are not unresolved `check` rows (HTTP 422)."""

    code = "accept_unresolved_invalid"

    def __init__(self, row_nos: list[int]) -> None:
        super().__init__(self.code)
        self.row_nos = row_nos


class UnresolvedRows(ChecklistConflict):
    """Approval refused: these `check` rows did not resolve to exactly one element."""

    def __init__(self, row_nos: list[int]) -> None:
        super().__init__("unresolved_rows")
        self.row_nos = row_nos


@dataclass(frozen=True)
class Decision:
    id: UUID
    checklist_id: UUID
    plan_hash: str
    approved: bool
    decided_by: str
    reason: str | None
    created_at: datetime
    replayed: bool


@dataclass(frozen=True)
class RunStart:
    checklist_state: str
    approval_id: UUID
    run_ids: list[str]
    batches_created: int
    replayed: bool


@dataclass(frozen=True)
class MatrixRow:
    row_no: int
    row_class: str
    check_kind: str | None
    cells: dict[str, dict[str, object]]


@dataclass(frozen=True)
class Results:
    checklist_state: str
    approval_id: UUID
    plan_hash: str
    plan_current: bool  # False once rows were edited after this approval
    runs_total: int
    runs_done: int
    counts: dict[str, int]
    rows: list[MatrixRow] = field(default_factory=list)


# -- pure: one test record -> one cell ---------------------------------------------------------


def classify_test(records: Sequence[dict[str, object]]) -> tuple[str, str | None]:
    """`(status, code)` of the cell whose test has these report records (acceptance 5).

    `pass` needs exactly one record, `passed`, not flaky, and the `AUTOAT_ASSERTED` annotation the
    spec pushes right after its assertion. `fail` needs `failed` with an `AUTOAT_ASSERT` message.
    Everything else (missing, duplicated, flaky, timed out, skipped, interrupted, an unresolved
    target, any other error) is `error`.
    """
    if not records:
        return ResultStatus.ERROR.value, "test_missing"
    if len(records) > 1:
        return ResultStatus.ERROR.value, "test_duplicate"
    record = records[0]
    if record.get("flaky"):
        return ResultStatus.ERROR.value, "flaky"
    state = record.get("status")
    if state == "passed":
        notes = record.get("annotations")
        asserted = any(
            isinstance(note, dict) and note.get("type") == ASSERTED
            for note in (notes if isinstance(notes, list) else [])
        )
        if asserted:
            return ResultStatus.PASS.value, None
        return ResultStatus.ERROR.value, "assertion_not_confirmed"
    message = record.get("error_message")
    if state == "failed":
        if isinstance(message, str) and _ASSERT_FAILED.match(message):
            return ResultStatus.FAIL.value, "assertion_failed"
        if isinstance(message, str) and "AUTOAT_TARGET_UNRESOLVED" in message:
            return ResultStatus.ERROR.value, "target_unresolved"
        return ResultStatus.ERROR.value, "test_failed"
    return ResultStatus.ERROR.value, f"test_{state}" if isinstance(state, str) else "test_unknown"


def cancel_queued(
    runs: RunRepository, outbox: OutboxEventRepository, audits: AuditEventRepository,
    tenant_id: str, run: "RunView | None",
) -> None:
    """Cancel a run that is still `queued` once the checklist stopped waiting for it, so the worker
    never sends its requests to the target after the verdict was closed. A run that already started
    is left to the worker's own cap."""
    if run is None or run.status != RunLifecycleStatus.QUEUED.value:
        return
    try:
        CancelRun(runs, outbox, audits).execute(
            tenant_id, run.run_id, f"checklist-overdue:{run.run_id}"
        )
    except (RunNotFoundError, RunStateError):
        pass  # finished or gone between the read and the cancel


def read_run(
    names: Sequence[str], run: "RunView | None", *, now: datetime, deadline_seconds: int
) -> dict[str, tuple[str, str | None, dict[str, object] | None]] | None:
    """`{test name: (status, code, report record)}` once the run is over or late; None while it is
    still within its deadline."""
    if run is None:
        return None
    if run.status not in {status.value for status in TERMINAL_STATUSES}:
        if now - run.created_at <= timedelta(seconds=deadline_seconds):
            return None
        return {name: (ResultStatus.ERROR.value, "run_timeout", None) for name in names}
    if run.status in _RUN_FAILED or not isinstance(run.result, dict):
        code = f"run_{run.status}" if run.status in _RUN_FAILED else "no_result"
        return {name: (ResultStatus.ERROR.value, code, None) for name in names}
    metadata = run.result.get("runner_metadata")
    tests = metadata.get("tests") if isinstance(metadata, dict) else None
    if not isinstance(tests, list):
        return {name: (ResultStatus.ERROR.value, "tests_missing", None) for name in names}
    if isinstance(metadata, dict) and metadata.get("tests_truncated"):
        return {name: (ResultStatus.ERROR.value, "tests_truncated", None) for name in names}
    found: dict[str, list[dict[str, object]]] = defaultdict(list)
    for test in tests:
        if isinstance(test, dict):
            found[str(test.get("title"))].append(test)
    out = {}
    for name in names:
        status, code = classify_test(found.get(name, []))
        records = found.get(name, [])
        out[name] = (status, code, records[0] if len(records) == 1 else None)
    return out


def unresolved_rows(rows: Sequence["ChecklistRowModel"]) -> list[int]:
    """`check` rows with a renderer whose resolve count is not 1 at a viewport that will run.

    `attribute_literal` is exempt: an id that is not on the page is a real `fail` of the page.
    A row with several targets also needs one recorded match per target.
    """
    found = []
    for row in rows:
        plan = row.plan or {}
        kind = plan.get("check_kind")
        renderer = CHECK_RENDERERS.get(kind) if isinstance(kind, str) else None
        if plan.get("row_class") != "check" or renderer is None or kind == "attribute_literal":
            continue
        resolve = row.resolve if isinstance(row.resolve, dict) else {}
        for viewport in VIEWPORTS:
            if renderer.desktop_only and viewport == "mobile":
                continue
            entry = resolve.get(viewport)
            count = entry.get("count") if isinstance(entry, dict) else None
            targets = plan.get("targets")
            parts = entry.get("parts") if isinstance(entry, dict) else None
            all_matched = not targets or (isinstance(parts, list) and len(parts) == len(targets))
            if type(count) is not int or count != 1 or not all_matched:
                found.append(row.row_no)
                break
    return found


def _attempt_key(approval_id: UUID, lot: str, attempt: int) -> str:
    return f"checklist-run:{approval_id}:{lot}:{attempt}"


def _lot(batch: Batch) -> str:
    return f"{batch.batch_no}-{batch.viewport}"


# -- the use case ------------------------------------------------------------------------------


class ChecklistExecutions:
    def __init__(
        self,
        repository: "SqlAlchemyChecklistRepository",
        runs: RunRepository,
        outbox: OutboxEventRepository,
        audits: AuditEventRepository,
        settings: Settings,
        correlation_id: UUID,
    ) -> None:
        self._repository = repository
        self._runs = runs
        self._outbox = outbox
        self._audits = audits
        self._settings = settings
        self._correlation_id = correlation_id

    # -- decision --------------------------------------------------------------------------------

    def decide(
        self, *, tenant_id: str, principal: Principal, checklist_id: UUID, approved: bool,
        reason: str | None, plan_hash: str, accept_unresolved: Sequence[int] = (),
    ) -> Decision:
        """Record an immutable decision for `plan_hash`; the checks run in the order of the plan."""
        checklist, actor = self._locked(
            tenant_id, principal, checklist_id, Permission.DECIDE_PROPOSAL
        )
        rows = self._repository.list_rows(tenant_id, checklist.id)
        if self._settings.checklist_require_second_approver and actor.subject in self._authors(
            tenant_id, checklist, rows
        ):
            raise ChecklistConflict("reviewer_is_author")
        digest = self._plan_hash(checklist, rows)
        if plan_hash != digest:
            raise ChecklistConflict("plan_changed")
        state = ChecklistState(checklist.state)
        if approved:
            earlier = self._repository.approved_for_hash(tenant_id, checklist.id, digest)
            if earlier is not None:
                if state is ChecklistState.RESOLVED and checklist.resolved_plan_hash == digest:
                    # Edited away and back to the approved plan: the old approval applies again,
                    # so the gate reopens (otherwise `POST /runs` is refused for good).
                    transition(state, ChecklistState.APPROVED)
                    self._repository.set_state(checklist, ChecklistState.APPROVED.value)
                    self._audit(actor, "checklist.approved:replayed", checklist.id)
                return self._decision(earlier, replayed=True)
            if state is not ChecklistState.RESOLVED or checklist.resolved_plan_hash != digest:
                raise ChecklistConflict("resolve_stale")
            missing = unresolved_rows(rows)
            accepted = sorted(set(accept_unresolved))
            foreign = [number for number in accepted if number not in missing]
            if foreign:
                raise AcceptRejected(foreign)
            blocked = [number for number in missing if number not in accepted]
            if blocked:
                raise UnresolvedRows(blocked)
        elif accept_unresolved:
            raise AcceptRejected(sorted(set(accept_unresolved)))
        elif state is ChecklistState.RUNNING:
            raise ChecklistConflict("checklist_running")
        elif state not in (ChecklistState.ANALYZED, ChecklistState.RESOLVED):
            raise ChecklistConflict("invalid_transition", current=state.value)
        decision = self._repository.add_approval(
            tenant_id=tenant_id, checklist_id=checklist.id, plan_hash=digest, approved=approved,
            decided_by=actor.subject, reason=reason,
            plan_snapshot=(
                self._snapshot(tenant_id, checklist, rows, digest, accepted) if approved else None
            ),
        )
        if approved:
            transition(state, ChecklistState.APPROVED)
            self._repository.set_state(checklist, ChecklistState.APPROVED.value)
        action = "checklist.approved" if approved else "checklist.rejected"
        if approved and accepted:
            # The full list is in the approval's snapshot; the audit keeps its size and a digest.
            listed = hashlib.sha256(json.dumps(accepted).encode()).hexdigest()[:12]
            action += f":accept_unresolved={len(accepted)}:{listed}"
        self._audit(actor, action, checklist.id)
        return self._decision(decision, replayed=False)

    def _snapshot(
        self, tenant_id: str, checklist: "ChecklistModel", rows: Sequence["ChecklistRowModel"],
        digest: str, accepted: list[int],
    ) -> dict[str, object]:
        """Everything needed to render the approved plan again without calling the model."""
        analyses = self._repository.list_analyses(tenant_id, checklist.id)
        last = analyses[-1] if analyses else None
        sha = self._settings.git_sha
        return {
            "plan_hash": digest, "target_url": checklist.target_url,
            "column_map": checklist.column_map, "renderer_version": RENDERER_VERSION,
            "rows": [
                {"row_no": row.row_no, "area": row.area, "plan_source": row.plan_source,
                 "plan": row.plan}
                for row in rows
            ],
            "analysis": None if last is None else {
                "provider": last.provider, "model": last.model,
                "prompt_version": last.prompt_version,
            },
            "git_sha": sha or None,
            "git_sha_missing_reason": None if sha else "GIT_SHA is not set for the control plane",
            "accept_unresolved": accepted,
        }

    # -- run -------------------------------------------------------------------------------------

    def start_runs(
        self, *, tenant_id: str, principal: Principal, checklist_id: UUID, idempotency_key: str,
        only_failed_batches: bool = False,
    ) -> RunStart:
        """Create the scoring runs of the approved plan. Every batch is created at once."""
        checklist, actor = self._locked(tenant_id, principal, checklist_id, Permission.CREATE_RUN)
        rows = self._repository.list_rows(tenant_id, checklist.id)
        digest = self._plan_hash(checklist, rows)
        approval = self._repository.approved_for_hash(tenant_id, checklist.id, digest)
        if approval is None:
            raise ChecklistConflict("plan_changed")
        if any((row.plan or {}).get("row_class") == "agent" for row in rows):
            require(actor, Permission.SUBMIT_GENERATION)
        marker = (
            f"checklist.run.requested:{str(approval.id)[:8]}:{self._key_digest(idempotency_key)}"
        )
        if self._repository.audit_exists(tenant_id, checklist.id, marker):
            return self._replay(tenant_id, checklist, approval)
        state = ChecklistState(checklist.state)
        if state is ChecklistState.RUNNING:
            raise ChecklistConflict("checklist_running")
        if state not in (ChecklistState.APPROVED, ChecklistState.DONE):
            raise ChecklistConflict("plan_changed")
        project_id = self._repository.project_of(tenant_id, checklist.upload_id)
        origins = self._repository.allowed_origins(tenant_id, project_id) if project_id else None
        try:
            origin = origin_for_url(checklist.target_url)
        except ValueError:
            raise ChecklistConflict("target_origin_not_allowed") from None
        if not origins or ("*" not in origins and origin not in origins):
            raise ChecklistConflict("target_origin_not_allowed")
        rendering = render_checklist(
            [
                RenderRow(row.row_no, row.area, RowPlan.model_validate(row.plan))
                for row in rows if row.plan is not None
            ],
            checklist.target_url, "score",
        )
        cells = self._repository.results_of(tenant_id, approval.id)
        batches = list(rendering.batches)
        if only_failed_batches:
            retry = {
                cell.test_name for cell in cells
                if cell.status == ResultStatus.ERROR.value and cell.test_name
            }
            batches = [batch for batch in batches if retry & set(batch.tests)]
            agent_row_ids = {
                row.id for row in rows if (row.plan or {}).get("row_class") == "agent"
            }
            agent_failed = any(  # an agent row has no batch: its failed session is resent
                cell.row_id in agent_row_ids and cell.status == ResultStatus.ERROR.value
                for cell in cells
            )
            if not batches and not agent_failed:
                raise ChecklistConflict("no_failed_batches")
        existing = {(cell.row_id, cell.viewport): cell for cell in cells}
        planned = self._planned_cells(rows, rendering.unrendered, rendering.mobile_na)
        run_ids = [
            self._create_run(tenant_id, checklist, project_id, approval, batch, origins)
            for batch in batches
        ]
        runs_by_test = {
            test: run_id for batch, run_id in zip(batches, run_ids, strict=True)
            for test in batch.tests
        }
        for row in rows:
            for viewport, (status, test_name, detail) in planned[row.row_no].items():
                if only_failed_batches and test_name not in runs_by_test:
                    continue  # a batch that was not re-run keeps its cell
                self._repository.upsert_result(
                    existing.get((row.id, viewport)), tenant_id=tenant_id,
                    checklist_id=checklist.id, approval_id=approval.id, row_id=row.id,
                    viewport=viewport, status=status, run_id=runs_by_test.get(test_name or ""),
                    test_name=test_name, detail={"renderer_version": RENDERER_VERSION, **detail},
                )
        self._audit(actor, marker, checklist.id)
        for step in AFTER_APPROVAL_STEPS:
            step(checklist.id, approval.id, principal)
        transition(state, ChecklistState.RUNNING)  # approved or done -> running
        self._repository.set_state(checklist, ChecklistState.RUNNING.value)
        return RunStart(
            ChecklistState.RUNNING.value, approval.id, [str(r) for r in run_ids], len(batches),
            replayed=False,
        )

    # -- results ---------------------------------------------------------------------------------

    def results(
        self, *, tenant_id: str, principal: Principal, checklist_id: UUID
    ) -> Results:
        """Project the finished runs onto the cells (idempotent), then return the matrix."""
        found = self._repository.get_checklist(tenant_id, checklist_id)
        project_id = (
            None if found is None else self._repository.project_of(tenant_id, found.upload_id)
        )
        if found is None or project_id is None:
            raise AuthorizationError(_NOT_FOUND)
        require(actor_for_tenant(principal, tenant_id, project_id), Permission.READ)
        checklist = self._repository.lock_checklist(tenant_id, checklist_id)
        if checklist is None:
            raise AuthorizationError(_NOT_FOUND)
        approval = self._repository.latest_run_approval(tenant_id, checklist.id)
        if approval is None:
            raise ChecklistConflict("no_results")
        self._project(tenant_id, checklist, approval)
        for step in PROJECTION_STEPS:
            step(checklist.id, approval.id, principal)
        rows = self._repository.list_rows(tenant_id, checklist.id)
        cells = self._repository.results_of(tenant_id, approval.id)
        done = self._runs_done(cells)
        try:
            current = self._plan_hash(checklist, rows) == approval.plan_hash
        except ChecklistConflict:
            current = False
        if (
            checklist.state == ChecklistState.RUNNING.value and current
            and done[0] == done[1]
            and not any(c.status == ResultStatus.NOT_RUN.value and c.run_id for c in cells)
        ):
            transition(ChecklistState.RUNNING, ChecklistState.DONE)
            self._repository.set_state(checklist, ChecklistState.DONE.value)
        return self._matrix(checklist, approval, rows, cells, current, done)

    def _project(
        self, tenant_id: str, checklist: "ChecklistModel", approval: "ChecklistApprovalModel"
    ) -> None:
        cells = [
            cell for cell in self._repository.results_of(tenant_id, approval.id)
            if cell.run_id is not None and cell.test_name
            and cell.status == ResultStatus.NOT_RUN.value
        ]
        by_run: dict[UUID, list[ChecklistResultModel]] = defaultdict(list)
        for cell in cells:
            by_run[cell.run_id].append(cell)  # type: ignore[index]
        runs = self._repository.run_views(tenant_id, list(by_run))
        artifacts = self._repository.screenshot_artifacts(tenant_id, list(by_run))
        now = datetime.now(UTC)
        # The deadline grows with the runs queued behind the worker slots, and must not shrink as
        # they finish: it counts every run of the approval, not only the pending ones.
        total = len({c.run_id for c in self._repository.results_of(tenant_id, approval.id)
                     if c.run_id is not None})
        deadline = self._settings.checklist_deadline_seconds(total)
        for run_id, members in by_run.items():
            names = [str(cell.test_name) for cell in members]
            read = read_run(names, runs.get(run_id), now=now, deadline_seconds=deadline)
            if read is None:
                continue
            cancel_queued(self._runs, self._outbox, self._audits, tenant_id, runs.get(run_id))
            for cell in members:
                status, code, record = read[str(cell.test_name)]
                detail: dict[str, object] = {
                    **cell.detail, "code": code,
                    "artifact_id": self._artifact_id(record, artifacts.get(run_id, [])),
                }
                if status == ResultStatus.FAIL.value and record is not None:
                    message = record.get("error_message")
                    detail["message"] = message[:300] if isinstance(message, str) else None
                self._repository.set_result(cell, status, detail)

    @staticmethod
    def _artifact_id(
        record: dict[str, object] | None, artifacts: list[tuple[UUID, str, str]]
    ) -> str | None:
        if record is None:
            return None
        attachments = record.get("attachments")
        kinds = {
            item.get("kind") for item in (attachments if isinstance(attachments, list) else [])
            if isinstance(item, dict)
        }
        for artifact_id, kind, uri in artifacts:
            if kind in kinds and uri.lower().endswith(".png"):
                return str(artifact_id)
        return None

    @staticmethod
    def _runs_done(cells: Sequence[ChecklistResultModel]) -> tuple[int, int]:
        runs: dict[UUID, bool] = {}
        for cell in cells:
            if cell.run_id is None:
                continue
            runs[cell.run_id] = runs.get(cell.run_id, True) and cell.status != "not_run"
        return sum(runs.values()), len(runs)

    def _matrix(
        self, checklist: "ChecklistModel", approval: "ChecklistApprovalModel",
        rows: Sequence["ChecklistRowModel"], cells: Sequence[ChecklistResultModel],
        current: bool, done: tuple[int, int],
    ) -> Results:
        by_row: dict[UUID, dict[str, dict[str, object]]] = defaultdict(dict)
        counts: dict[str, int] = defaultdict(int)
        for cell in cells:
            counts[cell.status] += 1
            by_row[cell.row_id][cell.viewport] = {
                "status": cell.status,
                "run_id": None if cell.run_id is None else str(cell.run_id),
                "test_name": cell.test_name,
                "session_id": None if cell.session_id is None else str(cell.session_id),
                "artifact_id": cell.detail.get("artifact_id"),
                "detail": cell.detail,
            }
        matrix = [
            MatrixRow(
                row.row_no, str((row.plan or {}).get("row_class")),
                (row.plan or {}).get("check_kind"), by_row[row.id],  # type: ignore[arg-type]
            )
            for row in rows if row.id in by_row
        ]
        return Results(
            checklist.state, approval.id, approval.plan_hash, current, done[1], done[0],
            dict(counts), matrix,
        )

    # -- helpers ---------------------------------------------------------------------------------

    def _planned_cells(
        self, rows: Sequence["ChecklistRowModel"], unrendered: dict[int, str],
        mobile_na: frozenset[int],
    ) -> dict[int, dict[str, tuple[str, str | None, dict[str, object]]]]:
        """Initial `(status, test name, detail)` of every cell; tests are `not_run` until read."""
        planned: dict[int, dict[str, tuple[str, str | None, dict[str, object]]]] = {}
        for row in rows:
            plan = row.plan or {}
            row_class = plan.get("row_class")
            cells: dict[str, tuple[str, str | None, dict[str, object]]] = {}
            for viewport in VIEWPORTS:
                name = f"r{row.row_no}@{viewport}"
                if row_class == "check" and row.row_no in unrendered:
                    reason = unrendered[row.row_no]
                    if reason == "kind_not_supported":
                        cells[viewport] = ("manual", None, {"code": reason})
                    else:
                        cells[viewport] = ("error", None, {"code": reason})
                elif row_class == "check":
                    if viewport == "mobile" and row.row_no in mobile_na:
                        cells[viewport] = ("na", None, {"code": "hover_on_mobile"})
                    else:
                        cells[viewport] = ("not_run", name, {})
                elif row_class == "agent":
                    if viewport == "desktop":
                        cells[viewport] = ("not_run", None, {"code": "agent_rows_not_enabled"})
                    else:
                        cells[viewport] = ("manual", None, {"code": "agent_desktop_only"})
                elif plan.get("manual_reason") == "no_question":
                    # a heading or a note: nothing to check, so nothing is left to do by hand
                    cells[viewport] = ("na", None, {"code": "no_question"})
                else:
                    cells[viewport] = ("manual", None, {"code": "manual_row"})
            planned[row.row_no] = cells
        return planned

    def _create_run(
        self, tenant_id: str, checklist: "ChecklistModel", project_id: UUID | None,
        approval: "ChecklistApprovalModel", batch: Batch, origins: list[str],
    ) -> UUID:
        lot = _lot(batch)
        attempt = 1
        while self._repository.run_by_key(
            tenant_id, _attempt_key(approval.id, lot, attempt)
        ) is not None:
            attempt += 1
        source_hash = sha256_text(batch.source)
        runner_config = {
            "mode": "playwright_test_source", "playwright_test_source": batch.source,
            "source_hash": source_hash, "allowed_origins": origins,
        }
        try:
            PlaywrightTestSourceMode.model_validate(runner_config)
        except ValidationError:
            raise ChecklistConflict("source_rejected") from None
        test_case_id = f"checklist-{checklist.id}-score-{str(approval.id)[:8]}-{lot}-{attempt}"
        self._repository.add_test_case(TestCaseModel(
            id=test_case_id, tenant_id=tenant_id, project_id=project_id, target_type="web_ui",
            revision=source_hash,
            specification={
                "purpose": PURPOSE, "checklist_id": str(checklist.id),
                "approval_id": str(approval.id), "plan_hash": approval.plan_hash,
                "batch_no": batch.batch_no, "viewport": batch.viewport, "attempt": attempt,
                "playwright_test_source": batch.source, "source_hash": source_hash,
            },
            name=f"Checklist score {lot} #{attempt}",
        ))
        run = CreateRun(self._runs, self._outbox, self._audits).execute(CreateRunCommand(
            tenant_id=tenant_id, project_id=project_id, test_case_id=test_case_id,  # type: ignore[arg-type]
            revision=source_hash, correlation_id=self._correlation_id,
            idempotency_key=_attempt_key(approval.id, lot, attempt),
            target_type=TargetType.WEB_UI, target_url=checklist.target_url,
            runner_config=runner_config, artifact_policy=_ARTIFACTS,
        ))
        return run.id

    def _replay(
        self, tenant_id: str, checklist: "ChecklistModel", approval: "ChecklistApprovalModel"
    ) -> RunStart:
        cells = self._repository.results_of(tenant_id, approval.id)
        run_ids = sorted({str(cell.run_id) for cell in cells if cell.run_id is not None})
        return RunStart(checklist.state, approval.id, run_ids, 0, replayed=True)

    def _authors(
        self, tenant_id: str, checklist: "ChecklistModel", rows: Sequence["ChecklistRowModel"]
    ) -> set[str]:
        return checklist_authors(self._repository, tenant_id, checklist, rows)

    @staticmethod
    def _key_digest(key: str) -> str:
        return hashlib.sha256(key.encode()).hexdigest()[:24]

    @staticmethod
    def _decision(model: "ChecklistApprovalModel", *, replayed: bool) -> Decision:
        return Decision(
            model.id, model.checklist_id, model.plan_hash, model.approved, model.decided_by,
            model.reason, model.created_at, replayed,
        )

    def _plan_hash(self, checklist: "ChecklistModel", rows: Sequence["ChecklistRowModel"]) -> str:
        try:
            return checklist_plan_hash(checklist, rows)
        except ValueError:
            raise ChecklistConflict("not_analyzed") from None

    def _locked(
        self, tenant_id: str, principal: Principal, checklist_id: UUID, permission: Permission
    ) -> tuple["ChecklistModel", Actor]:
        found = self._repository.get_checklist(tenant_id, checklist_id)
        project_id = (
            None if found is None else self._repository.project_of(tenant_id, found.upload_id)
        )
        if found is None or project_id is None:
            raise AuthorizationError(_NOT_FOUND)
        actor = actor_for_tenant(principal, tenant_id, project_id)
        require(actor, permission)
        locked = self._repository.lock_checklist(tenant_id, checklist_id)
        if locked is None:
            raise AuthorizationError(_NOT_FOUND)
        return locked, actor

    def _audit(self, actor: Actor, action: str, entity_id: UUID) -> None:
        self._audits.append(
            AuditEvent(
                id=uuid4(), tenant_id=actor.tenant_id, actor=actor.subject, action=action,
                entity_type="checklist", entity_id=entity_id,
                correlation_id=self._correlation_id,
            )
        )
