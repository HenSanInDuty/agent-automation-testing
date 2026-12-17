/** Pure part of DataTable (no React, no aliases) so the comparator can be unit tested under `node --experimental-strip-types`. */
export type DataColumnShape<T> = { key: string; header: string; render: (row: T) => unknown; className?: string; hideHeader?: boolean };

export type BodyRowProps<T> = { row: T; columns: DataColumnShape<T>[]; stacked: boolean; deps?: readonly unknown[] };

/**
 * A row is skipped only when the caller named its `deps` (through `rowDeps`) and neither the row, the layout, the
 * column set nor one of the deps changed. The `render` closures are new on every render and are deliberately not
 * compared, so a caller that passes `rowDeps` must list everything those closures read, and its event handlers
 * must not depend on values captured when the row was drawn.
 */
export function sameRow<T>(before: BodyRowProps<T>, after: BodyRowProps<T>): boolean {
  const was = before.deps;
  const now = after.deps;
  if (!was || !now) return false;
  if (before.row !== after.row || before.stacked !== after.stacked) return false;
  if (was.length !== now.length || before.columns.length !== after.columns.length) return false;
  if (!was.every((value, index) => Object.is(value, now[index]))) return false;
  return before.columns.every((column, index) => {
    const next = after.columns[index];
    return column.key === next.key && column.header === next.header && column.className === next.className && column.hideHeader === next.hideHeader;
  });
}
