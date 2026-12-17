import { memo, type ReactNode } from "react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { sameRow } from "./data-table-rows";

export type DataColumn<T> = { key: string; header: string; render: (row: T) => ReactNode; className?: string; hideHeader?: boolean };

type BodyRowProps<T> = { row: T; columns: DataColumn<T>[]; stacked: boolean; deps?: readonly unknown[] };

// The comparator lives in `./data-table-rows` (pure, unit tested); see there for the rule.

function BodyRow<T extends { id: string }>({ row, columns, stacked }: BodyRowProps<T>) {
  const role = (name: string) => (stacked ? { role: name } : {});
  return <TableRow data-row-id={row.id} {...role("row")} className={cn(stacked && "max-sm:block max-sm:border-b max-sm:px-4 max-sm:py-3")}>{columns.map((column) => <TableCell key={column.key} data-label={column.header} {...role("cell")} className={cn("px-4 py-3", column.className, stacked && "max-sm:block max-sm:w-full max-sm:whitespace-normal max-sm:px-0 max-sm:py-1.5 max-sm:before:mb-0.5 max-sm:before:block max-sm:before:text-xs max-sm:before:text-muted-foreground max-sm:before:content-[attr(data-label)]", stacked && column.hideHeader && "max-sm:before:hidden")}>{column.render(row)}</TableCell>)}</TableRow>;
}

export { sameRow };

const MemoBodyRow = memo(BodyRow, sameRow) as typeof BodyRow;

/**
 * `stacked` (below 640 px): the heading row is visually hidden, every body row is a block and every cell is a labelled
 * line (the label is the column header, drawn from `data-label`). From 640 px up nothing changes. The explicit `role`
 * attributes keep the table semantics when `display: block` removes them.
 *
 * `rowDeps` (optional): what a row is drawn from besides the row object. With it, a change that touches one row draws
 * that row again instead of the whole table (see `sameRow`). Without it every row is drawn on every render, as before.
 */
export function DataTable<T extends { id: string }>({ columns, rows, empty, caption, className, tableClassName, stacked = false, rowDeps }: { columns: DataColumn<T>[]; rows: T[]; empty: ReactNode; caption?: string; className?: string; tableClassName?: string; stacked?: boolean; rowDeps?: (row: T) => readonly unknown[] }) {
  if (rows.length === 0) return <>{empty}</>;
  const role = (name: string) => (stacked ? { role: name } : {});
  return <div className={cn("overflow-hidden rounded-xl border bg-card shadow-xs", className)}>
    <Table {...role("table")} className={cn(stacked && "max-sm:block", tableClassName)}>
      {caption && <caption className="sr-only">{caption}</caption>}
      <TableHeader {...role("rowgroup")} className={cn("bg-muted/50", stacked && "max-sm:sr-only")}>
        <TableRow {...role("row")} className="hover:bg-transparent">{columns.map((column) => <TableHead key={column.key} scope="col" {...role("columnheader")} className={cn("h-10 px-4 text-xs font-medium uppercase tracking-wide text-muted-foreground", column.className)}>{column.hideHeader ? <span className="sr-only">{column.header}</span> : column.header}</TableHead>)}</TableRow>
      </TableHeader>
      <TableBody {...role("rowgroup")} className={cn(stacked && "max-sm:block")}>{rows.map((row) => <MemoBodyRow key={row.id} row={row} columns={columns} stacked={stacked} deps={rowDeps?.(row)} />)}</TableBody>
    </Table>
  </div>;
}
