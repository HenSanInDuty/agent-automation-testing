"""Phase 6, pure parts: how a test record becomes a cell, and when a plan may be approved.

No database. The use case and the routes are covered in `test_checklist_runs_routes.py`.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from application.checklist_execution import (
    ASSERTED,
    ChecklistExecutions,
    classify_test,
    read_run,
    unresolved_rows,
)
from application.checklist_renderer import CHECK_RENDERERS
from application.runs import CHECKLIST_SCORE_PURPOSE, MODEL_FREE_PURPOSES
from infrastructure.persistence.checklist_repository import RunView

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
