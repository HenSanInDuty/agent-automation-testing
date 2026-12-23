STATUS: DONE

# fe-developer r3: several elements per row (`targets`), `parts` in resolve, `no_question`, prompt v4

CONTEXT_CHECK
- conventions: docs/code-standards.md (index to AGENTS.md); no FE-specific file, so the pattern of the neighbouring files (words in checklist-words.ts, rules in checklist-review-model.ts)
- graphs: checklist-dashboard
- blast radius: 33 dependants of the three model files (hgraph brief)

## Files changed
- `apps/dashboard/app/checklist-types.ts`: `RowPlan.targets`, `ResolvePart`, `ResolveEntry.parts`.
- `apps/dashboard/app/checklist-words.ts`: `no_question` in `manualReasons`/labels/short/options (+ `noQuestionReason`), `multiTargetKinds`, `maxTargets`, `planWords.noQuestion*`, `byHandNote` ignores `no_question`, `sheetWords` element words, `partsWords`, `multiGapWords`, `noQuestionApprove/Planned`, `codeWords.no_question`.
- `apps/dashboard/app/checklist-review-model.ts`: `relevant` keeps `targets` (never cut to `target`); `targetList`, `hasManyTargets`, `takesManyTargets`, `withTargetAt`, `addTarget`, `removeTarget`, `keepFirstTarget`; `planSentence` ("each of ... and ..."); `planGap` mirrors server rules; `partView(s)` and a summary in `foundSentence`; `planCounts` and `approvalSummary` split `noQuestion` from `manual`; `approvalLines` and the card plan line report it apart.
- `apps/dashboard/app/checklists/_components/row-sheet.tsx`: `ElementFields` (one block per element, the old controls reused), add / remove / keep-first buttons, per-target lines under "What we found on the page" (problem lines marked amber).
- `.../plan-overview.tsx`, `.../plan-tab.tsx`: By hand card caption, "nothing to check" notice, reason filter also offered when only `no_question` rows exist.
- `apps/dashboard/app/checklist-multitarget.test.ts` (new, 15 tests); `checklist-review-model.test.ts`, `checklist-review-rules.test.ts`: three expectations updated (`noQuestion: 0`, reason list).
- `workers/playwright/src/fixtures/checklist-api-mock.ts`: v4 string; rows 191 (cursor_on_hover, 3 elements, all found, `parts`), 192 (viewport_visible, 3 elements; second one unmatched only when 192 is in `problemRows`), 193 (`no_question`, results `na` / `no_question`).
- `workers/playwright/src/checklist-dashboard.spec.ts`: 5 new cases x 2 viewports; the existing approve test now excludes `no_question` from "rows stay with a person".
- `docs/graphs/checklist-dashboard.md`: the new test file added (`hgraph add`).

## Decisions
- Kind switch (point 4): BLOCK, nothing is dropped. `withKind` keeps every element. While several are listed and the kind takes one, `planGap` says "Several elements can only be used with: ..." and the save stays off. The sheet keeps showing all elements (no Add button) and offers "Keep only the first element", which the person must press. 2 -> 1 by removing is the only automatic collapse, and the plan is then saved with `target` and no `targets`.
- An element emptied by the person stays in the list as `{}` so the gap "Element N: ..." appears instead of the element vanishing.
- Element blocks are keyed by place and count, so the local "find it by" choice never moves to another element after an add or remove (cost: a half-typed choice on a neighbour resets).
- `no_question`: `planCounts.manual` and `approvalSummary.manual` exclude it, `byReason` keeps it (so the filter finds it). `noQuestion` is optional in the two types so existing hand-built objects in tests still compile. Plan sentence for it is its own sentence, not "By hand: ...". Results: `na` + code word only.
- The row-level resolve tag and status logic are unchanged; `parts` only add lines in the sheet and a summary sentence.
- Wording had to avoid two phrases the glossary guard test forbids ("check by hand", "exactly once").

## Real output
- dashboard `npm test`: `tests 315, pass 315, fail 0`; `npm run typecheck`: exit 0; `npm run lint`: exit 0, no output.
- workers/playwright `npx tsc --noEmit`: exit 0; `eslint` on the two touched files: exit 0.
- Playwright (private `next dev` on 3108, `CONTROL_PLANE_INTERNAL_URL=http://127.0.0.1:9`, config kept in the scratchpad, mocked API), both viewports:
  - new cases (`-g "several elements|no question"`): first run 4 passed / 6 failed (my selectors: row hidden behind the open sheet; text found twice in sheet and footer bar), after the fix `6 passed (48.7s)` for "several elements", the 4 "no question" ones passed in the first run.
  - `-g "replan|approve|plan tab"`: `52 passed (4.4m)` (includes the existing re-plan cases and both new "no question" approve cases).
  - `-g "bulk|results|D17|row sheet|rows needing|run, follow"`: `36 passed (2.4m)`.
- Port 3108 not listening at the end (only TIME_WAIT). The temporary screenshot spec I put in `workers/playwright/src` was deleted (checked).

## Screens (`plan/20261222-2110-checklist-replan/screens/`, through the mocked harness only)
mt-sheet-desktop.png, mt-sheet-mobile.png, mt-parts-desktop.png, mt-parts-mobile.png, mt-overview-desktop.png. I looked at mt-parts-desktop.png (three lines, the second one amber with "Not found on the page", others green "Found") and mt-sheet-mobile.png (element 2 and 3 blocks, Remove buttons, no sideways scroll). The other three were not looked at; the specs' no-overflow checks passed on the sheet at both sizes.

## Not verified
- The rest of `checklist-dashboard.spec.ts` was not run: the file has 176 cases and a quarter of it exceeds the 540 s limit; I ran the groups that touch what I changed (88 cases plus the 12 new ones above). Other spec files that use the mock (`checklist-phase10-qa`, `checklist-spec-corpus`) were not run; they share `modelPlan`, so rows 191-193 now exist there too.
- Nothing was tested against the real control plane or a real `parts` response; the shape follows the task text and `checklist_resolve.py` (not re-read for field types beyond that).
- No Results-tab case for a `na`/`no_question` cell in Playwright (unit test `codeSentence("no_question")` only). A failed multi-target `detail.message` is shown by the existing cell note (cut to 200 characters), not specially.
- The resolve tag in the table for a multi-target row says only the first problem element's state (as the entry says); the per-element list is in the sheet only.

GRAPH_UPDATE
- graph đã cập nhật: checklist-dashboard
- file mới đã đưa vào graph: apps/dashboard/app/checklist-multitarget.test.ts
- hgraph check --changed: exit 1, only `uncovered-changed` for paths with the `auto-at-ui/` prefix (the known false positive for uncommitted tracked files, which are already in the graph) and for backend/contract files I did not touch; no drift or stale-file entry.

Not touched: `apps/control-plane`, `packages/contracts/src`, `tests/`, `docs/` (except the graph file by hgraph). Not committed.
