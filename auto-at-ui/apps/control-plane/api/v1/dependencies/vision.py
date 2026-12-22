"""Vision policy composition and transaction ownership."""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated
from uuid import UUID, uuid4

from application.session_logs import SessionLogs
from application.vision import RequestVisualExploration, SubmitVisualExploration
from application.vision_policy import VisionPolicies
from application.vision_reload import ReloadVisualExploration
from application.vision_screen import VisionScreen, VisionScreenStream
from config import Settings, get_settings
from fastapi import Depends
from httpx import AsyncClient
from infrastructure.codex_bridge.doctor import FileReadiness
from infrastructure.observability.clickhouse import ClickHouseLogReader
from infrastructure.observability.telemetry import current_trace_context
from infrastructure.persistence.repositories import (
    SqlAlchemyActivityEventRepository,
    SqlAlchemyAuditEventRepository,
    SqlAlchemyCatalogRepository,
    SqlAlchemyConfigurationRepository,
    SqlAlchemyGenerationRepository,
    SqlAlchemyOutboxEventRepository,
    SqlAlchemyVisionRepository,
)
from infrastructure.persistence.session import create_session_factory, transactional_session
from infrastructure.vision_worker import HttpVisualWorker

from api.v1.dependencies.authorization import current_tenant


def codex_readiness(settings: Annotated[Settings, Depends(get_settings)]):
    return FileReadiness(settings)


def vision_submit(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    readiness: Annotated[object, Depends(codex_readiness)],
) -> Iterator[RequestVisualExploration]:
    del tenant_id
    with transactional_session(create_session_factory(settings)) as session:
        configs = SqlAlchemyConfigurationRepository(session)
        submit = SubmitVisualExploration(
            SqlAlchemyVisionRepository(session), configs, SqlAlchemyCatalogRepository(session),
            SqlAlchemyGenerationRepository(session), SqlAlchemyAuditEventRepository(session),
            SqlAlchemyActivityEventRepository(session), SqlAlchemyOutboxEventRepository(session),
            readiness=readiness,
        )
        yield RequestVisualExploration(submit, configs, settings)


def vision_policies(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
) -> Iterator[VisionPolicies]:
    # Authentication precedes database access. All use-case writes share this transaction.
    del tenant_id
    with transactional_session(create_session_factory(settings)) as session:
        yield VisionPolicies(
            settings, SqlAlchemyConfigurationRepository(session),
            SqlAlchemyAuditEventRepository(session),
            readiness=FileReadiness(settings),
        )


def vision_policy_correlation_id() -> UUID:
    context = current_trace_context()
    return context.correlation_id if context is not None else uuid4()


async def vision_screen(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
) -> AsyncIterator[VisionScreen]:
    del tenant_id
    async with AsyncClient(timeout=4) as client:
        with transactional_session(create_session_factory(settings)) as session:
            yield VisionScreen(
                SqlAlchemyVisionRepository(session),
                HttpVisualWorker(
                    client, settings.playwright_worker_url, settings.vision_worker_secret or "",
                ),
            )


def vision_screen_stream(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
) -> VisionScreenStream:
    # Nothing is opened here: the use case opens the transaction for the authorization only and
    # the worker connection for as long as frames are relayed.
    del tenant_id

    @contextmanager
    def sessions():
        with transactional_session(create_session_factory(settings)) as session:
            yield SqlAlchemyVisionRepository(session)

    @asynccontextmanager
    async def worker():
        async with AsyncClient() as client:
            yield HttpVisualWorker(
                client, settings.playwright_worker_url, settings.vision_worker_secret or "",
            )

    return VisionScreenStream(sessions, worker)


async def vision_logs(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
) -> AsyncIterator[SessionLogs]:
    # No database session is open here: the use case opens a short transaction for the
    # authorization and closes it before the log store is asked (which may take seconds).
    del tenant_id

    @contextmanager
    def sessions():
        with transactional_session(create_session_factory(settings)) as session:
            yield SqlAlchemyVisionRepository(session)

    if not settings.clickhouse_url:
        yield SessionLogs(sessions, None)
        return
    async with AsyncClient() as client:
        yield SessionLogs(
            sessions,
            ClickHouseLogReader(
                client, settings.clickhouse_url, settings.clickhouse_reader_user,
                settings.clickhouse_reader_password or "",
            ),
        )


def vision_reload(
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(current_tenant)],
    readiness: Annotated[object, Depends(codex_readiness)],
) -> Iterator[ReloadVisualExploration]:
    del tenant_id
    with transactional_session(create_session_factory(settings)) as session:
        repository = SqlAlchemyVisionRepository(session)
        configs = SqlAlchemyConfigurationRepository(session)
        submit = SubmitVisualExploration(
            repository, configs, SqlAlchemyCatalogRepository(session),
            SqlAlchemyGenerationRepository(session), SqlAlchemyAuditEventRepository(session),
            SqlAlchemyActivityEventRepository(session), SqlAlchemyOutboxEventRepository(session),
            readiness=readiness,
        )
        yield ReloadVisualExploration(repository, configs, submit, settings)
