"""Phase 6, pure parts: how a test record becomes a cell, and when a plan may be approved.

No database. The use case and the routes are covered in `test_checklist_runs_routes.py`.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from application.checklist_analysis import checklist_plan_hash
from application.checklist_execution import (
    ASSERTED,
    ChecklistExecutions,
    classify_test,
    read_run,
    unresolved_rows,
)
from application.checklist_map import expand, mapped_resolve, target_of
from application.checklist_renderer import (
    CHECK_RENDERERS,
    RenderRow,
    locator_code,
    render_checklist,
)
from application.runs import CHECKLIST_SCORE_PURPOSE, MODEL_FREE_PURPOSES
from auto_at.contracts.checklist_analysis import RowPlan, TargetRef
from infrastructure.persistence.checklist_repository import RunView
from test_checklist_map import MAP, code_of

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
DEADLINE = 600


def record(status="passed", *, flaky=False, notes=(ASSERTED,), message=None, title="r1@desktop"):
    return {
        "title": title, "status": status, "flaky": flaky, "error_message": message,
        "annotations": [{"type": note, "description": ""} for note in notes],
        "attachments": [{"name": "screenshot", "kind": "k1"}],
    }


def view(status="passed", tests=None, *, age=0, result=True, truncated=False) -> RunView:
    metadata = {} if tests is None else {"tests": tests, "tests_truncated": truncated}
    document = {"runner_metadata": metadata} if result else None
    return RunView(uuid4(), status, document, NOW - timedelta(seconds=age))


def read(names, run):
    return read_run(names, run, now=NOW, deadline_seconds=DEADLINE)


# -- one test record -> one cell ------------------------------------------------------------------


def test_a_passed_test_with_the_asserted_annotation_is_a_pass():
    assert classify_test([record()]) == ("pass", None)


def test_a_passed_test_without_the_annotation_is_an_error_never_a_pass():
    assert classify_test([record(notes=())]) == ("error", "assertion_not_confirmed")
    assert classify_test([record(notes=("AUTOAT_RESOLVE",))])[0] == "error"


def test_a_flaky_test_is_an_error_even_when_it_passed_in_the_end():
    assert classify_test([record(flaky=True)]) == ("error", "flaky")


@pytest.mark.parametrize("message", [
    "AUTOAT_ASSERT expect(locator).toBeVisible() failed",
    "Error: AUTOAT_ASSERT expect(locator).toBeVisible() failed",  # as Playwright prints a throw
])
def test_a_failed_test_with_an_assertion_message_is_a_fail(message):
    assert classify_test([record("failed", notes=(), message=message)]) == (
        "fail", "assertion_failed")


@pytest.mark.parametrize("message", [
    "AUTOAT_TARGET_UNRESOLVED",
    "Error: AUTOAT_TARGET_UNRESOLVED",
])
def test_an_unresolved_target_is_an_error_not_a_fail(message):
    assert classify_test([record("failed", notes=(), message=message)]) == (
        "error", "target_unresolved")


@pytest.mark.parametrize("message", [
    "Error: page.goto: net::ERR_NAME_NOT_RESOLVED",
    "the AUTOAT_ASSERT marker must start the message",
    "AUTOAT_ASSERTED",  # the success marker is not an assertion failure
    "",
    None,
])
def test_any_other_failure_is_an_error(message):
    assert classify_test([record("failed", notes=(), message=message)]) == ("error", "test_failed")


@pytest.mark.parametrize("status", ["timedOut", "skipped", "interrupted"])
def test_timed_out_skipped_and_interrupted_tests_are_errors(status):
    assert classify_test([record(status, notes=())]) == ("error", f"test_{status}")


def test_a_missing_or_duplicated_record_is_an_error():
    assert classify_test([]) == ("error", "test_missing")
    assert classify_test([record(), record()]) == ("error", "test_duplicate")


def test_an_unknown_status_is_an_error():
    assert classify_test([{"title": "r1@desktop"}]) == ("error", "test_unknown")


# -- one run -> its cells -------------------------------------------------------------------------


def test_a_finished_run_gives_each_test_its_own_status_and_record():
    run = view("failed", [
        record(title="r1@desktop"),
        record("failed", notes=(), message="AUTOAT_ASSERT x", title="r2@desktop"),
    ])
    out = read(["r1@desktop", "r2@desktop"], run)
    assert [out[name][:2] for name in out] == [("pass", None), ("fail", "assertion_failed")]
    assert out["r1@desktop"][2]["attachments"][0]["kind"] == "k1"


def test_a_run_with_no_report_for_a_test_makes_only_that_test_an_error():
    out = read(["r1@desktop", "r2@desktop"], view(tests=[record(title="r1@desktop")]))
    assert out["r1@desktop"][:2] == ("pass", None)
    assert out["r2@desktop"][:2] == ("error", "test_missing")


def test_a_duplicate_title_makes_the_test_an_error_and_yields_no_record():
    out = read(["r1@desktop"], view(tests=[record(), record()]))
    assert out["r1@desktop"] == ("error", "test_duplicate", None)


@pytest.mark.parametrize("status", ["errored", "cancelled", "skipped"])
def test_a_run_that_did_not_finish_normally_errors_every_test(status):
    run = view(status, [record()])
    assert read(["r1@desktop", "r2@desktop"], run) == {
        "r1@desktop": ("error", f"run_{status}", None),
        "r2@desktop": ("error", f"run_{status}", None),
    }


def test_a_run_without_tests_or_with_a_cut_report_errors_every_test():
    assert read(["r1@desktop"], view(tests=None))["r1@desktop"][1] == "tests_missing"
    assert read(["r1@desktop"], view(result=False))["r1@desktop"][1] == "no_result"
    cut = view(tests=[record()], truncated=True)
    assert read(["r1@desktop"], cut)["r1@desktop"][:2] == ("error", "tests_truncated")


def test_a_pending_run_waits_until_its_deadline_and_then_errors_every_test():
    assert read(["r1@desktop"], view("queued", age=DEADLINE - 1)) is None
    assert read(["r1@desktop"], view("running", age=DEADLINE)) is None
    late = read(["r1@desktop", "r2@desktop"], view("running", age=DEADLINE + 1))
    assert {value[:2] for value in late.values()} == {("error", "run_timeout")}
    assert read(["r1@desktop"], None) is None


# -- which plans may be approved ------------------------------------------------------------------


def row(row_no, kind, resolve, row_class="check"):
    return SimpleNamespace(
        row_no=row_no, plan={"row_class": row_class, "check_kind": kind}, resolve=resolve)


def seen(desktop, mobile=None):
    mobile = desktop if mobile is None else mobile
    return {"desktop": {"count": desktop}, "mobile": {"count": mobile}}


def test_only_check_rows_that_did_not_resolve_to_one_element_block_approval():
    rows = [
        row(1, "text_present", seen(1)),
        row(2, "text_present", seen(0)),
        row(3, "viewport_visible", seen(2)),
        row(4, "text_present", seen(1, 0)),  # one viewport is enough to block
        row(5, "text_present", None),  # never resolved
        row(6, "carousel_autoplay", seen(0)),  # has a renderer since phase 10: blocks
        row(7, "attribute_literal", seen(0)),  # a missing literal id is a real `fail`
        row(8, None, None, row_class="manual"),
        row(9, "text_present", {"desktop": {"count": None, "reason": "resolve_missing"}}),
        # several targets: the stored count is 1 only when every target matched one element
        row(10, "viewport_visible", seen(1)),
        row(11, "viewport_visible", seen(0)),
    ]
    assert unresolved_rows(rows) == [2, 3, 4, 5, 6, 9, 11]


def test_a_row_with_several_targets_needs_one_recorded_match_per_target():
    def listed(parts):
        entry = {"count": 1, **({} if parts is None else {"parts": [{"count": 1}] * parts})}
        plan = {"row_class": "check", "check_kind": "viewport_visible", "targets": [{}, {}, {}]}
        return SimpleNamespace(row_no=1, plan=plan, resolve={"desktop": entry, "mobile": entry})

    assert unresolved_rows([listed(3)]) == []
    assert unresolved_rows([listed(2)]) == [1]  # a match is missing: never approved as resolved
    assert unresolved_rows([listed(None)]) == [1]


def test_hover_rows_are_judged_on_desktop_only():
    hover = {"desktop": {"count": 1}, "mobile": {"count": None, "reason": "not_applicable"}}
    rows = [row(1, "cursor_on_hover", hover), row(2, "style_on_hover", hover)]
    assert unresolved_rows(rows) == []
    assert unresolved_rows([row(1, "cursor_on_hover", {"desktop": {"count": 0}})]) == [1]


def test_a_count_must_be_the_integer_one():
    assert unresolved_rows([row(1, "text_present", seen(True))]) == [1]
    assert unresolved_rows([row(1, "text_present", seen("1"))]) == [1]


# -- the initial cells ----------------------------------------------------------------------------


def test_the_initial_cells_follow_the_plans_table():
    use_case = ChecklistExecutions(None, None, None, None, None, uuid4())
    rows = [
        SimpleNamespace(row_no=1, plan={"row_class": "check"}),
        SimpleNamespace(row_no=2, plan={"row_class": "check"}),  # hover
        SimpleNamespace(row_no=3, plan={"row_class": "check"}),  # no renderer
        SimpleNamespace(row_no=4, plan={"row_class": "agent"}),
        SimpleNamespace(row_no=5, plan={"row_class": "manual"}),
        SimpleNamespace(row_no=6, plan={"row_class": "check"}),  # source refused
        SimpleNamespace(row_no=7, plan={"row_class": "manual", "manual_reason": "no_question"}),
        SimpleNamespace(row_no=8, plan={"row_class": "manual", "manual_reason": "other"}),
    ]
    cells = use_case._planned_cells(
        rows, {3: "kind_not_supported", 6: "source_rejected"}, frozenset({2}))
    assert cells[1] == {
        "desktop": ("not_run", "r1@desktop", {}), "mobile": ("not_run", "r1@mobile", {})}
    assert cells[2]["desktop"][:2] == ("not_run", "r2@desktop")
    assert cells[2]["mobile"][0] == "na" and cells[2]["mobile"][1] is None
    assert cells[3]["desktop"] == ("manual", None, {"code": "kind_not_supported"})
    assert cells[3]["mobile"][0] == "manual"
    assert cells[4]["desktop"] == ("not_run", None, {"code": "agent_rows_not_enabled"})
    assert cells[4]["mobile"][0] == "manual"
    assert {cell[0] for cell in cells[5].values()} == {"manual"}
    assert cells[6]["desktop"] == ("error", None, {"code": "source_rejected"})
    # a heading or a note asks nothing: not applicable, so it is not left to do by hand
    assert list(cells[7].values()) == [("na", None, {"code": "no_question"})] * 2
    assert list(cells[8].values()) == [("manual", None, {"code": "manual_row"})] * 2


def test_the_scoring_purpose_is_the_one_triage_and_reports_skip():
    from application.checklist_execution import PURPOSE

    assert PURPOSE == CHECKLIST_SCORE_PURPOSE == "checklist_score"
    assert PURPOSE in MODEL_FREE_PURPOSES


def test_the_approval_exemption_names_a_kind_the_renderer_has():
    assert "attribute_literal" in CHECK_RENDERERS


# -- F-2: the deadline counts the queue behind the worker slots ---------------------------------


def test_the_deadline_grows_with_the_runs_queued_behind_the_worker_slots():
    from config import Settings

    settings = Settings(run_dispatch_max_concurrent_runs=2)
    assert settings.checklist_deadline_seconds(0) == 600
    assert settings.checklist_deadline_seconds(20) == 600 + 10 * 30
    assert settings.checklist_deadline_seconds(21) == 600 + 11 * 30  # a started round counts
    wider = Settings(run_dispatch_max_concurrent_runs=4)
    assert wider.checklist_deadline_seconds(20) == 600 + 5 * 30


def test_a_196_row_checklist_does_not_time_out_the_runs_still_queued_after_600_seconds():
    from config import Settings

    deadline = Settings().checklist_deadline_seconds(200)  # 200 runs, 2 at a time
    # measured 2026-12-01: 200 runs took about 16 minutes (960 s) to finish
    assert read(["r1@desktop"], view("queued", age=960)) is not None  # the old, fixed 600 s
    old = view("queued", age=960)
    assert read_run(["r1@desktop"], old, now=NOW, deadline_seconds=deadline) is None
    assert read_run(
        ["r1@desktop"], view("queued", age=deadline + 1), now=NOW, deadline_seconds=deadline
    )["r1@desktop"][:2] == ("error", "run_timeout")


# -- rows the page map has found (plan checklist-scan-first, phase 5) -----------------------------

NAV = code_of("Liên hệ", "navigation")
FOOT = code_of("Liên hệ", "contentinfo")
URL = "https://shop.test/"


def mapped(kind="viewport_visible", code=NAV, row_no=3, **params) -> RowPlan:
    chosen = RowPlan(
        row_no=row_no, row_class="check", confidence=0.9, check_kind=kind,
        target=TargetRef(element=code), params=params)
    return expand(chosen, MAP)


def scored(plan: RowPlan, viewport="desktop") -> str:
    (batch,) = [
        batch for batch in render_checklist([RenderRow(plan.row_no, "a", plan)], URL, "score")
        .batches if batch.viewport == viewport]
    return batch.source


def test_a_mapped_row_is_scored_with_the_locator_string_of_the_map():  # criterion 3
    for code in (NAV, FOOT):
        plan = mapped(code=code)
        wanted = locator_code(target_of(MAP.elements[code]))
        assert f"const target = {wanted};" in scored(plan)
        assert f"const target = {wanted};" in scored(plan, "mobile")
    assert locator_code(target_of(MAP.elements[NAV])) != locator_code(
        target_of(MAP.elements[FOOT]))  # the same name in two parts of the page: two locators


def test_a_page_that_changed_after_the_scan_is_never_a_pass():  # criterion 10
    source = scored(mapped())
    guard = "if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');"
    assert guard in source
    # the guard comes before the assertion and before the mark that makes a test a pass
    assert source.index(guard) < source.index("toBeVisible") < source.index("AUTOAT_ASSERTED")
    # two elements match now (the name was doubled) or none (the element is gone or hidden):
    # the test throws before it asserts, and the thrown message is read as an error, not a fail
    for message in ("AUTOAT_TARGET_UNRESOLVED", "Error: AUTOAT_TARGET_UNRESOLVED"):
        for notes in ((), (ASSERTED,)):
            outcome = classify_test([record("failed", notes=notes, message=message)])
            assert outcome == ("error", "target_unresolved")
    assert classify_test([record(notes=())]) == ("error", "assertion_not_confirmed")


def test_a_row_with_several_mapped_targets_needs_every_one_to_match_exactly_one():
    plan = expand(RowPlan(
        row_no=3, row_class="check", confidence=0.9, check_kind="viewport_visible",
        targets=[TargetRef(element=NAV), TargetRef(element=FOOT)]), MAP)
    source = scored(plan)
    assert source.count("(await target.count()) !== 1") + source.count("!== 1") >= 2
    assert "AUTOAT_TARGET_UNRESOLVED" in source


def test_a_document_of_the_map_counts_like_a_document_of_a_run():
    plan = mapped()
    document = mapped_resolve(plan, MAP)
    assert document is not None and document["desktop"]["source"] == "scan"
    rows = [SimpleNamespace(row_no=3, plan=plan.model_dump(mode="json"), resolve=document)]
    assert unresolved_rows(rows) == []
    run_like = {view: {"count": 1} for view in ("desktop", "mobile")}
    assert unresolved_rows([SimpleNamespace(
        row_no=3, plan=plan.model_dump(mode="json"), resolve=run_like)]) == []
    half = {"desktop": document["desktop"]}  # one viewport not filled: still blocks
    assert unresolved_rows([SimpleNamespace(
        row_no=3, plan=plan.model_dump(mode="json"), resolve=half)]) == [3]


V6_PLANS = [
    {"row_no": 3, "row_class": "check", "confidence": 0.9, "check_kind": "text_present",
     "target": {"role": "button", "name": "Mua ngay", "text": None, "alt": None, "label": None,
                "literal_id": None, "within": None},
     "params": {"text": "Mua ngay"}},
    {"row_no": 4, "row_class": "manual", "confidence": 0.5, "manual_reason": "design_comparison"},
]


def test_the_hash_of_a_plan_stored_before_the_scan_is_the_one_it_always_was():  # criterion 8
    checklist = SimpleNamespace(target_url=URL, column_map={"page": "A", "item": "B"})
    rows = [SimpleNamespace(plan=plan) for plan in reversed(V6_PLANS)]
    assert checklist_plan_hash(checklist, rows) == (
        "56ad4b0e24d6a8b87d9746da5986217e5e7b7c549bb46cebb84a77b809470cd7")
    # a plan with a code in it is a new plan: its hash is its own
    coded = [V6_PLANS[0] | {"target": V6_PLANS[0]["target"] | {"element": NAV}}, V6_PLANS[1]]
    assert checklist_plan_hash(checklist, [SimpleNamespace(plan=p) for p in coded]) != (
        "56ad4b0e24d6a8b87d9746da5986217e5e7b7c549bb46cebb84a77b809470cd7")


@pytest.mark.parametrize("kind", ["image_loaded", "link_ok", "request_ok", "api_text_match"])
def test_a_row_of_a_kind_without_a_spec_generator_neither_breaks_the_batch_nor_blocks(
    monkeypatch, kind
):
    monkeypatch.delitem(CHECK_RENDERERS, kind, raising=False)  # as before the four kinds exist
    params = {"url_pattern": "/api/scan/products", "field": "data.shop.name"} if (
        kind == "api_text_match") else {}
    odd = RowPlan(row_no=5, row_class="check", confidence=0.9, check_kind=kind,
                  target=TargetRef(element=NAV), params=params)
    good = mapped(row_no=6)
    rendering = render_checklist(
        [RenderRow(5, "a", expand(odd, MAP)), RenderRow(6, "a", good)], URL, "score")
    assert rendering.unrendered == {5: "kind_not_supported"}
    assert rendering.batches and "r6@desktop" in rendering.batches[0].source
    assert unresolved_rows([SimpleNamespace(
        row_no=5, plan=expand(odd, MAP).model_dump(mode="json"), resolve=None)]) == []
    mapped_resolve(expand(odd, MAP), MAP)  # never raises; may or may not know the row
