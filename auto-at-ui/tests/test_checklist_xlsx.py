"""Phase 1: reading a checklist (xlsx, csv) safely, and the pure rules around it."""

import hashlib
import io
import json
import os
import warnings
import zipfile
from itertools import product

import pytest
from application.checklist_xlsx import ReadLimits, open_source
from auto_at.contracts.checklist import ChecklistState, ColumnMap
from checklist_workbook import (
    EMPTY,
    HOME_COLUMN_MAP,
    Cell,
    Formula,
    Inline,
    Number,
    Rich,
    Sheet,
    build_workbook,
    home_workbook,
    zip_bytes,
)
from config import Settings
from domain.checklist import (
    ChecklistRejected,
    ChecklistTooLarge,
    InvalidTransition,
    RawSheet,
    build_rows,
    can_transition,
    plan_hash,
    transition,
)
from pydantic import ValidationError

LIMITS = ReadLimits.from_settings(Settings(_env_file=None))


def rows_of(data: bytes, column_map=HOME_COLUMN_MAP, sheet="Home", max_rows=500):
    source = open_source(data, "a.xlsx", None, LIMITS)
    return build_rows(source.read_sheet(sheet), column_map, max_rows=max_rows)


def reason(data: bytes, filename: str = "a.xlsx", limits: ReadLimits = LIMITS) -> str:
    """The `reject_reason` of a file, whichever step finds it (open, preview, or read)."""
    with pytest.raises(ChecklistRejected) as caught:
        open_source(data, filename, None, limits).previews()
    return caught.value.reason


# ---- acceptance 1: the Home-like oracle -----------------------------------------------------


def test_home_like_workbook_gives_196_rows_with_original_numbers_and_35_merged_contents():
    fixture = home_workbook()
    assert len(fixture.sheet.rows) + fixture.sheet.trailing_empty_rows > 1_000
    rows = rows_of(fixture.data)

    assert len(rows) == 196
    assert rows == fixture.expected
    assert [r.row_no for r in rows] == sorted({r.row_no for r in rows})
    assert len(fixture.receivers) == 35
    by_no = {r.row_no: r for r in rows}
    for row_no in fixture.receivers:
        assert by_no[row_no].content.startswith("Nội dung nhóm ")
    # The sheet itself leaves those cells empty: the value came from the merged range.
    assert all(fixture.sheet.rows[n - 1][3] is None for n in fixture.receivers)


def test_empty_rows_outside_a_merged_range_are_not_filled_and_spacers_are_not_rows():
    fixture = home_workbook()
    rows = {r.row_no: r for r in rows_of(fixture.data)}

    assert len(fixture.outside_merge_blank) == 3
    for row_no in fixture.outside_merge_blank:
        assert rows[row_no].content == ""  # a blind drag-down would have copied the group above
    spacers = [
        n for n, cells in enumerate(fixture.sheet.rows, start=1)
        if len(cells) == 8 and cells[2] is None and cells[7] is not None
    ]
    assert len(spacers) >= 4 and not set(spacers) & set(rows)
    assert 1 not in rows  # the header row carries text in the verdict columns


def test_inline_strings_give_the_same_rows_as_shared_strings():
    assert rows_of(home_workbook(shared=False).data) == home_workbook().expected


def test_previews_report_sheets_hidden_flag_header_and_row_count():
    fixture = home_workbook()
    previews = open_source(fixture.data, "a.xlsx", None, LIMITS).previews()

    assert [(p.name, p.hidden) for p in previews] == [("Home", False), ("Notes", True)]
    home = previews[0]
    assert home.header_row == 1 and home.header[:3] == ["Trang", "Khu vực", "Item"]
    assert len(home.header) == 8 and home.row_count > 196  # spacer notes count as rows
    assert previews[1].header == ["only", "a", "second sheet"] and previews[1].row_count == 0


# ---- cell kinds -------------------------------------------------------------------------------

KINDS_MAP = ColumnMap(header_row=1, item=0, content=1, result_desktop=2, result_mobile=3)


def test_shared_rich_inline_formula_and_number_cells_are_read_as_stored_values():
    sheet_rows: list[list[Cell]] = [
        ["Item", "Nội dung", "Desktop", "Mobile"],
        ["a", Rich(("Rich ", "text")), "x", None],
        [Inline("b"), Formula("SUM(1,2)", "cached value"), EMPTY, "y"],
        ["c", Number("42"), "  ", None],  # a whitespace-only verdict is empty: row not kept
        ["d", Formula("1+1", "2"), "w", EMPTY],
    ]
    rows = rows_of(build_workbook([Sheet("S", sheet_rows)]), KINDS_MAP, "S")

    assert [(r.row_no, r.item, r.content) for r in rows] == [
        (2, "a", "Rich text"),  # the phonetic run is not part of the text
        (3, "b", "cached value"),  # the stored result: the formula is never evaluated
        (5, "d", "2"),
    ]
    assert rows[0].orig_mobile == "" and rows[1].orig_desktop == ""


def test_cells_and_rows_without_references_are_placed_by_position():
    def inline(text: str) -> str:
        return f'<c t="inlineStr"><is><t>{text}</t></is></c>'

    sheet_xml = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        f"<row>{inline('Item')}{inline('C')}{inline('D')}{inline('M')}</row>"
        f"<row>{inline('one')}<c/><c t=\"b\"><v>1</v></c><c t=\"e\"><v>#N/A</v></c></row>"
        "</sheetData></worksheet>"
    )
    data = build_workbook([Sheet("S")], extra_entries={"xl/worksheets/sheet1.xml": sheet_xml})
    rows = rows_of(data, KINDS_MAP, "S")

    assert [(r.row_no, r.item, r.content, r.orig_desktop, r.orig_mobile) for r in rows] == [
        (2, "one", "", "TRUE", "#N/A")
    ]


def test_a_huge_merged_range_costs_only_the_rows_that_are_kept():
    sheet_rows: list[list[Cell]] = [
        ["Item", "Nội dung", "Desktop", "Mobile"],
        ["i1", "anchor", "x", "y"],
        ["i2", None, "x", "y"],
        ["i3", None, "x", "y"],
    ]
    data = build_workbook([Sheet("S", sheet_rows, merges=["B2:B1048576", "J1:XFD1048576"])])

    assert [r.content for r in rows_of(data, KINDS_MAP, "S")] == ["anchor", "anchor", "anchor"]


# ---- column map and row rules ----------------------------------------------------------------


def test_column_map_needs_every_required_role_and_distinct_columns():
    valid = {"header_row": 1, "item": 0, "content": 1, "result_desktop": 2, "result_mobile": 3}
    for broken in (
        {k: v for k, v in valid.items() if k != "result_mobile"},  # no mobile result
        valid | {"result_mobile": 2},  # two roles on one column
        valid | {"note": 4},  # not a role of this contract
    ):
        with pytest.raises(ValidationError):
            ColumnMap.model_validate(broken)
    mapped = ColumnMap(header_row=2, item=0, content=1, result_desktop=2, result_mobile=3, page=4)
    assert [role.value for role in mapped.columns()] == [
        "page", "item", "content", "result_desktop", "result_mobile"
    ]


def test_a_column_outside_the_sheet_is_rejected():
    wide = ColumnMap(header_row=1, item=0, content=1, result_desktop=5, result_mobile=40)
    with pytest.raises(ChecklistRejected) as caught:
        rows_of(home_workbook().data, wide)
    assert caught.value.reason == "column_out_of_range"


def test_too_many_rows_and_no_check_rows_are_rejected_with_a_reason():
    data = home_workbook().data
    with pytest.raises(ChecklistRejected) as caught:
        rows_of(data, max_rows=195)
    assert caught.value.reason == "too_many_rows"
    below = ColumnMap(header_row=500, item=2, content=3, result_desktop=5, result_mobile=6)
    with pytest.raises(ChecklistRejected) as caught:
        rows_of(data, below)
    assert caught.value.reason == "no_check_rows"


def test_header_row_moves_the_first_data_row():
    shifted: list[list[Cell]] = [["Bảng kiểm"], ["Item", "N", "D", "M"], ["i", "c", "d", "m"]]
    lower = ColumnMap(header_row=2, item=0, content=1, result_desktop=2, result_mobile=3)

    assert [r.row_no for r in rows_of(build_workbook([Sheet("S", shifted)]), lower, "S")] == [3]


def test_unknown_sheet_is_rejected():
    source = open_source(home_workbook().data, "a.xlsx", None, LIMITS)
    with pytest.raises(ChecklistRejected) as caught:
        source.read_sheet("Missing")
    assert caught.value.reason == "sheet_not_found"


# ---- untrusted files --------------------------------------------------------------------------

DOCTYPE = '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY a "aaaa">]><r>&a;</r>'


def workbook_with(entries: dict[str, bytes | str] | None = None) -> bytes:
    return build_workbook(
        [Sheet("Home", [["Item", "N", "D", "M"], ["i", "c", "d", "m"]])], extra_entries=entries
    )


@pytest.mark.parametrize(
    ("data", "filename", "expected"),
    [
        pytest.param(b"x" * 10, "a.xlsx", "not_zip_or_csv", id="not a zip"),
        pytest.param(b"hello", "notes.txt", "not_zip_or_csv", id="text file"),
        pytest.param(b"\xd0\xcf\x11\xe0" + b"\x00" * 64, "old.xls", "not_zip_or_csv", id="ole"),
        pytest.param(b"PK\x03\x04garbage", "a.xlsx", "zip_corrupt", id="corrupt zip"),
        pytest.param(zip_bytes({"readme.txt": "x"}), "a.xlsx", "not_a_workbook", id="no workbook"),
        pytest.param(workbook_with(), "book.xlsm", "macro_workbook", id="xlsm extension"),
        pytest.param(
            workbook_with({"xl/vbaProject.bin": b"\x00" * 8}), "a.xlsx", "macro_workbook",
            id="vba bin",
        ),
        pytest.param(
            workbook_with({"[Content_Types].xml": '<Types ct="macroEnabled.main+xml"/>'}),
            "a.xlsx", "macro_workbook", id="macro content type",
        ),
        pytest.param(
            workbook_with({"xl/externalLinks/externalLink1.xml": "<externalLink/>"}),
            "a.xlsx", "external_links", id="external links",
        ),
        pytest.param(
            workbook_with({"a/b.xml": DOCTYPE}), "a.xlsx", "xml_doctype", id="doctype utf-8"
        ),
        pytest.param(
            workbook_with({"a/b.xml": DOCTYPE.encode("utf-16")}), "a.xlsx", "xml_doctype",
            id="doctype utf-16 with bom",
        ),
        pytest.param(
            workbook_with({"a/b.xml": DOCTYPE.encode("utf-16-be")}), "a.xlsx", "xml_doctype",
            id="doctype utf-16 be without bom",
        ),
        pytest.param(
            workbook_with({"a/b.xml": DOCTYPE.encode("utf-32-le")}), "a.xlsx", "xml_doctype",
            id="doctype utf-32",
        ),
        pytest.param(
            workbook_with({"a/_rels/c.rels": '<!ENTITY x "y">'}), "a.xlsx", "xml_doctype",
            id="entity in a rels entry",
        ),
        pytest.param(
            workbook_with({"xl/sharedStrings.xml": DOCTYPE}), "a.xlsx", "xml_doctype",
            id="doctype in shared strings",
        ),
        pytest.param(
            workbook_with({"xl/worksheets/sheet1.xml": "<worksheet><sheetData></worksheet>"}),
            "a.xlsx", "xml_malformed", id="malformed sheet",
        ),
        pytest.param(
            workbook_with({"a/zeros.bin": b"\x00" * 10_000_000}), "a.xlsx", "zip_bomb_ratio",
            id="compression ratio over 100",
        ),
        pytest.param(
            workbook_with({f"p/{i}.txt": "a" for i in range(500)}), "a.xlsx",
            "zip_too_many_entries", id="more than 500 entries",
        ),
        pytest.param(
            workbook_with({"XL/VBAPROJECT.BIN": b"1"}), "a.xlsx", "macro_workbook",
            id="macro entry hidden by case",
        ),
    ],
)
def test_unsafe_or_unsupported_files_are_rejected_with_one_reason_each(data, filename, expected):
    assert reason(data, filename) == expected


def test_an_oversized_upload_is_rejected_as_too_large():
    small = ReadLimits(1_000, 500, 50 * 1024 * 1024, 100)
    with pytest.raises(ChecklistTooLarge):
        open_source(home_workbook().data, "a.xlsx", None, small)
    assert ChecklistTooLarge().reason == "too_large"


def test_uncompressed_total_over_the_cap_is_rejected_before_anything_is_read():
    limits = ReadLimits(5_000_000, 500, 1_000, 100)
    assert reason(home_workbook().data, limits=limits) == "zip_too_large_uncompressed"


def test_the_synthetic_home_sheet_is_accepted_and_stays_under_the_ratio():
    with zipfile.ZipFile(io.BytesIO(home_workbook().data)) as archive:
        ratios = [i.file_size / max(i.compress_size, 1) for i in archive.infolist()]
    assert max(ratios) < 100


def test_encrypted_entry_flag_is_rejected():
    data = bytearray(workbook_with())
    start = 0
    while (start := data.find(b"PK\x01\x02", start)) != -1:
        data[start + 8] |= 0x1  # general purpose bit 0 in the central directory header
        start += 4
    assert reason(bytes(data)) == "zip_encrypted"


def test_duplicate_entry_names_are_rejected():
    buffer = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("xl/workbook.xml", "<workbook/>")
            archive.writestr("xl/workbook.xml", "<workbook/>")
    assert reason(buffer.getvalue()) == "zip_duplicate_entry"


# ---- csv ----------------------------------------------------------------------------------------

CSV_MAP = ColumnMap(header_row=1, item=0, content=1, result_desktop=2, result_mobile=3)


def test_csv_with_bom_vietnamese_and_commas_inside_quotes():
    text = (
        "Item,Nội dung,Desktop,Mobile\r\n"
        'Nút "Tải về","a, b, c",Không có/Sai,\r\n'
        '"Ảnh\nbìa",Hiển thị đủ,,Không có/Sai\r\n'
    )
    data = b"\xef\xbb\xbf" + text.encode("utf-8")
    source = open_source(data, "list.csv", "text/csv", LIMITS)
    rows = build_rows(source.read_sheet("csv"), CSV_MAP, max_rows=500)

    assert [(r.row_no, r.item, r.content) for r in rows] == [
        (2, 'Nút "Tải về"', "a, b, c"),
        (3, "Ảnh\nbìa", "Hiển thị đủ"),
    ]
    preview = source.previews()[0]
    assert (preview.name, preview.hidden, preview.header_row) == ("csv", False, 1)
    assert preview.row_count == 2
    assert preview.header == ["Item", "Nội dung", "Desktop", "Mobile"]


def test_csv_text_is_never_evaluated():
    source = open_source(b"Item,N,D,M\n=1+1,@SUM(A1),x,y\n", "a.csv", None, LIMITS)
    row = build_rows(source.read_sheet("csv"), CSV_MAP, max_rows=500)[0]
    assert (row.item, row.content) == ("=1+1", "@SUM(A1)")


@pytest.mark.parametrize(
    ("data", "filename", "expected"),
    [
        pytest.param(b"\xff\xfeI\x00t\x00", "a.csv", "csv_not_utf8", id="utf-16 csv"),
        pytest.param(b"Item,N\nx\x00y,z\n", "a.csv", "csv_malformed", id="nul byte"),
        pytest.param(b"Item," + b"x" * 200_000, "a.csv", "csv_malformed", id="field too long"),
        pytest.param(b"Item,N\n", "a.dat", "not_zip_or_csv", id="unknown extension"),
    ],
)
def test_bad_csv_is_rejected_with_a_reason(data, filename, expected):
    assert reason(data, filename) == expected


def test_csv_over_the_row_limit_is_rejected():
    source = open_source(b"Item,N,D,M\n" + b"i,c,d,m\n" * 501, "a.csv", None, LIMITS)
    with pytest.raises(ChecklistRejected) as caught:
        build_rows(source.read_sheet("csv"), CSV_MAP, max_rows=500)
    assert caught.value.reason == "too_many_rows"


def test_csv_has_one_sheet_with_a_fixed_name():
    source = open_source(b"Item,N,D,M\n", "x.csv", None, LIMITS)
    with pytest.raises(ChecklistRejected):
        source.read_sheet("Sheet1")


# ---- state machine, plan hash, raw sheet -----------------------------------------------------

S = ChecklistState
EDGES = {
    (S.PARSED, S.ANALYZING),
    (S.ANALYZING, S.ANALYZED), (S.ANALYZING, S.PARSED),
    (S.ANALYZED, S.RESOLVED),
    (S.RESOLVED, S.APPROVED), (S.RESOLVED, S.ANALYZED),
    (S.APPROVED, S.RUNNING), (S.APPROVED, S.ANALYZED),
    (S.RUNNING, S.DONE),
    (S.DONE, S.RUNNING), (S.DONE, S.ANALYZED),
    # D18: planning again
    (S.ANALYZED, S.ANALYZING), (S.RESOLVED, S.ANALYZING),
    (S.APPROVED, S.ANALYZING), (S.DONE, S.ANALYZING),
}


def test_the_state_machine_has_exactly_the_edges_of_the_plan():
    assert {(a, b) for a, b in product(S, S) if can_transition(a, b)} == EDGES
    assert transition(S.PARSED, S.ANALYZING) is S.ANALYZING
    with pytest.raises(InvalidTransition) as caught:
        transition(S.RUNNING, S.ANALYZED)  # editing rows while running is a 409
    assert caught.value.code == "invalid_transition"


def test_plan_hash_is_canonical_order_free_and_sensitive_to_every_input():
    plans = [{"row_no": 3, "row_class": "manual"}, {"row_no": 2, "row_class": "check", "n": 1}]
    column_map = {"header_row": 1, "item": 0}
    base = plan_hash(plans, "https://a.test/", column_map)

    canonical = json.dumps(
        {"plans": [plans[1], plans[0]], "target_url": "https://a.test/", "column_map": column_map},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    assert base == hashlib.sha256(canonical.encode()).hexdigest()
    assert plan_hash(plans[::-1], "https://a.test/", {"item": 0, "header_row": 1}) == base
    assert plan_hash(plans[:1], "https://a.test/", column_map) != base
    assert plan_hash(plans, "https://a.test/x", column_map) != base
    assert plan_hash(plans, "https://a.test/", {**column_map, "item": 1}) != base
    assert plan_hash([{**plans[0], "row_class": "check"}, plans[1]], "https://a.test/",
                     column_map) != base


def test_raw_sheet_width_and_first_row():
    sheet = RawSheet("s", False, {5: {2: "x"}, 3: {7: "y"}, 9: {}})
    assert (sheet.width, sheet.first_row()) == (8, 3)
    empty = RawSheet("e", False, {})
    assert (empty.width, empty.first_row()) == (0, None)


# ---- the real workbook, when one is provided outside the repository ----------------------------

SAMPLE = os.environ.get("CHECKLIST_SAMPLE_XLSX")


@pytest.mark.skipif(not SAMPLE, reason="CHECKLIST_SAMPLE_XLSX is not set")
def test_real_home_sheet_reads_196_rows_and_35_merged_contents():
    """Column layout of the sample: B page, C area, D content, E item, F desktop, G mobile."""
    path = SAMPLE or ""
    with open(path, "rb") as handle:
        data = handle.read()
    source = open_source(data, os.path.basename(path), None, LIMITS)
    home = next(p for p in source.previews() if p.name == "Home")
    mapping = ColumnMap(
        header_row=home.header_row or 1, page=1, area=2, content=3, item=4,
        result_desktop=5, result_mobile=6,
    )
    sheet = source.read_sheet("Home")
    rows = build_rows(sheet, mapping, max_rows=500)

    assert len(rows) == 196
    received = [r for r in rows if not sheet.cells[r.row_no].get(3, "").strip() and r.content]
    assert len(received) == 35
