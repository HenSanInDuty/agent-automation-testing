"""ADR-052: `GET .../vision/explorations/{id}/logs`, over a real PostgreSQL and a fake log store.

The PostgreSQL fixture is the one of `vision_trace_fixtures` (127.0.0.1:55437): a missing database
skips these tests, so a run that reports skips has not tested the tenant matrix.
"""

import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from api.v1.dependencies import vision as dependencies
from api.v1.dependencies.authorization import current_principal, current_tenant
from api.v1.routes import vision as vision_routes
from config import Settings, get_settings
from domain.authorization import Principal, Role
from domain.log_lines import LOG_MAX_LINES, LOG_MAX_SCOPE_IDS, LOG_RETENTION_DAYS
from fastapi.testclient import TestClient
from infrastructure.persistence.models import (
    Base,
    CodexBridgeJobModel,
    ProjectModel,
    VisualExplorationSessionModel,
    VisualOperationModel,
)
from infrastructure.persistence.repositories import SqlAlchemyVisionRepository
from main import app
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from vision_trace_fixtures import session_values

pytest_plugins = ["vision_trace_fixtures"]

TENANT = "tenant-a"
CLICKHOUSE = Settings(clickhouse_url="http://clickhouse.test:8123", clickhouse_reader_password="pw")
URL = "/api/v1/vision/explorations/{}/logs"
INIT_SQL = Path(__file__).resolve().parents[1] / "observability/clickhouse/init.sql"


def make_operation(scope, sequence):
    return VisualOperationModel(
        id=uuid4(), tenant_id=scope.tenant_id, project_id=scope.project_id,
        session_id=scope.session_id, sequence=sequence, attempt=1, status="completed",
        fencing_token=1, payload={},
    )


def make_job(scope, sequence, created):
    return CodexBridgeJobModel(
        job_id=uuid4(), tenant_id=scope.tenant_id, project_id=scope.project_id,
        session_id=scope.session_id, bridge_id=uuid4(), correlation_id=uuid4(), fencing_token=1,
        request_sequence=sequence, observation_id=uuid4(), snapshot_id=uuid4(),
        state_fingerprint="f" * 64, stage="dom", request_hash="h" * 64,
        deadline=created + timedelta(minutes=1), created_at=created, updated_at=created,
        status="completed",
    )


@pytest.fixture
def world(disposable_database):
    """Two sessions of one project, one of another project, one of another tenant."""
    Base.metadata.create_all(disposable_database)
    factory = sessionmaker(disposable_database, expire_on_commit=False)
    now = datetime.now(UTC)
    project, other_project = uuid4(), uuid4()
    created = now - timedelta(minutes=10)
    made = {}
    with factory.begin() as db:
        for tenant, pid in ((TENANT, project), (TENANT, other_project), ("tenant-b", uuid4())):
            db.add(ProjectModel(id=pid, tenant_id=tenant, name="P", default_target="web_ui"))
            made.setdefault(tenant, []).append(pid)
        db.flush()
        for name, tenant, pid, ops, jobs in (
            ("mine", TENANT, project, 3, 2), ("sibling", TENANT, project, 2, 1),
            ("other_project", TENANT, other_project, 1, 1),
            ("other_tenant", "tenant-b", made["tenant-b"][0], 1, 1),
        ):
            scope = type("S", (), {"session_id": uuid4(), "tenant_id": tenant, "project_id": pid})
            db.add(VisualExplorationSessionModel(**session_values(
                scope, state="completed", created_at=created,
                updated_at=created + timedelta(minutes=5))))
            db.flush()
            db.add_all(make_operation(scope, n + 1) for n in range(ops))
            db.add_all(make_job(scope, n + 1, created) for n in range(jobs))
            made[name] = scope
    return factory, project, made


class Store:
    """Stands in for ClickHouse; records requests and how many pool connections were out."""

    def __init__(self, factory, rows=(), error=None, delay=0.0):
        self.factory, self.error, self.delay = factory, error, delay
        self.rows = rows if isinstance(rows, httpx.Response) else list(rows)
        self.requests, self.checked_out = [], []

    async def __call__(self, request):
        self.requests.append(request)
        self.checked_out.append(self.factory.kw["bind"].pool.checkedout())
        if self.delay:
            await asyncio.sleep(self.delay)
            self.checked_out.append(self.factory.kw["bind"].pool.checkedout())
        if self.error:
            raise self.error
        if isinstance(self.rows, httpx.Response):
            return self.rows
        return httpx.Response(200, content="\n".join(self.rows).encode())

    def form(self):
        request = self.requests[-1]
        boundary = request.headers["content-type"].split("boundary=")[1].encode()
        out = {}
        for part in request.content.split(b"--" + boundary)[1:-1]:
            head, _, value = part.partition(b"\r\n\r\n")
            out[re.search(rb'name="([^"]+)"', head).group(1).decode()] = value[:-2].decode()
        return out


def ch_row(session=None, *, event="vision.request_completed", ts=None, **fields):
    ts = ts or (datetime.now(UTC) - timedelta(minutes=7)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    body = {"timestamp": ts, "level": "info", "service": "auto-at-playwright-worker",
            "event": event, "message": "Vision worker request completed.", **fields}
    if session is not None:
        body["session_id"] = str(session)
    return json.dumps({"ts": ts, "service": body["service"], "level": "info", "event": event,
                       "message": body["message"], "body": json.dumps(body)})


@pytest.fixture
def api(world, monkeypatch):
    factory, project, made = world
    stores = []

    def serve(store_or_rows=(), *, settings=CLICKHOUSE, principal=None, **kwargs):
        store = store_or_rows if isinstance(store_or_rows, Store) else Store(
            factory, store_or_rows, **kwargs)
        stores.append(store)
        viewer = principal or Principal("reader", {}, {(TENANT, project): frozenset({Role.VIEWER})})
        monkeypatch.setattr(dependencies, "create_session_factory", lambda _: factory)
        monkeypatch.setattr(vision_routes, "create_session_factory", lambda _: factory)
        monkeypatch.setattr(dependencies, "AsyncClient",
                            lambda *a, **k: httpx.AsyncClient(transport=httpx.MockTransport(store)))
        app.dependency_overrides[current_tenant] = lambda: TENANT
        app.dependency_overrides[current_principal] = lambda: viewer
        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app), store

    yield serve, made, factory
    for dependency in (current_tenant, current_principal, get_settings):
        app.dependency_overrides.pop(dependency, None)


# ------------------------------------------------------------------ the answer


def test_the_right_tenant_gets_the_lines_of_the_session_and_only_those(api):
    serve, made, factory = api
    mine, sibling = made["mine"].session_id, made["sibling"].session_id
    with factory() as db:
        operations, jobs = SqlAlchemyVisionRepository(db).log_scope_ids(TENANT, mine)
        _, sibling_jobs = SqlAlchemyVisionRepository(db).log_scope_ids(TENANT, sibling)
    client, store = serve([
        ch_row(mine, stage="a"),
        ch_row(None, event="vision.operation.failure_stage", operation_id=operations[0],
               failure_stage="merge", outcome_code="prepare_unavailable"),
        ch_row(None, event="claude.process.proposal", job_id=jobs[0], stage="dom"),
        ch_row(sibling, stage="of another session"),
        ch_row(None, event="claude.process.proposal", job_id=sibling_jobs[0]),
        ch_row(mine, event="api.request.completed", path=f"/api/v1/vision/explorations/{mine}"),
        ch_row(mine, tenant_id="tenant-a", project_id="p", trace_id="t", path="/x", body="raw",
               Authorization="Bearer abc", stage="b"),
    ])
    response = client.get(URL.format(mine))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    data = response.json()
    assert set(data) == {"session_id", "items", "returned", "truncated", "window",
                         "retention_hours", "retention_exceeded"}
    assert data["session_id"] == str(mine) and data["returned"] == 4
    assert data["truncated"] is False and data["retention_exceeded"] is False
    assert data["retention_hours"] == LOG_RETENTION_DAYS * 24
    assert set(data["window"]) == {"from", "to"} and data["window"]["from"].endswith("Z")
    events = sorted(item["event"] for item in data["items"])
    assert events == ["claude.process.proposal", "vision.operation.failure_stage",
                      "vision.request_completed", "vision.request_completed"]
    assert all(set(item) == {"id", "timestamp", "level", "service", "event", "message", "fields"}
               for item in data["items"])
    text = json.dumps(data)
    for hidden in ("tenant_id", "project_id", "trace_id", "Bearer", "raw", "/api/v1/",
                   "of another"):
        assert hidden not in text
    # The store was asked with this session's ids and nobody else's.
    form = store.form()
    assert form["param_sid"] == str(mine)
    assert all(op in form["param_ops"] for op in operations) and all(
        job in form["param_jobs"] for job in jobs)
    assert sibling_jobs[0] not in form["param_jobs"]
    assert "event != 'api.request.completed'" in form["query"]


@pytest.mark.parametrize("limit,status", [(0, 422), (-1, 422), (1, 200), (500, 200),
                                          (LOG_MAX_LINES, 200), (LOG_MAX_LINES + 1, 422),
                                          (2000, 422), ("abc", 422), ("", 422), ("1.5", 422)])
def test_limit_must_be_between_one_and_the_maximum(api, limit, status):
    serve, made, _ = api
    client, store = serve()
    response = client.get(URL.format(made["mine"].session_id), params={"limit": limit})
    assert response.status_code == status
    assert bool(store.requests) is (status == 200)
    if status == 200:
        assert store.form()["param_n"] == str(int(limit) + 1)


def test_the_default_limit_is_500(api):
    serve, made, _ = api
    client, store = serve()
    client.get(URL.format(made["mine"].session_id))
    assert store.form()["param_n"] == "501"


@pytest.mark.parametrize("level,status", [("debug", 200), ("info", 200), ("warn", 200),
                                          ("error", 200), ("warning", 422), ("INFO", 422),
                                          ("x' OR 1=1 --", 422), ("", 422)])
def test_min_level_is_one_of_four(api, level, status):
    serve, made, _ = api
    client, store = serve()
    response = client.get(URL.format(made["mine"].session_id), params={"min_level": level})
    assert response.status_code == status
    assert bool(store.requests) is (status == 200)


def test_min_level_warn_asks_for_warning_too(api):
    serve, made, _ = api
    client, store = serve()
    client.get(URL.format(made["mine"].session_id), params={"min_level": "warn"})
    assert store.form()["param_levels"] == "['warn','warning','error','critical']"


@pytest.mark.parametrize("after,status", [
    ("2026-12-17T10:00:00Z", 200), ("2026-12-17T10:00:00", 200), ("2026-12-17T17:00:00+07:00", 200),
    ("garbage", 422), ("x' OR 1=1 --", 422), ("{}", 422), ("2026-13-45T99:99:99Z", 422),
])
def test_after_is_a_date_or_a_422(api, after, status):
    serve, made, _ = api
    client, store = serve()
    assert client.get(URL.format(made["mine"].session_id),
                      params={"after": after}).status_code == status
    assert not store.requests or status == 200


def test_after_later_than_the_window_returns_an_empty_answer_without_asking_the_store(api):
    serve, made, _ = api
    client, store = serve()
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    data = client.get(URL.format(made["mine"].session_id), params={"after": future}).json()
    assert data["items"] == [] and data["returned"] == 0 and store.requests == []


def test_truncated_when_the_store_returns_more_than_the_limit(api):
    serve, made, _ = api
    mine = made["mine"].session_id
    rows = [ch_row(mine, stage=str(n), ts=f"2026-12-17 10:00:{n:02d}.000")
            for n in range(4, -1, -1)]
    client, _ = serve(rows)
    data = client.get(URL.format(mine), params={"limit": 4}).json()
    assert data["truncated"] is True and data["returned"] == 4
    assert [item["fields"]["stage"] for item in data["items"]] == ["1", "2", "3", "4"]


# ------------------------------------------------------------------ who may read


def test_four_kinds_of_outsider_get_the_same_404_byte_for_byte_and_the_store_is_not_called(api):
    serve, made, _ = api
    project = made["mine"].project_id
    outsiders = {
        "foreign_tenant": (made["other_tenant"].session_id,
                           Principal("r", {}, {(TENANT, project): frozenset({Role.VIEWER})})),
        "foreign_project": (made["other_project"].session_id,
                            Principal("r", {}, {(TENANT, project): frozenset({Role.VIEWER})})),
        "service": (made["mine"].session_id,
                    Principal("w", {TENANT: frozenset({Role.TENANT_ADMIN})}, {}, is_service=True)),
        "unknown": (uuid4(), Principal("r", {}, {(TENANT, project): frozenset({Role.VIEWER})})),
    }
    bodies = {}
    for name, (target, principal) in outsiders.items():
        client, store = serve(principal=principal)
        response = client.get(URL.format(target))
        assert response.status_code == 404, name
        assert response.headers["cache-control"] == "private, no-store"
        assert store.requests == [], name
        bodies[name] = response.content
    assert len(set(bodies.values())) == 1, bodies
    assert b"not found" in next(iter(bodies.values())).lower()


def test_a_viewer_of_the_project_may_read_and_a_reader_of_another_project_may_not(api):
    serve, made, _ = api
    project = made["mine"].project_id
    admin = Principal("a", {TENANT: frozenset({Role.TENANT_ADMIN})}, {})
    elsewhere = (TENANT, made["other_project"].project_id)
    other = Principal("r", {}, {elsewhere: frozenset({Role.VIEWER})})
    assert serve(principal=admin)[0].get(URL.format(made["mine"].session_id)).status_code == 200
    assert serve(principal=other)[0].get(URL.format(made["mine"].session_id)).status_code == 404
    assert project != made["other_project"].project_id


@pytest.mark.parametrize("value", ["not-a-uuid", "123", "00000000-0000-0000-0000-00000000000g",
                                   "x' OR 1=1 --", "%7B%7D", "1" * 40])
def test_an_id_that_is_not_a_uuid_is_422_before_the_database_or_the_store(api, monkeypatch, value):
    serve, _, _ = api
    client, store = serve()

    def refuse(_):
        raise AssertionError("the database was touched")

    monkeypatch.setattr(dependencies, "create_session_factory", refuse)
    assert client.get(URL.format(value)).status_code == 422
    assert store.requests == []


# ------------------------------------------------------------------ when the store fails


@pytest.mark.parametrize("error,status,code", [
    (httpx.ConnectError("refused"), 503, "log_store_unavailable"),
    (httpx.ReadError("reset"), 503, "log_store_unavailable"),
    (httpx.ReadTimeout("slow"), 504, "log_store_timeout"),
    (httpx.ConnectTimeout("no route"), 503, "log_store_unavailable"),
])
def test_a_failing_store_is_503_or_504_with_a_code_and_a_retry_hint(api, error, status, code):
    serve, made, _ = api
    client, _ = serve(error=error)
    response = client.get(URL.format(made["mine"].session_id))
    assert response.status_code == status
    assert response.json() == {"detail": {"code": code}}
    assert response.headers["retry-after"] == "5"
    assert response.headers["cache-control"] == "private, no-store"


@pytest.mark.parametrize("reply,status,code", [
    (httpx.Response(500, headers={"X-ClickHouse-Exception-Code": "241"}, content=b"secret"),
     503, "log_query_too_heavy"),
    (httpx.Response(500, headers={"X-ClickHouse-Exception-Code": "396"}, content=b"secret"),
     503, "log_query_too_heavy"),
    (httpx.Response(500, headers={"X-ClickHouse-Exception-Code": "60"}, content=b"secret"),
     503, "log_store_unavailable"),
    (httpx.Response(403, headers={"X-ClickHouse-Exception-Code": "516"}, content=b"secret"),
     503, "log_store_misconfigured"),
    (httpx.Response(502, content=b"secret"), 503, "log_store_unavailable"),
])
def test_what_the_store_says_is_mapped_and_never_shown(api, reply, status, code):
    serve, made, factory = api
    client, _ = serve(Store(factory, reply))
    response = client.get(URL.format(made["mine"].session_id))
    assert response.status_code == status and response.status_code != 403
    assert response.json() == {"detail": {"code": code}} and b"secret" not in response.content
    assert response.headers["retry-after"] == "5"


def test_an_unset_store_is_503_unconfigured_for_a_reader_and_404_for_an_outsider(api):
    serve, made, _ = api
    client, store = serve(settings=Settings(clickhouse_url=None))
    response = client.get(URL.format(made["mine"].session_id))
    assert response.status_code == 503 and response.json() == {
        "detail": {"code": "log_store_unconfigured"}}
    assert client.get(URL.format(uuid4())).status_code == 404
    assert store.requests == []


def test_the_rest_of_the_service_works_while_the_store_is_down(api):
    serve, made, _ = api
    client, _ = serve(error=httpx.ConnectError("down"))
    assert client.get(URL.format(made["mine"].session_id)).status_code == 503
    assert client.get("/healthz").status_code == 200
    assert client.get(f"/api/v1/vision/explorations/{made['mine'].session_id}/consistency"
                      ).status_code == 200


# ------------------------------------------------------------------ the database and the store

def test_no_database_connection_is_held_while_the_store_answers(api):
    serve, made, factory = api
    client, store = serve(delay=0.2)
    assert client.get(URL.format(made["mine"].session_id)).status_code == 200
    assert store.checked_out == [0, 0], "the transaction must be closed before the store is asked"
    assert factory.kw["bind"].pool.checkedout() == 0


def test_the_connection_is_released_when_the_store_fails_too(api):
    serve, made, factory = api
    client, _ = serve(error=httpx.ReadTimeout("slow"))
    client.get(URL.format(made["mine"].session_id))
    assert factory.kw["bind"].pool.checkedout() == 0


def test_the_scope_ids_of_a_session_belong_to_it_alone(world):
    factory, _, made = world
    with factory() as db:
        repository = SqlAlchemyVisionRepository(db)
        mine = repository.log_scope_ids(TENANT, made["mine"].session_id)
        sibling = repository.log_scope_ids(TENANT, made["sibling"].session_id)
        wrong_tenant = repository.log_scope_ids("tenant-b", made["mine"].session_id)
        unknown = repository.log_scope_ids(TENANT, uuid4())
        theirs = repository.log_scope_ids("tenant-b", made["other_tenant"].session_id)
    assert (len(mine[0]), len(mine[1])) == (3, 2) and (len(sibling[0]), len(sibling[1])) == (2, 1)
    assert not set(mine[0]) & set(sibling[0]) and not set(mine[1]) & set(sibling[1])
    assert wrong_tenant == ([], []) and unknown == ([], []) and len(theirs[0]) == 1
    assert all(re.fullmatch(r"[0-9a-f-]{36}", value) for value in mine[0] + mine[1])


def test_the_scope_ids_are_newest_first_and_capped(world, monkeypatch):
    factory, _, made = world
    scope = made["mine"]
    with factory() as db:
        ids = SqlAlchemyVisionRepository(db).log_scope_ids(TENANT, scope.session_id)[0]
        ordered = [str(row) for row in db.scalars(
            select(VisualOperationModel.id).where(
                VisualOperationModel.session_id == scope.session_id
            ).order_by(VisualOperationModel.sequence.desc()))]
    assert ids == ordered
    from infrastructure.persistence import repositories

    monkeypatch.setattr(repositories, "LOG_MAX_SCOPE_IDS", 2)
    with factory() as db:
        capped = SqlAlchemyVisionRepository(db).log_scope_ids(TENANT, scope.session_id)[0]
    assert capped == ordered[:2]
    assert LOG_MAX_SCOPE_IDS == 2000


def test_the_scope_cap_is_not_below_the_largest_operation_budget_of_a_session():
    # Past the cap the lines that carry only an operation id (no session_id) would vanish silently.
    from application.vision_agent_loop import worker_operation_budget

    assert LOG_MAX_SCOPE_IDS >= worker_operation_budget()


# ------------------------------------------------------------------ the wiring


def test_the_route_is_published_under_the_api_prefix_and_is_get_only():
    path = "/api/v1/vision/explorations/{session_id}/logs"
    operations = app.openapi()["paths"][path]
    assert set(operations) == {"get"}
    parameters = {p["name"]: p for p in operations["get"]["parameters"]}
    # The rest are the authentication headers every route takes from `current_principal`.
    assert {"session_id", "limit", "after", "min_level"} <= set(parameters)
    assert not {"tenant_id", "project_id", "query", "sql", "logql"} & set(parameters)
    assert parameters["limit"]["schema"]["maximum"] == LOG_MAX_LINES
    assert parameters["limit"]["schema"]["default"] == 500


def test_the_retention_in_code_is_the_ttl_of_the_table():
    sql = INIT_SQL.read_text(encoding="utf-8")
    assert re.search(rf"TTL\s+toDateTime\(ts\)\s*\+\s*INTERVAL\s+{LOG_RETENTION_DAYS}\s+DAY", sql)
    assert len(re.findall(r"INTERVAL\s+\d+\s+DAY", sql)) == 1


def test_the_settings_for_the_store_have_safe_defaults_and_read_the_environment(monkeypatch):
    for name in ("CLICKHOUSE_URL", "CLICKHOUSE_READER_USER", "CLICKHOUSE_READER_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    defaults = Settings(_env_file=None)
    assert defaults.clickhouse_url is None and defaults.clickhouse_reader_password is None
    assert defaults.clickhouse_reader_user == "log_reader"
    monkeypatch.setenv("CLICKHOUSE_URL", "http://clickhouse:8123")
    monkeypatch.setenv("CLICKHOUSE_READER_PASSWORD", "from-env")
    configured = Settings(_env_file=None)
    assert configured.clickhouse_url == "http://clickhouse:8123"
    assert configured.clickhouse_reader_password == "from-env"
