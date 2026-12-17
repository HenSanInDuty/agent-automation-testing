"""Live QA driver for log-redesign phase 4 (operator tool, not collected by pytest).

Runs against the local stack only (control-plane on :7000, task-target fixture).

  uv run python tests/live_qa_log_redesign_p4.py live   <project> <out.json>
  uv run python tests/live_qa_log_redesign_p4.py cancel <project> <out.json>

live:   one agent_loop session, two concurrent SSE viewers, 5 operation frames fetched.
cancel: one session; once an operation row exists the session row is set to
        'cancelled' (there is no HTTP cancel route for vision sessions).
"""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from uuid import uuid4

import httpx

API = "http://localhost:7000"
HEADERS = json.loads(Path(".pytest-artifacts/accuracy-local-headers.json").read_text("utf-8"))
SUITE = json.loads(Path("benchmarks/task-ui/tasks.v1.json").read_text("utf-8"))
TASK = next(t for t in SUITE["tasks"] if t["id"] == "modal-open-close")
TERMINAL = {"completed", "unavailable", "cancelled"}
PSQL = ["docker", "exec", "auto-at-ui-postgres-1", "psql", "-U", "auto_at", "-d", "auto_at", "-At"]


def sql(query):
    out = subprocess.run([*PSQL, "-c", query], capture_output=True, text=True, timeout=60,
                         stdin=subprocess.DEVNULL, check=True)
    return out.stdout.strip()


def project_id(api, name):
    items = api.get("/api/v1/projects", params={"q": name}).json()
    return next(i["id"] for i in items if i["name"] == name)


def submit(api, pid):
    subprocess.run(["docker", "exec", "auto-at-ui-task-target-1", "wget", "-q", "-O-",
                    "--post-data=reset", "http://127.0.0.1:7300/__reset"],
                   capture_output=True, timeout=60, stdin=subprocess.DEVNULL, check=True)
    policy = api.get("/api/v1/vision/policy").json()
    body = {"project_id": pid, "target_url": "http://task-target:7300" + TASK["path"],
            "task_intent": TASK["task"], "use_vision": True, "engine": "agent_loop",
            "expected_provider": policy["provider"], "expected_model": policy["model"],
            "expected_input_policy_fingerprint": policy["input_policy_fingerprint"]}
    r = api.post("/api/v1/vision/explorations", json=body,
                 headers={"Idempotency-Key": "qa-p4-" + uuid4().hex})
    r.raise_for_status()
    return r.json()["id"]


def viewer(sid, name, stop, sink):
    ids, lines = [], 0
    try:
        with httpx.stream("GET", f"{API}/api/v1/vision/explorations/{sid}/activities/stream",
                          headers=HEADERS, timeout=httpx.Timeout(30, read=None)) as r:
            sink[name + "_status"] = r.status_code
            for line in r.iter_lines():
                lines += 1
                if line.startswith("id:"):
                    ids.append(line[3:].strip())
                if stop.is_set():
                    break
    except Exception as error:  # recorded, not hidden
        sink[name + "_error"] = repr(error)
    sink[name] = ids
    sink[name + "_lines"] = lines


def wait_terminal(api, sid, timeout=300):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        s = api.get(f"/api/v1/vision/explorations/{sid}").json()
        if s["state"] in TERMINAL:
            return s
        time.sleep(3)
    return {"state": "timeout"}


def live(name, out):
    result = {}
    with httpx.Client(base_url=API, headers=HEADERS, timeout=30) as api:
        sid = submit(api, project_id(api, name))
        result["session_id"] = sid
        stop = threading.Event()
        threads = [threading.Thread(target=viewer, args=(sid, n, stop, result), daemon=True)
                   for n in ("viewer_a", "viewer_b")]
        for t in threads:
            t.start()
        session = wait_terminal(api, sid)
        result["state"] = session["state"]
        time.sleep(12)  # at least two five-second ticks after the final rows
        db_ids = sql(f"select id from activity_events where visual_exploration_session_id='{sid}'"
                     " order by occurred_at").split()
        result["db_ids"] = db_ids
        stop.set()
        # the stream sends keepalives every tick, so the loop sees stop within 5 s
        for t in threads:
            t.join(timeout=15)
        frames = sql("select id from visual_operation_frames where deleted_at is null and "
                     f"session_id='{sid}' limit 5").split()
        before = sql("select count(*) from audit_events where action='vision.operation_frame_read'")
        codes = []
        for f in frames:
            r = api.get(f"/api/v1/vision/explorations/{sid}/operation-frames/{f}")
            codes.append([r.status_code, r.headers.get("content-type"), len(r.content)])
        after = sql("select count(*) from audit_events where action='vision.operation_frame_read'")
        result.update(frame_ids=frames, frame_http=codes, audit_before=before, audit_after=after)
    Path(out).write_text(json.dumps(result, indent=1), "utf-8")
    print(json.dumps({k: (len(v) if isinstance(v, list) and k.startswith(("viewer", "db")) else v)
                      for k, v in result.items()}, indent=1))


def cancel(name, out):
    result = {}
    with httpx.Client(base_url=API, headers=HEADERS, timeout=30) as api:
        sid = submit(api, project_id(api, name))
        result["session_id"] = sid
        end = time.monotonic() + 240
        while time.monotonic() < end:
            n = sql(f"select count(*) from visual_operations where session_id='{sid}'")
            if int(n) >= 1:
                break
            time.sleep(0.5)
        result["operations_when_cancelled"] = sql(
            f"select sequence||':'||status from visual_operations where session_id='{sid}'"
            " order by sequence")
        sql(f"update visual_exploration_sessions set state='cancelled' where id='{sid}'"
            " and state in ('queued','running')")
        result["cancelled_at"] = time.strftime("%H:%M:%S")
        session = wait_terminal(api, sid, 60)
        time.sleep(15)  # let the worker notice the fence and stop
        session = api.get(f"/api/v1/vision/explorations/{sid}").json()
        result["state"] = session["state"]
        result["activities"] = [[a["stage"], a["status"] if "status" in a else None,
                                 a["occurred_at"]] for a in
                                api.get(f"/api/v1/vision/explorations/{sid}/activities").json()]
        result["operations_final"] = sql(
            f"select sequence||':'||status from visual_operations where session_id='{sid}'"
            " order by sequence")
        for path in ("actions", "result", "trace"):
            r = api.get(f"/api/v1/vision/explorations/{sid}/{path}")
            result[path + "_http"] = r.status_code
            result[path] = r.json() if r.status_code == 200 else r.text[:200]
    Path(out).write_text(json.dumps(result, indent=1, ensure_ascii=False), "utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("result", "trace", "actions")},
                     indent=1, ensure_ascii=False))


if __name__ == "__main__":
    {"live": live, "cancel": cancel}[sys.argv[1]](sys.argv[2], sys.argv[3])
