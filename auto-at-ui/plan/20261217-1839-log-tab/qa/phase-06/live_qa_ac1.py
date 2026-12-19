# ruff: noqa  (QA live script, not product code)
"""AC1 live measurement for log-tab phase 6 (operator tool, not collected by pytest).

Runs against the local stack (project auto-at-ui) AFTER Loki and Grafana were removed. Touches nothing but its own
`qa-p6` row (one busybox container, removed at the end). It never stops, restarts or removes a stack container.

  uv run python <this> ac1 <out.json>

What it does:
  1. t0 = now. Sends 650 GET /api/v1/platform to control-plane (local header auth) and 3 GET to an unknown route of the
     playwright worker (through the control-plane container). Waits until ClickHouse settles.
  2. t1 = end. Two windows: W1 = [t0, t1) fresh traffic, W2 = [W2_START, t1) which also holds the hourly
     temporal-worker lines and the earlier playwright-worker lines.
  3. Independent count: parses `docker logs` of each service container (the same stdout that the Kiri container.log
     holds, which fluent-bit tails), keeps first-party JSON lines (timestamp + service + environment) whose own
     timestamp lies in the window, counts per service, compares with `count()` per service in logs.app_logs.
  4. Latency ingested_at - ts over the rows of W1 (ts != ingested_at), p50 / p95 / max.
  5. Redaction: one busybox line carrying Authorization / token / api_key / Bearer; checks the stored row.
"""
import json
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

CH = "auto-at-ui-clickhouse-1"
CP = "auto-at-ui-control-plane-1"
SERVICES = {
    "auto-at-control-plane": CP,
    "auto-at-playwright-worker": "auto-at-ui-playwright-worker-1",
    "auto-at-temporal-worker": "auto-at-ui-temporal-worker-1",
    "auto-at-codex-bridge": "auto-at-ui-claude-bridge-1",
}
HEAD = {"X-Tenant-Id": "demo-tenant", "X-Actor-Id": "qa-p6", "X-Actor-Roles": "tenant_admin"}
W2_START = datetime(2026, 12, 18, 14, 24, 0, tzinfo=UTC)


def run(cmd, timeout=120):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          stdin=subprocess.DEVNULL)


def ch(sql):
    return run(["docker", "exec", CH, "clickhouse-client", "-q", sql]).stdout.strip()


def parse_ts(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def stdout_counts(t0, t1):
    """Per service: eligible JSON lines of the container's stdout with own timestamp in [t0, t1)."""
    out = {}
    for service, container in SERVICES.items():
        r = run(["docker", "logs", "--since", (t0 - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ"), container])
        n, keys = 0, []
        for text in (r.stdout + r.stderr).splitlines():
            if not text.startswith('{"timestamp":'):
                continue
            try:
                row = json.loads(text)
            except ValueError:
                continue
            if not (isinstance(row, dict) and row.get("service") == service and "environment" in row):
                continue
            ts = parse_ts(row["timestamp"])
            if t0 <= ts.replace(microsecond=(ts.microsecond // 1000) * 1000) < t1:
                n += 1
                keys.append(row["timestamp"])
        out[service] = (n, keys)
    return out


def ch_counts(t0, t1):
    f = lambda d: d.strftime("%Y-%m-%d %H:%M:%S.") + f"{d.microsecond // 1000:03d}"
    rows = ch(f"SELECT service, count() FROM logs.app_logs WHERE ts >= '{f(t0)}' AND ts < '{f(t1)}' "
              f"AND service LIKE 'auto-at-%' AND service NOT LIKE 'auto-at-qa-%' GROUP BY service FORMAT TSV")
    return {r.split("\t")[0]: int(r.split("\t")[1]) for r in rows.splitlines() if r}


def hit(_):
    req = urllib.request.Request("http://localhost:7000/api/v1/platform", headers=HEAD)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status


def ac1(out_path):
    res = {}
    t0 = datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=1)
    time.sleep(1.2)
    with ThreadPoolExecutor(4) as pool:
        statuses = list(pool.map(hit, range(650)))
    res["requests_sent"] = len(statuses)
    res["requests_non200"] = sum(s != 200 for s in statuses)
    probe = ("import urllib.request,urllib.error\n"
             "for i in range(3):\n"
             "    try: urllib.request.urlopen('http://playwright-worker:7100/qa-p6-unknown-%d' % i, timeout=5)\n"
             "    except urllib.error.HTTPError as e: print(e.code)\n")
    r = run(["docker", "exec", "-i", CP, "python", "-c", probe])
    res["playwright_probe"] = r.stdout.split() or r.stderr[-200:]
    # wait for the pipeline: poll until the control-plane count is stable and equal to stdout, up to 90 s
    t1 = datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=2)
    time.sleep(6)
    for _ in range(18):
        time.sleep(5)
        a, b = stdout_counts(t0, t1), ch_counts(t0, t1)
        if all(a[s][0] == b.get(s, 0) for s in a):
            break
    for name, start in (("W1", t0), ("W2", W2_START)):
        a, b = stdout_counts(start, t1), ch_counts(start, t1)
        per = {}
        for s in SERVICES:
            per[s] = {"file_count": a[s][0], "clickhouse_count": b.get(s, 0), "diff": a[s][0] - b.get(s, 0)}
        res[name] = {"from": start.isoformat(), "to": t1.isoformat(), "per_service": per}
    f = lambda d: d.strftime("%Y-%m-%d %H:%M:%S.") + f"{d.microsecond // 1000:03d}"
    lat = ch(f"SELECT count(), countIf(ts = ingested_at), quantileExactIf(0.5)(dateDiff('millisecond', ts, ingested_at), ts != ingested_at), "
             f"quantileExactIf(0.95)(dateDiff('millisecond', ts, ingested_at), ts != ingested_at), "
             f"maxIf(dateDiff('millisecond', ts, ingested_at), ts != ingested_at) FROM logs.app_logs "
             f"WHERE ts >= '{f(t0)}' AND ts < '{f(t1)}' AND service = 'auto-at-control-plane' FORMAT TSV").split("\t")
    res["latency_W1"] = {"rows": int(lat[0]), "ts_fallback": int(lat[1]), "p50_ms": int(lat[2]), "p95_ms": int(lat[3]), "max_ms": int(lat[4])}
    # redaction: one line through fluent-bit
    name = "qa-p6-redact"
    line = json.dumps({"timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.000+00:00"), "level": "info", "service": "qa-p6",
                       "environment": "local", "event": "qa.redact", "message": "call with Bearer abc123.def-456 end",
                       "Authorization": "Bearer zzz999.yyy", "token": "tok_live_1", "api_key": "AKIA999", "seq": 1})
    run(["docker", "rm", "-f", name])
    run(["docker", "run", "-d", "--name", name, "-e", "LINE=" + line, "busybox:1.37", "sh", "-c", 'echo "$LINE"; sleep 600'])
    body = ""
    try:
        for _ in range(30):
            time.sleep(3)
            body = ch("SELECT body FROM logs.app_logs WHERE service = 'qa-p6' AND event = 'qa.redact' ORDER BY ingested_at DESC LIMIT 1")
            if body:
                break
    finally:
        run(["docker", "rm", "-f", name])
    leaks = [s for s in ("abc123.def-456", "zzz999", "tok_live_1", "AKIA999") if s in body]
    res["redaction"] = {"row_found": bool(body), "leaks": leaks, "body": body[:400]}
    unredacted = ch("SELECT count() FROM logs.app_logs WHERE service LIKE 'auto-at-%' AND service NOT LIKE 'auto-at-qa-%' "
                    "AND position(replaceAll(body, 'Bearer [REDACTED]', ''), 'Bearer ') > 0")
    res["redaction"]["real_rows_with_unredacted_bearer"] = int(unredacted)
    ok = (all(v["diff"] == 0 for w in ("W1", "W2") for v in res[w]["per_service"].values())
          and res["latency_W1"]["rows"] >= 500 and res["latency_W1"]["p50_ms"] < 3000 and res["latency_W1"]["p95_ms"] < 10000
          and not leaks and body and int(unredacted) == 0)
    res["all_ok_except_service_presence"] = bool(ok)
    json.dump(res, open(out_path, "w", encoding="utf-8"), indent=1)
    print(json.dumps(res, indent=1))
    return 0 if ok else 1


def paced(out_path, n=520, per_second=10):
    """Same count and latency check with steady traffic (what a running session produces), not a burst."""
    t0 = datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=1)
    time.sleep(1.2)
    started = time.time()
    for i in range(n):
        hit(i)
        wait = started + (i + 1) / per_second - time.time()
        if wait > 0:
            time.sleep(wait)
    t1 = datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=2)
    time.sleep(8)
    for _ in range(18):
        time.sleep(5)
        a, b = stdout_counts(t0, t1), ch_counts(t0, t1)
        if all(a[s][0] == b.get(s, 0) for s in a):
            break
    f = lambda d: d.strftime("%Y-%m-%d %H:%M:%S.") + f"{d.microsecond // 1000:03d}"
    lat = ch(f"SELECT count(), countIf(ts = ingested_at), quantileExactIf(0.5)(dateDiff('millisecond', ts, ingested_at), ts != ingested_at), "
             f"quantileExactIf(0.95)(dateDiff('millisecond', ts, ingested_at), ts != ingested_at), "
             f"maxIf(dateDiff('millisecond', ts, ingested_at), ts != ingested_at) FROM logs.app_logs "
             f"WHERE ts >= '{f(t0)}' AND ts < '{f(t1)}' AND service = 'auto-at-control-plane' FORMAT TSV").split("\t")
    res = {"mode": "paced", "sent": n, "per_second": per_second, "from": t0.isoformat(), "to": t1.isoformat(),
           "file_count": a["auto-at-control-plane"][0], "clickhouse_count": b.get("auto-at-control-plane", 0),
           "latency": {"rows": int(lat[0]), "ts_fallback": int(lat[1]), "p50_ms": int(lat[2]), "p95_ms": int(lat[3]), "max_ms": int(lat[4])}}
    json.dump(res, open(out_path, "w", encoding="utf-8"), indent=1)
    print(json.dumps(res, indent=1))
    ok = (res["file_count"] == res["clickhouse_count"] and res["latency"]["rows"] >= 500 and res["latency"]["p50_ms"] < 3000
          and res["latency"]["p95_ms"] < 10000)
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "paced":
        raise SystemExit(paced(sys.argv[2]))
    if len(sys.argv) > 2 and sys.argv[1] == "ac1":
        raise SystemExit(ac1(sys.argv[2]))
    print(__doc__)
    raise SystemExit(2)
