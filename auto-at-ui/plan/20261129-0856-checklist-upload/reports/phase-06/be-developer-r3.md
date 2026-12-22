STATUS: DONE (oracle: 0 mismatches / 60 ô trên hai trang; một lô resolve bị treo tới 65 s ở lần chạy đầu, xem mục 4)

CONTEXT_CHECK
- conventions: `AGENTS.md`, `docs/code-standards.md`, ADR-049 (đã đọc ở r1/r2); lượt này chỉ chạy stack, không sửa mã repo.
- graphs: không đổi (không sửa file repo).
- blast radius: không có thay đổi mã. Đã dùng API local (header auth), `psql` chỉ đọc qua `docker exec`, không compose up/build/restart, không mongchiton, không `.env`.

## 1. Oracle trên stack (control-plane r2, DB ở alembic `e2a4c6d8f0b1`)
Project `377156b4-b507-4b19-b8c1-2e51f0bfbbc2`. Lệnh (từ `auto-at-ui/`):
```
PYTHONIOENCODING=utf-8 uv run python "C:\Users\hen\AppData\Local\Temp\claude\920469b1ee901aec\69186dfd-f28c-4478-b9ba-08f8dec58470\scratchpad\p6-stack\stack_oracle.py" --project-id 377156b4-b507-4b19-b8c1-2e51f0bfbbc2 --page correct
... --page broken
```
Output đầy đủ: `stack-correct.txt`, `stack-broken.txt`, `stack-db-checks.txt` cùng thư mục báo cáo.

| Trang | Checklist | Approval | Run chấm điểm | Kết quả | So oracle |
| --- | --- | --- | --- | --- | --- |
| `/checklist` | `ca7b43ce-e3e7-4f45-9625-4b76ba4268fa` | `1f6b76b8-8f19-4a9d-9384-c977096ad2f9` | 10 (`d6c94159-24ca-45d7-99c1-fe4fa3354027`, `248c89d9-…`, `d67a3eda-…`, `24bffc71-…`, `874f0db1-…`, `1b6bec8a-…`, `bbc8d82b-…`, `a37e21fa-…`, `cfd9a7f4-…`, `77e81342-…`) | pass 24, na 2, error 4 | 0 lệch / 30 ô |
| `/checklist-broken` | `603eb6fa-8e40-42d2-b7d1-1ff5fd90f40a` | `1f0a8de4-caa0-442c-ba3b-e09189fd9a09` | 10 (`fa30df58-57ac-4f25-b2c1-e9313538433f`, `a25993b9-…`, `26682651-…`, `8c2a4035-…`, `f97f5a76-…`, `d87f4f1e-…`, …) | pass 14, fail 8, error 6, na 2 | 0 lệch / 30 ô |
Danh sách đầy đủ id run ở `stack-*.txt` (dòng `runs 10 [...]`). Cả hai trang, cả hai viewport; dòng đối chứng `two-matches` và `absent-element` ra `error target_unresolved` ở mọi ô (cả hai trang); `menu-promotions` ra `pass` trên `/checklist`, `error` trên `/checklist-broken`; các dòng lỗi cố ý ra `fail`; hover × mobile ra `na`; `late-banner` (hiện sau 500 ms) ra `pass`.

Kiểm thêm (psql chỉ đọc + API):
- Cổng: không gửi `accept_unresolved` -> 409 `unresolved_rows` với `row_nos` `[12, 13]` (correct) và `[5, 12, 13]` (broken); gửi đúng danh sách -> 200. Tác giả (actor tải lên) tự duyệt -> 409 `reviewer_is_author`; người duyệt `p6-reviewer` khác actor.
- `pass`/`fail` có `run_id` và `test_name` null: **0** (cả hai checklist). Mọi ô `pass`/`fail`/`error` có run đều có `artifact_id` ảnh (cột `shot True`); ô `na` thì không.
- Dòng `agent`: oracle không có dòng agent (0 `agent_rows`, 0 phiên `visual_exploration_sessions` trong 3 giờ qua) nên không thể kiểm trên stack; phần "agent không bao giờ pass" chỉ được phủ bằng test đơn vị (`test_a_start_creates...`: ô agent `not_run`/`manual`).
- Triage/báo cáo cho run chấm điểm: **0** event `triage:*`/`run-report:*` trên 20 run chấm điểm.
- `plan_snapshot`: có ở cả hai approval, `plan_hash` trong snapshot = `plan_hash` của approval, 15 dòng, `accept_unresolved` `[12, 13]` và `[5, 12, 13]`, `analysis` = claude_cli / claude-opus-5-5 / prompt_version có; `git_sha` null kèm lý do (chưa đặt `GIT_SHA`). Audit: `checklist.approved:accept_unresolved=2:88788e32b394`, `...=3:8f48262ba532`, `checklist.run.requested:...` mỗi approval 1 dòng (POST runs lần hai cùng key trả `replayed = True`, cùng run).
- Chạy lại cùng key: `replayed = True`, cùng danh sách run.
- `blocked_external_origins` mọi run chấm điểm = `[]` (fixture nội bộ).

## 2. Tiền tố `Error: ` trên worker thật
Xác nhận: `error_message` thật của test lỗi cố ý là `Error: AUTOAT_ASSERT Timed out 2000ms waiting for expect(locator).toHaveAttribut...`. Nhờ nhận tiền tố `Error: ` mà 8 ô `fail` trên `/checklist-broken` ra `fail` (`assertion_failed`), không phải `error test_failed`. Nếu theo đúng chữ "bắt đầu bằng AUTOAT_ASSERT" thì cả 8 ô sẽ sai. Nên cập nhật chữ trong plan/ADR-049 (mục 4) thành "sau tiền tố tuỳ chọn `Error: `". 6 ô `error` của trang broken đều mã `target_unresolved`.

## 3. Lệch oracle
Không có. Không sửa mã.

## 4. Thời lượng lô và lần treo
Thời lượng run chấm điểm (giây, từ `started_at` đến `completed_at`), 20 run của hai checklist: correct 7,6 đến 12,7 (nhiều nhất lô 4 ở trang broken 19,9); broken 6,3 đến 20,4. Tất cả dưới 60 s (lớn nhất 20,4 s). Xem bảng trong `stack-db-checks.txt`.
Run resolve: 29 run ở hai checklist cuối 4 đến 21 s.
Sự cố: lần chạy đầu `--page correct` (checklist `a24ba828-eade-419a-b5d8-d2c05dd2d9b0`, đã bỏ, không có approval, không có run chấm điểm) có 1 run resolve (`a619b1df-6073-446a-8367-ed8b7418920a`, lô 4 mobile) bị worker kill ở 65,1 s (`Browser run exceeded 65000ms`), nên 4 dòng mobile ra `resolve_missing` và cổng chặn 10, 11, 12, 13. Cùng spec chạy lại 3 lần sau đó đều xong dưới 10 s. Nguyên nhân không xác định được (treo ngẫu nhiên của trình duyệt/worker khi 2 run chạy đồng thời; không có log chính sách). Đây là rủi ro hạ tầng của phase 5 (kill ở 65 s mất toàn bộ kết quả lô), không phải lỗi của phase 6; hệ quả phía phase 6 đã đúng: cổng chặn đúng các dòng `resolve_missing` thay vì cho qua. Đề nghị phase 12 giữ `only_failed_batches`/resolve lại khi gặp trường hợp này.
Checklist thứ hai bị bỏ giữa chừng: `0ba821c8-a35e-4cd7-a548-9f4c27f8d7a1` (broken, lần đầu, script gửi nhầm `accept_unresolved` chứa dòng `attribute_literal` -> API trả đúng 422 `accept_unresolved_invalid` `[8]`; đã sửa script loại `attribute_literal`). Không có approval, không có run chấm điểm.

## 5. Sửa script
`stack_oracle.py` (scratchpad): loại dòng `attribute_literal` khỏi `accept_unresolved` (nó miễn cổng, gửi vào bị 422 đúng như thiết kế).

## 6. Chưa kiểm / mở
- Dòng `agent` trên stack: oracle không có; chưa kiểm (phase 9).
- `git_sha` đang null (cần `GIT_SHA` cho `control-plane`).
- Acceptance 10 (mongchiton), xuất xlsx, dashboard: ngoài phase này.
- Dữ liệu còn trong DB local: 4 checklist (`a24ba828…`, `ca7b43ce…`, `0ba821c8…`, `603eb6fa…`), hai approval, 20 run chấm điểm + 40 run resolve.

NEEDS_PERMISSION: không cần.

GRAPH_UPDATE
- graph đã cập nhật: không cần — không thêm/xoá file, không đổi import.
- file mới đã đưa vào graph: không.
- hgraph check --changed: không chạy lại (không sửa repo); kết quả r2: chỉ uncovered-changed đã biết.
