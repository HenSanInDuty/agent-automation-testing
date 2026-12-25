"""Deterministic Playwright source for the `check` rows of a checklist (ADR-049).

No model is called here. A spec is fixed templates plus values taken only from the typed fields of
a `RowPlan` (`target.*`, `params.*`), each one through `value_literal`. Two modes render the same
locator: `resolve` records what the target matched and asserts nothing; `score` asserts, marks a
real assertion failure with `AUTOAT_ASSERT` and a finished assertion with `AUTOAT_ASSERTED`.
Rows that cannot be rendered are reported by `row_no`, never silently dropped.
"""

import json
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from auto_at.contracts.checklist_analysis import MULTI_TARGET_KINDS, RowPlan, TargetRef
from auto_at.contracts.execution import validate_playwright_test_source

from application.vision_source_renderer import literal

Mode = Literal["resolve", "score"]
VIEWPORTS: dict[str, dict[str, object]] = {
    "desktop": {"width": 1280, "height": 720},
    "mobile": {"width": 390, "height": 844},
}

# Batch sizing. The worker kills a run at 65 s and then loses every result of it, so one batch must
# finish well inside that. A test that hits `test.setTimeout` costs more than the timeout:
# Playwright starts a fresh worker process for the next test (measured 2026-11-29 on the local
# stack, every test hanging on purpose, T = 8 s: 3 tests 33.6 s, 5 tests 54.6 s, 6 tests 64.9 s,
# i.e. about T + 2.8 s each). Worst case of a batch =
# MAX_BATCH_TESTS x (TEST_TIMEOUT_MS + RESPAWN_MS).
# Measured values (phase 5, reports/phase-05/be-developer-r3.md and -r4.md):
# fixture typical rows, 12 tests: 31 s; 12 tests that each wait for a missing element: 47 s (3.9 s
# each). mongchiton.vn is slower per test: the page itself loads in 1.1 to 1.4 s (DOMContentLoaded
# 0.5 to 0.8 s) but a test costs 7 s with no work at all and 8.9 to 11.6 s with real checks, so a
# batch of 5 took 55.3 s (passed, 5 of 5 tests reported) and batches of 6 or 8 were killed at 65 s.
# The extra seconds are spent outside the page load (worker limited to 1 CPU; not located yet).
# Hence 4 per batch: about 44 s on mongchiton, 10 to 20 s on a light site.
TEST_TIMEOUT_MS = 8_000
RESPAWN_MS = 3_000
MAX_BATCH_TESTS = 4  # worst case 4 x (8 s + 3 s) = 44 s; mongchiton ~11 s per test
MAX_BATCH_WEIGHT_MS = 8_000  # four average tests (weights are about 2 s each)
LOAD_WAIT_MS = 3_000  # `load` is awaited this long after DOMContentLoaded, never longer
ATTACH_WAIT_MS = 3_000  # a late element is not an error; a missing one is reported after this
EXPECT_TIMEOUT_MS = 2_000
# A row with several targets (`RowPlan.targets`) is one test that loads the page once and asks
# each target in turn. Every target after the first adds this much to the test timeout (a hover
# and its assertion are two waits of EXPECT_TIMEOUT_MS at worst) and to the batch weight; the
# test then takes as many of the MAX_BATCH_TESTS places as its timeout is worth (`_places`).
PER_TARGET_TIMEOUT_MS = 2_500
PER_TARGET_WEIGHT_MS = 800
MAX_VALUE_CHARS = 200

# Properties compared before and after `hover()` (kebab-case, as `getPropertyValue` wants them).
HOVER_STYLE_PROPERTIES = (
    "color", "background-color", "border-color", "box-shadow", "opacity", "transform",
    "text-decoration-line", "outline-color",
)

# Words the Python source check (`validate_playwright_test_source`) rejects anywhere, even inside a
# string, plus `import` / `export` which its import pattern matches. A value that contains one has
# the first character of that word written as a unicode escape; the JS string is unchanged.
_BLOCKED_WORDS = frozenset({
    "require", "eval", "Function", "fetch", "XMLHttpRequest", "WebSocket", "Worker", "process",
    "Buffer", "__dirname", "__filename", "child_process", "cluster", "dgram", "dns", "fs", "net",
    "tls", "vm", "worker_threads", "import", "export",
})
_WORD = re.compile(r"[A-Za-z0-9_]+")
_SHORT_ESCAPE = re.compile(r'\\["\\/bfnrt]')


def _long_form(match: re.Match[str]) -> str:
    return f"\\u{ord(json.loads(chr(34) + match.group() + chr(34))):04x}"


def _defuse(match: re.Match[str]) -> str:
    word = match.group()
    return f"\\u{ord(word[0]):04x}{word[1:]}" if word in _BLOCKED_WORDS else word


def value_literal(value: str) -> str:
    """A double-quoted JS string for `value`; JSON-compatible, so `json.loads` reads it back.

    Every escape is the `\\uXXXX` form: a two-character escape such as `\\n` would glue its letter
    to the next word (`\\net`) and be mistaken for a blocked word by the source check.
    """
    if not isinstance(value, str) or len(value) > MAX_VALUE_CHARS:
        raise ValueError("value_too_long")
    return _WORD.sub(_defuse, _SHORT_ESCAPE.sub(_long_form, literal(value)))


def _css_string(value: str) -> str:
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in value):
        raise ValueError("control_character")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


# `TargetRef.within == "outside"`: the element is in none of the five landmarks. The page outline
# the model reads is made by Playwright, so this follows Playwright's own rule (1.50.1,
# `kAncestorPreventingLandmark`): a <header> or <footer> inside sectioning content is no landmark.
# A platform constant, never built from checklist text.
_SECTIONING = (
    "article, aside, main, nav, section, [role=article], [role=complementary], [role=main], "
    "[role=navigation], [role=region]"
)
_LANDMARKS = (
    "main, [role=main], nav, [role=navigation], aside, [role=complementary], [role=banner], "
    f"[role=contentinfo], header:not(:is({_SECTIONING}) *), footer:not(:is({_SECTIONING}) *)"
)
OUTSIDE_LANDMARKS = f":not(:is({_LANDMARKS}) *)"


def _found_by(scope: str, target: TargetRef) -> str:
    if target.role and target.name:
        role, name = value_literal(target.role), value_literal(target.name)
        return f"{scope}.getByRole({role}, {{ name: {name}, exact: true }})"
    if target.text:
        return f"{scope}.getByText({value_literal(target.text)}, {{ exact: true }})"
    if target.alt:
        return f"{scope}.getByAltText({value_literal(target.alt)}, {{ exact: true }})"
    if target.label:
        return f"{scope}.getByLabel({value_literal(target.label)}, {{ exact: true }})"
    selector = "[id=" + _css_string(target.literal_id or "") + "]"
    return f"{scope}.locator({value_literal(selector)})"


def locator_code(target: TargetRef | None) -> str:
    """The Playwright locator for a described target (role+name, text, alt, label, then id).

    `within` narrows it to one landmark of the page, or to what is in no landmark.
    """
    if target is None or target.is_empty():
        raise ValueError("target_missing")
    if target.within == "outside":
        return f"{_found_by('page', target)}.and(page.locator({literal(OUTSIDE_LANDMARKS)}))"
    if target.within:
        return _found_by(f"page.getByRole({value_literal(target.within)})", target)
    return _found_by("page", target)


def _param(plan: RowPlan, key: str, default: str | None = None) -> str:
    value = plan.params.get(key, default)
    if not isinstance(value, str) or not value:
        raise ValueError("missing_param")
    return value


_WAIT = f"{{ timeout: {EXPECT_TIMEOUT_MS} }}"

# -- one assertion body per check kind (lines inside `asserted(async () => { ... })`) --------------


def _text_present(plan: RowPlan) -> list[str]:
    text = plan.params.get("text") or (plan.target.text if plan.target else None)
    lines = [f"await expect(target).toBeVisible({_WAIT});"]
    if isinstance(text, str) and text:
        lines.append(f"await expect(target).toContainText({value_literal(text)}, {_WAIT});")
    return lines


def _viewport_visible(plan: RowPlan) -> list[str]:
    return [f"await expect(target).toBeVisible({_WAIT});"]


def _link_target_blank(plan: RowPlan) -> list[str]:
    lines = [
        "const link = target.locator('xpath=ancestor-or-self::a[1]');",
        f"await expect(link).toHaveAttribute('target', '_blank', {_WAIT});",
        "const href = (await link.getAttribute('href')) || '';",
        "if (!href) throw new Error('link has no href');",
    ]
    if "href_contains" in plan.params:
        needle = value_literal(_param(plan, "href_contains"))
        lines.append(f"if (!href.includes({needle})) throw new Error('href text missing');")
    return lines


def _cursor_on_hover(plan: RowPlan) -> list[str]:
    cursor = value_literal(_param(plan, "cursor", "pointer"))
    return [
        f"await target.hover({_WAIT});",
        f"await expect(target).toHaveCSS('cursor', {cursor}, {_WAIT});",
    ]


def _style_on_hover(plan: RowPlan) -> list[str]:
    properties = "[" + ", ".join(value_literal(name) for name in HOVER_STYLE_PROPERTIES) + "]"
    return [
        f"const properties = {properties};",
        "const read = () => target.evaluate((node, names) => {",
        "  const style = getComputedStyle(node);",
        "  return names.map((name) => style.getPropertyValue(name));",
        "}, properties);",
        "const before = await read();",
        f"await target.hover({_WAIT});",
        "await page.waitForTimeout(400);",
        "const after = await read();",
        "if (JSON.stringify(before) === JSON.stringify(after)) {",
        "  throw new Error('style did not change on hover');",
        "}",
    ]


def _attribute_literal(plan: RowPlan) -> list[str]:
    attribute = value_literal(_param(plan, "attribute"))
    value = value_literal(_param(plan, "value"))
    return [f"await expect(target).toHaveAttribute({attribute}, {value}, {_WAIT});"]


def _seo_meta(plan: RowPlan) -> list[str]:
    name, value = value_literal(_param(plan, "meta")), value_literal(_param(plan, "value"))
    return [
        "const content = await page.evaluate((name) => {",
        "  if (name === 'title') return document.title;",
        "  const meta = Array.from(document.querySelectorAll('meta')).find(",
        "    (item) => [item.getAttribute('name'), item.getAttribute('property')].includes(name));",
        "  return meta ? meta.getAttribute('content') : null;",
        f"}}, {name});",
        f"if (content === null || content.trim() !== {value}) throw new Error('meta differs');",
    ]


def _url_slug(plan: RowPlan) -> list[str]:
    slug = value_literal(_param(plan, "slug"))
    return [
        "const path = new URL(page.url()).pathname;",
        f"if (!path.includes({slug})) throw new Error('url lacks the slug');",
    ]


@dataclass(frozen=True)
class CheckRenderer:
    weight_ms: int  # estimated time of one test of this kind, load included
    assertion: Callable[[RowPlan], list[str]]
    page_level: bool = False  # no element: the page itself is what is checked
    desktop_only: bool = False  # hover: there is no pointer on mobile (recorded as `na`)
    # A literal id that is not on the page is a real failure of the page, not an unresolved
    # target: the score spec lets the missing element reach its assertion.
    missing_is_failure: bool = False
    # Optional hooks of the dynamic kinds (`checklist_checks_dynamic`); None keeps the template.
    resolve: Callable[[RowPlan], list[str]] | None = None  # lines that define `record`
    pre_assert: Callable[[RowPlan], list[str]] | None = None  # score: runs before `asserted`
    timeout_extra_ms: int = 0  # score only: added to the test timeout (the test waits on purpose)
    # score only: lines that run before the page is loaded (a listener that must see every
    # response of the load); the test then loads the page once, not twice
    pre_goto: Callable[[RowPlan], list[str]] | None = None


def _image_loaded(plan: RowPlan) -> list[str]:
    """An image is loaded when the browser finished it and it has a size. An image the page loads
    lazily is scrolled to and given 3 s; one still empty after that has failed."""
    return [
        "const loaded = () => target.evaluate((node) => {",
        "  const image = node.tagName === 'IMG' ? node : node.querySelector('img');",
        "  return image !== null && image.complete && image.naturalWidth > 0;",
        "});",
        "if (!(await loaded())) {",
        "  await target.scrollIntoViewIfNeeded({ timeout: 2000 }).catch(() => undefined);",
        "  for (let waited = 0; waited < 3000 && !(await loaded()); waited += 250) {",
        "    await page.waitForTimeout(250);",
        "  }",
        "}",
        "if (!(await loaded())) throw new Error('image is not loaded');",
    ]


CHECK_RENDERERS: dict[str, CheckRenderer] = {
    "text_present": CheckRenderer(2_000, _text_present),
    "viewport_visible": CheckRenderer(2_000, _viewport_visible),
    "link_target_blank": CheckRenderer(2_000, _link_target_blank),
    "cursor_on_hover": CheckRenderer(2_800, _cursor_on_hover, desktop_only=True),
    "style_on_hover": CheckRenderer(3_800, _style_on_hover, desktop_only=True),
    "attribute_literal": CheckRenderer(2_000, _attribute_literal, missing_is_failure=True),
    "seo_meta": CheckRenderer(1_800, _seo_meta, page_level=True),
    "url_slug": CheckRenderer(1_600, _url_slug, page_level=True),
    "image_loaded": CheckRenderer(2_800, _image_loaded),
}


# -- one test ------------------------------------------------------------------------------------


def name_of_test(row_no: int, viewport: str) -> str:
    return f"r{row_no}@{viewport}"


_PUSH_RESOLVE = [
    "test.info().annotations.push({",
    "  type: 'AUTOAT_RESOLVE', description: JSON.stringify(record) });",
]


def _resolve_record(page_level: bool) -> list[str]:
    if page_level:
        return [
            "const title = (await page.title()).slice(0, 120);",
            "const record = { count: 1, tag: 'page', name: title, html_excerpt: '' };",
            *_PUSH_RESOLVE,
        ]
    return [
        "const info = found === 1 ? await target.evaluate((node) => ({",
        "  tag: node.tagName.toLowerCase(),",
        "  name: (node.getAttribute('aria-label') || node.textContent || '').trim().slice(0, 120),",
        "  html: node.outerHTML.slice(0, 300),",
        "})) : null;",
        "const record = { count: found, tag: info ? info.tag : null,",
        "  name: info ? info.name : null, html_excerpt: info ? info.html : null };",
        *_PUSH_RESOLVE,
    ]


def _by_literal_id(plan: RowPlan) -> bool:
    return bool(plan.target and plan.target.literal_id)


def _target_word(target: TargetRef) -> str:
    """The words a failure message names a target by (never a selector)."""
    word = target.name or target.text or target.alt or target.label or target.literal_id or ""
    return word[:40]


def _extra_targets(plan: RowPlan) -> int:
    return len(plan.targets) - 1 if plan.targets else 0


def _many_targets(plan: RowPlan, assertion: list[str], mode: Mode) -> list[str]:
    """The body of a test that asks the same question of every element in `plan.targets`.

    `resolve` records one part per target and reports, as the row's own count, the first target
    that did not match exactly one element (so the "resolved" rule of a row stays `count === 1`).
    `score` needs every target to match one element, asks them all and fails with the names of
    the targets that failed.
    """
    targets = plan.targets or []
    lines = [
        "const targets = [",
        *(f"  {locator_code(target)}," for target in targets),
        "];",
        "await Promise.all(targets.map((item) => item.first()",
        f"  .waitFor({{ state: 'attached', timeout: {ATTACH_WAIT_MS} }}).catch(() => undefined)));",
    ]
    if mode == "resolve":
        return [
            *lines,
            "const parts = [];",
            "for (const target of targets) {",
            "  const found = await target.count();",
            "  const info = found === 1 ? await target.evaluate((node) => ({",
            "    tag: node.tagName.toLowerCase(),",
            "    name: (node.getAttribute('aria-label') || node.textContent || '')",
            "      .trim().slice(0, 120),",
            "    html: node.outerHTML.slice(0, 300),",
            "  })) : null;",
            "  parts.push({ count: found, tag: info ? info.tag : null,",
            "    name: info ? info.name : null, html_excerpt: info ? info.html : null });",
            "}",
            "const shown = parts.find((part) => part.count !== 1) || parts[0];",
            "const record = { count: shown.count, tag: shown.tag, name: shown.name,",
            "  html_excerpt: shown.html_excerpt, parts };",
            *_PUSH_RESOLVE,
        ]
    names = ", ".join(value_literal(_target_word(target)) for target in targets)
    return [
        *lines,
        "for (const target of targets) {",
        "  if ((await target.count()) !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');",
        "}",
        f"const names = [{names}];",
        "await asserted(async () => {",
        "  const failed: string[] = [];",
        "  let first = '';",
        "  for (let index = 0; index < targets.length; index += 1) {",
        "    const target = targets[index];",
        "    try {",
        *("    " + line for line in assertion),
        "    } catch (error) {",
        "      const text = error instanceof Error ? error.message : String(error);",
        "      if (!failed.length) {",
        "        first = text.replace(/\\u001b\\[[0-9;]*m/g, '').replace(/\\s+/g, ' ')",
        "          .slice(0, 120);",
        "      }",
        "      failed.push(names[index]);",
        "    }",
        "  }",
        "  if (failed.length) {",
        "    throw new Error(failed.length + ' of ' + targets.length + ' elements failed: '",
        "      + failed.join(', ').slice(0, 140) + '. ' + first);",
        "  }",
        "});",
    ]


def _one_target(
    plan: RowPlan, renderer: "CheckRenderer", assertion: list[str], mode: Mode
) -> list[str]:
    body: list[str] = []
    if not renderer.page_level:
        body += [
            f"const target = {locator_code(plan.target)};",
            f"await target.first().waitFor({{ state: 'attached', timeout: {ATTACH_WAIT_MS} }})",
            "  .catch(() => undefined);",
            "const found = await target.count();",
        ]
    if mode == "resolve":
        if renderer.resolve is None:
            return body + _resolve_record(renderer.page_level)
        return [*body, *renderer.resolve(plan), *_PUSH_RESOLVE]
    if not renderer.page_level:
        lenient = renderer.missing_is_failure and _by_literal_id(plan)
        unresolved = "found > 1" if lenient else "found !== 1"
        body.append(f"if ({unresolved}) throw new Error('AUTOAT_TARGET_UNRESOLVED');")
    if renderer.pre_assert is not None:
        body += renderer.pre_assert(plan)
    return [*body, "await asserted(async () => {", *assertion, "});"]


def render_test(plan: RowPlan, viewport: str, target_url: str, mode: Mode) -> str:
    """One `test(...)` block. Raises ValueError for a plan this renderer cannot express."""
    renderer = CHECK_RENDERERS[plan.check_kind or ""]
    # Built in both modes: a row the score spec would refuse is refused by resolve too, so the
    # reviewer is told before approving, not after.
    assertion = ["  " + line for line in renderer.assertion(plan)]
    name = value_literal(name_of_test(plan.row_no, viewport))
    if plan.targets and plan.check_kind not in MULTI_TARGET_KINDS:
        raise ValueError("targets_not_supported")
    timeout = (
        TEST_TIMEOUT_MS + PER_TARGET_TIMEOUT_MS * _extra_targets(plan)
        + (renderer.timeout_extra_ms if mode == "score" else 0)
    )
    before_load = renderer.pre_goto(plan) if renderer.pre_goto and mode == "score" else []
    lines = [
        f"test({name}, async ({{ page }}) => {{",
        f"  test.setTimeout({timeout});",
        *("  " + line for line in before_load),
        f"  await page.goto({value_literal(target_url)}, {{ waitUntil: 'domcontentloaded' }});",
        f"  await page.waitForLoadState('load', {{ timeout: {LOAD_WAIT_MS} }})",
        "    .catch(() => undefined);",
    ]
    body = (
        _many_targets(plan, assertion, mode) if plan.targets
        else _one_target(plan, renderer, assertion, mode)
    )
    if mode == "score":
        kind = value_literal(plan.check_kind or "")
        body.append(
            f"test.info().annotations.push({{ type: 'AUTOAT_ASSERTED', description: {kind} }});"
        )
    lines += ["  " + line for line in body]
    lines.append("});")
    return "\n".join(lines)


_ASSERTED_HELPER = (
    "async function asserted(run: () => Promise<void>): Promise<void> {\n"
    "  try { await run(); } catch (error) {\n"
    "    const text = error instanceof Error ? error.message : String(error);\n"
    "    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));\n"
    "  }\n"
    "}"
)


def spec_header(viewport: str, mode: Mode) -> str:
    size = VIEWPORTS[viewport]
    options = f"viewport: {{ width: {size['width']}, height: {size['height']} }}"
    if viewport == "mobile":
        options += ", isMobile: true, hasTouch: true"
    parts = ["import { test, expect } from '@playwright/test';", f"test.use({{ {options} }});"]
    if mode == "score":
        parts.append(_ASSERTED_HELPER)
    return "\n".join(parts)


def assemble(viewport: str, mode: Mode, tests: Iterable[str]) -> str:
    return spec_header(viewport, mode) + "\n" + "\n".join(tests) + "\n"


# -- batches -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RenderRow:
    row_no: int
    area: str  # groups rows into batches; never reaches the source
    plan: RowPlan


@dataclass(frozen=True)
class Batch:
    batch_no: int
    viewport: str
    source: str
    tests: tuple[str, ...]  # test names, in source order
    row_nos: tuple[int, ...]
    weight_ms: int


@dataclass(frozen=True)
class Rendering:
    batches: tuple[Batch, ...]
    unrendered: dict[int, str]  # row_no -> kind_not_supported | source_rejected
    mobile_na: frozenset[int] = field(default_factory=frozenset)  # hover rows: no mobile test


Member = tuple[RenderRow, CheckRenderer]


def _weight(member: Member) -> int:
    row, renderer = member
    return renderer.weight_ms + PER_TARGET_WEIGHT_MS * _extra_targets(row.plan)


def _places(member: Member) -> int:
    """How many of the batch's test places one test takes: 1, plus one for every further
    `TEST_TIMEOUT_MS + RESPAWN_MS` its longer timeout can cost when it hangs."""
    extra = PER_TARGET_TIMEOUT_MS * _extra_targets(member[0].plan)
    return 1 + -(-extra // (TEST_TIMEOUT_MS + RESPAWN_MS))


def _chunks(
    groups: Iterable[list[Member]], max_tests: int, max_weight_ms: int
) -> list[list[Member]]:
    chunks: list[list[Member]] = []
    for group in groups:
        chunk: list[Member] = []
        for item in group:
            weight = sum(_weight(member) for member in chunk) + _weight(item)
            places = sum(_places(member) for member in chunk) + _places(item)
            if chunk and (places > max_tests or weight > max_weight_ms):
                chunks.append(chunk)
                chunk = []
            chunk.append(item)
        chunks.append(chunk)
    return chunks


def render_checklist(
    rows: Sequence[RenderRow], target_url: str, mode: Mode, *,
    max_tests: int = MAX_BATCH_TESTS, max_weight_ms: int = MAX_BATCH_WEIGHT_MS,
) -> Rendering:
    """Group the `check` rows by area, split each group by weight, and render one spec per
    (batch, viewport). A row that is not rendered is named in `unrendered`."""
    unrendered: dict[int, str] = {}
    mobile_na: set[int] = set()
    groups: dict[str, list[Member]] = {}
    for row in sorted(rows, key=lambda item: item.row_no):
        if row.plan.row_class != "check":
            continue
        renderer = CHECK_RENDERERS.get(row.plan.check_kind or "")
        if renderer is None:
            unrendered[row.row_no] = "kind_not_supported"
            continue
        try:
            for viewport in VIEWPORTS:
                if not (renderer.desktop_only and viewport == "mobile"):
                    block = render_test(row.plan, viewport, target_url, mode)
                    validate_playwright_test_source(block)
        except ValueError:
            unrendered[row.row_no] = "source_rejected"
            continue
        if renderer.desktop_only:
            mobile_na.add(row.row_no)
        groups.setdefault(row.area, []).append((row, renderer))

    batches: list[Batch] = []
    for batch_no, chunk in enumerate(_chunks(groups.values(), max_tests, max_weight_ms), start=1):
        for viewport in VIEWPORTS:
            members = [
                (row, renderer) for row, renderer in chunk
                if not (renderer.desktop_only and viewport == "mobile")
            ]
            if not members:
                continue
            tests = (render_test(row.plan, viewport, target_url, mode) for row, _ in members)
            source = assemble(viewport, mode, tests)
            if len(source) > 100_000:
                raise ValueError("rendered_source_limit")
            validate_playwright_test_source(source)
            batches.append(Batch(
                batch_no, viewport, source,
                tuple(name_of_test(row.row_no, viewport) for row, _ in members),
                tuple(row.row_no for row, _ in members),
                sum(_weight(member) for member in members),
            ))
    return Rendering(tuple(batches), unrendered, frozenset(mobile_na))


# Registers carousel_autoplay and network_state in CHECK_RENDERERS (phase 10).
import application.checklist_checks_dynamic  # noqa: E402,F401
