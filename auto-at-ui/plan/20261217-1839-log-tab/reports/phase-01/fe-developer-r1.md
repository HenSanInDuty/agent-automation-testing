STATUS: DONE

# Phase 1, fe-developer round 1: failure causes from the DB

```
CONTEXT_CHECK
- conventions: docs/code-standards.md (index only), AGENTS.md (Code organization rules, Required checks); no dashboard UI rules exist, so I followed the 2-3 neighbouring files in components/ (inline English copy, models import-free of React)
- graphs: vision-dashboard (read in full)
- blast radius: 12 files depend on vision-provider-model.ts, 1 dependency (generation-types.ts) (from `hgraph brief`)
```

## Impact inventory (before editing)

- Screens: Vision session detail (live screen line under "Exploration stopped"); `/runs/[id]` read only.
- Components: `vision-provider-model.ts` (new map + function), `vision-live-screen.tsx` (2 lines), tests. No new file.
- State and data: none new. `completionReason` already flows `vision-session-detail.tsx:29-30` to `VisionLiveScreen`.
- Contract with backend: `safe_failure_reason` values only (read). `GET /runs/{id}` field `terminal_summary` (read). No request or field changes.
- Design tokens: none touched.
- States: stopped line only; blank reason keeps a short fallback.
- Responsive, a11y: no markup change (same `<span>` inside the existing `role="status"` block).

## What changed

| File | Change | Why / ladder |
|---|---|---|
| `apps/dashboard/app/components/vision-provider-model.ts` | New private map `sessionStopMessages` (8 codes + 4 legacy exact strings) and exported `visionStopMessage(reason)`: stop map, then `failureMessages`, then the readable code (underscores to spaces, trimmed, cut at 80 characters by code point). `null`/`undefined`/blank returns `undefined`. `failureMessages` and `visionFailureMessage` are untouched. | Phase file orders a separate map (a sentence "Exploration stopped ..." in `failureMessages` would show in `blockedReasonMessage`, `visionFailureLine`, `error.code`). Reused the formatting rule of `blockedReasonMessage` (`:155`); the cut uses `Array.from` so an emoji pair is never split. |
| `apps/dashboard/app/components/vision-live-screen.tsx` `:10`, `:65` | Import `visionStopMessage`; line 65 calls it. Old generic sentence replaced by "Exploration stopped. No reason was recorded." (reachable only for a blank reason). | Phase file. The tree was clean for this file, so the diff is just these 2 lines. |
| `apps/dashboard/app/components/vision-provider-model.test.ts` | 7 new tests (below). | Phase file. |

Not changed on purpose: `vision-result-summary.tsx`, `vision-task-assessment-model.ts` (see `run-investigation.md`, last section), `vision-session-detail.tsx`, timeline files, the run page and `run-api.ts`, backend. `observed` has no sentence (it is an edge status), it shows as "observed".

## Investigation results (details in `run-investigation.md`, SELECT output in `sql-samples.txt`)

- Run: conclusion (a). `terminal_summary` is non-empty for 316 of 316 failed/errored runs, the API returns it and `run-summary.tsx:30` shows it. Gap noted for the user, not blocking: the specific step error sits in `result.runner_metadata` and is not in `RunResponse`; showing it needs a backend field. Not (c): no storage change.
- Sessions: 41 distinct `safe_failure_reason` values today; the 13 without copy are the same 13 listed in the phase file. Code to `file:line` table is in `run-investigation.md`.

## Tests written (all in `vision-provider-model.test.ts`)

1. All 41 stored values give a non-empty line, none is the old generic sentence.
2. The 8 stop-only codes and 4 legacy strings each give their own "Exploration stopped ..." copy, all distinct, with key phrases checked.
3. Already translated codes return exactly `visionFailureMessage`; the 12 new keys and `observed` return `undefined` from `visionFailureMessage` (not added to the shared map).
4. Legacy free text matches whole strings only (case change, trailing dot, leading/trailing space, prefix).
5. Unknown codes: readable, bounded: `future_new_code`, `a__b___c`, mixed case, `__proto__`, `constructor`, `hasOwnProperty`, padded, Vietnamese with diacritics, 10 000 characters (80 out), 200 emoji (80 code points, no lone surrogate).
6. `null`, `undefined`, `""`, `" "`, tab/newline strings give `undefined`.
7. Regression snapshot: `visionFailureMessage` for all 60 keys of `failureMessages` taken from HEAD (`git show HEAD:./apps/dashboard/app/components/vision-provider-model.ts`, extracted by a script, then pasted) is unchanged, and the key list of the `failureMessages` block read from the source equals the 60 HEAD keys (no key added).

## Commands run (real output)

In `auto-at-ui/apps/dashboard`:

```
npm test            -> exit 0; ℹ tests 256, ℹ pass 256, ℹ fail 0, ℹ skipped 0   (baseline 249 pass; +7 new)
npx tsc --noEmit    -> exit 0 (no output)
npx eslint .        -> exit 0 (no output)
```
(A first `npm test` run had 1 failing test, my regression test's regex did not accept CRLF line endings in the source file (`TypeError ... reading '1'`); fixed the regex with `\r?\n`, then the run above passed.)

In `auto-at-ui/`:
```
hgraph check        -> "hgraph check — 10 graph, 748 file source / ✔ Không có vấn đề."  exit 0
hgraph which vision-provider-model.ts vision-live-screen.tsx -> both in vision-dashboard
```
`hgraph check --changed` not used (as instructed).

Database access: `docker exec auto-at-ui-postgres-1 psql -U auto_at -d auto_at -X ...`, SELECT only (checked the container was up first with `docker ps`). Nothing written, no container touched otherwise.

## Not verified

- No browser check: I did not render the live screen or `/runs/[id]`; phase QA (screenshots of 4 code groups in light and dark, run failed/errored) is still to do. The generic-sentence removal and the run conclusion are from code and data, not from eyes.
- Wording of each new sentence was written from the emitting backend code (table in `run-investigation.md`); the leader should compare it per code as the phase asks. The least certain: `observed` (no current code path found that writes it as a session reason, so no sentence), `visual_exploration_unavailable` (catch-all, text says "unexpected error or interrupted session" because both paths write it).

## Open items for the leader or user

1. Optional, one argument: `vision-result-summary.tsx:30` passes `visionFailureMessage` to `completionNote`, so the report note for the 8 new codes still shows the plain readable code ("unsafe replay") while the live screen shows the sentence. Switching it to `visionStopMessage` makes them match; the file is not in this phase's list.
2. User decision: whether the run page should show the specific step error (needs a backend field for `runner_metadata`, plus a redaction decision). Not needed for AC 7 as written.

```
GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi quan hệ import (vision-live-screen.tsx đã import vision-provider-model.ts từ trước)
- file mới đã đưa vào graph: không có file mới trong source; chỉ có file báo cáo trong plan/
- hgraph check: exit 0 ("✔ Không có vấn đề.")
```

Processes opened: none (only `docker exec ... psql` one-shot SELECTs and node/npm runs, all finished).
