"use client";
import { Button } from "@/components/ui/button";
import { Notice } from "../../components/agent-ui";
import { Section } from "../../components/section";
import { areaOptions, byHandReasonOptions, pageOptions, planCounts, planOf, planWords, setDraft, visibleRows, withClass, type Drafts, type PlanLock, type RowFilter } from "../../checklist-review-model";
import type { ChecklistRow, ChecklistState } from "../../checklist-types";
import { BulkBar } from "./bulk-bar";
import { PlanOverview, type ReplanAction } from "./plan-overview";
import { RowFilters, ReviewTable } from "./review-table";

/** Overview, notices, lock notice and the Rows section. It owns no state: the selection of rows (for the bulk bar) is the page's. */
export function PlanTab({ idPrefix, state, rows, drafts, targetUrl, filter, onFilterChange, editable, lock, onUnlock, onDraftsChange, onOpenRow, selected, onSelectedChange, replan, apiUrl = "", map = false }: {
  /** For the pictures of elements; `map` says the checklist has a page map (rows show pictures, and unmatched rows need a fix). */
  apiUrl?: string;
  map?: boolean;
  idPrefix: string;
  state: ChecklistState;
  rows: ChecklistRow[];
  drafts: Drafts;
  targetUrl: string;
  filter: RowFilter;
  onFilterChange: (next: RowFilter) => void;
  editable: boolean;
  lock: PlanLock | null;
  onUnlock: () => void;
  onDraftsChange: (next: Drafts) => void;
  onOpenRow: (rowNo: number) => void;
  /** The ticked rows. They live in the page, so they survive a visit to the Results tab; the page clears them (filter change, save, discard). */
  selected: ReadonlySet<number>;
  onSelectedChange: (next: ReadonlySet<number>) => void;
  /** "Plan again with Claude"; null when this viewer or state is not offered it. */
  replan?: ReplanAction | null;
}) {
  const counts = planCounts(rows, drafts, map);
  const pages = pageOptions(rows);
  const shown = visibleRows(rows, drafts, filter, map);
  const shownNos = new Set(shown.map((row) => row.row_no));
  const inShown = new Set([...selected].filter((rowNo) => shownNos.has(rowNo)));
  const onClassChange: Parameters<typeof ReviewTable>[0]["onClassChange"] = (row, rowClass) => {
    const plan = planOf(row, drafts);
    if (plan) onDraftsChange(setDraft(drafts, row, withClass(plan, rowClass)));
  };
  /** The notes below invite a change only to someone who may make it: not a role that cannot edit, and not an approver who would give up approving. */
  const mayEdit = lock === null || (state !== "resolved" && lock.canUnlock);
  return <div className="space-y-4">
    <PlanOverview rows={rows} drafts={drafts} filter={filter} onFilterChange={onFilterChange} replan={replan} map={map} />
    {counts.analysisFailed > 0 && <Notice tone="warning" role="status">{planWords.unplanned(counts.analysisFailed)}</Notice>}
    {counts.manual > 0 && <Notice tone="neutral" role="status" data-testid="by-hand-note">{planWords.byHandNote(counts.manual, counts.byReason, mayEdit)}</Notice>}
    {(counts.noQuestion ?? 0) > 0 && <Notice tone="neutral" role="status" data-testid="no-question-note">{planWords.noQuestionNote(counts.noQuestion ?? 0)}</Notice>}
    {pages.length > 1 && <Notice tone="warning" role="status" data-testid="pages-note">{planWords.pagesNote(pages, targetUrl, mayEdit)}</Notice>}
    {lock && <Notice tone="neutral" role="status" data-testid="plan-lock">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p>{lock.text}</p>
        {lock.canUnlock && <Button type="button" variant="outline" size="sm" onClick={onUnlock}>{planWords.unlock}</Button>}
      </div>
    </Notice>}
    <Section title={planWords.rowsTitle} description={planWords.rowsHint(state)} aria-label={planWords.rowsTitle}>
      <RowFilters idPrefix={idPrefix} filter={filter} areas={areaOptions(rows)} pages={pages} reasons={counts.manual + (counts.noQuestion ?? 0) > 0 ? byHandReasonOptions(rows, drafts) : undefined} shown={shown.length} total={rows.length} onChange={onFilterChange} />
      {editable && <BulkBar idPrefix={idPrefix} rows={rows} shown={shown} drafts={drafts} selected={inShown} onSelectedChange={onSelectedChange} onDraftsChange={onDraftsChange} />}
      <ReviewTable apiUrl={apiUrl} map={map} rows={shown} drafts={drafts} editable={editable} onClassChange={onClassChange} onOpen={(row) => onOpenRow(row.row_no)} selected={inShown} onSelectedChange={onSelectedChange} />
    </Section>
  </div>;
}
