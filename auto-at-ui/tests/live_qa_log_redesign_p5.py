"""Live QA helper for log-redesign phase 5 (operator tool, not collected by pytest).

Local stack only. Submits one agent_loop session on the fixture project and prints its id;
the browser part is driven by agent-browser. `state <id>` prints the session state.

  .venv/Scripts/python.exe tests/live_qa_log_redesign_p5.py submit "Task UI fixture"
  .venv/Scripts/python.exe tests/live_qa_log_redesign_p5.py state <id>
"""
import sys

sys.path.insert(0, "tests")
import httpx  # noqa: E402
import live_qa_log_redesign_p4 as p4  # noqa: E402

if __name__ == "__main__":
    with httpx.Client(base_url=p4.API, headers=p4.HEADERS, timeout=30) as api:
        if sys.argv[1] == "submit":
            print(p4.submit(api, p4.project_id(api, sys.argv[2])))
        else:
            print(api.get(f"/api/v1/vision/explorations/{sys.argv[2]}").json()["state"])
