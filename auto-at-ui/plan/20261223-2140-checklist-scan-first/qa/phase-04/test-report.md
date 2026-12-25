# Phase 04 QA report (r1)

Verdict: PASS (two low findings, not blocking). Environment: Windows host, uv Python 3.12, Postgres fixture 127.0.0.1:55437 (already running, left running), Chromium via Playwright, fixture `task-ui` started and stopped by the spec itself.

Coverage: criteria 1, 6 (1)(2) and the `page_map` half of (3), 9 (`read_page`), migration up/down, analysis routes unchanged. Automation added: `tests/test_checklist_scan_qa4.py` (24 cases: 21 pass, 3 xfail strict that document findings). Stress test: not needed, the phase adds no loop over a large set on the control plane (ceilings are fixed at 200/40/120 and measured in phase 04 step 0).

Findings
- F-QA4-1 (low): `checklist_scan._view_of` raises KeyError/TypeError when a note's `elements` or `requests` is a JSON object (slice of a dict). `read_page` calls `parse_scan` outside its `try`, so such a note would break the analysis request instead of falling back to the old path. The note is written by our own spec, so a page cannot cause it. Fix: guard with `isinstance(..., list)` or move `parse_scan` into the `try`.
- F-QA4-2 (low): `sanitise_scan` only cuts `facts.cursor` and `facts.target` to 40 chars without `redact_value`. A computed cursor such as `url(a/?m=VALUE)` keeps its query. Fix: pass them through `redact_value` or keep only the cursor keyword.

Pre-existing: `test_checklist_phase10_qa.py::test_qa_dump_sources_for_the_worker_check` fails with Errno 22 on every write into `.pytest-artifacts/phase-10/sources` (directory created 2026-12-13, any file name fails, writing the same file in a fresh directory works, test file last changed in 89d9df8). Not caused by phase 4. The dir is a broken Windows entry; deleting `.pytest-artifacts/phase-10` should clear it (not done by QA).

Not tested: a real run through `execute.ts` and the stack (the phase said phase 10 step 5 checks artifact count, kind and download); `hgraph check --changed` (known false positive for uncommitted tracked files, whole `hgraph check` is clean); the new QA test file is not added to the graph.
