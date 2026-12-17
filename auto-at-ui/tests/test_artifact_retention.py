from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from application.artifact_retention import ExpireArtifacts, ExpiryResult
from domain.entities import ArtifactRecord
from infrastructure.persistence.models import ArtifactModel
from infrastructure.persistence.repositories import SqlAlchemyArtifactRepository
from infrastructure.runners import VerifiedLocalArtifactPort
from infrastructure.workflows.temporal_worker import ArtifactExpiryStore
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


class Repository:
    def __init__(self, items):
        self.items = items

    def list_expired(self, before, limit):
        return [item for item in self.items if item.retention_until <= before][:limit]

    def delete_expired(self, tenant_id, artifact_id):
        for item in list(self.items):
            if item.tenant_id == tenant_id and item.id == artifact_id:
                self.items.remove(item)
                return True
        return False


class Store:
    def __init__(self, fail_on=()):
        self.deleted = []
        self.fail_on = set(fail_on)

    def delete(self, artifact):
        if artifact.id in self.fail_on:
            raise RuntimeError("provider down")
        self.deleted.append(artifact.id)


def _artifact(retention_until, tenant_id="tenant-a") -> ArtifactRecord:
    return ArtifactRecord(
        uuid4(),
        tenant_id,
        uuid4(),
        "trace",
        f"s3://bucket/tenants/{tenant_id}/runs/x/artifacts/a",
        "a" * 64,
        1,
        retention_until=retention_until,
    )


def test_expiry_deletes_bytes_before_tenant_scoped_metadata() -> None:
    artifact = _artifact(NOW - timedelta(seconds=1))
    repository, store = Repository([artifact]), Store()
    assert ExpireArtifacts(repository, store).execute(now=NOW) == ExpiryResult(deleted=1, failed=0)
    assert store.deleted == [artifact.id] and repository.items == []


def test_an_artifact_that_is_not_yet_due_is_left_alone() -> None:
    due, not_due = _artifact(NOW - timedelta(days=1)), _artifact(NOW + timedelta(days=1))
    repository, store = Repository([due, not_due]), Store()

    result = ExpireArtifacts(repository, store).execute(now=NOW)

    assert result == ExpiryResult(deleted=1, failed=0)
    assert store.deleted == [due.id] and repository.items == [not_due]


def test_one_failing_delete_does_not_block_the_rest_and_keeps_its_metadata() -> None:
    first, bad, last = (_artifact(NOW - timedelta(days=n)) for n in (3, 2, 1))
    repository, store = Repository([first, bad, last]), Store(fail_on={bad.id})

    result = ExpireArtifacts(repository, store).execute(now=NOW)

    assert result == ExpiryResult(deleted=2, failed=1)
    assert result.failed_by == {"RuntimeError/s3": 1}
    assert store.deleted == [first.id, last.id]
    assert repository.items == [bad]


def test_one_round_deletes_at_most_one_hundred_artifacts() -> None:
    items = [_artifact(NOW - timedelta(minutes=n + 1)) for n in range(150)]
    repository, store = Repository(items), Store()

    result = ExpireArtifacts(repository, store).execute(now=NOW)

    assert result == ExpiryResult(deleted=100, failed=0)
    assert len(store.deleted) == 100 and len(repository.items) == 50


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    ArtifactModel.__table__.create(engine)
    with Session(engine) as db:
        yield db


def _row(retention_until, tenant_id="tenant-a") -> ArtifactModel:
    return ArtifactModel(
        id=uuid4(), tenant_id=tenant_id, run_id=uuid4(), kind="trace",
        uri="s3://bucket/k", checksum="a" * 64, size=1, retention_until=retention_until,
    )


def test_the_real_artifact_repository_can_run_the_expiry_round(session) -> None:
    """Regression: list_expired/delete_expired once sat on the configuration repository, so
    every round of the worker loop died with AttributeError before touching any artifact."""
    due = _row(NOW - timedelta(days=1))
    not_due = _row(NOW + timedelta(days=1))
    never = _row(None)
    other_tenant = _row(NOW - timedelta(days=1), tenant_id="tenant-b")
    session.add_all([due, not_due, never, other_tenant])
    session.flush()
    store = Store()

    result = ExpireArtifacts(SqlAlchemyArtifactRepository(session), store).execute(
        now=NOW, limit=1
    )

    assert result == ExpiryResult(deleted=1, failed=0)
    assert store.deleted in ([due.id], [other_tenant.id])
    remaining = set(session.scalars(select(ArtifactModel.id)))
    assert not_due.id in remaining and never.id in remaining and len(remaining) == 3


def test_delete_expired_is_scoped_to_the_tenant(session) -> None:
    row = _row(NOW - timedelta(days=1))
    session.add(row)
    session.flush()
    repository = SqlAlchemyArtifactRepository(session)

    assert repository.delete_expired("tenant-b", row.id) is False
    assert repository.delete_expired("tenant-a", row.id) is True


# Legacy local-runner evidence: the rows keep a file:// URI and RustFS cannot delete them.


def _local_row(root, retention_until, *, create_file: bool) -> ArtifactModel:
    run_id = uuid4()
    path = root / str(run_id) / "step-history.json"
    if create_file:
        path.parent.mkdir(parents=True)
        path.write_text("{}")
    return ArtifactModel(
        id=uuid4(), tenant_id="tenant-a", run_id=run_id, kind="step-history",
        uri=path.as_uri(), checksum="a" * 64, size=2, retention_until=retention_until,
    )


class RustFSOnly:
    """Mirrors RustFSArtifactStore: it rejects every URI that is not an s3:// object."""

    def delete(self, artifact):
        if not artifact.uri.startswith("s3://"):
            raise ValueError("artifact URI is invalid")


def test_a_legacy_file_artifact_whose_bytes_are_gone_is_expired_not_failed(
    session, tmp_path
) -> None:
    """Regression for the 12 `file:///artifacts/<run>/...` rows that failed every hourly round."""
    gone = _local_row(tmp_path, NOW - timedelta(days=90), create_file=False)
    s3 = _row(NOW - timedelta(days=1))
    session.add_all([gone, s3])
    session.flush()
    repository = SqlAlchemyArtifactRepository(session)

    broken = ExpireArtifacts(repository, RustFSOnly()).execute(now=NOW, limit=1)
    assert broken == ExpiryResult(deleted=0, failed=1)
    assert broken.failed_by == {"ValueError/file": 1}

    store = ArtifactExpiryStore(RustFSOnly(), VerifiedLocalArtifactPort(str(tmp_path)))
    result = ExpireArtifacts(repository, store).execute(now=NOW)

    assert result == ExpiryResult(deleted=2, failed=0)
    assert result.failed_by == {}
    assert list(session.scalars(select(ArtifactModel.id))) == []


def test_a_legacy_file_artifact_that_still_exists_is_removed_from_disk(session, tmp_path) -> None:
    row = _local_row(tmp_path, NOW - timedelta(days=1), create_file=True)
    session.add(row)
    session.flush()
    store = ArtifactExpiryStore(RustFSOnly(), VerifiedLocalArtifactPort(str(tmp_path)))

    result = ExpireArtifacts(SqlAlchemyArtifactRepository(session), store).execute(now=NOW)

    assert result == ExpiryResult(deleted=1, failed=0)
    assert not (tmp_path / str(row.run_id) / "step-history.json").exists()


def test_the_expiry_store_sends_each_uri_to_the_store_that_holds_its_bytes() -> None:
    calls = []

    class Named:
        def __init__(self, name):
            self.name = name

        def delete(self, artifact):
            calls.append((self.name, artifact.uri))

    store = ArtifactExpiryStore(Named("remote"), Named("local"))
    s3, local = _artifact(NOW), _artifact(NOW)
    object.__setattr__(local, "uri", "file:///artifacts/r/a.json")

    store.delete(s3)
    store.delete(local)

    assert calls == [("remote", s3.uri), ("local", "file:///artifacts/r/a.json")]


def test_the_local_port_refuses_to_delete_outside_the_run_directory(tmp_path) -> None:
    port = VerifiedLocalArtifactPort(str(tmp_path))
    run_id = uuid4()
    victim = tmp_path / "other-run" / "keep.json"
    victim.parent.mkdir()
    victim.write_text("{}")

    def artifact(uri):
        return ArtifactRecord(uuid4(), "tenant-a", run_id, "trace", uri, "a" * 64, 2)

    for uri in (
        victim.as_uri(),  # another run's file
        (tmp_path.parent / "x" / str(run_id) / "a.json").as_uri(),  # outside the root
        (tmp_path / str(run_id) / ".." / "other-run" / "keep.json").as_uri(),  # traversal
        f"s3://bucket/tenants/tenant-a/runs/{run_id}/artifacts/a",  # not a file URI
    ):
        with pytest.raises(ValueError):
            port.delete(artifact(uri))
    assert victim.exists()
