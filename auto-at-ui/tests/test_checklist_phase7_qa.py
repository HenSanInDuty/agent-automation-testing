"""QA for phase 7 (xlsx/csv export of a checklist). Adds to `test_checklist_export.py`.

Pure groups first (no database), then the HTTP groups on the PostgreSQL fixture.
"""

import csv
import io
import re
import time
import xml.etree.ElementTree as ET
import zipfile
from uuid import UUID, uuid4

import pytest
from application.checklist_export import (
    TEXT_BY_STATUS,
    column_letters,
    export_csv,
    export_xlsx,
    patch_sheet,
    verdict_text,
)
from application.checklist_xlsx import ReadLimits, open_source
from auto_at.contracts.checklist import ResultStatus
from checklist_workbook import (
    EMPTY,
    HOME_COLUMN_MAP,
    Formula,
    Inline,
    Sheet,
    build_workbook,
    col_letter,
    home_workbook,
)
from config import Settings
from domain.checklist import ChecklistRejected, build_rows
from infrastructure.artifacts.rustfs import ArtifactStorageError
from infrastructure.persistence.models import (
    AuditEventModel,
    ChecklistModel,
    ChecklistResultModel,
    ChecklistRowModel,
    ChecklistUploadModel,
)
from sqlalchemy import select
from test_checklist_analysis_routes import world as analysis_world  # noqa: F401
from test_checklist_export import (
    SHEET,
    SIX,
    cell_texts,
    column_of,
    entries,
    exported,
    names,
    sheet_cells,
    strip_results,
    upload_of,
)
from test_checklist_routes import COLUMN_MAP, multipart
from test_checklist_runs_routes import (
    AGENT,
    AN,
    BASE,
    CR,
    MANUAL,
    ORIGIN,
    OTHER_TENANT,
    OUTSIDER,
    TENANT,
    UP,
    VIEWER,
    analyze,
    approve,
    consume,
    decide,
    finish_score,
    mixed,
    outcomes,
    prepare,
    resolve,
    results,
    rows_of,
    start,
    started,
)

pytest_plugins = ["vision_trace_fixtures"]

LIMITS = ReadLimits.from_settings(Settings(_env_file=None, codex_bridge_enabled=False))
DESKTOP, MOBILE = HOME_COLUMN_MAP.result_desktop, HOME_COLUMN_MAP.result_mobile
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
SIX_LIST = sorted(SIX)
STATUSES = [s.value for s in ResultStatus]


@pytest.fixture
def world(request):
    return request.getfixturevalue("analysis_world")


def rotating(fixture) -> dict[int, dict[str, str]]:
    """Every check row gets one of the six strings, rotating differently per column."""
    return {
        row.row_no: {
            "desktop": SIX_LIST[i % 6],
            "mobile": SIX_LIST[(i + 2) % 6],
        }
        for i, row in enumerate(fixture.expected)
    }


def xml_of(data: bytes) -> str:
    return entries(data)[SHEET].decode()


def result_cells(xml: str, rows) -> dict[str, str]:
    out = {}
    for ref, (text, _style) in cell_texts(xml).items():
        letters = re.match(r"[A-Z]+", ref).group(0)
        number = int(ref[len(letters):])
        if number in set(rows) and column_of(ref) in (DESKTOP, MOBILE):
            out[ref] = text
    return out


# ---- Q7-01 .. Q7-06: acceptance 8 on the 196-row synthetic workbook ----------------------


@pytest.fixture(params=[True, False], ids=["shared-strings", "inline-strings"])
def full(request):
    fixture = home_workbook(shared=request.param)
    verdicts = rotating(fixture)
    data, warnings = export_xlsx(fixture.data, "Home", HOME_COLUMN_MAP, verdicts, LIMITS)
    return fixture, verdicts, data, warnings


def test_q7_01_every_entry_but_the_target_sheet_is_the_same_bytes_in_the_same_order(full):
    fixture, _, data, warnings = full
    assert warnings == [] and len(fixture.expected) == 196
    assert names(data) == names(fixture.data) and names(data)[0] == "[Content_Types].xml"
    before, after = entries(fixture.data), entries(data)
    assert [n for n in before if before[n] != after[n]] == [SHEET]
    assert before["xl/worksheets/sheet2.xml"] == after["xl/worksheets/sheet2.xml"]
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert archive.testzip() is None


def test_q7_02_outside_the_result_cells_of_check_rows_the_sheet_is_the_same_bytes(full):
    fixture, _, data, _ = full
    rows = [r.row_no for r in fixture.expected]
    before, after = xml_of(fixture.data), xml_of(data)
    assert before != after
    assert strip_results(after, rows) == strip_results(before, rows)
    assert after.count("<mergeCell ") == before.count("<mergeCell ") == len(fixture.sheet.merges)
    # the trailing empty rows (1000) keep their cells; the number of <c> elements only grows
    # where a result cell was missing in the original
    assert after.count("<row ") == before.count("<row ")


def test_q7_03_result_cells_hold_exactly_one_of_six_strings_and_keep_their_style(full):
    fixture, verdicts, data, _ = full
    before, after = xml_of(fixture.data), xml_of(data)
    rows = [r.row_no for r in fixture.expected]
    written = result_cells(after, rows)
    assert len(written) == 2 * 196
    assert set(written.values()) <= SIX and set(written.values()) == SIX
    for row_no, cells in verdicts.items():
        assert written[f"{col_letter(DESKTOP)}{row_no}"] == cells["desktop"]
        assert written[f"{col_letter(MOBILE)}{row_no}"] == cells["mobile"]
    styles_before, styles_after = cell_texts(before), cell_texts(after)
    kept = 0
    for ref, (_, style) in styles_before.items():
        if ref in written or (ref in styles_after and column_of(ref) in (DESKTOP, MOBILE)):
            if int(ref[1:]) in set(rows):
                assert styles_after[ref][1] == style, ref
                kept += 1
    # the original cells that carried a style (the 196 rows where a cell existed) all kept it
    assert kept >= 190
    # the old text "Không có/Sai" is replaced everywhere in the two columns: a patched verdict that
    # is not that string leaves no trace of it
    only_pass = {r: {"desktop": "Đạt", "mobile": "Đạt"} for r in verdicts}
    again, _ = export_xlsx(fixture.data, "Home", HOME_COLUMN_MAP, only_pass, LIMITS)
    assert set(result_cells(xml_of(again), rows).values()) == {"Đạt"}
    assert "Không có/Sai" not in xml_of(again)


def test_q7_04_the_patched_sheet_is_well_formed_and_cells_ascend_in_every_row(full):
    _, _, data, _ = full
    root = ET.fromstring(xml_of(data))
    for row in root.iter(f"{{{MAIN}}}row"):
        columns = [column_of(c.get("r")) for c in row]
        assert columns == sorted(columns) and len(set(columns)) == len(columns), row.get("r")
        assert all(re.fullmatch(rf"[A-Z]+{row.get('r')}", c.get("r")) for c in row)


def test_q7_05_the_copy_reads_back_with_the_phase_1_parser_and_every_merge_survives(full):
    fixture, verdicts, data, _ = full
    source = open_source(data, "x.xlsx", None, LIMITS)
    rows = build_rows(source.read_sheet("Home"), HOME_COLUMN_MAP, max_rows=500)
    assert len(rows) == 196 and [r.row_no for r in rows] == [r.row_no for r in fixture.expected]
    assert [(r.page, r.area, r.item, r.content, r.label) for r in rows] == [
        (r.page, r.area, r.item, r.content, r.label) for r in fixture.expected
    ]
    assert [(r.orig_desktop, r.orig_mobile) for r in rows] == [
        (verdicts[r.row_no]["desktop"], verdicts[r.row_no]["mobile"]) for r in rows
    ]


def test_q7_06_an_export_is_deterministic_and_can_be_exported_again_over_itself(full):
    fixture, verdicts, data, _ = full
    again, _ = export_xlsx(fixture.data, "Home", HOME_COLUMN_MAP, verdicts, LIMITS)
    assert again == data
    flipped = {r: {"desktop": v["mobile"], "mobile": v["desktop"]} for r, v in verdicts.items()}
    over, warnings = export_xlsx(data, "Home", HOME_COLUMN_MAP, flipped, LIMITS)
    direct, _ = export_xlsx(fixture.data, "Home", HOME_COLUMN_MAP, flipped, LIMITS)
    xml = xml_of(over)
    assert warnings == [] and ET.fromstring(xml) is not None
    assert not re.search(r'<c [^>]*t="inlineStr"[^>]*t="inlineStr"', xml)  # no duplicate attribute
    rows = [r.row_no for r in fixture.expected]
    assert result_cells(xml, rows) == result_cells(xml_of(direct), rows)


# ---- Q7-07 .. Q7-14: the patch on hand-built sheets ----------------------------------------------


def sheet_xml(*rows: str) -> str:
    return f'<worksheet xmlns="{MAIN}"><sheetData>{"".join(rows)}</sheetData></worksheet>'


def test_q7_07_special_characters_and_edge_whitespace_stay_well_formed():
    xml = sheet_xml('<row r="1"><c r="F1" s="3"><v>old</v></c></row>')
    for text in ('a<b>&c"d\'', "  khoảng trắng  ", "Đạt\n", "]]>", "&amp;", "tiếng Việt: ẩ ữ ỵ"):
        out, warnings = patch_sheet(xml, {1: {5: text}})
        assert warnings == []
        assert cell_texts(out)["F1"] == (text, "3") or cell_texts(out)["F1"][0] == text.strip(
            "\n"
        ), repr(text)
    # QA note: the writer never adds xml:space="preserve", so Excel trims a leading/trailing space.
    # Only the six fixed strings are ever written and none has one; recorded, not a defect.
    out, _ = patch_sheet(xml, {1: {5: "  x  "}})
    assert 'xml:space="preserve"' not in out


def test_q7_08_other_cells_with_special_characters_and_whitespace_are_not_touched():
    nasty = Inline("  a<b>&\"c'  ünì cô đe  ")
    fixture = build_workbook(
        [Sheet("Home", [
            ["T", "K", "I", "N", "L", "Desktop", "Mobile", "Ghi chú"],
            [None, None, "i1", "n1", "l1", EMPTY, EMPTY, nasty],
        ])],
        shared=False,
    )
    out, warnings = export_xlsx(
        fixture, "Home", HOME_COLUMN_MAP, {2: {"desktop": "Đạt", "mobile": "Lỗi chạy"}}, LIMITS
    )
    assert warnings == []
    before, after = xml_of(fixture), xml_of(out)
    assert re.search(r'<c r="H2"[^>]*>.*?</c>', before).group(0) == re.search(
        r'<c r="H2"[^>]*>.*?</c>', after
    ).group(0)
    assert cell_texts(after)["H2"][0] == "  a<b>&\"c'  ünì cô đe  "


def test_q7_09_a_formula_in_a_result_cell_is_never_overwritten_and_is_named():
    fixture = build_workbook(
        [Sheet("Home", [
            ["T", "K", "I", "N", "L", "Desktop", "Mobile"],
            [None, None, "i1", "n1", "l1", Formula("1+1", "2"), EMPTY],
            [None, None, "i2", "n2", "l2", EMPTY, Formula("A1&B1", "x")],
        ])]
    )
    verdicts = {r: {"desktop": "Đạt", "mobile": "Đạt"} for r in (2, 3)}
    out, warnings = export_xlsx(fixture, "Home", HOME_COLUMN_MAP, verdicts, LIMITS)
    assert warnings == ["formula_cell:F2", "formula_cell:G3"]
    before, after = xml_of(fixture), xml_of(out)
    for ref in ("F2", "G3"):
        old = re.search(rf'<c r="{ref}"[^>]*>.*?</c>', before).group(0)
        assert old in after and "<f>" in old
    assert cell_texts(after)["G2"][0] == "Đạt" and cell_texts(after)["F3"][0] == "Đạt"


def test_q7_10_a_row_the_sheet_does_not_have_warns_through_export_xlsx_and_creates_nothing():
    fixture = home_workbook(check_rows=5, trailing_empty=0)
    rows = [r.row_no for r in fixture.expected]
    verdicts = {r: {"desktop": "Đạt", "mobile": "Đạt"} for r in rows}
    verdicts[400] = {"desktop": "Đạt", "mobile": "Đạt"}
    out, warnings = export_xlsx(fixture.data, "Home", HOME_COLUMN_MAP, verdicts, LIMITS)
    assert warnings == ["row_missing:400"]
    assert 'r="400"' not in xml_of(out)
    assert strip_results(xml_of(out), rows) == strip_results(xml_of(fixture.data), rows)


def test_q7_11_a_cell_ref_with_more_letters_is_not_the_result_column():
    xml = sheet_xml(
        '<row r="2"><c r="AF2" s="9"><v>1</v></c><c r="FA2"><v>2</v></c><c r="F2"/></row>',
        '<row r="22"><c r="F22" s="4"><v>x</v></c></row>',
    )
    out, _ = patch_sheet(xml, {2: {5: "Đạt"}})
    assert '<c r="AF2" s="9"><v>1</v></c><c r="FA2"><v>2</v></c>' in out
    assert '<c r="F22" s="4"><v>x</v></c>' in out
    assert cell_texts(out)["F2"][0] == "Đạt"


def test_q7_12_zero_one_and_many_cells_per_row_with_gaps_come_out_in_column_order():
    row = '<row r="{n}">{cells}</row>'
    cases = ['', '<c r="A{n}"/>', '<c r="A{n}"/><c r="Z{n}"/>', '<c r="H{n}"/>',
             '<c r="F{n}"/><c r="H{n}"/>', '<c r="G{n}" s="2"><v>5</v></c>']
    rows = [row.format(n=i + 1, cells=c.format(n=i + 1)) for i, c in enumerate(cases)]
    xml = sheet_xml(*rows)
    out, warnings = patch_sheet(xml, {i + 1: {5: "Đạt", 6: "Lỗi chạy"} for i in range(len(cases))})
    assert warnings == []
    root = ET.fromstring(out)
    for element in root.iter(f"{{{MAIN}}}row"):
        columns = [column_of(c.get("r")) for c in element]
        assert columns == sorted(columns) and {5, 6} <= set(columns), element.get("r")
    assert cell_texts(out)["G6"] == ("Lỗi chạy", "2")  # the style of the cell that had a number


def test_q7_13_a_t_attribute_in_any_order_is_replaced_not_duplicated():
    xml = sheet_xml('<row r="1"><c t="s" r="F1" s="5"><v>3</v></c><c s="5" r="G1" t="str">'
                    "<v>x</v></c></row>")
    out, _ = patch_sheet(xml, {1: {5: "Đạt", 6: "Đạt"}})
    ET.fromstring(out)  # a duplicate attribute would raise
    assert out.count('t="inlineStr"') == 2 and 't="s"' not in out and 't="str"' not in out
    assert cell_texts(out)["F1"] == ("Đạt", "5") and cell_texts(out)["G1"] == ("Đạt", "5")


def test_q7_14_observation_single_quoted_attributes_are_not_handled_but_never_corrupt():
    """Excel, LibreOffice and openpyxl write double quotes; a single-quoted sheet is legal XML.
    Recorded as an observation: the patch must at least leave well-formed XML."""
    xml = sheet_xml("<row r='1'><c r='F1' s='2'><v>old</v></c></row>")
    out, warnings = patch_sheet(xml, {1: {5: "Đạt"}})
    ET.fromstring(out)
    assert warnings in ([], ["row_missing:1"])  # whichever way, nothing is silently corrupted


def test_q7_15_column_letters_round_trip_past_z():
    assert [column_letters(i) for i in (0, 5, 25, 26, 27, 701, 702)] == [
        "A", "F", "Z", "AA", "AB", "ZZ", "AAA"]
    assert all(column_of(column_letters(i)) == i for i in range(0, 800))


def test_q7_16_texts_for_the_seven_statuses_and_unknowns_never_leak_a_pass():
    assert [verdict_text(s) for s in STATUSES] == [TEXT_BY_STATUS[s] for s in STATUSES]
    assert {verdict_text(s) for s in STATUSES} == SIX
    for unknown in (None, "", "PASS", "passed", " pass", "agent", "Đạt", "ok"):
        assert verdict_text(unknown) == "Chưa chạy", unknown
    assert [s for s in STATUSES if verdict_text(s) == "Đạt"] == ["pass"]


def test_q7_17_the_export_is_one_pass_and_fast_on_a_large_sheet():
    fixture = home_workbook(check_rows=196, trailing_empty=20000)
    big = entries(fixture.data)[SHEET]
    assert len(big) > 1_500_000
    verdicts = rotating(fixture)
    started_at = time.perf_counter()
    data, warnings = export_xlsx(fixture.data, "Home", HOME_COLUMN_MAP, verdicts, LIMITS)
    elapsed = time.perf_counter() - started_at
    assert warnings == [] and elapsed < 10, elapsed
    assert strip_results(xml_of(data), list(verdicts)) == strip_results(xml_of(fixture.data),
                                                                       list(verdicts))


# ---- Q7-20 .. Q7-27: csv ------------------------------------------------------------------------


def records_of(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def test_q7_20_csv_formula_guard_covers_all_four_leaders_and_pure_numbers_keep_their_sign():
    cells = ["=1+1", "+1+1", "-1+1", "@A1", '=HYPERLINK("http://e")', "=", "+", "-", "@",
             "-abc", "- 5", "+cmd|' /C calc'!A0"]
    numbers = ["-5", "+1.5", "-0.25", "-1e3", "-12", "+7", "-0"]
    plain = ["", "a=b", "a+b", "Đạt", "x-y", "'quoted", "Nội dung"]
    buffer = io.StringIO(newline="")
    csv.writer(buffer, lineterminator="\n").writerows([["h"], cells + numbers + plain])
    data, warnings = export_csv(buffer.getvalue().encode(), HOME_COLUMN_MAP, {})
    assert warnings == []
    row = records_of(data)[1]
    assert row[: len(cells)] == ["'" + c for c in cells]
    assert row[len(cells): len(cells) + len(numbers)] == numbers
    assert row[len(cells) + len(numbers):] == plain
    assert all(c == "" or c[0] not in "=+-@" or c in numbers for c in row)


def test_q7_21_csv_result_columns_and_vietnamese_survive_as_utf8_with_bom_and_crlf():
    source = ("﻿Trang,Khu vực,Item,Nội dung,Nhãn,Desktop,Mobile\r\n"
              "Trang chủ,Đầu trang,Mục 1,Nút “Mua ngay”,Nhãn ẩ ữ ỵ,Không có/Sai,Không có/Sai\r\n"
              "Trang chủ,Đầu trang,Mục 2,\"có, dấu phẩy\",Nhãn 2,Không có/Sai,Không có/Sai\r\n")
    verdicts = {2: {"desktop": "Đạt", "mobile": "Cần kiểm tay"},
                3: {"desktop": "Không áp dụng", "mobile": "Lỗi chạy"}}
    data, warnings = export_csv(source.encode("utf-8"), HOME_COLUMN_MAP, verdicts)
    assert warnings == [] and data.startswith(b"\xef\xbb\xbf") and b"\r\n" in data
    text = data.decode("utf-8")
    assert text.count("\r\n") == 3 and "\n" not in text.replace("\r\n", "")
    rows = records_of(data)
    assert rows[1][3:] == ["Nút “Mua ngay”", "Nhãn ẩ ữ ỵ", "Đạt", "Cần kiểm tay"]
    assert rows[2][3:] == ["có, dấu phẩy", "Nhãn 2", "Không áp dụng", "Lỗi chạy"]
    assert rows[0] == source.lstrip("﻿").split("\r\n")[0].split(",")


def test_q7_22_csv_without_bom_and_with_lf_stays_that_way_and_multiline_cells_keep_row_numbers():
    source = 'h1,h2\n"dòng 1\ndòng 2",x\na,b\n'
    # sheet row numbers follow csv records (phase 1 enumerates csv.reader), not physical lines
    data, warnings = export_csv(source.encode(), HOME_COLUMN_MAP, {3: {"desktop": "Đạt"}})
    assert warnings == [] and not data.startswith(b"\xef\xbb\xbf") and b"\r\n" not in data
    assert records_of(data)[2] == ["a", "b", "", "", "", "Đạt"]
    assert records_of(data)[1] == ["dòng 1\ndòng 2", "x"]


def test_q7_23_csv_edge_inputs_empty_file_a_row_past_the_end_and_bad_bytes():
    data, warnings = export_csv(b"", HOME_COLUMN_MAP, {2: {"desktop": "Đạt"}})
    assert data == b"" and warnings == ["row_missing:2"]
    with pytest.raises(ChecklistRejected):
        export_csv("Đạt".encode("utf-16"), HOME_COLUMN_MAP, {})
    long_cell = "x" * 100_000
    data, _ = export_csv(f"h\n{long_cell}\n".encode(), HOME_COLUMN_MAP, {2: {"mobile": "Đạt"}})
    assert records_of(data)[1][0] == long_cell and records_of(data)[1][6] == "Đạt"


def test_q7_24_observation_csv_guard_quotes_other_cells_beginning_with_a_dash():
    """A bullet such as `- ghi chú` or a decimal comma `-1,5` gets a leading quote: the safe choice
    for a spreadsheet, a visible change to the user's own cell. Recorded as a trade-off."""
    data, _ = export_csv('h\n"- ghi chú","-1,5"\n'.encode(), HOME_COLUMN_MAP, {})
    assert records_of(data)[1][:2] == ["'- ghi chú", "'-1,5"]


# ---- Q7-30 .. : the route on the database ----------------------------------------------


CSV_HEAD = "Trang,Khu vực,Item,Nội dung,Nhãn,Desktop,Mobile,Ghi chú\n"


def csv_body(rows: int = 6) -> bytes:
    lines = [CSV_HEAD.rstrip("\n")]
    for n in range(rows):
        row = n + 2
        label = '"=HYPERLINK(""http://evil.test"",""x"")"' if n == 1 else f"Nhãn {row}"
        note = "-5" if n == 2 else ("@SUM(A1)" if n == 3 else "ghi chú")
        lines.append(f"Trang chủ,Khu {n // 3},Mục {row},Nội dung {row},{label},"
                     f"Không có/Sai,Không có/Sai,{note}")
    return ("﻿" + "\r\n".join(lines) + "\r\n").encode("utf-8")


def prepare_csv(world, rows: int = 6, filename: str = "danh-sach.csv") -> str:
    body, headers = multipart(world.project_id, csv_body(rows), filename)
    world.principal = UP
    upload = world.client.post(f"{BASE}/uploads", content=body, headers=headers).json()
    assert "upload_id" in upload, upload
    world.principal = CR
    created = world.client.post(BASE, json={
        "upload_id": upload["upload_id"], "sheet_name": "csv", "column_map": COLUMN_MAP,
        "target_url": ORIGIN + "/"})
    assert created.status_code == 201, created.text
    checklist_id = created.json()["id"]
    world.principal = AN
    assert analyze(world, checklist_id).status_code == 202
    consume(world, mixed())
    resolve(world, checklist_id, {})
    return checklist_id


def test_q7_30_a_csv_upload_comes_back_as_csv_with_the_six_strings_and_a_formula_guard(world):
    checklist_id = prepare_csv(world)
    approve(world, checklist_id)
    assert start(world, checklist_id).status_code == 202
    finish_score(world, outcomes({}))
    body = results(world, checklist_id).json()
    response = exported(world, checklist_id, VIEWER)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="danh-sach-ket-qua.csv"')
    assert response.content.startswith(b"\xef\xbb\xbf") and b"\r\n" in response.content
    rows = records_of(response.content)
    assert len(rows) == 7 and rows[0][:7] == CSV_HEAD.split(",")[:7]
    expected = {"pass": "Đạt", "fail": "Không có/Sai", "manual": "Cần kiểm tay",
                "error": "Lỗi chạy",
                "na": "Không áp dụng", "not_run": "Chưa chạy"}
    for row in body["rows"]:
        record = rows[row["row_no"] - 1]
        assert record[5] == expected[row["cells"]["desktop"]["status"]]
        assert record[6] == expected[row["cells"]["mobile"]["status"]]
        assert {record[5], record[6]} <= SIX
    assert rows[2][4] == "'=HYPERLINK(\"http://evil.test\",\"x\")"  # the user's own cell, guarded
    assert rows[3][7] == "-5" and rows[4][7] == "'@SUM(A1)"
    assert rows[1][3] == "Nội dung 2" and rows[1][2] == "Mục 2"
    with world.factory() as session:
        actions = list(session.scalars(select(AuditEventModel.action).where(
            AuditEventModel.entity_id == UUID(checklist_id))))
    assert "checklist.exported" in actions


def test_q7_31_the_agent_and_manual_rows_never_come_out_as_a_pass_over_http(world):
    checklist_id, _, _ = started(world)
    finish_score(world, outcomes({}))  # every runnable test passes
    rows = rows_of(world, checklist_id)
    agent, manual = rows[AGENT], rows[MANUAL]
    # no agent run exists before phase 9: the cell reads as not run, never as a pass
    first = sheet_cells(exported(world, checklist_id, VIEWER))
    assert first[f"F{agent}"] == "Chưa chạy" and first[f"G{manual}"] == "Cần kiểm tay"
    # the status phase 9 will write: an advisory, whatever the agent concluded
    with world.factory.begin() as session:
        row_id = session.scalar(select(ChecklistRowModel.id).where(
            ChecklistRowModel.checklist_id == UUID(checklist_id),
            ChecklistRowModel.row_no == agent))
        cell_row = session.scalar(select(ChecklistResultModel).where(
            ChecklistResultModel.row_id == row_id, ChecklistResultModel.viewport == "desktop"))
        cell_row.status = "agent_advisory"
    body = results(world, checklist_id).json()
    assert {r["row_no"]: r["cells"]["desktop"]["status"] for r in body["rows"]}[agent] == (
        "agent_advisory")
    written = sheet_cells(exported(world, checklist_id, VIEWER))
    for row in (agent, manual):
        assert written[f"F{row}"] == "Cần kiểm tay" and written[f"G{row}"] == "Cần kiểm tay"
    passed = [n for n in rows if written[f"F{n}"] == "Đạt"]
    assert passed and agent not in passed and manual not in passed
    assert {written[f"{c}{n}"] for n in rows for c in "FG"} <= SIX


def test_q7_32_refusals_a_missing_checklist_a_stranger_and_an_unapproved_plan(world):
    assert exported(world, uuid4(), VIEWER).status_code == 404
    checklist_id = prepare(world)
    world.tenant = OTHER_TENANT
    stranger = exported(world, checklist_id, OUTSIDER)  # no information about the 409 state leaks
    assert stranger.status_code == 404 and "no_results" not in stranger.text
    world.tenant = TENANT
    first = exported(world, checklist_id, VIEWER)
    assert (first.status_code, first.json()["detail"]["code"]) == (409, "no_results")
    assert decide(world, checklist_id, approved=False, reason="chưa đúng").status_code == 200
    assert exported(world, checklist_id, VIEWER).json()["detail"] == {"code": "no_results"}


def test_q7_33_a_stored_file_that_cannot_be_read_is_not_a_success(world, monkeypatch):
    checklist_id, _, _ = started(world)
    finish_score(world, outcomes({}))

    def gone(*_):
        raise ArtifactStorageError("checklist source read failed")

    monkeypatch.setattr(world.storage, "read_checklist_source", gone)
    response = exported(world, checklist_id, VIEWER)
    assert response.status_code == 503  # storage down is not "source_deleted": try again later
    del world.storage.read_checklist_source
    world.storage.objects[(TENANT, upload_of(world, checklist_id))] = b"\x00" * 3

    def bad_checksum(*_):
        raise ValueError("checklist source checksum verification failed")

    monkeypatch.setattr(world.storage, "read_checklist_source", bad_checksum)
    mismatch = exported(world, checklist_id, VIEWER)
    assert (mismatch.status_code, mismatch.json()["detail"]) == (409, {"code": "source_deleted"})


def test_q7_34_a_deleted_upload_row_is_source_deleted_and_nothing_is_audited_as_exported(world):
    checklist_id, _, _ = started(world)
    finish_score(world, outcomes({}))
    with world.factory.begin() as session:
        session.get(ChecklistUploadModel, upload_of(world, checklist_id)).state = "deleted"
    response = exported(world, checklist_id, VIEWER)
    assert (response.status_code, response.json()["detail"]) == (409, {"code": "source_deleted"})
    with world.factory() as session:
        actions = list(session.scalars(select(AuditEventModel.action).where(
            AuditEventModel.entity_id == UUID(checklist_id))))
        assert not [a for a in actions if a.startswith("checklist.exported")]
        assert session.get(ChecklistModel, UUID(checklist_id)) is not None


def test_q7_35_a_failed_row_is_written_as_fail_and_a_not_run_row_as_not_run_over_http(world):
    checklist_id, _, _ = started(world)
    rows = rows_of(world, checklist_id)
    finish_score(world, outcomes({f"r{rows[0]}@desktop": "fail", f"r{rows[0]}@mobile": "fail"}))
    written = sheet_cells(exported(world, checklist_id, VIEWER))
    assert written[f"F{rows[0]}"] == "Không có/Sai" and written[f"G{rows[0]}"] == "Không có/Sai"
    # every check row (including rows the model never saw) has something in both columns
    assert all(written[f"{c}{n}"] in SIX for n in rows for c in "FG")
