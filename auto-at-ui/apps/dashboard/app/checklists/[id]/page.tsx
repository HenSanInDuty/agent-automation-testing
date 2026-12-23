"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Notice } from "../../components/agent-ui";
import { ConfirmDialog } from "../../components/confirm-dialog";
import { PageHeader } from "../../components/page-header";
import { ErrorState, LoadingState } from "../../components/states";
import { StatusBadge } from "../../components/status-badge";
import { checklistExportUrl, decideChecklist, editChecklistRows, getAnalysis, getChecklist, getChecklistResults, getChecklistRows, getResolve, requestAnalysis, requestResolve, startChecklistRuns } from "../../checklist-api";
import {
  agentLimitOf, agentQueued, analysisFailureText, analysisReadiness, analysisTarget, approvalLines, approvalSummary, attentionLevel, barWords, cardFoundCounts, canEditNow, canReplan, changedRows, editOffReason, guideFor, journey, minutesForGroups, noFilter, pageLoads, pageReadLine, pageWords, planCounts, planGap, planLock, planOf, replanCounts, replanFailure, replanPartial, replanLock, replanWords, resultsHidden, reviewErrorView,
  losesApproval, needsSecondPerson, saveConsequence, saveWarning, setDraft, shouldPollChecklist, sheetNeighbours, stalledAfterMs, stateView, summarizeRows, toastPlace, toasts, unionRows, unknownAgentLimit, unknownViewer, unmatchedItems, viewerOf, visibleRows, withoutRows, withoutSaved,
  type AgentLimit, type Drafts, type GuideAction, type Readiness, type ReviewErrorView, type RowFilter,
} from "../../checklist-review-model";
import { leavesPage } from "../../checklist-leave";
import { clearFindAfterPlan, hasFindAfterPlan, rememberFindAfterPlan } from "../../checklist-storage";
import type { AnalysisStatus, Checklist, ChecklistResults, ChecklistRow, ChecklistState, ResolveStatus } from "../../checklist-types";
import { getVisionPolicy, getVisionProviders } from "../../generation-api";
import { ApproveDialog } from "../_components/approve-dialog";
import { FilePreview } from "../_components/file-preview";
import { Journey } from "../_components/journey";
import { NextStepCard } from "../_components/next-step-card";
import { PlanDialog } from "../_components/plan-dialog";
import { PlanTab } from "../_components/plan-tab";
import { ResultsTab } from "../_components/results-tab";
import { RowSheet } from "../_components/row-sheet";
import { UnsavedBar } from "../_components/unsaved-bar";

type Loaded = { checklist: Checklist; rows: ChecklistRow[] };
type Load = { kind: "loading" } | { kind: "error"; error: ReviewErrorView } | { kind: "ready"; value: Loaded };
type Busy = "plan" | "save" | "resolve" | "approve" | "run" | null;
type Dialog = "plan" | "replan" | "approve" | "save" | "discard" | null;
const pollMs = 2000;
const watchMs = 15000;
const hasPlan = (state: ChecklistState) => state !== "parsed" && state !== "analyzing";
const statusOf = (error: unknown): number | null => (typeof (error as { status?: unknown } | null)?.status === "number" ? (error as { status: number }).status : null);

export default function ChecklistReviewPage() {
  const apiUrl = process.env.NEXT_PUBLIC_CONTROL_PLANE_URL ?? "";
  const id = String(useParams<{ id: string }>().id);
  const idPrefix = useId();
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [drafts, setDrafts] = useState<Drafts>({});
  const [analysis, setAnalysis] = useState<AnalysisStatus | null>(null);
  const [resolve, setResolve] = useState<ResolveStatus | null>(null);
  const [results, setResults] = useState<ChecklistResults | null>(null);
  const [resolving, setResolving] = useState(false);
  const [busy, setBusy] = useState<Busy>(null);
  const [notice, setNotice] = useState<ReviewErrorView | null>(null);
  const [openRow, setOpenRow] = useState<number | null>(null);
  const [filter, setFilter] = useState<RowFilter>(noFilter);
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set());
  const [tab, setTab] = useState<"plan" | "results">("plan");
  const [dialog, setDialog] = useState<Dialog>(null);
  const [readiness, setReadiness] = useState<Readiness>({ ready: null });
  const [agent, setAgent] = useState<AgentLimit>(unknownAgentLimit);
  const [unlocked, setUnlocked] = useState(false);
  const [refusedAsAuthor, setRefusedAsAuthor] = useState(false);
  const [unmatchedNos, setUnmatchedNos] = useState<number[] | null>(null);
  const [listChanged, setListChanged] = useState(false);
  const [stalled, setStalled] = useState(false);
  const [findTick, setFindTick] = useState(false);
  const [sheetList, setSheetList] = useState<"shown" | "fix">("shown");
  const [leaving, setLeaving] = useState<string | null>(null);
  const router = useRouter();
  const [seenState, setSeenState] = useState<ChecklistState | null>(null);
  const disposed = useRef(false);
  const polling = useRef(false);
  const watching = useRef(false);
  const draftsRef = useRef<Drafts>({});
  const progress = useRef<{ done: number; at: number } | null>(null);
  const judgePending = useRef(false);

  /** A refusal of something the person pressed is also told where they are looking (a toast), because the alert sits at the top of the page. */
  const report = useCallback((view: ReviewErrorView, action: boolean) => {
    if (disposed.current) return;
    setNotice(view);
    if (!action) return;
    const rowNo = view.openRow;
    toast.error(view.title, { ...toastPlace, description: view.message, ...(rowNo !== undefined ? { action: { label: barWords.fix(rowNo), onClick: () => { setSheetList("shown"); setOpenRow(rowNo); } } } : {}) });
  }, []);
  const fail = useCallback((error: unknown, action = false) => { report(reviewErrorView(error, { action }), action); }, [report]);

  /** The checklist and its rows. Drafts live apart from them, so a refresh never overwrites an unsaved edit. */
  const reload = useCallback(async (): Promise<Checklist | null> => {
    try {
      const [checklist, rows] = await Promise.all([getChecklist(apiUrl, id), getChecklistRows(apiUrl, id)]);
      if (disposed.current) return null;
      setLoad({ kind: "ready", value: { checklist, rows: rows.items } });
      return checklist;
    } catch (error) {
      if (!disposed.current) setLoad((current) => (current.kind === "ready" ? current : { kind: "error", error: reviewErrorView(error) }));
      fail(error);
      return null;
    }
  }, [apiUrl, id, fail]);

  /** The D3 rule, "never on page open": the first answer of GET /analysis keeps a stored tick only when it is for this planning request. */
  const judgeFirstAnalysis = useCallback((answer: AnalysisStatus) => {
    if (!judgePending.current) return;
    judgePending.current = false;
    if (!hasFindAfterPlan(id, answer.requested_by)) clearFindAfterPlan(id);
  }, [id]);

  /** Planning is stalled when the number of planned rows has not moved for `stalledAfterMs`. */
  const noteProgress = useCallback((answer: AnalysisStatus) => {
    const now = Date.now();
    if (!progress.current || progress.current.done !== answer.rows_done) progress.current = { done: answer.rows_done, at: now };
    setStalled(answer.checklist_state === "analyzing" && now - progress.current.at >= stalledAfterMs);
  }, []);

  /** Reads what belongs next to the table for the state; returns the state the answer reports (the server moves analyzed and running forward inside these two reads). */
  const readAside = useCallback(async (checklist: Checklist): Promise<ChecklistState | null> => {
    if (checklist.state === "parsed" || checklist.state === "analyzing") {
      const answer = await getAnalysis(apiUrl, id);
      if (disposed.current) return null;
      setAnalysis(answer);
      judgeFirstAnalysis(answer);
      noteProgress(answer);
      return null;
    }
    if (checklist.state === "analyzed" || checklist.state === "resolved" || checklist.state === "approved") {
      // In Analysed the last planning request tells whether a "Plan again" stopped part-way. A pure read; a failure of it only hides that notice.
      const [answer, planning] = await Promise.all([getResolve(apiUrl, id), checklist.state === "analyzed" ? getAnalysis(apiUrl, id).catch(() => null) : Promise.resolve(null)]);
      if (disposed.current) return null;
      if (planning) setAnalysis(planning);
      setResolve(answer);
      if (checklist.state === "analyzed" && answer.state === "running") setResolving(true);
      return answer.checklist_state;
    }
    const answer = await getChecklistResults(apiUrl, id);
    if (disposed.current) return null;
    setResults(answer);
    return answer.checklist_state;
  }, [apiUrl, id, judgeFirstAnalysis, noteProgress]);

  /** Spec 3.4 "Coming back": when the answer reports another state, reload once and read the endpoint of the new state once. Never a loop. */
  const loadAside = useCallback(async (checklist: Checklist, again = true) => {
    try {
      const seen = await readAside(checklist);
      if (again && seen && seen !== checklist.state) {
        const now = await reload();
        if (now) await readAside(now);
      }
    } catch (error) { fail(error); }
  }, [readAside, reload, fail]);

  const refresh = useCallback(async () => {
    const checklist = await reload();
    if (checklist) await loadAside(checklist);
  }, [reload, loadAside]);

  /** Claude's readiness and the AI agent's limit. Two plain reads; a failure is silent and leaves "unknown". */
  const readPolicy = useCallback(async () => {
    const [policy, providers] = await Promise.allSettled([getVisionPolicy(apiUrl), getVisionProviders(apiUrl)]);
    if (disposed.current) return;
    const policyValue = policy.status === "fulfilled" ? policy.value : null;
    setReadiness(analysisReadiness(policyValue, providers.status === "fulfilled" ? providers.value.items : null));
    setAgent(agentLimitOf(policyValue));
  }, [apiUrl]);

  useEffect(() => {
    disposed.current = false;
    void (async () => {
      const checklist = await reload();
      if (!checklist || disposed.current) return;
      // On first load nothing starts. The tick survives only in `analyzing`, and only when the first GET /analysis answer confirms it is for this request.
      if (checklist.state !== "analyzing") clearFindAfterPlan(id);
      else judgePending.current = true;
      await loadAside(checklist);
    })();
    return () => { disposed.current = true; };
  }, [reload, loadAside, id]);

  useEffect(() => { draftsRef.current = drafts; }, [drafts]);

  const checklist = load.kind === "ready" ? load.value.checklist : null;
  const rows = useMemo(() => (load.kind === "ready" ? load.value.rows : []), [load]);
  const state = checklist?.state ?? null;
  const looking = resolving && state === "analyzed";

  // Readiness (state parsed) and the AI limit (resolved, approved, done) are read once per entry into those states.
  useEffect(() => {
    if (state === "parsed" || state === "resolved" || state === "approved" || state === "done") void readPolicy();
  }, [state, readPolicy]);

  // The card line "If this page is still open...": read the stored tick in an effect, never during render.
  const requestedBy = analysis?.requested_by;
  useEffect(() => { setFindTick(state === "analyzing" && hasFindAfterPlan(id, requestedBy)); }, [id, state, requestedBy]);

  // The ticked rows (spec 3.5) are cleared by a new filter (adjusted while rendering, not in an effect), a save and a discard; nothing else.
  const filterKey = JSON.stringify(filter);
  const [seenFilter, setSeenFilter] = useState(filterKey);
  if (seenFilter !== filterKey) {
    setSeenFilter(filterKey);
    setSelected(new Set());
  }

  // Tab and lock follow the state (spec 3.3), set while rendering so no extra frame shows the wrong tab.
  if (state !== null && state !== seenState) {
    setSeenState(state);
    if (seenState === null) setTab(state === "running" || state === "done" ? "results" : "plan");
    else {
      if (state === "running") setTab("results");
      else if (state !== "done" && (seenState === "running" || seenState === "done")) setTab("plan");
      setUnlocked(false);
    }
    if (state !== "analyzing") setStalled(false);
  }

  // The request that finds the elements; also the one the D3 rule starts. `auto` swallows a 404 (role without the permission).
  async function findElements(auto: boolean) {
    setBusy("resolve");
    setNotice(null);
    try {
      const next = await requestResolve(apiUrl, id);
      setResolve(next);
      if (next.checklist_state === "analyzed") setResolving(true);
      else await refresh();
      toast.message(auto ? toasts.findAuto : toasts.findStarted, toastPlace);
    } catch (error) {
      if (!(auto && statusOf(error) === 404)) fail(error, true);
    } finally { if (!disposed.current) setBusy(null); }
  }

  // The aggregate endpoint of the current state, every 2 s, only while the control plane is working. Cleared on leave.
  useEffect(() => {
    if (!state || !shouldPollChecklist(state, resolving)) return;
    const tick = async () => {
      if (polling.current) return;
      polling.current = true;
      try {
        if (state === "analyzing") {
          const next = await getAnalysis(apiUrl, id);
          if (disposed.current) return;
          setAnalysis(next);
          judgeFirstAnalysis(next);
          noteProgress(next);
          if (next.checklist_state !== "analyzing") {
            const now = await reload();
            const mine = hasFindAfterPlan(id, next.requested_by);
            clearFindAfterPlan(id);
            if (disposed.current) return;
            if (now?.state === "analyzed" && mine && next.state !== "failed" && changedRows(rows, draftsRef.current).length === 0 && viewerOf(now).canEdit !== false) await findElements(true);
            else if (now) await loadAside(now);
          }
        } else if (state === "analyzed") {
          const next = await getResolve(apiUrl, id);
          if (disposed.current) return;
          setResolve(next);
          if (next.state === "none") setResolving(false);
          if (next.checklist_state !== "analyzed") { setResolving(false); await refresh(); }
        } else if (state === "running") {
          const next = await getChecklistResults(apiUrl, id);
          if (disposed.current) return;
          setResults(next);
          if (next.checklist_state !== "running") await refresh();
        }
      } catch (error) { fail(error); } finally { polling.current = false; }
    };
    const timer = window.setInterval(() => { void tick(); }, pollMs);
    return () => window.clearInterval(timer);
  }, [state, resolving, apiUrl, id, rows, reload, refresh, loadAside, judgeFirstAnalysis, noteProgress, fail]);

  async function act(kind: Exclude<Busy, null>, work: () => Promise<void>) {
    setBusy(kind);
    setNotice(null);
    try { await work(); } catch (error) { fail(error, true); } finally { if (!disposed.current) setBusy(null); }
  }

  const viewer = checklist ? viewerOf(checklist, refusedAsAuthor) : unknownViewer;
  const dirtyRows = changedRows(rows, drafts);
  const rowByNo = useMemo(() => new Map(rows.map((row) => [row.row_no, row])), [rows]);
  const gaps = dirtyRows.flatMap((item) => { const text = planGap(item.plan, rowByNo.get(item.row_no)); return text ? [{ rowNo: item.row_no, text }] : []; });
  const counts = state && hasPlan(state) ? planCounts(rows, drafts) : null;
  const summary = approvalSummary(rows, resolve);
  const found = state === "resolved" ? cardFoundCounts(rows, summary) : { notFound: 0, notRead: 0 };
  const { notFound, notRead } = found;
  const shown = visibleRows(rows, drafts, filter);
  const groups = state === "running" ? (results?.runs_total ?? null) : (resolve?.batches_total ?? null);
  const loads = counts ? pageLoads(rows, drafts) : null;
  const agentWaiting = state === "running" && results ? agentQueued(results.rows) : 0;
  const outcomes = state === "done" && results ? summarizeRows(results.rows) : null;
  const guide = checklist && state ? guideFor({
    state,
    looking,
    unsaved: dirtyRows.length,
    viewer,
    readiness,
    rowCount: checklist.row_count,
    counts,
    notFound,
    notRead,
    groups,
    loads,
    targetUrl: checklist.target_url,
    analysis: state === "analyzing" && analysis ? { done: analysis.rows_done, total: analysis.rows_total } : null,
    stalled,
    findAfterPlan: findTick,
    search: state === "analyzed" && resolve ? { done: resolve.batches_done, total: resolve.batches_total } : null,
    run: state === "running" && results ? { done: results.runs_done, total: results.runs_total } : null,
    agentWaiting,
    agent,
    failureReason: state === "parsed" ? (analysis?.failure_reason ?? checklist.failure_reason) : null,
    outcomes,
    exportUrl: checklistExportUrl(apiUrl, id),
  }) : null;
  const waitingOnSomeoneElse = guide?.turn === "other";

  // Watching (spec 3.4): while the next step is someone else's and the tab is visible, read the checklist itself every 15 s. A pure read.
  useEffect(() => {
    if (!waitingOnSomeoneElse || !state) return;
    const timer = window.setInterval(async () => {
      if (document.visibilityState !== "visible" || watching.current) return;
      watching.current = true;
      try {
        const next = await getChecklist(apiUrl, id);
        if (disposed.current || next.state === state) return;
        toast.message(toasts.movedOn(stateView(next.state).label), toastPlace);
        await refresh();
      } catch { /* the next tick tries again */ } finally { watching.current = false; }
    }, watchMs);
    return () => window.clearInterval(timer);
  }, [waitingOnSomeoneElse, state, apiUrl, id, refresh]);

  // Leaving with unsaved changes asks first: reload, close and a typed address (the browser asks), and a click on a link of the app (we ask).
  const unsavedCount = dirtyRows.length;
  useEffect(() => {
    if (unsavedCount === 0) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    const onClick = (event: MouseEvent) => {
      const anchor = event.target instanceof Element ? event.target.closest("a[href]") : null;
      if (!anchor || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const href = leavesPage({ href: anchor.getAttribute("href") ?? "", target: anchor.getAttribute("target"), download: anchor.hasAttribute("download") }, window.location);
      if (href === null) return;
      event.preventDefault();
      event.stopPropagation();
      setLeaving(href);
    };
    window.addEventListener("beforeunload", guard);
    document.addEventListener("click", onClick, true);
    return () => { window.removeEventListener("beforeunload", guard); document.removeEventListener("click", onClick, true); };
  }, [unsavedCount]);

  if (load.kind === "loading") return <>
    <PageHeader eyebrow={pageWords.eyebrow} title={pageWords.loadingTitle} description={pageWords.loadingDescription} />
    <LoadingState title={pageWords.loading} />
  </>;
  if (load.kind === "error" || !checklist || !state || !guide) return <>
    <PageHeader eyebrow={pageWords.eyebrow} title={pageWords.loadingTitle} description={pageWords.unavailableDescription} actions={<Button asChild variant="outline"><Link href="/checklists">{pageWords.back}</Link></Button>} />
    <ErrorState title={load.kind === "error" ? load.error.title : pageWords.unavailable}>{load.kind === "error" ? load.error.message : pageWords.unavailableText}</ErrorState>
  </>;

  const view = stateView(state, looking);
  const planned = hasPlan(state);
  const editable = canEditNow(state, viewer, unlocked) && busy === null;
  // D16: a second person needed (the server said so, or said nothing) and this viewer may approve now: an edit would make them an author.
  const secondPerson = needsSecondPerson(viewer);
  const becomesAuthor = losesApproval(viewer);
  const sheetRow = rowByNo.get(openRow ?? -1) ?? null;
  const sheetPlan = sheetRow ? planOf(sheetRow, drafts) : null;
  const fixOrder = rows.filter((row) => attentionLevel(row) === "fix").map((row) => row.row_no);
  const order = sheetList === "fix" ? fixOrder : shown.map((row) => row.row_no);
  const position = openRow === null ? null : (sheetNeighbours(order, openRow) ?? sheetNeighbours(rows.map((row) => row.row_no), openRow));
  const replanInfo = replanCounts(rows);
  const replanOffered = canReplan(state, viewer);
  const pageLine = state === "analyzing" || state === "analyzed" ? pageReadLine(analysis) : null;
  const replanStopped = replanFailure(state, analysis, checklist.failure_reason);
  const saveBlocked = looking ? saveConsequence(state, true, secondPerson) : gaps[0] ? barWords.gap(gaps[0].rowNo, gaps[0].text) : null;
  const unmatched = unmatchedItems(rows, unmatchedNos ?? summary.unmatched);
  const approveLines = approvalLines(summary, groups === null ? null : minutesForGroups(groups), agent);

  const openRowSheet = (rowNo: number, list: "shown" | "fix" = "shown") => { setSheetList(list); setOpenRow(rowNo); };
  const closeApprove = () => { setDialog(null); setUnmatchedNos(null); setListChanged(false); };
  const onPlanChange = (row: ChecklistRow, plan: NonNullable<ChecklistRow["plan"]>) => setDrafts((current) => setDraft(current, row, plan));
  const setState = (next: ChecklistState, extra: Partial<Checklist> = {}) => setLoad((current) => (current.kind === "ready" ? { kind: "ready", value: { ...current.value, checklist: { ...current.value.checklist, state: next, ...extra } } } : current));

  // Planning. The D3 tick is written only after the request succeeded, with the requester the server reported.
  const plan = async (findAfterPlan: boolean, readPage: boolean, replan = false) => {
    setBusy("plan");
    setNotice(null);
    try {
      const answer = await requestAnalysis(apiUrl, id, readPage);
      if (findAfterPlan) rememberFindAfterPlan(id, answer.requested_by);
      else clearFindAfterPlan(id);
      progress.current = null;
      setAnalysis(answer);
      if (replan) { setResolve(null); setResults(null); setResolving(false); setTab("plan"); }
      setState(answer.checklist_state, { failure_reason: null });
      toast.success(toasts.planStarted, toastPlace);
    } catch (error) {
      clearFindAfterPlan(id);
      fail(error, true);
    } finally { if (!disposed.current) { setBusy(null); setDialog(null); } }
  };

  const save = () => act("save", async () => {
    const sent = dirtyRows;
    const before = state;
    setResolving(false);
    const next = await editChecklistRows(apiUrl, id, sent);
    setDrafts((current) => withoutSaved(current, sent));
    setSelected(new Set());
    setResolve(null);
    setResults(null);
    setUnlocked(false);
    setLoad((current) => (current.kind === "ready" ? { kind: "ready", value: { ...current.value, checklist: { ...current.value.checklist, plan_hash: next.plan_hash, state: next.state } } } : current));
    toast.success(toasts.saved(sent.length, before !== "analyzed"), toastPlace);
    await reload();
  });
  const askSave = () => {
    if (looking || gaps.length > 0 || dirtyRows.length === 0) return;
    if (saveWarning(state, viewer)) setDialog("save");
    else void save();
  };
  const warning = saveWarning(state, viewer);

  const run = (body: { only_failed_batches?: boolean }, announce: () => void) => act("run", async () => {
    const next = await startChecklistRuns(apiUrl, id, body);
    setState(next.checklist_state);
    setTab("results");
    announce();
    setResults(await getChecklistResults(apiUrl, id));
  });

  // The approval. The two refusals about the list of rows keep the dialog open (spec 3.10 "Fallbacks"); every other refusal closes it.
  const approve = async (accept: number[], thenRun: boolean) => {
    if (!checklist.plan_hash) return;
    setBusy("approve");
    setNotice(null);
    try {
      await decideChecklist(apiUrl, id, { approved: true, reason: null, plan_hash: checklist.plan_hash, ...(accept.length ? { accept_unresolved: accept } : {}) });
    } catch (error) {
      const refusal = reviewErrorView(error, { action: true });
      if (refusal.code === "unresolved_rows") {
        await reload();
        setUnmatchedNos(unionRows(accept, refusal.rowNos ?? []));
        setListChanged(true);
      } else if (refusal.code === "accept_unresolved_invalid") {
        setUnmatchedNos(withoutRows(unmatchedNos ?? summary.unmatched, refusal.rowNos ?? []));
        setListChanged(true);
      } else {
        closeApprove();
        if (refusal.code === "reviewer_is_author") setRefusedAsAuthor(true);
        report(refusal, true);
      }
      if (!disposed.current) setBusy(null);
      return;
    }
    closeApprove();
    toast.success(toasts.approved, { ...toastPlace, id: "checklist-approved" });
    try {
      if (thenRun) {
        const next = await startChecklistRuns(apiUrl, id, {});
        setState(next.checklist_state);
        setTab("results");
        toast.success(toasts.approvedAndRunning, { ...toastPlace, id: "checklist-approved" });
        setResults(await getChecklistResults(apiUrl, id));
      } else {
        await refresh();
      }
    } catch (error) {
      fail(error, true);
      await refresh();
    } finally { if (!disposed.current) setBusy(null); }
  };

  const copyLink = async () => {
    try { await navigator.clipboard.writeText(window.location.href); toast.success(toasts.linkCopied(needsSecondPerson(viewer), checklist?.state ?? ""), toastPlace); } catch { toast.error(toasts.copyFailed, toastPlace); }
  };
  const showAttention = () => { setFilter({ ...noFilter, attention: true }); setTab("plan"); };
  const onAction = (action: GuideAction) => {
    if (action === "plan") setDialog("plan");
    else if (action === "check_again") void readPolicy();
    else if (action === "find") void findElements(false);
    else if (action === "review_fix") {
      const next = { ...noFilter, attention: true };
      setFilter(next);
      setTab("plan");
      const first = visibleRows(rows, drafts, next).find((row) => attentionLevel(row) === "fix");
      if (first) openRowSheet(first.row_no, "fix");
    } else if (action === "review_look") showAttention();
    else if (action === "show_checks") { setFilter({ ...noFilter, rowClass: "check" }); setTab("plan"); }
    else if (action === "copy_link") void copyLink();
    else if (action === "approve") setDialog("approve");
    else if (action === "run") void run({}, () => toast.success(toasts.runStarted, toastPlace));
  };

  return <>
    <PageHeader
      eyebrow={pageWords.eyebrow}
      title={checklist.sheet_name}
      description={pageWords.description(checklist.filename, checklist.row_count, checklist.target_url)}
      actions={<span data-testid="checklist-status"><StatusBadge status={view.live ? "running" : state} tone={view.tone} className="px-3 py-1 text-sm normal-case">{view.label}</StatusBadge></span>}
    />
    <div className="space-y-6">
      <Journey steps={journey(state, secondPerson)} />
      <NextStepCard guide={guide} busy={busy !== null} onAction={onAction} />

      {notice && <Alert variant="destructive" data-testid="checklist-notice">
        <AlertTitle className="line-clamp-none">{notice.title}</AlertTitle>
        <AlertDescription>
          <p>{notice.message}</p>
          {(notice.reload || notice.openRow !== undefined || notice.settingsLink) && <div className="mt-2 flex flex-wrap gap-2">
            {notice.reload && <Button type="button" size="sm" variant="outline" onClick={() => { setNotice(null); void refresh(); }}>{pageWords.reload}</Button>}
            {notice.openRow !== undefined && <Button type="button" size="sm" variant="outline" onClick={() => openRowSheet(notice.openRow ?? 0)}>{barWords.fix(notice.openRow)}</Button>}
            {notice.settingsLink === "vision" && <Button asChild size="sm" variant="outline"><Link href={pageWords.visionSettingsHref}>{pageWords.openVisionSettings}</Link></Button>}
            {notice.settingsLink === "project" && <Button asChild size="sm" variant="outline"><Link href={pageWords.projectSettingsHref}>{pageWords.openProjectSettings}</Link></Button>}
          </div>}
        </AlertDescription>
      </Alert>}

      {replanStopped && <Notice tone="warning" role="status" data-testid="replan-failed">
        <p className="font-medium">{replanWords.failedTitle}</p>
        <p>{replanWords.failedText(replanStopped.reason ? analysisFailureText(replanStopped.reason) : null)}</p>
      </Notice>}

      {pageLine && <p className="text-sm text-muted-foreground" role="status" data-testid="page-read-line">{pageLine}</p>}

      {replanPartial(state, analysis) && <Notice tone="neutral" role="status" data-testid="replan-partial">{replanWords.partialKept}</Notice>}

      {!planned ? <FilePreview state={state === "analyzing" ? "analyzing" : "parsed"} rows={rows} /> : <Tabs value={tab} onValueChange={(next) => setTab(next === "results" ? "results" : "plan")} className="gap-5">
        <TabsList aria-label={pageWords.tabsLabel} className="h-auto w-full flex-wrap justify-start sm:w-fit">
          <TabsTrigger value="plan">{pageWords.planTab(rows.length)}</TabsTrigger>
          <TabsTrigger value="results">{pageWords.resultsTab}</TabsTrigger>
        </TabsList>
        <TabsContent value="plan" className="space-y-6">
          <PlanTab
            idPrefix={idPrefix}
            state={state}
            rows={rows}
            drafts={drafts}
            targetUrl={checklist.target_url}
            filter={filter}
            onFilterChange={setFilter}
            editable={editable}
            lock={planLock(state, viewer, unlocked)}
            onUnlock={() => setUnlocked(true)}
            onDraftsChange={setDrafts}
            onOpenRow={(rowNo) => openRowSheet(rowNo)}
            selected={selected}
            onSelectedChange={setSelected}
            replan={replanOffered ? { lock: replanLock({ unsaved: dirtyRows.length, looking }), busy: busy !== null, onClick: () => setDialog("replan") } : null}
          />
        </TabsContent>
        <TabsContent value="results" className="space-y-6">
          <ResultsTab
            apiUrl={apiUrl}
            idPrefix={idPrefix}
            state={state}
            results={results}
            rows={rows}
            targetUrl={checklist.target_url}
            earlierHidden={resultsHidden(checklist)}
            canRun={viewer.canRun !== false}
            busy={busy !== null}
            groups={results?.runs_total ?? null}
            secondPerson={secondPerson}
            onRetry={() => void run({ only_failed_batches: true }, () => toast.message(toasts.retryStarted, toastPlace))}
            onRunAgain={() => void run({}, () => toast.success(toasts.runStarted, toastPlace))}
            onOpenRow={(rowNo) => openRowSheet(rowNo)}
          />
        </TabsContent>
      </Tabs>}

      {dirtyRows.length > 0 && <UnsavedBar
        count={dirtyRows.length}
        consequence={saveConsequence(state, looking, secondPerson)}
        becomesAuthor={becomesAuthor}
        gaps={gaps}
        blocked={looking}
        saving={busy === "save"}
        onSave={askSave}
        onDiscard={() => setDialog("discard")}
        onOpenRow={(rowNo) => openRowSheet(rowNo)}
      />}
    </div>

    <RowSheet
      row={sheetRow}
      plan={sheetPlan}
      edited={sheetRow ? drafts[sheetRow.row_no] !== undefined : false}
      editable={editable}
      onChange={onPlanChange}
      onOpenChange={(next) => { if (!next) { setOpenRow(null); setSheetList("shown"); } }}
      offReason={busy === "save" ? null : editOffReason({ state, viewer, unlocked, hasPlan: sheetPlan !== null })}
      position={position}
      onGo={setOpenRow}
      unsaved={dirtyRows.length}
      saveBlocked={saveBlocked}
      saving={busy === "save"}
      onSave={askSave}
    />

    <PlanDialog
      open={dialog === "plan" || dialog === "replan"}
      rowCount={dialog === "replan" ? replanInfo.send : checklist.row_count}
      replan={dialog === "replan" ? replanInfo : null}
      model={analysis?.model ?? analysisTarget.model}
      targetUrl={checklist.target_url}
      becomesAuthor={becomesAuthor}
      secondPerson={secondPerson}
      busy={busy === "plan"}
      onCancel={() => setDialog(null)}
      onConfirm={(findAfterPlan, readPage) => void plan(findAfterPlan, readPage, dialog === "replan")}
    />
    <ApproveDialog
      open={dialog === "approve"}
      targetUrl={checklist.target_url}
      lines={approveLines}
      unmatched={unmatched}
      listChanged={listChanged}
      canRun={viewer.canRun !== false}
      mayEdit={viewer.canEdit !== false}
      secondPerson={secondPerson}
      busy={busy === "approve"}
      onCancel={closeApprove}
      onOpenRow={(rowNo) => { closeApprove(); openRowSheet(rowNo); }}
      onApprove={(accept, thenRun) => void approve(accept, thenRun)}
    />
    <ConfirmDialog
      open={dialog === "save" && warning !== null}
      tone="default"
      title={warning?.title ?? ""}
      description={warning?.text ?? ""}
      confirmLabel={warning?.confirm ?? ""}
      busy={busy === "save"}
      onCancel={() => setDialog(null)}
      onConfirm={() => { setDialog(null); void save(); }}
    />
    <ConfirmDialog
      open={leaving !== null && dirtyRows.length > 0}
      title={barWords.leaveTitle}
      description={barWords.leaveText(dirtyRows.length)}
      confirmLabel={barWords.leaveConfirm}
      onCancel={() => setLeaving(null)}
      onConfirm={() => { const href = leaving; setLeaving(null); setDrafts({}); setSelected(new Set()); if (href) router.push(href); }}
    />
    <ConfirmDialog
      open={dialog === "discard"}
      title={barWords.discardTitle}
      description={barWords.discardText(dirtyRows.length)}
      confirmLabel={barWords.discardConfirm}
      onCancel={() => setDialog(null)}
      onConfirm={() => { setDialog(null); setDrafts({}); setSelected(new Set()); }}
    />
  </>;
}
