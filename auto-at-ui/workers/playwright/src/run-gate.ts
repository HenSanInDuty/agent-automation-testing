/**
 * FIFO concurrency gate for the worker.  One generated-source run costs ~170 pids and
 * ~1 GiB, so the container (pids_limit 256, mem_limit 1g) fits two at most; any more
 * and Chromium dies with pthread_create/EAGAIN.  Waiting here is not run time: callers
 * acquire before they start their own timeout.
 */
export class WorkerBusyError extends Error {}
export class GateCancelledError extends Error {}

export type Gate = {
  /** Resolves with a release function; rejects WorkerBusyError after `maxWaitMs` or GateCancelledError on abort. */
  acquire(maxWaitMs: number, signal?: AbortSignal): Promise<() => void>;
  readonly active: number;
  readonly waiting: number;
};

export function createGate(limit: number): Gate {
  let active = 0;
  const queue: Array<() => void> = [];
  const release = (): void => {
    const next = queue.shift();
    if (next) next(); // the slot passes straight to the next waiter
    else active -= 1;
  };
  return {
    get active() { return active; },
    get waiting() { return queue.length; },
    acquire(maxWaitMs, signal) {
      if (signal?.aborted) return Promise.reject(new GateCancelledError("Run was cancelled while waiting."));
      if (active < limit) {
        active += 1;
        return Promise.resolve(once(release));
      }
      return new Promise((resolve, reject) => {
        const leave = (): void => {
          clearTimeout(timer);
          signal?.removeEventListener("abort", onAbort);
          const index = queue.indexOf(grant);
          if (index >= 0) queue.splice(index, 1);
        };
        const grant = (): void => {
          clearTimeout(timer);
          signal?.removeEventListener("abort", onAbort);
          resolve(once(release));
        };
        const onAbort = (): void => { leave(); reject(new GateCancelledError("Run was cancelled while waiting.")); };
        const timer = setTimeout(() => { leave(); reject(new WorkerBusyError(`Worker busy: no execution slot within ${maxWaitMs}ms.`)); }, maxWaitMs);
        signal?.addEventListener("abort", onAbort, { once: true });
        queue.push(grant);
      });
    },
  };
}

function once(fn: () => void): () => void {
  let done = false;
  return () => { if (!done) { done = true; fn(); } };
}

export function maxConcurrentRuns(env: NodeJS.ProcessEnv = process.env): number {
  const value = Number(env.WORKER_MAX_CONCURRENT_RUNS);
  return Number.isInteger(value) && value >= 1 ? value : 2;
}
