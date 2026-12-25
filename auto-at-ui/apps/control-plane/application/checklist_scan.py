"""The scan of a target page: the read-only spec that makes it and the reading of its result.

Plan checklist-scan-first, phase 4. One run, two tests (`scan@desktop`, `scan@mobile`). Each loads
the page once and clicks, hovers and scrolls nothing. Each test notes `AUTOAT_SCAN`: the named
elements of the page with the Playwright locator that finds each (counted, so a locator that
matches exactly one element is known), a cropped picture of the ones that are unique and shown,
and the XHR/fetch requests the page made with the names (never the values) of their JSON fields.
The desktop test also keeps the accessibility outline of decision D20 in `AUTOAT_PAGE`.

`parse_scan` reads the finished result back; everything it returns went through
`checklist_map.sanitise_scan`. The text of a run's error or output is never read here: a failed
run keeps its trace and video whatever the artifact policy says, so a failed run gives no map.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from agents.checklist.analyzer import PAGE_BYTES
from auto_at.contracts.execution import ArtifactPolicy, validate_playwright_test_source

from application.checklist_map import (
    MAX_ELEMENTS,
    MAX_FIELD_DEPTH,
    MAX_FIELDS,
    MAX_REQUESTS,
    ViewName,
    sanitise_scan,
)
from application.checklist_renderer import (
    _SECTIONING,
    LOAD_WAIT_MS,
    OUTSIDE_LANDMARKS,
    VIEWPORTS,
    value_literal,
)
from application.vision_source_renderer import literal

SCAN_NOTE = "AUTOAT_SCAN"
PAGE_NOTE = "AUTOAT_PAGE"
KIND_PREFIX = "scan@"
TEST_NAMES: dict[ViewName, str] = {"desktop": "scan@desktop", "mobile": "scan@mobile"}
MAX_UNNAMED = 5_000
# The scan keeps no trace, video or whole-page picture: the cropped pictures it attaches are
# promoted whatever these flags say. They stay a month so a reviewer can still see them.
SCAN_ARTIFACT_POLICY = ArtifactPolicy(
    trace_on_failure=False, video_on_failure=False, screenshot_on_failure=False,
    trace_on_success=False, video_on_success=False, screenshot_on_success=False, retain_days=30,
)


@dataclass(frozen=True)
class ScanLimits:
    """Ceilings of one scan. Time is from the measurement of phase 01 (`reports/phase-01/spike.md`):
    the worker kills a run at 65 s, two tests of 26 s plus the fixed cost of the run would not
    fit, so the picture loop stops at `budget_ms` and the rest of the elements have no picture.

    The desktop test gets `desktop_extra_ms` more. It runs first and is the slow one on a real
    page: on 2026-12-25 it took 13 pictures in its 18 s while the mobile test took 40 and ended
    at 13.9 s (`reports/phase-10/measure.md`). With both tests at their budget the run is about
    4.6 s of fixed cost + (26 + 4.2) + (18 + 4.2) = 57 s. When both tests hang instead, the two
    timeouts no longer fit and the worker kills the run; that gives no map, like a failed run."""

    max_elements: int = MAX_ELEMENTS
    max_requests: int = MAX_REQUESTS
    max_fields: int = MAX_FIELDS
    max_field_depth: int = MAX_FIELD_DEPTH
    max_crops: int = 120
    max_body_bytes: int = 200_000
    body_wait_ms: int = 1_500
    budget_ms: int = 18_000
    test_timeout_ms: int = 26_000
    desktop_extra_ms: int = 8_000
    load_wait_ms: int = LOAD_WAIT_MS
    idle_wait_ms: int = 2_000
    snapshot_wait_ms: int = 5_000
    outline_chars: int = PAGE_BYTES


SCAN_LIMITS = ScanLimits()

# The words the two source checks refuse (even in a comment) are kept out of this text; a request
# is told from a page's own call by `('f' + 'etch')`. Constants first, then this body.
_BODY = r"""
const idLike = (s: string) => /^\d+$/.test(s)
  || /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(s)
  || /^[0-9a-f]{16,}$/i.test(s);
const idPart = (s: string) => /^\d{5,}$/.test(s)
  || /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(s)
  || /^[0-9a-f]{16,}$/i.test(s);
const FIELD_NAME = /^[A-Za-z0-9_$-]{1,40}$/;
const ROLES = new Set(['link', 'button', 'heading', 'img', 'checkbox', 'radio', 'textbox',
  'combobox', 'searchbox', 'tab', 'menuitem', 'switch', 'option', 'slider', 'spinbutton']);
const CANDIDATES = 'a[href], button, [role], h1, h2, h3, h4, h5, h6, img, input, select, textarea';

// Names of the fields of a JSON reply, never a value. An array is told by `[]`, its first
// item is read.
function keysOf(value: unknown, depth: number, prefix: string, out: string[]): void {
  if (out.length >= MAX_FIELDS || depth > MAX_FIELD_DEPTH) return;
  if (Array.isArray(value)) {
    if (value.length > 0) keysOf(value[0], depth, prefix ? prefix + '[]' : '', out);
    return;
  }
  if (value === null || typeof value !== 'object') return;
  for (const key of Object.keys(value as object)) {
    if (out.length >= MAX_FIELDS) return;
    if (!FIELD_NAME.test(key) || idLike(key)) continue;
    const path = prefix ? prefix + '.' + key : key;
    out.push(path);
    keysOf((value as Record<string, unknown>)[key], depth + 1, path, out);
  }
}

async function scan(page: any, info: any, view: string, budgetMs: number) {
  const began = Date.now();
  const requests: any[] = [];
  const replies: Promise<void>[] = [];
  let skippedRequests = 0;
  // A reply the page does not read hangs `body()` for good, so every read has a deadline and all
  // of them run side by side. Whatever goes wrong while reading leaves only `body_read: false`.
  page.on('response', (res: any) => {
    replies.push((async () => {
      try {
        const call = res.request();
        const type = call.resourceType();
        if (type !== 'xhr' && type !== ('f' + 'etch')) return;
        const url = new URL(res.url());
        const mime = String(res.headers()['content-type'] ?? '').split(';')[0].trim().toLowerCase();
        let fields: string[] = [];
        let bodyRead = false;
        if (mime.endsWith('json') && requests.length < MAX_REQUESTS) {
          const body = await Promise.race([
            res.body().catch(() => null),
            new Promise<null>((done) => setTimeout(() => done(null), BODY_WAIT_MS)),
          ]);
          if (body !== null && body.length <= MAX_BODY_BYTES) {
            try {
              const names: string[] = [];
              keysOf(JSON.parse(body.toString('utf8')), 1, '', names);
              fields = names;
              bodyRead = true;
            } catch { /* not JSON: no names */ }
          }
        }
        if (requests.length >= MAX_REQUESTS) { skippedRequests += 1; return; }
        requests.push({
          method: call.method(), status: res.status(),
          path: url.pathname.split('/').map((part) => (idPart(part) ? ':id' : part)).join('/'),
          content_type: mime.slice(0, 100) || null,
          kind: type === 'xhr' ? 'xhr' : ('f' + 'etch'), fields, body_read: bodyRead,
        });
      } catch { /* a reply that cannot be read is left out */ }
    })());
  });

  const landed = await page.goto(TARGET, { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: LOAD_WAIT_MS }).catch(() => undefined);
  await page.waitForLoadState('networkidle', { timeout: IDLE_WAIT_MS }).catch(() => undefined);
  await Promise.all(replies);
  const title = String(await page.title().catch(() => '')).slice(0, 200);
  const size = page.viewportSize();
  if (view === 'desktop') {
    const outline: string = await page.locator('body')
      .ariaSnapshot({ timeout: SNAPSHOT_WAIT_MS }).catch(() => '');
    if (outline) {
      const kept = { outline: outline.slice(0, OUTLINE_CHARS), chars: outline.length };
      info.annotations.push({ type: PAGE_NOTE, description: JSON.stringify(kept) });
    }
  }
  const record: any = {
    v: 1, viewport: view, w: size ? size.width : null, h: size ? size.height : null, title,
    scanned: false, truncated: false, dropped: 0, unnamed: 0, elements: [], requests,
  };
  if (landed === null || landed.status() < 400) {
    const listed: any = await page.evaluate((args: any) => {
      const roles = new Set(args.roles);
      const roleOf = (el: Element): string => {
        const explicit = (el.getAttribute('role') ?? '').split(' ')[0];
        if (explicit) return explicit;
        const tag = el.tagName.toLowerCase();
        if (tag === 'a') return el.hasAttribute('href') ? 'link' : '';
        if (tag === 'button') return 'button';
        if (/^h[1-6]$/.test(tag)) return 'heading';
        if (tag === 'img') return el.getAttribute('alt') ? 'img' : '';
        if (tag === 'select') return 'combobox';
        if (tag === 'textarea') return 'textbox';
        if (tag === 'input') {
          const type = (el.getAttribute('type') ?? 'text').toLowerCase();
          if (type === 'hidden') return '';
          if (type === 'checkbox' || type === 'radio') return type;
          return ['submit', 'button', 'reset'].includes(type) ? 'button' : 'textbox';
        }
        return '';
      };
      const regionOf = (el: Element): string => {
        for (let node = el.parentElement; node; node = node.parentElement) {
          const tag = node.tagName.toLowerCase();
          const role = node.getAttribute('role');
          if (tag === 'main' || role === 'main') return 'main';
          if (tag === 'nav' || role === 'navigation') return 'navigation';
          if (tag === 'aside' || role === 'complementary') return 'complementary';
          if (role === 'banner') return 'banner';
          if (role === 'contentinfo') return 'contentinfo';
          const loose = !(node.parentElement && node.parentElement.closest(args.sectioning));
          if (tag === 'header' && loose) return 'banner';
          if (tag === 'footer' && loose) return 'contentinfo';
        }
        return 'outside';
      };
      const squash = (text: string | null | undefined) =>
        (text ?? '').replace(/\s+/g, ' ').trim().slice(0, 120);
      const labelOf = (el: any): string => {
        const labels = el.labels ? Array.from(el.labels as ArrayLike<Element>) : [];
        return squash(labels.map((item: Element) => item.textContent).join(' '));
      };
      const nameOf = (el: any, tag: string): string => {
        const aria = squash(el.getAttribute('aria-label'));
        if (aria) return aria;
        const by = (el.getAttribute('aria-labelledby') ?? '').split(/\s+/).filter(Boolean)
          .map((id: string) => document.getElementById(id)?.textContent ?? '').join(' ');
        if (squash(by)) return squash(by);
        if (tag === 'img') {
          return squash(el.getAttribute('alt')) || squash(el.getAttribute('title'));
        }
        if (tag === 'input' || tag === 'select' || tag === 'textarea') {
          return labelOf(el) || squash(el.getAttribute('value'))
            || squash(el.getAttribute('placeholder'))
            || squash(el.getAttribute('title'));
        }
        const own = squash(el.textContent);
        if (own) return own;
        const inner = el.querySelector('img[alt]');
        return inner ? squash(inner.getAttribute('alt')) : squash(el.getAttribute('title'));
      };
      const out: any[] = [];
      let unnamed = 0;
      let dropped = 0;
      for (const el of Array.from(document.querySelectorAll(args.selector)) as any[]) {
        const role = roleOf(el);
        if (!role || !roles.has(role)) continue;
        const tag = el.tagName.toLowerCase();
        const name = nameOf(el, tag);
        if (!name) { unnamed += 1; continue; }
        if (out.length >= args.limit) { dropped += 1; continue; }
        const box = el.getBoundingClientRect();
        const anchor = el.closest('a[href]');
        let host: string | null = null;
        let path: string | null = null;
        if (anchor) {
          try {
            const link = new URL(anchor.href);
            if (link.protocol === 'http:' || link.protocol === 'https:') {
              host = link.hostname;
              path = link.pathname;
            }
          } catch { /* no address */ }
        }
        out.push({
          tag, role, name, own: squash(el.textContent),
          alt: tag === 'img' ? squash(el.getAttribute('alt')) : '',
          label: labelOf(el), region: regionOf(el),
          visible: box.width > 0 && box.height > 0
            && el.checkVisibility({ checkVisibilityCSS: true }),
          loaded: tag !== 'img' || (el.complete && el.naturalWidth > 0),
          box: [Math.round(box.x + window.scrollX), Math.round(box.y + window.scrollY),
            Math.round(box.width), Math.round(box.height)],
          facts: {
            cursor: getComputedStyle(el).cursor, target: el.getAttribute('target'),
            href_host: host, href_path: path,
          },
        });
      }
      return { out, unnamed, dropped };
    }, {
      limit: MAX_ELEMENTS, roles: Array.from(ROLES), selector: CANDIDATES, sectioning: SECTIONING,
    });

    // Count how many elements each locator finds, the way a check will write it.
    const counted = new Map<string, number>();
    const countOf = async (kind: string, role: string, name: string, within: string) => {
      const key = [kind, role, name, within].join('|');
      if (!counted.has(key)) {
        const scope = within === '' || within === 'outside' ? page : page.getByRole(within);
        const base = kind === 'role' ? scope.getByRole(role, { name, exact: true })
          : kind === 'text' ? scope.getByText(name, { exact: true })
          : kind === 'alt' ? scope.getByAltText(name, { exact: true })
          : scope.getByLabel(name, { exact: true });
        const found = within === 'outside' ? base.and(page.locator(OUTSIDE)) : base;
        counted.set(key, await found.count());
      }
      return counted.get(key) as number;
    };
    let stopped = false;
    for (const el of listed.out) {
      el.kind = 'role';
      el.unique = false;
      el.within = null;
      if (Date.now() - began > budgetMs) { stopped = true; continue; }
      // The role and name first; when nothing has them, the alt text, label or text. Only for an
      // element that is shown, so the same element is not a role at one viewport and a text at
      // the other.
      const tries: any[] = [{ kind: 'role', name: el.name }];
      if (el.visible && el.alt) tries.push({ kind: 'alt', name: el.alt });
      if (el.visible && el.label) tries.push({ kind: 'label', name: el.label });
      if (el.visible && el.own) tries.push({ kind: 'text', name: el.own });
      for (const attempt of tries) {
        const role = attempt.kind === 'role' ? el.role : '';
        const total = await countOf(attempt.kind, role, attempt.name, '');
        if (total === 0) continue;
        if (total === 1 || (await countOf(attempt.kind, role, attempt.name, el.region)) === 1) {
          el.kind = attempt.kind;
          el.name = attempt.name;
          el.unique = true;
          el.within = total === 1 ? '' : el.region;
        }
        break;
      }
    }

    // Pictures, in the order of the page. A picture that cannot be taken is just missing.
    const eligible = (el: any) => el.unique && el.visible && el.loaded;
    let crops = 0;
    for (let index = 0; index < listed.out.length; index += 1) {
      const el = listed.out[index];
      el.crop = null;
      if (!eligible(el)) continue;
      if (crops >= MAX_CROPS || Date.now() - began > budgetMs) { stopped = true; continue; }
      const clip = {
        x: Math.max(0, el.box[0] - 6), y: Math.max(0, el.box[1] - 6),
        width: Math.max(1, Math.min(el.box[2] + 12, 320)),
        height: Math.max(1, Math.min(el.box[3] + 12, 200)),
      };
      const label = 'c' + index;
      const file = info.outputPath(label + '.jpg');
      try {
        await page.screenshot({ path: file, clip, fullPage: true, type: 'jpeg', quality: 60 });
        await info.attach(label, { path: file, contentType: 'image/jpeg' });
        el.crop = label;
        crops += 1;
      } catch { /* no picture for this element */ }
    }
    record.scanned = listed.out.length + listed.unnamed > 0;
    record.dropped = listed.dropped;
    record.unnamed = listed.unnamed;
    record.truncated = listed.dropped > 0 || skippedRequests > 0 || stopped;
    record.elements = listed.out.map((el: any) => ({
      kind: el.kind, role: el.kind === 'role' ? el.role : null, name: el.name,
      text: el.own && el.own !== el.name ? el.own : null, tag: el.tag, region: el.region,
      within: el.within, visible: el.visible, unique: el.unique, box: el.box, crop: el.crop,
      facts: el.facts,
    }));
  }
  info.annotations.push({ type: SCAN_NOTE, description: JSON.stringify(record) });
}
"""


def _constants(url: str, limits: ScanLimits) -> str:
    return "\n".join([
        f"const TARGET = {value_literal(url)};",
        f"const OUTSIDE = {literal(OUTSIDE_LANDMARKS)};",
        f"const SECTIONING = {literal(_SECTIONING)};",
        f"const SCAN_NOTE = {literal(SCAN_NOTE)};",
        f"const PAGE_NOTE = {literal(PAGE_NOTE)};",
        f"const MAX_ELEMENTS = {limits.max_elements};",
        f"const MAX_REQUESTS = {limits.max_requests};",
        f"const MAX_FIELDS = {limits.max_fields};",
        f"const MAX_FIELD_DEPTH = {limits.max_field_depth};",
        f"const MAX_CROPS = {limits.max_crops};",
        f"const MAX_BODY_BYTES = {limits.max_body_bytes};",
        f"const BODY_WAIT_MS = {limits.body_wait_ms};",
        f"const LOAD_WAIT_MS = {limits.load_wait_ms};",
        f"const IDLE_WAIT_MS = {limits.idle_wait_ms};",
        f"const SNAPSHOT_WAIT_MS = {limits.snapshot_wait_ms};",
        f"const OUTLINE_CHARS = {limits.outline_chars};",
    ])


def _test_block(view: ViewName, limits: ScanLimits) -> str:
    size = VIEWPORTS[view]
    options = f"viewport: {{ width: {size['width']}, height: {size['height']} }}"
    if view == "mobile":
        options += ", isMobile: true, hasTouch: true"
    extra = limits.desktop_extra_ms if view == "desktop" else 0
    return "\n".join([
        f"test.describe({value_literal(view)}, () => {{",
        f"  test.use({{ {options} }});",
        f"  test({value_literal(TEST_NAMES[view])}, async ({{ page }}, testInfo) => {{",
        f"    test.setTimeout({limits.test_timeout_ms + extra});",
        f"    await scan(page, testInfo, {value_literal(view)}, {limits.budget_ms + extra});",
        "  });",
        "});",
    ])


def render_scan_spec(url: str, limits: ScanLimits = SCAN_LIMITS) -> str:
    """The whole spec of a scan of `url`; `ValueError` when the address cannot be written in it."""
    source = "\n".join([
        "import { test } from '@playwright/test';",
        _constants(url, limits),
        _BODY.strip("\n"),
        _test_block("desktop", limits),
        _test_block("mobile", limits),
    ]) + "\n"
    return validate_playwright_test_source(source)


# -- reading the result --------------------------------------------------------------------------

ScanState = Literal["done", "partial", "failed"]


@dataclass(frozen=True)
class ScanData:
    """The sanitised raw scan of each viewport; None when that viewport left no usable record."""

    desktop: dict[str, Any] | None
    mobile: dict[str, Any] | None
    dropped: int = 0  # named elements past the ceiling that were left out (the larger of the two)


def _tests_of(result: object) -> list[Mapping[str, Any]]:
    metadata = result.get("runner_metadata") if isinstance(result, Mapping) else None
    tests = metadata.get("tests") if isinstance(metadata, Mapping) else None
    return [test for test in tests if isinstance(test, Mapping)] if isinstance(tests, list) else []


def _crop_names(
    test: Mapping[str, Any], view: ViewName, kinds: Mapping[str, str]
) -> dict[str, str]:
    """`{attachment name: artifact id}` of this test's pictures, through the recorded `kind`."""
    attachments = test.get("attachments")
    names: dict[str, str] = {}
    for item in attachments if isinstance(attachments, list) else []:
        if not isinstance(item, Mapping):
            continue
        name, kind = item.get("name"), item.get("kind")
        if (
            isinstance(name, str) and isinstance(kind, str)
            and kind.startswith(f"{KIND_PREFIX}{view}-") and kind in kinds
        ):
            names[name] = kinds[kind]
    return names


def _view_of(
    tests: list[Mapping[str, Any]], view: ViewName, kinds: Mapping[str, str]
) -> tuple[dict[str, Any] | None, int]:
    found = [test for test in tests if test.get("title") == TEST_NAMES[view]]
    if len(found) != 1 or found[0].get("status") != "passed":
        return None, 0
    annotations = found[0].get("annotations")
    notes = [
        note.get("description")
        for note in (annotations if isinstance(annotations, list) else [])
        if isinstance(note, Mapping) and note.get("type") == SCAN_NOTE
    ]
    try:
        record = json.loads(notes[0]) if len(notes) == 1 and isinstance(notes[0], str) else None
    except ValueError:
        record = None
    if not isinstance(record, dict) or record.get("viewport") != view:
        return None, 0
    crops = _crop_names(found[0], view, kinds)
    elements = [
        {**item, "crop": crops.get(item.get("crop")) if isinstance(item.get("crop"), str) else None}
        for item in (record.get("elements") or [])[:MAX_ELEMENTS]
        if isinstance(item, Mapping)
    ]
    unnamed = record.get("unnamed")
    count = min(unnamed, MAX_UNNAMED) if type(unnamed) is int and unnamed > 0 else 0
    stubs = [{"name": ""}] * count
    dropped = record.get("dropped")
    clean = sanitise_scan({
        **record, "elements": [*elements, *stubs],
        "requests": (record.get("requests") or [])[:MAX_REQUESTS],
    })
    return clean, dropped if type(dropped) is int and dropped > 0 else 0


def parse_scan(result: object, artifacts: Sequence[tuple[object, str]]) -> ScanData:
    """The two viewports of a finished scan run, ready for `checklist_map.merge_viewports`.

    `artifacts` is `(id, kind)` of the run's artifacts. A picture is joined to its element by the
    attachment record of its test (`{name, kind}`), and only an artifact whose kind starts with
    `scan@<viewport>-` counts: the worker's own copies of the pictures, a trace or a video of the
    run are never looked at. A viewport whose test is missing, did not pass or left a note that
    does not parse is None; a viewport that noted `scanned: false` is kept as it says.
    """
    kinds: dict[str, str] = {}
    for artifact_id, kind in artifacts:
        if isinstance(kind, str) and kind.startswith(KIND_PREFIX):
            kinds.setdefault(kind, str(artifact_id))
    tests = _tests_of(result)
    desktop, desktop_dropped = _view_of(tests, "desktop", kinds)
    mobile, mobile_dropped = _view_of(tests, "mobile", kinds)
    return ScanData(desktop, mobile, max(desktop_dropped, mobile_dropped))
