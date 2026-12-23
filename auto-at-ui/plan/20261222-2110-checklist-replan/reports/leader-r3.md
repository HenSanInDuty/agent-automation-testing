STATUS: PASS

Scope: uncommitted diff of D19 (RowPlan.targets, no_question, prompt v4), backend + dashboard. Read-only; no test suite, build or Playwright was run. One-off checks via `uv run --offline python` (render + chunking on pure functions) only.

## BLOCKING
None.

## Checks done (evidence)

Safety gate (row with `targets` recorded as pass while an element was unchecked / missing / failed):
- Score source (`checklist_renderer.py:_many_targets`): every target must have `count() === 1` else `AUTOAT_TARGET_UNRESOLVED` (classify_test -> `error`, `checklist_execution.py:188`); the loop asks all targets inside try/catch, collects failures, throws `AUTOAT_ASSERT n of m ...` if any failed; the `AUTOAT_ASSERTED` annotation (required for `pass`, `classify_test:177`) is pushed only after that. A hover/CSS/attr failure on any element = `fail`. No path to `pass` with a failed or unresolved element.
- Resolve: `_entry` (`checklist_resolve.py:107-125`) recomputes the row count from `parts` (first part with count != 1, else first), rejects the record (`resolve_missing`) when any part is unusable or there are > 8. `unresolved_rows` still gates on `count == 1`. The generated resolve source always pushes one part per target (`for (const target of targets)`), so fewer parts than targets cannot come out of the generated code. It could only come from a hand-forged annotation (see OPTIONAL 1).
- Single-target path: `_one_target` emits the same lines in the same order as the old inline code; `git status` shows no existing file under `packages/contracts/fixtures/checklist-specs/` modified, only six new `*_many-*` files. Rendered and passed `validate_playwright_test_source` for all four kinds in both modes (my one-off run: 8/8 ok).
- Batch timing: ran 3000 random batches (1-12 rows, 1-8 targets, the four kinds) through `_chunks`; worst summed `(timeout + RESPAWN_MS)` was 38 000 ms, under 44 000. Algebra agrees: `11 000 + extra <= 11 000 * (1 + ceil(extra/11 000))`, and `_places` is at most 3 (8 targets), so a lone oversized test (weight 9 400 > 8 000 for style_on_hover x8) goes into its own chunk through the `chunk and ...` guard and costs 28.5 s worst case.
- Contract: `target` + `targets` -> merged, deduped, one left becomes `target` (checked: output has only `target`). `targets` on a non-multi kind -> `params_not_allowed`; on agent/manual rows `harden` rebuilds the plan without it. Empty `role`-only entry -> `target_missing`. Each `literal_id` is checked against the source.
- Dashboard: `relevant()`, `withTargetAt`, `addTarget`, `removeTarget`, `keepFirstTarget`, `withClass` (spreads the plan, so `targets` survives a class round-trip), `withKind` (keeps elements, `planGap` blocks the save) all keep `targets`. No `accept proposal` function rebuilds from `target`. Client rules (4 kinds, max 8, each element described, literal id in the row) match the server and are slightly stricter (name without role is a gap). Every new sentence is in `checklist-words.ts` (`partsWords`, `multiGapWords`, `sheetWords.element*`, `noQuestion*`); row-sheet.tsx has no new literal. `no_question` is excluded from `counts.manual`, `approvalSummary.manual`, the by-hand note and the guide line, and `byReason` still has it so the reason filter finds it. The new Playwright cases assert on text, `data-problem`, the PATCH bodies (`state.edits`, `"targets" in plan === false`), and no PUT/resolve POST on load; they are real.

## OPTIONAL (not blocking)

1. `checklist_resolve.py:116-125` â€” `_entry` does not know the plan, so it accepts `parts` of any length 1..8. Only a forged annotation could have fewer parts than targets. A cheap guard is to have `row_resolve`/`unresolved_rows` compare `len(parts)` with `len(plan.targets)` (`unresolved_rows` already has the plan).
2. `checklist_analysis.py:_one_target_or_a_list` â€” `if item` drops an empty `{}` entry silently. `targets: [A, {}]` becomes the single `target: A` (verified: dump shows only `target`), so `plan_problem` never reports `target_missing` for a blank entry, and a group row named with a blank member is stored and checked as a one-element row. The dashboard cannot send this (it blocks the save through `planGap`), but a direct PATCH or the model can. Keep `{}` in the list so `is_empty` demotes it, or reject it.
3. Two targets that resolve to the same DOM node (for example `getByRole('link', {name:'Google Play'})` and `getByText('Google Play')`) each give count 1, so the row can pass while one named member was never a separate element. Rare; the resolve sheet would show the same tag/name twice.
4. `no_question` makes the cell `na` instead of `manual`, so a real question the model mislabels disappears from by-hand work. The mitigations are in place (prompt says "however vaguely, is not no_question", the plan tab shows a separate note and the filter finds them). Do the spot check on the first real run.
5. `docs/graphs/checklist-dashboard.md` shows 320 changed lines for a small change (line-number shifts after `hgraph sync`). Run `hgraph check --changed` from `auto-at-ui/` before committing; I did not run it.
6. Prompt v4 has no contradiction: "Never invent..." now says a name in `targets` may be the label/item of a row with the same page, area and item, and confidence says 0.5-0.7 for such names. Single-element wording is unchanged, so rows that were good single checks are not pushed to `targets` unless the row asks about a group.
7. Over-engineering: none worth a tag. `relevant()` in `checklist-review-model.ts:140-145` builds `clean` inside the function on every call (shrink: hoist), cosmetic only.

## CONVENTION
No `docs/code-standards.md` check beyond existing patterns (words file for sentences, mirrored constants noted in comments). No CONVENTION_CHANGE.
