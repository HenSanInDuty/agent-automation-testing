STATUS: BLOCKED

# Phase 05 runner r1 (mongchiton.vn, read-only trial)

## Done
- Project: reused `Project-MCT` (id `8f2d5531-f00d-4ce9-981e-f4b626657818`), tenant demo-tenant, allowed origins `['https://mongchiton.vn']`, `vision_owned_test_target=false` (checked by GET policy). `prepare` not run; nothing changed in the project.
- The site is a client-rendered Next.js landing page: curl returns no body text or links, only the title "Mộng Chí Tôn Origin - TPL | Top Game VLCM" plus strings in the RSC payload ("Android 12 / iOS 15, RAM 6GB trở lên", licence "405/GP-BTTTT", Facebook/YouTube links). I fetched only the home page and robots.txt; no sub-pages.
- Suite `.pytest-artifacts/task-trial-mongchiton/tasks.json`: home-requirements (expected achieved), home-license (achieved), home-missing-shop (not_achieved). All read-only; no clicks, forms or login.
- Run `run_task_stability.py ... --repeat 2 --no-reset` into `.pytest-artifacts/task-trial-mongchiton/r1`: all 6 sessions ended `unavailable` / `bridge_model_unavailable` (15-31 s each). Session ids are in `r1/runs.jsonl`. Starting with `home-requirements`: 340ef0b2-443a-4c4a-8f8c-7919c38bebeb, 5a4789e7-f35f-44de-ae13-4aef9f006eec.
- Runner mistake: the script ran all 6 pending runs in one call and I had no way to stop after the first failure, so 6 of the 8 allowed sessions were used. No model call succeeded, so no assessment exists.
- Worker cgroup, before: pids.peak 118, memory.peak 911,241,216, pids.current 49, memory.current 554,672,128, no oom events. After: pids.peak 118, memory.peak 1,073,917,952 (about 1.0 GiB, equal to the limit; peak is cumulative since container start, so it may predate this run, but it rose during it). No worker log errors in the window (grep error|fail: 0 lines).

## Not done
- Nothing for items 7 and 8 of the brief (agent-vs-page comparison, per-task accuracy, consistency): there are no agent conclusions. The only fact is that the engine opens a session on this origin without a policy rejection.
- Phase 05 criteria: 1, 3 not applicable (not the user's FE; flag off by design); 2, 4, 5 (task runs), 7 not met; 6 partly (one measurement, run without model work).

## Needs user
The bridge token has expired or been revoked. I did not run the exporter.

NEEDS_PERMISSION
- Command: `uv run python scripts/export_claude_bridge_token.py C:/Users/hen/.auto-at/claude-bridge-secrets` (from plan.md "Cách chạy")
- Why: every session fails with `bridge_model_unavailable`.
- Unlocks: re-running the same `run` command (it skips recorded pairs, so delete `r1/runs.jsonl` first to retry those 6, or use `--out .../r2`); 2 sessions remain in this run's ceiling of 8, so a re-run needs the user to raise it.

## Decisions for the user
1. Re-export the bridge token, then allow a new run (ceiling is spent).
2. The page is client-rendered, so tasks were written from payload strings, not seen text; the first real session will show whether those strings are actually visible.
3. Worker memory.peak is at about 1.0 GiB against the 1 GiB limit; this is a number, not a conclusion, and no limit was changed.
