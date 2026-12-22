"""Pure checklist rules: turning a raw sheet into check rows, the state machine, the plan hash."""

import hashlib
import json
import unicodedata
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from auto_at.contracts.checklist import (
    MERGE_FILL_ROLES,
    ChecklistRow,
    ChecklistState,
    ColumnMap,
    ColumnRole,
)


class ChecklistRejected(ValueError):
    """Input that can never become a checklist; `reason` is a stable machine-readable code."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ChecklistTooLarge(ChecklistRejected):
    """The payload exceeds the configured size cap (HTTP 413 rather than 422)."""

    def __init__(self) -> None:
        super().__init__("too_large")


class ChecklistConflict(Exception):
    """A state conflict; `code` is stable, `detail` carries only ids the caller may already know."""

    def __init__(self, code: str, **detail: str) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


class InvalidTransition(ChecklistConflict):
    def __init__(self, current: ChecklistState, target: ChecklistState) -> None:
        super().__init__("invalid_transition", current=current.value, target=target.value)


# (first row, first column, last row, last column); rows are 1-based, columns 0-based.
Merge = tuple[int, int, int, int]


@dataclass(frozen=True)
class RawSheet:
    """The stored text of one sheet: `cells[row][column]`, only non-empty cells present."""

    name: str
    hidden: bool
    cells: dict[int, dict[int, str]]
    merges: list[Merge] = field(default_factory=list)

    @property
    def width(self) -> int:
        return max((max(columns) + 1 for columns in self.cells.values() if columns), default=0)

    def first_row(self) -> int | None:
        return min((row for row, columns in self.cells.items() if columns), default=None)


def normalize_text(value: str) -> str:
    return unicodedata.normalize("NFC", value).replace("\r\n", "\n").replace("\r", "\n").strip()


def build_rows(sheet: RawSheet, column_map: ColumnMap, *, max_rows: int) -> list[ChecklistRow]:
    """Check rows of `sheet`: those below the header that carry a desktop or mobile verdict cell.

    Merged ranges fill only the rows that are kept and only the roles in `MERGE_FILL_ROLES`;
    an empty cell outside any merged range stays empty.
    """
    columns = column_map.columns()
    if any(index >= sheet.width for index in columns.values()):
        raise ChecklistRejected("column_out_of_range")
    desktop, mobile = columns[ColumnRole.RESULT_DESKTOP], columns[ColumnRole.RESULT_MOBILE]
    kept = sorted(
        row
        for row, cells in sheet.cells.items()
        if row > column_map.header_row
        and (normalize_text(cells.get(desktop, "")) or normalize_text(cells.get(mobile, "")))
    )
    if not kept:
        raise ChecklistRejected("no_check_rows")
    if len(kept) > max_rows:
        raise ChecklistRejected("too_many_rows")
    filled = _merged_values(sheet, kept, [columns[r] for r in MERGE_FILL_ROLES if r in columns])
    rows = []
    for row_no in kept:
        own = sheet.cells[row_no]
        text = {
            role: normalize_text(filled.get((row_no, index), own.get(index, "")))
            for role, index in columns.items()
        }
        rows.append(
            ChecklistRow(
                row_no=row_no,
                page=text.get(ColumnRole.PAGE, ""),
                area=text.get(ColumnRole.AREA, ""),
                item=text[ColumnRole.ITEM],
                content=text[ColumnRole.CONTENT],
                label=text.get(ColumnRole.LABEL, ""),
                orig_desktop=text[ColumnRole.RESULT_DESKTOP],
                orig_mobile=text[ColumnRole.RESULT_MOBILE],
            )
        )
    return rows


def _merged_values(
    sheet: RawSheet, kept: list[int], fill_columns: list[int]
) -> dict[tuple[int, int], str]:
    """Anchor value for every (kept row, column) that lies inside a merged range, but not at its
    top-left cell. Work is bounded by the kept rows, never by the size of a merged range."""
    values: dict[tuple[int, int], str] = {}
    for first_row, first_col, last_row, last_col in sheet.merges:
        columns = [c for c in fill_columns if first_col <= c <= last_col]
        if not columns:
            continue
        anchor = sheet.cells.get(first_row, {}).get(first_col, "")
        for row in kept[bisect_left(kept, first_row) : bisect_right(kept, last_row)]:
            for column in columns:
                if (row, column) != (first_row, first_col):
                    values[(row, column)] = anchor
    return values


_TRANSITIONS: dict[ChecklistState, frozenset[ChecklistState]] = {
    ChecklistState.PARSED: frozenset({ChecklistState.ANALYZING}),
    ChecklistState.ANALYZING: frozenset({ChecklistState.ANALYZED, ChecklistState.PARSED}),
    # Planning again (`-> ANALYZING`) is allowed from every state that has a plan, except `running`.
    ChecklistState.ANALYZED: frozenset({ChecklistState.RESOLVED, ChecklistState.ANALYZING}),
    ChecklistState.RESOLVED: frozenset(
        {ChecklistState.APPROVED, ChecklistState.ANALYZED, ChecklistState.ANALYZING}
    ),
    ChecklistState.APPROVED: frozenset(
        {ChecklistState.RUNNING, ChecklistState.ANALYZED, ChecklistState.ANALYZING}
    ),
    ChecklistState.RUNNING: frozenset({ChecklistState.DONE}),
    ChecklistState.DONE: frozenset(
        {ChecklistState.RUNNING, ChecklistState.ANALYZED, ChecklistState.ANALYZING}
    ),
}


def can_transition(current: ChecklistState, target: ChecklistState) -> bool:
    return target in _TRANSITIONS[current]


def transition(current: ChecklistState, target: ChecklistState) -> ChecklistState:
    """Edges of the plan's state machine; editing rows while `running` has no edge (409)."""
    if not can_transition(current, target):
        raise InvalidTransition(current, target)
    return target


def plan_hash(
    plans: Iterable[Mapping[str, object]], target_url: str, column_map: Mapping[str, object]
) -> str:
    """sha256 over the canonical JSON of every row plan (ordered by `row_no`), the target URL and
    the column map. Anything that changes what would be run changes the hash."""
    ordered = sorted(plans, key=lambda plan: int(str(plan["row_no"])))
    document = {"plans": ordered, "target_url": target_url, "column_map": dict(column_map)}
    canonical = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
