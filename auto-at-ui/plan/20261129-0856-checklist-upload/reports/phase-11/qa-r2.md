STATUS: PASS

QA VERDICT: PASS

Phase 11 QA r2, 2026-12-01 (cục bộ, fixture `task-target`, không chạm mongchiton.vn; không restart/rebuild container, không sửa code sản phẩm). Bảng ca và phán quyết acceptance gộp r1+r2: `qa/phase-11/test-report.md` mục r2 (ca F1-r2-1..4, RK1-r2, F2-r2-2, F3-r2, F4-r2, HQ-r2-1..3).

## F-1 — PASS (stack)
Checklist broken `ce697034…`: resolve 104 s → duyệt (hash da6c3ed5) → `PUT /rows` đổi dòng 4 → `POST /runs` 409 `plan_changed` → `PUT /rows` hoàn tác → `POST /resolve` 0,3 s → `POST /decision` cùng hash 200 `replayed:true`, state `approved` → `POST /runs` 202 (20 run), `done` 20/20 `{pass 14, fail 16, na 2, error 8, manual 4}` (như r1).
Ca âm: người tạo duyệt lại 409 `reviewer_is_author`; đổi sang plan B (aaf4fdc1) rồi duyệt hash cũ 409 `plan_changed`, `POST /runs` 409 `plan_changed`; đưa về A thì duyệt lại lại về `approved`. Output: `.pytest-artifacts/phase-11/f1-{setup,replay,run,neg}.txt`.

## F-2 — PASS (stack) / huỷ queued: test tự động + đọc code
Checklist 196 dòng `a940def6…` (đổi `confidence` dòng 5 → hash 6b45d0a2), 2 run đồng thời, 200 run mỗi pha:
| Pha | Thời gian thật | Hạn tính ra (600 + ceil(200/2)×30) | Kết quả |
|---|---|---|---|
| Resolve | 927,5 s | 3600 s | `running` giữ qua mốc 600 s, `completed` khi 0 queued; 22 dòng đối chứng phải `accept_unresolved` (two-matches/absent-element) |
| Chạy chấm điểm | 1124,9 s | 3600 s | `{pass 306, na 22 hover_on_mobile, error 64 target_unresolved}` |
0 ô `run_timeout`, 0 `resolve_missing` (grep trên kết quả và `/rows`). 64 ô `error` toàn ở dòng oracle mong `error` (`two-matches`, `absent-element`, `items-unmatched`). Sau `done` không còn run `queued`. So r1 (170 `run_timeout` ở 610,5 s): đã hết.
Huỷ run `queued` khi chốt quá hạn: không làm trên stack (đổi `CHECKLIST_RUN_SECONDS_EACH` cần restart, bị cấm). Dựa vào test của dev trên DB thật (nằm trong 99/99 pass bên dưới: `test_a_checklist_closed_past_its_deadline_cancels_the_runs_still_queued`, hạn theo khối lượng, resolve quá hạn) và đọc `checklist_execution.py:193` (`cancel_queued`: chỉ huỷ run `queued`, khoá idempotency `checklist-overdue:{run_id}`, bỏ qua `RunStateError`) và `config.py:183` (`checklist_deadline_seconds`).
Lưu ý (không FAIL): mỗi pha ~15–19 phút cho 196 dòng, chờ lâu nhưng không timeout.

## F-3 — PASS
`uv run ruff check .` → `Found 1 error`: `benchmark/vision/accuracy/run.py:292` E501 (104 > 100). `git show HEAD:auto-at-ui/benchmark/vision/accuracy/run.py` không có dòng nào >100; file có 16 dòng thêm chưa commit của user → lỗi không có ở HEAD, ngoài plan. 10 lỗi `dump_xlsx.py` đã hết.

## F-4 — PASS (cảnh báo giả/được giải thích)
`hgraph check`: "10 graph, 707 file source — ✔ Không có vấn đề." `hgraph check --changed` (`hgraph-changed-r2.txt`): chỉ `uncovered-changed` 24 mục = 21 đường dẫn tiền tố `auto-at-ui/` (đã chạy `hgraph which` từng file: cả 21 thuộc graph, ví dụ `runs.py`/`temporal.py`/`tests/test_run_use_cases.py` → checklist-upload, `app-shell*` → vision-dashboard, `contract.spec.ts` → playwright-vision-worker) + 3 script trong `plan/` (`qa/phase-11/live-a9.mjs`, `live-b.mjs`, `reports/survey/input/dump_xlsx.py`; script QA/khảo sát, không phải code sản phẩm). 64 spec mẫu và các file thật đã vào graph.

## Hồi quy — PASS
Postgres tạm `qa2-pg` (cổng 55437) + container `qa2-pytest` (mount repo `:ro`, venv `uv`, `CODEX_BRIDGE_ENABLED=false`), 0 DB skip:
- `test_checklist_runs_routes + execution + resolve`: `99 passed in 57.89s`, 0 skip (`r2-pytest-A.txt`).
- `tests/test_checklist_*.py + test_qa_p0*.py + test_run_use_cases + test_temporal_cancellation + test_config`: `2 failed, 1016 passed, 4 skipped, 3 xfailed in 289.11s`. 2 failed đều không phải lỗi sản phẩm: `test_checklist_bridge::test_a_real_claude_process…` (cần tiến trình claude thật; dev cũng gặp) và `test_checklist_phase10_qa::test_qa_dump_sources_for_the_worker_check` (`OSError: Read-only file system` vì QA mount `:ro`; test chỉ ghi spec mẫu ra `.pytest-artifacts/phase-10`; dev chạy xanh trên mount ghi được). 4 skip: 3 `node is not installed`, 1 `CHECKLIST_SAMPLE_XLSX` (không phải skip DB). Một lần chạy lại hai file trên đã xác nhận cùng 2 failed.
- Oracle `/checklist` sau F-2: PUT đổi confidence (hash 8e811d1e→bc3e647c), resolve 95,7 s, duyệt, chạy 122,6 s: 40/40 `ok`, `MISMATCHES 0 worker_busy_cells 0`, `{pass 32, na 2, error 6, agent_advisory 1, manual 3}` (`compare-correct-r2.txt`).

## Phán quyết acceptance (gộp r1+r2)
1 PASS, 2 PASS, 3 PASS (F-1), 4 PASS, 5 PASS, 6 PASS, 7 PASS, 8 PASS tự động — mở tay LibreOffice/Excel CHƯA làm (việc người kiểm tay, không có `soffice`), 9 PASS, 10 chờ phase 12, 11 PASS (F-3 chỉ còn lỗi sẵn có ngoài plan; F-4 sạch trừ cảnh báo giả).

GRAPH: `hgraph check` → "10 graph, 707 file source — ✔ Không có vấn đề." `hgraph check --changed` → 24 mục giải thích ở F-4 (cảnh báo giả đã xác minh bằng `hgraph which`).
Đã test: r2: 11 ca (F1×4, RK1, F2 huỷ queued, F3, F4, HQ×3) — pass 11 / fail 0.
Chưa test được:
- Mở xlsx bằng LibreOffice/Excel (acc 8) — cần người kiểm tay.
- Huỷ run `queued` quá hạn trên stack — không đổi được `CHECKLIST_RUN_SECONDS_EACH` khi cấm restart; chỉ test dev + đọc code.
- Acc 10 — chờ phase 12. Ca file thật `CHECKLIST_SAMPLE_XLSX`, `test_checklist_bridge` thật — như r1.
Stress test: đã làm (196 dòng, 200 run mỗi pha) — là phép đo F-2.

## Dọn dẹp
`docker rm -f qa2-pytest qa2-pg` xong (`docker ps -a | grep qa2` = 0). Không tiến trình nền. Dữ liệu stack: checklist broken/correct/big đổi plan và chạy lại (state `approved`/`done`), phiên agent 1 trên fixture.

Tài liệu: `plan/20261129-0856-checklist-upload/qa/phase-11/test-report.md` (mục r2), `qa/phase-11/test-cases.md`, báo cáo này; script `.pytest-artifacts/phase-11/{f1,f2}.py` và output `f1-*.txt`, `f2-resolve.json`, `results-big-r2.json`, `compare-correct-r2.txt`, `r2-pytest-{A,B}.txt`, `hgraph-changed-r2.txt`.
