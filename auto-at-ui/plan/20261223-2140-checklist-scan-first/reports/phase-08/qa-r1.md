STATUS: PASS

QA VERDICT: PASS
GRAPH: `hgraph check --changed` exit 1, only `uncovered-changed` listing tracked uncommitted files (known false positive); the 3 new files (element-picker, element-crop, checklist-picker.test) do not appear (grep 0); no drift/stale-file. Output: qa-hgraph.txt.
Đã test: 23 case — pass 23 / fail 0

Evidence (own runs, files in this folder):
- npm test: 354 pass / 0 fail (qa-run-npmtest.txt). typecheck exit 0, lint exit 0 (qa-run-tc-lint.txt).
- Harness, new group "element pictures and the picker": 30 passed (2.0m) (qa-run-new.txt).
- Harness, new group + Results/screenshot/matrix: 40 passed (2.8m) (qa-run-results.txt).
- Images viewed: review-table 1280 and 390 (match mockup: two 112x64 crops side by side, caption below, badge above, stacked at 390), row-picker 1280 and 390 (dev had not seen: 3 radio cards, best guess first, both crops, place line, search box; fine), row-picker-locked 390 (disabled radio, only chosen element, "cannot be changed now").
- Covered by spec: broken picture -> name, one screen, empty map, read-only, old checklist w/o map, keyboard, alt on all images, no horizontal scroll with 150 rows at both widths, pick+save = PUT /rows only and stays resolved, Needs a look card = rows shown.

Notes (not failures): at 390 the Next dev badge overlaps the sheet footer in shots (dev-only). Dev deviation "Found on the page" vs mockup "Matched" and no "Only on mobile" look badge: accepted, documented by dev. `[id]/page.tsx` outside the phase file list: documented.

Chưa kiểm: real crop via real artifact route (phase 10); full-file spec run (only the new group and Results were rerun by QA); manual browser session (keyboard via spec only); real busy crops at 64 px; locked-1280 shot not re-viewed; dark theme; backend lock tests not run.
Tài liệu: qa/phase-08/test-cases.md, qa/phase-08/test-report.md, shots in qa/phase-08/shots/.
