"""Run the local outbox publisher and Temporal worker in one development process."""

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

from application.artifact_retention import ExpireArtifacts
from application.checklist_analysis import read_vision_policy
from application.checklist_analysis_events import ChecklistAnalysisEventProcessor
from application.generation_events import GenerationEventProcessor
from application.reporting_events import ReportingEventProcessor
from application.runs import PublishOutbox
from application.triage_events import TriageEventProcessor
from application.vision_debug_retention import ExpireVisionDebugEvidence
from application.vision_events import VisionEventProcessor
from config import Settings
from temporalio.client import Client
from temporalio.worker import Worker

from infrastructure.artifacts.rustfs import RustFSArtifactStore
from infrastructure.codex_bridge.checklist_model import ChecklistModelClient
from infrastructure.codex_bridge.doctor import FileReadiness
from infrastructure.codex_bridge.generation_model import generation_model_factory
from infrastructure.observability import configure_logging, log_event
from infrastructure.persistence.checklist_repository import SqlAlchemyChecklistRepository
from infrastructure.persistence.repositories import (
    SqlAlchemyActivityEventRepository,
    SqlAlchemyArtifactRepository,
    SqlAlchemyAuditEventRepository,
    SqlAlchemyCatalogRepository,
    SqlAlchemyConfigurationRepository,
    SqlAlchemyGenerationRepository,
    SqlAlchemyOutboxEventRepository,
    SqlAlchemyProposalRepository,
    SqlAlchemyRunReportRepository,
    SqlAlchemyRunRepository,
    SqlAlchemyVisionRepository,
)
from infrastructure.persistence.session import create_session_factory, transactional_session
from infrastructure.persistence.vision_unit_of_work import SqlAlchemyVisionPolicyReader
from infrastructure.runners import VerifiedLocalArtifactPort
from infrastructure.vision.model_batch import VisionModelBatch
from infrastructure.workflows.temporal import (
    TemporalWorkflowStarter,
    TestRunWorkflow,
    dispatch_test_run,
)
from infrastructure.workflows.vision_publisher import publish_vision_once

logger = logging.getLogger(__name__)


class ArtifactExpiryStore:
    """Deletes an artifact's bytes where its URI says they live: local runner file or RustFS."""

    def __init__(self, remote, local) -> None:
        self._remote = remote
        self._local = local

    def delete(self, artifact) -> None:
        store = self._local if artifact.uri.startswith("file://") else self._remote
        store.delete(artifact)


def checklist_analysis_processor(session, session_factory, settings: Settings):
    """The consumer of checklist analysis events; policy reads use a fresh, separate session."""

    def read_policy(tenant_id: str):
        with session_factory() as fresh:
            return read_vision_policy(
                settings, SqlAlchemyConfigurationRepository(fresh), tenant_id
            )

    def model_factory(tenant_id, project_id, correlation_id, check):
        return ChecklistModelClient(
            settings=settings, tenant_id=tenant_id, project_id=project_id,
            correlation_id=correlation_id, check=check,
        )

    return ChecklistAnalysisEventProcessor(
        SqlAlchemyChecklistRepository(session), SqlAlchemyAuditEventRepository(session),
        settings, read_policy=read_policy, readiness=FileReadiness(settings),
        model_factory=model_factory,
    )


async def publish_forever(client: Client, settings: Settings) -> None:
    starter = TemporalWorkflowStarter(client, settings)
    session_factory = create_session_factory(settings)
    while True:
        try:
            with transactional_session(session_factory) as session:
                published = await PublishOutbox(
                    SqlAlchemyOutboxEventRepository(session),
                    starter,
                    TriageEventProcessor(
                        SqlAlchemyRunRepository(session),
                        SqlAlchemyConfigurationRepository(session),
                        SqlAlchemyProposalRepository(session),
                        settings,
                        SqlAlchemyActivityEventRepository(session),
                    ),
                    GenerationEventProcessor(
                        SqlAlchemyGenerationRepository(session),
                        SqlAlchemyConfigurationRepository(session),
                        SqlAlchemyAuditEventRepository(session),
                        settings,
                        SqlAlchemyActivityEventRepository(session),
                        codex_model_factory=generation_model_factory(settings, session_factory),
                    ),
                    ReportingEventProcessor(
                        SqlAlchemyRunRepository(session),
                        SqlAlchemyConfigurationRepository(session),
                        SqlAlchemyArtifactRepository(session),
                        SqlAlchemyRunReportRepository(session),
                        RustFSArtifactStore(settings),
                        settings,
                        SqlAlchemyActivityEventRepository(session),
                        test_cases=SqlAlchemyCatalogRepository(session),
                    ),
                    VisionEventProcessor(
                        SqlAlchemyVisionRepository(session),
                        SqlAlchemyConfigurationRepository(session),
                        SqlAlchemyGenerationRepository(session),
                        SqlAlchemyAuditEventRepository(session),
                        SqlAlchemyActivityEventRepository(session),
                        SqlAlchemyOutboxEventRepository(session),
                        settings,
                        RustFSArtifactStore(settings),
                        model_batch=VisionModelBatch(settings),
                        read_policy=SqlAlchemyVisionPolicyReader(session_factory),
                    ),
                    checklist_analysis=checklist_analysis_processor(
                        session, session_factory, settings
                    ),
                ).execute()
            published += await publish_vision_once(session_factory, settings)
            if published:
                log_event(
                    logger,
                    logging.INFO,
                    "workflow.outbox.published",
                    "Outbox events published to Temporal.",
                    published_count=published,
                )
        except Exception as error:
            log_event(
                logger,
                logging.ERROR,
                "workflow.outbox.publish_failed",
                "Outbox publication failed; events remain unpublished.",
                error_type=type(error).__name__,
            )
        await asyncio.sleep(settings.temporal_outbox_poll_interval_seconds)


async def expire_artifacts_forever(settings: Settings) -> None:
    session_factory = create_session_factory(settings)
    while True:
        try:
            with transactional_session(session_factory) as session:
                result = ExpireArtifacts(
                    SqlAlchemyArtifactRepository(session),
                    ArtifactExpiryStore(
                        RustFSArtifactStore(settings),
                        VerifiedLocalArtifactPort(settings.artifact_root),
                    ),
                ).execute()
            # One line per round, even when nothing was due: the hourly sign that the job is alive.
            log_event(
                logger,
                logging.INFO,
                "artifact.retention.completed",
                "Artifact expiry batch completed.",
                deleted_count=result.deleted,
                failed_count=result.failed,
                failed_by=result.failed_by,
            )
        except Exception as error:
            log_event(
                logger,
                logging.ERROR,
                "artifact.retention.failed",
                "Artifact expiry batch failed.",
                error_type=type(error).__name__,
            )
        await asyncio.sleep(settings.artifact_retention_cleanup_interval_seconds)


async def expire_vision_debug_evidence_forever(settings: Settings) -> None:
    """Deletion needs no decryption key, so key loss cannot extend retention."""
    session_factory = create_session_factory(settings)
    while True:
        try:
            with transactional_session(session_factory) as session:
                result = ExpireVisionDebugEvidence(
                    SqlAlchemyVisionRepository(session), SqlAlchemyAuditEventRepository(session)
                ).execute(
                    limit=settings.vision_debug_evidence_cleanup_batch_size
                )
            if result.overdue:
                log_event(
                    logger,
                    logging.INFO,
                    "vision.debug_evidence.expiry_completed",
                    "Vision debug-evidence expiry batch completed.",
                    deleted_count=result.deleted,
                    failed_count=result.failed,
                    overdue_count=result.overdue,
                )
        except Exception as error:
            log_event(
                logger,
                logging.ERROR,
                "vision.debug_evidence.expiry_failed",
                "Vision debug-evidence expiry batch failed.",
                error_type=type(error).__name__,
            )
        await asyncio.sleep(settings.vision_debug_evidence_cleanup_interval_seconds)


def build_worker(client: Client, settings: Settings) -> Worker:
    """One number caps the threads and the activities Temporal hands out, so a queued run waits
    on the server and its `start_to_close` clock starts only when it really runs."""
    runs = settings.temporal_max_concurrent_runs
    return Worker(
        client,
        task_queue=settings.temporal_task_queue,
        workflows=[TestRunWorkflow],
        activities=[dispatch_test_run],
        activity_executor=ThreadPoolExecutor(max_workers=runs),
        max_concurrent_activities=runs,
    )


async def main() -> None:
    settings = Settings()
    configure_logging(settings, service="auto-at-temporal-worker")
    client = await Client.connect(settings.temporal_address, namespace=settings.temporal_namespace)
    publisher = asyncio.create_task(publish_forever(client, settings))
    retention = asyncio.create_task(expire_artifacts_forever(settings))
    vision_debug_retention = asyncio.create_task(expire_vision_debug_evidence_forever(settings))
    try:
        await build_worker(client, settings).run()
    finally:
        publisher.cancel()
        retention.cancel()
        vision_debug_retention.cancel()
        await asyncio.gather(publisher, retention, vision_debug_retention, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
