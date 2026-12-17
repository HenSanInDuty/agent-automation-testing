import type { VisualLocator, VisualOperation, VisionResult } from "../generation-types";

export function operationLabel(item: VisualOperation, locator?: VisualLocator): string {
  const labels: Record<string, string> = { navigate: "Open page", click: "Click", type: "Type into field", scroll: "Scroll page", wait: "Wait", back: "Go back", close_popup: "Close popup" };
  const label = labels[item.action_kind] ?? "Browser action";
  const target = locator?.status === "verified" && locator.descriptor?.strategy !== "css"
    ? locator?.descriptor?.value : null;
  return target && ["click", "type"].includes(item.action_kind) ? `${label} “${target}”` : label;
}

export function operationStatus(status: string): string {
  return ({ completed: "Performed", rejected: "Not executed", unknown: "Outcome unknown", failed: "Failed", prepared: "Preparing", executing: "In progress" } as Record<string, string>)[status] ?? "Pending";
}

export function selectedOperation(items: VisualOperation[], selected: string | null, follow: boolean): string | null {
  if (follow) return items.at(-1)?.id ?? null;
  return items.find((item) => item.id === selected)?.id ?? items[0]?.id ?? null;
}
export function shouldPollVisionResult(result: VisionResult): boolean {
  return ["queued", "running"].includes(result.exploration_state)
    || ["queued", "generating"].includes(result.links.generation.state)
    || ["queued", "running"].includes(result.links.run.state)
    || result.links.report.state === "pending";
}
/**
 * Coalesces a burst of progress events into at most one refresh per `gapMs`, never dropping the last one.
 * `request` = an event arrived, `finished` = the running refresh ended, `timer` = a requested wait elapsed.
 * The caller starts a refresh when `run` is true and arms a timer for `wait` ms when it is not null.
 */
export type RefreshGate = { running: boolean; pending: boolean; startedAt: number };
export type RefreshStep = { gate: RefreshGate; run: boolean; wait: number | null };
export const idleRefreshGate: RefreshGate = { running: false, pending: false, startedAt: Number.NEGATIVE_INFINITY };

export function nextRefresh(gate: RefreshGate, event: "request" | "finished" | "timer", now: number, gapMs = 1000): RefreshStep {
  const pending = event === "request" ? true : gate.pending;
  const running = event === "finished" ? false : gate.running;
  if (!pending || running) return { gate: { ...gate, running, pending }, run: false, wait: null };
  const remaining = gate.startedAt + gapMs - now;
  if (remaining > 0) return { gate: { ...gate, running, pending }, run: false, wait: remaining };
  return { gate: { running: true, pending: false, startedAt: now }, run: true, wait: null };
}
export function visionResultLabel(state: string): string {
  const labels: Record<string, string> = { completed: "Exploration complete", unavailable: "Unavailable", failed: "Failed", pending_review: "Awaiting review", ready: "Verified evidence ready", not_started: "Not started", legacy_missing: "No recorded link", available: "Available", queued: "Queued", generating: "Creating draft", running: "Running", pending: "Pending", cancelled: "Cancelled" };
  return labels[state] ?? state.replaceAll("_", " ");
}

/**
 * Reference-counted cache with a grace period before eviction. A React key change unmounts the old
 * holder (release) before the new one mounts (hold) for the same frame; evicting at zero would
 * download it again, so an entry nobody holds survives `graceMs` and a new hold cancels the eviction.
 */
export function createHeldCache<V>(create: (key: string, signal: AbortSignal) => V, dispose: (value: V) => void, graceMs = 5000, timers: { set: (fn: () => void, ms: number) => unknown; clear: (id: unknown) => void } = { set: (fn, ms) => setTimeout(fn, ms), clear: (id) => clearTimeout(id as ReturnType<typeof setTimeout>) }) {
  type Entry = { refs: number; abort: AbortController; value: V; timer?: unknown };
  const entries = new Map<string, Entry>();
  const evict = (key: string, entry: Entry) => {
    if (entries.get(key) !== entry) return;
    entries.delete(key); entry.abort.abort(); dispose(entry.value);
  };
  return {
    hold(key: string) {
      let entry = entries.get(key);
      if (!entry) { const abort = new AbortController(); entry = { refs: 0, abort, value: create(key, abort.signal) }; entries.set(key, entry); }
      const held = entry;
      if (held.timer !== undefined) { timers.clear(held.timer); held.timer = undefined; }
      held.refs += 1;
      let released = false;
      return {
        value: held.value,
        release: () => {
          if (released) return;
          released = true;
          if (--held.refs > 0) return;
          held.timer = timers.set(() => evict(key, held), graceMs);
        },
      };
    },
    /** Drop an entry right away (its download failed) so the next hold retries. */
    forget(key: string, value: V) { const entry = entries.get(key); if (entry && entry.value === value) { if (entry.timer !== undefined) timers.clear(entry.timer); entries.delete(key); } },
    size: () => entries.size,
  };
}
