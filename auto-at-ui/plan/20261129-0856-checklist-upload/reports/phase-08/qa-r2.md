STATUS: PASS

QA VERDICT: PASS

Chi tiết đầy đủ (gộp r1 + r2): `plan/20261129-0856-checklist-upload/qa/phase-08/test-report.md` và `test-cases.md`.

Tóm tắt r2 (stack thật, checklist 85d56474-0557-4c6f-80df-712896f556d2, state done):
- Hộp duyệt "10 runs" = `run_ids` 10 = `runs_total` 10.
- Ma trận 15x2: Pass 20, Run error 7, N/A 1, Manual 2; "20 of 30 cells passed. Agent suggestions are not counted."
- 27 link "Open run" đúng `/runs/{id}`; 24/24 ảnh hiện (content-type octet-stream, không Content-Disposition, inline).
- Link xlsx `/api/v1/checklists/{id}/export.xlsx` tải được (200, zip xlsx hợp lệ).
- "Run failed batches again": 3 lô mới, UI Running -> Done, đạt 20 -> 21.
- `scrollWidth` 60/60 không tràn ở 1280 và 390.

Phát hiện ngoài phase 8 (F-W1): `workers/playwright/src/execute.ts:401` catch-all ghi mọi lỗi runtime là "Generated source blocked by execution policy."; lô `d334a3c6` và `1d073970` errored sau ~65 s dù mã nguồn giống hệt lô từng pass (`2ed7527d`); chạy lại làm dòng 10, 11 desktop từ Pass thành Error.

GRAPH: `hgraph check vision-dashboard` sạch; `hgraph check --changed` còn `uncovered-changed` của phase 1-7/4 (plan lập graph ở phase 11), không drift/stale, không file mới của phase 8.

Chưa test được: cookie session thật; advisory/fail trên stack thật; "No rows match"; dark mode; focus order.
