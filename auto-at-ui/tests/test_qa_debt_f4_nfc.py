"""QA of the two debts closed after plan agent-loop-task-testing: NFC overlap (debt 1) and the F4
`typed_step` rule + list-item page text (debt 2).

Pure (no database, no model, no stack) except the node syntax check. Complements the developer
tests; the worker side (`li` page text) lives in `workers/playwright/src/qa-debt-li-text.spec.ts`
and shares `workers/playwright/src/fixtures/qa-debt-li-samples.json` with the parity case here.
"""

# ruff: noqa: E501  (the generated lines and rule tables are single lines)
import json
import shutil
import subprocess
import unicodedata
from pathlib import Path
from types import SimpleNamespace

import pytest
from application.agent_task_renderer import AgentTaskRenderRefused, render_agent_task_source
from application.vision_agent_loop import note_typed
from application.vision_source_renderer import literal
from auto_at.contracts.agent_task_trace import AgentTaskAssessmentCopy, VerifiedTextItem
from auto_at.contracts.vision import validate_locator_value
from domain.verified_text import (
    derived_from_typed,
    sensitive_typed_target,
    typed_match,
    verify_quotes,
)
from pydantic import ValidationError
from test_agent_task_renderer import assessment, clicked, lines_of, trace_of, typed
from test_vision_verified_text import check, observation, seen_of

SAMPLES = Path(__file__).parents[1] / "workers/playwright/src/fixtures/qa-debt-li-samples.json"
TYPED = True


def asserts(output):
    """The assertion lines of the generated test (the lines that expect a visible text)."""
    return [line for line in lines_of(output) if "getByText" in line]


def nfc(text):
    return unicodedata.normalize("NFC", text)


def nfd(text):
    return unicodedata.normalize("NFD", text)


# ----------------------------------------------------------------------------- debt 1: NFC


@pytest.mark.parametrize(
    "text",
    ["Viết báo cáo", "Đăng nhập thành công", "Mộng Chí Tôn", "Ệ ệ ễ ở ự", "Nguyễn Văn Ánh"],
)
def test_nfc01_nfd_and_nfc_overlap_both_ways(text):
    assert nfc(text) != nfd(text)
    assert derived_from_typed(nfc(text), [nfd(text)]) is True
    assert derived_from_typed(nfd(text), [nfc(text)]) is True
    assert derived_from_typed(f"hoàn thành: {nfc(text)}", [nfd(text)]) is True  # candidate longer
    assert derived_from_typed(nfd(text), [f"xin {nfc(text)} nhé"]) is True  # typed value longer


def test_nfc02_a_mixed_form_value_still_overlaps():
    mixed = nfc("Viết") + nfd(" báo cáo")
    assert derived_from_typed(nfc("Viết báo cáo"), [mixed]) is True


@pytest.mark.parametrize(
    ("page", "typed_value"),
    [
        ("Việt Nam", "Viet Nam"),  # diacritics are not folded
        ("Viết báo cáo", "viet bao cao"),
        ("Dạ", "Da"),
        ("Tìm kiếm", "Tim kiem"),
    ],
)
def test_nfc03_normalisation_does_not_fold_diacritics_no_false_positive(page, typed_value):
    assert derived_from_typed(page, [typed_value]) is False
    assert derived_from_typed(nfd(page), [nfd(typed_value)]) is False


def test_nfc04_stored_text_keeps_the_page_form_and_the_step_is_named():
    page = nfc("hoàn thành: Viết báo cáo")
    value = nfd("Viết báo cáo")
    result = verify_quotes(
        [check(f'status "{page}"')], seen_of(observation([("status", page)])), [(value, 0)]
    )
    (item,) = result["items"]
    assert item["text"] == page and unicodedata.is_normalized("NFC", item["text"])
    assert item["derived_from_typed"] is True and item["typed_step"] == 0
    assert value not in json.dumps(result, ensure_ascii=False)
    assert nfd(page) not in json.dumps(result, ensure_ascii=False)


def test_nfc05_nfd_quote_from_the_model_against_an_nfc_page_is_recorded_not_asserted():
    """Observation, pinned: matching the model's quote to the page is not part of the debt (the
    page and the quote are compared as before); only the typed-value overlap is normalised."""
    page = nfc("Đã lưu việc mới")
    result = verify_quotes([check(f'"{nfd(page)}"')], seen_of(observation([("status", page)])))
    assert result["dropped"] + len(result["items"]) >= 1  # never raises, never fabricates text
    for item in result["items"]:
        assert item["text"] == page


# ----------------------------------------------------------------------------- debt 2: typed_step


def test_f401_typed_match_names_one_step_only_when_one_step_is_touched():
    values = [("alpha-one", 0), ("bravo-two", 1), ("charlie-3", None)]
    assert typed_match("hit alpha-one here", values) == (True, 0)
    assert typed_match("bravo-two", values) == (True, 1)
    assert typed_match("alpha-one and bravo-two", values) == (True, None)  # two steps
    assert typed_match("charlie-3 shown", values) == (True, None)  # step cannot be asserted
    assert typed_match("alpha-one charlie-3", values) == (True, None)  # one good, one bad
    assert typed_match("nothing here", values) == (False, None)
    assert typed_match("alpha-one", ["alpha-one"]) == (True, None)  # bare string: no position
    # the same value typed twice at two steps is two steps: the position is not guessable
    assert typed_match("alpha-one", [("alpha-one", 0), ("alpha-one", 1)]) == (True, None)
    assert typed_match("alpha-one", [("alpha-one", 2), ("alpha-one", 2)]) == (True, 2)


@pytest.mark.parametrize(
    ("input_type", "name", "text", "sensitive"),
    [
        ("password", "Mật khẩu", "Demo1234", True),
        ("PASSWORD", "x", "abc", True),
        ("text", "Mật khẩu", "Demo1234", True),
        ("text", "MẬT KHẨU", "Demo1234", True),
        (nfd("text"), nfd("Mật khẩu"), "Demo1234", True),
        ("text", "Password confirm", "x", True),
        ("text", "API token", "x", True),
        ("text", "CVV", "123", True),
        ("text", "Secret answer", "x", True),
        ("text", "Tên đăng nhập", "password=abc", True),  # value the credential guard refuses
        ("text", "Tên đăng nhập", "a@b.com", True),
        ("text", "Tên đăng nhập", "12345678", True),
        ("text", "Tên đăng nhập", " demo", True),  # leading space: guard refuses
        ("text", "Tên đăng nhập", "demo", False),
        ("text", "Việc mới", "Viết báo cáo", False),
        ("search", "Từ khoá", "balo", False),
        (None, None, "balo", False),
    ],
)
def test_f402_sensitive_typed_target(input_type, name, text, sensitive):
    assert sensitive_typed_target(input_type, name, text) is sensitive


def _rendered(**refs):
    return SimpleNamespace(
        refs={k: SimpleNamespace(input_type=t, name=n) for k, (t, n) in refs.items()}
    )


def _batch(*actions):
    return SimpleNamespace(
        actions=tuple(SimpleNamespace(kind=k, text=t, ref=r) for k, t, r in actions)
    )


def test_f403_login_pipeline_password_never_gets_a_position_so_it_is_never_asserted():
    """note_typed -> verify_quotes -> trace -> renderer, the login task end to end, no stack."""
    rendered = _rendered(**{"3:1": ("text", "Tên đăng nhập"), "3:2": ("password", "Mật khẩu")})
    remembered = []
    entries = [{"result": {}}, {"result": {}}, {"result": {}}]
    note_typed(
        _batch(("type", "demo", "3:1"), ("type", "Demo1234", "3:2"), ("click", None, "3:3")),
        entries, 3, rendered, remembered, 0,
    )
    assert remembered == [("demo", 0), ("Demo1234", None)]
    observed = [("status", "Xin chào, demo"), ("alert", "Mật khẩu Demo1234 đúng"), ("heading", "Hi")]
    result = verify_quotes(
        [check('"Xin chào, demo" "Mật khẩu Demo1234 đúng" "Hi"')], seen_of(observation(observed)),
        remembered,
    )
    items = [
        (i["kind"], i["text"], *([TYPED, i["typed_step"]] if "typed_step" in i else
                                 [TYPED] if i.get("derived_from_typed") else []))
        for i in result["items"]
    ]
    assert ("status", "Xin chào, demo", TYPED, 0) in items
    assert ("alert", "Mật khẩu Demo1234 đúng", TYPED) in items  # flagged, no step
    trace = trace_of(
        [typed(1, "Tên đăng nhập", 4), typed(1, "Mật khẩu", 8), clicked(1, "Đăng nhập")], items
    )
    output = render_agent_task_source(trace, ["alic", "Other999"])
    source = output.playwright_test_source
    assert 'getByText("alic")' in source
    assert "Other999" in source  # the fill only
    assert source.count("Other999") == 1 and source.count("alic") == 2  # fill + assertion
    assert "demo" not in source and "Demo1234" not in source
    assert [line for line in asserts(output) if "Other999" in line] == []
    assert any("1 candidate(s) were left out" in n for n in output.stop_conditions)
    assert not any("Other999" in n or "alic" in n for n in output.stop_conditions + output.assumptions)


def test_f404_two_type_steps_in_one_candidate_are_left_out_with_a_note():
    trace = trace_of(
        [typed(1, "A", 5), typed(1, "B", 5), clicked(1, "Go")],
        [("status", "alpha and bravo", TYPED)],  # no step: two values touched
    )
    output = render_agent_task_source(trace, ["zulu1", "yank2"])
    assert asserts(output) == []
    assert any("left out" in n and "value typed in the session" in n for n in output.stop_conditions)


def test_f405_an_old_flagged_item_without_a_step_keeps_the_phase_17_behaviour():
    trace = trace_of(
        [typed(1, "Việc", 4), clicked(1, "Thêm")],
        [("status", "hoàn thành: abcd", TYPED), ("heading", "Danh sách")],
    )
    output = render_agent_task_source(trace, ["wxyz"])
    wanted = f'new RegExp({literal(r"Danh\s*sách")}, "i")'
    assert asserts(output) == [f"  await expect(active.getByText({wanted}).first()).toBeVisible();"]
    assert "abcd" not in output.playwright_test_source and "hoàn thành" not in output.playwright_test_source
    assert any("1 candidate(s) were left out" in n for n in output.stop_conditions)


def one_step(value):
    """A trace with one `type` step whose declared length is the value's (else the renderer
    refuses on length before it ever reaches the assertion, and the case proves nothing)."""
    return trace_of(
        [typed(1, "Việc", len(value)), clicked(1, "Thêm")], [("status", "x abcd", TYPED, 0)]
    )


@pytest.mark.parametrize("value", ["   ", "\t\t"])
def test_f406_a_blank_declared_value_is_not_asserted(value):
    output = render_agent_task_source(one_step(value), [value])  # must render, not refuse
    assert asserts(output) == []
    assert any("left out" in n for n in output.stop_conditions)


HOSTILE = [
    'say "hi"',
    "back\\slash",
    "a.*+?^${}()|[]b",
    "${process.env.X}",
    "`tick` ${1+1}",
    "</script><b>",
    "tab\tin",
    "new\nline",
    "a b c",
    "'single'",
    "dấu \"nháy\" và \\ ngược",
    "😀 emoji",
]


@pytest.mark.parametrize("value", HOSTILE)
def test_f407_hostile_values_never_break_the_generated_source(value, tmp_path):
    try:
        output = render_agent_task_source(one_step(value), [value])
    except AgentTaskRenderRefused as refused:
        assert refused.code != "input_value_mismatch"  # a real policy refusal, not a length slip
        assert value not in str(refused)  # refused cleanly, value not echoed
        return
    source = output.playwright_test_source
    assert f"getByText({literal(value)})" in source  # JSON-escaped literal, nothing raw
    assert literal(value) == json.dumps(value, ensure_ascii=True)
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    target = tmp_path / "generated.spec.mjs"
    target.write_text(source, encoding="utf-8")
    done = subprocess.run(
        [node, "--check", str(target)], capture_output=True, text=True, timeout=60, check=False
    )
    assert done.returncode == 0, done.stderr
    assert not any(value in note for note in output.stop_conditions + output.assumptions)


@pytest.mark.parametrize("value", ["password=abc", "token xyz", "a@b.co", "12345678", "process", "eval(x)"])
def test_f408_the_value_assertion_follows_the_same_source_policy_as_the_fill(value):
    """The assertion repeats the declared value, so it must be accepted or refused exactly like the
    `fill()` of that value: never accepted where the fill would be refused, never an extra refusal."""
    plain = trace_of([typed(1, "Việc", len(value)), clicked(1, "Thêm")], [("heading", "H")])
    with_step = one_step(value)
    outcomes = []
    for trace in (plain, with_step):
        try:
            output = render_agent_task_source(trace, [value])
            outcomes.append(("rendered", output.playwright_test_source.count(literal(value))))
        except AgentTaskRenderRefused as refused:
            assert value not in str(refused)
            outcomes.append(("refused", refused.code))
    if outcomes[0][0] == "refused":
        assert outcomes[1][0] == "refused"
    else:
        assert outcomes[1] == ("rendered", outcomes[0][1] + 1)  # the fill, plus the one assertion


def test_f409_the_render_is_deterministic():
    trace = trace_of([typed(1, "Việc", 7), clicked(1, "Thêm")], [("status", "x abcd", TYPED, 0)])
    first = render_agent_task_source(trace, ["Mua sữa"])
    second = render_agent_task_source(trace, ["Mua sữa"])
    assert first.playwright_test_source == second.playwright_test_source
    assert first.stop_conditions == second.stop_conditions


# ----------------------------------------------------------------------------- trace_hash, old sessions

OLD = {
    "schema_version": "v1", "status": "achieved", "summary": "Did the task.",
    "checks": [{"expectation": "Result shown", "status": "met", "evidence": "'x'"}],
    "source": "agent", "stop_reason": "agent_done",
    "facts": {"actions_completed": 1, "actions_failed": 0, "actions_blocked_or_skipped": 0},
    "advisory": True,
}


def test_h01_old_stored_shapes_round_trip_byte_for_byte():
    phase16 = OLD | {"verified_text": {"items": [{"kind": "status", "text": "Hi", "check_index": 0}],
                                       "dropped": 0, "truncated": False}}
    phase17 = OLD | {"verified_text": {"items": [
        {"kind": "status", "text": "Hi abcd", "check_index": 0, "derived_from_typed": True}],
        "dropped": 0, "truncated": False}}
    for stored in (phase16, phase17):
        copy = AgentTaskAssessmentCopy.model_validate(stored)
        assert copy.model_dump(mode="json") == stored
        assert copy.verified_text.items[0].typed_step is None
        assert json.dumps(copy.model_dump(mode="json"), sort_keys=True) == json.dumps(
            stored, sort_keys=True)


def test_h02_old_session_trace_hash_does_not_move_when_the_item_is_flagged_without_a_step():
    steps = [typed(1, "Việc", 4), clicked(1, "Thêm")]
    flagged = trace_of(steps, [("status", "Hi abcd", TYPED)])
    payload = flagged.model_dump(mode="json", exclude={"trace_hash"})
    assert "typed_step" not in json.dumps(payload)
    assert flagged.trace_hash == flagged.compute_hash()
    # byte-level cross-check against the HEAD code is done in the report (worktree), not here
    with_step = trace_of(steps, [("status", "Hi abcd", TYPED, 0)])
    assert with_step.trace_hash != flagged.trace_hash  # a new fact is a new hash


def test_h03_the_contract_refuses_a_step_without_the_flag_and_a_bad_position():
    with pytest.raises(ValidationError):
        VerifiedTextItem(kind="status", text="x", check_index=0, typed_step=0)
    with pytest.raises(ValidationError):
        VerifiedTextItem(kind="status", text="x", check_index=0, derived_from_typed=True, typed_step=-1)
    with pytest.raises(ValidationError):
        VerifiedTextItem(kind="status", text="x", check_index=0, derived_from_typed=True, typed_step=10_001)
    ok = VerifiedTextItem(kind="item", text="x", check_index=0, derived_from_typed=True, typed_step=0)
    assert ok.model_dump()["typed_step"] == 0
    assert "typed_step" not in VerifiedTextItem(kind="item", text="x", check_index=0).model_dump()


def test_h04_assessment_helper_accepts_the_item_kind():
    trace = trace_of([clicked(1, "Go")], [("item", "Balo laptop - 310.000 đ")])
    output = render_agent_task_source(trace, [])
    wanted = f'new RegExp({literal(r"Balo\s*laptop\s*-\s*310\.000\s*đ")}, "i")'
    assert asserts(output) == [f"  await expect(active.getByText({wanted}).first()).toBeVisible();"]
    assert assessment([("item", "x")]).verified_text.items[0].kind == "item"
    assert lines_of(output)


# ----------------------------------------------------------------------------- worker parity (python side)


def test_w01_sensitive_li_samples_agree_between_the_worker_filter_and_the_python_contract():
    samples = json.loads(SAMPLES.read_text(encoding="utf-8"))
    for text in samples["kept"]:
        assert validate_locator_value(text) == text, text
    for text in samples["dropped"]:
        with pytest.raises(ValueError):
            validate_locator_value(text)
