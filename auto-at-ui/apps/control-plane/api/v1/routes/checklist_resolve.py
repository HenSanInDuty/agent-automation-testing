"""HTTP boundary for the read-only resolve runs of a checklist (phase 5).

`POST` creates the runs for the stored plan (a repeat for the same plan creates none); `GET`
reads them back onto the rows. Refusals: no permission or another tenant's checklist 404; a state
conflict 409 with `code`.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from application.checklist_resolve import ChecklistResolves, ResolveStatus
from domain.authorization import AuthorizationError, Principal
from domain.checklist import ChecklistConflict
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel

from api.v1.dependencies.authorization import current_principal, current_tenant, require_csrf
from api.v1.dependencies.checklists import checklist_resolves

router = APIRouter(prefix="/checklists", tags=["checklists"])


class ResolveResponse(BaseModel):
    state: str
    checklist_state: str
    failure_reason: str | None
    resolved_plan_hash: str | None
    run_ids: list[str]
    batches_total: int
    batches_done: int


def _response(item: ResolveStatus) -> ResolveResponse:
    return ResolveResponse(**vars(item))


@contextmanager
def _refusals() -> Iterator[None]:
    try:
        yield
    except AuthorizationError:
        raise HTTPException(status_code=404, detail="Checklist resource not found.") from None
    except ChecklistConflict as error:
        raise HTTPException(
            status_code=409, detail={"code": error.code, **error.detail}
        ) from None


@router.post(
    "/{checklist_id}/resolve", response_model=ResolveResponse,
    status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(require_csrf)],
)
def request_resolve(
    checklist_id: UUID,
    # Required by the API contract and sent by the dashboard; the runs are keyed by the plan hash,
    # so the same plan is idempotent whatever key is sent.
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistResolves, Depends(checklist_resolves, scope="function")],
) -> ResolveResponse:
    del idempotency_key
    with _refusals():
        return _response(
            service.request(tenant_id=tenant_id, principal=principal, checklist_id=checklist_id)
        )


@router.get("/{checklist_id}/resolve", response_model=ResolveResponse)
def get_resolve(
    checklist_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistResolves, Depends(checklist_resolves, scope="function")],
) -> ResolveResponse:
    with _refusals():
        return _response(
            service.status(tenant_id=tenant_id, principal=principal, checklist_id=checklist_id)
        )
