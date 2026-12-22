"""Idempotent, tenant-scoped expiry of durable artifact evidence."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlparse

from domain.ports import ArtifactRepository, VerifiedArtifactStore


@dataclass(frozen=True)
class ExpiryResult:
    deleted: int
    failed: int
    # Failures keyed "<exception class>/<uri scheme>", so a round with failed > 0 explains itself.
    failed_by: dict[str, int] = field(default_factory=dict, compare=False)


class ExpireArtifacts:
    """Delete bytes before metadata; provider errors leave metadata retryable."""

    def __init__(self, artifacts: ArtifactRepository, store: VerifiedArtifactStore) -> None:
        self._artifacts = artifacts
        self._store = store

    def execute(self, *, now: datetime | None = None, limit: int = 100) -> ExpiryResult:
        cutoff = now or datetime.now(UTC)
        deleted = failed = 0
        failed_by: dict[str, int] = {}
        for artifact in self._artifacts.list_expired(cutoff, limit):
            try:
                self._store.delete(artifact)
            except Exception as error:
                failed += 1
                reason = f"{type(error).__name__}/{urlparse(artifact.uri).scheme}"
                failed_by[reason] = failed_by.get(reason, 0) + 1
                continue
            if self._artifacts.delete_expired(artifact.tenant_id, artifact.id):
                deleted += 1
        return ExpiryResult(deleted=deleted, failed=failed, failed_by=failed_by)
