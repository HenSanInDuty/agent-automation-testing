STATUS: BLOCKED (resolve và chuỗi thoát đạt trên stack; hằng cỡ lô đã đổi trong source nhưng control-plane đang chạy vẫn là bản cũ: cần rebuild; cỡ lô chưa kiểm được trên mongchiton vì 4 run đã dùng hết và cả 4 bị kill ở 65 giây)

NEEDS_PERMISSION
- lệnh: `docker compose build control-plane temporal-worker` rồi `docker compose up -d control-plane temporal-worker` (theo cách phiên chính đã dùng lần trước, có các file compose/overlay của stack)
- vì sao cần: `TEST_TIMEOUT_MS`/`MAX_BATCH_TESTS`/`MAX_BATCH_WEIGHT_MS` và cách chờ `load` ở `checklist_renderer.py` đã đổi; image đang chạy còn N=6 và `waitUntil: 'load'`.
- mở khoá việc gì: chạy lại `stack_resolve.py` với cỡ lô mới (số run sẽ đổi, kết quả count phải giữ nguyên), và phase 6.
- đã làm tới đâu: mọi kiểm Python/worker xanh với mã mới (mục 5); stack kiểm được bằng mã cũ (mục 3).

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md` (đã đọc ở r1).
- graphs: không file mới; `hgraph check` sạch.
- blast radius: sửa một file nguồn (`checklist_renderer.py`) + 2 test + kho mẫu; không đổi chữ ký công khai.

## 1. Chuỗi thoát chạy thật qua stack (bước 3)
`scratchpad/p5-measure/stack_escape.py`: thêm todo vào fixture (`POST /todos/add`) có chữ `net fetch process Worker "q" \ Việt https://tpl-vn.atlassian.net/x`, dựng spec resolve + chấm điểm với `target = button "Xoá <chữ đó>"`, chạy trong `auto-at-ui-playwright-worker-1` (`POST /execute`), rồi `POST /__reset`.
Kết quả: 8/8 OK (resolve count = 1 ở 2 viewport; score `passed` + `AUTOAT_ASSERTED` ở 2 viewport), `blocked_external_origins = []`. Chuỗi sau thoát vẫn khớp đúng phần tử. 0 lệch.

## 2. Đo cỡ lô (bước 6)
Script `measure_batches.py` gọi thẳng `POST /execute` của worker (đã rebuild, có `tests[]`), không qua control plane. Số trong `scratchpad/p5-measure/*.json`.

Fixture (`/checklist-broken`, mỗi ô một run; "typical" = dòng oracle thường; "worst" = mọi test chờ đủ 3 giây vì thiếu phần tử hoặc hover):
| Số test | typical desktop / mobile | worst desktop / mobile | test dài nhất |
| --- | --- | --- | --- |
| 4 | 18,3 s / 11,0 s | 17,5 s / 17,6 s | 4,4 s |
| 6 | 19,5 s / 19,6 s | 24,4 s / 24,9 s | 6,1 s |
| 8 | 25,8 s / 24,3 s | 32,2 s / 32,4 s | 6,1 s |
| 12 | 31,4 s / 28,5 s | 47,3 s / 47,4 s | 6,1 s |
Mọi run trả đủ `tests[]` (status `failed` vì trang lỗi có dòng fail thật). Worst ≈ 3,9 s mỗi test.

Probe "mọi test chạm `test.setTimeout`" (`timeout_probe.py`, spec cố ý treo 60 s trên fixture, T = 8 s): 3 test 33,6 s; 5 test 54,6 s; 6 test 64,9 s; mỗi test timeout tốn khoảng 10,8 s (T + ~2,8 s vì Playwright dựng lại tiến trình worker). Công thức trường hợp xấu nhất: `N × (T + 3 s)`.

mongchiton.vn, 4 run chỉ đọc (đã dùng hết 4/4; đồng ý trong `plan.md`), `https://mongchiton.vn/`, `allowed_origins = [https://mongchiton.vn]`, spec chỉ `hover` (không click/fill/press; kiểm bằng kho mẫu), dòng mẫu là link menu có nhãn công khai lấy từ `oracle-mongchiton-1280-v2.json`:
| Run | Nội dung | Wall | Kết quả |
| --- | --- | --- | --- |
| 1 | 8 test typical desktop | 65,1 s | bị kill, HTTP 422, không có `tests`, không có `blocked_external_origins` |
| 2 | 8 test typical mobile | 65,2 s | bị kill (`errored`) |
| 3 | 8 test, phần tử thiếu, desktop | 65,2 s | bị kill |
| 4 | 6 test typical desktop | 66,1 s | bị kill |
`blocked_external_origins` của từng run: không ghi được (lô bị kill thì không có `results.json` lẫn `runner_metadata`); không có run nào tới host ngoài allowlist qua spec (spec không bấm link). Phát hiện: trên mongchiton mọi test đều chạm timeout 8 s (hợp với probe: 6 × 10,8 s = 65 s), tức trang không xong `load` trong 8 s từ mạng này (nguyên nhân chưa rõ; không có run nào để điều tra tiếp). Lô cỡ 6 đã ở mép bị kill khi mọi test timeout.

Giá trị chốt (đã sửa trong `checklist_renderer.py` kèm chú thích số đo):
- `TEST_TIMEOUT_MS = 8000` (test dài nhất đo được 6,1 s; 7 s sẽ sát).
- `MAX_BATCH_TESTS = 5`: trường hợp xấu nhất `5 × (8 + 3) = 55 s`, đo thật 54,6 s với mọi test timeout; dưới 60 s và dưới trần worker 65 s. (Cỡ 6 trước đây đo 64,9 s.)
- `MAX_BATCH_WEIGHT_MS = 10000` (năm test trọng số trung bình ~2 s; test hover nặng hơn làm lô ít test hơn).
- Hằng mới `RESPAWN_MS = 3000` (dùng trong test ràng buộc `N × (T + RESPAWN) < 60 s`) và `LOAD_WAIT_MS = 3000`.
- Đổi cách chờ trang: `goto(..., {waitUntil: 'domcontentloaded'})` rồi `waitForLoadState('load', {timeout: 3000}).catch(() => undefined)`, thay cho chờ `load` không giới hạn (nó ăn hết 8 s của test trên trang tải chậm như mongchiton). Hành vi vẫn chờ `load`, nhưng chỉ tối đa 3 giây. CHƯA kiểm trên mongchiton (hết run); kiểm trên fixture bằng `oracle_check.py` (0 lệch) và stack (mã cũ) chưa chạy bản mới. Phase 12 (đã có đồng ý riêng) nên chạy lô cỡ 5 đầu tiên trước khi chạy cả sheet; nếu vẫn bị kill thì giảm `TEST_TIMEOUT_MS`.
Kho mẫu đã sinh lại bằng cờ (`UPDATE_CHECKLIST_SPECS=1 uv run pytest tests/test_checklist_renderer.py -k corpus`; 40 file, dòng `goto`/`waitForLoadState` đổi).

## 3. Resolve trên stack (fixture `/checklist`) — mã control-plane cũ (N=6, goto load)
`stack_resolve.py`: tải workbook tổng hợp 15 dòng (chữ chung chung), phân tích bằng model (completed), thay mọi plan bằng `RowPlan` của oracle qua `PUT /rows`, `POST resolve` hai lần, poll, so với oracle.
- Project: `Task UI fixture` `377156b4-b507-4b19-b8c1-2e51f0bfbbc2` (allowlist có sẵn `http://task-target:7300`; không tạo hay sửa policy nào). Checklist: `b8add842-1960-496a-abc0-b5fbd0153584`. `plan_hash` `e26f2ec397b4db89fb4bdb409ee790c6eca693073ee380034f4286e0dcad3691`.
- 9 run (9 lô × viewport), ids: `1750bea5-588a-4724-b6e0-6e57b12879e0`, `0869b569-7324-48ab-9b06-576676366b80`, `6fa80325-aaac-4f0a-b77f-75594114872b`, `aa64e181-a369-4d5d-bc39-a8f220766db5`, `905a4a73-bbc9-43df-b644-233e3d0518e2`, `1133a7d3-f3d0-41cb-9707-d1ca05d9f6c6`, `e8eae921-3cb8-4e81-a306-d29e27a6301c`, `b2cd65f4-a458-47ff-b372-811f43153dc5`, `7ad37a71-36f5-4be9-8f6c-7c2622da1baf`; tất cả `passed`; resolve xong sau 56 s, checklist `resolved`.
- `count`: logo, menu, nút tải = 1; "Xem thêm" = 2; "Phần tử không tồn tại" = 0; nút sau 500 ms = 1 (desktop và mobile); hover mobile `not_applicable`. **0 lệch / 28 ô.**
- `POST resolve` hai lần cùng `plan_hash`: cùng 9 `run_ids`; DB: 9 run, 9 khoá idempotency khác nhau, 9 test case `purpose = checklist_resolve`.
- DB (psql chỉ đọc, `docker exec -i auto-at-ui-postgres-1 psql -U auto_at -d auto_at`): `checklist_results` của checklist = 0; số outbox có `idempotency_key` `triage:<run>:v1` hoặc `run-report:<run>:v1` của 9 run = 0 (đối chứng: 73 `run-report:%` của các run cũ); outbox của 9 run chỉ là 9 event `test.run.requested`.
Checklist khác tạo lúc này: không. Run khác: 4 run mongchiton và các run đo fixture đều gọi thẳng worker (không có bản ghi DB); đo fixture dùng `run_id` ngẫu nhiên, artifact của chúng ghi vào volume `/artifacts` của worker (policy tắt hết ảnh/trace/video nên chỉ vài file nhỏ).
Fixture todo thêm cho kiểm chuỗi thoát đã được `POST /__reset` lại.

## 4. Thay đổi mã/test lượt này
- `apps/control-plane/application/checklist_renderer.py`: hằng và chú thích cỡ lô, `RESPAWN_MS`, `LOAD_WAIT_MS`; `goto` dùng `domcontentloaded` + chờ `load` có hạn.
- `packages/contracts/fixtures/checklist-specs/` (40 file, sinh lại bằng cờ).
- `tests/test_checklist_renderer.py` (ràng buộc `N × (T + RESPAWN) < 60 s`), `tests/test_checklist_resolve.py` (chú thích 5/5/4).
Không sửa `.env`, không compose, không commit.

## 5. Kết quả kiểm với mã mới (output thật)
```
(có DB p5-pg, đã dừng) tests/test_checklist_renderer.py test_checklist_resolve.py test_checklist_fixture.py test_run_use_cases.py
97 passed, 4 warnings in 19.83s
(không DB) renderer + fixture: 51 passed
worker (local): npx playwright test src/checklist-spec-corpus.spec.ts  ->  41 passed (2.9s)
oracle_check.py (Chromium cục bộ, mã mới): correct score 28/23.9s, correct resolve 28/16.6s, broken score 28/60.0s, broken resolve 28/28.2s; MISMATCHES: 0
ruff check .: 11 lỗi, đều sẵn có (run.py:292 + 10 ở dump_xlsx.py); file đụng: 0 lỗi
hgraph check: ✔ Không có vấn đề.
```
Chưa xác minh lại trên stack với cỡ lô mới (cần rebuild, xem NEEDS_PERMISSION).

## 6. Khác
- Đề nghị cho phase 12: chạy thử một lô 5 test trên mongchiton trước; nếu `load` của trang quá chậm, cân nhắc `LOAD_WAIT_MS`/`TEST_TIMEOUT_MS`. Đo thêm nguyên nhân (`goto` hay chờ phần tử) cần ít nhất một run trả đủ `tests[]`; hiện không còn run được phép.
- Dọn dẹp: container `p5-pg` đã dừng (0 container `p5-`), không tiến trình nền, không file ngoài scratchpad.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi import.
- file mới đã đưa vào graph: không.
- hgraph check: `✔ Không có vấn đề.`
