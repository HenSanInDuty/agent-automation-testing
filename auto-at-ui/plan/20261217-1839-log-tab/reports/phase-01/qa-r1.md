STATUS: PASS

# QA phase 1 (log-tab), round 1

QA VERDICT: PASS
GRAPH: `hgraph check` exit 0 ("Không có vấn đề."). `hgraph check --changed` exit 1: `uncovered-changed` for the 3 tracked dashboard files (known false positive: `hgraph which` puts them in `vision-dashboard`) and for `plan/20261217-1839-log-tab/qa/phase-01/harness.config.cjs` (plan helper, like the existing checklist harness config). My new spec was added with `hgraph add vision-dashboard workers/playwright/src/vision-stop-reasons.spec.ts` (touches `docs/graphs/vision-dashboard.md` and `docs/graphs/README.md`). The leader must confirm the 4 remaining lines are accepted.
Đã test: 22 case — pass 22 / fail 0

Evidence (real output in the files below):
- Playwright (harness 3108, mocked API): `35 passed (1.0m)` (`qa/phase-01/playwright-run3.txt`). Covers translated-before (2 codes), newly translated (`unsafe_replay`, `visual_exploration_unavailable`), legacy free text, mock unknown code, light and dark; all 12 new values; completion_reason path; whitespace, 10 000-char, Vietnamese reasons; completed session not shown as stopped; run failed x2 and errored, light and dark.
- `npm test`: tests 256, pass 256, fail 0. `tsc` exit 0, `eslint` exit 0.
- Code set: 41 distinct values from `sql-samples.txt`: `total=41 empty_now=0 generic_now=0 old_without_text=13` (`qa/phase-01/codes-check-output.txt`).
- Pictures: 18 PNG in `qa/phase-01/`, each opened and described in `test-report.md`.

Notes:
- The developer edited `vision-provider-model.ts` at 20:15:32 during my first run (`unsafe_replay` and `invalid candidate batch` sentences). I re-ran everything on the final file; one of my expectations was updated to the new sentence.
- Not blocking: header "EXPLORATION STOPPED" plus sentences starting "Exploration stopped because ..." repeat each other; `vision-result-summary.tsx:30` still shows the formatted code for new codes (developer's open item); run page shows only the coarse `terminal_summary` (known gap, needs a backend field).
- Bug-repro on HEAD was inferred (HEAD has the old sentence, HEAD model has no text for 13 of 41 codes), not run in a browser.
- Stress test: không cần — pure text lookup, no loop, query, job or lock.

Chưa test được: real API data (no stack by instruction); browser run on HEAD; 390 px width; result-report note and timeline (out of scope).

Tài liệu: `qa/phase-01/test-cases.md`, `qa/phase-01/test-report.md`; automation `workers/playwright/src/vision-stop-reasons.spec.ts`, `qa/phase-01/harness.config.cjs`, `qa/phase-01/codes-check.mts`.
Processes: Playwright-owned `next dev` on 3108 exited with the run (no listener left).
