"""HTTP boundary for uploaded QA checklists (phase 1: upload, read, list).

Routes validate input, call one use case and map its refusals; they never touch the database.
Refusals: no permission or another tenant's resource 404; a state conflict 409 with `code`; a
refused file or column map 422 with `reject_reason`; a file over the size cap 413.
`GET /{id}/page-map` (phase 5 of checklist-scan-first) reads the map of the scanned page.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated
from uuid import UUID

from application.checklist_analysis import ChecklistAnalyses
from application.checklist_upload import (
    ChecklistDetail,
    ChecklistSummary,
    ChecklistUploads,
    UploadPreview,
)
from auto_at.contracts.checklist import ColumnMap
from config import Settings, get_settings
from domain.authorization import AuthorizationError, Principal
from domain.checklist import ChecklistConflict, ChecklistRejected, ChecklistTooLarge
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from infrastructure.artifacts.rustfs import ArtifactStorageError
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from api.v1.dependencies.authorization import current_principal, current_tenant, require_csrf
from api.v1.dependencies.checklists import checklist_analyses, checklist_uploads

router = APIRouter(prefix="/checklists", tags=["checklists"])

# Room in the multipart body for the `project_id` field and the part headers.
_BODY_OVERHEAD_BYTES = 64 * 1024
_TOO_LARGE = {"reject_reason": "too_large"}


class SheetResponse(BaseModel):
    name: str
    hidden: bool
    header_row: int | None
    header: list[str]
    row_count: int


class UploadResponse(BaseModel):
    upload_id: UUID
    filename: str
    sheets: list[SheetResponse]


class CreateChecklistRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: UUID
    sheet_name: str = Field(min_length=1, max_length=200)
    column_map: ColumnMap
    target_url: str = Field(min_length=1, max_length=2048)


class ChecklistSummaryResponse(BaseModel):
    id: UUID
    upload_id: UUID
    sheet_name: str
    target_url: str
    state: str
    created_by: str
    created_at: datetime
    row_count: int
    filename: str | None = None


class ViewerResponse(BaseModel):
    is_author: bool
    can_edit: bool
    can_decide: bool
    can_run: bool
    second_person_required: bool


class ChecklistResponse(ChecklistSummaryResponse):
    column_map: dict[str, object]
    plan_hash: str | None
    resolved_plan_hash: str | None
    failure_reason: str | None
    class_counts: dict[str, int]
    status_counts: dict[str, int]
    viewer: ViewerResponse | None = None


class ChecklistListResponse(BaseModel):
    items: list[ChecklistSummaryResponse]
    total: int
    second_person_required: bool


class RowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    row_no: int
    page: str
    area: str
    item: str
    content: str
    label: str
    orig_desktop: str
    orig_mobile: str
    plan: dict[str, object] | None
    plan_source: str | None
    edited_by: str | None
    resolve: dict[str, object] | None


class RowListResponse(BaseModel):
    items: list[RowResponse]
    total: int


def _upload_response(preview: UploadPreview) -> UploadResponse:
    return UploadResponse(
        upload_id=preview.upload.id,
        filename=preview.upload.filename,
        sheets=[SheetResponse(**vars(sheet)) for sheet in preview.sheets],
    )


def _summary(item: ChecklistSummary) -> ChecklistSummaryResponse:
    checklist = item.checklist
    return ChecklistSummaryResponse(
        id=checklist.id, upload_id=checklist.upload_id, sheet_name=checklist.sheet_name,
        target_url=checklist.target_url, state=checklist.state, created_by=checklist.created_by,
        created_at=checklist.created_at, row_count=item.row_count, filename=item.filename,
    )


def _detail(item: ChecklistDetail) -> ChecklistResponse:
    checklist = item.checklist
    return ChecklistResponse(
        **_summary(ChecklistSummary(checklist, item.row_count, item.filename)).model_dump(),
        column_map=checklist.column_map, plan_hash=checklist.plan_hash,
        resolved_plan_hash=checklist.resolved_plan_hash, failure_reason=checklist.failure_reason,
        class_counts=item.class_counts, status_counts=item.status_counts,
        viewer=None if item.viewer is None else ViewerResponse(**vars(item.viewer)),
    )


@contextmanager
def _refusals() -> Iterator[None]:
    try:
        yield
    except AuthorizationError:
        raise HTTPException(status_code=404, detail="Checklist resource not found.") from None
    except ChecklistTooLarge:
        raise HTTPException(status_code=413, detail=_TOO_LARGE) from None
    except ChecklistRejected as error:
        raise HTTPException(
            status_code=422, detail={"reject_reason": error.reason}
        ) from None
    except ChecklistConflict as error:
        raise HTTPException(
            status_code=409, detail={"code": error.code, **error.detail}
        ) from None
    except ArtifactStorageError:
        raise HTTPException(status_code=503, detail="Checklist storage is unavailable.") from None


async def _read_form(request: Request, limit: int):
    """Parse the multipart body, abandoning it as soon as more than `limit` bytes arrive.

    Starlette would otherwise spool the whole body to disk before the route runs.
    """
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise HTTPException(status_code=413, detail=_TOO_LARGE)
    received = 0

    async def receive():
        nonlocal received
        message = await request.receive()
        received += len(message.get("body", b"")) if message["type"] == "http.request" else 0
        if received > limit:
            raise HTTPException(status_code=413, detail=_TOO_LARGE)
        return message

    return await Request(request.scope, receive).form(max_files=1, max_fields=2)


@router.post(
    "/uploads", response_model=UploadResponse, status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def upload_checklist(
    request: Request,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
    service: Annotated[ChecklistUploads, Depends(checklist_uploads, scope="function")],
) -> UploadResponse:
    """Multipart form: `project_id` and `file` (xlsx or csv)."""
    cap = settings.checklist_upload_max_bytes
    form = await _read_form(request, cap + _BODY_OVERHEAD_BYTES)
    try:
        project_id = UUID(str(form.get("project_id")))
    except ValueError:
        raise HTTPException(status_code=422, detail="project_id must be a UUID.") from None
    file = form.get("file")
    if not isinstance(file, UploadFile):
        raise HTTPException(status_code=422, detail="file is required.")
    data = await file.read(cap + 1)
    await form.close()
    with _refusals():
        preview = await run_in_threadpool(
            service.upload, tenant_id=tenant_id, principal=principal, project_id=project_id,
            filename=file.filename or "upload", content_type=file.content_type, data=data,
        )
    return _upload_response(preview)


@router.delete(
    "/uploads/{upload_id}", status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
def delete_upload(
    upload_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistUploads, Depends(checklist_uploads, scope="function")],
) -> Response:
    with _refusals():
        service.delete_upload(tenant_id=tenant_id, principal=principal, upload_id=upload_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("", response_model=ChecklistResponse, dependencies=[Depends(require_csrf)])
def create_checklist(
    payload: CreateChecklistRequest,
    response: Response,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistUploads, Depends(checklist_uploads, scope="function")],
) -> ChecklistResponse:
    """201 when the sheet was read now; 200 with the existing checklist on a repeat call."""
    with _refusals():
        detail = service.create(
            tenant_id=tenant_id, principal=principal, upload_id=payload.upload_id,
            sheet_name=payload.sheet_name, column_map=payload.column_map,
            target_url=payload.target_url,
        )
    response.status_code = status.HTTP_201_CREATED if detail.created else status.HTTP_200_OK
    return _detail(detail)


@router.get("", response_model=ChecklistListResponse)
def list_checklists(
    project_id: Annotated[UUID, Query()],
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistUploads, Depends(checklist_uploads, scope="function")],
) -> ChecklistListResponse:
    with _refusals():
        items = service.list_checklists(
            tenant_id=tenant_id, principal=principal, project_id=project_id
        )
    return ChecklistListResponse(
        items=[_summary(item) for item in items], total=len(items),
        second_person_required=service.second_person_required,
    )


@router.get("/{checklist_id}", response_model=ChecklistResponse)
def get_checklist(
    checklist_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistUploads, Depends(checklist_uploads, scope="function")],
) -> ChecklistResponse:
    with _refusals():
        return _detail(
            service.get(tenant_id=tenant_id, principal=principal, checklist_id=checklist_id)
        )


class PageMapResponse(BaseModel):
    """The page map as the dashboard may see it: no locator, no position, no value of a reply."""

    scanned_at: datetime
    truncated: bool
    viewports: dict[str, dict[str, object]]
    elements: list[dict[str, object]]
    requests: list[dict[str, object]]


@router.get("/{checklist_id}/page-map", response_model=PageMapResponse)
def get_page_map(
    checklist_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistAnalyses, Depends(checklist_analyses, scope="function")],
) -> PageMapResponse:
    """404 for another tenant's checklist, without read permission and before any scan."""
    with _refusals():
        view = service.page_map(
            tenant_id=tenant_id, principal=principal, checklist_id=checklist_id
        )
    if view is None:
        raise HTTPException(status_code=404, detail="Checklist resource not found.")
    return PageMapResponse(**view)


@router.get("/{checklist_id}/rows", response_model=RowListResponse)
def get_checklist_rows(
    checklist_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistUploads, Depends(checklist_uploads, scope="function")],
) -> RowListResponse:
    with _refusals():
        rows = service.rows(tenant_id=tenant_id, principal=principal, checklist_id=checklist_id)
    return RowListResponse(
        items=[RowResponse.model_validate(row) for row in rows], total=len(rows)
    )
