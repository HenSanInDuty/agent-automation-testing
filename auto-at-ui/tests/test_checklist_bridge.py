"""Phase 3: the checklist job protocol (spool, bridge service, model client) and its isolation.

No CLI and no model run here, except the posix-only test that drives `ClaudeProcess` with a fake
`claude` executable.
"""

import asyncio
import hashlib
import json
import os
import stat
import sys
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import codex_bridge_cli
import pytest
from agents.checklist.analyzer import analyze_batch
from agents.prompts import claude_bridge
from agents.prompts.checklist_analysis import SYSTEM_PROMPT, build_prompt
from application.checklist_bridge import ChecklistBridgeService
from auto_at.contracts.checklist_analysis import (
    ChecklistAnalysis,
    ChecklistAnalysisJob,
    RowPlan,
    analysis_schema,
)
from auto_at.contracts.codex_bridge import CodexBridgeReadiness, CodexUsage
from config import Settings
from domain.codex_bridge import BridgeProcessResult
from infrastructure.codex_bridge.checklist_model import ChecklistModelClient
from infrastructure.codex_bridge.checklist_process import ChecklistProcess, checklist_command
from infrastructure.codex_bridge.checklist_spool import ChecklistSpool
from infrastructure.codex_bridge.claude_process import ClaudeProcess, claude_command
from infrastructure.codex_bridge.spool import SpoolError

TENANT = "tenant-a"


def manual_plan(number):
    return RowPlan(row_no=number, row_class="manual", confidence=0.9,
                   manual_reason="design_comparison")


class FakeProcess:
    """The bridge's CLI: answers every requested row as manual, or with a scripted result."""

    def __init__(self, result=None):
        self.calls = []
        self.result = result

    async def run(self, request, directory, payload, stop):
        self.calls.append((request, payload))
        assert stop() is None
        if self.result is not None:
            return self.result
        rows = [item["row_no"] for item in json.loads(payload)["rows"]]
        return BridgeProcessResult(
            output=ChecklistAnalysis(rows=[manual_plan(n) for n in rows]),
            usage=CodexUsage(input_tokens=40, output_tokens=12),
        )


@pytest.fixture
def bridge(tmp_path):
    settings = Settings(
        _env_file=None, codex_bridge_enabled=True, codex_bridge_id=uuid4(),
        codex_bridge_allowed_tenant=TENANT, codex_bridge_host_spool=str(tmp_path),
        codex_bridge_container_spool=str(tmp_path), codex_bridge_engine="claude",
        codex_bridge_executable="/usr/local/bin/claude",
    )
    spool = ChecklistSpool(tmp_path / ".checklist", settings.codex_bridge_id, TENANT)
    process = FakeProcess()
    state = SimpleNamespace(
        settings=settings, spool=spool, process=process, verdict=[None],
        service=ChecklistBridgeService(spool, process),
    )
    state.client = lambda **extra: ChecklistModelClient(
        settings=settings, tenant_id=TENANT, project_id=uuid4(), correlation_id=uuid4(),
        check=lambda: state.verdict[0], spool=spool, poll_seconds=0.001, **extra,
    )
    return state


PAYLOAD = json.dumps({"rows": [{"row_no": 3, "page": "P", "area": "A", "item": "I",
                                "content": "C", "label": ""}]}).encode()


async def answered(bridge, job_id, payload=PAYLOAD, **extra):
    task = asyncio.create_task(bridge.client(**extra).analyze(job_id, payload))
    for _ in range(400):
        await asyncio.sleep(0.001)
        await bridge.service.run_once()
        if task.done():
            break
    return await asyncio.wait_for(task, timeout=3)


# ---- protocol -----------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_job_round_trips_through_the_spool_once_and_the_input_is_purged(bridge):
    job_id = uuid4()
    response = await answered(bridge, job_id)
    assert response.failure_code is None
    assert [row.row_no for row in response.output.rows] == [3]
    assert response.usage.input_tokens == 40
    (request, payload), = bridge.process.calls
    assert (request.provider, request.model, request.stage) == (
        "claude_cli", "claude-opus-5-5", "analysis")
    assert payload == PAYLOAD
    directory = bridge.spool.path(job_id)
    assert not (directory / "generation.json").exists()  # the rows are purged at once
    assert (directory / "response.schema.json").read_bytes() == analysis_schema()
    await bridge.service.run_once()
    assert len(bridge.process.calls) == 1


@pytest.mark.asyncio
async def test_a_job_that_already_exists_is_never_run_a_second_time(bridge):
    job_id = uuid4()
    await answered(bridge, job_id)
    again = await bridge.client().analyze(job_id, PAYLOAD)
    assert again.failure_code == "bridge_interrupted"
    assert len(bridge.process.calls) == 1


@pytest.mark.asyncio
async def test_without_an_answer_the_job_is_cancelled_at_its_deadline(bridge):
    job_id = uuid4()
    response = await bridge.client(max_seconds=1).analyze(job_id, PAYLOAD)  # no bridge running
    assert response.failure_code == "bridge_deadline_exceeded"
    assert (bridge.spool.path(job_id) / "cancel.json").exists()
    await bridge.service.run_once()  # the cancelled job is answered, never executed
    assert bridge.process.calls == []


@pytest.mark.asyncio
async def test_revoked_consent_before_publication_writes_nothing(bridge):
    bridge.verdict[0] = "bridge_policy_revoked"
    response = await bridge.client().analyze(uuid4(), PAYLOAD)
    assert response.failure_code == "bridge_policy_revoked"
    assert bridge.spool.jobs() == []


@pytest.mark.asyncio
async def test_consent_revoked_while_waiting_cancels_the_job_and_drops_the_answer(bridge):
    job_id = uuid4()
    calls = iter([None, None])  # publication check, first lease; then revoked

    def check():
        return next(calls, "bridge_policy_revoked")

    client = ChecklistModelClient(
        settings=bridge.settings, tenant_id=TENANT, project_id=uuid4(), correlation_id=uuid4(),
        check=check, spool=bridge.spool, poll_seconds=0.001,
    )
    task = asyncio.create_task(client.analyze(job_id, PAYLOAD))
    await asyncio.sleep(0.05)
    await bridge.service.run_once()  # the job runs under the lease
    response = await asyncio.wait_for(task, timeout=3)
    assert response.failure_code == "bridge_policy_revoked"  # the answer is not used


@pytest.mark.asyncio
async def test_a_failing_bridge_result_comes_back_as_its_failure_code(bridge):
    bridge.process.result = BridgeProcessResult(failure_code="bridge_malformed_output")
    response = await answered(bridge, uuid4())
    assert response.failure_code == "bridge_malformed_output" and response.output is None


@pytest.mark.asyncio
async def test_the_whole_analysis_runs_through_the_spool_end_to_end(bridge):
    rows = [SimpleNamespace(row_no=n, page="P", area="A", item="I", content="C", label="")
            for n in (3, 4)]
    task = asyncio.create_task(analyze_batch(
        bridge.client(), rows, job_id=uuid4(), min_confidence=0.6))
    for _ in range(400):
        await asyncio.sleep(0.001)
        await bridge.service.run_once()
        if task.done():
            break
    result = await asyncio.wait_for(task, timeout=3)
    assert result.completed and [p.row_no for p in result.plans] == [3, 4]


def make_job(bridge, payload=PAYLOAD, **changes):
    now = datetime.now(UTC)
    return ChecklistAnalysisJob(**{
        "job_id": uuid4(), "bridge_id": bridge.settings.codex_bridge_id, "tenant_id": TENANT,
        "project_id": uuid4(), "correlation_id": uuid4(),
        "input_hash": hashlib.sha256(payload).hexdigest(), "input_bytes": len(payload),
        "created_at": now, "deadline": now + timedelta(seconds=60)} | changes)


def test_the_spool_refuses_a_payload_that_does_not_match_the_job(bridge):
    with pytest.raises(SpoolError, match="input mismatch"):
        bridge.spool.publish(make_job(bridge), PAYLOAD + b" ")
    with pytest.raises(SpoolError, match="scope"):
        bridge.spool.publish(make_job(bridge, tenant_id="tenant-b"), PAYLOAD)
    assert bridge.spool.jobs() == []  # nothing half-written is left behind


def test_a_published_job_loads_back_and_a_second_publication_is_refused(bridge):
    job = make_job(bridge)
    bridge.spool.publish(job, PAYLOAD)
    assert bridge.spool.load(job.job_id) == job
    assert bridge.spool.payload(job) == PAYLOAD
    with pytest.raises(SpoolError, match="already published"):
        bridge.spool.publish(job, PAYLOAD)


# ---- isolation from the Vision jobs ------------------------------------------------------------


def test_the_checklist_argv_is_the_vision_argv_with_only_its_own_prompt_and_schema():
    request = SimpleNamespace(model="claude-opus-5-5")
    vision = claude_command("/usr/local/bin/claude", request, b'{"type":"object"}')
    mine = checklist_command("/usr/local/bin/claude", request, analysis_schema())
    assert len(vision) == len(mine)
    different = [i for i, (a, b) in enumerate(zip(vision, mine, strict=True)) if a != b]
    assert [vision[i - 1] for i in different] == ["--system-prompt", "--json-schema"]
    assert mine[mine.index("--system-prompt") + 1] == SYSTEM_PROMPT != claude_bridge.SYSTEM_PROMPT
    assert mine[mine.index("--tools") + 1] == ""
    assert json.loads(mine[mine.index("--json-schema") + 1]) == json.loads(analysis_schema())


def test_the_checklist_prompt_does_not_touch_the_pinned_vision_prompt_text():
    assert "checklist" not in claude_bridge.SYSTEM_PROMPT.lower()
    assert claude_bridge.PROMPT_VERSION == "claude-bridge-system-v1"


def test_the_codex_engine_never_builds_the_checklist_service(tmp_path):
    def settings(engine, executable):
        spool = tmp_path / engine
        spool.mkdir()
        return Settings(
            _env_file=None, codex_bridge_id=uuid4(), codex_bridge_allowed_tenant=TENANT,
            codex_bridge_container_spool=str(spool), codex_bridge_engine=engine,
            codex_bridge_executable=executable,
        ), spool

    codex, spool = settings("codex", "/usr/local/bin/codex")
    process, generation, checklist = codex_bridge_cli.build_engine(codex)
    assert generation is not None and checklist is None
    assert not (spool / ".checklist").exists()
    claude, spool = settings("claude", "/usr/local/bin/claude")
    process, generation, checklist = codex_bridge_cli.build_engine(claude)
    assert generation is None and isinstance(checklist, ChecklistBridgeService)
    assert (spool / ".checklist").is_dir() and not (spool / ".generation").exists()


@pytest.mark.asyncio
async def test_the_bridge_serves_the_checklist_service_beside_the_vision_loop(tmp_path):
    from application.codex_bridge import BridgeService

    class Spy:
        calls = 0

        async def run_once(self):
            Spy.calls += 1

    settings = SimpleNamespace(codex_bridge_enabled=True, codex_bridge_heartbeat_seconds=0.01,
                               codex_bridge_cancel_poll_seconds=0.01)

    class Spool:
        def lock(self, consumer=False):
            import contextlib

            return contextlib.nullcontext()

        def heartbeat(self, _):
            pass

        def reconcile(self, _):
            pass

        def jobs(self):
            return []

    readiness = CodexBridgeReadiness(
        provider="claude_cli", configured=True, online=True, authenticated=True,
        capabilities_qualified=True,
    )
    service = BridgeService(settings, Spool(), None, None, readiness, checklist=Spy())
    stopped = asyncio.Event()
    task = asyncio.create_task(service.serve(stopped))
    await asyncio.sleep(0.1)
    stopped.set()
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert Spy.calls >= 1


# ---- the checklist process ---------------------------------------------------------------------


class RecordingClaude:
    executable = "/usr/local/bin/claude"

    def __init__(self):
        self.seen = None

    async def run(self, request, directory, prompt, stop, *, argv=None, output_parser=None):
        self.seen = SimpleNamespace(prompt=prompt, argv=argv, parser=output_parser)
        return BridgeProcessResult(failure_code="bridge_provider_unavailable")


@pytest.mark.asyncio
async def test_the_process_builds_its_own_prompt_argv_and_parser_and_checks_the_schema(tmp_path):
    claude = RecordingClaude()
    directory = tmp_path / "job"
    directory.mkdir()
    (directory / "response.schema.json").write_bytes(analysis_schema())
    request = SimpleNamespace(model="claude-opus-5-5")
    await ChecklistProcess(claude).run(request, directory, PAYLOAD, lambda: None)
    assert claude.seen.prompt == build_prompt(PAYLOAD)
    assert claude.seen.argv[claude.seen.argv.index("--system-prompt") + 1] == SYSTEM_PROMPT
    good = ChecklistAnalysis(rows=[manual_plan(3)]).model_dump_json()
    assert claude.seen.parser(good).rows[0].row_no == 3

    claude.seen = None
    (directory / "response.schema.json").write_bytes(b'{"type":"object"}')  # a tampered schema
    result = await ChecklistProcess(claude).run(request, directory, PAYLOAD, lambda: None)
    assert result.failure_code == "bridge_malformed_output" and claude.seen is None


FAKE_CLAUDE = """#!/usr/bin/env python3
import json, sys
sys.stdin.read()
rows = %(rows)s
out = lambda event: print(json.dumps(event), flush=True)
out({"type": "system", "subtype": "init", "tools": ["StructuredOutput"], "mcp_servers": [],
     "model": "claude-opus-5-5"})
out({"type": "assistant", "message": {"model": "claude-opus-5-5", "content": [
    {"type": "tool_use", "name": "StructuredOutput", "id": "t1", "input": {}}]}})
out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1"}]}})
out({"type": "result", "subtype": "success", "is_error": False,
     "usage": {"input_tokens": 7, "output_tokens": 3},
     "structured_output": {"rows": rows}})
"""


@pytest.mark.skipif(os.name != "posix" or sys.platform == "win32", reason="claude -p is Linux-only")
@pytest.mark.asyncio
async def test_a_real_claude_process_returns_a_checklist_answer_without_the_vision_log_fields(
    tmp_path,
):
    executable = tmp_path / "claude"
    rows = json.dumps([json.loads(manual_plan(3).model_dump_json())])
    executable.write_text(FAKE_CLAUDE % {"rows": rows})
    executable.chmod(executable.stat().st_mode | stat.S_IEXEC)
    token = tmp_path / "token"
    token.write_text("secret-token")
    directory = tmp_path / "job"
    directory.mkdir()
    (directory / "response.schema.json").write_bytes(analysis_schema())
    job = make_job(SimpleNamespace(settings=SimpleNamespace(codex_bridge_id=uuid4())))
    result = await ChecklistProcess(ClaudeProcess(str(executable), str(token))).run(
        job, directory, PAYLOAD, lambda: None)
    assert result.failure_code is None, result
    assert [row.row_no for row in result.output.rows] == [3]
    assert result.usage.input_tokens == 7
