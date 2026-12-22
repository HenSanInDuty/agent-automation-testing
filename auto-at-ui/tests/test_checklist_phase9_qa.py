"""QA phase 9 (independent of the developer's file): gaps found while measuring on the local stack.

Run on the PostgreSQL fixture like `test_checklist_agent_rows.py`, whose helpers it reuses.
"""

from uuid import UUID

import pytest
from application.checklist_agent_rows import refusal_code
from application.vision import VisionStateError
from infrastructure.persistence.models import ChecklistResultModel, VisualExplorationSessionModel
from sqlalchemy import select
from test_checklist_agent_rows import (  # noqa: F401  (fixtures and helpers)
    agent_cells,
    agents,
    assessment,
    enable,
    end_session,
    go,
    sessions,
)
from test_checklist_analysis_routes import count
from test_checklist_analysis_routes import world as analysis_world  # noqa: F401
from test_checklist_runs_routes import (  # noqa: F401
    approve,
    finish_score,
    non_resolve_runs,
    prepare,
    start,
    state_in_db,
)
from test_checklist_runs_routes import results as read_results
from test_checklist_upload import quiet_alembic  # noqa: F401

pytest_plugins = ["vision_trace_fixtures"]


@pytest.fixture
def world(request):
    return request.getfixturevalue("analysis_world")


def test_q1_failed_batches_again_resubmits_an_unavailable_agent_row_under_a_new_key(world):
    """A session that ended `unavailable` is replaced by a new attempt (F-W1, was: 409)."""
    enable(world)
    checklist_id = go(world, agent_rows=2)
    finish_score(world, lambda _name: "pass")
    cells, _ = agent_cells(world, checklist_id)
    first, second = sorted(cells)
    end_session(world, cells[first]["session_id"], state="unavailable", reason="step_timeout")
    end_session(world, cells[second]["session_id"], task_assessment=assessment())
    body = read_results(world, checklist_id).json()
    assert body["checklist_state"] == "done"
    before = {item.id for item in sessions(world)}
    again = start(world, checklist_id, key="q1-failed-only", only_failed_batches=True)
    assert again.status_code == 202 and again.json()["batches_created"] == 0
    added = [item for item in sessions(world) if item.id not in before]
    assert len(added) == 1 and added[0].idempotency_key.endswith(f":{first}:a2")
    after, _ = agent_cells(world, checklist_id)
    assert after[first]["session_id"] == str(added[0].id)  # the old cell is replaced
    assert (after[first]["status"], after[first]["detail"]["code"]) == ("not_run", "agent_queued")
    assert after[second]["status"] == "agent_advisory"
    assert after[second]["session_id"] == cells[second]["session_id"]
    # the same request again is a replay: no third session
    assert start(world, checklist_id, key="q1-failed-only", only_failed_batches=True
                 ).status_code == 202
    assert len(sessions(world)) == len(before) + 1
    # while the new session runs a full run reuses it; once it ended `unavailable` again it
    # is resent as attempt 3 and a completed one is never resent
    end_session(world, str(added[0].id), state="unavailable", reason="step_timeout")
    agent_cells(world, checklist_id)
    assert start(world, checklist_id, key="q1-all").status_code == 202
    keys = sorted(item.idempotency_key.rsplit(":", 1)[-1] for item in sessions(world))
    assert keys.count("a3") == 1 and len(sessions(world)) == len(before) + 2


def test_q1b_failed_batches_again_is_still_refused_when_nothing_failed(world):
    enable(world)
    checklist_id = go(world, agent_rows=1)
    finish_score(world, lambda _name: "pass")
    cells, _ = agent_cells(world, checklist_id)
    (number,) = cells
    end_session(world, cells[number]["session_id"], task_assessment=assessment())
    assert read_results(world, checklist_id).json()["checklist_state"] == "done"
    before = len(sessions(world))
    refused = start(world, checklist_id, key="q1b", only_failed_batches=True)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "no_failed_batches")
    assert len(sessions(world)) == before


def test_q2_a_checklist_of_agent_rows_only_is_running_until_its_last_session_ends(world):
    """Stack run 3: three agent rows and no check batch. `done` must wait for the sessions."""
    enable(world)
    checklist_id = prepare(world, rows=3, model=agents(3))
    approve(world, checklist_id)
    assert start(world, checklist_id).status_code == 202
    cells, body = agent_cells(world, checklist_id)
    assert len(cells) == 3 and body["runs_total"] == 0 and non_resolve_runs(world) == 0
    assert body["checklist_state"] == "running"
    numbers = sorted(cells)
    for number in numbers[:2]:
        end_session(world, cells[number]["session_id"], task_assessment=assessment("not_achieved"))
    _, body = agent_cells(world, checklist_id)
    assert body["checklist_state"] == "running" and state_in_db(world, checklist_id) == "running"
    end_session(world, cells[numbers[2]]["session_id"], task_assessment=assessment("blocked"))
    after, body = agent_cells(world, checklist_id)
    assert body["checklist_state"] == "done"
    assert {c["status"] for c in after.values()} == {"agent_advisory"}
    assert body["counts"].get("pass", 0) == 0 and body["counts"]["agent_advisory"] == 3


def test_q3_a_vietnamese_task_of_the_full_500_characters_is_accepted(world):
    enable(world)
    task = ("Đọc tiêu đề mục “Khuyến mãi” và liệt kê các mục con. " * 12)[:500]
    assert len(task) == 500
    checklist_id = prepare(world, rows=2, model=agents(1, first_task=task))
    approve(world, checklist_id)
    assert start(world, checklist_id).status_code == 202
    cells, _ = agent_cells(world, checklist_id)
    (cell,) = cells.values()
    assert cell["detail"]["code"] == "agent_queued" and cell["session_id"]
    assert count(world, VisualExplorationSessionModel) == 1


def test_q4_no_advisory_session_ever_writes_a_pass_or_fail_result_row(world):
    """The stored rows (not only the projection): no agent row is `pass` / `fail` at any point."""
    enable(world)
    checklist_id = go(world, agent_rows=2)
    finish_score(world, lambda _name: "pass")
    cells, _ = agent_cells(world, checklist_id)
    for cell in cells.values():
        end_session(world, cell["session_id"], task_assessment=assessment("achieved"))
    agent_cells(world, checklist_id)
    with world.factory() as session:
        stored = list(session.scalars(select(ChecklistResultModel).where(
            ChecklistResultModel.checklist_id == UUID(str(checklist_id)),
            ChecklistResultModel.session_id.is_not(None))))
    assert len(stored) == 2
    assert {row.status for row in stored} == {"agent_advisory"}


@pytest.mark.parametrize(
    "message", ["", "x", "password=abc secret-TOKEN-123", "Origin is not allowed"])
def test_q5_a_refusal_code_is_closed_and_never_echoes_the_message(message):
    code = refusal_code(VisionStateError(message))
    assert code in {
        "bridge_offline", "task_rejected", "target_origin_not_allowed", "vision_policy_disabled",
        "submit_rejected"}
    assert message == "" or message not in code
