"""Synthetic xlsx/zip builders for the checklist tests, standard library only.

`build_workbook` writes the cell kinds a real Excel file mixes (shared string, rich-text shared
string, inline string, stored formula result, number, self-closing styled cell, missing cell) and
merged ranges. `home_workbook` builds a Home-like sheet whose expected rows are computed by the
generator itself, never by the parser under test.
"""

import io
import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from auto_at.contracts.checklist import ChecklistRow, ColumnMap

MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
SHEET_REL = REL_NS + "/worksheet"
STYLE = 1


@dataclass(frozen=True)
class Inline:
    text: str


@dataclass(frozen=True)
class Rich:
    parts: tuple[str, ...]


@dataclass(frozen=True)
class Formula:
    formula: str
    cached: str  # the value Excel stored; the reader must return this and never evaluate


@dataclass(frozen=True)
class Number:
    value: str


class Empty:
    """A self-closing styled cell, as Excel writes for formatted blanks."""


EMPTY = Empty()
Cell = str | Inline | Rich | Formula | Number | Empty | None  # None: no `<c>` element at all


@dataclass
class Sheet:
    name: str
    rows: list[list[Cell]] = field(default_factory=list)  # rows[i] is sheet row i + 1
    merges: list[str] = field(default_factory=list)
    hidden: bool = False
    trailing_empty_rows: int = 0
    trailing_columns: int = 8


def col_letter(index: int) -> str:
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _text(value: str) -> str:
    return f'<t xml:space="preserve">{escape(value)}</t>'


def _cell_xml(ref: str, cell: Cell, shared: list[str] | None, rich: list[str]) -> str:
    attrs = f'r="{ref}" s="{STYLE}"'
    if cell is None:
        return ""
    if isinstance(cell, Empty):
        return f"<c {attrs}/>"
    if isinstance(cell, Number):
        return f"<c {attrs}><v>{cell.value}</v></c>"
    if isinstance(cell, Formula):
        return f'<c {attrs} t="str"><f>{escape(cell.formula)}</f><v>{escape(cell.cached)}</v></c>'
    if isinstance(cell, Inline):
        return f'<c {attrs} t="inlineStr"><is>{_text(cell.text)}</is></c>'
    if isinstance(cell, Rich):
        rich.append(
            "<si>" + "".join(f"<r><rPr><b/></rPr>{_text(part)}</r>" for part in cell.parts)
            + "<rPh sb=\"0\" eb=\"1\"><t>PHONETIC</t></rPh></si>"
        )
        return f'<c {attrs} t="s"><v>{{rich{len(rich) - 1}}}</v></c>'
    if shared is None:
        return f'<c {attrs} t="inlineStr"><is>{_text(cell)}</is></c>'
    if cell not in shared:
        shared.append(cell)
    return f'<c {attrs} t="s"><v>{shared.index(cell)}</v></c>'


def _sheet_xml(sheet: Sheet, shared: list[str] | None, rich: list[str]) -> str:
    rows = []
    for number, cells in enumerate(sheet.rows, start=1):
        body = "".join(
            _cell_xml(f"{col_letter(i)}{number}", cell, shared, rich)
            for i, cell in enumerate(cells)
        )
        rows.append(f'<row r="{number}" spans="1:{sheet.trailing_columns}">{body}</row>')
    first_empty = len(sheet.rows) + 1
    for number in range(first_empty, first_empty + sheet.trailing_empty_rows):
        body = "".join(
            f'<c r="{col_letter(i)}{number}" s="{STYLE}"/>' for i in range(sheet.trailing_columns)
        )
        rows.append(f'<row r="{number}" spans="1:{sheet.trailing_columns}">{body}</row>')
    merges = ""
    if sheet.merges:
        items = "".join(f'<mergeCell ref="{ref}"/>' for ref in sheet.merges)
        merges = f'<mergeCells count="{len(sheet.merges)}">{items}</mergeCells>'
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<worksheet xmlns="{MAIN_NS}" xmlns:r="{REL_NS}"><sheetData>{"".join(rows)}</sheetData>'
        f"{merges}</worksheet>"
    )


def build_workbook(
    sheets: list[Sheet], *, shared: bool = True, extra_entries: dict[str, bytes | str] | None = None
) -> bytes:
    """An xlsx with `sheets`; `shared=False` writes every plain string inline."""
    pool: list[str] | None = [] if shared else None
    rich: list[str] = []
    sheet_xml = [_sheet_xml(sheet, pool, rich) for sheet in sheets]
    entries: dict[str, bytes | str] = {}
    entries["[Content_Types].xml"] = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.spreadsheetml.sheet.main+xml"/></Types>'
    )
    entries["_rels/.rels"] = (
        f'<?xml version="1.0"?><Relationships xmlns="{PKG_REL_NS}"><Relationship Id="rId1" '
        f'Type="{REL_NS}/officeDocument" Target="xl/workbook.xml"/></Relationships>'
    )
    listing = "".join(
        f'<sheet name="{escape(sheet.name)}" sheetId="{i}"'
        f'{" state=\"hidden\"" if sheet.hidden else ""} r:id="rId{i}"/>'
        for i, sheet in enumerate(sheets, start=1)
    )
    entries["xl/workbook.xml"] = (
        f'<?xml version="1.0"?><workbook xmlns="{MAIN_NS}" xmlns:r="{REL_NS}">'
        f"<sheets>{listing}</sheets></workbook>"
    )
    rels = "".join(
        f'<Relationship Id="rId{i}" Type="{SHEET_REL}" Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    entries["xl/_rels/workbook.xml.rels"] = (
        f'<?xml version="1.0"?><Relationships xmlns="{PKG_REL_NS}">{rels}</Relationships>'
    )
    entries["xl/styles.xml"] = (
        f'<?xml version="1.0"?><styleSheet xmlns="{MAIN_NS}"><fonts count="1"><font/></fonts>'
        '<fills count="1"><fill/></fills><borders count="1"><border/></borders>'
        '<cellXfs count="2"><xf/><xf/></cellXfs></styleSheet>'
    )
    if pool is not None or rich:
        # Rich entries are interleaved with plain ones by index: resolve the placeholders.
        items = [f"<si>{_text(value)}</si>" for value in (pool or [])]
        resolved = {}
        for number, entry in enumerate(rich):
            resolved[f"{{rich{number}}}"] = str(len(items))
            items.append(entry)
        for i, xml in enumerate(sheet_xml):
            for placeholder, index in resolved.items():
                xml = xml.replace(placeholder, index)
            sheet_xml[i] = xml
        entries["xl/sharedStrings.xml"] = (
            f'<?xml version="1.0"?><sst xmlns="{MAIN_NS}" count="{len(items)}" '
            f'uniqueCount="{len(items)}">{"".join(items)}</sst>'
        )
    for i, xml in enumerate(sheet_xml, start=1):
        entries[f"xl/worksheets/sheet{i}.xml"] = xml
    entries.update(extra_entries or {})
    return zip_bytes(entries)


def zip_bytes(
    entries: dict[str, bytes | str], *, compression: int = zipfile.ZIP_DEFLATED
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buffer.getvalue()


# ---- the Home-like fixture ------------------------------------------------------------------

HOME_COLUMN_MAP = ColumnMap(
    header_row=1, page=0, area=1, item=2, content=3, label=4, result_desktop=5, result_mobile=6
)
HEADER = ["Trang", "Khu vực", "Item", "Nội dung", "Nhãn", "Desktop", "Mobile", "Ghi chú"]
FAIL_TEXT = "Không có/Sai"


@dataclass
class HomeFixture:
    data: bytes
    sheet: Sheet
    expected: list[ChecklistRow]
    receivers: list[int]  # row numbers whose content comes from a vertical merge
    outside_merge_blank: list[int]  # check rows with empty content that no merge covers


def home_workbook(
    *,
    check_rows: int = 196,
    content_groups: int = 7,
    group_size: int = 6,
    trailing_empty: int = 1000,
    name: str = "Home",
    shared: bool = True,
) -> HomeFixture:
    """`content_groups` vertical merges of `group_size` rows in the content column give
    `content_groups * (group_size - 1)` receiving rows (35 by default). A page merge spans every
    check row, an area merge every ten, and spacer rows (no verdict) separate the sections."""
    rows: list[list[Cell]] = [list(HEADER)]
    expected: list[ChecklistRow] = []
    merges: list[str] = []
    receivers: list[int] = []
    blank_outside: list[int] = []
    group_start: int | None = None
    area_start = page_start = None
    page_anchor = area_anchor = content_anchor = ""
    grouped = content_groups * group_size
    for index in range(check_rows):
        number = len(rows) + 1
        if index % 40 == 20:  # a spacer row: only a note, no verdict, must never be returned
            rows.append([None, None, None, None, None, None, None, f"ghi chú {number}"])
            number += 1
        if index == 0:
            page_start, page_anchor = number, "Trang chủ"
        if index % 10 == 0:
            if area_start is not None:
                merges.append(f"B{area_start}:B{number - 1}")
            area_start, area_anchor = number, f"Khu vực {index // 10}"
        if index < grouped and index % group_size == 0:
            group_start, content_anchor = number, f"Nội dung nhóm {index // group_size}"
        in_group = index < grouped and group_start is not None
        if in_group:
            content = content_anchor
            if number != group_start:
                receivers.append(number)
            if index % group_size == group_size - 1:
                merges.append(f"D{group_start}:D{number}")
        else:
            blank = index in (grouped, grouped + 1, grouped + 2)  # right after the last merge
            content = "" if blank else f"Nội dung {number}"
            if blank:
                blank_outside.append(number)
        desktop = "" if index % 50 == 49 else FAIL_TEXT
        mobile = "" if index % 10 == 9 and index % 50 != 49 else FAIL_TEXT  # never both empty
        item = f"Item {number}"
        label = f"Nhãn {number}"
        cells: list[Cell] = [
            page_anchor if number == page_start else None,
            area_anchor if number == area_start else None,
            Inline(item) if index % 7 == 0 else item,
            (content if number == group_start or not in_group else None) or None,
            Rich((label[:4], label[4:])) if index == 3 else label,
            desktop or EMPTY,
            mobile or None,
            Formula("A1&B1", f"cached {number}") if index % 13 == 0 else None,
        ]
        rows.append(cells)
        expected.append(
            ChecklistRow(
                row_no=number, page=page_anchor, area=area_anchor, item=item, content=content,
                label=label, orig_desktop=desktop, orig_mobile=mobile,
            )
        )
    last = len(rows)
    merges.append(f"A{page_start}:A{last}")
    merges.append(f"B{area_start}:B{last}")
    sheet = Sheet(name, rows, merges, trailing_empty_rows=trailing_empty)
    other = Sheet("Notes", [["only", "a", "second sheet"]], hidden=True)
    return HomeFixture(
        build_workbook([sheet, other], shared=shared), sheet, expected, receivers, blank_outside
    )
