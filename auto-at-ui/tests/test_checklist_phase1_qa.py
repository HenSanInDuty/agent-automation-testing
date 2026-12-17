# ruff: noqa: F811  (the imported `world` fixture is re-used as a test argument)
"""QA (phase 1, round 1): gaps found in the developer tests, checked end to end over HTTP.

The developer tests prove each refusal at the parser level and only four of them over HTTP; the
rule in the plan is "every refused file: 422 + a fixed reject_reason + no row written", so each
unsafe file is sent through the real route here and all six tables are counted.
"""

import io
import threading
import zipfile

import pytest
from application.checklist_xlsx import ReadLimits, open_source
from checklist_workbook import Sheet, build_workbook, home_workbook
from config import Settings
from domain.checklist import ChecklistRejected
from infrastructure.persistence.models import (
    AuditEventModel,
    ChecklistAnalysisModel,
    ChecklistApprovalModel,
    ChecklistModel,
    ChecklistResultModel,
    ChecklistRowModel,
    ChecklistUploadModel,
)
from sqlalchemy import func, select
from test_checklist_routes import (  # noqa: F401  (fixtures and helpers shared with phase 1)
    BASE,
    VIEWER,
    create,
    multipart,
    upload,
    world,
)

pytest_plugins = ["vision_trace_fixtures"]

SIX_TABLES = (
    ChecklistUploadModel, ChecklistModel, ChecklistRowModel, ChecklistAnalysisModel,
    ChecklistApprovalModel, ChecklistResultModel,
)
SMALL = [["Item", "N", "D", "M"], ["i", "c", "d", "m"]]
DOCTYPE = '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY a "aaaa">]><r>&a;</r>'


def all_rows(world) -> dict[str, int]:
    with world.factory() as session:
        return {m.__tablename__: session.scalar(select(func.count()).select_from(m))
                for m in SIX_TABLES}


def wb(extra=None, **kwargs) -> bytes:
    return build_workbook([Sheet("Home", SMALL)], extra_entries=extra, **kwargs)


# ---- Q-REJ: every refusal named in the plan, through the real route ----------------------------

REFUSALS = [
    pytest.param(wb(), "book.xlsm", "macro_workbook", id="xlsm"),
    pytest.param(wb({"xl/vbaProject.bin": b"\0" * 8}), "a.xlsx", "macro_workbook", id="vbaProject"),
    pytest.param(
        wb({"xl/externalLinks/e1.xml": "<x/>"}), "a.xlsx", "external_links", id="external"),
    pytest.param(wb({"z/zeros.bin": b"\0" * 12_000_000}), "a.xlsx", "zip_bomb_ratio", id="bomb"),
    pytest.param(wb({f"p/{i}.txt": "a" for i in range(500)}), "a.xlsx",
                 "zip_too_many_entries", id="501+ entries"),
    pytest.param(wb({"a/b.xml": DOCTYPE}), "a.xlsx", "xml_doctype", id="DOCTYPE utf8"),
    pytest.param(wb({"a/b.xml": DOCTYPE.encode("utf-16")}), "a.xlsx", "xml_doctype", id="utf16"),
    pytest.param(wb({"a/b.xml": DOCTYPE.encode("utf-16-le")}), "a.xlsx", "xml_doctype",
                 id="utf16-le no bom"),
    pytest.param(wb({"a/b.xml": '<!ENTITY x SYSTEM "file:///etc/passwd">'}), "a.xlsx",
                 "xml_doctype", id="ENTITY only"),
    pytest.param(b"", "a.xlsx", "not_zip_or_csv", id="empty file"),
    pytest.param(b"%PDF-1.4 hello", "a.xlsx", "not_zip_or_csv", id="pdf as xlsx"),
    pytest.param(b"\xd0\xcf\x11\xe0" + b"\0" * 64, "a.xls", "not_zip_or_csv", id="ole xls"),
]


@pytest.mark.parametrize(("data", "filename", "reason"), REFUSALS)
def test_every_refused_file_is_422_with_a_fixed_reason_and_writes_nothing(
    world, data, filename, reason
):
    response = upload(world, data, filename)
    assert response.status_code == 422, response.text
    assert response.json()["detail"] == {"reject_reason": reason}
    assert all(count == 0 for count in all_rows(world).values()), all_rows(world)
    assert world.storage.objects == {}
    with world.factory() as session:
        assert list(session.scalars(select(AuditEventModel.action))) == [
            f"checklist.upload_rejected:{reason}"
        ]


def test_a_refused_file_does_not_block_the_same_bytes_later_as_a_duplicate(world):
    bad = wb(), "x.xlsm"
    assert upload(world, *bad).status_code == 422
    assert upload(world, *bad).status_code == 422  # still 422, never 409: nothing was stored


# ---- Q-SIZE: the real defaults, not a lowered cap ----------------------------------------------


def test_default_cap_is_five_mebibytes_and_the_boundary_is_exact(world):
    cap = 5 * 1024 * 1024
    assert world.settings.checklist_upload_max_bytes == cap
    line = b"a,b,c,d\n"
    exact = line * (cap // len(line))
    assert len(exact) == cap
    assert upload(world, exact, "exact.csv").status_code == 201  # == cap is allowed
    over = exact + b"x"
    response = upload(world, over, "over.csv")
    assert response.status_code == 413
    assert response.json()["detail"] == {"reject_reason": "too_large"}
    assert rows_count(world) == 1  # only the exact one


def rows_count(world) -> int:
    return all_rows(world)["checklist_uploads"]


# ---- Q-LIM: boundaries of the numeric limits ---------------------------------------------------

LIMITS = ReadLimits.from_settings(Settings(_env_file=None))


def entries_of(data: bytes) -> int:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return len(archive.infolist())


def test_entry_count_limit_500_is_accepted_and_501_is_refused():
    base = entries_of(wb())
    at_limit = wb({f"p/{i}.txt": "a" for i in range(500 - base)})
    assert entries_of(at_limit) == 500
    open_source(at_limit, "a.xlsx", None, LIMITS).previews()
    over = wb({f"p/{i}.txt": "a" for i in range(501 - base)})
    assert entries_of(over) == 501
    with pytest.raises(ChecklistRejected) as caught:
        open_source(over, "a.xlsx", None, LIMITS).previews()
    assert caught.value.reason == "zip_too_many_entries"


def test_row_limit_500_is_accepted_and_501_is_refused_for_xlsx_over_http(world):
    ok = upload(world, home_workbook(check_rows=500, trailing_empty=3).data).json()
    created = create(world, ok["upload_id"])
    assert created.status_code == 201 and created.json()["row_count"] == 500
    over = upload(world, home_workbook(check_rows=501, trailing_empty=3).data).json()
    response = create(world, over["upload_id"])
    assert (response.status_code, response.json()["detail"]) == (
        422, {"reject_reason": "too_many_rows"})
    counts = all_rows(world)
    assert (counts["checklists"], counts["checklist_rows"]) == (1, 500)


# ---- Q-ROUTE: odd inputs the route must answer, never 500 --------------------------------------


def test_listing_the_uploads_collection_is_a_controlled_error_not_a_checklist_id(world):
    status = world.client.get(f"{BASE}/uploads").status_code
    assert status in (404, 405, 422)


def test_a_viewer_can_read_but_not_upload_create_or_delete(world):
    uploaded = upload(world, home_workbook(trailing_empty=1).data).json()
    checklist = create(world, uploaded["upload_id"]).json()
    world.principal = VIEWER
    assert world.client.get(f"{BASE}/{checklist['id']}").status_code == 200
    assert upload(world, home_workbook(check_rows=4, trailing_empty=1).data).status_code == 404
    assert create(world, uploaded["upload_id"]).status_code == 404
    assert world.client.delete(f"{BASE}/uploads/{uploaded['upload_id']}").status_code == 404


def test_vietnamese_and_hostile_file_names_are_kept_safe(world):
    data = home_workbook(trailing_empty=1).data
    response = upload(world, data, "Bảng kiểm ../../etc/passwd Ảnh.xlsx")
    assert response.status_code == 201
    name = response.json()["filename"]
    assert "/" not in name and "\\" not in name and ".." not in name
    with world.factory() as session:
        key = session.scalar(select(ChecklistUploadModel.storage_key))
    assert key.endswith(f"/checklists/{response.json()['upload_id']}/source.bin")
    assert ".." not in key and "passwd" not in key


def test_csv_upload_over_http_with_vietnamese_content_creates_rows(world):
    text = "Item,Nội dung,Desktop,Mobile\nNút Tải về,Hiển thị đủ,Không có/Sai,\n"
    uploaded = upload(world, b"\xef\xbb\xbf" + text.encode(), "danh sách.csv")
    assert uploaded.status_code == 201
    sheet = uploaded.json()["sheets"][0]
    assert sheet["name"] == "csv"
    cmap = {"header_row": 1, "item": 0, "content": 1, "result_desktop": 2, "result_mobile": 3}
    created = create(world, uploaded.json()["upload_id"], sheet_name="csv", column_map=cmap)
    assert created.status_code == 201 and created.json()["row_count"] == 1
    rows = world.client.get(f"{BASE}/{created.json()['id']}/rows").json()["items"]
    assert rows[0]["content"] == "Hiển thị đủ" and rows[0]["orig_desktop"] == "Không có/Sai"


def test_different_sheets_of_one_upload_make_two_checklists_and_each_is_idempotent(world):
    data = build_workbook([
        Sheet("Home", SMALL), Sheet("Other", SMALL),
    ])
    uploaded = upload(world, data).json()
    cmap = {"header_row": 1, "item": 0, "content": 1, "result_desktop": 2, "result_mobile": 3}
    first = create(world, uploaded["upload_id"], column_map=cmap)
    other = create(world, uploaded["upload_id"], column_map=cmap, sheet_name="Other")
    again = create(world, uploaded["upload_id"], column_map=cmap, sheet_name="Other")
    assert (first.status_code, other.status_code, again.status_code) == (201, 201, 200)
    assert first.json()["id"] != other.json()["id"] == again.json()["id"]
    assert all_rows(world)["checklists"] == 2


def test_parallel_posts_for_one_sheet_end_with_exactly_one_checklist(world):
    uploaded = upload(world, home_workbook(trailing_empty=1).data).json()
    codes: list[int] = []

    def go():
        codes.append(create(world, uploaded["upload_id"]).status_code)

    threads = [threading.Thread(target=go) for _ in range(4)]
    [t.start() for t in threads]
    [t.join(60) for t in threads]
    counts = all_rows(world)
    assert (counts["checklists"], counts["checklist_rows"]) == (1, 196), codes
    assert sorted(codes)[0] in (200, 201) and all(c in (200, 201, 409) for c in codes), codes


def test_a_missing_csrf_token_is_403_even_for_a_cookie_session_on_a_valid_body(world):
    uploaded = upload(world, home_workbook(trailing_empty=1).data).json()
    body, headers = multipart(world.project_id, b"a,b\n", "a.csv")
    cookie = {"Cookie": "auto_at_session=t"}
    response = world.client.post(f"{BASE}/uploads", content=body, headers=headers | cookie)
    assert response.status_code == 403
    response = world.client.delete(f"{BASE}/uploads/{uploaded['upload_id']}", headers=cookie)
    assert response.status_code == 403
    assert all_rows(world)["checklist_uploads"] == 1
