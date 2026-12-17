"""Executable fixtures lock the Python/TypeScript execution boundary at v1."""

import json
from pathlib import Path

from auto_at.contracts.execution import (
    ArtifactPolicy,
    PlaywrightTestSourceMode,
)
from auto_at.contracts.execution import (
    TestExecutionRequest as ExecutionRequest,
)
from auto_at.contracts.execution import (
    TestExecutionResult as ExecutionResult,
)

FIXTURE_DIRECTORY = (
    Path(__file__).resolve().parents[1] / "packages" / "contracts" / "fixtures" / "execution-v1"
)


def load_fixture(name: str) -> dict[str, object]:
    return json.loads((FIXTURE_DIRECTORY / name).read_text(encoding="utf-8"))


def test_web_ui_request_fixture_validates_against_execution_contract_v1() -> None:
    request = ExecutionRequest.model_validate(load_fixture("request.web-ui.json"))

    assert request.contract_version == "v1"
    assert request.target_type == "web_ui"
    assert request.runner_config["browser"] == "chromium"


def test_passed_result_fixture_validates_against_execution_contract_v1() -> None:
    result = ExecutionResult.model_validate(load_fixture("result.passed.json"))

    assert result.contract_version == "v1"
    assert result.status == "passed"
    assert result.artifacts[0].content_type == "application/zip"


def test_generated_test_request_fixture_validates_against_execution_contract_v1() -> None:
    request = ExecutionRequest.model_validate(load_fixture("request.playwright-test-source.json"))
    config = PlaywrightTestSourceMode.model_validate(request.runner_config)

    assert request.contract_version == "v1"
    assert config.mode == "playwright_test_source"


def test_default_artifact_policy_keeps_trace_and_video_only_for_a_failing_run() -> None:
    policy = ArtifactPolicy()

    assert (policy.trace_on_success, policy.video_on_success) == (False, False)
    assert policy.screenshot_on_success is True
    assert (policy.trace_on_failure, policy.video_on_failure, policy.screenshot_on_failure) == (
        True,
        True,
        True,
    )
    # The default also applies when a request leaves the whole policy out.
    request = ExecutionRequest.model_validate(
        {k: v for k, v in load_fixture("request.web-ui.json").items() if k != "artifact_policy"}
    )
    assert request.artifact_policy == policy
    assert request.contract_version == "v1"


def test_fixtures_that_state_their_policy_keep_it() -> None:
    request = ExecutionRequest.model_validate(load_fixture("request.web-ui.json"))

    assert (request.artifact_policy.trace_on_success, request.artifact_policy.video_on_success) == (
        True,
        True,
    )
