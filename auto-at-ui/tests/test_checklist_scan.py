"""Plan checklist-scan-first, phase 4: the page scan (offline part).

What the scan spec is made of and how it passes the two source checks, how the result of the run
becomes the raw scan of each viewport (`parse_scan`) and from there the page map, that nothing of
a failed run or of a value on the page reaches the map, and the migration of `checklists.page_map`.
The spec itself runs in Chromium in `workers/playwright/src/checklist-scan.spec.ts` (case codes
S1..S22 are those of `reports/phase-01/spike.md`).
"""

import json
import logging
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import config
import pytest
from alembic import command
from alembic.config import Config
from application.checklist_map import PageMap, element_id, merge_viewports
from application.checklist_page import read_page
from application.checklist_scan import (
    PAGE_NOTE,
    SCAN_ARTIFACT_POLICY,
    SCAN_LIMITS,
    SCAN_NOTE,
    TEST_NAMES,
    ScanLimits,
    parse_scan,
    render_scan_spec,
)
from auto_at.contracts.execution import validate_playwright_test_source
from infrastructure.persistence.checklist_repository import RunView
from sqlalchemy import inspect
from vision_trace_fixtures import disposable_database  # noqa: F401  (a pytest fixture)


@pytest.fixture(autouse=True)
def restore_alembic_logger_state():
    # Alembic fileConfig disables existing loggers; do not leak that into later tests.
    before = {name: logger.disabled for name, logger in logging.Logger.manager.loggerDict.items()
              if isinstance(logger, logging.Logger)}
    yield
    for name, logger in logging.Logger.manager.loggerDict.items():
        if isinstance(logger, logging.Logger):
            logger.disabled = before.get(name, False)


NOW = datetime(2026, 12, 25, 9, 0, tzinfo=UTC)
URL = "https://shop.test/"
ROOT = Path(__file__).resolve().parents[1]
MARKERS = (
    "SENTINEL-JSON-7f3a91", "SENTINEL-BODY-2c58d0", "SENTINEL-QUERY-91be64",
    "SENTINEL-COOKIE-d04e7a", "SENTINEL-HREF-3b6f12",
)


# -- sample results ------------------------------------------------------------------------------


def el(name, role="link", region="main", *, within="", unique=True, visible=True, crop=None,
       kind="role", **extra):
    """One element as the spec notes it."""
    return {
        "kind": kind, "role": role if kind == "role" else None, "name": name, "text": None,
        "tag": "a", "region": region, "within": within if unique else None, "visible": visible,
        "unique": unique, "box": [10, 20, 100, 30], "crop": crop,
        "facts": {"cursor": "pointer", "target": None, "href_host": "shop.test",
                  "href_path": "/p"} | extra,
    }


def call(path, status=200, fields=(), kind="fetch", read=True, method="GET"):
    return {"method": method, "path": path, "status": status, "content_type": "application/json",
            "kind": kind, "fields": list(fields), "body_read": read}


def note(view, elements, requests=(), **extra):
    return {
        "v": 1, "viewport": view, "w": 1280 if view == "desktop" else 390,
        "h": 720 if view == "desktop" else 844, "title": "Trang chủ", "scanned": True,
        "truncated": False, "dropped": 0, "unnamed": 0, "elements": elements,
        "requests": list(requests),
    } | extra


def scan_test(view, record, *, status="passed", attachments=(), notes=None):
    """One test of the result. `attachments` is `(name, kind)`; the worker writes the kind."""
    notes = [{"type": SCAN_NOTE, "description": json.dumps(record)}] if notes is None else notes
    return {
        "title": TEST_NAMES[view], "status": status, "annotations": notes,
        "attachments": [{"name": name, "kind": kind} for name, kind in attachments],
    }


def result_of(*tests, **extra):
    return {"runner_metadata": {"tests": list(tests)}} | extra


def outline_note(outline="- link \"Liên hệ\""):
    return {"type": PAGE_NOTE, "description": json.dumps({"outline": outline, "chars": 5})}


def artifacts_of(*kinds):
    return [(uuid4(), kind) for kind in kinds]


def merged(data, **kwargs) -> PageMap:
    return merge_viewports(data.desktop, data.mobile, run_id="run-1", scanned_at=NOW, **kwargs)


# -- the spec ------------------------------------------------------------------------------------


def test_the_scan_spec_passes_the_python_source_check_and_has_two_tests():
    source = render_scan_spec(URL)
    assert validate_playwright_test_source(source) == source
    assert re.findall(r'^  test\("([^"]+)"', source, re.MULTILINE) == [
        "scan@desktop", "scan@mobile"]
    assert source.count("test.describe(") == 2 and source.startswith(
        "import { test } from '@playwright/test';")


def test_the_scan_spec_passes_the_workers_own_source_check(tmp_path):
    node = shutil.which("node")
    tsx = ROOT / "workers/playwright/node_modules/tsx/dist/cli.mjs"
    if node is None or not tsx.exists():
        pytest.skip("node or the worker's tsx is not installed")
    contract = (ROOT / "workers/playwright/src/contract.ts").as_uri()
    for source in (render_scan_spec(URL), render_scan_spec('https://x.test/a"b?q=process&r=net')):
        (tmp_path / "source.spec.ts").write_text(source, encoding="utf-8")
        (tmp_path / "gate.mjs").write_text(
            "import { readFileSync } from 'node:fs';\n"
            f"import {{ assertAllowedGeneratedSource }} from {json.dumps(contract)};\n"
            "assertAllowedGeneratedSource(readFileSync(process.argv[2], 'utf8'));\n"
            "console.log('allowed');\n", encoding="utf-8")
        done = subprocess.run(
            [node, str(tsx), str(tmp_path / "gate.mjs"), str(tmp_path / "source.spec.ts")],
            cwd=ROOT / "workers/playwright", capture_output=True, text=True, timeout=120,
            stdin=subprocess.DEVNULL, check=False)
        assert done.returncode == 0 and "allowed" in done.stdout, done.stderr[-500:]


def test_the_response_listener_is_set_before_the_page_is_opened():
    source = render_scan_spec(URL)
    assert source.index("page.on('response'") < source.index("page.goto(")
    assert source.count("page.goto(") == 1 and source.count("page.on(") == 1


def test_an_address_is_written_as_an_escaped_literal():
    address = 'https://shop.test/a"b?x=require&y=process\\z'
    source = render_scan_spec(address)
    literal = re.search(r"const TARGET = (\"(?:[^\"\\]|\\.)*\");", source).group(1)
    assert json.loads(literal) == address
    validate_playwright_test_source(source)
    with pytest.raises(ValueError):
        render_scan_spec("https://shop.test/" + "a" * 200)


def test_the_spec_only_looks_it_clicks_hovers_scrolls_and_calls_nothing():
    source = render_scan_spec(URL)
    for action in ("click(", "dblclick(", "fill(", "press(", "hover(", "check(", "tap(",
                   "scrollTo", "scrollBy", "scrollIntoView", "mouse", "keyboard", "route(",
                   "expect(",
                   ".reload(", "setContent("):
        assert action not in source, action
    # a reply is told from the page's own call by a joined string, never the banned word
    assert "('f' + 'etch')" in source and re.search(r"\bfetch\b", source) is None
    assert "Promise.race" in source and "BODY_WAIT_MS = 1500" in source


def test_the_ceilings_of_the_measurement_are_in_the_spec():
    source = render_scan_spec(URL)
    for line in ("MAX_ELEMENTS = 200", "MAX_REQUESTS = 40", "MAX_FIELDS = 60",
                 "MAX_FIELD_DEPTH = 5",
                 "MAX_CROPS = 120", "MAX_BODY_BYTES = 200000",
                 # desktop runs first and is the slow one on a real page: 8 s more than mobile
                 "test.setTimeout(34000)", 'await scan(page, testInfo, "desktop", 26000)',
                 "test.setTimeout(26000)", 'await scan(page, testInfo, "mobile", 18000)'):
        assert line in source, line
    assert "BUDGET_MS" not in source and source.count("> budgetMs") == 2
    # both tests at their budget (plus what the measurement saw around them) stay under the
    # worker's 65 s ceiling
    limits = ScanLimits()
    assert 4_600 + 2 * (limits.budget_ms + 4_200) + limits.desktop_extra_ms <= 57_000
    assert SCAN_LIMITS == ScanLimits() and "quality: 60" in source and "type: 'jpeg'" in source
    smaller = render_scan_spec(URL, ScanLimits(max_crops=40))
    assert "MAX_CROPS = 40" in smaller and "MAX_CROPS = 120" not in smaller


def test_scan_artifacts_only_crops():
    policy = SCAN_ARTIFACT_POLICY
    assert not any((
        policy.trace_on_failure, policy.video_on_failure, policy.screenshot_on_failure,
        policy.trace_on_success, policy.video_on_success, policy.screenshot_on_success))
    assert policy.retain_days == 30
    # The worker also copies each picture as `playwright-N`, and a failed test keeps a trace and a
    # video: only a kind that starts with `scan@`, named by an attachment of that test, is a
    # picture.
    pictures = artifacts_of(
        "scan@desktop-c0", "scan@mobile-c0", "playwright-3", "scan@desktop-trace",
        "scan@desktop-video", "playwright-output")
    desktop = note("desktop", [el("A", crop="c0"), el("B", crop="c1")])
    mobile = note("mobile", [el("A", crop="c0")])
    data = parse_scan(
        result_of(
            scan_test("desktop", desktop,
                      attachments=[("c0", "scan@desktop-c0"), ("c1", "playwright-3")]),
            scan_test("mobile", mobile, attachments=[("c0", "scan@mobile-c0")])),
        pictures)
    crops = {item["name"]: item["crop"] for item in data.desktop["elements"]}
    assert crops == {"A": str(pictures[0][0]), "B": None}
    assert data.mobile["elements"][0]["crop"] == str(pictures[1][0])
    # a picture is told by the viewport in its kind: the mobile one is not the desktop's
    swapped = parse_scan(
        result_of(scan_test("desktop", desktop, attachments=[("c0", "scan@mobile-c0")])), pictures)
    assert swapped.desktop["elements"][0]["crop"] is None


# -- reading the result --------------------------------------------------------------------------


def test_two_viewports_give_two_raw_scans_and_one_map():
    pictures = artifacts_of("scan@desktop-c0", "scan@mobile-c0")
    desktop = note("desktop", [el("Liên hệ", region="navigation", within="navigation", crop="c0")],
                   [call("/api/shop", fields=["data.name"])])
    mobile = note("mobile", [el("Liên hệ", region="navigation", within="navigation", crop="c0")],
                  [call("/api/shop", fields=["data.name", "data.title"])])
    data = parse_scan(
        result_of(
            scan_test("desktop", desktop, attachments=[("c0", "scan@desktop-c0")]),
            scan_test("mobile", mobile, attachments=[("c0", "scan@mobile-c0")])),
        pictures)
    assert data.desktop["scanned"] and data.mobile["scanned"]
    page = merged(data)
    code = element_id("link", "Liên hệ", "navigation", 0)
    assert list(page.elements) == [code]
    found = page.elements[code]
    assert found.crop["desktop"].artifact_id == str(pictures[0][0])
    assert found.crop["mobile"].artifact_id == str(pictures[1][0])
    assert [(r.path, r.screens, r.fields) for r in page.requests] == [
        ("/api/shop", ["desktop", "mobile"], ["data.name", "data.title"])]


def test_the_map_has_every_field_of_criterion_1_for_the_scan_fixture_cases():
    """S1, S2, S3, S4 and S5 as the browser noted them."""
    desktop = note("desktop", [
        el("Liên hệ", region="navigation", within="navigation"),                        # S1
        el("Liên hệ", region="contentinfo", within="contentinfo"),
        el("Thêm vào giỏ", "button", unique=False),                                       # S2
        el("Thêm vào giỏ", "button", unique=False),
        el("Xem bản đồ cửa hàng", "button"),                                              # S4
        el("Mở menu", "button", unique=False, visible=False),                             # S5
    ], unnamed=2)                                                                         # S3
    mobile = note("mobile", [
        el("Liên hệ", region="navigation", within="navigation"),
        el("Liên hệ", region="contentinfo", within="contentinfo"),
        el("Thêm vào giỏ", "button", unique=False),
        el("Thêm vào giỏ", "button", unique=False),
        el("Xem bản đồ cửa hàng", "button", unique=False, visible=False),
        el("Mở menu", "button"),
    ], unnamed=2)
    both = result_of(scan_test("desktop", desktop), scan_test("mobile", mobile))
    page = merged(parse_scan(both, []))
    nav, foot = (
        element_id("link", "Liên hệ", region, 0) for region in ("navigation", "contentinfo"))
    assert nav != foot  # two codes
    for code, within in ((nav, "navigation"), (foot, "contentinfo")):
        found = page.elements[code]
        assert (found.locator_ok, found.within, found.unique) == (
            True, within, {"desktop": True, "mobile": True})
    twin = page.elements[element_id("button", "Thêm vào giỏ", "main", 0)]
    assert (twin.locator_ok, twin.unique) == (False, {"desktop": False, "mobile": False})
    assert len(page.elements) == 6  # the twins are two elements with two codes
    assert page.viewports["desktop"].unnamed == 2 and page.viewports["mobile"].unnamed == 2
    only_desktop = page.elements[element_id("button", "Xem bản đồ cửa hàng", "main", 0)]
    assert (only_desktop.visible, only_desktop.unique) == (
        {"desktop": True, "mobile": False}, {"desktop": True, "mobile": False})
    only_mobile = page.elements[element_id("button", "Mở menu", "main", 0)]
    assert only_mobile.visible == {"desktop": False, "mobile": True}
    for found in page.elements.values():  # code, kind, name, region, visible, unique, crop
        assert {"desktop", "mobile"} <= set(found.visible) == set(found.unique) == set(found.crop)
        assert found.kind and found.name and found.region
    assert all(code.startswith("e_") for code in page.elements)


def test_a_viewport_that_left_no_usable_note_is_none():
    good = note("desktop", [el("A")])
    cases = {
        "missing test": result_of(scan_test("desktop", good)),
        "test did not pass": result_of(
            scan_test("desktop", good), scan_test("mobile", good, status="failed")),
        "no note": result_of(scan_test("desktop", good), scan_test("mobile", {}, notes=[])),
        "two notes": result_of(scan_test("desktop", good), scan_test("mobile", good, notes=[
            {"type": SCAN_NOTE, "description": json.dumps(note("mobile", []))}] * 2)),
        "broken json": result_of(scan_test("desktop", good), scan_test("mobile", {}, notes=[
            {"type": SCAN_NOTE, "description": '{"elements": [{"name": "A'}])),
        "not an object": result_of(scan_test("desktop", good), scan_test("mobile", {}, notes=[
            {"type": SCAN_NOTE, "description": "[1, 2]"}])),
        "note of the other viewport": result_of(
            scan_test("desktop", good), scan_test("mobile", good)),
        "two tests of one name": result_of(
            scan_test("desktop", good), scan_test("mobile", note("mobile", [])),
            scan_test("mobile", note("mobile", []))),
    }
    for label, result in cases.items():
        data = parse_scan(result, [])
        assert data.desktop is not None and data.desktop["scanned"], label
        assert data.mobile is None, label
    assert page_without_map(None) and page_without_map("run") and page_without_map({})


def page_without_map(result):
    data = parse_scan(result, [])
    return data.desktop is None and data.mobile is None


def test_a_viewport_that_says_it_could_not_scan_is_kept_as_not_scanned():
    empty = note("mobile", [], scanned=False, title="Not found")
    data = parse_scan(
        result_of(scan_test("desktop", note("desktop", [el("A")])), scan_test("mobile", empty)), [])
    assert data.mobile["scanned"] is False and data.desktop["scanned"] is True
    page = merged(data)
    assert page.viewports["mobile"].scanned is False and list(page.elements)  # desktop still maps
    assert [v for v in ("desktop", "mobile") if page.viewports[v].scanned] == ["desktop"]


def test_a_picture_without_its_artifact_is_none_not_an_error():
    desktop = note("desktop", [el("A", crop="c0"), el("B", crop="c1"), el("C", crop="c9")])
    result = result_of(scan_test(
        "desktop", desktop, attachments=[("c0", "scan@desktop-c0"), ("c1", "scan@desktop-c1")]))
    data = parse_scan(result, artifacts_of("scan@desktop-c0"))
    assert [item["crop"] is None for item in data.desktop["elements"]] == [False, True, True]


def test_the_note_of_elements_and_requests_is_cut_at_the_ceilings():
    many = note("desktop", [el(f"N{n}") for n in range(300)], [call(f"/a/{n}") for n in range(90)])
    data = parse_scan(result_of(scan_test("desktop", many)), [])
    assert len(data.desktop["elements"]) == 200 and len(data.desktop["requests"]) == 40
    flagged = note("desktop", [el("A")], dropped=12, truncated=True, unnamed=7)
    data = parse_scan(result_of(scan_test("desktop", flagged)), [])
    assert data.dropped == 12 and data.desktop["truncated"] is True
    assert merged(data).viewports["desktop"].unnamed == 7 and merged(data).truncated is True


# -- nothing a page holds as a value reaches the map ---------------------------------------------


def test_marker_values_in_queries_hrefs_and_reply_bodies_are_not_in_the_filtered_note_or_the_map():
    url_with_marker = f"https://shop.test/p?ref={MARKERS[4]}&q={MARKERS[2]}"
    desktop = note("desktop", [
        el("Giới thiệu", href=url_with_marker, href_host=None, href_path=None),
        el("Liên hệ", href_host="shop.test", href_path=f"/p?ref={MARKERS[4]}#{MARKERS[3]}"),
    ], [
        call(f"/api/search?q={MARKERS[2]}"),
        call(f"https://shop.test/api/x?token={MARKERS[0]}#{MARKERS[1]}", fields=[
            "data.name", "data.0123456789", "data.3f2b8c9e-5d1a-4e6f-9a7b-0c1d2e3f4a5b",
            "data.tên có dấu", "data.a/b?c=1"]),
        call("/api/orders/1234567/items/3f2b8c9e-5d1a-4e6f-9a7b-0c1d2e3f4a5b"),
    ])
    data = parse_scan(result_of(scan_test("desktop", desktop)), [])
    page = merged(data)
    for text in (json.dumps(data.desktop), page.model_dump_json()):
        for marker in MARKERS:
            assert marker not in text, marker
    assert [r.path for r in page.requests] == [
        "/api/search", "/api/x", "/api/orders/:id/items/:id"]
    assert page.requests[1].fields == ["data.name"]
    links = {e.name: e.facts for e in page.elements.values()}
    assert (links["Giới thiệu"].href_host, links["Giới thiệu"].href_path) == ("shop.test", "/p")
    assert links["Liên hệ"].href_path == "/p"


# -- a scan run that failed ----------------------------------------------------------------------


@pytest.mark.parametrize("status", ["failed", "errored", "cancelled", "skipped"])
def test_scan_failed_run_reason_is_code(status):
    secret = f"https://shop.test/p?token={MARKERS[0]}&cookie={MARKERS[3]}"
    message = f"page.goto: net::ERR_FAILED at {secret}"
    result = result_of(
        scan_test("desktop", note("desktop", [el("A")]), status="failed"),
        scan_test("mobile", {}, status="failed", notes=[outline_note(secret)]),
        error_message=message, summary=message)
    result["runner_metadata"]["tests"][0]["error_message"] = message
    run = RunView(uuid4(), status, result, NOW, tuple(artifacts_of("scan@desktop-c0")))
    read = read_page(run, now=NOW, wait_seconds=150)
    assert (read.state, read.outline, read.page_map) == ("missing", None, None)
    assert (read.scan, read.scan_reason) == ("failed", "run_failed")
    text = repr(read)
    for part in (*MARKERS, "shop.test", "ERR_FAILED", "token"):
        assert part not in text, part
    reasons = {
        read_page(None, now=NOW, wait_seconds=1).scan_reason,
        read_page(RunView(uuid4(), "running", None, NOW), now=datetime(2027, 1, 1, tzinfo=UTC),
                  wait_seconds=1).scan_reason,
    }
    assert reasons == {"run_missing", "not_in_time"}


def test_a_passed_run_whose_pages_were_not_scannable_gives_the_outline_and_no_map():
    empty = note("desktop", [], scanned=False)
    empty_mobile = note("mobile", [], scanned=False)
    result = result_of(scan_test("desktop", empty), scan_test("mobile", empty_mobile))
    read = read_page(RunView(uuid4(), "passed", result, NOW), now=NOW, wait_seconds=150)
    assert (read.page_map, read.scan, read.scan_reason) == (None, "failed", "nothing_scanned")


# -- the column ----------------------------------------------------------------------------------


def test_the_page_map_column_goes_up_and_down(disposable_database, monkeypatch):  # noqa: F811
    engine = disposable_database
    url = engine.url.render_as_string(hide_password=False)
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(database_url=url))
    alembic = Config(str(ROOT / "alembic.ini"))
    command.upgrade(alembic, "c7d9e1f3a5b8")
    assert "page_map" not in {c["name"] for c in inspect(engine).get_columns("checklists")}
    command.upgrade(alembic, "a3c5e7f9b1d2")
    column = next(c for c in inspect(engine).get_columns("checklists") if c["name"] == "page_map")
    assert column["nullable"] is True and column["default"] is None
    assert type(column["type"]).__name__ == "JSONB"
    indexes = inspect(engine).get_indexes("checklists")
    indexed = [i for i in indexes if "page_map" in i["column_names"]]
    assert not indexed
    command.downgrade(alembic, "c7d9e1f3a5b8")
    assert "page_map" not in {c["name"] for c in inspect(engine).get_columns("checklists")}
    command.upgrade(alembic, "head")
    assert "page_map" in {c["name"] for c in inspect(engine).get_columns("checklists")}
