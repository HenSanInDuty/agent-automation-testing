import type { LogLevel, LogLine, VisualExploration } from "../generation-types";

/** Pure logic of the session Log tab: no React, no timers, no clock (callers pass `now`). */

/** Lines a client keeps in memory; older ones are dropped by `mergeLines` and flagged. */
export const LOG_KEEP_LINES = 5000;
/** Gap between two loads while the session runs and the Log tab is on screen. */
export const LOG_REFRESH_MS = 15_000;
/** One last load this long after the session ended (log lines reach the store 0.6 to 3 s late). */
export const LOG_FINAL_LOAD_MS = 8000;
/** A session that ended less than this long ago may still be missing lines. */
export const LOG_SETTLE_MS = 10_000;
/** `finishedAt` further ahead of `now` than this is a clock mismatch, not a schedule. */
const MAX_CLOCK_SKEW_MS = 60_000;

const RANK: Record<LogLevel, number> = { debug: 0, info: 1, warn: 2, error: 3 };

/** Stored level text to one of the four levels: `warning` is `warn`, `critical` is `error` (the route counts it with `error`), anything else is `info`. */
export function normalizeLevel(raw: unknown): LogLevel {
  const level = typeof raw === "string" ? raw.trim().toLowerCase() : "";
  if (level === "warning") return "warn";
  if (level === "critical") return "error";
  return Object.hasOwn(RANK, level) ? level as LogLevel : "info";
}

export function levelRank(raw: unknown): number { return RANK[normalizeLevel(raw)]; }

/** Same folding for the text and the query, so a precomposed and a decomposed Vietnamese letter match each other. */
const fold = (text: string): string => text.normalize("NFC").toLowerCase();

function valueTexts(value: unknown, depth = 0): string[] {
  if (value === null || value === undefined) return [];
  if (typeof value !== "object") return [String(value)];
  return depth > 4 ? [] : Object.values(value).flatMap((inner) => valueTexts(inner, depth + 1));
}

/** `minLevel` unset or `debug` keeps every level; `service` unset or empty keeps every service; `query` is a plain substring (never a pattern) of `event`, `message` or a `fields` value. */
export function filterLines(lines: readonly LogLine[], filter: { minLevel?: LogLevel | null; service?: string | null; query?: string | null }): LogLine[] {
  const floor = filter.minLevel ? RANK[filter.minLevel] ?? 0 : 0;
  const needle = fold((filter.query ?? "").trim());
  return lines.filter((line) =>
    levelRank(line.level) >= floor
    && (!filter.service || line.service === filter.service)
    && (!needle || [line.event, line.message, ...valueTexts(line.fields)].some((text) => fold(text).includes(needle))));
}

const ZONE = /(?:z|[+-]\d{2}(?::?\d{2})?)$/i;
/** Milliseconds of an ISO time, read as UTC when it has no zone (`Date.parse` would read it as local); a space instead of `T` is accepted. NaN when it is not a time. */
export function parseLogTime(value: string): number {
  const text = value.trim().replace(" ", "T");
  return Date.parse(ZONE.test(text) ? text : `${text}Z`);
}

const toMillis = (value: number | string | null | undefined): number =>
  typeof value === "number" ? value : typeof value === "string" ? parseLogTime(value) : Number.NaN;

const compare = <T extends number | string>(left: T, right: T): number => (left < right ? -1 : left > right ? 1 : 0);
/** A line whose time cannot be read sorts first, by its text, rather than breaking the order of the others. */
const sortKey = (line: LogLine): number => { const time = parseLogTime(line.timestamp); return Number.isNaN(time) ? Number.NEGATIVE_INFINITY : time; };

/**
 * Adds `incoming` to `existing`: one line per `id` (the control plane re-sends a 5 s look-back, so repeats are normal; the incoming copy wins),
 * ascending by `timestamp` then `id`, at most `max` newest lines. `trimmed` is true when this call dropped older lines (the caller keeps the flag once set).
 */
export function mergeLines(existing: readonly LogLine[], incoming: readonly LogLine[], max = LOG_KEEP_LINES): { lines: LogLine[]; trimmed: boolean } {
  const unique = new Map<string, LogLine>();
  for (const line of [...existing, ...incoming]) unique.set(line.id, line);
  const lines = [...unique.values()].sort((left, right) =>
    compare(sortKey(left), sortKey(right)) || compare(left.timestamp, right.timestamp) || compare(left.id, right.id));
  return lines.length > max ? { lines: lines.slice(lines.length - max), trimmed: true } : { lines, trimmed: false };
}

export type SessionState = VisualExploration["state"];
export type EmptyReasonKind = "arriving" | "none_stored" | "expired" | "filtered";

/**
 * Why a log list is empty, in four meanings (the first three are the empty states of the tab).
 * `expired` wins over everything (the page says the session is older than the retention); then `filtered` when lines were loaded before
 * (`loadedAny`) so the filters hide them; then `arriving` for a queued or running session or one that ended within `LOG_SETTLE_MS`; else `none_stored`.
 */
export function emptyReason(input: { sessionState: SessionState | string; retentionExceeded: boolean; loadedAny: boolean; retentionHours?: number; finishedAt?: number | string | null; now?: number }): { kind: EmptyReasonKind; text: string } {
  if (input.retentionExceeded) return { kind: "expired", text: `Logs are kept for ${Math.round((input.retentionHours ?? 720) / 24)} days, and this session is older than that.` };
  if (input.loadedAny) return { kind: "filtered", text: "No log line matches the current filters." };
  const finished = toMillis(input.finishedAt);
  const live = input.sessionState === "queued" || input.sessionState === "running";
  const justEnded = !live && input.now !== undefined && Number.isFinite(finished) && input.now - finished <= LOG_SETTLE_MS;
  if (live || justEnded) return { kind: "arriving", text: "No log lines yet. Logs arrive a few seconds after the events they describe." };
  return { kind: "none_stored", text: "No log lines were stored for this session." };
}

/**
 * Milliseconds to wait before the next load of the log, or null for "do not schedule". The caller sets a timer (and clears it when an input changes)
 * and passes `lastLoadAt` = the time its last request STARTED, whether it succeeded or not, so a failed load is retried after the usual gap.
 * - Nothing is scheduled unless the Log tab is selected, Technical details is open and the document is visible; coming back after a pause loads at once (0) when due.
 * - Never loaded: 0, for any session state.
 * - Live session: `LOG_REFRESH_MS` after the last load.
 * - Ended session: one load at `finishedAt + LOG_FINAL_LOAD_MS`, then null. A `finishedAt` that is not a time, or more than a minute ahead of `now`, gives null.
 */
export function refreshPlan(input: { sessionLive: boolean; tabVisible: boolean; detailsOpen: boolean; documentVisible: boolean; finishedAt: number | string | null | undefined; lastLoadAt: number | null; now: number }): number | null {
  if (!input.tabVisible || !input.detailsOpen || !input.documentVisible) return null;
  if (input.lastLoadAt === null || !Number.isFinite(input.lastLoadAt)) return 0;
  if (input.sessionLive) return Math.min(LOG_REFRESH_MS, Math.max(0, input.lastLoadAt + LOG_REFRESH_MS - input.now));
  const finished = toMillis(input.finishedAt);
  if (!Number.isFinite(finished) || finished - input.now > MAX_CLOCK_SKEW_MS) return null;
  const due = finished + LOG_FINAL_LOAD_MS;
  return input.lastLoadAt >= due ? null : Math.max(0, due - input.now);
}

/** What to tell the user about a failed log request. `status` is undefined for a network failure; `code` is `detail.code` (a known code wins over the status). */
export function logErrorMessage(status: number | null | undefined, code?: string | null): { message: string; retry: boolean } {
  switch (code) {
    case "log_store_unavailable": return { message: "The log store is unavailable. The session itself is not affected.", retry: true };
    case "log_store_timeout": return { message: "The log store took too long to answer. The session itself is not affected.", retry: true };
    case "log_store_unconfigured": return { message: "The log store is not set up on this deployment.", retry: false };
    case "log_store_misconfigured": return { message: "The log store is misconfigured. Ask an administrator to check it.", retry: false };
    case "log_query_too_heavy": return { message: "This session's log is too large to load. Try showing only warnings and errors.", retry: false };
  }
  if (!status) return { message: "Could not reach the server. Check your connection and try again.", retry: true };
  if (status === 404) return { message: "You do not have access to this session's log.", retry: false };
  if (status === 422) return { message: "The log request was not valid. Reload the page and try again.", retry: false };
  if (status === 504) return { message: "The log store took too long to answer. The session itself is not affected.", retry: true };
  if (status === 503) return { message: "The log store is unavailable. The session itself is not affected.", retry: true };
  return { message: "The log could not be loaded.", retry: status >= 500 };
}
