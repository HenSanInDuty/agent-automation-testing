import asyncio
import json
import logging
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from application import checklist_analysis_events
from application.artifact_retention import ExpiryResult
from application.checklist_analysis_events import ChecklistAnalysisEventProcessor
from config import Settings
from infrastructure.artifacts.rustfs import ArtifactStorageError
from infrastructure.observability import (
    JsonFormatter,
    Metrics,
    configure_logging,
    current_trace_context,
    redact,
    reset_trace_context,
    trace_context,
)
from infrastructure.workflows import job_worker, run_dispatch


def test_trace_context_preserves_correlation_id_and_w3c_shape() -> None:
    correlation_id = uuid4()
    context = trace_context(correlation_id)

    assert context.correlation_id == correlation_id
    assert len(context.traceparent().split("-")) == 4


def test_trace_context_keeps_valid_upstream_trace_id() -> None:
    upstream_trace_id = "a" * 32
    context = trace_context(uuid4(), f"00-{upstream_trace_id}-{'b' * 16}-01")

    assert context.traceparent().split("-")[1] == upstream_trace_id


def test_trace_context_is_cleared_at_the_request_boundary() -> None:
    trace_context(uuid4())
    reset_trace_context()

    assert current_trace_context() is None


def test_json_formatter_has_context_and_redacts_secret_shaped_values() -> None:
    context = trace_context(uuid4())
    logger = logging.getLogger("test.telemetry")
    record = logger.makeRecord(
        logger.name,
        logging.INFO,
        __file__,
        1,
        "Transport accepted bearer private-value?token=private-value",
        (),
        None,
        extra={"event": "runner.request.accepted", "run_id": "run-1", "authorization": "secret"},
    )

    payload = json.loads(JsonFormatter("test-service", "test").format(record))

    assert payload["correlation_id"] == str(context.correlation_id)
    assert payload["run_id"] == "run-1"
    assert "private-value" not in json.dumps(payload)
    assert payload["authorization"] == "[REDACTED]"
    assert redact({"token": "private"}) == {"token": "[REDACTED]"}
    reset_trace_context()


def test_metrics_exports_phase_six_metric_names() -> None:
    metrics = Metrics()
    for name in (
        "queue_delay",
        "run_duration",
        "retry_count",
        "failure_class",
        "artifact_failure",
        "agent_latency",
        "agent_cost",
        "proposal_acceptance",
        "false_healing",
    ):
        metrics.increment(name)

    assert metrics.snapshot()["false_healing"] == 1
    assert "auto_at_false_healing_total 1" in metrics.prometheus()


# -- configure_logging: which third-party lines reach stdout ----------------------------------

_THIRD_PARTY = ("httpx", "httpcore", "uvicorn", "uvicorn.access", "uvicorn.error", "fastapi")


@pytest.fixture
def fresh_logging():
    """`configure_logging` runs once per process; give it a clean slate and put the state back."""
    root = logging.getLogger()
    saved_root = (list(root.handlers), root.level, root.__dict__.pop("_auto_at_json_logging", None))
    saved = {
        name: (list(logging.getLogger(name).handlers), logging.getLogger(name).level,
               logging.getLogger(name).propagate)
        for name in _THIRD_PARTY
    }
    yield
    root.handlers[:] = saved_root[0]
    root.setLevel(saved_root[1])
    if saved_root[2] is not None:
        root._auto_at_json_logging = saved_root[2]
    else:
        root.__dict__.pop("_auto_at_json_logging", None)
    for name, (handlers, level, propagate) in saved.items():
        logger = logging.getLogger(name)
        logger.handlers[:] = handlers
        logger.setLevel(level)
        logger.propagate = propagate


def test_http_client_loggers_stop_at_warning_and_the_uvicorn_access_line_is_dropped(
    fresh_logging, capsys
) -> None:
    configure_logging(Settings(json_logging_enabled=True), service="test-service")

    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("httpcore").level == logging.WARNING
    access = logging.getLogger("uvicorn.access")
    assert access.propagate is False and access.handlers == []

    logging.getLogger("httpx").info("HTTP Request: GET http://worker/health")
    logging.getLogger("httpcore").info("connect_tcp.started")
    access.info('127.0.0.1 - "GET /healthz HTTP/1.1" 200')
    assert capsys.readouterr().out == ""

    logging.getLogger("httpx").warning("slow")
    logging.getLogger("uvicorn.error").info("Application startup complete.")
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [line["event"] for line in lines] == ["httpx", "uvicorn.error"]
    assert {line["service"] for line in lines} == {"test-service"}


def test_configure_logging_changes_nothing_when_json_logging_is_off(fresh_logging) -> None:
    before = {name: logging.getLogger(name).level for name in ("httpx", "httpcore")}
    propagate = logging.getLogger("uvicorn.access").propagate

    configure_logging(Settings(json_logging_enabled=False))

    assert {name: logging.getLogger(name).level for name in before} == before
    assert logging.getLogger("uvicorn.access").propagate is propagate
    assert not getattr(logging.getLogger(), "_auto_at_json_logging", False)


# -- error lines carry the error class --------------------------------------------------------


def _events(caplog, event: str) -> list[logging.LogRecord]:
    return [record for record in caplog.records if getattr(record, "event", None) == event]


def _first(caplog, event: str) -> logging.LogRecord:
    return _events(caplog, event)[0]


class _StopLoop(Exception):
    pass


def _retention_loop(monkeypatch, execute) -> None:
    @contextmanager
    def session(_factory):
        yield MagicMock()

    async def stop_after_one_round(_seconds):
        raise _StopLoop

    monkeypatch.setattr(job_worker, "create_session_factory", MagicMock())
    monkeypatch.setattr(job_worker, "transactional_session", session)
    monkeypatch.setattr(job_worker, "SqlAlchemyArtifactRepository", MagicMock())
    monkeypatch.setattr(job_worker, "RustFSArtifactStore", MagicMock())
    monkeypatch.setattr(
        job_worker, "ExpireArtifacts", lambda *_: SimpleNamespace(execute=execute)
    )
    monkeypatch.setattr(job_worker.asyncio, "sleep", stop_after_one_round)
    with pytest.raises(_StopLoop):
        asyncio.run(job_worker.expire_artifacts_forever(Settings()))


def test_a_retention_round_that_raises_logs_the_error_class_only(monkeypatch, caplog) -> None:
    caplog.set_level(logging.INFO)

    def execute():
        raise ConnectionRefusedError("rustfs.private:9000")

    _retention_loop(monkeypatch, execute)

    record = _first(caplog, "artifact.retention.failed")
    assert record.levelno == logging.ERROR
    assert record.error_type == "ConnectionRefusedError"
    assert "rustfs.private" not in repr(record.__dict__)
    assert not _events(caplog, "artifact.retention.completed")


@pytest.mark.parametrize("deleted,failed", [(0, 0), (3, 1)])
def test_every_retention_round_writes_a_completed_line_even_when_nothing_was_due(
    monkeypatch, caplog, deleted, failed
) -> None:
    caplog.set_level(logging.INFO)

    _retention_loop(monkeypatch, lambda: ExpiryResult(deleted=deleted, failed=failed))

    (record,) = _events(caplog, "artifact.retention.completed")
    assert (record.deleted_count, record.failed_count) == (deleted, failed)
    assert not _events(caplog, "artifact.retention.failed")


def test_a_retention_round_with_failures_says_which_error_class_and_uri_scheme(
    monkeypatch, caplog
) -> None:
    caplog.set_level(logging.INFO)
    result = ExpiryResult(deleted=1, failed=2, failed_by={"ValueError/file": 2})

    _retention_loop(monkeypatch, lambda: result)

    (record,) = _events(caplog, "artifact.retention.completed")
    assert record.failed_by == {"ValueError/file": 2}


def test_a_failed_outbox_round_and_a_failed_debug_evidence_round_log_the_error_class(
    monkeypatch, caplog
) -> None:
    caplog.set_level(logging.INFO)

    async def stop_after_one_round(_seconds):
        raise _StopLoop

    monkeypatch.setattr(job_worker.asyncio, "sleep", stop_after_one_round)

    @contextmanager
    def failing_session(_factory):
        raise TimeoutError("private-host")
        yield

    monkeypatch.setattr(job_worker, "create_session_factory", MagicMock())
    monkeypatch.setattr(job_worker, "transactional_session", failing_session)
    with pytest.raises(_StopLoop):
        asyncio.run(job_worker.publish_forever(Settings()))
    with pytest.raises(_StopLoop):
        asyncio.run(job_worker.expire_vision_debug_evidence_forever(Settings()))

    for event in ("workflow.outbox.publish_failed", "vision.debug_evidence.expiry_failed"):
        record = _first(caplog, event)
        assert record.levelno == logging.ERROR
        assert record.error_type == "TimeoutError"
        assert "private-host" not in repr(record.__dict__)


def test_a_failed_outbox_round_does_not_stop_the_next_round(monkeypatch, caplog) -> None:
    caplog.set_level(logging.INFO)
    sessions: list[str] = []
    sleeps: list[float] = []

    @contextmanager
    def flaky_session(_factory):
        sessions.append("open")
        if len(sessions) == 1:
            raise TimeoutError("private-host")
        yield MagicMock()

    class Publisher:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def execute(self) -> int:
            return 3

    async def publish_vision_once(*_args) -> int:
        return 0

    async def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 2:
            raise _StopLoop

    monkeypatch.setattr(job_worker.asyncio, "sleep", sleep)
    monkeypatch.setattr(job_worker, "create_session_factory", MagicMock())
    monkeypatch.setattr(job_worker, "transactional_session", flaky_session)
    monkeypatch.setattr(job_worker, "PublishOutbox", Publisher)
    monkeypatch.setattr(job_worker, "publish_vision_once", publish_vision_once)
    with pytest.raises(_StopLoop):
        asyncio.run(job_worker.publish_forever(Settings()))

    assert len(sessions) == 2
    assert len(_events(caplog, "workflow.outbox.publish_failed")) == 1
    (record,) = _events(caplog, "workflow.outbox.published")
    assert record.published_count == 3
    assert sleeps == [Settings().run_dispatch_poll_interval_seconds] * 2


def test_a_failed_artifact_promotion_logs_the_error_class(monkeypatch, caplog) -> None:
    caplog.set_level(logging.INFO)
    request = SimpleNamespace(
        run_id="run-1", correlation_id=uuid4(), artifact_policy=SimpleNamespace(retain_days=1)
    )
    result = SimpleNamespace(status=SimpleNamespace(value="passed"))

    @contextmanager
    def session(_factory):
        yield MagicMock()

    class Promotion:
        def __init__(self, *_args) -> None:
            pass

        def persist_result_artifacts(self, *_args) -> None:
            raise ArtifactStorageError("bucket private-bucket is missing")

    for name in (
        "SqlAlchemyRunRepository", "SqlAlchemyActivityEventRepository",
        "SqlAlchemyArtifactRepository", "SqlAlchemyAuditEventRepository",
        "SqlAlchemyCatalogRepository", "SqlAlchemyOutboxEventRepository", "ActivityEvent",
        "HttpPlaywrightTransport", "RustFSArtifactStore", "RequestFailureTriage",
        "RequestRunReport", "RecordDeterministicResult", "GetRun",
    ):
        monkeypatch.setattr(run_dispatch, name, MagicMock())
    monkeypatch.setattr(run_dispatch, "transactional_session", session)
    monkeypatch.setattr(run_dispatch, "VerifiedArtifactPromotion", Promotion)
    monkeypatch.setattr(
        run_dispatch, "DispatchRun",
        lambda *_: SimpleNamespace(execute=lambda *_a: (MagicMock(), result)),
    )
    monkeypatch.setattr(
        run_dispatch, "TestExecutionRequest",
        SimpleNamespace(model_validate=lambda _payload: request),
    )

    outcome = run_dispatch.dispatch_one_attempt(
        Settings(),
        MagicMock(),
        SimpleNamespace(tenant_id="tenant-a", payload={"request": {}, "run_id": "run-1"}),
        1,
    )

    assert outcome["status"] == "passed"
    record = _first(caplog, "artifact.promotion_failed")
    assert record.levelno == logging.ERROR
    assert record.error_type == "ArtifactStorageError"
    assert record.run_id == "run-1"
    assert "private-bucket" not in repr(record.__dict__)


def test_a_crashed_checklist_batch_logs_the_error_class_and_not_the_row_text(
    monkeypatch, caplog
) -> None:
    caplog.set_level(logging.INFO)
    analysis = SimpleNamespace(
        id=uuid4(), checklist_id=uuid4(), output={"row_nos": [1]}, state="running",
        failure_reason=None,
    )
    checklist = SimpleNamespace(
        id=uuid4(), state="analyzing", upload_id=uuid4(), tenant_id="tenant-a"
    )
    repository = MagicMock()
    repository.claim_analysis.return_value = analysis
    repository.lock_checklist.return_value = checklist
    repository.list_analyses.return_value = [analysis]  # the batch belongs to the newest request
    repository.rows_by_numbers.return_value = [SimpleNamespace(row_no=1)]
    repository.project_of.return_value = uuid4()
    processor = ChecklistAnalysisEventProcessor(
        repository, MagicMock(), Settings(), read_policy=MagicMock(), readiness=MagicMock(),
        model_factory=MagicMock(), read_page_run=MagicMock(), cancel_page_run=MagicMock(),
    )

    async def crash(*_args, **_kwargs):
        raise KeyError("private row text")

    monkeypatch.setattr(processor, "_check", lambda _tenant: (lambda: None))
    monkeypatch.setattr(processor, "_complete_if_last", lambda *_args: None)
    monkeypatch.setattr(checklist_analysis_events, "analyze_batch", crash)
    event = SimpleNamespace(
        event_type=checklist_analysis_events.EVENT_TYPE, tenant_id="tenant-a",
        correlation_id=uuid4(), payload={"analysis_id": str(analysis.id)},
    )

    assert asyncio.run(processor.execute(event)) == "batch_failed"

    record = _first(caplog, "checklist.analysis.batch_crashed")
    assert record.levelno == logging.ERROR
    assert record.error_type == "KeyError"
    assert record.analysis_id == str(analysis.id)
    assert "private row text" not in repr(record.__dict__) + record.getMessage()
