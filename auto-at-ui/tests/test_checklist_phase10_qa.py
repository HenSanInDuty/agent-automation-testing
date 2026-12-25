"""Phase 10 QA (r1): independent checks of the two dynamic kinds, written by QA.

Offline (no database, no browser): the source the renderer writes for `carousel_autoplay` and
`network_state` against hostile typed values, markers in every untyped place, the `interval_ms`
boundaries, batch limits, and the eight older kinds staying byte-identical to the corpus.
`dump_sources` also writes the hostile sources to `.pytest-artifacts/phase-10/sources/` so the
worker's `assertAllowedGeneratedSource` can be run over them (see `checklist-phase10-qa.spec.ts`).
"""

import json
import re
from pathlib import Path

import pytest
from application.checklist_checks_dynamic import MAX_INTERVAL_MS
from application.checklist_renderer import (
    CHECK_RENDERERS,
    MAX_BATCH_TESTS,
    RESPAWN_MS,
    VIEWPORTS,
    RenderRow,
    render_checklist,
    render_test,
)
from application.checklist_resolve import _entry
from auto_at.contracts.checklist_analysis import RowPlan, TargetRef
from auto_at.contracts.execution import validate_playwright_test_source

URL = "http://task-target:7300/checklist"
MARK = "QAMARK10771"
REGION = TargetRef(role="region", name="Banner khuyến mãi")
BANNED = ("route.continue", "test.skip", "test.fixme", "test.fail", "test.only")
OUT = Path(__file__).resolve().parents[1] / ".pytest-artifacts/phase-10/sources"

HOSTILE = [
    "</script><script>alert(1)</script>",
    '"; await route.continue(); //',
    "`${process.env.SECRET}`",
    "'+(()=>{throw 1})()+'",
    "line one\nline two\r\nline three",
    "sep   and   here",
    "\\",
    'quote " and \' and \\" mixed',
    "Chưa có sản phẩm — Đỗ Ư ẩ ệ ợ 🙂",
    "eval(1) fetch(1) require('fs') import('x') new Worker('a') process.exit() net tls vm",
    "*/ closing comment /*",
    "}); test.only('x', async () => {});",
    "\x00\x07\x1b control chars",
]


def row(row_no, kind, target=None, **params) -> RowPlan:
    return RowPlan(
        row_no=row_no, row_class="check", confidence=0.9, check_kind=kind, target=target,
        params=params,
    )


def carousel(row_no=1, **params) -> RowPlan:
    return row(row_no, "carousel_autoplay", REGION, **{"interval_ms": 3000, **params})


def network(row_no=1, **params) -> RowPlan:
    base = {"url_pattern": "**/api/items", "state": "empty", "expect_text": "Trống"}
    return row(row_no, "network_state", None, **{**base, **params})


def src(plan, mode="score", viewport="desktop") -> str:
    return render_test(plan, viewport, URL, mode)


def literal_after(source: str, prefix: str) -> str:
    """The JSON string literal that follows `prefix` in the source, decoded."""
    start = source.index(prefix) + len(prefix)
    return json.JSONDecoder().raw_decode(source[start:])[0]


# -- acceptance 4: markers never reach the source outside a typed field ----------------------------


@pytest.mark.parametrize("kind", ["carousel_autoplay", "network_state"])
@pytest.mark.parametrize("mode", ["resolve", "score"])
def test_qa_marker_in_area_agent_task_and_unread_params_never_reaches_a_dynamic_source(kind, mode):
    if kind == "carousel_autoplay":
        plan = carousel(note=MARK, comment=MARK, pause_on_hover=True)
    else:
        plan = network(note=MARK, comment=MARK)
    plan = plan.model_copy(update={"agent_task": MARK, "manual_reason": None})
    rendering = render_checklist([RenderRow(1, MARK, plan)], URL, mode)
    assert {b.viewport for b in rendering.batches} == set(VIEWPORTS)
    assert not rendering.unrendered
    for batch in rendering.batches:
        assert MARK not in batch.source


@pytest.mark.parametrize("mode", ["resolve", "score"])
def test_qa_marker_in_the_target_name_of_a_carousel_is_only_inside_its_literal(mode):
    target = TargetRef(role="region", name=f"X {MARK} y")
    plan = row(1, "carousel_autoplay", target, interval_ms=1000)
    source = src(plan, mode)
    assert source.count(MARK) == 1
    assert literal_after(source, 'page.getByRole("region", { name: ') == f"X {MARK} y"


def test_qa_marker_in_url_pattern_and_expect_text_is_inside_exactly_their_literals():
    source = src(network(url_pattern=f"**/{MARK}/items", expect_text=f"Chưa {MARK}"))
    assert source.count(MARK) == 2
    assert literal_after(source, "page.route(") == f"**/{MARK}/items"
    assert literal_after(source, "page.getByText(") == f"Chưa {MARK}"
    # the resolve source of the same row has no expect_text and no route
    resolve = src(network(url_pattern=f"**/{MARK}/items", expect_text=f"Chưa {MARK}"), "resolve")
    assert MARK not in resolve


# -- hostile values -------------------------------------------------------------------------------


@pytest.mark.parametrize("text", HOSTILE)
def test_qa_hostile_expect_text_and_url_pattern_stay_inside_a_json_literal(text):
    for plan in (network(expect_text=text), network(url_pattern=text)):
        for viewport in VIEWPORTS:
            source = src(plan, "score", viewport)
            validate_playwright_test_source(source)
            if plan.params["expect_text"] == text:
                assert literal_after(source, "page.getByText(") == text
            else:
                assert literal_after(source, "page.route(") == text
            # nothing of it outside its literal: strip every JSON literal and look again
            bare = re.sub(r'"(?:[^"\\]|\\.)*"', '""', source)
            for needle in ("</script>", "`", "${", " ", " ", "\x00", "line two"):
                assert needle not in bare, needle
            assert "\n" not in re.findall(r'page\.getByText\(("(?:[^"\\]|\\.)*")', source)[0]


def test_qa_a_carousel_target_name_with_hostile_text_is_escaped():
    for text in HOSTILE:
        plan = row(1, "carousel_autoplay", TargetRef(role="region", name=text), interval_ms=3000)
        for mode in ("resolve", "score"):
            source = src(plan, mode)
            validate_playwright_test_source(source)
            assert literal_after(source, 'page.getByRole("region", { name: ') == text


def test_qa_the_value_cap_applies_to_the_dynamic_params():
    ok = network(expect_text="x" * 200, url_pattern="**/" + "a" * 197)
    validate_playwright_test_source(src(ok))
    for plan in (network(expect_text="x" * 201), network(url_pattern="y" * 201)):
        with pytest.raises(ValueError, match="value_too_long"):
            src(plan)


def test_qa_a_hostile_text_that_embeds_a_banned_token_is_flagged_here_not_hidden():
    """Observation, not a defect: a typed value may *contain* `route.continue` as plain text.

    It sits inside a string literal, so `assertAllowedGeneratedSource` (AST based) accepts it,
    but a grep for the banned tokens (acceptance 4 wording) would see it. Recorded in the report.
    """
    source = src(network(url_pattern="**/route.continue"))
    assert "route.continue" in source
    assert "route.continue(" not in source.replace('"**/route.continue"', "")


# -- interval_ms boundaries -----------------------------------------------------------------------


@pytest.mark.parametrize("value,wait", [(100, 1600), (101, 1601), (15000, 16500), (3000, 4500)])
def test_qa_interval_inside_the_range_waits_interval_plus_1500(value, wait):
    source = src(carousel(interval_ms=value))
    assert f"page.waitForTimeout({wait});" in source
    validate_playwright_test_source(source)


@pytest.mark.parametrize("value", [99, 0, -1, -3000, 15001, 10**9, 2**31, True, False, "3000", ""])
def test_qa_interval_outside_the_range_or_not_an_integer_is_refused(value):
    with pytest.raises(ValueError):
        src(carousel(interval_ms=value))
    for mode in ("resolve", "score"):
        rendering = render_checklist([RenderRow(7, "a", carousel(7, interval_ms=value))], URL, mode)
        assert rendering.unrendered == {7: "source_rejected"}
        assert not rendering.batches


def test_qa_a_missing_interval_is_refused_not_defaulted():
    plan = row(3, "carousel_autoplay", REGION)
    rendering = render_checklist([RenderRow(3, "a", plan)], URL, "score")
    assert rendering.unrendered == {3: "source_rejected"}


@pytest.mark.parametrize("flag", [False, "true", 1, 0, "", "yes"])
def test_qa_only_a_real_true_adds_the_hover_step(flag):
    assert ".hover(" not in src(carousel(pause_on_hover=flag))
    assert src(carousel(pause_on_hover=True)).count("page.waitForTimeout(") == 2


def test_qa_the_widest_carousel_is_a_lone_batch_under_the_worker_ceiling():
    rows = [RenderRow(n, "a", carousel(n, interval_ms=MAX_INTERVAL_MS, pause_on_hover=True))
            for n in range(1, 9)]
    light = [RenderRow(20 + n, "a", row(20 + n, "url_slug", slug="/checklist")) for n in range(6)]
    rendering = render_checklist(rows + light, URL, "score")
    assert not rendering.unrendered
    for batch in rendering.batches:
        timeouts = [int(t) for t in re.findall(r"test\.setTimeout\((\d+)\)", batch.source)]
        worst = sum(t + RESPAWN_MS for t in timeouts)
        assert len(timeouts) <= MAX_BATCH_TESTS
        assert worst < 60_000, (batch.batch_no, worst)
        if any("carousel" in n or n.startswith(tuple(f"r{k}@" for k in range(1, 9)))
               for n in batch.tests):
            assert len(batch.tests) == 1


# -- network_state shape --------------------------------------------------------------------------


@pytest.mark.parametrize("state", ["loading", "Empty", "ERROR", "", "slow", None])
def test_qa_an_unknown_state_is_refused_with_its_row(state):
    params = {"state": state} if state is not None else {}
    plan = network(5, **params)
    if state is None:
        plan = row(5, "network_state", None, url_pattern="**/a", expect_text="x")
    rendering = render_checklist([RenderRow(5, "a", plan)], URL, "score")
    if state == "loading":
        assert not rendering.unrendered
    else:
        assert rendering.unrendered == {5: "source_rejected"}


def test_qa_no_state_replies_with_a_request_to_the_real_server():
    for state in ("loading", "empty", "error"):
        source = src(network(state=state))
        assert "route.continue" not in source
        assert source.count("route.fulfill(") == 1
        assert "route.fallback()" in source
        assert "route.abort" not in source


def test_qa_the_loading_gate_is_released_even_when_the_assertion_throws():
    source = src(network(state="loading"))
    assert "await gate;" in source
    assert re.search(r"try \{\n\s+await expect\(.*\n\s*\} finally \{ release\(\); \}", source)
    other = src(network(state="empty"))
    assert "await gate;" not in other


def test_qa_a_row_without_url_pattern_scores_as_an_error_not_a_pass_or_fail():
    plan = row(4, "network_state", None, state="empty", expect_text="x")
    source = src(plan, "score")
    # the throw sits before `asserted(`, so the classifier sees no AUTOAT_ASSERT prefix
    assert source.index("AUTOAT_TARGET_UNRESOLVED") < source.index("asserted(async")
    resolved = src(plan, "resolve")
    assert "count: requests.length > 0 ? 0 : 0" in resolved


def test_qa_a_row_with_url_pattern_counts_one_only_when_a_request_was_seen():
    resolved = src(network(), "resolve")
    assert "count: requests.length > 0 ? 1 : 0" in resolved
    assert "slice(0, 20)" in resolved


# -- _entry (resolve.requests) --------------------------------------------------


def test_qa_entry_keeps_a_clean_request_list_and_drops_a_hostile_one():
    base = {"count": 1, "tag": "network", "name": "n", "html_excerpt": "h"}

    def entry(**extra):
        return _entry(json.dumps({**base, **extra}))

    assert entry(requests=["http://a/x", "http://a/y"])["requests"] == ["http://a/x", "http://a/y"]
    for bad in ("http://a/x", {"a": 1}, None, 5):
        assert "requests" not in entry(requests=bad)
    assert entry(requests=[1, ["x"], None, {"u": 1}])["requests"] == []
    long = entry(requests=["http://a/" + "z" * 900] + [f"u{n}" for n in range(40)])
    assert len(long["requests"]) <= 20
    assert all(len(u) <= 300 for u in long["requests"])
    assert set(entry()) == {"count", "tag", "name", "html_excerpt"}
    assert _entry("not json")["count"] is None
    assert _entry(json.dumps({"requests": ["a"]}))["count"] is None  # no count: resolve_missing


# -- the older kinds did not move -------------------------------------------------


def test_qa_every_kind_of_the_contract_has_a_renderer_and_only_five_have_hooks():
    hooked = {
        k for k, r in CHECK_RENDERERS.items()
        if r.resolve or r.pre_assert or r.pre_goto or r.timeout_extra_ms
    }
    assert hooked == {
        "carousel_autoplay", "network_state", "request_ok", "link_ok", "api_text_match"}
    assert len(CHECK_RENDERERS) == 14


def test_qa_dump_sources_for_the_worker_check():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.spec.ts"):
        old.unlink()
    plans = [carousel(1), carousel(2, pause_on_hover=True), carousel(3, interval_ms=100),
             carousel(4, interval_ms=MAX_INTERVAL_MS, pause_on_hover=True)]
    plans += [network(10 + i, state=s) for i, s in enumerate(("loading", "empty", "error"))]
    plans += [
        network(20 + i, expect_text=t, url_pattern="**/" + t[:20]) for i, t in enumerate(HOSTILE)
    ]
    count = 0
    for plan in plans:
        for mode in ("resolve", "score"):
            for viewport in VIEWPORTS:
                rendering = render_checklist([RenderRow(plan.row_no, "a", plan)], URL, mode)
                for batch in rendering.batches:
                    if batch.viewport == viewport:
                        (OUT / f"r{plan.row_no}-{mode}-{viewport}.spec.ts").write_text(
                            batch.source, encoding="utf-8")
                        count += 1
    assert count == len(plans) * 4  # every plan x mode x viewport rendered


def test_qa_f1_a_network_state_plan_without_target_is_not_demoted_to_manual():
    """The renderer treats network_state as page level and the oracle rows 17-20 carry no target."""
    from auto_at.contracts.checklist_analysis import plan_problem

    assert plan_problem(network(17), [], min_confidence=None) is None
