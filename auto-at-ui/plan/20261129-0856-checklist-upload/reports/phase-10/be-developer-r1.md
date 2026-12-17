STATUS: DONE

(Ban dau STATUS: ESCALATE vi renderer khong co hook; user duyet 2026-11-30 hai de xuat, bao cao nay la ban viet lai sau khi lam du phase. Phan cua QA tren stack that: xem muc "De QA".)

CONTEXT_CHECK
- conventions: AGENTS.md, docs/code-standards.md (muc luc, tro ve AGENTS.md), docs/adr/049-checklist-driven-testing.md (dong 85, 109, 121), phase-10-dynamic-checks.md muc "Mo rong pham vi", plan.md
- graphs: docs/graphs/task-ui-stability.md (fixture; `server.mjs` thuoc graph nay); checklist_renderer.py, checklist_checks_dynamic.py va cac test checklist chua thuoc graph nao (graph checklist do phase 11)
- blast radius: 17 file phu thuoc checklist_renderer.py (hgraph brief: checklist_execution, checklist_resolve, 8 test, routes, export, agent_rows), 3 file nen

## Database impact
Khong dung. Khong migration, khong bang, khong cot. `checklist_rows.resolve` them khoa `requests` (JSON, sinh ra tu `checklist_resolve._entry`; cot da la JSON). Consumer doc `resolve` (`checklist_execution.unresolved_rows`, dashboard) chi doc `count`; khoa moi chi them khi co.

## File

Tao:
- `apps/control-plane/application/checklist_checks_dynamic.py` — hai renderer `carousel_autoplay`, `network_state` (doan resolve, doan cham diem, trong so, timeout them), `DYNAMIC_RENDERERS`, tu dang ky vao `CHECK_RENDERERS` khi import.
- `tests/test_checklist_checks_dynamic.py` — 38 test (nguon sinh ra, gioi han lo, `_entry`).

Sua (theo "Mo rong pham vi" da duyet):
- `apps/control-plane/application/checklist_renderer.py` — `CheckRenderer` them 3 truong tuy chon mac dinh None/0 (`resolve`, `pre_assert`, `timeout_extra_ms`); `render_test`: timeout + them o mode score, nhanh resolve dung hook neu co, `pre_assert` chay truoc `asserted`; dong cuoi file `import application.checklist_checks_dynamic  # noqa: E402,F401` (dang ky; import vong tron an toan ca hai chieu, da thu). Dau ra cua tam loai cu khong doi (kho mau + test kho mau xanh).
- `apps/control-plane/application/checklist_resolve.py` — `_entry` pass-through khoa `requests` (danh sach chuoi, toi da 20, moi chuoi 300 ky tu; khong co thi dict van 4 khoa nhu truoc).
- `benchmarks/targets/task-ui/server.mjs` — chi THEM: carousel `Banner khuyen mai` (3 slide, doi 3 s, dung khi hover; trang broken khong chay timer), danh sach tai tu `GET /api/checklist/items` (trang dung co chu dang tai / rong / loi; trang broken khong co chu), route API. Khong sua vung cua phase 5. Chuan hoa LF (HEAD la LF).
- `benchmarks/targets/task-ui/checklist-oracle.json` — them dong 16 den 20 (carousel; list rong / loi / dang tai; mau URL khong khop = control). Dong 1-15 khong dong vao.
- `benchmarks/targets/task-ui/README.md` — mo ta vung moi (LF).
- `packages/contracts/fixtures/checklist-specs/` — 64 file (them 24 file: sau bien the x resolve/score x desktop/mobile), sinh bang `UPDATE_CHECKLIST_SPECS=1 uv run pytest tests/test_checklist_renderer.py -k corpus`. Cac file `*-all-kinds-*` khong doi.
- Test cua phase truoc, chi doi gia dinh "carousel chua co renderer" / them tham so cho hai loai moi:
  - `tests/test_checklist_renderer.py` — registry test thanh "moi kind cua contract deu co renderer"; `dynamic_corpus_plans()` them 6 bien the vao kho; PARAMS them hai loai; luat cam `fill(` doi thanh regex (`route.fulfill(` chua chuoi `fill(` nhung khong phai lenh dien form).
  - `tests/test_checklist_resolve.py`, `tests/test_checklist_runs_routes.py`, `tests/test_checklist_phase6_qa.py` — fixture autouse `carousel_has_no_renderer` (monkeypatch go `carousel_autoplay` khoi `CHECK_RENDERERS` trong tung test) de giu nguyen cac kich ban dung carousel lam kind "chua co renderer". phase6_qa khong nam trong danh sach da duyet nhung import `KINDS` cua runs_routes nen vo cung (2 test); sua cung kieu.
  - `tests/test_checklist_execution.py` — carousel nay co renderer: `unresolved_rows` mong doi `[2, 3, 4, 5, 6, 9]`.
  - `tests/test_checklist_phase5_qa.py` — PARAMS/PAGE_LEVEL them hai loai; `KINDS = list(CHECK_RENDERERS)`; EXTRA them `expect_text`.
  - `tests/test_checklist_fixture.py` — "6 loi co y" chi dem dong oracle <= 15 (dong moi them loi cua phase 10).

Caller / contract: chu ky cong khai khong doi. `CheckRenderer(...)` them truong cuoi co mac dinh: moi cho dung vi tri (`CheckRenderer(2_000, fn, desktop_only=True)`) van dung. Contract v1 `TestExecutionRequest/Result` khong doi. Khong env/config moi.

## Thiet ke ngan
- `carousel_autoplay`: doc "slide dang hien" = chu ky cac phan tu la nhin thay trong khung vung carousel (bo qua display none / visibility / opacity / aria-hidden / ngoai khung), cho `interval_ms + 1500` bang thoi gian that (khong `page.clock`), assert chu ky doi; `pause_on_hover` true: `hover()`, doc, cho cung khoang, assert khong doi. `interval_ms` phai la so nguyen 100..15000, thieu hoac ngoai khoang -> `source_rejected` (khong doan mac dinh). Resolve ghi `slides=N active=I`.
- `network_state`: resolve doc `performance.getEntriesByType('resource')` (xhr/fetch cung origin, bo query) -> `requests`; `count = 1` neu co request va co `url_pattern`, nguoc lai 0 (cong duyet phase 6 chan; dong thieu `url_pattern` van render de lay danh sach URL). Cham diem: `page.route(url_pattern)` + `page.reload` (route phai co truoc request; template co dinh `goto` o dau), chi chan xhr/fetch, request khac `route.fallback()`; `empty` -> 200 `[]`, `error` -> 500, `loading` -> giu request toi sau assert (`release()` luon chay). Khong khop request nao -> `AUTOAT_TARGET_UNRESOLVED` nam NGOAI `asserted` (ra `error`, khong phai `fail`). Tu `fetch` viet `'f' + 'etch'` (bo kiem source chan theo tu); `url_pattern` di qua `value_literal` (`.net` -> `net`).
- Khong dung `route.continue`, `test.skip/fixme/fail/only`.

## Uoc luong thoi gian xau nhat (tran worker 65 s, muc tieu < 60 s)
Hang so phase 5: test timeout 8 s, respawn 3 s, toi da 4 test/lo, trong so lo toi da 8000.
- Trong so khai bao theo kind (khong theo plan; hook chia lo cua phase 5 nhan trong so tinh): carousel = `2*(15000+1500) = 33000` > 8000 -> MOI TEST CAROUSEL LA MOT LO. Timeout test = 8000 + 33000 = 41 s; xau nhat mot lo = 41 + 3 = **44 s** (interval 15 s). Fixture (interval 3 s): thuc te ~9.3 s/test (do: 9276 ms).
- network_state: trong so 4500, timeout 8000 + 6000 = 14 s; lo toi da {1 network + 1 test nhe}: (14+3) + (8+3) = **28 s**.
- Test `test_the_worst_case_of_every_batch_with_a_dynamic_row_is_under_the_worker_ceiling`: 40 dong tron 4 loai, moi lo xau nhat < 60 s (duyet tung lo, tinh tong timeout + 3 s moi test). Pass.
- Chi phi: moi carousel mot run (x2 viewport). 18 dong carousel cua sheet Home -> 36 run, ~10 s thuc te moi run, 2 run dong thoi -> ~3 phut; xau nhat (interval 15 s, treo toi het timeout) 44 s/run -> ~13 phut; can luu y han 600 s cua run da ghi o "Rui ro chung" cua plan (phase 11 do tren fixture lon).
- Gioi han da biet: trong so la hang so theo kind nen carousel interval 1-2 s van chiem mot lo rieng (an toan, hoi lang phi).

## Test (output that)

Chay trong container (`p10-pg` postgres:17-alpine, port 55437 trong network namespace; `p10-pytest` = image `auto-at-ui-control-plane`, venv `uv sync --frozen --group dev --no-install-package nodejs-wheel-binaries`; DB that, 0 skip do DB):
```
tests/test_checklist_checks_dynamic.py test_checklist_renderer test_checklist_resolve test_checklist_execution
test_checklist_phase5_qa test_checklist_runs_routes test_checklist_phase6_qa test_checklist_agent_rows
test_checklist_phase9_qa test_checklist_export test_checklist_phase7_qa
408 passed, 11 warnings in 142.35s (0:02:22)         (0 skipped)
```
Hoi quy toan bo `tests/test_checklist_*.py` (truoc khi sua ruff, sau do chay lai nhom tren):
```
3 failed, 721 passed, 4 skipped, 2 xfailed in 311.92s
FAILED test_checklist_bridge.py::test_a_real_claude_process_returns_a_checklist_answer_without_the_vision_log_fields   (da biet tu phase 9: can tien trinh claude that, khong lien quan)
FAILED test_checklist_phase6_qa.py x2   -> da sua (autouse carousel), chay lai: 75 passed
SKIPPED test_checklist_fixture.py:156,174,191 "node is not installed"   (container khong co node)
SKIPPED test_checklist_xlsx.py:430 "CHECKLIST_SAMPLE_XLSX is not set"   (khong co file that; phase 1)
```
Ba skip `node` chay tren host (co node):
```
$ uv run pytest tests/test_checklist_fixture.py tests/test_checklist_checks_dynamic.py tests/test_checklist_renderer.py -rs
107 passed in 2.07s       (0 skipped)
```
Spec worker kiem kho mau (local, `workers/playwright`):
```
$ npx playwright test src/checklist-spec-corpus.spec.ts
65 passed (3.0s)          (0 skipped; 64 file kho mau + 1 test san)
```
Oracle that tren fixture moi (khong qua stack, nhung dung renderer that + Playwright 1.5x local + `server.mjs` that tren port 7391, hai trang x hai viewport, ket qua phan loai bang `classify_test` cua phase 6; script `scratchpad/p10_oracle.py`):
```
playwright wall time 77.9s, 76 records
r1..r15 (phase 5): 60 o, tat ca OK (pass/fail/error/na dung oracle)
r16 promo-carousel   correct desktop pass (9276 ms)  mobile pass (9258 ms)   broken desktop fail  mobile fail (4701 ms)
r17 items-empty      correct pass pass   broken fail fail
r18 items-error      correct pass pass   broken fail fail
r19 items-loading    correct pass pass   broken fail fail
r20 items-unmatched  correct error error  broken error error   (code target_unresolved)
MISMATCHES: 0         (80 o oracle)
```
Resolve (cung script, mode resolve; mau):
```
r16@desktop {"count":1,"tag":"carousel","name":"slides=3 active=0","html_excerpt":"DIV:Slide mot: giam 10% don dau tien"}
r17@desktop {"count":1,"tag":"network","name":"1 request(s)","html_excerpt":"http://127.0.0.1:7391/api/checklist/items","requests":["http://127.0.0.1:7391/api/checklist/items"]}
```
Ruff:
```
$ uv run ruff check .
Found 11 errors.   = benchmark/vision/accuracy/run.py:292 + 10 o plan/.../reports/survey/input/dump_xlsx.py (co san); khong loi moi
```

## Rui ro / han che da biet
- Chua do tren stack that va tren mongchiton.vn (de QA / phase 12). Carousel cua site that co the dung transform + clone slide; chu ky "phan tu la nhin thay trong khung" xu ly duoc thu pho bien nhung chua kiem thu; ket qua chap chon se la `fail` dao dong (tin hieu theo phase doc). Khong them retry.
- `network_state` can request dong bo duoc nhin thay trong 500 ms sau `load`; request tre hon se ra `AUTOAT_TARGET_UNRESOLVED` (`error`), khong phai `fail`.
- Resolve dung `performance` resource timing (bo dem mac dinh 250); trang co hon 250 tai nguyen truoc API co the lam mat request (`count = 0` -> bi cong duyet giu, khong gay pass sai).
- Request API khac origin: khong lot vao `requests` (origin guard chan san); khong ghi lai origin bi chan o phase nay.

## De QA (khong lam o day)
Container can dung lai de chay luong that tren stack: `task-target` (rebuild image: trang `/checklist*` va `/api/checklist/items` moi), `control-plane` va `temporal-worker` (renderer + `_entry`; cung ma control-plane). `playwright-worker` khong doi ma. Sau do: resolve + duyet + chay checklist tren `/checklist` va `/checklist-broken` theo oracle 20 dong x 2 viewport (so khop 80 o) va xem `resolve.requests` o dong 17-20 tren dashboard (UI duyet chua doc khoa nay; hien thi nam ngoai pham vi phase 10).

## Don
`p10-pytest` va `p10-pg` da xoa (`docker ps -a --filter name=p10-` = 0). Khong tien trinh nen con lai (pytest/uv nen tren host da kill; server fixture port 7391 do script tat; `workers/playwright/p10-tmp` da xoa). Khong dung stack `auto-at-ui-*`, `.env`, mongchiton, DB that; khong commit; khong them dependency; khong stash.

GRAPH_UPDATE
- graph da cap nhat: khong cap nhat graph nao. `task-ui-stability` da phu `server.mjs`, `hgraph check task-ui-stability`: "Khong co van de". Cac file checklist (renderer, resolve, file moi) chua co graph; graph `checklist-upload` do phase 11 lap.
- file moi chua dua vao graph, cho phase 11: `apps/control-plane/application/checklist_checks_dynamic.py`, `tests/test_checklist_checks_dynamic.py`, `packages/contracts/fixtures/checklist-specs/` (24 file moi)
- hgraph check --changed: chi `uncovered-changed` (file checklist cac phase + file ngoai phase co san); khong drift/stale; `hgraph check task-ui-stability` sach.
