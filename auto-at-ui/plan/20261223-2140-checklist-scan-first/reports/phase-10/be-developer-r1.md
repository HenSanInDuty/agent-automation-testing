STATUS: BLOCKED
CONTEXT_CHECK: ok

(BLOCKED vì có hai lỗi sản phẩm tìm thấy khi hợp nhất, cần một vòng sửa riêng; mọi bước 1-6, 9, 10 đã làm xong, bước 7-8 theo lệnh không làm. Tiêu chí 11 "chờ user".)

# Phase 10 (be-developer, vòng 1), 2026-12-25

## BLOCKING (lỗi sản phẩm, không sửa theo phạm vi của tôi)

1. **Outbox bị một sự kiện độc chặn, làm batch lập kế hoạch gọi Claude lặp lại.** `apps/control-plane/agents/shared/evidence.py:54` (`EvidenceBundle.model_validate`, `artifacts` tối đa 100) ném `ValidationError` cho sự kiện `agent.run_report.requested.v1` id `feaf97cb-5594-4cc6-bbea-8eda79ce4dc7` (run `ab63caeb-...`, test `qa-p2-evidence-pass`, 485 artifact, tạo 2026-12-24 19:23 UTC bởi QA phase 02). `PublishOutbox.execute` (`apps/control-plane/application/runs.py:449-485`) chạy mọi sự kiện trong một transaction nên một lỗi hoàn lại cả lượt, kể cả batch `agent.checklist_analysis.requested.v1` đã gọi Claude: kết quả là batch mãi `analyzing` và Claude bị gọi **4 lần** cho một lần lập kế hoạch (vượt trần "ba lần" của lệnh; tôi dừng `job-worker` ngay khi thấy, rồi chạy lại batch bằng đúng đáp án Claude đã có trong spool của cầu, không gọi thêm). Sự kiện này còn nằm đó: `job-worker` vẫn ghi `workflow.outbox.publish_failed` mỗi giây (trạng thái có từ trước lượt build của tôi) và **mọi lần "Plan again" sau này, kể cả lần đo trên `437f7a10`, sẽ kẹt đúng như vậy**. Sửa đề nghị: (a) cắt `artifacts` về 100 trước khi dựng bundle ở `evidence.py:54`/`:80`; (b) bắt lỗi từng sự kiện trong `runs.py:451` thay vì huỷ cả lượt. Tạm thời có lệnh một dòng trong `measure.md` (cần user đồng ý).
2. **Dashboard dựng sai địa chỉ ảnh cắt của dòng: `/api/v1/runs/undefined/artifacts/...` (HTTP 422), ảnh không hiện.** Backend ghi `crop` trong tài liệu "đã tìm" của dòng chỉ gồm `{"artifact_id": ...}`: `apps/control-plane/application/checklist_map.py:425-429` (`_match`: `crop.model_dump()`, mà `Crop` không có `run_id`) và `:314-316`. Dashboard đọc `CropRef = {run_id, artifact_id}` (`apps/dashboard/app/checklist-types.ts:32`, `checklist-api.ts:23` `cropUrl`). API giả `checklist-api-mock.ts` đưa `run_id` vào nên mọi test phase 07-09 qua. Bản đồ `page-map` thì có đủ `run_id` (đúng). Sửa đề nghị: thêm `run_id` (`page_map.run_id`) vào `crop` ở `_match` (truyền `run_id` vào), thêm test với bản đồ thật; hoặc dashboard lấy `run_id` từ `page-map`. Ảnh chứng: `screens/phase10-real-row14-1280.png` (ô ảnh chỉ còn chữ thay thế, 42 request artifact `undefined` đều 422) so với `screens/phase10-patched-row14-1280.png` (harness thêm `run_id` vào JSON thật: 42/42 ảnh 200).

## Đã làm, theo bước

### Bước 1: mốc v6 (trước mọi lệnh build)
`reports/phase-10/before.md`, `before-stored.json`, `before-rerun.json`. Stack lúc đó v6 (`PROMPT_VERSION = "checklist-analysis-v6"` trong cả 3 container Python, alembic head `c7d9e1f3a5b8`). Checklist `ca7b43ce-e3e7-4f45-9625-4b76ba4268fa` (`http://task-target:7300/checklist`, 15 dòng check, `done`, `plan_hash` `e26f2ec397b4...`): chạy lại (POST resolve, POST runs với key mới) 10 run, 24 pass / 4 error / 2 na, giống trạng thái đã lưu từng dòng. Lệch có chủ ý và ghi rõ: không có checklist local nào lập bằng v6 trên `/checklist` (mọi cái là kế hoạch `v1` và dòng đã do người sửa); tôi không tốn lần gọi Claude chỉ để có mốc v6. Worker với tới fixture bằng `http://task-target:7300` (200), nằm trong `allowed_origins` của project "Task UI fixture" (`["http://task-target:7300"]`), fixture trả 200 cho `/scan`.

### Bước 2: ADR
`docs/adr/049-checklist-driven-testing.md`: D22 (quét trước khi lập kế hoạch; phạm vi, bản đồ, mã thành `TargetRef` trước `harden`, dòng đã gắn là đã tìm, tự sang `resolved`, D3 vẫn đúng, giới hạn, đã cắt, bảng đo trên fixture) và D23 (bốn kiểm tra mới; `link_ok` một GET; giá trị API không rời worker; nợ: bộ kiểm nguồn không chặn `page.request`; dòng "chưa đo" cho `437f7a10`). Đối chiếu từng câu về bốn kiểm tra với `checklist_checks_dynamic.py:225-373` và `checklist_renderer.py:250-265`.

### Bước 3: kiểm trước build (output thật trong `reports/phase-10/`)
- `uv run ruff check .`: `All checks passed!`
- `hgraph check`: `hgraph check — 12 graph, 993 file source / ✔ Không có vấn đề.` (exit 0)
- pytest lane 1 (`pytest-lane1.out`, 21 file): `1 failed, 998 passed, 1 skipped, 5 xfailed in 174.53s`. Đỏ duy nhất: `test_checklist_phase10_qa.py::test_qa_dump_sources_for_the_worker_check` `OSError [Errno 22]` khi ghi `.pytest-artifacts/phase-10/sources/r1-resolve-desktop.spec.ts` (lỗi Windows có sẵn, đã ghi từ phase 04/05). Skip: `claude -p is Linux-only`.
- lane 2 (`pytest-lane2.out`, analysis_routes + resolve + telemetry, có Postgres): `164 passed in 298.84s`.
- lane 3 (`pytest-lane3.out`, routes + runs_routes + upload + xlsx): `152 passed, 1 skipped in 111.25s` (skip: `CHECKLIST_SAMPLE_XLSX is not set`).
- `npm test` (dashboard, `npm-test.out`): `tests 362, pass 362, fail 0`.
- worker `npx tsc --noEmit`: exit 0 (`tsc-worker.out`); corpus `checklist-spec-corpus.spec.ts`: `108 passed (3.1s)` (`corpus.out`).

### Bước 4: build và nâng
- Sao lưu: `auto-at-backup/auto_at-before-scan-20261225.dump` (10 751 888 byte, `pg_restore -l` đọc được). Ghi chú: `auto-at-backup/` bị gitignore.
- Build từng image (`build-*.out`, mỗi cái trong 540 giây, lần một): `control-plane`, `job-worker`, `claude-bridge`, `dashboard`. Không build `playwright-worker` (phase không đổi mã worker: git chỉ có spec và mock) và không đổi `task-target`.
- Khởi động: control-plane trước, `alembic upgrade head` (không lỗi) rồi `up -d --wait` toàn stack (mọi container Healthy). Alembic head giờ `a3c5e7f9b1d2`; `checklists.page_map jsonb NULL` có.
- `/healthz` 200; `PROMPT_VERSION = "checklist-analysis-v7"` trong control-plane, job-worker và claude-bridge.

### Bước 5: một lần Claude thật trên fixture
Checklist `e0131e76-d18b-4fd7-b35c-11c69791fcd6` (CSV 16 dòng viết cho `/scan`, đích `http://task-target:7300/scan`; file `.pytest-artifacts/p10/scan-checklist.csv`, upload qua API, project "Task UI fixture"). Hai dòng cố ý về thứ không có trên trang (nút "Thanh toán ngay", "Banner khuyến mãi") và hai dòng khó (nút trùng tên, nút mũi tên không tên).
- Quét: 10,7 giây (run `908ed603`, `started_at` 01:02:07.8 đến `completed_at` 01:02:18.5 UTC), 26 phần tử, 9 request, hai khung, `truncated: false` (`analysis-status.json`).
- Dòng: check 11, làm tay 5. Mọi dòng check đã gắn (`count: 1` ở hai khung), 11 trên 11. Số dòng chưa chắc (dưới 0,6): 0 (thấp nhất 0,65 ở `api_text_match` dòng 14). Dòng bị hạ: 0 (mã Claude trả đều có trong bản đồ). Năm dòng làm tay: nút "Thêm vào giỏ" trùng tên, nút mũi tên không tên, mô tả cửa hàng (đoạn chữ không có vai trò), hai dòng phần tử không có trên trang.
- Checklist tự sang `resolved` với 0 run tìm phần tử (`resolve` rỗng, `plan_hash` `a0b5cd312bce...` = `resolved_plan_hash`).
- Duyệt (người khác tác giả, `reviewer-be`) và chạy: 14 run, `done`. Kết quả (`results-scan-fixture.json`): pass 16, fail 6, manual 10 ô. Khớp fixture: ảnh lỗi (dòng 10), link 404 (dòng 12) và request lỗi (dòng 13, `2 request(s) failed: 404 /scan-assets/missing.png`) `fail` ở cả hai khung; logo, hai link menu, link chân trang, nút đăng ký, ảnh bìa, link chính sách, `api_text_match` tên cửa hàng `pass`.
- Token: bridge báo `input_tokens 9338, output_tokens 1060` cho một lần gọi; nhưng Claude bị gọi 4 lần (xem BLOCKING 1), nên tổng thực tế khoảng 4 lần số đó.
- Kiểm nêu tên trên run quét thật: 89 artifact = 42 ảnh cắt (`scan@...`) + 42 bản trùng (`playwright-N`) + `playwright-output`, `origin-policy`, `artifact-manifest`, `runner-log`; không trace, video, ảnh toàn trang. Số ảnh cắt trong bản đồ: 21 desktop + 21 mobile = 42. `kind` `scan@desktop-...`/`scan@mobile-...` ghép đúng phần tử. Tải một ảnh qua `GET /api/v1/runs/908ed603.../artifacts/5cc26205...` (`artifact-headers.txt`): `200`, `content-type: application/octet-stream`, 1342 byte, đầu file `FF D8 FF E0` (JPEG), **không có** `Content-Disposition`; tenant khác (`X-Tenant-Id: other-tenant`) nhận `404`, không xác thực `401`. Chưa kiểm "người của project khác trong cùng tenant" (header auth local cho `tenant_admin` thấy mọi project của tenant).
- Rò giá trị đánh dấu (`SENTINEL-*`): 0 lần trong `page-map.json`, trạng thái phân tích, dòng, kết quả, đáp án Claude đã lưu, cột `checklists.page_map`, `result`/`request` của run quét, `checklist_analyses.output`.
- So tập khoá JSON thật với `checklist-api-mock.ts` và `checklist-types.ts`: `page-map` (`scanned_at, truncated, viewports, elements, requests`; phần tử `id, kind, role, name, region, within, screens, selectable, crop, preview{cursor,opens_new_tab,href_host,href_path}`; request `id, method, path, status, content_type, kind, screens, fields, body_read`) và `scan` của trạng thái phân tích (`state, scanned_at, elements, requests, viewports, truncated, reason`) **khớp**. Hai lệch: (1) giá trị `kind` của phần tử: thật là `"role"` (cách tìm), mock gán `kind` = tên vai trò (`"link"`); kiểu là `string` nên không vỡ nhưng mock không giống dữ liệu thật; (2) lệch lớn hơn là BLOCKING 2 (khoá `run_id` của `resolve.<khung>.crop` không có ở bản thật). Tôi không sửa mock hay route (một vòng riêng).

### Bước 6: hồi quy checklist cũ (tiêu chí 8)
Trên stack v7, checklist `ca7b43ce` (không có bản đồ): `plan_hash` và `resolved_plan_hash` bằng mốc (`e26f2ec397b4...`); trạng thái `done` không đổi; đọc dòng cho `rows` giống mốc từng dòng; `POST /resolve` (202) + `POST /runs` (202, key mới) tạo 10 run mới (40 run tất cả cho checklist này), `24 pass / 4 error / 2 na`, từng dòng giống `before.md` (`after-stored.json`, `after-rerun.json`, so với `before-rerun.json`: `rows` bằng nhau). `GET /page-map` của checklist cũ: 404 (đúng thiết kế). Mục chưa test được bên dưới: đường `<img>` qua dashboard thật.

### Bước 7, 8: không làm (theo lệnh)
Không request nào tới mongchiton.vn, không lập kế hoạch lại `437f7a10`, không mở trang checklist trên `localhost:3000`. `measure.md` ghi tiêu chí 11 là "chờ user", kèm: việc phải xử lý sự kiện độc trước (BLOCKING 1), đồng ý cần hỏi, lệnh sao lưu dòng, lệnh POST analysis với `Idempotency-Key` và `accept_text_transfer`, cách lấy và bảng các số cần ghi (số dòng check, số đã tìm, số dưới 0,6, số bị hạ, ba giới hạn, thời gian quét, trạng thái cuối).

### Bước 9, 10
- ADR có D22, D23 và bảng đo fixture; ô đo 437f7a10 ghi "chưa đo".
- Màn hình (qua harness cổng 3108, API chết, mọi request khác bị chặn; ảnh cắt đọc bằng GET từ API local): `screens/phase10-real-{first,row14,results}-{1280,390}.png` (dữ liệu thật, ảnh lỗi do BLOCKING 2) và `screens/phase10-patched-*.png` (thêm `run_id` vào JSON thật, ảnh hiện). `scrollWidth - innerWidth = 0` ở 1280 và 390. Script: `reports/phase-10/harness/` (`screens.spec.ts`, `pw-harness.config.cjs`; `PHASE10_PATCHED=1` cho bản vá).
- `plan.md`: dòng phase 10 ghi `in_progress` (chờ QA, tiêu chí 11 chờ user, lỗi sản phẩm cần vòng sửa).
- Graph: `hgraph sync checklist-upload --apply` và `checklist-dashboard --apply` đã chạy (in "file không còn dính graph này (106)/(2)" nhưng `hgraph which` vẫn cho các file đó thuộc graph; `docs/graphs/*.md` đổi khá nhiều dòng do sync). `hgraph check`: exit 0.

## Tiêu chí xong của phase (bảng)
| Tiêu chí | Kết quả |
|---|---|
| Bốn image build lại; `/healthz` 200; ba container báo v7; cột `page_map`; file sao lưu | Đạt (bước 4) |
| Một lần Claude thật trên fixture có số liệu; checklist chạy khớp fixture | Đạt, nhưng Claude bị gọi 4 lần (BLOCKING 1) |
| Tiêu chí 8 | Đạt (bước 6) |
| Run quét thật: artifact chỉ ảnh cắt; một ảnh tải được qua route; tập khoá khớp | Đạt, kèm hai lệch (kind của mock; BLOCKING 2) |
| QA: bảng 11 tiêu chí | Chưa (là việc của QA); tiêu chí 11 "chờ user" |
| ADR có D22, D23 và bảng đo hoặc "chưa đo" | Đạt |
| `hgraph check` exit 0; ruff sạch; test bước 3 qua | Đạt (một đỏ Windows có sẵn, xem bước 3) |
| Không tiến trình nào còn chạy; stack bình thường | Đạt trừ `job-worker` còn log `publish_failed` mỗi giây vì sự kiện độc (có từ trước) |

## Đã kiểm
- Đối chiếu ba container Python cùng phiên bản prompt v7 và migration thật chạy trên database local có bản sao lưu.
- Cả vòng quét, lập kế hoạch bằng Claude thật, tự `resolved`, duyệt, chạy, kết quả khớp fixture; ảnh cắt tải qua route đúng loại; không rò giá trị đánh dấu.
- Mọi bộ test ở bước 3.

## Chưa test được
- Ảnh cắt hiện trong trình duyệt qua dashboard thật (`localhost:3000`): bị cấm; chỉ xem qua harness. Route trả `application/octet-stream`; chưa biết trình duyệt thật hiển thị `<img>` từ loại này (không có `nosniff`, nhiều khả năng hiển thị; phase 04 đã ghi).
- Người của project khác trong cùng tenant nhận 404 (chỉ kiểm tenant khác).
- Mọi thứ trên mongchiton.vn (tiêu chí 11).
- Một hồi quy v6 thật (kế hoạch lập bằng v6): dùng checklist kế hoạch v1 thay thế.
- `Plan again` sau khi sự kiện độc được dọn.

## Việc tôi đã làm ngoài kế hoạch (nêu rõ)
Để thoát khỏi BLOCKING 1 mà không sửa tay dữ liệu và không gọi Claude thêm, tôi chạy bên trong container control-plane một script ngoài repo (`.pytest-artifacts/p10/repro3.py`, đã xoá khỏi container) gọi đúng `ChecklistAnalysisEventProcessor.execute` của sản phẩm với đáp án Claude đã lưu ở `reports/phase-10/claude-response-attempt4.json` rồi `mark_published` và commit: mã sản phẩm chạy như worker, chỉ khác là bỏ qua sự kiện độc. Không UPDATE/DELETE tay trên bảng nào. Tôi dừng `job-worker` một lúc (để ngừng gọi Claude) và khởi động lại sau đó (cần cho dispatch run).

## Tệp
Trong `reports/phase-10/`: `before.md`, `before-stored.json`, `before-rerun.json`, `after-stored.json`, `after-rerun.json`, `measure.md`, `page-map.json`, `analysis-status.json`, `rows.json`, `checklist.json`, `results-scan-fixture.json`, `resolve-status.json`, `claude-response-attempt4.json`, `artifact-headers.txt`, `crop-sample.bin`, `pytest-lane{1,2,3}.out`, `npm-test.out`, `tsc-worker.out`, `corpus.out`, `build-*.out`, `up-*.out`, `hgraph-*.out`, `screens-run*.out`, `harness/`. Sửa: `docs/adr/049-checklist-driven-testing.md`, `docs/graphs/{checklist-upload,checklist-dashboard,README}.md` (sync), `plan.md`. Ảnh: `screens/phase10-*.png`. Ngoài repo-tracked: `auto-at-backup/auto_at-before-scan-20261225.dump`; `.pytest-artifacts/p10/`.

## GRAPH_UPDATE
- graph đã cập nhật: `checklist-upload`, `checklist-dashboard` (`hgraph sync --apply`)
- file mới đã đưa vào graph: không tạo file sản phẩm mới
- `hgraph check`: `hgraph check — 12 graph, 995 file source / ✔ Không có vấn đề.` (exit 0). `hgraph check --changed`: exit 1, chỉ `uncovered-changed` (dương tính giả đã biết cho file đã theo dõi nhưng chưa commit, theo `plan.md`).

## CONTEXT_CHECK
- conventions: `AGENTS.md`, `plan.md`, `phase-10-hop-nhat-va-do.md`, ADR-049 (D20/D21), ghi nhớ dự án (stack bốn file, `--profile claude`)
- graphs: `checklist-upload`, `checklist-dashboard` (đọc qua `hgraph which`/`sync`)
- blast radius: không sửa code sản phẩm

## NEEDS_PERMISSION (tuỳ chọn, để mở khoá lần đo)
- lệnh: `docker exec auto-at-ui-postgres-1 psql -U auto_at -d auto_at -c "UPDATE outbox_events SET published_at = now() WHERE id = 'feaf97cb-5594-4cc6-bbea-8eda79ce4dc7' AND published_at IS NULL"`
- vì sao cần: nếu chưa có vòng sửa `evidence.py`, mọi batch lập kế hoạch sau này kẹt (BLOCKING 1)
- mở khoá việc gì: bước 8 của phase (do user quyết) và mọi "Plan again"
- đã làm tới đâu: chưa chạy; tôi không tự sửa tay bảng
