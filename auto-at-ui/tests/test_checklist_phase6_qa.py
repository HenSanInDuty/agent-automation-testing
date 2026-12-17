"""Phase 6, QA round 1: gaps the developer's tests leave (acceptance 3, 5 and the two r2 decisions).

Part A is pure (no database): the classification of a report record and of a run, as an exhaustive
matrix against an independent restatement of acceptance 5.
Part B needs PostgreSQL (same fixture as the developer's route tests): author sources, a changed URL
or column map after the approval, malformed `accept_unresolved`, the stored plan, parallel reads
and parallel starts, and the whole report-to-cell chain checked against the raw run rows.
"""

import itertools
import threading
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from application.checklist_execution import ASSERTED, classify_test, read_run
from application.checklist_renderer import CHECK_RENDERERS
from domain.authorization import Role
from domain.checklist import plan_hash
from infrastructure.persistence.checklist_repository import RunView
from infrastructure.persistence.models import (
    ChecklistApprovalModel,
    ChecklistModel,
    ChecklistResultModel,
    TestRunModel,
    VisualExplorationSessionModel,
)
from sqlalchemy import func, select, text
from test_checklist_analysis_routes import (  # noqa: F401  (fixtures and helpers)
    BASE,
    count,
    edit,
    item,
    plans,
)
from test_checklist_analysis_routes import world as analysis_world  # noqa: F401
from test_checklist_resolve import names_in
from test_checklist_routes import VIEWER, account
from test_checklist_runs_routes import (  # noqa: F401
    HOVER,
    RUNNER,
    RV,
    TEXT,
    VISIBLE,
    approval_of,
    approve,
    cell,
    decide,
    decide_accepting,
    digest,
    non_resolve_runs,
    prepare,
    resolve,
    results,
    rows_of,
    score_runs,
    start,
    started,
    state_in_db,
    unresolved_setup,
)
from test_checklist_upload import quiet_alembic  # noqa: F401

pytest_plugins = ["vision_trace_fixtures"]

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
DEADLINE = 600
ED2 = account("ed-2", Role.PROJECT_ADMIN)


@pytest.fixture(autouse=True)
def carousel_has_no_renderer(monkeypatch):
    """The plans of `KINDS` use `carousel_autoplay` as the kind without a renderer (phase 6
    behaviour); phase 10 registers it, so the registry is emptied of it for each test."""
    monkeypatch.delitem(CHECK_RENDERERS, "carousel_autoplay")

@pytest.fixture
def world(request):
    return request.getfixturevalue("analysis_world")


# =============================================================================================
# Part A - pure
# =============================================================================================


def rec(status="passed", *, flaky=False, notes=(ASSERTED,), message=None, title="r1@desktop"):
    return {
        "title": title, "status": status, "flaky": flaky, "error_message": message,
        "annotations": [{"type": note, "description": ""} for note in notes],
        "attachments": [],
    }


def run_view(status="passed", tests=None, *, age=0, result=True, raw=None):
    if raw is not None:
        document = raw
    else:
        metadata = {} if tests is None else {"tests": tests}
        document = {"runner_metadata": metadata} if result else None
    return RunView(uuid4(), status, document, NOW - timedelta(seconds=age))


def read(names, run):
    return read_run(names, run, now=NOW, deadline_seconds=DEADLINE)


@pytest.mark.parametrize("message", [
    "Error: page.goto: net::ERR_X at AUTOAT_ASSERT",
    "TypeError: AUTOAT_ASSERT x",
    "Error: Error: AUTOAT_ASSERT x",
    "Error: boom\nAUTOAT_ASSERT x",
    "boom\nError: AUTOAT_ASSERT x",
    " AUTOAT_ASSERT x",
    "\tAUTOAT_ASSERT x",
    "xAUTOAT_ASSERT x",
    "AUTOAT_ASSERT_LATER x",
    "AUTOAT_ASSERTED",
    "autoat_assert x",
    "Error:AUTOATASSERT",
    "Locator text was 'AUTOAT_ASSERT' but expected 'x'",
    "expect(received).toBe(expected) // AUTOAT_ASSERT",
    123,
    ["AUTOAT_ASSERT"],
    {"AUTOAT_ASSERT": 1},
])
def test_a_failure_that_only_mentions_the_assert_marker_is_never_a_fail(message):
    status, code = classify_test([rec("failed", notes=(), message=message)])
    assert (status, code) == ("error", "test_failed")


@pytest.mark.parametrize("message", [
    "AUTOAT_ASSERT", "AUTOAT_ASSERT: x", "AUTOAT_ASSERT x", "Error: AUTOAT_ASSERT x",
    "Error:AUTOAT_ASSERT x", "AUTOAT_ASSERT\nlong\nmessage",
])
def test_the_assert_marker_at_the_start_is_a_fail(message):
    assert classify_test([rec("failed", notes=(), message=message)]) == ("fail", "assertion_failed")


@pytest.mark.parametrize("notes", [
    (), ("AUTOAT_RESOLVE",), ("autoat_asserted",), ("AUTOAT_ASSERTED_X",),
])
def test_only_the_exact_annotation_type_confirms_a_pass(notes):
    assert classify_test([rec(notes=notes)]) == ("error", "assertion_not_confirmed")


@pytest.mark.parametrize("annotations", [
    None, "AUTOAT_ASSERTED", ["AUTOAT_ASSERTED"], {"type": "AUTOAT_ASSERTED"},
    [{"description": "AUTOAT_ASSERTED"}], [None],
])
def test_a_malformed_annotation_list_never_confirms_a_pass(annotations):
    record = rec() | {"annotations": annotations}
    assert classify_test([record]) == ("error", "assertion_not_confirmed")


def test_the_annotation_alone_does_not_make_a_failed_or_unfinished_test_a_pass():
    for status in ("failed", "timedOut", "skipped", "interrupted"):
        assert classify_test([rec(status, message="AUTOAT_ASSERT x")])[0] != "pass", status


def test_acceptance_5_matrix_pass_needs_every_condition_and_nothing_else_is_pass():
    """Every combination of the inputs, against a statement of the acceptance written separately."""
    statuses = ["passed", "failed", "timedOut", "skipped", "interrupted", "weird", None]
    flakies = [False, True, None]
    notes = [(), (ASSERTED,), ("OTHER",)]
    messages = [None, "AUTOAT_ASSERT x", "Error: AUTOAT_ASSERT x", "AUTOAT_TARGET_UNRESOLVED",
                "mid AUTOAT_ASSERT", "other"]
    counts = [0, 1, 2]
    seen = set()
    for status, flaky, note, message, how_many in itertools.product(
        statuses, flakies, notes, messages, counts
    ):
        records = [rec(status or "", flaky=flaky, notes=note, message=message)
                   | ({"status": None} if status is None else {}) for _ in range(how_many)]
        result, code = classify_test(records)
        seen.add(result)
        should_pass = (
            how_many == 1 and status == "passed" and not flaky and ASSERTED in note)
        should_fail_only_if = (
            how_many == 1 and status == "failed" and not flaky
            and isinstance(message, str)
            and (message.startswith("AUTOAT_ASSERT") or message.startswith("Error: AUTOAT_ASSERT")
                 or message.startswith("Error:AUTOAT_ASSERT")))
        assert (result == "pass") == should_pass, (status, flaky, note, message, how_many)
        if result == "fail":
            assert should_fail_only_if, (status, flaky, note, message, how_many)
        assert result in {"pass", "fail", "error"}
        assert (code is None) == (result == "pass"), (result, code)
        if how_many != 1:
            assert result == "error"
    assert seen == {"pass", "fail", "error"}


def test_a_failed_test_that_is_also_flaky_is_never_a_fail():
    assert classify_test([rec("failed", flaky=True, notes=(), message="AUTOAT_ASSERT x")]) == (
        "error", "flaky")


def test_a_run_whose_tests_are_an_empty_list_errors_each_test_as_missing():
    out = read(["r1@desktop", "r2@desktop"], run_view("passed", []))
    assert {value[:2] for value in out.values()} == {("error", "test_missing")}


@pytest.mark.parametrize("raw", [
    {"runner_metadata": None}, {"runner_metadata": []}, {"runner_metadata": {"tests": None}},
    {"runner_metadata": {"tests": {"r1@desktop": {}}}}, {"runner_metadata": {"tests": "x"}},
    {}, [], "x",
])
def test_a_run_with_a_malformed_report_errors_every_test(raw):
    out = read(["r1@desktop"], run_view("passed", raw=raw))
    assert out["r1@desktop"][0] == "error" and out["r1@desktop"][1] in {
        "tests_missing", "no_result"}


def test_garbage_entries_in_tests_are_ignored_not_trusted():
    tests = [None, 3, "r1@desktop", rec(title="r1@desktop")]
    out = read(["r1@desktop"], run_view("passed", tests))
    assert out["r1@desktop"][:2] == ("pass", None)


def test_a_duplicated_name_spoils_only_that_name():
    tests = [rec(title="r1@desktop"), rec(title="r1@desktop"), rec(title="r2@desktop")]
    out = read(["r1@desktop", "r2@desktop", "r3@desktop"], run_view("failed", tests))
    assert [out[n][:2] for n in ("r1@desktop", "r2@desktop", "r3@desktop")] == [
        ("error", "test_duplicate"), ("pass", None), ("error", "test_missing")]


@pytest.mark.parametrize("status", ["errored", "cancelled", "skipped"])
def test_a_run_that_did_not_finish_normally_never_passes_even_with_passing_records(status):
    out = read(["r1@desktop"], run_view(status, [rec()]))
    assert out["r1@desktop"][0] == "error"


def test_a_run_past_its_deadline_errors_even_if_a_late_report_would_pass():
    out = read(["r1@desktop"], run_view("running", [rec()], age=DEADLINE + 5))
    assert out["r1@desktop"][:2] == ("error", "run_timeout")
    assert read(["r1@desktop"], run_view("queued", None, age=DEADLINE + 5))["r1@desktop"][1] == (
        "run_timeout")


def test_unicode_and_very_long_messages_do_not_break_the_classifier():
    long = "AUTOAT_ASSERT " + "ệ" * 100_000
    assert classify_test([rec("failed", notes=(), message=long)]) == ("fail", "assertion_failed")
    assert classify_test([rec("failed", notes=(), message="Lỗi: AUTOAT_ASSERT")])[0] == "error"
    assert classify_test([rec(title="r7@desktop")])[0] == "pass"


# =============================================================================================
# Part B - PostgreSQL
# =============================================================================================


def edited_only(world, who, row_no):
    world.principal = who
    assert edit(world, world.checklist_id, item(row_no)).status_code == 200


def test_an_editor_of_any_single_row_cannot_review_and_the_author_check_comes_first(world):
    world.settings = world.settings.model_copy(update={"checklist_require_second_approver": True})
    checklist_id = prepare(world)
    world.checklist_id = checklist_id
    last = rows_of(world, checklist_id)[-1]
    old = digest(world, checklist_id)
    edited_only(world, ED2, last)  # the only edit, on the last row, by an account not in `prepare`
    resolve(world, checklist_id, {})
    for approved in (True, False):
        for plan_hash_value in (digest(world, checklist_id), old, "0" * 64):
            response = decide(world, checklist_id, approved=approved, who=ED2,
                              plan_hash=plan_hash_value)
            assert (response.status_code, response.json()["detail"]["code"]) == (
                409, "reviewer_is_author"), (approved, plan_hash_value[:6])
    assert count(world, ChecklistApprovalModel) == 0
    assert decide(world, checklist_id).status_code == 200  # a stranger may


def live_hash(world, checklist_id) -> str:
    """The hash the use cases recompute from rows, URL and column map (the GET field is stored)."""
    with world.factory() as session:
        stored = session.get(ChecklistModel, UUID(checklist_id))
        return plan_hash(list(plans(world, checklist_id).values()), stored.target_url,
                         stored.column_map)


@pytest.mark.parametrize("change", ["target_url", "column_map"])
def test_changing_the_url_or_the_column_map_after_the_approval_changes_the_hash_and_blocks_runs(
    world, change
):
    """No route edits these after creation, so the row is changed directly: the hash must notice."""
    checklist_id = prepare(world)
    approve(world, checklist_id)
    before = live_hash(world, checklist_id)
    assert before == digest(world, checklist_id)
    with world.factory.begin() as session:
        stored = session.get(ChecklistModel, UUID(checklist_id))
        if change == "target_url":
            stored.target_url = stored.target_url + "other/"
        else:
            stored.column_map = {**stored.column_map, "note": 99}
    after = live_hash(world, checklist_id)
    assert after != before
    stale = start(world, checklist_id)
    assert (stale.status_code, stale.json()["detail"]["code"]) == (409, "plan_changed")
    assert non_resolve_runs(world) == 0 and count(world, ChecklistResultModel) == 0
    old_hash = decide(world, checklist_id, plan_hash=before)
    assert old_hash.json()["detail"]["code"] == "plan_changed"
    new_hash = decide(world, checklist_id, plan_hash=after)
    assert new_hash.status_code == 409 and new_hash.json()["detail"]["code"] == "resolve_stale"
    assert approval_of(world).plan_hash == before  # the old decision is untouched, tied to its hash


def test_a_changed_url_after_a_start_marks_results_not_current_and_blocks_another_start(world):
    checklist_id, approval, _ = started(world)
    with world.factory.begin() as session:
        stored = session.get(ChecklistModel, UUID(checklist_id))
        stored.target_url = stored.target_url + "other/"
    body = results(world, checklist_id).json()
    assert body["plan_current"] is False and body["approval_id"] == approval["id"]
    again = start(world, checklist_id, key="second")
    assert (again.status_code, again.json()["detail"]["code"]) == (409, "plan_changed")
    assert len(score_runs(world)) == 2


def test_a_user_without_create_run_cannot_start_even_an_approved_plan(world):
    checklist_id = prepare(world)
    approve(world, checklist_id)
    for who in (VIEWER, RV):  # reviewer approves but has no CREATE_RUN
        assert start(world, checklist_id, who=who).status_code == 404, who.subject
    assert non_resolve_runs(world) == 0 and count(world, ChecklistResultModel) == 0


def test_before_any_approval_every_start_variant_is_refused_and_nothing_is_created(world):
    checklist_id = prepare(world)
    for key, body in (("a", {}), ("b", {"only_failed_batches": True}), ("c", {"junk": 1})):
        response = start(world, checklist_id, key=key, **body)
        assert response.status_code in (409, 422), (key, response.text)
    assert decide(world, checklist_id, approved=False).status_code == 200
    assert start(world, checklist_id, key="d").status_code == 409
    assert results(world, checklist_id).status_code == 409
    assert non_resolve_runs(world) == 0
    assert count(world, ChecklistResultModel) == 0
    assert count(world, VisualExplorationSessionModel) == 0


def test_no_agent_session_exists_after_an_approval_and_a_start_with_an_agent_row(world):
    checklist_id, _, _ = started(world)  # the mixed plan has an agent row
    results(world, checklist_id)
    assert count(world, VisualExplorationSessionModel) == 0
    purposes = {
        run.test_case_id.split("-score-")[0].startswith("checklist-") for run in score_runs(world)}
    assert purposes == {True}


@pytest.mark.parametrize("body", [
    {"accept_unresolved": ["a"]},
    {"accept_unresolved": [-1]},
    {"accept_unresolved": [1.5]},
    {"accept_unresolved": [True]},
    {"accept_unresolved": "12"},
    {"accept_unresolved": {"1": 1}},
    {"accept_unresolved": list(range(1, 502))},
    {"accept_unresolved": [None]},
    {"accept_unresolved": [2 ** 70]},
    {"accepted_unresolved": [1]},
])
def test_a_malformed_accept_list_is_a_422_and_creates_nothing(world, body):
    checklist_id, text_row, visible = unresolved_setup(world)
    world.principal = RV
    payload = {"approved": True, "plan_hash": digest(world, checklist_id)} | body
    response = world.client.post(f"{BASE}/{checklist_id}/decision", json=payload)
    assert response.status_code == 422, response.text
    assert count(world, ChecklistApprovalModel) == 0
    assert state_in_db(world, checklist_id) == "resolved"


def test_the_accept_list_follows_the_gate_order_and_a_decision_is_not_changed_by_a_replay(world):
    checklist_id, text_row, visible = unresolved_setup(world)
    world.principal = RV
    stale = world.client.post(f"{BASE}/{checklist_id}/decision", json={
        "approved": True, "plan_hash": "0" * 64, "accept_unresolved": [999999]})
    assert (stale.status_code, stale.json()["detail"]["code"]) == (409, "plan_changed")
    assert decide_accepting(world, checklist_id, []).json()["detail"] == {
        "code": "unresolved_rows", "row_nos": sorted([text_row, visible])}
    first = decide_accepting(world, checklist_id, [text_row, visible])
    assert first.status_code == 200 and first.json()["replayed"] is False
    second = decide_accepting(world, checklist_id, [])  # a replay with another list
    assert second.status_code == 200 and second.json()["replayed"] is True
    assert second.json()["id"] == first.json()["id"]
    assert approval_of(world).plan_snapshot["accept_unresolved"] == sorted([text_row, visible])
    assert count(world, ChecklistApprovalModel) == 1


def test_the_snapshot_checks_itself_and_does_not_follow_later_edits(world):
    checklist_id = prepare(world)
    approve(world, checklist_id)
    snapshot = approval_of(world).plan_snapshot
    assert plan_hash(
        [row["plan"] for row in snapshot["rows"]], snapshot["target_url"], snapshot["column_map"]
    ) == snapshot["plan_hash"] == approval_of(world).plan_hash
    assert [r["row_no"] for r in snapshot["rows"]] == rows_of(world, checklist_id)
    kept = approval_of(world).plan_snapshot
    world.principal = ED2
    assert edit(world, checklist_id, item(rows_of(world, checklist_id)[0])).status_code == 200
    assert digest(world, checklist_id) != snapshot["plan_hash"]
    assert approval_of(world).plan_snapshot == kept  # the edit did not touch the stored plan
    assert approval_of(world).plan_hash == snapshot["plan_hash"]


def test_the_snapshot_column_exists_and_is_nullable_on_the_stack_schema(world):
    with world.factory() as session:
        row = session.execute(text(
            "select is_nullable, data_type from information_schema.columns "
            "where table_name='checklist_approvals' and column_name='plan_snapshot'")).one()
    assert tuple(row) == ("YES", "jsonb")


def threaded(work, count_of):
    done, errors = [], []

    def run(index):
        try:
            done.append(work(index))
        except Exception as error:  # noqa: BLE001
            errors.append(error)

    threads = [threading.Thread(target=run, args=(i,)) for i in range(count_of)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(90)
    assert not errors, errors
    assert len(done) == count_of
    return done


def test_parallel_starts_create_one_set_of_runs_and_one_set_of_cells(world):
    checklist_id = prepare(world)
    approve(world, checklist_id)
    from api.v1.dependencies.authorization import current_principal
    from main import app
    app.dependency_overrides[current_principal] = lambda: RUNNER
    try:
        answers = threaded(
            lambda i: world.client.post(
                f"{BASE}/{checklist_id}/runs", json=None,
                headers={"Idempotency-Key": f"k{i % 2}"}),
            6,
        )
    finally:
        app.dependency_overrides[current_principal] = lambda: world.principal
    codes = sorted((a.status_code, a.json().get("detail", {}).get("code") if a.status_code != 202
                    else ("replayed" if a.json()["replayed"] else "new")) for a in answers)
    assert [c for c in codes if c == (202, "new")] == [(202, "new")], codes
    assert all(c[0] in (202, 409) for c in codes), codes
    assert len(score_runs(world)) == 2 and non_resolve_runs(world) == 2
    with world.factory() as session:
        duplicated = session.execute(
            select(ChecklistResultModel.row_id, ChecklistResultModel.viewport, func.count())
            .group_by(ChecklistResultModel.row_id, ChecklistResultModel.viewport)
            .having(func.count() > 1)).all()
    assert duplicated == []


def test_many_parallel_reads_while_runs_finish_never_duplicate_or_flip_a_cell(world):
    checklist_id, _, _ = started(world)
    from api.v1.dependencies.authorization import current_principal
    from main import app

    app.dependency_overrides[current_principal] = lambda: RV
    seen: list[dict] = []
    try:
        threaded(lambda i: seen.append(world.client.get(f"{BASE}/{checklist_id}/results").json()),
                 8)
        from test_checklist_runs_routes import finish_score, outcomes

        finish_score(world, outcomes({}))
        final = threaded(lambda i: world.client.get(f"{BASE}/{checklist_id}/results").json(), 10)
    finally:
        app.dependency_overrides[current_principal] = lambda: world.principal
    assert all(body == final[0] for body in final)
    assert final[0]["checklist_state"] == "done"
    with world.factory() as session:
        duplicated = session.execute(
            select(ChecklistResultModel.row_id, ChecklistResultModel.viewport, func.count())
            .group_by(ChecklistResultModel.row_id, ChecklistResultModel.viewport)
            .having(func.count() > 1)).all()
    assert duplicated == []
    # a cell that was read as pass while the report was the same stays pass
    again = results(world, checklist_id).json()
    assert again == final[0]


def test_cells_equal_an_independent_reading_of_the_raw_run_rows(world):
    """Mixed, hostile reports; every cell is recomputed from the stored run rows and compared."""
    checklist_id, _, _ = started(world)
    rows = rows_of(world, checklist_id)
    text_row, hover, visible = rows[TEXT], rows[HOVER], rows[VISIBLE]

    def ok(name):
        return rec(title=name)

    plan = {
        f"r{text_row}@desktop": [ok(f"r{text_row}@desktop"), ok(f"r{text_row}@desktop")],  # dup
        f"r{text_row}@mobile": [rec("interrupted", notes=(), title=f"r{text_row}@mobile")],
        f"r{hover}@desktop": [rec("failed", notes=(), title=f"r{hover}@desktop",
                                  message="TypeError: x AUTOAT_ASSERT y")],
        f"r{visible}@desktop": [ok(f"r{visible}@desktop")],
        f"r{visible}@mobile": [rec("failed", notes=(), title=f"r{visible}@mobile",
                                   message="Error: AUTOAT_ASSERT expected 1")],
    }
    for run in score_runs(world):
        names = names_in(world, run)
        tests = [record for name in names for record in plan.get(name, [])]
        tests.append(rec(title="r9999@desktop"))  # a record nobody asked for
        with world.factory.begin() as session:
            stored = session.get(TestRunModel, run.id)
            stored.status = "failed"
            stored.result = {"runner_metadata": {"tests": tests, "tests_truncated": False}}
    body = results(world, checklist_id).json()
    expected = {
        (text_row, "desktop"): "error", (text_row, "mobile"): "error",
        (hover, "desktop"): "error", (visible, "desktop"): "pass", (visible, "mobile"): "fail",
    }
    for (row_no, viewport), status in expected.items():
        assert cell(body, row_no, viewport)["status"] == status, (row_no, viewport)
    assert cell(body, hover, "mobile")["status"] == "na"
    # independent read: SQL on the stored cells joined to the stored runs
    with world.factory() as session:
        stored = session.execute(
            select(ChecklistResultModel.status, ChecklistResultModel.test_name,
                   ChecklistResultModel.run_id, TestRunModel.status, TestRunModel.result)
            .join(TestRunModel, TestRunModel.id == ChecklistResultModel.run_id, isouter=True)
        ).all()
        orphans = session.scalar(select(func.count()).select_from(ChecklistResultModel).where(
            ChecklistResultModel.status.in_(["pass", "fail"]),
            (ChecklistResultModel.run_id.is_(None)) | (ChecklistResultModel.test_name.is_(None))))
    assert orphans == 0
    for status, test_name, run_id, run_status, result in stored:
        if status not in ("pass", "fail"):
            continue
        assert run_id is not None and run_status != "errored"
        records = [t for t in result["runner_metadata"]["tests"] if t.get("title") == test_name]
        assert len(records) == 1
        if status == "pass":
            assert records[0]["status"] == "passed" and not records[0]["flaky"]
            assert any(a.get("type") == ASSERTED for a in records[0]["annotations"])
        else:
            assert records[0]["status"] == "failed"
            assert records[0]["error_message"].startswith(("AUTOAT_ASSERT", "Error: AUTOAT_ASSERT"))
    assert count(world, VisualExplorationSessionModel) == 0
