"""Phase 5 QA (r1): independent checks of the renderer, the sample corpus and the resolve flow.

Written by QA, not by the developer: markers go through every `check_kind` x viewport x mode,
the corpus is grepped with its own patterns, batching is checked as a property over seeded random
checklists, and the DB cases drive the real use cases (resolve, triage, report).
Cases that need PostgreSQL are skipped without the disposable fixture.
"""

import random
import re
import threading
from pathlib import Path

import pytest
from application.checklist_renderer import (
    CHECK_RENDERERS,
    MAX_BATCH_TESTS,
    MAX_BATCH_WEIGHT_MS,
    MAX_VALUE_CHARS,
    VIEWPORTS,
    RenderRow,
    render_checklist,
)
from application.runs import RecordDeterministicResult, RequestFailureTriage, RequestRunReport
from auto_at.contracts.checklist_analysis import RowPlan, TargetRef
from auto_at.contracts.execution import RunStatus, validate_playwright_test_source
from auto_at.contracts.execution import TestExecutionResult as ExecutionResult
from checklist_workbook import FAIL_TEXT, HEADER, Sheet, build_workbook
from infrastructure.persistence.models import (
    ChecklistResultModel,
    ChecklistRowModel,
    OutboxEventModel,
    TestCaseModel,
    TestRunModel,
)
from infrastructure.persistence.repositories import (
    SqlAlchemyAuditEventRepository,
    SqlAlchemyCatalogRepository,
    SqlAlchemyOutboxEventRepository,
    SqlAlchemyRunRepository,
)
from sqlalchemy import select
from test_checklist_analysis_routes import (  # noqa: F401  (fixtures and helpers)
    BASE,
    Model,
    analyze,
    consume,
    count,
    make_checklist,
    plan_for,
)
from test_checklist_analysis_routes import world as analysis_world  # noqa: F401

pytest_plugins = ["vision_trace_fixtures"]

CORPUS = Path(__file__).resolve().parents[1] / "packages/contracts/fixtures/checklist-specs"
URL = "http://task-target:7300/checklist"
MARK = "QAMARK5519"

# Parameters each kind needs to render.
PARAMS = {
    "text_present": {"text": "Tai ung dung"},
    "viewport_visible": {},
    "link_target_blank": {"href_contains": "facebook.com"},
    "cursor_on_hover": {"cursor": "pointer"},
    "style_on_hover": {"property": "color"},
    "attribute_literal": {"attribute": "type", "value": "email"},
    "seo_meta": {"meta": "description", "value": "Mo ta"},
    "url_slug": {"slug": "/checklist"},
    "carousel_autoplay": {"interval_ms": 3000},
    "network_state": {"url_pattern": "/api", "state": "empty", "expect_text": "Trong"},
    "request_ok": {},
    "image_loaded": {},
    "link_ok": {},
    "api_text_match": {"url_pattern": "/api/items", "field": "data.items[].name"},
}
PAGE_LEVEL = {"seo_meta", "url_slug", "network_state", "request_ok"}


def plan(row_no, kind, target=None, **params) -> RowPlan:
    if kind in PAGE_LEVEL:
        target = None
    elif target is None:
        target = TargetRef(role="link", name="Trang chu")
    return RowPlan(
        row_no=row_no, row_class="check", confidence=0.9, check_kind=kind, target=target,
        params={**PARAMS[kind], **params},
    )


def sources(rows, mode):
    rendering = render_checklist(rows, URL, mode)
    return [batch.source for batch in rendering.batches], rendering


# -- the marker: untyped places never reach the source -----------------------------------------


def test_qa_a_marker_in_the_area_or_untyped_plan_fields_never_reaches_any_kind_viewport_mode():
    rows = []
    for number, kind in enumerate(CHECK_RENDERERS, start=1):
        base = plan(number, kind)
        # `agent_task` / `manual_reason` are not read for a check row, but a model may fill them.
        loaded = base.model_copy(update={"agent_task": MARK})
        rows.append(RenderRow(number, MARK, loaded))
    for mode in ("resolve", "score"):
        texts, rendering = sources(rows, mode)
        assert {b.viewport for b in rendering.batches} == set(VIEWPORTS)
        assert texts and all(MARK not in text for text in texts), mode


TYPED_FIELDS = {
    "text": lambda: plan(1, "viewport_visible", TargetRef(text=f"A {MARK} b")),
    "role+name": lambda: plan(1, "viewport_visible", TargetRef(role="link", name=f"A {MARK} b")),
    "alt": lambda: plan(1, "viewport_visible", TargetRef(alt=f"A {MARK} b")),
    "label": lambda: plan(1, "viewport_visible", TargetRef(label=f"A {MARK} b")),
    "literal_id": lambda: plan(1, "viewport_visible", TargetRef(literal_id=f"a-{MARK}-b")),
    "param text": lambda: plan(1, "text_present", text=f"A {MARK} b"),
    "param href": lambda: plan(1, "link_target_blank", href_contains=f"{MARK}.com"),
    "param attr value": lambda: plan(1, "attribute_literal", value=f"{MARK}"),
    "param seo value": lambda: plan(1, "seo_meta", value=f"{MARK}"),
    "param slug": lambda: plan(1, "url_slug", slug=f"/{MARK}"),
}


@pytest.mark.parametrize("field", list(TYPED_FIELDS))
def test_qa_a_marker_in_a_typed_field_is_in_every_source_of_that_row_inside_a_literal(field):
    row = TYPED_FIELDS[field]()
    for mode in ("resolve", "score"):
        texts, _ = sources([RenderRow(1, "a", row)], mode)
        assert texts
        for text in texts:
            hits = [m.start() for m in re.finditer(MARK, text)]
            assert len(hits) <= 2  # at most the locator and the compared value
            for start in hits:  # always inside a double-quoted literal on its own line
                line = text[text.rfind("\n", 0, start) + 1: text.find("\n", start)]
                assert line.count('"', 0, line.find(MARK)) % 2 == 1, line


# -- escaping boundaries ------------------------------------------------------------------------


@pytest.mark.parametrize("length,rendered", [(MAX_VALUE_CHARS, True), (MAX_VALUE_CHARS + 1, False)])
def test_qa_the_value_limit_is_exact_for_the_target_and_the_params(length, rendered):
    value = "a" * length
    builders = (
        lambda: plan(1, "viewport_visible", TargetRef(text=value)),
        lambda: plan(1, "text_present", text=value),
        lambda: plan(1, "seo_meta", value=value),
    )
    for build in builders:
        if not rendered:
            try:
                row = build()
            except ValueError:  # the contract already refuses it: nothing can reach the renderer
                continue
        else:
            row = build()
        for mode in ("resolve", "score"):
            texts, rendering = sources([RenderRow(1, "a", row)], mode)
            if rendered:
                assert texts and not rendering.unrendered
            else:
                assert not texts and rendering.unrendered == {1: "source_rejected"}


def test_qa_vietnamese_quotes_newlines_and_blocked_words_render_and_pass_the_python_check():
    values = ['Đăng ký "ngay"', "dòng 1\ndòng 2", "net fetch process Worker", "it's `x` ${y}", "\\"]
    rows = [
        RenderRow(n, "a", plan(n, "text_present", TargetRef(text=v), text=v))
        for n, v in enumerate(values, start=1)
    ]
    for mode in ("resolve", "score"):
        texts, rendering = sources(rows, mode)
        assert texts and not rendering.unrendered
        for text in texts:
            validate_playwright_test_source(text)


# -- the corpus, grepped with QA's own patterns -------------------------------------------------

BANNED = re.compile(
    r"route\s*\.\s*continue|test\s*\.\s*(skip|fixme|fail|only)\b|\bclick\s*\(|\bdblclick\s*\(|"
    r"\bfill\s*\(|\bpress\s*\(|\btype\s*\(|\bcheck\s*\(|\buncheck\s*\(|\bsetInputFiles\s*\(|"
    r"\bdragTo\s*\(|\btap\s*\(|\.only\b|\.skip\b|\.fixme\b",
)


def corpus():
    return sorted(CORPUS.glob("*.spec.ts"))


def test_qa_the_corpus_has_both_modes_for_every_kind_and_viewport():
    names = {p.name for p in corpus()}
    assert len(names) >= 40
    for kind, renderer in CHECK_RENDERERS.items():
        for mode in ("resolve", "score"):
            for viewport in VIEWPORTS:
                name = f"{mode}-{kind}-{viewport}.spec.ts"
                assert (name in names) == (not (renderer.desktop_only and viewport == "mobile"))


def test_qa_no_corpus_file_has_a_banned_call_or_a_page_action():
    offenders = {
        p.name: BANNED.findall(p.read_text(encoding="utf-8")) for p in corpus()
    }
    assert {k: v for k, v in offenders.items() if v} == {}


def test_qa_resolve_specs_hold_no_scoring_assertion_and_score_specs_do():
    for path in corpus():
        text = path.read_text(encoding="utf-8")
        # `page-` is the spec that reads the target page when planning (D20): it only reads
        if path.name.startswith(("resolve-", "scan-")):
            assert "AUTOAT_ASSERT" not in text, path.name
            assert "expect(" not in text and "asserted(" not in text, path.name
        else:
            assert "AUTOAT_ASSERTED" in text, path.name


def test_qa_every_corpus_file_passes_the_python_source_check():
    for path in corpus():
        validate_playwright_test_source(path.read_text(encoding="utf-8"))


# -- batching as a property over seeded random checklists ----------------------------------------

KINDS = list(CHECK_RENDERERS)  # the dynamic kinds are registered since phase 10
EXTRA = {
    "carousel_autoplay": {"interval_ms": 3000},
    "network_state": {"url_pattern": "/api", "state": "empty", "expect_text": "Trong"},
}


def random_rows(rng, size):
    rows = []
    for number in range(1, size + 1):
        kind = rng.choice(KINDS)
        if kind in EXTRA:
            built = RowPlan(
                row_no=number, row_class="check", confidence=0.9, check_kind=kind,
                target=None if kind == "network_state" else TargetRef(text="Slide"),
                params=EXTRA[kind],
            )
        else:
            built = plan(number, kind)
        rows.append(RenderRow(number, f"area-{rng.randrange(4)}", built))
    return rows


@pytest.mark.parametrize("seed", range(8))
def test_qa_each_row_and_viewport_is_in_exactly_one_batch_and_limits_hold(seed):
    rng = random.Random(seed)
    rows = random_rows(rng, rng.choice([1, 7, 33, 120]))
    for mode in ("resolve", "score"):
        rendering = render_checklist(rows, URL, mode)
        seen: dict[tuple[int, str], int] = {}
        for batch in rendering.batches:
            assert 0 < len(batch.tests) <= MAX_BATCH_TESTS
            assert batch.weight_ms <= MAX_BATCH_WEIGHT_MS or len(batch.tests) == 1
            assert batch.source.count("\ntest(") == len(batch.tests)
            for name, number in zip(batch.tests, batch.row_nos, strict=True):
                assert name == f"r{number}@{batch.viewport}" and f'test("{name}"' in batch.source
                seen[(number, batch.viewport)] = seen.get((number, batch.viewport), 0) + 1
        assert set(seen.values()) <= {1}
        for row in rows:
            kind = row.plan.check_kind
            if kind not in CHECK_RENDERERS:
                assert not any(key[0] == row.row_no for key in seen)  # no test at all
                assert rendering.unrendered[row.row_no] == "kind_not_supported"
                continue
            assert (row.row_no, "desktop") in seen
            hover = CHECK_RENDERERS[kind].desktop_only
            assert ((row.row_no, "mobile") in seen) is (not hover)
            assert (row.row_no in rendering.mobile_na) is hover


# -- PostgreSQL: the whole flow --------------------------------------------------------------------


@pytest.fixture
def world(request):
    return request.getfixturevalue("analysis_world")


def marked_workbook(rows=6) -> bytes:
    """Four marker cells per row: item, content, label and the unmapped note column."""
    body = [list(HEADER)]
    for n in range(rows):
        body.append(
            ["Trang chủ", "Khu vực 1", f"{MARK}item{n}", f"{MARK}content{n}", f"{MARK}label{n}",
             FAIL_TEXT, FAIL_TEXT, f"{MARK}note{n}"]
        )
    return build_workbook([Sheet("Home", body)])


def post(world, checklist_id, key="k"):
    return world.client.post(f"{BASE}/{checklist_id}/resolve", headers={"Idempotency-Key": key})


def stored_sources(world):
    with world.factory() as session:
        return [c.specification["playwright_test_source"]
                for c in session.scalars(select(TestCaseModel))]


def test_qa_markers_in_item_content_label_and_note_reach_no_source(world):
    checklist_id = make_checklist(world, data=marked_workbook(), rows=6)
    analyze(world, checklist_id)
    consume(world, Model(lambda n: plan_for(n, check_kind="viewport_visible", params={},
                                            target=TargetRef(role="link", name="Mua ngay"))))
    with world.factory() as session:
        rows = list(session.scalars(select(ChecklistRowModel)))
        assert rows and all(MARK in (r.item + r.content + r.label) for r in rows)  # not vacuous
        rendered = [RenderRow(r.row_no, r.area, RowPlan.model_validate(r.plan)) for r in rows]
    assert post(world, checklist_id).status_code == 202
    stored = stored_sources(world)
    assert stored and all(MARK not in text for text in stored)
    score_texts, _ = sources(rendered, "score")
    assert score_texts and all(MARK not in text for text in score_texts)


def test_qa_a_marker_in_target_text_is_in_the_stored_source_once_per_test(world):
    checklist_id = make_checklist(world, rows=4)
    analyze(world, checklist_id)
    consume(world, Model(lambda n: plan_for(
        n, check_kind="viewport_visible", params={}, target=TargetRef(text=f"Mua {MARK}"))))
    post(world, checklist_id)
    for text in stored_sources(world):
        tests = text.count("\ntest(")
        assert text.count(MARK) == tests >= 1


def test_qa_posting_twice_with_new_keys_and_from_two_threads_makes_one_set_of_runs(world):
    checklist_id = make_checklist(world, rows=9)
    analyze(world, checklist_id)
    consume(world, Model())
    first = post(world, checklist_id, "a")
    assert first.status_code == 202
    runs_after_first = count(world, TestRunModel)
    outcomes = []

    def go(key):
        outcomes.append(post(world, checklist_id, key).status_code)

    workers = [threading.Thread(target=go, args=(f"t{i}",)) for i in range(2)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=60)
    assert all(code in (200, 202) for code in outcomes), outcomes
    assert count(world, TestRunModel) == runs_after_first
    assert count(world, TestCaseModel) == runs_after_first
    assert count(world, ChecklistResultModel) == 0


def finish(world, run_id, status):
    with world.factory.begin() as session:
        run = SqlAlchemyRunRepository(session).get("tenant-a", run_id)
        RecordDeterministicResult(SqlAlchemyRunRepository(session)).execute(
            "tenant-a",
            ExecutionResult(
                run_id=run.id, correlation_id=run.correlation_id, status=status,
                started_at="2026-11-29T00:00:00Z", completed_at="2026-11-29T00:00:01Z",
                summary="Done."))


def queue(world, run_id):
    """What the workflow does after a result: ask for triage and a report."""
    with world.factory.begin() as session:
        runs = SqlAlchemyRunRepository(session)
        run = runs.get("tenant-a", run_id)
        for use_case in (RequestFailureTriage, RequestRunReport):
            use_case(
                SqlAlchemyOutboxEventRepository(session), SqlAlchemyAuditEventRepository(session),
                None, SqlAlchemyCatalogRepository(session),
            ).execute(run)


def model_events(world, run_id):
    with world.factory() as session:
        keys = session.scalars(select(OutboxEventModel.idempotency_key))
        return sorted(k for k in keys if k.startswith((f"triage:{run_id}", f"run-report:{run_id}")))


@pytest.mark.parametrize("status", [RunStatus.FAILED, RunStatus.ERRORED, RunStatus.PASSED])
def test_qa_a_resolve_run_queues_no_triage_or_report_but_an_ordinary_run_does(world, status):
    checklist_id = make_checklist(world, rows=3)
    analyze(world, checklist_id)
    consume(world, Model())
    post(world, checklist_id)
    with world.factory() as session:
        resolve_runs = [r.id for r in session.scalars(select(TestRunModel))]
        purposes = {c.specification.get("purpose") for c in session.scalars(select(TestCaseModel))}
    assert resolve_runs and purposes == {"checklist_resolve"}
    for run_id in resolve_runs:
        finish(world, run_id, status)
        queue(world, run_id)
        assert model_events(world, run_id) == []
    # the same runs with the purpose removed: the model path is back (the contrast)
    with world.factory.begin() as session:
        for case in session.scalars(select(TestCaseModel)):
            case.specification = {k: v for k, v in case.specification.items() if k != "purpose"}
    for run_id in resolve_runs:
        queue(world, run_id)
        # a passed run asks for a report only (triage is for failures)
        expected = 1 if status is RunStatus.PASSED else 2
        assert len(model_events(world, run_id)) == expected, status
