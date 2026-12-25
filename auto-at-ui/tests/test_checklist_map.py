"""Phase 3 of checklist-scan-first: the page map and its pure functions. No I/O, no database.

The raw scans below are written by hand after the cases of the `/scan` fixture (`S1`, `S2`, `S3`,
`S4`, `S5`, `S8`, `S11`, `S15`, `S16` in `reports/phase-01/spike.md`).
"""

import hashlib
import json
from datetime import UTC, datetime

import pytest
from application.checklist_map import (
    MAX_ELEMENTS,
    MAX_REQUESTS,
    PageMap,
    element_id,
    expand,
    mapped_resolve,
    merge_viewports,
    normalise_path,
    safe_field_names,
    sanitise_scan,
    target_of,
)
from application.checklist_renderer import RenderRow, render_checklist
from auto_at.contracts.checklist_analysis import RowPlan, TargetRef, harden
from domain.checklist import plan_hash
from pydantic import ValidationError

NOW = datetime(2026, 12, 25, 10, 0, tzinfo=UTC)
SENTINEL = "SENTINEL-9f3a"


def el(name, role="link", region="main", unique=True, within=None, visible=True, crop=None,
       **extra):
    """One raw element as the scan reports it: `within` is "" when no part of the page is needed."""
    narrowing = None if not unique else (within or "")
    return {
        "role": role, "name": name, "region": region, "visible": visible, "unique": unique,
        "within": narrowing, "box": [1, 2, 3, 4], "crop": crop, **extra,
    }


def scan(elements, requests=(), title="Trang quét mẫu", **extra):
    return {"title": title, "elements": list(elements), "requests": list(requests), **extra}


def request(path, status=200, fields=(), body_read=True, kind="fetch", method="GET"):
    return {
        "method": method, "path": path, "status": status, "content_type": "application/json",
        "kind": kind, "fields": list(fields), "body_read": body_read,
    }


DESKTOP = scan(
    [
        el("Liên hệ", region="navigation", within="navigation", crop="a1"),  # S1
        el("Liên hệ", region="contentinfo", within="contentinfo", crop="a2"),
        el("Thêm vào giỏ", role="button", unique=False),  # S2: twice in one part
        el("Thêm vào giỏ", role="button", unique=False),
        el("", role="button", unique=False),  # S3: no name
        el("Xem bản đồ", role="button", crop="a3"),  # S4: desktop only
        el("Ảnh bìa", kind="alt", role=None, crop=None),  # S8
        el("Ảnh thư viện một", role="img", crop="a4"),
        el("Ảnh thư viện hai", role="img", crop="a5"),
    ],
    [
        request("/api/scan/products", fields=["data.shop.name", "data.shop.items[].title"]),
        request("/api/scan/broken", status=500, body_read=False),
        request("/api/scan/orders/1234567", fields=["id"]),
    ],
)
MOBILE = scan(
    [
        el("Liên hệ", region="navigation", within="navigation", crop="b1"),
        el("Liên hệ", region="contentinfo", within="contentinfo", crop="b2"),
        el("Thêm vào giỏ", role="button", unique=False),
        el("Thêm vào giỏ", role="button", unique=False),
        el("Mở menu", role="button", crop="b3"),  # S5: mobile only
        el("Ảnh bìa", kind="alt", role=None),
        el("Ảnh thư viện một", role="img", crop="b4"),
        el("Ảnh thư viện hai", role="img", crop="b5"),
    ],
    [request("/api/scan/products", fields=["data.shop.name"])],
    title="Trang quét mẫu (mobile)",
)


def build(desktop=DESKTOP, mobile=MOBILE):
    return merge_viewports(
        sanitise_scan(desktop) if desktop is not None else None,
        sanitise_scan(mobile) if mobile is not None else None,
        run_id="run-1", scanned_at=NOW, request_id="req-1",
    )


MAP = build()


def code_of(name, region=None, page_map=MAP):
    found = [
        code for code, item in page_map.elements.items()
        if item.name == name and (region is None or item.region == region)
    ]
    assert len(found) == 1, (name, region, found)
    return found[0]


def plan(kind="viewport_visible", target=None, targets=None, row_no=1, **params):
    return RowPlan(
        row_no=row_no, row_class="check", confidence=0.9, check_kind=kind, target=target,
        targets=targets, params=params,
    )


def by_code(name, role="link", region=None, **narrow):
    return TargetRef(role=role, name=name, element=code_of(name, region), **narrow)


# -- the map -------------------------------------------------------------------------------------


def test_the_map_names_every_element_once_with_both_viewports_and_counts_the_unnamed():
    assert MAP.version == 1 and not MAP.truncated and MAP.run_id == "run-1"
    assert MAP.viewports["desktop"].count == 8 and MAP.viewports["desktop"].unnamed == 1
    assert MAP.viewports["mobile"].count == 8 and MAP.viewports["mobile"].unnamed == 0
    assert len(MAP.elements) == 9  # 7 at both viewports + "Xem bản đồ" + "Mở menu"
    assert all(item.name for item in MAP.elements.values())
    desk_only = MAP.elements[code_of("Xem bản đồ")]
    assert desk_only.unique == {"desktop": True, "mobile": False}
    assert desk_only.visible == {"desktop": True, "mobile": False}
    assert desk_only.crop["desktop"].artifact_id == "a3" and desk_only.crop["mobile"] is None
    both = MAP.elements[code_of("Liên hệ", "navigation")]
    assert both.crop["mobile"].artifact_id == "b1"
    assert PageMap.model_validate(MAP.model_dump(mode="json")) == MAP


def test_the_same_element_has_the_same_code_in_two_merges_and_in_both_viewports():
    again = build()
    assert set(again.elements) == set(MAP.elements)
    assert MAP.elements[code_of("Liên hệ", "navigation")].unique == {
        "desktop": True, "mobile": True}
    assert element_id("link", "Liên hệ", "navigation", 0) == code_of("Liên hệ", "navigation")


def test_two_elements_with_one_name_in_different_parts_have_different_codes():
    first, second = code_of("Liên hệ", "navigation"), code_of("Liên hệ", "contentinfo")
    assert first != second
    assert MAP.elements[first].within == "navigation"
    assert MAP.elements[second].within == "contentinfo"
    assert element_id("link", "x", "main", 0) != element_id("link", "x", "main", 1)
    assert element_id("link", "x", "main", 0) != element_id("button", "x", "main", 0)


def test_an_element_that_cannot_be_found_by_one_locator_is_not_selectable():
    twins = [item for item in MAP.elements.values() if item.name == "Thêm vào giỏ"]
    assert len(twins) == 2  # S2: both stay on the map, for the person to see
    for item in twins:
        assert not item.locator_ok and item.within is None
        assert item.unique == {"desktop": False, "mobile": False}


def test_a_locator_that_needs_a_different_part_at_each_viewport_is_not_ok():
    desktop = scan([el("Tin", region="main", within="main")])
    mobile = scan([el("Tin", region="main", within="")])
    shaky = build(desktop, mobile)
    assert not shaky.elements[code_of("Tin", page_map=shaky)].locator_ok


def test_the_element_kinds_other_than_role_find_by_their_own_field():
    for kind in ("text", "alt", "label"):
        page = build(scan([el("Giá", kind=kind, role=None)]), scan([]))
        code = code_of("Giá", page_map=page)
        assert target_of(page.elements[code]) == TargetRef(**{kind: "Giá"})


def test_a_viewport_that_says_it_was_not_scanned_is_recorded_so():
    page = build(DESKTOP, {"scanned": False})
    assert page.viewports["mobile"].scanned is False and page.viewports["mobile"].count == 0
    assert page.viewports["desktop"].scanned is True
    assert not build(DESKTOP, None).viewports["mobile"].scanned


def test_requests_are_joined_by_method_and_address_and_remember_why_they_have_no_fields():
    by_path = {item.path: item for item in MAP.requests}
    products = by_path["/api/scan/products"]
    assert products.screens == ["desktop", "mobile"]
    assert products.fields == ["data.shop.name", "data.shop.items[].title"]
    assert by_path["/api/scan/broken"].status == 500
    broken = by_path["/api/scan/broken"]
    assert broken.body_read is False and broken.fields == []
    assert "/api/scan/orders/:id" in by_path  # S15b: the number is not kept
    assert [item.id for item in MAP.requests] == ["r1", "r2", "r3"]


def test_more_than_200_elements_or_40_requests_are_cut_and_flagged():
    many = scan([el(f"Mục {n}") for n in range(MAX_ELEMENTS + 5)],
                [request(f"/api/p{n}") for n in range(MAX_REQUESTS + 3)])
    page = build(many, None)
    assert len(page.elements) == MAX_ELEMENTS and len(page.requests) == MAX_REQUESTS
    assert page.truncated
    assert build(scan([el("a")], truncated=True), None).truncated  # the scan itself was cut


def test_a_map_over_the_caps_does_not_load():
    too_many = MAP.model_dump(mode="json")
    too_many["elements"] = {
        element_id("link", f"n{n}", "main", 0): next(iter(too_many["elements"].values()))
        for n in range(MAX_ELEMENTS + 1)
    }
    with pytest.raises(ValidationError):
        PageMap.model_validate(too_many)
    with pytest.raises(ValidationError):
        PageMap.model_validate({**MAP.model_dump(mode="json"), "elements": {"zz": {}}})


# -- sanitising ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "path"),
    [
        ("https://shop.test/api/orders/1234567?token=" + SENTINEL, "/api/orders/:id"),
        ("/api/users/123e4567-e89b-12d3-a456-426614174000/profile#x", "/api/users/:id/profile"),
        ("/api/items/deadbeefdeadbeef0123", "/api/items/:id"),
        ("/api/v2/items?q=a", "/api/v2/items"),
        ("/api/page/12", "/api/page/12"),
        ("https://shop.test", "/"),
        ("", "/"),
    ],
)
def test_normalise_path_drops_query_and_replaces_identifiers(url, path):
    assert normalise_path(url) == path


def test_safe_field_names_drops_id_like_keys():
    kept = safe_field_names([
        "12345678", "data.123456", "123e4567-e89b-12d3-a456-426614174000",
        "deadbeefdeadbeefdead", "QWxhZGRpbjpvcGVuU2VzYW1l1", "has space", "ghi/chú", "tên.có.dấu",
        "title", "data.shop.items[].title", "a.b.c.d.e.f", "x" * 41, "<script>", "a..b", "",
    ])
    assert kept == ["title", "data.shop.items[].title"]


def test_safe_field_names_keeps_at_most_sixty_unique_names_and_never_values():
    names = [f"field_{n}" for n in range(100)] + ["field_1", 5, None, {"a": 1}]
    kept = safe_field_names(names)
    assert len(kept) == 60 and kept[0] == "field_0" and len(set(kept)) == 60
    assert all(isinstance(name, str) for name in kept)
    assert safe_field_names(["a.b.c.d.e"]) == ["a.b.c.d.e"]  # five levels are allowed


def test_sanitise_scan_keeps_no_value_from_a_query_a_title_a_link_or_a_key():
    raw = scan(
        [
            el("Giới thiệu", crop="c1", facts={
                "cursor": "pointer", "target": "_blank",
                "href": f"https://partner.test/about/1234567?ref={SENTINEL}#frag"}),
            el("Hai", facts={"href_host": "x.test", "href_path": f"/p?z={SENTINEL}"}),
        ],
        [
            {**request(f"https://shop.test/api/search?q={SENTINEL}", fields=[
                "items", SENTINEL + " value", "98765432", "token"]), "secret": SENTINEL},
        ],
        title=f"Cửa hàng?token={SENTINEL}",
    )
    clean = sanitise_scan(raw)
    assert SENTINEL not in json.dumps(clean, ensure_ascii=False)
    assert clean["requests"][0]["path"] == "/api/search"
    assert clean["requests"][0]["fields"] == ["items", "token"]
    assert "secret" not in clean["requests"][0]
    first = clean["elements"][0]["facts"]
    assert (first["href_host"], first["href_path"]) == ("partner.test", "/about/:id")
    assert clean["elements"][1]["facts"]["href_path"] == "/p"
    merged = build(raw, None)
    assert SENTINEL not in merged.model_dump_json()


# -- expand --------------------------------------------------------------------------------------


def test_a_known_code_becomes_the_target_the_map_built_whatever_the_model_sent_with_it():
    sent = TargetRef(
        role="button", name="Một cái tên sai", text="rác", alt="a", label="l",
        literal_id="buy", within="main", element=code_of("Liên hệ", "navigation"))
    out = expand(plan(target=sent), MAP).target
    assert out == TargetRef(
        role="link", name="Liên hệ", within="navigation", element=code_of("Liên hệ", "navigation"))
    assert out.literal_id is None and out.text is None


def test_every_target_of_a_list_is_rebuilt_and_a_target_without_a_code_is_left_alone():
    plain = TargetRef(role="button", name="Mua")
    out = expand(plan(targets=[by_code("Ảnh thư viện một", "img"), plain]), MAP)
    assert out.targets[0] == TargetRef(
        role="img", name="Ảnh thư viện một", element=code_of("Ảnh thư viện một"))
    assert out.targets[1] == plain
    assert expand(plan(target=plain), MAP).target == plain


@pytest.mark.parametrize("page_map", [MAP, None])
def test_an_unknown_code_is_no_target_and_the_row_is_demoted_to_manual(page_map):
    ghost = TargetRef(role="link", name="Bịa", element="e_deadbeef")
    out = expand(plan(target=ghost), page_map)
    assert out.target.is_empty() and out.target.element is None
    hardened = harden(out, [], min_confidence=0.3)
    assert (hardened.row_class, hardened.manual_reason) == ("manual", "target_missing")


def test_a_code_whose_locator_does_not_match_one_element_is_no_target():
    twin = next(code for code, item in MAP.elements.items() if item.name == "Thêm vào giỏ")
    out = expand(plan(target=TargetRef(role="button", name="Thêm vào giỏ", element=twin)), MAP)
    assert out.target.is_empty()
    listed = expand(plan(targets=[by_code("Liên hệ", "link", "navigation"),
                                  TargetRef(element="e_deadbeef")]), MAP)
    assert [t.is_empty() for t in listed.targets] == [False, True]
    assert harden(listed, [], min_confidence=0.3).manual_reason == "target_missing"


def test_expand_does_not_touch_rows_that_are_not_checks_and_never_makes_a_literal_id():
    manual = RowPlan(row_no=1, row_class="manual", confidence=0.5, manual_reason="other")
    assert expand(manual, MAP) is manual
    out = expand(plan(target=by_code("Xem bản đồ", "button")), MAP)
    assert out.target.literal_id is None


# -- mapped_resolve ------------------------------------------------------------------------------


def test_a_row_is_found_when_its_target_is_unique_at_both_viewports():
    found = mapped_resolve(plan(target=expand(
        plan(target=by_code("Liên hệ", "link", "navigation")), MAP).target), MAP)
    assert set(found) == {"desktop", "mobile"}
    desktop, mobile = found["desktop"], found["mobile"]
    code = code_of("Liên hệ", "navigation")
    assert desktop["count"] == mobile["count"] == 1
    assert (desktop["name"], desktop["tag"], desktop["source"], desktop["element"]) == (
        "Liên hệ", "link", "scan", code)
    assert desktop["html_excerpt"] == "" and "parts" not in desktop
    assert desktop["crop"] == {"run_id": "run-1", "artifact_id": "a1"}
    assert mobile["crop"] == {"run_id": "run-1", "artifact_id": "b1"}
    assert set(desktop["facts"]) == {"cursor", "target", "href_host", "href_path"}


def _row(name, role="link", region=None, kind="viewport_visible", **params):
    target = expand(plan(kind, by_code(name, role, region), **params), MAP).target
    return plan(kind, target, **params)


def test_a_row_is_not_found_when_the_element_is_unique_at_one_viewport_only():
    assert mapped_resolve(_row("Xem bản đồ", "button"), MAP) is None
    assert mapped_resolve(_row("Mở menu", "button"), MAP) is None


def test_a_hover_row_needs_only_desktop_and_marks_mobile_not_applicable():
    found = mapped_resolve(_row("Xem bản đồ", "button", kind="cursor_on_hover", cursor="pointer"),
                           MAP)
    assert found["desktop"]["count"] == 1
    assert found["mobile"] == {"count": None, "reason": "not_applicable"}


def test_a_viewport_that_failed_to_scan_costs_the_rows_that_run_there_not_the_others():
    broken = build(DESKTOP, {"scanned": False})
    both = expand(plan(target=by_code("Liên hệ", "link", "navigation")), broken)
    assert mapped_resolve(both, broken) is None
    hover = expand(
        plan("cursor_on_hover", by_code("Liên hệ", "link", "navigation"), cursor="pointer"),
        broken)
    found = mapped_resolve(hover, broken)
    assert found["desktop"]["count"] == 1 and found["mobile"]["reason"] == "not_applicable"


def test_a_row_with_several_targets_needs_every_one_and_lists_them_as_parts():
    targets = [by_code("Ảnh thư viện một", "img"), by_code("Ảnh thư viện hai", "img")]
    row = expand(plan(targets=targets), MAP)
    found = mapped_resolve(row, MAP)
    for viewport in ("desktop", "mobile"):
        assert found[viewport]["count"] == 1
        assert [p["name"] for p in found[viewport]["parts"]] == [
            "Ảnh thư viện một", "Ảnh thư viện hai"]
        assert all(p["count"] == 1 and p["source"] == "scan" for p in found[viewport]["parts"])
    twin = next(code for code, item in MAP.elements.items() if item.name == "Thêm vào giỏ")
    weak = plan(targets=[row.targets[0], TargetRef(role="button", name="Thêm vào giỏ",
                                                   element=twin)])
    assert mapped_resolve(weak, MAP) is None


def test_a_target_a_person_changed_after_expansion_is_not_found():
    row = _row("Liên hệ", "link", "navigation")
    assert mapped_resolve(row, MAP) is not None
    for changed in (
        row.target.model_copy(update={"name": "Liên hệ khác"}),
        row.target.model_copy(update={"within": "contentinfo"}),
        row.target.model_copy(update={"within": None}),
        row.target.model_copy(update={"literal_id": "x"}),
        TargetRef(role="link", name="Liên hệ", within="navigation"),  # code removed
        row.target.model_copy(update={"element": "e_deadbeef"}),
    ):
        assert mapped_resolve(row.model_copy(update={"target": changed}), MAP) is None


def test_a_hand_described_row_an_unmade_kind_and_a_literal_id_are_never_found():
    plain = plan(target=TargetRef(role="link", name="Liên hệ", within="navigation"))
    assert mapped_resolve(plain, MAP) is None
    assert mapped_resolve(plan("link_ok", by_code("Liên hệ", "link", "navigation")), MAP) is None
    literal = plan("attribute_literal", by_code("Liên hệ", "link", "navigation"),
                   attribute="id", value="x")
    assert mapped_resolve(literal, MAP) is None
    agent = RowPlan(row_no=1, row_class="agent", confidence=0.9, agent_task="Look")
    assert mapped_resolve(agent, MAP) is None
    assert mapped_resolve(plan(target=by_code("Liên hệ", "link", "navigation")), None) is None


def test_a_page_level_row_is_found_with_the_title_of_each_viewport():
    for row in (plan("url_slug", slug="x"), plan("seo_meta", meta="title", value="x"),
                plan("request_ok")):
        found = mapped_resolve(row, MAP)
        assert found["desktop"] == {
            "count": 1, "tag": "page", "name": "Trang quét mẫu", "html_excerpt": "",
            "source": "scan"}
        assert found["mobile"]["name"] == "Trang quét mẫu (mobile)"
    assert mapped_resolve(plan("url_slug", slug="x"), build(DESKTOP, {"scanned": False})) is None


def test_a_network_row_is_found_when_any_request_matches_however_many_do():
    row = plan("network_state", url_pattern="**/api/scan/*", state="empty", expect_text="x")
    found = mapped_resolve(row, MAP)
    assert found["desktop"]["count"] == 1 and found["desktop"]["tag"] == "network"
    assert found["desktop"]["name"] == "3 request(s)"
    assert "/api/scan/products" in found["desktop"]["requests"]
    one = plan("network_state", url_pattern="/api/scan/broken", state="error", expect_text="x")
    assert mapped_resolve(one, MAP)["mobile"]["name"] == "1 request(s)"
    assert mapped_resolve(plan("network_state", url_pattern="https://shop.test/api/scan/products",
                               state="empty", expect_text="x"), MAP)["desktop"]["count"] == 1
    for pattern in ("**/api/other", "/nope", "**/admin/*"):
        miss = plan("network_state", url_pattern=pattern, state="empty", expect_text="x")
        assert mapped_resolve(miss, MAP) is None
    assert mapped_resolve(plan("network_state", state="empty", expect_text="x"), MAP) is None


def test_a_lost_crop_does_not_change_whether_a_row_is_found():
    def without_crops(raw):
        return {**raw, "elements": [{**item, "crop": None} for item in raw["elements"]]}

    page = build(without_crops(DESKTOP), without_crops(MOBILE))
    row = _row("Liên hệ", "link", "navigation")
    with_crop, without = mapped_resolve(row, MAP), mapped_resolve(row, page)
    assert without["desktop"]["count"] == without["mobile"]["count"] == 1
    assert without["desktop"]["crop"] is None and with_crop["desktop"]["crop"] is not None
    assert {key: value for key, value in without["desktop"].items() if key != "crop"} == {
        key: value for key, value in with_crop["desktop"].items() if key != "crop"}


# -- plans that were stored before the map existed -----------------------------------------------

STORED_PLANS = [
    {"row_no": 2, "row_class": "manual", "confidence": 0.8, "check_kind": None, "target": None,
     "targets": None, "params": {}, "agent_task": None, "manual_reason": "design_comparison"},
    {"row_no": 1, "row_class": "check", "confidence": 0.9, "check_kind": "viewport_visible",
     "target": {"role": "link", "name": "Liên hệ", "text": None, "alt": None, "label": None,
                "literal_id": None, "within": "navigation"},
     "targets": None, "params": {}, "agent_task": None, "manual_reason": None},
]
STORED_HASH = "697ac1146f9f0c1577ead8e82bba6fea77cd64d35e2619e4099d245425200315"


def test_a_plan_stored_before_v7_keeps_its_hash():
    """Hashed as `plan_hash` does it, from the stored dict: no `element` key sneaks in."""
    assert plan_hash(STORED_PLANS, "https://example.test/", {"item": "C"}) == STORED_HASH
    # Same value from an independent computation of the canonical JSON.
    canonical = json.dumps(
        {"plans": sorted(STORED_PLANS, key=lambda p: p["row_no"]),
         "target_url": "https://example.test/", "column_map": {"item": "C"}},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert hashlib.sha256(canonical.encode("utf-8")).hexdigest() == STORED_HASH
    assert "element" not in canonical


def test_a_stored_plan_still_loads_and_a_new_plan_hashes_differently():
    loaded = [RowPlan.model_validate(item) for item in STORED_PLANS]
    assert loaded[1].target.element is None
    redumped = [item.model_dump(mode="json") for item in loaded]
    assert "element" in redumped[1]["target"]  # the reason the stored dict is hashed, not this
    assert plan_hash(redumped, "https://example.test/", {"item": "C"}) != STORED_HASH


# -- the kinds added in phase 06: each one has a spec generator and renders into a batch ----------


@pytest.mark.parametrize(
    "row",
    [
        plan("request_ok"),
        plan("link_ok", TargetRef(role="link", name="Liên hệ")),
        plan("image_loaded", TargetRef(role="img", name="Logo")),
        plan("api_text_match", TargetRef(text="Hoa Mai"), url_pattern="/api", field="data.name"),
    ],
)
def test_a_row_of_a_phase_06_kind_renders_into_a_batch_without_being_unrendered(row):
    rendering = render_checklist([RenderRow(row.row_no, "Khu vực", row)],
                                 "https://example.test/", "resolve")
    assert rendering.unrendered == {}
    assert rendering.batches
    assert any(row.row_no in batch.row_nos for batch in rendering.batches)
