# Phase 9 test report (QA run 1)

Environment: Windows 11, private `next dev` on 3108 with dead upstream (API is the Playwright mock), Chromium via Playwright, widths 1280 and 390. No docker stack.

Real output (files in `reports/phase-09/`):
- `npm test`: tests 362, pass 362, fail 0.
- typecheck exit 0, lint exit 0.
- `qa-run-phase9.txt`: `16 passed (1.5m)` (phase 9 group, both widths).
- `qa-run-upload.txt`: `60 passed (2.1m)`.
- `qa-run-regress.txt`: `page scan|element pictures`: `68 passed (4.8m)`.
- `qa-hgraph.txt`: exit 1, one category only, `uncovered-changed` for tracked uncommitted files (known false positive); no drift or stale-file.

Not run by QA: the whole 268-test `checklist-dashboard.spec.ts` (dev ran it in lanes: 268 pass; QA ran the phase group plus 68 regression tests). Not tested: real control plane/stack, real scan map (phase 10), screenshots not viewed by eye, keyboard pass of the new selects, test of the network (privacy test checks DOM only).

Note: the contract copy in unit tests is a copy of PARAM_RULES, so drift in the backend is not caught here.

QA VERDICT: PASS
