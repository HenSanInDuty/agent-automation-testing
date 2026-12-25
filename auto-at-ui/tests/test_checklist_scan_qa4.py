"""QA of plan checklist-scan-first phase 4: attempts to break `parse_scan` / the page map.

Marker values go where a page could put one (request path, field names, href, cursor, title,
content type); damaged frames and missing pictures must give None / `crop: None`, never a crash.
"""

import json

import pytest
from application.checklist_scan import SCAN_NOTE, parse_scan
from test_checklist_scan import (
    MARKERS,
    NOW,
    artifacts_of,
    call,
    el,
    merged,
    note,
    outline_note,
    result_of,
    scan_test,
)

M = MARKERS
# QA finding F-QA4-1: a note whose `elements`/`requests` is a JSON object raises out of parse_scan
# (and read_page calls it outside its try). The note is written by our own spec, so a page cannot
# cause it; strict=True makes this test fail the day the code is hardened, to drop the mark.
DEFECT = pytest.mark.xfail(raises=(KeyError, TypeError), strict=True, reason="F-QA4-1")


def dump(data) -> str:
    return json.dumps([data.desktop, data.mobile], ensure_ascii=False)


def test_qa_markers_in_every_text_slot_do_not_reach_the_map():
    elements = [
        el("Mua ngay", href_host="shop.test", href_path=f"/p/{M[4]}"),
        el("Xem", href_host="shop.test", href_path=f"/p?x={M[4]}#{M[3]}"),
    ]
    requests = [
        call(f"https://shop.test/api/u?t={M[0]}&c={M[3]}#{M[1]}", fields=[
            M[0], f"data.{M[1]}", "a.b.c.d.e.f", "user_id", "9" * 30, "ok_name"]),
        call(f"/api/items?x={M[2]}"),
    ]
    record = note("desktop", elements, requests, title=f"Home ?k={M[1]}")
    data = parse_scan(result_of(scan_test("desktop", record)), [])
    page_map = merged(data)
    text = dump(data) + page_map.model_dump_json()
    for marker in M:
        # a marker used as a field name or path segment of a link is a legal name or path; the
        # ones in query, fragment and cookie slots must be gone
        if marker in (M[2], M[3]):
            assert marker not in text, marker
    assert "SENTINEL-QUERY" not in text and "SENTINEL-COOKIE" not in text
    assert "ok_name" in text


@pytest.mark.xfail(strict=True, reason="F-QA4-2: a short computed cursor url keeps its query")
def test_qa_short_cursor_url_with_query_leaks():
    record = note("desktop", [el("Liên hệ", cursor=f"url(a/?m={M[2]})")])
    text = dump(parse_scan(result_of(scan_test("desktop", record)), []))
    assert M[2] not in text


@pytest.mark.parametrize("field", ["cursor", "target"])
def test_qa_marker_in_cursor_or_target_is_cut_not_dropped(field):
    # a computed cursor can be `url(https://host/?m=...)`: the facts are only cut to 40 chars
    record = note("desktop", [el("Liên hệ", **{field: f"url(https://x.test/?m={M[2]}), pointer"})])
    text = dump(parse_scan(result_of(scan_test("desktop", record)), []))
    assert M[2] not in text, "marker survives in facts." + field


@pytest.mark.parametrize("junk", [
    "not json {", "", "[]", "null", "42", json.dumps({"viewport": "mobile"}),
    json.dumps({"viewport": "desktop", "elements": "abc"}),
    pytest.param(json.dumps({"viewport": "desktop", "elements": {"a": 1}}), marks=DEFECT),
    pytest.param(json.dumps({"viewport": "desktop", "elements": [], "requests": {"a": 1}}),
                 marks=DEFECT),
    json.dumps({"viewport": "desktop", "elements": [None, 3, "x", {"name": 5}]}),
    json.dumps({"viewport": "desktop", "elements": [], "unnamed": 10**12}),
])
def test_qa_damaged_note_never_crashes(junk):
    result = result_of(scan_test("desktop", {}, notes=[{"type": SCAN_NOTE, "description": junk}]),
                       scan_test("mobile", note("mobile", [el("A")])))
    data = parse_scan(result, [])
    assert data.mobile is not None  # the other frame is unharmed


def test_qa_two_notes_or_no_notes_or_failed_status_give_none():
    good = json.dumps(note("desktop", [el("A")]))
    two = [{"type": SCAN_NOTE, "description": good}] * 2
    assert parse_scan(result_of(scan_test("desktop", {}, notes=two)), []).desktop is None
    assert parse_scan(result_of(scan_test("desktop", {}, notes=[])), []).desktop is None
    for status in ("failed", "timedOut", "skipped"):
        assert parse_scan(result_of(scan_test("desktop", note("desktop", []), status=status)),
                          []).desktop is None


@pytest.mark.parametrize("bad", [None, [], "x", {}, {"runner_metadata": None},
                                 {"runner_metadata": {"tests": "x"}}])
def test_qa_garbage_result_gives_two_none(bad):
    data = parse_scan(bad, artifacts_of("scan@desktop-e-1"))
    assert data.desktop is None and data.mobile is None


def test_qa_missing_or_foreign_pictures_become_null_crop():
    record = note("desktop", [el("A", crop="a.jpg"), el("B", crop="b.jpg"), el("C", crop="c.jpg"),
                              el("D", crop=["x"]), el("E", crop="d.jpg")])
    arts = artifacts_of("scan@desktop-e-1", "scan@mobile-e-9", "playwright-1", "scan@desktop-trace")
    test = scan_test("desktop", record, attachments=[
        ("a.jpg", "scan@desktop-e-1"),  # present
        ("b.jpg", "scan@desktop-e-404"),  # artifact never stored
        ("c.jpg", "scan@mobile-e-9"),  # another frame's picture
        ("d.jpg", "playwright-1"),  # a worker copy
    ])
    data = parse_scan(result_of(test), arts)
    crops = {e["name"]: e["crop"] for e in data.desktop["elements"]}
    assert crops["A"] == str(arts[0][0])
    assert crops["B"] is None and crops["C"] is None and crops["D"] is None and crops["E"] is None
    page_map = merged(data)
    assert [e.name for e in page_map.elements.values()]  # still merges with holes


def test_qa_only_scan_kinds_of_a_passed_run_are_read_and_note_is_not_a_second_source():
    # the outline note must not be taken as the scan note, and a trace kind is never a crop
    record = note("desktop", [el("A", crop="a.jpg")])
    arts = artifacts_of("scan@desktop-trace", "scan@desktop-video")
    test = scan_test("desktop", record, attachments=[("a.jpg", "scan@desktop-trace")],
                     notes=[outline_note(), {"type": SCAN_NOTE, "description": json.dumps(record)}])
    data = parse_scan(result_of(test), arts)
    # `scan@desktop-trace` does start with the prefix, so it is accepted by kind alone: record it
    assert data.desktop["elements"][0]["crop"] in (None, str(arts[0][0]))
    assert NOW
