"""Phase 5: the deterministic renderer of checklist specs (ADR-049), offline.

The sample corpus `packages/contracts/fixtures/checklist-specs/` is the renderer's output for a
fixed set of plans. The Python test below compares it with the current output; the worker spec
`checklist-spec-corpus.spec.ts` runs `assertAllowedGeneratedSource` over the same files.
Refresh it with:  UPDATE_CHECKLIST_SPECS=1 uv run pytest tests/test_checklist_renderer.py -k corpus
"""

import json
import os
import re
from pathlib import Path

import pytest
from application.checklist_page import render_page_spec
from application.checklist_renderer import (
    CHECK_RENDERERS,
    MAX_BATCH_TESTS,
    MAX_BATCH_WEIGHT_MS,
    MAX_VALUE_CHARS,
    OUTSIDE_LANDMARKS,
    PER_TARGET_TIMEOUT_MS,
    RESPAWN_MS,
    TEST_TIMEOUT_MS,
    VIEWPORTS,
    RenderRow,
    assemble,
    locator_code,
    render_checklist,
    render_test,
    value_literal,
)
from auto_at.contracts.checklist_analysis import (
    MAX_TARGETS,
    MULTI_TARGET_KINDS,
    PARAM_RULES,
    RowPlan,
    TargetRef,
)
from auto_at.contracts.execution import validate_playwright_test_source

CORPUS = Path(__file__).resolve().parents[1] / "packages/contracts/fixtures/checklist-specs"
URL = "http://task-target:7300/checklist"
MARKER = "ZQXMARK7731"
NASTY = 'net fetch process Worker "quoted" \\ back\nline 1 import x from \'y\' Việt https://tpl-vn.atlassian.net/x'
BANNED_CALLS = ("route.continue", "test.skip", "test.fixme", "test.fail", "test.only")
BANNED_ACTIONS = (r"(?<![A-Za-z])click\(", r"(?<![A-Za-z])fill\(", r"(?<![A-Za-z])press\(")


def check(row_no, kind, target=None, **params) -> RowPlan:
    return RowPlan(
        row_no=row_no, row_class="check", confidence=0.9, check_kind=kind, target=target,
        params=params,
    )


def corpus_plans() -> dict[str, RowPlan]:
    """One plan per rendered kind, plus the awkward cases. File names derive from the keys."""
    named = TargetRef(role="link", name="Trang chủ")
    return {
        "text_present": check(
            1, "text_present", TargetRef(text="Tải ứng dụng"), text="Tải ứng dụng"),
        "viewport_visible": check(2, "viewport_visible", TargetRef(alt="Logo")),
        "link_target_blank": check(
            3, "link_target_blank", TargetRef(role="link", name="Fanpage"),
            href_contains="facebook.com"),
        "cursor_on_hover": check(4, "cursor_on_hover", named, cursor="pointer"),
        "style_on_hover": check(5, "style_on_hover", named, property="color"),
        "attribute_literal": check(
            6, "attribute_literal", TargetRef(label="Email"), attribute="type", value="email"),
        "attribute_literal_by_id": check(
            7, "attribute_literal", TargetRef(literal_id="btn-android"), attribute="href",
            value="https://play.google.com/"),
        "seo_meta": check(8, "seo_meta", None, meta="description", value="Mô tả trang"),
        "url_slug": check(9, "url_slug", None, slug="/checklist"),
        "escaped": check(
            10, "text_present", TargetRef(text=NASTY), text=NASTY),
    }


def dynamic_corpus_plans() -> dict[str, RowPlan]:
    """The dynamic kinds (phase 10); one file per variant, kept out of the `all-kinds` files so
    the output of the eight static kinds stays byte for byte what phase 5 stored."""
    region = TargetRef(role="region", name="Banner khuyến mãi")
    pattern = "**/api/checklist/items.net"
    return {
        "carousel_autoplay": check(
            11, "carousel_autoplay", region, interval_ms=3000, pause_on_hover=True),
        "carousel_autoplay_plain": check(12, "carousel_autoplay", region, interval_ms=5000),
        "network_state": check(
            13, "network_state", None, url_pattern=pattern, state="empty",
            expect_text="Chưa có sản phẩm"),
        "network_state_loading": check(
            14, "network_state", None, url_pattern=pattern, state="loading",
            expect_text="Đang tải"),
        "network_state_error": check(
            15, "network_state", None, url_pattern=pattern, state="error",
            expect_text="Không tải được"),
        "network_state_no_pattern": check(
            16, "network_state", None, state="empty", expect_text="Trống"),
        # several targets in one row: one test, one page load, the same question for each
        "cursor_on_hover_many": many(17, "cursor_on_hover", cursor="pointer"),
        "link_target_blank_many": many(18, "link_target_blank"),
        # the same name twice on the page: told apart by the part of the page (decision D21)
        "viewport_visible_within": check(
            19, "viewport_visible", TargetRef(role="link", name="Nạp thẻ", within="main")),
        "link_target_blank_within_many": many(20, "link_target_blank", WITHIN),
        # the four read-only checks of the scan-first plan (phase 6)
        "request_ok": check(21, "request_ok", None),
        "request_ok_pattern": check(22, "request_ok", None, url_pattern="**/api/scan/*"),
        "image_loaded": check(23, "image_loaded", TargetRef(alt="Ảnh tải lười")),
        "image_loaded_many": many(24, "image_loaded", GALLERY),
        "link_ok": check(25, "link_ok", TargetRef(role="link", name="Xem chính sách")),
        "api_text_match": check(
            26, "api_text_match", TargetRef(role="heading", name="cửa hàng hoa mai"),
            url_pattern="**/api/scan/products", field="data.shop.name"),
        "api_text_match_array": check(
            27, "api_text_match", TargetRef(text="áo thun cotton"),
            url_pattern="**/api/scan/products", field="data.shop.items[].title"),
    }


MANY = (
    TargetRef(role="button", name="App Store"), TargetRef(text="Google Play"),
    TargetRef(alt="Giả Lập"),
)


GALLERY = (
    TargetRef(alt="Ảnh thư viện một"), TargetRef(alt="Ảnh thư viện hai"),
    TargetRef(alt="Ảnh thư viện ba"),
)


WITHIN = (
    TargetRef(role="link", name="APK", within="main"),
    TargetRef(role="link", name="APK", within="outside"),
    TargetRef(text="Fanpage", within="contentinfo"),
)


def many(row_no, kind, targets=MANY, **params) -> RowPlan:
    return RowPlan(
        row_no=row_no, row_class="check", confidence=0.9, check_kind=kind,
        targets=list(targets), params=params,
    )


def corpus_files() -> dict[str, str]:
    files: dict[str, str] = {}
    plans = corpus_plans()
    for mode in ("resolve", "score"):
        for viewport in VIEWPORTS:
            blocks = []
            for key, plan in plans.items():
                if CHECK_RENDERERS[plan.check_kind].desktop_only and viewport == "mobile":
                    continue
                block = render_test(plan, viewport, URL, mode)
                files[f"{mode}-{key}-{viewport}.spec.ts"] = assemble(viewport, mode, [block])
                blocks.append(block)
            files[f"{mode}-all-kinds-{viewport}.spec.ts"] = assemble(viewport, mode, blocks)
            for key, plan in dynamic_corpus_plans().items():
                if CHECK_RENDERERS[plan.check_kind].desktop_only and viewport == "mobile":
                    continue
                block = render_test(plan, viewport, URL, mode)
                files[f"{mode}-{key}-{viewport}.spec.ts"] = assemble(viewport, mode, [block])
    # The spec that scans the target page when a checklist is planned (decision D20, scan-first).
    files["scan-page.spec.ts"] = render_page_spec(URL)
    return files


def test_corpus_matches_the_renderer_output():
    expected = corpus_files()
    if os.environ.get("UPDATE_CHECKLIST_SPECS") == "1":
        CORPUS.mkdir(parents=True, exist_ok=True)
        for stale in CORPUS.glob("*.spec.ts"):
            stale.unlink()
        for name, source in expected.items():
            (CORPUS / name).write_text(source, encoding="utf-8", newline="\n")
    stored = {path.name: path.read_text(encoding="utf-8") for path in CORPUS.glob("*.spec.ts")}
    assert sorted(stored) == sorted(expected), "corpus file list differs: refresh it with the flag"
    assert stored == expected, "corpus differs from the renderer: refresh it with the flag"


def test_corpus_covers_every_kind_and_viewport_in_both_modes():
    names = {path.name for path in CORPUS.glob("*.spec.ts")}
    for mode in ("resolve", "score"):
        for kind, renderer in CHECK_RENDERERS.items():
            for viewport in VIEWPORTS:
                expected = f"{mode}-{kind}-{viewport}.spec.ts"
                if renderer.desktop_only and viewport == "mobile":
                    assert expected not in names
                else:
                    assert expected in names, expected


def test_every_corpus_file_passes_the_python_source_check():
    for path in CORPUS.glob("*.spec.ts"):
        validate_playwright_test_source(path.read_text(encoding="utf-8"))


def test_no_corpus_file_has_a_banned_call_or_a_page_action():
    for path in CORPUS.glob("*.spec.ts"):
        text = path.read_text(encoding="utf-8")
        for banned in BANNED_CALLS:
            assert banned not in text, f"{path.name} contains {banned}"
        for banned in BANNED_ACTIONS:  # `route.fulfill(` is not a form `fill(`
            assert not re.search(banned, text), f"{path.name} contains {banned}"


def test_resolve_specs_assert_nothing_and_score_specs_always_mark_an_assertion():
    for path in CORPUS.glob("*.spec.ts"):
        text = path.read_text(encoding="utf-8")
        if path.name.startswith("resolve-"):
            assert "AUTOAT_ASSERT" not in text and "expect(" not in text, path.name
            assert text.count("AUTOAT_RESOLVE") == text.count("test(")
        elif path.name.startswith("scan-"):
            assert "AUTOAT_ASSERT" not in text and "expect(" not in text, path.name
            assert text.count("AUTOAT_PAGE") == 1 and text.count("  test(") == 2
        else:
            tests = text.count("test(")
            assert text.count("AUTOAT_ASSERTED") == tests == text.count("asserted(async")


def test_viewport_options_and_test_names():
    desktop = (CORPUS / "score-text_present-desktop.spec.ts").read_text(encoding="utf-8")
    mobile = (CORPUS / "score-text_present-mobile.spec.ts").read_text(encoding="utf-8")
    assert "test.use({ viewport: { width: 1280, height: 720 } });" in desktop
    assert "isMobile: true, hasTouch: true" in mobile and "width: 390, height: 844" in mobile
    assert 'test("r1@desktop"' in desktop and 'test("r1@mobile"' in mobile
    assert f"test.setTimeout({TEST_TIMEOUT_MS})" in desktop


def test_an_attribute_check_by_literal_id_lets_a_missing_element_fail_for_real():
    by_id = (CORPUS / "score-attribute_literal_by_id-desktop.spec.ts").read_text(encoding="utf-8")
    other = (CORPUS / "score-attribute_literal-desktop.spec.ts").read_text(encoding="utf-8")
    assert "if (found > 1) throw new Error('AUTOAT_TARGET_UNRESOLVED')" in by_id
    assert "if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED')" in other
    assert 'locator("[id=\\u0022btn-android\\u0022]")' in by_id


# -- value escaping ----------------------------------------------------------------------------

VALUES = [
    "net", "fetch", "process", "Worker", "child_process", "__dirname", "fs", "vm",
    "https://tpl-vn.atlassian.net/x", "import x from 'y'", "export default 1", "import (x)",
    'say "hi"', "back\\slash", "line\nbreak\r\n", "tab\tchar", "Tiếng Việt có dấu: Đăng ký ✓",
    "emoji 😀", "${template}", "`tick`", "</script>", NASTY, "", "a" * MAX_VALUE_CHARS,
]


@pytest.mark.parametrize("value", VALUES)
def test_a_value_is_escaped_so_that_the_check_passes_and_js_reads_it_back(value):
    text = value_literal(value)
    validate_playwright_test_source(f"const v = {text};")
    assert json.loads(text) == value  # a JS double-quoted string with only \uXXXX escapes
    assert re.fullmatch(r'"(?:[^"\\\r\n]|\\u[0-9a-f]{4})*"', text)


def test_a_value_over_the_limit_is_refused():
    with pytest.raises(ValueError, match="value_too_long"):
        value_literal("a" * (MAX_VALUE_CHARS + 1))


def test_every_blocked_word_is_defused_even_when_glued_to_an_escape():
    for value in ("\nnet", "\"fetch", "\\process", "1\nvm", "neté"):
        validate_playwright_test_source(f"const v = {value_literal(value)};")


# -- markers -----------------------------------------------------------------------------------


def test_a_marker_outside_the_typed_fields_never_reaches_the_source():
    # The renderer only receives the plan; the area groups rows and is never rendered.
    plan = check(4, "viewport_visible", TargetRef(role="link", name="Logo"))
    for mode in ("resolve", "score"):
        rendering = render_checklist([RenderRow(4, MARKER, plan)], URL, mode)
        assert rendering.batches and all(MARKER not in b.source for b in rendering.batches)


def test_a_marker_in_target_text_appears_once_inside_the_escaped_literal():
    plan = check(4, "viewport_visible", TargetRef(text=f"Mua {MARKER} ngay"))
    for mode in ("resolve", "score"):
        for batch in render_checklist([RenderRow(4, "a", plan)], URL, mode).batches:
            assert batch.source.count(MARKER) == 1
            assert f'page.getByText("Mua {MARKER} ngay", {{ exact: true }})' in batch.source


# -- registry and batches ------------------------------------------------------------------------


def test_the_registry_covers_every_kind_of_the_contract():
    assert set(PARAM_RULES) == set(CHECK_RENDERERS)
    plans = [
        check(1, "carousel_autoplay", TargetRef(text="Slide"), interval_ms=3000),
        check(2, "network_state", None, url_pattern="/api", state="empty", expect_text="x"),
    ]
    rendering = render_checklist(
        [RenderRow(plan.row_no, "a", plan) for plan in plans], URL, "resolve")
    assert rendering.unrendered == {}
    assert {n for b in rendering.batches for n in b.row_nos} == {1, 2}


def test_a_plan_the_renderer_cannot_express_is_reported_by_row_number():
    bad_id = check(1, "viewport_visible", TargetRef(literal_id="a\nb"))
    missing = check(2, "seo_meta", None, meta="description")  # no value
    good = check(3, "viewport_visible", TargetRef(text="Ok"))
    rows = [RenderRow(plan.row_no, "a", plan) for plan in (bad_id, missing, good)]
    rendering = render_checklist(rows, URL, "score")
    assert rendering.unrendered == {1: "source_rejected", 2: "source_rejected"}
    assert [b.row_nos for b in rendering.batches] == [(3,), (3,)]


def test_non_check_rows_are_ignored():
    manual = RowPlan(row_no=1, row_class="manual", confidence=0.9, manual_reason="other")
    agent = RowPlan(row_no=2, row_class="agent", confidence=0.9, agent_task="Look at the menu")
    rendering = render_checklist(
        [RenderRow(1, "a", manual), RenderRow(2, "a", agent)], URL, "resolve")
    assert rendering.batches == () and rendering.unrendered == {}


def make_rows(count, kinds, areas=3):
    rows = []
    for index in range(count):
        kind = kinds[index % len(kinds)]
        plan = (
            check(index + 1, kind, TargetRef(text=f"Item {index}"), **PARAMS.get(kind, {}))
            if kind not in ("seo_meta", "url_slug")
            else check(index + 1, kind, None, **PARAMS[kind])
        )
        rows.append(RenderRow(index + 1, f"area-{index % areas}", plan))
    return rows


PARAMS = {
    "cursor_on_hover": {"cursor": "pointer"},
    "style_on_hover": {"property": "color"},
    "seo_meta": {"meta": "title", "value": "T"},
    "url_slug": {"slug": "/x"},
    "carousel_autoplay": {"interval_ms": 3000, "pause_on_hover": True},
    "network_state": {"url_pattern": "**/api/x", "state": "empty", "expect_text": "Trống"},
    "attribute_literal": {"attribute": "type", "value": "text"},
    "api_text_match": {"url_pattern": "**/api/x", "field": "data.items[].name"},
}


def test_batches_respect_the_limits_and_cover_each_row_and_viewport_exactly_once():
    kinds = list(CHECK_RENDERERS)
    rows = make_rows(90, kinds)
    rendering = render_checklist(rows, URL, "score")
    seen: dict[tuple[int, str], int] = {}
    for batch in rendering.batches:
        assert batch.weight_ms <= MAX_BATCH_WEIGHT_MS or len(batch.row_nos) == 1
        assert len(batch.tests) <= MAX_BATCH_TESTS
        assert batch.source.count("\ntest(") == len(batch.tests)
        for number in batch.row_nos:
            seen[(number, batch.viewport)] = seen.get((number, batch.viewport), 0) + 1
    assert set(seen.values()) == {1}
    for row in rows:
        hover = CHECK_RENDERERS[row.plan.check_kind].desktop_only
        assert ((row.row_no, "desktop") in seen) and (((row.row_no, "mobile") in seen) != hover)
    hover_rows = {r.row_no for r in rows if CHECK_RENDERERS[r.plan.check_kind].desktop_only}
    assert rendering.mobile_na == hover_rows


def test_rows_of_one_area_share_a_batch_and_areas_do_not_mix():
    rows = make_rows(6, ["viewport_visible"], areas=2)
    rendering = render_checklist(rows, URL, "resolve")
    desktop = [b for b in rendering.batches if b.viewport == "desktop"]
    assert sorted(b.row_nos for b in desktop) == [(1, 3, 5), (2, 4, 6)]
    assert [b.batch_no for b in desktop] == [1, 2]


def test_a_small_limit_splits_an_area_and_a_heavy_row_still_fits_alone():
    rows = make_rows(5, ["style_on_hover"], areas=1)
    split = render_checklist(rows, URL, "resolve", max_tests=2, max_weight_ms=100_000)
    assert [b.row_nos for b in split.batches] == [(1, 2), (3, 4), (5,)]
    heavy = render_checklist(rows, URL, "resolve", max_weight_ms=1)
    assert [b.row_nos for b in heavy.batches] == [(n,) for n in range(1, 6)]


def test_worst_case_of_a_batch_stays_under_the_worker_ceiling():
    # a timed-out test also costs a worker respawn (measured about 2.8 s)
    assert MAX_BATCH_TESTS * (TEST_TIMEOUT_MS + RESPAWN_MS) < 60_000


def test_hover_checks_have_no_mobile_test():
    rows = make_rows(2, ["cursor_on_hover", "style_on_hover"], areas=1)
    rendering = render_checklist(rows, URL, "score")
    assert [b.viewport for b in rendering.batches] == ["desktop"]
    assert rendering.mobile_na == {1, 2}


# -- several targets in one row ------------------------------------------------------------------


def test_a_row_with_several_targets_is_one_test_that_asks_every_target():
    plan = many(17, "cursor_on_hover", cursor="pointer")
    resolve = render_test(plan, "desktop", URL, "resolve")
    score = render_test(plan, "desktop", URL, "score")
    for source in (resolve, score):
        validate_playwright_test_source(source)
        assert source.count("test(") == 1 and source.count("page.goto(") == 1
        assert 'page.getByRole("button", { name: "App Store", exact: true }),' in source
        assert 'page.getByText("Google Play", { exact: true }),' in source
        assert 'page.getByAltText("Gi\\u1ea3 L\\u1eadp", { exact: true }),' in source or (
            'page.getByAltText("Giả Lập", { exact: true }),' in source)
        assert f"test.setTimeout({TEST_TIMEOUT_MS + 2 * PER_TARGET_TIMEOUT_MS})" in source
    # resolve: one part per target, and the row's count is the first target that is not unique
    assert "parts.push({ count: found" in resolve and "expect(" not in resolve
    assert "parts.find((part) => part.count !== 1) || parts[0]" in resolve
    assert resolve.count("AUTOAT_RESOLVE") == 1
    # score: every target must match one element, all are asked, the failed ones are named
    assert "if ((await target.count()) !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');" in score
    assert 'const names = ["App Store", "Google Play",' in score
    assert score.count("await target.hover(") == 1 and "failed.push(names[index]);" in score
    assert score.count("AUTOAT_ASSERTED") == 1 == score.count("asserted(async")


def test_within_narrows_every_way_of_finding_a_target_to_one_part_of_the_page():
    inside = 'page.getByRole("main")'
    assert locator_code(TargetRef(role="link", name="APK", within="main")) == (
        inside + '.getByRole("link", { name: "APK", exact: true })')
    assert locator_code(TargetRef(text="APK", within="main")) == (
        inside + '.getByText("APK", { exact: true })')
    assert locator_code(TargetRef(alt="Logo", within="banner")).startswith(
        'page.getByRole("banner").getByAltText(')
    assert locator_code(TargetRef(label="Email", within="contentinfo")).startswith(
        'page.getByRole("contentinfo").getByLabel(')
    assert locator_code(TargetRef(literal_id="apk", within="navigation")).startswith(
        'page.getByRole("navigation").locator(')
    # no part given: the whole page, exactly as before
    assert locator_code(TargetRef(role="link", name="APK")) == (
        'page.getByRole("link", { name: "APK", exact: true })')


def test_outside_keeps_the_elements_that_sit_in_no_landmark():
    code = locator_code(TargetRef(role="link", name="APK", within="outside"))
    assert code == (
        'page.getByRole("link", { name: "APK", exact: true })'
        f".and(page.locator({json.dumps(OUTSIDE_LANDMARKS)}))"
    )
    # A fixed selector of the platform: nothing of the target reaches it.
    assert "APK" not in OUTSIDE_LANDMARKS and OUTSIDE_LANDMARKS.startswith(":not(:is(main, ")
    for part in ("nav", "aside", "[role=banner]", "[role=contentinfo]", "header:not(", "footer:not("):  # noqa: E501
        assert part in OUTSIDE_LANDMARKS
    with pytest.raises(ValueError, match="target_missing"):
        locator_code(TargetRef(within="outside"))


def test_a_scoped_target_renders_in_both_modes_and_passes_the_source_check():
    for mode in ("resolve", "score"):
        source = assemble("desktop", mode, [
            render_test(many(20, "link_target_blank", WITHIN), "desktop", URL, mode)])
        validate_playwright_test_source(source)
        assert source.count('page.getByRole("main").getByRole("link"') == 1
        assert source.count(".and(page.locator(") == 1
        assert 'page.getByRole("contentinfo").getByText("Fanpage"' in source


def test_a_kind_that_takes_one_element_refuses_a_list_of_targets():
    for kind in sorted(set(CHECK_RENDERERS) - MULTI_TARGET_KINDS):
        plan = many(1, kind, **PARAMS.get(kind, {}))
        with pytest.raises(ValueError, match="targets_not_supported"):
            render_test(plan, "desktop", URL, "score")
        rendering = render_checklist([RenderRow(1, "a", plan)], URL, "score")
        assert rendering.batches == () and rendering.unrendered == {1: "source_rejected"}


def test_a_test_with_many_targets_takes_the_batch_places_its_timeout_is_worth():
    ceiling = MAX_BATCH_TESTS * (TEST_TIMEOUT_MS + RESPAWN_MS)
    full = [TargetRef(text=f"Item {n}") for n in range(MAX_TARGETS)]
    rows = [
        RenderRow(n, "a", many(n, "viewport_visible", targets=full[:size]))
        for n, size in enumerate((MAX_TARGETS, MAX_TARGETS, 2, 5, 3, MAX_TARGETS), start=1)
    ] + [RenderRow(n, "a", check(n, "viewport_visible", TargetRef(text="One"))) for n in (7, 8)]
    rendering = render_checklist(rows, URL, "score", max_weight_ms=10**9)
    assert rendering.unrendered == {}
    seen = []
    for batch in rendering.batches:
        timeouts = [int(value) for value in re.findall(r"test\.setTimeout\((\d+)\)", batch.source)]
        assert len(timeouts) == len(batch.tests)
        # the worst case of the batch: every test hangs until its own timeout, then a respawn
        assert sum(value + RESPAWN_MS for value in timeouts) <= ceiling, batch.row_nos
        if batch.viewport == "desktop":
            seen += batch.row_nos
    assert seen == [1, 2, 3, 4, 5, 6, 7, 8]
    assert len({b.batch_no for b in rendering.batches}) > 2  # 8 one-target rows would take 2


def test_extra_targets_add_to_the_weight_of_a_batch():
    one = render_checklist(
        [RenderRow(1, "a", check(1, "viewport_visible", TargetRef(text="One")))], URL, "score")
    three = render_checklist([RenderRow(1, "a", many(1, "viewport_visible"))], URL, "score")
    assert three.batches[0].weight_ms > one.batches[0].weight_ms
