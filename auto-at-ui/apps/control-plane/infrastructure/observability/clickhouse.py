"""Read the log lines of one Vision session from ClickHouse (ADR-052).

The reader speaks the HTTP interface as the read-only `log_reader` user. Every value reaches the
server as a `param_*` field of a multipart form, never inside the query text, so nothing a session
or a caller holds can change the SQL. What it returns is a short allow-list of each line: the
stored `body` is parsed here and never passed on, and a line that is not the session's is dropped
even though the query already selected by its ids (defence in depth, because the store itself
has no notion of a tenant). The query selects exactly the lines that survive that check (the
event pattern and the owner), so `LIMIT limit + 1` and `truncated` count valid lines only.
"""

import asyncio
import hashlib
import json
import logging
import math
import re
import unicodedata
from collections.abc import Sequence
from datetime import UTC, datetime

import httpx
from domain.log_lines import (
    LOG_QUERY_TIMEOUT_SECONDS,
    LogLine,
    LogPage,
    LogQueryTooHeavy,
    LogStoreError,
    LogStoreMisconfigured,
    LogStoreTimeout,
    LogStoreUnavailable,
)

from infrastructure.observability.logging import log_event

logger = logging.getLogger(__name__)

MAX_RESPONSE_BYTES = 8 * 1024 * 1024
# Hard ceiling for the whole exchange: the httpx read timeout only bounds the gap between chunks.
HARD_TIMEOUT_SECONDS = 8
MESSAGE_CHARS = 300
FIELD_TEXT_CHARS = 200
MAX_FIELDS = 32
# TOO_MANY_ROWS, TIMEOUT_EXCEEDED, TOO_SLOW, MEMORY_LIMIT_EXCEEDED, TOO_MANY_ROWS_OR_BYTES.
HEAVY_QUERY_CODES = frozenset({158, 159, 160, 241, 396})

SERVICE_PREFIX = "auto-at-"
EVENT_NAME = re.compile(r"[a-z0-9_.]{1,80}")
ANSI_SEQUENCE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
STREAM_EXCEPTION_CODE = re.compile(r"Code: (\d+)")
SKIPPED_EVENT = "api.request.completed"

# Keys of a log body that may be shown. Everything else (ids of the tenant and the project,
# trace and correlation ids, paths, file names, nested objects) is left out, so a field added to
# an event later does not appear until it is listed here. Checked against the real events.
ALLOWED_FIELDS = frozenset({
    "stage", "method", "status_code", "duration_ms", "operation_id", "operation_sequence",
    "operation_status", "outcome_code", "outcome", "purpose", "action_kind", "code", "error_type",
    "state", "reason_code", "reason", "operation_count", "mode", "snapshot_id", "skipped_count",
    "observed_count", "candidates", "schema_rejections", "job_id", "call_sequence",
    "request_sequence", "failure_code", "failure_stage", "phase", "status", "interaction_scope",
    "scrollable", "truncated", "capture_stage", "role", "attempts", "context_resets",
    "browser_connected", "page_closed", "state_mismatches", "timeout_ms", "quiet_required_ms",
    "longest_observed_stable_ms", "samples", "scroll_changes", "state_changes", "url_changes",
    "visible_state_changes", "form_presence_changes", "form_value_changes", "registered",
    "published", "finished",
})
ALLOWED_PREFIXES = ("page_text_", "motion_")

_HEAD = (
    "SELECT ts, service, level, event, message, body FROM logs.app_logs "
    "WHERE ts >= {a:DateTime64(3,'UTC')} AND ts <= {b:DateTime64(3,'UTC')} "
    "AND event != 'api.request.completed' AND match(event, '^[a-z0-9_.]{1,80}$') "
)
_LEVELS = "AND level IN {levels:Array(String)} "
# What `_line` keeps, as a condition: the store must select exactly that set, because `LIMIT` and
# `truncated` count rows. A line owned by another session is not the session's even when it carries
# one of its operation or job ids; a column is '' when the body has no (string) value for it.
_TAIL = (
    "AND (session_id = {sid:String} OR (session_id = '' AND "
    "(operation_id IN {ops:Array(String)} OR job_id IN {jobs:Array(String)}))) "
    "ORDER BY ts DESC LIMIT {n:UInt32}"
)


def _time(value: datetime) -> str:
    """`DateTime64(3, 'UTC')` text: `YYYY-MM-DD hh:mm:ss.fff` (not ISO with `T` and `Z`)."""
    value = value.astimezone(UTC)
    return value.strftime("%Y-%m-%d %H:%M:%S.") + f"{value.microsecond // 1000:03d}"


def _array(values: Sequence[str]) -> str:
    """A ClickHouse array literal for an `Array(String)` parameter."""
    quoted = ("'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'" for value in values)
    return "[" + ",".join(quoted) + "]"


def _clean(value: str, limit: int) -> str:
    """Text for a person: no ANSI, control or line-break characters, at most `limit` characters."""
    value = ANSI_SEQUENCE.sub("", value)
    out = []
    for char in value:
        category = unicodedata.category(char)
        if char in "\t\n\r" or category in ("Zl", "Zp"):
            out.append(" ")
        elif category not in ("Cc", "Cs"):
            out.append(char)
    return "".join(out)[:limit]


def _fields(body: dict) -> dict:
    kept: dict = {}
    for key, value in body.items():
        if len(kept) >= MAX_FIELDS:
            break
        if key not in ALLOWED_FIELDS and not key.startswith(ALLOWED_PREFIXES):
            continue
        if value is None or isinstance(value, bool | int):
            kept[key] = value
        elif isinstance(value, float):
            if math.isfinite(value):
                kept[key] = value
        elif isinstance(value, str):
            kept[key] = _clean(value, FIELD_TEXT_CHARS)
    return kept


def _int(value: str | None) -> int | None:
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


class ClickHouseLogReader:
    """`LogReader` over the ClickHouse HTTP interface; the caller owns `client`."""

    def __init__(
        self, client: httpx.AsyncClient, base_url: str, user: str, password: str
    ) -> None:
        self._client = client
        self._url = base_url.rstrip("/") + "/"
        self._headers = {"X-ClickHouse-User": user, "X-ClickHouse-Key": password}

    async def read(
        self,
        *,
        session_id: str,
        operation_ids: Sequence[str],
        job_ids: Sequence[str],
        start: datetime,
        end: datetime,
        limit: int,
        levels: Sequence[str] | None,
    ) -> LogPage:
        sql = _HEAD + (_LEVELS if levels else "") + _TAIL
        form = {
            "param_a": _time(start), "param_b": _time(end), "param_sid": session_id,
            "param_ops": _array(operation_ids), "param_jobs": _array(job_ids),
            "param_n": str(limit + 1),
        }
        if levels:
            form["param_levels"] = _array(levels)
        files = {"query": (None, sql), **{name: (None, value) for name, value in form.items()}}
        timeout = httpx.Timeout(LOG_QUERY_TIMEOUT_SECONDS, connect=2)
        try:
            async with asyncio.timeout(HARD_TIMEOUT_SECONDS):
                async with self._client.stream(
                    "POST", self._url, params={"default_format": "JSONEachRow"}, files=files,
                    headers=self._headers, timeout=timeout,
                ) as response:
                    raw = await self._body(response)
        except LogStoreError:
            raise
        except (httpx.ConnectTimeout, httpx.PoolTimeout):
            # No connection was made (a stopped container can look like this): not a slow answer.
            raise self._failure(LogStoreUnavailable) from None
        except (TimeoutError, httpx.TimeoutException):
            raise self._failure(LogStoreTimeout) from None
        except httpx.InvalidURL:
            raise self._failure(LogStoreMisconfigured) from None
        except httpx.HTTPError:
            raise self._failure(LogStoreUnavailable) from None
        return self._page(raw, session_id, set(operation_ids), set(job_ids), limit)

    @staticmethod
    def _failure(kind: type[LogStoreError], **context) -> LogStoreError:
        error = kind()
        log_event(
            logger, logging.WARNING, "log_store.read_failed", "The log store could not be read.",
            failure_code=error.code, **context,
        )
        return error

    async def _body(self, response: httpx.Response) -> bytes:
        status = response.status_code
        code = _int(response.headers.get("X-ClickHouse-Exception-Code"))
        if status in (401, 403):
            raise self._failure(LogStoreMisconfigured, http_status=status, clickhouse_code=code)
        if status != 200 or code is not None:
            kind = LogQueryTooHeavy if code in HEAVY_QUERY_CODES else LogStoreUnavailable
            raise self._failure(kind, http_status=status, clickhouse_code=code)
        chunks, size = [], 0
        async for chunk in response.aiter_bytes():
            size += len(chunk)
            if size > MAX_RESPONSE_BYTES:
                raise self._failure(LogQueryTooHeavy, http_status=status, reason_code="too_large")
            chunks.append(chunk)
        raw = b"".join(chunks)
        if b"__exception__" in raw[-2048:]:
            # An error after the first byte was sent: the status is already 200.
            found = STREAM_EXCEPTION_CODE.search(raw[-2048:].decode("utf-8", errors="replace"))
            code = int(found.group(1)) if found else None
            kind = LogQueryTooHeavy if code in HEAVY_QUERY_CODES else LogStoreUnavailable
            raise self._failure(kind, http_status=status, clickhouse_code=code)
        return raw

    def _page(
        self, raw: bytes, session_id: str, operations: set[str], jobs: set[str], limit: int
    ) -> LogPage:
        kept = []
        for text in raw.decode("utf-8", errors="replace").split("\n"):
            try:
                row = json.loads(text) if text.strip() else None
            except ValueError:
                continue
            if not isinstance(row, dict):
                continue
            line = self._line(row, session_id, operations, jobs)
            if line is not None:
                kept.append(line)
        kept.sort(key=lambda item: (item[0].timestamp, item[1]))
        lines, seen = [], {}
        for line, base in kept[-limit:]:
            count = seen.get(base, 0)
            seen[base] = count + 1
            lines.append(line if count == 0 else _with_id(line, f"{base}-{count}"))
        return LogPage(lines=lines, truncated=len(kept) > limit)

    @staticmethod
    def _line(
        row: dict, session_id: str, operations: set[str], jobs: set[str]
    ) -> tuple[LogLine, str] | None:
        columns = ("ts", "service", "level", "event", "message", "body")
        values = {key: row.get(key) for key in columns}
        if not all(isinstance(value, str) for value in values.values()):
            return None
        event = values["event"]
        if event == SKIPPED_EVENT or not EVENT_NAME.fullmatch(event):
            return None
        try:
            timestamp = datetime.strptime(values["ts"], "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=UTC)
            body = json.loads(values["body"])
        except ValueError:
            return None
        if not isinstance(body, dict):
            return None
        owner, operation, job = (body.get(key) for key in ("session_id", "operation_id", "job_id"))
        if isinstance(owner, str) and owner and owner != session_id:
            return None
        belongs = (
            owner == session_id
            or (isinstance(operation, str) and operation in operations)
            or (isinstance(job, str) and job in jobs)
        )
        if not belongs:
            return None
        base = hashlib.sha256(f"{values['ts']}\n{values['body']}".encode()).hexdigest()[:16]
        service = values["service"].removeprefix(SERVICE_PREFIX)
        line = LogLine(
            id=base, timestamp=timestamp, level=_clean(values["level"], 20).lower(),
            service=_clean(service, 60), event=event,
            message=_clean(values["message"], MESSAGE_CHARS), fields=_fields(body),
        )
        return line, base


def _with_id(line: LogLine, new_id: str) -> LogLine:
    return LogLine(
        id=new_id, timestamp=line.timestamp, level=line.level, service=line.service,
        event=line.event, message=line.message, fields=line.fields,
    )
