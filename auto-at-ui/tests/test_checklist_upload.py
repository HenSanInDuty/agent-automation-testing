"""Phase 1: checklist intake use cases, storage, schema and migration on a disposable PostgreSQL.

DB-backed tests skip when the fixture database (127.0.0.1:55437) is unreachable.
"""

import hashlib
import logging
from types import SimpleNamespace
from uuid import UUID, uuid4

import config
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from application.checklist_upload import ChecklistUploads, checklist_authors, clean_filename
from auto_at.contracts.checklist import ColumnMap
from checklist_workbook import HOME_COLUMN_MAP, Sheet, build_workbook, home_workbook, zip_bytes
from config import Settings
from domain.authorization import AuthorizationError, Principal, Role
from domain.checklist import ChecklistConflict, ChecklistRejected
from infrastructure.artifacts.rustfs import (
    ArtifactStorageError,
    RustFSArtifactStore,
    checklist_source_key,
)
from infrastructure.persistence.checklist_repository import SqlAlchemyChecklistRepository
from infrastructure.persistence.models import (
    AuditEventModel,
    Base,
    ChecklistModel,
    ChecklistRowModel,
    ChecklistUploadModel,
    ProjectExecutionPolicyModel,
    ProjectModel,
)
from infrastructure.persistence.repositories import SqlAlchemyAuditEventRepository
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import sessionmaker

pytest_plugins = ["vision_trace_fixtures"]

TENANT, OTHER_TENANT = "tenant-a", "tenant-b"
ORIGIN = "https://shop.test"
UPLOADER = "uploader-1"
SETTINGS = Settings(_env_file=None, codex_bridge_enabled=False)


def principal(roles, subject=UPLOADER, tenant=TENANT) -> Principal:
    return Principal(subject, {tenant: frozenset(roles)}, {})


CONTRIBUTOR = principal({Role.CONTRIBUTOR})


class FakeStorage:
    """In-memory stand-in for the RustFS adapter (same three methods)."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, UUID], bytes] = {}
        self.fail_delete = False
        self.fail_put = False

    def put_checklist_source(self, tenant_id, upload_id, content, checksum):
        if self.fail_put:
            raise ArtifactStorageError("checklist source upload failed")
        assert hashlib.sha256(content).hexdigest() == checksum
        self.objects[(tenant_id, upload_id)] = content
        return checklist_source_key(tenant_id, upload_id)

    def read_checklist_source(self, tenant_id, upload_id, size, checksum):
        content = self.objects[(tenant_id, upload_id)]
        assert len(content) == size and hashlib.sha256(content).hexdigest() == checksum
        return content

    def delete_checklist_source(self, tenant_id, upload_id):
        if self.fail_delete:
            raise ArtifactStorageError("checklist source deletion failed")
        self.objects.pop((tenant_id, upload_id), None)


class World:
    def __init__(self, engine) -> None:
        self.engine = engine
        self.factory = sessionmaker(bind=engine, expire_on_commit=False)
        self.storage = FakeStorage()
        self.project_id = uuid4()
        with self.factory.begin() as session:
            session.add(ProjectModel(
                id=self.project_id, tenant_id=TENANT, name="Shop", default_target="web_ui"))
            session.flush()  # no relationship() between the models: order the inserts by hand
            session.add(ProjectExecutionPolicyModel(
                project_id=self.project_id, tenant_id=TENANT, allowed_origins=[ORIGIN]))

    def use(self, work, settings: Settings = SETTINGS, storage=None):
        """Run `work(service)` in one transaction like the route dependency does."""
        with self.factory() as session:
            service = ChecklistUploads(
                SqlAlchemyChecklistRepository(session), storage or self.storage,
                SqlAlchemyAuditEventRepository(session), settings, uuid4(),
            )
            try:
                result = work(service)
                session.commit()
                return result
            except Exception:
                session.rollback()
                raise

    def upload(self, data, filename="list.xlsx", who=CONTRIBUTOR, settings=SETTINGS):
        return self.use(lambda s: s.upload(
            tenant_id=TENANT, principal=who, project_id=self.project_id, filename=filename,
            content_type=None, data=data), settings)

    def create(self, upload_id, sheet="Home", column_map=HOME_COLUMN_MAP, url=ORIGIN + "/",
               who=CONTRIBUTOR, settings=SETTINGS):
        return self.use(lambda s: s.create(
            tenant_id=TENANT, principal=who, upload_id=upload_id, sheet_name=sheet,
            column_map=column_map, target_url=url), settings)

    def delete(self, upload_id, who=CONTRIBUTOR, storage=None):
        return self.use(
            lambda s: s.delete_upload(tenant_id=TENANT, principal=who, upload_id=upload_id),
            storage=storage,
        )

    def count(self, model) -> int:
        with self.factory() as session:
            return session.scalar(select(func.count()).select_from(model)) or 0

    def audits(self) -> list[str]:
        with self.factory() as session:
            return list(session.scalars(select(AuditEventModel.action)))


@pytest.fixture
def world(disposable_database):
    Base.metadata.create_all(disposable_database)
    return World(disposable_database)


# ---- upload ------------------------------------------------------------------------------------


def test_upload_stores_the_file_previews_sheets_and_audits(world):
    fixture = home_workbook()
    preview = world.upload(fixture.data)

    assert [(s.name, s.hidden) for s in preview.sheets] == [("Home", False), ("Notes", True)]
    assert preview.sheets[0].header[:4] == ["Trang", "Khu vực", "Item", "Nội dung"]
    upload = preview.upload
    assert (upload.state, upload.size, upload.created_by, upload.filename) == (
        "stored", len(fixture.data), UPLOADER, "list.xlsx")
    assert upload.sha256 == hashlib.sha256(fixture.data).hexdigest()
    assert upload.storage_key == f"tenants/{TENANT}/checklists/{upload.id}/source.bin"
    assert world.storage.objects[(TENANT, upload.id)] == fixture.data
    assert world.audits() == ["checklist.uploaded"]
    assert world.count(ChecklistModel) == 0


REJECTED = {
    "macro": (zip_bytes({"xl/vbaProject.bin": b"x", "xl/workbook.xml": "<w/>"}), "a.xlsx",
              "macro_workbook"),
    "xlsm": (home_workbook(trailing_empty=1).data, "a.xlsm", "macro_workbook"),
    "doctype8": (build_workbook([Sheet("S", [["a"]])],
                                extra_entries={"x/y.xml": '<!DOCTYPE a [<!ENTITY b "c">]><a/>'}),
                 "a.xlsx", "xml_doctype"),
    "doctype16": (build_workbook([Sheet("S", [["a"]])],
                                 extra_entries={"x/y.xml": '<!DOCTYPE a><a/>'.encode("utf-16")}),
                  "a.xlsx", "xml_doctype"),
    "bomb": (build_workbook([Sheet("S", [["a"]])],
                            extra_entries={"z.bin": b"\x00" * 5_000_000}),
             "a.xlsx", "zip_bomb_ratio"),
    "not zip": (b"plain text", "a.xlsx", "not_zip_or_csv"),
    "entries": (build_workbook([Sheet("S", [["a"]])],
                               extra_entries={f"e/{i}": "a" for i in range(500)}),
                "a.xlsx", "zip_too_many_entries"),
    "bad csv": (b"\xff\xfe\x00", "a.csv", "csv_not_utf8"),
}


@pytest.mark.parametrize("name", list(REJECTED))
def test_rejected_upload_leaves_no_rows_no_object_and_one_audit_with_the_reason(world, name):
    data, filename, reason = REJECTED[name]
    with pytest.raises(ChecklistRejected) as caught:
        world.upload(data, filename)

    assert caught.value.reason == reason
    assert (world.count(ChecklistUploadModel), world.count(ChecklistModel),
            world.count(ChecklistRowModel)) == (0, 0, 0)
    assert world.storage.objects == {}
    assert world.audits() == [f"checklist.upload_rejected:{reason}"]


def test_over_the_size_cap_is_rejected_as_too_large(world):
    small = Settings(
        _env_file=None, codex_bridge_enabled=False, checklist_upload_max_bytes=2_048
    )
    with pytest.raises(ChecklistRejected) as caught:
        world.upload(b"a,b\n" * 1_000, "big.csv", settings=small)
    assert caught.value.reason == "too_large"
    assert world.count(ChecklistUploadModel) == 0 and world.storage.objects == {}


def test_same_file_twice_conflicts_until_the_first_is_deleted(world):
    data = home_workbook(trailing_empty=1).data
    first = world.upload(data).upload
    with pytest.raises(ChecklistConflict) as caught:
        world.upload(data)
    assert caught.value.code == "duplicate_upload"
    assert caught.value.detail == {"upload_id": str(first.id)}
    assert len(world.storage.objects) == 1

    world.delete(first.id)
    assert world.storage.objects == {}
    second = world.upload(data).upload
    assert second.id != first.id and len(world.storage.objects) == 1
    assert world.count(ChecklistUploadModel) == 2  # the deleted one stays as a record
    assert world.audits().count("checklist.upload_deleted") == 1


def test_a_concurrent_twin_hits_the_partial_unique_index(world):
    data = home_workbook(trailing_empty=1).data
    first = world.upload(data).upload
    with world.factory() as session:
        repository = SqlAlchemyChecklistRepository(session)
        with pytest.raises(ChecklistConflict) as caught:
            repository.add_upload(
                tenant_id=TENANT, upload_id=uuid4(), project_id=world.project_id,
                filename="x.xlsx", content_type="x", size=len(data), sha256=first.sha256,
                storage_key="k", created_by="u",
            )
        assert caught.value.detail == {"upload_id": str(first.id)}
        session.rollback()


def test_object_is_removed_when_the_row_cannot_be_written(world, monkeypatch):
    def broken(self, **_):
        raise RuntimeError("database down")

    monkeypatch.setattr(SqlAlchemyChecklistRepository, "add_upload", broken)
    with pytest.raises(RuntimeError):
        world.upload(home_workbook(trailing_empty=1).data)
    assert world.storage.objects == {}


def test_storage_failure_on_put_writes_nothing(world):
    world.storage.fail_put = True
    with pytest.raises(ArtifactStorageError):
        world.upload(home_workbook(trailing_empty=1).data)
    assert world.count(ChecklistUploadModel) == 0 and world.audits() == []


def test_a_failed_delete_keeps_the_upload_when_the_transaction_rolls_back(world):
    upload = world.upload(home_workbook(trailing_empty=1).data).upload
    world.storage.fail_delete = True
    with pytest.raises(ArtifactStorageError):
        world.delete(upload.id)
    with world.factory() as session:
        assert session.get(ChecklistUploadModel, upload.id).state == "stored"
    assert (TENANT, upload.id) in world.storage.objects


# ---- checklist from a sheet --------------------------------------------------------------------


def test_create_reads_196_rows_with_merged_cells_and_is_idempotent(world):
    fixture = home_workbook()
    upload = world.upload(fixture.data).upload
    created = world.create(upload.id)

    assert created.created and created.row_count == 196
    assert created.class_counts == {"unclassified": 196} and created.status_counts == {}
    checklist = created.checklist
    assert (checklist.state, checklist.sheet_name, checklist.target_url, checklist.created_by) == (
        "parsed", "Home", ORIGIN + "/", UPLOADER)
    assert checklist.column_map == HOME_COLUMN_MAP.model_dump(mode="json", exclude_none=True)
    assert checklist.plan_hash is None and checklist.failure_reason is None
    with world.factory() as session:
        stored = list(session.scalars(
            select(ChecklistRowModel).order_by(ChecklistRowModel.row_no)))
        assert session.get(ChecklistUploadModel, upload.id).state == "parsed"
    assert [(r.row_no, r.page, r.area, r.item, r.content, r.label, r.orig_desktop, r.orig_mobile)
            for r in stored] == [
        (e.row_no, e.page, e.area, e.item, e.content, e.label, e.orig_desktop, e.orig_mobile)
        for e in fixture.expected]
    assert all(r.plan is None and r.resolve is None and r.plan_source is None for r in stored)

    again = world.create(upload.id, url=ORIGIN + "/other")  # a repeat call changes nothing
    assert not again.created and again.checklist.id == checklist.id
    assert again.checklist.target_url == ORIGIN + "/"
    assert world.count(ChecklistModel) == 1 and world.count(ChecklistRowModel) == 196
    assert world.audits().count("checklist.parsed") == 1


def test_csv_upload_becomes_a_checklist(world):
    csv = ("\ufeffItem,Nội dung,Desktop,Mobile\r\n"
           'Nút "Tải về","a, b",Không có/Sai,\r\n').encode()
    upload = world.upload(csv, "list.csv").upload
    csv_map = ColumnMap(header_row=1, item=0, content=1, result_desktop=2, result_mobile=3)
    detail = world.create(upload.id, sheet="csv", column_map=csv_map)
    rows = world.use(lambda s: s.rows(
        tenant_id=TENANT, principal=CONTRIBUTOR, checklist_id=detail.checklist.id))
    assert [(r.row_no, r.item, r.content, r.orig_mobile) for r in rows] == [
        (2, 'Nút "Tải về"', "a, b", "")]


@pytest.mark.parametrize(
    ("kwargs", "settings", "reason"),
    [
        ({"column_map": ColumnMap(header_row=1, item=0, content=1, result_desktop=5,
                                  result_mobile=40)}, SETTINGS, "column_out_of_range"),
        ({"sheet": "Missing"}, SETTINGS, "sheet_not_found"),
        ({"column_map": ColumnMap(header_row=300, item=2, content=3, result_desktop=5,
                                  result_mobile=6)}, SETTINGS, "no_check_rows"),
        ({}, Settings(_env_file=None, codex_bridge_enabled=False, checklist_max_rows=195),
         "too_many_rows"),
        ({"url": "https://evil.test/"}, SETTINGS, "target_origin_not_allowed"),
        ({"url": "ftp://shop.test/"}, SETTINGS, "invalid_target_url"),
        ({"url": "not a url"}, SETTINGS, "invalid_target_url"),
    ],
)
def test_a_refused_sheet_writes_no_checklist_and_no_rows(world, kwargs, settings, reason):
    upload = world.upload(home_workbook().data).upload
    with pytest.raises(ChecklistRejected) as caught:
        world.create(upload.id, settings=settings, **kwargs)
    assert caught.value.reason == reason
    assert (world.count(ChecklistModel), world.count(ChecklistRowModel)) == (0, 0)
    assert world.audits() == ["checklist.uploaded"]


def test_a_project_without_a_policy_allows_no_target(world):
    with world.factory.begin() as session:
        session.query(ProjectExecutionPolicyModel).delete()
    upload = world.upload(home_workbook(trailing_empty=1).data).upload
    with pytest.raises(ChecklistRejected) as caught:
        world.create(upload.id)
    assert caught.value.reason == "target_origin_not_allowed"


def test_a_deleted_source_cannot_be_read_again(world):
    upload = world.upload(home_workbook(trailing_empty=1).data).upload
    world.delete(upload.id)
    with pytest.raises(ChecklistConflict) as caught:
        world.create(upload.id)
    assert caught.value.code == "source_deleted"


def test_delete_is_repeatable_without_a_second_audit(world):
    upload = world.upload(home_workbook(trailing_empty=1).data).upload
    for _ in range(2):
        world.delete(upload.id)
    assert world.audits().count("checklist.upload_deleted") == 1


# ---- who may do what ---------------------------------------------------------------------------

REVIEWER = principal({Role.REVIEWER}, subject="reviewer-1")
VIEWER = principal({Role.VIEWER}, subject="viewer-1")


def test_only_roles_with_submit_generation_may_upload_read_a_sheet_or_delete(world):
    data = home_workbook(trailing_empty=1).data
    for who in (REVIEWER, VIEWER, principal({Role.CONTRIBUTOR}, tenant=OTHER_TENANT)):
        with pytest.raises(AuthorizationError):
            world.upload(data, who=who)
    upload = world.upload(data).upload
    for who in (REVIEWER, VIEWER):
        with pytest.raises(AuthorizationError):
            world.create(upload.id, who=who)
        with pytest.raises(AuthorizationError):
            world.delete(upload.id, who=who)
    assert world.count(ChecklistUploadModel) == 1 and world.count(ChecklistModel) == 0


def test_unknown_project_and_foreign_tenant_look_the_same(world):
    admin_other = principal({Role.TENANT_ADMIN}, tenant=OTHER_TENANT)
    cases = [
        (TENANT, CONTRIBUTOR, uuid4()),  # a project that does not exist
        (OTHER_TENANT, admin_other, world.project_id),  # a real project of another tenant
    ]
    for tenant_id, who, project_id in cases:
        with pytest.raises(AuthorizationError):
            world.use(lambda s, t=tenant_id, w=who, p=project_id: s.upload(
                tenant_id=t, principal=w, project_id=p, filename="a.csv",
                content_type=None, data=b"a,b\n"))
    assert world.count(ChecklistUploadModel) == 0 and world.audits() == []


def test_reading_needs_read_and_never_crosses_a_tenant(world):
    upload = world.upload(home_workbook(trailing_empty=1).data).upload
    checklist = world.create(upload.id).checklist
    outsider = principal({Role.TENANT_ADMIN}, tenant=OTHER_TENANT)
    for who in (CONTRIBUTOR, REVIEWER, VIEWER):  # every role reads
        detail = world.use(lambda s, w=who: s.get(
            tenant_id=TENANT, principal=w, checklist_id=checklist.id))
        assert detail.row_count == 196
        listed = world.use(lambda s, w=who: s.list_checklists(
            tenant_id=TENANT, principal=w, project_id=world.project_id))
        assert [(i.checklist.id, i.row_count) for i in listed] == [(checklist.id, 196)]
    for call in ("get", "rows"):
        with pytest.raises(AuthorizationError):
            world.use(lambda s, name=call: getattr(s, name)(
                tenant_id=OTHER_TENANT, principal=outsider, checklist_id=checklist.id))
    with pytest.raises(AuthorizationError):
        world.use(lambda s: s.get(tenant_id=TENANT, principal=CONTRIBUTOR, checklist_id=uuid4()))
    with pytest.raises(AuthorizationError):
        world.use(lambda s: s.list_checklists(
            tenant_id=OTHER_TENANT, principal=outsider, project_id=world.project_id))


def test_checklist_authors_are_everyone_who_touched_the_plan_and_not_a_reader(world):
    upload = world.upload(home_workbook(trailing_empty=1).data).upload  # uploader-1
    creator = principal({Role.CONTRIBUTOR}, subject="creator-1")
    checklist = world.create(upload.id, who=creator).checklist

    def authors(service):
        repository = service._repository
        rows = repository.list_rows(TENANT, checklist.id)
        return checklist_authors(repository, TENANT, repository.get_checklist(
            TENANT, checklist.id), rows)

    assert world.use(authors) == {"creator-1", UPLOADER}

    def touch(service):
        repository = service._repository
        repository.add_analysis(
            tenant_id=TENANT, checklist_id=checklist.id, batch_no=1, provider="p", model="m",
            prompt_version="v", input_hash="h", output={}, created_by="asker-1")
        row = repository.list_rows(TENANT, checklist.id)[0]
        repository.set_row_plan(row, {"row_class": "manual"}, "human", "editor-1")

    world.use(touch)
    found = world.use(authors)
    assert found == {"creator-1", UPLOADER, "asker-1", "editor-1"}
    assert "reader-1" not in found
    reader = world.use(lambda s: s.get(
        tenant_id=TENANT, principal=principal({Role.REVIEWER}, subject="reader-1"),
        checklist_id=checklist.id))
    assert reader.viewer.is_author is False
    assert world.use(lambda s: s.get(
        tenant_id=TENANT, principal=principal({Role.REVIEWER}, subject="editor-1"),
        checklist_id=checklist.id)).viewer.is_author is True


# ---- small pieces ------------------------------------------------------------------------------


def test_clean_filename_keeps_only_a_safe_base_name():
    assert clean_filename("C:\\Users\\qa\\Bảng kiểm.xlsx") == "Bảng kiểm.xlsx"
    assert clean_filename("../../etc/passwd\x00.xlsx") == "passwd.xlsx"
    assert clean_filename("") == "upload" and len(clean_filename("a" * 400)) == 255


def test_checklist_settings_defaults():
    s = Settings(_env_file=None)
    assert (s.checklist_upload_max_bytes, s.checklist_zip_max_entries,
            s.checklist_zip_max_uncompressed_bytes, s.checklist_zip_max_ratio,
            s.checklist_max_rows, s.checklist_min_confidence, s.checklist_analysis_batch_rows,
            s.checklist_run_deadline_seconds) == (
        5 * 1024 * 1024, 500, 50 * 1024 * 1024, 100, 500, 0.3, 35, 600)


# ---- RustFS adapter ----------------------------------------------------------------------------


class FakeS3:
    def __init__(self) -> None:
        self.store: dict[str, tuple[bytes, dict[str, str]]] = {}

    def head_bucket(self, **_): ...

    def put_object(self, Bucket, Key, Body, ContentType, Metadata):  # noqa: N803
        self.store[Key] = (Body, Metadata)

    def head_object(self, Bucket, Key):  # noqa: N803
        body, metadata = self.store[Key]
        return {"ContentLength": len(body), "Metadata": metadata}

    def get_object(self, Bucket, Key):  # noqa: N803
        body = self.store[Key][0]
        return {"Body": SimpleNamespace(read=lambda n=None: body[:n])}

    def delete_object(self, Bucket, Key):  # noqa: N803
        self.store.pop(Key, None)


def test_rustfs_checklist_source_round_trip_and_tamper_detection():
    client = FakeS3()
    store = RustFSArtifactStore(SETTINGS, client=client)
    upload_id, content = uuid4(), b"PK\x03\x04 data"
    checksum = hashlib.sha256(content).hexdigest()

    key = store.put_checklist_source(TENANT, upload_id, content, checksum)
    assert key == f"tenants/{TENANT}/checklists/{upload_id}/source.bin" and key in client.store
    assert store.read_checklist_source(TENANT, upload_id, len(content), checksum) == content
    with pytest.raises(ValueError):
        store.read_checklist_source(TENANT, upload_id, len(content), "0" * 64)
    client.store[key] = (b"tampered!!", {"sha256": checksum})
    with pytest.raises(ValueError):
        store.read_checklist_source(TENANT, upload_id, 10, checksum)
    with pytest.raises(ValueError):
        store.put_checklist_source(TENANT, upload_id, content, "f" * 64)
    store.delete_checklist_source(TENANT, upload_id)
    assert key not in client.store


@pytest.mark.parametrize("tenant", ["", "a/b", "..", "x..y"])
def test_rustfs_checklist_key_rejects_unsafe_tenants(tenant):
    with pytest.raises(ValueError):
        checklist_source_key(tenant, uuid4())


# ---- schema and migration ----------------------------------------------------------------------

TABLES = ("checklist_uploads", "checklists", "checklist_rows", "checklist_analyses",
          "checklist_approvals", "checklist_results")


@pytest.fixture
def quiet_alembic():
    # Alembic fileConfig disables existing loggers; do not leak that into later tests.
    before = {n: lg.disabled for n, lg in logging.Logger.manager.loggerDict.items()
              if isinstance(lg, logging.Logger)}
    yield
    for name, logger in logging.Logger.manager.loggerDict.items():
        if isinstance(logger, logging.Logger):
            logger.disabled = before.get(name, False)


def test_migration_upgrades_matches_the_models_and_downgrades_cleanly(
    disposable_database, monkeypatch, quiet_alembic
):
    engine = disposable_database
    url = engine.url.render_as_string(hide_password=False)
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(database_url=url))
    alembic = Config("alembic.ini")

    command.upgrade(alembic, "c8d0e2f4a6b8")
    assert not set(TABLES) & set(inspect(engine).get_table_names())
    command.upgrade(alembic, "head")
    names = set(inspect(engine).get_table_names())
    assert set(TABLES) <= names

    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert [d for d in differences if "checklist" in str(d)] == []
    for table in TABLES:
        assert "tenant_id" in {c["name"] for c in inspect(engine).get_columns(table)}
    indexes = {i["name"]: i for i in inspect(engine).get_indexes("checklist_uploads")}
    assert indexes["uq_checklist_uploads_live_sha256"]["unique"]
    approvals = {i["name"]: i for i in inspect(engine).get_indexes("checklist_approvals")}
    assert approvals["uq_checklist_approvals_approved_hash"]["unique"]

    command.downgrade(alembic, "c8d0e2f4a6b8")
    names = set(inspect(engine).get_table_names())
    assert not set(TABLES) & names and {"projects", "test_runs", "audit_events"} <= names
    command.upgrade(alembic, "head")  # and up again
    assert set(TABLES) <= set(inspect(engine).get_table_names())


def test_partial_unique_indexes_hold_in_the_database(world):
    from infrastructure.persistence.models import ChecklistApprovalModel
    from sqlalchemy.exc import IntegrityError

    data = home_workbook(trailing_empty=1).data
    checklist = world.create(world.upload(data).upload.id).checklist
    with world.factory.begin() as session:
        session.add(ChecklistApprovalModel(
            tenant_id=TENANT, checklist_id=checklist.id, plan_hash="a" * 64, approved=False,
            decided_by="r"))
        session.add(ChecklistApprovalModel(
            tenant_id=TENANT, checklist_id=checklist.id, plan_hash="a" * 64, approved=False,
            decided_by="r"))  # rejections may repeat
        session.add(ChecklistApprovalModel(
            tenant_id=TENANT, checklist_id=checklist.id, plan_hash="a" * 64, approved=True,
            decided_by="r"))
    with pytest.raises(IntegrityError), world.factory.begin() as session:
        session.add(ChecklistApprovalModel(
            tenant_id=TENANT, checklist_id=checklist.id, plan_hash="a" * 64, approved=True,
            decided_by="r2"))
