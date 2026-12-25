"""Read-only "resolve" runs: show the reviewer which element each described target matched.

`request` renders one resolve spec per (area batch, viewport) from the stored plans and creates a
run for each through `CreateRun`; nothing here can assert or write a result. `status` projects the
finished runs back onto `checklist_rows.resolve` when it is read (idempotent), and moves the
checklist to `resolved` once every run has been read for the current plan hash.

A resolve spec records one `AUTOAT_RESOLVE` annotation per test (inline attachments are not kept by
the worker, annotations are: `runner_metadata.tests[].annotations`). A test that has none, a run
that errored, or a run past `checklist_run_deadline_seconds` is `resolve_missing`.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from auto_at.contracts.checklist import ChecklistState
from auto_at.contracts.checklist_analysis import MAX_TARGETS, RowPlan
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
from domain.runs import TERMINAL_STATUSES, AuditEvent, RunLifecycleStatus
from infrastructure.persistence.models import TestCaseModel
from pydantic import ValidationError

from application.checklist_analysis import (
    checklist_plan_hash,
    from_scan,
    mapped_documents,
    stored_page_map,
)
from application.checklist_execution import cancel_queued
from application.checklist_renderer import (
    VIEWPORTS,
    Batch,
    Rendering,
    RenderRow,
    render_checklist,
)
from application.runs import CHECKLIST_RESOLVE_PURPOSE, CreateRun, CreateRunCommand

if TYPE_CHECKING:
    from infrastructure.persistence.checklist_repository import (
        RunView,
        SqlAlchemyChecklistRepository,
    )
    from infrastructure.persistence.models import ChecklistModel, ChecklistRowModel

PURPOSE = CHECKLIST_RESOLVE_PURPOSE
ANNOTATION = "AUTOAT_RESOLVE"
REQUEST_LIMIT = 20
_NOT_FOUND = "resource not found"
_NO_ARTIFACTS = ArtifactPolicy(
    trace_on_failure=False, video_on_failure=False, screenshot_on_failure=False,
    trace_on_success=False, video_on_success=False, screenshot_on_success=False, retain_days=7,
)
_FAILED = frozenset({
    RunLifecycleStatus.ERRORED.value, RunLifecycleStatus.CANCELLED.value,
    RunLifecycleStatus.SKIPPED.value,
})


@dataclass(frozen=True)
class ResolveStatus:
    state: str  # none (no run for this plan) / running / completed
    checklist_state: str
    failure_reason: str | None
    resolved_plan_hash: str | None
    run_ids: list[str]
    batches_total: int
    batches_done: int


def missing() -> dict[str, object]:
    return {"count": None, "reason": "resolve_missing"}


def _match(data: object) -> dict[str, object] | None:
    """The four fields of one recorded match, or None when the count is not usable."""
    count = data.get("count") if isinstance(data, dict) else None
    if not isinstance(data, dict) or type(count) is not int or count < 0:
        return None

    def text(key: str, limit: int) -> str | None:
        value = data.get(key)
        return value[:limit] if isinstance(value, str) else None

    return {
        "count": count, "tag": text("tag", 40), "name": text("name", 120),
        "html_excerpt": text("html_excerpt", 300),
    }


def _entry(record: object) -> dict[str, object]:
    """One test's recorded match, or `resolve_missing` when the annotation is not usable."""
    try:
        data = json.loads(record) if isinstance(record, str) else None
    except ValueError:
        data = None
    entry = _match(data)
    if entry is None or not isinstance(data, dict):
        return missing()
    parts = data.get("parts")  # a row with several targets: one match each, in plan order
    if isinstance(parts, list):
        matches = [match for part in parts[:MAX_TARGETS] if (match := _match(part)) is not None]
        if not matches or len(matches) != len(parts):
            return missing()
        # The row's own count is read from the parts, not trusted from the record: it is 1 only
        # when every target matched exactly one element.
        shown = next((match for match in matches if match["count"] != 1), matches[0])
        entry = {**shown, "parts": matches}
    requests = data.get("requests")  # `network_state`: same-origin API URLs seen while loading
    if isinstance(requests, list):
        entry["requests"] = [
            item[:300] for item in requests[:REQUEST_LIMIT] if isinstance(item, str)
        ]
    return entry


def read_batch(
    batch: Batch, run: "RunView | None", *, now: datetime, deadline_seconds: int
) -> dict[str, dict[str, object]] | None:
    """`{test name: resolve entry}` once the run is over (or too late), None while it is pending."""
    if run is None:
        return None
    if run.status not in {status.value for status in TERMINAL_STATUSES}:
        if now - run.created_at <= timedelta(seconds=deadline_seconds):
            return None
        return {name: missing() for name in batch.tests}
    if run.status in _FAILED or not isinstance(run.result, dict):
        return {name: missing() for name in batch.tests}
    metadata = run.result.get("runner_metadata")
    tests = metadata.get("tests") if isinstance(metadata, dict) else None
    found: dict[str, list[dict[str, object]]] = {}
    for test in tests if isinstance(tests, list) else []:
        if isinstance(test, dict):
            found.setdefault(str(test.get("title")), []).append(test)
    entries: dict[str, dict[str, object]] = {}
    for name in batch.tests:
        records = found.get(name, [])
        annotations = records[0].get("annotations") if len(records) == 1 else None
        notes = [
            note.get("description")
            for note in (annotations if isinstance(annotations, list) else [])
            if isinstance(note, dict) and note.get("type") == ANNOTATION
        ]
        entries[name] = _entry(notes[0]) if len(notes) == 1 else missing()
    return entries


def row_resolve(
    row_no: int, rendering: Rendering, entries: dict[str, dict[str, object]]
) -> dict[str, object] | None:
    """The `resolve` document of one check row, or None until all its batches have been read."""
    reason = rendering.unrendered.get(row_no)
    if reason is not None:
        return {viewport: {"count": None, "reason": reason} for viewport in VIEWPORTS}
    document: dict[str, object] = {}
    for viewport in VIEWPORTS:
        name = f"r{row_no}@{viewport}"
        if name in entries:
            document[viewport] = entries[name]
        elif viewport == "mobile" and row_no in rendering.mobile_na:
            document[viewport] = {"count": None, "reason": "not_applicable"}
        else:
            return None
    return document


class ChecklistResolves:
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

    # -- request ---------------------------------------------------------------------------------

    def request(
        self, *, tenant_id: str, principal: Principal, checklist_id: UUID
    ) -> ResolveStatus:
        """Create the resolve runs for the stored plan; the same plan again creates nothing new."""
        checklist, actor = self._writable(tenant_id, principal, checklist_id)
        state = ChecklistState(checklist.state)
        if state in (ChecklistState.PARSED, ChecklistState.ANALYZING):
            raise ChecklistConflict("not_analyzed")
        rows = self._repository.list_rows(tenant_id, checklist.id)
        digest = self._plan_hash(checklist, rows)
        if state is not ChecklistState.ANALYZED:
            if checklist.resolved_plan_hash == digest:
                return self._project(tenant_id, checklist, rows, digest)  # already resolved
            raise ChecklistConflict("resolve_stale")
        project_id = self._repository.project_of(tenant_id, checklist.upload_id)
        origins = self._repository.allowed_origins(tenant_id, project_id) if project_id else None
        try:
            origin = origin_for_url(checklist.target_url)
        except ValueError:
            raise ChecklistConflict("target_origin_not_allowed") from None
        if not origins or ("*" not in origins and origin not in origins):
            raise ChecklistConflict("target_origin_not_allowed")
        rendering = self._render(checklist, rows)
        created = 0
        for batch in rendering.batches:
            created += self._create_run(
                tenant_id, checklist, project_id, batch, digest, origins
            )
        self._audit(
            actor, f"checklist.resolve.requested:{len(rendering.batches)}:{created}",
            "checklist", checklist.id,
        )
        return self._project(tenant_id, checklist, rows, digest, requested=True)

    # -- status ----------------------------------------------------------------------------------

    def status(
        self, *, tenant_id: str, principal: Principal, checklist_id: UUID
    ) -> ResolveStatus:
        """Read the runs back onto the rows. Writes only what the finished runs say; repeatable."""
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
        rows = self._repository.list_rows(tenant_id, checklist.id)
        if ChecklistState(checklist.state) in (ChecklistState.PARSED, ChecklistState.ANALYZING):
            return self._status(checklist, "none", [], 0, 0)
        try:
            digest = self._plan_hash(checklist, rows)
        except ChecklistConflict:
            return self._status(checklist, "none", [], 0, 0)
        return self._project(tenant_id, checklist, rows, digest)

    # -- helpers ---------------------------------------------------------------------------------

    def _plan_hash(self, checklist: "ChecklistModel", rows: Sequence["ChecklistRowModel"]) -> str:
        try:
            return checklist_plan_hash(checklist, rows)
        except ValueError:
            raise ChecklistConflict("not_analyzed") from None

    def _render(
        self, checklist: "ChecklistModel", rows: Sequence["ChecklistRowModel"],
        found: dict[int, dict[str, object]] | None = None,
    ) -> Rendering:
        """The resolve specs of the rows the page map has not found: a row the map still says
        is found (`found`, from `mapped_documents`) is left out, so the run only holds the rest."""
        found = mapped_documents(rows, stored_page_map(checklist)) if found is None else found
        return render_checklist(
            [
                RenderRow(row.row_no, row.area, RowPlan.model_validate(row.plan))
                for row in rows if row.plan is not None and row.row_no not in found
            ],
            checklist.target_url, "resolve",
        )

    @staticmethod
    def _key(checklist: "ChecklistModel", digest: str, batch: Batch) -> str:
        return f"checklist-resolve:{checklist.id}:{digest}:{batch.batch_no}:{batch.viewport}"

    @staticmethod
    def _test_case_id(checklist: "ChecklistModel", digest: str, batch: Batch) -> str:
        return (
            f"checklist-{checklist.id}-resolve-{digest[:8]}-{batch.batch_no}-{batch.viewport}"
        )

    def _create_run(
        self, tenant_id: str, checklist: "ChecklistModel", project_id: UUID | None,
        batch: Batch, digest: str, origins: list[str],
    ) -> int:
        """Create the test case and run of one batch; 0 when the run exists already."""
        key = self._key(checklist, digest, batch)
        if self._repository.run_by_key(tenant_id, key) is not None:
            return 0
        source_hash = sha256_text(batch.source)
        runner_config = {
            "mode": "playwright_test_source", "playwright_test_source": batch.source,
            "source_hash": source_hash, "allowed_origins": origins,
        }
        try:
            PlaywrightTestSourceMode.model_validate(runner_config)
        except ValidationError:
            raise ChecklistConflict("source_rejected") from None
        test_case_id = self._test_case_id(checklist, digest, batch)
        if self._repository.get_test_case(test_case_id) is None:
            self._repository.add_test_case(TestCaseModel(
                id=test_case_id, tenant_id=tenant_id, project_id=project_id,
                target_type="web_ui", revision=source_hash,
                specification={
                    "purpose": PURPOSE, "checklist_id": str(checklist.id), "plan_hash": digest,
                    "batch_no": batch.batch_no, "viewport": batch.viewport,
                    "playwright_test_source": batch.source, "source_hash": source_hash,
                },
                name=f"Checklist resolve {batch.batch_no} {batch.viewport}",
            ))
        CreateRun(self._runs, self._outbox, self._audits).execute(CreateRunCommand(
            tenant_id=tenant_id, project_id=project_id, test_case_id=test_case_id,
            revision=source_hash, correlation_id=self._correlation_id, idempotency_key=key,
            target_type=TargetType.WEB_UI, target_url=checklist.target_url,
            runner_config=runner_config, artifact_policy=_NO_ARTIFACTS,
        ))
        return 1

    def _project(
        self, tenant_id: str, checklist: "ChecklistModel", rows: Sequence["ChecklistRowModel"],
        digest: str, *, requested: bool = False,
    ) -> ResolveStatus:
        found = mapped_documents(rows, stored_page_map(checklist))
        rendering = self._render(checklist, rows, found)
        now = datetime.now(UTC)
        entries: dict[str, dict[str, object]] = {}
        run_ids: list[str] = []
        done = 0
        total = len(rendering.batches)
        deadline = self._settings.checklist_deadline_seconds(total)  # counts the queue behind it
        for batch in rendering.batches:
            run = self._repository.run_by_key(tenant_id, self._key(checklist, digest, batch))
            if run is not None:
                run_ids.append(str(run.run_id))
            read = read_batch(batch, run, now=now, deadline_seconds=deadline)
            if read is not None:
                entries.update(read)
                done += 1
                cancel_queued(self._runs, self._outbox, self._audits, tenant_id, run)
        for row in rows:
            if row.plan is None or row.plan.get("row_class") != "check":
                self._repository.set_row_resolve(row, None)  # no longer a check row
                continue
            # A row the map found keeps the map's document: a run never writes over it.
            document = found.get(row.row_no) or row_resolve(row.row_no, rendering, entries)
            if document is not None:
                self._repository.set_row_resolve(row, document)
            elif from_scan(row.resolve):
                self._repository.set_row_resolve(row, None)  # the row drifted from the map
        state = ChecklistState(checklist.state)
        if state is ChecklistState.ANALYZED and done == total and (run_ids or requested):
            transition(state, ChecklistState.RESOLVED)
            self._repository.mark_resolved(checklist, digest)
        if checklist.state != ChecklistState.ANALYZED.value:
            return self._status(checklist, "completed", run_ids, total, total)
        if not run_ids:
            return self._status(checklist, "none", [], total, 0)
        return self._status(checklist, "running", run_ids, total, done)

    @staticmethod
    def _status(
        checklist: "ChecklistModel", state: str, run_ids: list[str], total: int, done: int
    ) -> ResolveStatus:
        return ResolveStatus(
            state, checklist.state, checklist.failure_reason, checklist.resolved_plan_hash,
            run_ids, total, done,
        )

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
        locked = self._repository.lock_checklist(tenant_id, checklist_id)
        if locked is None:
            raise AuthorizationError(_NOT_FOUND)
        return locked, actor

    def _audit(self, actor: Actor, action: str, entity_type: str, entity_id: UUID) -> None:
        self._audits.append(
            AuditEvent(
                id=uuid4(), tenant_id=actor.tenant_id, actor=actor.subject, action=action,
                entity_type=entity_type, entity_id=entity_id,
                correlation_id=self._correlation_id,
            )
        )
