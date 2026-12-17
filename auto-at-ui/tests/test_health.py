import logging
from uuid import uuid4

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from main import app


def test_health_check() -> None:
    response = TestClient(app).get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "control-plane"}


def request_records(caplog, event: str = "api.request.completed") -> list[logging.LogRecord]:
    return [record for record in caplog.records if getattr(record, "event", None) == event]


def test_a_route_with_an_id_logs_one_line_with_the_full_pattern_and_the_real_path(caplog) -> None:
    caplog.set_level(logging.INFO)
    run_id = str(uuid4())

    response = TestClient(app).get(f"/api/v1/runs/{run_id}?token=private")

    (record,) = request_records(caplog)
    assert record.method == "GET"
    # `include_router` prefixes the pattern: the route object alone would say `/runs/{run_id}`.
    assert record.route == "/api/v1/runs/{run_id}"
    assert record.path == f"/api/v1/runs/{run_id}"
    assert record.status_code == response.status_code
    assert isinstance(record.duration_ms, int) and record.duration_ms >= 0
    assert "private" not in repr(record.__dict__)


def test_a_literal_segment_that_equals_a_parameter_value_is_not_taken_for_the_parameter(
    caplog,
) -> None:
    caplog.set_level(logging.INFO)

    TestClient(app).get("/api/v1/runs/runs/artifacts")

    (record,) = request_records(caplog)
    assert record.route == "/api/v1/runs/{run_id}/artifacts"
    assert record.path == "/api/v1/runs/runs/artifacts"


def test_a_request_that_matches_no_route_is_logged_as_unmatched(caplog) -> None:
    caplog.set_level(logging.INFO)

    response = TestClient(app).get("/api/v1/nothing-here/42")

    (record,) = request_records(caplog)
    assert response.status_code == 404
    assert record.route == "unmatched"
    assert record.path == "/api/v1/nothing-here/42"
    assert record.status_code == 404


def test_a_successful_healthz_writes_no_line(caplog) -> None:
    caplog.set_level(logging.INFO)

    assert TestClient(app).get("/healthz").status_code == 200

    assert not [record for record in caplog.records if record.name == "main"]


def test_a_healthz_answer_of_400_or_more_is_logged(caplog) -> None:
    caplog.set_level(logging.INFO)

    response = TestClient(app).post("/healthz")

    (record,) = request_records(caplog)
    assert response.status_code == 405
    assert record.path == "/healthz"
    assert record.route == "/healthz"
    assert record.status_code == 405


@pytest.fixture
def exploding_route():
    async def explode(item: str):
        raise RuntimeError("private exception text")

    route = APIRoute("/api/v1/log-test-explode/{item}", explode)
    app.router.routes.append(route)
    yield
    app.router.routes.remove(route)


def test_a_failing_route_logs_the_error_class_and_never_the_exception_text(
    caplog, exploding_route
) -> None:
    caplog.set_level(logging.INFO)

    response = TestClient(app).get("/api/v1/log-test-explode/abc")

    (record,) = request_records(caplog, "api.request.failed")
    assert response.status_code == 500
    assert record.levelno == logging.ERROR
    assert record.error_type == "RuntimeError"
    assert record.method == "GET"
    assert record.route == "/api/v1/log-test-explode/{item}"
    assert record.path == "/api/v1/log-test-explode/abc"
    assert isinstance(record.duration_ms, int) and record.duration_ms >= 0
    assert "private exception text" not in repr(record.__dict__) + record.getMessage()
    assert not request_records(caplog)
