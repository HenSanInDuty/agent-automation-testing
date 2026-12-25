import { test } from '@playwright/test';
const TARGET = "http://task-target:7300/checklist";
const OUTSIDE = ":not(:is(main, [role=main], nav, [role=navigation], aside, [role=complementary], [role=banner], [role=contentinfo], header:not(:is(article, aside, main, nav, section, [role=article], [role=complementary], [role=main], [role=navigation], [role=region]) *), footer:not(:is(article, aside, main, nav, section, [role=article], [role=complementary], [role=main], [role=navigation], [role=region]) *)) *)";
const SECTIONING = "article, aside, main, nav, section, [role=article], [role=complementary], [role=main], [role=navigation], [role=region]";
const SCAN_NOTE = "AUTOAT_SCAN";
const PAGE_NOTE = "AUTOAT_PAGE";
const MAX_ELEMENTS = 200;
const MAX_REQUESTS = 40;
const MAX_FIELDS = 60;
const MAX_FIELD_DEPTH = 5;
const MAX_CROPS = 120;
const MAX_BODY_BYTES = 200000;
const BODY_WAIT_MS = 1500;
const LOAD_WAIT_MS = 3000;
const IDLE_WAIT_MS = 2000;
const SNAPSHOT_WAIT_MS = 5000;
const OUTLINE_CHARS = 30000;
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
test.describe("desktop", () => {
  test.use({ viewport: { width: 1280, height: 720 } });
  test("scan@desktop", async ({ page }, testInfo) => {
    test.setTimeout(34000);
    await scan(page, testInfo, "desktop", 26000);
  });
});
test.describe("mobile", () => {
  test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  test("scan@mobile", async ({ page }, testInfo) => {
    test.setTimeout(26000);
    await scan(page, testInfo, "mobile", 18000);
  });
});
