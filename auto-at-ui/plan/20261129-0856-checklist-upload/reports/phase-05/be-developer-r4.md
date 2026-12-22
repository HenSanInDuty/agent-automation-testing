STATUS: BLOCKED (kiểm stack với bản N=5 đạt; đã đổi N=5 thành 4 theo số đo mongchiton, cần rebuild để có hiệu lực; 2/2 run mongchiton đã dùng, không còn run)

NEEDS_PERMISSION
- lệnh: `docker compose build control-plane temporal-worker` rồi `docker compose up -d control-plane temporal-worker` (cùng các file compose như lần trước)
- vì sao cần: `MAX_BATCH_TESTS` đổi 5 thành 4 và `MAX_BATCH_WEIGHT_MS` 10000 thành 8000 ở `checklist_renderer.py` (chỉ ảnh hưởng chia lô; spec sinh ra và kho mẫu không đổi).
- mở khoá việc gì: lô 4 test chạy trên stack; phase 6.
- đã làm tới đâu: test Python và worker xanh với mã mới; chưa chạy lại `stack_resolve.py` với N=4 (checklist mẫu sẽ ra 8 run thay vì 9).

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md` (đã đọc ở r1).
- graphs: không file mới; `hgraph check` sạch.
- blast radius: một file nguồn (`checklist_renderer.py`, chỉ hằng và chú thích), một test (`test_checklist_resolve.py`, số run 6 thành 8).

## 1. Resolve trên stack, bản N=5 (control-plane mới)
`stack_resolve.py` trên project `Task UI fixture` `377156b4-b507-4b19-b8c1-2e51f0bfbbc2`, checklist `dbf614ed-9f18-4ec5-a4ae-39be74bdfd2a`, `plan_hash` `e26f2ec397b4db89fb4bdb409ee790c6eca693073ee380034f4286e0dcad3691`.
- 9 run (15 dòng chia 4 khu vực 5, 3, 4, 3 dòng nên N=5 không đổi số lô): `1b01a733-1c15-4cd6-b553-5f6d047c1c48`, `8e7e3768-7f5c-4c6a-a36c-d1270f6d4ba9`, `56592dd3-6adf-4b12-a43f-b96ff263d4a9`, `390e5016-95ad-4c87-a54d-61572bd9bb91`, `8f3f5bbb-f056-468a-83f3-1f03fdbfb692`, `787793be-1850-4a22-b50e-e74d38cf6c64`, `20159b14-aa0d-4167-9db5-af5f871d3f76`, `4fccadcc-4bd6-4e57-8467-4bd53ee835ef`, `e5367feb-e597-4178-b2d6-663ac8c543eb`. Resolve xong sau 61 s, checklist `resolved`.
- `resolve mismatches: 0` (28 ô; count 1 cho logo, menu, nút tải; 2 cho "Xem thêm"; 0 cho phần tử không tồn tại; nút sau 500 ms = 1).
- POST hai lần cùng plan: cùng 9 `run_ids`. DB (psql chỉ đọc): `checklist_results` = 0; 9 test case, cả 9 có `domcontentloaded` trong source (xác nhận image mới); 9 khoá idempotency khác nhau; event `triage:`/`run-report:` của 9 run = 0.
- Checklist khác tạo lúc này: không. (Checklist/run của lượt r3 vẫn còn trong DB: `b8add842-...`.)

## 2. mongchiton.vn: 2 run cuối (read-only, chỉ `hover`/đọc, không click/fill/press; tổng 6/6 đã dùng, không còn)
Cả hai gọi thẳng `POST /execute` của worker, `allowed_origins = [https://mongchiton.vn]`.
| | Run A: spec chấm điểm, 5 test desktop | Run B: chẩn đoán, 2 test desktop |
| --- | --- | --- |
| Thời gian | 55,3 s | 16,8 s |
| HTTP/status | 200, `passed` ("Playwright Test passed.") | 200, `passed` |
| `runner_metadata.tests` | có, 5/5 | có, 2/2 |
| Trạng thái từng test | 5 `passed` | 2 `passed` |
| Thời gian từng test | 11,6; 10,0; 11,0; 8,9; 10,9 s | 7,1; 6,8 s |
| `blocked_external_origins` | `https://www.googletagmanager.com`, `https://api.rudderstack.com`, `https://cdn-imgx.tpl.vn` | `[]` |
Run A dùng 5 dòng đầu của `mct-rows-typical.json` (viewport_visible, text_present, cursor_on_hover, style_on_hover, viewport_visible trên link menu công khai). Run B là spec chẩn đoán (`diag_run.py`, trong scratchpad, không dùng renderer): chỉ `goto` + chờ `load` + đếm request, ghi annotation; không có tương tác trang.
Run B cho từng test: DOMContentLoaded 0,8 s và 0,5 s; `load` sau 1,4 s và 1,1 s; 28 request, 0 lỗi, 0 request còn treo ở thời điểm `load`; host của request treo: không có.

## 3. Nguyên nhân bốn lần bị kill ở r3 (giả thuyết có bằng chứng)
Kết luận r3 "mọi test chạm timeout" là SAI; sửa lại ở đây.
- Bằng chứng: run A (N=5) trọn vẹn 55,3 s, mọi test `passed` (không timeout; một test 11,6 s vẫn passed vì thời gian dựng và đóng context không tính vào `test.setTimeout`). Mỗi test ≈ 11 s trên mongchiton nên 6 test ≈ 66 s (run kill cũ: 66,1 s) và 8 test ≈ 88 s: bốn run cũ bị kill vì tổng, không vì treo.
- Trang tải nhanh (`load` 1,1 đến 1,4 s, run B) nhưng một test không làm gì mất 7 s; fixture mất ~2,6 s mỗi test. Vậy ~5,5 s mỗi test nằm ngoài lúc tải trang, và 2 đến 4 s nữa khi có kiểm tra thật (hover, expect).
- Giả thuyết: chi phí tạo/đóng context cho trang nặng (Swiper tự chạy, nhiều script) trên worker bị giới hạn 1 CPU / 1 GiB (`docker inspect`: `NanoCpus=1e9`, `Memory=1 GiB`). KHÔNG xác minh được vị trí cụ thể (không còn run, artifact của 6 run bằng 0 vì chính sách tắt trace/video/ảnh và lô bị kill không có artifact; log worker chỉ có `accepted`/`completed`, không có thời gian từng test). `docker compose logs` không có dòng origin-policy nào cho run chấm điểm khác ngoài `blocked_external_origins` trong kết quả.
- origin-policy: run A chặn 3 host (googletagmanager, rudderstack và `cdn-imgx.tpl.vn`, rất có thể CDN ảnh của chính trang); run B không chặn gì. Chặn host ngoài allowlist là chủ ý; không có bằng chứng đây là nguồn chậm (run B nhanh dù không có request bị chặn).
- Không rút gọn thêm bằng mã: bản `domcontentloaded` + chờ `load` ≤ 3 s đã đúng (load thật chỉ ~1,3 s); phần còn lại cần đo trên worker với trace, ngoài phạm vi phase 5.

## 4. Giá trị chốt và thay đổi
- `TEST_TIMEOUT_MS = 8000`, `RESPAWN_MS = 3000`, `LOAD_WAIT_MS = 3000` (không đổi).
- `MAX_BATCH_TESTS`: 5 thành **4** (trường hợp xấu nhất `4 × 11 = 44 s`; mongchiton đo 55,3 s cho 5 test = 85% trần kill 65 s, quá sát cho production lúc tải cao). `MAX_BATCH_WEIGHT_MS`: 10000 thành **8000**. Chú thích hằng đã ghi số đo mới. Cái giá: sheet 196 dòng cần nhiều run hơn (khoảng 100 run thay vì 80), hai run đồng thời, mỗi run ≤ 45 s ≈ 35 phút; phase 12 nên báo trước cho user.
- File: `apps/control-plane/application/checklist_renderer.py` (hằng + chú thích), `tests/test_checklist_resolve.py` (4 lô × 2 viewport = 8 run thay vì 6 cho 14 dòng). Kho mẫu sinh lại bằng cờ: không đổi byte (hằng cỡ lô không nằm trong spec).

## 5. Test (output thật)
```
(có DB p5-pg, đã dừng) renderer + resolve + fixture + test_run_use_cases : 97 passed, 4 warnings in 18.54s
worker (local) npx playwright test src/checklist-spec-corpus.spec.ts      : 41 passed (2.7s)
ruff check . : 11 lỗi, đều sẵn có (run.py:292 và dump_xlsx.py)
hgraph check : ✔ Không có vấn đề.
```

## 6. Chưa xác minh / mở
- N=4 chưa chạy trên stack (cần rebuild) và chưa chạy trên mongchiton (hết run).
- Vị trí ~5,5 s chi phí mỗi test trên mongchiton: chưa rõ (giả thuyết 1 CPU + trang nặng). Việc phase 12 chạy cả sheet nên bắt đầu bằng 1 lô 4 test và xem `duration_ms` từng test; nếu hơn ~13 s thì giảm tiếp hoặc tăng CPU của worker (ngoài phạm vi phase 5).
- Dọn dẹp: `p5-pg` đã dừng (0 container `p5-`), không tiến trình nền; không đụng `.env`, không compose.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi import.
- file mới đã đưa vào graph: không.
- hgraph check: `✔ Không có vấn đề.`
