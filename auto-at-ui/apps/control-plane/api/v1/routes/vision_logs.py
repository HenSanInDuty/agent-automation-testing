"""Log lines of one Vision exploration, for the log tab (ADR-052)."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from application.session_logs import SessionLogs
from application.vision_replay import VisionReplayNotFoundError
from domain.authorization import Principal
from domain.log_lines import (
    LOG_DEFAULT_LINES,
    LOG_MAX_LINES,
    LOG_RETENTION_DAYS,
    LogStoreError,
    LogStoreTimeout,
)
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from api.v1.dependencies.authorization import current_principal, current_tenant
from api.v1.dependencies.vision import vision_logs

router = APIRouter(prefix="/vision", tags=["vision"])

NO_STORE = {"Cache-Control": "private, no-store"}


class LogLineResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    timestamp: str
    level: str
    service: str
    event: str
    message: str
    fields: dict[str, str | int | float | bool | None]


class LogWindowResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    from_: str = Field(alias="from")  # `from` is a Python keyword
    to: str


class SessionLogsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: UUID
    items: list[LogLineResponse]
    returned: int
    truncated: bool
    window: LogWindowResponse
    retention_hours: int
    retention_exceeded: bool


def _iso(value: datetime) -> str:
    """UTC with milliseconds and `Z`, the one shape the dashboard parses."""
    value = value.astimezone(UTC)
    return value.strftime("%Y-%m-%dT%H:%M:%S.") + f"{value.microsecond // 1000:03d}Z"


def _unavailable(error: LogStoreError) -> HTTPException:
    """The log store cannot answer: 503 (504 for a timeout) with a code and a retry hint."""
    status = 504 if isinstance(error, LogStoreTimeout) else 503
    return HTTPException(
        status, {"code": error.code}, headers={"Retry-After": "5", **NO_STORE}
    )


@router.get("/explorations/{session_id}/logs", response_model=SessionLogsResponse)
async def get_session_logs(
    session_id: UUID,
    response: Response,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    logs: Annotated[SessionLogs, Depends(vision_logs)],
    limit: Annotated[int, Query(ge=1, le=LOG_MAX_LINES)] = LOG_DEFAULT_LINES,
    after: datetime | None = None,
    min_level: Literal["debug", "info", "warn", "error"] | None = None,
):
    try:
        result = await logs.read(
            tenant_id=tenant_id, principal=principal, session_id=session_id, limit=limit,
            after=after, min_level=min_level,
        )
    except VisionReplayNotFoundError:
        raise HTTPException(404, "Visual exploration not found.", headers=NO_STORE) from None
    except LogStoreError as error:
        raise _unavailable(error) from None
    response.headers.update(NO_STORE)
    return SessionLogsResponse(
        session_id=session_id,
        items=[
            LogLineResponse(
                id=line.id, timestamp=_iso(line.timestamp), level=line.level,
                service=line.service, event=line.event, message=line.message, fields=line.fields,
            )
            for line in result.lines
        ],
        returned=len(result.lines),
        truncated=result.truncated,
        window=LogWindowResponse(from_=_iso(result.window_from), to=_iso(result.window_to)),
        retention_hours=LOG_RETENTION_DAYS * 24,
        retention_exceeded=result.retention_exceeded,
    )
