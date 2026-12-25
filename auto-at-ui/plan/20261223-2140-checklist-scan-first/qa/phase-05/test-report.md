QA VERDICT: PASS

# Phase 5 QA report (2026-12-25)

Environment: Windows host, Postgres fixture `agent-task-fixture-postgres` on 127.0.0.1:55437 (was
already up, left as is), Chromium of the worker's Playwright, fixture server `task-ui/server.mjs`
started and stopped by the spec on a free port. No Claude call, no image build, no migration on the
local DB, no mongchiton.vn, no localhost:1000.

## What was checked

1. Real map: scan spec rendered by the control plane run on `/scan` with Chromium; the worker's
   own parsed report goes through `parse_scan` and `merge_viewports`. Output:
   `real-run/scan-run.json`, `real-run/page-map.json` (26 elements, 9 requests, 42 crops).
2. Whole flow on the host with a fake bridge answer holding real codes: `resolved` with 0 find
   runs and matching hash; one hand-written row leaves `analyzed`; an unknown code becomes a manual
   `target_missing` row; scan status `done`; route `page-map` 200.
3. Chromium score runs from specs generated off the real map: `/scan` pass x4 and fail x2;
   `/scan-changed` dup x2 and gone x2 give `error/target_unresolved`; hidden x2 gives
   `error/target_unresolved` (a `display:none` button is not seen by the role query). None is a
   pass. Specs: `real-run/specs/`, output: `real-run/out/`, verdicts: `real-run/verdicts.json`.
4. Marker counts (5 fixture values): bytes of `build_payload` = 0 (3152 bytes); bytes sent to the
   model in the flow = 0; JSON of route `page-map` = 0 (16017 bytes); raw worker output = 0; every
   file of the 12 score runs = 0. The check is not vacuous: `real-run/fixture-markers.json` shows
   the fixture's own replies carry the values (`/scan` has query and href, `/api/scan/products` has
   json, `/api/scan/garbled` has body).
5. D16 regression tests named in `test-cases.md` QA5-10: 5 passed.
6. Independent pytest lanes (output in `reports/phase-05/qa-pytest-*.out`): A 308 passed + 3 xfailed
   (phase 4's marked defects), B 108 passed, C 106 passed, QA5 file 15 passed; 0 skip for missing DB.
   `tests/test_checklist_phase5_qa.py:210` (`scan-`) is green.
7. `ruff check .` clean, `tsc --noEmit` exit 0, `hgraph check` exit 0 (after `hgraph add
   checklist-upload` of my two new files).

Coverage by criterion: 1 (map), 2 (QA5-04b), 3 (07a/b), 4 (QA5-03/04), 6 sent + route (02, 03, 05),
8 and 9 covered by the developer's tests in lanes A to C (re-run, green), 10 (07c/d/e).

## Not tested, and why

- Real Claude answer: not called by instruction; the bridge answer is invented.
- A run through `execute.ts` + stack (worker artifact upload, picture download in dashboard):
  needs a build or running stack; the host run uses the same spec, the same `parseJsonReport` and
  `parse_scan`, but crops are not fetched from RustFS. Phase 10 step 5.
- Dashboard DOM markers (criterion 6 item 5) and `api_text_match` message (item 6): phases 6/9.
- `hgraph check --changed`: still lists tracked uncommitted files (known false positive); none of
  my new files appears.
- `phase10_qa` Errno 22 is the known damaged directory `.pytest-artifacts/phase-10/sources`; not
  touched (the lane A run did not include that file).
- Stress test: not needed (see `test-cases.md`).

## Notes for the developer

- `hidden` gives `target_unresolved`, not an assertion `fail`: expected by criterion 10 ("never pass").
- JSONB does not keep the order of elements (developer's note): not a defect for QA.

Files: `tests/test_checklist_scan_qa5.py`, `workers/playwright/src/checklist-scan-qa5.spec.ts`
(stage selected by `QA5_STAGE=scan|score`; order: scan, pytest `-k "not verify"`, score, pytest
`-k verify`). No process left running (fixture servers are killed by the spec's afterAll).
