# Phase 7 — test cases (13 AC của plan.md)

Đường dẫn evidence tính từ thư mục plan. Kết quả đã đối chiếu ngày 2026-12-20.

| ID | AC | Kiểm chứng / lệnh | Mong đợi | Thực tế | KQ |
|---|---|---|---|---|---|
| TC-01 | 1 | `docker compose config -q` (4 file -f + profile claude); liệt kê service/volume; `grep -rIl -i temporal` với loại trừ chuẩn; grep `temporalio` pyproject/uv.lock | exit 0, không service/volume `temporal*`, grep chỉ trả file trong danh sách cố định | exit 0; không service/volume temporal (`reports/phase-07/compose-ac1.txt`; còn image cũ `auto-at-ui-temporal-worker` = nợ). grep trả 20 file, đều thuộc danh sách (ADR lịch sử + 053, milestone, docs/plans, hoppscotch, test_config, test_observability_compose, test_qa_p13_review_guards, test_run_dispatch). `temporalio` không còn | PASS |
| TC-02 | 2 | `run-live.sh ac2` | run về cuối < 10 s, verdict như baseline, event dispatch+completed, outbox attempts=1, published_at != null | `evidence/ac2.txt` 14 pass / 0 fail | PASS |
| TC-03 | 3 | `run-live.sh ac3` (6 run, trần 2, run >= 5 s; đối chứng trần 6) | max_overlap == 2; đối chứng > 2; cả 6 cuối | `evidence/ac3.txt` 10/0 | PASS |
| TC-04 | 4 | `run-live.sh ac4` dừng playwright-worker | 3 lần thử, backoff 1 s/2 s, attempt event, attempts=3, last_error RunnerUnavailableError, errored `runner_unavailable`; runner `failed` thì attempts=1 | lần 1: 14/2 (script đo T ở lần 3 = 10,01 s — lỗi đo, `ac4-first-run.txt`); rerun `ac4.txt` 16/0 (gap 6,05/7,05 s) | PASS |
| TC-05 | 5 | `run-live.sh ac5` + unit test | payload sai / RunStateError: 0 retry, published_at đặt, `dispatch_rejected`; run đã cuối chỉ `complete` | `evidence/ac5.txt` 7/0; unit trong `tests/test_run_dispatch.py` (pass ở g03) | PASS |
| TC-06 | 6 | `run-live.sh ac6` | 1199 s gửi, 1201 s không (`dispatch_deadline_exceeded`), thiếu requested_at lấy created_at | `evidence/ac6.txt` 17/0 | PASS |
| TC-07 | 7 | `run-live.sh ac7` | hủy queued không gửi + /cancel đúng run_id; hủy đang chạy không bị ghi đè; hủy 2 lần ok | `evidence/ac7.txt` 16/0 | PASS |
| TC-08 | 8a/b/c | `run-live.sh ac8a ac8b ac8c` | kill worker -> đúng 1 completed, attempts=2, trong 60+30+thời lượng; lease chết nhận lại; passed + published_at NULL chỉ complete | 6/0, 5/0, 6/0 (`ac8a/b/c.txt`) | PASS |
| TC-09 | 9 | `pytest tests/test_outbox_claim.py tests/test_qa_p01_outbox_claim.py` trên Postgres thật | 0 skipped, pass | 77 passed, 0 skipped (`qa-r1-output/pytest-ac9-claim.txt`); g03 chạy lại cùng file pass | PASS |
| TC-10 | 10 | Lane khác: pytest g00-g03; `run-live.sh ac10`; vision live | lane triage/report/generation/vision/checklist pass; event triage/report được xử lý; log vào ClickHouse service mới | pytest lane pass (xem TC-12); `ac10.txt` 5/0; vision v4 sống: không chạy (không bắt buộc, không tính FAIL) | PASS |
| TC-11 | 11 | `alembic upgrade head` / `downgrade e2a4c6d8f0b1` / `upgrade head` DB tạm; `alembic heads` | đều xong, 1 head | lượt QA trước: pass (qa-r1.md.log 01:00:40–01:01:13), DB tạm đã drop | PASS |
| TC-12 | 12 | ruff; pytest file mới/sửa + hgraph impact (130 file, 4 nhóm) với `-rs`; `hgraph check` | ruff chỉ lỗi cũ run.py:292; skipped chỉ 41 instance ở baseline; hgraph exit 0 | ruff: 1 lỗi `benchmark/vision/accuracy/run.py:292:101` (cũ). Skipped 15+21+5+0 = 41, đúng từng dòng baseline. hgraph check exit 0, file `??` đều nằm trong graph. Pytest fail: xem test-report (flake môi trường, có đối chứng cây gốc) | PASS (kèm bất thường ghi rõ) |
| TC-13 | 13 | đọc `docs/adr/053-postgres-run-dispatch.md`, đầu ADR-002-local-temporal, README | 053 tồn tại, 002 Superseded, README không còn Temporal | 053 có; 002 `Status: Superseded by ADR-053`; `grep -i temporal README.md` rỗng | PASS |
