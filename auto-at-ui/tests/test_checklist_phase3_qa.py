# ruff: noqa: F811  (the imported `world` fixture is re-used as a test argument)
"""QA (phase 3, round 1): gaps left by the developer tests of the analysis and the table edit.

Developer tests prove each rule with a scripted model. These add: the bytes that really land in the
bridge spool (not only the payload), batch-size boundaries, idempotency across checklists and after
completion, no re-analysis that could wipe an approval, CSRF on the two new write routes, concurrent
requests, strictness of the consent flag, and edge values of the closed contract.
"""

import asyncio
import json
import math
import threading
from pathlib import Path
from uuid import uuid4

import pytest
from application.checklist_analysis import read_vision_policy
from application.checklist_analysis_events import ChecklistAnalysisEventProcessor
from application.checklist_bridge import ChecklistBridgeService
from auto_at.contracts.checklist_analysis import (
    ChecklistAnalysis,
    RowPlan,
    TargetRef,
    harden,
    manual_plan,
)
from auto_at.contracts.codex_bridge import CodexUsage
from checklist_workbook import Sheet, build_workbook
from domain.codex_bridge import BridgeProcessResult
from infrastructure.codex_bridge.checklist_model import ChecklistModelClient
from infrastructure.codex_bridge.checklist_spool import ChecklistSpool
from infrastructure.persistence.checklist_repository import SqlAlchemyChecklistRepository
from infrastructure.persistence.models import (
    AuditEventModel,
    ChecklistAnalysisModel,
    ChecklistRowModel,
)
from infrastructure.persistence.repositories import (
    SqlAlchemyAuditEventRepository,
    SqlAlchemyConfigurationRepository,
    SqlAlchemyOutboxEventRepository,
)
from pydantic import ValidationError
from sqlalchemy import select
from test_checklist_analysis_routes import (  # noqa: F401  (fixtures and helpers shared)
    BASE,
    ORIGIN,
    TENANT,
    Model,
    analyze,
    analyzed,
    audits,
    checklist_state,
    consume,
    count,
    edit,
    events,
    force_state,
    item,
    make_checklist,
    plans,
    world,
)

pytest_plugins = ["vision_trace_fixtures"]

SOURCE = ["Trang chủ", "Banner", "Nút Mua ngay", "Chuyển tới trang sản phẩm", ""]


def check_plan(**changes) -> RowPlan:
    fields = dict(row_no=3, row_class="check", confidence=0.9, check_kind="text_present",
                  target=TargetRef(text="Mua ngay"), params={"text": "Mua ngay"})
    return RowPlan(**(fields | changes))


def agent_plan(task, row_no=3) -> RowPlan:
    return RowPlan(row_no=row_no, row_class="agent", confidence=0.9, agent_task=task)


# ---- Q-BYTES: what the bridge spool really receives --------------------------------------------


class Snoop:
    """The bridge's CLI stand-in: records every file in the spool at the moment the job runs."""

    def __init__(self, root: Path):
        self.root, self.files, self.payloads = root, {}, []

    async def run(self, request, directory, payload, stop):
        for path in self.root.rglob("*"):
            if path.is_file():
                self.files[str(path.relative_to(self.root))] = path.read_bytes()
        self.payloads.append(payload)
        numbers = [row["row_no"] for row in json.loads(payload)["rows"]]
        return BridgeProcessResult(
            output=ChecklistAnalysis(rows=[manual_plan(n, 0.9, "other") for n in numbers]),
            usage=CodexUsage(input_tokens=10, output_tokens=5),
        )


def consume_through_the_spool(world, snoop: Snoop, spool: ChecklistSpool) -> list[str]:
    """Run the event consumer with the real control-plane model client and bridge service."""
    service = ChecklistBridgeService(spool, snoop)

    def model_factory(tenant_id, project_id, correlation_id, check):
        return ChecklistModelClient(
            settings=world.settings, tenant_id=tenant_id, project_id=project_id,
            correlation_id=correlation_id, check=check, spool=spool, poll_seconds=0.01)

    async def go():
        stop = asyncio.Event()

        async def serve():
            while not stop.is_set():
                await service.run_once()
                await asyncio.sleep(0.01)

        server = asyncio.create_task(serve())
        outcomes = []
        try:
            with world.factory() as session:
                def policy(tenant):
                    with world.factory() as fresh:
                        return read_vision_policy(
                            world.settings, SqlAlchemyConfigurationRepository(fresh), tenant)

                processor = ChecklistAnalysisEventProcessor(
                    SqlAlchemyChecklistRepository(session),
                    SqlAlchemyAuditEventRepository(session), world.settings,
                    read_policy=policy, readiness=world.ready, model_factory=model_factory,
                    read_page_run=lambda *_: None, cancel_page_run=lambda *_: None,)
                for event in SqlAlchemyOutboxEventRepository(session).list_unpublished(100):
                    outcomes.append(await asyncio.wait_for(processor.execute(event), 30))
                session.commit()
        finally:
            stop.set()
            await server
        return outcomes

    return asyncio.run(go())


def test_qa_bytes_in_the_spool_hold_no_note_result_filename_or_url(world):
    """Q-BYTES: markers in the note column, the result columns, the file name and the target URL
    are in no file of the spool and not in the prompt; the five text columns are (control)."""
    header = ["Trang", "Khu vực", "Item", "Nội dung", "Nhãn", "Desktop", "Mobile", "Ghi chú"]
    sheet = Sheet("Home", [header, [
        "P1", "A1", "I1", "C1", "L1", "KẾT_QUẢ_MARK", "KẾT_QUẢ_MARK", "GHI_CHÚ_MARK"]])
    checklist_id = make_checklist(
        world, data=build_workbook([sheet]), filename="TÊN_FILE_MARK.xlsx",
        url=ORIGIN + "/URL_MARK/")
    analyze(world, checklist_id)
    root = Path(world.settings.codex_bridge_container_spool)
    spool = ChecklistSpool(root / ".checklist", world.settings.codex_bridge_id, TENANT)
    snoop = Snoop(root)
    assert consume_through_the_spool(world, snoop, spool) == ["completed"]
    assert snoop.files, "the snoop saw no spool file; the test would prove nothing"
    everything = b"".join(snoop.files.values()) + b"".join(snoop.payloads)
    for marker in ("KẾT_QUẢ_MARK", "GHI_CHÚ_MARK", "TÊN_FILE_MARK", "URL_MARK"):
        assert marker.encode() not in everything, marker
    from agents.prompts.checklist_analysis import build_prompt
    prompt = build_prompt(snoop.payloads[0])
    for marker in ("KẾT_QUẢ_MARK", "GHI_CHÚ_MARK", "TÊN_FILE_MARK", "URL_MARK"):
        assert marker.encode() not in prompt
    document = json.loads(snoop.payloads[0])
    assert document["rows"] == [{"row_no": 2, "page": "P1", "area": "A1", "item": "I1",
                                 "content": "C1", "label": "L1"}]
    assert checklist_state(world, checklist_id)["state"] == "analyzed"


def test_qa_a_job_written_to_the_spool_is_scoped_and_leaves_no_row_text_after_it_completes(world):
    checklist_id = make_checklist(world, rows=3)
    analyze(world, checklist_id)
    root = Path(world.settings.codex_bridge_container_spool)
    spool = ChecklistSpool(root / ".checklist", world.settings.codex_bridge_id, TENANT)
    snoop = Snoop(root)
    consume_through_the_spool(world, snoop, spool)
    with world.factory() as session:
        sample = session.scalars(select(ChecklistRowModel.content)).first()
    leftovers = [p.read_bytes() for p in (root / ".checklist").rglob("*") if p.is_file()]
    assert sample and all(sample.encode() not in blob for blob in leftovers)
    assert not any((root / name).exists() for name in (".generation", ".vision"))


# ---- Q-BATCH: boundaries of the 35-row batch ---------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "sizes"), [(1, [1]), (35, [35]), (36, [35, 1]), (71, [35, 35, 1])])
def test_qa_batch_boundaries(world, rows, sizes):
    checklist_id = make_checklist(world, rows=rows)
    body = analyze(world, checklist_id).json()
    assert [b["rows"] for b in body["batches"]] == sizes
    assert body["rows_total"] == rows
    assert count(world, ChecklistAnalysisModel) == len(sizes)
    assert events(world) == len(sizes)
    assert consume(world, Model()) == ["completed"] * len(sizes)
    state = checklist_state(world, checklist_id)
    assert state["state"] == "analyzed" and state["plan_hash"]
    assert sorted(plans(world, checklist_id)) == sorted(
        r["row_no"] for r in world.client.get(f"{BASE}/{checklist_id}/rows").json()["items"])
    assert all(p is not None for p in plans(world, checklist_id).values())


# ---- Q-IDEM: idempotency and re-analysis -------------------------------------------------------


def test_qa_the_same_key_on_another_checklist_is_independent(world):
    first, second = make_checklist(world, rows=3), make_checklist(world, rows=4)
    assert analyze(world, first, key="same").status_code == 202
    assert analyze(world, second, key="same").status_code == 202
    assert count(world, ChecklistAnalysisModel) == 2 and events(world) == 2


def test_qa_a_replay_after_the_analysis_finished_queues_nothing_and_reports_the_result(world):
    checklist_id = make_checklist(world, rows=40)
    analyze(world, checklist_id, key="k")
    assert consume(world, Model()) == ["completed", "completed"]
    again = analyze(world, checklist_id, key="k")
    assert again.status_code == 202
    assert again.json()["state"] == "completed" and again.json()["checklist_state"] == "analyzed"
    assert count(world, ChecklistAnalysisModel) == 2 and events(world) == 2
    assert consume(world, Model()) == ["already_processed"] * 2  # events still unpublished: no call


# D18 (2026-12-22): a planned checklist may now be planned again, so only `running` (it holds run
# results being produced) and `analyzing` (a request is already in flight) refuse a new analysis.
@pytest.mark.parametrize(
    ("state", "code"), [("running", "checklist_running"), ("analyzing", "invalid_transition")]
)
def test_qa_a_new_analysis_cannot_start_while_a_run_or_another_analysis_is_in_flight(
    world, state, code
):
    checklist_id = analyzed(world, rows=5)
    force_state(world, checklist_id, state)
    before = (count(world, ChecklistAnalysisModel), events(world),
              plans(world, checklist_id))
    response = analyze(world, checklist_id, key="again")
    assert (response.status_code, response.json()["detail"]["code"]) == (409, code)
    assert checklist_state(world, checklist_id)["state"] == state
    assert (count(world, ChecklistAnalysisModel), events(world),
            plans(world, checklist_id)) == before


def test_qa_concurrent_requests_queue_exactly_one_set_of_batches(world):
    checklist_id = make_checklist(world, rows=40)
    codes = []

    def go(key):
        codes.append(analyze(world, checklist_id, key=key).status_code)

    threads = [threading.Thread(target=go, args=(k,)) for k in ("a", "a", "b", "c")]
    [t.start() for t in threads]
    [t.join(60) for t in threads]
    assert count(world, ChecklistAnalysisModel) == 2, codes
    assert events(world) == 2, codes
    assert sorted(codes)[0] == 202 and all(c in (202, 409) for c in codes), codes
    assert sum(1 for a in audits(world) if a.startswith("checklist.analysis.requested")) == 1


def test_qa_the_checklist_lock_returns_the_row_as_locked_not_as_first_loaded(world):
    """Q-LOCK: `_writable` reads the checklist, then locks it; a concurrent writer that commits in
    between must be seen, or two requests both pass the state check."""
    checklist_id = make_checklist(world, rows=3)
    with world.factory() as mine:
        repository = SqlAlchemyChecklistRepository(mine)
        seen = repository.get_checklist(TENANT, checklist_id)
        assert seen.state == "parsed"
        force_state(world, checklist_id, "analyzing")  # another request commits meanwhile
        locked = repository.lock_checklist(TENANT, checklist_id)
        assert locked.state == "analyzing"


def test_qa_r2_an_edit_racing_a_run_started_after_the_first_read_conflicts(world, monkeypatch):
    """Q-LOCK-EDIT (r2): the run starts between the first read and the lock of `edit_rows`."""
    checklist_id = analyzed(world, rows=3)
    row_no = sorted(plans(world, checklist_id))[0]
    before = (checklist_state(world, checklist_id)["plan_hash"], plans(world, checklist_id))
    original = SqlAlchemyChecklistRepository.get_checklist

    def read_then_start_run(self, tenant_id, found_id):
        found = original(self, tenant_id, found_id)
        force_state(world, checklist_id, "running")  # a concurrent request commits meanwhile
        return found

    monkeypatch.setattr(SqlAlchemyChecklistRepository, "get_checklist", read_then_start_run)
    response = edit(world, checklist_id, item(row_no))
    assert (response.status_code, response.json()["detail"]) == (409, {"code": "checklist_running"})
    assert (checklist_state(world, checklist_id)["plan_hash"], plans(world, checklist_id)) == before


# ---- Q-CSRF and the consent flag ---------------------------------------------------------------


def test_qa_both_new_write_routes_require_csrf_with_a_session_cookie(world):
    checklist_id = analyzed(world, rows=3)
    row_no = sorted(plans(world, checklist_id))[0]
    cookie = {"Cookie": "auto_at_session=token"}
    other = make_checklist(world, rows=4)
    before = (plans(world, checklist_id), checklist_state(world, checklist_id)["plan_hash"],
              count(world, AuditEventModel))
    put = world.client.put(f"{BASE}/{checklist_id}/rows", json={"rows": [item(row_no)]},
                           headers=cookie)
    assert put.status_code == 403
    mismatch = cookie | {"Cookie": "auto_at_session=token; auto_at_csrf=a", "X-CSRF-Token": "b"}
    assert world.client.put(f"{BASE}/{checklist_id}/rows", json={"rows": [item(row_no)]},
                            headers=mismatch).status_code == 403
    post = world.client.post(f"{BASE}/{other}/analysis", json={"accept_text_transfer": True},
                             headers=cookie | {"Idempotency-Key": "k"})
    assert post.status_code == 403
    assert events(world) == 1  # only the one of the first `analyzed` fixture
    assert (plans(world, checklist_id), checklist_state(world, checklist_id)["plan_hash"],
            count(world, AuditEventModel)) == before


@pytest.mark.parametrize("flag", ["true", "yes", 1, "1", "on"])
def test_qa_the_acknowledgement_must_be_the_boolean_true(world, flag):
    checklist_id = make_checklist(world, rows=3)
    response = world.client.post(
        f"{BASE}/{checklist_id}/analysis", json={"accept_text_transfer": flag},
        headers={"Idempotency-Key": "k"})
    assert response.status_code in (400, 422), (flag, response.status_code, response.text)
    assert count(world, ChecklistAnalysisModel) == 0 and events(world) == 0


# ---- Q-EDIT: table edit edges -------------------------------------------------------------------


def test_qa_edit_hash_is_deterministic_and_reverting_restores_it(world):
    checklist_id = analyzed(world, rows=4)
    row_no = sorted(plans(world, checklist_id))[0]
    original = dict(plans(world, checklist_id)[row_no])
    first = checklist_state(world, checklist_id)["plan_hash"]
    changed = edit(world, checklist_id, item(row_no)).json()["plan_hash"]
    assert changed != first
    restore = {"row_no": row_no, "plan": original}
    back = edit(world, checklist_id, restore)
    assert back.status_code == 200 and back.json()["plan_hash"] == first


def test_qa_a_decomposed_unicode_mutating_task_is_still_refused(world):
    checklist_id = analyzed(world, rows=3)
    row_no = sorted(plans(world, checklist_id))[0]
    import unicodedata
    task = unicodedata.normalize("NFD", "bấm nút Gửi")
    assert task != unicodedata.normalize("NFC", task)
    response = edit(world, checklist_id, item(row_no, row_class="agent", manual_reason=None,
                                              agent_task=task))
    assert response.status_code == 422
    assert response.json()["detail"]["reason"] == "agent_task_mutating"


def test_qa_a_persons_look_only_task_that_names_a_button_is_accepted(world):
    checklist_id = analyzed(world, rows=3)
    row_no = sorted(plans(world, checklist_id))[0]
    task = 'Check that the "Tải game" button is shown'
    response = edit(world, checklist_id, item(row_no, row_class="agent", manual_reason=None,
                                              agent_task=task))
    assert response.status_code == 200
    assert plans(world, checklist_id)[row_no]["agent_task"] == task


@pytest.mark.parametrize("body", [
    {"rows": [{"row_no": 0, "plan": {}}]},
    {"rows": [{"row_no": -1, "plan": {}}]},
    {"rows": [{"row_no": 2}]},
    {"rows": "x"},
    {"rows": [], "extra": 1},
])
def test_qa_malformed_edit_bodies_are_422_and_change_nothing(world, body):
    checklist_id = analyzed(world, rows=3)
    before = (plans(world, checklist_id), checklist_state(world, checklist_id)["plan_hash"])
    assert world.client.put(f"{BASE}/{checklist_id}/rows", json=body).status_code == 422
    assert (plans(world, checklist_id), checklist_state(world, checklist_id)["plan_hash"]) == before


def test_qa_more_than_500_edits_in_one_request_are_refused(world):
    checklist_id = analyzed(world, rows=3)
    body = {"rows": [item(2) for _ in range(501)]}
    assert world.client.put(f"{BASE}/{checklist_id}/rows", json=body).status_code == 422


def test_qa_a_long_vietnamese_agent_task_is_stored_whole_or_refused_never_cut(world):
    checklist_id = analyzed(world, rows=3)
    row_no = sorted(plans(world, checklist_id))[0]
    ok = "Mở menu Sản phẩm và đọc các mục hiện ra " * 3
    done = edit(world, checklist_id, item(row_no, row_class="agent", manual_reason=None,
                                          agent_task=ok))
    assert done.status_code == 200 and plans(world, checklist_id)[row_no]["agent_task"] == ok
    huge = edit(world, checklist_id, item(row_no, row_class="agent", manual_reason=None,
                                          agent_task="ế" * 5000))
    assert huge.status_code == 422
    assert plans(world, checklist_id)[row_no]["agent_task"] == ok


def test_qa_an_analysis_event_for_an_unknown_batch_is_dropped_without_a_crash(world):
    from application.checklist_analysis import EVENT_TYPE
    from domain.runs import OutboxEvent
    checklist_id = make_checklist(world, rows=2)
    analyze(world, checklist_id)
    ghost = OutboxEvent(
        id=uuid4(), tenant_id=TENANT, event_type=EVENT_TYPE, schema_version="v1",
        correlation_id=uuid4(), causation_id=None, idempotency_key="ghost",
        payload={"analysis_id": str(uuid4()), "checklist_id": checklist_id})

    async def go():
        with world.factory() as session:
            processor = ChecklistAnalysisEventProcessor(
                SqlAlchemyChecklistRepository(session), SqlAlchemyAuditEventRepository(session),
                world.settings, read_policy=lambda t: None, readiness=world.ready,
                model_factory=lambda *_: Model(),
                read_page_run=lambda *_: None, cancel_page_run=lambda *_: None,)
            return await processor.execute(ghost)

    assert asyncio.run(go()) == "already_processed"
    assert checklist_state(world, checklist_id)["state"] == "analyzing"


# ---- Q-CONTRACT: edge values of the closed contract (no database) -------------------------------


@pytest.mark.parametrize("confidence", [-0.1, 1.01, math.nan, math.inf, "high"])
def test_qa_confidence_outside_zero_to_one_is_not_a_valid_plan(confidence):
    with pytest.raises(ValidationError):
        check_plan(confidence=confidence)


@pytest.mark.parametrize("row_no", [0, -3])
def test_qa_row_numbers_start_at_one(row_no):
    with pytest.raises(ValidationError):
        check_plan(row_no=row_no)


@pytest.mark.parametrize("task", ["", "   "])
def test_qa_an_agent_task_must_say_something(task):
    try:
        plan = agent_plan(task)
    except ValidationError:
        return
    assert harden(plan, SOURCE, min_confidence=0.6).row_class == "manual", plan


def test_qa_an_unknown_check_kind_or_manual_reason_is_rejected():
    with pytest.raises(ValidationError):
        check_plan(check_kind="click_everything", params={})
    with pytest.raises(ValidationError):
        RowPlan(row_no=3, row_class="manual", confidence=0.9, manual_reason="because")


def test_qa_a_row_keeps_only_the_fields_of_its_one_class():
    mixed = RowPlan(row_no=3, row_class="manual", confidence=0.9, manual_reason="other",
                    check_kind="text_present", agent_task="Đọc menu")
    kept = harden(mixed, SOURCE, min_confidence=0.6)
    assert (kept.row_class, kept.check_kind, kept.agent_task, kept.params) == (
        "manual", None, None, {})
    mixed = RowPlan(row_no=3, row_class="agent", confidence=0.9, agent_task="Đọc menu",
                    manual_reason="other", check_kind="text_present")
    kept = harden(mixed, SOURCE, min_confidence=0.6)
    assert (kept.row_class, kept.check_kind, kept.manual_reason) == ("agent", None, None)


@pytest.mark.parametrize("task", ["Hãy GỬI form", "hãy đăng nhập", "Bấm 'Pay now'", "xóa bản ghi"])
def test_qa_vietnamese_and_english_mutating_tasks_are_refused_in_any_case(task):
    assert harden(agent_plan(task), SOURCE, min_confidence=0.6).manual_reason == (
        "agent_task_mutating")


@pytest.mark.xfail(strict=False, reason=(
    "observation: the keyword list holds only accented forms, so an answer written without "
    "diacritics is not caught by the post-check (the prompt asks for read-only tasks)"))
@pytest.mark.parametrize("task", ["Bam nut Gui form lien he", "Dang nhap bang tai khoan"])
def test_qa_unaccented_mutating_tasks_are_refused(task):
    assert harden(agent_plan(task), SOURCE, min_confidence=0.6).row_class == "manual"
