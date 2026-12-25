"""SQLAlchemy schema; business rules remain in ``domain``."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TenantRecord:
    tenant_id: Mapped[str] = mapped_column(String(200), index=True)


class UserModel(Base):
    """A person identity; tenancy and authorization grants live in memberships."""

    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    force_password_change: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TenantMembershipModel(TenantRecord, Base):
    __tablename__ = "tenant_memberships"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", name="uq_tenant_memberships_user"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SessionModel(Base):
    """Opaque tokens are represented only by their SHA-256 digest."""

    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    tenant_id: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    csrf_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ConfigurationModel(TenantRecord, Base):
    """Non-secret configuration, scoped for a future tenant-admin UI."""

    __tablename__ = "configs"
    __table_args__ = (UniqueConstraint("tenant_id", "key"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    key: Mapped[str] = mapped_column(String(200))
    value: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)


class ProjectModel(TenantRecord, Base):
    __tablename__ = "projects"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(200))
    default_target: Mapped[str] = mapped_column(String(32))


class TestCaseModel(TenantRecord, Base):
    __tablename__ = "test_cases"
    id: Mapped[str] = mapped_column(String(200), primary_key=True)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"))
    target_type: Mapped[str] = mapped_column(String(32))
    revision: Mapped[str] = mapped_column(String(128))
    specification: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    name: Mapped[str] = mapped_column(String(200), nullable=False, default="")


class ProjectExecutionPolicyModel(TenantRecord, Base):
    __tablename__ = "project_execution_policies"
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    allowed_origins: Mapped[list[str]] = mapped_column(JSONB, default=list)
    vision_max_hops: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    vision_max_states: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    # ADR-046: the owner declares this project a test environment they own (dev/staging), which
    # lets the agent-loop engine submit forms there. Default false keeps the read-only rules.
    vision_owned_test_target: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false",
    )


class VisualExplorationSessionModel(TenantRecord, Base):
    """Advisory-session metadata; screenshots never persist here."""

    __tablename__ = "visual_exploration_sessions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key"),
        UniqueConstraint("tenant_id", "project_id", "id", name="uq_visual_session_scope"),
        CheckConstraint(
            "exploration_engine IN ('planner', 'agent_loop')",
            name="ck_visual_session_exploration_engine",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    correlation_id: Mapped[UUID] = mapped_column(index=True)
    target_url: Mapped[str] = mapped_column(Text)
    intent_hash: Mapped[str] = mapped_column(String(64))
    encrypted_task_intent: Mapped[str] = mapped_column(Text)
    intent_retention_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    state: Mapped[str] = mapped_column(String(32), index=True)
    policy_version: Mapped[str] = mapped_column(String(100))
    provider: Mapped[str] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(200))
    prompt_version: Mapped[str] = mapped_column(String(100))
    model_input_policy: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    max_steps: Mapped[int] = mapped_column(Integer)
    max_hops: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    max_states: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    max_screenshot_bytes: Mapped[int] = mapped_column(Integer)
    max_session_seconds: Mapped[int] = mapped_column(Integer)
    step_timeout_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_cost_usd: Mapped[str] = mapped_column(String(32))
    max_requests_per_minute: Mapped[int] = mapped_column(Integer)
    trace_version: Mapped[str] = mapped_column(
        String(20), default="legacy", server_default="legacy"
    )
    exploration_engine: Mapped[str] = mapped_column(
        String(20), nullable=False, default="planner", server_default="planner"
    )
    # ADR-046: advisory end-of-task assessment of an agent-loop session; never a test verdict.
    task_assessment: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    lease_owner: Mapped[UUID | None] = mapped_column(nullable=True)
    fencing_token: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_operation_sequence: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    safe_failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class VisualActionProposalModel(TenantRecord, Base):
    """Immutable, schema-validated candidate actions without raw image content."""

    __tablename__ = "visual_action_proposals"
    __table_args__ = (UniqueConstraint("session_id", "sequence"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("visual_exploration_sessions.id"), index=True
    )
    originating_state_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("visual_exploration_states.id"), nullable=True, index=True
    )
    correlation_id: Mapped[UUID] = mapped_column(index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    action: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    target_binding: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    evidence_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    policy_version: Mapped[str] = mapped_column(String(100))
    provider: Mapped[str] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(200))
    prompt_version: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class CodexBridgeJobModel(TenantRecord, Base):
    """Scoped metadata only; filesystem payloads are never copied into this table."""

    __tablename__ = "codex_bridge_jobs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "session_id"],
            ["visual_exploration_sessions.tenant_id", "visual_exploration_sessions.project_id",
             "visual_exploration_sessions.id"], name="fk_codex_job_session",
        ),
        UniqueConstraint("session_id", "request_sequence", name="uq_codex_job_sequence"),
        CheckConstraint("request_sequence BETWEEN 1 AND 20 AND fencing_token > 0",
                        name="ck_codex_job_sequence"),
        CheckConstraint("stage IN ('dom', 'image')", name="ck_codex_job_stage"),
        CheckConstraint(
            "status IN ('queued', 'claimed', 'running', 'completed',"
            " 'failed', 'cancelled', 'expired')",
            name="ck_codex_job_status",
        ),
        CheckConstraint("deadline > created_at AND updated_at >= created_at",
                        name="ck_codex_job_times"),
        Index("ix_codex_job_scope", "tenant_id", "project_id", "session_id"),
        CheckConstraint("dom_element_count IS NULL OR dom_element_count BETWEEN 0 AND 100",
                        name="ck_codex_dom_count"),
    )
    job_id: Mapped[UUID] = mapped_column(primary_key=True)
    bridge_id: Mapped[UUID] = mapped_column(index=True)
    project_id: Mapped[UUID] = mapped_column()
    session_id: Mapped[UUID] = mapped_column()
    correlation_id: Mapped[UUID] = mapped_column(index=True)
    fencing_token: Mapped[int] = mapped_column(Integer)
    request_sequence: Mapped[int] = mapped_column(Integer)
    observation_id: Mapped[UUID] = mapped_column()
    snapshot_id: Mapped[UUID] = mapped_column()
    state_fingerprint: Mapped[str] = mapped_column(String(64))
    stage: Mapped[str] = mapped_column(String(10))
    request_hash: Mapped[str] = mapped_column(String(64))
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    response_hash: Mapped[str | None] = mapped_column(String(64))
    safe_reason: Mapped[str | None] = mapped_column(String(64))
    usage: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    cli_version: Mapped[str | None] = mapped_column(String(32))
    actual_model: Mapped[str | None] = mapped_column(String(200))
    dom_sha256: Mapped[str | None] = mapped_column(String(64))
    dom_element_count: Mapped[int | None] = mapped_column(Integer)


class VisualExplorationStateModel(TenantRecord, Base):
    """Safe BFS checkpoint metadata; replay actions and screenshots stay out of the DB."""

    __tablename__ = "visual_exploration_states"
    __table_args__ = (UniqueConstraint("session_id", "id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("visual_exploration_sessions.id"), index=True
    )
    parent_id: Mapped[UUID | None] = mapped_column(nullable=True, index=True)
    hop: Mapped[int] = mapped_column(Integer)
    screenshot_checksum: Mapped[str] = mapped_column(String(64))
    checkpoint: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    page_inventory: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class VisualReplayFrameModel(TenantRecord, Base):
    """Private, persistent screenshot metadata for an advisory Vision state."""

    __tablename__ = "visual_replay_frames"
    __table_args__ = (
        UniqueConstraint("session_id", "state_id", name="uq_visual_replay_frame_state"),
        Index(
            "ix_visual_replay_frames_tenant_session_sequence",
            "tenant_id",
            "session_id",
            "sequence",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("visual_exploration_sessions.id"), index=True
    )
    state_id: Mapped[UUID] = mapped_column(ForeignKey("visual_exploration_states.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VisualTrajectoryEdgeModel(TenantRecord, Base):
    """Append-only, redacted parent/proposal/outcome links for Vision exploration."""

    __tablename__ = "visual_trajectory_edges"
    __table_args__ = (
        UniqueConstraint(
            "session_id", "proposal_id", "attempt", name="uq_visual_trajectory_attempt"
        ),
        Index("ix_visual_trajectory_edges_tenant_session", "tenant_id", "session_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("visual_exploration_sessions.id"), index=True
    )
    parent_state_id: Mapped[UUID] = mapped_column(
        ForeignKey("visual_exploration_states.id"), index=True
    )
    proposal_id: Mapped[UUID] = mapped_column(ForeignKey("visual_action_proposals.id"), index=True)
    child_state_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("visual_exploration_states.id"), nullable=True, index=True
    )
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    action: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    confidence: Mapped[float] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    outcome_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    url_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    url_change: Mapped[str] = mapped_column(String(32), nullable=False, default="unavailable")
    child_screenshot_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class VisionDebugEvidenceModel(TenantRecord, Base):
    """Encrypted privileged diagnostics; never use this model in normal Vision reads."""

    __tablename__ = "vision_debug_evidence"
    __table_args__ = (
        UniqueConstraint("session_id", "state_id", "attempt_key", name="uq_vision_debug_attempt"),
        Index("ix_vision_debug_evidence_tenant_session", "tenant_id", "session_id"),
        Index("ix_vision_debug_evidence_retention", "retention_until", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("visual_exploration_sessions.id"), index=True
    )
    correlation_id: Mapped[UUID] = mapped_column(index=True)
    state_id: Mapped[UUID | None] = mapped_column(nullable=True, index=True)
    attempt_key: Mapped[str] = mapped_column(String(200), nullable=False)
    diagnostic_code: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(100), nullable=False)
    encrypted_payload: Mapped[str] = mapped_column(Text, nullable=False)
    key_id: Mapped[str] = mapped_column(String(100), nullable=False)
    payload_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_byte_count: Mapped[int] = mapped_column(Integer, nullable=False)
    redaction_version: Mapped[str] = mapped_column(String(100), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    retention_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VisualOperationModel(TenantRecord, Base):
    __tablename__ = "visual_operations"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "session_id", "sequence", name="uq_visual_operation_sequence"
        ),
        UniqueConstraint("tenant_id", "session_id", "id", name="uq_visual_operation_scope"),
        UniqueConstraint(
            "tenant_id", "session_id", "proposal_id", "attempt", name="uq_visual_operation_attempt"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "session_id"],
            [
                "visual_exploration_sessions.tenant_id",
                "visual_exploration_sessions.project_id",
                "visual_exploration_sessions.id",
            ],
            name="fk_visual_operation_session",
        ),
        CheckConstraint("sequence > 0 AND attempt > 0", name="ck_visual_operation_sequence"),
        Index("ix_visual_operations_timeline", "tenant_id", "project_id", "session_id", "sequence"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    project_id: Mapped[UUID] = mapped_column()
    session_id: Mapped[UUID] = mapped_column()
    sequence: Mapped[int] = mapped_column(Integer)
    attempt: Mapped[int] = mapped_column(Integer)
    state_id: Mapped[UUID | None] = mapped_column(ForeignKey("visual_exploration_states.id"))
    proposal_id: Mapped[UUID | None] = mapped_column(ForeignKey("visual_action_proposals.id"))
    status: Mapped[str] = mapped_column(String(32))
    fencing_token: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict[str, object]] = mapped_column(JSON)


class VisualOperationFrameModel(TenantRecord, Base):
    __tablename__ = "visual_operation_frames"
    __table_args__ = (
        UniqueConstraint("operation_id", "role", name="uq_visual_operation_frame_role"),
        UniqueConstraint("tenant_id", "session_id", "id", name="uq_visual_operation_frame_scope"),
        ForeignKeyConstraint(
            ["tenant_id", "session_id", "operation_id"],
            ["visual_operations.tenant_id", "visual_operations.session_id", "visual_operations.id"],
            name="fk_visual_operation_frame_operation",
        ),
        CheckConstraint("role IN ('before', 'after')", name="ck_visual_operation_frame_role"),
        Index("ix_visual_operation_frames_session", "tenant_id", "project_id", "session_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    project_id: Mapped[UUID] = mapped_column()
    session_id: Mapped[UUID] = mapped_column()
    operation_id: Mapped[UUID] = mapped_column()
    role: Mapped[str] = mapped_column(String(10))
    checksum: Mapped[str] = mapped_column(String(64))
    byte_count: Mapped[int] = mapped_column(Integer)
    content_type: Mapped[str] = mapped_column(String(100))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    storage_key: Mapped[str] = mapped_column(Text)


class VisualLocatorEvidenceModel(TenantRecord, Base):
    __tablename__ = "visual_locator_evidence"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "session_id", "operation_id"],
            ["visual_operations.tenant_id", "visual_operations.session_id", "visual_operations.id"],
            name="fk_visual_locator_operation",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "session_id", "originating_frame_id"],
            [
                "visual_operation_frames.tenant_id",
                "visual_operation_frames.session_id",
                "visual_operation_frames.id",
            ],
            name="fk_visual_locator_frame",
        ),
        Index("ix_visual_locator_session", "tenant_id", "project_id", "session_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    project_id: Mapped[UUID] = mapped_column()
    session_id: Mapped[UUID] = mapped_column()
    operation_id: Mapped[UUID] = mapped_column()
    state_id: Mapped[UUID] = mapped_column(ForeignKey("visual_exploration_states.id"))
    proposal_id: Mapped[UUID] = mapped_column(ForeignKey("visual_action_proposals.id"))
    originating_frame_id: Mapped[UUID] = mapped_column()
    status: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict[str, object]] = mapped_column(JSON)


class VisualLocatorHandoffModel(TenantRecord, Base):
    __tablename__ = "visual_locator_handoffs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "session_id", "version", name="uq_visual_handoff_version"),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "session_id"],
            [
                "visual_exploration_sessions.tenant_id",
                "visual_exploration_sessions.project_id",
                "visual_exploration_sessions.id",
            ],
            name="fk_visual_handoff_session",
        ),
        Index("ix_visual_handoff_generation", "tenant_id", "project_id", "generation_request_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    project_id: Mapped[UUID] = mapped_column()
    session_id: Mapped[UUID] = mapped_column()
    version: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The reciprocal request FK is inserted after the immutable handoff exists.
    generation_request_id: Mapped[UUID | None] = mapped_column(nullable=True)


class VisualAgentStepModel(TenantRecord, Base):
    """One agent-loop step: the model's reasoning fields plus what the code ran or skipped."""

    __tablename__ = "visual_agent_steps"
    __table_args__ = (
        UniqueConstraint("session_id", "step_index", name="uq_visual_agent_step_index"),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "session_id"],
            [
                "visual_exploration_sessions.tenant_id",
                "visual_exploration_sessions.project_id",
                "visual_exploration_sessions.id",
            ],
            name="fk_visual_agent_step_session",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column()
    session_id: Mapped[UUID] = mapped_column()
    step_index: Mapped[int] = mapped_column(Integer)
    snapshot_version: Mapped[int] = mapped_column(Integer)
    evaluation_previous_goal: Mapped[str] = mapped_column(Text)
    memory: Mapped[str] = mapped_column(Text)
    next_goal: Mapped[str] = mapped_column(Text)
    actions: Mapped[list[dict[str, object]]] = mapped_column(JSONB)
    operation_ids: Mapped[list[str]] = mapped_column(JSONB)
    stop_reason: Mapped[str | None] = mapped_column(String(80), nullable=True)
    job_id: Mapped[UUID | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class GenerationRequestModel(TenantRecord, Base):
    __tablename__ = "generation_requests"
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    correlation_id: Mapped[UUID] = mapped_column(index=True)
    target_url: Mapped[str] = mapped_column(Text)
    redacted_request: Mapped[str] = mapped_column(Text)
    request_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(32), index=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(200))
    vision_handoff_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("visual_locator_handoffs.id"), nullable=True, index=True
    )


class GeneratedTestDraftModel(TenantRecord, Base):
    __tablename__ = "generated_test_drafts"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    planning_request_id: Mapped[UUID] = mapped_column(
        ForeignKey("generation_requests.id"), unique=True
    )
    correlation_id: Mapped[UUID] = mapped_column(index=True)
    state: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(200))
    playwright_test_source: Mapped[str] = mapped_column(Text)
    source_hash: Mapped[str] = mapped_column(String(64))
    assumptions: Mapped[list[str]] = mapped_column(JSONB, default=list)
    stop_conditions: Mapped[list[str]] = mapped_column(JSONB, default=list)
    provenance: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    linked_test_case_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    linked_run_id: Mapped[UUID | None] = mapped_column(nullable=True)


class GeneratedTestDecisionModel(TenantRecord, Base):
    __tablename__ = "generated_test_decisions"
    __table_args__ = (UniqueConstraint("draft_id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    draft_id: Mapped[UUID] = mapped_column(ForeignKey("generated_test_drafts.id"))
    approved: Mapped[bool] = mapped_column()
    decided_by: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class TestRunModel(TenantRecord, Base):
    __tablename__ = "test_runs"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"))
    test_case_id: Mapped[str] = mapped_column(ForeignKey("test_cases.id"))
    revision: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(32), index=True)
    correlation_id: Mapped[UUID] = mapped_column(index=True)
    request: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    result: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC), index=True
    )


class ArtifactModel(TenantRecord, Base):
    __tablename__ = "artifacts"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("test_runs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(100))
    uri: Mapped[str] = mapped_column(Text)
    checksum: Mapped[str] = mapped_column(String(128))
    size: Mapped[int] = mapped_column()
    content_type: Mapped[str | None] = mapped_column(String(200))
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentProposalModel(TenantRecord, Base):
    __tablename__ = "agent_proposals"
    __table_args__ = (UniqueConstraint("id", "proposal_version"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("test_runs.id"))
    correlation_id: Mapped[UUID] = mapped_column(index=True)
    kind: Mapped[str] = mapped_column(String(50))
    proposal_version: Mapped[int] = mapped_column(default=1)
    summary: Mapped[str] = mapped_column(Text)
    proposal: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RunReportModel(TenantRecord, Base):
    __tablename__ = "run_reports"
    __table_args__ = (UniqueConstraint("tenant_id", "run_id", "report_version"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("test_runs.id", ondelete="CASCADE"), index=True)
    correlation_id: Mapped[UUID] = mapped_column(index=True)
    report_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(100), nullable=False)
    deterministic_status: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    payload: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    provenance: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ApprovalModel(TenantRecord, Base):
    __tablename__ = "approvals"
    __table_args__ = (UniqueConstraint("proposal_id", "proposal_version"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    proposal_id: Mapped[UUID] = mapped_column(ForeignKey("agent_proposals.id"))
    proposal_version: Mapped[int] = mapped_column()
    approved: Mapped[bool] = mapped_column()
    decided_by: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuditEventModel(TenantRecord, Base):
    __tablename__ = "audit_events"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor: Mapped[str] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(200))
    entity_type: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[UUID] = mapped_column(index=True)
    correlation_id: Mapped[UUID] = mapped_column(index=True)


class ActivityEventModel(TenantRecord, Base):
    __tablename__ = "activity_events"
    __table_args__ = (
        Index("ix_activity_events_run_timeline", "tenant_id", "run_id", "occurred_at"),
        Index(
            "ix_activity_events_correlation_timeline",
            "tenant_id",
            "correlation_id",
            "occurred_at",
        ),
        Index(
            "ix_activity_events_vision_session_timeline",
            "tenant_id",
            "visual_exploration_session_id",
            "occurred_at",
        ),
        UniqueConstraint(
            "visual_exploration_session_id", "progress_key", name="uq_activity_vision_progress"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("test_runs.id", ondelete="CASCADE"), nullable=True
    )
    visual_exploration_session_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("visual_exploration_sessions.id"), nullable=True
    )
    progress_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    correlation_id: Mapped[UUID] = mapped_column(index=True)
    source: Mapped[str] = mapped_column(String(32))
    stage: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(32))
    safe_summary: Mapped[str] = mapped_column(Text)
    event_metadata: Mapped[dict[str, object]] = mapped_column("metadata", JSONB, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class OutboxEventModel(TenantRecord, Base):
    """For `test.run.requested.v1` the claim columns form the dispatch queue (ADR-053):
    `published_at` there means "dispatch finished", and `claimed_by`/`lease_expires_at`
    mark the worker currently holding the event."""

    __tablename__ = "outbox_events"
    __table_args__ = (
        Index("ix_outbox_events_unpublished", "published_at"),
        Index(
            "ix_outbox_events_dispatchable",
            "created_at",
            postgresql_where=text(
                "published_at IS NULL AND event_type = 'test.run.requested.v1'"
            ),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    event_type: Mapped[str] = mapped_column(String(200))
    schema_version: Mapped[str] = mapped_column(String(20))
    correlation_id: Mapped[UUID] = mapped_column(index=True)
    causation_id: Mapped[UUID | None] = mapped_column()
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True)
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    claimed_by: Mapped[str | None] = mapped_column(String(100))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Exception class name only (ADR-051); never a message.
    last_error: Mapped[str | None] = mapped_column(String(200))


class ChecklistUploadModel(TenantRecord, Base):
    """The original uploaded file (kept in RustFS); `state` is stored / parsed / deleted."""

    __tablename__ = "checklist_uploads"
    __table_args__ = (
        Index("ix_checklist_uploads_project_created", "tenant_id", "project_id", "created_at"),
        # A deleted upload frees its sha256 so the same file can be uploaded again.
        Index(
            "uq_checklist_uploads_live_sha256", "tenant_id", "project_id", "sha256",
            unique=True, postgresql_where=text("state <> 'deleted'"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"))
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(32))
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class ChecklistModel(TenantRecord, Base):
    """One sheet of an upload, read with a column map; the state machine is in the domain."""

    __tablename__ = "checklists"
    __table_args__ = (UniqueConstraint("upload_id", "sheet_name", name="uq_checklists_sheet"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    upload_id: Mapped[UUID] = mapped_column(ForeignKey("checklist_uploads.id"))
    sheet_name: Mapped[str] = mapped_column(String(200))
    column_map: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    target_url: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(32))
    plan_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolved_plan_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # What the last scan of the target page found (`application.checklist_map.PageMap`); None until
    # a checklist is planned with the page read.
    page_map: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class ChecklistRowModel(TenantRecord, Base):
    __tablename__ = "checklist_rows"
    __table_args__ = (UniqueConstraint("checklist_id", "row_no", name="uq_checklist_rows_no"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    checklist_id: Mapped[UUID] = mapped_column(ForeignKey("checklists.id"))
    row_no: Mapped[int] = mapped_column(Integer)
    page: Mapped[str] = mapped_column(Text, default="")
    area: Mapped[str] = mapped_column(Text, default="")
    item: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, default="")
    label: Mapped[str] = mapped_column(Text, default="")
    orig_desktop: Mapped[str] = mapped_column(Text, default="")
    orig_mobile: Mapped[str] = mapped_column(Text, default="")
    plan: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    plan_source: Mapped[str | None] = mapped_column(String(16), nullable=True)  # model / human
    edited_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    resolve: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)


class ChecklistAnalysisModel(TenantRecord, Base):
    __tablename__ = "checklist_analyses"
    __table_args__ = (
        UniqueConstraint(
            "checklist_id", "input_hash", "batch_no", name="uq_checklist_analyses_batch"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    checklist_id: Mapped[UUID] = mapped_column(ForeignKey("checklists.id"))
    batch_no: Mapped[int] = mapped_column(Integer)
    provider: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(200))
    prompt_version: Mapped[str] = mapped_column(String(100))
    input_hash: Mapped[str] = mapped_column(String(64))
    output: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    state: Mapped[str] = mapped_column(String(32))
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class ChecklistApprovalModel(TenantRecord, Base):
    __tablename__ = "checklist_approvals"
    __table_args__ = (
        # One immutable approval per plan hash; rejections may repeat.
        Index(
            "uq_checklist_approvals_approved_hash", "checklist_id", "plan_hash",
            unique=True, postgresql_where=text("approved"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    checklist_id: Mapped[UUID] = mapped_column(ForeignKey("checklists.id"), index=True)
    plan_hash: Mapped[str] = mapped_column(String(64))
    approved: Mapped[bool] = mapped_column(Boolean)
    decided_by: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # What was approved, enough to render it again without the model (set on approvals only).
    plan_snapshot: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class ChecklistResultModel(TenantRecord, Base):
    __tablename__ = "checklist_results"
    __table_args__ = (
        UniqueConstraint("approval_id", "row_id", "viewport", name="uq_checklist_results_cell"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    checklist_id: Mapped[UUID] = mapped_column(ForeignKey("checklists.id"), index=True)
    approval_id: Mapped[UUID] = mapped_column(ForeignKey("checklist_approvals.id"))
    row_id: Mapped[UUID] = mapped_column(ForeignKey("checklist_rows.id"))
    viewport: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16))
    run_id: Mapped[UUID | None] = mapped_column(ForeignKey("test_runs.id"), nullable=True)
    test_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    session_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("visual_exploration_sessions.id"), nullable=True
    )
    detail: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
