/*
 * The only place of the checklist screens that touches browser storage. Every function catches every error (private
 * mode, blocked storage, a full quota, a value written by an older build) and then behaves as "nothing stored".
 * A passed store of `null` means "no storage"; an omitted store means the browser's own.
 */

type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;

export const lastProjectKey = "auto-at.checklists.project";
export const findAfterPlanKey = (checklistId: string) => `auto-at.checklists.find-after-plan.${checklistId}`;
/** A tick older than this no longer counts: the person who ticked it has most likely left. */
export const findAfterPlanMaxAgeMs = 30 * 60 * 1000;

/** The store to use; the default is looked up inside the caller's try block (touching `window.localStorage` can throw). */
const pick = (store: Store | null | undefined, area: "local" | "session"): Store | null => {
  if (store === null) return null;
  if (store !== undefined) return store;
  return area === "local" ? window.localStorage : window.sessionStorage;
};

export function readLastProject(store?: Store | null): string | null {
  try {
    const value = pick(store, "local")?.getItem(lastProjectKey);
    return value ? value : null;
  } catch {
    return null;
  }
}

export function writeLastProject(projectId: string, store?: Store | null): void {
  try {
    pick(store, "local")?.setItem(lastProjectKey, projectId);
  } catch {
    /* nothing stored */
  }
}

/** The D3 tick, kept for the tab only: JSON `{ at, by }` with `by` the account that asked for planning. */
export function rememberFindAfterPlan(checklistId: string, requestedBy: string | null, store?: Store | null, now: number = Date.now()): void {
  try {
    pick(store, "session")?.setItem(findAfterPlanKey(checklistId), JSON.stringify({ at: now, by: requestedBy }));
  } catch {
    /* nothing stored */
  }
}

/**
 * True only for a fresh tick that belongs to this planning request. False when nothing is stored, the value is not the
 * `{ at, by }` shape (the old value "1" included), the tick is in the future or older than `findAfterPlanMaxAgeMs`, or
 * both `requestedBy` and the stored `by` are strings and differ (someone else asked for planning).
 */
export function hasFindAfterPlan(checklistId: string, requestedBy?: string | null, store?: Store | null, now: number = Date.now()): boolean {
  try {
    const raw = pick(store, "session")?.getItem(findAfterPlanKey(checklistId));
    if (!raw) return false;
    const value: unknown = JSON.parse(raw);
    if (typeof value !== "object" || value === null) return false;
    const { at, by } = value as { at?: unknown; by?: unknown };
    if (typeof at !== "number" || !Number.isFinite(at)) return false;
    if (by !== null && typeof by !== "string") return false;
    const age = now - at;
    if (age < 0 || age > findAfterPlanMaxAgeMs) return false;
    if (typeof requestedBy === "string" && typeof by === "string" && requestedBy !== by) return false;
    return true;
  } catch {
    return false;
  }
}

export function clearFindAfterPlan(checklistId: string, store?: Store | null): void {
  try {
    pick(store, "session")?.removeItem(findAfterPlanKey(checklistId));
  } catch {
    /* nothing stored */
  }
}
