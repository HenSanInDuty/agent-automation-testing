"""HTTP boundary for governed, advisory visual exploration.

Vision progress is a read-only, session-scoped safe activity timeline. It is never
authorized by a client-supplied correlation ID and never contains model payloads,
screenshots, prompts, typed action text, or execution verdicts.
"""

import asyncio
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

import anyio
from agents.shared.vision_providers import VisionProviderId
from application.agent_task_consistency import read_consistency
from application.agent_task_draft import (
    AgentTaskDraftNotFound,
    AgentTaskDraftRefused,
    CreateAgentTaskDraft,
    ReadAgentTaskDraftInputs,
)
from application.generation import GenerationStateError
from application.vision import RequestVisualExploration, VisionPolicyChanged, VisionStateError
from application.vision_debug_evidence import DebugEvidenceNotFoundError, ReadVisionDebugEvidence
from application.vision_policy import VisionPolicies, VisionPolicyError
from application.vision_reload import ReloadVisualExploration, VisionReloadUnavailable
from application.vision_replay import (
    VisionReplay,
    VisionReplayDeletionError,
    VisionReplayNotFoundError,
)
from application.vision_results import VisionResults, VisionRevisionChanged
from application.vision_screen import (
    VisionScreen,
    VisionScreenStream,
    VisionScreenUnavailable,
)
from application.vision_trajectory import VisionTrajectory, VisionTrajectoryNotFoundError
from auto_at.contracts.codex_bridge import CodexBridgeReadiness, CodexInputPolicy
from config import Settings, get_settings
from domain.authorization import (
    AuthorizationError,
    Permission,
    Principal,
    actor_for_tenant,
    require,
)
from domain.codex_bridge import input_fingerprint
from fastapi import (
    APIRouter,
    Body,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import JSONResponse, StreamingResponse
from infrastructure.artifacts.rustfs import RustFSArtifactStore
from infrastructure.persistence.repositories import (
    SqlAlchemyActivityEventRepository,
    SqlAlchemyAuditEventRepository,
    SqlAlchemyGenerationRepository,
    SqlAlchemyVisionRepository,
    SqlAlchemyVisualTraceRepository,
)
from infrastructure.persistence.session import create_session_factory, transactional_session
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from api.v1.dependencies.authorization import current_principal, current_tenant, require_csrf
from api.v1.dependencies.vision import (
    vision_policies,
    vision_policy_correlation_id,
    vision_reload,
    vision_screen,
    vision_screen_stream,
    vision_submit,
)
from api.v1.routes.activities import STREAM_CURSOR_LOOKBACK, ActivityResponse, _sse_event

router = APIRouter(prefix="/vision", tags=["vision"])


@router.get("/explorations/{session_id}/screen")
async def read_live_screen(
    session_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[VisionScreen, Depends(vision_screen)],
) -> Response:
    try:
        image = await service.read(tenant_id=tenant_id, principal=principal, session_id=session_id)
    except VisionReplayNotFoundError:
        raise HTTPException(404, "Screen unavailable.") from None
    except VisionScreenUnavailable:
        return Response(status_code=503, headers={"Cache-Control": "no-store", "Retry-After": "2"})
    return Response(image, status_code=200 if image is not None else 204,
                    media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.get("/explorations/{session_id}/screen/stream")
async def stream_live_screen(
    session_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[VisionScreenStream, Depends(vision_screen_stream)],
) -> Response:
    """Relay the worker's live viewport stream (multipart JPEG) to an authorized viewer.

    The worker ends every connection after one minute, so a viewer is authorized again each time
    it reconnects. 204: the session is not running. 503: the worker gave no stream.
    """
    quiet = {"Cache-Control": "private, no-store"}
    try:
        frames = service.open(tenant_id=tenant_id, principal=principal, session_id=session_id)
    except VisionReplayNotFoundError:
        raise HTTPException(404, "Screen unavailable.") from None
    if frames is None:
        return Response(status_code=204, headers=quiet)

    async def close() -> None:
        # A disconnecting viewer cancels this request; the worker connection is still closed.
        with anyio.CancelScope(shield=True):
            await frames.aclose()

    try:
        media_type = (await anext(frames)).decode("ascii")
    except Exception:
        await close()
        return Response(status_code=503, headers={**quiet, "Retry-After": "2"})
    except BaseException:
        await close()
        raise

    async def body():
        try:
            async for chunk in frames:
                yield chunk
        except Exception:
            # The worker went away; the viewer reconnects or falls back to the one-second preview.
            return
        finally:
            await close()

    return StreamingResponse(
        body(), media_type=media_type, headers={**quiet, "X-Accel-Buffering": "no"},
    )


class VisionPolicyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    provider: str
    model: str
    raw_screenshot_transfer_accepted: bool
    raw_screenshot_transfer_provider: VisionProviderId | None = None
    codex: CodexInputPolicy | None = None
    max_steps: int
    max_screenshot_bytes: int
    max_session_seconds: int
    max_cost_usd: float
    max_requests_per_minute: int
    # Read projection may be echoed by older clients; it never authorizes a policy write.
    input_policy_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    # Server-owned deployment flag. Clients that echo a read response back must not fail,
    # but the value is never stored or applied from a write.
    agent_loop_enabled: bool = False


class VisionPolicyReadResponse(VisionPolicyResponse):
    input_policy_fingerprint: str | None = None


class SubmitExplorationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: UUID
    correlation_id: UUID = Field(default_factory=uuid4)
    target_url: str = Field(min_length=1, max_length=2_000)
    task_intent: str = Field(min_length=1, max_length=4_000)
    use_vision: bool
    expected_provider: VisionProviderId | None = None
    expected_model: str | None = Field(default=None, min_length=1, max_length=200)
    expected_input_policy_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    engine: Literal["planner", "agent_loop"] = "planner"

    @model_validator(mode="after")
    def expected_pair(self):
        if (self.expected_provider is None) != (self.expected_model is None):
            raise ValueError("expected_provider and expected_model must be supplied together")
        return self


class VisionProviderModelResponse(BaseModel):
    id: str
    display_name: str


class ReloadExplorationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_provider: VisionProviderId
    expected_model: str = Field(min_length=1, max_length=200)
    expected_input_policy_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class VisionProviderResponse(BaseModel):
    id: VisionProviderId
    display_name: str
    models: list[VisionProviderModelResponse]
    configured: bool
    supports_inline_images: bool
    bridge_readiness: CodexBridgeReadiness | None = None


class VisionProvidersResponse(BaseModel):
    items: list[VisionProviderResponse]


class ExplorationResponse(BaseModel):
    step_timeout_seconds: int | None = None
    id: UUID
    project_id: UUID
    correlation_id: UUID
    state: str
    policy_version: str
    provider: str
    model: str
    max_steps: int
    max_hops: int
    max_states: int
    max_screenshot_bytes: int
    max_session_seconds: int
    safe_failure_reason: str | None
    trace_version: str = "legacy"
    engine: Literal["planner", "agent_loop"] = "planner"
    # ADR-046: advisory end-of-task report of an agent-loop session; never a test verdict.
    task_assessment: dict | None = None


class VisualActionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sequence: int
    action: dict[str, object]
    evidence_checksum: str | None


class ReplayFrameResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    state_id: UUID
    sequence: int
    checksum: str
    size: int
    content_type: Literal["image/png"]
    captured_at: datetime
    actions: list[VisualActionResponse]


class ReplayFrameListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ReplayFrameResponse]


class ReplayDeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: Literal[True]


class TrajectoryStateResponse(BaseModel):
    id: UUID
    parent_id: UUID | None
    hop: int
    sequence: int | None
    captured_at: datetime
    frame_id: UUID | None


class TrajectoryProposalResponse(BaseModel):
    id: UUID
    state_id: UUID | None
    sequence: int
    action: dict[str, object]
    confidence: float | None


class TrajectoryEdgeResponse(BaseModel):
    id: UUID
    parent_state_id: UUID
    proposal_id: UUID
    attempt: int
    action: dict[str, object]
    confidence: float
    status: str
    outcome_code: str | None
    child_state_id: UUID | None
    observed_at: datetime | None
    duration_ms: int
    url_change: str


class TrajectorySessionResponse(BaseModel):
    id: UUID
    state: str
    safe_failure_reason: str | None


class TrajectoryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session: TrajectorySessionResponse
    trajectory_available: bool
    legacy_label: str | None
    states: list[TrajectoryStateResponse]
    proposals: list[TrajectoryProposalResponse]
    edges: list[TrajectoryEdgeResponse]


class ExplorationListResponse(BaseModel):
    items: list[ExplorationResponse]
    total: int


class DebugEvidenceMetadataResponse(BaseModel):
    id: UUID
    diagnostic_code: str
    provider: str
    model: str
    prompt_version: str
    captured_at: datetime
    retention_until: datetime


class DebugEvidencePayloadResponse(DebugEvidenceMetadataResponse):
    payload: str


def _response(record: object) -> ExplorationResponse:
    return ExplorationResponse(
        id=record.id,
        project_id=record.project_id,
        correlation_id=record.correlation_id,
        state=record.state,
        policy_version=record.policy_version,
        provider=record.provider,
        model=record.model,
        max_steps=record.max_steps,
        max_hops=record.max_hops,
        max_states=record.max_states,
        max_screenshot_bytes=record.max_screenshot_bytes,
        max_session_seconds=record.max_session_seconds,
        step_timeout_seconds=getattr(record, "step_timeout_seconds", None),
        safe_failure_reason=record.safe_failure_reason,
        trace_version=getattr(record, "trace_version", "legacy"),
        engine=getattr(record, "exploration_engine", "planner"),
        task_assessment=getattr(record, "task_assessment", None),
    )


@router.get("/policy", response_model=VisionPolicyReadResponse)
def get_policy(
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    policies: Annotated[VisionPolicies, Depends(vision_policies)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> VisionPolicyResponse:
    try:
        policy = policies.read(tenant_id, principal)
        return VisionPolicyReadResponse(**policy.model_dump(),
                                        input_policy_fingerprint=input_fingerprint(policy),
                                        agent_loop_enabled=settings.vision_agent_loop_enabled)
    except AuthorizationError as error:
        raise HTTPException(status_code=403, detail="Tenant access denied.") from error
    except VisionPolicyError as error:
        raise HTTPException(status_code=422, detail={"code": error.code}) from error


@router.get("/providers", response_model=VisionProvidersResponse)
def get_providers(
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    policies: Annotated[VisionPolicies, Depends(vision_policies)],
) -> VisionProvidersResponse:
    try:
        return VisionProvidersResponse(items=policies.providers(tenant_id, principal))
    except AuthorizationError as error:
        raise HTTPException(status_code=403, detail="Tenant access denied.") from error
    except VisionPolicyError as error:
        raise HTTPException(status_code=422, detail={"code": error.code}) from error


@router.put(
    "/policy", response_model=VisionPolicyReadResponse, dependencies=[Depends(require_csrf)],
)
def set_policy(
    payload: VisionPolicyResponse,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    policies: Annotated[VisionPolicies, Depends(vision_policies, scope="function")],
    correlation_id: Annotated[UUID, Depends(vision_policy_correlation_id)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> VisionPolicyResponse:
    try:
        updated = policies.update(
            tenant_id, principal,
            payload.model_dump(exclude={"input_policy_fingerprint", "agent_loop_enabled"}),
            correlation_id,
        )
        return VisionPolicyReadResponse(**updated.model_dump(),
                                        input_policy_fingerprint=input_fingerprint(updated),
                                        agent_loop_enabled=settings.vision_agent_loop_enabled)
    except AuthorizationError as error:
        raise HTTPException(status_code=403, detail="Tenant access denied.") from error
    except VisionPolicyError as error:
        code = 409 if error.code == "provider_not_configured" else 422
        raise HTTPException(status_code=code, detail={"code": error.code}) from error


@router.post(
    "/explorations", response_model=ExplorationResponse, status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_csrf)],
)
def submit_exploration(
    payload: SubmitExplorationRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[RequestVisualExploration, Depends(vision_submit, scope="function")],
) -> ExplorationResponse:
    if not payload.use_vision:
        raise HTTPException(status_code=422, detail="use_vision must be true for this endpoint")
    try:
        record = service.execute(
            tenant_id=tenant_id, principal=principal, project_id=payload.project_id,
            correlation_id=(payload.correlation_id
                            if "correlation_id" in payload.model_fields_set else None),
            target_url=payload.target_url, task_intent=payload.task_intent,
            idempotency_key=idempotency_key, expected_provider=payload.expected_provider,
            expected_model=payload.expected_model,
            expected_input_policy_fingerprint=payload.expected_input_policy_fingerprint,
            engine=payload.engine,
        )
        return _response(record)
    except AuthorizationError as error:
        raise HTTPException(status_code=404, detail="Project not found.") from error
    except VisionPolicyChanged as error:
        raise HTTPException(status_code=409, detail={"code": "vision_policy_changed"}) from error
    except VisionStateError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post(
    "/explorations/{session_id}/reload", response_model=ExplorationResponse,
    status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(require_csrf)],
)
def reload_exploration(
    session_id: UUID,
    payload: ReloadExplorationRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    service: Annotated[ReloadVisualExploration, Depends(vision_reload)],
) -> ExplorationResponse:
    try:
        return _response(service.execute(
            tenant_id=tenant_id, session_id=session_id, principal=principal,
            idempotency_key=idempotency_key, **payload.model_dump(),
        ))
    except AuthorizationError:
        raise HTTPException(404, "Visual exploration not found.") from None
    except VisionPolicyChanged:
        raise HTTPException(409, detail={"code": "vision_policy_changed"}) from None
    except VisionReloadUnavailable as error:
        raise HTTPException(409, detail={"code": str(error)}) from None
    except VisionStateError as error:
        raise HTTPException(422, detail=str(error)) from None


@router.get("/explorations/{session_id}", response_model=ExplorationResponse)
def get_exploration(
    session_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ExplorationResponse:
    with create_session_factory(settings)() as session:
        record = SqlAlchemyVisionRepository(session).get(tenant_id, session_id)
        try:
            if record is None:
                raise AuthorizationError("missing")
            require(actor_for_tenant(principal, tenant_id, record.project_id), Permission.READ)
        except AuthorizationError as error:
            raise HTTPException(status_code=404, detail="Visual exploration not found.") from error
        return _response(record)


@router.get("/explorations/{session_id}/trajectory", response_model=TrajectoryResponse)
def get_trajectory(
    session_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TrajectoryResponse:
    with create_session_factory(settings)() as session:
        try:
            snapshot = VisionTrajectory(SqlAlchemyVisionRepository(session)).read(
                tenant_id=tenant_id, principal=principal, session_id=session_id
            )
        except VisionTrajectoryNotFoundError as error:
            raise HTTPException(status_code=404, detail="Visual exploration not found.") from error
    return TrajectoryResponse.model_validate(snapshot)


@router.get("/explorations/{session_id}/actions", response_model=list[VisualActionResponse])
def list_actions(
    session_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[VisualActionResponse]:
    with create_session_factory(settings)() as session:
        repository = SqlAlchemyVisionRepository(session)
        record = repository.get(tenant_id, session_id)
        try:
            if record is None:
                raise AuthorizationError("missing")
            require(actor_for_tenant(principal, tenant_id, record.project_id), Permission.READ)
        except AuthorizationError as error:
            raise HTTPException(status_code=404, detail="Visual exploration not found.") from error
        return [
            VisualActionResponse(
                sequence=action.sequence,
                action=action.action,
                evidence_checksum=action.evidence_checksum,
            )
            for action in repository.list_actions(tenant_id, session_id)
        ]


def _replay_response(frame, actions) -> ReplayFrameResponse:
    return ReplayFrameResponse(
        id=frame.id,
        state_id=frame.state_id,
        sequence=frame.sequence,
        checksum=frame.checksum,
        size=frame.size,
        content_type=frame.content_type,
        captured_at=frame.captured_at,
        actions=[
            VisualActionResponse(
                sequence=action.sequence,
                action=action.action,
                evidence_checksum=action.evidence_checksum,
            )
            for action in actions
            if action.originating_state_id == frame.state_id
        ],
    )


@router.get("/explorations/{session_id}/replay-frames", response_model=ReplayFrameListResponse)
def list_replay_frames(
    session_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReplayFrameListResponse:
    with create_session_factory(settings)() as session:
        try:
            frames, actions = VisionReplay(
                SqlAlchemyVisionRepository(session),
                RustFSArtifactStore(settings),
                SqlAlchemyAuditEventRepository(session),
            ).list(tenant_id=tenant_id, principal=principal, session_id=session_id)
        except VisionReplayNotFoundError as error:
            raise HTTPException(status_code=404, detail="Visual exploration not found.") from error
    return ReplayFrameListResponse(items=[_replay_response(frame, actions) for frame in frames])


@router.get("/explorations/{session_id}/replay-frames/{frame_id}")
def get_replay_frame(
    session_id: UUID,
    frame_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    with transactional_session(create_session_factory(settings)) as session:
        try:
            content = VisionReplay(
                SqlAlchemyVisionRepository(session),
                RustFSArtifactStore(settings),
                SqlAlchemyAuditEventRepository(session),
            ).read(
                tenant_id=tenant_id, principal=principal, session_id=session_id, frame_id=frame_id
            )
        except (VisionReplayNotFoundError, ValueError, RuntimeError) as error:
            raise HTTPException(status_code=404, detail="Replay frame not found.") from error
    return Response(
        content=content,
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"},
    )


@router.delete(
    "/explorations/{session_id}/replay-frames/{frame_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_replay_frame(
    session_id: UUID,
    frame_id: UUID,
    payload: ReplayDeleteRequest,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    del payload
    with transactional_session(create_session_factory(settings)) as session:
        try:
            VisionReplay(
                SqlAlchemyVisionRepository(session),
                RustFSArtifactStore(settings),
                SqlAlchemyAuditEventRepository(session),
            ).delete_one(
                tenant_id=tenant_id, principal=principal, session_id=session_id, frame_id=frame_id
            )
        except VisionReplayNotFoundError as error:
            raise HTTPException(status_code=404, detail="Visual exploration not found.") from error
        except VisionReplayDeletionError as error:
            raise HTTPException(
                status_code=409, detail="Replay deletion is unavailable."
            ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/explorations/{session_id}/replay-frames", status_code=status.HTTP_204_NO_CONTENT)
def delete_replay_frames(
    session_id: UUID,
    payload: ReplayDeleteRequest,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    del payload
    with transactional_session(create_session_factory(settings)) as session:
        try:
            VisionReplay(
                SqlAlchemyVisionRepository(session),
                RustFSArtifactStore(settings),
                SqlAlchemyAuditEventRepository(session),
            ).delete_all(tenant_id=tenant_id, principal=principal, session_id=session_id)
        except VisionReplayNotFoundError as error:
            raise HTTPException(status_code=404, detail="Visual exploration not found.") from error
        except VisionReplayDeletionError as error:
            raise HTTPException(
                status_code=409, detail="Replay deletion is unavailable."
            ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _session_activities(
    session_id: UUID,
    tenant_id: str,
    principal: Principal,
    settings: Settings,
    after: datetime | None = None,
) -> list[ActivityResponse]:
    """Load only one authorized session's independently redacted progress records."""
    with create_session_factory(settings)() as session:
        vision = SqlAlchemyVisionRepository(session)
        record = vision.get(tenant_id, session_id)
        try:
            if record is None:
                raise AuthorizationError("missing")
            require(actor_for_tenant(principal, tenant_id, record.project_id), Permission.READ)
        except AuthorizationError as error:
            raise HTTPException(status_code=404, detail="Visual exploration not found.") from error
        events = SqlAlchemyActivityEventRepository(session).list(
            tenant_id, visual_exploration_session_id=session_id, after=after
        )
    return [ActivityResponse.model_validate(event, from_attributes=True) for event in events]


@router.get(
    "/explorations/{session_id}/activities",
    response_model=list[ActivityResponse],
)
def list_exploration_activities(
    session_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
    after: datetime | None = None,
) -> list[ActivityResponse]:
    return _session_activities(session_id, tenant_id, principal, settings, after)


@router.get("/explorations/{session_id}/activities/stream")
async def stream_exploration_activities(
    session_id: UUID,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    tenant_id: Annotated[str, Depends(current_tenant)] = "",
    principal: Annotated[Principal, Depends(current_principal)] = None,  # type: ignore[assignment]
    settings: Annotated[Settings, Depends(get_settings)] = None,  # type: ignore[assignment]
) -> StreamingResponse:
    """Stream one authorized session's safe activity history, then five-second updates."""
    initial = _session_activities(session_id, tenant_id, principal, settings)
    seen = {str(event.id) for event in initial}
    cursor = max((event.occurred_at for event in initial), default=None)
    if last_event_id:
        try:
            resume_at = next(
                index for index, event in enumerate(initial) if str(event.id) == last_event_id
            )
            initial = initial[resume_at + 1 :]
        except StopIteration:
            pass

    async def events():
        for event in initial:
            yield _sse_event(event)
        nonlocal cursor
        while True:
            await asyncio.sleep(5)
            after = None if cursor is None else cursor - STREAM_CURSOR_LOOKBACK
            try:
                current = await asyncio.to_thread(
                    _session_activities, session_id, tenant_id, principal, settings, after
                )
            except Exception:
                # A failed refresh closes the stream so EventSource can use polling fallback.
                return
            fresh = [event for event in current if str(event.id) not in seen]
            for event in fresh:
                seen.add(str(event.id))
                cursor = event.occurred_at if cursor is None else max(cursor, event.occurred_at)
                yield _sse_event(event)
            yield ": keepalive\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-store", "X-Accel-Buffering": "no",
    })


@router.get(
    "/explorations/{session_id}/debug-evidence",
    response_model=list[DebugEvidenceMetadataResponse],
)
def list_debug_evidence(
    session_id: UUID,
    response: Response,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[DebugEvidenceMetadataResponse]:
    response.headers["Cache-Control"] = "no-store"
    with transactional_session(create_session_factory(settings)) as session:
        try:
            records = ReadVisionDebugEvidence(
                SqlAlchemyVisionRepository(session),
                SqlAlchemyAuditEventRepository(session),
                key=settings.vision_debug_evidence_encryption_key,
                key_id=settings.vision_debug_evidence_key_id,
                previous_key=settings.vision_debug_evidence_previous_encryption_key,
                previous_key_id=settings.vision_debug_evidence_previous_key_id,
            ).list(tenant_id=tenant_id, principal=principal, session_id=session_id)
        except DebugEvidenceNotFoundError as error:
            raise HTTPException(status_code=404, detail="Visual exploration not found.") from error
    return [DebugEvidenceMetadataResponse.model_validate(item.__dict__) for item in records]


@router.get(
    "/explorations/{session_id}/debug-evidence/{evidence_id}",
    response_model=DebugEvidencePayloadResponse,
)
def get_debug_evidence(
    session_id: UUID,
    evidence_id: UUID,
    response: Response,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DebugEvidencePayloadResponse:
    response.headers["Cache-Control"] = "no-store"
    with transactional_session(create_session_factory(settings)) as session:
        try:
            record = ReadVisionDebugEvidence(
                SqlAlchemyVisionRepository(session),
                SqlAlchemyAuditEventRepository(session),
                key=settings.vision_debug_evidence_encryption_key,
                key_id=settings.vision_debug_evidence_key_id,
                previous_key=settings.vision_debug_evidence_previous_encryption_key,
                previous_key_id=settings.vision_debug_evidence_previous_key_id,
            ).read(
                tenant_id=tenant_id,
                principal=principal,
                session_id=session_id,
                evidence_id=evidence_id,
            )
        except DebugEvidenceNotFoundError as error:
            raise HTTPException(status_code=404, detail="Debug evidence not found.") from error
    return DebugEvidencePayloadResponse.model_validate(record.__dict__)


@router.get("/explorations", response_model=ExplorationListResponse)
def list_explorations(
    project_id: UUID | None = None,
    tenant_id: Annotated[str, Depends(current_tenant)] = "",
    principal: Annotated[Principal, Depends(current_principal)] = None,  # type: ignore[assignment]
    settings: Annotated[Settings, Depends(get_settings)] = None,  # type: ignore[assignment]
) -> ExplorationListResponse:
    with create_session_factory(settings)() as session:
        records = SqlAlchemyVisionRepository(session).list(tenant_id, project_id)
        visible = []
        for record in records:
            try:
                require(actor_for_tenant(principal, tenant_id, record.project_id), Permission.READ)
            except AuthorizationError:
                continue
            visible.append(_response(record))
    return ExplorationListResponse(items=visible, total=len(visible))


def _results(session, settings):
    return VisionResults(
        SqlAlchemyVisionRepository(session),
        SqlAlchemyVisualTraceRepository(session),
        RustFSArtifactStore(settings),
        SqlAlchemyAuditEventRepository(session),
    )


@router.get("/explorations/{session_id}/trace")
def get_trace(
    session_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
    after_sequence: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    revision: str | None = Query(default=None, pattern="^[a-f0-9]{64}$"),
):
    with transactional_session(create_session_factory(settings)) as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        try:
            data = _results(session, settings).read_trace(
                tenant_id=tenant_id,
                principal=principal,
                session_id=session_id,
                after_sequence=after_sequence,
                limit=limit,
                revision=revision,
            )
        except VisionReplayNotFoundError:
            raise HTTPException(404, "Visual exploration not found.") from None
        except VisionRevisionChanged:
            raise HTTPException(409, "Trace changed; restart pagination.") from None
    return JSONResponse(data, headers={"Cache-Control": "private, no-store"})


@router.get("/explorations/{session_id}/locators")
def get_locators(
    session_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
    status: Literal["verified", "ambiguous", "not_found", "stale", "unsupported", "redacted"]
    | None = None,
    after_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=100),
):
    with transactional_session(create_session_factory(settings)) as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        try:
            data = _results(session, settings).locators(
                tenant_id=tenant_id,
                principal=principal,
                session_id=session_id,
                status=status,
                after_id=after_id,
                limit=limit,
            )
        except VisionReplayNotFoundError:
            raise HTTPException(404, "Visual exploration not found.") from None
    return JSONResponse(data, headers={"Cache-Control": "private, no-store"})


@router.get("/explorations/{session_id}/result")
@router.get("/explorations/{session_id}/result/export")
def get_result(
    session_id: UUID,
    request: Request,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    with transactional_session(create_session_factory(settings)) as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        try:
            data = _results(session, settings).result(
                tenant_id=tenant_id,
                principal=principal,
                session_id=session_id,
            )
        except VisionReplayNotFoundError:
            raise HTTPException(404, "Visual exploration not found.") from None
    headers = {"Cache-Control": "private, no-store"}
    if request.url.path.endswith("/export"):
        headers["Content-Disposition"] = f'attachment; filename="vision-{session_id}.json"'
    return JSONResponse(data, headers=headers)


class AgentTaskConsistencyResponse(BaseModel):
    """Advisory agreement report; agreement is not proof that a status is correct."""

    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["v1"]
    session_id: UUID
    group_sessions: int
    assessed_sessions: int
    status_counts: dict[str, int]
    modal_status: str | None
    modal_count: int
    agreement_rate: float | None
    source_status: str | None
    source_is_modal: bool
    threshold: float
    small_sample: bool
    eligible: bool
    reasons: list[Literal["assessment_inconsistent", "modal_not_achieved", "source_not_modal"]]
    advisory: Literal[True]
    notice: str


@router.get(
    "/explorations/{session_id}/consistency", response_model=AgentTaskConsistencyResponse
)
def get_consistency(
    session_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    with transactional_session(create_session_factory(settings)) as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        try:
            data = read_consistency(
                SqlAlchemyVisionRepository(session),
                tenant_id=tenant_id,
                principal=principal,
                session_id=session_id,
                threshold=settings.agent_task_consistency_threshold,
            )
        except VisionReplayNotFoundError:
            raise HTTPException(404, "Visual exploration not found.") from None
    return JSONResponse(data, headers={"Cache-Control": "private, no-store"})


class AgentTaskDraftRequest(BaseModel):
    """ADR-047 Q1: one typed value per `type` step, in step order.

    Parsed by hand in the route (never as a FastAPI body model) so that no validation error can
    echo a value back; the values appear in nothing but the draft source.
    """

    model_config = ConfigDict(extra="forbid")
    values: list[str] = Field(default_factory=list, max_length=200)


class AgentTaskDraftResponse(BaseModel):
    """Identity and state only: the source (and every value in it) is read with `GET` draft."""

    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    draft_id: UUID
    correlation_id: UUID
    state: str
    title: str
    source_hash: str
    contains_test_values: bool
    owned_test_target: bool
    created: bool


# Codes about what the caller typed are 422; the rest are about the session or the project (409).
_DRAFT_INPUT_CODES = frozenset(
    {
        "input_value_missing",
        "input_value_mismatch",
        "input_value_rejected_by_source_policy",
    }
)


def _draft_refusal(error: AgentTaskDraftRefused) -> HTTPException:
    """The one mapping of a refusal to a status and a `detail`; it never holds a value."""
    detail = {"code": error.code}
    if error.step_index is not None:
        detail["step_index"] = error.step_index
    if error.operation_id is not None:
        detail["operation_id"] = str(error.operation_id)
    if error.report is not None:
        detail["consistency"] = error.report
    return HTTPException(422 if error.code in _DRAFT_INPUT_CODES else 409, detail=detail)


@router.post(
    "/explorations/{session_id}/test-draft",
    response_model=AgentTaskDraftResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_agent_task_draft(
    session_id: UUID,
    response: Response,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
    payload: Annotated[Any, Body()] = None,
):
    """A reviewable Playwright draft from a completed, achieved agent-loop session (ADR-047).

    The key is required like on `revised-draft`, but a replay is recognised by the session and its
    trace alone, so the key is not stored and no value is ever hashed or compared.
    """
    del idempotency_key
    try:
        body = AgentTaskDraftRequest.model_validate({} if payload is None else payload)
    except ValidationError:
        # `from None` and a fixed detail: a pydantic error would carry the offending input.
        raise HTTPException(422, detail={"code": "request_invalid"}) from None
    with transactional_session(create_session_factory(settings)) as session:
        use_case = CreateAgentTaskDraft(
            SqlAlchemyVisionRepository(session),
            SqlAlchemyVisualTraceRepository(session),
            SqlAlchemyGenerationRepository(session),
            SqlAlchemyAuditEventRepository(session),
            consistency_threshold=settings.agent_task_consistency_threshold,
        )
        try:
            result = use_case.execute(
                tenant_id=tenant_id, principal=principal, session_id=session_id,
                input_values=body.values,
                correlation_id=vision_policy_correlation_id(),
            )
        except AgentTaskDraftNotFound:
            raise HTTPException(404, "Visual exploration not found.") from None
        except AgentTaskDraftRefused as error:
            raise _draft_refusal(error) from None
        except GenerationStateError:
            raise HTTPException(409, detail={"code": "idempotency_key_conflict"}) from None
    provenance = result.draft.provenance
    if not result.created:
        response.status_code = status.HTTP_200_OK
    return AgentTaskDraftResponse(
        request_id=result.request.id,
        draft_id=result.draft.id,
        correlation_id=result.draft.correlation_id,
        state=result.draft.state,
        title=result.draft.title,
        source_hash=result.draft.source_hash,
        contains_test_values=provenance.get("contains_test_values") is True,
        owned_test_target=provenance.get("owned_test_target") is True,
        created=result.created,
    )


class AgentTaskTypeStep(BaseModel):
    """Length only: no value, no ref, no id. `locator_name` is the verified locator's name."""

    model_config = ConfigDict(extra="forbid")
    step_index: int
    locator_name: str
    text_chars: int


class AgentTaskDraftInputsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owned_test_target: bool
    has_type_steps: bool
    type_steps: list[AgentTaskTypeStep]


@router.get(
    "/explorations/{session_id}/test-draft/inputs",
    response_model=AgentTaskDraftInputsResponse,
)
def get_agent_task_draft_inputs(
    session_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    """The length each `type` step expects, so the requester can type the values `POST` needs.

    Same session, tenant, permission and trace checks as `POST`; empty unless the project allows
    owned test targets. Nothing is logged or audited: the answer is read-only.
    """
    with transactional_session(create_session_factory(settings)) as session:
        use_case = ReadAgentTaskDraftInputs(
            SqlAlchemyVisionRepository(session),
            SqlAlchemyVisualTraceRepository(session),
            SqlAlchemyGenerationRepository(session),
        )
        try:
            result = use_case.execute(
                tenant_id=tenant_id, principal=principal, session_id=session_id
            )
        except AgentTaskDraftNotFound:
            raise HTTPException(404, "Visual exploration not found.") from None
        except AgentTaskDraftRefused as error:
            raise _draft_refusal(error) from None
    body = AgentTaskDraftInputsResponse(
        owned_test_target=result.owned_test_target,
        has_type_steps=result.has_type_steps,
        type_steps=[
            AgentTaskTypeStep(step_index=index, locator_name=name, text_chars=chars)
            for index, name, chars in result.type_steps
        ],
    )
    return JSONResponse(
        body.model_dump(mode="json"), headers={"Cache-Control": "private, no-store"}
    )


@router.get("/explorations/{session_id}/operation-frames/{frame_id}")
def get_operation_frame(
    session_id: UUID,
    frame_id: UUID,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    with transactional_session(create_session_factory(settings)) as session:
        try:
            content, content_type = _results(session, settings).read_frame(
                tenant_id=tenant_id,
                principal=principal,
                session_id=session_id,
                frame_id=frame_id,
            )
        except (VisionReplayNotFoundError, ValueError, RuntimeError):
            raise HTTPException(404, "Operation frame unavailable.") from None
    return Response(
        content, media_type=content_type, headers={"Cache-Control": "private, no-store"}
    )


@router.delete("/explorations/{session_id}/operation-frames/{frame_id}", status_code=204)
@router.delete("/explorations/{session_id}/operation-frames", status_code=204)
def delete_operation_frames(
    session_id: UUID,
    payload: ReplayDeleteRequest,
    tenant_id: Annotated[str, Depends(current_tenant)],
    principal: Annotated[Principal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
    frame_id: UUID | None = None,
):
    del payload
    failed = False
    with transactional_session(create_session_factory(settings)) as session:
        try:
            _results(session, settings).delete_frames(
                tenant_id=tenant_id,
                principal=principal,
                session_id=session_id,
                frame_id=frame_id,
            )
        except VisionReplayNotFoundError:
            raise HTTPException(404, "Visual exploration not found.") from None
        except VisionReplayDeletionError:
            # Preserve audit and any prior successful tombstones when a later object fails.
            failed = True
    if failed:
        raise HTTPException(409, "Operation evidence deletion is unavailable.")
    return Response(status_code=204)
