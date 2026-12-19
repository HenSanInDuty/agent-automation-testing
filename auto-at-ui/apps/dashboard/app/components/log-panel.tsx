"use client";

import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ControlPlaneError, getVisionLog } from "../generation-api";
import type { LogLevel, LogLine, VisualExploration } from "../generation-types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { CodeBlock, Disclosure, Hint, Notice } from "./agent-ui";
import { emptyReason, filterLines, logErrorMessage, LOG_REFRESH_MS, mergeLines, normalizeLevel, parseLogTime, refreshPlan } from "./log-model";
import { StatusBadge } from "./status-badge";
import type { StatusTone } from "./status-model";

/** Lines asked for in one request (the route allows 1..1000). */
const LOG_PAGE_LIMIT = 1000;
/** Net of the plan: the server-side filter is used only through the "Warnings and errors only" button (a truncated page cannot be filtered on the client). */
const SERVER_LEVEL: LogLevel = "warn";
const DENIED = [401, 403, 404];

type Failure = { message: string; retry: boolean; denied: boolean };
type View = { lines: LogLine[]; omitted: boolean; expired: boolean; retentionHours: number | undefined; loaded: boolean; failure: Failure | null; checkedAt: number | null };
const emptyView: View = { lines: [], omitted: false, expired: false, retentionHours: undefined, loaded: false, failure: null, checkedAt: null };

const levelTone: Record<LogLevel, StatusTone> = { error: "danger", warn: "warning", info: "neutral", debug: "muted" };
const levelEdge: Record<LogLevel, string> = { error: "border-l-destructive", warn: "border-l-warning", info: "border-l-info", debug: "border-l-border" };
/** Light theme: the error label is darker (red-700, 5.54:1 on the tinted badge) to pass 4.5:1; dark theme keeps the destructive token (4.59:1). */
const levelLabelText: Partial<Record<LogLevel, string>> = { error: "text-red-700 dark:text-destructive" };
const levelChoices = [["all", "All levels"], ["warn", "Warnings and errors"], ["error", "Errors only"]] as const;

function timeText(timestamp: string): string {
  const ms = parseLogTime(timestamp);
  if (Number.isNaN(ms)) return timestamp;
  const at = new Date(ms);
  return `${at.toLocaleTimeString([], { hourCycle: "h23" })}.${String(at.getMilliseconds()).padStart(3, "0")}`;
}

const LogRow = memo(function LogRow({ line }: { line: LogLine }) {
  const level = normalizeLevel(line.level);
  return <li className={cn("grid grid-cols-[auto_auto_minmax(0,1fr)] items-baseline gap-x-3 gap-y-1 border-l-4 px-3 py-2 text-sm sm:grid-cols-[7rem_4.75rem_7rem_minmax(0,14rem)_minmax(0,1fr)]", levelEdge[level])}>
    <time dateTime={line.timestamp} title={line.timestamp} className="font-mono text-xs text-muted-foreground">{timeText(line.timestamp)}</time>
    <StatusBadge status={level} tone={levelTone[level]} className={cn("justify-self-start", levelLabelText[level])} />
    <span className="min-w-0 text-xs text-muted-foreground [overflow-wrap:anywhere]">{line.service}</span>
    <code className="col-span-3 min-w-0 font-mono text-xs [overflow-wrap:anywhere] sm:col-span-1">{line.event}</code>
    <span className="col-span-3 min-w-0 [overflow-wrap:anywhere] sm:col-span-1">{line.message}</span>
    {Object.keys(line.fields).length > 0 && <div className="col-span-full"><Disclosure variant="plain" title="Fields"><CodeBlock label="Log line fields">{JSON.stringify(line.fields, null, 2)}</CodeBlock></Disclosure></div>}
  </li>;
});

/**
 * The Log tab of a session: loads `GET .../logs`, merges the pages, filters on the client and, while the session runs, reloads on the plan of `refreshPlan`
 * (one request in flight at a time; nothing while Technical details is closed or the document is hidden). It is mounted only while the tab is selected.
 * Level: the select filters on the client; the server `min_level` is used only after "Warnings and errors only", and then the empty list means "filtered" (not "arriving").
 */
export function LogPanel({ apiUrl, sessionId, sessionState, live, finishedAt, detailsOpen }: {
  apiUrl: string; sessionId: string; sessionState: VisualExploration["state"]; live: boolean; finishedAt: number | null; detailsOpen: boolean;
}) {
  const [view, setView] = useState<View>(emptyView);
  const [busy, setBusy] = useState(false);
  const [lastLoad, setLastLoad] = useState<number | null>(null);
  const [serverMin, setServerMin] = useState<LogLevel | null>(null);
  const [level, setLevel] = useState<"all" | "warn" | "error">("all");
  const [service, setService] = useState("");
  const [query, setQuery] = useState("");
  const [copy, setCopy] = useState<"idle" | "done" | "failed">("idle");
  const [documentVisible, setDocumentVisible] = useState(() => typeof document === "undefined" || document.visibilityState === "visible");
  const abortRef = useRef<AbortController | null>(null);
  const linesRef = useRef<LogLine[]>([]);
  const copyTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const scroller = useRef<HTMLDivElement>(null);
  const stick = useRef(true);

  useEffect(() => {
    const onChange = () => setDocumentVisible(document.visibilityState === "visible");
    document.addEventListener("visibilitychange", onChange);
    return () => document.removeEventListener("visibilitychange", onChange);
  }, []);
  useEffect(() => () => { abortRef.current?.abort(); clearTimeout(copyTimer.current); }, []);

  const load = useCallback(async (startedAt: number) => {
    const abort = new AbortController(); abortRef.current = abort;
    setBusy(true); setLastLoad(startedAt);
    const known = linesRef.current;
    try {
      const page = await getVisionLog(apiUrl, sessionId, { limit: LOG_PAGE_LIMIT, after: known.at(-1)?.timestamp, minLevel: serverMin ?? undefined, signal: abort.signal });
      if (abort.signal.aborted) return;
      const merged = mergeLines(known, page.items);
      linesRef.current = merged.lines;
      const checkedAt = Date.now();
      setView((current) => ({ lines: merged.lines, omitted: current.omitted || page.truncated || merged.trimmed, expired: page.retention_exceeded, retentionHours: page.retention_hours, loaded: true, failure: null, checkedAt }));
    } catch (reason) {
      if (abort.signal.aborted) return;
      const status = reason instanceof ControlPlaneError ? reason.status : undefined;
      const checkedAt = Date.now();
      if (status !== undefined && DENIED.includes(status)) {
        linesRef.current = [];
        setView({ ...emptyView, failure: { ...logErrorMessage(404), denied: true }, checkedAt });
      } else {
        const failure = { ...logErrorMessage(status, reason instanceof ControlPlaneError ? reason.code : undefined), denied: false };
        setView((current) => ({ ...current, failure, checkedAt }));
      }
    } finally {
      if (abortRef.current === abort) { abortRef.current = null; setBusy(false); }
    }
  }, [apiUrl, sessionId, serverMin]);

  const halted = view.failure !== null && !view.failure.retry;
  useEffect(() => {
    if (busy || halted) return;
    const now = Date.now();
    const wait = refreshPlan({ sessionLive: live, tabVisible: true, detailsOpen, documentVisible, finishedAt, lastLoadAt: lastLoad, now });
    if (wait === null) return;
    const due = now + wait;
    // A timer can fire a few ms early; `lastLoad` is never before `due`, so the plan does not ask for one more lap.
    const timer = setTimeout(() => { void load(Math.max(Date.now(), due)); }, wait);
    return () => clearTimeout(timer);
  }, [busy, halted, live, detailsOpen, documentVisible, finishedAt, lastLoad, load]);

  function restart(next: LogLevel | null) {
    abortRef.current?.abort(); abortRef.current = null;
    linesRef.current = []; stick.current = true;
    setServerMin(next); setBusy(false); setLastLoad(null); setView(emptyView);
  }
  function clearFilters() { setLevel("all"); setService(""); setQuery(""); if (serverMin) restart(null); }
  function warningsOnly() { setLevel("warn"); restart(SERVER_LEVEL); }

  const { lines } = view;
  const services = useMemo(() => [...new Set(lines.map((line) => line.service))].sort(), [lines]);
  const shown = useMemo(() => filterLines(lines, { minLevel: level === "all" ? null : level, service, query }), [lines, level, service, query]);
  const filtering = level !== "all" || service !== "" || query.trim() !== "" || serverMin !== null;

  useLayoutEffect(() => { const element = scroller.current; if (element && stick.current) element.scrollTop = element.scrollHeight; }, [shown.length]);

  async function copyLines() {
    clearTimeout(copyTimer.current);
    try { await navigator.clipboard.writeText(shown.map((line) => JSON.stringify(line)).join("\n")); setCopy("done"); } catch { setCopy("failed"); }
    copyTimer.current = setTimeout(() => setCopy("idle"), 3000);
  }

  const { failure } = view;
  const initial = !view.loaded;
  const retryButton = failure?.retry ? <Button type="button" variant="outline" size="sm" disabled={busy} onClick={() => void load(Date.now())}>Retry</Button> : null;
  const empty = shown.length === 0 && view.loaded
    ? emptyReason({ sessionState, retentionExceeded: view.expired, loadedAny: lines.length > 0 || serverMin !== null, retentionHours: view.retentionHours, finishedAt, now: view.checkedAt ?? undefined })
    : null;

  return <div className="grid min-w-0 gap-3" data-testid="session-log">
    <div className="flex flex-wrap items-center gap-2">
      <NativeSelect size="sm" aria-label="Minimum level" value={level} onChange={(event) => setLevel(event.target.value as typeof level)}>
        {levelChoices.map(([value, label]) => <NativeSelectOption key={value} value={value}>{label}</NativeSelectOption>)}
      </NativeSelect>
      <NativeSelect size="sm" aria-label="Service" value={service} onChange={(event) => setService(event.target.value)}>
        <NativeSelectOption value="">All services</NativeSelectOption>
        {services.map((name) => <NativeSelectOption key={name} value={name}>{name}</NativeSelectOption>)}
      </NativeSelect>
      <Input type="search" aria-label="Search log lines" placeholder="Search event, message or fields" className="h-8 min-w-40 flex-1 basis-48" value={query} onChange={(event) => setQuery(event.target.value)} />
    </div>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <p role="status" className="text-sm text-muted-foreground">Showing {shown.length} of {lines.length} loaded lines{copy === "done" ? " · Copied" : copy === "failed" ? " · Copy failed" : ""}</p>
      <div className="flex flex-wrap gap-2">
        {filtering && <Button type="button" variant="ghost" size="sm" onClick={clearFilters}>Clear filters</Button>}
        <Button type="button" variant="outline" size="sm" disabled={shown.length === 0} onClick={() => void copyLines()}>Copy NDJSON</Button>
      </div>
    </div>
    {live && <Hint>Refreshes every {LOG_REFRESH_MS / 1000} seconds while the session runs. Lines appear a few seconds after the events they describe.</Hint>}
    {serverMin && <Notice tone="info" className="flex flex-wrap items-center justify-between gap-2"><span>Only warnings and errors were loaded.</span><Button type="button" variant="outline" size="sm" onClick={() => { setLevel("all"); restart(null); }}>Load all levels</Button></Notice>}
    {view.omitted && <Notice tone="warning" className="flex flex-wrap items-center justify-between gap-2"><span>Showing the latest {lines.length} lines. Older lines of this session are not shown.</span>{!serverMin && <Button type="button" variant="outline" size="sm" onClick={warningsOnly}>Warnings and errors only</Button>}</Notice>}
    {failure && view.loaded && <Notice tone="warning" role="status" className="flex flex-wrap items-center justify-between gap-2"><span>The log could not be refreshed. Showing the lines loaded earlier. {failure.message}</span>{retryButton}</Notice>}
    {failure && !view.loaded && <Notice tone="danger" role="alert" className="flex flex-wrap items-center justify-between gap-2"><span>{failure.message}</span>{retryButton ?? (failure.denied ? null : serverMin ? null : <Button type="button" variant="outline" size="sm" onClick={warningsOnly}>Warnings and errors only</Button>)}</Notice>}
    {initial && !failure && <div role="status" aria-busy="true" className="grid gap-2"><p className="text-sm text-muted-foreground">Loading log lines…</p>{[0, 1, 2, 3].map((n) => <Skeleton key={n} className="h-8 w-full" />)}</div>}
    {empty && <Notice tone={empty.kind === "expired" ? "warning" : "neutral"} role="status">{empty.text}</Notice>}
    {shown.length > 0 && <div ref={scroller} role="region" aria-label="Session log lines" tabIndex={0}
      onScroll={(event) => { const element = event.currentTarget; stick.current = element.scrollHeight - element.scrollTop - element.clientHeight < 24; }}
      className="max-h-[32rem] min-w-0 overflow-auto rounded-lg border bg-card outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
      <ol className="divide-y">{shown.map((line) => <LogRow key={line.id} line={line} />)}</ol>
    </div>}
  </div>;
}
