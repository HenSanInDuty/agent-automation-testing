"""Phase 6: the approval gate, the scoring runs and the projected results (PostgreSQL fixture).

The worker is not involved: tests finish the runs by writing the report a worker would have
recorded. Several accounts act, so that each author group of the plan can be tried as reviewer:
`up-1` uploads, `cr-1` creates the checklist, `an-1` asks for the analysis, `ed-1` edits a row; none
of them may approve. `rv-1` (reviewer) approves; `run-1` (contributor) starts runs.
"""

import re
import threading
from uuid import UUID, uuid4

import pytest
from api.v1.dependencies.authorization import current_principal
from application.checklist_renderer import CHECK_RENDERERS
from application.runs import (
    MODEL_FREE_PURPOSES,
    RecordDeterministicResult,
    RequestFailureTriage,
    RequestRunReport,
)
from auto_at.contracts.checklist_analysis import RowPlan, TargetRef
from auto_at.contracts.execution import RunStatus
from auto_at.contracts.execution import TestExecutionResult as ExecutionResult
from checklist_workbook import home_workbook
from domain.authorization import Principal, Role
from fastapi import Request
from infrastructure.persistence.models import (
    ArtifactModel,
    AuditEventModel,
    ChecklistApprovalModel,
    ChecklistModel,
    ChecklistResultModel,
    OutboxEventModel,
    TestCaseModel,
    TestRunModel,
    VisualExplorationSessionModel,
)
from infrastructure.persistence.repositories import (
    SqlAlchemyAuditEventRepository,
    SqlAlchemyCatalogRepository,
    SqlAlchemyOutboxEventRepository,
    SqlAlchemyRunRepository,
)
from sqlalchemy import func, or_, select
from test_checklist_analysis_routes import (  # noqa: F401  (fixtures and helpers)
    BASE,
    ORIGIN,
    TENANT,
    Model,
    analyze,
    checklist_state,
    consume,
    count,
    edit,
    item,
    plans,
    renamed,
)
from test_checklist_analysis_routes import world as analysis_world  # noqa: F401
from test_checklist_resolve import finish_all, names_in, runs
from test_checklist_routes import COLUMN_MAP, OTHER_TENANT, OUTSIDER, VIEWER, account, multipart
from test_checklist_upload import quiet_alembic  # noqa: F401

pytest_plugins = ["vision_trace_fixtures"]

UP = account("up-1", Role.PROJECT_ADMIN)
CR = account("cr-1", Role.PROJECT_ADMIN)
AN = account("an-1", Role.PROJECT_ADMIN)
ED = account("ed-1", Role.PROJECT_ADMIN)
RV = account("rv-1", Role.REVIEWER)
RUNNER = account("run-1", Role.CONTRIBUTOR)
SERVICE = Principal("svc-1", {TENANT: frozenset({Role.SERVICE})}, {}, is_service=True)
SERVICE_REVIEWER = Principal("svc-2", {TENANT: frozenset({Role.REVIEWER})}, {}, is_service=True)
BY_SUBJECT = {p.subject: p for p in (UP, CR, AN, ED, RV, RUNNER)}


@pytest.fixture(autouse=True)
def carousel_has_no_renderer(monkeypatch):
    """These tests use `carousel_autoplay` as the kind that has no renderer (phase 5 and 6
    behaviour). Phase 10 registers it; the registry is emptied of it for the length of each test."""
    monkeypatch.delitem(CHECK_RENDERERS, "carousel_autoplay")

@pytest.fixture
def world(request):
    return request.getfixturevalue("analysis_world")


# -- setup ----------------------------------------------------------------------------------------

KINDS = [
    dict(check_kind="text_present", target=TargetRef(text="Mua ngay"), params={"text": "Mua ngay"}),
    dict(check_kind="cursor_on_hover", target=TargetRef(role="link", name="Logo"),
         params={"cursor": "pointer"}),
    dict(check_kind="carousel_autoplay", target=TargetRef(text="Slide"),
         params={"interval_ms": 3000}),
    dict(row_class="manual", manual_reason="design_comparison"),
    dict(row_class="agent", agent_task="Open the menu and read the labels"),
    dict(check_kind="viewport_visible", target=TargetRef(alt="Logo")),
]
# Positions in KINDS, named: the row numbers of a sheet are not 1..n.
TEXT, HOVER, CAROUSEL, MANUAL, AGENT, VISIBLE = range(6)


def mixed():
    """A model that gives the first six rows the six plans of KINDS, in row order."""
    order: dict[int, int] = {}

    def decide(row_no: int) -> RowPlan:
        index = order.setdefault(row_no, len(order)) % len(KINDS)
        fields = dict(row_no=row_no, row_class="check", confidence=0.9) | KINDS[index]
        return RowPlan(**fields)

    return Model(decide=decide)


def prepare(world, *, rows=6, model=None, counts=None, editor=None) -> str:
    """A checklist at `resolved`: each step done by its own account."""
    body, headers = multipart(world.project_id, home_workbook(check_rows=rows).data)
    world.principal = UP
    upload = world.client.post(f"{BASE}/uploads", content=body, headers=headers).json()
    world.principal = CR
    created = world.client.post(BASE, json={
        "upload_id": upload["upload_id"], "sheet_name": "Home", "column_map": COLUMN_MAP,
        "target_url": ORIGIN + "/"})
    assert created.status_code == 201, created.text
    checklist_id = created.json()["id"]
    world.principal = AN
    assert analyze(world, checklist_id).status_code == 202
    consume(world, model or mixed())
    if editor is not None:
        world.principal = ED
        first_row = sorted(plans(world, checklist_id))[0]
        assert edit(world, checklist_id, item(first_row)).status_code == 200
    resolve(world, checklist_id, counts or {})
    return checklist_id


def resolve(world, checklist_id, counts):
    world.principal = RUNNER
    response = world.client.post(f"{BASE}/{checklist_id}/resolve", headers={"Idempotency-Key": "r"})
    assert response.status_code == 202, response.text
    finish_all(world, counts)
    status = world.client.get(f"{BASE}/{checklist_id}/resolve").json()
    assert status["checklist_state"] == "resolved"


def rows_of(world, checklist_id) -> list[int]:
    return sorted(plans(world, checklist_id))


def digest(world, checklist_id) -> str:
    return checklist_state(world, checklist_id)["plan_hash"]


def decide(world, checklist_id, *, approved=True, plan_hash=None, who=RV, reason=None):
    world.principal = who
    return world.client.post(f"{BASE}/{checklist_id}/decision", json={
        "approved": approved, "plan_hash": plan_hash or digest(world, checklist_id),
        "reason": reason})


def approve(world, checklist_id):
    response = decide(world, checklist_id)
    assert response.status_code == 200, response.text
    return response.json()


def start(world, checklist_id, key="go", who=RUNNER, **body):
    world.principal = who
    return world.client.post(
        f"{BASE}/{checklist_id}/runs", json=body or None, headers={"Idempotency-Key": key})


def results(world, checklist_id, who=RV):
    world.principal = who
    return world.client.get(f"{BASE}/{checklist_id}/results")


def purpose_of(world, run) -> str | None:
    with world.factory() as session:
        return session.get(TestCaseModel, run.test_case_id).specification.get("purpose")


def score_runs(world) -> list[TestRunModel]:
    return [run for run in runs(world) if purpose_of(world, run) == "checklist_score"]


def state_in_db(world, checklist_id) -> str:
    with world.factory() as session:
        return session.get(ChecklistModel, UUID(checklist_id)).state


def report_of(name, outcome):
    """The report record a worker writes for a test, by outcome; None means no record."""
    asserted = {"type": "AUTOAT_ASSERTED", "description": "x"}
    shapes = {
        "pass": dict(status="passed", annotations=[asserted]),
        "bare": dict(status="passed", annotations=[]),
        "flaky": dict(status="passed", annotations=[asserted], flaky=True),
        "fail": dict(status="failed", error_message="AUTOAT_ASSERT expect failed"),
        "unresolved": dict(status="failed", error_message="Error: AUTOAT_TARGET_UNRESOLVED"),
        "timeout": dict(status="timedOut", error_message="Test timeout of 8000ms exceeded."),
        "skipped": dict(status="skipped"),
    }
    if outcome == "missing":
        return None
    return {"title": name, "flaky": False, "error_message": None, "annotations": [],
            "attachments": [{"name": "screenshot", "kind": f"kind-{name}"}]} | shapes[outcome]


def finish_score(world, outcome):
    """Write each unfinished scoring run's report; `outcome(name)` picks the shape of each test."""
    for run in score_runs(world):
        with world.factory() as session:
            if session.get(TestRunModel, run.id).status not in {"queued", "running"}:
                continue
        tests = [r for r in (report_of(n, outcome(n)) for n in names_in(world, run)) if r]
        with world.factory.begin() as session:
            stored = session.get(TestRunModel, run.id)
            stored.status = "failed" if any(t["status"] != "passed" for t in tests) else "passed"
            stored.result = {"runner_metadata": {"tests": tests, "tests_truncated": False}}


def cell(body, row_no, viewport):
    return next(r for r in body["rows"] if r["row_no"] == row_no)["cells"][viewport]


def non_resolve_runs(world) -> int:
    with world.factory() as session:
        return session.scalar(
            select(func.count()).select_from(TestRunModel)
            .join(TestCaseModel, TestCaseModel.id == TestRunModel.test_case_id)
            .where(TestCaseModel.specification["purpose"].as_string() != "checklist_resolve")
        ) or 0


# -- acceptance 3: nothing is scored before an approval -----------------------------------------


def test_before_an_approval_no_scoring_run_session_or_result_exists(world):
    checklist_id = prepare(world)
    assert len(runs(world)) > 0  # resolve runs exist: the counters below can tell them apart
    response = start(world, checklist_id)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "plan_changed"
    assert results(world, checklist_id).json()["detail"]["code"] == "no_results"
    assert non_resolve_runs(world) == 0
    assert count(world, ChecklistResultModel) == 0
    assert count(world, VisualExplorationSessionModel) == 0
    assert count(world, ChecklistApprovalModel) == 0


def test_a_rejection_does_not_open_the_gate(world):
    checklist_id = prepare(world)
    assert decide(world, checklist_id, approved=False, reason="no").status_code == 200
    assert start(world, checklist_id).status_code == 409
    assert non_resolve_runs(world) == 0 and count(world, ChecklistResultModel) == 0
    assert state_in_db(world, checklist_id) == "resolved"


# -- the decision ---------------------------------------------------------------------------------


def require_second_person(world, on=True):
    world.settings = world.settings.model_copy(update={"checklist_require_second_approver": on})


def test_nobody_who_made_the_plan_may_approve_it(world):
    require_second_person(world)
    checklist_id = prepare(world, editor=True)
    for author in (UP, CR, AN, ED):
        response = decide(world, checklist_id, who=author)
        assert (response.status_code, response.json()["detail"]["code"]) == (
            409, "reviewer_is_author"), author.subject
        assert decide(world, checklist_id, approved=False, who=author).status_code == 409
    assert count(world, ChecklistApprovalModel) == 0
    # The flag the page reads agrees with the refusal above, account by account.
    for author in (UP, CR, AN, ED):
        assert viewer_of(world, checklist_id, author)["is_author"] is True, author.subject
    assert viewer_of(world, checklist_id, RV) == {
        "is_author": False, "can_edit": False, "can_decide": True, "can_run": False,
        "second_person_required": True}
    assert viewer_of(world, checklist_id, CR) == {
        "is_author": True, "can_edit": True, "can_decide": True, "can_run": True,
        "second_person_required": True}
    assert decide(world, checklist_id).status_code == 200


# -- D16: the setting is off by default, an author may approve --------------------------------


def test_an_author_approves_their_own_plan_when_a_second_person_is_not_required(world):
    checklist_id = prepare(world, editor=True)
    for author in (CR, ED, UP):  # creator, row editor, uploader (AN requested the analysis)
        assert viewer_of(world, checklist_id, author)["is_author"] is True, author.subject
        assert viewer_of(world, checklist_id, author)["can_decide"] is True, author.subject
    stored = decide(world, checklist_id, who=ED)
    assert stored.status_code == 200, stored.text
    assert stored.json()["approved"] is True
    assert count(world, ChecklistApprovalModel) == 1
    with world.factory() as session:
        assert session.scalars(select(ChecklistApprovalModel.decided_by)).all() == [ED.subject]
    assert state_in_db(world, checklist_id) == "approved"
    # A second request with the same hash replays the stored decision for any author.
    again = decide(world, checklist_id, who=CR)
    assert again.status_code == 200 and count(world, ChecklistApprovalModel) == 1


def test_the_creator_and_the_requester_may_reject_their_own_plan_by_default(world):
    checklist_id = prepare(world)
    for author in (CR, AN):
        assert decide(world, checklist_id, approved=False, who=author,
                      reason="no").status_code == 200, author.subject
    assert start(world, checklist_id).status_code == 409


def test_a_stale_hash_is_still_refused_for_an_author_by_default(world):
    checklist_id = prepare(world)
    refused = decide(world, checklist_id, who=CR, plan_hash="0" * 64)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "plan_changed")
    assert count(world, ChecklistApprovalModel) == 0


def test_a_role_that_may_not_approve_is_still_refused_by_default(world):
    checklist_id = prepare(world)
    current = digest(world, checklist_id)
    for who in (RUNNER, VIEWER, SERVICE_REVIEWER):
        assert decide(world, checklist_id, who=who, plan_hash=current).status_code == 404
    assert count(world, ChecklistApprovalModel) == 0


def test_the_viewer_block_and_the_list_carry_the_mode_off_and_on(world):
    checklist_id = prepare(world)
    for required in (False, True):
        require_second_person(world, required)
        assert viewer_of(world, checklist_id, CR) == {
            "is_author": True, "can_edit": True, "can_decide": True, "can_run": True,
            "second_person_required": required}
        answer = world.client.get(BASE, params={"project_id": str(world.project_id)}).json()
        assert answer["second_person_required"] is required and answer["total"] == 1


def viewer_of(world, checklist_id, who) -> dict:
    world.principal = who
    response = world.client.get(f"{BASE}/{checklist_id}")
    assert response.status_code == 200, response.text
    return response.json()["viewer"]


def test_can_run_needs_submit_generation_only_when_the_plan_has_an_agent_row(world):
    with_agent = prepare(world)  # six rows: KINDS has one agent row
    assert viewer_of(world, with_agent, SERVICE)["can_run"] is False
    assert viewer_of(world, with_agent, RUNNER)["can_run"] is True


def test_can_run_is_true_for_a_service_when_the_plan_has_no_agent_row(world):
    without_agent = prepare(world, rows=4)  # text, hover, carousel, manual
    assert viewer_of(world, without_agent, SERVICE)["can_run"] is True
    assert viewer_of(world, without_agent, SERVICE)["can_decide"] is False


def test_without_decide_permission_or_as_a_service_or_outsider_the_answer_is_404(world):
    checklist_id = prepare(world)
    current = digest(world, checklist_id)
    for who in (RUNNER, VIEWER, SERVICE_REVIEWER):
        assert viewer_of(world, checklist_id, who)["can_decide"] is False, who.subject
        assert decide(world, checklist_id, who=who, plan_hash=current).status_code == 404, (
            who.subject)
    world.tenant = OTHER_TENANT
    assert decide(world, checklist_id, who=OUTSIDER, plan_hash=current).status_code == 404
    world.tenant = TENANT
    assert count(world, ChecklistApprovalModel) == 0
    assert state_in_db(world, checklist_id) == "resolved"


def test_an_old_plan_hash_is_refused_and_so_is_a_plan_edited_after_the_resolve(world):
    checklist_id = prepare(world)
    old = digest(world, checklist_id)
    wrong = decide(world, checklist_id, plan_hash="0" * 64)
    assert wrong.json()["detail"]["code"] == "plan_changed"
    world.principal = ED
    assert edit(world, checklist_id, item(rows_of(world, checklist_id)[0])).status_code == 200
    stale = decide(world, checklist_id, plan_hash=old)
    assert (stale.status_code, stale.json()["detail"]["code"]) == (409, "plan_changed")
    unresolved = decide(world, checklist_id)  # the new hash, but the runs read the old plan
    assert (unresolved.status_code, unresolved.json()["detail"]["code"]) == (409, "resolve_stale")
    assert count(world, ChecklistApprovalModel) == 0


def test_a_check_row_that_matched_zero_or_two_elements_blocks_with_its_row_number(world):
    rows = [row.row_no for row in home_workbook(check_rows=6).expected]
    # the text row matched nothing on desktop, the last row two elements on mobile
    checklist_id = prepare(world, counts={
        f"r{rows[TEXT]}@desktop": 0, f"r{rows[VISIBLE]}@mobile": 2})
    response = decide(world, checklist_id)
    detail = response.json()["detail"]
    assert response.status_code == 409 and detail["code"] == "unresolved_rows"
    assert detail["row_nos"] == sorted([rows[TEXT], rows[VISIBLE]])  # not the carousel, hover...
    assert count(world, ChecklistApprovalModel, ChecklistApprovalModel.checklist_id
                 == UUID(checklist_id)) == 0


def test_a_row_kind_without_a_renderer_does_not_block_and_becomes_manual(world):
    checklist_id = prepare(world)
    approve(world, checklist_id)
    assert start(world, checklist_id).status_code == 202
    body = results(world, checklist_id).json()
    carousel = rows_of(world, checklist_id)[CAROUSEL]
    assert {cell(body, carousel, v)["status"] for v in ("desktop", "mobile")} == {"manual"}
    assert cell(body, carousel, "desktop")["detail"]["code"] == "kind_not_supported"


def test_an_approval_moves_to_approved_is_audited_and_is_returned_again_not_repeated(world):
    checklist_id = prepare(world)
    first = approve(world, checklist_id)
    assert first["approved"] is True and first["decided_by"] == "rv-1" and not first["replayed"]
    assert state_in_db(world, checklist_id) == "approved"
    second = approve(world, checklist_id)
    assert second["id"] == first["id"] and second["replayed"] is True
    assert count(world, ChecklistApprovalModel) == 1
    with world.factory() as session:
        actions = list(session.scalars(select(AuditEventModel.action)))
    assert actions.count("checklist.approved") == 1
    assert count(world, ChecklistResultModel) == 0 and non_resolve_runs(world) == 0


def test_a_rejected_plan_can_be_approved_later_and_an_approved_one_cannot_be_rejected(world):
    checklist_id = prepare(world)
    assert decide(world, checklist_id, approved=False, reason="look again").status_code == 200
    assert decide(world, checklist_id, approved=False).status_code == 200  # rejections repeat
    assert decide(world, checklist_id).status_code == 200
    late = decide(world, checklist_id, approved=False)
    assert (late.status_code, late.json()["detail"]["code"]) == (409, "invalid_transition")
    with world.factory() as session:
        decisions = list(session.scalars(
            select(ChecklistApprovalModel.approved).order_by(ChecklistApprovalModel.created_at)))
        actions = list(session.scalars(select(AuditEventModel.action)))
    assert decisions == [False, False, True]
    assert actions.count("checklist.rejected") == 2


def test_editing_after_the_approval_closes_the_gate_until_resolved_and_approved_again(world):
    checklist_id = prepare(world)
    approve(world, checklist_id)
    world.principal = ED
    assert edit(world, checklist_id, item(rows_of(world, checklist_id)[0])).status_code == 200
    assert state_in_db(world, checklist_id) == "analyzed"
    stale = start(world, checklist_id)
    assert (stale.status_code, stale.json()["detail"]["code"]) == (409, "plan_changed")
    assert non_resolve_runs(world) == 0 and count(world, ChecklistResultModel) == 0
    assert count(world, ChecklistApprovalModel) == 1  # the old decision stays, tied to its hash
    resolve(world, checklist_id, {})
    approve(world, checklist_id)
    assert start(world, checklist_id, key="again").status_code == 202


def test_editing_away_and_back_to_the_approved_plan_reopens_the_gate(world):
    """F-1: replaying the old decision after an undo left the state at `resolved` for good."""
    checklist_id = prepare(world)
    first = approve(world, checklist_id)
    row_no = rows_of(world, checklist_id)[0]
    original = plans(world, checklist_id)[row_no]
    world.principal = ED
    assert edit(world, checklist_id, item(row_no)).status_code == 200
    assert digest(world, checklist_id) != first["plan_hash"]
    assert edit(world, checklist_id, {"row_no": row_no, "plan": original}).status_code == 200
    assert digest(world, checklist_id) == first["plan_hash"]
    assert state_in_db(world, checklist_id) == "analyzed"
    assert start(world, checklist_id).status_code == 409
    world.principal = RUNNER
    again = world.client.post(f"{BASE}/{checklist_id}/resolve", headers={"Idempotency-Key": "r2"})
    assert again.status_code == 202, again.text
    assert state_in_db(world, checklist_id) == "resolved"
    replay = approve(world, checklist_id)
    assert replay["id"] == first["id"] and replay["replayed"] is True
    assert state_in_db(world, checklist_id) == "approved"
    assert count(world, ChecklistApprovalModel) == 1  # the decision stays immutable
    assert start(world, checklist_id, key="back").status_code == 202
    require_second_person(world)
    assert decide(world, checklist_id, who=ED).status_code == 409  # the author still cannot approve


def test_an_edit_racing_a_decision_never_leaves_an_approval_for_the_new_plan(world):
    checklist_id = prepare(world)
    old = digest(world, checklist_id)
    row_no = rows_of(world, checklist_id)[0]
    from main import app

    def by_header(request: Request) -> Principal:
        return BY_SUBJECT[request.headers["x-as"]]

    app.dependency_overrides[current_principal] = by_header
    answers: dict[str, int] = {}

    def do_decide():
        answers["decision"] = world.client.post(
            f"{BASE}/{checklist_id}/decision", headers={"x-as": "rv-1"},
            json={"approved": True, "plan_hash": old}).status_code

    def do_edit():
        answers["edit"] = world.client.put(
            f"{BASE}/{checklist_id}/rows", headers={"x-as": "ed-1"},
            json={"rows": [item(row_no)]}).status_code

    threads = [threading.Thread(target=do_decide), threading.Thread(target=do_edit)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    app.dependency_overrides[current_principal] = lambda: world.principal
    world.principal = RUNNER
    new = digest(world, checklist_id)
    assert new != old and answers["edit"] == 200
    assert answers["decision"] in (200, 409)  # either it won (old plan) or lost with 409
    with world.factory() as session:
        hashes = set(session.scalars(select(ChecklistApprovalModel.plan_hash)))
    assert new not in hashes  # no approval is ever tied to the plan nobody reviewed
    assert start(world, checklist_id).status_code == 409
    assert non_resolve_runs(world) == 0 and count(world, ChecklistResultModel) == 0


# -- running ----------------------------------------------------------------------------------


def started(world, **kwargs):
    checklist_id = prepare(world, **kwargs)
    approval = approve(world, checklist_id)
    response = start(world, checklist_id)
    assert response.status_code == 202, response.text
    return checklist_id, approval, response.json()


def test_a_start_creates_one_marked_run_per_batch_and_viewport_and_records_every_cell(world):
    checklist_id, approval, body = started(world)
    score = score_runs(world)
    assert len(score) == len(body["run_ids"]) == body["batches_created"] == 2  # desktop + mobile
    assert state_in_db(world, checklist_id) == "running"
    approval8 = approval["id"][:8]
    with world.factory() as session:
        cases = {c.id: c for c in session.scalars(select(TestCaseModel)) if c.specification[
            "purpose"] == "checklist_score"}
        run = session.get(TestRunModel, score[0].id)
        policy = run.request["artifact_policy"]
        origins = run.request["runner_config"]["allowed_origins"]
        keys = set(session.scalars(select(OutboxEventModel.idempotency_key)))
    pattern = re.compile(rf"^checklist-{checklist_id}-score-{approval8}-\d+-(desktop|mobile)-1$")
    assert cases and all(pattern.match(case_id) for case_id in cases)
    expected_keys = {f"checklist-run:{approval['id']}:1-{v}:1" for v in ("desktop", "mobile")}
    assert expected_keys <= keys
    assert (policy["trace_on_success"], policy["video_on_success"],
            policy["screenshot_on_success"]) == (False, False, True)
    assert origins == [ORIGIN]
    sources = [c.specification["playwright_test_source"] for c in cases.values()]
    assert all("AUTOAT_ASSERTED" in text for text in sources)

    rows = rows_of(world, checklist_id)
    body = results(world, checklist_id).json()
    assert (body["checklist_state"], body["runs_total"], body["runs_done"]) == ("running", 2, 0)
    text, hover, carousel, manual, agent, visible = (rows[i] for i in range(6))
    statuses = {
        row_no: tuple(cell(body, row_no, v)["status"] for v in ("desktop", "mobile"))
        for row_no in rows
    }
    assert statuses == {
        text: ("not_run", "not_run"), hover: ("not_run", "na"),
        carousel: ("manual", "manual"), manual: ("manual", "manual"),
        agent: ("not_run", "manual"), visible: ("not_run", "not_run"),
    }
    assert cell(body, agent, "desktop")["detail"]["code"] == "agent_rows_not_enabled"
    assert cell(body, agent, "desktop")["run_id"] is None
    assert cell(body, text, "desktop")["test_name"] == f"r{text}@desktop"
    assert cell(body, text, "desktop")["detail"]["renderer_version"]
    assert body["counts"] == {"not_run": 6, "na": 1, "manual": 5}


def test_the_same_key_again_creates_nothing_and_another_key_while_running_is_refused(world):
    checklist_id, _, first = started(world)
    again = start(world, checklist_id)  # the same key
    assert again.status_code == 202 and again.json()["replayed"] is True
    assert again.json()["run_ids"] == sorted(first["run_ids"])
    assert len(score_runs(world)) == 2
    other = start(world, checklist_id, key="another")
    assert (other.status_code, other.json()["detail"]["code"]) == (409, "checklist_running")
    assert len(score_runs(world)) == 2 and count(world, ChecklistResultModel) == 12


def test_editing_a_row_while_the_checklist_runs_is_refused(world):
    checklist_id, _, _ = started(world)
    world.principal = ED
    response = edit(world, checklist_id, item(rows_of(world, checklist_id)[0]))
    assert (response.status_code, response.json()["detail"]["code"]) == (409, "checklist_running")


def test_starting_needs_create_run_and_submit_generation_when_an_agent_row_exists(world):
    checklist_id = prepare(world)  # has an agent row
    approve(world, checklist_id)
    assert start(world, checklist_id, who=RV).status_code == 404  # reads and decides only
    assert start(world, checklist_id, who=SERVICE).status_code == 404  # CREATE_RUN, no SUBMIT
    assert non_resolve_runs(world) == 0 and count(world, ChecklistResultModel) == 0
    assert start(world, checklist_id, who=RUNNER).status_code == 202


def test_a_plan_without_agent_rows_can_be_started_by_create_run_alone(world):
    checklist_id = prepare(world, model=Model())  # every row is a text_present check
    approve(world, checklist_id)
    assert start(world, checklist_id, who=SERVICE).status_code == 202


def test_a_target_outside_the_project_allowlist_cannot_be_started(world):
    from infrastructure.persistence.models import ProjectExecutionPolicyModel

    checklist_id = prepare(world, model=Model())
    approve(world, checklist_id)
    with world.factory.begin() as session:
        session.scalar(select(ProjectExecutionPolicyModel)).allowed_origins = ["https://x.test"]
    response = start(world, checklist_id)
    assert (response.status_code, response.json()["detail"]["code"]) == (
        409, "target_origin_not_allowed")
    assert non_resolve_runs(world) == 0 and count(world, ChecklistResultModel) == 0


# -- results ------------------------------------------------------------------------------------


def outcomes(table):
    return lambda name: table.get(name, "pass")


def test_each_test_becomes_the_cell_its_report_says_and_pass_and_fail_always_name_their_run(world):
    checklist_id, _, _ = started(world)
    rows = rows_of(world, checklist_id)
    text, hover, visible = rows[TEXT], rows[HOVER], rows[VISIBLE]
    finish_score(world, outcomes({
        f"r{text}@mobile": "fail", f"r{hover}@desktop": "timeout",
        f"r{visible}@desktop": "missing", f"r{visible}@mobile": "flaky",
    }))
    with world.factory.begin() as session:  # a screenshot for one passing test
        run = next(r for r in score_runs(world) if f"r{text}@desktop" in names_in(world, r))
        artifact = ArtifactModel(
            id=uuid4(), tenant_id=TENANT, run_id=run.id, kind=f"kind-r{text}@desktop",
            uri="s3://b/run/shot.png", checksum="c", size=1,
            content_type="application/octet-stream")
        session.add(artifact)
        other = ArtifactModel(
            id=uuid4(), tenant_id=TENANT, run_id=run.id, kind=f"kind-r{text}@desktop",
            uri="s3://b/run/trace.zip", checksum="c", size=1, content_type="application/zip")
        session.add(other)
    body = results(world, checklist_id).json()
    assert (cell(body, text, "desktop")["status"], cell(body, text, "mobile")["status"]) == (
        "pass", "fail")
    assert cell(body, text, "desktop")["artifact_id"] == str(artifact.id)  # the .png, not the zip
    assert cell(body, text, "mobile")["artifact_id"] is None
    assert cell(body, text, "mobile")["detail"]["message"].startswith("AUTOAT_ASSERT")
    assert (cell(body, hover, "desktop")["status"], cell(body, hover, "desktop")["detail"]["code"]
            ) == ("error", "test_timedOut")
    assert cell(body, hover, "mobile")["status"] == "na"
    assert cell(body, visible, "desktop")["detail"]["code"] == "test_missing"
    assert cell(body, visible, "mobile")["detail"]["code"] == "flaky"
    assert body["runs_total"] == body["runs_done"] == 2
    assert body["checklist_state"] == "done" and state_in_db(world, checklist_id) == "done"
    assert body["plan_current"] is True
    with world.factory() as session:
        broken = session.scalar(select(func.count()).select_from(ChecklistResultModel).where(
            ChecklistResultModel.status.in_(["pass", "fail"]),
            or_(ChecklistResultModel.run_id.is_(None), ChecklistResultModel.test_name.is_(None))))
    assert broken == 0
    for row in body["rows"]:
        for viewport, one in row["cells"].items():
            if one["status"] in ("pass", "fail"):
                assert one["run_id"] and one["test_name"] == f"r{row['row_no']}@{viewport}"


def test_a_passed_test_without_the_annotation_is_never_a_pass(world):
    checklist_id, _, _ = started(world)
    text = rows_of(world, checklist_id)[TEXT]
    finish_score(world, outcomes({f"r{text}@desktop": "bare", f"r{text}@mobile": "unresolved"}))
    body = results(world, checklist_id).json()
    assert cell(body, text, "desktop")["detail"]["code"] == "assertion_not_confirmed"
    assert cell(body, text, "desktop")["status"] == "error"
    assert cell(body, text, "mobile")["detail"]["code"] == "target_unresolved"
    assert cell(body, text, "mobile")["status"] == "error"


def test_a_run_that_errored_a_run_without_tests_and_a_late_run_error_the_whole_batch(world):
    checklist_id, _, _ = started(world)
    desktop, mobile = score_runs(world)
    if "@mobile" in names_in(world, desktop)[0]:
        desktop, mobile = mobile, desktop
    with world.factory.begin() as session:
        session.get(TestRunModel, desktop.id).status = "errored"
        stored = session.get(TestRunModel, mobile.id)
        stored.status, stored.result = "passed", {"runner_metadata": {}}
    body = results(world, checklist_id).json()
    for row in body["rows"]:
        for viewport, one in row["cells"].items():
            if one["run_id"] and viewport == "desktop":
                assert (one["status"], one["detail"]["code"]) == ("error", "run_errored")
            elif one["run_id"]:
                assert (one["status"], one["detail"]["code"]) == ("error", "tests_missing")
    assert body["checklist_state"] == "done"


def test_a_run_past_its_deadline_without_a_result_errors_its_cells(world):
    checklist_id, _, _ = started(world)
    assert results(world, checklist_id).json()["counts"].get("error") is None
    from datetime import UTC, datetime, timedelta
    with world.factory.begin() as session:
        for run in score_runs(world):
            session.get(TestRunModel, run.id).created_at = datetime.now(UTC) - timedelta(hours=3)
    body = results(world, checklist_id).json()
    codes = {
        one["detail"]["code"] for row in body["rows"] for one in row["cells"].values()
        if one["run_id"]
    }
    assert codes == {"run_timeout"} and body["checklist_state"] == "done"


def test_a_checklist_closed_past_its_deadline_cancels_the_runs_still_queued(world):
    """F-2: an overdue checklist must not keep sending requests to the target."""
    from datetime import UTC, datetime, timedelta
    checklist_id, _, _ = started(world)
    old = datetime.now(UTC) - timedelta(hours=3)
    with world.factory.begin() as session:
        scored = score_runs(world)
        for run in scored:
            session.get(TestRunModel, run.id).created_at = old
        running = scored[0].id
        session.get(TestRunModel, running).status = "running"  # started: the worker's cap applies
    body = results(world, checklist_id).json()
    assert body["checklist_state"] == "done"
    with world.factory() as session:
        states = {run.id: run.status for run in score_runs(world)}
        events = list(session.scalars(
            select(OutboxEventModel.payload).where(
                OutboxEventModel.event_type == "test.run.cancelled.v1")))
    assert states[running] == "running"
    assert {s for run_id, s in states.items() if run_id != running} == {"cancelled"}
    assert {e["run_id"] for e in events} == {str(r) for r in states if r != running}
    assert results(world, checklist_id).json()["counts"] == body["counts"]  # reading again: no-op
    with world.factory() as session:
        again = session.scalar(
            select(func.count()).select_from(OutboxEventModel).where(
                OutboxEventModel.event_type == "test.run.cancelled.v1"))
    assert again == len(events)


def test_reading_twice_or_in_parallel_changes_nothing_and_never_duplicates_a_cell(world):
    checklist_id, _, _ = started(world)
    text = rows_of(world, checklist_id)[TEXT]
    finish_score(world, outcomes({f"r{text}@mobile": "fail"}))
    first = results(world, checklist_id).json()
    assert results(world, checklist_id).json() == first
    cells_before = count(world, ChecklistResultModel)
    bodies: list[dict] = []

    def read():
        bodies.append(world.client.get(f"{BASE}/{checklist_id}/results").json())

    threads = [threading.Thread(target=read) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert len(bodies) == 4 and all(body == first for body in bodies)
    assert count(world, ChecklistResultModel) == cells_before
    assert cell(first, text, "desktop")["status"] == "pass"  # no pass was changed by re-reading


def test_a_viewer_can_read_the_results_and_an_outsider_cannot(world):
    checklist_id, _, _ = started(world)
    assert results(world, checklist_id, who=VIEWER).status_code == 200
    world.tenant = OTHER_TENANT
    assert results(world, checklist_id, who=OUTSIDER).status_code == 404
    world.tenant = TENANT


def test_the_results_of_an_edited_plan_stay_with_their_approval_and_say_so(world):
    checklist_id, approval, _ = started(world)
    finish_score(world, outcomes({}))
    assert results(world, checklist_id).json()["checklist_state"] == "done"
    world.principal = ED
    assert edit(world, checklist_id, item(rows_of(world, checklist_id)[0])).status_code == 200
    body = results(world, checklist_id).json()
    assert body["approval_id"] == approval["id"] and body["plan_current"] is False
    assert body["checklist_state"] == "analyzed"  # the edit moved it back; reading does not move it


# -- running again ------------------------------------------------------------------------------


def test_only_the_batches_with_an_error_run_again_and_their_cells_start_over(world):
    checklist_id, approval, _ = started(world)
    text = rows_of(world, checklist_id)[TEXT]
    finish_score(world, outcomes({f"r{text}@desktop": "timeout"}))
    first = results(world, checklist_id).json()
    mobile_run = cell(first, text, "mobile")["run_id"]
    assert first["checklist_state"] == "done"
    response = start(world, checklist_id, key="retry", only_failed_batches=True)
    assert response.status_code == 202 and response.json()["batches_created"] == 1
    assert len(score_runs(world)) == 3
    with world.factory() as session:
        ids = set(session.scalars(select(TestCaseModel.id)))
    assert any(i.endswith("-1-desktop-2") for i in ids)
    assert not any(i.endswith("-mobile-2") for i in ids)
    body = results(world, checklist_id).json()
    assert body["checklist_state"] == "running"
    assert cell(body, text, "desktop")["status"] == "not_run"
    assert cell(body, text, "desktop")["run_id"] != cell(first, text, "desktop")["run_id"]
    assert cell(body, text, "mobile") == cell(first, text, "mobile")  # untouched, same run
    assert cell(body, text, "mobile")["run_id"] == mobile_run
    finish_score(world, outcomes({}))
    assert results(world, checklist_id).json()["checklist_state"] == "done"
    nothing = start(world, checklist_id, key="retry-2", only_failed_batches=True)
    assert (nothing.status_code, nothing.json()["detail"]["code"]) == (409, "no_failed_batches")
    full = start(world, checklist_id, key="full")  # a whole new pass, attempt 2 of every batch
    assert full.status_code == 202 and full.json()["batches_created"] == 2
    assert count(world, ChecklistApprovalModel) == 1
    cells = count(world, ChecklistResultModel)
    assert cells == 12  # the same cells, reset, not new ones


# -- triage and report (step 3: the exemption belongs to the scoring purpose) ------------------


def test_a_failed_scoring_run_queues_no_triage_or_report_and_a_plain_one_would(world):
    checklist_id, _, _ = started(world)
    run = score_runs(world)[0]
    assert purpose_of(world, run) in MODEL_FREE_PURPOSES
    with world.factory.begin() as session:
        result = ExecutionResult(
            run_id=run.id, correlation_id=run.correlation_id, status=RunStatus.FAILED,
            started_at="2026-11-29T00:00:00Z", completed_at="2026-11-29T00:00:01Z",
            summary="Done.")
        RecordDeterministicResult(SqlAlchemyRunRepository(session)).execute(TENANT, result)
    before = count(world, OutboxEventModel)

    def ask():
        with world.factory.begin() as session:
            domain_run = SqlAlchemyRunRepository(session).get(TENANT, run.id)
            args = (
                SqlAlchemyOutboxEventRepository(session), SqlAlchemyAuditEventRepository(session)
            )
            catalog = SqlAlchemyCatalogRepository(session)
            RequestFailureTriage(*args, test_cases=catalog).execute(domain_run)
            RequestRunReport(*args, test_cases=catalog).execute(domain_run)

    ask()
    assert count(world, OutboxEventModel) == before
    with world.factory.begin() as session:  # the same run under a plain test case
        session.get(TestCaseModel, run.test_case_id).specification = {}
    ask()
    assert count(world, OutboxEventModel) == before + 2


# -- accepting unresolved rows, and the stored plan (r2) -----------------------------------------


def unresolved_setup(world):
    """A resolved checklist whose text row matched nothing and visible row matched two (mobile)."""
    rows = [row.row_no for row in home_workbook(check_rows=6).expected]
    checklist_id = prepare(world, counts={
        f"r{rows[TEXT]}@desktop": 0, f"r{rows[VISIBLE]}@mobile": 2})
    return checklist_id, rows[TEXT], rows[VISIBLE]


def approval_of(world) -> ChecklistApprovalModel:
    with world.factory() as session:
        return session.scalar(
            select(ChecklistApprovalModel).where(ChecklistApprovalModel.approved.is_(True)))


def decide_accepting(world, checklist_id, accept, **kwargs):
    world.principal = RV
    return world.client.post(f"{BASE}/{checklist_id}/decision", json={
        "approved": True, "plan_hash": digest(world, checklist_id),
        "accept_unresolved": accept, **kwargs})


def test_a_listed_unresolved_row_is_approved_runs_and_ends_as_an_error(world):
    checklist_id, text, visible = unresolved_setup(world)
    partial = decide_accepting(world, checklist_id, [text])
    assert partial.status_code == 409
    assert partial.json()["detail"] == {"code": "unresolved_rows", "row_nos": [visible]}
    assert count(world, ChecklistApprovalModel) == 0
    response = decide_accepting(world, checklist_id, [visible, text, text])
    assert response.status_code == 200, response.text
    assert approval_of(world).plan_snapshot["accept_unresolved"] == sorted([text, visible])
    with world.factory() as session:
        actions = list(session.scalars(select(AuditEventModel.action)))
    assert any(a.startswith("checklist.approved:accept_unresolved=2:") for a in actions)
    assert start(world, checklist_id).status_code == 202
    finish_score(world, outcomes({
        f"r{text}@desktop": "unresolved", f"r{visible}@mobile": "unresolved"}))
    body = results(world, checklist_id).json()
    for row_no, viewport in ((text, "desktop"), (visible, "mobile")):
        one = cell(body, row_no, viewport)
        assert (one["status"], one["detail"]["code"]) == ("error", "target_unresolved")
    assert cell(body, text, "mobile")["status"] == "pass"  # only the unresolved cell is affected


def test_a_listed_row_that_is_not_unresolved_is_refused_with_422(world):
    checklist_id, text, visible = unresolved_setup(world)
    rows = rows_of(world, checklist_id)
    for accept in ([text, visible, rows[HOVER]], [999999], [rows[CAROUSEL]]):
        response = decide_accepting(world, checklist_id, accept)
        assert response.status_code == 422, accept
        assert response.json()["detail"]["code"] == "accept_unresolved_invalid"
    assert decide_accepting(world, checklist_id, [0]).status_code == 422  # not a row number
    reject = decide_accepting(world, checklist_id, [text], approved=False)
    assert reject.status_code == 422
    assert count(world, ChecklistApprovalModel) == 0


def test_a_clean_plan_with_a_list_is_refused_because_the_row_is_not_unresolved(world):
    checklist_id = prepare(world)
    response = decide_accepting(world, checklist_id, [rows_of(world, checklist_id)[TEXT]])
    assert response.status_code == 422 and count(world, ChecklistApprovalModel) == 0


def test_the_approval_keeps_a_snapshot_that_renders_the_same_specs_without_the_model(world):
    from application.checklist_renderer import RenderRow, render_checklist

    checklist_id = prepare(world)
    approve(world, checklist_id)
    snapshot = approval_of(world).plan_snapshot
    assert set(snapshot) == {
        "plan_hash", "target_url", "column_map", "renderer_version", "rows", "analysis",
        "git_sha", "git_sha_missing_reason", "accept_unresolved"}
    assert snapshot["plan_hash"] == digest(world, checklist_id)
    assert snapshot["target_url"] == ORIGIN + "/" and snapshot["column_map"] == COLUMN_MAP
    assert snapshot["accept_unresolved"] == []
    assert len(snapshot["rows"]) == 6 and all(r["plan"] and "area" in r for r in snapshot["rows"])
    assert snapshot["analysis"] == {
        "provider": "claude_cli", "model": "claude-opus-5-5", "prompt_version": snapshot[
            "analysis"]["prompt_version"]} and snapshot["analysis"]["prompt_version"]
    assert snapshot["git_sha"] is None and "GIT_SHA" in snapshot["git_sha_missing_reason"]
    assert start(world, checklist_id).status_code == 202
    with world.factory() as session:
        stored = {
            c.specification["playwright_test_source"]
            for c in session.scalars(select(TestCaseModel))
            if c.specification["purpose"] == "checklist_score"}
    again = render_checklist(
        [RenderRow(r["row_no"], r["area"], RowPlan.model_validate(r["plan"]))
         for r in snapshot["rows"]],
        snapshot["target_url"], "score")
    assert {batch.source for batch in again.batches} == stored and len(stored) == 2


def test_a_rejection_stores_no_snapshot_and_the_git_sha_comes_from_settings(world):
    checklist_id = prepare(world)
    world.settings.git_sha = "abc1234"
    assert decide(world, checklist_id, approved=False).status_code == 200
    with world.factory() as session:
        assert session.scalar(select(ChecklistApprovalModel.plan_snapshot)) is None
    approve(world, checklist_id)
    snapshot = approval_of(world).plan_snapshot
    assert (snapshot["git_sha"], snapshot["git_sha_missing_reason"]) == ("abc1234", None)


@pytest.mark.usefixtures("quiet_alembic")
def test_the_snapshot_migration_goes_down_and_up_again(disposable_database, monkeypatch):
    from types import SimpleNamespace

    import config
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import inspect

    engine = disposable_database
    url = engine.url.render_as_string(hide_password=False)
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(database_url=url))
    alembic = Config("alembic.ini")

    def columns():
        return {c["name"]: c for c in inspect(engine).get_columns("checklist_approvals")}

    command.upgrade(alembic, "head")
    assert columns()["plan_snapshot"]["nullable"] is True
    command.downgrade(alembic, "d1f3a5c7e9b2")
    assert "plan_snapshot" not in columns()
    command.upgrade(alembic, "head")
    assert "plan_snapshot" in columns()


# ---- planning again keeps the gate shut (ADR-049 addendum D18) -----------------------------------


def replan(world, checklist_id, key="replan"):
    world.principal = AN
    return analyze(world, checklist_id, key=key)


@pytest.mark.parametrize("origin", ["approved", "done"])
def test_after_planning_again_neither_a_run_nor_an_approval_is_possible_until_resolved(
    world, origin
):
    checklist_id = prepare(world)
    old_hash = digest(world, checklist_id)
    approve(world, checklist_id)
    if origin == "done":
        assert start(world, checklist_id).status_code == 202
        finish_score(world, outcomes({}))
        assert results(world, checklist_id).json()["checklist_state"] == "done"
    assert state_in_db(world, checklist_id) == origin
    cells = count(world, ChecklistResultModel)
    runs_before = len(score_runs(world))
    assert replan(world, checklist_id).status_code == 202
    # while the model works: the old approval does not let a run start
    during = start(world, checklist_id, key="during")
    assert (during.status_code, during.json()["detail"]["code"]) == (409, "plan_changed")
    assert consume(world, Model(decide=renamed)).count("completed") == 1
    new_hash = digest(world, checklist_id)
    assert new_hash != old_hash and state_in_db(world, checklist_id) == "analyzed"
    # the new plan has no approval and no resolve
    refused_run = start(world, checklist_id, key="after")
    assert (refused_run.status_code, refused_run.json()["detail"]["code"]) == (
        409, "plan_changed")
    refused_decision = decide(world, checklist_id, plan_hash=new_hash)
    assert (refused_decision.status_code, refused_decision.json()["detail"]["code"]) == (
        409, "resolve_stale")
    assert len(score_runs(world)) == runs_before
    # the old results are still there, tied to the old approval, and say so
    assert count(world, ChecklistResultModel) == cells
    if origin == "done":
        assert cells > 0
        assert results(world, checklist_id).json()["plan_current"] is False
    assert count(world, ChecklistApprovalModel) == 1

