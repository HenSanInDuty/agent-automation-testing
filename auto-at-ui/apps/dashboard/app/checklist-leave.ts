/**
 * Does a click on this link leave the checklist page? Returns the path to go to (path, query and hash), or null when the click
 * stays here: another site, a new tab, a download (also the file link, which points into /api/), a link that only moves inside the page, or a link that is not a path.
 */
export function leavesPage(link: { href: string; target?: string | null; download?: boolean }, here: { origin: string; pathname: string; search: string }): string | null {
  if (link.download || (link.target && link.target !== "_self")) return null;
  if (link.href === "" || link.href.startsWith("#")) return null;
  let url: URL;
  try { url = new URL(link.href, `${here.origin}${here.pathname}${here.search}`); } catch { return null; }
  if (url.origin !== here.origin) return null;
  if (url.pathname.startsWith("/api/")) return null;
  if (url.pathname === here.pathname && url.search === here.search) return null;
  return `${url.pathname}${url.search}${url.hash}`;
}
