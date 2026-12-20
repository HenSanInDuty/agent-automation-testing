import re
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]

# Compose merges these in order; a service is "declared first" in the earliest file that names it.
COMPOSE_FILES = (
    "docker-compose.yml",
    "docker-compose.codex.yml",
    "docker-compose.agent-loop.yml",
    "docker-compose.spool-volume.yml",
)


def _services(name: str) -> dict:
    return yaml.safe_load((ROOT / name).read_text())["services"]


def _parser_section(name: str) -> str:
    text = (ROOT / "observability/fluent-bit/parsers.conf").read_text()
    return next(s for s in text.split("[PARSER]") if re.search(rf"Name\s+{name}\b", s))


def _fluent_sections(kind: str) -> list[dict[str, str]]:
    """Key/value pairs of every `[KIND]` block of fluent-bit.conf (comments dropped)."""
    text = (ROOT / "observability/fluent-bit/fluent-bit.conf").read_text()
    sections: list[dict[str, str]] = []
    for block in re.split(r"^\[", text, flags=re.MULTILINE)[1:]:
        header, _, body = block.partition("]")
        if header.strip().upper() != kind:
            continue
        pairs = (line.split(None, 1) for line in body.splitlines() if line.strip())
        sections.append({p[0]: p[1].strip() for p in pairs if len(p) == 2 and p[0][0] != "#"})
    return sections


def _env_default(value: str) -> str:
    """`${NAME:-default}` -> `default`."""
    match = re.fullmatch(r"\$\{[A-Z_]+:-(.+)\}", value)
    assert match, value
    return match.group(1)


def test_observability_stack_reads_files_and_redacts_before_the_log_store() -> None:
    fluent = (ROOT / "observability/fluent-bit/fluent-bit.conf").read_text()
    compose = (ROOT / "docker-compose.yml").read_text()

    assert "Read_from_Head    On" in fluent
    assert "Refresh_Interval  5" in fluent
    assert "DB                /buffers/tail.db" in fluent
    assert "Only first-party JSON envelopes proceed to ClickHouse" in (
        ROOT / "observability/fluent-bit/redact.lua"
    ).read_text()
    assert "fluent-bit:" in compose
    assert "build: ./observability/fluent-bit" in compose
    assert "until nc -z rustfs 9000" in compose


def test_loki_and_grafana_are_gone_from_compose_env_and_the_tree() -> None:
    removed = ("loki", "grafana")
    for name in COMPOSE_FILES:
        compose = yaml.safe_load((ROOT / name).read_text())
        assert not set(removed) & set(compose["services"]), name
        assert not {"loki-data", "grafana-data"} & set(compose.get("volumes") or {}), name
        for service in compose["services"].values():
            assert not set(removed) & set(service.get("depends_on") or {}), name
    for name in ("docker-compose.yml", ".env.example"):
        assert "GRAFANA_" not in (ROOT / name).read_text(), name
    for directory in ("observability/loki", "observability/grafana"):
        assert not (ROOT / directory).exists(), directory


def test_fluent_bit_reads_the_container_log_files_the_engine_writes() -> None:
    fluent = (ROOT / "observability/fluent-bit/fluent-bit.conf").read_text()
    service = _services("docker-compose.yml")["fluent-bit"]

    assert "Path              /var/lib/docker/containers/${CONTAINER_LOG_GLOB}" in fluent
    assert "Parser            ${CONTAINER_LOG_PARSER}" in fluent
    # Without any variable set the pipeline is what it was on Docker: same mount, glob and parser.
    assert "${CONTAINER_LOG_DIR:-/var/lib/docker/containers}:/var/lib/docker/containers:ro" in (
        service["volumes"]
    )
    assert service["environment"]["CONTAINER_LOG_GLOB"] == "${CONTAINER_LOG_GLOB:-*/*-json.log}"
    assert service["environment"]["CONTAINER_LOG_PARSER"] == "${CONTAINER_LOG_PARSER:-docker}"
    assert "Name        docker\n    Format      json" in _parser_section("docker")

    env_example = (ROOT / ".env.example").read_text()
    for line in (
        "CONTAINER_LOG_DIR=/var/lib/docker/containers",
        "CONTAINER_LOG_GLOB=*/*-json.log",
        "CONTAINER_LOG_PARSER=docker",
        "#   CONTAINER_LOG_DIR=/var/lib/kiri-daemon/.local/share/kiri/containers",
        "#   CONTAINER_LOG_GLOB=*/container.log",
        "#   CONTAINER_LOG_PARSER=kiri_raw",
    ):
        assert line in env_example.splitlines()


def test_kiri_parser_keeps_the_json_envelope_and_drops_the_binary_frame_header() -> None:
    section = _parser_section("kiri_raw")
    assert re.search(r"Format\s+regex", section)
    pattern = re.search(r"Regex\s+(.+)", section).group(1).strip().replace("(?<", "(?P<")
    envelope = '{"timestamp":"2026-12-13T12:53:32+00:00","level":"info","service":"auto-at-x"}'

    # Kiri frame: NUL/length/timestamp bytes, then the raw stdout line. The header may hold a brace.
    headers = ("\x00\x00\x01\xe3\x02\x18\xf0\xd1T\xa0dc\xbb", "\x00\x00\x00H\x02\x18{\x00\xd1T")
    for header in headers:
        match = re.search(pattern, header + envelope)
        assert match and match.group("log") == envelope

    # Not first-party: no match, so it never reaches the log store. Same for a cut header.
    assert not re.search(pattern, "\x00\x00\x01\xe3INFO  [alembic.runtime.migration] Context impl")
    assert not re.search(pattern, '\x00\x00\x01\xe3{"level":"info","ts":"2026-11-25T13:18:33Z"}')
    assert not re.search(pattern, "\x00\x00\x01\xe3\x02\x18\xf0\xd1T")


def test_every_service_bounds_its_container_log_file() -> None:
    declared: set[str] = set()
    expected_first_declared = {
        "docker-compose.codex.yml": {"codex-bridge", "claude-bridge"},
        "docker-compose.agent-loop.yml": {"task-target"},
        "docker-compose.spool-volume.yml": {"spool-init"},
    }

    for name in COMPOSE_FILES:
        services = _services(name)
        first_declared = set(services) - declared
        declared |= set(services)
        if name in expected_first_declared:
            assert first_declared == expected_first_declared[name], name
        assert first_declared, name
        for service in sorted(first_declared):
            logging = services[service].get("logging")
            assert logging, f"{name}: {service} has no logging"
            assert logging["driver"] == "json-file", f"{name}: {service}"
            assert logging["options"] == {"max-size": "10m", "max-file": "3"}, f"{name}: {service}"


def test_no_temporal_service_or_volume_is_left_in_compose() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    left = {
        name
        for name in (*compose["services"], *(compose.get("volumes") or {}))
        if name.startswith("temporal")
    }

    assert not left


def test_the_worker_service_is_job_worker_in_every_compose_file() -> None:
    """A half-done rename would leave an overlay creating a stray `temporal-worker` service."""
    for name in COMPOSE_FILES:
        services = _services(name)
        assert "temporal-worker" not in services, name
        # Every overlay tunes the worker (env, volume or dependency), so each must name it.
        assert "job-worker" in services, name


def test_fluent_bit_sends_every_record_to_clickhouse_and_nowhere_else() -> None:
    outputs = {section["Name"]: section for section in _fluent_sections("OUTPUT")}

    assert set(outputs) == {"http"}
    http = outputs["http"]
    assert (http["Match"], http["Host"], http["Port"]) == ("docker.*", "clickhouse", "8123")
    assert http["URI"] == (
        "/?query=INSERT%20INTO%20logs.app_logs%20(body)%20FORMAT%20JSONAsString"
    )
    assert http["Format"] == "json_lines"
    assert http["json_date_key"] == "false"
    assert http["http_user"] == "log_writer"
    assert http["http_passwd"] == "${CLICKHOUSE_WRITER_PASSWORD}"
    assert http["compress"] == "gzip"
    assert http["Retry_Limit"] == "10"
    assert http["storage.total_limit_size"] == "256M"
    assert "http.response_timeout" in http
    assert _fluent_sections("SERVICE")[0]["scheduler.cap"] == "60"
    assert "loki" not in (ROOT / "observability/fluent-bit/fluent-bit.conf").read_text().lower()


def test_clickhouse_service_is_internal_and_gets_both_passwords() -> None:
    services = _services("docker-compose.yml")
    clickhouse = services["clickhouse"]
    env_example = dict(
        line.split("=", 1)
        for line in (ROOT / ".env.example").read_text().splitlines()
        if line.startswith("CLICKHOUSE_") and "=" in line
    )

    assert clickhouse["build"] == "./observability/clickhouse"
    assert "ports" not in clickhouse
    assert "clickhouse-data:/var/lib/clickhouse" in clickhouse["volumes"]
    assert "clickhouse-data" in yaml.safe_load((ROOT / "docker-compose.yml").read_text())["volumes"]
    assert clickhouse["logging"] == services["fluent-bit"]["logging"]  # *default-logging
    assert clickhouse["healthcheck"]["test"][-1] == "http://localhost:8123/ping"
    # users.xml reads both with from_env: a missing one stops the server, and with it fluent-bit.
    for name in ("CLICKHOUSE_WRITER_PASSWORD", "CLICKHOUSE_READER_PASSWORD"):
        default = _env_default(clickhouse["environment"][name])
        assert default.endswith("development-only")
        assert env_example[name] == default
    writer = services["fluent-bit"]["environment"]["CLICKHOUSE_WRITER_PASSWORD"]
    assert _env_default(writer) == env_example["CLICKHOUSE_WRITER_PASSWORD"]
    assert services["fluent-bit"]["depends_on"]["clickhouse"] == {"condition": "service_healthy"}
    assert set(services["fluent-bit"]["depends_on"]) == {"clickhouse"}
    control_plane = services["control-plane"]["environment"]
    assert control_plane["CLICKHOUSE_URL"] == "http://clickhouse:8123"
    assert control_plane["CLICKHOUSE_READER_USER"] == "log_reader"
    assert _env_default(control_plane["CLICKHOUSE_READER_PASSWORD"]) == env_example[
        "CLICKHOUSE_READER_PASSWORD"
    ]
    assert "CLICKHOUSE_WRITER_PASSWORD" not in control_plane


def test_clickhouse_table_keeps_thirty_days_and_derives_columns_from_body() -> None:
    sql = (ROOT / "observability/clickhouse/init.sql").read_text()

    assert "CREATE TABLE IF NOT EXISTS logs.app_logs" in sql
    assert "body           String CODEC(ZSTD(3))" in sql
    assert "TTL toDateTime(ts) + INTERVAL 30 DAY DELETE" in sql
    assert "ttl_only_drop_parts = 1" in sql
    assert "PARTITION BY toDate(ts)" in sql
    assert "ORDER BY (toStartOfHour(ts), service, ts)" in sql
    for column in ("session_id", "operation_id", "job_id"):
        assert re.search(rf"INDEX idx_\w+\s+{column}\s+TYPE bloom_filter", sql)
    dockerfile = (ROOT / "observability/clickhouse/Dockerfile").read_text()
    assert re.search(r"^FROM clickhouse/clickhouse-server:\d+\.\d+\.\d+$", dockerfile, re.M)
    assert "/docker-entrypoint-initdb.d/init.sql" in dockerfile


def test_clickhouse_users_are_least_privilege_and_hold_no_password() -> None:
    xml = (ROOT / "observability/clickhouse/users.xml").read_text()
    root = ET.fromstring(xml)

    def grants(user: str) -> list[str]:
        return [q.text for q in root.findall(f"users/{user}/grants/query")]

    assert grants("log_writer") == ["GRANT INSERT ON logs.app_logs"]
    assert grants("log_reader") == ["GRANT SELECT ON logs.app_logs"]
    assert root.findtext("profiles/log_reader/readonly") == "1"
    assert root.findtext("profiles/log_writer/readonly") == "0"
    # Below the 5 s client timeout so ClickHouse answers before the client gives up.
    assert root.findtext("profiles/log_reader/max_execution_time") == "4"
    assert root.findtext("profiles/log_reader/max_result_rows") == "2000"
    assert root.findtext("profiles/log_reader/result_overflow_mode") == "throw"
    assert root.find("users/log_writer/password").attrib == {
        "from_env": "CLICKHOUSE_WRITER_PASSWORD"
    }
    assert root.find("users/log_reader/password").attrib == {
        "from_env": "CLICKHOUSE_READER_PASSWORD"
    }
    for password in root.iter("password"):
        assert not (password.text or "").strip()
    for hashed in ("password_sha256_hex", "password_double_sha1_hex"):
        assert not list(root.iter(hashed))
    # Nobody may log in as `default` from another container.
    assert {ip.text for ip in root.findall("users/default/networks/ip")} == {"127.0.0.1", "::1"}
    for user in ("log_writer", "log_reader"):
        assert "::/0" not in {ip.text for ip in root.findall(f"users/{user}/networks/ip")}


def test_clickhouse_server_config_logs_to_the_console_and_avoids_the_known_crash() -> None:
    xml = (ROOT / "observability/clickhouse/config.xml").read_text()
    root = ET.fromstring(xml)

    assert root.findtext("logger/console") == "1"
    assert root.findtext("logger/level") == "warning"
    assert root.find("logger/log").attrib == {"remove": "1"}
    assert root.find("logger/errorlog").attrib == {"remove": "1"}
    assert root.find("query_log").attrib == {"remove": "1"}
    assert root.findtext("mark_cache_size") == "134217728"
    # Setting it makes the server refuse to start (BAD_ARGUMENTS, survey section 2).
    assert root.find("background_pool_size") is None
