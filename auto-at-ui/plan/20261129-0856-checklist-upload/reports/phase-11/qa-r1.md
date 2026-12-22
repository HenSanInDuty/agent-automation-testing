STATUS: FAIL

QA VERDICT: FAIL

Phase 11 QA r1, 2026-12-01 (cục bộ, fixture `task-target`, không chạm mongchiton.vn). Bảng ca đầy đủ: `qa/phase-11/test-cases.md`.

## Phán quyết theo acceptance
| Acc | KQ | Ghi chú |
|---|---|---|
| 1 Đọc file | PASS | 9/9 file xấu bị từ chối đúng `reject_reason`, DB không đổi (38/723/26); ca file thật `CHECKLIST_SAMPLE_XLSX` bị skip (biến chưa đặt) |
| 2 Phân tích | PASS | Claude bridge, 22 dòng 16,4 s, 196 dòng 65,1 s; consent thiếu → 422 không ghi job |
| 3 Cổng duyệt | FAIL | F-1 (ca A3-N7): sửa dòng sau duyệt rồi đưa về cũ thì không còn đường duyệt lại; mọi ca khác pass |
| 4 Spec sinh ra | PASS | 500 source trên DB: 0 `route.continue`/`test.skip…`/thao tác `click/fill/press` |
| 5 Kết quả theo dòng | PASS | |
| 6 Oracle | PASS | `/checklist` 40/40, `/checklist-broken` 40/40; 0 ô `worker_busy` |
| 7 Dòng agent | PASS | 1 phiên thật, `agent_advisory`, không cộng vào pass; chồng lấn phiên chỉ có test tự động |
| 8 Xuất xlsx | PASS (tự động); mở tay LibreOffice/Excel CHƯA làm | không có `soffice`; chưa có người mở file |
| 9 Dashboard | PASS | 1280 và 390, mọi bước và cả ma trận 196 dòng: `scrollWidth` = viewport |
| 10 Chạy thật | chờ phase 12 | |
| 11 Cổng chất lượng | FAIL | F-3 (ruff +10 lỗi trong `reports/survey/input/dump_xlsx.py`), F-4 (`hgraph check --changed` còn `uncovered-changed` thật) |

Thêm: rủi ro 600 s đã đo, kết quả FAIL chặn phase 12 (F-2).

## Findings (FAIL / chặn)
**F-1 — acc 3, duyệt lại sau sửa-rồi-hoàn-tác là ngõ cụt.** Tái hiện (checklist broken `ce697034-9f6a-4a3f-9b17-67aacb588ef3`): đã resolve + duyệt (`plan_hash` 4ff308db…) → `PUT /rows` đổi dòng 3 (409 `plan_changed` ở `POST /runs`, state `approved`→`analyzed`, đúng) → `PUT /rows` đưa dòng 3 về plan cũ (hash về 4ff308db…) → `POST /resolve` (0,3 s, dùng lại kết quả) → `POST /decision` cùng hash: 200 `replayed:true` nhưng state vẫn `resolved` → `POST /runs`: 409 `plan_changed`. Lặp lại không thoát. Nguyên nhân: `application/checklist_execution.py:289-291` trả approval cũ (replay) không đưa state về `approved`; `:374-375` `start_runs` thấy state ≠ `approved/done` thì báo `plan_changed` (sai mã, người dùng không hiểu). Lối thoát duy nhất: đổi kế hoạch sang hash mới (tôi sửa `confidence` dòng 22 để có hash 30daad54…, resolve lại 100 s, duyệt lại). Chủ sở hữu file: phase 6 (be-developer). Test hiện có `test_checklist_runs_routes.py::test_editing_after_the_approval_closes_the_gate_until_resolved_and_approved_again` không phủ ca "hoàn tác về hash đã duyệt". Đề xuất: ở nhánh replay, nếu state là `resolved` và `resolved_plan_hash == digest` thì chuyển `approved`, hoặc `start_runs` trả mã khác.

**F-2 — rủi ro 600 s: có `run_timeout` (chặn phase 12).** Checklist 196 dòng `a940def6-7ae8-49e5-89a9-4f76d5d5855e` (plan oracle luân phiên trên 196 dòng, 18 dạng; không dòng nào manual):
- Resolve: 200 run, ~4,5–5,7 s/run với 2 run đồng thời; sau ~600 s `GET /resolve` đã trả `completed`/`resolved` trong khi còn ~66 run `queued` (hạn `checklist_run_deadline_seconds` = 600, `config.py:158`); 200 run xong hết khoảng 16 phút sau khi tạo; đọc lại `GET /resolve` thì các dòng được điền đủ (174 desktop count=1 …).
- Chạy chấm điểm: 200 run (392 ô) → checklist `done` ở 610,5 s với 103 run xong: 162 `pass`, 22 `na`, 38 `error target_unresolved` (dòng đối chứng), **170 `error run_timeout`**. Ô quá hạn hiện đúng chữ "The run did not finish in time." trên dashboard, không có pass sai.
- Các run đã bị chốt `run_timeout` KHÔNG bị huỷ: còn ~97 run `queued` lúc `done` (02:49), 15 lúc 02:56, hết ~02:58 — worker bận thêm ~8 phút, và run thường tôi gửi trong lúc đó bị chặn sau hàng đợi. Trên mongchiton.vn (production) nghĩa là vẫn gửi request tới site sau khi kết quả đã chốt.
- So sánh: checklist 22 dòng (20 run): resolve ~96–100 s, chạy 130–144 s, 0 timeout. Quy mô 196 dòng cần ≥ ~1000 s mỗi pha ở tốc độ hiện nay; mỗi run chỉ ~2 test (392 test / 200 run) nên chi phí cố định mỗi run (~5–6 s) chiếm phần lớn: tăng cỡ lô lên gần 6 test/run hoặc chia đợt/nâng hạn trước phase 12 (giả thuyết, chưa đo). Chủ sở hữu: phase 5 (cỡ lô, `checklist_renderer.py`) + phase 6 (`checklist_execution.py`, hạn và huỷ run quá hạn).

**F-3 — acc 11 ruff.** `uv run ruff check .` = 11 lỗi: 1 ở `benchmark/vision/accuracy/run.py:292` (được liệt kê, ngoài plan), 10 ở `plan/20261129-0856-checklist-upload/reports/survey/input/dump_xlsx.py` (chưa track, không có ở HEAD) → thêm lỗi mới. Cách sửa: xoá hoặc `# ruff: noqa` file khảo sát đó. Chủ: survey/phase 0 (be-developer).

**F-4 — acc 11 graph.** `hgraph check`: "10 graph, 707 file source — ✔ Không có vấn đề." (sạch). `hgraph check --changed` (164 file) vẫn báo `uncovered-changed`; `hgraph which` xác nhận 71 file thật chưa thuộc graph nào (phần còn lại là cảnh báo giả của file tracked chưa commit): 64 file `packages/contracts/fixtures/checklist-specs/*.spec.ts`; `apps/control-plane/application/runs.py`; `apps/control-plane/infrastructure/workflows/temporal.py`; `tests/test_run_use_cases.py`; `workers/playwright/src/contract.spec.ts`; `apps/dashboard/app/components/app-shell-state.ts`, `app-shell.test.ts`, `app-shell.tsx`. Lệnh cho developer: `hgraph add checklist-upload packages/contracts/fixtures/checklist-specs/*.spec.ts apps/control-plane/application/runs.py apps/control-plane/infrastructure/workflows/temporal.py tests/test_run_use_cases.py`; `hgraph add playwright-vision-worker workers/playwright/src/contract.spec.ts`; `hgraph add checklist-dashboard apps/dashboard/app/components/app-shell-state.ts apps/dashboard/app/components/app-shell.test.ts apps/dashboard/app/components/app-shell.tsx`; rồi `hgraph sync <slug> --apply` và chạy lại `hgraph check --changed`. (Chọn graph đúng là việc của developer; có thể coi corpus sinh ra là ngoại lệ và ghi vào mô tả graph.) Chủ: be/fe phase 11.

## Quan sát (không FAIL)
- Planner engine (`exploration_engine=planner`) kết thúc <1 s `unavailable/exploration_coverage_incomplete` trên cả `/checklist` (`d399f275…`) và `/login` (`cd3fde4a…`); trong DB chưa từng có phiên `planner|claude_cli` `completed`. Đường `agent_loop` qua bridge Claude chạy tốt (phiên `fd85d7a5…` `achieved`; 246 phiên `completed` trong DB). Không A/B với HEAD (không build lại) nên không kết luận hồi quy.
- `POST /runs` thiếu `runner_config` được nhận (201) rồi worker từ chối validate và run kẹt `queued` với retry (hai run mồ côi của tôi: `e8e122bf-7db6-49f7-92ea-d9a0c0645313`, `3a6ae002-65d1-472f-81fd-81bef1e37e90`; lỗi do tôi gửi thiếu trường, `POST /runs/{id}/cancel` cần thân không rỗng nên chưa huỷ). Ngoài phạm vi plan.
- Model phân loại dữ liệu tổng hợp khác oracle: correct 17/22 dòng phải sửa (4 dòng sai lớp → `manual`: 3, 7, 8, 17; dòng 13 sai loại check; còn lại khác dạng target/params), broken 18/22 (3 sai lớp). Không phải lỗi (phase doc).
- Triage/báo cáo cho run thường: hoạt động tới bước provider (HF không cấu hình cục bộ → `unavailable`); run checklist: 0 triage, 0 báo cáo (SQL).
- Header bảng ở 390 px bị cắt chữ "DESKTOP 12…" (cuộn ngang trong thẻ, `scrollWidth` vẫn 390): ảnh `qa/phase-11/qa-390x844-matrix-correct.png`. Thẩm mỹ.

## Bằng chứng chính (output thật)
Luồng đầy đủ (driver `.pytest-artifacts/phase-11/p11.py`):
- correct `1a4137ea-…`: analysis 16,4 s → `fix` (22 dòng) → resolve 95,9 s (20 run) → approve (accept dòng 11, 12; lần đầu 422 `accept_unresolved_invalid` [21]) → run 144 s: `{"na": 2, "manual": 3, "pass": 32, "error": 6, "agent_advisory": 1}`, `MISMATCHES 0 worker_busy_cells 0`, 40 dòng `ok`.
- broken `ce697034-…`: analysis 16,4 s → resolve 95,8 s → approve lần đầu 409 `unresolved_rows [5]` → chấp nhận dòng 5, 11, 12 → approve 200 → sửa dòng 3 → `POST /runs` 409 `plan_changed` → hoàn tác (F-1) → hash mới → resolve 100,2 s → approve 200 → run 130,4 s: `{"pass": 14, "fail": 16, "na": 2, "error": 8, "manual": 4}`, `MISMATCHES 0 worker_busy_cells 0`, 40 dòng `ok`. Cả hai trang cộng lại: 17 run score `passed` + 23 `failed` (run `failed` = test đỏ có chủ ý hoặc dòng đối chứng, không phải lỗi hạ tầng).
- Cổng duyệt (SELECT qua `docker exec auto-at-ui-postgres-1 psql`): trước duyệt `runs_by_purpose: checklist_resolve|20`, `checklist_results: 0`, sessions 0; sau duyệt trước chạy: giống; sau chạy correct: `checklist_resolve|20; checklist_score|20`, results 44, 1 phiên; broken sau chạy: `checklist_resolve|40; checklist_score|20`, results 44, 0 phiên. Người duyệt: `reviewer_is_author` 409; `contributor` 404; `plan_hash` sai 409 `plan_changed`.
- Xuất xlsx (`xl-out.txt`): `entries same list+order: True 7`; `differing entries: ['xl/worksheets/sheet1.xml']`; `sheet minus F/G result cells identical: True`; 44 ô `s="1"`; `cells ascending in each row: True`; `xml well-formed: True`; chuỗi: correct {Đạt 32, Lỗi chạy 6, Cần kiểm tay 4, Không áp dụng 2}, broken {Đạt 14, Không có/Sai 16, Lỗi chạy 8, Cần kiểm tay 4, Không áp dụng 2}. Tải từ dashboard: `p11-correct-ket-qua.xlsx` giống byte với API ở 1280 và 390.
- Dashboard (`ui11.txt`): `matrix-correct/broken/big`, `approve-dialog`: `scrollWidth` 1280/1280 và 390/390, `ok:true`; bảng big 392 dòng `tbody tr`; mở hộp duyệt: `mutations: []`.
- Từ chối file (`rej.txt`): `not_zip_or_csv`, `macro_workbook`, `xml_doctype` ×3, `zip_bomb_ratio`, `zip_too_many_entries`, 413 `too_large`, `csv_not_utf8`; DB `38|723|26` trước = sau.
- Big (`big-summary.txt`): `{('pass', None): 162, ('error', 'run_timeout'): 170, ('na', 'hover_on_mobile'): 22, ('error', 'target_unresolved'): 38}`; `checklist_resolve|200; checklist_score|200`; `watch`: `02:49:25 ('done', 200, 200, '{"error": 208, "na": 22, "pass": 162}')`, `run elapsed s 610.5`.
- Hồi quy: R1 run `850614b8-2fa1-487c-82af-9d943802fb60` failed → `triage.requested`, `run_report.requested`, outbox `agent.triage.requested.v1:triage:850614b8…`, `run_report.completed status=unavailable`; R2 draft `749be362-e20e-4e5d-9108-2564ff683560` approved → run `51eee76e-77c3-414d-8a22-11900e8a4f31` `passed`; R4 `login-success #1: completed achieved (20.3s)` → `STABLE`.

GRAPH: `hgraph check` → "10 graph, 707 file source — ✔ Không có vấn đề." `hgraph check --changed` → `✖ [uncovered-changed]` 164 file đổi (71 thật chưa vào graph, danh sách ở F-4; output đầy đủ `.pytest-artifacts/phase-11/hgraph-changed.txt`). Chưa sạch → FAIL theo cổng graph.

Đã test: 64 ca trong `test-cases.md` (tự động dùng lại + chạy tay): pass 56 / fail 4 (A3-N7, A11-1, A11-6, RK1) / không chạy 3 (A1-P3, A8-M1, A9-N3) / 1 ca đo thông tin (A2-R); acceptance 10 chờ phase 12 (không tính).

## Chưa test được
- A1-P3 file thật `CHECKLIST_SAMPLE_XLSX`: biến không đặt (skip 1 ca).
- A8-M1: mở xlsx bằng LibreOffice/Excel và `soffice --convert-to csv`: `soffice` không có (`command -v soffice libreoffice` rỗng); cần người kiểm tay.
- A9: đăng nhập bằng cookie thật và thứ tự focus bàn phím trên stack thật (dashboard dùng `/auth/me` giả như phase 4/8); 409/413/5xx/loading/rỗng chỉ qua API giả (spec UI 81/0/0).
- A2-N3/N4/N5/N6, A4-P1/N1, A5-N1: không tạo được trên stack thật một cách an toàn → chỉ test tự động (tên test trong bảng).
- Chồng lấn 2 phiên agent cùng checklist: chỉ 1 dòng agent trên stack.
- A11-2 pytest toàn bộ: dùng số của be-developer (theo yêu cầu không chạy lại); thử chạy riêng 6 file trên host gặp lỗi thu thập pydantic (cần môi trường như be-developer dùng), không dùng làm bằng chứng.
- Acc 10: chờ phase 12. URL đổi sau duyệt: API không cho đổi `target_url` sau khi tạo nên không có ca riêng (chỉ sửa dòng).
- Stress test: đã làm trên big (200 run, 2 run đồng thời) — đó là phép đo của F-2.

## Dọn dẹp
Không có tiến trình hay container của tôi đang chạy (container fixture `task-target-e2e` của script draft đã `teardown`; `docker ps | grep e2e` = 0). Không rebuild/restart stack, không sửa code sản phẩm, không commit/stash. Dữ liệu tạo trên stack: 3 checklist (correct, broken; big dùng lại của fe), 2 run mồ côi `queued` (ghi ở trên), phiên agent/planner và draft ở project "Task UI fixture", project `Task UI e2ep11`, `Task UI e2e password labelp11`.

Tài liệu: `plan/20261129-0856-checklist-upload/qa/phase-11/test-cases.md`, `qa/phase-11/test-report.md`, báo cáo này; ảnh `qa/phase-11/qa-*.png`; script và output `.pytest-artifacts/phase-11/`.
