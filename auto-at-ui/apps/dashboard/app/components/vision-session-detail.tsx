"use client";

import { useEffect, useRef, useState } from "react";
import { ControlPlaneError, deleteOperationFrames, deleteVisualReplayFrames, getVisualLocators, getVisualTrace, getVisionResult } from "../generation-api";
import type { VisualExploration, VisualLocator, VisualTrace, VisionResult, VisionProgressActivity } from "../generation-types";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Code, Disclosure, Notice } from "./agent-ui";
import { ConfirmDialog } from "./confirm-dialog";
import { LogPanel } from "./log-panel";
import { VisionLocatorCatalog } from "./vision-locator-catalog";
import { selectedOperation, shouldPollVisionResult } from "./vision-operation-model";
import { VisionOperationLedger } from "./vision-operation-ledger";
import { VisionResultSummary } from "./vision-result-summary";
import { visionProviderLabel } from "./vision-provider-model";
import { validTaskAssessment } from "./vision-task-assessment-model";
import { VisionTaskAssessmentPanel } from "./vision-task-assessment";
import { VisionLiveScreen } from "./vision-live-screen";
import { VisionProgressTimeline } from "./vision-progress-timeline";
import { VisionPageInventoryList } from "./vision-page-inventory";
import { visionFailureLine } from "./vision-progress-timeline-model";

export function VisionSessionDetail({ apiUrl, session, canDelete, onActivity }: { apiUrl: string; session: VisualExploration; canDelete: boolean; onActivity: () => void }) {
  const [result, setResult] = useState<VisionResult | null>(null);
  const [progress, setProgress] = useState<VisionProgressActivity | null>(null);
  const terminalProgress = ["completed", "unavailable", "cancelled"].includes(progress?.stage ?? "");
  const live = ["queued", "running"].includes(session.state) && (!result || ["queued", "running"].includes(result.exploration_state)) && !terminalProgress;
  // A session that ended with a task assessment finished normally; it must not be shown as "stopped" with failure copy.
  const assessment = validTaskAssessment(result?.task_assessment ?? session.task_assessment);
  const assessed = assessment !== null;
  const completionReason = assessed ? null : result?.completion_reason ?? session.safe_failure_reason
    ?? (terminalProgress && typeof progress?.metadata.reason_code === "string" ? progress.metadata.reason_code : null);
  const [trace, setTrace] = useState<VisualTrace | null>(null);
  const [catalog, setCatalog] = useState<VisualLocator[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [follow, setFollow] = useState(true);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [deletion, setDeletion] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const reportRef = useRef<HTMLDetailsElement>(null);
  const detailsRef = useRef<HTMLDetailsElement>(null);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [detailTab, setDetailTab] = useState<"progress" | "log">("progress");
  // When the session was seen to stop (the log tab's one last load is timed from it); unknown for a session that was already over when the page opened.
  const [endedAt, setEndedAt] = useState<number | null>(null);
  const wasLive = useRef(live);
  useEffect(() => { if (wasLive.current && !live) setEndedAt(Date.now()); wasLive.current = live; }, [live]);
  const expanded = useRef(false);
  const extraRequests = useRef(new Set<AbortController>());
  useEffect(() => () => { extraRequests.current.forEach((abort) => abort.abort()); }, []);
  useEffect(() => {
    const abort = new AbortController(); let timer: ReturnType<typeof setTimeout> | undefined;
    const load = async () => {
      let pending = true;
      try {
        const [nextResult, nextTrace, locators] = await Promise.allSettled([
          getVisionResult(apiUrl, session.id, abort.signal), getVisualTrace(apiUrl, session.id, abort.signal), getVisualLocators(apiUrl, session.id, undefined, abort.signal),
        ]);
        if (abort.signal.aborted) return;
        const denied = [nextResult, nextTrace, locators].find((item) => item.status === "rejected" && item.reason instanceof ControlPlaneError && [401, 403, 404].includes(item.reason.status));
        if (denied?.status === "rejected") throw denied.reason;
        if (nextResult.status === "fulfilled") { setResult(nextResult.value); pending = shouldPollVisionResult(nextResult.value); }
        if (nextTrace.status === "fulfilled") setTrace(nextTrace.value);
        if (locators.status === "fulfilled") {
          const page = locators.value;
          setCatalog((items) => [...new Map([...items, ...page.items].map((item) => [item.id, item])).values()]);
          if (!expanded.current) { setCursor(page.next_id); setMore(page.has_more); }
        }
        setError([nextResult, nextTrace, locators].some((item) => item.status === "rejected") ? "Some saved evidence is unavailable. Live progress is shown independently." : "");
      } catch (reason) {
        if (abort.signal.aborted) return;
        setError(reason instanceof ControlPlaneError ? reason.message : "Exploration evidence is unavailable.");
        if (reason instanceof ControlPlaneError && [401, 403, 404].includes(reason.status)) { setResult(null); setTrace(null); setCatalog([]); pending = false; }
      }
      if (pending && !abort.signal.aborted) timer = setTimeout(load, 5_000);
    };
    void load();
    return () => { abort.abort(); if (timer) clearTimeout(timer); };
  }, [apiUrl, session.id, session.state, refresh]);
  useEffect(() => { if (trace) setSelected((id) => selectedOperation(trace.items, id, follow)); }, [trace, follow]);
  async function loadMore() {
    const abort = new AbortController(); extraRequests.current.add(abort);
    try { const page = await getVisualLocators(apiUrl, session.id, cursor ?? undefined, abort.signal); if (abort.signal.aborted) return; expanded.current = true; setCatalog((items) => [...new Map([...items, ...page.items].map((item) => [item.id, item])).values()]); setCursor(page.next_id); setMore(page.has_more); }
    catch { if (!abort.signal.aborted) setError("Locator catalog is unavailable."); }
    finally { extraRequests.current.delete(abort); }
  }
  async function remove() {
    if (!deletion) return;
    setDeleting(true);
    try {
      await deleteOperationFrames(apiUrl, session.id, deletion === "all" ? undefined : deletion);
      if (deletion === "all") await deleteVisualReplayFrames(apiUrl, session.id);
      setTrace(null); setRefresh((value) => value + 1);
    } catch { setError("Evidence deletion is unavailable. Retry to finish remaining frames."); }
    finally { setDeletion(null); setDeleting(false); }
  }
  return <div className="grid min-w-0 gap-6" aria-label="Saved Vision session">
    {assessment && <VisionTaskAssessmentPanel assessment={assessment} />}
    {session.trace_version === "v4" && <div className="vision-live-workspace grid items-stretch gap-6 min-[900px]:grid-cols-[minmax(0,2fr)_minmax(280px,1fr)]">
      <VisionLiveScreen apiUrl={apiUrl} sessionId={session.id} live={live} progress={progress} completionReason={completionReason} operations={deleting ? [] : trace?.items ?? []} locators={trace?.locators ?? []} selectedId={selected} follow={follow} onFollow={setFollow} onSelect={(id) => { setFollow(false); setSelected(id); }} />
      <VisionOperationLedger items={trace?.items ?? []} locators={trace?.locators ?? []} branches={result?.handoffs.at(-1)?.branches ?? []} selectedId={selected} onSelect={(id) => { setFollow(false); setSelected(id); }} follow={follow} onFollow={setFollow} />
    </div>}
    {result ? <VisionResultSummary result={result} apiUrl={apiUrl} compact /> : !error && <p role="status" className="text-sm text-muted-foreground">Loading exploration result…</p>}
    {error && <Notice tone="warning" role="alert">{error}</Notice>}
    <VisionPageInventoryList pages={trace?.pages ?? []} live={live} onSelect={(id) => { setFollow(false); setSelected(id); }} />
    <div className="flex flex-wrap gap-x-5 gap-y-1 justify-self-start">
      <a className="text-sm font-medium text-primary underline-offset-4 hover:underline" href={`#vision-report-${session.id}`} onClick={() => { if (reportRef.current) reportRef.current.open = true; }}>View exploration report</a>
      {session.trace_version === "v4" && <a className="text-sm font-medium text-primary underline-offset-4 hover:underline" href={`#vision-log-${session.id}`} onClick={() => { setDetailTab("log"); if (detailsRef.current) detailsRef.current.open = true; }}>View session log</a>}
    </div>
    <Disclosure ref={reportRef} title="Exploration report">
      {result && <VisionResultSummary result={result} apiUrl={apiUrl} />}
    </Disclosure>
    <Disclosure ref={detailsRef} id={`vision-log-${session.id}`} title="Technical details" bodyClassName="space-y-5" onToggle={(event) => setDetailsOpen(event.currentTarget.open)}>
      <div className="grid gap-1.5 text-sm">
        <p>Session: <Code>{session.id}</Code></p>
        <p>Session provider: {visionProviderLabel(session.provider)} · Model: <Code>{session.model}</Code></p>
        <p>Correlation: <Code>{session.correlation_id}</Code></p>
      </div>
      {session.trace_version === "v4" && <Tabs value={detailTab} onValueChange={(value) => setDetailTab(value as "progress" | "log")}>
        <TabsList aria-label="Technical detail views"><TabsTrigger value="progress">Progress</TabsTrigger><TabsTrigger value="log">Log</TabsTrigger></TabsList>
        {/* The timeline feeds `progress` and `live` for the whole page, so it stays mounted (only hidden) while the Log tab is selected. */}
        <TabsContent value="progress" forceMount className="data-[state=inactive]:hidden"><VisionProgressTimeline apiUrl={apiUrl} sessionId={session.id} live={live} failureReason={visionFailureLine(session.state, completionReason)} onActivity={onActivity} onProgress={setProgress} /></TabsContent>
        <TabsContent value="log"><LogPanel apiUrl={apiUrl} sessionId={session.id} sessionState={session.state} live={live} finishedAt={endedAt} detailsOpen={detailsOpen} /></TabsContent>
      </Tabs>}
      {trace?.trace_version === "v4" && <VisionLocatorCatalog items={catalog} hasMore={more} onMore={() => void loadMore()} />}
      <div className="flex flex-wrap gap-2"><Button type="button" variant="outline" size="sm" onClick={() => setRefresh((value) => value + 1)}>Refresh saved result</Button>{canDelete && trace?.items.length ? <Button type="button" variant="destructive" size="sm" onClick={() => setDeletion("all")}>Delete all evidence</Button> : null}</div>
    </Disclosure>
    <ConfirmDialog open={deletion !== null} title="Delete private evidence?" description="The selected frame bytes will be permanently deleted. The recorded operations remain in the history." confirmLabel="Delete evidence" onConfirm={() => void remove()} onCancel={() => setDeletion(null)} busy={deleting} />
  </div>;
}
