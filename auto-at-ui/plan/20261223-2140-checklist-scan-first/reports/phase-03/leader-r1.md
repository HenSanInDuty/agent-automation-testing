STATUS: FAIL

Phase 3 review r1 (be-developer-r1). One BLOCKING under the ponytail rule (delete); everything else passes.

BLOCKING
- apps/control-plane/application/checklist_map.py:L382: delete — `target_of(code, element)` never uses `code` (docstring even says it "never carries code"); callers at L396 and L443 pass `target.element` / `target.element or ""` only to feed it. Drop the parameter and fix the two calls (L396 keeps `.model_copy(update={"element": ...})`). Scenario: none breaks at runtime; it is dead API that the `or ""` at L443 papers over.

OPTIONAL
- checklist_map.py:L135 / L303 (`MapElement.name`, `.text`): names are verbatim by design. Fits criterion 6 (markers are in body JSON, non-JSON body, request query, cookie, href query; none of those is an element name, and sanitise_scan runs redact_value on title, content-type, request path, href host/path). Names are text the page shows and v5 already sends them to Claude in the outline. Phase 05 must still redact the element block sent to Claude (dev noted it). No change now.
- tests/test_checklist_checks_dynamic.py:L319: the one-line edit outside the file list was approved by the main session; it is exactly `- {"request_ok"}` with a comment pointing to phase 06 (restore equality). Fine; phase 06 must revert it.
- Ruff printed "Found 1 error" once during a combined pytest+ruff command, then passed on two plain re-runs ("All checks passed!"). Looks transient; not reproducible.

CHECKS (special)
- expand: `_expanded` (L387-396) rebuilds a fresh TargetRef from the map via `target_of`, keeps only `element`; extra fields from Claude/editor dropped. Both `target` and `targets`; non-check rows untouched; no literal_id made. OK.
- Unknown code or `locator_ok` false -> `TargetRef()` (empty) -> plan_problem `target_missing` -> harden demotes. `page_map None` -> every code unknown. OK (tests present).
- mapped_resolve vs plan.md table: element rows need every target with known code, locator_ok, unique in every run viewport, stored TargetRef == map TargetRef (element ignored); desktop-only -> not_applicable; page-level -> count 1 + title with source scan; network_state -> count 1 + request list, None when no match; attribute_literal / kind without renderer and not page-level -> None; scanned false viewport -> None. Matches table. One note: page-level shape adds `source: "scan"` as the phase asked.
- Dependency direction: grep of apps/control-plane/agents for `checklist_map` -> no hit. checklist_map imports agents.shared.redaction (application -> agents, allowed) and application modules only.
- plan_hash of old plan: test with hard-coded hash over the stored dict, no `element` key; `element` not in `is_empty()`. Passes.
- Prompt v7 addition: 31 lines added / ~2113 bytes of diff in the file including docstring and delimiter code; the new prompt text section is ~1220 chars, under 1500. PROMPT_VERSION and ChecklistAnalysisJob literal both v7.
- Contract: REQUIRED_PARAMS + `_field_path` (120 chars, allowed chars) match step 2; request_ok in PAGE_LEVEL_KINDS, image_loaded in MULTI_TARGET_KINDS; `element` pattern ^e_[0-9a-f]{6,10}$. Public contract changes are the ones the phase lists (schema sent to bridge changes; rebuild in phase 10).
- Over-engineering: no new dependency, stdlib only (hashlib, re, urllib, unicodedata); no stdlib/native duplicates found; one delete item above. Scope: only listed files plus the approved dynamic-test line; literal v7 in test_checklist_page.py and checklist-api-mock.ts only.
- Convention: AGENTS.md (prompts only in agents/prompts and version bumped; README + bridge doc updated; tests with change; one-way dependency). docs/code-standards.md is an index to AGENTS.md; no docs/api-conventions.md. Matches.
- Graph: dev reports `hgraph check` exit 0, new files added; `--changed` false positive known (tracked-uncommitted). Not re-run by me.

EVIDENCE
- CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=C:/Users/hen/AppData/Local/Temp/p3rev -p no:cacheprovider -q tests/test_checklist_map.py tests/test_checklist_analysis_contract.py tests/test_checklist_renderer.py tests/test_checklist_page.py tests/test_checklist_analyzer.py tests/test_checklist_checks_dynamic.py -> 464 passed, 1 warning
- uv run ruff check . -> All checks passed! (two re-runs)
- grep -rn checklist_map apps/control-plane/agents -> no match
