"""Phase 5: read-only resolve runs of a checklist.

The pure reading of a run (`read_batch`, `row_resolve`) is covered without a database; the use case
and the routes run on the disposable PostgreSQL fixture (skipped without it). The worker is not
involved: tests finish the runs by writing the result a worker would have recorded.
"""

import json
import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from application.checklist_renderer import (
    CHECK_RENDERERS,
    Batch,
    Rendering,
    RenderRow,
    render_checklist,
)
from application.checklist_resolve import ANNOTATION, PURPOSE, missing, read_batch, row_resolve
from auto_at.contracts.checklist_analysis import RowPlan, TargetRef
from infrastructure.persistence.checklist_repository import RunView
from infrastructure.persistence.models import (
    ChecklistModel,
    ChecklistResultModel,
    ChecklistRowModel,
    OutboxEventModel,
    ProjectExecutionPolicyModel,
    TestCaseModel,
    TestRunModel,
)
from sqlalchemy import select
from test_checklist_analysis_routes import (  # noqa: F401  (fixtures and helpers)
    BASE,
    BUY,
    NAV,
    ORIGIN,
    TENANT,
    Model,
    analyze,
    audits,
    by_words,
    checklist_state,
    chose,
    consume,
    count,
    edit,
    item,
    make_checklist,
    planned,
    resolve_documents,
)
from test_checklist_analysis_routes import world as analysis_world  # noqa: F401
from test_checklist_routes import OTHER_TENANT, OUTSIDER, REVIEWER, UPLOADER

pytest_plugins = ["vision_trace_fixtures"]

URL = "http://task-target:7300/checklist"
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
DEADLINE = 600


def note(count_, tag="a", name="Trang chủ", html="<a>x</a>") -> str:
    return json.dumps({"count": count_, "tag": tag, "name": name, "html_excerpt": html})


def report(title, *notes, status="passed") -> dict:
    return {
        "title": title, "status": status,
        "annotations": [{"type": ANNOTATION, "description": text} for text in notes],
    }


def batch_of(*names) -> Batch:
    return Batch(1, "desktop", "", tuple(names), (), 0)


def view(status="passed", tests=None, age=0, result=True) -> RunView:
    document = {"runner_metadata": {"tests": tests}} if tests is not None else {}
    return RunView(
        uuid4(), status, document if result else None, NOW - timedelta(seconds=age))


def read(batch, run):
    return read_batch(batch, run, now=NOW, deadline_seconds=DEADLINE)


# -- reading one run (no database) ---------------------------------------------------------------


def test_a_finished_run_gives_the_count_tag_name_and_excerpt_of_each_test():
    run = view(tests=[
        report("r1@desktop", note(1)), report("r2@desktop", note(0, None, None, None)),
        report("r3@desktop", note(2)),
    ])
    entries = read(batch_of("r1@desktop", "r2@desktop", "r3@desktop"), run)
    assert entries["r1@desktop"] == {
        "count": 1, "tag": "a", "name": "Trang chủ", "html_excerpt": "<a>x</a>"}
    assert entries["r2@desktop"]["count"] == 0 and entries["r3@desktop"]["count"] == 2


@pytest.mark.parametrize("tests", [
    [],  # the worker reported no test
    [report("r1@desktop")],  # no annotation: the attachment was lost
    [report("r1@desktop", note(1), note(1))],  # two records: ambiguous
    [report("r1@desktop", "not json")],
    [report("r1@desktop", json.dumps({"count": "1"}))],
    [report("r1@desktop", json.dumps({"count": -1}))],
    [report("r1@desktop", json.dumps({"count": True}))],
    [report("r1@desktop", note(1)), report("r1@desktop", note(1))],  # a duplicate title
    [report("r9@desktop", note(1))],  # another test
])
def test_a_test_without_exactly_one_usable_record_is_resolve_missing(tests):
    assert read(batch_of("r1@desktop"), view(tests=tests)) == {"r1@desktop": missing()}


def test_a_run_without_a_tests_key_is_missing_for_every_test():
    assert read(batch_of("r1@desktop", "r2@desktop"), view(tests=None)) == {
        "r1@desktop": missing(), "r2@desktop": missing()}


@pytest.mark.parametrize("status", ["errored", "cancelled", "skipped"])
def test_a_run_that_did_not_finish_normally_is_missing_even_with_records(status):
    run = view(status=status, tests=[report("r1@desktop", note(1))])
    assert read(batch_of("r1@desktop"), run) == {"r1@desktop": missing()}


def test_a_failed_run_still_gives_what_its_tests_recorded():
    run = view(status="failed", tests=[report("r1@desktop", note(1), status="failed")])
    assert read(batch_of("r1@desktop"), run)["r1@desktop"]["count"] == 1


def test_a_pending_run_is_unread_until_the_deadline_then_missing():
    batch = batch_of("r1@desktop")
    assert read(batch, view(status="queued", age=DEADLINE - 1)) is None
    assert read(batch, view(status="running", age=DEADLINE)) is None
    assert read(batch, view(status="running", age=DEADLINE + 1)) == {"r1@desktop": missing()}
    assert read(batch, None) is None


def part(count_, name="App Store"):
    found = count_ == 1
    return {
        "count": count_, "tag": "button" if found else None, "name": name if found else None,
        "html_excerpt": "<button>x</button>" if found else None,
    }


def many(*parts, count_=1) -> str:
    # the record's own count is deliberately wrong here: the stored count is read from the parts
    return json.dumps({"count": count_, "tag": "x", "name": "x", "html_excerpt": "x",
                       "parts": list(parts)})


def test_a_row_with_several_targets_keeps_one_match_per_target_and_counts_from_them():
    run = view(tests=[
        report("r1@desktop", many(part(1), part(1, "Google Play"))),
        report("r2@desktop", many(part(1), part(0), part(3))),
        report("r3@desktop", many(part(1), part(2))),
    ])
    entries = read(batch_of("r1@desktop", "r2@desktop", "r3@desktop"), run)
    assert entries["r1@desktop"] == {**part(1), "parts": [part(1), part(1, "Google Play")]}
    # the first target that is not unique is what the row shows; a wrong "count: 1" is ignored
    assert entries["r2@desktop"]["count"] == 0 and entries["r2@desktop"]["name"] is None
    assert [item["count"] for item in entries["r2@desktop"]["parts"]] == [1, 0, 3]
    assert entries["r3@desktop"]["count"] == 2


@pytest.mark.parametrize("parts", [
    [],  # a list of targets with no match recorded
    [part(1), "not a match"],
    [part(1), {"count": "1"}],
    [part(1), {"count": -1}],
])
def test_a_record_with_an_unusable_part_is_resolve_missing(parts):
    run = view(tests=[report("r1@desktop", many(*parts))])
    assert read(batch_of("r1@desktop"), run) == {"r1@desktop": missing()}


def test_long_text_is_cut_to_the_stored_limits():
    run = view(tests=[report("r1@desktop", note(1, "x" * 99, "n" * 999, "h" * 9999))])
    entry = read(batch_of("r1@desktop"), run)["r1@desktop"]
    assert (len(entry["tag"]), len(entry["name"]), len(entry["html_excerpt"])) == (40, 120, 300)


def check(row_no, kind, target=None, **params) -> RowPlan:
    return RowPlan(row_no=row_no, row_class="check", confidence=0.9, check_kind=kind,
                   target=target, params=params)


def test_a_rows_resolve_has_both_viewports_and_marks_hover_on_mobile_not_applicable():
    plans = [
        check(1, "text_present", TargetRef(text="A")),
        check(2, "cursor_on_hover", TargetRef(text="B"), cursor="pointer"),
        check(3, "carousel_autoplay", TargetRef(text="C"), interval_ms=3000),
    ]
    rendering = render_checklist([RenderRow(p.row_no, "a", p) for p in plans], URL, "resolve")
    entries = {"r1@desktop": {"count": 1}, "r1@mobile": {"count": 2}, "r2@desktop": {"count": 1}}
    assert row_resolve(1, rendering, entries) == {"desktop": {"count": 1}, "mobile": {"count": 2}}
    assert row_resolve(2, rendering, entries) == {
        "desktop": {"count": 1}, "mobile": {"count": None, "reason": "not_applicable"}}
    unsupported = {"count": None, "reason": "kind_not_supported"}
    assert row_resolve(3, rendering, {}) == {"desktop": unsupported, "mobile": unsupported}
    assert row_resolve(1, rendering, {"r1@desktop": {"count": 1}}) is None  # mobile not read yet


def test_a_row_the_renderer_refused_says_source_rejected_without_waiting_for_a_run():
    bad = check(1, "seo_meta", None, meta="description")
    rendering = render_checklist([RenderRow(1, "a", bad)], URL, "resolve")
    refused = {"count": None, "reason": "source_rejected"}
    assert row_resolve(1, rendering, {}) == {"desktop": refused, "mobile": refused}
    assert isinstance(rendering, Rendering)


@pytest.fixture(autouse=True)
def carousel_has_no_renderer(monkeypatch):
    """These tests use `carousel_autoplay` as the kind that has no renderer (phase 5 and 6
    behaviour). Phase 10 registers it; the registry is emptied of it for the length of each test."""
    monkeypatch.delitem(CHECK_RENDERERS, "carousel_autoplay")

@pytest.fixture
def world(request):
    return request.getfixturevalue("analysis_world")


# -- the use case and the routes (PostgreSQL fixture) ---------------------------------------------


def analyzed(world, rows=8, model=None) -> str:
    checklist_id = make_checklist(world, rows=rows)
    analyze(world, checklist_id)
    consume(world, model or Model())
    return checklist_id


def post(world, checklist_id, key="k"):
    return world.client.post(f"{BASE}/{checklist_id}/resolve", headers={"Idempotency-Key": key})


def get(world, checklist_id):
    return world.client.get(f"{BASE}/{checklist_id}/resolve")


def runs(world) -> list[TestRunModel]:
    with world.factory() as session:
        return list(session.scalars(select(TestRunModel).order_by(TestRunModel.created_at)))


def names_in(world, run: TestRunModel) -> list[str]:
    with world.factory() as session:
        case = session.get(TestCaseModel, run.test_case_id)
        source = case.specification["playwright_test_source"]
        return re.findall(r'^test\("(r\d+@\w+)"', source, re.M)


def finish_all(world, counts, *, status="passed", skip=(), drop_notes=()):
    """Record what a worker would have: one test record per test, `counts[name]` matches each."""
    for run in runs(world):
        names = names_in(world, run)
        tests = [
            report(name, *([] if name in drop_notes else [note(counts.get(name, 1))]))
            for name in names if name not in skip
        ]
        with world.factory.begin() as session:
            stored = session.get(TestRunModel, run.id)
            stored.status = status
            stored.result = {"runner_metadata": {"tests": tests}}


def resolves(world, checklist_id) -> dict[int, dict]:
    with world.factory() as session:
        rows = session.scalars(
            select(ChecklistRowModel).where(ChecklistRowModel.checklist_id == checklist_id))
        return {row.row_no: row.resolve for row in rows}


def test_a_request_creates_one_marked_run_per_batch_and_viewport_and_nothing_else(world):
    checklist_id = analyzed(world, rows=14)  # areas of 10 and 4 rows: batches of 4, 4, 2 and 4
    response = post(world, checklist_id)
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["state"] == "running" and body["checklist_state"] == "analyzed"
    all_runs = runs(world)
    # four batches (4, 4, 2 and 4 tests) x two viewports
    assert len(all_runs) == body["batches_total"] == len(body["run_ids"]) == 8
    with world.factory() as session:
        cases = list(session.scalars(select(TestCaseModel)))
        assert {case.specification["purpose"] for case in cases} == {PURPOSE}
        assert {run.test_case_id for run in all_runs} == {case.id for case in cases}
        sources = [case.specification["playwright_test_source"] for case in cases]
        assert count(world, ChecklistResultModel) == 0
        requested = OutboxEventModel.event_type == "test.run.requested.v1"
        assert count(world, OutboxEventModel, requested) == 8
        request = session.get(TestRunModel, all_runs[0].id).request
        assert request["runner_config"]["allowed_origins"] == [ORIGIN]
        assert request["artifact_policy"]["trace_on_failure"] is False
    assert all("AUTOAT_ASSERT" not in text and "expect(" not in text for text in sources)
    assert any(a.startswith("checklist.resolve.requested:8:8") for a in audits(world))


def test_the_same_plan_again_creates_no_run_whatever_the_key(world):
    checklist_id = analyzed(world, rows=14)
    first = post(world, checklist_id, "one").json()
    again = post(world, checklist_id, "two").json()
    assert again["run_ids"] == first["run_ids"] and len(runs(world)) == 8
    assert count(world, TestCaseModel) == 8


def test_finished_runs_fill_the_rows_and_move_the_checklist_to_resolved(world):
    checklist_id = analyzed(world, rows=14)
    post(world, checklist_id)
    assert get(world, checklist_id).json()["state"] == "running"
    assert all(value is None for value in resolves(world, checklist_id).values())
    first_row = min(resolves(world, checklist_id))
    finish_all(world, {f"r{first_row}@desktop": 0, f"r{first_row}@mobile": 2})
    body = get(world, checklist_id).json()
    assert (body["state"], body["checklist_state"]) == ("completed", "resolved")
    stored = world.client.get(f"{BASE}/{checklist_id}").json()
    assert body["resolved_plan_hash"] == stored["plan_hash"] == stored["resolved_plan_hash"]
    table = resolves(world, checklist_id)
    assert table[first_row]["desktop"]["count"] == 0 and table[first_row]["mobile"]["count"] == 2
    others = [value for row_no, value in table.items() if row_no != first_row]
    assert all(v["desktop"]["count"] == 1 and v["mobile"]["count"] == 1 for v in others)
    assert table[first_row]["desktop"]["tag"] == "a"
    assert count(world, ChecklistResultModel) == 0
    assert get(world, checklist_id).json() == body  # reading again changes nothing


def test_a_lost_record_or_an_errored_run_is_resolve_missing(world):
    checklist_id = analyzed(world, rows=14)
    post(world, checklist_id)
    rows = sorted(resolves(world, checklist_id))
    finish_all(world, {}, drop_notes={f"r{rows[0]}@desktop"}, skip={f"r{rows[1]}@mobile"})
    with world.factory.begin() as session:
        victim = [r for r in session.scalars(select(TestRunModel))][-1]
        victim.status, victim.result = "errored", None
        last_names = names_in(world, victim)
    body = get(world, checklist_id).json()
    table = resolves(world, checklist_id)
    lost = {"count": None, "reason": "resolve_missing"}
    assert table[rows[0]]["desktop"] == lost and table[rows[1]]["mobile"] == lost
    assert body["checklist_state"] == "resolved"  # a missing answer still ends the resolve
    for name in last_names:
        row_no, viewport = int(name.split("@")[0][1:]), name.split("@")[1]
        assert table[row_no][viewport] == lost


def test_a_run_past_the_deadline_is_missing(world):
    checklist_id = analyzed(world, rows=3)
    post(world, checklist_id)
    assert get(world, checklist_id).json()["state"] == "running"
    with world.factory.begin() as session:
        for run in session.scalars(select(TestRunModel)):
            run.created_at = datetime.now(UTC) - timedelta(seconds=3_600)
    body = get(world, checklist_id).json()
    assert body["state"] == "completed"
    table = resolves(world, checklist_id)
    assert all(v["desktop"]["reason"] == "resolve_missing" for v in table.values())


def test_a_resolve_closed_past_its_deadline_cancels_the_runs_still_queued(world):
    checklist_id = analyzed(world, rows=3)
    post(world, checklist_id)
    with world.factory.begin() as session:
        for run in session.scalars(select(TestRunModel)):
            run.created_at = datetime.now(UTC) - timedelta(seconds=3_600)
    assert get(world, checklist_id).json()["state"] == "completed"
    with world.factory() as session:
        assert {run.status for run in session.scalars(select(TestRunModel))} == {"cancelled"}


def test_kinds_without_a_renderer_and_refused_plans_resolve_without_a_run(world):
    plans = {
        1: dict(check_kind="carousel_autoplay", target=TargetRef(text="Slide"),
                params={"interval_ms": 3000}),
        2: dict(check_kind="seo_meta", target=None, params={"meta": "description"}),
    }
    checklist_id = analyzed(world, rows=3, model=Model(
        decide=lambda n: RowPlan(
            row_no=n, row_class="check", confidence=0.9, **plans[1 if n % 2 else 2])))
    body = post(world, checklist_id).json()
    assert (body["state"], body["checklist_state"], body["run_ids"]) == (
        "completed", "resolved", [])
    assert count(world, TestRunModel) == 0
    reasons = {
        v["desktop"]["reason"] for v in resolves(world, checklist_id).values()}
    assert reasons == {"kind_not_supported", "source_rejected"}


def test_editing_a_row_makes_a_new_plan_and_a_second_resolve_beside_the_first(world):
    checklist_id = analyzed(world, rows=3)
    post(world, checklist_id)
    finish_all(world, {})
    assert get(world, checklist_id).json()["checklist_state"] == "resolved"
    first = world.client.get(f"{BASE}/{checklist_id}").json()["plan_hash"]
    row_no = sorted(resolves(world, checklist_id))[0]
    assert edit(world, checklist_id, item(row_no)).status_code == 200
    stale = get(world, checklist_id).json()
    assert (stale["state"], stale["checklist_state"]) == ("none", "analyzed")
    assert resolves(world, checklist_id)[row_no] is None  # no longer a check row
    post(world, checklist_id)
    assert world.client.get(f"{BASE}/{checklist_id}").json()["plan_hash"] != first
    assert count(world, TestRunModel) == 4  # two for the first plan, two for the second


def test_a_checklist_not_analyzed_yet_cannot_be_resolved_but_can_be_read(world):
    checklist_id = make_checklist(world, rows=3)
    response = post(world, checklist_id)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "not_analyzed"
    assert get(world, checklist_id).json()["state"] == "none"
    assert count(world, TestRunModel) == 0


def test_a_target_outside_the_project_allowlist_is_refused_before_any_run(world):
    checklist_id = analyzed(world, rows=3)
    with world.factory.begin() as session:
        policy = session.scalar(select(ProjectExecutionPolicyModel))
        policy.allowed_origins = ["https://elsewhere.test"]
    response = post(world, checklist_id)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "target_origin_not_allowed"
    assert count(world, TestRunModel) == 0 and count(world, TestCaseModel) == 0


def test_a_reader_can_look_but_not_start_and_an_outsider_sees_nothing(world):
    checklist_id = analyzed(world, rows=3)
    world.principal = REVIEWER
    assert post(world, checklist_id).status_code == 404
    assert get(world, checklist_id).status_code == 200
    world.principal, world.tenant = OUTSIDER, OTHER_TENANT
    assert post(world, checklist_id).status_code == 404
    assert get(world, checklist_id).status_code == 404
    world.principal, world.tenant = UPLOADER, TENANT
    assert count(world, TestRunModel) == 0


def test_a_request_without_an_idempotency_key_is_refused(world):
    checklist_id = analyzed(world, rows=3)
    assert world.client.post(f"{BASE}/{checklist_id}/resolve").status_code == 422
    assert count(world, TestRunModel) == 0


def test_markers_in_item_content_label_never_reach_a_stored_source(world):
    marker = "ZQXMARK7731"
    checklist_id = analyzed(world, rows=3)
    with world.factory.begin() as session:
        for row in session.scalars(select(ChecklistRowModel)):
            row.item, row.content, row.label, row.area = marker, marker, marker, marker
    post(world, checklist_id)
    with world.factory() as session:
        cases = session.scalars(select(TestCaseModel))
        sources = [c.specification["playwright_test_source"] for c in cases]
    assert sources and all(marker not in text for text in sources)


# -- rows the page map has found (plan checklist-scan-first, phase 5) -----------------------------


def resolve_runs(world) -> list[TestRunModel]:
    """The find-the-elements runs only: the scan run of the same checklist is left out."""
    with world.factory() as session:
        resolving = {
            case.id for case in session.scalars(select(TestCaseModel))
            if case.specification.get("purpose") == PURPOSE}
        return [run for run in runs(world) if run.test_case_id in resolving]


def row_names(world) -> set[str]:
    return {name for run in resolve_runs(world) for name in names_in(world, run)}


def back_to_analyzed(world, checklist_id):
    with world.factory.begin() as session:
        session.get(ChecklistModel, checklist_id).state = "analyzed"


def test_the_find_run_holds_only_the_rows_the_map_has_not_found(world):
    checklist_id, numbers, _ = planned(world, chose(BUY), by_words)
    assert checklist_state(world, checklist_id)["state"] == "analyzed"
    body = post(world, checklist_id).json()
    assert body["state"] == "running" and len(resolve_runs(world)) == 2  # one batch x 2 viewports
    assert row_names(world) == {f"r{numbers[1]}@desktop", f"r{numbers[1]}@mobile"}
    with world.factory.begin() as session:  # the worker's answer for the one row it was given
        for run in resolve_runs(world):
            stored = session.get(TestRunModel, run.id)
            name = names_in(world, run)[0]
            stored.status, stored.result = "passed", {"runner_metadata": {"tests": [
                report(name, note(1, "button", "Mua ngay"))]}}
    done = get(world, checklist_id).json()
    assert (done["state"], done["checklist_state"]) == ("completed", "resolved")
    documents = resolve_documents(world, checklist_id)
    assert documents[numbers[0]]["desktop"]["source"] == "scan"  # not written over
    assert "source" not in documents[numbers[1]]["desktop"] and documents[numbers[1]][
        "desktop"]["count"] == 1


def test_a_result_of_a_run_never_replaces_the_document_of_the_map(world):
    checklist_id, numbers, _ = planned(world, chose(BUY), by_words)
    post(world, checklist_id)
    before = resolve_documents(world, checklist_id)[numbers[0]]
    with world.factory.begin() as session:
        for run in resolve_runs(world):
            stored = session.get(TestRunModel, run.id)
            tests = [report(f"r{n}@{view}", note(7, "p", "Khác"))  # even a record for that row
                     for n in numbers[:2] for view in ("desktop", "mobile")]
            stored.status, stored.result = "passed", {"runner_metadata": {"tests": tests}}
    get(world, checklist_id)
    assert resolve_documents(world, checklist_id)[numbers[0]] == before


def test_when_the_map_found_every_row_the_find_step_ends_at_once_and_makes_no_run(world):
    checklist_id, _, _ = planned(world, chose(BUY), chose(NAV, "text_present", text="x"))
    assert checklist_state(world, checklist_id)["state"] == "resolved"
    back_to_analyzed(world, checklist_id)  # as if the checklist had not been resolved yet
    body = post(world, checklist_id).json()
    assert (body["state"], body["checklist_state"], body["run_ids"]) == (
        "completed", "resolved", [])
    assert resolve_runs(world) == [] and count(world, TestRunModel) == 1  # only the scan run
    stored = checklist_state(world, checklist_id)
    assert stored["resolved_plan_hash"] == stored["plan_hash"]


def test_a_row_moved_away_from_the_map_goes_back_to_the_find_run(world):
    checklist_id, numbers, _ = planned(world, chose(BUY), chose(NAV, "text_present", text="x"))
    with world.factory.begin() as session:  # a plan that no longer says what the map says
        stored = session.scalars(select(ChecklistRowModel).where(
            ChecklistRowModel.row_no == numbers[0])).one()
        stored.plan = {**stored.plan, "target": {**stored.plan["target"], "name": "Khác"}}
    back_to_analyzed(world, checklist_id)
    assert post(world, checklist_id).json()["state"] == "running"
    assert row_names(world) == {f"r{numbers[0]}@desktop", f"r{numbers[0]}@mobile"}
    assert resolve_documents(world, checklist_id)[numbers[0]] is None  # the old one went
    assert resolve_documents(world, checklist_id)[numbers[1]]["desktop"]["source"] == "scan"
