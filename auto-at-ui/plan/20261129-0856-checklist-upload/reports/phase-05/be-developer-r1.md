STATUS: DONE (lượt 1: bước 1 chỉ source, 2, 3 phần Python, 4 phần Python, 5, 7; bước 6 và phần stack của bước 3 chờ lượt sau; có 4 điểm lệch/mở cần leader biết, xem mục 3)

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md` (chỉ mục trỏ về AGENTS.md) đã đọc nguyên văn. Áp dụng: route chỉ gọi use case; renderer là code xác định, không gọi model; `config.py` không đụng (hằng cỡ lô nằm trong renderer vì chờ đo, không đọc env); `uv`; test đi cùng code.
- graphs: `agent-task-draft` (chứa `vision_source_renderer.py`), `task-ui-stability` (fixture). `hgraph impact vision_source_renderer.py`: chỉ import hàm `literal`, file đó không sửa.
- blast radius: `vision_source_renderer.py` có 22 file phụ thuộc (hgraph impact depth 2, đã chạy 383 test của nhóm renderer/agent-task/fixture, xanh); 4 file nền. File sửa có sẵn: `router.py` (+2 dòng), `dependencies/checklists.py` (+provider), `checklist_repository.py` (+6 phương thức), `server.mjs` (+69, chỉ thêm), `task-ui/README.md` (+14).

## 1. Impact inventory
Database: không đụng schema, không migration. Ghi `checklist_rows.resolve` (cột có sẵn), `checklists.state` (`resolved`), `checklists.resolved_plan_hash` (cột có sẵn); tạo `test_cases` (`specification.purpose = "checklist_resolve"`) và `test_runs`/`outbox_events`/`audit_events` qua `CreateRun`. Không có consumer khác đọc `checklist_rows.resolve` ở thời điểm này (phase 6, 8 sẽ đọc). Test dùng DB tạm.

File TẠO:
- `apps/control-plane/application/checklist_renderer.py` (405 dòng): `CHECK_RENDERERS` (tám loại), `value_literal` (thoát từ cấm), `locator_code`, `render_test`, `render_checklist` (chia lô theo khu vực + trọng số, hai chế độ `resolve`/`score`).
- `apps/control-plane/application/checklist_resolve.py` (372): `ChecklistResolves.request/status`, hàm thuần `read_batch`, `row_resolve`.
- `apps/control-plane/api/v1/routes/checklist_resolve.py` (81): `POST`/`GET /api/v1/checklists/{id}/resolve`.
- `docs/adr/049-checklist-driven-testing.md` (118).
- `packages/contracts/fixtures/checklist-specs/` (40 file `.spec.ts`).
- `benchmarks/targets/task-ui/checklist-oracle.json` (15 dòng, 177 dòng file).
- `tests/test_checklist_renderer.py` (43 test), `tests/test_checklist_resolve.py` (31 test), `tests/test_checklist_fixture.py` (8 test).
File SỬA (chỉ thêm):
- `apps/control-plane/api/v1/router.py` (+1 import, +1 `include_router`).
- `apps/control-plane/api/v1/dependencies/checklists.py` (+provider `checklist_resolves`).
- `apps/control-plane/infrastructure/persistence/checklist_repository.py` (+`RunView`, `get_test_case`, `add_test_case`, `run_by_key`, `set_row_resolve`, `mark_resolved`).
- `benchmarks/targets/task-ui/server.mjs` (+69: hai trang, hai route, đoạn chú thích đầu file; trang cũ và neo của `patch_fixture_source` không đổi).
- `benchmarks/targets/task-ui/README.md` (+14), `docs/graphs/task-ui-stability.md` (graph + một mục "Chạm vào đây").
- `plan/.../plan.md`: KHÔNG sửa, vì ba dòng cần có đã nằm sẵn trong bảng quyết định (dòng 106 bỏ `bridge_engine_not_claude`, 107 confidence không áp cho dòng người sửa, 113 nới nghĩa consent DOM ghi ở ADR-049). ADR-049 ghi cả ba.
Không tạo `workers/playwright/src/checklist-spec-corpus.spec.ts` (fe-developer). Không đụng `benchmark/vision/accuracy/run.py`, `offline-result.json`, `.env`. Không `docker compose`, không commit.
Contract: `TestExecutionRequest/Result` v1 không đổi; API thêm hai route (khớp bảng API của plan: POST 202, GET 200; `Idempotency-Key` bắt buộc ở POST).
Caller của hàm đổi chữ ký: không (chỉ thêm). Test phủ sẵn: 392 test checklist + 383 test renderer/fixture sẵn có đều xanh (mục 4).

## 2. Đã làm theo bước
1. Fixture (chỉ source, không build image): `/checklist` (logo `img alt`, menu có hover style, hai link tải có `id` và `target=_blank`, link Fanpage, hai link "Xem thêm" cùng role+tên, `<title>` và meta description, nút "Ưu đãi hôm nay" thêm sau 500 ms) và `/checklist-broken` (cursor `default`, Fanpage thiếu `target`, id `btn-andriod`, thiếu menu Khuyến mãi, menu không có hover style, title khác). Không thêm vào thanh điều hướng. `checklist-oracle.json`: 15 dòng `RowPlan` + lỗi cố ý + mong đợi desktop/mobile cho từng trang (hover × mobile `na`; 2 dòng `control` mong đợi `error`: khớp 2, không thấy).
2. Bảng đăng ký: `text_present`, `viewport_visible`, `link_target_blank`, `cursor_on_hover`, `style_on_hover`, `attribute_literal`, `seo_meta`, `url_slug`; `carousel_autoplay`, `network_state` không có (`kind_not_supported`). Mỗi loại có trọng số ms (1600 đến 3800). Chia lô: nhóm theo `area`, mỗi lô tối đa `MAX_BATCH_TESTS` test và `MAX_BATCH_WEIGHT_MS`; một lô = một spec cho mỗi viewport (hover chỉ có desktop).
3. Kiểm cách thoát (phần Python + một kiểm phụ trên Chromium thật, mục 5): `value_literal` đổi mọi escape hai ký tự sang `\uXXXX` rồi thoát ký tự đầu các từ cấm (`net`, `fetch`, `process`, `Worker`, ..., `import`, `export`). 24 giá trị mẫu (từ cấm, nháy, xuống dòng, tiếng Việt, emoji, `${}`, `</script>`, URL `https://tpl-vn.atlassian.net/x`, 200 ký tự) qua `validate_playwright_test_source` và `json.loads(literal) == gốc`; 201 ký tự bị từ chối `value_too_long`; dòng không dựng được (`literal_id` có ký tự điều khiển, thiếu `params`) nhận `source_rejected` theo `row_no`, các dòng khác trong lô vẫn dựng.
4. Kho spec mẫu: `packages/contracts/fixtures/checklist-specs/` (40 file: mỗi kind × viewport × {resolve, score}, thêm `attribute_literal_by_id`, `escaped`, `all-kinds`). Cập nhật bằng: `UPDATE_CHECKLIST_SPECS=1 uv run pytest tests/test_checklist_renderer.py -k corpus` (không cờ thì test so kho với đầu ra hiện tại và danh sách file). Phân tích cú pháp 40 file bằng `typescript` của worker: 0 lỗi.
5. Use case, provider, route resolve (mục 3 mô tả hành vi).
7. ADR-049 (đủ bốn mục: nới Q2 + rào chắn; consent DOM nới nghĩa + xác nhận từng lần + bỏ `bridge_engine_not_claude` + confidence chỉ áp cho model; bỏ qua triage và báo cáo; verdict chỉ từ run xác định) + chi tiết dựng spec.

## 3. Điểm lệch / mở (quan trọng)
1. **Dữ liệu resolve đi bằng annotation `AUTOAT_RESOLVE`, không bằng `testInfo.attach`.** Lý do: `parseJsonReport` (`execute.ts`, phase 2) bỏ attachment không có `path` (`continue` ở dòng "Inline attachments have no file"), nên attachment `body` không bao giờ tới `runner_metadata.tests`; còn `attach(..., {path})` gây F1 (cả run `errored`). Annotation đi qua `tests[].annotations[].description` không cần sửa worker. Phase 2 đã ghi annotation `description` không bị cắt. Plan/phase ghi "đọc attachment JSON tên `resolve`": cần leader xác nhận cách này (phase 6 đọc `AUTOAT_ASSERTED` cũng bằng annotation nên nhất quán). Phía FE worker spec không bị ảnh hưởng.
2. **Spec resolve không ném `AUTOAT_TARGET_UNRESOLVED` khi count khác 1**; nó chỉ ghi `count`. Plan viết quy tắc ném áp cho cả hai loại spec. Lý do: test ném làm run `failed`, và `RequestFailureTriage` + `RequestRunReport` (gọi model với bằng chứng của run, gồm đoạn HTML) chỉ bị chặn cho run checklist ở phase 6. Spec chấm điểm vẫn ném đúng như plan.
   - Hệ quả còn lại: ngay cả run resolve `passed` cũng tạo một event `RequestRunReport` (`agent.run_report.requested`). Trước phase 6, trên stack bật reporting, mỗi run resolve gửi evidence tới model. Phase 5 lượt sau (chạy resolve trên stack) nên hoặc tắt reporting của tenant thử, hoặc kéo điều kiện bỏ qua của phase 6 (`application/runs.py`) lên trước. Tôi KHÔNG sửa `runs.py` (ngoài phạm vi phase 5).
3. **Acceptance 6 mâu thuẫn với yêu cầu fixture:** "trên `/checklist` mọi ô không `na` ra `pass`" nhưng fixture phải có dòng khớp 2 và dòng không thấy phần tử (`error` trên cả hai trang). Oracle đánh dấu hai dòng đó `"control": true` (`error`/`error` trên cả hai trang); mọi dòng còn lại trên `/checklist` là `pass`/`na`. Đề nghị sửa chữ acceptance 6 thành "mọi ô không `na` của dòng không `control`".
4. **Cỡ lô chưa chốt** (bước 6 lượt sau): hằng `TEST_TIMEOUT_MS=8000`, `MAX_BATCH_TESTS=6`, `MAX_BATCH_WEIGHT_MS=12000` trong renderer có chú thích "STARTING POINT, WAITING FOR MEASUREMENT". Ràng buộc `6 × 8 s = 48 s < 60 s` có test.
Lệch nhỏ khác (không cần quyết định): id test case là `checklist-{checklist_id đủ 36 ký tự}-resolve-{plan_hash[:8]}-{lô}-{viewport}` (không phải `{id8}` và thiếu hash sẽ đụng khoá chính khi sửa dòng; khoá chính `test_cases.id` là toàn cục nên dùng uuid đầy đủ); khoá idempotency `checklist-resolve:{checklist_id}:{plan_hash}:{lô}:{viewport}` (có viewport vì mỗi viewport là một run); `resolve` luôn có dạng theo viewport `{desktop:{...}, mobile:{...}}`, kể cả `kind_not_supported`/`source_rejected` (`{count:null, reason}` ở cả hai viewport) và hover mobile `{count:null, reason:"not_applicable"}` (plan viết `resolve = {count:null, reason}` không theo viewport; phase 6 đọc "`resolve.count` ở viewport" nên theo viewport an toàn hơn); header `Idempotency-Key` bắt buộc nhưng không dùng (khoá theo `plan_hash`, plan giống nhau thì không tạo run trùng dù khoá khác); loại page-level (`seo_meta`, `url_slug`) ghi `count: 1, tag: "page"` sau khi tải trang; dòng non-check bị xoá `resolve` khi chiếu; run resolve tắt trace, video, ảnh (`ArtifactPolicy` toàn false).

## 4. Output test (thật)
Môi trường: PostgreSQL tạm `p5-pg` cổng 55811 (55437 bị Windows loại trừ), plugin ngoài repo `scratchpad/p5-measure/p5db.py` chỉ đổi URL fixture; `CODEX_BRIDGE_ENABLED=false`, `--basetemp=.pytest-artifacts/tmp-p5 -p no:cacheprovider`. Đã `docker stop p5-pg` (container `--rm`), `docker ps -a --filter name=p5-` = 0.

Có DB, phase 5:
```
tests/test_checklist_renderer.py tests/test_checklist_resolve.py tests/test_checklist_fixture.py
82 passed, 4 warnings in 19.00s        (0 skipped)
```
Có DB, toàn bộ nhóm checklist (phase 1 đến 5):
```
392 passed, 2 skipped, 2 xfailed, 8 warnings in 185.45s (0:03:05)
SKIPPED tests\test_checklist_xlsx.py:430: CHECKLIST_SAMPLE_XLSX is not set
SKIPPED tests\test_checklist_bridge.py:346: claude -p is Linux-only
```
Có DB, test sẵn có của fixture `task-ui` và blast radius của `vision_source_renderer` (`test_task_stability`, `test_agent_task_renderer`, `test_qa_p15c_fixes`, `test_agent_task_draft_e2e`, `test_vision_source_renderer`, `test_qa_p11_agent_task_renderer`, `test_qa_p17_typed_flag`, `test_qa_debt_f4_nfc`):
```
383 passed, 1 xfailed, 5 warnings in 109.48s (0:01:49)
```
Không DB (cổng 55437 không tới được), ba file mới:
```
70 passed, 12 skipped in 29.16s     (12 test DB-backed của resolve tự bỏ qua; số bỏ qua khác 0 khi thiếu DB)
```
`uv run ruff check . --output-format concise` (sau khi sửa): `Found 11 errors` = `benchmark\vision\accuracy\run.py:292:101 E501` + 10 lỗi ở `plan/.../survey/input/dump_xlsx.py` (sẵn có; đã loại). File mới của phase 5: 0 lỗi. Không chạy pytest toàn repo (hơn 40 phút trên máy này).
Test thêm sẵn không thuộc yêu cầu: kiểm trên Chromium thật cục bộ (không docker, `workers/playwright/node_modules` có sẵn), script nằm ngoài repo ở scratchpad:
```
oracle_check.py : correct score 28 tests (22.6s), correct resolve 28 tests (16.0s), broken score 28 tests (60.0s), broken resolve 28 tests (28.0s); MISMATCHES: 0
escape_check.py : 3 text (từ cấm, nháy, tiếng Việt, URL .net, ${}, </script>) × 2 viewport × resolve+score: 0 mismatches (count = 1, passed + AUTOAT_ASSERTED)
```
`oracle_check.py` dựng spec từ oracle, chạy trên server fixture thật, rồi so từng ô (pass/fail/error/na và `resolve.count`) với `checklist-oracle.json` bằng đúng luật phase 6. 0 lệch trên cả hai trang. Đây là kiểm cục bộ để chắc oracle và renderer khớp nhau; lượt sau phải lặp lại trên stack (image worker thật, origin guard).

## 5. Kho mẫu và lệnh
- Kho: `D:\Person\CaoHoc\KhoaLuanTotNghiep\agent-at\auto-at-ui\packages\contracts\fixtures\checklist-specs\` (40 file, tên `{resolve|score}-{kind|escaped|all-kinds|attribute_literal_by_id}-{desktop|mobile}.spec.ts`; hover không có mobile).
- Cập nhật: `UPDATE_CHECKLIST_SPECS=1 uv run pytest tests/test_checklist_renderer.py -k corpus`.
- Test kho: Python qua `validate_playwright_test_source` (mọi file), grep `route.continue`, `test.skip`, `test.fixme`, `test.fail`, `test.only`, `click(`, `fill(`, `press(` (0 kết quả), resolve không chứa `AUTOAT_ASSERT`/`expect(`, mỗi score test có `AUTOAT_ASSERTED`.

## 6. Cho lượt sau (phiên chính)
Stack cần rebuild: `task-target` (trang `/checklist*`), `control-plane` (route resolve), `temporal-worker` (cùng mã control-plane), **và `playwright-worker`**: image hiện tại (`auto-at-ui-playwright-worker`, tạo 2026-11-28 19:05) KHÔNG có mã phase 2 (`docker exec ... grep parseJsonReport /worker/src` = 0 kết quả; chạy thử 1 run qua worker trả `tests = null`). Không rebuild worker thì resolve luôn ra `resolve_missing`. Alembic: không có migration mới.
Script đo (ngoài repo): `C:\Users\hen\AppData\Local\Temp\claude\920469b1ee901aec\69186dfd-f28c-4478-b9ba-08f8dec58470\scratchpad\p5-measure\`
- `measure_batches.py` (gọi thẳng `POST /execute` trong container worker bằng `docker exec -i`, không qua control plane; ghi JSON; có `--max-runs`):
  - Fixture (sau khi rebuild): `uv run python <dir>\measure_batches.py --target-url http://task-target:7300/checklist-broken --origin http://task-target:7300 --sizes 4,6,8,12 --repeat 3 --out <dir>\fixture-sizes.json` (loại `typical` và `worst` = mọi test chờ đủ 3 giây vì thiếu phần tử, cả hai viewport; 48 run với `--repeat 3`).
  - mongchiton.vn (tối đa 4 run, đã được đồng ý): `uv run python <dir>\measure_batches.py --target-url https://mongchiton.vn/ --origin https://mongchiton.vn --rows-file <rows.json> --sizes 6 --kinds typical --viewports desktop --max-runs 4 --out <dir>\mongchiton.json`, `<rows.json>` là danh sách `RowPlan` (phiên chính chọn phần tử có thật trên trang: logo, menu, link; không form). Script KHÔNG gọi mongchiton khi chưa có `--rows-file`.
- `oracle_check.py` (cục bộ, đã chạy): `uv run python <dir>\oracle_check.py` (thêm `--base http://127.0.0.1:PORT` để trỏ vào server khác).
- `escape_check.py` (cục bộ, đã chạy).
- Cách chạy test có DB: `PYTHONPATH=<dir> CODEX_BRIDGE_ENABLED=false uv run pytest <file> -p p5db --basetemp=.pytest-artifacts/tmp-p5 -p no:cacheprovider` sau `docker run --rm -d --name p5-pg -e POSTGRES_PASSWORD=vision-fixture-only -p 127.0.0.1:55811:5432 postgres:17-alpine`.
- Kiểm resolve trên stack (fixture): dùng project có `allowed_origins` chứa `http://task-target:7300`; kỳ vọng từ `checklist-oracle.json` (cột `resolve.count`: logo, menu, nút tải = 1; "Xem thêm" = 2; "Phần tử không tồn tại" = 0; nút sau 500 ms = 1). Trước khi chạy: tắt reporting hoặc chấp nhận event báo cáo (mục 3.2).
- Tham khảo thời gian cục bộ (không phải số đo chốt): Chromium cục bộ, 28 test mỗi trang: score đúng 22,6 s, score trang lỗi 60,0 s (mỗi test hỏng chờ tới 3 s + 2 s expect), nên lô toàn dòng "xấu" ở worker cần đo thật; một test hỏng lâu nhất cục bộ chưa vượt `test.setTimeout` 8 s.

## 7. Đề xuất cho prompt (chỉ ghi, không sửa `agents/prompts/checklist_analysis.py`)
Đo phase 3 cho thấy model không chọn `carousel_autoplay`, `network_state`, `attribute_literal`, `seo_meta`. Hai loại cuối nay đã có renderer và oracle, nên nên đo lại phân loại trên một workbook tổng hợp có dòng tiêu đề/mô tả/thuộc tính. Ngữ nghĩa mà renderer đang giả định, nên đưa vào `INSTRUCTIONS` nếu muốn model điền đúng `params`: `seo_meta.meta` là `title` hoặc giá trị `name`/`property` của thẻ meta, `value` so khớp đúng (sau trim); `url_slug.slug` là đoạn phải có trong đường dẫn; `cursor_on_hover.cursor` mặc định `pointer`; `text_present.text` là chuỗi con của chữ phần tử; `attribute_literal` kiểm đúng một thuộc tính; `link_target_blank.href_contains` là chuỗi con của `href`. Hiện oracle gồm `RowPlan` đúng, không phải cặp (hàng nguồn, kế hoạch), nên chưa đủ làm oracle phân loại; phase 5 không đủ dữ liệu để kết luận prompt sai.

## 8. Chưa làm / việc còn lại
- Bước 3 "chạy spec thật trên stack"; bước 6 đo cỡ lô và chốt hằng số; `checklist-spec-corpus.spec.ts` (fe-developer); build image `task-target` (đã tránh theo yêu cầu).
- Chưa kiểm: spec dưới origin guard của worker (`origin-guard.cjs` chặn request ngoài allowlist, link `target=_blank` chỉ đọc `href` nên không điều hướng) và `page.title()`/`evaluate` trong sandbox worker (Chromium cục bộ chạy được).
- `plan.md`/`phase-05` chưa đổi trạng thái (leader).

GRAPH_UPDATE
- graph đã cập nhật: `task-ui-stability` (thêm `tests/test_checklist_fixture.py`, `hgraph sync --apply`, thêm mục "Chạm vào đây" về hai trang và oracle).
- file mới đã đưa vào graph: `tests/test_checklist_fixture.py`. Các file `checklist_renderer.py`, `checklist_resolve.py`, `routes/checklist_resolve.py`, `test_checklist_renderer.py`, `test_checklist_resolve.py`, kho spec mẫu và oracle chưa vào graph nào: graph `checklist-upload` lập ở phase 11 (theo plan). `checklist_renderer.py` import `vision_source_renderer.py` (graph `agent-task-draft`), nhắc khi lập graph.
- `hgraph check`: `✔ Không có vấn đề.` (8 graph, 652 file). `hgraph check --changed`: không exit 0, `File vừa đổi: 106`, chỉ báo `uncovered-changed` cho file checklist (đã biết, chờ phase 11) và file tracked chưa commit sẵn có (`router.py`, `codex_bridge.py`, ...); không có drift hay stale-file.

Dọn dẹp: container `p5-pg` đã dừng (0 container `p5-`); không còn tiến trình `node server.mjs`/playwright; thư mục tạm `workers/playwright/p5-*-tmp` đã xoá; không file nào ngoài repo ngoài scratchpad `p5-measure`.
