import { test, expect } from '@playwright/test';
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
async function asserted(run: () => Promise<void>): Promise<void> {
  try { await run(); } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    throw new Error('AUTOAT_ASSERT ' + text.slice(0, 300));
  }
}
test("r1@mobile", async ({ page }) => {
  test.setTimeout(9500);
  const parts = "**/api/scan/products".split('*').filter((part) => part.length > 0);
  const matches = (address: string) => {
    let at = 0;
    const path = new URL(address).pathname;
    for (const part of parts) {
      const hit = path.indexOf(part, at);
      if (hit < 0) return false;
      at = hit + part.length;
    }
    return true;
  };
  const pick = (root: unknown, path: string): string[] => {
    let level: unknown[] = [root];
    for (const part of path.split('.')) {
      const key = part.split('[]').join('');
      const depth = part.split('[]').length - 1;
      const next: unknown[] = [];
      for (const item of level) {
        let value: unknown = item;
        if (key) {
          value = item !== null && typeof item === 'object'
            ? (item as Record<string, unknown>)[key] : undefined;
        }
        let list: unknown[] = [value];
        for (let step = 0; step < depth; step += 1) {
          list = list.flatMap((entry) => (Array.isArray(entry) ? entry : []));
        }
        next.push(...list);
      }
      level = next;
    }
    return level.flatMap((value) => (Array.isArray(value) ? value : [value]))
      .filter((value) => typeof value === 'string' || typeof value === 'number')
      .map((value) => String(value));
  };
  const values: string[] = [];
  const reads: Promise<void>[] = [];
  let seen = 0;
  let unread = 0;
  page.on('response', (reply) => {
    let wanted = false;
    try { wanted = matches(reply.url()); } catch (error) { wanted = false; }
    if (!wanted) return;
    seen += 1;
    const body = Promise.race([
      reply.body().catch(() => null),
      new Promise<null>((done) => { setTimeout(() => done(null), 1500); }),
    ]);
    reads.push(body.then((data) => {
      try {
        if (data === null) throw new Error('unread');
        values.push(...pick(JSON.parse(data.toString('utf8')), "data.shop.internal_note"));
      } catch (error) { unread += 1; }
    }));
  });
  await page.goto("http://127.0.0.1:7390/scan", { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('load', { timeout: 3000 })
    .catch(() => undefined);
  const target = page.getByRole("heading", { name: "c\u1eeda h\u00e0ng hoa mai", exact: true });
  await target.first().waitFor({ state: 'attached', timeout: 3000 })
    .catch(() => undefined);
  const found = await target.count();
  if (found !== 1) throw new Error('AUTOAT_TARGET_UNRESOLVED');
  await Promise.all(reads);
  if (seen === 0) throw new Error('AUTOAT_TARGET_UNRESOLVED no reply matches the pattern');
  if (seen === unread) {
    throw new Error('AUTOAT_TARGET_UNRESOLVED the body was not readable');
  }
  await asserted(async () => {
    const tidy = (text: string) => text.split(/\s+/).filter(Boolean).join(' ');
    const read = await target.textContent({ timeout: 2000 }).catch(() => null);
    const shown = tidy(read || '');
    if (!values.some((value) => tidy(value) === shown)) {
      throw new Error('text of the page differs from the field ' + "data.shop.internal_note"
        + ' (page ' + shown.length + ' chars, ' + values.length + ' value(s))');
    }
  });
  test.info().annotations.push({ type: 'AUTOAT_ASSERTED', description: "api_text_match" });
});
