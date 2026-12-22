"""Phase 10: the dynamic check kinds `carousel_autoplay` and `network_state` (ADR-049), offline.

What the specs do against a page is checked by running the oracle rows of the fixture
(`benchmarks/targets/task-ui/checklist-oracle.json`, rows 16 to 20) on the stack; here the source
the renderer writes is checked: it passes the source check, uses only the fixed templates and typed
values, and the batch limits hold.
"""

import json
import re

import pytest
from application.checklist_checks_dynamic import (
    CAROUSEL_WEIGHT_MS,
    DYNAMIC_RENDERERS,
    MAX_INTERVAL_MS,
    NETWORK_EXTRA_MS,
    NETWORK_WEIGHT_MS,
)
from application.checklist_renderer import (
    CHECK_RENDERERS,
    MAX_BATCH_TESTS,
    MAX_BATCH_WEIGHT_MS,
    RESPAWN_MS,
    TEST_TIMEOUT_MS,
    RenderRow,
    render_checklist,
    render_test,
)
from application.checklist_resolve import _entry
from auto_at.contracts.checklist_analysis import (
    PAGE_LEVEL_KINDS,
    RowPlan,
    TargetRef,
    plan_problem,
)
from auto_at.contracts.execution import validate_playwright_test_source
from test_checklist_analysis_routes import analyzed, edit, item, plans
from test_checklist_analysis_routes import world as analysis_world  # noqa: F401

pytest_plugins = ["vision_trace_fixtures"]

URL = "http://task-target:7300/checklist"
MARKER = "ZQXMARK7731"
REGION = TargetRef(role="region", name="Banner khuyến mãi")
WORKER_CEILING_MS = 60_000  # a batch must stay under this; the worker kills a run at 65 s
BANNED = ("route.continue", "test.skip", "test.fixme", "test.fail", "test.only")


def plan(row_no, kind, target=None, **params) -> RowPlan:
    return RowPlan(
        row_no=row_no, row_class="check", confidence=0.9, check_kind=kind, target=target,
        params=params,
    )


def carousel(row_no=1, **params) -> RowPlan:
    return plan(row_no, "carousel_autoplay", REGION, **{"interval_ms": 3000, **params})


def network(row_no=1, **params) -> RowPlan:
    base = {"url_pattern": "**/api/items", "state": "empty", "expect_text": "Trống"}
    return plan(row_no, "network_state", None, **{**base, **params})


def source_of(row_plan, mode="score", viewport="desktop") -> str:
    return render_test(row_plan, viewport, URL, mode)


def rendered(rows, mode="score"):
    return render_checklist([RenderRow(p.row_no, f"a{p.row_no}", p) for p in rows], URL, mode)


def timeouts(source: str) -> list[int]:
    return [int(n) for n in re.findall(r"test\.setTimeout\((\d+)\)", source)]


# -- registration ----------------------------------------------------------------------------------


def test_both_kinds_are_registered_and_the_eight_static_kinds_have_no_hooks():
    assert set(DYNAMIC_RENDERERS) == {"carousel_autoplay", "network_state"}
    assert set(DYNAMIC_RENDERERS) <= set(CHECK_RENDERERS)
    for kind, renderer in CHECK_RENDERERS.items():
        if kind not in DYNAMIC_RENDERERS:
            assert renderer.resolve is None and renderer.pre_assert is None
            assert renderer.timeout_extra_ms == 0


def test_a_static_kind_keeps_the_fixed_timeout_in_both_modes():
    static = plan(1, "viewport_visible", TargetRef(alt="Logo"))
    for mode in ("resolve", "score"):
        assert timeouts(source_of(static, mode)) == [TEST_TIMEOUT_MS]


# -- the source check and the fixed rules ---------------------------------------------------------


@pytest.mark.parametrize("row_plan", [
    carousel(), carousel(pause_on_hover=True), carousel(pause_on_hover=False),
    network(), network(state="loading"), network(state="error"),
    network(url_pattern="**/api/items.net"),
])
@pytest.mark.parametrize("mode", ["resolve", "score"])
@pytest.mark.parametrize("viewport", ["desktop", "mobile"])
def test_every_variant_passes_the_python_source_check_and_bans_what_the_plan_bans(
    row_plan, mode, viewport
):
    source = source_of(row_plan, mode, viewport)
    validate_playwright_test_source(source)
    for banned in BANNED:
        assert banned not in source
    assert not re.search(r"(?<![A-Za-z])(click|fill|press)\(", source)  # `fulfill(` is no form fill
    assert f'test("r{row_plan.row_no}@{viewport}"' in source


def test_score_marks_the_assertion_and_resolve_asserts_nothing():
    for row_plan in (carousel(), network()):
        score, resolve = source_of(row_plan), source_of(row_plan, "resolve")
        assert "asserted(async" in score and "AUTOAT_ASSERTED" in score
        assert "expect(" not in resolve and "AUTOAT_ASSERT" not in resolve
        assert resolve.count("AUTOAT_RESOLVE") == 1


def test_a_url_pattern_with_a_blocked_word_is_escaped_and_reads_back():
    source = source_of(network(url_pattern="**/api/items.net"))
    validate_playwright_test_source(source)
    assert "items.net" not in source
    literal = re.search(r'page\.route\((".*?"), async', source).group(1)
    assert json.loads(literal) == "**/api/items.net"


def test_values_reach_the_source_only_inside_their_literal():
    # the marker in the pattern and in the text appears exactly once each, as a JSON string
    row_plan = network(url_pattern=f"**/{MARKER}", expect_text=f"Chưa {MARKER}")
    source = source_of(row_plan)
    assert source.count(MARKER) == 2
    assert f'page.route("**/{MARKER}", async' in source
    assert f'getByText("Ch\\u01b0a {MARKER}")' in source
    other_area = rendered([carousel()])
    assert all(MARKER not in batch.source for batch in other_area.batches)


# -- network_state --------------------------------------------------------------------------------


def test_the_three_states_answer_in_the_browser_and_never_continue_the_request():
    empty, error, loading = (
        source_of(network(state=state)) for state in ("empty", "error", "loading")
    )
    assert "status: 200" in empty and "body: '[]'" in empty and "await gate;" not in empty
    assert "status: 500" in error and "await gate;" not in error
    assert "status: 200" in loading and "await gate;" in loading
    for source in (empty, error, loading):
        assert "route.fallback()" in source and "route.continue" not in source
        assert "release();" in source  # the held request is always let go
        assert "AUTOAT_TARGET_UNRESOLVED" in source
        assert "page.reload(" in source  # the route exists before the requests are made again


def test_the_unresolved_check_is_outside_the_assertion_so_it_is_an_error_not_a_fail():
    source = source_of(network())
    assert source.index("AUTOAT_TARGET_UNRESOLVED") < source.index("await asserted(async")


def test_a_row_without_url_pattern_is_still_rendered_so_resolve_can_list_the_requests():
    row_plan = plan(1, "network_state", None, state="empty", expect_text="Trống")
    resolve = source_of(row_plan, "resolve")
    assert "count: requests.length > 0 ? 0 : 0" in resolve  # held by the approval gate
    score = source_of(row_plan)
    assert "throw new Error('AUTOAT_TARGET_UNRESOLVED');" in score
    assert "page.route(" not in score  # nothing is intercepted without a pattern


def test_a_row_with_a_url_pattern_counts_one_when_a_request_was_seen():
    assert "count: requests.length > 0 ? 1 : 0" in source_of(network(), "resolve")


def test_resolve_records_only_same_origin_api_requests_without_the_query():
    source = source_of(network(), "resolve")
    assert "performance.getEntriesByType('resource')" in source
    assert "url.origin === origin" in source and "url.pathname" in source
    assert "url.search" not in source


@pytest.mark.parametrize("params", [{"state": "slow"}, {"state": None}, {"expect_text": None}])
def test_a_missing_state_or_text_is_refused_with_its_row_number(params):
    base = {"url_pattern": "**/x", "state": "empty", "expect_text": "T"}
    values = {k: v for k, v in {**base, **params}.items() if v is not None}
    row_plan = plan(4, "network_state", None, **values)
    for mode in ("resolve", "score"):
        assert rendered([row_plan], mode).unrendered == {4: "source_rejected"}


# -- carousel_autoplay -----------------------------------------------------------------------------


def test_the_carousel_waits_the_interval_plus_a_margin_with_real_time():
    source = source_of(carousel(interval_ms=3000))
    assert "page.waitForTimeout(4500)" in source
    assert "page.clock" not in source and "clock" not in source
    assert "hover(" not in source  # no `pause_on_hover`
    assert "slide did not change" in source


def test_pause_on_hover_adds_one_hover_and_a_second_wait():
    source = source_of(carousel(interval_ms=3000, pause_on_hover=True))
    assert source.count("page.waitForTimeout(4500)") == 2
    assert "target.hover(" in source and "slide changed on hover" in source
    assert "hover(" not in source_of(carousel(pause_on_hover=False))


@pytest.mark.parametrize("params", [
    {"interval_ms": None}, {"interval_ms": 50}, {"interval_ms": MAX_INTERVAL_MS + 1},
    {"interval_ms": True},
])
def test_an_interval_outside_the_range_is_refused(params):
    values = {k: v for k, v in params.items() if v is not None}
    row_plan = plan(7, "carousel_autoplay", REGION, **values)
    for mode in ("resolve", "score"):
        assert rendered([row_plan], mode).unrendered == {7: "source_rejected"}


def test_the_largest_interval_is_accepted():
    assert rendered([carousel(interval_ms=MAX_INTERVAL_MS)]).unrendered == {}


def test_resolve_reads_the_slides_and_the_one_showing_and_a_missing_target_is_unresolved():
    resolve = source_of(carousel(), "resolve")
    assert "'slides=' + slides.count + ' active=' + slides.active" in resolve
    score = source_of(carousel())
    assert "if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');" in score


# -- batch limits ---------------------------------------------------------------------------------


def test_the_declared_weights_follow_the_plan():
    assert CAROUSEL_WEIGHT_MS == 2 * (MAX_INTERVAL_MS + 1_500)
    assert CAROUSEL_WEIGHT_MS > MAX_BATCH_WEIGHT_MS  # so a carousel test never shares a batch
    assert NETWORK_WEIGHT_MS < MAX_BATCH_WEIGHT_MS


def test_a_carousel_test_is_a_batch_of_its_own_even_among_light_rows():
    rows = [plan(1, "viewport_visible", TargetRef(alt="A")), carousel(2),
            plan(3, "viewport_visible", TargetRef(alt="B")), carousel(4)]
    rendering = render_checklist([RenderRow(p.row_no, "same", p) for p in rows], URL, "score")
    for batch in rendering.batches:
        if 2 in batch.row_nos or 4 in batch.row_nos:
            assert len(batch.row_nos) == 1


def worst_case_ms(batch) -> int:
    """Every test of the batch hangs until its own timeout and then costs a worker respawn."""
    return sum(timeouts(batch.source)) + RESPAWN_MS * len(batch.tests)


def test_the_worst_case_of_every_batch_with_a_dynamic_row_is_under_the_worker_ceiling():
    rows = []
    for number in range(1, 41):
        kind = number % 4
        if kind == 0:
            rows.append(carousel(number, interval_ms=MAX_INTERVAL_MS, pause_on_hover=True))
        elif kind == 1:
            rows.append(network(number, state="loading"))
        elif kind == 2:
            rows.append(plan(number, "text_present", TargetRef(text=f"T{number}")))
        else:
            rows.append(plan(number, "style_on_hover", TargetRef(text=f"H{number}"),
                             property="color"))
    rendering = render_checklist([RenderRow(p.row_no, "one area", p) for p in rows], URL, "score")
    assert rendering.unrendered == {}
    assert rendering.batches
    for batch in rendering.batches:
        assert len(batch.tests) <= MAX_BATCH_TESTS
        assert worst_case_ms(batch) < WORKER_CEILING_MS, (batch.tests, worst_case_ms(batch))
    carousel_batch = next(b for b in rendering.batches if len(b.tests) == 1 and 4 in b.row_nos)
    assert timeouts(carousel_batch.source) == [TEST_TIMEOUT_MS + CAROUSEL_WEIGHT_MS]
    assert worst_case_ms(carousel_batch) == TEST_TIMEOUT_MS + CAROUSEL_WEIGHT_MS + RESPAWN_MS


def test_a_network_test_gets_extra_time_only_when_scoring():
    assert timeouts(source_of(network())) == [TEST_TIMEOUT_MS + NETWORK_EXTRA_MS]
    assert timeouts(source_of(network(), "resolve")) == [TEST_TIMEOUT_MS]


# -- what the control plane keeps of a resolve record -------------------------------------------


def test_the_resolve_entry_keeps_the_request_list_and_drops_junk():
    record = json.dumps({
        "count": 1, "tag": "network", "name": "2 request(s)", "html_excerpt": "a\nb",
        "requests": ["http://x/a", "http://x/b", 7, "z" * 400],
    })
    entry = _entry(record)
    assert entry["count"] == 1 and entry["requests"] == ["http://x/a", "http://x/b", "z" * 300]


def test_a_record_without_requests_has_the_four_keys_of_phase_5_only():
    entry = _entry(json.dumps({"count": 2, "tag": "a", "name": "n", "html_excerpt": "h"}))
    assert set(entry) == {"count", "tag", "name", "html_excerpt"}


def test_the_request_list_is_capped():
    entry = _entry(json.dumps({"count": 1, "requests": [f"http://x/{n}" for n in range(50)]}))
    assert len(entry["requests"]) == 20


# -- the plan rules: a page-level kind needs no target (F1 of the QA of phase 10) ---------


@pytest.fixture
def world(request):
    return request.getfixturevalue("analysis_world")


def test_the_page_level_list_of_the_contract_matches_the_renderer():
    renderer_page_level = {k for k, r in CHECK_RENDERERS.items() if r.page_level}
    assert renderer_page_level == set(PAGE_LEVEL_KINDS)


def test_network_state_needs_no_target_and_carousel_still_does():
    assert plan_problem(network(), [], min_confidence=None) is None
    assert plan_problem(carousel(), [], min_confidence=None) is None
    no_target = plan(1, "carousel_autoplay", None, interval_ms=3000)
    assert plan_problem(no_target, [], min_confidence=None) == "target_missing"


def test_a_person_can_save_a_network_state_row_without_a_target(world):
    checklist_id = analyzed(world)
    number = sorted(plans(world, checklist_id))[0]
    body = item(
        number, row_class="check", manual_reason=None, check_kind="network_state",
        params={"url_pattern": "**/api/items", "state": "empty", "expect_text": "Trống"})
    response = edit(world, checklist_id, body)
    assert response.status_code == 200, response.text
    stored = plans(world, checklist_id)[number]
    assert stored["row_class"] == "check" and stored["check_kind"] == "network_state"
    assert not stored.get("target")


def test_a_carousel_row_without_a_target_is_still_refused_on_save(world):
    checklist_id = analyzed(world)
    number = sorted(plans(world, checklist_id))[0]
    body = item(number, row_class="check", manual_reason=None, check_kind="carousel_autoplay",
                params={"interval_ms": 3000})
    response = edit(world, checklist_id, body)
    assert response.status_code == 422
    assert response.json()["detail"]["reason"] == "target_missing"
