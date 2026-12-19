"""ADR-052: the ClickHouse reader of session log lines, against `httpx.MockTransport`.

The transport only shows what the reader sends and how it reads answers; the SQL itself is
checked against a real ClickHouse in the QA of phase 3, not here.
"""

import asyncio
import json
import logging
import re
import time
from datetime import UTC, datetime, timedelta, timezone

import httpx
import pytest
from domain.log_lines import (
    LogQueryTooHeavy,
    LogStoreMisconfigured,
    LogStoreTimeout,
    LogStoreUnavailable,
)
from infrastructure.observability import clickhouse as module
from infrastructure.observability.clickhouse import (
    ALLOWED_FIELDS,
    ClickHouseLogReader,
)

SID = "9e21e389-8145-4870-824e-8a38013ea86e"
OTHER = "265039e4-609e-4abf-8280-b19209adf35c"
OP = "34141b7f-6fe5-4729-8a94-fb4bf6e5810f"
JOB = "c46b9da7-d42f-480c-91b9-e8b5f3b762ac"
START = datetime(2026, 12, 17, 14, 0, tzinfo=UTC)
END = START + timedelta(hours=1)
PASSWORD = "reader-password-for-tests-only"


def body(event="vision.request_completed", level="info", service="auto-at-playwright-worker",
         message="Vision worker request completed.", **fields):
    return {"timestamp": "2026-12-17T14:00:01.123456+00:00", "level": level, "service": service,
            "environment": "local", "event": event, "message": message, **fields}


def row(payload=None, *, ts="2026-12-17 14:00:01.123", raw_body=None, **columns):
    """One JSONEachRow line as ClickHouse returns it (columns derived from the body)."""
    payload = body(session_id=SID) if payload is None else payload
    text = json.dumps(payload) if raw_body is None else raw_body
    line = {"ts": ts, "service": payload.get("service", ""), "level": payload.get("level", ""),
            "event": payload.get("event", ""), "message": payload.get("message", ""), "body": text}
    return json.dumps(line | columns)


def multipart(request: httpx.Request) -> dict[str, str]:
    boundary = request.headers["content-type"].split("boundary=")[1].encode()
    form = {}
    for part in request.content.split(b"--" + boundary)[1:-1]:
        head, _, value = part.partition(b"\r\n\r\n")
        form[re.search(rb'name="([^"]+)"', head).group(1).decode()] = value[:-2].decode()
    return form


def read(answer, *, limit=500, levels=None, operations=(OP,), jobs=(JOB,), session=SID,
         seen=None, start=START, end=END):
    """Run the reader against `answer` (a `httpx.Response`, an exception or a callable)."""

    def handler(request):
        if seen is not None:
            seen.append(request)
        if callable(answer):
            return answer(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            reader = ClickHouseLogReader(client, "http://clickhouse.test:8123", "log_reader",
                                         PASSWORD)
            return await reader.read(
                session_id=session, operation_ids=list(operations), job_ids=list(jobs),
                start=start, end=end, limit=limit, levels=levels,
            )

    return asyncio.run(go())


def ok(*rows):
    return httpx.Response(200, content="\n".join(rows).encode() + b"\n")


# ------------------------------------------------------------------ what the reader sends


def test_the_request_names_the_user_and_sends_every_value_as_a_param_field():
    seen = []
    read(ok(), seen=seen, limit=500, levels=("warn", "error"))
    request = seen[0]
    assert request.method == "POST" and request.url.path == "/"
    assert request.url.params["default_format"] == "JSONEachRow"
    assert request.headers["X-ClickHouse-User"] == "log_reader"
    assert request.headers["X-ClickHouse-Key"] == PASSWORD
    form = multipart(request)
    assert form["param_a"] == "2026-12-17 14:00:00.000"
    assert form["param_b"] == "2026-12-17 15:00:00.000"
    assert form["param_sid"] == SID and form["param_n"] == "501"
    assert form["param_ops"] == f"['{OP}']" and form["param_jobs"] == f"['{JOB}']"
    assert form["param_levels"] == "['warn','error']"
    assert "level IN {levels:Array(String)}" in form["query"]
    assert "event != 'api.request.completed'" in form["query"]
    assert "ORDER BY ts DESC LIMIT {n:UInt32}" in form["query"]
    assert "password" not in request.url.query.decode().lower()


def test_without_levels_the_query_has_no_level_condition_and_no_levels_param():
    seen = []
    read(ok(), seen=seen)
    form = multipart(seen[0])
    assert "level IN" not in form["query"] and "param_levels" not in form


def test_times_are_sent_in_utc_with_milliseconds_whatever_the_offset():
    seen = []
    plus7 = datetime(2026, 12, 17, 21, 0, 0, 999_999, tzinfo=timezone(timedelta(hours=7)))
    read(ok(), seen=seen, start=plus7, end=END)
    assert multipart(seen[0])["param_a"] == "2026-12-17 14:00:00.999"


HOSTILE = ["x' OR 1=1 --", "{", "}", "{sid:String}", "a\\'b", "'; DROP TABLE logs.app_logs; --",
           "\n", "é\u0000"]


@pytest.mark.parametrize("hostile", HOSTILE)
def test_values_never_reach_the_query_text(hostile):
    plain, hostile_seen = [], []
    read(ok(), seen=plain, levels=("info",))
    read(ok(), seen=hostile_seen, session=hostile, operations=[hostile, OP], jobs=[hostile],
         levels=(hostile,))
    form = multipart(hostile_seen[0])
    assert form["query"] == multipart(plain[0])["query"]  # the text is the same constant
    assert form["param_sid"] == hostile
    assert form["param_levels"] == module._array([hostile])
    assert form["param_ops"] == module._array([hostile, OP])


def test_many_ids_go_in_the_form_not_in_the_url():
    seen = []
    ids = [f"00000000-0000-4000-8000-{n:012d}" for n in range(2000)]
    read(ok(), seen=seen, operations=ids)
    assert len(str(seen[0].url)) < 200
    assert multipart(seen[0])["param_ops"].count("'") == 4000


# ------------------------------------------------------------------ what comes back


def test_a_normal_answer_becomes_ascending_lines_with_a_short_field_list():
    older = body("vision.dom.page_text", service="auto-at-playwright-worker", session_id=SID,
                 stage="dom_observation", method="POST", page_text_items=2,
                 page_text_truncated=False,
                 snapshot_id=OP, message="Page text was read for an agent observation.")
    newer = body("vision.session.finished", service="auto-at-temporal-worker", session_id=SID,
                 state="completed", operation_count=5, reason_code=None, duration_ms=2.5,
                 message="Vision session finished.")
    page = read(ok(row(newer, ts="2026-12-17 14:00:09.500"),
                   row(older, ts="2026-12-17 14:00:01.000")))
    events = [line.event for line in page.lines]
    assert events == ["vision.dom.page_text", "vision.session.finished"]
    first, second = page.lines
    assert first.timestamp == datetime(2026, 12, 17, 14, 0, 1, tzinfo=UTC)
    assert first.service == "playwright-worker" and second.service == "temporal-worker"
    assert first.level == "info" and first.message == "Page text was read for an agent observation."
    assert first.fields == {"stage": "dom_observation", "method": "POST", "page_text_items": 2,
                            "page_text_truncated": False, "snapshot_id": OP}
    assert second.fields == {"state": "completed", "operation_count": 5, "reason_code": None,
                             "duration_ms": 2.5}
    assert page.truncated is False and re.fullmatch(r"[0-9a-f]{16}", first.id)


def test_a_line_whose_body_has_no_timestamp_keeps_the_stored_ts():
    payload = body(session_id=SID)
    del payload["timestamp"]
    page = read(ok(row(payload, ts="2026-12-17 14:20:00.001")))
    assert page.lines[0].timestamp == datetime(2026, 12, 17, 14, 20, 0, 1000, tzinfo=UTC)


def test_what_is_not_a_json_object_is_dropped_without_failing():
    good = row(body(session_id=SID))
    page = read(ok("<html>proxy error</html>", good, "", "[1,2]", '"text"', "null",
                   row(raw_body="not json at all"), row(raw_body="[1, 2]"),
                   row(raw_body='"string body"'), row(ts="garbage"),
                   json.dumps({"ts": "2026-12-17 14:00:00.000", "body": "{}"})))
    assert len(page.lines) == 1


def test_a_broken_answer_with_no_rows_is_an_empty_page():
    page = read(httpx.Response(200, content=b"\xff\xfe not text \x00"))
    assert page.lines == [] and page.truncated is False


def test_nested_fields_are_dropped_and_long_strings_are_cut_to_200():
    page = read(ok(row(body(session_id=SID, stage="s" * 500, error_type="X", skip_reasons={"a": 1},
                            code_locations=[{"line": 1}], candidates={"a": 1}, status=["x"]))))
    fields = page.lines[0].fields
    assert fields == {"stage": "s" * 200, "error_type": "X"}


@pytest.mark.parametrize("size,kept", [(299, 299), (300, 300), (301, 300), (1000, 300)])
def test_message_is_cut_to_300_characters(size, kept):
    page = read(ok(row(body(session_id=SID, message="m" * size))))
    assert len(page.lines[0].message) == kept


def test_vietnamese_text_survives_and_control_characters_do_not():
    nasty = ("Lỗi: không tìm thấy nút \u201cGửi\u201d \x1b[31mred\x1b[0m\x00NUL\x07bell"
             "\ttab\nline\u2028sep\x7f")
    page = read(ok(row(body(session_id=SID, message=nasty, stage="Giai đoạn\x1b[1m\x00"))))
    line = page.lines[0]
    assert line.message == "Lỗi: không tìm thấy nút \u201cGửi\u201d redNULbell tab line sep"
    assert line.fields["stage"] == "Giai đoạn"
    assert not [c for c in line.message if ord(c) < 32 or ord(c) == 127]


def test_only_lines_of_the_session_its_operations_and_its_jobs_are_kept():
    rows = [
        row(body(session_id=SID, stage="mine")),
        row(body("vision.operation.failure_stage", operation_id=OP, failure_stage="merge")),
        row(body("claude.process.proposal", job_id=JOB, stage="dom")),
        row(body(session_id=OTHER, stage="theirs")),
        row(body("vision.operation.failure_stage", operation_id="someone-else", failure_stage="x")),
        row(body("claude.process.proposal", job_id="someone-else")),
        row(body(session_id=OTHER, operation_id=OP, stage="contradiction")),
        row(body(stage="no ids at all")),
        row(body(session_id=["list"], operation_id={"dict": 1}, job_id=5)),
        row(body("api.request.completed", session_id=SID,
                 path=f"/api/v1/vision/explorations/{SID}")),
        row(body("Bad Event!", session_id=SID)),
        row(body("e" * 81, session_id=SID)),
        row(body("", session_id=SID)),
        row(body("vision.ok", session_id=SID), event="vision.ok\n"),
    ]
    page = read(ok(*rows))
    assert sorted(line.event for line in page.lines) == [
        "claude.process.proposal", "vision.operation.failure_stage", "vision.request_completed",
    ]
    shown = {line.fields.get("stage") or line.fields.get("failure_stage") for line in page.lines}
    assert shown == {"mine", "merge", "dom"}
    assert page.truncated is False


def test_the_event_name_must_match_its_pattern_exactly():
    assert read(ok(row(body("a" * 80, session_id=SID)))).lines
    for event in ("a" * 81, "UPPER", "with space", "dash-ed", "tab\t", "é", "x\n"):
        assert read(ok(row(body(event, session_id=SID)))).lines == []


def test_only_listed_fields_leave_and_the_body_never_does():
    secret = {"tenant_id": "demo-tenant", "project_id": "8f2d5531-f00d-4ce9-981e-f4b626657818",
              "bridge_id": "4fe5d60a-691b-46ae-9e8f-c83864df8bb5", "correlation_id": OTHER,
              "trace_id": "abc", "span_id": "def", "file_name": "secret.png", "path": "/api/v1/x",
              "run_id": OTHER, "Authorization": "Bearer abc.def.ghi",
              "body": "raw", "authorization": {"nested": "Bearer zzz"}, "route": "/api/v1/{id}",
              "unlisted_new_field": 1, "error_chain": ["x"], "message_detail": "x"}
    allowed = {"stage": "operation_execute", "job_id": JOB, "request_sequence": 7,
               "motion_waits": 1, "page_text_items": 2, "failure_code": "bridge_malformed_output"}
    page = read(ok(row(body("codex.handoff.failed", session_id=SID, **secret, **allowed))))
    line = page.lines[0]
    assert line.fields == allowed
    assert not set(line.fields) - ALLOWED_FIELDS - {"motion_waits", "page_text_items"}
    dumped = json.dumps([vars(line) for line in page.lines], default=str)
    for leaked in ("demo-tenant", "8f2d5531", "4fe5d60a", "Bearer", "/api/v1/", "secret.png",
                   "tenant_id", "project_id", "trace_id", "raw"):
        assert leaked not in dumped


def test_values_that_are_not_plain_scalars_are_dropped_and_nan_never_leaves():
    text = ('{"event":"vision.x","message":"m","session_id":"' + SID + '","duration_ms":NaN,'
            '"status_code":1e999,"stage":"ok","samples":3,"truncated":true,"attempts":null}')
    page = read(ok(json.dumps({"ts": "2026-12-17 14:00:00.000", "service": "s", "level": "info",
                               "event": "vision.x", "message": "m", "body": text})))
    kept = {"stage": "ok", "samples": 3, "truncated": True, "attempts": None}
    assert page.lines[0].fields == kept
    json.dumps(page.lines[0].fields, allow_nan=False)


# The shape of lines seen in the running stack (ids replaced).
SURVEY_LINES = [
    {"project_id": "8f2d5531-f00d-4ce9-981e-f4b626657818", "duration_ms": 4,
     "message": "Visual worker rejected an internal request.", "code": "session_unavailable",
     "event": "vision.worker.rejected", "status_code": 422, "session_id": SID, "method": "GET",
     "stage": "scoped_resource"},
    {"message": "Codex handoff failed.", "error_chain": [],
     "code_locations": [{"module": "m", "line": 124}], "event": "codex.handoff.failed",
     "session_id": SID, "job_id": JOB, "error_type": "ValueError", "tenant_id": "demo-tenant",
     "failure_code": "bridge_malformed_output", "bridge_id": "4fe5d60a-691b-46ae",
     "request_sequence": 7, "phase": "stages_persist", "correlation_id": "b598a627",
     "published": True},
    {"event": "vision.operation.failure_stage", "failure_stage": "merge", "operation_id": OP,
     "error_type": "VisualOperationStopped", "error_module": "application",
     "outcome_code": "prepare_unavailable", "operation_sequence": 3,
     "message": "Vision operation outcome could not be proven."},
]


def test_lines_copied_from_the_survey_show_no_tenant_project_bearer_or_api_path():
    rows = []
    for index, line in enumerate(SURVEY_LINES * 200):
        payload = {"level": "info", "service": "auto-at-control-plane", **line}
        rows.append(row(payload, ts=f"2026-12-17 14:{index // 60:02d}:{index % 60:02d}.000"))
    page = read(ok(*rows), limit=1000)
    assert len(page.lines) == 600
    dumped = json.dumps([vars(line) | {"timestamp": str(line.timestamp)} for line in page.lines])
    for forbidden in ("tenant_id", "demo-tenant", "project_id", "8f2d5531", "Bearer", "/api/v1/",
                      "bridge_id", "correlation_id", "code_locations"):
        assert forbidden not in dumped
    assert any(line.event == "vision.operation.failure_stage" for line in page.lines)
    assert any(line.fields.get("job_id") == JOB for line in page.lines)


# ------------------------------------------------------------------ truncation, order, identity


def rows_at(count, start=0):
    return [row(body(session_id=SID, stage=str(n)),
                ts=f"2026-12-17 14:{n // 60:02d}:{n % 60:02d}.000")
            for n in range(start, start + count)]


@pytest.mark.parametrize("returned,truncated", [(0, False), (1, False), (999, False),
                                                (1000, False), (1001, True)])
def test_truncated_only_when_the_store_returned_more_than_the_limit(returned, truncated):
    # The store is asked for limit + 1 lines, newest first.
    newest_first = list(reversed(rows_at(returned)))
    page = read(ok(*newest_first), limit=1000)
    assert page.truncated is truncated
    assert len(page.lines) == min(returned, 1000)


def test_the_query_selects_what_the_reader_keeps():
    # `LIMIT` and `truncated` count rows, so the store must not hand over rows Python then drops.
    seen = []
    read(ok(), seen=seen)
    query = multipart(seen[0])["query"]
    assert "match(event, '^[a-z0-9_.]{1,80}$')" in query
    assert "(session_id = {sid:String} OR (session_id = '' AND " in query
    assert "(operation_id IN {ops:Array(String)} OR job_id IN {jobs:Array(String)})" in query


def junk_rows(at):
    """Rows the store holds for the session's ids that the reader never shows (QA F-1)."""
    stamp = f"2026-12-17 14:{at // 60:02d}:{at % 60:02d}.500"
    return [
        row(body("Bad Event!", session_id=SID, stage="junk"), ts=stamp),
        row(body("vision.x", session_id=OTHER, operation_id=OP, stage="junk"), ts=stamp),
        # Binary bytes inside the event, as fluent-bit leaves them when a burst tears a line.
        row(body("vision.request_com\x00\x01\u065fpleted", session_id=SID, stage="junk"), ts=stamp),
    ]


def fake_store(stored):
    """A store that runs the conditions the query text carries: no condition, no filtering."""

    def derived(line, key):
        value = json.loads(line["body"]).get(key)
        return value if isinstance(value, str) else ""

    def handler(request):
        form = multipart(request)
        query, rows = form["query"], [json.loads(text) for text in stored]
        rows = [r for r in rows if r["event"] != "api.request.completed"]
        if "match(event, '^[a-z0-9_.]{1,80}$')" in query:
            rows = [r for r in rows if re.fullmatch(r"[a-z0-9_.]{1,80}", r["event"])]
        if "session_id = ''" in query:
            rows = [r for r in rows if derived(r, "session_id") == form["param_sid"]
                    or (derived(r, "session_id") == "" and (derived(r, "operation_id") in OPS
                                                           or derived(r, "job_id") in JOBS))]
        rows.sort(key=lambda r: r["ts"], reverse=True)
        return ok(*(json.dumps(r) for r in rows[:int(form["param_n"])]))

    return handler


OPS, JOBS = {OP}, {JOB}


@pytest.mark.parametrize("limit,count,truncated", [
    (500, 500, True), (573, 573, True), (574, 574, False), (575, 574, False),
])
def test_junk_rows_do_not_shorten_the_page_or_flip_truncated(limit, count, truncated):
    # The QA session: 574 valid lines, three junk rows among the newest ones.
    stored = rows_at(574) + junk_rows(571) + junk_rows(573) + junk_rows(10)
    page = read(fake_store(stored), limit=limit)
    assert len(page.lines) == count and page.truncated is truncated
    assert all(line.fields["stage"] != "junk" for line in page.lines)
    # The result is the newest valid lines, oldest first.
    stages = [line.fields["stage"] for line in page.lines]
    assert stages == [str(n) for n in range(574 - count, 574)]


def test_a_dropped_row_does_not_make_an_exact_page_truncated():
    stored = rows_at(4) + junk_rows(2)
    page = read(fake_store(stored), limit=4)
    assert len(page.lines) == 4 and page.truncated is False
    # Even if the store did hand the junk over, only valid lines are counted.
    page = read(ok(*stored), limit=4)
    assert len(page.lines) == 4 and page.truncated is False


@pytest.mark.parametrize("valid,truncated", [(1000, False), (1001, True)])
def test_the_limit_of_1000_valid_lines_with_junk_in_between(valid, truncated):
    stored = rows_at(valid)
    for at in range(0, valid, 7):
        stored += junk_rows(at)
    page = read(fake_store(stored), limit=1000)
    assert len(page.lines) == 1000 and page.truncated is truncated
    assert page.lines[-1].fields["stage"] == str(valid - 1)
    assert page.lines[0].fields["stage"] == str(valid - 1000)


def test_the_newest_lines_are_kept_and_returned_oldest_first():
    page = read(ok(*reversed(rows_at(6))), limit=5)
    assert page.truncated is True
    assert [line.fields["stage"] for line in page.lines] == ["1", "2", "3", "4", "5"]


def test_two_identical_lines_get_different_stable_ids_and_distinct_lines_do_not_collide():
    same = row(body(session_id=SID, stage="same"), ts="2026-12-17 14:00:05.000")
    other = row(body(session_id=SID, stage="other"), ts="2026-12-17 14:00:05.000")
    alone = read(ok(same)).lines[0].id
    ids = [line.id for line in read(ok(same, other, same)).lines]
    assert len(set(ids)) == 3
    # The first copy keeps the id it had when it was alone, so a later poll does not renumber it.
    assert alone in ids and alone + "-1" in ids
    assert [line.id for line in read(ok(same, same, other)).lines] == ids


def test_ids_differ_when_only_the_millisecond_differs():
    a = read(ok(row(body(session_id=SID), ts="2026-12-17 14:00:05.000"))).lines[0].id
    b = read(ok(row(body(session_id=SID), ts="2026-12-17 14:00:05.001"))).lines[0].id
    assert a != b


def test_lines_with_the_same_millisecond_are_ordered_by_id():
    rows = [row(body(session_id=SID, stage=str(n)), ts="2026-12-17 14:00:05.000")
            for n in range(20)]
    lines = read(ok(*rows)).lines
    assert [line.id for line in lines] == sorted(line.id for line in lines)


# ------------------------------------------------------------------ size and errors


def padded(size: int) -> bytes:
    content = row(body(session_id=SID)).encode() + b"\n"
    return content + b"\n" * (size - len(content))


def test_an_answer_of_exactly_eight_megabytes_is_read_and_one_byte_more_is_too_heavy():
    assert len(read(httpx.Response(200, content=padded(8 * 1024 * 1024))).lines) == 1
    with pytest.raises(LogQueryTooHeavy):
        read(httpx.Response(200, content=padded(8 * 1024 * 1024 + 1)))


def test_a_large_answer_is_refused_while_it_streams_not_after_it_is_all_in_memory():
    class Endless(httpx.AsyncByteStream):
        sent = 0

        async def __aiter__(self):
            while True:
                Endless.sent += 1
                yield b"x" * 1_000_000

    with pytest.raises(LogQueryTooHeavy):
        read(httpx.Response(200, stream=Endless()))
    assert Endless.sent <= 10


@pytest.mark.parametrize("code", [158, 159, 160, 241, 396])
def test_limit_errors_of_the_store_are_too_heavy(code):
    reply = httpx.Response(500, headers={"X-ClickHouse-Exception-Code": str(code)},
                           content=b"Code: %d. DB::Exception: secret internals" % code)
    with pytest.raises(LogQueryTooHeavy) as raised:
        read(reply)
    assert "secret" not in repr(raised.value) and raised.value.code == "log_query_too_heavy"


@pytest.mark.parametrize("code,status", [(60, 404), (62, 400), (999, 500), (None, 500),
                                         (None, 502), (None, 503), ("garbage", 500), (164, 500)])
def test_other_store_errors_are_unavailable_and_expose_nothing(code, status):
    headers = {} if code is None else {"X-ClickHouse-Exception-Code": str(code)}
    reply = httpx.Response(status, headers=headers, content=b"Code: 60. DB::Exception: x")
    with pytest.raises(LogStoreUnavailable) as raised:
        read(reply)
    assert str(raised.value) == "" and raised.value.code == "log_store_unavailable"


@pytest.mark.parametrize("status", [401, 403])
def test_a_refused_login_is_a_misconfiguration(status):
    with pytest.raises(LogStoreMisconfigured) as raised:
        read(httpx.Response(status, headers={"X-ClickHouse-Exception-Code": "516"}, content=b"x"))
    assert raised.value.code == "log_store_misconfigured"


def test_an_error_after_the_first_byte_is_not_a_short_page():
    marker = "\n__exception__\r\nTAG\r\nCode: 241. DB::Exception: Memory limit\r\n"
    tail = (rows_at(3)[0] + marker).encode()
    with pytest.raises(LogQueryTooHeavy):
        read(httpx.Response(200, content=tail))
    with pytest.raises(LogStoreUnavailable):
        read(httpx.Response(200, content=b"__exception__\r\nTAG\r\nCode: 1000. oops\r\n"))
    with pytest.raises(LogStoreUnavailable):
        read(httpx.Response(200, headers={"X-ClickHouse-Exception-Code": "1000"}, content=b""))


@pytest.mark.parametrize("error", [httpx.ReadTimeout("slow"), httpx.WriteTimeout("slow")])
def test_a_slow_answer_is_a_timeout(error):
    with pytest.raises(LogStoreTimeout) as raised:
        read(error)
    assert raised.value.code == "log_store_timeout"


@pytest.mark.parametrize("error", [httpx.ConnectError("refused"), httpx.ReadError("reset"),
                                   httpx.RemoteProtocolError("bad"),
                                   httpx.UnsupportedProtocol("x"),
                                   # No connection at all (a stopped container): not a slow answer.
                                   httpx.ConnectTimeout("no route"), httpx.PoolTimeout("busy")])
def test_a_broken_connection_is_unavailable(error):
    with pytest.raises(LogStoreUnavailable):
        read(error)


def test_the_whole_exchange_has_a_hard_ceiling(monkeypatch):
    monkeypatch.setattr(module, "HARD_TIMEOUT_SECONDS", 0.05)

    async def slow(request):
        await asyncio.sleep(2)
        return httpx.Response(200, content=b"")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(slow)) as client:
            await ClickHouseLogReader(client, "http://c.test", "u", "p").read(
                session_id=SID, operation_ids=[], job_ids=[], start=START, end=END, limit=5,
                levels=None)

    started = time.perf_counter()
    with pytest.raises(LogStoreTimeout):
        asyncio.run(go())
    assert time.perf_counter() - started < 1.5


def test_a_bad_base_url_is_a_misconfiguration():
    async def go():
        async with httpx.AsyncClient() as client:
            await ClickHouseLogReader(client, "http://[::bad:8123", "u", "p").read(
                session_id=SID, operation_ids=[], job_ids=[], start=START, end=END, limit=5,
                levels=None)

    with pytest.raises(LogStoreMisconfigured):
        asyncio.run(go())


def test_a_failure_is_logged_with_its_code_but_never_the_password_or_the_answer(caplog):
    reply = httpx.Response(500, headers={"X-ClickHouse-Exception-Code": "241"},
                           content=b"DB::Exception: leaked-detail")
    with caplog.at_level(logging.WARNING), pytest.raises(LogQueryTooHeavy):
        read(reply)
    record = next(r for r in caplog.records if getattr(r, "event", "") == "log_store.read_failed")
    assert record.failure_code == "log_query_too_heavy" and record.clickhouse_code == 241
    for secret in (PASSWORD, "leaked-detail", SID):
        assert secret not in caplog.text
