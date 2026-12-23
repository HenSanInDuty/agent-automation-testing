"""Read the target page once when a checklist is planned, so the model can name real elements.

`request_page_run` creates one read-only run next to the analysis batches: a fixed spec that
opens the target address and records the page's accessibility outline (roles and names, the way
`getByRole` reads them) in one `AUTOAT_PAGE` annotation. Nothing from the checklist reaches that
spec except the address, and it clicks, types and asserts nothing. `read_page` turns the finished
run into the outline that goes to the model, or says there is none; planning then goes on from the
checklist text alone. The page is never a reason for planning to fail.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from agents.checklist.analyzer import PAGE_BYTES
from auto_at.contracts.execution import (
    ArtifactPolicy,
    TargetType,
    sha256_text,
    validate_playwright_test_source,
)
from auto_at.contracts.generation import origin_for_url
from config import Settings
from domain.ports import AuditEventRepository, OutboxEventRepository, RunRepository
from domain.runs import TERMINAL_STATUSES, RunLifecycleStatus
from infrastructure.persistence.models import TestCaseModel

from application.checklist_renderer import LOAD_WAIT_MS, assemble, value_literal
from application.runs import CHECKLIST_PAGE_PURPOSE, CreateRun, CreateRunCommand

if TYPE_CHECKING:
    from infrastructure.persistence.checklist_repository import (
        RunView,
        SqlAlchemyChecklistRepository,
    )
    from infrastructure.persistence.models import ChecklistModel

PURPOSE = CHECKLIST_PAGE_PURPOSE
ANNOTATION = "AUTOAT_PAGE"
TEST_NAME = "page@desktop"
TEST_TIMEOUT_MS = 20_000
SNAPSHOT_WAIT_MS = 5_000
# What the spec keeps of the outline: no more than can ever be sent (a character is at least a
# byte). The share that reaches the model is cut by whole lines in `agents.checklist.analyzer`.
RECORD_CHARS = PAGE_BYTES
_NO_ARTIFACTS = ArtifactPolicy(
    trace_on_failure=False, video_on_failure=False, screenshot_on_failure=False,
    trace_on_success=False, video_on_success=False, screenshot_on_success=False, retain_days=7,
)
_FAILED = frozenset({
    RunLifecycleStatus.ERRORED.value, RunLifecycleStatus.CANCELLED.value,
    RunLifecycleStatus.SKIPPED.value,
})

OffReason = Literal["disabled", "not_asked", "target_origin_not_allowed", "source_rejected"]


@dataclass(frozen=True)
class PageRead:
    state: Literal["pending", "read", "missing"]
    outline: str | None = None


def page_key(checklist_id: UUID, request_id: str) -> str:
    """The idempotency key of the page run of one analysis request."""
    return f"checklist-page:{checklist_id}:{request_id}"


def render_page_spec(target_url: str) -> str:
    """The whole spec: one test, desktop viewport, the same load as a check, then the outline."""
    block = "\n".join([
        f"test({value_literal(TEST_NAME)}, async ({{ page }}) => {{",
        f"  test.setTimeout({TEST_TIMEOUT_MS});",
        f"  await page.goto({value_literal(target_url)}, {{ waitUntil: 'domcontentloaded' }});",
        f"  await page.waitForLoadState('load', {{ timeout: {LOAD_WAIT_MS} }})",
        "    .catch(() => undefined);",
        "  const outline = await page.locator('body')",
        f"    .ariaSnapshot({{ timeout: {SNAPSHOT_WAIT_MS} }});",
        f"  const record = {{ outline: outline.slice(0, {RECORD_CHARS}), chars: outline.length }};",
        "  test.info().annotations.push({",
        f"    type: '{ANNOTATION}', description: JSON.stringify(record) }});",
        "});",
    ])
    return validate_playwright_test_source(assemble("desktop", "resolve", [block]))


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
            name="Checklist page outline",
        ))
    CreateRun(runs, outbox, audits).execute(CreateRunCommand(
        tenant_id=tenant_id, project_id=project_id, test_case_id=test_case_id,
        revision=source_hash, correlation_id=correlation_id,
        idempotency_key=page_key(checklist.id, request_id),
        target_type=TargetType.WEB_UI, target_url=checklist.target_url,
        runner_config=runner_config, artifact_policy=_NO_ARTIFACTS,
    ))
    return None


def read_page(run: "RunView | None", *, now: datetime, wait_seconds: int) -> PageRead:
    """The outline once the run is over; `pending` while it may still finish in time."""
    if run is None:
        return PageRead("missing")
    if run.status not in {status.value for status in TERMINAL_STATUSES}:
        waited = now - run.created_at
        return PageRead("pending" if waited <= timedelta(seconds=wait_seconds) else "missing")
    if run.status in _FAILED or not isinstance(run.result, dict):
        return PageRead("missing")
    metadata = run.result.get("runner_metadata")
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
        return PageRead("missing")
    return PageRead("read", outline[:RECORD_CHARS])
