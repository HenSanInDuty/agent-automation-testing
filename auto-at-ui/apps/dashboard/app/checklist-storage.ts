/*
 * The only place of the checklist screens that touches browser storage. Every function catches every error (private
 * mode, blocked storage, a full quota, a value written by an older build) and then behaves as "nothing stored".
 * A passed store of `null` means "no storage"; an omitted store means the browser's own.
 */

type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;

export const lastProjectKey = "auto-at.checklists.project";

/** The store to use; the default is looked up inside the caller's try block (touching `window.localStorage` can throw). */
const pick = (store: Store | null | undefined): Store | null => {
  if (store === null) return null;
  return store !== undefined ? store : window.localStorage;
};

export function readLastProject(store?: Store | null): string | null {
  try {
    const value = pick(store)?.getItem(lastProjectKey);
    return value ? value : null;
  } catch {
    return null;
  }
}

export function writeLastProject(projectId: string, store?: Store | null): void {
  try {
    pick(store)?.setItem(lastProjectKey, projectId);
  } catch {
    /* nothing stored */
  }
}
