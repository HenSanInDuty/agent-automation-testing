STATUS: DONE

# Fix junior r1: F-3 (ruff) và F-4 (hgraph) của phase 11

## CONTEXT_CHECK
- conventions: docs/code-standards.md (theo brief của hgraph; việc này chỉ là lint và graph, không đổi code sản phẩm)
- graphs: checklist-upload, checklist-dashboard, vision-dashboard, playwright-vision-worker, vision-exploration
- blast radius: không đổi code sản phẩm; chỉ sửa 1 file plan survey và thêm dòng vào 5 graph md qua hgraph add

## F-3: ruff dump_xlsx.py
Trước (10 lỗi, output thật):
```
I001 Import block un-sorted (dump_xlsx.py:2)
UP031 x5 (38, 45, 56, 61, 75, 79)  (format % → f-string)
E501 (56:101 dài 131, 79:101 dài 107)
B007 state không dùng (58:23)
Found 10 errors.
```
Sửa (chỉ định dạng/import/tên; không đổi logic):
- sắp xếp import: `re, sys, xml.etree.ElementTree as ET, zipfile`
- các `"%..." % ...` đổi sang f-string tương đương; `{%s}` thành `f"{{{NS['m']}}}"`
- tách dòng dài; biến `flat` tính trước để tránh backslash trong f-string
- vòng lặp `for name, target, _state in sheets` (biến không dùng đổi tên)
- giữ nguyên output in ra (`%r` ↔ `{name!r}`, `None` in ra như cũ)

Sau: `ruff check dump_xlsx.py` → All checks passed! (output thật); `ast.parse` → syntax ok.

Toàn repo `uv run ruff check --output-format concise .`:
```
benchmark\vision\accuracy\run.py:292:101: E501 Line too long (104 > 100)   [sẵn có, không sửa]
Found 1 error.
```
(lần chạy cuối, sau khi các file đã add vào graph, xuất hiện thêm 1 lỗi ở file sản phẩm đang được be-developer sửa song song:
`apps\control-plane\application\checklist_resolve.py:13:1: I001 Import block is un-sorted` → tổng "Found 2 errors". Không đụng file này. Người sửa control-plane cần chạy `uv run ruff check --fix apps/control-plane/application/checklist_resolve.py`, hoặc tự sắp import.)

## F-4: hgraph
Đã chạy `hgraph add` (output thật):
```
Đã thêm 67 file vào docs/graphs/checklist-upload.md (tổng 130).   (64 spec checklist-specs + runs.py + temporal.py + tests/test_run_use_cases.py)
Đã thêm 1 file vào docs/graphs/playwright-vision-worker.md (tổng 47).   (contract.spec.ts)
Đã thêm 3 file vào docs/graphs/vision-dashboard.md (tổng 40).   (app-shell-state.ts, app-shell.test.ts, app-shell.tsx)
```
Chọn graph dashboard: `hgraph which` cho thấy `app-shell.tsx` là khung của `layout.tsx` (mọi trang dùng chung). Theo chỉ dẫn, đưa vào `vision-dashboard`.

Thêm (file thật untracked còn lại):
```
Đã thêm 1 file vào docs/graphs/vision-exploration.md (tổng 69).   (tests/test_temporal_worker_concurrency.py; test cho temporal_worker.py, graph đang sở hữu source này)
Đã thêm 2 file vào docs/graphs/playwright-vision-worker.md (tổng 49).   (workers/playwright/src/execute-results.spec.ts, execute-results.qa.spec.ts; import ./execute.js)
```

`hgraph sync` không chạy (theo chỉ dẫn). Không sửa tay file graph.

`hgraph check` (output thật):
```
hgraph check — 10 graph, 707 file source
✔ Không có vấn đề.
exit 0
```

`hgraph check --changed --max 0` (output thật, lưu tại `plan/20261201-0310-fix-checklist-p11/reports/hgraph-changed-after.txt`):
```
File vừa đổi: 164
✖ [uncovered-changed] file vừa đổi/mới nhưng chưa thuộc graph nào
  plan/20261129-0856-checklist-upload/qa/phase-11/live-a9.mjs
  plan/20261129-0856-checklist-upload/qa/phase-11/live-b.mjs
  plan/20261129-0856-checklist-upload/reports/survey/input/dump_xlsx.py
exit 1
```

Phân loại 164 file còn lại trong `--changed` (trước: 71 file thật + cảnh báo giả):
- 21 file tracked đã sửa, prefix `auto-at-ui/...`: cảnh báo giả. Git root là `agent-at/`, nên `--changed` gửi path có prefix `auto-at-ui/` và không khớp graph. Kiểm bằng `hgraph which` trên từng path đã bỏ prefix: 21/21 đều ✔ đã thuộc graph (0 file ✖).
- 140 file còn lại (tracked đã sửa hoặc đã nằm trong graph): đã ✔ thuộc graph, không báo lỗi.
- 3 file thật untracked chưa thuộc graph, KHÔNG thêm, lý do:
  - `plan/.../qa/phase-11/live-a9.mjs`, `live-b.mjs`: script QA một lần của phase 11, nằm trong `plan/`, không phải code sản phẩm; không có graph nào sở hữu `plan/`. Gắn vào graph sản phẩm sẽ làm sai graph.
  - `plan/.../reports/survey/input/dump_xlsx.py`: script khảo sát của plan (đã sửa lint ở F-3), cùng lý do.
  - Gate `--changed` vì vậy còn exit 1. Cần một trong: (a) plan owner chốt đưa `plan/` ra khỏi phạm vi quét, hoặc (b) xoá/`.gitignore` các script này khi đóng phase. Quyết định không thuộc phạm vi task này.
- Lưu ý: `workers/playwright/src/execute-results.ts` (tracked, không đổi) hiện chưa thuộc graph nào. Không nằm trong changed nên không chặn gate; ghi nhận để graph sau xử lý.

## Phạm vi file đã đụng
- sửa: `plan/20261129-0856-checklist-upload/reports/survey/input/dump_xlsx.py` (F-3)
- graph qua hgraph add: `docs/graphs/checklist-upload.md`, `docs/graphs/playwright-vision-worker.md`, `docs/graphs/vision-dashboard.md`, `docs/graphs/vision-exploration.md`
- không đụng code sản phẩm; không commit; không stash; không sync.

## GRAPH_UPDATE
- graph đã cập nhật: checklist-upload, playwright-vision-worker, vision-dashboard, vision-exploration
- file mới đã đưa vào graph: 67 + 1 + 3 + 1 + 2 file như liệt kê ở trên
- `hgraph check --changed`: exit 1, còn 3 file plan/ (lý do ở trên)

## Kết quả kiểm
- ruff dump_xlsx: 10 lỗi → 0
- ruff repo: 1 lỗi sẵn có (run.py:292) + 1 lỗi mới ở file sản phẩm đang được sửa song song (checklist_resolve.py:13)
- hgraph check: sạch (exit 0)
- hgraph check --changed: exit 1, còn 3 file plan/ không thuộc graph nào (không phải file sản phẩm; để plan owner quyết)
