"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import { DataTable, type DataColumn } from "../../components/data-table";
import { EmptyState } from "../../components/states";
import { StatusBadge } from "../../components/status-badge";
import { agentHref, agentNote, cellNote, clip, hasScreenshot, resultLabels, resultStatuses, resultWords, runHref, viewports, type MatrixRow, type ResultCounts, type ResultFilter } from "../../checklist-review-model";
import type { ResultCell, Viewport } from "../../checklist-types";
import { artifactDownloadUrl } from "../../api-client";
import { ImageButton } from "./screenshot-dialog";

const linkClass = "text-primary underline-offset-4 hover:underline";

function ResultCellView({ apiUrl, cell, rowNo, viewport, scanned }: { apiUrl: string; cell: ResultCell | undefined; rowNo: number; viewport: Viewport; scanned: boolean }) {
  if (!cell) return <span className="text-muted-foreground">-</span>;
  const { label, hint, tone } = resultLabels[cell.status];
  const note = cellNote(cell, scanned);
  const advice = cell.status === "agent_advisory" ? agentNote(cell) : null;
  const run = runHref(cell);
  const agent = agentHref(cell);
  return <div className="min-w-28 max-w-56 space-y-1.5 whitespace-normal" data-status={cell.status}>
    <StatusBadge status={cell.status} tone={tone} className="normal-case"><span title={hint}>{label}</span></StatusBadge>
    {cell.status === "agent_advisory" && <p className="text-xs text-muted-foreground">{resultWords.advisory}</p>}
    {advice && <p className="break-words text-xs text-muted-foreground">{advice}</p>}
    {note && <p className="break-words text-xs text-muted-foreground">{note}</p>}
    {hasScreenshot(cell) && <ImageButton src={artifactDownloadUrl(apiUrl, cell.run_id, cell.artifact_id)} alt={resultWords.screenshotAlt(rowNo, viewport)} enlargeLabel={resultWords.enlarge(rowNo, viewport)} largeAlt={resultWords.largeAlt(rowNo, viewport)} title={resultWords.shotTitle(rowNo, viewport, label)} note={note} />}
    <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs">
      {run && <Link className={linkClass} href={run} aria-label={resultWords.runDetailsName(rowNo, viewport)}>{resultWords.runDetails}</Link>}
      {agent && <Link className={linkClass} href={agent} aria-label={resultWords.agentLinkName(rowNo)}>{resultWords.agentLink}</Link>}
    </div>
  </div>;
}

const pressedClass = "rounded-full outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 aria-pressed:ring-2 aria-pressed:ring-foreground/60";

/**
 * The counts per status; each is a word and a number so no meaning rests on colour. With `filter` and `onFilterChange` each
 * is a toggle that filters (pressing the active one goes back to all rows); without them they are plain badges.
 */
export function ResultSummary({ counts, problemRows, filter, onFilterChange }: { counts: ResultCounts; problemRows?: number; filter?: ResultFilter; onFilterChange?: (next: ResultFilter) => void }) {
  const toggle = (next: ResultFilter, badge: ReactNode) => onFilterChange
    ? <button type="button" aria-pressed={filter === next} className={pressedClass} onClick={() => onFilterChange(filter === next ? "all" : next)}>{badge}</button>
    : badge;
  return <ul className="flex flex-wrap gap-2" aria-label={resultWords.countsLabel}>
    {problemRows !== undefined && problemRows > 0 && <li>
      {toggle("problems", <StatusBadge status="fail" tone="danger" className="normal-case">{resultWords.count(resultWords.problems, problemRows)}</StatusBadge>)}
    </li>}
    {resultStatuses.filter((status) => counts[status] > 0).map((status) => <li key={status}>
      {toggle(status, <StatusBadge status={status} tone={resultLabels[status].tone} className="normal-case">{resultWords.count(resultLabels[status].label, counts[status])}</StatusBadge>)}
    </li>)}
  </ul>;
}

/** Rows by viewport. Row text and run messages come from the file and the page and are rendered as text. */
export function ResultMatrix({ apiUrl, rows, planCurrent = true, onOpenRow }: { apiUrl: string; rows: MatrixRow[]; planCurrent?: boolean; onOpenRow?: (rowNo: number) => void }) {
  const top = "[&:is(td)]:align-top";
  const columns: DataColumn<MatrixRow>[] = [
    { key: "no", header: resultWords.columns.row, className: `w-14 tabular-nums ${top}`, render: (row) => row.row_no },
    { key: "item", header: resultWords.columns.item, className: `min-w-40 ${top}`, render: (row) => <div className="max-w-56 min-w-0 whitespace-normal space-y-1">
      <p className="truncate font-medium" title={row.item}>{row.item || resultWords.noItem}</p>
      <p className="line-clamp-2 text-xs text-muted-foreground" title={row.content}>{clip(row.content)}</p>
      {planCurrent && row.sentence && <p className="break-words text-xs text-muted-foreground">{resultWords.checked(row.sentence)}</p>}
      {onOpenRow && <button type="button" className={`text-xs ${linkClass}`} aria-label={resultWords.seePlanName(row.row_no)} onClick={() => onOpenRow(row.row_no)}>{resultWords.seePlan}</button>}
    </div> },
    ...viewports.map((viewport): DataColumn<MatrixRow> => ({ key: viewport, header: resultWords.columns[viewport], className: top, render: (row) => <ResultCellView apiUrl={apiUrl} cell={row.cells[viewport]} rowNo={row.row_no} viewport={viewport} scanned={row.scanned === true} /> })),
  ];
  return <DataTable
    stacked
    caption={resultWords.caption}
    columns={columns}
    rows={rows}
    empty={<EmptyState title={resultWords.noRowsTitle}>{resultWords.noRowsText}</EmptyState>}
  />;
}
