"""Phase 3: analysis request, event consumer and table edits, on the disposable PostgreSQL fixture.

The model is scripted; the bridge, the spool and the CLI are covered by `test_checklist_bridge.py`.
Two accounts act: `uploader-1` (contributor: may upload, analyze and edit) and `reviewer-1`
(reviewer: may read only).
"""

import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from agents.prompts.checklist_analysis import build_prompt
from agents.shared.runtime import VisionPolicy
from api.v1.dependencies import checklists as dependency
from api.v1.dependencies.authorization import current_principal, current_tenant
from application.checklist_analysis import consent_failure, read_vision_policy
from application.checklist_analysis_events import (
    PAGE_POLL_SECONDS,
    ChecklistAnalysisEventProcessor,
)
from application.checklist_execution import unresolved_rows
from application.checklist_map import element_id
from application.checklist_page import render_page_spec
from application.checklist_scan import SCAN_NOTE
from auto_at.contracts.checklist_analysis import (
    ChecklistAnalysis,
    ChecklistAnalysisResponse,
    RowPlan,
    TargetRef,
)
from auto_at.contracts.codex_bridge import CodexBridgeReadiness, CodexInputPolicy, CodexUsage
from checklist_workbook import Sheet, build_workbook, home_workbook
from config import Settings, get_settings
from domain.checklist import plan_hash
from fastapi.testclient import TestClient
from infrastructure.persistence.checklist_repository import SqlAlchemyChecklistRepository
from infrastructure.persistence.models import (
    ArtifactModel,
    AuditEventModel,
    Base,
    ChecklistAnalysisModel,
    ChecklistModel,
    ChecklistRowModel,
    ConfigurationModel,
    OutboxEventModel,
    ProjectExecutionPolicyModel,
    ProjectModel,
    TestCaseModel,
    TestRunModel,
)
from infrastructure.persistence.repositories import (
    SqlAlchemyAuditEventRepository,
    SqlAlchemyConfigurationRepository,
    SqlAlchemyOutboxEventRepository,
)
from infrastructure.workflows.job_worker import checklist_analysis_processor
from main import app
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker
from test_checklist_map import MAP
from test_checklist_routes import COLUMN_MAP, OUTSIDER, REVIEWER, UPLOADER, multipart
from test_checklist_scan import call as scan_call
from test_checklist_scan import el as scan_el
from test_checklist_scan import note as scan_note
from test_checklist_scan import outline_note, scan_test
from test_checklist_upload import FakeStorage

pytest_plugins = ["vision_trace_fixtures"]

TENANT, ORIGIN = "tenant-a", "https://shop.test"
BASE = "/api/v1/checklists"
EVENT = "agent.checklist_analysis.requested.v1"
ENABLED_POLICY = {
    "enabled": True, "provider": "claude_cli", "model": "claude-opus-5-5",
    "codex": {"dom_transfer_accepted": True, "dom_transfer_provider": "claude_cli"},
}


def make_settings(tmp_path, **changes):
    return Settings(**{
        "_env_file": None, "codex_bridge_enabled": True, "codex_bridge_id": uuid4(),
        "codex_bridge_allowed_tenant": TENANT, "codex_bridge_host_spool": str(tmp_path),
        "codex_bridge_container_spool": str(tmp_path), "codex_bridge_engine": "claude",
        "codex_bridge_executable": "/usr/local/bin/claude"} | changes)


class Ready:
    def __init__(self):
        self.value = CodexBridgeReadiness(
            provider="claude_cli", configured=True, online=True, authenticated=True,
            capabilities_qualified=True)

    def read(self, *_):
        return self.value


@pytest.fixture
def world(disposable_database, monkeypatch, tmp_path):
    Base.metadata.create_all(disposable_database)
    factory = sessionmaker(bind=disposable_database, expire_on_commit=False)
    project_id = uuid4()
    with factory.begin() as session:
        session.add(ProjectModel(
            id=project_id, tenant_id=TENANT, name="Shop", default_target="web_ui"))
        session.flush()
        session.add(ProjectExecutionPolicyModel(
            project_id=project_id, tenant_id=TENANT, allowed_origins=[ORIGIN]))
        session.add(ConfigurationModel(
            tenant_id=TENANT, key="agent.runtime.v1", value={"vision": ENABLED_POLICY}))
    state = SimpleNamespace(
        factory=factory, project_id=project_id, storage=FakeStorage(), tenant=TENANT,
        principal=UPLOADER, settings=make_settings(tmp_path), ready=Ready(),
    )
    monkeypatch.setattr(dependency, "create_session_factory", lambda _settings: factory)
    app.dependency_overrides[current_tenant] = lambda: state.tenant
    app.dependency_overrides[current_principal] = lambda: state.principal
    app.dependency_overrides[get_settings] = lambda: state.settings
    app.dependency_overrides[dependency.checklist_store] = lambda: state.storage
    app.dependency_overrides[dependency.checklist_readiness] = lambda: state.ready
    with TestClient(app) as client:
        state.client = client
        yield state
    app.dependency_overrides.clear()


def count(world, model, *where) -> int:
    with world.factory() as session:
        return session.scalar(select(func.count()).select_from(model).where(*where)) or 0


def events(world) -> int:
    """Analysis events only: a request also records the event of the run that reads the page."""
    return count(world, OutboxEventModel, OutboxEventModel.event_type == EVENT)


def audits(world) -> list[str]:
    with world.factory() as session:
        return list(session.scalars(select(AuditEventModel.action)))


def make_checklist(world, data=None, filename="list.xlsx", url=ORIGIN + "/", rows=70) -> str:
    data = data or home_workbook(check_rows=rows).data
    body, headers = multipart(world.project_id, data, filename)
    upload = world.client.post(f"{BASE}/uploads", content=body, headers=headers).json()
    created = world.client.post(BASE, json={
        "upload_id": upload["upload_id"], "sheet_name": "Home", "column_map": COLUMN_MAP,
        "target_url": url})
    assert created.status_code == 201, created.text
    return created.json()["id"]


def analyze(world, checklist_id, key="key-1", accept=True, read_page=False, **kwargs):
    """Ask for a plan. The suites that only need a planned checklist leave the target page alone
    (`read_page: false`); the D20 tests below omit the field (`read_page=None`), which is the
    default of the API: the page is read."""
    body = {"accept_text_transfer": accept}
    if read_page is not None:
        body["read_page"] = read_page
    return world.client.post(
        f"{BASE}/{checklist_id}/analysis", json=body,
        headers={"Idempotency-Key": key}, **kwargs)


def checklist_state(world, checklist_id) -> dict:
    return world.client.get(f"{BASE}/{checklist_id}").json()


# ---- scripted model -----------------------------------------------------------------------------


def plan_for(row_no: int, **override) -> RowPlan:
    fields = dict(row_no=row_no, row_class="check", confidence=0.9, check_kind="text_present",
                  target=TargetRef(text="Mua ngay"), params={"text": "Mua ngay"})
    return RowPlan(**(fields | override))


class Model:
    """Answers each batch from `decide(row_no)`; records what it was sent."""

    def __init__(self, decide=plan_for, responses=None):
        self.decide, self.sent, self.responses = decide, [], list(responses or [])

    async def analyze(self, job_id, payload):
        self.sent.append((job_id, payload))
        if self.responses:
            return self.responses.pop(0)
        numbers = [item["row_no"] for item in json.loads(payload)["rows"]]
        return ChecklistAnalysisResponse(
            request_hash="a" * 64, usage=CodexUsage(input_tokens=100, output_tokens=20),
            output=ChecklistAnalysis(rows=[self.decide(n) for n in numbers]),
        )


def failed(code) -> ChecklistAnalysisResponse:
    return ChecklistAnalysisResponse(request_hash="a" * 64, failure_code=code)


def consume(world, model, *, policy_reader=None) -> list[str]:
    """Run the event consumer over every unpublished analysis event, like one publisher pass."""
    async def go():
        outcomes = []
        with world.factory() as session:
            def default_policy(tenant):
                with world.factory() as fresh:
                    return read_vision_policy(
                        world.settings, SqlAlchemyConfigurationRepository(fresh), tenant)

            processor = ChecklistAnalysisEventProcessor(
                SqlAlchemyChecklistRepository(session), SqlAlchemyAuditEventRepository(session),
                world.settings, read_policy=policy_reader or default_policy,
                readiness=world.ready, model_factory=lambda *_: model,
                read_page_run=lambda *_: None, cancel_page_run=lambda *_: None,
            )
            for event in SqlAlchemyOutboxEventRepository(session).list_unpublished(100):
                outcomes.append(await processor.execute(event))
            session.commit()
        return outcomes

    return asyncio.run(go())


def plans(world, checklist_id) -> dict[int, dict]:
    with world.factory() as session:
        rows = session.scalars(
            select(ChecklistRowModel).where(ChecklistRowModel.checklist_id == checklist_id))
        return {row.row_no: row.plan for row in rows}


# ---- request ------------------------------------------------------------------------------------


def test_a_request_queues_one_batch_and_one_event_per_35_rows(world):
    checklist_id = make_checklist(world)
    response = analyze(world, checklist_id)
    assert response.status_code == 202
    body = response.json()
    assert (body["state"], body["checklist_state"], body["provider"], body["model"]) == (
        "running", "analyzing", "claude_cli", "claude-opus-5-5")
    assert [(b["batch_no"], b["state"], b["rows"]) for b in body["batches"]] == [
        (0, "queued", 35), (1, "queued", 35)]
    assert (body["rows_total"], body["rows_done"], body["requested_by"]) == (70, 0, "uploader-1")
    assert count(world, ChecklistAnalysisModel) == 2
    with world.factory() as session:
        queued = list(session.scalars(
            select(OutboxEventModel).where(OutboxEventModel.event_type == EVENT)))
    assert [e.event_type for e in queued] == [EVENT, EVENT]
    assert {json.dumps(sorted(e.payload)) for e in queued} == {'["analysis_id", "checklist_id"]'}
    assert "checklist.analysis.requested:claude_cli:claude-opus-5-5:70" in audits(world)
    assert checklist_state(world, checklist_id)["state"] == "analyzing"
    assert world.client.get(f"{BASE}/{checklist_id}/analysis").json()["state"] == "running"


def test_the_same_request_again_is_a_replay_and_another_one_meanwhile_is_a_conflict(world):
    checklist_id = make_checklist(world, rows=40)
    first = analyze(world, checklist_id)
    again = analyze(world, checklist_id)
    assert (again.status_code, again.json()) == (202, first.json())
    assert count(world, ChecklistAnalysisModel) == 2 and events(world) == 2
    other = analyze(world, checklist_id, key="key-2")
    assert other.status_code == 409 and other.json()["detail"]["code"] == "invalid_transition"
    assert count(world, ChecklistAnalysisModel) == 2


def test_a_request_without_an_idempotency_key_or_with_an_unknown_field_is_refused(world):
    checklist_id = make_checklist(world, rows=5)
    bare = world.client.post(f"{BASE}/{checklist_id}/analysis", json={"accept_text_transfer": True})
    assert bare.status_code == 422
    extra = world.client.post(
        f"{BASE}/{checklist_id}/analysis", json={"accept_text_transfer": True, "model": "x"},
        headers={"Idempotency-Key": "k"})
    assert extra.status_code == 422
    assert count(world, ChecklistAnalysisModel) == 0


def break_bridge_disabled(world):
    world.settings = world.settings.model_copy(update={"codex_bridge_enabled": False})


def break_tenant(world):
    world.settings = world.settings.model_copy(update={"codex_bridge_allowed_tenant": "other"})


def policy_with(world, **changes):
    with world.factory.begin() as session:
        row = session.scalar(select(ConfigurationModel).where(
            ConfigurationModel.key == "agent.runtime.v1"))
        row.value = {"vision": ENABLED_POLICY | changes}


def break_policy_disabled(world):
    policy_with(world, enabled=False)


def break_provider(world):
    policy_with(world, provider="codex_cli", model="gpt-6-luna",
                codex={"dom_transfer_accepted": True, "dom_transfer_provider": "codex_cli"})


def break_dom_consent(world):
    policy_with(world, codex={"dom_transfer_accepted": False})


def break_offline(world):
    world.ready.value = CodexBridgeReadiness(provider="claude_cli", configured=True)


def break_readiness_provider(world):
    """The policy says claude_cli, but the bridge that is running reports codex_cli."""
    world.ready.value = CodexBridgeReadiness(
        provider="codex_cli", configured=True, online=True, authenticated=True,
        capabilities_qualified=True)


@pytest.mark.parametrize(
    ("code", "breaker"),
    [
        ("bridge_disabled", break_bridge_disabled),
        ("bridge_tenant_mismatch", break_tenant),
        ("vision_policy_disabled", break_policy_disabled),
        ("provider_not_claude_cli", break_provider),
        ("bridge_offline", break_offline),
        ("bridge_offline", break_readiness_provider),
    ],
)
def test_each_missing_condition_has_its_own_code_and_writes_no_job(world, code, breaker):
    checklist_id = make_checklist(world, rows=5)
    breaker(world)
    response = analyze(world, checklist_id)
    assert (response.status_code, response.json()["detail"]) == (409, {"code": code})
    assert count(world, ChecklistAnalysisModel) == 0 and events(world) == 0
    assert checklist_state(world, checklist_id)["state"] == "parsed"
    assert not any(action.startswith("checklist.analysis") for action in audits(world))


def test_a_stored_policy_that_enables_claude_without_consent_is_refused_as_disabled(world):
    """`VisionPolicy` makes that state invalid, so it never reaches the consent check."""
    checklist_id = make_checklist(world, rows=5)
    break_dom_consent(world)
    response = analyze(world, checklist_id)
    assert (response.status_code, response.json()["detail"]) == (
        409, {"code": "vision_policy_disabled"})
    assert count(world, ChecklistAnalysisModel) == 0 and events(world) == 0


def valid_policy(**changes):
    return VisionPolicy.model_construct(**{  # construct: skip the validator that forbids these
        "enabled": True, "provider": "claude_cli",
        "codex": CodexInputPolicy(dom_transfer_accepted=True, dom_transfer_provider="claude_cli"),
    } | changes)


def test_consent_failure_names_the_first_unmet_condition_in_the_documented_order(world):
    settings, ready = world.settings, Ready().value
    assert consent_failure(settings, TENANT, valid_policy(), ready) is None
    # the producer may run with engine `codex`; what matters is the live bridge's readiness
    codex_engine = settings.model_copy(update={"codex_bridge_engine": "codex"})
    assert consent_failure(codex_engine, TENANT, valid_policy(), ready) is None
    cases = [
        ("bridge_disabled", settings.model_copy(update={"codex_bridge_enabled": False}),
         TENANT, valid_policy(), ready),
        ("bridge_tenant_mismatch", settings, "tenant-b", valid_policy(), ready),
        ("vision_policy_disabled", settings, TENANT, valid_policy(enabled=False), ready),
        ("provider_not_claude_cli", settings, TENANT, valid_policy(provider="codex_cli"), ready),
        ("dom_transfer_not_accepted", settings, TENANT, valid_policy(codex=None), ready),
        ("dom_transfer_not_accepted", settings, TENANT, valid_policy(
            codex=CodexInputPolicy(dom_transfer_accepted=True, dom_transfer_provider="codex_cli")),
         ready),
        ("dom_transfer_not_accepted", settings, TENANT, valid_policy(
            codex=CodexInputPolicy()), ready),
        ("bridge_offline", settings, TENANT, valid_policy(), CodexBridgeReadiness()),
        ("bridge_offline", settings, TENANT, valid_policy(), CodexBridgeReadiness(
            provider="codex_cli", configured=True, online=True, authenticated=True,
            capabilities_qualified=True)),
    ]
    for code, *arguments in cases:
        assert consent_failure(*arguments) == code, code
    # when several are missing, the earlier one wins
    assert consent_failure(
        settings.model_copy(update={"codex_bridge_enabled": False}), "tenant-b",
        valid_policy(enabled=False), CodexBridgeReadiness()) == "bridge_disabled"


@pytest.mark.parametrize("accept", ["true", "yes", 1, "1", "on", [True], {"a": 1}])
def test_only_the_json_true_counts_as_the_acknowledgement(world, accept):
    checklist_id = make_checklist(world, rows=5)
    response = world.client.post(
        f"{BASE}/{checklist_id}/analysis", json={"accept_text_transfer": accept},
        headers={"Idempotency-Key": "k"})
    assert (response.status_code, response.json()["detail"]) == (
        422, {"code": "transfer_not_acknowledged"})
    assert count(world, ChecklistAnalysisModel) == 0 and events(world) == 0


@pytest.mark.parametrize("accept", [False, None])
def test_without_the_per_request_acknowledgement_nothing_is_queued(world, accept):
    checklist_id = make_checklist(world, rows=5)
    body = {} if accept is None else {"accept_text_transfer": accept}
    response = world.client.post(f"{BASE}/{checklist_id}/analysis", json=body,
                                 headers={"Idempotency-Key": "k"})
    assert (response.status_code, response.json()["detail"]) == (
        422, {"code": "transfer_not_acknowledged"})
    assert count(world, ChecklistAnalysisModel) == 0 and events(world) == 0


def test_only_a_contributor_of_the_tenant_may_request_but_a_reviewer_may_read_progress(world):
    checklist_id = make_checklist(world, rows=5)
    world.principal = REVIEWER
    assert analyze(world, checklist_id).status_code == 404
    assert world.client.get(f"{BASE}/{checklist_id}/analysis").json()["state"] == "none"
    world.principal, world.tenant = OUTSIDER, "tenant-b"
    assert analyze(world, checklist_id).status_code == 404
    assert world.client.get(f"{BASE}/{checklist_id}/analysis").status_code == 404
    assert world.client.get(f"{BASE}/{uuid4()}/analysis").status_code == 404
    assert count(world, ChecklistAnalysisModel) == 0


# ---- the event consumer ------------------------------------------------------------------------


def test_the_consumer_writes_every_row_plan_and_moves_the_checklist_to_analyzed(world):
    checklist_id = make_checklist(world)
    analyze(world, checklist_id)
    model = Model(decide=lambda n: plan_for(n) if n % 2 else plan_for(
        n, row_class="manual", check_kind=None, target=None, params={},
        manual_reason="design_comparison"))
    assert consume(world, model) == ["completed", "completed"]
    assert len(model.sent) == 2
    detail = checklist_state(world, checklist_id)
    assert detail["state"] == "analyzed" and detail["failure_reason"] is None
    assert sum(detail["class_counts"].values()) == 70 and set(detail["class_counts"]) == {
        "check", "manual"}
    stored = plans(world, checklist_id)
    assert len(stored) == 70 and all(plan["row_no"] == row_no for row_no, plan in stored.items())
    with world.factory() as session:
        checklist = session.get(ChecklistModel, checklist_id)
        rows = list(session.scalars(select(ChecklistRowModel)))
        assert {row.plan_source for row in rows} == {"model"} and not any(r.edited_by for r in rows)
        expected = plan_hash(
            [row.plan for row in rows], checklist.target_url, checklist.column_map)
    assert detail["plan_hash"] == expected and len(expected) == 64
    progress = world.client.get(f"{BASE}/{checklist_id}/analysis").json()
    assert (progress["state"], progress["rows_done"]) == ("completed", 70)
    assert [b["state"] for b in progress["batches"]] == ["completed", "completed"]
    assert [(b["attempts"], b["input_tokens"], b["output_tokens"], sum(b["classes"].values()))
            for b in progress["batches"]] == [(1, 100, 20, 35)] * 2
    with world.factory() as session:
        outputs = [a.output for a in session.scalars(select(ChecklistAnalysisModel))]
    assert all(o["attempts"] == 1 and o["input_tokens"] == 100 and "classes" in o for o in outputs)
    assert "checklist.analysis.completed" in audits(world)
    # a consumed event is not processed twice
    assert consume(world, Model()) == ["already_processed", "already_processed"]


def test_a_second_pass_over_the_same_events_never_calls_the_model_again(world):
    checklist_id = make_checklist(world, rows=10)
    analyze(world, checklist_id)
    model = Model()
    consume(world, model)
    consume(world, model)
    assert len(model.sent) == 1


def test_the_consumer_demotes_doubtful_rows_and_never_promotes(world):
    checklist_id = make_checklist(world, rows=6)
    analyze(world, checklist_id)
    rows = {}
    with world.factory() as session:
        rows = {r.row_no: r for r in session.scalars(select(ChecklistRowModel))}
    numbers = sorted(rows)

    def decide(n):
        index = numbers.index(n)
        if index == 0:
            return plan_for(n, confidence=0.29)
        if index == 1:
            return RowPlan(row_no=n, row_class="agent", confidence=0.9,
                           agent_task="bấm nút Gửi form liên hệ")
        if index == 2:
            return plan_for(n, check_kind="attribute_literal",
                            target=TargetRef(literal_id="not-in-the-sheet"),
                            params={"attribute": "id", "value": "x"})
        if index == 3:
            return plan_for(n, params={"text": "x", "eval": "1"})
        if index == 4:
            return plan_for(n, confidence=0.6)
        return RowPlan(row_no=n, row_class="agent", confidence=0.9,
                       agent_task="Mở menu Sản phẩm và đọc các mục")

    consume(world, Model(decide=decide))
    stored = plans(world, checklist_id)
    summary = [(stored[n]["row_class"], stored[n]["manual_reason"]) for n in numbers]
    assert summary == [
        ("manual", "low_confidence"), ("manual", "agent_task_mutating"),
        ("manual", "literal_id_not_in_source"), ("manual", "params_not_allowed"),
        ("check", None), ("agent", None)]


def test_a_batch_answered_wrongly_twice_becomes_manual_but_the_others_are_kept(world):
    checklist_id = make_checklist(world)
    analyze(world, checklist_id)
    bad = ChecklistAnalysisResponse(
        request_hash="a" * 64, output=ChecklistAnalysis(rows=[plan_for(9999)]))
    model = Model(responses=[bad, bad])  # both attempts at the first batch answer the wrong row
    assert consume(world, model) == ["batch_failed", "completed"]
    assert len(model.sent) == 3  # two attempts, then the second batch
    stored = plans(world, checklist_id)
    classes = [(plan["row_class"], plan["manual_reason"]) for plan in stored.values()]
    assert classes.count(("manual", "analysis_failed")) == 35
    assert classes.count(("check", None)) == 35
    detail = checklist_state(world, checklist_id)
    assert detail["state"] == "analyzed" and detail["plan_hash"]
    progress = world.client.get(f"{BASE}/{checklist_id}/analysis").json()
    # events come out of the queue in id order, so which batch got the bad answers varies
    assert sorted((b["state"], b["failure_reason"] or "") for b in progress["batches"]) == [
        ("completed", ""), ("failed", "invalid_output")]


def test_a_timeout_makes_the_batch_manual_without_a_retry(world):
    checklist_id = make_checklist(world, rows=10)
    analyze(world, checklist_id)
    model = Model(responses=[failed("bridge_deadline_exceeded")])
    assert consume(world, model) == ["batch_failed"] and len(model.sent) == 1
    assert {p["manual_reason"] for p in plans(world, checklist_id).values()} == {"analysis_failed"}
    assert checklist_state(world, checklist_id)["state"] == "analyzed"


def test_a_bridge_that_cannot_be_used_returns_the_checklist_to_parsed_and_cancels_the_rest(world):
    checklist_id = make_checklist(world)
    analyze(world, checklist_id)
    assert consume(world, Model(responses=[failed("bridge_offline")])) == [
        "failed", "already_processed"]
    detail = checklist_state(world, checklist_id)
    assert (detail["state"], detail["failure_reason"], detail["plan_hash"]) == (
        "parsed", "bridge_offline", None)
    assert set(plans(world, checklist_id).values()) == {None}
    progress = world.client.get(f"{BASE}/{checklist_id}/analysis").json()
    assert progress["state"] == "failed"
    assert sorted(b["state"] for b in progress["batches"]) == ["cancelled", "failed"]
    assert "checklist.analysis.failed:bridge_offline" in audits(world)
    # a new request (new key) starts again from `parsed`
    assert analyze(world, checklist_id, key="again").status_code == 202


def test_consent_withdrawn_before_the_batch_runs_stops_the_analysis_without_a_model_call(world):
    checklist_id = make_checklist(world, rows=10)
    analyze(world, checklist_id)
    break_policy_disabled(world)
    model = Model()
    assert consume(world, model) == ["failed"] and model.sent == []
    detail = checklist_state(world, checklist_id)
    assert (detail["state"], detail["failure_reason"]) == ("parsed", "bridge_policy_revoked")


def test_a_bridge_gone_offline_before_the_batch_runs_is_reported_as_offline(world):
    checklist_id = make_checklist(world, rows=10)
    analyze(world, checklist_id)
    break_offline(world)
    assert consume(world, Model()) == ["failed"]
    assert checklist_state(world, checklist_id)["failure_reason"] == "bridge_offline"


def test_only_the_five_text_columns_reach_the_model(world):
    header = ["Trang", "Khu vực", "Item", "Nội dung", "Nhãn", "Desktop", "Mobile", "Ghi chú"]
    sheet = Sheet("Home", [header, ["P1", "A1", "I1", "C1", "L1", "MARK_RESULT", "MARK_RESULT",
                                    "MARK_NOTE"]])
    checklist_id = make_checklist(
        world, data=build_workbook([sheet]), filename="MARK_FILE.xlsx", url=ORIGIN + "/MARK_URL/")
    analyze(world, checklist_id)
    model = Model()
    consume(world, model)
    (_, payload), = model.sent
    prompt = build_prompt(payload)
    assert json.loads(payload)["rows"] == [
        {"row_no": 2, "page": "P1", "area": "A1", "item": "I1", "content": "C1", "label": "L1"}]
    for marker in ("MARK_RESULT", "MARK_NOTE", "MARK_FILE", "MARK_URL"):
        assert marker.encode() not in payload and marker.encode() not in prompt
    with world.factory() as session:  # the stored traces hold counts only, never row text
        assert "C1" not in json.dumps([a.output for a in session.scalars(
            select(ChecklistAnalysisModel))])
    assert not any("C1" in action or "MARK" in action for action in audits(world))


# ---- editing the table -------------------------------------------------------------------------


def analyzed(world, rows=8) -> str:
    checklist_id = make_checklist(world, rows=rows)
    analyze(world, checklist_id)
    consume(world, Model())
    return checklist_id


def edit(world, checklist_id, *items):
    return world.client.put(f"{BASE}/{checklist_id}/rows", json={"rows": list(items)})


def item(row_no, **plan):
    fields = {"row_no": row_no, "row_class": "manual", "confidence": 1.0,
              "manual_reason": "design_comparison"}
    return {"row_no": row_no, "plan": fields | plan}


def force_state(world, checklist_id, state):
    with world.factory.begin() as session:
        session.get(ChecklistModel, checklist_id).state = state


def test_an_edit_stores_a_human_plan_changes_the_hash_and_records_who_and_what(world):
    checklist_id = analyzed(world)
    before = checklist_state(world, checklist_id)["plan_hash"]
    row_no = sorted(plans(world, checklist_id))[1]
    response = edit(world, checklist_id, item(row_no))
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "analyzed" and body["updated"] == 1 and body["plan_hash"] != before
    assert checklist_state(world, checklist_id)["plan_hash"] == body["plan_hash"]
    with world.factory() as session:
        rows = list(session.scalars(select(ChecklistRowModel)))
        edited = next(r for r in rows if r.row_no == row_no)
        assert (edited.plan_source, edited.edited_by, edited.plan["row_class"]) == (
            "human", "uploader-1", "manual")
        assert {r.plan_source for r in rows if r.row_no != row_no} == {"model"}
        checklist = session.get(ChecklistModel, checklist_id)
        assert body["plan_hash"] == plan_hash(
            [r.plan for r in rows], checklist.target_url, checklist.column_map)
    trail = [a for a in audits(world) if a.startswith("checklist.row.edited:")]
    assert len(trail) == 1 and trail[0].startswith(f"checklist.row.edited:{row_no}:")
    assert "design_comparison" not in trail[0] and "Nội dung" not in trail[0]
    # putting the same plan again changes nothing
    again = edit(world, checklist_id, item(row_no)).json()
    assert again["plan_hash"] == body["plan_hash"]


@pytest.mark.parametrize("state", ["resolved", "approved", "done"])
def test_an_edit_after_resolve_or_approval_steps_the_checklist_back_to_analyzed(world, state):
    checklist_id = analyzed(world)
    force_state(world, checklist_id, state)
    row_no = sorted(plans(world, checklist_id))[0]
    response = edit(world, checklist_id, item(row_no))
    assert response.status_code == 200 and response.json()["state"] == "analyzed"
    assert checklist_state(world, checklist_id)["state"] == "analyzed"


def test_an_edit_while_running_is_a_conflict_and_changes_nothing(world):
    checklist_id = analyzed(world)
    force_state(world, checklist_id, "running")
    before = (checklist_state(world, checklist_id)["plan_hash"], plans(world, checklist_id))
    row_no = sorted(before[1])[0]
    response = edit(world, checklist_id, item(row_no))
    assert (response.status_code, response.json()["detail"]) == (409, {"code": "checklist_running"})
    assert (checklist_state(world, checklist_id)["plan_hash"], plans(world, checklist_id)) == before
    assert checklist_state(world, checklist_id)["state"] == "running"


@pytest.mark.parametrize("state", ["parsed", "analyzing"])
def test_a_table_that_is_not_analyzed_yet_cannot_be_edited(world, state):
    checklist_id = make_checklist(world, rows=5)
    force_state(world, checklist_id, state)
    response = edit(world, checklist_id, item(2))
    assert (response.status_code, response.json()["detail"]) == (409, {"code": "not_analyzed"})


def test_an_edit_that_breaks_the_contract_or_the_post_check_is_refused_whole(world):
    checklist_id = analyzed(world)
    numbers = sorted(plans(world, checklist_id))
    before = plans(world, checklist_id)
    valid = item(numbers[0])
    cases = {
        "agent_task_mutating": item(numbers[1], row_class="agent", manual_reason=None,
                                    agent_task="bấm nút Gửi form liên hệ"),
        "params_not_allowed": item(numbers[1], row_class="check", manual_reason=None,
                                   check_kind="text_present", target={"text": "a"},
                                   params={"selector": "#a"}),
        "literal_id_not_in_source": item(
            numbers[1], row_class="check", manual_reason=None, check_kind="attribute_literal",
            target={"literal_id": "nowhere"}, params={"attribute": "id", "value": "x"}),
        "unknown_row": item(99999),
        "duplicate_row": valid,
    }
    for reason, bad in cases.items():
        response = edit(world, checklist_id, valid, bad)
        assert response.status_code == 422, reason
        assert response.json()["detail"]["reason"] == reason, response.text
    mismatch = edit(world, checklist_id, {"row_no": numbers[0], "plan": item(numbers[1])["plan"]})
    assert mismatch.json()["detail"]["reason"] == "row_no_mismatch"
    structural = edit(world, checklist_id, item(numbers[0], manual_reason=None))
    assert structural.status_code == 422  # a manual row without a reason
    assert edit(world, checklist_id).status_code == 422  # no rows at all
    assert plans(world, checklist_id) == before  # nothing was applied
    assert not any(a.startswith("checklist.row.edited") for a in audits(world))


def test_a_persons_edit_may_have_low_confidence_and_may_promote_a_manual_row(world):
    checklist_id = analyzed(world)
    row_no = sorted(plans(world, checklist_id))[0]
    check = item(row_no, row_class="check", confidence=0.1, manual_reason=None,
                 check_kind="text_present", target={"text": "Mua ngay"},
                 params={"text": "Mua ngay"})
    assert edit(world, checklist_id, check).status_code == 200
    assert plans(world, checklist_id)[row_no]["row_class"] == "check"


def test_reviewer_and_outsider_cannot_edit(world):
    checklist_id = analyzed(world)
    row_no = sorted(plans(world, checklist_id))[0]
    world.principal = REVIEWER
    assert edit(world, checklist_id, item(row_no)).status_code == 404
    world.principal, world.tenant = OUTSIDER, "tenant-b"
    assert edit(world, checklist_id, item(row_no)).status_code == 404
    assert count(world, AuditEventModel, AuditEventModel.action.like("checklist.row.edited%")) == 0


def test_the_rows_listing_shows_the_plan_and_its_source(world):
    checklist_id = analyzed(world, rows=3)
    rows = world.client.get(f"{BASE}/{checklist_id}/rows").json()["items"]
    assert {r["plan_source"] for r in rows} == {"model"}
    assert all(r["plan"]["row_class"] == "check" for r in rows)


# ---- plan again (ADR-049 addendum D18) ----------------------------------------------------------


def consume_new(world, model) -> list[str]:
    """`consume` without the outcomes of events an earlier pass already handled."""
    return [o for o in consume(world, model) if o != "already_processed"]


def renamed(n: int) -> RowPlan:
    return plan_for(n, confidence=0.8, target=TargetRef(text="Mới"), params={"text": "Mới"})


class FlakyModel(Model):
    """Answers the first batch, then the bridge goes offline."""

    async def analyze(self, job_id, payload):
        if self.sent:
            self.sent.append((job_id, payload))
            return failed("bridge_offline")
        return await super().analyze(job_id, payload)


def sent_row_nos(model) -> list[int]:
    return sorted(i["row_no"] for _, payload in model.sent for i in json.loads(payload)["rows"])


def outputs(world) -> list[dict]:
    with world.factory() as session:
        return [a.output for a in session.scalars(select(ChecklistAnalysisModel))]


def test_the_first_analysis_is_not_a_replan(world):
    checklist_id = make_checklist(world, rows=10)
    body = analyze(world, checklist_id).json()
    assert body["replan"] is False
    assert all("replan" not in o for o in outputs(world))
    assert not any(a.endswith(":replan") for a in audits(world))


def test_the_new_edges_exist_and_running_still_has_no_way_to_analyzing():
    from auto_at.contracts.checklist import ChecklistState as S
    from domain.checklist import can_transition

    for state in (S.ANALYZED, S.RESOLVED, S.APPROVED, S.DONE):
        assert can_transition(state, S.ANALYZING), state
    assert not can_transition(S.RUNNING, S.ANALYZING)
    assert not can_transition(S.ANALYZING, S.ANALYZING)


@pytest.mark.parametrize("state", ["analyzed", "resolved", "approved", "done"])
def test_a_planned_checklist_can_be_planned_again_and_gets_a_new_hash(world, state):
    checklist_id = analyzed(world)
    before = checklist_state(world, checklist_id)["plan_hash"]
    force_state(world, checklist_id, state)
    response = analyze(world, checklist_id, key="again")
    assert response.status_code == 202, response.text
    body = response.json()
    assert (body["state"], body["checklist_state"], body["replan"]) == (
        "running", "analyzing", True)
    assert body["rows_total"] == 8
    assert "checklist.analysis.requested:claude_cli:claude-opus-5-5:8:replan" in audits(world)
    assert [o.get("replan") for o in outputs(world)][-1] is True
    # the same request again is a replay, not a second batch
    assert analyze(world, checklist_id, key="again").json() == body
    assert consume_new(world, Model(decide=renamed)) == ["completed"]
    detail = checklist_state(world, checklist_id)
    assert detail["state"] == "analyzed" and detail["failure_reason"] is None
    assert detail["plan_hash"] and detail["plan_hash"] != before
    assert {p["target"]["text"] for p in plans(world, checklist_id).values()} == {"Mới"}
    progress = world.client.get(f"{BASE}/{checklist_id}/analysis").json()
    assert (progress["state"], progress["replan"]) == ("completed", True)


def test_planning_again_while_running_is_a_conflict_and_queues_nothing(world):
    checklist_id = analyzed(world)
    force_state(world, checklist_id, "running")
    before = count(world, ChecklistAnalysisModel)
    response = analyze(world, checklist_id, key="again")
    assert (response.status_code, response.json()["detail"]) == (409, {"code": "checklist_running"})
    assert count(world, ChecklistAnalysisModel) == before
    assert checklist_state(world, checklist_id)["state"] == "running"


def test_planning_again_keeps_the_rows_a_person_edited_and_sends_only_the_others(world):
    checklist_id = analyzed(world)
    numbers = sorted(plans(world, checklist_id))
    assert edit(world, checklist_id, item(numbers[0]), item(numbers[3])).status_code == 200
    assert analyze(world, checklist_id, key="again").json()["rows_total"] == 6
    model = Model(decide=renamed)
    assert consume_new(world, model) == ["completed"]
    assert sent_row_nos(model) == sorted(set(numbers) - {numbers[0], numbers[3]})
    with world.factory() as session:
        rows = {r.row_no: r for r in session.scalars(select(ChecklistRowModel))}
    for number in (numbers[0], numbers[3]):
        assert (rows[number].plan_source, rows[number].edited_by) == ("human", "uploader-1")
        assert rows[number].plan["row_class"] == "manual"
    for number in set(numbers) - {numbers[0], numbers[3]}:
        assert (rows[number].plan_source, rows[number].plan["target"]["text"]) == ("model", "Mới")


def test_when_every_row_is_a_persons_edit_there_is_nothing_to_plan_again(world):
    checklist_id = analyzed(world, rows=3)
    numbers = sorted(plans(world, checklist_id))
    assert edit(world, checklist_id, *(item(n) for n in numbers)).status_code == 200
    before = (count(world, ChecklistAnalysisModel), checklist_state(world, checklist_id))
    response = analyze(world, checklist_id, key="again")
    assert (response.status_code, response.json()["detail"]) == (409, {"code": "nothing_to_replan"})
    assert (count(world, ChecklistAnalysisModel), checklist_state(world, checklist_id)) == before
    assert checklist_state(world, checklist_id)["state"] == "analyzed"


def test_planning_again_needs_the_same_consent_and_acknowledgement_as_the_first_time(world):
    checklist_id = analyzed(world)
    before = count(world, ChecklistAnalysisModel)
    assert analyze(world, checklist_id, key="a", accept=False).status_code == 422
    break_offline(world)
    refused = analyze(world, checklist_id, key="b")
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "bridge_offline")
    assert count(world, ChecklistAnalysisModel) == before
    assert checklist_state(world, checklist_id)["state"] == "analyzed"
    world.principal = REVIEWER
    assert analyze(world, checklist_id, key="c").status_code == 404


def test_an_aborted_replan_keeps_every_plan_and_returns_to_analyzed_with_the_reason(world):
    checklist_id = analyzed(world, rows=70)
    old = plans(world, checklist_id)
    assert analyze(world, checklist_id, key="again").json()["replan"] is True
    model = FlakyModel(decide=renamed)
    assert consume_new(world, model) == ["completed", "failed"]
    stored = plans(world, checklist_id)
    assert all(plan is not None for plan in stored.values())
    new = {n for n, plan in stored.items() if plan["target"]["text"] == "Mới"}
    assert len(new) == 35 and all(stored[n] == old[n] for n in set(stored) - new)
    detail = checklist_state(world, checklist_id)
    assert (detail["state"], detail["failure_reason"]) == ("analyzed", "bridge_offline")
    with world.factory() as session:
        checklist = session.get(ChecklistModel, checklist_id)
        rows = list(session.scalars(select(ChecklistRowModel)))
        assert detail["plan_hash"] == plan_hash(
            [r.plan for r in rows], checklist.target_url, checklist.column_map)
        assert {r.plan_source for r in rows} == {"model"}
    progress = world.client.get(f"{BASE}/{checklist_id}/analysis").json()
    assert (progress["state"], progress["replan"], progress["checklist_state"]) == (
        "failed", True, "analyzed")
    assert "checklist.analysis.failed:bridge_offline" in audits(world)
    # a later replan that works clears the reason
    assert analyze(world, checklist_id, key="third").status_code == 202
    assert consume_new(world, Model(decide=renamed)) == ["completed", "completed"]
    detail = checklist_state(world, checklist_id)
    assert (detail["state"], detail["failure_reason"]) == ("analyzed", None)
    assert world.client.get(f"{BASE}/{checklist_id}/analysis").json()["state"] == "completed"


def test_a_replan_whose_first_batch_is_aborted_changes_no_plan(world):
    checklist_id = analyzed(world, rows=10)
    old, before = plans(world, checklist_id), checklist_state(world, checklist_id)["plan_hash"]
    analyze(world, checklist_id, key="again")
    assert consume_new(world, Model(responses=[failed("bridge_offline")])) == ["failed"]
    assert plans(world, checklist_id) == old
    detail = checklist_state(world, checklist_id)
    assert (detail["state"], detail["plan_hash"]) == ("analyzed", before)


def test_a_replan_batch_answered_badly_is_completed_not_failed(world):
    checklist_id = analyzed(world, rows=10)
    analyze(world, checklist_id, key="again")
    bad = ChecklistAnalysisResponse(
        request_hash="a" * 64, output=ChecklistAnalysis(rows=[plan_for(9999)]))
    assert consume_new(world, Model(responses=[bad, bad])) == ["batch_failed"]
    progress = world.client.get(f"{BASE}/{checklist_id}/analysis").json()
    assert (progress["state"], progress["replan"]) == ("completed", True)
    assert checklist_state(world, checklist_id)["state"] == "analyzed"


def test_the_consumer_keeps_a_guess_between_03_and_06_and_demotes_below_03(world):
    checklist_id = make_checklist(world, rows=4)
    analyze(world, checklist_id)
    with world.factory() as session:
        numbers = sorted(r.row_no for r in session.scalars(select(ChecklistRowModel)))
    confidences = dict(zip(numbers, (0.29, 0.3, 0.45, 0.59), strict=True))
    consume_new(world, Model(decide=lambda n: plan_for(n, confidence=confidences[n])))
    stored = plans(world, checklist_id)
    assert [(stored[n]["row_class"], stored[n]["manual_reason"]) for n in numbers] == [
        ("manual", "low_confidence"), ("check", None), ("check", None), ("check", None)]


class CrashingModel(Model):
    async def analyze(self, job_id, payload):
        self.sent.append((job_id, payload))
        raise RuntimeError("boom")


def analysis_states(world) -> list[tuple[str, str | None]]:
    with world.factory() as session:
        return [(a.state, a.failure_reason) for a in session.scalars(
            select(ChecklistAnalysisModel).order_by(
                ChecklistAnalysisModel.created_at, ChecklistAnalysisModel.batch_no))]


def test_an_event_of_an_older_request_arriving_late_writes_nothing(world):
    checklist_id = analyzed(world, rows=6)
    old_plans = plans(world, checklist_id)
    assert analyze(world, checklist_id, key="r1").json()["replan"] is True
    force_state(world, checklist_id, "analyzed")  # request r1 lost the checklist, its event stays
    assert analyze(world, checklist_id, key="r2").status_code == 202
    model = Model(decide=renamed)
    assert consume_new(world, model) == ["completed"]  # r1 is dropped, r2 runs
    assert len(model.sent) == 1 and len(sent_row_nos(model)) == 6
    states = analysis_states(world)
    # The two events are consumed in no fixed order: r1 first is dropped as superseded, r1 after
    # r2 finds the checklist no longer analysing. Either way it is cancelled and sends nothing.
    assert states[1][0] == "cancelled" and states[1][1] in {
        "superseded_request", "checklist_not_analyzing"}
    assert states[2] == ("completed", None)
    assert {p["target"]["text"] for p in plans(world, checklist_id).values()} == {"Mới"}
    assert checklist_state(world, checklist_id)["state"] == "analyzed"
    assert old_plans != plans(world, checklist_id)


def test_a_late_event_of_an_older_request_changes_neither_plans_nor_state(world):
    checklist_id = analyzed(world, rows=6)
    analyze(world, checklist_id, key="r1")
    force_state(world, checklist_id, "analyzed")
    analyze(world, checklist_id, key="r2")
    before = (plans(world, checklist_id), checklist_state(world, checklist_id)["state"])
    # only the r1 event is processed: the r2 batch is claimed by nobody yet
    with world.factory.begin() as session:
        newest = session.scalars(select(ChecklistAnalysisModel).order_by(
            ChecklistAnalysisModel.created_at.desc())).first()
        newest.state = "running"
    model = Model(decide=renamed)
    assert consume_new(world, model) == []
    assert model.sent == []
    assert (plans(world, checklist_id), checklist_state(world, checklist_id)["state"]) == before


def test_a_batch_of_a_replan_never_overwrites_a_row_that_became_a_persons(world):
    checklist_id = analyzed(world, rows=6)
    numbers = sorted(plans(world, checklist_id))
    assert analyze(world, checklist_id, key="again").json()["rows_total"] == 6
    force_state(world, checklist_id, "analyzed")  # row_nos is already fixed in the batch
    assert edit(world, checklist_id, item(numbers[2])).status_code == 200
    human = plans(world, checklist_id)[numbers[2]]
    force_state(world, checklist_id, "analyzing")
    model = Model(decide=renamed)
    assert consume_new(world, model) == ["completed"]
    assert sent_row_nos(model) == [n for n in numbers if n != numbers[2]]
    with world.factory() as session:
        rows = {r.row_no: r for r in session.scalars(select(ChecklistRowModel))}
    assert (rows[numbers[2]].plan_source, rows[numbers[2]].plan) == ("human", human)
    assert checklist_state(world, checklist_id)["state"] == "analyzed"


def test_a_replan_batch_that_has_only_a_persons_rows_is_completed_without_a_model_call(world):
    checklist_id = analyzed(world, rows=3)
    numbers = sorted(plans(world, checklist_id))
    analyze(world, checklist_id, key="again")
    force_state(world, checklist_id, "analyzed")
    assert edit(world, checklist_id, *(item(n) for n in numbers)).status_code == 200
    force_state(world, checklist_id, "analyzing")
    model = Model(decide=renamed)
    assert consume_new(world, model) == ["completed"] and model.sent == []
    assert checklist_state(world, checklist_id)["state"] == "analyzed"


@pytest.mark.parametrize("crash", [False, True])
def test_a_replan_batch_answered_badly_keeps_the_old_plans_of_its_rows(world, crash):
    checklist_id = analyzed(world, rows=6)
    old = plans(world, checklist_id)
    old_hash = checklist_state(world, checklist_id)["plan_hash"]
    analyze(world, checklist_id, key="again")
    bad = ChecklistAnalysisResponse(
        request_hash="a" * 64, output=ChecklistAnalysis(rows=[plan_for(9999)]))
    model = CrashingModel() if crash else Model(responses=[bad, bad])
    assert consume_new(world, model) == ["batch_failed"]
    assert plans(world, checklist_id) == old
    detail = checklist_state(world, checklist_id)
    assert (detail["state"], detail["plan_hash"], detail["failure_reason"]) == (
        "analyzed", old_hash, None)
    progress = world.client.get(f"{BASE}/{checklist_id}/analysis").json()
    assert [b["state"] for b in progress["batches"]] == ["failed"]
    reason = "analysis_error" if crash else "invalid_output"
    assert progress["batches"][0]["failure_reason"] == reason
    # the overall state keeps the existing rule: only an abort is `failed`
    assert (progress["state"], progress["replan"]) == ("completed", True)


def test_a_first_analysis_batch_answered_badly_still_turns_its_rows_manual(world):
    checklist_id = make_checklist(world, rows=6)
    analyze(world, checklist_id)
    assert consume_new(world, CrashingModel()) == ["batch_failed"]
    assert {p["manual_reason"] for p in plans(world, checklist_id).values()} == {"analysis_failed"}
    assert checklist_state(world, checklist_id)["state"] == "analyzed"


def test_a_second_request_while_planning_again_is_refused_and_so_is_an_edit(world):
    checklist_id = analyzed(world, rows=6)
    analyze(world, checklist_id, key="again")
    other = analyze(world, checklist_id, key="second")
    assert (other.status_code, other.json()["detail"]["code"]) == (409, "invalid_transition")
    refused = edit(world, checklist_id, item(sorted(plans(world, checklist_id))[0]))
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "not_analyzed")
    assert checklist_state(world, checklist_id)["state"] == "analyzing"
    assert count(world, ChecklistAnalysisModel) == 2  # the first analysis and this replan



# ---- the target page (decision D20) -------------------------------------------------------------

def analyze_page(world, checklist_id, key="key-1", accept=True):
    return analyze(world, checklist_id, key=key, accept=accept, read_page=None)


PAGE_OUTLINE = '- banner:\n  - link "App Store"\n  - button "Đăng Ký"'


def page_runs(world) -> list[TestRunModel]:
    with world.factory() as session:
        cases = {
            case.id for case in session.scalars(select(TestCaseModel))
            if case.specification.get("purpose") == "checklist_page"
        }
        return [run for run in session.scalars(select(TestRunModel)) if run.test_case_id in cases]


def finish_page(world, outline=PAGE_OUTLINE, status="passed", runs=None) -> None:
    note = {"type": "AUTOAT_PAGE", "description": json.dumps({"outline": outline})}
    with world.factory.begin() as session:
        for run in page_runs(world) if runs is None else runs:
            stored = session.get(TestRunModel, run.id)
            stored.status = status
            stored.result = {"runner_metadata": {"tests": [
                {"title": "scan@desktop", "status": status, "annotations": [note]}]}}


def consume_like_the_worker(world, model, **overrides) -> tuple[list[str], list[float]]:
    """One publisher pass with the job worker's own wiring (page reader, canceller) and a
    scripted model; the second value lists the waits the processor asked for."""
    waits: list[float] = []

    async def no_sleep(seconds: float) -> None:
        waits.append(seconds)

    async def go():
        with world.factory() as session:
            processor = checklist_analysis_processor(session, world.factory, world.settings)
            processor._model_factory = lambda *_: model
            processor._readiness = world.ready
            processor._sleep = no_sleep
            for name, value in overrides.items():
                setattr(processor, name, value)
            outcomes = [
                await processor.execute(event)
                for event in SqlAlchemyOutboxEventRepository(session).list_unpublished(100)
            ]
            session.commit()
        return outcomes

    return asyncio.run(go()), waits


def pages_sent(model) -> list[dict | None]:
    return [json.loads(payload).get("page") for _, payload in model.calls]


def progress(world, checklist_id) -> dict:
    return world.client.get(f"{BASE}/{checklist_id}/analysis").json()


class Recording(Model):
    def __init__(self):
        super().__init__()
        self.calls = []

    async def analyze(self, job_id, payload):
        self.calls.append((job_id, payload))
        return await super().analyze(job_id, payload)


def test_a_request_also_creates_the_one_run_that_reads_the_target_page(world):
    checklist_id = make_checklist(world)
    body = analyze_page(world, checklist_id).json()
    assert (body["page"], body["page_reason"]) == ("pending", None)
    assert [batch["page"] for batch in body["batches"]] == [None, None]
    (run,) = page_runs(world)
    assert run.status == "queued"
    with world.factory() as session:
        case = session.get(TestCaseModel, run.test_case_id)
        stored = session.get(TestRunModel, run.id)
        assert case.specification["playwright_test_source"] == render_page_spec(ORIGIN + "/")
        assert case.specification["checklist_id"] == checklist_id
        request = stored.request
    assert request["target_url"].rstrip("/") == ORIGIN
    assert request["runner_config"]["allowed_origins"] == [ORIGIN]
    assert request["runner_config"]["playwright_test_source"] == render_page_spec(ORIGIN + "/")
    assert [o["page"] for o in outputs(world)] == ["requested", "requested"]
    assert audits(world).count("checklist.page.requested") == 1


def test_the_same_request_again_creates_no_second_page_run(world):
    checklist_id = make_checklist(world, rows=5)
    first = analyze_page(world, checklist_id)
    assert analyze_page(world, checklist_id).json() == first.json()
    assert len(page_runs(world)) == 1


def test_a_request_can_leave_the_page_alone(world):
    checklist_id = make_checklist(world, rows=5)
    response = analyze(world, checklist_id, key="k", read_page=False)
    assert response.status_code == 202
    assert (response.json()["page"], response.json()["page_reason"]) == ("off", "not_asked")
    assert page_runs(world) == [] and "checklist.page.requested" not in audits(world)
    assert outputs(world)[0]["page_off"] == "not_asked" and "page" not in outputs(world)[0]
    model = Recording()
    assert consume_like_the_worker(world, model) == (["completed"], [])
    assert pages_sent(model) == [None]
    assert progress(world, checklist_id)["page"] == "off"


@pytest.mark.parametrize("value", ["false", "yes", 0, 1, None, [False]])
def test_only_a_json_boolean_is_accepted_for_read_page(world, value):
    checklist_id = make_checklist(world, rows=5)
    response = world.client.post(
        f"{BASE}/{checklist_id}/analysis",
        json={"accept_text_transfer": True, "read_page": value},
        headers={"Idempotency-Key": "k"})
    assert response.status_code == 422
    assert count(world, ChecklistAnalysisModel) == 0 and page_runs(world) == []


def test_the_setting_turns_page_reading_off_for_every_request(world):
    world.settings = make_settings(
        world.settings.codex_bridge_host_spool, checklist_page_grounding=False)
    checklist_id = make_checklist(world, rows=5)
    body = analyze_page(world, checklist_id).json()
    assert (body["page"], body["page_reason"]) == ("off", "disabled")
    assert page_runs(world) == []


def test_a_target_outside_the_allowed_origins_is_planned_without_its_page(world):
    checklist_id = make_checklist(world, rows=5)
    with world.factory.begin() as session:
        policy = session.scalar(select(ProjectExecutionPolicyModel))
        policy.allowed_origins = ["https://other.test"]
    body = analyze_page(world, checklist_id).json()
    assert body["state"] == "running"  # not a refusal: the checklist text is still planned
    assert (body["page"], body["page_reason"]) == ("off", "target_origin_not_allowed")
    assert page_runs(world) == []


def test_a_refused_request_creates_no_page_run(world):
    checklist_id = make_checklist(world, rows=5)
    assert analyze_page(world, checklist_id, accept=False).status_code == 422
    world.ready.value = world.ready.value.model_copy(update={"online": False})
    assert analyze_page(world, checklist_id, key="k2").status_code == 409
    assert page_runs(world) == [] and count(world, OutboxEventModel) == 0


def test_every_batch_gets_the_outline_once_the_page_run_has_finished(world):
    checklist_id = make_checklist(world)
    analyze_page(world, checklist_id)
    finish_page(world)
    model = Recording()
    outcomes, waits = consume_like_the_worker(world, model)
    assert outcomes == ["completed", "completed"] and waits == []
    assert pages_sent(model) == [{"outline": PAGE_OUTLINE, "cut": False}] * 2
    status = progress(world, checklist_id)
    assert (status["state"], status["page"], status["page_reason"]) == ("completed", "read", None)
    assert [batch["page"] for batch in status["batches"]] == ["read", "read"]
    assert [o["page"] for o in outputs(world)] == ["read", "read"]
    assert PAGE_OUTLINE not in json.dumps(outputs(world))  # counts only, never page content


def test_a_batch_waits_for_a_page_run_that_is_still_going(world):
    checklist_id = make_checklist(world, rows=5)
    analyze_page(world, checklist_id)
    seen = []

    def reader(tenant_id, key):
        seen.append(key)
        if len(seen) == 3:
            finish_page(world)
        with world.factory() as fresh:
            return SqlAlchemyChecklistRepository(fresh).run_by_key(tenant_id, key)

    model = Recording()
    outcomes, waits = consume_like_the_worker(world, model, _read_page_run=reader)
    assert outcomes == ["completed"] and waits == [PAGE_POLL_SECONDS] * 2
    assert len(set(seen)) == 1 and seen[0].startswith(f"checklist-page:{checklist_id}:")
    assert pages_sent(model) == [{"outline": PAGE_OUTLINE, "cut": False}]
    assert progress(world, checklist_id)["page"] == "read"


def test_a_page_that_is_not_read_in_time_is_dropped_and_its_queued_run_cancelled(world):
    world.settings = make_settings(
        world.settings.codex_bridge_host_spool, checklist_page_wait_seconds=0)
    checklist_id = make_checklist(world)
    analyze_page(world, checklist_id)
    model = Recording()
    outcomes, waits = consume_like_the_worker(world, model)
    assert outcomes == ["completed", "completed"] and waits == []
    assert pages_sent(model) == [None, None]
    status = progress(world, checklist_id)
    assert (status["state"], status["checklist_state"]) == ("completed", "analyzed")
    assert (status["page"], [batch["page"] for batch in status["batches"]]) == (
        "missing", ["missing", "missing"])
    (run,) = page_runs(world)
    assert run.status == "cancelled"  # it will not open the page for nothing later
    assert all(plan is not None for plan in plans(world, checklist_id).values())


@pytest.mark.parametrize("status", ["failed", "errored"])
def test_a_page_run_that_failed_does_not_stop_the_planning(world, status):
    checklist_id = make_checklist(world, rows=5)
    analyze_page(world, checklist_id)
    with world.factory.begin() as session:
        stored = session.get(TestRunModel, page_runs(world)[0].id)
        stored.status = status
        stored.result = {"runner_metadata": {"tests": [
            {"title": "scan@desktop", "status": "failed", "annotations": []}]}}
    model = Recording()
    assert consume_like_the_worker(world, model)[0] == ["completed"]
    assert pages_sent(model) == [None]
    assert progress(world, checklist_id)["page"] == "missing"
    assert checklist_state(world, checklist_id)["state"] == "analyzed"


def test_a_request_that_is_aborted_cancels_its_page_run_while_still_queued(world):
    checklist_id = make_checklist(world, rows=10)
    analyze_page(world, checklist_id)
    break_policy_disabled(world)
    model = Recording()
    assert consume_like_the_worker(world, model) == (["failed"], []) and model.calls == []
    assert checklist_state(world, checklist_id)["state"] == "parsed"
    assert [run.status for run in page_runs(world)] == ["cancelled"]


def test_a_superseded_request_cancels_its_own_page_run_and_leaves_the_new_one(world):
    checklist_id = make_checklist(world, rows=6)
    analyze_page(world, checklist_id, key="r1")
    (old,) = page_runs(world)
    force_state(world, checklist_id, "parsed")  # request r1 lost the checklist, its event stays
    assert analyze_page(world, checklist_id, key="r2").status_code == 202
    (new,) = [run for run in page_runs(world) if run.id != old.id]
    finish_page(world, runs=[new])
    model = Recording()
    outcomes, _ = consume_like_the_worker(world, model)
    assert sorted(outcomes) == ["already_processed", "completed"]
    assert pages_sent(model) == [{"outline": PAGE_OUTLINE, "cut": False}]
    by_id = {run.id: run.status for run in page_runs(world)}
    assert (by_id[old.id], by_id[new.id]) == ("cancelled", "passed")


def test_the_last_batch_cancels_a_page_run_that_no_batch_waited_for(world):
    checklist_id = analyzed(world, rows=4)
    numbers = sorted(plans(world, checklist_id))
    edit(world, checklist_id, *(item(number) for number in numbers[:-1]))
    analyze_page(world, checklist_id, key="again")
    queued = page_runs(world)
    assert [run.status for run in queued] == ["queued"]
    # every remaining row becomes a person's row before the event is consumed: nothing to send
    with world.factory.begin() as session:
        for row in session.scalars(select(ChecklistRowModel)):
            row.plan_source = "human"
    model = Recording()
    outcomes, waits = consume_like_the_worker(world, model)
    assert "completed" in outcomes and model.calls == [] and waits == []
    assert [run.status for run in page_runs(world)] == ["cancelled"]


def test_one_batch_with_the_page_and_one_without_is_reported_as_partial(world):
    checklist_id = make_checklist(world)
    analyze_page(world, checklist_id)
    calls = []

    def reader(tenant_id, key):
        calls.append(key)
        if len(calls) == 1:
            return None  # the first batch finds no run; the second one finds it finished
        with world.factory() as fresh:
            return SqlAlchemyChecklistRepository(fresh).run_by_key(tenant_id, key)

    finish_page(world)
    model = Recording()
    consume_like_the_worker(world, model, _read_page_run=reader)
    assert [page is not None for page in pages_sent(model)] == [False, True]
    status = progress(world, checklist_id)
    # the two events are consumed in no fixed order, so either batch may be the one without it
    assert (status["page"], sorted(b["page"] for b in status["batches"])) == (
        "partial", ["missing", "read"])


def test_planning_again_reads_the_page_again_with_its_own_run(world):
    checklist_id = make_checklist(world, rows=5)
    analyze_page(world, checklist_id)
    finish_page(world)
    consume_like_the_worker(world, Model())
    assert (len(page_runs(world)), progress(world, checklist_id)["page"]) == (1, "read")
    body = analyze_page(world, checklist_id, key="again").json()
    assert (body["replan"], body["page"]) == (True, "pending")
    assert len(page_runs(world)) == 2
    finish_page(world, outline='- link "Mới"')
    model = Recording()
    # the event of the first analysis is still in the queue of this fixture: it is skipped
    assert sorted(consume_like_the_worker(world, model)[0]) == ["already_processed", "completed"]
    assert pages_sent(model) == [{"outline": '- link "Mới"', "cut": False}]


# ---- planning from the page map (plan checklist-scan-first, phase 5) ----------------------------
# The first test below was written before the map was wired in: it records what a checklist with
# no map ends as, and must keep passing unchanged.


def rows_of(world, checklist_id) -> list[dict]:
    return world.client.get(f"{BASE}/{checklist_id}/rows").json()["items"]


def no_check_rows(n: int) -> RowPlan:
    return RowPlan(row_no=n, row_class="manual", confidence=0.9, manual_reason="no_question")


@pytest.mark.parametrize("decide", [plan_for, no_check_rows], ids=["check rows", "no check rows"])
def test_without_a_map_the_end_state_is_what_it_was_before_the_scan(world, decide):
    checklist_id = make_checklist(world, rows=6)
    analyze(world, checklist_id)
    assert consume(world, Model(decide=decide)) == ["completed"]
    body = checklist_state(world, checklist_id)
    assert (body["state"], body["resolved_plan_hash"], body["failure_reason"]) == (
        "analyzed", None, None)
    assert body["plan_hash"] is not None
    assert [row["resolve"] for row in rows_of(world, checklist_id)] == [None] * 6
    assert not [action for action in audits(world) if "resolve" in action]
    with world.factory() as session:
        assert session.get(ChecklistModel, checklist_id).page_map is None
    assert page_runs(world) == []


# -- the scan finished: a map, codes in the answer, rows found without a run ---------------------


def code_of_element(role, name, region, n=0):
    return element_id(role, name, region, n)


NAV = code_of_element("link", "Liên hệ", "navigation")
FOOT = code_of_element("link", "Liên hệ", "contentinfo")
BUY = code_of_element("button", "Mua ngay", "main")
CART = code_of_element("button", "Thêm vào giỏ", "main")
PRODUCTS = "/api/scan/products"


def scan_elements(crop=True):
    return [
        scan_el("Liên hệ", "link", "navigation", within="navigation", crop="c1" if crop else None),
        scan_el("Liên hệ", "link", "contentinfo", within="contentinfo"),
        scan_el("Mua ngay", "button", "main"),
        scan_el("Thêm vào giỏ", "button", "main", unique=False),
        scan_el("Thêm vào giỏ", "button", "main", unique=False),
    ]


def finish_scan(world, *, desktop=None, mobile=None, crop=True, status="passed", runs=None):
    """Record what the worker would have for the scan run(s): both tests, the outline, and (with
    `crop`) the picture of the first link. `mobile=False` is a mobile test that failed."""
    requests = [scan_call(PRODUCTS, fields=["data.shop.name"])]
    elements = scan_elements(crop) if desktop is None else desktop
    seen = scan_note("desktop", elements, requests)
    tests = [scan_test(
        "desktop", seen, attachments=[("c1", "scan@desktop-c1")] if crop else [],
        notes=[{"type": SCAN_NOTE, "description": json.dumps(seen)}, outline_note(PAGE_OUTLINE)])]
    if mobile is False:
        tests.append(scan_test("mobile", {}, status="failed", notes=[]))
    else:
        tests.append(scan_test("mobile", scan_note(
            "mobile", scan_elements(False) if mobile is None else mobile, requests)))
    pictures = {}
    waiting = [run for run in page_runs(world) if run.status == "queued"]
    with world.factory.begin() as session:
        for run in waiting if runs is None else runs:
            stored = session.get(TestRunModel, run.id)
            stored.status, stored.result = status, {"runner_metadata": {"tests": tests}}
            if crop:
                pictures[run.id] = uuid4()
                session.add(ArtifactModel(
                    id=pictures[run.id], tenant_id=TENANT, run_id=run.id, kind="scan@desktop-c1",
                    uri="mem://c1", checksum="0" * 64, size=1, content_type="image/jpeg"))
    return pictures


def chose(code, kind="viewport_visible", **params):
    return lambda n: RowPlan(
        row_no=n, row_class="check", confidence=0.9, check_kind=kind,
        target=TargetRef(element=code), params=params)


def on_page(kind, **params):
    return lambda n: RowPlan(
        row_no=n, row_class="check", confidence=0.9, check_kind=kind, params=params)


def by_words(n):
    return plan_for(n, check_kind="viewport_visible", target=TargetRef(role="button", name="Mua"),
                    params={})


def planned(world, *makers, rows=6, key="key-1", model=None, **scan):
    """Plan a checklist whose scan has finished: row k gets `makers[k](row_no)`, the rest are
    rows with nothing to check. Returns (checklist id, row numbers, the pictures by run)."""
    checklist_id = make_checklist(world, rows=rows)
    analyze_page(world, checklist_id, key=key)
    pictures = finish_scan(world, **scan)
    numbers = sorted(row["row_no"] for row in rows_of(world, checklist_id))
    table = {n: (makers[i](n) if i < len(makers) else no_check_rows(n))
             for i, n in enumerate(numbers)}
    model = model or Recording()
    model.decide = table.__getitem__
    consume_like_the_worker(world, model)
    return checklist_id, numbers, pictures


def stored_rows(world, checklist_id):
    with world.factory() as session:
        return list(session.scalars(
            select(ChecklistRowModel).where(ChecklistRowModel.checklist_id == checklist_id)
            .order_by(ChecklistRowModel.row_no)))


def resolve_documents(world, checklist_id) -> dict[int, dict | None]:
    return {row.row_no: row.resolve for row in stored_rows(world, checklist_id)}


def resolve_cases(world) -> int:
    with world.factory() as session:
        return sum(
            1 for case in session.scalars(select(TestCaseModel))
            if case.specification.get("purpose") == "checklist_resolve")


def found_row_kinds():
    return (
        chose(BUY), chose(NAV, "text_present", text="Liên hệ"), on_page("url_slug", slug="sp"),
        on_page("network_state", url_pattern=PRODUCTS, state="loading"),
    )


def test_every_row_the_map_finds_resolves_the_checklist_with_no_find_run(world):  # criterion 4
    checklist_id, numbers, pictures = planned(world, *found_row_kinds())
    body = checklist_state(world, checklist_id)
    assert body["state"] == "resolved"
    assert body["resolved_plan_hash"] == body["plan_hash"] and body["plan_hash"]
    assert (count(world, TestRunModel), resolve_cases(world)) == (1, 0)  # only the scan run
    assert "checklist.resolve.from_map" in audits(world)
    documents = resolve_documents(world, checklist_id)
    buy, nav, slug, network = (documents[n] for n in numbers[:4])
    assert buy["desktop"] == {
        "count": 1, "tag": "a", "name": "Mua ngay", "html_excerpt": "", "source": "scan",
        "element": BUY, "crop": None, "facts": buy["desktop"]["facts"]}
    assert buy["mobile"]["source"] == "scan" and buy["mobile"]["element"] == BUY
    ((scan_run, picture),) = pictures.items()
    assert nav["desktop"]["crop"] == {"run_id": str(scan_run), "artifact_id": str(picture)}
    assert nav["mobile"]["crop"] is None  # a missing picture is not an error
    assert (slug["desktop"]["tag"], slug["desktop"]["name"], slug["mobile"]["count"]) == (
        "page", "Trang chủ", 1)
    assert network["desktop"]["requests"] == [PRODUCTS] and network["mobile"]["count"] == 1
    assert [documents[n] for n in numbers[4:]] == [None, None]  # rows with nothing to check
    with world.factory() as session:
        rows = list(session.scalars(select(ChecklistRowModel)))
        assert unresolved_rows(rows) == []
        stored = session.get(ChecklistModel, checklist_id)
        assert stored.page_map["run_id"] == str(page_runs(world)[0].id)
    scan = progress(world, checklist_id)["scan"]
    assert scan == {
        "state": "done", "scanned_at": scan["scanned_at"], "elements": 5, "requests": 1,
        "viewports": {"desktop": True, "mobile": True}, "truncated": False, "reason": None}
    assert scan["scanned_at"] is not None


def test_a_missing_picture_changes_nothing_about_the_state(world):
    checklist_id, numbers, _ = planned(world, *found_row_kinds(), crop=False)
    assert checklist_state(world, checklist_id)["state"] == "resolved"
    assert resolve_documents(world, checklist_id)[numbers[1]]["desktop"]["crop"] is None


def test_a_map_and_only_page_level_rows_or_none_at_all_is_resolved(world):
    checklist_id, _, _ = planned(world, on_page("url_slug", slug="sp"))
    assert checklist_state(world, checklist_id)["state"] == "resolved"
    other, _, _ = planned(world, rows=7)  # nothing but rows with nothing to check
    assert checklist_state(world, other)["state"] == "resolved"


@pytest.mark.parametrize(
    "unfound",
    [by_words, on_page("network_state", url_pattern="/api/other", state="loading")],
    ids=["a row described by hand", "a network row no request matches"],
)
def test_one_row_the_map_cannot_find_leaves_the_checklist_analyzed(world, unfound):
    checklist_id, numbers, _ = planned(world, chose(BUY), unfound)
    body = checklist_state(world, checklist_id)
    assert (body["state"], body["resolved_plan_hash"]) == ("analyzed", None)
    documents = resolve_documents(world, checklist_id)
    assert documents[numbers[0]]["desktop"]["source"] == "scan"
    assert documents[numbers[1]] is None  # it goes through the find-the-elements run
    assert (count(world, TestRunModel), resolve_cases(world)) == (1, 0)  # nothing started a run


def test_a_code_that_is_not_in_the_map_never_becomes_a_target(world):  # criterion 2
    checklist_id, numbers, _ = planned(
        world, chose("e_00000000"), chose(CART), chose(BUY))
    stored = plans(world, checklist_id)
    for number in numbers[:2]:  # an unknown code, and a code the map cannot pick out
        assert (stored[number]["row_class"], stored[number]["manual_reason"]) == (
            "manual", "target_missing")
        assert stored[number].get("target") is None
    assert stored[numbers[2]]["target"]["element"] == BUY
    body = checklist_state(world, checklist_id)
    assert body["state"] == "resolved"  # the two hand rows are not "unfound" rows
    with world.factory() as session:
        assert unresolved_rows(list(session.scalars(select(ChecklistRowModel)))) == []
    assert (count(world, TestRunModel), resolve_cases(world)) == (1, 0)


def test_the_elements_of_the_map_are_sent_with_every_batch(world):
    model = Recording()
    planned(world, chose(BUY), rows=70, model=model)
    assert len(model.calls) == 2
    for _, payload in model.calls:
        page = json.loads(payload)["page"]
        assert f'{BUY} button "Mua ngay" [main] shown: desktop+mobile' in page["elements"]
        assert PRODUCTS in page["requests"] and page["outline"] == PAGE_OUTLINE


def test_two_batches_of_one_scan_store_the_map_once_and_agree(world):
    checklist_id, _, _ = planned(world, chose(BUY), rows=70)
    assert checklist_state(world, checklist_id)["state"] == "resolved"
    (run,) = page_runs(world)
    with world.factory() as session:
        assert session.get(ChecklistModel, checklist_id).page_map["run_id"] == str(run.id)
    assert [o["scan"] for o in outputs(world)] == ["done", "done"]


def test_storing_the_same_scan_twice_changes_nothing_and_a_new_scan_replaces_it(world):
    checklist_id = make_checklist(world, rows=3)
    with world.factory.begin() as session:
        repository = SqlAlchemyChecklistRepository(session)
        checklist = session.get(ChecklistModel, checklist_id)
        first = MAP.model_dump(mode="json")
        repository.set_page_map(checklist, first)
        repository.set_page_map(checklist, {**first, "truncated": True})  # the same run
        assert checklist.page_map == first
        repository.set_page_map(checklist, {**first, "run_id": "run-2", "truncated": True})
        assert checklist.page_map["run_id"] == "run-2"


def test_the_mobile_scan_failing_sends_the_two_viewport_rows_the_old_way(world):  # criterion 9
    checklist_id, numbers, _ = planned(
        world, chose(BUY), chose(NAV, "cursor_on_hover", cursor="pointer"), mobile=False)
    documents = resolve_documents(world, checklist_id)
    assert documents[numbers[0]] is None  # runs on both viewports: the mobile one is unknown
    assert documents[numbers[1]]["desktop"]["source"] == "scan"
    assert documents[numbers[1]]["mobile"] == {"count": None, "reason": "not_applicable"}
    assert checklist_state(world, checklist_id)["state"] == "analyzed"
    scan = progress(world, checklist_id)["scan"]
    assert (scan["state"], scan["viewports"]) == ("partial", {"desktop": True, "mobile": False})
    desktop_only, _, _ = planned(
        world, chose(NAV, "cursor_on_hover", cursor="pointer"), rows=7, mobile=False)
    assert checklist_state(world, desktop_only)["state"] == "resolved"


@pytest.mark.parametrize("status", ["failed", "errored"])
def test_a_scan_that_failed_plans_the_way_it_used_to_and_has_no_map(world, status):  # criterion 9
    checklist_id = make_checklist(world, rows=5)
    analyze_page(world, checklist_id)
    finish_scan(world, status=status)
    model = Recording()
    consume_like_the_worker(world, model)
    assert pages_sent(model) == [None]  # a failed run is no source of anything sent
    body = checklist_state(world, checklist_id)
    assert (body["state"], body["resolved_plan_hash"]) == ("analyzed", None)
    assert [row["resolve"] for row in rows_of(world, checklist_id)] == [None] * 5
    scan = progress(world, checklist_id)["scan"]
    assert (scan["state"], scan["reason"], scan["elements"]) == ("failed", "run_failed", 0)
    with world.factory() as session:
        assert session.get(ChecklistModel, checklist_id).page_map is None
    assert world.client.get(f"{BASE}/{checklist_id}/page-map").status_code == 404


def test_a_scan_that_ran_out_of_time_is_not_a_map_either(world):  # criterion 9
    world.settings = make_settings(
        world.settings.codex_bridge_host_spool, checklist_page_wait_seconds=0)
    checklist_id = make_checklist(world, rows=5)
    analyze_page(world, checklist_id)
    consume_like_the_worker(world, Recording())
    scan = progress(world, checklist_id)["scan"]
    assert (scan["state"], scan["reason"]) == ("failed", "not_in_time")
    assert checklist_state(world, checklist_id)["state"] == "analyzed"


def test_a_checklist_that_never_scanned_says_so_and_goes_the_old_way(world):  # criterion 8
    checklist_id = analyzed(world, rows=5)
    assert progress(world, checklist_id)["scan"] == {
        "state": "none", "scanned_at": None, "elements": 0, "requests": 0, "viewports": {},
        "truncated": False, "reason": None}
    assert checklist_state(world, checklist_id)["state"] == "analyzed"
    edited = edit(world, checklist_id, item(sorted(plans(world, checklist_id))[0]))
    assert edited.json()["state"] == "analyzed"  # no map: an edit never resolves
    refused = edit(world, checklist_id, {"row_no": sorted(plans(world, checklist_id))[1], "plan": {
        "row_no": sorted(plans(world, checklist_id))[1], "row_class": "check",
        "confidence": 1.0, "check_kind": "viewport_visible", "params": {},
        "target": {"element": BUY}}})
    assert (refused.status_code, refused.json()["detail"]["reason"]) == (422, "target_missing")


def test_the_scan_is_running_until_the_page_run_is_read(world):
    checklist_id = make_checklist(world, rows=5)
    analyze_page(world, checklist_id)
    assert progress(world, checklist_id)["scan"]["state"] == "running"


def test_a_row_that_a_person_moves_to_another_element_stays_resolved_with_a_new_hash(world):
    checklist_id, numbers, _ = planned(world, *found_row_kinds())
    before = checklist_state(world, checklist_id)
    response = edit(world, checklist_id, {"row_no": numbers[0], "plan": {
        "row_no": numbers[0], "row_class": "check", "confidence": 1.0,
        "check_kind": "viewport_visible", "params": {},
        "target": {"element": NAV, "name": "tự gõ", "role": "button"}}})
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["state"], body["updated"]) == ("resolved", 1)
    assert body["plan_hash"] != before["plan_hash"]
    after = checklist_state(world, checklist_id)
    assert (after["state"], after["resolved_plan_hash"]) == ("resolved", body["plan_hash"])
    stored = plans(world, checklist_id)[numbers[0]]["target"]  # the map wins over typed words
    assert (stored["element"], stored["role"], stored["name"], stored["within"]) == (
        NAV, "link", "Liên hệ", "navigation")
    document = resolve_documents(world, checklist_id)[numbers[0]]
    assert (document["desktop"]["element"], document["desktop"]["source"]) == (NAV, "scan")
    assert (count(world, TestRunModel), resolve_cases(world)) == (1, 0)  # saving makes no run


def test_a_row_a_person_describes_by_hand_goes_back_to_the_find_step(world):
    checklist_id, numbers, _ = planned(world, *found_row_kinds())
    before = resolve_documents(world, checklist_id)
    response = edit(world, checklist_id, {"row_no": numbers[0], "plan": {
        "row_no": numbers[0], "row_class": "check", "confidence": 1.0,
        "check_kind": "viewport_visible", "params": {},
        "target": {"role": "button", "name": "Mua ngay"}}})
    assert (response.status_code, response.json()["state"]) == (200, "analyzed")
    after = resolve_documents(world, checklist_id)
    assert after[numbers[0]] is None  # the old document of the map is not left behind
    assert {n: after[n] for n in numbers[1:]} == {n: before[n] for n in numbers[1:]}
    assert (count(world, TestRunModel), resolve_cases(world)) == (1, 0)


def test_a_save_with_a_code_the_map_does_not_have_is_refused_and_creates_no_run(world):
    checklist_id, numbers, _ = planned(world, *found_row_kinds())
    before = (plans(world, checklist_id), checklist_state(world, checklist_id))
    for code in ("e_00000000", CART):
        refused = edit(world, checklist_id, {"row_no": numbers[0], "plan": {
            "row_no": numbers[0], "row_class": "check", "confidence": 1.0,
            "check_kind": "viewport_visible", "params": {}, "target": {"element": code}}})
        assert (refused.status_code, refused.json()["detail"]["reason"]) == (
            422, "target_missing"), code
    assert (plans(world, checklist_id), checklist_state(world, checklist_id)) == before
    assert (count(world, TestRunModel), resolve_cases(world)) == (1, 0)


def test_planning_again_keeps_a_persons_row_and_finds_it_again_in_the_new_map(world):
    checklist_id, numbers, _ = planned(world, chose(BUY), chose(NAV, "text_present", text="x"))
    edit(world, checklist_id, {"row_no": numbers[1], "plan": {
        "row_no": numbers[1], "row_class": "check", "confidence": 1.0,
        "check_kind": "viewport_visible", "params": {}, "target": {"element": NAV}}})
    kept = plans(world, checklist_id)[numbers[1]]
    body = analyze_page(world, checklist_id, key="again").json()
    assert (body["replan"], body["scan"]["state"]) == (True, "running")
    (new,) = [run for run in page_runs(world) if run.status == "queued"]
    # the button is gone from the page this time; the link is where it was
    without = scan_elements()[:2] + scan_elements()[3:]
    pictures = finish_scan(world, desktop=without, mobile=without)
    again = Recording()
    again.decide = chose(BUY)  # the model still points at the button
    consume_like_the_worker(world, again)
    now = plans(world, checklist_id)
    assert now[numbers[1]] == kept  # a person's row is not touched
    assert (now[numbers[0]]["row_class"], now[numbers[0]]["manual_reason"]) == (
        "manual", "target_missing")
    documents = resolve_documents(world, checklist_id)
    assert documents[numbers[0]] is None  # the document of the old map went with the old plan
    assert documents[numbers[1]]["desktop"]["crop"] == {
        "run_id": str(new.id), "artifact_id": str(pictures[new.id])}
    with world.factory() as session:
        assert session.get(ChecklistModel, checklist_id).page_map["run_id"] == str(new.id)
    resolved = checklist_state(world, checklist_id)
    assert resolved["state"] == "resolved" and resolved["resolved_plan_hash"]
    assert (count(world, TestRunModel), resolve_cases(world)) == (2, 0)  # two scans, no find run


def test_planning_again_when_the_new_scan_fails_leaves_no_map_of_the_old_page(world):
    checklist_id, numbers, _ = planned(world, *found_row_kinds())
    assert checklist_state(world, checklist_id)["state"] == "resolved"
    analyze_page(world, checklist_id, key="again")
    finish_scan(world, status="failed")
    consume_like_the_worker(world, Recording())  # the model answers with described targets
    body = checklist_state(world, checklist_id)
    assert (body["state"], body["resolved_plan_hash"] != body["plan_hash"]) == ("analyzed", True)
    with world.factory() as session:
        assert session.get(ChecklistModel, checklist_id).page_map is None
    assert world.client.get(f"{BASE}/{checklist_id}/page-map").status_code == 404
    assert set(resolve_documents(world, checklist_id).values()) == {None}
    scan = progress(world, checklist_id)["scan"]
    assert (scan["state"], scan["reason"]) == ("failed", "run_failed")


def test_planning_again_while_the_old_scan_still_runs_creates_exactly_one_new_run(world):
    checklist_id = analyzed(world, rows=4)
    analyze_page(world, checklist_id, key="again")
    assert len(page_runs(world)) == 1
    consume_like_the_worker(world, Recording())
    with world.factory.begin() as session:
        session.get(TestRunModel, page_runs(world)[0].id).status = "running"  # still going
    again = analyze_page(world, checklist_id, key="third")
    assert again.status_code == 202, again.text
    assert len(page_runs(world)) == 2
    assert sorted(run.status for run in page_runs(world)) == ["queued", "running"]
    assert analyze_page(world, checklist_id, key="third").status_code == 202  # a replay
    assert len(page_runs(world)) == 2
