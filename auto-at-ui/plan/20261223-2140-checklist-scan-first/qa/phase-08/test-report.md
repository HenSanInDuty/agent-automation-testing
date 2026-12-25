STATUS: PASS

See `reports/phase-08/qa-r1.md`. Environment: Windows, next dev 3108 via Playwright (mock API), 1280x720 and 390x844. Shots re-taken by QA in `qa/phase-08/shots/`.

Not tested: real crop through real artifact route (phase 10); full `checklist-dashboard.spec.ts` rerun (QA ran new group + Results; dev ran the rest); hand-driven browser session (agent-browser not used; keyboard covered by spec T14); 64 px crop height against real busy pictures (mock is a flat 1 px PNG); locked-1280 and 1280 locked shot not re-viewed; dark theme.
Stress: not needed beyond the existing 150-row spec (no backend/loop change).
