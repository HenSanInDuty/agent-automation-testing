"""ADR-047 F6: only a check whose evidence came from page text can make an assertion."""

import json

import pytest
from auto_at.contracts.agent_task_trace import AgentTaskAssessmentCopy
from auto_at.contracts.codex_bridge import (
    AgentTaskCheck,
    CodexPageTextItem,
    agent_loop_output_schema,
    parse_agent_output,
)
from domain.verified_text import ObservedText, verify_quotes
from pydantic import ValidationError

FOOTER = "Tên sản phẩm: Võ Lâm Chân Mệnh - bản quyền thuộc nhà phát hành"
LOGO = 'the cover image shows the logo "Võ Lâm Chân Mệnh"'


def seen_footer():
    seen = ObservedText()
    seen.add(type("O", (), {
        "page_text": (CodexPageTextItem(kind="paragraph", text=FOOTER),), "elements": (),
    })())
    return seen


def check(source, status="met", evidence=LOGO):
    fields = {} if source == "missing" else {"source": source}
    return AgentTaskCheck(
        expectation="Cover has the logo", status=status, evidence=evidence, **fields,
    )


def test_logo_seen_in_the_screenshot_makes_no_candidate_and_is_not_dropped():
    result = verify_quotes([check("screenshot")], seen_footer())
    assert result == {"items": [], "dropped": 0, "truncated": False}


def test_same_data_from_page_text_still_makes_the_candidate():
    result = verify_quotes([check("page_text")], seen_footer())
    assert result["items"] == [{"kind": "paragraph", "text": "Võ Lâm Chân Mệnh", "check_index": 0}]
    assert result["dropped"] == 0


@pytest.mark.parametrize("source", ["missing", None, "action"])
def test_missing_none_or_action_source_makes_no_candidate(source):
    result = verify_quotes([check(source)], seen_footer())
    assert result == {"items": [], "dropped": 0, "truncated": False}


def test_a_page_text_quote_that_matches_nothing_is_still_dropped():
    result = verify_quotes([check("page_text", evidence='shows "Unseen words"')], seen_footer())
    assert result["items"] == [] and result["dropped"] == 1


def test_check_index_follows_the_position_among_all_checks():
    result = verify_quotes([check("screenshot"), check("page_text")], seen_footer())
    assert [item["check_index"] for item in result["items"]] == [1]


# ------------------------------------------------------------------ contract and schema

def test_schema_sent_to_the_model_has_the_source_field_with_three_values_and_requires_it():
    node = json.loads(agent_loop_output_schema())["$defs"]["AgentTaskCheck"]
    assert "source" in node["required"] and set(node["required"]) == set(node["properties"])
    branches = node["properties"]["source"]["anyOf"]
    assert {"type": "null"} in branches
    enum = next(branch["enum"] for branch in branches if "enum" in branch)
    assert sorted(enum) == ["action", "page_text", "screenshot"]


def _result(checks):
    return json.dumps({"result": {
        "outcome": "task_result", "status": "achieved", "summary": "Done.", "checks": checks,
    }}).encode()


def test_output_parses_with_and_without_the_source():
    base = {"expectation": "e", "status": "met", "evidence": "v"}
    with_source = parse_agent_output(_result([base | {"source": "screenshot"}]))
    assert with_source.checks[0].source == "screenshot"
    without = parse_agent_output(_result([base]))
    assert without.checks[0].source is None
    as_null = parse_agent_output(_result([base | {"source": None}]))
    assert as_null.checks[0].source is None
    with pytest.raises(ValidationError):
        parse_agent_output(_result([base | {"source": "dom"}]))


def test_an_unset_source_is_absent_from_the_dump_a_set_one_is_kept():
    assert "source" not in check("missing").model_dump(mode="json")
    assert "source" not in check(None).model_dump(mode="json")
    assert check("action").model_dump(mode="json")["source"] == "action"


# ------------------------------------------------------------------ stored assessment and trace

def _assessment(checks):
    return {
        "schema_version": "v1", "status": "achieved", "summary": "Did the task.",
        "checks": checks, "source": "agent", "stop_reason": "agent_done",
        "facts": {"actions_completed": 1, "actions_failed": 0, "actions_blocked_or_skipped": 0},
        "advisory": True,
    }


def _dump(copy):
    data = copy.model_dump(mode="json")
    data.pop("verified_text")  # absent in these payloads; the trace hash drops it when None
    return data


def test_stored_assessment_keeps_the_source_and_an_old_one_keeps_its_shape():
    old = _assessment([{"expectation": "e", "status": "met", "evidence": "v"}])
    assert _dump(AgentTaskAssessmentCopy.model_validate(old)) == old
    new = _assessment(
        [{"expectation": "e", "status": "met", "evidence": "v", "source": "page_text"}]
    )
    copy = AgentTaskAssessmentCopy.model_validate(new)
    assert copy.checks[0].source == "page_text"
    assert _dump(copy) == new


def test_assessment_built_from_the_task_result_keeps_the_source_only_when_set():
    from auto_at.contracts.codex_bridge import AgentTaskResult
    from domain.vision_task_assessment import from_task_result

    facts = {"actions_completed": 0, "actions_failed": 0, "actions_blocked_or_skipped": 0}
    result = AgentTaskResult(
        status="achieved", summary="Done.",
        checks=(check("screenshot"), check("missing"), check(None)),
    )
    checks = from_task_result(result, facts)["checks"]
    assert checks[0]["source"] == "screenshot"
    assert "source" not in checks[1] and "source" not in checks[2]
