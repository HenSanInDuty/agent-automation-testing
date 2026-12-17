import json
import re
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


def test_observability_stack_keeps_correlation_fields_out_of_loki_labels() -> None:
    fluent = (ROOT / "observability/fluent-bit/fluent-bit.conf").read_text()
    dashboard = json.loads(
        (ROOT / "observability/grafana/dashboards/run-investigation.json").read_text()
    )
    grafana_dockerfile = (ROOT / "observability/grafana/Dockerfile").read_text()
    dashboard_provisioning = (
        ROOT / "observability/grafana/provisioning/dashboards/dashboard.yaml"
    ).read_text()
    compose = (ROOT / "docker-compose.yml").read_text()

    assert "Labels        service=$service,environment=$environment,level=$level" in fluent
    assert "Read_from_Head    On" in fluent
    assert "Refresh_Interval  5" in fluent
    assert "DB                /buffers/tail.db" in fluent
    assert "correlation_id" not in fluent.split("Labels", 1)[1].split("\n", 1)[0]
    assert "Only first-party JSON envelopes proceed to Loki" in (
        ROOT / "observability/fluent-bit/redact.lua"
    ).read_text()
    assert ' |= "$search_id"' in dashboard["panels"][0]["targets"][0]["expr"]
    assert dashboard["templating"]["list"][0]["name"] == "search_id"
    assert dashboard["panels"][0]["options"]["showTime"] is True
    failures = next(panel for panel in dashboard["panels"] if panel["id"] == 2)
    expression = failures["targets"][0]["expr"]
    assert 'stage!="operation_ack"' in expression
    assert 'stage!="operation_read"' in expression
    assert 'line_format' in expression
    assert 'OPERATION {{.operation_status}}' in expression
    assert 'reason={{.outcome_code}}' in expression
    assert failures["gridPos"]["y"] == 0
    assert "fluent-bit:" in compose and "loki:" in compose and "grafana:" in compose
    assert "build: ./observability/loki" in compose
    assert "build: ./observability/fluent-bit" in compose
    assert "build: ./observability/grafana" in compose
    assert "COPY dashboards /etc/grafana/dashboards" in grafana_dockerfile
    assert "path: /etc/grafana/dashboards" in dashboard_provisioning
    assert "until nc -z rustfs 9000" in compose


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

    # Not first-party: no match, so it never reaches Loki. Same for a header cut by a newline.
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


def test_infrastructure_services_do_not_log_at_info() -> None:
    loki = yaml.safe_load((ROOT / "observability/loki/loki-config.yaml").read_text())

    assert loki["server"]["log_level"] == "warn"
    # ADR-006: the retention is a user decision, not part of the log-volume fix.
    assert loki["limits_config"]["retention_period"] == "720h"
    assert _services("docker-compose.yml")["temporal"]["environment"]["LOG_LEVEL"] == "warn"
