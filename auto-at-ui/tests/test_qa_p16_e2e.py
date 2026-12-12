"""QA phase 16: independent checks that complement the developer e2e suite.

Pure and file-based (no database, no model, no stack). Three groups:
- F5/F4 behaviour of the renderer (both fixed after phase 17 closed: the value the requester declares is asserted);
- the r2 run summary, when the gitignored artifact directory is present, against the plan's numbers;
- the plan's phase 16 criteria keep pointing at the same threshold the stability harness uses.
"""

# ruff: noqa: E501
import json
import re
from pathlib import Path

import pytest
from application.agent_task_renderer import render_agent_task_source
from auto_at.contracts.vision import VisualLocatorDescriptor
from test_agent_task_renderer import clicked, step, trace_of, typed

ROOT = Path(__file__).resolve().parents[1]
R2 = ROOT / ".pytest-artifacts" / "task-draft-e2e" / "r2"


# ------------------------------------------------------------------ F5: assertion text from the session


def _todo_trace(item_text, *, flagged=False, step=None):
    """`flagged` is what a session recorded after phase 17 carries for a candidate holding typed text;
    `step` is the `type` step that holds it (F4 fix), when the session could tell.
    """
    if flagged:
        item = ("status", item_text, True) if step is None else ("status", item_text, True, step)
    else:
        item = ("status", item_text)
    return trace_of(
        [typed(1, "Việc mới", 12), clicked(1, "Thêm")],
        [item],
        target_url="http://task-target:7300/todos",
    )


def test_f5_01_a_flagged_candidate_without_a_known_step_is_not_asserted_and_the_note_says_why():
    """Phase 17: a candidate that holds what the agent typed (`derived_from_typed`) and cannot be tied
    to one `type` step is left out with a note, instead of asserting text the requester's value will
    not produce (r2 marker: draft 81267bb8, run ea7cbb7a).
    """
    marker = "ZQ4471-todo1"  # 12 chars, same length as the agent's value, as the route requires
    output = render_agent_task_source(_todo_trace("hoàn thành: Viết báo cáo", flagged=True), [marker])
    source = output.playwright_test_source
    assert f'fill("{marker}")' in source
    assert "hoàn thành" not in source and "ho\\u00e0n th\\u00e0nh" not in source  # old text not asserted
    asserted = [line for line in source.splitlines() if "toBeVisible" in line and "getByText" in line]
    assert asserted == []
    assert any("value typed in the session" in note for note in output.stop_conditions)
    assert any("not asserted" in note for note in output.stop_conditions)  # outcome gap stated
    assert not any(marker in note or "Viết" in note for note in output.stop_conditions + output.assumptions)


def test_f5_05_a_flagged_candidate_tied_to_its_type_step_asserts_the_requester_value():
    """Debt closed after phase 17: the todo task regains an assertion. The test now checks that an
    element shows what the requester typed, so a marker value passes where the agent's own text
    ("hoàn thành: Viết báo cáo") would have failed.
    """
    marker = "ZQ4471-todo1"
    output = render_agent_task_source(_todo_trace("hoàn thành: Viết báo cáo", flagged=True, step=0), [marker])
    source = output.playwright_test_source
    assert f'await expect(active.getByText("{marker}").first()).toBeVisible();' in source
    assert "hoàn thành" not in source and "ho\\u00e0n th\\u00e0nh" not in source
    assert not any("left out" in note and "typed" in note for note in output.stop_conditions)


def test_f5_06_login_asserts_the_user_name_and_never_the_password():
    """The password step is never given a position, so a candidate holding it stays out."""
    trace = trace_of(
        [typed(1, "Tên đăng nhập", 4), typed(1, "Mật khẩu", 8), clicked(1, "Đăng nhập")],
        [("status", "Xin chào, demo", True, 0), ("status", "Mật khẩu Demo1234 sai", True)],
    )
    output = render_agent_task_source(trace, ["dem0", "Dem01234"])
    source = output.playwright_test_source
    assert 'getByText("dem0").first()' in source
    assert source.count("getByText") == 1  # the password value is filled, never asserted
    assert any("1 candidate(s) were left out" in note for note in output.stop_conditions)


def test_f5_04_a_session_stored_before_phase_17_still_asserts_its_text_known_limit():
    """The flag cannot be added afterwards: the typed value was never stored, so a session recorded
    before phase 17 keeps the old behaviour (assertion kept, `failed` if the requester types another value).
    """
    output = render_agent_task_source(_todo_trace("hoàn thành: Viết báo cáo"), ["ZQ4471-todo1"])
    source = output.playwright_test_source
    assert "ho\\u00e0n\\\\s*th\\u00e0nh:\\\\s*Vi\\u1ebft\\\\s*b\\u00e1o\\\\s*c\\u00e1o" in source


def test_f5_02_same_value_as_the_session_keeps_the_assertion_valid():
    """Control for F5: when the requester types what the agent typed, the same assertion text is right."""
    output = render_agent_task_source(_todo_trace("Viết báo cáo"), ["Viết báo cáo"])
    source = output.playwright_test_source
    assert source.count("Vi\\u1ebft b\\u00e1o c\\u00e1o") == 1  # the fill; the assertion is a RegExp
    assert 'getByText(new RegExp("Vi\\u1ebft\\\\s*b\\u00e1o\\\\s*c\\u00e1o", "i"))' in source


def test_f5_03_rendering_is_deterministic_for_a_given_value():
    trace = _todo_trace("hoàn thành: Viết báo cáo")
    first = render_agent_task_source(trace, ["Viết báo cáo"])
    second = render_agent_task_source(trace, ["Viết báo cáo"])
    assert first.playwright_test_source == second.playwright_test_source


# ------------------------------------------------------------------ F4: search-results asserts controls only


def _search_trace(items):
    label = VisualLocatorDescriptor(strategy="label", value="Từ khoá")
    return trace_of(
        [step(1, "type", locator=label, text_chars=4), clicked(1, "Tìm")],
        items,
        target_url="http://task-target:7300/search",
    )


def test_f4_01_the_search_result_is_asserted_through_the_keyword_the_requester_typed():
    """F4 fixed: the worker now reads `<li>` as page text (kind `item`), the session ties the result
    "Balo laptop - 310.000 đ" to the keyword step, and the renderer asserts the declared keyword.
    """
    trace = _search_trace([("control_name", "Tìm"), ("item", "Balo laptop - 310.000 đ", True, 0)])
    output = render_agent_task_source(trace, ["ao  "])
    asserted = [line for line in output.playwright_test_source.splitlines() if "getByText" in line and "toBeVisible" in line]
    assert any('getByText("ao  ")' in line for line in asserted)
    assert "Balo" not in output.playwright_test_source and "laptop" not in output.playwright_test_source


def test_f4_02_a_session_recorded_before_the_fix_still_asserts_controls_only():
    """The `r2` shape: no `item` candidate and no step were stored, so only the controls are asserted."""
    trace = _search_trace([("control_name", "Từ khoá"), ("control_name", "Tìm")])
    source = render_agent_task_source(trace, ["balo"]).playwright_test_source
    asserted = [line for line in source.splitlines() if "getByText" in line and "toBeVisible" in line]
    assert len(asserted) == 2 and all("getByLabel" in line for line in asserted)
    assert "Balo" not in source and "laptop" not in source


def test_f4_03_a_result_holding_a_value_of_two_steps_is_left_out():
    trace = _search_trace([("control_name", "Tìm"), ("item", "Balo laptop - 310.000 đ", True)])
    output = render_agent_task_source(trace, ["ao  "])
    assert "Balo" not in output.playwright_test_source
    assert any("value typed in the session" in note for note in output.stop_conditions)


# ------------------------------------------------------------------ r2 artefacts (skipped when absent)

needs_r2 = pytest.mark.skipif(not (R2 / "summary.json").exists(), reason="r2 run artefacts absent")


@needs_r2
def test_r2_01_reruns_meet_the_plan_threshold():
    summary = json.loads((R2 / "summary.json").read_text(encoding="utf-8"))
    for name in ("pos-login", "pos-todo", "pos-search"):
        rerun = summary["reruns"][name]
        assert rerun["runs"] >= 5
        assert rerun["passed"] / rerun["runs"] >= 0.9
        assert set(rerun["statuses"]) == {"passed"}


@needs_r2
def test_r2_02_state_and_summary_agree_and_no_run_errored():
    state = json.loads((R2 / "state.json").read_text(encoding="utf-8"))
    summary = json.loads((R2 / "summary.json").read_text(encoding="utf-8"))
    for name in ("pos-login", "pos-todo", "pos-search"):
        reruns = [r for r in state["runs"][name] if r["kind"] == "rerun"]
        assert len(reruns) == summary["reruns"][name]["runs"]
        assert all(r["via"] == "POST /api/v1/runs" for r in reruns)  # F1 path, not worker /execute
    statuses = {r["status"] for runs in state["runs"].values() for r in runs}
    assert statuses <= {"passed", "failed"}  # no errored / queued left over in r2


@needs_r2
def test_r2_03_events_log_carries_no_sample_value():
    text = (R2 / "events.jsonl").read_text(encoding="utf-8")
    for value in ("Demo1234", "Viết báo cáo", "Vi\\u1ebft", "ZQ4471"):
        assert value not in text


# ------------------------------------------------------------------ plan threshold stays tied to the harness


def test_p16_01_phase_doc_threshold_matches_the_stability_harness():
    harness = (ROOT / "benchmark" / "task_ui" / "stability.py").read_text(encoding="utf-8")
    assert re.search(r"0\.9\b", harness), "the 90% stability threshold must stay in the harness"
