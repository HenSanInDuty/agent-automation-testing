"""Control-plane side: write one analysis job to the spool and wait for the bridge's response.

Consent and bridge readiness are re-checked through `check` before the job is published, every two
seconds while it waits (that is also when the short authorization lease is renewed; without a fresh
lease the bridge refuses to start the job) and once more before the answer is used. A revoked
policy or an offline bridge therefore cancels the job and discards any answer.
"""

import asyncio
import hashlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from auto_at.contracts.checklist_analysis import (
    MAX_BATCH_SECONDS,
    ChecklistAnalysisJob,
    ChecklistAnalysisResponse,
)
from auto_at.contracts.codex_bridge import FailureCode, content_hash

from infrastructure.codex_bridge.checklist_spool import ChecklistSpool
from infrastructure.codex_bridge.spool import SpoolError

LEASE_SECONDS = 2


class ChecklistModelClient:
    """`check` returns a failure code when the job must not run or its answer must not be used."""

    def __init__(
        self, *, settings, tenant_id: str, project_id: UUID, correlation_id: UUID,
        check: Callable[[], FailureCode | None], spool: ChecklistSpool | None = None,
        poll_seconds: float = 0.2, max_seconds: int = MAX_BATCH_SECONDS,
    ):
        self.settings, self.tenant_id, self.project_id = settings, tenant_id, project_id
        self.correlation_id, self.check, self.spool = correlation_id, check, spool
        self.poll_seconds, self.max_seconds = poll_seconds, max_seconds

    async def analyze(self, job_id: UUID, payload: bytes) -> ChecklistAnalysisResponse:
        bridge_id = self.settings.codex_bridge_id
        now = datetime.now(UTC)
        if bridge_id is None or not 0 < len(payload) <= 100_000:
            return ChecklistAnalysisResponse(
                request_hash="0" * 64, failure_code="bridge_offline",
            )
        job = ChecklistAnalysisJob(
            job_id=job_id, bridge_id=bridge_id, tenant_id=self.tenant_id,
            project_id=self.project_id, correlation_id=self.correlation_id,
            input_hash=hashlib.sha256(payload).hexdigest(), input_bytes=len(payload),
            created_at=now, deadline=now + timedelta(seconds=self.max_seconds),
        )

        def failed(code: FailureCode) -> ChecklistAnalysisResponse:
            return ChecklistAnalysisResponse(request_hash=content_hash(job), failure_code=code)

        if code := self.check():
            return failed(code)
        spool = self.spool or ChecklistSpool(
            Path(self.settings.codex_bridge_container_spool) / ".checklist",
            job.bridge_id, job.tenant_id, owner_uid=self.settings.codex_bridge_spool_owner_uid,
        )
        published = False
        try:
            # A recovered request must never silently start a second CLI call.
            if spool.path(job.job_id).exists():
                return failed("bridge_interrupted")
            spool.publish(job, payload)
            published = True
            last_lease = None
            async with asyncio.timeout(self.max_seconds):
                while True:
                    now = datetime.now(UTC)
                    if now >= job.deadline:
                        raise TimeoutError
                    if last_lease is None or (now - last_lease).total_seconds() >= LEASE_SECONDS:
                        if code := self.check():
                            spool.cancel(job)
                            return failed(code)
                        spool.authorize(job, min(job.deadline, now + timedelta(seconds=8)))
                        last_lease = now
                    result = spool.result(job)
                    if result is not None:
                        if code := self.check():
                            return failed(code)
                        return result
                    await asyncio.sleep(self.poll_seconds)
        except TimeoutError:
            if published:
                spool.cancel(job)
            return failed("bridge_deadline_exceeded")
        except (SpoolError, OSError):
            if published:
                try:
                    spool.cancel(job)
                except (SpoolError, OSError):
                    pass
            return failed("bridge_io_error")
        except BaseException:
            if published:
                spool.cancel(job)
            raise
