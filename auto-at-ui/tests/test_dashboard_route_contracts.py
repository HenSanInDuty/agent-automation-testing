"""Unauthenticated and malformed contracts for dashboard-facing route families."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from main import app


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/v1/auth/me"),
        ("get", "/api/v1/admin/users"),
        ("get", "/api/v1/projects"),
        ("get", f"/api/v1/test-generations/projects/{uuid4()}/policy"),
        ("get", f"/api/v1/runs/{uuid4()}"),
        ("get", f"/api/v1/runs/{uuid4()}/report"),
        ("get", "/api/v1/activities?run_id=not-a-uuid"),
        ("get", f"/api/v1/test-generations/requests/{uuid4()}"),
        ("get", "/api/v1/vision/policy"),
        ("get", "/api/v1/vision/providers"),
        ("get", "/api/v1/vision/explorations"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}"),
        ("post", f"/api/v1/vision/explorations/{uuid4()}/reload"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/actions"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/trajectory"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/trace"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/screen"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/screen/stream"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/locators"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/result"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/result/export"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/operation-frames/{uuid4()}"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/replay-frames"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/replay-frames/{uuid4()}"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/activities"),
        ("get", f"/api/v1/vision/explorations/{uuid4()}/activities/stream"),
        ("get", f"/api/v1/proposals/{uuid4()}"),
    ],
)
def test_dashboard_route_families_reject_unauthenticated_requests(method: str, path: str) -> None:
    response = getattr(TestClient(app), method)(path)

    assert response.status_code in {401, 422}


def test_login_rejects_a_malformed_request_without_disclosing_an_account() -> None:
    response = TestClient(app).post("/api/v1/auth/login", json={})

    assert response.status_code == 422
    assert "email" in str(response.json()["detail"])
