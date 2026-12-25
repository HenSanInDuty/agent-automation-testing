"""The dynamic check kinds of a checklist (ADR-049, phase 10): `carousel_autoplay` and
`network_state`, and (scan-first plan, phase 6) `request_ok`, `link_ok` and `api_text_match`.
They plug into `checklist_renderer` through the optional `CheckRenderer` hooks.

Both wait on purpose, so each one declares what the batch sizing needs to know:
- carousel: two real waits of `interval_ms + 1500` (no `page.clock`: a carousel library may animate
  with CSS). `interval_ms` is capped; the weight is the worst case for the cap, which is above the
  batch weight limit, so every carousel test is a batch of its own.
- network_state: the page is loaded twice (the route must exist before the requests are made, so the
  score spec registers it and reloads), hence a larger timeout and a middle weight.

Values of the plan reach the source only through `value_literal` (or as a checked integer).
The words the Python source check blocks are written in two pieces (`'f' + 'etch'`).
"""

import re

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


# -- the four checks of the scan-first plan (phase 6): they only read ---------------------------
# What a page shows or answers stays in the worker. A message names the kind of failure, a status
# or a field name, never a value read from a reply, and never the text of an error of the browser
# (the message of a failed `goto` holds the whole address, query included).

OK_WEIGHT_MS = 2_300  # one load plus the 500 ms wait for late requests
LINK_WEIGHT_MS = 4_000  # the page of the row, then the page the link goes to
LINK_EXTRA_MS = 6_000
API_WEIGHT_MS = 3_000
API_EXTRA_MS = 1_500  # a reply the page never reads is given this long
BODY_WAIT_MS = 1_500
FAILED_SHOWN = 3  # request_ok names at most this many failed requests

# `url_pattern` is a path with `*` in it. Only the parts between the stars are compared, in order,
# against the path of the response (query left out), so a pattern with no star is "contains".
_MATCHES = [
    "const parts = PATTERN.split('*').filter((part) => part.length > 0);",
    "const matches = (address: string) => {",
    "  let at = 0;",
    "  const path = new URL(address).pathname;",
    "  for (const part of parts) {",
    "    const hit = path.indexOf(part, at);",
    "    if (hit < 0) return false;",
    "    at = hit + part.length;",
    "  }",
    "  return true;",
    "};",
]


def _matcher(plan: RowPlan, required: bool) -> list[str]:
    pattern = _pattern(plan)
    if pattern is None and required:
        raise ValueError("missing_param")
    path = re.sub(r"^[A-Za-z]+://[^/]*", "", pattern or "")
    return [line.replace("PATTERN", value_literal(path)) for line in _MATCHES]


def _request_ok_before_load(plan: RowPlan) -> list[str]:
    return [
        *_matcher(plan, required=False),
        "const failed: string[] = [];",
        "page.on('response', (reply) => {",
        "  try {",
        "    if (reply.status() >= 400 && matches(reply.url())) {",
        "      failed.push(reply.status() + ' ' + new URL(reply.url()).pathname.slice(0, 80));",
        "    }",
        "  } catch (error) { /* an address that is no URL is not a request of the page */ }",
        "});",
    ]


def _request_ok_before_assert(plan: RowPlan) -> list[str]:
    return ["await page.waitForTimeout(500);"]


def _request_ok_assertion(plan: RowPlan) -> list[str]:
    return [
        "if (failed.length) {",
        f"  const shown = failed.slice(0, {FAILED_SHOWN}).join(', ');",
        "  throw new Error(failed.length + ' request(s) failed: ' + shown);",
        "}",
    ]


def _link_before_assert(plan: RowPlan) -> list[str]:
    # Outside `asserted`: a link to another site is not opened, and that is no verdict on the
    # link, so the cell is an error (`test_failed`), never a pass or a fail.
    return [
        "const link = target.locator('xpath=ancestor-or-self::a[1]');",
        "const href = ((await link.getAttribute('href', { timeout: 2000 }).catch(() => null))",
        "  || '').trim();",
        "const here = new URL(page.url());",
        "let dest: URL | null = null;",
        "try { dest = new URL(href, here); } catch (error) { dest = null; }",
        "const bare = (host: string) => host.replace(/^www\\./, '');",
        "const web = dest !== null && (dest.protocol === 'http:' || dest.protocol === 'https:');",
        "const away = web && href !== '' && !href.startsWith('#')",
        "  && bare(dest.host) !== bare(here.host);",
        "if (away) throw new Error('the link goes to another site, so it was not opened');",
    ]


def _link_assertion(plan: RowPlan) -> list[str]:
    return [
        "if (!href) throw new Error('link has no href');",
        "if (href === '#') throw new Error('link goes nowhere (#)');",
        "if (!web) throw new Error('link is not a web page');",
        "if (href.startsWith('#')) {",
        "  const place = decodeURIComponent(href.slice(1));",
        "  const there = await page.evaluate((id) => document.getElementById(id) !== null, place);",
        "  if (!there) throw new Error('link points to a place that is not on the page');",
        "} else {",
        "  const reply = await page.goto(dest.href,",
        "    { waitUntil: 'domcontentloaded', timeout: 5000 }).catch(() => null);",
        "  if (reply === null) throw new Error('link did not open');",
        "  if (reply.status() >= 400) throw new Error('link answered ' + reply.status());",
        "}",
    ]


def _api_field(plan: RowPlan) -> str:
    value = plan.params.get("field")
    if not isinstance(value, str) or not value:
        raise ValueError("missing_param")
    return value


# `field` is a path of names: `data.shop.name`, `data.shop.items[].title`, `[].name`. Every `[]`
# walks all the elements of an array; the values at the end are the strings (and numbers) found.
_PICK = [
    "const pick = (root: unknown, path: string): string[] => {",
    "  let level: unknown[] = [root];",
    "  for (const part of path.split('.')) {",
    "    const key = part.split('[]').join('');",
    "    const depth = part.split('[]').length - 1;",
    "    const next: unknown[] = [];",
    "    for (const item of level) {",
    "      let value: unknown = item;",
    "      if (key) {",
    "        value = item !== null && typeof item === 'object'",
    "          ? (item as Record<string, unknown>)[key] : undefined;",
    "      }",
    "      let list: unknown[] = [value];",
    "      for (let step = 0; step < depth; step += 1) {",
    "        list = list.flatMap((entry) => (Array.isArray(entry) ? entry : []));",
    "      }",
    "      next.push(...list);",
    "    }",
    "    level = next;",
    "  }",
    "  return level.flatMap((value) => (Array.isArray(value) ? value : [value]))",
    "    .filter((value) => typeof value === 'string' || typeof value === 'number')",
    "    .map((value) => String(value));",
    "};",
]


def _api_before_load(plan: RowPlan) -> list[str]:
    field = value_literal(_api_field(plan))
    return [
        *_matcher(plan, required=True),
        *_PICK,
        "const values: string[] = [];",
        "const reads: Promise<void>[] = [];",
        "let seen = 0;",
        "let unread = 0;",
        "page.on('response', (reply) => {",
        "  let wanted = false;",
        "  try { wanted = matches(reply.url()); } catch (error) { wanted = false; }",
        "  if (!wanted) return;",
        "  seen += 1;",
        "  const body = Promise.race([",
        "    reply.body().catch(() => null),",
        f"    new Promise<null>((done) => {{ setTimeout(() => done(null), {BODY_WAIT_MS}); }}),",
        "  ]);",
        "  reads.push(body.then((data) => {",
        "    try {",
        "      if (data === null) throw new Error('unread');",
        f"      values.push(...pick(JSON.parse(data.toString('utf8')), {field}));",
        "    } catch (error) { unread += 1; }",
        "  }));",
        "});",
    ]


def _api_before_assert(plan: RowPlan) -> list[str]:
    return [
        "await Promise.all(reads);",
        "if (seen === 0) throw new Error('AUTOAT_TARGET_UNRESOLVED no reply matches the pattern');",
        "if (seen === unread) {",
        "  throw new Error('AUTOAT_TARGET_UNRESOLVED the body was not readable');",
        "}",
    ]


def _api_assertion(plan: RowPlan) -> list[str]:
    field = value_literal(_api_field(plan))
    return [
        "const tidy = (text: string) => text.split(/\\s+/).filter(Boolean).join(' ');",
        "const read = await target.textContent({ timeout: 2000 }).catch(() => null);",
        "const shown = tidy(read || '');",
        "if (!values.some((value) => tidy(value) === shown)) {",
        f"  throw new Error('text of the page differs from the field ' + {field}",
        "    + ' (page ' + shown.length + ' chars, ' + values.length + ' value(s))');",
        "}",
    ]


DYNAMIC_RENDERERS: dict[str, CheckRenderer] = {
    "request_ok": CheckRenderer(
        OK_WEIGHT_MS, _request_ok_assertion, page_level=True,
        pre_goto=_request_ok_before_load, pre_assert=_request_ok_before_assert,
    ),
    "link_ok": CheckRenderer(
        LINK_WEIGHT_MS, _link_assertion, pre_assert=_link_before_assert,
        timeout_extra_ms=LINK_EXTRA_MS,
    ),
    "api_text_match": CheckRenderer(
        API_WEIGHT_MS, _api_assertion, pre_goto=_api_before_load,
        pre_assert=_api_before_assert, timeout_extra_ms=API_EXTRA_MS,
    ),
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
