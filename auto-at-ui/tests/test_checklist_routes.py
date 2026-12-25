"""Phase 1: `/api/v1/checklists` over HTTP, on the disposable PostgreSQL fixture.

Two accounts act in the world: `uploader-1` (contributor) and `reviewer-1` (reviewer, who may read
but not upload); phase 6 reuses the pair for the "approver is not the author" rule.
"""

import hashlib
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from api.v1.dependencies import checklists as dependency
from api.v1.dependencies.authorization import current_principal, current_tenant
from api.v1.routes import checklists as routes
from application.checklist_map import merge_viewports, sanitise_scan
from checklist_workbook import HOME_COLUMN_MAP, Sheet, build_workbook, home_workbook, zip_bytes
from config import Settings, get_settings
from domain.authorization import Principal, Role
from fastapi.testclient import TestClient
from infrastructure.persistence.models import (
    AuditEventModel,
    Base,
    ChecklistModel,
    ChecklistRowModel,
    ChecklistUploadModel,
    ProjectExecutionPolicyModel,
    ProjectModel,
)
from main import app
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker
from test_checklist_map import MAP, NOW, el, request, scan
from test_checklist_upload import FakeStorage

pytest_plugins = ["vision_trace_fixtures"]

TENANT, OTHER_TENANT = "tenant-a", "tenant-b"
ORIGIN = "https://shop.test"
SETTINGS = Settings(_env_file=None, codex_bridge_enabled=False)
BASE = "/api/v1/checklists"
COLUMN_MAP = HOME_COLUMN_MAP.model_dump(mode="json", exclude_none=True)
CSV_LINE = b"a,b\n"


def account(subject: str, role: Role, tenant: str = TENANT) -> Principal:
    return Principal(subject, {tenant: frozenset({role})}, {})


UPLOADER = account("uploader-1", Role.CONTRIBUTOR)
REVIEWER = account("reviewer-1", Role.REVIEWER)
VIEWER = account("viewer-1", Role.VIEWER)
OUTSIDER = account("outsider-1", Role.TENANT_ADMIN, OTHER_TENANT)


def multipart(project_id, data: bytes, filename: str = "list.xlsx") -> tuple[bytes, dict[str, str]]:
    boundary = "----checklist" + uuid4().hex
    disposition = "Content-Disposition: form-data"
    body = (
        f'--{boundary}\r\n{disposition}; name="project_id"\r\n\r\n{project_id}\r\n'
        f'--{boundary}\r\n{disposition}; name="file"; filename="{filename}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    return body, {"Content-Type": f"multipart/form-data; boundary={boundary}"}


@pytest.fixture
def world(disposable_database, monkeypatch):
    Base.metadata.create_all(disposable_database)
    factory = sessionmaker(bind=disposable_database, expire_on_commit=False)
    project_id = uuid4()
    with factory.begin() as session:
        session.add(ProjectModel(
            id=project_id, tenant_id=TENANT, name="Shop", default_target="web_ui"))
        session.flush()
        session.add(ProjectExecutionPolicyModel(
            project_id=project_id, tenant_id=TENANT, allowed_origins=[ORIGIN]))
    storage = FakeStorage()
    state = SimpleNamespace(
        factory=factory, project_id=project_id, storage=storage, tenant=TENANT,
        principal=UPLOADER, settings=SETTINGS,
    )
    monkeypatch.setattr(dependency, "create_session_factory", lambda _settings: factory)
    app.dependency_overrides[current_tenant] = lambda: state.tenant
    app.dependency_overrides[current_principal] = lambda: state.principal
    app.dependency_overrides[get_settings] = lambda: state.settings
    app.dependency_overrides[dependency.checklist_store] = lambda: state.storage
    with TestClient(app, raise_server_exceptions=False) as client:
        state.client = client
        yield state
    app.dependency_overrides.clear()


def rows_in(world, model) -> int:
    with world.factory() as session:
        return session.scalar(select(func.count()).select_from(model))


def audits(world) -> list[str]:
    with world.factory() as session:
        return list(session.scalars(select(AuditEventModel.action)))


def upload(world, data: bytes, filename: str = "list.xlsx", **kwargs):
    body, headers = multipart(world.project_id, data, filename)
    return world.client.post(f"{BASE}/uploads", content=body, headers=headers, **kwargs)


def create(world, upload_id, **overrides):
    payload = {"upload_id": upload_id, "sheet_name": "Home", "column_map": COLUMN_MAP,
               "target_url": ORIGIN + "/"} | overrides
    return world.client.post(BASE, json=payload)


# ---- the happy path ----------------------------------------------------------------------------


def test_upload_create_list_get_and_rows(world):
    fixture = home_workbook()
    response = upload(world, fixture.data)
    assert response.status_code == 201
    body = response.json()
    assert body["filename"] == "list.xlsx"
    home, notes = body["sheets"]
    assert (home["name"], home["hidden"], home["header_row"], home["row_count"] > 196) == (
        "Home", False, 1, True)
    assert home["header"][:3] == ["Trang", "Khu vực", "Item"] and notes["hidden"] is True

    created = create(world, body["upload_id"])
    assert created.status_code == 201
    checklist = created.json()
    assert (checklist["state"], checklist["row_count"], checklist["class_counts"]) == (
        "parsed", 196, {"unclassified": 196})
    assert checklist["status_counts"] == {} and checklist["plan_hash"] is None
    assert checklist["column_map"] == COLUMN_MAP and checklist["created_by"] == "uploader-1"

    again = create(world, body["upload_id"])  # same upload and sheet: the same checklist
    assert again.status_code == 200 and again.json()["id"] == checklist["id"]
    assert rows_in(world, ChecklistModel) == 1 and rows_in(world, ChecklistRowModel) == 196

    listed = world.client.get(BASE, params={"project_id": str(world.project_id)}).json()
    assert listed["total"] == 1 and listed["items"][0]["id"] == checklist["id"]
    assert listed["items"][0]["row_count"] == 196
    detail = world.client.get(f"{BASE}/{checklist['id']}").json()
    assert detail["row_count"] == 196

    author = {"is_author": True, "can_edit": True, "can_decide": False, "can_run": True,
              "second_person_required": False}
    assert checklist["filename"] == detail["filename"] == "list.xlsx"
    assert listed["items"][0]["filename"] == "list.xlsx" and "viewer" not in listed["items"][0]
    assert checklist["viewer"] == detail["viewer"] == author

    rows = world.client.get(f"{BASE}/{checklist['id']}/rows").json()
    assert rows["total"] == 196
    first = rows["items"][0]
    assert first["row_no"] == fixture.expected[0].row_no and first["item"] == "Item 2"
    assert first["plan"] is None and first["resolve"] is None
    merged = {r["row_no"]: r for r in rows["items"]}[fixture.receivers[0]]
    assert merged["content"].startswith("Nội dung nhóm")
    assert audits(world).count("checklist.uploaded") == 1


def test_a_reviewer_reads_what_a_contributor_uploaded_but_cannot_upload(world):
    uploaded = upload(world, home_workbook(trailing_empty=1).data).json()
    checklist = create(world, uploaded["upload_id"]).json()

    world.principal = REVIEWER
    detail = world.client.get(f"{BASE}/{checklist['id']}")
    assert detail.status_code == 200
    assert detail.json()["viewer"] == {
        "is_author": False, "can_edit": False, "can_decide": True, "can_run": False,
        "second_person_required": False}
    assert world.client.get(f"{BASE}/{checklist['id']}/rows").status_code == 200
    listed = world.client.get(BASE, params={"project_id": str(world.project_id)})
    assert listed.status_code == 200 and listed.json()["total"] == 1
    assert listed.json()["second_person_required"] is False
    other = home_workbook(name="Home", check_rows=5, trailing_empty=1).data
    assert upload(world, other).status_code == 404
    assert create(world, uploaded["upload_id"]).status_code == 404
    assert world.client.delete(f"{BASE}/uploads/{uploaded['upload_id']}").status_code == 404
    assert rows_in(world, ChecklistUploadModel) == 1


def test_a_viewer_reads_the_checklist_with_every_capability_off(world):
    uploaded = upload(world, home_workbook(trailing_empty=1).data).json()
    checklist = create(world, uploaded["upload_id"]).json()

    world.principal = VIEWER
    response = world.client.get(f"{BASE}/{checklist['id']}")
    assert response.status_code == 200
    assert response.json()["viewer"] == {
        "is_author": False, "can_edit": False, "can_decide": False, "can_run": False,
        "second_person_required": False}


# ---- refusals ----------------------------------------------------------------------------------


def test_another_tenant_and_unknown_ids_are_404(world):
    uploaded = upload(world, home_workbook(trailing_empty=1).data).json()
    checklist = create(world, uploaded["upload_id"]).json()

    world.principal, world.tenant = OUTSIDER, OTHER_TENANT
    other = home_workbook(check_rows=5, trailing_empty=1).data
    assert upload(world, other).status_code == 404  # the project belongs to tenant-a
    assert world.client.get(f"{BASE}/{checklist['id']}").status_code == 404
    assert world.client.get(f"{BASE}/{checklist['id']}/rows").status_code == 404
    assert create(world, uploaded["upload_id"]).status_code == 404
    assert world.client.delete(f"{BASE}/uploads/{uploaded['upload_id']}").status_code == 404
    listed = world.client.get(BASE, params={"project_id": str(world.project_id)})
    assert listed.status_code == 404

    world.principal, world.tenant = UPLOADER, TENANT
    assert world.client.get(f"{BASE}/{uuid4()}").status_code == 404
    assert upload(world, other).status_code == 201  # tenant-a still works


def test_same_file_is_409_with_the_existing_id_until_it_is_deleted(world):
    data = home_workbook(trailing_empty=1).data
    first = upload(world, data).json()
    clash = upload(world, data)
    assert clash.status_code == 409
    assert clash.json()["detail"] == {"code": "duplicate_upload", "upload_id": first["upload_id"]}

    assert world.client.delete(f"{BASE}/uploads/{first['upload_id']}").status_code == 204
    assert world.client.delete(f"{BASE}/uploads/{first['upload_id']}").status_code == 204
    assert world.storage.objects == {}
    assert upload(world, data).status_code == 201
    assert create(world, first["upload_id"]).json()["detail"] == {"code": "source_deleted"}
    assert create(world, first["upload_id"]).status_code == 409


@pytest.mark.parametrize(
    ("data", "filename", "reason"),
    [
        (zip_bytes({"xl/vbaProject.bin": b"x"}), "a.xlsx", "macro_workbook"),
        (build_workbook([Sheet("S", [["a"]])], extra_entries={"a/b.xml": "<!DOCTYPE a><a/>"}),
         "a.xlsx", "xml_doctype"),
        (b"just text", "a.xlsx", "not_zip_or_csv"),
        (b"\xff\xfe", "a.csv", "csv_not_utf8"),
    ],
    ids=["macro", "doctype", "not a zip", "bad csv"],
)
def test_refused_file_is_422_with_its_reason_and_leaves_only_an_audit(
    world, data, filename, reason
):
    response = upload(world, data, filename)
    assert response.status_code == 422
    assert response.json()["detail"] == {"reject_reason": reason}
    assert rows_in(world, ChecklistUploadModel) == 0 and world.storage.objects == {}
    assert audits(world) == [f"checklist.upload_rejected:{reason}"]


def test_oversized_upload_is_413_on_every_path(world):
    world.settings = Settings(
        _env_file=None, codex_bridge_enabled=False, checklist_upload_max_bytes=2_048)
    too_large = {"reject_reason": "too_large"}

    small = upload(world, CSV_LINE * 5_000, "big.csv")  # 20 KB: inside the body allowance
    assert (small.status_code, small.json()["detail"]) == (413, too_large)  # the use case says so

    huge, headers = multipart(world.project_id, CSV_LINE * 60_000, "huge.csv")  # 240 KB
    declared = world.client.post(f"{BASE}/uploads", content=huge, headers=headers)
    assert (declared.status_code, declared.json()["detail"]) == (413, too_large)  # Content-Length

    chunks = (huge[i : i + 8_192] for i in range(0, len(huge), 8_192))  # no Content-Length
    streamed = world.client.post(f"{BASE}/uploads", content=chunks, headers=headers)
    assert (streamed.status_code, streamed.json()["detail"]) == (413, too_large)
    assert (rows_in(world, ChecklistUploadModel), world.storage.objects) == (0, {})


def test_form_without_a_valid_project_or_file_is_422(world):
    body, headers = multipart("not-a-uuid", b"a,b\n", "a.csv")
    assert world.client.post(f"{BASE}/uploads", content=body, headers=headers).status_code == 422
    no_file = (b"--x\r\nContent-Disposition: form-data; name=\"project_id\"\r\n\r\n"
               + str(world.project_id).encode() + b"\r\n--x--\r\n")
    response = world.client.post(
        f"{BASE}/uploads", content=no_file,
        headers={"Content-Type": "multipart/form-data; boundary=x"})
    assert response.status_code == 422


def test_create_refusals_are_422_and_write_nothing(world):
    uploaded = upload(world, home_workbook().data).json()
    wide = COLUMN_MAP | {"result_mobile": 40}
    cases = [
        ({"target_url": "https://evil.test/"}, "target_origin_not_allowed"),
        ({"target_url": "javascript:alert(1)"}, "invalid_target_url"),
        ({"sheet_name": "Nope"}, "sheet_not_found"),
        ({"column_map": wide}, "column_out_of_range"),
        ({"column_map": COLUMN_MAP | {"header_row": 400}}, "no_check_rows"),
    ]
    for overrides, reason in cases:
        response = create(world, uploaded["upload_id"], **overrides)
        assert (response.status_code, response.json()["detail"]) == (
            422, {"reject_reason": reason}), reason
    assert (rows_in(world, ChecklistModel), rows_in(world, ChecklistRowModel)) == (0, 0)


def test_column_map_missing_a_role_or_with_a_shared_column_is_rejected_by_the_schema(world):
    uploaded = upload(world, home_workbook(trailing_empty=1).data).json()
    missing = {k: v for k, v in COLUMN_MAP.items() if k != "result_mobile"}
    shared = COLUMN_MAP | {"result_mobile": COLUMN_MAP["result_desktop"]}
    unknown_role = COLUMN_MAP | {"note": 7}
    for column_map in (missing, shared, unknown_role):
        assert create(world, uploaded["upload_id"], column_map=column_map).status_code == 422
    assert create(world, uploaded["upload_id"], column_map=None).status_code == 422
    assert rows_in(world, ChecklistModel) == 0


def test_too_many_rows_is_422(world):
    world.settings = Settings(_env_file=None, codex_bridge_enabled=False, checklist_max_rows=195)
    uploaded = upload(world, home_workbook().data).json()
    response = create(world, uploaded["upload_id"])
    assert (response.status_code, response.json()["detail"]) == (
        422, {"reject_reason": "too_many_rows"})
    assert rows_in(world, ChecklistRowModel) == 0


def test_project_id_is_required_to_list(world):
    assert world.client.get(BASE).status_code == 422


# ---- CSRF, transactions, layering --------------------------------------------------------------


def test_every_write_route_requires_csrf_when_a_session_cookie_is_used(world):
    cookie = {"Cookie": "auto_at_session=token"}
    body, headers = multipart(world.project_id, b"a,b\n", "a.csv")
    assert world.client.post(
        f"{BASE}/uploads", content=body, headers=headers | cookie).status_code == 403
    assert world.client.post(BASE, json={}, headers=cookie).status_code == 403
    assert world.client.delete(f"{BASE}/uploads/{uuid4()}", headers=cookie).status_code == 403
    assert rows_in(world, ChecklistUploadModel) == 0


def test_a_storage_outage_is_503_and_rolls_the_delete_back(world):
    uploaded = upload(world, home_workbook(trailing_empty=1).data).json()
    world.storage.fail_delete = True
    response = world.client.delete(f"{BASE}/uploads/{uploaded['upload_id']}")
    assert response.status_code == 503
    with world.factory() as session:
        states = list(session.scalars(select(ChecklistUploadModel.state)))
    assert states == ["stored"] and len(world.storage.objects) == 1

    world.storage.fail_put = True
    other = home_workbook(check_rows=5, trailing_empty=1).data
    assert upload(world, other).status_code == 503
    assert rows_in(world, ChecklistUploadModel) == 1


def test_the_upload_is_stored_under_the_hash_of_the_bytes_received(world):
    data = home_workbook(trailing_empty=1).data
    uploaded = upload(world, data).json()
    with world.factory() as session:
        record = session.scalar(select(ChecklistUploadModel))
    assert str(record.id) == uploaded["upload_id"]
    assert record.sha256 == hashlib.sha256(data).hexdigest() and record.size == len(data)


def test_the_route_module_never_touches_the_database_layer():
    source = open(routes.__file__, encoding="utf-8").read()
    for forbidden in ("create_session_factory", "sqlalchemy", "persistence", "Session("):
        assert forbidden not in source, forbidden


# ---- the page map (plan checklist-scan-first, phase 5) -----------------------------------------

MARKER = "SENTINEL-8d2f41"


def scanned_checklist(world, *, stored=True) -> str:
    """A checklist whose map holds the marker in every place the route must not show."""
    uploaded = upload(world, home_workbook(trailing_empty=1).data).json()
    checklist_id = create(world, uploaded["upload_id"]).json()["id"]
    desktop = scan(
        [el("Liên hệ", region="navigation", within="navigation", crop="a1",
            text=f"Liên hệ {MARKER}",
            facts={"href": f"https://shop.test/about?ref={MARKER}", "cursor": "pointer",
                   "target": "_blank"}),
         el("Mua", role="button", unique=False)],
        [request(f"/api/scan/search?q={MARKER}", fields=["data.shop", "data.name"]),
         request("/api/scan/broken", status=500, body_read=False)],
        title=f"Trang {MARKER}")
    page = merge_viewports(
        sanitise_scan(desktop), None, run_id="11111111-1111-4111-8111-111111111111",
        scanned_at=NOW, request_id="r")
    if stored:
        with world.factory.begin() as session:
            session.get(ChecklistModel, checklist_id).page_map = page.model_dump(mode="json")
    return checklist_id


def test_the_page_map_route_has_the_documented_shape(world):
    checklist_id = scanned_checklist(world)
    response = world.client.get(f"{BASE}/{checklist_id}/page-map")
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"scanned_at", "truncated", "viewports", "elements", "requests"}
    assert body["truncated"] is False and body["scanned_at"].startswith("2026-12-25")
    assert body["viewports"]["desktop"] == {
        "w": 1280, "h": 720, "scanned": True, "count": 2, "unnamed": 0}
    assert body["viewports"]["mobile"]["scanned"] is False
    # JSONB does not keep the order of keys: the elements come back in no fixed order
    link, button = sorted(body["elements"], key=lambda element: element["role"] != "link")
    assert set(link) == {
        "id", "kind", "role", "name", "region", "within", "screens", "selectable", "crop",
        "preview"}
    assert (link["role"], link["name"], link["within"], link["selectable"]) == (
        "link", "Liên hệ", "navigation", True)
    assert link["screens"]["desktop"] == {"present": True, "visible": True, "unique": True}
    assert link["screens"]["mobile"] == {"present": False, "visible": False, "unique": False}
    assert link["crop"] == {
        "desktop": {"run_id": "11111111-1111-4111-8111-111111111111", "artifact_id": "a1"},
        "mobile": None}
    assert link["preview"] == {
        "cursor": "pointer", "opens_new_tab": True, "href_host": "shop.test",
        "href_path": "/about"}
    assert button["selectable"] is False and button["crop"] == {"desktop": None, "mobile": None}
    products, broken = body["requests"]
    assert (products["method"], products["path"], products["status"], products["screens"]) == (
        "GET", "/api/scan/search", 200, ["desktop"])
    assert products["fields"] == ["data.shop", "data.name"] and products["body_read"] is True
    assert (broken["status"], broken["fields"], broken["body_read"]) == (500, [], False)
    text = response.text
    for forbidden in ('"locator', '"box"', '"facts"', '"text":', "getBy", "href_query"):
        assert forbidden not in text, forbidden


def test_page_map_route_no_sentinel(world):  # criterion 6, part 3
    checklist_id = scanned_checklist(world)
    with world.factory() as session:
        stored = session.get(ChecklistModel, checklist_id).page_map
    assert MARKER in json.dumps(stored)  # the map holds it (the text of an element, the title)
    response = world.client.get(f"{BASE}/{checklist_id}/page-map")
    assert response.status_code == 200 and response.text.count(MARKER) == 0


def test_the_page_map_route_is_404_before_a_scan_and_for_nobody_elses(world):
    checklist_id = scanned_checklist(world, stored=False)
    assert world.client.get(f"{BASE}/{checklist_id}/page-map").status_code == 404  # not scanned
    with world.factory.begin() as session:
        session.get(ChecklistModel, checklist_id).page_map = MAP.model_dump(mode="json")
    assert world.client.get(f"{BASE}/{checklist_id}/page-map").status_code == 200
    world.principal = REVIEWER  # reading is all a reviewer needs
    assert world.client.get(f"{BASE}/{checklist_id}/page-map").status_code == 200
    world.principal, world.tenant = OUTSIDER, OTHER_TENANT
    assert world.client.get(f"{BASE}/{checklist_id}/page-map").status_code == 404
    world.principal, world.tenant = UPLOADER, TENANT
    assert world.client.get(f"{BASE}/{uuid4()}/page-map").status_code == 404
    assert world.client.get(f"{BASE}/not-a-uuid/page-map").status_code == 422
