"""HTTP boundary for downloading a checklist with its result columns filled (phase 7).

`GET /{id}/export.xlsx` returns a copy of the uploaded file (a csv upload comes back as csv). Cells
that could not be written are named in the `X-Export-Warnings` header. Refusals: no permission or
another tenant's checklist 404; 409 `no_results` (nothing approved and run for the current plan) or
`source_deleted` (the stored file is gone or no longer matches its checksum).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from application.checklist_export import ChecklistExports
from domain.authorization import AuthorizationError, Principal
from domain.checklist import ChecklistConflict, ChecklistRejected
from fastapi import APIRouter, Depends, HTTPException, Response
from infrastructure.artifacts.rustfs import ArtifactStorageError

from api.v1.dependencies.authorization import current_principal, current_tenant
from api.v1.dependencies.checklists import checklist_exports

router = APIRouter(prefix="/checklists", tags=["checklists"])

_MAX_WARNINGS = 20  # a header stays small however many rows were skipped


@contextmanager
def _refusals() -> Iterator[None]:
    try:
        yield
    except AuthorizationError:
        raise HTTPException(status_code=404, detail="Checklist resource not found.") from None
    except ChecklistRejected as error:
        raise HTTPException(status_code=422, detail={"reject_reason": error.reason}) from None
    except ChecklistConflict as error:
        raise HTTPException(
            status_code=409, detail={"code": error.code, **error.detail}
        ) from None
    except ArtifactStorageError:
        raise HTTPException(status_code=503, detail="Checklist storage is unavailable.") from None


def _disposition(filename: str) -> str:
    fallback = filename.encode("ascii", "ignore").decode().replace('"', "").strip() or "export"
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"


@router.get("/{checklist_id}/export.xlsx")
def export_checklist(
    checklist_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistExports, Depends(checklist_exports, scope="function")],
) -> Response:
    with _refusals():
        file = service.export(tenant_id=tenant_id, principal=principal, checklist_id=checklist_id)
    headers = {"Content-Disposition": _disposition(file.filename)}
    if file.warnings:
        shown = file.warnings[:_MAX_WARNINGS]
        extra = len(file.warnings) - len(shown)
        headers["X-Export-Warnings"] = ",".join(shown) + (f",+{extra}" if extra else "")
    return Response(file.data, media_type=file.media_type, headers=headers)
