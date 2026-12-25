"""Scan the target page once when a checklist is planned, so the model can name real elements.

`request_page_run` creates one read-only run next to the analysis batches: a fixed spec
(`checklist_scan.render_scan_spec`) that opens the target address at a desktop and a mobile
viewport and notes what is on the page: the accessibility outline of decision D20 (`AUTOAT_PAGE`,
desktop) and the scan of elements and requests (`AUTOAT_SCAN`, both). Nothing from the checklist
reaches that spec except the address, and it clicks, types and asserts nothing. `read_page` turns
the finished run into the outline that goes to the model and into the page map (`checklist_map`),
or says there is none; planning then goes on from the checklist text alone. The page is never a
reason for planning to fail.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from agents.checklist.analyzer import PAGE_BYTES
from auto_at.contracts.execution import TargetType, sha256_text
from auto_at.contracts.generation import origin_for_url
from config import Settings
from domain.ports import AuditEventRepository, OutboxEventRepository, RunRepository
from domain.runs import TERMINAL_STATUSES, RunLifecycleStatus
from infrastructure.persistence.models import TestCaseModel
from pydantic import ValidationError

from application.checklist_map import PageMap, merge_viewports
from application.checklist_scan import (
    PAGE_NOTE,
    SCAN_ARTIFACT_POLICY,
    SCAN_LIMITS,
    TEST_NAMES,
    ScanState,
    parse_scan,
    render_scan_spec,
)
from application.runs import CHECKLIST_PAGE_PURPOSE, CreateRun, CreateRunCommand

if TYPE_CHECKING:
    from infrastructure.persistence.checklist_repository import (
        RunView,
        SqlAlchemyChecklistRepository,
    )
    from infrastructure.persistence.models import ChecklistModel

PURPOSE = CHECKLIST_PAGE_PURPOSE
ANNOTATION = PAGE_NOTE
TEST_NAME = TEST_NAMES["desktop"]  # the test that keeps the outline
TEST_TIMEOUT_MS = SCAN_LIMITS.test_timeout_ms
# What the spec keeps of the outline: no more than can ever be sent (a character is at least a
# byte). The share that reaches the model is cut by whole lines in `agents.checklist.analyzer`.
RECORD_CHARS = PAGE_BYTES

OffReason = Literal["disabled", "not_asked", "target_origin_not_allowed", "source_rejected"]


@dataclass(frozen=True)
class PageRead:
    """What planning gets from the page run.

    `state` and `outline` are the outline of decision D20. `scan` says how the scan went (None
    while the run may still finish) and `page_map` is the map of the elements and requests, set
    for `done` and `partial`. `scan_reason` is a fixed code, never text of the run, its error or
    its output (a failed scan run keeps a trace that holds addresses and replies).
    """

    state: Literal["pending", "read", "missing"]
    outline: str | None = None
    page_map: PageMap | None = None
    scan: ScanState | None = None
    scan_reason: str | None = None
    dropped: int = 0


def page_key(checklist_id: UUID, request_id: str) -> str:
    """The idempotency key of the page run of one analysis request."""
    return f"checklist-page:{checklist_id}:{request_id}"


def render_page_spec(target_url: str) -> str:
    """The whole spec: two tests (desktop, mobile), the same load as a check, then the scan."""
    return render_scan_spec(target_url)


def page_off_reason(
    settings: Settings, asked: bool, target_url: str, origins: list[str] | None
) -> OffReason | None:
    """Why the page is not read for this request, or None when it will be."""
    if not settings.checklist_page_grounding:
        return "disabled"
    if not asked:
        return "not_asked"
    try:
        origin = origin_for_url(target_url)
    except ValueError:
        return "target_origin_not_allowed"
    if not origins or ("*" not in origins and origin not in origins):
        return "target_origin_not_allowed"
    return None


def request_page_run(
    repository: "SqlAlchemyChecklistRepository", runs: RunRepository,
    outbox: OutboxEventRepository, audits: AuditEventRepository, *,
    tenant_id: str, checklist: "ChecklistModel", project_id: UUID, origins: list[str],
    request_id: str, correlation_id: UUID,
) -> OffReason | None:
    """Create the page run of one analysis request; a reason instead when it cannot be made."""
    try:
        source = render_page_spec(checklist.target_url)
    except ValueError:  # an address too long to be written into a spec
        return "source_rejected"
    source_hash = sha256_text(source)
    runner_config = {
        "mode": "playwright_test_source", "playwright_test_source": source,
        "source_hash": source_hash, "allowed_origins": origins,
    }
    test_case_id = f"checklist-{checklist.id}-page-{request_id[:12]}"
    if repository.get_test_case(test_case_id) is None:
        repository.add_test_case(TestCaseModel(
            id=test_case_id, tenant_id=tenant_id, project_id=project_id,
            target_type="web_ui", revision=source_hash,
            specification={
                "purpose": PURPOSE, "checklist_id": str(checklist.id),
                "playwright_test_source": source, "source_hash": source_hash,
            },
            name="Checklist page scan",
        ))
    CreateRun(runs, outbox, audits).execute(CreateRunCommand(
        tenant_id=tenant_id, project_id=project_id, test_case_id=test_case_id,
        revision=source_hash, correlation_id=correlation_id,
        idempotency_key=page_key(checklist.id, request_id),
        target_type=TargetType.WEB_UI, target_url=checklist.target_url,
        runner_config=runner_config, artifact_policy=SCAN_ARTIFACT_POLICY,
    ))
    return None


def _outline_of(result: dict[str, object]) -> str | None:
    metadata = result.get("runner_metadata")
    tests = metadata.get("tests") if isinstance(metadata, dict) else None
    found = [
        test for test in (tests if isinstance(tests, list) else [])
        if isinstance(test, dict) and test.get("title") == TEST_NAME
    ]
    annotations = found[0].get("annotations") if len(found) == 1 else None
    notes = [
        note.get("description")
        for note in (annotations if isinstance(annotations, list) else [])
        if isinstance(note, dict) and note.get("type") == ANNOTATION
    ]
    try:
        data = json.loads(notes[0]) if len(notes) == 1 and isinstance(notes[0], str) else None
    except ValueError:
        data = None
    outline = data.get("outline") if isinstance(data, dict) else None
    if not isinstance(outline, str) or not outline.strip():
        return None
    return outline[:RECORD_CHARS]


def _failed(reason: str, outline: str | None = None) -> PageRead:
    return PageRead("read" if outline else "missing", outline, scan="failed", scan_reason=reason)


def read_page(
    run: "RunView | None", *, now: datetime, wait_seconds: int, request_id: str | None = None
) -> PageRead:
    """The outline and the page map once the run is over; `pending` while it may still finish.

    A run that did not pass gives no map and no outline, whatever it holds (its trace and video
    are kept and hold addresses and replies). A passed run gives the outline (as before) and,
    when at least one viewport was scanned, the map: `done` when both were, `partial` when one
    was.
    """
    if run is None:
        return _failed("run_missing")
    if run.status not in {status.value for status in TERMINAL_STATUSES}:
        waited = now - run.created_at
        if waited <= timedelta(seconds=wait_seconds):
            return PageRead("pending")
        return _failed("not_in_time")
    if run.status != RunLifecycleStatus.PASSED.value or not isinstance(run.result, dict):
        return _failed("run_failed")
    outline = _outline_of(run.result)
    data = parse_scan(run.result, run.artifacts)
    scanned = [raw for raw in (data.desktop, data.mobile) if raw is not None and raw["scanned"]]
    if not scanned:
        return _failed("nothing_scanned" if data.desktop or data.mobile else "no_scan", outline)
    try:
        page_map = merge_viewports(
            data.desktop, data.mobile, run_id=str(run.run_id), scanned_at=run.created_at,
            request_id=request_id)
    except (ValidationError, ValueError, KeyError, TypeError):
        return _failed("map_invalid", outline)
    return PageRead(
        "read" if outline else "missing", outline, page_map,
        "done" if len(scanned) == 2 else "partial", None, data.dropped,
    )
