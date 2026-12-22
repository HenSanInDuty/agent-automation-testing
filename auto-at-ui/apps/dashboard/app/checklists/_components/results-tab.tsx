"use client";
import { useState } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Disclosure, Notice } from "../../components/agent-ui";
import { ConfirmDialog } from "../../components/confirm-dialog";
import { EmptyState } from "../../components/states";
import { Section } from "../../components/section";
import {
  aboutMinutes, defaultResultFilter, filterResults, joinResults, minutesForGroups, pageLoads, resultLabels, resultStatuses, resultWords, retryPlan,
  summarizeResults, summarizeRows, verdict, waitingForAgent, type ResultFilter, type Tone,
} from "../../checklist-review-model";
import type { ChecklistResults, ChecklistRow, ChecklistState } from "../../checklist-types";
import { ResultMatrix, ResultSummary } from "./result-matrix";

const verdictTones: Record<Tone, "info" | "warning" | "danger" | "success" | "neutral"> = { success: "success", danger: "danger", warning: "warning", muted: "neutral", neutral: "neutral" };

/**
 * The Results tab (spec 3.11). It sends no request of its own: "Retry" and "Run everything again" only call `onRetry` and
 * `onRunAgain`, and the second one only after its confirmation names the website.
 */
export function ResultsTab({ apiUrl, idPrefix, state, results, rows, targetUrl, earlierHidden, canRun, busy, groups, secondPerson, onRetry, onRunAgain, onOpenRow }: {
  apiUrl: string; idPrefix: string; state: ChecklistState; results: ChecklistResults | null; rows: ChecklistRow[]; targetUrl: string; earlierHidden: boolean;
  canRun: boolean; busy: boolean; groups: number | null; secondPerson: boolean; onRetry: () => void; onRunAgain: () => void; onOpenRow: (rowNo: number) => void;
}) {
  const [filter, setFilter] = useState<ResultFilter>("all");
  const [touched, setTouched] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [seen, setSeen] = useState<{ approval: string | null; had: boolean; state: ChecklistState }>({ approval: null, had: false, state });

  // The default filter is applied when results first arrive, when the run finishes and when a new approval starts; never on an ordinary poll.
  const approval = results?.approval_id ?? null;
  const had = results !== null;
  if (approval !== seen.approval || had !== seen.had || state !== seen.state) {
    setSeen({ approval, had, state });
    if (results) {
      const changed = seen.approval !== null && approval !== seen.approval;
      const arrived = !seen.had;
      const finished = seen.state === "running" && state === "done";
      if (changed) { setTouched(false); setFilter(defaultResultFilter(results.rows)); }
      else if ((arrived || finished) && !touched) setFilter(defaultResultFilter(results.rows));
    }
  }

  if (state !== "running" && state !== "done") {
    return earlierHidden
      ? <EmptyState title={resultWords.hiddenTitle}>{resultWords.hiddenText}</EmptyState>
      : <EmptyState title={resultWords.emptyTitle}>{resultWords.emptyText(secondPerson)}</EmptyState>;
  }
  if (!results) return <Section title={resultWords.title} description={resultWords.description} aria-label={resultWords.title} />;

  const counts = summarizeResults(results.rows);
  const outcomes = summarizeRows(results.rows);
  const headline = verdict(outcomes);
  const matrix = joinResults(results, rows);
  const shownRows = filterResults(matrix, filter);
  const waiting = waitingForAgent(results.rows);
  const choose = (next: ResultFilter) => { setTouched(true); setFilter(next); };
  const plan = retryPlan(results);
  const canAct = state === "done" && results.plan_current && canRun;
  const showId = `${idPrefix}-show`;

  return <Section title={resultWords.title} description={resultWords.description} aria-label={resultWords.title}>
    <div className="space-y-4">
      {!results.plan_current && <Alert><AlertTitle>{resultWords.earlierTitle}</AlertTitle><AlertDescription>{resultWords.earlierPlan}</AlertDescription></Alert>}
      <Notice tone={verdictTones[headline.tone]} data-testid="results-verdict">
        <p className="font-medium">{headline.headline}</p>
        {headline.detail && <p className="text-muted-foreground">{headline.detail}</p>}
      </Notice>
      <p className="text-sm text-muted-foreground" data-testid="passed-count">{resultWords.cellLine(counts.automaticPass, counts.automatic)}</p>
      {waiting > 0 && <Notice tone="info">{resultWords.agentWaiting(waiting, targetUrl)}</Notice>}
      <div className="space-y-2">
        <p className="text-sm text-muted-foreground">{resultWords.countsHint}</p>
        <ResultSummary counts={counts} problemRows={outcomes.failed + outcomes.error} filter={filter} onFilterChange={choose} />
      </div>
      <Disclosure variant="plain" title={resultWords.legendTitle}>
        <dl className="space-y-1.5">
          {resultStatuses.map((status) => <div key={status}><dt className="font-medium">{resultLabels[status].label}</dt><dd className="text-muted-foreground">{resultLabels[status].hint}</dd></div>)}
        </dl>
      </Disclosure>
      <div className="flex flex-wrap items-center gap-2">
        <Label htmlFor={showId} className="text-sm text-muted-foreground">{resultWords.show}</Label>
        <NativeSelect id={showId} size="sm" value={filter} onChange={(event) => choose(event.target.value as ResultFilter)}>
          <NativeSelectOption value="all">{resultWords.allRows}</NativeSelectOption>
          <NativeSelectOption value="problems">{resultWords.problems}</NativeSelectOption>
          {resultStatuses.map((status) => <NativeSelectOption key={status} value={status}>{resultLabels[status].label}</NativeSelectOption>)}
        </NativeSelect>
      </div>
      {canAct && <div className="space-y-3">
        {plan.retryable > 0 && <div className="space-y-1.5">
          <Button type="button" variant="outline" onClick={onRetry} disabled={busy}>{resultWords.retry}</Button>
          <p className="text-sm text-muted-foreground" data-testid="retry-line">
            {resultWords.retryLine(plan, targetUrl)}{plan.notFound > 0 && ` ${resultWords.retryNotFound(plan.notFound)}`}
          </p>
        </div>}
        {plan.cannotRetry > 0 && <p className="text-sm text-muted-foreground">{resultWords.cannotRetry(plan.cannotRetry)}</p>}
        {plan.retryable === 0 && plan.cannotRetry === 0 && <p className="text-sm text-muted-foreground">{resultWords.nothingToRetry}</p>}
        <Button type="button" variant="outline" onClick={() => setConfirming(true)} disabled={busy}>{resultWords.runAgain}</Button>
      </div>}
      <ResultMatrix apiUrl={apiUrl} rows={shownRows} planCurrent={results.plan_current} onOpenRow={onOpenRow} />
    </div>
    <ConfirmDialog
      open={confirming && canAct}
      tone="default"
      title={resultWords.runAgainTitle}
      description={resultWords.runAgainText(targetUrl, pageLoads(rows, {}), groups === null ? null : aboutMinutes(minutesForGroups(groups)))}
      confirmLabel={resultWords.runAgain}
      busy={busy}
      onCancel={() => setConfirming(false)}
      onConfirm={() => { setConfirming(false); onRunAgain(); }}
    />
  </Section>;
}
