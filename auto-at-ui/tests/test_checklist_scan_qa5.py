"""QA of plan checklist-scan-first phase 5: the real map, the whole flow, real score runs.

The map comes from a real Chromium run of the scan spec on the fixture page `/scan` (the worker
spec `workers/playwright/src/checklist-scan-qa5.spec.ts`, stage `scan`, saves
`reports/phase-05/real-run/scan-run.json`). Order of the QA runs:
  1. pytest -k "not verify"  (loads that file, writes page-map.json and the score specs)
  2. QA5_STAGE=score playwright test src/checklist-scan-qa5.spec.ts  (runs the specs in Chromium)
  3. pytest -k verify        (classifies what the runs wrote with the product's `classify_test`)
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from agents.checklist.analyzer import build_payload
from application.checklist_execution import classify_test, unresolved_rows
from application.checklist_map import PageMap, expand, merge_viewports
from application.checklist_renderer import RenderRow, render_checklist
from application.checklist_scan import parse_scan
from auto_at.contracts.checklist_analysis import RowPlan, TargetRef
from infrastructure.persistence.models import ArtifactModel, ChecklistModel, TestRunModel
from test_checklist_analysis_routes import (  # noqa: F401  (the fixture and its helpers)
    BASE,
    PRODUCTS,
    TENANT,
    Recording,
    analyze_page,
    audits,
    checklist_state,
    chose,
    consume_like_the_worker,
    count,
    make_checklist,
    no_check_rows,
    on_page,
    page_runs,
    progress,
    resolve_cases,
    resolve_documents,
    rows_of,
    stored_rows,
)
from test_checklist_analysis_routes import world as analysis_world  # noqa: F401

pytest_plugins = ["vision_trace_fixtures"]


@pytest.fixture
def world(analysis_world):  # noqa: F811
    return analysis_world

ROOT = Path(__file__).resolve().parents[1]
REAL = (
    ROOT / "plan/20261223-2140-checklist-scan-first/reports/phase-05/real-run"
)
NOW = datetime(2026, 12, 25, 9, 0, tzinfo=UTC)
MARKERS = (
    "SENTINEL-JSON-7f3a91", "SENTINEL-BODY-2c58d0", "SENTINEL-QUERY-91be64",
    "SENTINEL-COOKIE-d04e7a", "SENTINEL-HREF-3b6f12",
)


def marker_count(data: bytes | str) -> int:
    text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
    return sum(text.count(marker) for marker in MARKERS)


def scan_run() -> dict:
    path = REAL / "scan-run.json"
    assert path.exists(), "run the worker spec first (QA5_STAGE=scan)"
    return json.loads(path.read_text(encoding="utf-8"))


def real_scan():
    run = scan_run()
    artifacts = [(uuid4(), item["kind"]) for item in run["artifacts"]]
    result = {"runner_metadata": {"tests": run["tests"]}}
    return run, artifacts, parse_scan(result, artifacts)


def real_map() -> PageMap:
    _, _, data = real_scan()
    return merge_viewports(data.desktop, data.mobile, run_id=str(uuid4()), scanned_at=NOW)


def code(page_map: PageMap, name: str, region: str | None = None, role: str | None = None) -> str:
    found = [
        key for key, item in page_map.elements.items()
        if item.name == name and (region is None or item.region == region)
        and (role is None or item.role == role)
    ]
    assert len(found) == 1, (name, region, role, found)
    return found[0]


# -- (1) the real map ------------------------------------------------------------------------------


def test_qa5_01_real_map_from_the_fixture_page_scan():
    run, _, data = real_scan()
    assert marker_count(json.dumps(run, ensure_ascii=False)) == 0  # the worker's own output
    page_map = merge_viewports(data.desktop, data.mobile, run_id=str(uuid4()), scanned_at=NOW)
    REAL.mkdir(parents=True, exist_ok=True)
    (REAL / "page-map.json").write_text(
        json.dumps(page_map.model_dump(mode="json"), ensure_ascii=False, indent=1),
        encoding="utf-8")
    assert {name: info.scanned for name, info in page_map.viewports.items()} == {
        "desktop": True, "mobile": True}
    assert len(page_map.elements) == 26 and not page_map.truncated
    # criterion 1: the same link in nav and footer: two codes, each matches exactly one
    nav = page_map.elements[code(page_map, "Liên hệ", "navigation")]
    foot = page_map.elements[code(page_map, "Liên hệ", "contentinfo")]
    assert nav.name == foot.name and nav.within != foot.within
    for element in (nav, foot):
        assert element.unique == {"desktop": True, "mobile": True} and element.locator_ok
    # two buttons with the same name in one region are not unique; the unnamed ones are only counted
    twins = [e for e in page_map.elements.values() if e.name == "Thêm vào giỏ"]
    assert len(twins) == 2 and all(
        e.unique == {"desktop": False, "mobile": False} for e in twins)
    assert all(info.unnamed >= 2 for info in page_map.viewports.values())
    assert all(item.name.strip() for item in page_map.elements.values())
    # one picture per unique, shown element per viewport; the picture's artifact id is a real one
    assert sum(1 for e in page_map.elements.values() if e.crop.get("desktop")) > 10
    # an element of one viewport only
    menu = page_map.elements[code(page_map, "Mở menu")]
    assert (menu.unique["desktop"], menu.unique["mobile"]) == (False, True)
    assert {r.path for r in page_map.requests} >= {"/api/scan/products", "/api/scan/broken"}
    broken = next(r for r in page_map.requests if r.path == "/api/scan/broken")
    assert broken.fields == [] and broken.body_read is False


# -- (4) markers in the bytes sent -----------------------------------------------------------------


def test_qa5_02_marker_values_are_not_in_the_bytes_build_payload_makes():
    page_map = real_map()
    stored = page_map.model_dump(mode="json")
    assert marker_count(json.dumps(stored, ensure_ascii=False)) == 0
    rows = [
        type("Row", (), {"row_no": n, "page": "Trang chủ", "area": "Đầu trang",
                         "item": f"Mục {n}", "content": "Liên hệ", "label": ""})
        for n in (1, 2, 3)]
    payload = build_payload(rows, '- link "Liên hệ"', stored)
    document = json.loads(payload)
    assert document["page"]["elements"] and document["page"]["requests"]
    assert "/api/scan/products" in document["page"]["requests"]
    print("QA5 marker count in build_payload bytes:", marker_count(payload), len(payload))
    assert marker_count(payload) == 0


# -- (2) the whole flow with an invented bridge answer carrying real codes ---------------------


def finish_real_scan(world, *, runs=None):
    run, artifacts, _ = real_scan()
    tests, ids = run["tests"], {}
    with world.factory.begin() as session:
        waiting = [r for r in page_runs(world) if r.status == "queued"]
        for queued in waiting if runs is None else runs:
            stored = session.get(TestRunModel, queued.id)
            stored.status, stored.result = "passed", {"runner_metadata": {"tests": tests}}
            for item in artifacts:
                artifact_id = uuid4()
                ids[item[1]] = artifact_id
                session.add(ArtifactModel(
                    id=artifact_id, tenant_id=TENANT, run_id=queued.id, kind=item[1],
                    uri=f"mem://{item[1]}", checksum="0" * 64, size=1, content_type="image/jpeg"))
    return ids


def plan_with(world, *makers, rows=8, model=None):
    checklist_id = make_checklist(world, rows=rows)
    analyze_page(world, checklist_id)
    ids = finish_real_scan(world)
    numbers = sorted(row["row_no"] for row in rows_of(world, checklist_id))
    table = {n: (makers[i](n) if i < len(makers) else no_check_rows(n))
             for i, n in enumerate(numbers)}
    model = model or Recording()
    model.decide = table.__getitem__
    consume_like_the_worker(world, model)
    return checklist_id, numbers, model, ids


def real_codes():
    page_map = real_map()
    return (
        code(page_map, "Đăng ký nhận tin"), code(page_map, "Liên hệ", "navigation"),
        code(page_map, "Liên hệ", "contentinfo"))


def test_qa5_03_full_flow_every_row_found_goes_to_resolved_with_no_find_run(world):
    subscribe, nav, foot = real_codes()
    checklist_id, numbers, model, ids = plan_with(
        world, chose(subscribe), chose(nav, "text_present", text="Liên hệ"),
        chose(foot, "cursor_on_hover", cursor="pointer"),
        on_page("url_slug", slug="scan"),
        on_page("network_state", url_pattern=PRODUCTS, state="loading"))
    body = checklist_state(world, checklist_id)
    assert body["state"] == "resolved"
    assert body["resolved_plan_hash"] == body["plan_hash"] and body["plan_hash"]
    assert (count(world, TestRunModel), resolve_cases(world)) == (1, 0)  # criterion 4, D3
    assert "checklist.resolve.from_map" in audits(world)
    documents = resolve_documents(world, checklist_id)
    for n in numbers[:5]:
        for view in ("desktop", "mobile"):
            doc = documents[n][view]
            assert doc.get("source") == "scan" or doc.get("count") is None, (n, view, doc)
    first = documents[numbers[0]]["desktop"]
    assert first["element"] == subscribe and first["count"] == 1
    assert first["crop"]["artifact_id"] == str(ids["scan@desktop-c11"])  # a real artifact id
    # the checklist can be approved: nothing blocks (criterion 4 and 3)
    rows = stored_rows(world, checklist_id)
    assert unresolved_rows(rows) == []
    # every batch carried the elements and the requests, and no marker value
    assert model.calls
    sent = 0
    for _, payload in model.calls:
        document = json.loads(payload)
        assert f'{subscribe} button "Đăng ký nhận tin" [main] shown: desktop+mobile' in (
            document["page"]["elements"])
        sent += marker_count(payload)
    print("QA5 marker count in bytes sent to the model:", sent, "batches", len(model.calls))
    assert sent == 0
    scan = progress(world, checklist_id)["scan"]
    assert (scan["state"], scan["viewports"]) == ("done", {"desktop": True, "mobile": True})
    assert scan["elements"] == 26 and scan["truncated"] is False


def test_qa5_04_one_hand_described_row_or_an_unknown_code_keeps_it_analyzed(world):
    subscribe, _, _ = real_codes()
    by_hand = lambda n: RowPlan(  # noqa: E731
        row_no=n, row_class="check", confidence=0.9, check_kind="viewport_visible",
        target=TargetRef(role="button", name="Đăng ký nhận tin"), params={})
    checklist_id, numbers, _, _ = plan_with(world, chose(subscribe), by_hand)
    assert checklist_state(world, checklist_id)["state"] == "analyzed"
    documents = resolve_documents(world, checklist_id)
    assert documents[numbers[0]]["desktop"]["source"] == "scan" and documents[numbers[1]] is None
    assert (count(world, TestRunModel), resolve_cases(world)) == (1, 0)


def test_qa5_04b_an_unknown_code_never_becomes_a_target(world):  # criterion 2
    # an unknown code never becomes a target: a manual row, not a blocking one
    other, _, _, _ = plan_with(world, chose("e_abcdef12"))
    plan = {r.row_no: r.plan for r in stored_rows(world, other)}
    first = plan[sorted(plan)[0]]
    assert first["row_class"] == "manual" and first["manual_reason"] == "target_missing"
    assert unresolved_rows(stored_rows(world, other)) == []


def test_qa5_05_page_map_route_has_no_marker_no_locator_and_real_crops(world):
    checklist_id, _, _, ids = plan_with(world, chose(real_codes()[0]))
    response = world.client.get(f"{BASE}/{checklist_id}/page-map")
    assert response.status_code == 200
    print("QA5 marker count in page-map route JSON:", marker_count(response.text),
          len(response.text))
    assert marker_count(response.text) == 0
    body = response.json()
    assert len(body["elements"]) == 26 and len(body["requests"]) == 9
    for forbidden in ('"locator', '"box"', '"facts"', "getBy"):
        assert forbidden not in response.text, forbidden
    crop_ids = {
        str(e["crop"][v]["artifact_id"]) for e in body["elements"] for v in e["crop"]
        if e["crop"][v]}
    assert crop_ids and crop_ids <= {str(i) for i in ids.values()}
    with world.factory() as session:
        assert session.get(ChecklistModel, checklist_id).page_map["viewports"]["desktop"]["scanned"]
    (REAL / "page-map-route.json").write_text(
        json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")


# -- (3) score specs for the rows the map found ----------------------------------------------------

PLACEHOLDER = "http://qa5.fixture.test/"
CASES = [  # name, path on the fixture, the plan, what each viewport must give
    ("pass-scan", "/scan", dict(kind="viewport_visible"), "pass"),
    ("pass-text-scan", "/scan", dict(kind="text_present", params={"text": "Đăng ký nhận tin"}),
     "pass"),
    ("fail-scan", "/scan", dict(kind="text_present", params={"text": "Chữ không hề có trên trang"}),
     "fail"),
    ("dup", "/scan-changed?mode=dup", dict(kind="viewport_visible"), "target_unresolved"),
    ("gone", "/scan-changed?mode=gone", dict(kind="viewport_visible"), "target_unresolved"),
    ("hidden", "/scan-changed?mode=hidden", dict(kind="viewport_visible"), "not_pass"),
]


def test_qa5_06_generate_the_score_specs_from_the_real_map():
    page_map = real_map()
    subscribe = code(page_map, "Đăng ký nhận tin")
    specs = REAL / "specs"
    specs.mkdir(parents=True, exist_ok=True)
    manifest = []
    for number, (name, path, spec, expected) in enumerate(CASES, start=3):
        plan = expand(RowPlan(
            row_no=number, row_class="check", confidence=0.9, check_kind=spec["kind"],
            target=TargetRef(element=subscribe), params=spec.get("params", {})), page_map)
        assert plan.target is not None and plan.target.role == "button"
        placeholder = f"{PLACEHOLDER}{name}"
        rendering = render_checklist([RenderRow(number, "a", plan)], placeholder, "score")
        for batch in rendering.batches:
            file = f"{name}-{batch.viewport}.spec.ts"
            (specs / file).write_text(batch.source, encoding="utf-8")
            assert "AUTOAT_TARGET_UNRESOLVED" in batch.source and "AUTOAT_ASSERTED" in batch.source
            manifest.append({
                "name": f"{name}-{batch.viewport}", "path": path, "file": file,
                "placeholder": placeholder, "expected": expected, "test": batch.tests[0]})
    (specs / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    assert len(manifest) == 12


# -- (3, continued) what Chromium said -------------------------------------------------------------


def test_qa5_07_verify_the_chromium_results_none_of_the_changed_pages_is_a_pass():
    manifest = json.loads((REAL / "specs/manifest.json").read_text(encoding="utf-8"))
    rows = []
    for item in manifest:
        out = json.loads((REAL / "out" / f"{item['name']}.json").read_text(encoding="utf-8"))
        records = [t for t in out["tests"] if t["title"] == item["test"]]
        verdict = classify_test(records)
        rows.append((item["name"], item["expected"], verdict, records[0]["status"]))
        if item["expected"] == "pass":
            assert verdict == ("pass", None), item
        elif item["expected"] == "fail":
            assert verdict[0] == "fail", (item, verdict)
        elif item["expected"] == "target_unresolved":
            assert verdict == ("error", "target_unresolved"), (item, verdict)
        else:
            assert verdict[0] != "pass", (item, verdict)
    (REAL / "verdicts.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    changed = [r for r in rows if r[0].startswith(("dup", "gone", "hidden"))]
    assert len(changed) == 6 and all(r[2][0] != "pass" for r in changed)
    for row in rows:
        print("QA5", row)


def test_qa5_08_verify_every_run_left_no_marker_in_its_output():
    for path in (REAL / "out").glob("*"):
        assert marker_count(path.read_bytes()) == 0, path.name


@pytest.mark.parametrize("name", [c[0] for c in CASES])
def test_qa5_09_verify_each_case_ran_both_viewports(name):
    for view in ("desktop", "mobile"):
        out = json.loads((REAL / "out" / f"{name}-{view}.json").read_text(encoding="utf-8"))
        assert [t["title"] for t in out["tests"]] == [out["case"]["test"]]
