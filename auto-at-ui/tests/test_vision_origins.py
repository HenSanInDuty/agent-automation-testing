"""Origin-only audit metadata never gates live exploration."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from application.vision_origins import RecordVisualOrigins
from auto_at.contracts.vision_worker import VisualExternalOrigin, VisualWorkerOriginObservations
from domain.activity import ActivityEvent
from pydantic import ValidationError


def test_origin_audit_deduplicates_and_records_truncation_and_transport_failure():
    identity = dict(tenant_id="fixture", project_id=uuid4(), session_id=uuid4(), fencing_token=1)
    observations = VisualWorkerOriginObservations(**identity, truncated=True, items=[
        VisualExternalOrigin(origin="https://cdn.fixture.test", request_kind="resource",
                             observed_at=datetime.now(UTC)),
    ])
    operations = SimpleNamespace(worker=Mock(origins=AsyncMock(return_value=observations)),
                                 uow=Mock(), lease=object(), identity=identity)
    recorder = RecordVisualOrigins(operations)
    asyncio.run(recorder.capture())
    asyncio.run(recorder.capture())
    assert operations.uow.progress.call_count == 2
    event = operations.uow.progress.call_args_list[0]
    assert event.args[1] == "origin.observed"
    assert event.args[3] == {"origins": [
        {"origin": "https://cdn.fixture.test", "request_kind": "resource"}]}
    operations.worker.origins.side_effect = ConnectionError("private diagnostic")
    asyncio.run(recorder.capture())
    asyncio.run(recorder.capture())
    assert operations.uow.progress.call_count == 3
    assert operations.uow.progress.call_args.args[1] == "origin.observation_unavailable"


@pytest.mark.parametrize("origin", [
    "https://user:secret@example.test", "https://example.test/path",
    "https://example.test?token=secret", "https://example.test#fragment",
    "file:///tmp/private", "https://example.test\n", "*",
])
def test_origin_metadata_rejects_credentials_paths_and_non_http_urls(origin):
    with pytest.raises(ValidationError):
        VisualExternalOrigin(origin=origin, request_kind="resource", observed_at=datetime.now(UTC))
    with pytest.raises(ValueError):
        ActivityEvent.create_vision_progress(
            tenant_id="fixture", correlation_id=uuid4(), visual_exploration_session_id=uuid4(),
            stage="origin.observed", progress_key="origin", occurred_at=datetime.now(UTC),
            metadata={"origins": [{"origin": origin, "request_kind": "resource"}]},
        )


def _origins(*names):
    return VisualWorkerOriginObservations(
        tenant_id="fixture", project_id=uuid4(), session_id=uuid4(), fencing_token=1,
        truncated=False, items=[
            VisualExternalOrigin(origin=f"https://{name}.fixture.test", request_kind="resource",
                                 observed_at=datetime.now(UTC)) for name in names
        ])


def test_origin_capture_batches_new_origins_into_one_progress_call():
    worker = Mock(origins=AsyncMock(return_value=_origins("a", "b", "c")))
    operations = SimpleNamespace(worker=worker, uow=Mock(), lease=object(), identity={})
    recorder = RecordVisualOrigins(operations)
    asyncio.run(recorder.capture())
    assert operations.uow.progress.call_count == 1
    assert len(operations.uow.progress.call_args.args[3]["origins"]) == 3
    asyncio.run(recorder.capture())
    assert operations.uow.progress.call_count == 1
    worker.origins.return_value = _origins("a", "b", "c", "d")
    asyncio.run(recorder.capture())
    assert operations.uow.progress.call_count == 2
    assert operations.uow.progress.call_args.args[3]["origins"] == [
        {"origin": "https://d.fixture.test", "request_kind": "resource"}]


@pytest.mark.parametrize("metadata", [
    {"origins": [{"origin": "https://a.test", "request_kind": "resource", "extra": "x"}]},
    {"origins": [{"origin": f"https://a{i}.test", "request_kind": "resource"} for i in range(101)]},
    {"origins": []},
    {"origin": "https://a.test", "request_kind": "resource"},
])
def test_origin_observed_rejects_unknown_keys_oversized_and_old_shape(metadata):
    with pytest.raises(ValueError):
        ActivityEvent.create_vision_progress(
            tenant_id="fixture", correlation_id=uuid4(), visual_exploration_session_id=uuid4(),
            stage="origin.observed", progress_key="origins:x", occurred_at=datetime.now(UTC),
            metadata=metadata,
        )


@pytest.mark.parametrize("stage", [
    "operation.prepared", "operation.executing", "edge.proposed", "locator.verified",
    "state.restore_started",
])
def test_removed_progress_stages_are_rejected(stage):
    with pytest.raises(ValueError):
        ActivityEvent.create_vision_progress(
            tenant_id="fixture", correlation_id=uuid4(), visual_exploration_session_id=uuid4(),
            stage=stage, progress_key=f"{stage}:1", occurred_at=datetime.now(UTC), metadata={},
        )

