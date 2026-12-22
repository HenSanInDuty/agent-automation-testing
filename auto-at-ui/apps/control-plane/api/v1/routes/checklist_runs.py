"""HTTP boundary for approving a checklist plan, running it and reading the results (phase 6).

`POST /decision` records the immutable decision for a `plan_hash`; `POST /runs` creates the scoring
runs of an approved plan; `GET /results` projects the finished runs onto rows x viewports. Reading
the results is what moves a finished checklist from `running` to `done` and `GET /{id}` shows the
old state until then. Refusals: no permission, a service identity on `decision`, or another tenant's
checklist 404; a state conflict 409 with `code` (`unresolved_rows` adds `row_nos`).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated
from uuid import UUID

from application.checklist_agent_rows import AgentRows, project_agent_rows, submit_agent_rows
from application.checklist_execution import (
    AFTER_APPROVAL_STEPS,
    PROJECTION_STEPS,
    AcceptRejected,
    ChecklistExecutions,
    Decision,
    MatrixRow,
    Results,
    RunStart,
    UnresolvedRows,
)
from config import Settings, get_settings
from domain.authorization import AuthorizationError, Principal
from domain.checklist import ChecklistConflict
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from api.v1.dependencies.authorization import current_principal, current_tenant, require_csrf
from api.v1.dependencies.checklists import checklist_executions, checklist_readiness

router = APIRouter(prefix="/checklists", tags=["checklists"])

# Phase 9: the agent rows hook into the two lists phase 6 leaves open.
if submit_agent_rows not in AFTER_APPROVAL_STEPS:
    AFTER_APPROVAL_STEPS.append(submit_agent_rows)
if project_agent_rows not in PROJECTION_STEPS:
    PROJECTION_STEPS.append(project_agent_rows)


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved: bool
    reason: str | None = Field(default=None, max_length=2000)
    plan_hash: str = Field(min_length=64, max_length=64)
    accept_unresolved: list[Annotated[int, Field(ge=1)]] = Field(
        default_factory=list, max_length=500
    )


class DecisionResponse(BaseModel):
    id: UUID
    checklist_id: UUID
    plan_hash: str
    approved: bool
    decided_by: str
    reason: str | None
    created_at: datetime
    replayed: bool


class RunsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    only_failed_batches: bool = False


class RunsResponse(BaseModel):
    checklist_state: str
    approval_id: UUID
    run_ids: list[str]
    batches_created: int
    replayed: bool


class MatrixRowResponse(BaseModel):
    row_no: int
    row_class: str
    check_kind: str | None
    cells: dict[str, dict[str, object]]


class ResultsResponse(BaseModel):
    checklist_state: str
    approval_id: UUID
    plan_hash: str
    plan_current: bool
    runs_total: int
    runs_done: int
    counts: dict[str, int]
    rows: list[MatrixRowResponse]


@contextmanager
def _refusals() -> Iterator[None]:
    try:
        yield
    except AuthorizationError:
        raise HTTPException(status_code=404, detail="Checklist resource not found.") from None
    except AcceptRejected as error:
        raise HTTPException(
            status_code=422, detail={"code": error.code, "row_nos": error.row_nos}
        ) from None
    except UnresolvedRows as error:
        raise HTTPException(
            status_code=409, detail={"code": error.code, "row_nos": error.row_nos}
        ) from None
    except ChecklistConflict as error:
        raise HTTPException(
            status_code=409, detail={"code": error.code, **error.detail}
        ) from None


def agent_rows(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    service: Annotated[ChecklistExecutions, Depends(checklist_executions, scope="function")],
    readiness: Annotated[object, Depends(checklist_readiness)],
) -> AgentRows:
    return AgentRows.share(service, settings, readiness, tenant_id)


def _decision(item: Decision) -> DecisionResponse:
    return DecisionResponse(**vars(item))


def _start(item: RunStart) -> RunsResponse:
    return RunsResponse(**vars(item))


def _row(item: MatrixRow) -> MatrixRowResponse:
    return MatrixRowResponse(**vars(item))


def _results(item: Results) -> ResultsResponse:
    fields = {key: value for key, value in vars(item).items() if key != "rows"}
    return ResultsResponse(**fields, rows=[_row(row) for row in item.rows])


@router.post(
    "/{checklist_id}/decision", response_model=DecisionResponse,
    dependencies=[Depends(require_csrf)],
)
def decide(
    checklist_id: UUID,
    body: DecisionRequest,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistExecutions, Depends(checklist_executions, scope="function")],
) -> DecisionResponse:
    with _refusals():
        return _decision(service.decide(
            tenant_id=tenant_id, principal=principal, checklist_id=checklist_id,
            approved=body.approved, reason=body.reason, plan_hash=body.plan_hash,
            accept_unresolved=body.accept_unresolved,
        ))


@router.post(
    "/{checklist_id}/runs", response_model=RunsResponse,
    status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(require_csrf)],
)
def start_runs(
    checklist_id: UUID,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistExecutions, Depends(checklist_executions, scope="function")],
    rows: Annotated[AgentRows, Depends(agent_rows, scope="function")],
    body: RunsRequest | None = None,
) -> RunsResponse:
    with _refusals(), rows.bound():
        return _start(service.start_runs(
            tenant_id=tenant_id, principal=principal, checklist_id=checklist_id,
            idempotency_key=idempotency_key,
            only_failed_batches=bool(body and body.only_failed_batches),
        ))


@router.get("/{checklist_id}/results", response_model=ResultsResponse)
def get_results(
    checklist_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ChecklistExecutions, Depends(checklist_executions, scope="function")],
    rows: Annotated[AgentRows, Depends(agent_rows, scope="function")],
) -> ResultsResponse:
    with _refusals(), rows.bound():
        found = service.results(tenant_id=tenant_id, principal=principal, checklist_id=checklist_id)
        return _results(rows.hold_done(found, checklist_id))
