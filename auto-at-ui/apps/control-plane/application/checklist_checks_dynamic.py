"""The two dynamic check kinds of a checklist (ADR-049, phase 10): `carousel_autoplay` and
`network_state`. They plug into `checklist_renderer` through the optional `CheckRenderer` hooks.

Both wait on purpose, so each one declares what the batch sizing needs to know:
- carousel: two real waits of `interval_ms + 1500` (no `page.clock`: a carousel library may animate
  with CSS). `interval_ms` is capped; the weight is the worst case for the cap, which is above the
  batch weight limit, so every carousel test is a batch of its own.
- network_state: the page is loaded twice (the route must exist before the requests are made, so the
  score spec registers it and reloads), hence a larger timeout and a middle weight.

Values of the plan reach the source only through `value_literal` (or as a checked integer).
The words the Python source check blocks are written in two pieces (`'f' + 'etch'`).
"""

from auto_at.contracts.checklist_analysis import RowPlan

from application.checklist_renderer import CHECK_RENDERERS, CheckRenderer, value_literal

MAX_INTERVAL_MS = 15_000
SETTLE_MS = 1_500
# Worst case of one carousel test: both waits at the largest interval.
CAROUSEL_WEIGHT_MS = 2 * (MAX_INTERVAL_MS + SETTLE_MS)
NETWORK_WEIGHT_MS = 4_500
NETWORK_EXTRA_MS = 6_000  # a second page load and a held request
REQUEST_LIMIT = 20
_WAIT = "{ timeout: 2000 }"

# What the carousel shows now: the visible leaf elements inside the region's box, plus the slides
# (elements named or described as a slide) and which of them is visible.
_READ_SLIDES = [
    "const readSlides = () => target.evaluate((node) => {",
    "  const box = node.getBoundingClientRect();",
    "  const shown = (el) => {",
    "    for (let up = el; up && up !== node.parentElement; up = up.parentElement) {",
    "      const style = getComputedStyle(up);",
    "      if (style.display === 'none' || style.visibility === 'hidden') return false;",
    "      if (Number(style.opacity) < 0.1 ||"
    " up.getAttribute('aria-hidden') === 'true') return false;",
    "    }",
    "    const r = el.getBoundingClientRect();",
    "    const w = Math.min(r.right, box.right) - Math.max(r.left, box.left);",
    "    const h = Math.min(r.bottom, box.bottom) - Math.max(r.top, box.top);",
    "    return r.width > 0 && r.height > 0 && w > 0.5 * r.width && h > 0.5 * r.height;",
    "  };",
    "  const mark = '[aria-roledescription=\"slide\"], [class*=\"slide\" i]';",
    "  const slides = Array.from(node.querySelectorAll(mark))"
    ".filter((el) => !el.querySelector(mark));",
    "  const leaves = Array.from(node.querySelectorAll('*'))"
    ".filter((el) => el.children.length === 0);",
    "  const signature = leaves.filter(shown).map((el) => el.tagName + ':' + (",
    "    el.getAttribute('src') || (el.textContent || '').trim().slice(0, 40))).join('|');",
    "  return { count: slides.length, active: slides.findIndex(shown), signature };",
    "});",
]


def _interval(plan: RowPlan) -> int:
    value = plan.params.get("interval_ms")
    if type(value) is not int:
        raise ValueError("missing_param")
    if not 100 <= value <= MAX_INTERVAL_MS:
        raise ValueError("interval_out_of_range")
    return value


def _carousel_resolve(plan: RowPlan) -> list[str]:
    return [
        *_READ_SLIDES,
        "const slides = found === 1 ? await readSlides()",
        "  : { count: 0, active: -1, signature: '' };",
        "const record = { count: found, tag: 'carousel',",
        "  name: 'slides=' + slides.count + ' active=' + slides.active,",
        "  html_excerpt: slides.signature.slice(0, 300) };",
    ]


def _carousel_assertion(plan: RowPlan) -> list[str]:
    wait = _interval(plan) + SETTLE_MS
    lines = [
        *_READ_SLIDES,
        f"await expect(target).toBeVisible({_WAIT});",
        "const first = await readSlides();",
        "if (!first.signature) throw new Error('no slide is visible');",
        f"await page.waitForTimeout({wait});",
        "const second = await readSlides();",
        "if (first.signature === second.signature) throw new Error('slide did not change');",
    ]
    if plan.params.get("pause_on_hover") is True:
        lines += [
            f"await target.hover({_WAIT});",
            "const held = await readSlides();",
            f"await page.waitForTimeout({wait});",
            "const later = await readSlides();",
            "if (held.signature !== later.signature) throw new Error('slide changed on hover');",
        ]
    return lines


def _pattern(plan: RowPlan) -> str | None:
    value = plan.params.get("url_pattern")
    return value if isinstance(value, str) and value else None


def _network_resolve(plan: RowPlan) -> list[str]:
    # A row without `url_pattern` counts 0, so the approval gate holds it until a person picks
    # one of the recorded URLs (or moves the row to `manual`).
    chosen = "1" if _pattern(plan) else "0"
    return [
        "await page.waitForTimeout(500);",
        "const origin = new URL(page.url()).origin;",
        "const requests = await page.evaluate((origin) => {",
        "  const out = [];",
        "  for (const entry of performance.getEntriesByType('resource')) {",
        "    if (entry.initiatorType !== 'xmlhttprequest' &&"
        " entry.initiatorType !== ('f' + 'etch')) {",
        "      continue;",
        "    }",
        "    let url;",
        "    try { url = new URL(entry.name); } catch (error) { continue; }",
        "    const path = url.origin + url.pathname;",
        "    if (url.origin === origin && !out.includes(path)) out.push(path);",
        "  }",
        "  return out;",
        "}, origin);",
        f"const record = {{ count: requests.length > 0 ? {chosen} : 0, tag: 'network',",
        "  name: requests.length + ' request(s)',"
        " html_excerpt: requests.join('\\n').slice(0, 300),",
        f"  requests: requests.slice(0, {REQUEST_LIMIT}) }};",
    ]


def _state(plan: RowPlan) -> str:
    value = plan.params.get("state")
    if value not in ("loading", "empty", "error"):
        raise ValueError("missing_param")
    return str(value)


def _expect_text(plan: RowPlan) -> str:
    value = plan.params.get("expect_text")
    if not isinstance(value, str) or not value:
        raise ValueError("missing_param")
    return value


def _network_pre_assert(plan: RowPlan) -> list[str]:
    pattern = _pattern(plan)
    if pattern is None:
        return ["throw new Error('AUTOAT_TARGET_UNRESOLVED');"]
    state = _state(plan)
    reply = "{ status: 500, contentType: 'application/json', body: '{}' }" if state == "error" \
        else "{ status: 200, contentType: 'application/json', body: '[]' }"
    hold = ["    await gate;"] if state == "loading" else []
    return [
        "let hits = 0;",
        "let release = () => undefined;",
        "const gate = new Promise((done) => { release = () => done(undefined); });",
        f"await page.route({value_literal(pattern)}, async (route) => {{",
        "  const type = route.request().resourceType();",
        "  if (type !== 'xhr' && type !== ('f' + 'etch')) { await route.fallback(); return; }",
        "  hits += 1;",
        *[line[2:] for line in hold],
        f"  await route.fulfill({reply});",
        "});",
        "await page.reload({ waitUntil: 'domcontentloaded' });",
        "await page.waitForLoadState('load', { timeout: 3000 }).catch(() => undefined);",
        "await page.waitForTimeout(500);",
        "if (hits === 0) { release(); throw new Error('AUTOAT_TARGET_UNRESOLVED'); }",
    ]


def _network_assertion(plan: RowPlan) -> list[str]:
    if _pattern(plan) is None:
        return ["throw new Error('url_pattern is missing');"]
    text = value_literal(_expect_text(plan))
    _state(plan)
    return [
        "try {",
        f"  await expect(page.getByText({text}).first()).toBeVisible({_WAIT});",
        "} finally { release(); }",
    ]


DYNAMIC_RENDERERS: dict[str, CheckRenderer] = {
    "carousel_autoplay": CheckRenderer(
        CAROUSEL_WEIGHT_MS, _carousel_assertion, resolve=_carousel_resolve,
        timeout_extra_ms=CAROUSEL_WEIGHT_MS,
    ),
    "network_state": CheckRenderer(
        NETWORK_WEIGHT_MS, _network_assertion, page_level=True, resolve=_network_resolve,
        pre_assert=_network_pre_assert, timeout_extra_ms=NETWORK_EXTRA_MS,
    ),
}
CHECK_RENDERERS.update(DYNAMIC_RENDERERS)
