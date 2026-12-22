"""Live QA driver for log-tab phase 2 (operator tool, not collected by pytest).

Runs against the local compose stack (project auto-at-ui) that has `clickhouse`, `fluent-bit`, `loki` and
`control-plane` up. Touches nothing but its own `qa-seq` rows (kept 30 days) and its own busybox containers.
It never stops, restarts or removes a stack container.

  uv run python tests/live_qa_log_tab_p2.py security   # log_reader / log_writer / default checks, exit 1 on any miss
  uv run python tests/live_qa_log_tab_p2.py count N     # emit N qa-seq lines from a busybox container, compare
                                                        # emitted vs ClickHouse vs Loki (difference must be 0)
  uv run python tests/live_qa_log_tab_p2.py latency     # ingested_at - ts of real control-plane lines in the last 30 min

Passwords are the compose development defaults (docker-compose.yml); override with CLICKHOUSE_WRITER_PASSWORD /
CLICKHOUSE_READER_PASSWORD. The probe runs inside the control-plane container so the request comes from another
container on the compose network, as in production.
"""
# ruff: noqa: E501  (the probe cases and SQL below are data, one case per line)
import json
import os
import subprocess
import sys
import time
import urllib.parse
from uuid import uuid4

CH = "auto-at-ui-clickhouse-1"
LOKI = "auto-at-ui-loki-1"
CP = "auto-at-ui-control-plane-1"
WPW = os.environ.get("CLICKHOUSE_WRITER_PASSWORD", "local-clickhouse-writer-development-only")
RPW = os.environ.get("CLICKHOUSE_READER_PASSWORD", "local-clickhouse-reader-development-only")

# Runs inside the control-plane container: (label, expected http status, expected ClickHouse code or None).
PROBE = r'''
import base64, json, os, urllib.error, urllib.parse, urllib.request
W, R = os.environ["WPW"], os.environ["RPW"]
def call(params, user=None, pw=None, body=None, headers=None):
    h = dict(headers or {})
    if user:
        h["Authorization"] = "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()
    data = body.encode() if body is not None else None
    req = urllib.request.Request("http://clickhouse:8123/?" + urllib.parse.urlencode(params), data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
def code(text):
    return int(text.split("Code:")[1].split(".")[0]) if "Code:" in text else None
CASES = [
 ("default without auth", {"query": "SELECT 1"}, None, None, None, 401, 194),
 ("reader wrong password", {"query": "SELECT 1"}, "log_reader", "nope", None, 403, 516),
 ("writer wrong password", {"query": "SELECT 1"}, "log_writer", "nope", None, 403, 516),
 ("reader INSERT", {"query": "INSERT INTO logs.app_logs (body) FORMAT JSONAsString"}, "log_reader", R, '{"service":"x"}', 403, 497),
 ("reader DROP", {"query": "DROP TABLE logs.app_logs"}, "log_reader", R, None, 403, 497),
 ("reader TRUNCATE", {"query": "TRUNCATE TABLE logs.app_logs"}, "log_reader", R, None, 403, 497),
 ("reader ALTER DELETE", {"query": "ALTER TABLE logs.app_logs DELETE WHERE 1"}, "log_reader", R, None, 403, 497),
 ("reader system.users", {"query": "SELECT * FROM system.users"}, "log_reader", R, None, 403, 497),
 ("reader system.parts", {"query": "SELECT * FROM system.parts"}, "log_reader", R, None, 403, 497),
 ("reader system.processes", {"query": "SELECT * FROM system.processes"}, "log_reader", R, None, 403, 497),
 ("reader url()", {"query": "SELECT * FROM url('http://localhost:8123/?query=SELECT%201','CSV','a UInt8')"}, "log_reader", R, None, 403, 497),
 ("reader raises max_execution_time", {"query": "SELECT 1", "max_execution_time": "100"}, "log_reader", R, None, 500, 164),
 ("reader multi-statement", {"query": "SELECT 1; DROP TABLE logs.app_logs"}, "log_reader", R, None, 400, 62),
 ("reader result > max_result_rows", {"query": "SELECT number FROM numbers(5000)"}, "log_reader", R, None, 500, 396),
 ("writer SELECT", {"query": "SELECT count() FROM logs.app_logs"}, "log_writer", W, None, 403, 497),
 ("writer DROP", {"query": "DROP TABLE logs.app_logs"}, "log_writer", W, None, 403, 497),
 ("writer INSERT elsewhere", {"query": "INSERT INTO system.numbers (number) FORMAT JSONEachRow"}, "log_writer", W, '{"number":1}', 403, 497),
 ("writer ALTER", {"query": "ALTER TABLE logs.app_logs ADD COLUMN zz String"}, "log_writer", W, None, 403, 497),
]
bad = []
for label, params, user, pw, body, status, chcode in CASES:
    st, text = call(params, user, pw, body)
    ok = st == status and code(text) == chcode
    print(("ok   " if ok else "FAIL ") + f"{label}: http={st} code={code(text)} (want {status}/{chcode})")
    if not ok:
        bad.append(label)
for sid in ("x' OR 1=1 --", "'; DROP TABLE logs.app_logs; --", "\\' OR \\'1\\'=\\'1"):
    st, text = call({"query": "SELECT count() FROM logs.app_logs WHERE session_id = {sid:String}", "param_sid": sid}, "log_reader", R)
    ok = st == 200 and text.strip() == "0"
    print(("ok   " if ok else "FAIL ") + f"param_ injection {sid!r}: http={st} body={text.strip()[:40]!r}")
    if not ok:
        bad.append("param " + sid)
st, text = call({"query": "SELECT 1 AS one", "default_format": "JSONEachRow"}, "log_reader", R)
ok = st == 200 and json.loads(text) == {"one": 1}
print(("ok   " if ok else "FAIL ") + f"default_format=JSONEachRow with readonly=1: http={st} body={text.strip()[:60]!r}")
if not ok:
    bad.append("default_format")
st, text = call({"query": "SELECT count() FROM logs.app_logs"}, "log_reader", R)
ok = st == 200
print(("ok   " if ok else "FAIL ") + f"reader SELECT own table: http={st}")
if not ok:
    bad.append("reader select")
print("RESULT", "PASS" if not bad else "FAIL " + ", ".join(bad))
raise SystemExit(1 if bad else 0)
'''

EMIT = r'''i=1
while [ $i -le "$N" ]; do
  printf '{"timestamp":"%s","level":"info","service":"qa-seq","environment":"local","event":"qa.seq","message":"qa-seq line","seq":%d,"batch":"%s"}\n' "$(date -u +%Y-%m-%dT%H:%M:%S.000+00:00)" $i "$BATCH"
  i=$((i+1))
done
sleep 3000
'''


def run(cmd, stdin_text=None, timeout=120):
    return subprocess.run(cmd, input=stdin_text, capture_output=True, text=True, timeout=timeout,
                          stdin=None if stdin_text is not None else subprocess.DEVNULL)


def ch_query(sql):
    return run(["docker", "exec", CH, "clickhouse-client", "-q", sql]).stdout.strip()


def loki_count(selector, window):
    q = urllib.parse.quote(f"sum(count_over_time({selector}[{window}]))")
    out = run(["docker", "exec", LOKI, "wget", "-qO-", f"http://localhost:3100/loki/api/v1/query?query={q}"]).stdout
    result = json.loads(out)["data"]["result"]
    return int(result[0]["value"][1]) if result else 0


def security():
    r = run(["docker", "exec", "-i", "-e", f"WPW={WPW}", "-e", f"RPW={RPW}", CP, "python", "-"], PROBE)
    print(r.stdout, r.stderr[-500:])
    return r.returncode


def count(n):
    batch = "live-" + uuid4().hex[:8]
    name = "qa-seq-" + batch
    run(["docker", "run", "-d", "--name", name, "-e", f"N={n}", "-e", f"BATCH={batch}", "busybox:1.37", "sh", "-c", EMIT])
    try:
        want = n
        got_ch = got_loki = -1
        for _ in range(30):
            time.sleep(2)
            got_ch = int(ch_query(f"SELECT uniqExact(JSONExtractInt(body,'seq')) FROM logs.app_logs "
                                  f"WHERE service='qa-seq' AND JSONExtractString(body,'batch')='{batch}'") or 0)
            got_loki = loki_count(f'{{service="qa-seq"}} |= "{batch}"', "30m")
            if got_ch == want and got_loki == want:
                break
        dup = int(ch_query(f"SELECT count() FROM logs.app_logs WHERE service='qa-seq' AND JSONExtractString(body,'batch')='{batch}'"))
        print(f"batch={batch} emitted={want} clickhouse_unique={got_ch} clickhouse_rows={dup} loki={got_loki}")
        ok = got_ch == want and dup == want and got_loki == want
        print("RESULT", "PASS (difference 0)" if ok else "FAIL")
        return 0 if ok else 1
    finally:
        run(["docker", "rm", "-f", name])  # only the container this run created


def latency():
    sql = ("SELECT count(), countIf(ts = ingested_at), quantileExactIf(0.5)(dateDiff('millisecond', ts, ingested_at), ts != ingested_at), "
           "quantileExactIf(0.95)(dateDiff('millisecond', ts, ingested_at), ts != ingested_at), "
           "maxIf(dateDiff('millisecond', ts, ingested_at), ts != ingested_at) FROM logs.app_logs "
           "WHERE service = 'auto-at-control-plane' AND ts > now() - INTERVAL 30 MINUTE")
    n, fallback, p50, p95, mx = ch_query(sql).split("\t")
    print(f"rows={n} ts_fallback={fallback} p50_ms={p50} p95_ms={p95} max_ms={mx}")
    ok = int(n) >= 500 and int(p50) < 3000 and int(p95) < 10000
    print("RESULT", "PASS" if ok else "FAIL (need >=500 real rows, p50<3s, p95<10s)")
    return 0 if ok else 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "security":
        raise SystemExit(security())
    if cmd == "count":
        raise SystemExit(count(int(sys.argv[2]) if len(sys.argv) > 2 else 120))
    if cmd == "latency":
        raise SystemExit(latency())
    print(__doc__)
    raise SystemExit(2)
