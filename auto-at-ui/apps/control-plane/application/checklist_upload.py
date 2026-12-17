"""Checklist intake: store an uploaded file, preview its sheets, read a sheet into check rows.

Nothing here calls a model, and nothing here starts a run. Rejected files leave no rows: the only
trace is the `checklist.upload_rejected:<reason>` audit event.
"""

import hashlib
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol
from uuid import UUID, uuid4

from auto_at.contracts.checklist import ColumnMap
from auto_at.contracts.generation import ProjectExecutionPolicy, origin_for_url
from config import Settings
from domain.authorization import (
    Actor,
    AuthorizationError,
    Permission,
    Principal,
    actor_for_tenant,
    require,
)
from domain.checklist import ChecklistConflict, ChecklistRejected, ChecklistTooLarge, build_rows
from domain.ports import AuditEventRepository
from domain.runs import AuditEvent
from pydantic import ValidationError

from application.checklist_xlsx import ReadLimits, SheetPreview, open_source

if TYPE_CHECKING:
    from infrastructure.persistence.checklist_repository import SqlAlchemyChecklistRepository
    from infrastructure.persistence.models import (
        ChecklistModel,
        ChecklistRowModel,
        ChecklistUploadModel,
    )

_NOT_FOUND = "resource not found"
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class SourceStorage(Protocol):
    def put_checklist_source(
        self, tenant_id: str, upload_id: UUID, content: bytes, checksum: str
    ) -> str: ...

    def read_checklist_source(
        self, tenant_id: str, upload_id: UUID, size: int, checksum: str
    ) -> bytes: ...

    def delete_checklist_source(self, tenant_id: str, upload_id: UUID) -> None: ...


@dataclass(frozen=True)
class UploadPreview:
    upload: "ChecklistUploadModel"
    sheets: list[SheetPreview]


@dataclass(frozen=True)
class Viewer:
    """What the caller may do here; the dashboard only hides what the server would refuse."""

    is_author: bool
    can_edit: bool
    can_decide: bool
    can_run: bool
    second_person_required: bool


@dataclass(frozen=True)
class ChecklistDetail:
    checklist: "ChecklistModel"
    row_count: int
    class_counts: dict[str, int]
    status_counts: dict[str, int]
    created: bool = True  # False when `create` found the sheet already read
    filename: str | None = None
    viewer: Viewer | None = None


@dataclass(frozen=True)
class ChecklistSummary:
    checklist: "ChecklistModel"
    row_count: int
    filename: str | None = None


def checklist_authors(repository, tenant_id: str, checklist, rows) -> set[str]:
    """Everyone who uploaded, created, asked for an analysis of, or edited a row of this list."""
    upload = repository.get_upload(tenant_id, checklist.upload_id)
    names = {checklist.created_by}
    if upload is not None:
        names.add(upload.created_by)
    names.update(a.created_by for a in repository.list_analyses(tenant_id, checklist.id))
    names.update(row.edited_by for row in rows if row.edited_by)
    return names


def clean_filename(filename: str) -> str:
    """The base name only, without control characters, within the column width."""
    base = re.split(r"[\\/]", _CONTROL.sub("", filename))[-1].strip()
    return (base or "upload")[:255]


class ChecklistUploads:
    def __init__(
        self,
        repository: "SqlAlchemyChecklistRepository",
        storage: SourceStorage,
        audits: AuditEventRepository,
        settings: Settings,
        correlation_id: UUID,
    ) -> None:
        self._repository = repository
        self._storage = storage
        self._audits = audits
        self._settings = settings
        self._correlation_id = correlation_id

    # -- upload ----------------------------------------------------------------------------------

    def upload(
        self, *, tenant_id: str, principal: Principal, project_id: UUID, filename: str,
        content_type: str | None, data: bytes,
    ) -> UploadPreview:
        actor = self._authorize(principal, tenant_id, project_id, Permission.SUBMIT_GENERATION)
        if not self._repository.project_exists(tenant_id, project_id):
            raise AuthorizationError(_NOT_FOUND)
        try:
            if len(data) > self._settings.checklist_upload_max_bytes:
                raise ChecklistTooLarge
            sheets = open_source(
                data, filename, content_type, ReadLimits.from_settings(self._settings)
            ).previews()
        except ChecklistRejected as rejection:
            self._audit(actor, f"checklist.upload_rejected:{rejection.reason}",
                        "checklist_upload", uuid4())
            # The caller's transaction rolls back when the refusal propagates; the audit must stay.
            self._repository.commit()
            raise
        sha256 = hashlib.sha256(data).hexdigest()
        existing = self._repository.live_upload_by_sha(tenant_id, project_id, sha256)
        if existing is not None:
            raise ChecklistConflict("duplicate_upload", upload_id=str(existing.id))
        upload_id = uuid4()
        storage_key = self._storage.put_checklist_source(tenant_id, upload_id, data, sha256)
        try:
            upload = self._repository.add_upload(
                tenant_id=tenant_id, upload_id=upload_id, project_id=project_id,
                filename=clean_filename(filename),
                content_type=_CONTROL.sub("", content_type or "application/octet-stream")[:100],
                size=len(data), sha256=sha256, storage_key=storage_key, created_by=actor.subject,
            )
            self._audit(actor, "checklist.uploaded", "checklist_upload", upload_id)
        except Exception:
            self._discard(tenant_id, upload_id)
            raise
        return UploadPreview(upload, sheets)

    def delete_upload(self, *, tenant_id: str, principal: Principal, upload_id: UUID) -> None:
        upload = self._repository.get_upload(tenant_id, upload_id)
        if upload is None:
            raise AuthorizationError(_NOT_FOUND)
        actor = self._authorize(
            principal, tenant_id, upload.project_id, Permission.SUBMIT_GENERATION
        )
        if upload.state == "deleted":
            return
        # The row first: if the object cannot be removed, the raised error rolls the state back.
        self._repository.set_upload_state(upload, "deleted")
        self._storage.delete_checklist_source(tenant_id, upload_id)
        self._audit(actor, "checklist.upload_deleted", "checklist_upload", upload_id)

    # -- checklist -------------------------------------------------------------------------------

    def create(
        self, *, tenant_id: str, principal: Principal, upload_id: UUID, sheet_name: str,
        column_map: ColumnMap, target_url: str,
    ) -> ChecklistDetail:
        upload = self._repository.get_upload(tenant_id, upload_id)
        if upload is None:
            raise AuthorizationError(_NOT_FOUND)
        actor = self._authorize(
            principal, tenant_id, upload.project_id, Permission.SUBMIT_GENERATION
        )
        existing =self._repository.checklist_for_sheet(tenant_id, upload_id, sheet_name)
        if existing is not None:
            return self._detail(tenant_id, existing, actor, created=False)
        if upload.state == "deleted":
            raise ChecklistConflict("source_deleted")
        self._check_target(tenant_id, upload.project_id, target_url)
        data = self._storage.read_checklist_source(tenant_id, upload_id, upload.size, upload.sha256)
        source = open_source(
            data, upload.filename, upload.content_type, ReadLimits.from_settings(self._settings)
        )
        rows = build_rows(
            source.read_sheet(sheet_name), column_map, max_rows=self._settings.checklist_max_rows
        )
        checklist, created = self._repository.add_checklist(
            tenant_id=tenant_id, upload_id=upload_id, sheet_name=sheet_name,
            column_map=column_map.model_dump(mode="json", exclude_none=True),
            target_url=target_url, created_by=actor.subject, rows=rows,
        )
        if created:
            self._repository.set_upload_state(upload, "parsed")
            self._audit(actor, "checklist.parsed", "checklist", checklist.id)
        return self._detail(tenant_id, checklist, actor, created=created)

    @property
    def second_person_required(self) -> bool:
        return self._settings.checklist_require_second_approver

    def list_checklists(
        self, *, tenant_id: str, principal: Principal, project_id: UUID
    ) -> list[ChecklistSummary]:
        self._authorize(principal, tenant_id, project_id, Permission.READ)
        if not self._repository.project_exists(tenant_id, project_id):
            raise AuthorizationError(_NOT_FOUND)
        checklists = self._repository.list_checklists(tenant_id, project_id)
        counts = self._repository.row_counts(tenant_id, [item.id for item in checklists])
        names = self._repository.upload_filenames(
            tenant_id, [item.upload_id for item in checklists]
        )
        return [
            ChecklistSummary(item, counts.get(item.id, 0), names.get(item.upload_id))
            for item in checklists
        ]

    def get(self, *, tenant_id: str, principal: Principal, checklist_id: UUID) -> ChecklistDetail:
        checklist, actor = self._readable(tenant_id, principal, checklist_id)
        return self._detail(tenant_id, checklist, actor)

    def rows(
        self, *, tenant_id: str, principal: Principal, checklist_id: UUID
    ) -> list["ChecklistRowModel"]:
        self._readable(tenant_id, principal, checklist_id)
        return self._repository.list_rows(tenant_id, checklist_id)

    # -- helpers ---------------------------------------------------------------------------------

    def _readable(self, tenant_id: str, principal: Principal, checklist_id: UUID):
        checklist = self._repository.get_checklist(tenant_id, checklist_id)
        project_id = (
            None if checklist is None
            else self._repository.project_of(tenant_id, checklist.upload_id)
        )
        if checklist is None or project_id is None:
            raise AuthorizationError(_NOT_FOUND)
        actor = self._authorize(principal, tenant_id, project_id, Permission.READ)
        return checklist, actor

    def _detail(
        self, tenant_id: str, checklist: "ChecklistModel", actor: Actor, created: bool = True
    ) -> ChecklistDetail:
        classes = self._repository.class_counts(tenant_id, checklist.id)
        upload = self._repository.get_upload(tenant_id, checklist.upload_id)
        rows = self._repository.list_rows(tenant_id, checklist.id)
        viewer = Viewer(
            is_author=actor.subject in checklist_authors(
                self._repository, tenant_id, checklist, rows
            ),
            can_edit=actor.allows(Permission.SUBMIT_GENERATION),
            can_decide=actor.allows(Permission.DECIDE_PROPOSAL) and not actor.is_service,
            can_run=actor.allows(Permission.CREATE_RUN) and (
                classes.get("agent", 0) == 0 or actor.allows(Permission.SUBMIT_GENERATION)
            ),
            second_person_required=self.second_person_required,
        )
        return ChecklistDetail(
            checklist, sum(classes.values()), classes,
            self._repository.status_counts(tenant_id, checklist.id), created,
            None if upload is None else upload.filename, viewer,
        )

    def _check_target(self, tenant_id: str, project_id: UUID, target_url: str) -> None:
        try:
            origin_for_url(target_url)
            origins = self._repository.allowed_origins(tenant_id, project_id)
            allowed = bool(origins) and ProjectExecutionPolicy(
                project_id=project_id, allowed_origins=origins or []
            ).allows(target_url)
        except (ValueError, ValidationError) as error:
            raise ChecklistRejected("invalid_target_url") from error
        if not allowed:
            raise ChecklistRejected("target_origin_not_allowed")

    @staticmethod
    def _authorize(
        principal: Principal, tenant_id: str, project_id: UUID, permission: Permission
    ) -> Actor:
        actor = actor_for_tenant(principal, tenant_id, project_id)
        require(actor, permission)
        return actor

    def _audit(self, actor: Actor, action: str, entity_type: str, entity_id: UUID) -> None:
        self._audits.append(
            AuditEvent(
                id=uuid4(), tenant_id=actor.tenant_id, actor=actor.subject, action=action,
                entity_type=entity_type, entity_id=entity_id, correlation_id=self._correlation_id,
            )
        )

    def _discard(self, tenant_id: str, upload_id: UUID) -> None:
        """Best effort: an object whose row could not be written is unreachable, so remove it."""
        try:
            self._storage.delete_checklist_source(tenant_id, upload_id)
        except Exception:  # noqa: BLE001 - the original failure is the one worth raising
            pass
