STATUS: DONE

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md, docs/adr/049-checklist-driven-testing.md; plan.md va phase-10 muc "Mo rong pham vi" (mo them checklist_analysis.py)
- graphs: khong graph nao phu `checklist_analysis.py` (graph checklist do phase 11); task-ui-stability khong dong vao
- blast radius: `PAGE_LEVEL_KINDS` chi duoc doc o `plan_problem` (checklist_analysis.py:193); renderer co co `page_level` rieng tung kind

## Sua (F1)
- `packages/contracts/src/auto_at/contracts/checklist_analysis.py:60` — `PAGE_LEVEL_KINDS = frozenset({"url_slug", "seo_meta", "network_state"})`. Chi mot dong; `plan_problem` (:193) va PUT /rows deu dung hang so nay nen sua mot cho.
- `carousel_autoplay`: khong doi gi (co `target` that, van phai co: test cho thay luu khong target -> 422 `target_missing`).
- `tests/test_checklist_phase10_qa.py` — bo `@pytest.mark.xfail(strict=True)` o `test_qa_f1_...`; chay that va pass.
- `tests/test_checklist_checks_dynamic.py` — them 4 test: danh sach page-level cua contract == tap kind `page_level` cua renderer (de khong lech lai); `plan_problem` network_state khong target = None, carousel khong target = `target_missing`; `PUT /rows` network_state khong target -> 200, luu `check_kind=network_state`, khong co `target`; `PUT /rows` carousel khong target -> 422 `target_missing`.

## Ra soat noi khac suy ra "page level" tu danh sach rieng
- Python: chi `PAGE_LEVEL_KINDS` (contract) va `CheckRenderer.page_level` (renderer); test moi khoa chung bang nhau. `checklist_resolve.py`, `checklist_execution.py` khong co danh sach rieng.
- Dashboard (chi doc): `apps/dashboard/app/checklist-review-model.ts:103` chi liet ke `checkKinds` (du 10 loai), `:114` `platformReasons` co `target_missing`; khong thay danh sach "page level" rieng nen khong lech. Khong sua.
- Test cu cua phase 5 (`PAGE_LEVEL = {"seo_meta","url_slug","network_state"}` trong phase5_qa) da khop tu r1.

## Test (output that; postgres:17-alpine tam + container `auto-at-ui-control-plane`, DB that)
```
nhom 1: checks_dynamic, phase10_qa, analysis_contract, analysis_routes, analyzer, renderer, resolve, execution, phase5_qa, runs_routes, phase3_qa
458 passed, 2 xfailed, 10 warnings in 142.82s     (0 skip; 2 xfail la quan sat co san cua phase 3 ve tu khoa khong dau)
nhom 2: moi tests/test_checklist_*.py con lai (phase1/6/7/9 QA, routes, upload, xlsx, export, agent_rows, ...)
310 passed, 1 skipped in 142.93s                  (skip: CHECKLIST_SAMPLE_XLSX khong dat, khong phai DB)
host (co node): test_checklist_fixture.py + test_checklist_bridge.py -k "not real_claude"
22 passed, 1 deselected                           (3 test fixture can node chay that)
```
Loai khoi nhom DB va ly do: `test_checklist_bridge.py::test_a_real_claude_process_...` (can tien trinh claude that, fail tu phase 9, khong lien quan); `test_checklist_fixture.py` chay tren host vi container khong co node.
Ruff: `Found 11 errors` = `benchmark/vision/accuracy/run.py:292` + 10 o `dump_xlsx.py` (co san); khong loi moi.
hgraph check --changed: chi `uncovered-changed` (file checklist cac phase), khong drift/stale.

## Don
`p10-pytest`, `p10-pg` da xoa (`docker ps -a --filter name=p10-` = 0). Khong dung container stack `auto-at-ui-*`, khong rebuild, khong commit, khong them dependency. Luu y cho phien chinh: control-plane can rebuild de nhan `PAGE_LEVEL_KINDS` moi (contracts duoc cai vao image).

GRAPH_UPDATE
- graph da cap nhat: khong can; khong them/xoa file, khong doi quan he import
- file moi da dua vao graph: khong co
- hgraph check --changed: chi `uncovered-changed`, khong drift
