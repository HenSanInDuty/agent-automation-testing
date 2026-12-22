STATUS: DONE

CONTEXT_CHECK
- conventions: docs/code-standards.md (chi la muc luc) + AGENTS.md "Code organization rules" (doc nguyen van; hanh vi doi kem test; khong co luat UI/dashboard rieng nen bam pattern vision-session-detail.tsx, agent-ui.tsx, checklists/[id]/page.tsx:313-320)
- graphs: vision-dashboard (doc nguyen van, muc "Cham vao day thi phai kiem tra them"); related vision-exploration (chi doc, route /logs o phase 3)
- blast radius: hgraph brief vision-session-detail.tsx = 2 file phu thuoc (vision-dashboard.tsx, generation-dashboard.tsx), 24 file nen
CONTEXT_CHECK: ok

## Pham vi da dung (chi trong "File lien quan")
- Tao: apps/dashboard/app/components/log-panel.tsx
- Sua: apps/dashboard/app/components/vision-session-detail.tsx, workers/playwright/src/vision-dashboard.spec.ts, benchmark/vision/codex/manifest.json, docs/graphs/vision-dashboard.md (hgraph add + sync + 1 bullet tay)
- Cay bau: truoc khi sua da doc `git diff` cua 3 file. vision-session-detail.tsx va vision-dashboard.spec.ts sach (khong diff). manifest.json chi co 1 dong ports.py do phase 3 restamp; toi giu nguyen va chi doi dong spec.
- Khong dung: backend, docker, localhost:1000, log-model.ts, vision-progress-timeline*, vision-dashboard.tsx, api-client.ts, dependency.

## Impact inventory
- Man hinh/route: /agent?vision=<id>, trong Disclosure "Technical details" cua phien v4. Phien khong phai v4: khong co tab, khong co link.
- Component: log-panel.tsx moi (panel Log); vision-session-detail.tsx boc Tabs (Progress mac dinh, Log) + link "View session log".
- State & data: state cuc bo cua LogPanel (view, busy, lastLoad, serverMin, level/service/query, copy, documentVisible); khong store/query key chung. Du lieu: LogPage/LogLine (generation-types.ts) qua getVisionLog (phase 4).
- Contract BE: GET /api/v1/vision/explorations/{id}/logs?limit=1000[&after=<timestamp dong cuoi>][&min_level=warn]; loi 404/401/403 (khong quyen), 503/504 voi detail.code, 422.
- Design token: Notice, StatusBadge (tone), Disclosure, CodeBlock, Hint, Button, Input, NativeSelect, Skeleton co san; khong mau cung (viền trai: border-l-destructive/warning/info/border).
- Trang thai: loading (Skeleton + "Loading log lines…"), rong x3 (+ "filtered"), 503/504/mang (Notice do + Retry), khong quyen, bi cat bot, lam moi that bai, dong dai/tran (overflow-wrap:anywhere).
- Responsive: <640px (sm) hai tang (gio | level | service, roi event, roi message); >=640px mot hang 5 cot.
- A11y: tablist/tab/tabpanel + phim mui ten tu Radix; vung cuon `role=region` `tabIndex=0` co ten; `role="status"` chi cho dong dem (kem "Copied"/"Copy failed"); khong aria-live tren danh sach; nhan level co chu (Info/Warn/Error/Debug).

## Quyet dinh (can leader/QA biet)
1. **Tab Progress `forceMount` + `data-[state=inactive]:hidden`** (vision-session-detail.tsx, TabsContent progress). Test Playwright: timeline van doi noi dung khi dung o tab Log, va man hinh van sang "stopped" theo su kien terminal.
2. **`detailsOpen`**: lay tu su kien `toggle` cua Disclosure "Technical details" (`ref` + `onToggle`); link "View session log" dat `open = true` + chon tab Log; `id="vision-log-<id>"` tren Disclosure de hash cuon toi do. Technical details dong thi `refreshPlan` tra null (0 request, ke ca lan tai dau).
3. **`finishedAt`**: `VisualExploration` khong co `updated_at`/`finished_at`, nen cha (vision-session-detail.tsx) ghi `endedAt = Date.now()` luc `live` doi tu true sang false (phien dang chay khi mo trang). Phien da xong luc mo trang: `finishedAt = null` => dung 1 lan tai (lan dau), KHONG co luot cuoi (dung ngu nghia "finishedAt khong doc duoc thi khong co luot cuoi" cua phase 4). He qua: phien vua xong truoc khi mo tab ma log chua kip toi store co the thieu vai dong cuoi cho toi khi nguoi dung mo lai tab; `emptyReason` cung khong goi la "arriving" cho phien do (ra "none stored" neu rong).
4. **Timer no som**: `load(Math.max(Date.now(), due))` => `lastLoad >= due`, khong sinh luot thua (test "one last load about 8 s after the session ends, then no more").
5. **Loc level**: select (All levels / Warnings and errors / Errors only) loc o CLIENT. Server `min_level=warn` chi dung sau nut "Warnings and errors only" (bat buoc, vi trang bi cat bot khong the loc o client); khi do `loadedAny = lines.length > 0 || serverMin !== null` nen danh sach rong ra "filtered" ("No log line matches the current filters.") chu khong phai "arriving"/"none stored". Co nut "Load all levels" (reset, tai lai khong min_level) va "Clear filters" cung reset server filter. `expired` van thang (retention_exceeded).
6. **limit = 1000** gui tren moi request (de chu "Showing the latest N lines" dung voi so dong that). `after` = timestamp dong cuoi; khu trung bang mergeLines (tran 5000).
7. **Moi luot tuan tu**: `busy` chan lap; khi phan hoi tre hon 15 s thi luot ke tiep bat dau ngay sau khi phan hoi toi (hai lan BAT DAU van cach nhau >= 15 s). `AbortController` huy khi doi serverMin/unmount; loi 404/401/403 xoa dong dang co va DUNG tu dong tai (halted); loi `retry:false` khac cung dung; loi `retry:true` tiep tuc hen sau 15 s khi phien con chay (giu dong cu + canh bao).
8. **Khong dung `Section`** (ke hoach goi y): panel nam trong Disclosure card, Section them mot khung card long nhau. Dung div + cac phan tu con (Notice/Hint/...). **Khong dung ScrollArea** (can vung cuon la phan tu native `tabIndex=0`).
9. Tu cuon: danh sach cuon xuong dong moi nhat khi dang o day (dung `stick` ref), khong giat khi nguoi dung cuon len doc.
10. Khong tach ham thuan moi (gio hien thi `timeText` nam trong log-panel.tsx, ~5 dong); log-model.ts khong sua nen khong co unit test moi; hanh vi duoc Playwright phu.

## Ladder (da tim de tai dung)
- Tabs: components/ui/tabs.tsx; mau dung generation-dashboard.tsx:173-182 va runs/[id]/page.tsx:122-127. TabsContent forceMount: radix-ui 1.8.1 co (doc tren ban cai).
- Vong lam moi: checklists/[id]/page.tsx:313-320 (setInterval + visibilityState, khong co listener visibilitychange); LogPanel dung setTimeout theo refreshPlan va tu them listener `visibilitychange` (dan trong cleanup). Khong hook chung.
- Notice/Disclosure/CodeBlock/Hint/Code: agent-ui.tsx (Notice :47, Disclosure :28, CodeBlock :58, Hint :64). StatusBadge co `tone` override: status-badge.tsx:16. NativeSelect: components/ui/native-select.tsx; Input: components/ui/input.tsx; Skeleton: components/ui/skeleton.tsx.
- Copy: mau navigator.clipboard.writeText o app/admin/page.tsx:104 va checklists/[id]/page.tsx:466 (co try/catch); LogPanel dung `try/catch` + trang thai "Copied"/"Copy failed" trong dong role=status thay vi toast.
- Loc/gop/ke hoach/loi: log-model.ts (phase 4). Khong tao hook/lib moi; khong dependency moi.
- Date.now() trong handler/effect, khong trong render (eslint sach).

## Playwright
Baseline truoc khi sua (cung lenh, `--grep-invert "QA phase 15"`): `85 passed (3.8m)`, 0 fail. Ba case "QA phase 15" bi loai vi chung ghi de cac PNG da commit/bẩn trong plan/20261125-.../qa/phase-15 (khong phai pham vi phase nay).
Sau khi sua (cung lenh): `103 passed (5.3m)`, 0 fail (+18 case moi "Log tab: ...").
Lenh: tu `workers/playwright`, `node node_modules/@playwright/test/cli.js test --config qa-vision-dashboard.config.cjs --grep-invert "QA phase 15"` (`npx.cmd` that bai vi duong dan "C:\Program Files" co dau cach trong shell nay; cung config/harness). Dev server do Playwright mo (cong 3108) tu dong tat; kiem `netstat` sau do: khong con LISTEN 3108.
Case moi (18): Progress mac dinh + mui ten + legacy khong co tab/link; 0 request khi chua mo tab (ke ca Technical details mo) + limit=1000 khong after/min_level; nhip 15 s bang page.clock (5 request kem lan mo, khong som hon, `after` = dong cuoi); an tab (visibilitychange) 0 request + bu khi quay lai + roi tab thi dung + mo lai tai moi; dong Technical details thi tam dung; loading + khong chong luot (phan hoi tre); luot cuoi ~8 s sau khi phien xong roi dung; loc level/service/search/Clear filters/Fields; rong x3 (arriving, none stored, expired); 503 + Retry (phien khong anh huong); mat quyen xoa dong + dung tai; lam moi that bai giu dong cu + canh bao roi tu het; truncated + "Warnings and errors only" (min_level=warn, khong after) + "Load all levels"; Copy NDJSON (gia clipboard); link "View session log"; timeline doi noi dung khi dung o tab Log + phien dung hien "stopped".
Trong qua trinh: 4 case do ban dau do toi (bo chon `getByText("Correlation:")` 2 phan tu, `getByRole("tab")` dem them tab trang, "Warn" la CSS capitalize nen textContent la "warn", case chay lai o clock dong can `runFor(100)` cho timer 0 ms); da sua test, khong doi code.

## Ket qua lenh (output that)
- `npm test` (apps/dashboard): `tests 287 / suites 0 / pass 287 / fail 0 / cancelled 0 / skipped 0` (bang baseline 287; phase nay khong them unit test vi khong co ham thuan moi), exit 0.
- `npx tsc --noEmit`: exit 0, khong in gi. `npx eslint .`: exit 0, khong in gi.
- Restamp manifest: `restamp.py` (scratchpad) bam bang `read_text(encoding="utf-8").encode()` giong test; chi 1 nguon lech: `workers/playwright/src/vision-dashboard.spec.ts` 14a19d15...6175716 -> c3758e08ab0d56548318a1f0ffe63ff8a489e34b2d5f45a76831e0455d64ee78. Giu nguyen byte (CRLF/LF) cua file.
- `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/p5-bench-r1 -p no:cacheprovider tests/test_codex_bridge_benchmark.py -rs`: `7 passed, 3 skipped in 0.56s`. **skipped = 3, khong phai 0**: ca ba la `skipif(not Path("/offline-evaluation").is_file())` ("run in offline harness image", test_codex_bridge_benchmark.py:59 va :145), chi chay trong container harness, khong lien quan Postgres hay thay doi cua phase nay. `test_offline_manifest_provenance_and_explicit_live_boundary` PASSED. Phien chinh can xem co chap nhan ngoai le nay cho AC 9 khong.
- Anh thu: plan/20261217-1839-log-tab/qa/phase-05/dev/ (14 anh: sang/toi x 400/768/1280, lines/503, + empty 400). Toi da XEM: light-400-lines, dark-1280-lines, dark-400-503 (bo cuc hai tang o 400 px dung, khong tran ngang, viền trai theo level, Fields mo, Notice truncated, Notice 503 + Retry). Cac anh con lai chi chup, chua xem tung cai. Test chup anh la mot test TMP da go khoi spec (khong nam trong bang giao).
- CHUA lam (de phien chinh o buoc 6): do contrast bang computed style, 5 loai phien tren stack that, dem request 60 s tren dashboard that, tat clickhouse that, kiem tra ban phim ngoai test (Playwright chi kiem mui ten + tabindex).

## Rui ro / luu y
- `vision-stop-reasons.spec.ts` (untracked, khong phai cua toi) van trong graph vision-dashboard; `hgraph sync` bao "khong con dinh graph nay" nhung entry van con va `hgraph check` sach. Khong dong vao.
- `hgraph sync --apply` ghi lai tai docs/graphs/README.md/vision-agent-loop.md/vision-exploration.md (da bẩn tu truoc, tu sinh).
- Chu "Refreshes every 15 seconds while the session runs..." chi hien khi `live`; phien xong khong hien.
- `emptyReason` voi `now` = thoi diem lan tai gan nhat hoan tat (khong goi Date.now trong render).

GRAPH_UPDATE
- graph da cap nhat: vision-dashboard (hgraph add + sync --apply, tong 46 file; them 1 bullet tay "Tab Log cua phien" trong muc "Cham vao day thi phai kiem tra them")
- file moi da dua vao graph: apps/dashboard/app/components/log-panel.tsx
- hgraph check (khong pipe, khong --changed): "hgraph check — 11 graph, 765 file source / ✔ Không có vấn đề." exit 0
