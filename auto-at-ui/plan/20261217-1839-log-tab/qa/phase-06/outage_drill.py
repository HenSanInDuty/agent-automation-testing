# ruff: noqa  (QA live script, not product code)
"""ClickHouse outage drill for log-tab phase 6 (AC2 30 s part and AC5d). The MAIN SESSION runs this; QA only dry-ran it.

RUN (one line, from auto-at-ui/, writes qa/phase-06/outage-drill-output.txt, exit 0 = all PASS):
    uv run python plan/20261217-1839-log-tab/qa/phase-06/outage_drill.py run

Dry run (stops nothing, 20 lines, no outage; checks emit -> count only and the endpoint once):
    uv run python plan/20261217-1839-log-tab/qa/phase-06/outage_drill.py dry

What `run` does (it STOPS and STARTS the container auto-at-ui-clickhouse-1 with `docker stop` / `docker start`):
  1. preflight: control-plane /healthz 200, ClickHouse answers, GET .../logs of the sample session is 200.
  2. starts one busybox container `qa-p6-drill` that prints N lines (default 240, 2 per second = 120 s), each with
     service `qa-p6-drill`, a batch id and a `seq` 1..N.
  3. after 20 s: `docker stop` ClickHouse; during the 30 s it stays down, five times (about 5 s apart) measures
     GET /api/v1/vision/explorations/{id}/logs  -> want 503, detail.code == log_store_unavailable, Retry-After: 5,
     elapsed < 8 s; at the same time GET /healthz and GET /api/v1/vision/explorations/{id} -> want 200.
  4. `docker start` ClickHouse, waits until it answers SELECT 1.
  5. waits for the emitter to finish, removes it, polls up to 180 s for the count to settle, then compares
     N == count() == uniqExact(seq) of the batch (no loss, no duplicate). Also prints fluent-bit RestartCount
     before and after.
  6. prints a table and writes it to outage-drill-output.txt (next to this file).
It only ever touches its own busybox container, its own `qa-p6-drill` rows and the ClickHouse container (stop/start).
Do not run it twice at once. Passwords are not needed: the count is read through `clickhouse-client` inside the container.
"""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, UTC
from pathlib import Path
from uuid import uuid4

CH = "auto-at-ui-clickhouse-1"
FB = "auto-at-ui-fluent-bit-1"
BASE = "http://localhost:7000"
SESSION = "14fb1e85-9b9b-4566-b8b6-8137118354b5"  # real completed session of tenant demo-tenant (phase 3 S1)
HEAD = {"X-Tenant-Id": "demo-tenant", "X-Actor-Id": "qa-p6-drill", "X-Actor-Roles": "tenant_admin"}
OUT = Path(__file__).with_name("outage-drill-output.txt")
LINES = []


def say(text=""):
    print(text, flush=True)
    LINES.append(text)


def run(cmd, timeout=120):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          stdin=subprocess.DEVNULL)


def ch(sql):
    r = run(["docker", "exec", CH, "clickhouse-client", "-q", sql])
    return r.stdout.strip()


def http(path, headers=HEAD, timeout=20):
    req = urllib.request.Request(BASE + path, headers=headers)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, body, hdr = r.status, r.read(), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        status, body, hdr = e.code, e.read(), {k.lower(): v for k, v in e.headers.items()}
    except Exception as e:  # connection refused, timeout
        return None, str(e)[:120], {}, (time.perf_counter() - t0)
    return status, body, hdr, time.perf_counter() - t0


def code_of(body):
    try:
        detail = json.loads(body).get("detail")
        return detail.get("code") if isinstance(detail, dict) else detail
    except Exception:
        return None


EMIT = r'''i=1
while [ $i -le "$N" ]; do
  printf '{"timestamp":"%s","level":"info","service":"qa-p6-drill","environment":"local","event":"qa.drill","message":"drill line","seq":%d,"batch":"%s"}\n' "$(date -u +%Y-%m-%dT%H:%M:%S.000+00:00)" $i "$BATCH"
  i=$((i+1))
  sleep 0.5
done
sleep 3000
'''


def wait_ch_up(limit=120):
    t = time.time()
    while time.time() - t < limit:
        if ch("SELECT 1") == "1":
            return round(time.time() - t, 1)
        time.sleep(2)
    return None


def main(mode):
    dry = mode == "dry"
    n = 20 if dry else 240
    rows = []  # (id, what, expected, actual, PASS/FAIL)

    def rec(case, what, expected, actual, ok):
        rows.append((case, what, expected, str(actual), "PASS" if ok else "FAIL"))

    say(f"outage drill ({'DRY: nothing is stopped' if dry else 'RUN: ClickHouse is stopped for 30 s'}) at {datetime.now(UTC).isoformat()}")
    st, body, hdr, el = http("/healthz", {})
    rec("P1", "preflight GET /healthz", 200, st, st == 200)
    st, body, hdr, el = http(f"/api/v1/vision/explorations/{SESSION}/logs?limit=5")
    rec("P2", "preflight GET .../logs (ClickHouse up)", 200, f"{st} in {el:.2f}s", st == 200)
    rec("P3", "preflight ClickHouse SELECT 1", "1", ch("SELECT 1"), ch("SELECT 1") == "1")
    restarts_before = run(["docker", "inspect", FB, "-f", "{{.RestartCount}}"]).stdout.strip()
    batch = "drill-" + uuid4().hex[:8]
    name = "qa-p6-drill-" + batch
    run(["docker", "rm", "-f", "qa-p6-drill"])
    started = run(["docker", "run", "-d", "--name", name, "-e", f"N={n}", "-e", f"BATCH={batch}", "busybox:1.37", "sh", "-c", EMIT])
    say(f"emitter {name} started ({started.stdout.strip()[:12]}), N={n}, batch={batch}")
    outage = []
    try:
        if not dry:
            time.sleep(20)
            t_stop = time.time()
            r = run(["docker", "stop", CH], timeout=90)
            say(f"docker stop {CH}: rc={r.returncode} at +{time.time() - t_stop:.1f}s")
            time.sleep(1)
            for i in range(5):
                a = http(f"/api/v1/vision/explorations/{SESSION}/logs")
                h = http("/healthz", {})
                g = http(f"/api/v1/vision/explorations/{SESSION}")
                outage.append((i + 1, a, h, g))
                ok = (a[0] == 503 and code_of(a[1]) == "log_store_unavailable" and a[2].get("retry-after") == "5" and a[3] < 8
                      and h[0] == 200 and g[0] == 200)
                rec(f"D{i + 1}", "ClickHouse DOWN: .../logs 503 + log_store_unavailable + Retry-After 5 + < 8 s; /healthz 200; GET session 200",
                    "503/log_store_unavailable/5/<8s; 200; 200",
                    f"{a[0]}/{code_of(a[1])}/{a[2].get('retry-after')}/{a[3]:.2f}s; {h[0]}; {g[0]}", ok)
                time.sleep(3)  # five measurements spread over about 20 s of the 30 s outage
            worst = max(x[1][3] for x in outage)
            rec("D6", "worst of 5 .../logs responses while down", "< 8 s", f"{worst:.2f}s", worst < 8)
            remaining = 30 - (time.time() - t_stop)
            if remaining > 0:
                time.sleep(remaining)
            down_for = time.time() - t_stop
            r = run(["docker", "start", CH], timeout=90)
            say(f"docker start {CH}: rc={r.returncode}, was down {down_for:.1f}s")
            up = wait_ch_up()
            rec("U1", "ClickHouse answers SELECT 1 after start", "within 120 s", f"{up}s", up is not None)
            st, body, hdr, el = http(f"/api/v1/vision/explorations/{SESSION}/logs?limit=5")
            rec("U2", "GET .../logs after ClickHouse is back", 200, f"{st} in {el:.2f}s", st == 200)
        # wait for the emitter to finish (N lines at 2/s), then drop it so the stdout tail is flushed
        time.sleep(n * 0.5 + 8 if dry else max(0, n * 0.5 - (time.time() - t_stop) - 20) + 8)
    finally:
        run(["docker", "rm", "-f", name])
    uniq = cnt = -1
    for _ in range(36):  # up to 180 s: fluent-bit retries a failed chunk after 5 s, 10 s ... (scheduler cap 60)
        time.sleep(5)
        cnt = int(ch(f"SELECT count() FROM logs.app_logs WHERE service = 'qa-p6-drill' AND JSONExtractString(body, 'batch') = '{batch}'") or 0)
        uniq = int(ch(f"SELECT uniqExact(JSONExtractInt(body, 'seq')) FROM logs.app_logs WHERE service = 'qa-p6-drill' AND JSONExtractString(body, 'batch') = '{batch}'") or 0)
        if cnt == n and uniq == n:
            break
    rec("A1", "emitted N == count() in ClickHouse", n, cnt, cnt == n)
    rec("A2", "emitted N == uniqExact(seq)  (no loss)", n, uniq, uniq == n)
    rec("A3", "count() == uniqExact(seq)  (no duplicate)", "equal", f"{cnt} vs {uniq}", cnt == uniq)
    restarts_after = run(["docker", "inspect", FB, "-f", "{{.RestartCount}}"]).stdout.strip()
    rec("A4", "fluent-bit RestartCount unchanged", restarts_before, restarts_after, restarts_before == restarts_after)
    say("")
    say(f"{'case':<5} | {'result':<6} | {'what':<100} | expected | actual")
    for case, what, expected, actual, res in rows:
        say(f"{case:<5} | {res:<6} | {what[:100]:<100} | {expected} | {actual}")
    bad = [r[0] for r in rows if r[4] == "FAIL"]
    say("")
    say(f"DRILL RESULT: {'PASS' if not bad else 'FAIL ' + ','.join(bad)}  ({len(rows) - len(bad)}/{len(rows)})  batch={batch}")
    if not dry:
        OUT.write_text("\n".join(LINES) + "\n", encoding="utf-8")
        say(f"written {OUT}")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("run", "dry"):
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1]))
