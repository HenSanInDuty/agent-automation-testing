"""Phase 7: the filled copy of an uploaded checklist (acceptance 8).

The first groups are pure: they patch workbooks built by `checklist_workbook` and compare the
result with the original byte for byte, so a regression in the text patch shows up as a diff. The
last group goes through HTTP on the PostgreSQL fixture, like the other checklist route tests.
"""

import csv
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from api.v1.dependencies import checklists as dependency
from api.v1.dependencies.authorization import current_principal, current_tenant
from application.checklist_export import (
    NOT_RUN_TEXT,
    TEXT_BY_STATUS,
    ExportFile,
    export_csv,
    export_xlsx,
    patch_sheet,
    verdict_text,
)
from application.checklist_xlsx import ReadLimits, open_source
from auto_at.contracts.checklist import ResultStatus
from checklist_workbook import HOME_COLUMN_MAP, HomeFixture, col_letter, home_workbook
from config import Settings
from domain.authorization import Principal, Role
from domain.checklist import ChecklistConflict, ChecklistRejected, build_rows
from fastapi.testclient import TestClient
from infrastructure.persistence.models import AuditEventModel, ChecklistModel, ChecklistUploadModel
from main import app
from sqlalchemy import select
from test_checklist_analysis_routes import edit, item
from test_checklist_analysis_routes import world as analysis_world  # noqa: F401
from test_checklist_runs_routes import (  # noqa: F401  (fixtures and helpers)
    BASE,
    ED,
    OTHER_TENANT,
    OUTSIDER,
    TENANT,
    VIEWER,
    approve,
    cell,
    finish_score,
    outcomes,
    prepare,
    results,
    rows_of,
    start,
    started,
)

pytest_plugins = ["vision_trace_fixtures"]

SIX = {"Đạt", "Không có/Sai", "Cần kiểm tay", "Lỗi chạy", "Chưa chạy", "Không áp dụng"}
LIMITS = ReadLimits.from_settings(Settings(_env_file=None, codex_bridge_enabled=False))
DESKTOP, MOBILE = HOME_COLUMN_MAP.result_desktop, HOME_COLUMN_MAP.result_mobile
SHEET = "xl/worksheets/sheet1.xml"
STATUSES = [status.value for status in ResultStatus]


@pytest.fixture
def world(request):
    return request.getfixturevalue("analysis_world")


# -- helpers ----------------------------------------------------------------------------------


def entries(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {info.filename: archive.read(info) for info in archive.infolist()}


def names(data: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return [info.filename for info in archive.infolist()]


def verdicts_for(fixture: HomeFixture, *, cycle: bool = True) -> dict[int, dict[str, str]]:
    """Every check row gets a text; the eight inputs (seven statuses and a missing row) rotate."""
    inputs = [*STATUSES, None]
    out = {}
    for index, row in enumerate(fixture.expected):
        desktop = inputs[index % len(inputs)] if cycle else "pass"
        mobile = inputs[(index + 3) % len(inputs)] if cycle else "pass"
        out[row.row_no] = {"desktop": verdict_text(desktop), "mobile": verdict_text(mobile)}
    return out


def export(fixture: HomeFixture, verdicts=None) -> tuple[bytes, list[str]]:
    return export_xlsx(
        fixture.data, "Home", HOME_COLUMN_MAP, verdicts or verdicts_for(fixture), LIMITS
    )


def strip_results(xml: str, rows) -> str:
    """The sheet without the two result cells of `rows`; what is left must not have changed."""
    letters = f"{col_letter(DESKTOP)}{col_letter(MOBILE)}"
    wanted = set(rows)

    def drop(match):
        return "" if int(match.group(2)) in wanted else match.group(0)

    return re.sub(rf'<c r="([{letters}])(\d+)"[^>]*?(?:/>|>.*?</c>)', drop, xml, flags=re.DOTALL)


def cell_texts(xml: str) -> dict[str, tuple[str | None, str | None]]:
    """`ref -> (text, style)` for every cell with an inline string, through a real XML parser."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    out = {}
    for element in ET.fromstring(xml).iterfind(".//m:c", ns):
        text = element.find("m:is/m:t", ns)
        out[element.get("r")] = (None if text is None else text.text, element.get("s"))
    return out


def column_of(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    index = 0
    for letter in letters:
        index = index * 26 + ord(letter) - 64
    return index - 1


# -- acceptance 8: the package ---------------------------------------------------------------


def test_the_copy_has_the_same_entries_in_the_same_order_and_only_the_sheet_changes():
    fixture = home_workbook(check_rows=60)
    data, warnings = export(fixture)
    before, after = entries(fixture.data), entries(data)
    assert warnings == []
    assert names(data) == names(fixture.data)
    assert names(data)[0] == "[Content_Types].xml"
    changed = [name for name in before if before[name] != after[name]]
    assert changed == [SHEET]  # the hidden second sheet, styles and sharedStrings are untouched
    assert before["xl/sharedStrings.xml"] == after["xl/sharedStrings.xml"]


def test_outside_the_two_result_columns_of_the_check_rows_the_sheet_is_byte_identical():
    fixture = home_workbook(check_rows=60)
    data, _ = export(fixture)
    before = entries(fixture.data)[SHEET].decode()
    after = entries(data)[SHEET].decode()
    rows = [row.row_no for row in fixture.expected]
    assert before != after
    assert strip_results(after, rows) == strip_results(before, rows)
    for part in ("<dimension", "<mergeCells", "<cols"):  # present or not, they match
        assert (part in before) == (part in after)
    assert re.findall(r"<row [^>]*>", after) == re.findall(r"<row [^>]*>", before)
    assert after.count("<mergeCell ") == before.count("<mergeCell ")


def test_the_result_cells_are_valid_xml_with_cells_in_increasing_column_order():
    fixture = home_workbook(check_rows=60)
    data, _ = export(fixture)
    xml = entries(data)[SHEET].decode()
    root = ET.fromstring(xml)  # raises when the text is not well-formed
    assert root.tag.endswith("}worksheet") and xml.startswith("<?xml")
    for row in root.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row"):
        columns = [column_of(c.get("r")) for c in row]
        assert columns == sorted(columns) and len(set(columns)) == len(columns)
        assert all(c.get("r").endswith(row.get("r")) for c in row)


def test_the_seven_statuses_and_a_missing_row_become_six_texts_and_nothing_else():
    assert {verdict_text(status) for status in STATUSES} == SIX
    assert verdict_text(None) == NOT_RUN_TEXT == "Chưa chạy"
    assert verdict_text("something-new") == "Chưa chạy"
    assert TEXT_BY_STATUS == {
        "pass": "Đạt", "fail": "Không có/Sai", "manual": "Cần kiểm tay",
        "agent_advisory": "Cần kiểm tay", "error": "Lỗi chạy", "not_run": "Chưa chạy",
        "na": "Không áp dụng",
    }
    fixture = home_workbook(check_rows=60)
    verdicts = verdicts_for(fixture)
    data, _ = export(fixture, verdicts)
    texts = cell_texts(entries(data)[SHEET].decode())
    letters = (col_letter(DESKTOP), col_letter(MOBILE))
    written = set()
    for row_no, cells in verdicts.items():
        for letter, viewport in zip(letters, ("desktop", "mobile"), strict=True):
            assert texts[f"{letter}{row_no}"][0] == cells[viewport]
            written.add(texts[f"{letter}{row_no}"][0])
    assert written == SIX  # all six appear, so the check above covers every string


def test_an_advisory_is_never_written_as_a_pass():
    assert verdict_text("agent_advisory") == "Cần kiểm tay" != verdict_text("pass")
    assert verdict_text("error") != "Đạt" and verdict_text("not_run") != "Đạt"


def test_a_styled_cell_keeps_its_style_and_the_old_verdict_text_is_gone():
    fixture = home_workbook(check_rows=30)
    data, _ = export(fixture)
    before = entries(fixture.data)[SHEET].decode()
    after = entries(data)[SHEET].decode()
    row = fixture.expected[1].row_no  # a row whose both result cells exist in the original
    old = re.search(rf'<c r="F{row}"[^>]*>', before).group(0)
    new = re.search(rf'<c r="F{row}"[^>]*>', after).group(0)
    assert 's="1"' in old and 's="1"' in new and 't="inlineStr"' in new and 't="s"' not in new
    assert cell_texts(after)[f"F{row}"][1] == "1"
    assert "Không có/Sai" not in re.sub(r"<is>.*?</is>", "", after)  # nothing left in `<v>`


def test_the_copy_reads_back_with_the_phase_1_parser_to_the_same_rows():
    fixture = home_workbook(check_rows=60)
    verdicts = verdicts_for(fixture)
    data, _ = export(fixture, verdicts)
    source = open_source(data, "x.xlsx", None, LIMITS)
    rows = build_rows(source.read_sheet("Home"), HOME_COLUMN_MAP, max_rows=500)
    assert [row.row_no for row in rows] == [row.row_no for row in fixture.expected]
    assert [(r.orig_desktop, r.orig_mobile) for r in rows] == [
        (verdicts[r.row_no]["desktop"], verdicts[r.row_no]["mobile"]) for r in rows
    ]
    assert [(r.item, r.content, r.label) for r in rows] == [
        (r.item, r.content, r.label) for r in fixture.expected
    ]


def test_the_default_196_row_sheet_with_1000_trailing_rows_exports_whole():
    fixture = home_workbook()
    data, warnings = export(fixture)
    assert warnings == [] and len(fixture.expected) == 196
    rows = build_rows(open_source(data, "x.xlsx", None, LIMITS).read_sheet("Home"),
                      HOME_COLUMN_MAP, max_rows=500)
    assert len(rows) == 196


# -- the patch on small sheets ----------------------------------------------------------------

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def sheet(*rows: str) -> str:
    return f'<worksheet xmlns="{MAIN}"><sheetData>{"".join(rows)}</sheetData></worksheet>'


def test_a_shared_string_cell_a_self_closing_cell_and_a_missing_cell_are_all_written():
    xml = sheet(
        '<row r="4"><c r="A4" t="s"><v>0</v></c><c r="F4" s="7" t="s"><v>3</v></c>'
        '<c r="G4" s="13"/><c r="H4"/></row>',
        '<row r="5"><c r="A5" t="s"><v>0</v></c><c r="H5"/></row>',
    )
    out, warnings = patch_sheet(xml, {4: {5: "Đạt", 6: "Lỗi chạy"}, 5: {5: "Đạt", 6: "Lỗi chạy"}})
    assert warnings == []
    assert (
        '<c r="F4" s="7" t="inlineStr"><is><t>Đạt</t></is></c>'
        '<c r="G4" s="13" t="inlineStr"><is><t>Lỗi chạy</t></is></c><c r="H4"/>'
    ) in out
    assert (  # missing cells go in column order, before H5, never after it
        '<c r="A5" t="s"><v>0</v></c><c r="F5" t="inlineStr"><is><t>Đạt</t></is></c>'
        '<c r="G5" t="inlineStr"><is><t>Lỗi chạy</t></is></c><c r="H5"/>'
    ) in out
    assert [column_of(c) for c in re.findall(r'<c r="([A-Z]+5)"', out)] == [0, 5, 6, 7]


def test_a_missing_cell_after_the_last_cell_and_in_a_row_without_cells():
    xml = sheet('<row r="2"><c r="A2"/></row>', '<row r="3" spans="1:8"/>', '<row r="6"></row>')
    out, warnings = patch_sheet(xml, {2: {5: "Đạt"}, 3: {5: "Đạt", 6: "Chưa chạy"}, 6: {6: "Đạt"}})
    assert warnings == []
    assert '<row r="2"><c r="A2"/><c r="F2" t="inlineStr"><is><t>Đạt</t></is></c></row>' in out
    assert '<row r="3" spans="1:8"><c r="F3" t="inlineStr">' in out and "Chưa chạy" in out
    assert '<row r="6"><c r="G6" t="inlineStr"><is><t>Đạt</t></is></c></row>' in out
    ET.fromstring(out)


def test_a_cell_with_a_formula_is_not_overwritten_and_is_named():
    cell_xml = '<c r="F4" s="2"><f>A1&amp;B1</f><v>x</v></c>'
    xml = sheet(f'<row r="4">{cell_xml}<c r="G4" s="2"/></row>')
    out, warnings = patch_sheet(xml, {4: {5: "Đạt", 6: "Đạt"}})
    assert warnings == ["formula_cell:F4"]
    assert cell_xml in out and '<c r="G4" s="2" t="inlineStr">' in out


def test_a_row_the_sheet_does_not_have_is_skipped_and_named_not_created():
    xml = sheet('<row r="4"><c r="F4"/></row>')
    out, warnings = patch_sheet(xml, {4: {5: "Đạt"}, 9: {5: "Đạt"}, 10: {5: "Đạt"}})
    assert warnings == ["row_missing:9", "row_missing:10"]
    assert 'r="9"' not in out and 'r="10"' not in out


def test_af12_is_not_mistaken_for_f12_and_other_row_tags_are_left_alone():
    xml = (
        f'<worksheet xmlns="{MAIN}"><sheetData>'
        '<row r="12"><c r="AF12" s="9"><v>1</v></c></row>'
        '<row r="120"><c r="F120" s="4"/></row></sheetData><rowBreaks count="1"><brk id="12"/>'
        "</rowBreaks></worksheet>"
    )
    out, warnings = patch_sheet(xml, {12: {5: "Đạt"}})
    assert warnings == []
    assert '<c r="AF12" s="9"><v>1</v></c>' in out  # the other column is untouched
    assert '<c r="F12" t="inlineStr"><is><t>Đạt</t></is></c><c r="AF12"' in out  # inserted before
    assert '<row r="120"><c r="F120" s="4"/></row>' in out and "<rowBreaks" in out


def test_single_quoted_row_and_cell_references_are_recognised():
    xml = sheet(
        "<row r='1'><c r='F1' s='2'><v>old</v></c></row>",
        "<row r='2'><c r='A2'/><c r='G2' t='s'><v>0</v></c></row>",
    )
    out, warnings = patch_sheet(xml, {1: {5: "Đạt"}, 2: {5: "Đạt", 6: "Lỗi chạy"}})
    assert warnings == []
    assert out.count("F1") == 1 and out.count("G2") == 1  # replaced in place, not added twice
    assert "<c r='F1' s='2' t=\"inlineStr\"><is><t>Đạt</t></is></c>" in out
    assert len(set(re.findall(r"<c r=.([A-Z]+\d+)", out))) == 4  # F1, A2, F2 (new), G2


def test_text_is_escaped_into_the_xml():
    xml = sheet('<row r="1"><c r="F1"/></row>')
    out, _ = patch_sheet(xml, {1: {5: "a<b>&c"}})
    assert "<t>a&lt;b&gt;&amp;c</t>" in out
    assert cell_texts(out)["F1"][0] == "a<b>&c"


def test_a_workbook_without_the_sheet_is_refused():
    fixture = home_workbook(check_rows=3)
    with pytest.raises(ChecklistRejected):
        export_xlsx(fixture.data, "Nope", HOME_COLUMN_MAP, {}, LIMITS)
    with pytest.raises(ChecklistRejected):
        export_xlsx(b"a,b\n", "Home", HOME_COLUMN_MAP, {}, LIMITS)


# -- csv ---------------------------------------------------------------------------------------

CSV_MAP = HOME_COLUMN_MAP  # desktop in column 5, mobile in column 6


def test_csv_gets_the_two_columns_filled_and_nothing_else_changes():
    source = "Trang,Khu,Item,Nội dung,Nhãn,Desktop,Mobile\r\n,,a,b,c,Không có/Sai,Không có/Sai\r\n"
    data, warnings = export_csv(
        source.encode(), CSV_MAP, {2: {"desktop": "Đạt", "mobile": "Lỗi chạy"}}
    )
    assert warnings == []
    assert data.decode() == source.replace("Không có/Sai,Không có/Sai", "Đạt,Lỗi chạy")


def test_csv_pads_short_rows_keeps_bom_and_names_a_missing_row():
    source = b"\xef\xbb\xbfh\na,b\n"
    data, warnings = export_csv(
        source, CSV_MAP, {2: {"desktop": "Đạt", "mobile": "Đạt"}, 7: {"desktop": "Đạt"}}
    )
    assert warnings == ["row_missing:7"]
    assert data.startswith(b"\xef\xbb\xbf")
    assert list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))[1] == [
        "a", "b", "", "", "", "Đạt", "Đạt"]


def test_csv_cells_that_would_run_as_formulas_get_a_quote_and_numbers_do_not():
    source = (
        b'h\n=HYPERLINK("http://x"),+cmd|calc,-2+3,@SUM(A1),-5,+1.5,plain,"=1,2"\n'
    )
    data, _ = export_csv(source, CSV_MAP, {})
    row = list(csv.reader(io.StringIO(data.decode())))[1]
    assert row == [
        "'=HYPERLINK(\"http://x\")", "'+cmd|calc", "'-2+3", "'@SUM(A1)", "-5", "+1.5", "plain",
        "'=1,2",
    ]


def test_csv_that_is_not_utf8_is_refused():
    with pytest.raises(ChecklistRejected):
        export_csv(b"\xff\xfe\x00", CSV_MAP, {})


# -- the route, without a database ------------------------------------------------------------


class FakeExports:
    def __init__(self, file=None, error=None) -> None:
        self.file, self.error = file, error

    def export(self, **_):
        if self.error:
            raise self.error
        return self.file


@pytest.fixture
def bare():
    state = SimpleNamespace(service=None)
    app.dependency_overrides[current_tenant] = lambda: TENANT
    app.dependency_overrides[current_principal] = lambda: Principal(
        "p", {TENANT: frozenset({Role.VIEWER})}, {})
    app.dependency_overrides[dependency.checklist_exports] = lambda: state.service
    with TestClient(app, raise_server_exceptions=False) as client:
        state.client = client
        yield state
    app.dependency_overrides.clear()


def test_the_header_names_the_file_in_ascii_and_utf8_and_caps_the_warnings(bare):
    warnings = [f"row_missing:{n}" for n in range(30)]
    bare.service = FakeExports(ExportFile("Danh sách-ket-qua.xlsx", "x/y", b"data", warnings))
    response = bare.client.get(f"{BASE}/{uuid4()}/export.xlsx")
    assert response.status_code == 200 and response.content == b"data"
    assert response.headers["content-disposition"] == (
        "attachment; filename=\"Danh sch-ket-qua.xlsx\"; "
        "filename*=UTF-8''Danh%20s%C3%A1ch-ket-qua.xlsx")
    shown = response.headers["x-export-warnings"].split(",")
    assert shown[:20] == warnings[:20] and shown[20] == "+10" and len(shown) == 21
    bare.service = FakeExports(ExportFile("a-ket-qua.csv", "text/csv", b"", []))
    assert "x-export-warnings" not in bare.client.get(f"{BASE}/{uuid4()}/export.xlsx").headers


def test_the_refusals_map_to_404_409_and_422(bare):
    from domain.authorization import AuthorizationError

    for error, expected in (
        (AuthorizationError("x"), (404, "Checklist resource not found.")),
        (ChecklistConflict("no_results"), (409, {"code": "no_results"})),
        (ChecklistConflict("source_deleted"), (409, {"code": "source_deleted"})),
        (ChecklistRejected("xml_malformed"), (422, {"reject_reason": "xml_malformed"})),
    ):
        bare.service = FakeExports(error=error)
        response = bare.client.get(f"{BASE}/{uuid4()}/export.xlsx")
        assert (response.status_code, response.json()["detail"]) == expected


# -- the route on the database ----------------------------------------------------------------


def exported(world, checklist_id, who=None):
    if who is not None:
        world.principal = who
    return world.client.get(f"{BASE}/{checklist_id}/export.xlsx")


def sheet_cells(response) -> dict[str, str | None]:
    return {ref: text for ref, (text, _) in cell_texts(
        entries(response.content)[SHEET].decode()).items()}


def upload_of(world, checklist_id) -> UUID:
    with world.factory() as session:
        return session.get(ChecklistModel, UUID(checklist_id)).upload_id


def test_before_an_approval_and_run_there_is_nothing_to_export(world):
    checklist_id = prepare(world)
    first = exported(world, checklist_id, VIEWER)
    assert (first.status_code, first.json()["detail"]["code"]) == (409, "no_results")
    approve(world, checklist_id)  # approved, but no run has written a result row yet
    assert exported(world, checklist_id, VIEWER).json()["detail"]["code"] == "no_results"


def test_a_finished_run_is_exported_as_the_texts_of_its_cells(world):
    checklist_id, approval, _ = started(world)
    rows = rows_of(world, checklist_id)
    finish_score(world, outcomes({f"r{rows[0]}@mobile": "fail", f"r{rows[1]}@desktop": "timeout"}))
    body = results(world, checklist_id).json()
    response = exported(world, checklist_id, VIEWER)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="list-ket-qua.xlsx"')
    assert "x-export-warnings" not in response.headers
    written = sheet_cells(response)
    expected = {"pass": "Đạt", "fail": "Không có/Sai", "manual": "Cần kiểm tay",
                "error": "Lỗi chạy", "na": "Không áp dụng", "not_run": "Chưa chạy"}
    for row in body["rows"]:
        for viewport, letter in (("desktop", "F"), ("mobile", "G")):
            status = row["cells"][viewport]["status"]
            at = f"{letter}{row['row_no']}"
            assert written[at] == expected[status], at
    assert written[f"G{rows[0]}"] == "Không có/Sai" and written[f"F{rows[1]}"] == "Lỗi chạy"
    assert {written[f"{letter}{no}"] for no in rows for letter in "FG"} <= SIX
    # the copy of the stored file differs from it only in that sheet
    original = world.storage.objects[(TENANT, upload_of(world, checklist_id))]
    assert [n for n, b in entries(response.content).items() if entries(original)[n] != b] == [SHEET]
    with world.factory() as session:
        actions = list(session.scalars(select(AuditEventModel.action).where(
            AuditEventModel.entity_id == UUID(checklist_id))))
    assert "checklist.exported" in actions


def test_an_outsider_is_told_404_and_a_changed_plan_has_no_results_to_export(world):
    checklist_id, _, _ = started(world)
    finish_score(world, outcomes({}))
    world.tenant = OTHER_TENANT
    assert exported(world, checklist_id, OUTSIDER).status_code == 404
    world.tenant = TENANT
    assert exported(world, checklist_id, VIEWER).status_code == 200
    world.principal = ED
    assert edit(world, checklist_id, item(rows_of(world, checklist_id)[0])).status_code == 200
    stale = exported(world, checklist_id, VIEWER)
    assert (stale.status_code, stale.json()["detail"]["code"]) == (409, "no_results")


def test_a_deleted_source_or_a_checksum_mismatch_is_source_deleted(world, monkeypatch):
    checklist_id, _, _ = started(world)
    finish_score(world, outcomes({}))

    def corrupted(*_):
        raise ValueError("checklist source checksum verification failed")

    monkeypatch.setattr(world.storage, "read_checklist_source", corrupted)
    mismatch = exported(world, checklist_id, VIEWER)
    assert (mismatch.status_code, mismatch.json()["detail"]["code"]) == (409, "source_deleted")
    del world.storage.read_checklist_source  # back to the class method
    with world.factory.begin() as session:
        session.get(ChecklistUploadModel, upload_of(world, checklist_id)).state = "deleted"
    gone = exported(world, checklist_id, VIEWER)
    assert (gone.status_code, gone.json()["detail"]["code"]) == (409, "source_deleted")
