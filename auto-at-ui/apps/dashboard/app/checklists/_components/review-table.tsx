"use client";
import { useLayoutEffect, useRef } from "react";
import { Checkbox } from "@/components/ui/checkbox";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { DataTable, type DataColumn } from "../../components/data-table";
import { EmptyState } from "../../components/states";
import { StatusBadge } from "../../components/status-badge";
import { rowCrops } from "../../checklist-scan-model";
import { attentionItems, bindingOf, bindWords, clip, humanize, manualReasonShort, noFilter, planOf, planSentence, planWords, rowClasses, rowClassLabels, rowResolveTag, type Drafts, type RowFilter } from "../../checklist-review-model";
import type { ChecklistRow, RowClass } from "../../checklist-types";
import { ElementCrop } from "./element-crop";

/** The page-result kinds already shown by the resolve tag; the other attention items get a badge of their own. */
const pageResultKinds: ReadonlySet<string> = new Set(["not_found", "several_found", "not_read", "missing_setting"]);

/** Long tags wrap inside their cell instead of running under the next column. */
const badgeWrap = "h-auto max-w-full shrink whitespace-normal rounded-md text-left normal-case [&>span:first-child]:shrink-0";

const isFiltered = (filter: RowFilter): boolean => filter.rowClass !== "all" || filter.page !== "" || filter.area !== "" || filter.reason !== "" || filter.attention || filter.search.trim() !== "";

/** Filters for the table. They only hide or reorder rows; they never change a plan. */
export function RowFilters({ filter, areas, shown, total, onChange, idPrefix, pages, reasons }: { filter: RowFilter; areas: string[]; shown: number; total: number; onChange: (next: RowFilter) => void; idPrefix: string; pages?: string[]; reasons?: { value: string; label: string }[] }) {
  return <div className="mb-3 flex flex-wrap items-end gap-x-4 gap-y-3" role="group" aria-label={planWords.filterGroup}>
    <div className="min-w-0 space-y-1.5 max-sm:w-full sm:w-56">
      <Label htmlFor={`${idPrefix}-search`} className="text-xs text-muted-foreground">{planWords.search}</Label>
      <Input id={`${idPrefix}-search`} type="search" className="h-8" placeholder={planWords.searchPlaceholder} value={filter.search} onChange={(event) => onChange({ ...filter, search: event.target.value })} />
    </div>
    <div className="space-y-1.5">
      <Label htmlFor={`${idPrefix}-class`} className="text-xs text-muted-foreground">{planWords.how}</Label>
      <NativeSelect id={`${idPrefix}-class`} size="sm" value={filter.rowClass} onChange={(event) => onChange({ ...filter, rowClass: event.target.value as RowFilter["rowClass"] })}>
        <NativeSelectOption value="all">{planWords.anyWay}</NativeSelectOption>
        {rowClasses.map((value) => <NativeSelectOption key={value} value={value}>{rowClassLabels[value]}</NativeSelectOption>)}
      </NativeSelect>
    </div>
    {pages && pages.length > 1 && <div className="space-y-1.5">
      <Label htmlFor={`${idPrefix}-page`} className="text-xs text-muted-foreground">{planWords.page}</Label>
      <NativeSelect id={`${idPrefix}-page`} size="sm" value={filter.page} onChange={(event) => onChange({ ...filter, page: event.target.value })}>
        <NativeSelectOption value="">{planWords.allPages}</NativeSelectOption>
        {pages.map((page) => <NativeSelectOption key={page} value={page}>{clip(page, 40)}</NativeSelectOption>)}
      </NativeSelect>
    </div>}
    <div className="space-y-1.5">
      <Label htmlFor={`${idPrefix}-area`} className="text-xs text-muted-foreground">{planWords.area}</Label>
      <NativeSelect id={`${idPrefix}-area`} size="sm" value={filter.area} onChange={(event) => onChange({ ...filter, area: event.target.value })}>
        <NativeSelectOption value="">{planWords.allAreas}</NativeSelectOption>
        {areas.map((area) => <NativeSelectOption key={area} value={area}>{clip(area, 40)}</NativeSelectOption>)}
      </NativeSelect>
    </div>
    {reasons && reasons.length > 0 && <div className="min-w-0 space-y-1.5">
      <Label htmlFor={`${idPrefix}-reason`} className="text-xs text-muted-foreground">{planWords.why}</Label>
      <NativeSelect id={`${idPrefix}-reason`} size="sm" className="max-w-full" value={filter.reason} onChange={(event) => onChange({ ...filter, reason: event.target.value })}>
        <NativeSelectOption value="">{planWords.anyReason}</NativeSelectOption>
        {filter.reason !== "" && !reasons.some((reason) => reason.value === filter.reason) && <NativeSelectOption value={filter.reason}>{`${manualReasonShort[filter.reason] ?? humanize(filter.reason)} (0)`}</NativeSelectOption>}
        {reasons.map((reason) => <NativeSelectOption key={reason.value} value={reason.value}>{reason.label}</NativeSelectOption>)}
      </NativeSelect>
    </div>}
    <div className="flex h-8 items-center gap-2">
      <Checkbox id={`${idPrefix}-attention`} checked={filter.attention} onCheckedChange={(checked) => onChange({ ...filter, attention: checked === true })} />
      <Label htmlFor={`${idPrefix}-attention`} className="text-sm font-normal">{planWords.attention}</Label>
    </div>
    <div className="space-y-1.5">
      <Label htmlFor={`${idPrefix}-order`} className="text-xs text-muted-foreground">{planWords.order}</Label>
      <NativeSelect id={`${idPrefix}-order`} size="sm" value={filter.order} onChange={(event) => onChange({ ...filter, order: event.target.value as RowFilter["order"] })}>
        <NativeSelectOption value="attention">{planWords.orderAttention}</NativeSelectOption>
        <NativeSelectOption value="file">{planWords.orderFile}</NativeSelectOption>
      </NativeSelect>
    </div>
    <p className="pb-1.5 text-xs text-muted-foreground" aria-live="polite" data-testid="rows-shown">{planWords.shown(shown, total)}</p>
    {isFiltered(filter) && <Button type="button" variant="ghost" size="sm" onClick={() => onChange({ ...noFilter, order: filter.order })}>{planWords.clear}</Button>}
  </div>;
}

/**
 * The plan of every row. The class select answers at once from local state; nothing is sent until the page saves.
 * Page text (`item`, `content`) is rendered as text. Rows come in the order given: the table never sorts.
 */
export function ReviewTable({ rows, drafts, editable, onClassChange, onOpen, selected, onSelectedChange, apiUrl = "", map = false }: {
  /** The API address the pictures of elements are served from (see `cropUrl`). */
  apiUrl?: string;
  /** The checklist has a page map: rows show their pictures, and a row that names no element of it needs a fix. */
  map?: boolean;
  rows: ChecklistRow[];
  drafts: Drafts;
  editable: boolean;
  onClassChange: (row: ChecklistRow, rowClass: RowClass) => void;
  onOpen: (row: ChecklistRow) => void;
  selected?: ReadonlySet<number>;
  onSelectedChange?: (next: Set<number>) => void;
}) {
  const selectable = editable && selected !== undefined && onSelectedChange !== undefined;
  // Rows are drawn again only when their own data changes (`rowDeps` below), so a handler inside a row may be older
  // than the last render. Handlers therefore read what the parent passed last, never what they captured.
  const live = useRef({ selected, onSelectedChange, onClassChange, onOpen });
  useLayoutEffect(() => { live.current = { selected, onSelectedChange, onClassChange, onOpen }; });
  const toggle = (rowNo: number, on: boolean) => {
    const { selected: current, onSelectedChange: change } = live.current;
    if (!current || !change) return;
    const next = new Set(current);
    if (on) next.add(rowNo);
    else next.delete(rowNo);
    change(next);
  };
  const columns: DataColumn<ChecklistRow>[] = [];
  if (selectable) {
    columns.push({ key: "select", header: planWords.columns.select, hideHeader: true, className: "w-10", render: (row) => <Checkbox checked={selected.has(row.row_no)} aria-label={planWords.selectRow(row.row_no)} onCheckedChange={(checked) => toggle(row.row_no, checked === true)} /> });
  }
  columns.push(
    { key: "no", header: planWords.columns.row, className: "w-14 tabular-nums", render: (row) => row.row_no },
    { key: "item", header: planWords.columns.item, className: map ? "sm:w-[14%]" : "sm:w-[18%]", render: (row) => <div className="min-w-0">
      <p className="truncate font-medium" title={row.item}>{row.item || planWords.noItem}</p>
      <p className="truncate text-xs text-muted-foreground" title={`${row.page} / ${row.area}`}>{[row.page, row.area].filter(Boolean).join(" / ")}</p>
    </div> },
    { key: "content", header: planWords.columns.content, className: "", render: (row) => <span className="line-clamp-3 whitespace-normal text-sm max-sm:line-clamp-none" title={row.content}>{row.content}</span> },
    { key: "how", header: planWords.columns.how, className: "sm:w-52", render: (row) => {
      const plan = planOf(row, drafts);
      if (!plan) return <span className="text-muted-foreground">{planWords.notPlanned}</span>;
      const edited = drafts[row.row_no] !== undefined;
      return <div className="min-w-0 space-y-1 whitespace-normal">
        {editable
          ? <div className="flex flex-col items-stretch gap-1.5">
            <NativeSelect size="sm" wrapperClassName="w-full" aria-label={planWords.howRow(row.row_no)} value={plan.row_class} onChange={(event) => live.current.onClassChange(row, event.target.value as RowClass)}>
              {rowClasses.map((value) => <NativeSelectOption key={value} value={value}>{rowClassLabels[value]}</NativeSelectOption>)}
            </NativeSelect>
            {edited && <span className="self-start" data-testid={`row-unsaved-${row.row_no}`}><StatusBadge status="not saved" tone="warning" className="normal-case">{planWords.notSaved}</StatusBadge></span>}
          </div>
          : <span>{rowClassLabels[plan.row_class]}</span>}
        <p className="line-clamp-4 text-xs text-muted-foreground max-sm:line-clamp-none" title={planSentence(plan)} data-testid={`row-sentence-${row.row_no}`}>{planSentence(plan)}</p>
      </div>;
    } },
    { key: "page", header: planWords.columns.onPage, className: map ? "sm:w-72" : "sm:w-40", render: (row) => {
      const plan = planOf(row, drafts);
      const tag = rowResolveTag(row, plan);
      // The pictures belong to the saved plan: a draft that changes the element makes them stale until it is saved.
      const crops = map && drafts[row.row_no] === undefined ? rowCrops(row) : null;
      const items = attentionItems(row, plan, map).filter((item) => !pageResultKinds.has(item.kind));
      return <div className="min-w-0 space-y-1.5 whitespace-normal">
        <div className="flex min-w-0 flex-wrap gap-1">
          {tag && <StatusBadge status={tag.label} tone={tag.tone} className={badgeWrap}>{tag.label}</StatusBadge>}
          {map && bindingOf(row) === "by_hand" && <StatusBadge status={bindWords.byHand} tone="muted" className={badgeWrap}>{bindWords.byHand}</StatusBadge>}
          {items.map((item) => <StatusBadge key={item.kind} status={item.text} tone={item.level === "fix" ? "warning" : "neutral"} className={badgeWrap}>{item.text}</StatusBadge>)}
        </div>
        {crops && <div className="flex flex-wrap gap-2" data-testid={`crops-${row.row_no}`}>
          {crops.cells.map((cell) => <ElementCrop key={cell.view} apiUrl={apiUrl} crop={cell.crop} role={crops.role} name={crops.name} view={cell.view} rowNo={row.row_no} size="table" note={cell.note} />)}
        </div>}
      </div>;
    } },
    { key: "open", header: planWords.columns.details, className: "sm:sticky sm:right-0 sm:w-20 sm:bg-card", render: (row) => <Button type="button" variant="outline" size="sm" aria-label={planWords.openRow(row.row_no)} onClick={() => live.current.onOpen(row)}>{planWords.open}</Button> },
  );
  return <DataTable
    stacked
    tableClassName="sm:table-fixed"
    caption={planWords.caption}
    columns={columns}
    rows={rows}
    rowDeps={(row) => [drafts[row.row_no], editable, selectable, selectable && selected.has(row.row_no), map, apiUrl]}
    empty={<EmptyState title={planWords.emptyTitle}>{planWords.emptyText}</EmptyState>}
  />;
}
