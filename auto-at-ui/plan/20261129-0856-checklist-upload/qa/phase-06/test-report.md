# Phase 6 - test report (QA r1)

QA VERDICT: PASS

## Môi trường
- PostgreSQL tạm `qa-p6-pg` (postgres:17-alpine, `127.0.0.1:55893`) qua plugin pytest `qa_p6db.py` đặt ngoài repo (scratchpad); đã `docker stop` (`--rm`), `docker ps -a --filter name=qa-p6` = 0. `CODEX_BRIDGE_ENABLED=false`.
- Stack chạy sẵn (control-plane r2, DB `e2a4c6d8f0b1`, task-target, playwright-worker). Chỉ fixture, không mongchiton, không compose, không `.env`, không đổi code sản phẩm. `benchmark/vision/accuracy/run.py` và `offline-result.json` không đụng.

## Đầu ra thật (tệp thô cùng thư mục)
```
QA file, có DB (run-qa-db.txt):                                        75 passed, 3 warnings in 33.09s
Phase 6 đủ ba file, có DB (run-db.txt):                                138 passed, 8 warnings in 78.23s
Phase 6 đủ ba file, không DB (run-nodb.txt):                           83 passed, 55 skipped, 4 warnings in 116.24s
Hồi quy -k "checklist or run_use_cases or outbox or migration or handoff", có DB (run-regress.txt):
                                                                       605 passed, 2 skipped, 3165 deselected, 2 xfailed, 49 warnings in 255.99s
uv run ruff check . (run-ruff.txt):                                    Found 11 errors  (run.py:292 + 10 ở dump_xlsx.py, đều sẵn có; 0 lỗi ở file phase 6 và file QA)
Stack /checklist       (stack-correct.txt):                            oracle mismatches: 0   (30 ô)
Stack /checklist-broken (stack-broken.txt):                            oracle mismatches: 0   (30 ô)
```
Không test chập chờn: mọi lần chạy ra cùng kết quả; file QA chạy 3 lần (lần đầu có 3 lỗi do test của chính QA sai, sửa test, xem "Ghi chú QA").

## Dev đã phủ "Unit test phải viết"?
Gần đủ. Phủ tốt: trước duyệt, bốn nhóm tác giả, 404, hash cũ, resolve cũ, `count` 0/2, từ chối rồi duyệt, đua `PUT rows` x `decision`, từng ca phân loại, bất biến `pass`/`fail`, đọc song song, hover, idempotency, triage, `accept_unresolved`, snapshot. QA thêm (`tests/test_checklist_phase6_qa.py`, 75 ca):
- Ma trận 1134 tổ hợp cho `classify_test` đối chiếu phát biểu độc lập của acceptance 5; 17 dạng lỗi chứa `AUTOAT_ASSERT` không ở đầu chuỗi; annotation sai kiểu/hỏng; báo cáo hỏng; `tests=[]`; phần tử rác; Unicode và chuỗi 100 000 ký tự.
- Nguồn tác giả: người sửa duy nhất dòng cuối; kiểm tác giả đi trước kiểm hash.
- Đổi `target_url` / `column_map` sau duyệt và sau chạy (sửa thẳng DB vì không có route đổi URL).
- `accept_unresolved`: 10 dạng body xấu, thứ tự cổng, replay.
- Snapshot tự kiểm hash, không đổi khi sửa dòng, cột jsonb nullable.
- 6 luồng `POST /runs` song song; 8+10 luồng `GET /results` song song khi run hoàn tất giữa chừng.
- Chuỗi từ báo cáo thô tới ô, đọc lại bằng SQL từ chính `test_runs`.
- Chạy bị thiếu quyền (viewer, reviewer không `CREATE_RUN`), không có phiên agent sau chạy.

## Stack (fixture, project `377156b4-b507-4b19-b8c1-2e51f0bfbbc2`)
| Trang | Checklist | Approval | Kết quả | Lệch oracle |
| --- | --- | --- | --- | --- |
| `/checklist` | `27bbd9f0-a232-422b-ba39-6b017d80e888` | `38948dd4-bf63-4a8e-a89a-41c09cebbd5a` | pass 24, na 2, error 4 | 0 / 30 |
| `/checklist-broken` | `bfe67e87-9d40-4eab-a0c5-545c418760f8` | `1fe01149-78d6-47aa-b15a-36b1ecb6cf75` | pass 14, fail 8, na 2, error 6 | 0 / 30 |

Run chấm điểm `/checklist`: `83f2f66a-1a0b-489b-85e4-f81ed9deecf0`, `fc587189-db6d-4bec-9eeb-ab46adacf5c5`, `00bfc125-3059-4a8c-a498-a2436a26ce97`, `567b1712-856c-4666-a385-f4fb929c1a72`, `60c37f09-b272-42d3-b05a-d0e2d5fa0d9b`, `c3fd162e-1343-4fac-8f1e-b2c3222c4fa8`, `7e726375-5c52-4ac9-bdda-61c8181d1126`, `b9c6f418-9a94-40e9-9c91-c54b4934920a`, `1b6256da-2db7-43e4-8a72-f396f1f0e385`, `3616a0d9-64be-473f-bb7d-6ae340fbab9d`. Run của `/checklist-broken` nằm ở dòng `runs 10 [...]` của `stack-broken.txt`.

Thời lượng (giây, từ `started_at` tới `completed_at`, `stack-db-more.txt`):
| Checklist | Loại | Số run | Nhỏ nhất | Lớn nhất | Errored |
| --- | --- | --- | --- | --- | --- |
| `27bbd9f0` | resolve | 10 | 3,8 | 17,2 | 0 |
| `27bbd9f0` | score | 10 | 8,1 | 18,7 | 0 |
| `bfe67e87` | resolve | 10 | 5,7 | 14,7 | 0 |
| `bfe67e87` | score | 10 | 6,9 | 23,7 | 0 |
Mọi lô dưới 60 s (lớn nhất 23,7 s). Tổng một trang: resolve 56 s, chấm điểm 61 s (trang đúng) / 91 s (trang sai) đến `done`.

Lần kill 65 s: 40 run của QA không lặp lại. Truy vấn mọi run trong 3 giờ qua chỉ trả về đúng một run, `a619b1df-6073-446a-8367-ed8b7418920a` (resolve, `errored`, 65,1 s, tạo 14:20 UTC), tức run dev đã ghi. Log `playwright-worker` và `temporal-worker` (3 giờ) không còn dòng `65000` nên không có bằng chứng log để thu; không lặp lại, nên không mở lỗi.

Khác trên stack: không gửi `accept_unresolved` thì 409 `row_nos [12, 13]` (đúng) và `[5, 12, 13]`; tác giả tự duyệt 409 `reviewer_is_author`; `POST runs` lần hai cùng khoá `replayed = True`; `blocked_external_origins = []` ở 20/20 run chấm điểm; 0 event triage/báo cáo; 0 phiên `visual_exploration_sessions`; 0 `pass`/`fail` thiếu `run_id`/`test_name`; hai `plan_snapshot` có `plan_hash` khớp, 15 dòng, `accept_unresolved` `[12,13]` và `[5,12,13]`, model `claude-opus-5-5`.

## hgraph
`hgraph check` (không `--changed`): `✔ Không có vấn đề`. `hgraph check --changed`: 117 file vừa đổi, chỉ `[uncovered-changed]`; không `drift`, không `stale-file`. Cùng tình trạng ở phase 5 (`reports/phase-05/hgraph-check-changed.txt`); plan dời graph `checklist-upload` / `checklist-dashboard` tới phase 11 (acceptance 11). File QA mới cũng thuộc nhóm này. Nếu leader coi `uncovered-changed` là chặn thì lệnh là `hgraph add <slug> <file>` ở phase 11; QA không coi đây là lỗi phase 6.

## Chưa test được / giới hạn
- Dòng `agent` trên stack: fixture oracle không có dòng agent; chỉ phủ ở test đơn vị (ô agent `not_run`/`manual`, 0 phiên). Thuộc phase 9.
- Không có route đổi `target_url`; ca đổi URL sửa thẳng DB để chứng minh hash tính lại, không chứng minh được đường API (không tồn tại).
- Mongchiton: không chạy (đúng chỉ dẫn; phase 12).
- `git_sha` trong snapshot là null kèm lý do vì stack chưa đặt `GIT_SHA`; kiểm bằng test đơn vị khi có giá trị.
- Không chạy kiểm đột biến mã sản phẩm (không được sửa code sản phẩm).
- Dashboard, xuất xlsx: ngoài phase.

## Rủi ro ghi nhận (không chặn phase 6)
1. `checklist_run_deadline_seconds` mặc định 600 s tính từ lúc tạo run, nhưng mọi lô tạo cùng lúc và worker chạy 2 run đồng thời. Dev ước 196 dòng cần khoảng 100 run; ở 8 đến 24 s mỗi run thì khoảng 400 đến 1200 s, tức các lô cuối có thể bị chốt `error run_timeout` dù chưa tới lượt chạy, và ô đã chốt không tính lại (chỉ `only_failed_batches` cứu được). Phase 12 phải đo và nâng hạn (cấu hình, không phải code) hoặc tạo lô theo đợt trước khi chạy 196 dòng.
2. Trường `plan_hash` ở `GET /{id}` là cột lưu, không phải giá trị tính lại; các use case duyệt/chạy tính lại từ hàng, nên cổng đúng. Chỉ đáng lưu ý nếu có đường nào đổi URL ngoài API.

## Ghi chú QA
Lần chạy đầu của file QA có 3 lỗi do chính test QA: đọc `plan_hash` từ GET (cột lưu, xem rủi ro 2) thay vì tính lại; và một ca dựng hai checklist trong một world (harness dev chỉ hỗ trợ một lần phân tích), ca này trùng ca dev nên bỏ. Không phải lỗi sản phẩm.
