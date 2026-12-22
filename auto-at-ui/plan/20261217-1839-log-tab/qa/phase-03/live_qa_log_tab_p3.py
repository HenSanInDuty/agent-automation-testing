# ruff: noqa  (QA live script, not product code)
"""Live QA driver for log-tab phase 3 (operator tool, not collected by pytest).

Runs against the local compose stack (project auto-at-ui). It only READS Postgres (SELECT through
`docker exec psql`), seeds log lines through a busybox container that fluent-bit tails (service names
`auto-at-qa-p3-*` / `qa-p3-*`, kept 30 days), and calls the control-plane over HTTP on localhost:7000.
It never stops, restarts, builds or removes a stack container.

  uv run python <this> seed1 <scratch>    # S1 (600 valid + noise) and S3 (4 valid + hostile) and S2's first 1000
  uv run python <this> seed2 <scratch>    # S2's 1001st line (after the 1000-line checks)
  uv run python <this> counts             # rows per session group in ClickHouse
  uv run python <this> verify <scratch> <out.json>   # every API check, results to JSON, exit 1 on any miss

The manifest (`<scratch>/p3-manifest.json`) holds internal ids and stays out of the repo.
"""
# ruff: noqa: E501
import json
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

API = "http://localhost:7000/api/v1/vision/explorations"
CH = "auto-at-ui-clickhouse-1"
PG = "auto-at-ui-postgres-1"
S1, S2, S3 = "14fb1e85-9b9b-4566-b8b6-8137118354b5", "765423d4-58f1-460d-8659-3bdec6d540df", "469bfb3a-e7fa-4b96-9429-083f3fa6cc08"
HEAD = {"X-Tenant-Id": "demo-tenant", "X-Actor-Id": "qa-p3", "X-Actor-Roles": "tenant_admin"}


def run(cmd, timeout=120):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)


def psql(sql):
    out = run(["docker", "exec", PG, "psql", "-U", "auto_at", "-d", "auto_at", "-At", "-F", "|", "-c", sql]).stdout
    return [row.split("|") for row in out.strip().splitlines() if row]


def ch(sql):
    return run(["docker", "exec", CH, "clickhouse-client", "-q", sql]).stdout.strip()


def iso(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}+00:00"


def parse_pg(text):
    return datetime.fromisoformat(text.replace("+00", "+00:00"))


def scope(sid):
    row = psql(f"select created_at,updated_at,project_id from visual_exploration_sessions where id='{sid}'")[0]
    ops = [r[0] for r in psql(f"select id from visual_operations where session_id='{sid}' order by sequence")]
    jobs = [(r[0], parse_pg(r[1])) for r in psql(f"select job_id,created_at from codex_bridge_jobs where session_id='{sid}' order by request_sequence")]
    return {"created": parse_pg(row[0]), "updated": parse_pg(row[1]), "project": row[2], "ops": ops, "jobs": jobs}


def line(ts, level, service, event, message, **extra):
    return json.dumps({"timestamp": iso(ts), "level": level, "service": service, "environment": "local",
                       "event": event, "message": message, **extra}, ensure_ascii=False)


def emit(path_name, lines, container, scratch):
    """Write the NDJSON, create a busybox container that prints it then sleeps, start it."""
    path = Path(scratch) / path_name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(run(["docker", "create", "--name", container, "busybox:1.37", "sh", "-c", f"cat /{path_name}; sleep 3000"]).stdout.strip()[:12])
    print(run(["docker", "cp", str(path), f"{container}:/{path_name}"]).stderr.strip() or "copied")
    print(run(["docker", "start", container]).stdout.strip())


def seed1(scratch):
    s1, s2, s3 = scope(S1), scope(S2), scope(S3)
    rnd = random.Random(7)
    out, valid = [], {S1: [], S2: [], S3: []}
    # ---- S1: 600 valid lines (590 request_completed + started + finished + failure_stage + 5 bridge + ... see below)
    base = datetime(2026, 12, 12, 17, 45, 55, tzinfo=UTC)
    junk = lambda i: dict(tenant_id="demo-tenant", project_id=s1["project"], trace_id="t" * 32, span_id="s" * 16,
                          correlation_id="c-%d" % i, path=f"/api/v1/vision/explorations/{S1}", body="RAW-BODY", Authorization="Bearer abc.def.ghi",
                          nested={"Authorization": "Bearer inner"}, file_name="a.png")
    def add(sid, ts, level, service, event, message, **extra):
        out.append(line(ts, level, service, event, message, **extra))
        valid[sid].append([iso(ts)[:23], event])
    add(S1, datetime(2026, 12, 12, 17, 45, 50, tzinfo=UTC), "info", "auto-at-qa-p3-temporal", "vision.session.started", "Vision session started.", session_id=S1, mode="agent_loop", correlation_id="c0")
    for i in range(590):
        ts = base + timedelta(milliseconds=200 * i)
        level = "debug" if i == 5 else "error" if i % 113 == 0 and i else "warning" if i % 97 == 0 and i else "warn" if i % 29 == 0 and i else "info"
        add(S1, ts, level, "auto-at-qa-p3-playwright", "vision.request_completed", "Vision worker request completed.",
            session_id=S1, operation_id=s1["ops"][i % len(s1["ops"])], operation_sequence=i, method="POST", status_code=200,
            duration_ms=i % 50, stage="dom", purpose="observe", **junk(i))
    add(S1, datetime(2026, 12, 12, 17, 46, 10, 123000, tzinfo=UTC), "warning", "auto-at-qa-p3-temporal", "vision.operation.failure_stage",
        "Vision operation reached a failure stage.", operation_id=s1["ops"][3], operation_sequence=4, failure_stage="merge",
        outcome_code="prepare_unavailable", error_type="PrepareUnavailable", error_module="secret.module", correlation_id="cf")
    for n, (job, created) in enumerate(s1["jobs"]):
        add(S1, created + timedelta(seconds=1), "info", "auto-at-qa-p3-bridge", "claude.process.proposal", "Claude proposal parsed.",
            job_id=job, stage="dom", candidates=3 + n, outcome="ok", schema_rejections=0, bridge_id="b" * 36)
    dup_ts = datetime(2026, 12, 12, 17, 46, 20, tzinfo=UTC)
    for _ in range(2):  # two byte-identical lines: ids must differ
        add(S1, dup_ts, "info", "auto-at-qa-p3-temporal", "vision.state.settled", "State settled.", session_id=S1, state="settled")
    add(S1, datetime(2026, 12, 12, 17, 47, 55, tzinfo=UTC), "info", "auto-at-qa-p3-temporal", "vision.session.finished", "Vision session finished.",
        session_id=S1, state="completed", operation_count=7, reason_code="goal_reached", duration_ms=125000)
    # ---- S1 noise: none of these may come back
    w0 = datetime(2026, 12, 12, 17, 46, 30, tzinfo=UTC)
    for k in range(3):
        out.append(line(w0 + timedelta(seconds=k), "info", "auto-at-qa-p3-control", "api.request.completed", "HTTP request completed.", session_id=S1, path=f"/api/v1/vision/explorations/{S1}/logs", status_code=200))
    for k in range(3):
        out.append(line(w0 + timedelta(seconds=10 + k), "info", "auto-at-qa-p3-playwright", "vision.request_completed", "Other session.", session_id=S2, stage="OTHER-SESSION"))
    for k in range(2):  # another session's id but this session's operation id: SQL selects it, Python must drop it
        out.append(line(w0 + timedelta(seconds=20 + k), "info", "auto-at-qa-p3-playwright", "vision.request_completed", "Foreign owner.", session_id=S2, operation_id=s1["ops"][0], stage="FOREIGN-OWNER"))
    out.append(line(datetime(2026, 12, 12, 16, 46, 0, tzinfo=UTC), "info", "auto-at-qa-p3-playwright", "vision.request_completed", "Before window.", session_id=S1, stage="BEFORE-WINDOW"))
    out.append(line(datetime(2026, 12, 12, 18, 50, 0, tzinfo=UTC), "info", "auto-at-qa-p3-playwright", "vision.request_completed", "After window.", session_id=S1, stage="AFTER-WINDOW"))
    out.append(line(w0 + timedelta(seconds=30), "info", "auto-at-qa-p3-playwright", "Bad Event!", "Event name fails the pattern.", session_id=S1, stage="BAD-EVENT"))
    for k in range(5):
        out.append(line(w0 + timedelta(seconds=40 + k), "info", "auto-at-qa-p3-playwright", "vision.request_completed", "No id at all.", stage="NO-ID"))
    # ---- S3: hostile text (4 valid + 1 owner mismatch that SQL selects)
    t3 = datetime(2026, 12, 13, 17, 12, 0, tzinfo=UTC)
    add(S3, t3, "info", "auto-at-qa-p3-playwright", "vision.test.hostile",
        "Request POST /api/v1/vision/explorations failed for tenant_id=abc project_id=xyz Authorization: Bearer abc.def.ghi", session_id=S3, stage="a")
    add(S3, t3 + timedelta(seconds=1), "info", "auto-at-qa-p3-playwright", "vision.test.unicode", ("Phiên khám phá giao diện đã hoàn tất, thiếu trường bắt buộc: Họ và tên. " * 8), session_id=S3, stage="b")
    add(S3, t3 + timedelta(seconds=2), "info", "auto-at-qa-p3-playwright", "vision.test.control", "\u001b[31mred\u001b[0m line\nbreak\ttab", session_id=S3, stage="c", reason="x" * 300, code={"a": 1}, state=float("inf") if False else 1.5)
    add(S3, t3 + timedelta(seconds=3), "error", "auto-at-qa-p3-playwright", "vision.test.normal", "Normal.", session_id=S3, stage="d")
    out.append(line(t3 + timedelta(seconds=30), "info", "auto-at-qa-p3-playwright", "vision.test.owner_mismatch", "Owner mismatch.", session_id=S1, operation_id=s3["ops"][0], stage="MISMATCH"))
    # ---- S2: 1000 valid lines + window noise
    t2 = datetime(2026, 12, 13, 17, 11, 50, tzinfo=UTC)
    for i in range(1000):
        add(S2, t2 + timedelta(milliseconds=100 * i), "info", "auto-at-qa-p3-playwright", "vision.request_completed", "Vision worker request completed.",
            session_id=S2, operation_sequence=i, stage="s2")
    out.append(line(datetime(2026, 12, 13, 17, 11, 0, tzinfo=UTC), "info", "auto-at-qa-p3-playwright", "vision.request_completed", "Before S2 window.", session_id=S2, operation_sequence=-1))
    out.append(line(datetime(2026, 12, 13, 17, 15, 0, tzinfo=UTC), "info", "auto-at-qa-p3-playwright", "vision.request_completed", "After S2 window.", session_id=S2, operation_sequence=-2))
    out.append(line(datetime(2026, 12, 13, 17, 12, 5, tzinfo=UTC), "info", "auto-at-qa-p3-control", "api.request.completed", "HTTP request completed.", session_id=S2, path=f"/x/{S2}"))
    rnd.shuffle(out)
    manifest = {"valid": valid, "emitted": len(out), "windows": {k: [iso(v["created"]), iso(v["updated"])] for k, v in (("S1", s1), ("S2", s2), ("S3", s3))}, "ops": {"S1": s1["ops"], "S3": s3["ops"]}, "jobs": {"S1": [j for j, _ in s1["jobs"]]}}
    (Path(scratch) / "p3-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    print("emitted lines", len(out), "valid", {k[:8]: len(v) for k, v in valid.items()})
    emit("p3-seed1.ndjson", out, "qa-p3-seed1", scratch)


def seed2(scratch):
    ts = datetime(2026, 12, 13, 17, 13, 40, tzinfo=UTC)
    emit("p3-seed2.ndjson", [line(ts, "info", "auto-at-qa-p3-playwright", "vision.request_completed", "Vision worker request completed.", session_id=S2, operation_sequence=1000, stage="s2")], "qa-p3-seed2", scratch)
    m = json.loads((Path(scratch) / "p3-manifest.json").read_text(encoding="utf-8"))
    m["valid"][S2].append([iso(ts)[:23], "vision.request_completed"])
    (Path(scratch) / "p3-manifest.json").write_text(json.dumps(m), encoding="utf-8")


S4 = "fdb8aa4e-ea97-43a2-9073-04e521d97d97"
WPW = "local-clickhouse-writer-development-only"  # compose development default


def insert_direct(lines):
    """INSERT body-only rows as the log_writer user (the second seeding route the task allows)."""
    r = subprocess.run(["docker", "exec", "-i", CH, "clickhouse-client", "--user", "log_writer", "--password", WPW, "-q",
                        "INSERT INTO logs.app_logs (body) FORMAT JSONAsString"], input="\n".join(lines) + "\n",
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    print("insert rc", r.returncode, r.stderr.strip()[:200])


def seed4(extra):
    t = datetime(2026, 12, 13, 17, 11, 40, tzinfo=UTC)
    mk = lambda ts, seq: line(ts, "info", "auto-at-qa-p3-direct", "vision.request_completed", "Vision worker request completed.", session_id=S4, operation_sequence=seq, stage="s4")
    if not extra:
        rows = [mk(t + timedelta(milliseconds=100 * i), i) for i in range(1000)]
        rows.append(mk(datetime(2026, 12, 13, 17, 5, 0, tzinfo=UTC), -1))   # before the window
        rows.append(mk(datetime(2026, 12, 13, 17, 20, 0, tzinfo=UTC), -2))  # after the window
        insert_direct(rows)
    else:
        insert_direct([mk(datetime(2026, 12, 13, 17, 12, 30, tzinfo=UTC), 1000)])


def counts():
    print(ch("select service, count(), min(ts), max(ts) from logs.app_logs where service like '%qa-p3%' group by 1 order by 1 format TSV"))
    print("total", ch("select count() from logs.app_logs where service like '%qa-p3%'"))


def call(sid, params=None, headers=None, raw=False):
    q = ("?" + urllib.parse.urlencode(params)) if params else ""
    req = urllib.request.Request(f"{API}/{sid}/logs{q}", headers=headers or HEAD)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body, status, hdrs = r.read(), r.status, {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        body, status, hdrs = e.read(), e.code, {k.lower(): v for k, v in e.headers.items()}
    ms = (time.perf_counter() - t0) * 1000
    return status, hdrs, body, ms


def select_counter():
    return int(ch("select value from system.events where event='SelectQuery'"))


EVENT = re.compile(r"[a-z0-9_.]{1,80}")


def oracle(sid, start, end, ops, jobs):
    """Independent expectation: rows of logs.app_logs in [start, end] that belong to the session."""
    fmt = lambda d: d.strftime("%Y-%m-%d %H:%M:%S.") + f"{d.microsecond // 1000:03d}"
    out = run(["docker", "exec", CH, "clickhouse-client", "-q",
               f"SELECT toString(ts) t, event, body FROM logs.app_logs WHERE ts >= '{fmt(start)}' AND ts <= '{fmt(end)}' FORMAT JSONEachRow"], timeout=60).stdout
    keep = []
    for text in out.splitlines():
        try:
            row = json.loads(text)
            body = json.loads(row["body"])
        except ValueError:
            continue
        if row["event"] == "api.request.completed" or not EVENT.fullmatch(row["event"]) or not isinstance(body, dict):
            continue
        owner = body.get("session_id")
        mine = owner == sid or (not owner and (body.get("operation_id") in ops or body.get("job_id") in jobs))
        if mine:
            keep.append((row["t"], row["event"]))
    return sorted(keep)


def verify(scratch, out_path, phase):
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "apps" / "control-plane"))
    from infrastructure.observability.clickhouse import ALLOWED_FIELDS, ALLOWED_PREFIXES
    res = []
    def rec(case, desc, ok, detail=""):
        res.append({"id": case, "desc": desc, "ok": bool(ok), "detail": str(detail)[:400]})
        print(("PASS " if ok else "FAIL ") + case + " " + desc + (" | " + str(detail)[:300] if detail else ""))
    now = datetime.now(UTC)
    sc1, sc4 = scope(S1), scope(S4)
    w = lambda sc: (sc["created"] - timedelta(seconds=30), max(sc["updated"], sc["created"]) + timedelta(minutes=2))
    # ---------------- AC3
    st, h, b, ms = call(S1, {"limit": 1000})
    d = json.loads(b)
    rec("T01", "right tenant: 200, session_id echoed, no-store", st == 200 and d["session_id"] == S1 and h.get("cache-control") == "private, no-store", f"status={st} returned={d.get('returned')} cc={h.get('Cache-Control')}")
    start, end = w(sc1)
    exp = oracle(S1, start, end, set(sc1["ops"]), {j for j, _ in sc1["jobs"]})
    got = sorted((i["timestamp"][:-1].replace("T", " "), i["event"]) for i in d["items"])
    rec("T02", "API items equal the independent SQL oracle (ts, event) on S1", got == exp and len(exp) > 0, f"api={len(got)} oracle={len(exp)}")
    asc = [(i["timestamp"], i["id"]) for i in d["items"]]
    rec("T03", "items sorted ascending by (timestamp, id)", asc == sorted(asc), "")
    rec("T03b", "window.from/to = created-30s / updated+120s", d["window"] == {"from": iso(start)[:23] + "Z", "to": iso(end)[:23] + "Z"}, d["window"])
    ids = [i["id"] for i in d["items"]]
    rec("T03c", "ids unique (two identical lines get distinct ids)", len(ids) == len(set(ids)) and any(i["event"] == "vision.state.settled" for i in d["items"]), f"settled={sum(i['event']=='vision.state.settled' for i in d['items'])}")
    hdr_variants = {
        "other tenant": {"X-Tenant-Id": "other-tenant", "X-Actor-Id": "qa-p3", "X-Actor-Roles": "tenant_admin"},
        "service principal": {"X-Tenant-Id": "demo-tenant", "X-Actor-Id": "svc", "X-Actor-Roles": "service"},
    }
    c0 = select_counter()
    bodies = {}
    for name, hd in hdr_variants.items():
        st, h, b, _ = call(S1, headers=hd)
        bodies[name] = (st, b, h.get("cache-control"))
    st, h, b, _ = call("00000000-0000-4000-8000-0000000000aa")
    bodies["unknown id"] = (st, b, h.get("cache-control"))
    st, h, b, _ = call("11111111-1111-4111-8111-111111111111", headers=hdr_variants["other tenant"])
    bodies["unknown id + other tenant"] = (st, b, h.get("cache-control"))
    st422 = [call(x)[0] for x in ("not-a-uuid", "123", "00000000-0000-4000-8000-00000000zzzz", "%27%20OR%201=1")]
    c1 = select_counter()
    sts = {k: v[0] for k, v in bodies.items()}
    same = len({v[1] for v in bodies.values()}) == 1
    rec("T04", "tenant khac / service principal / id la: 404, body giong nhau tung byte", all(v == 404 for v in sts.values()) and same, f"{sts} body={list(bodies.values())[0][1][:80]} cache={set(v[2] for v in bodies.values())}")
    rec("T05", "id khong phai UUID: 422", all(x == 422 for x in st422), st422)
    rec("T06", "ClickHouse SelectQuery counter: 0 queries during 4x404 + 4x422 (delta 1 = the counter read itself)", c1 - c0 == 1, f"delta={c1 - c0}")
    c2 = select_counter()
    call(S1, {"limit": 5})
    c3 = select_counter()
    rec("T06b", "positive control: one 200 call adds exactly 1 SelectQuery (delta 2 = call + counter read)", c3 - c2 == 2, f"delta={c3 - c2}")
    # ---------------- AC4
    items = d["items"]
    bad_keys = sorted({k for i in items for k in i["fields"] if k not in ALLOWED_FIELDS and not k.startswith(ALLOWED_PREFIXES)})
    bad_vals = [i for i in items if any(not (v is None or isinstance(v, (str, int, float, bool))) for v in i["fields"].values())]
    bad_evt = [i["event"] for i in items if not EVENT.fullmatch(i["event"])]
    text = json.dumps(items, ensure_ascii=False)
    leaks = [x for x in ("tenant_id", "project_id", "Bearer", "/api/v1/", "RAW-BODY", "trace_id", "BEFORE-WINDOW", "AFTER-WINDOW", "OTHER-SESSION", "FOREIGN-OWNER", "BAD-EVENT", "NO-ID", "secret.module", "inner") if x in text]
    rec("T07", f"AC4 scan of {len(items)} lines: keys within allow-list (set), values scalar, event regex", len(items) >= 500 and not bad_keys and not bad_vals and not bad_evt, f"n={len(items)} bad_keys={bad_keys} bad_vals={len(bad_vals)} bad_evt={bad_evt[:3]}")
    rec("T08", "no api.request.completed, no tenant_id/project_id/Bearer//api/v1//body/path/trace in any string, no noise lines", "api.request.completed" not in {i["event"] for i in items} and not leaks and all(set(i) == {"id", "timestamp", "level", "service", "event", "message", "fields"} for i in items), f"leaks={leaks}")
    jobs = {j for j, _ in sc1["jobs"]}
    rec("T09", ">=1 vision.operation.failure_stage and >=1 line with a bridge job_id", any(i["event"] == "vision.operation.failure_stage" for i in items) and any(i["fields"].get("job_id") in jobs for i in items), f"failure_stage={sum(i['event']=='vision.operation.failure_stage' for i in items)} bridge={sum(i['fields'].get('job_id') in jobs for i in items)}")
    rec("T09b", "service prefix auto-at- removed", all(not i["service"].startswith("auto-at-") for i in items) and {"qa-p3-bridge", "qa-p3-temporal"} <= {i["service"] for i in items}, sorted({i["service"] for i in items})[:6])
    # ---------------- AC5a
    n = len(items)
    st, h, b, ms_default = call(S1)
    dd = json.loads(b)
    rec("T10", "default limit = 500 (response has at most 500; truncated iff oracle > 500)", st == 200 and dd["returned"] == min(500, len(exp)) and dd["truncated"] == (len(exp) > 500), f"returned={dd['returned']} truncated={dd['truncated']} oracle={len(exp)}")
    for lim, want in ((1, 200), (1000, 200), (0, 422), (1001, 422), (-1, 422), ("abc", 422), ("", 422)):
        st = call(S1, {"limit": lim})[0]
        rec(f"T11-{lim}", f"limit={lim!r} -> {want}", st == want, st)
    st, h, b, _ = call(S1, {"limit": 1})
    one = json.loads(b)
    rec("T12", "limit=1: 1 item = newest line, truncated true", one["returned"] == 1 and one["truncated"] is True and one["items"][0]["timestamp"] == asc[-1][0], one["items"][0]["timestamp"] if one["items"] else "")
    st, h, b, _ = call(S1, {"limit": n})
    full = json.loads(b)
    rec("T13", f"limit == {n} lines available: truncated false, all lines", full["truncated"] is False and full["returned"] == n)
    st, h, b, _ = call(S1, {"limit": n - 1})
    cut = json.loads(b)
    rec("T14", f"limit == {n - 1}: truncated true, the NEWEST {n - 1} kept (oldest dropped), ascending", cut["truncated"] is True and [i["id"] for i in cut["items"]] == ids[1:], f"returned={cut['returned']}")
    # exact 1000 / 1001 on S4 (direct insert)
    s4start, s4end = w(sc4)
    st, h, b, ms1000 = call(S4, {"limit": 1000})
    r4 = json.loads(b)
    seqs = [i["fields"].get("operation_sequence") for i in r4["items"]]
    if phase == "a":
        rec("T15", "S4 has exactly 1000 lines in window (+2 outside): limit=1000 -> 1000 lines, truncated false", r4["returned"] == 1000 and r4["truncated"] is False and seqs == list(range(1000)), f"returned={r4['returned']} truncated={r4['truncated']} first={seqs[:2]} last={seqs[-2:]} ms={ms1000:.0f}")
        st, h, b, _ = call(S4, {"limit": 999})
        r999 = json.loads(b)
        rec("T15b", "limit=999 on 1000 lines: truncated true, newest 999 (seq 1..999)", r999["truncated"] is True and [i["fields"]["operation_sequence"] for i in r999["items"]] == list(range(1, 1000)))
    else:
        rec("T16", "S4 has 1001 lines (the extra one, seq 1000, sits mid-window): limit=1000 -> truncated true, the oldest (seq 0) dropped, 1000 lines ascending by ts", r4["returned"] == 1000 and r4["truncated"] is True and sorted(seqs) == list(range(1, 1001)) and [i["timestamp"] for i in r4["items"]] == sorted(i["timestamp"] for i in r4["items"]), f"returned={r4['returned']} truncated={r4['truncated']} first={seqs[:2]} last={seqs[-2:]} ms={ms1000:.0f}")
    # ---------------- AC5b
    mid = sc1["created"] + timedelta(seconds=75)
    st, h, b, _ = call(S1, {"after": mid.isoformat(), "limit": 1000})
    da = json.loads(b)
    want_from = iso(mid - timedelta(seconds=5))[:23] + "Z"
    rec("T20", "after (mid window) moves start later to after-5s; lines before it absent", da["window"]["from"] == want_from and all(i["timestamp"] >= want_from for i in da["items"]) and 0 < da["returned"] < n, f"from={da['window']['from']} returned={da['returned']}")
    early = (sc1["created"] - timedelta(days=3)).isoformat()
    st, h, b, _ = call(S1, {"after": early, "limit": 1000})
    de = json.loads(b)
    rec("T21", "after earlier than start never moves start back (window.from unchanged, same lines)", de["window"]["from"] == d["window"]["from"] and de["returned"] == n, de["window"])
    c4 = select_counter()
    st, h, b, _ = call(S1, {"after": (now + timedelta(days=1)).isoformat()})
    dl = json.loads(b)
    c5 = select_counter()
    rec("T22", "after later than end: 200, items [], no ClickHouse call", st == 200 and dl["items"] == [] and c5 - c4 == 1, f"delta={c5 - c4}")
    st, h, b, _ = call(S1, {"after": "garbage"})
    rec("T23", "after unparseable -> 422", st == 422, st)
    old = psql("select id, created_at, updated_at from visual_exploration_sessions where created_at < '2026-11-01' order by created_at limit 1")[0]
    st, h, b, _ = call(old[0])
    do = json.loads(b)
    rec("T24", "session older than 30 days (real, Sep 2026): 200, items [], retention_exceeded true", st == 200 and do["items"] == [] and do["retention_exceeded"] is True and do["truncated"] is False, f"status={st} " + str({k: v for k, v in do.items() if k != "session_id"}))
    edge = psql("select id, updated_at from visual_exploration_sessions where created_at between '2026-11-17' and '2026-11-19' order by created_at")
    rows = []
    for sid, upd in edge:
        st, h, b, _ = call(sid)
        j = json.loads(b)
        rows.append((upd[:19], j["retention_exceeded"], st))
    flips = [r[1] for r in rows]
    cutoff = (now - timedelta(days=30)).strftime("%Y-%m-%d %H:%M")
    ok_edge = all((parse_pg(r[0].replace(" ", "T") + "+00") + timedelta(minutes=2) < now - timedelta(days=30)) == r[1] for r in rows) and True in flips and False in flips
    rec("T25", "retention boundary (real sessions Nov 17-18): retention_exceeded flips exactly where updated+120s < now-30d", ok_edge, f"cutoff~{cutoff} " + str(rows))
    rec("T26", "retention_hours = 720", d["retention_hours"] == 720, d["retention_hours"])
    # ---------------- S3 hostile text, AC4 stress
    sc3 = scope(S3)
    st, h, b, _ = call(S3, {"limit": 1000})
    d3 = json.loads(b)
    ev = {i["event"]: i for i in d3["items"]}
    host = ev.get("vision.test.hostile")
    rec("T30", "S3: owner-mismatch line (session_id of another session, op id of this one) dropped", "vision.test.owner_mismatch" not in ev and d3["returned"] == 4, f"events={sorted(ev)}")
    rec("T31", "S3 unicode message cut to 300 chars, Vietnamese intact", len(ev["vision.test.unicode"]["message"]) == 300 and "Phiên khám phá" in ev["vision.test.unicode"]["message"], len(ev["vision.test.unicode"]["message"]))
    c = ev["vision.test.control"]
    rec("T32", "S3 ANSI/newline/tab cleaned, string field cut to 200, nested field dropped", "\x1b" not in c["message"] and "\n" not in c["message"] and "\t" not in c["message"] and len(c["fields"].get("reason", "")) == 200 and "code" not in c["fields"], f"msg={c['message']!r} fields={list(c['fields'])}")
    host_msg = host["message"] if host else ""
    hostile = [x for x in ("tenant_id", "project_id", "Bearer", "/api/v1/") if x in host_msg]
    rec("T33", "OBSERVATION: free-text message with tenant_id/project_id/Bearer//api/v1/ is passed through (message is not scrubbed; only fields are allow-listed)", not hostile, f"message returned verbatim containing {hostile}: {host_msg[:120]!r}")
    st, h, b, _ = call(S3, {"limit": 4})
    d34 = json.loads(b)
    rec("T34", "limit=4 on exactly 4 valid lines (+1 defensively dropped row): truncated must be false", d34["returned"] == 4 and d34["truncated"] is False, f"returned={d34['returned']} truncated={d34['truncated']}")
    # ---------------- levels
    st, h, b, _ = call(S1, {"min_level": "warn", "limit": 1000})
    dw = json.loads(b)
    lv = {i["level"] for i in dw["items"]}
    expect_n = sum(i["level"] in ("warn", "warning", "error", "critical") for i in items)
    rec("T40", "min_level=warn: only warn/warning/error, count equals filtered full list", lv <= {"warn", "warning", "error", "critical"} and dw["returned"] == expect_n, f"levels={sorted(lv)} returned={dw['returned']} expect={expect_n}")
    for bad in ("warning", "INFO", "x' OR 1=1 --"):
        rec(f"T41-{bad[:4]}", f"min_level={bad!r} -> 422", call(S1, {"min_level": bad})[0] == 422)
    # ---------------- timing, normal case
    times = [call(S1)[3] for _ in range(10)]
    times_small = [call(S3)[3] for _ in range(5)]
    rec("T50", "response time ms, S1 default limit (10 calls)", True, f"min={min(times):.0f} median={sorted(times)[5]:.0f} max={max(times):.0f} | S3 (5 calls) median={sorted(times_small)[2]:.0f} | first-call limit1000 S1 {ms:.0f}")
    Path(out_path).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    bad = [r["id"] for r in res if not r["ok"]]
    print("RESULT", "PASS" if not bad else "FAIL " + ",".join(bad), f"{len(res) - len(bad)}/{len(res)}")
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "seed1":
        seed1(sys.argv[2])
    elif cmd == "seed2":
        seed2(sys.argv[2])
    elif cmd == "seed4":
        seed4(len(sys.argv) > 2 and sys.argv[2] == "extra")
    elif cmd == "verify":
        verify(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "a")
    elif cmd == "counts":
        counts()
    else:
        print(__doc__)
        raise SystemExit(2)
