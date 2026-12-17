"""Phase 9: the agent rows of an approved checklist become `agent_loop` sessions, advisory only.

Pure cases cover the mapping from a session to a cell; the rest run on the PostgreSQL fixture with
the accounts and helpers of phase 6. No model, bridge or browser runs: a test finishes a session by
writing what the agent loop would have stored (`task_assessment`, `state`).
"""

import asyncio
from types import SimpleNamespace
from uuid import UUID

import pytest
from application.checklist_agent_rows import (
    SUMMARY_LIMIT,
    assessed,
    refusal_code,
    session_key,
)
from application.vision import RequestVisualExploration, VisionStateError
from auto_at.contracts.checklist_analysis import RowPlan
from auto_at.contracts.codex_bridge import CodexBridgeReadiness
from infrastructure.persistence.models import (
    ChecklistResultModel,
    ConfigurationModel,
    OutboxEventModel,
    VisualExplorationSessionModel,
)
from infrastructure.workflows.vision_publisher import publish_vision_once
from sqlalchemy import select
from test_checklist_analysis_routes import ENABLED_POLICY, Model, count, plan_for
from test_checklist_analysis_routes import world as analysis_world  # noqa: F401
from test_checklist_runs_routes import (  # noqa: F401  (fixtures and helpers)
    RUNNER,
    SERVICE,
    approve,
    cell,
    finish_score,
    non_resolve_runs,
    prepare,
    rows_of,
    start,
    state_in_db,
)
from test_checklist_runs_routes import results as read_results
from test_checklist_upload import quiet_alembic  # noqa: F401

pytest_plugins = ["vision_trace_fixtures"]


@pytest.fixture
def world(request):
    return request.getfixturevalue("analysis_world")


KEY = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
STATUSES = ["achieved", "not_achieved", "blocked", "inconclusive"]


def assessment(status="achieved", summary="Reached the menu.", checks=2):
    return {
        "schema_version": "v1", "status": status, "summary": summary, "advisory": True,
        "checks": [{"id": i} for i in range(checks)], "facts": {},
    }


def record(state="completed", task_assessment=None, reason=None):
    return SimpleNamespace(state=state, task_assessment=task_assessment, safe_failure_reason=reason)


# -- the mapping: a session is a suggestion, never a verdict ------------------------------------


@pytest.mark.parametrize("status", STATUSES)
def test_every_assessment_status_is_an_advisory_cell_and_never_pass_or_fail(status):
    result, fields = assessed(record(task_assessment=assessment(status)))
    assert result == "agent_advisory"
    assert fields == {"assessment_status": status, "summary": "Reached the menu.", "check_count": 2}


def test_the_summary_is_cut_at_500_characters():
    _, fields = assessed(record(task_assessment=assessment(summary="x" * 900)))
    assert len(fields["summary"]) == SUMMARY_LIMIT == 500


def test_an_unavailable_session_is_an_error_with_its_safe_reason():
    result, fields = assessed(record("unavailable", reason="provider_timeout"))
    assert (result, fields) == (
        "error", {"code": "session_unavailable", "safe_failure_reason": "provider_timeout"})


@pytest.mark.parametrize("state", ["queued", "running"])
def test_a_session_that_has_not_ended_stays_not_run(state):
    assert assessed(record(state)) == ("not_run", {})


@pytest.mark.parametrize("stored", [None, {}, {"status": "pass"}, {"status": "fail"}, "achieved"])
def test_a_completed_session_without_a_known_assessment_is_an_error(stored):
    assert assessed(record(task_assessment=stored)) == ("error", {"code": "assessment_missing"})


def test_a_cancelled_session_is_an_error():
    assert assessed(record("cancelled")) == ("error", {"code": "session_cancelled"})


@pytest.mark.parametrize(("message", "code"), [
    ("task intent contains credentials and cannot be accepted", "task_rejected"),
    ("target URL origin is not allowed by the project execution policy",
     "target_origin_not_allowed"),
    ("bridge_offline", "bridge_offline"),
    ("vision exploration is disabled by tenant policy", "vision_policy_disabled"),
    ("anything else, possibly with a secret", "submit_rejected"),
])
def test_a_refused_submit_becomes_a_stable_code(message, code):
    assert refusal_code(VisionStateError(message)) == code


# -- setup on the fixture -----------------------------------------------------------------------


def agents(count_of_agents, first_task=None):
    """The first rows are agent rows, the others `text_present` checks."""
    order: dict[int, int] = {}

    def decide(row_no):
        index = order.setdefault(row_no, len(order))
        if index < count_of_agents:
            return RowPlan(row_no=row_no, row_class="agent", confidence=0.9,
                           agent_task=first_task if first_task and index == 0
                           else f"Open the menu {index} and read the labels")
        return plan_for(row_no)

    return Model(decide=decide)


def enable(world, **policy):
    world.settings = world.settings.model_copy(update={
        "vision_agent_loop_enabled": True, "vision_trace_v4_enabled": True,
        "vision_intent_encryption_key": KEY})
    if policy:
        with world.factory.begin() as session:
            stored = session.scalar(select(ConfigurationModel))
            stored.value = {"vision": {**ENABLED_POLICY, **policy}}


def go(world, agent_rows=2, *, before_start=None):
    """An approved checklist with `agent_rows` agent rows and one check row, started."""
    checklist_id = prepare(world, rows=agent_rows + 1, model=agents(agent_rows))
    approve(world, checklist_id)
    if before_start is not None:
        before_start(world)  # what breaks after the plan was made and approved
    response = start(world, checklist_id)
    assert response.status_code == 202, response.text
    return checklist_id


def agent_cells(world, checklist_id, who=None):
    body = (read_results(world, checklist_id) if who is None else who).json()
    return {
        row["row_no"]: row["cells"]["desktop"] for row in body["rows"]
        if row["row_class"] == "agent"
    }, body


def sessions(world) -> list[VisualExplorationSessionModel]:
    with world.factory() as session:
        return list(session.scalars(
            select(VisualExplorationSessionModel).order_by(VisualExplorationSessionModel.created_at)
        ))


def end_session(world, session_id, state="completed", task_assessment=None, reason=None):
    with world.factory.begin() as session:
        stored = session.get(VisualExplorationSessionModel, UUID(str(session_id)))
        stored.state, stored.task_assessment = state, task_assessment
        stored.safe_failure_reason = reason


def count_submits(world, monkeypatch) -> list[int]:
    calls: list[int] = []
    original = RequestVisualExploration.execute

    def counting(self, **request):
        calls.append(1)
        return original(self, **request)

    monkeypatch.setattr(RequestVisualExploration, "execute", counting)
    return calls


# -- the gate and the permission ----------------------------------------------------------------


def test_before_an_approval_no_session_is_created_even_when_everything_is_enabled(world):
    enable(world)
    checklist_id = prepare(world, rows=3, model=agents(2))
    assert start(world, checklist_id).status_code == 409
    assert count(world, VisualExplorationSessionModel) == 0
    assert count(world, ChecklistResultModel) == 0


def test_a_runner_without_submit_generation_gets_404_and_nothing_is_created(world):
    enable(world)
    checklist_id = prepare(world, rows=3, model=agents(2))
    approve(world, checklist_id)
    assert start(world, checklist_id, who=SERVICE).status_code == 404  # CREATE_RUN only
    assert count(world, VisualExplorationSessionModel) == 0
    assert non_resolve_runs(world) == 0 and count(world, ChecklistResultModel) == 0


# -- not enabled: every agent row says why, the check batches still run -------------------------


def break_flag(world):
    world.settings = world.settings.model_copy(update={"vision_agent_loop_enabled": False})


def break_policy(world):
    with world.factory.begin() as session:
        session.scalar(select(ConfigurationModel)).value = {
            "vision": {**ENABLED_POLICY, "enabled": False}}


def break_consent(world):
    with world.factory.begin() as session:
        session.scalar(select(ConfigurationModel)).value = {
            "vision": {**ENABLED_POLICY, "codex": {"dom_transfer_accepted": False}}}


def break_bridge(world):
    world.ready.value = CodexBridgeReadiness()


def break_bridge_provider(world):
    world.ready.value = world.ready.value.model_copy(update={"provider": "codex_cli"})


@pytest.mark.parametrize(("breaker", "code"), [
    (break_flag, "agent_rows_not_enabled"),
    (break_policy, "vision_policy_disabled"),
    (break_consent, "vision_policy_disabled"),
    (break_bridge, "bridge_offline"),
    (break_bridge_provider, "bridge_offline"),
])
def test_when_the_agent_cannot_run_every_agent_row_is_not_run_with_a_reason(
    world, monkeypatch, breaker, code
):
    enable(world)
    submits = count_submits(world, monkeypatch)
    checklist_id = go(world, agent_rows=2, before_start=breaker)
    cells, body = agent_cells(world, checklist_id)
    assert len(cells) == 2
    assert {(c["status"], c["detail"]["code"], c["session_id"]) for c in cells.values()} == {
        ("not_run", code, None)}
    assert submits == [] and count(world, VisualExplorationSessionModel) == 0
    assert body["runs_total"] == 2 and non_resolve_runs(world) == 2  # the check batches exist
    assert state_in_db(world, checklist_id) == "running"


# -- submit -------------------------------------------------------------------------------------


def test_each_agent_row_is_one_agent_loop_session_in_row_order_with_its_idempotency_key(world):
    enable(world)
    checklist_id = go(world, agent_rows=2)
    found = sessions(world)
    assert len(found) == 2
    cells, _ = agent_cells(world, checklist_id)
    assert list(cells) == sorted(cells)
    with world.factory() as session:
        approval = session.scalar(select(ChecklistResultModel.approval_id))
    for number, stored in zip(cells, found, strict=True):
        assert stored.idempotency_key == session_key(approval, number)
        assert (stored.exploration_engine, stored.trace_version, stored.state) == (
            "agent_loop", "v4", "queued")
        assert stored.target_url == "https://shop.test/"
        assert (stored.provider, stored.model) == ("claude_cli", "claude-opus-5-5")
        assert str(stored.id) == cells[number]["session_id"]
        assert (cells[number]["status"], cells[number]["detail"]["code"]) == (
            "not_run", "agent_queued")
        assert cells[number]["run_id"] is None
    with world.factory() as session:
        events = list(session.scalars(select(OutboxEventModel.event_type)))
    assert events.count("agent.visual_exploration.requested.v1") == 2


def test_the_mobile_cell_of_an_agent_row_stays_manual(world):
    enable(world)
    checklist_id = go(world, agent_rows=1)
    body = read_results(world, checklist_id).json()
    row = next(r for r in body["rows"] if r["row_class"] == "agent")
    assert (row["cells"]["mobile"]["status"], row["cells"]["mobile"]["detail"]["code"]) == (
        "manual", "agent_desktop_only")


def test_the_same_request_again_and_a_new_run_of_the_same_approval_create_no_second_session(world):
    enable(world)
    checklist_id = go(world, agent_rows=2)
    assert start(world, checklist_id).json()["replayed"] is True  # the same Idempotency-Key
    assert count(world, VisualExplorationSessionModel) == 2
    finish_score(world, lambda _name: "pass")
    cells, _ = agent_cells(world, checklist_id)
    for cell_ in cells.values():
        end_session(world, cell_["session_id"], task_assessment=assessment())
    assert read_results(world, checklist_id).json()["checklist_state"] == "done"
    again = start(world, checklist_id, key="second-run")  # `done` -> `running`, a new request
    assert again.status_code == 202 and again.json()["replayed"] is False
    assert count(world, VisualExplorationSessionModel) == 2  # the keys of the approval are reused
    after, _ = agent_cells(world, checklist_id)
    assert {c["session_id"] for c in after.values()} == {c["session_id"] for c in cells.values()}


def test_more_agent_rows_than_the_quota_send_the_rest_later(world):
    enable(world, max_requests_per_minute=2)
    checklist_id = go(world, agent_rows=3)
    cells, _ = agent_cells(world, checklist_id)
    queued = [n for n, c in cells.items() if c["detail"]["code"] == "agent_queued"]
    limited = [n for n, c in cells.items() if c["detail"]["code"] == "rate_limited"]
    assert (queued, limited) == (sorted(cells)[:2], sorted(cells)[2:])
    assert count(world, VisualExplorationSessionModel) == 2
    assert cells[limited[0]]["status"] == "not_run" and cells[limited[0]]["session_id"] is None
    # the checklist is done once the two sessions ended; the third row is sent by the next run
    finish_score(world, lambda _name: "pass")
    for number in queued:
        end_session(world, cells[number]["session_id"], task_assessment=assessment())
    assert read_results(world, checklist_id).json()["checklist_state"] == "done"
    assert start(world, checklist_id, key="next").status_code == 202
    after, _ = agent_cells(world, checklist_id)
    assert count(world, VisualExplorationSessionModel) == 3
    assert after[limited[0]]["detail"]["code"] == "agent_queued"
    assert {after[n]["session_id"] for n in queued} == {cells[n]["session_id"] for n in queued}


def test_a_row_the_session_refuses_is_an_error_and_the_other_rows_are_still_sent(world):
    enable(world)
    checklist_id = prepare(
        world, rows=3, model=agents(2, first_task="Read the menu when token: abc123 is set"))
    approve(world, checklist_id)
    assert start(world, checklist_id).status_code == 202
    cells, _ = agent_cells(world, checklist_id)
    first, other = sorted(cells)
    assert (cells[first]["status"], cells[first]["detail"]["code"]) == ("error", "task_rejected")
    assert cells[first]["session_id"] is None
    assert cells[other]["detail"]["code"] == "agent_queued"
    assert count(world, VisualExplorationSessionModel) == 1


# -- project ------------------------------------------------------------------------------------


@pytest.mark.parametrize("status", STATUSES)
def test_a_finished_session_becomes_an_advisory_cell_that_is_not_counted_as_passed(world, status):
    enable(world)
    checklist_id = go(world, agent_rows=1)
    finish_score(world, lambda _name: "pass")
    cells, body = agent_cells(world, checklist_id)
    (number, queued), = cells.items()
    assert queued["status"] == "not_run"
    end_session(world, queued["session_id"], task_assessment=assessment(status, "x" * 700, 3))
    cells, body = agent_cells(world, checklist_id)
    done = cells[number]
    assert done["status"] == "agent_advisory"
    assert done["detail"]["assessment_status"] == status and done["detail"]["check_count"] == 3
    assert len(done["detail"]["summary"]) == 500 and "code" not in done["detail"]
    assert done["detail"]["renderer_version"]
    assert body["counts"]["agent_advisory"] == 1
    assert body["counts"] == {"pass": 2, "agent_advisory": 1, "manual": 1}  # check x2, agent mobile
    assert body["checklist_state"] == "done"


def test_an_unavailable_session_is_an_error_cell_and_the_checklist_still_ends(world):
    enable(world)
    checklist_id = go(world, agent_rows=1)
    finish_score(world, lambda _name: "pass")
    (number, queued), = agent_cells(world, checklist_id)[0].items()
    end_session(world, queued["session_id"], state="unavailable", reason="bridge_offline")
    cells, body = agent_cells(world, checklist_id)
    assert (cells[number]["status"], cells[number]["detail"]["code"]) == (
        "error", "session_unavailable")
    assert cells[number]["detail"]["safe_failure_reason"] == "bridge_offline"
    assert body["checklist_state"] == "done"


def test_the_checklist_is_not_done_while_a_session_runs_even_when_every_run_finished(world):
    enable(world)
    checklist_id = go(world, agent_rows=2)
    finish_score(world, lambda _name: "pass")
    cells, body = agent_cells(world, checklist_id)
    assert body["checklist_state"] == "running" and body["runs_done"] == body["runs_total"] == 2
    assert state_in_db(world, checklist_id) == "running"
    first, second = (c["session_id"] for c in cells.values())
    end_session(world, first, task_assessment=assessment())
    _, body = agent_cells(world, checklist_id)
    assert body["checklist_state"] == "running"  # one session is still going
    assert start(world, checklist_id, key="again").json()["detail"]["code"] == "checklist_running"
    end_session(world, second, task_assessment=assessment("blocked"))
    _, body = agent_cells(world, checklist_id)
    assert body["checklist_state"] == "done" and state_in_db(world, checklist_id) == "done"


def test_a_running_session_changes_no_cell_when_the_results_are_read_again(world):
    enable(world)
    checklist_id = go(world, agent_rows=1)
    end_session(world, next(iter(agent_cells(world, checklist_id)[0].values()))["session_id"],
                state="running")
    first, _ = agent_cells(world, checklist_id)
    second, _ = agent_cells(world, checklist_id)
    assert first == second
    assert {c["status"] for c in first.values()} == {"not_run"}


# -- one session after another ------------------------------------------------------------------


class Handler:
    """Stands for the agent loop: records when each event is handled and takes a moment."""

    def __init__(self, outcomes=()):
        self.spans: list[tuple[str, float, float]] = []
        self.outcomes = list(outcomes)

    async def execute(self, event):
        loop = asyncio.get_running_loop()
        started = loop.time()
        await asyncio.sleep(0.05)
        self.spans.append((event.payload["session_id"], started, loop.time()))
        return self.outcomes.pop(0) if self.outcomes else "done"


def publish(world, handler) -> int:
    return asyncio.run(publish_vision_once(world.factory, world.settings, handler=handler))


def test_the_publisher_handles_the_sessions_of_one_checklist_one_after_another(world):
    enable(world)
    go(world, agent_rows=3)
    handler = Handler()
    assert publish(world, handler) == 3
    spans = sorted(handler.spans, key=lambda span: span[1])
    assert {span[0] for span in spans} == {str(item.id) for item in sessions(world)}
    for (_, _, ended), (_, began, _) in zip(spans, spans[1:], strict=False):
        assert ended <= began  # the next session starts after the previous one ended


def test_a_busy_session_is_left_for_the_next_pass_and_does_not_hold_the_others(world):
    enable(world)
    go(world, agent_rows=2)
    handler = Handler(outcomes=["busy"])
    assert publish(world, handler) == 1  # the second one was handled and published
    assert len(handler.spans) == 2
    assert publish(world, Handler()) == 1  # the busy one is offered again
