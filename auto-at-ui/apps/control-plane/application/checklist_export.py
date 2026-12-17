"""Export a checklist as a copy of its uploaded file with the two result columns filled (phase 7).

The copy changes nothing else. For xlsx the sheet XML is patched as text, not through an XML
library: re-serialising rewrites namespace prefixes and Excel then reports the file as damaged. Each
result cell is rewritten to an inline string of one of six fixed texts; the other cells, the styles,
the shared strings and every other zip entry keep their bytes. The user's earlier text in those two
columns is replaced on purpose (the sample sheet has "Không có/Sai" in all of them). A cell that
cannot be written safely (no such row, or it holds a formula) is skipped and named in `warnings`.
"""

import csv
import io
import posixpath
import re
import zipfile
from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import UUID, uuid4
from xml.sax.saxutils import escape

from auto_at.contracts.checklist import ColumnMap, ResultStatus
from config import Settings
from domain.authorization import Principal, actor_for_tenant
from domain.checklist import ChecklistConflict, ChecklistRejected
from domain.ports import AuditEventRepository
from domain.runs import AuditEvent

from application.checklist_execution import ChecklistExecutions
from application.checklist_upload import SourceStorage
from application.checklist_xlsx import ReadLimits, XlsxSource, _split_ref, open_source

if TYPE_CHECKING:
    from infrastructure.persistence.checklist_repository import SqlAlchemyChecklistRepository

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_TYPE = "text/csv; charset=utf-8"
VIEWPORTS = ("desktop", "mobile")
# The only texts ever written into a result column: nothing from a model or from a page.
TEXT_BY_STATUS = {
    ResultStatus.PASS.value: "Đạt",
    ResultStatus.FAIL.value: "Không có/Sai",
    ResultStatus.MANUAL.value: "Cần kiểm tay",
    ResultStatus.AGENT_ADVISORY.value: "Cần kiểm tay",  # an advisory is never a pass
    ResultStatus.ERROR.value: "Lỗi chạy",
    ResultStatus.NOT_RUN.value: "Chưa chạy",
    ResultStatus.NA.value: "Không áp dụng",
}
NOT_RUN_TEXT = TEXT_BY_STATUS[ResultStatus.NOT_RUN.value]

_ROW = re.compile(r"<row\b[^>]*?(?:/>|>.*?</row>)", re.DOTALL)
_CELL = re.compile(r"<c\b[^>]*?(?:/>|>.*?</c>)", re.DOTALL)
_ROW_NO = re.compile(r"""\sr=(["'])(\d+)\1""")
_CELL_REF = re.compile(r"""\sr=(["'])([A-Za-z]+\d+)\1""")
_TYPE_ATTR = re.compile(r"""\st=(?:"[^"]*"|'[^']*')""")
_FORMULA = re.compile(r"<f[\s>/]")
_FORMULA_START = ("=", "+", "-", "@")

Verdicts = dict[int, dict[str, str]]  # sheet row number -> viewport -> text to write


@dataclass(frozen=True)
class ExportFile:
    filename: str
    media_type: str
    data: bytes
    warnings: list[str]


# -- pure: the patch ----------------------------------------------------------------------------


def verdict_text(status: str | None) -> str:
    """Text for one cell status; a missing or unknown status reads as not run, never a pass."""
    return TEXT_BY_STATUS.get(status or "", NOT_RUN_TEXT)


def column_letters(column: int) -> str:
    letters, number = "", column + 1
    while number:
        number, remainder = divmod(number - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _cell(attributes: str, text: str) -> str:
    return f'<c{attributes} t="inlineStr"><is><t>{escape(text)}</t></is></c>'


def _patch_row(row: str, row_no: int, want: dict[int, str], warnings: list[str]) -> str:
    head_end = row.index(">") + 1
    if row[head_end - 2] == "/":
        open_tag, body = row[: head_end - 2].rstrip() + ">", ""
    else:
        open_tag, body = row[:head_end], row[head_end : -len("</row>")]
    found = list(_CELL.finditer(body))
    columns, previous = [], -1
    for match in found:
        reference = _CELL_REF.search(match.group(0)[: match.group(0).index(">") + 1])
        located = _split_ref(reference.group(2)) if reference else None
        previous = located[1] if located else previous + 1
        columns.append(previous)
    edits: list[tuple[int, int, int, str]] = []  # (start, end, column, replacement)
    for column, text in sorted(want.items()):
        at = columns.index(column) if column in columns else None
        if at is None:
            later = next((i for i, other in enumerate(columns) if other > column), None)
            position = (
                found[later].start() if later is not None
                else found[-1].end() if found else len(body)
            )
            edits.append((position, position, column,
                          _cell(f' r="{column_letters(column)}{row_no}"', text)))
            continue
        cell = found[at].group(0)
        if _FORMULA.search(cell):
            warnings.append(f"formula_cell:{column_letters(column)}{row_no}")
            continue
        start_tag = cell[: cell.index(">") + 1]
        attributes = _TYPE_ATTR.sub("", start_tag[2:-1].rstrip("/").rstrip())
        edits.append((found[at].start(), found[at].end(), column, _cell(attributes, text)))
    for start, end, _, replacement in sorted(edits, key=lambda e: (e[0], e[2]), reverse=True):
        body = body[:start] + replacement + body[end:]
    return f"{open_tag}{body}</row>"


def patch_sheet(xml: str, wanted: dict[int, dict[int, str]]) -> tuple[str, list[str]]:
    """One pass over the rows; `wanted[row][column]` is the text for that cell."""
    warnings: list[str] = []
    seen: set[int] = set()

    def visit(match: re.Match[str]) -> str:
        row = match.group(0)
        number = _ROW_NO.search(row[: row.index(">") + 1])
        row_no = None if number is None else int(number.group(2))
        if row_no not in wanted:
            return row
        seen.add(row_no)
        return _patch_row(row, row_no, wanted[row_no], warnings)

    patched = _ROW.sub(visit, xml)
    warnings.extend(f"row_missing:{number}" for number in sorted(wanted.keys() - seen))
    return patched, warnings


def export_xlsx(
    data: bytes, sheet_name: str, column_map: ColumnMap, verdicts: Verdicts, limits: ReadLimits
) -> tuple[bytes, list[str]]:
    source = open_source(data, "checklist.xlsx", None, limits)  # the stored file is re-checked
    if not isinstance(source, XlsxSource) or sheet_name not in source._sheets:  # noqa: SLF001
        raise ChecklistRejected("sheet_not_found")
    path = source._sheets[sheet_name][0]  # noqa: SLF001  (the reader already resolved the rels)
    columns = {"desktop": column_map.result_desktop, "mobile": column_map.result_mobile}
    wanted = {
        row_no: {columns[viewport]: text for viewport, text in cells.items()}
        for row_no, cells in verdicts.items()
    }
    out = io.BytesIO()
    warnings: list[str] = []
    with zipfile.ZipFile(io.BytesIO(data)) as original, zipfile.ZipFile(
        out, "w", zipfile.ZIP_DEFLATED
    ) as copy:
        for info in original.infolist():
            with original.open(info) as handle:
                content = handle.read(limits.max_uncompressed_bytes + 1)
            if len(content) > limits.max_uncompressed_bytes:
                raise ChecklistRejected("zip_too_large_uncompressed")
            if info.filename == path:
                try:
                    text, warnings = patch_sheet(content.decode("utf-8"), wanted)
                except UnicodeDecodeError as error:
                    raise ChecklistRejected("xml_malformed") from error
                content = text.encode("utf-8")
            entry = zipfile.ZipInfo(info.filename, info.date_time)
            entry.compress_type, entry.external_attr = info.compress_type, info.external_attr
            copy.writestr(entry, content)
    return out.getvalue(), warnings


# -- pure: csv ----------------------------------------------------------------------------------


def _csv_safe(value: str) -> str:
    """Keep a spreadsheet from running a cell as a formula; plain numbers stay as they are."""
    if not value.startswith(_FORMULA_START):
        return value
    try:
        float(value)
    except ValueError:
        return "'" + value
    return value


def export_csv(data: bytes, column_map: ColumnMap, verdicts: Verdicts) -> tuple[bytes, list[str]]:
    try:
        text = data.decode("utf-8-sig")
        records = list(csv.reader(io.StringIO(text, newline="")))
    except (UnicodeDecodeError, csv.Error) as error:
        raise ChecklistRejected("csv_malformed") from error
    columns = {"desktop": column_map.result_desktop, "mobile": column_map.result_mobile}
    warnings = []
    for row_no, cells in sorted(verdicts.items()):
        if row_no > len(records):
            warnings.append(f"row_missing:{row_no}")
            continue
        record = records[row_no - 1]
        for viewport, value in cells.items():
            record.extend([""] * (columns[viewport] + 1 - len(record)))
            record[columns[viewport]] = value
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\r\n" if "\r\n" in text else "\n")
    writer.writerows([_csv_safe(cell) for cell in record] for record in records)
    encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    return out.getvalue().encode(encoding), warnings


# -- the use case -------------------------------------------------------------------------------


class ChecklistExports:
    def __init__(
        self,
        repository: "SqlAlchemyChecklistRepository",
        executions: ChecklistExecutions,
        storage: SourceStorage,
        audits: AuditEventRepository,
        settings: Settings,
        correlation_id: UUID,
    ) -> None:
        self._repository = repository
        self._executions = executions
        self._storage = storage
        self._audits = audits
        self._settings = settings
        self._correlation_id = correlation_id

    def export(self, *, tenant_id: str, principal: Principal, checklist_id: UUID) -> ExportFile:
        """The newest approved results of the current plan, written into a copy of the file."""
        results = self._executions.results(
            tenant_id=tenant_id, principal=principal, checklist_id=checklist_id
        )  # authorizes READ, 409 `no_results` before any approval, and projects the finished runs
        if not results.plan_current:
            raise ChecklistConflict("no_results")  # the rows changed after the approval
        checklist = self._repository.get_checklist(tenant_id, checklist_id)
        upload = None if checklist is None else self._repository.get_upload(
            tenant_id, checklist.upload_id
        )
        if checklist is None or upload is None or upload.state == "deleted":
            raise ChecklistConflict("source_deleted")
        try:
            data = self._storage.read_checklist_source(
                tenant_id, upload.id, upload.size, upload.sha256
            )
        except ValueError:  # the stored bytes no longer match the upload's size or sha256
            raise ChecklistConflict("source_deleted") from None
        by_row = {row.row_no: row.cells for row in results.rows}
        verdicts = {
            row.row_no: {
                viewport: verdict_text(by_row.get(row.row_no, {}).get(viewport, {}).get("status"))
                for viewport in VIEWPORTS
            }
            for row in self._repository.list_rows(tenant_id, checklist_id)
        }
        column_map = ColumnMap.model_validate(checklist.column_map)
        stem, suffix = posixpath.splitext(upload.filename)
        if suffix.lower() == ".csv" and not data.startswith(b"PK"):
            content, warnings = export_csv(data, column_map, verdicts)
            file = ExportFile(f"{stem}-ket-qua.csv", CSV_TYPE, content, warnings)
        else:
            content, warnings = export_xlsx(
                data, checklist.sheet_name, column_map, verdicts,
                ReadLimits.from_settings(self._settings),
            )
            file = ExportFile(f"{stem}-ket-qua.xlsx", XLSX_TYPE, content, warnings)
        actor = actor_for_tenant(principal, tenant_id, upload.project_id)
        self._audits.append(AuditEvent(
            id=uuid4(), tenant_id=tenant_id, actor=actor.subject,
            action="checklist.exported" + (f":skipped_{len(warnings)}" if warnings else ""),
            entity_type="checklist", entity_id=checklist.id, correlation_id=self._correlation_id,
        ))
        return file
