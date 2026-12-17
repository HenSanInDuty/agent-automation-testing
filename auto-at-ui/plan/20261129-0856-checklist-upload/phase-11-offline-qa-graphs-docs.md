---
phase: 11
title: "Kiểm offline toàn bộ, graph, tài liệu"
status: completed
priority: P1
owner: both
qa: required
dependencies: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
---
## Mục tiêu
Kiểm toàn bộ acceptance 1–9 và 11 trên stack cục bộ với fixture (không chạm production), hồi quy các đường cũ bị đụng,
lập graph và cập nhật tài liệu. Phase này chạy được hoàn toàn không cần hỏi user.

## Database Impact
Không đụng schema.

## File liên quan
Tạo:
- `docs/graphs/checklist-upload.*`, `docs/graphs/checklist-dashboard.*` (bằng `hgraph`, không viết tay)
- `plan/20261129-0856-checklist-upload/reports/phase-11/` (bảng ca, báo cáo QA, log)
Sửa:
- `README.md` — một mục ngắn "Chạy test theo checklist" (tải lên, phân tích, duyệt, chạy, xuất; điều kiện consent).
- `docs/graphs/README.md` (do `hgraph` sinh), graph `playwright-vision-worker` (thêm `execute.ts`), `codex-bridge`
  (file bridge mới của phase 3).
- `plan.md` — trạng thái phase.

Không sửa code sản phẩm ở phase này. Lỗi tìm thấy: ghi vào báo cáo với phase sở hữu file, trả `FAIL`.

## Luồng dữ liệu của phase này
Workbook tổng hợp (dựng bằng `tests/checklist_workbook.py`, các dòng lấy từ `checklist-oracle.json`) → tải lên qua
dashboard với URL đích là fixture `http://task-target:7300/checklist` (và `/checklist-broken`) → phân tích bằng Claude
(dữ liệu tổng hợp, không phải file của user) → người sửa bảng cho khớp `RowPlan` của oracle khi model phân loại khác →
resolve → tài khoản thứ hai duyệt → chạy → kết quả → xuất xlsx.

## Convention áp dụng
`AGENTS.md` mục "Assistant token budget": theo dõi bằng một tiến trình, log trên đĩa, tối đa hai ảnh mỗi lần xem. Mục
"Required checks" 8: chạy bộ kiểm nhỏ nhất liên quan rồi bộ nền.

## Graph liên quan
- `hgraph add` cho hai graph mới: BE gồm `contracts/checklist*.py`, `domain/checklist.py`, `application/checklist_*.py`,
  `agents/checklist/`, `agents/prompts/checklist_analysis.py`, `infrastructure/persistence/checklist_repository.py`,
  `infrastructure/codex_bridge/checklist_*.py`, `api/v1/routes/checklist*.py`, `api/v1/dependencies/checklists.py`; FE
  gồm `apps/dashboard/app/checklists/**`, `checklist-*.ts`, các spec `checklist-*.spec.ts`.
- `hgraph add playwright-vision-worker workers/playwright/src/execute.ts`.
- `hgraph check` (chạy trong `auto-at-ui/`; `--changed` có thể báo sai với file tracked chưa commit, xem memory).

## Các bước thực hiện
1. Dựng stack theo memory "Local stack startup" (4 file compose, `--profile claude`, overlay spool-volume); build lại
   `control-plane`, `temporal-worker`, `playwright-worker`, `dashboard`, `claude-bridge`, `task-target`; đặt lại bộ nhớ
   worker 2 GiB.
2. Bảng ca: mỗi acceptance 1–9 và 11 ít nhất một ca dương và một ca âm; ưu tiên dẫn bằng chứng từ test tự động của các
   phase trước (tên test, log), chỉ làm tay phần test tự động không phủ.
3. Đi hết luồng trên fixture như mô tả ở trên; so từng ô kết quả với `checklist-oracle.json` (acceptance 5, 6).
4. Cổng duyệt (acceptance 3): chụp số đếm `test_runs` theo `purpose`, `checklist_results`, phiên agent trước và sau duyệt.
5. Xuất xlsx từ lần chạy fixture; so entry và sheet; mở file (acceptance 8).
6. Dashboard ở 1280 và 390 px trên stack thật, cùng các bước của spec (acceptance 9).
7. Hồi quy đường cũ: một run thường `failed` vẫn sinh triage và báo cáo; một draft ADR-047 duyệt và chạy được; một
   phiên Vision qua bridge Claude chạy được; một vòng `scripts/run_task_stability.py` trên bộ `task-ui`.
8. `uv run ruff check .` (so với HEAD), `uv run pytest --basetemp=.pytest-artifacts/tmp-s1`, test + typecheck + lint
   dashboard, spec worker liên quan với số bỏ qua bằng 0 (acceptance 11).
9. Graph, README, cập nhật `plan.md`.

## Unit test phải viết
Không có unit test mới. QA viết bảng ca như bước 2, kèm bằng chứng: đường dẫn log, `run_id`, tên test, ảnh.

## Tiêu chí xong (checklist)
- [ ] Acceptance 1–9 và 11 có kết quả PASS / FAIL kèm bằng chứng; acceptance 10 ghi "chờ phase 12".
- [ ] Mọi ô của hai trang fixture khớp oracle.
- [ ] Bốn hồi quy ở bước 7 có kết quả.
- [ ] Hai graph mới tồn tại; `hgraph check` không báo lệch cho chúng (cảnh báo giả được ghi rõ).
- [ ] README có mục mới; `plan.md` cập nhật.

## Rủi ro & tín hiệu nhận biết hỏng
- Claude phân loại dữ liệu tổng hợp khác oracle: không phải lỗi; người sửa bảng. Ghi số dòng phải sửa.
- `ruff check .` đỏ sẵn ở `benchmark/vision/accuracy/run.py:292` (ngoài plan này): liệt kê, không sửa.
- `tests/test_vision_page_batch.py` chập chờn trên Windows: so A/B với HEAD trước khi coi là hồi quy.
- `pnpm install` từng treo khi build dashboard (memory): nếu lặp lại, ghi nhận và báo, không bỏ qua bước dashboard.
