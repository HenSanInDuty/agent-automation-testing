"""Live screenshots are private read-only data, independent of retained evidence."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from api.v1.dependencies.authorization import current_principal, current_tenant
from api.v1.dependencies.vision import vision_screen, vision_screen_stream
from application.vision_replay import VisionReplayNotFoundError
from application.vision_screen import VisionScreen, VisionScreenStream, VisionScreenUnavailable
from domain.authorization import Principal, Role
from fastapi.testclient import TestClient
from main import app

PNG = b"\x89PNG\r\n\x1a\nfixture"


@pytest.mark.parametrize(
    "condition", ["running", "queued", "completed", "missing", "other", "service"],
)
def test_screen_authorizes_before_contacting_worker(condition):
    session_id, project_id = uuid4(), uuid4()
    repository = Mock()
    repository.get.return_value = None if condition == "missing" else SimpleNamespace(
        project_id=project_id, trace_version="v4", fencing_token=7,
        state=condition if condition in {"queued", "completed"} else "running",
    )
    worker = Mock(screen=AsyncMock(return_value=PNG))
    principal = Principal("viewer", {"other" if condition == "other" else "tenant":
                                    frozenset({Role.VIEWER})}, {}, condition == "service")
    call = VisionScreen(repository, worker).read(
        tenant_id="tenant", principal=principal, session_id=session_id,
    )
    if condition in {"missing", "other", "service"}:
        with pytest.raises(VisionReplayNotFoundError):
            asyncio.run(call)
        worker.screen.assert_not_called()
    elif condition == "running":
        assert asyncio.run(call) == PNG
        identity = worker.screen.call_args.args[0]
        assert (identity.tenant_id, identity.project_id, identity.session_id,
                identity.fencing_token) == ("tenant", project_id, session_id, 7)
    else:
        assert asyncio.run(call) is None
        worker.screen.assert_not_called()


@pytest.mark.parametrize("outcome,status", [(PNG, 200), (None, 204),
                                           (VisionScreenUnavailable(), 503),
                                           (VisionReplayNotFoundError(), 404)])
def test_screen_route_returns_private_image_or_safe_status(outcome, status):
    service = Mock(read=AsyncMock())
    if isinstance(outcome, Exception):
        service.read.side_effect = outcome
    else:
        service.read.return_value = outcome
    previous = app.dependency_overrides.copy()
    app.dependency_overrides.update({
        current_tenant: lambda: "tenant",
        current_principal: lambda: Principal("reader", {"tenant": frozenset({Role.VIEWER})}, {}),
        vision_screen: lambda: service,
    })
    try:
        response = TestClient(app).get(f"/api/v1/vision/explorations/{uuid4()}/screen")
        assert response.status_code == status
        if status != 404:
            assert "no-store" in response.headers["cache-control"]
        if status == 200:
            assert response.content == PNG and response.headers["content-type"] == "image/png"
        if status == 204:
            assert not response.content
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


MEDIA = b"multipart/x-mixed-replace; boundary=auto-at-frame"
PART = b"Content-Type: image/jpeg\r\nContent-Length: 3\r\n\r\nabc\r\n--auto-at-frame\r\n"


class _Worker:
    """Records whether its scope was left; `screen_stream` yields what the test gives it."""

    def __init__(self, items):
        self.items, self.identity, self.entered, self.left = items, None, 0, 0

    async def __aenter__(self):
        self.entered += 1
        return self

    async def __aexit__(self, *error):
        self.left += 1

    async def screen_stream(self, identity):
        self.identity = identity
        for item in self.items:
            if isinstance(item, Exception):
                raise item
            yield item


def _stream(condition, worker):
    session_id, project_id = uuid4(), uuid4()
    repository = Mock()
    repository.get.return_value = None if condition == "missing" else SimpleNamespace(
        project_id=project_id, trace_version="v4", fencing_token=7,
        state=condition if condition in {"queued", "completed"} else "running",
    )
    scopes = []

    class _Sessions:
        def __enter__(self):
            scopes.append("open")
            return repository

        def __exit__(self, *error):
            scopes.append("closed")

    principal = Principal("viewer", {"other" if condition == "other" else "tenant":
                                    frozenset({Role.VIEWER})}, {}, condition == "service")
    service = VisionScreenStream(_Sessions, lambda: worker)
    return service, principal, session_id, project_id, scopes


@pytest.mark.parametrize("condition", ["queued", "completed", "missing", "other", "service"])
def test_screen_stream_authorizes_before_contacting_worker(condition):
    worker = _Worker([MEDIA, PART])
    service, principal, session_id, _, scopes = _stream(condition, worker)
    if condition in {"missing", "other", "service"}:
        with pytest.raises(VisionReplayNotFoundError):
            service.open(tenant_id="tenant", principal=principal, session_id=session_id)
    else:
        assert service.open(tenant_id="tenant", principal=principal, session_id=session_id) is None
    assert scopes == ["open", "closed"]
    assert worker.entered == 0 and worker.identity is None


def test_screen_stream_relays_with_the_session_scope_and_no_open_transaction():
    worker = _Worker([MEDIA, PART, PART])
    service, principal, session_id, project_id, scopes = _stream("running", worker)
    frames = service.open(tenant_id="tenant", principal=principal, session_id=session_id)
    # The transaction is over before the first byte is asked from the worker.
    assert scopes == ["open", "closed"] and worker.entered == 0

    async def read():
        return [chunk async for chunk in frames]

    assert asyncio.run(read()) == [MEDIA, PART, PART]
    identity = worker.identity
    assert (identity.tenant_id, identity.project_id, identity.session_id,
            identity.fencing_token) == ("tenant", project_id, session_id, 7)
    assert (worker.entered, worker.left) == (1, 1)


def test_screen_stream_leaves_the_worker_scope_when_the_viewer_stops_early():
    worker = _Worker([MEDIA, PART, PART])
    service, principal, session_id, _, _ = _stream("running", worker)

    async def read():
        frames = service.open(tenant_id="tenant", principal=principal, session_id=session_id)
        first = await anext(frames)
        await frames.aclose()
        return first

    assert asyncio.run(read()) == MEDIA
    assert (worker.entered, worker.left) == (1, 1)


def _route(service):
    previous = app.dependency_overrides.copy()
    app.dependency_overrides.update({
        current_tenant: lambda: "tenant",
        current_principal: lambda: Principal("reader", {"tenant": frozenset({Role.VIEWER})}, {}),
        vision_screen_stream: lambda: service,
    })
    try:
        return TestClient(app).get(f"/api/v1/vision/explorations/{uuid4()}/screen/stream")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


@pytest.mark.parametrize("outcome,status", [
    ("frames", 200), ("cut", 200), ("idle", 204), ("refused", 503), ("hidden", 404),
])
def test_screen_stream_route_relays_or_answers_a_safe_status(outcome, status):
    closed = []

    async def frames():
        try:
            if outcome == "refused":
                raise RuntimeError("worker path /private must not leak")
            yield MEDIA
            yield PART
            if outcome == "cut":
                raise RuntimeError("worker went away")
            yield PART
        finally:
            closed.append(True)

    service = Mock()
    if outcome == "hidden":
        service.open.side_effect = VisionReplayNotFoundError()
    else:
        service.open.return_value = None if outcome == "idle" else frames()
    response = _route(service)
    assert response.status_code == status
    if status != 404:
        assert "no-store" in response.headers["cache-control"]
    if status == 200:
        assert response.headers["content-type"] == MEDIA.decode()
        assert response.content == (PART if outcome == "cut" else PART + PART)
    else:
        assert b"private" not in response.content
    if status in {204, 404}:
        assert not closed
    else:
        assert closed == [True]
