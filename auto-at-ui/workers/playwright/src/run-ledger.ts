/**
 * One execution per run_id.  The control-plane sends a run again when its dispatcher died or
 * timed out before it read the answer (ADR-053); the browser must not run twice for that.  A
 * second send joins the execution still in flight, or gets the result of the one that finished.
 * In memory only: a restarted worker has nothing in flight, so a re-send then runs again.
 */
export type RunLedger<T> = {
  /** `joined` is false only for the caller whose `start` ran. A failed execution is not remembered. */
  run(runId: string, start: () => Promise<T>): Promise<{ result: T; joined: boolean }>;
};

export type RunLedgerOptions<T> = {
  /** How long a finished result answers a re-send. */
  ttlMs: number;
  /** Finished results kept at most; the oldest leaves first. */
  limit: number;
  /** Return false for a result a re-send should not get (no browser run happened). */
  keep?: (result: T) => boolean;
  now?: () => number;
};

export function createRunLedger<T>(options: RunLedgerOptions<T>): RunLedger<T> {
  const inFlight = new Map<string, Promise<T>>();
  const finished = new Map<string, { result: T; expiresAt: number }>();
  const now = options.now ?? Date.now;
  return {
    async run(runId, start) {
      const done = finished.get(runId);
      if (done !== undefined) {
        if (done.expiresAt > now()) return { result: done.result, joined: true };
        finished.delete(runId);
      }
      const running = inFlight.get(runId);
      if (running !== undefined) return { result: await running, joined: true };
      const promise = start();
      inFlight.set(runId, promise);
      try {
        const result = await promise;
        if (options.keep?.(result) ?? true) {
          finished.set(runId, { result, expiresAt: now() + options.ttlMs });
          const oldest = finished.keys().next();
          if (finished.size > options.limit && !oldest.done) finished.delete(oldest.value);
        }
        return { result, joined: false };
      } finally {
        inFlight.delete(runId);
      }
    },
  };
}
