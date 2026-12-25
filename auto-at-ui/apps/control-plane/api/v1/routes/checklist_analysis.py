"""HTTP boundary for the model analysis of a checklist and for editing its table (phase 3).

Refusals: no permission or another tenant's resource 404; a state conflict 409 with `code`; a
missing condition for sending text to the model 409 with that condition's `code` (422
`transfer_not_acknowledged` when the request itself lacks the acknowledgement); an edit that cannot
be stored 422 `plan_rejected`. Asking again for an already planned checklist plans it again (the
rows a person edited are kept), except 409 `checklist_running` and 409 `nothing_to_replan` (every
row is a person's edit).

A request also opens the target page once, read-only, so the model can name real elements
(decision D20). `read_page: false` in the body leaves the page alone; the response's `page` says
what became of it (off / pending / read / partial / missing) and `page_reason` why it is off.
`scan` says how the scan of the page for the latest request went (none / running / done /
partial / failed) with its counts; the map itself is `GET /checklists/{id}/page-map`.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated
from uuid import UUID

from application.checklist_analysis import (
    AnalysisStatus,
    ChecklistAnalyses,
    ConsentRefused,
    PlanRejected,
    RowEdit,
)
from auto_at.contracts.checklist_analysis import RowPlan
from domain.authorization import AuthorizationError, Principal
from domain.checklist import ChecklistConflict
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from api.v1.dependencies.authorization import current_principal, current_tenant, require_csrf
from api.v1.dependencies.checklists import checklist_analyses

router = APIRouter(prefix="/checklists", tags=["checklists"])


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Any JSON value is accepted here so that only the JSON `true` counts: "true", "yes", 1 and "1"
    # reach the use case as "not acknowledged" (422 `transfer_not_acknowledged`), never coerced.
    accept_text_transfer: object = False
    read_page: StrictBool = True


class BatchResponse(BaseModel):
    batch_no: int
    state: str
    rows: int
    failure_reason: str | None
    attempts: int
    input_tokens: int
    output_tokens: int
    classes: dict[str, int] | None
    page: str | None


class ScanResponse(BaseModel):
    """The scan of the page for the latest request. `reason` is a fixed code (run_missing,
    not_in_time, run_failed, no_scan, nothing_scanned, map_invalid), never text of a run."""

    state: str  # none / running / done / partial / failed
    scanned_at: datetime | None
    elements: int
    requests: int
    viewports: dict[str, bool]  # scanned or not, per viewport
    truncated: bool
    reason: str | None


class AnalysisResponse(BaseModel):
    state: str
    checklist_state: str
    failure_reason: str | None
    provider: str | None
    model: str | None
    prompt_version: str | None
    requested_by: str | None
    batches: list[BatchResponse]
    rows_total: int
    rows_done: int
    replan: bool
    page: str
    page_reason: str | None
    scan: ScanResponse


class RowEditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_no: int = Field(ge=1)
    plan: RowPlan


class EditRowsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rows: list[RowEditRequest] = Field(min_length=1, max_length=500)


class EditRowsResponse(BaseModel):
    plan_hash: str
    state: str
    updated: int


def _analysis(item: AnalysisStatus) -> AnalysisResponse:
    return AnalysisResponse(
        state=item.state, checklist_state=item.checklist_state,
        failure_reason=item.failure_reason, provider=item.provider, model=item.model,
        prompt_version=item.prompt_version, requested_by=item.requested_by,
        batches=[BatchResponse(**vars(batch)) for batch in item.batches],
        rows_total=item.rows_total, rows_done=item.rows_done,
        replan=item.replan, page=item.page, page_reason=item.page_reason,
        scan=ScanResponse(**vars(item.scan)),
    )


@contextmanager
def _refusals() -> Iterator[None]:
    try:
        yield
    except AuthorizationError:
        raise HTTPException(status_code=404, detail="Checklist resource not found.") from None
    except ConsentRefused as error:
        code = 422 if error.code == "transfer_not_acknowledged" else 409
        raise HTTPException(status_code=code, detail={"code": error.code}) from None
    except ChecklistConflict as error:
        raise HTTPException(
            status_code=409, detail={"code": error.code, **error.detail}
        ) from None
    except PlanRejected as error:
        raise HTTPException(
            status_code=422,
            detail={"code": "plan_rejected", "row_no": error.row_no, "reason": error.reason},
        ) from None


@router.post(
    "/{checklist_id}/analysis", response_model=AnalysisResponse,
    status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(require_csrf)],
)
def request_analysis(
    checklist_id: UUID,
    payload: AnalysisRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistAnalyses, Depends(checklist_analyses, scope="function")],
) -> AnalysisResponse:
    with _refusals():
        return _analysis(
            service.request_analysis(
                tenant_id=tenant_id, principal=principal, checklist_id=checklist_id,
                accept_text_transfer=payload.accept_text_transfer is True,
                idempotency_key=idempotency_key, read_page=payload.read_page,
            )
        )


@router.get("/{checklist_id}/analysis", response_model=AnalysisResponse)
def get_analysis(
    checklist_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistAnalyses, Depends(checklist_analyses, scope="function")],
) -> AnalysisResponse:
    with _refusals():
        return _analysis(
            service.status(tenant_id=tenant_id, principal=principal, checklist_id=checklist_id)
        )


@router.put(
    "/{checklist_id}/rows", response_model=EditRowsResponse,
    dependencies=[Depends(require_csrf)],
)
def edit_rows(
    checklist_id: UUID,
    payload: EditRowsRequest,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistAnalyses, Depends(checklist_analyses, scope="function")],
) -> EditRowsResponse:
    with _refusals():
        result = service.edit_rows(
            tenant_id=tenant_id, principal=principal, checklist_id=checklist_id,
            edits=[RowEdit(item.row_no, item.plan) for item in payload.rows],
        )
    return EditRowsResponse(plan_hash=result.plan_hash, state=result.state, updated=result.updated)
