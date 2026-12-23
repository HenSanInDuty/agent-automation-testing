"""Checklist use-case composition and transaction ownership.

Each provider authenticates first (`current_tenant`), then opens one transaction shared by every
write of the use case. Later checklist phases add their own provider below.
"""

from collections.abc import Iterator
from typing import Annotated
from uuid import UUID, uuid4

from application.checklist_analysis import ChecklistAnalyses
from application.checklist_execution import ChecklistExecutions
from application.checklist_export import ChecklistExports
from application.checklist_resolve import ChecklistResolves
from application.checklist_upload import ChecklistUploads
from config import Settings, get_settings
from fastapi import Depends
from infrastructure.artifacts.rustfs import RustFSArtifactStore
from infrastructure.codex_bridge.doctor import FileReadiness
from infrastructure.observability.telemetry import current_trace_context
from infrastructure.persistence.checklist_repository import SqlAlchemyChecklistRepository
from infrastructure.persistence.repositories import (
    SqlAlchemyAuditEventRepository,
    SqlAlchemyConfigurationRepository,
    SqlAlchemyOutboxEventRepository,
    SqlAlchemyRunRepository,
)
from infrastructure.persistence.session import create_session_factory, transactional_session

from api.v1.dependencies.authorization import current_tenant


def checklist_store(settings: Annotated[Settings, Depends(get_settings)]) -> RustFSArtifactStore:
    return RustFSArtifactStore(settings)


def checklist_correlation_id() -> UUID:
    context = current_trace_context()
    return context.correlation_id if context is not None else uuid4()


def checklist_uploads(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    store: Annotated[RustFSArtifactStore, Depends(checklist_store)],
    correlation_id: Annotated[UUID, Depends(checklist_correlation_id)],
) -> Iterator[ChecklistUploads]:
    del tenant_id  # authentication precedes any database access
    with transactional_session(create_session_factory(settings)) as session:
        yield ChecklistUploads(
            SqlAlchemyChecklistRepository(session), store,
            SqlAlchemyAuditEventRepository(session), settings, correlation_id,
        )


def checklist_readiness(settings: Annotated[Settings, Depends(get_settings)]) -> FileReadiness:
    return FileReadiness(settings)


def checklist_analyses(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    readiness: Annotated[FileReadiness, Depends(checklist_readiness)],
    correlation_id: Annotated[UUID, Depends(checklist_correlation_id)],
) -> Iterator[ChecklistAnalyses]:
    del tenant_id  # authentication precedes any database access
    with transactional_session(create_session_factory(settings)) as session:
        yield ChecklistAnalyses(
            SqlAlchemyChecklistRepository(session), SqlAlchemyAuditEventRepository(session),
            SqlAlchemyOutboxEventRepository(session), SqlAlchemyConfigurationRepository(session),
            readiness, settings, correlation_id, SqlAlchemyRunRepository(session),
        )


def checklist_resolves(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    correlation_id: Annotated[UUID, Depends(checklist_correlation_id)],
) -> Iterator[ChecklistResolves]:
    del tenant_id  # authentication precedes any database access
    with transactional_session(create_session_factory(settings)) as session:
        yield ChecklistResolves(
            SqlAlchemyChecklistRepository(session), SqlAlchemyRunRepository(session),
            SqlAlchemyOutboxEventRepository(session), SqlAlchemyAuditEventRepository(session),
            settings, correlation_id,
        )


def checklist_exports(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    store: Annotated[RustFSArtifactStore, Depends(checklist_store)],
    correlation_id: Annotated[UUID, Depends(checklist_correlation_id)],
) -> Iterator[ChecklistExports]:
    del tenant_id  # authentication precedes any database access
    with transactional_session(create_session_factory(settings)) as session:
        repository = SqlAlchemyChecklistRepository(session)
        audits = SqlAlchemyAuditEventRepository(session)
        yield ChecklistExports(
            repository,
            ChecklistExecutions(
                repository, SqlAlchemyRunRepository(session),
                SqlAlchemyOutboxEventRepository(session), audits, settings, correlation_id,
            ),
            store, audits, settings, correlation_id,
        )


def checklist_executions(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    correlation_id: Annotated[UUID, Depends(checklist_correlation_id)],
) -> Iterator[ChecklistExecutions]:
    del tenant_id  # authentication precedes any database access
    with transactional_session(create_session_factory(settings)) as session:
        yield ChecklistExecutions(
            SqlAlchemyChecklistRepository(session), SqlAlchemyRunRepository(session),
            SqlAlchemyOutboxEventRepository(session), SqlAlchemyAuditEventRepository(session),
            settings, correlation_id,
        )
