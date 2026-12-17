# Phase 5 — test report (QA r1)

QA VERDICT: PASS

## Môi trường
- PostgreSQL tạm `qa-p5-pg` (postgres:17-alpine, cổng 55843; 55437 bị Windows loại trừ) qua plugin `p5db` ngoài repo; đã `docker rm -f` (0 container `qa-p5`). `CODEX_BRIDGE_ENABLED=false`.
- Stack đang chạy (control-plane và temporal-worker bản N=4/8000 ms, task-target, playwright-worker). Chỉ fixture; không gọi mongchiton; không compose, không `.env`, không đổi code sản phẩm.

## Đầu ra thật
```
QA file, có DB:                                   32 passed, 4 warnings in 10.75s
QA file, không DB:                                26 passed, 6 skipped
renderer+resolve+fixture+run_use_cases+QA, có DB: 129 passed, 6 warnings in 26.26s
cùng bộ, không DB:                                111 passed, 18 skipped
hồi quy fixture/renderer/agent-task (có DB):      420 passed, 2 xfailed in 150.64s
worker checklist-spec-corpus.spec.ts:             41 passed (json stats: expected 41, skipped 0, unexpected 0, flaky 0)
ruff: 11 lỗi sẵn có; file QA sạch
hgraph check: ✔ Không có vấn đề.
```
Tệp thô: `run-qa-db.txt`, `run-db.txt`, `run-nodb.txt`, `run-regress.txt`, `run-worker.txt`, `run-ruff.txt`, `hgraph-check.txt`, `stack-correct.txt`, `stack-broken.txt`, `stack-db.txt`.

## Dev đã phủ "Unit test phải viết"?
Gần đủ. Thiếu và QA đã thêm: marker qua đủ `check_kind` x viewport x (resolve, chấm điểm) (dev chỉ thử `viewport_visible`); marker ở cột ghi chú không map và qua toàn luồng upload tới nguồn đã lưu (dev đặt marker vào cột DB, không có ghi chú); marker trong trường có kiểu cho mọi loại locator; chia lô dạng thuộc tính ngẫu nhiên; hai luồng POST resolve đồng thời; triage/báo cáo trên DB thật cả hai nhánh (có và không có `purpose`).

## Stack (fixture, N=4)
Project `Task UI fixture` `377156b4-b507-4b19-b8c1-2e51f0bfbbc2`.
- `/checklist`: checklist `67246260-e7b0-4c2a-a924-6cb04640dee8`, plan_hash `e26f2ec3...3691`, 10 run: `a0d01a72-7b59-489d-9c18-5510f240c490`, `09fc525f-3748-4341-aa73-cbe921d829ab`, `2e0adf96-0e5a-4c82-95fd-8929a26fb38d`, `1a377746-9997-4ab0-9a6e-2a8ecfd5bc19`, `f3f23d31-a4be-4126-9a38-c95ece7ded0a`, `30130e86-a8be-4996-8f5b-5201143b0807`, `077909ea-6ca5-436e-82d5-235c1b39ba17`, `8b9113cb-d8a1-4460-9cdf-5a5fa2e63ff5`, `07accd1d-e9c7-446e-a97c-605302405977`, `16873df4-7198-4d00-9e0f-9b9faa66574e`. Xong sau 67 s, state `resolved`, 0 lệch / 28 ô.
- `/checklist-broken`: checklist `12d1fe54-a868-4ceb-89b9-fb7277f15ded`, plan_hash `3e3442d6...3a3d`, 10 run (id trong `stack-broken.txt`). Xong sau 61 s, 0 lệch / 28 ô (hai dòng có `broken_count = 0` đúng).
- `count = 2` cho dòng trùng, 0 cho dòng vắng, 1 cho `late-banner` (500 ms), hover x mobile `not_applicable`.
- POST hai lần: cùng `run_ids`; 20 run = 20 test case khác nhau, đều `checklist_resolve`; `checklist_results` = 0; 0 event `triage:`/`run-report:`.
- Thời lượng mỗi run lớn nhất 18,56 s (dưới 60 s). Tổng 61 đến 67 s là hàng đợi nhiều run, không phải một lô.

## Phát hiện nhỏ, không chặn
- Id test case thực tế là `checklist-{checklist_uuid_đầy_đủ}-resolve-{hash8}-{lô}-{viewport}`, khác chữ phase ("`{id8}`", không có hash). Không ảnh hưởng hành vi; nên sửa chữ phase hoặc ADR cho khớp.
- `hgraph check --changed` còn `uncovered-changed` (111 file: 80 file checklist chờ graph phase 11, đã chấp nhận từ phase 1/3, và file tracked chưa commit). Không có drift/stale-file. QA coi là ngoại lệ đã biết của plan; nếu muốn chặt hơn thì cần lập graph checklist sớm.

## Chưa test được
- Cỡ lô N=4 trên mongchiton.vn: không được gọi (hết lượt đồng ý); số đo N=5 và nguyên nhân bị kill nằm ở báo cáo dev r4, chưa kiểm lại với N=4. Phase 12 nên chạy lô đầu trước.
- Dòng chấm điểm (`checklist_score`) chưa có use case ở phase 5; chỉ kiểm bộ dựng spec chấm điểm (kho mẫu, marker, chia lô), không chạy trên stack.
- ADR-049: chỉ kiểm có đủ bốn mục (tiêu đề 1 đến 4 có mặt), không đánh giá nội dung.
- Stress test: không cần (lý do trong test-cases.md).
