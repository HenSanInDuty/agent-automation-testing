"""QA: live screen stream route, disconnect and re-authorization (no database, no network)."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from api.v1.dependencies.authorization import current_principal, current_tenant
from api.v1.dependencies.vision import vision_screen_stream
from application.vision_screen import VisionScreenStream
from domain.authorization import Principal, Role
from fastapi.testclient import TestClient
from main import app

MEDIA = b"multipart/x-mixed-replace; boundary=auto-at-frame"
PART = b"Content-Type: image/jpeg\r\nContent-Length: 3\r\n\r\nabc\r\n--auto-at-frame\r\n"


async def _call_and_disconnect(service, after_chunks):
    """Drive the ASGI app by hand: read `after_chunks` body chunks, then send http.disconnect."""
    app.dependency_overrides.update({
        current_tenant: lambda: "tenant",
        current_principal: lambda: Principal("reader", {"tenant": frozenset({Role.VIEWER})}, {}),
        vision_screen_stream: lambda: service,
    })
    sent, disconnect, seen = [], asyncio.Event(), asyncio.Event()
    state = {"body": 0}
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
        "scheme": "http",
        "path": f"/api/v1/vision/explorations/{uuid4()}/screen/stream", "raw_path": b"",
        "query_string": b"",
        "headers": [(b"host", b"test")], "client": ("127.0.0.1", 1), "server": ("test", 80),
        "root_path": "",
    }
    queue = asyncio.Queue()
    await queue.put({"type": "http.request", "body": b"", "more_body": False})

    async def receive():
        item = await queue.get()
        if item is None:
            await disconnect.wait()
            return {"type": "http.disconnect"}
        return item

    async def send(message):
        sent.append(message)
        if message["type"] == "http.response.body" and message.get("body"):
            state["body"] += 1
            if state["body"] >= after_chunks:
                seen.set()
                disconnect.set()

    await queue.put(None)
    try:
        await asyncio.wait_for(app(scope, receive, send), timeout=10)
    finally:
        app.dependency_overrides.clear()
    return sent


def test_client_disconnect_closes_the_frames_generator_and_the_worker_scope():
    closed = []
    produced = []

    async def frames():
        try:
            yield MEDIA
            while True:  # a page that never stops changing
                produced.append(1)
                yield PART
                await asyncio.sleep(0.01)
        finally:
            closed.append(True)

    service = Mock()
    service.open.return_value = frames()
    sent = asyncio.run(_call_and_disconnect(service, after_chunks=3))
    assert sent[0]["status"] == 200
    assert closed == [True], "generator `frames` must be closed after the viewer disconnects"
    assert len(produced) < 100, "the relay kept pulling frames long after the disconnect"


def test_disconnect_with_the_real_use_case_leaves_the_worker_scope():
    state = {"entered": 0, "left": 0}

    class Worker:
        async def __aenter__(self):
            state["entered"] += 1
            return self

        async def __aexit__(self, *error):
            state["left"] += 1

        async def screen_stream(self, identity):
            yield MEDIA
            while True:
                yield PART
                await asyncio.sleep(0.01)

    repository = Mock()
    repository.get.return_value = SimpleNamespace(
        project_id=uuid4(), trace_version="v4", fencing_token=1, state="running")

    class Sessions:
        def __enter__(self):
            return repository

        def __exit__(self, *error):
            return None

    service = VisionScreenStream(Sessions, Worker)
    asyncio.run(_call_and_disconnect(service, after_chunks=2))
    assert (state["entered"], state["left"]) == (1, 1)


def _route_real(repository_state):
    """One reconnect against the real use case; `repository_state` is the session right now."""
    repository = Mock()
    repository.get.return_value = repository_state

    class Sessions:
        def __enter__(self):
            return repository

        def __exit__(self, *error):
            return None

    class Worker:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *error):
            return None

        async def screen_stream(self, identity):
            yield MEDIA
            yield PART

    service = VisionScreenStream(Sessions, Worker)
    app.dependency_overrides.update({
        current_tenant: lambda: "tenant",
        current_principal: lambda: Principal("reader", {"tenant": frozenset({Role.VIEWER})}, {}),
        vision_screen_stream: lambda: service,
    })
    try:
        return TestClient(app).get(f"/api/v1/vision/explorations/{uuid4()}/screen/stream")
    finally:
        app.dependency_overrides.clear()


def test_reconnect_after_the_session_completed_or_access_was_revoked():
    live = SimpleNamespace(project_id=uuid4(), trace_version="v4", fencing_token=1, state="running")
    assert _route_real(live).status_code == 200
    done = SimpleNamespace(**{**live.__dict__, "state": "completed"})
    assert _route_real(done).status_code == 204
    assert _route_real(None).status_code == 404


def test_revoked_viewer_gets_404_without_touching_the_worker():
    live = SimpleNamespace(project_id=uuid4(), trace_version="v4", fencing_token=1, state="running")
    repository = Mock()
    repository.get.return_value = live
    touched = []

    class Sessions:
        def __enter__(self):
            return repository

        def __exit__(self, *error):
            return None

    class Worker:
        async def __aenter__(self):
            touched.append(1)
            return self

        async def __aexit__(self, *error):
            return None

        async def screen_stream(self, identity):
            yield MEDIA

    service = VisionScreenStream(Sessions, Worker)
    app.dependency_overrides.update({
        current_tenant: lambda: "tenant",
        # the principal lost every role in this tenant
        current_principal: lambda: Principal("reader", {"other": frozenset({Role.VIEWER})}, {}),
        vision_screen_stream: lambda: service,
    })
    try:
        response = TestClient(app).get(f"/api/v1/vision/explorations/{uuid4()}/screen/stream")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 404
    assert touched == []
