"use client";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { DataTable, type DataColumn } from "../../components/data-table";
import { Section } from "../../components/section";
import { planWords } from "../../checklist-review-model";
import type { ChecklistRow } from "../../checklist-types";

const previewRows = 10;

/** The rows as read from the file, before there is a plan: first 10, one button shows all. Nothing is edited here. Page text is shown as text. */
export function FilePreview({ state, rows }: { state: "parsed" | "analyzing"; rows: ChecklistRow[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? rows : rows.slice(0, previewRows);
  const columns: DataColumn<ChecklistRow>[] = [
    { key: "no", header: planWords.previewColumns.row, className: "w-14 tabular-nums", render: (row) => row.row_no },
    { key: "place", header: planWords.previewColumns.place, className: "min-w-32", render: (row) => <span className="block max-w-48 truncate max-sm:max-w-none" title={`${row.page} / ${row.area}`}>{[row.page, row.area].filter(Boolean).join(" / ") || "-"}</span> },
    { key: "item", header: planWords.previewColumns.item, className: "min-w-40", render: (row) => <span className="block max-w-56 truncate font-medium max-sm:max-w-none" title={row.item}>{row.item || planWords.noItem}</span> },
    { key: "content", header: planWords.previewColumns.content, className: "min-w-48", render: (row) => <span className="line-clamp-2 max-w-80 whitespace-normal text-sm max-sm:max-w-none" title={row.content}>{row.content}</span> },
    { key: "label", header: planWords.previewColumns.label, className: "min-w-40", render: (row) => <span className="line-clamp-2 max-w-64 whitespace-normal text-sm max-sm:max-w-none" title={row.label}>{row.label}</span> },
  ];
  return <Section title={planWords.previewTitle} description={planWords.previewHint(state, rows.length)} aria-label={planWords.previewLabel}>
    <div className="space-y-3">
      <DataTable stacked caption={planWords.previewTitle} columns={columns} rows={shown} empty={null} />
      {rows.length > previewRows && <Button type="button" variant="outline" size="sm" onClick={() => setAll((value) => !value)}>{all ? planWords.showFewer : planWords.showAll(rows.length)}</Button>}
    </div>
  </Section>;
}
