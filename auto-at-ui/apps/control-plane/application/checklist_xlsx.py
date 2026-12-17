"""Read an uploaded xlsx or csv checklist with the standard library only.

This sits in ``application/`` rather than ``infrastructure/`` because it is a pure function of
bytes: it opens no file, calls no service and imports no client, so it needs no adapter. The
uploaded bytes are untrusted. A file is rejected (``ChecklistRejected`` with a stable ``reason``)
before any of it is interpreted when it is too big, not a zip or csv, macro-enabled, linked to
external workbooks, a likely zip bomb, or contains an XML ``DOCTYPE`` / ``ENTITY`` declaration in
any entry and any encoding. Formulas are never evaluated: the value Excel last stored is read.
"""

import csv
import io
import posixpath
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass
from typing import Protocol

from config import Settings
from domain.checklist import ChecklistRejected, ChecklistTooLarge, RawSheet, normalize_text

CSV_SHEET_NAME = "csv"
_ZIP_MAGIC = b"PK\x03\x04"
_PREVIEW_CELL_CHARS = 200
_MAX_COLUMN = 16_383
_MAX_ROW = 1_048_576
# What makes XML dangerous to a parser is a declaration, so every XML-like entry is searched for it
# as raw bytes in each encoding a parser would accept. A false positive is not a concern.
_FORBIDDEN_MARKUP = tuple(
    marker.encode(encoding)
    for marker in ("<!DOCTYPE", "<!ENTITY")
    for encoding in ("utf-8", "utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be")
)
_XML_SUFFIXES = (".xml", ".rels", ".vml")


@dataclass(frozen=True)
class ReadLimits:
    max_bytes: int
    max_entries: int
    max_uncompressed_bytes: int
    max_ratio: int

    @classmethod
    def from_settings(cls, settings: Settings) -> "ReadLimits":
        return cls(
            max_bytes=settings.checklist_upload_max_bytes,
            max_entries=settings.checklist_zip_max_entries,
            max_uncompressed_bytes=settings.checklist_zip_max_uncompressed_bytes,
            max_ratio=settings.checklist_zip_max_ratio,
        )


@dataclass(frozen=True)
class SheetPreview:
    name: str
    hidden: bool
    header_row: int | None
    header: list[str]
    row_count: int  # non-empty rows below the header row


class ChecklistSource(Protocol):
    def previews(self) -> list[SheetPreview]: ...

    def read_sheet(self, name: str) -> RawSheet: ...


def open_source(
    data: bytes, filename: str, content_type: str | None, limits: ReadLimits
) -> ChecklistSource:
    """Validate `data` and return a reader for it; raises ``ChecklistRejected`` otherwise."""
    if len(data) > limits.max_bytes:
        raise ChecklistTooLarge
    suffix = posixpath.splitext(filename.replace("\\", "/").lower())[1]
    if suffix == ".xlsm" or "macroenabled" in (content_type or "").lower():
        raise ChecklistRejected("macro_workbook")
    if data.startswith(_ZIP_MAGIC):
        return XlsxSource(data, limits)
    if suffix == ".csv":
        return CsvSource(data)
    raise ChecklistRejected("not_zip_or_csv")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _column_index(letters: str) -> int:
    index = 0
    for letter in letters:
        index = index * 26 + (ord(letter) - 64)
    return index - 1


def _split_ref(ref: str) -> tuple[int, int] | None:
    """`"F12"` -> (row 12, column 5); None for anything that is not a plain cell reference."""
    letters = ref.rstrip("0123456789")
    digits = ref[len(letters) :]
    if not (letters.isascii() and letters.isalpha() and len(letters) <= 3 and digits.isdigit()):
        return None
    row, column = int(digits), _column_index(letters.upper())
    if not (1 <= row <= _MAX_ROW and 0 <= column <= _MAX_COLUMN):
        return None
    return row, column


def _preview(sheet: RawSheet) -> SheetPreview:
    first = sheet.first_row()
    if first is None:
        return SheetPreview(sheet.name, sheet.hidden, None, [], 0)
    header = [
        normalize_text(sheet.cells[first].get(column, ""))[:_PREVIEW_CELL_CHARS]
        for column in range(sheet.width)
    ]
    below = sum(1 for row, cells in sheet.cells.items() if row > first and cells)
    return SheetPreview(sheet.name, sheet.hidden, first, header, below)


class CsvSource:
    def __init__(self, data: bytes) -> None:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ChecklistRejected("csv_not_utf8") from error
        if "\x00" in text:
            raise ChecklistRejected("csv_malformed")
        cells: dict[int, dict[int, str]] = {}
        try:
            for row_no, record in enumerate(csv.reader(io.StringIO(text, newline="")), start=1):
                values = {i: value for i, value in enumerate(record) if value.strip()}
                if values:
                    cells[row_no] = values
        except csv.Error as error:
            raise ChecklistRejected("csv_malformed") from error
        self._sheet = RawSheet(CSV_SHEET_NAME, False, cells)

    def previews(self) -> list[SheetPreview]:
        return [_preview(self._sheet)]

    def read_sheet(self, name: str) -> RawSheet:
        if name != CSV_SHEET_NAME:
            raise ChecklistRejected("sheet_not_found")
        return self._sheet


class XlsxSource:
    def __init__(self, data: bytes, limits: ReadLimits) -> None:
        self._limits = limits
        try:
            self._zip = zipfile.ZipFile(io.BytesIO(data))
        except (zipfile.BadZipFile, ValueError, OverflowError) as error:
            raise ChecklistRejected("zip_corrupt") from error
        self._entries = self._check_entries(self._zip.infolist())
        self._sheets: dict[str, tuple[str, bool]] = {}
        self._shared: list[str] | None = None
        self._scan_xml()
        self._load_workbook()

    # -- safety checks, all before any content is interpreted ---------------------------------

    def _check_entries(self, infos: list[zipfile.ZipInfo]) -> dict[str, zipfile.ZipInfo]:
        limits = self._limits
        if len(infos) > limits.max_entries:
            raise ChecklistRejected("zip_too_many_entries")
        if sum(info.file_size for info in infos) > limits.max_uncompressed_bytes:
            raise ChecklistRejected("zip_too_large_uncompressed")
        entries: dict[str, zipfile.ZipInfo] = {}
        for info in infos:
            name = info.filename.lower()
            if name.endswith("vbaproject.bin"):
                raise ChecklistRejected("macro_workbook")
            if name.startswith("xl/externallinks/"):
                raise ChecklistRejected("external_links")
            if info.flag_bits & 0x1:
                raise ChecklistRejected("zip_encrypted")
            if info.file_size > max(info.compress_size, 1) * limits.max_ratio:
                raise ChecklistRejected("zip_bomb_ratio")
            if info.filename in entries:
                raise ChecklistRejected("zip_duplicate_entry")
            entries[info.filename] = info
        return entries

    def _read(self, info: zipfile.ZipInfo) -> bytes:
        """Read one entry, never more than the cap, whatever its header claims."""
        cap = self._limits.max_uncompressed_bytes
        try:
            with self._zip.open(info) as handle:
                data = handle.read(cap + 1)
        except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError) as e:
            raise ChecklistRejected("zip_corrupt") from e
        if len(data) > cap:
            raise ChecklistRejected("zip_too_large_uncompressed")
        return data

    def _scan_xml(self) -> None:
        for name, info in self._entries.items():
            if not name.lower().endswith(_XML_SUFFIXES):
                continue
            data = self._read(info)
            if any(marker in data for marker in _FORBIDDEN_MARKUP):
                raise ChecklistRejected("xml_doctype")
            if name == "[Content_Types].xml" and b"macroEnabled" in data:
                raise ChecklistRejected("macro_workbook")

    # -- workbook structure ----------------------------------------------------------------------

    def _xml(self, name: str) -> ET.Element:
        info = self._entries.get(name)
        if info is None:
            raise ChecklistRejected("not_a_workbook")
        try:
            return ET.fromstring(self._read(info))
        except ET.ParseError as error:
            raise ChecklistRejected("xml_malformed") from error

    def _load_workbook(self) -> None:
        workbook = self._xml("xl/workbook.xml")
        rels = self._xml("xl/_rels/workbook.xml.rels")
        targets = {
            rel.get("Id"): rel.get("Target", "")
            for rel in rels.iter()
            if _local(rel.tag) == "Relationship" and (rel.get("Type") or "").endswith("/worksheet")
        }
        for element in workbook.iter():
            if _local(element.tag) != "sheet":
                continue
            rel_id = next((v for k, v in element.attrib.items() if _local(k) == "id"), None)
            target = targets.get(rel_id)
            name = element.get("name")
            if name is None or target is None:
                continue
            path = (
                target.lstrip("/")
                if target.startswith("/")
                else posixpath.normpath(posixpath.join("xl", target))
            )
            if path in self._entries:
                hidden = element.get("state", "visible") in {"hidden", "veryHidden"}
                self._sheets.setdefault(name, (path, hidden))
        if not self._sheets:
            raise ChecklistRejected("not_a_workbook")

    def _shared_strings(self) -> list[str]:
        if self._shared is None:
            self._shared = []
            info = self._entries.get("xl/sharedStrings.xml")
            if info is not None:
                try:
                    for _, element in ET.iterparse(io.BytesIO(self._read(info)), events=("end",)):
                        if _local(element.tag) == "si":
                            self._shared.append(_rich_text(element))
                            element.clear()
                except ET.ParseError as error:
                    raise ChecklistRejected("xml_malformed") from error
        return self._shared

    # -- public --------------------------------------------------------------------------------

    def previews(self) -> list[SheetPreview]:
        return [_preview(self.read_sheet(name)) for name in self._sheets]

    def read_sheet(self, name: str) -> RawSheet:
        if name not in self._sheets:
            raise ChecklistRejected("sheet_not_found")
        path, hidden = self._sheets[name]
        shared = self._shared_strings()
        cells: dict[int, dict[int, str]] = {}
        merges = []
        row_no = 0
        try:
            events = ET.iterparse(io.BytesIO(self._read(self._entries[path])), events=("end",))
            for _, element in events:
                tag = _local(element.tag)
                if tag == "row":
                    row_no = _row_number(element, row_no)
                    values = _row_values(element, shared)
                    if values and 1 <= row_no <= _MAX_ROW:
                        cells[row_no] = values
                    element.clear()
                elif tag == "mergeCell":
                    merge = _merge(element.get("ref", ""))
                    if merge is not None:
                        merges.append(merge)
        except ET.ParseError as error:
            raise ChecklistRejected("xml_malformed") from error
        return RawSheet(name, hidden, cells, merges)


def _rich_text(element: ET.Element) -> str:
    """Text of a shared or inline string: plain `<t>` and rich-text runs, never phonetic hints."""
    parts = []
    for child in element:
        tag = _local(child.tag)
        if tag == "t":
            parts.append(child.text or "")
        elif tag == "r":
            parts.extend((run.text or "") for run in child if _local(run.tag) == "t")
    return "".join(parts)


def _row_number(row: ET.Element, previous: int) -> int:
    declared = row.get("r", "")
    return int(declared) if declared.isdigit() else previous + 1


def _row_values(row: ET.Element, shared: list[str]) -> dict[int, str]:
    values: dict[int, str] = {}
    column = -1
    for cell in row:
        if _local(cell.tag) != "c":
            continue
        located = _split_ref(cell.get("r", ""))
        column = located[1] if located else column + 1
        text = _cell_text(cell, shared)
        if text.strip() and 0 <= column <= _MAX_COLUMN:
            values[column] = text
    return values


def _cell_text(cell: ET.Element, shared: list[str]) -> str:
    kind = cell.get("t")
    if kind == "inlineStr":
        return next((_rich_text(child) for child in cell if _local(child.tag) == "is"), "")
    value = next((child.text for child in cell if _local(child.tag) == "v"), None)
    if value is None:
        return ""
    if kind == "s":
        try:
            return shared[int(value)]
        except (ValueError, IndexError):
            return ""
    if kind == "b":
        return "TRUE" if value.strip() == "1" else "FALSE"
    return value  # number, `str` (a formula's stored result), error code, date serial


def _merge(ref: str) -> tuple[int, int, int, int] | None:
    first, _, last = ref.partition(":")
    start, end = _split_ref(first), _split_ref(last)
    if start is None or end is None or end < start:
        return None
    return start[0], start[1], end[0], end[1]
