QA VERDICT: PASS (hành vi); cổng graph còn đúng một việc do phiên chính làm, xem mục 5

# QA phase 1 — Schema và repository claim/lease (vòng 1)

Ngày 2026-12-19. Tester độc lập với developer; cây làm việc chưa commit (nền `fc11b15`).

## 1. Môi trường
- Windows 11, host `uv run pytest`, Postgres 17 fixture (container `agent-task-fixture-postgres`, proxy host 55800, plugin `pgredirect`). Lệnh: `CODEX_BRIDGE_ENABLED=false PYTHONPATH=<scratchpad> uv run pytest --basetemp=.pytest-artifacts/p1-qa-<n> -p no:cacheprovider -p pgredirect -rs -q <file...>`.
- Proxy sống suốt phiên: không có dòng `SKIPPED`. Mọi nhóm `skipped = 0` (với `-rs`).
- DB `auto_at` ở `auto-at-ui-postgres-1` không bị đụng: migration CLI chạy trên DB tạm `p1_alembic_qa1` (tạo và `DROP ... WITH (FORCE)` bằng `p1_tempdb.py`, đã xác nhận "drop ok").

## 2. Kết quả automation

| Nhóm | Lệnh (rút gọn) | Kết quả |
|---|---|---|
| QA bổ sung | `tests/test_qa_p01_outbox_claim.py` | **38 passed**, 5 lần chạy độc lập (lần 1, cùng DEV, lần 3, 4, 5 sau khi format): đều xanh, không flaky. Ví dụ: `38 passed, 8 warnings in 52.90s` |
| QA + DEV | `tests/test_qa_p01_outbox_claim.py tests/test_outbox_claim.py` | `77 passed, 16 warnings in 97.68s` (DEV 39 + QA 38) |
| Yêu cầu của phiên chính | `tests/test_outbox_publishing.py tests/test_run_routes.py tests/test_checklist_analyzer.py tests/test_activity.py` | `36 passed, 1 warning in 10.19s` (gồm cả `test_create_run_commits_run_audit_and_outbox_atomically`, test mà developer báo fail vì DB local chưa migrate: giờ pass sau khi phiên chính migrate) |
| Hồi quy DB B | persistence_schema, create_run, vision_migration_compatibility, temporal_cancellation, run_repository, run_report_repository, checklist_execution, checklist_resolve, run_domain, run_use_cases, reporting_routes, generation_event_processor, checklist_analysis_routes, vision_handoff_repository, temporal_worker_concurrency | `151 passed, 12 warnings in 103.90s` |
| Hồi quy DB C | telemetry, checklist_upload, checklist_runs_routes, checklist_routes, agent_runtime, catalog_routes, vision_results, codex_bridge_repository, vision_live_persistence | `203 passed, 24 warnings in 363.84s` |

Tổng đã chạy thật: 38 (QA) + 39 (DEV) + 36 + 151 + 203 = **467 test instance, pass 467, fail 0, skipped 0**.
`test-cases.md` liệt kê 62 dòng case (mỗi dòng có thể là nhiều test instance do parametrize); mọi dòng PASS.

## 3. Migration (AC 11), output thật từ CLI trên DB tạm
```
$ alembic heads                 -> c7d9e1f3a5b8 (head)                                   exit=0
$ alembic upgrade head          -> ... Running upgrade e2a4c6d8f0b1 -> c7d9e1f3a5b8, outbox claim and lease columns for the run dispatch queue   exit=0
$ alembic current               -> c7d9e1f3a5b8 (head)
$ alembic downgrade e2a4c6d8f0b1 -> Running downgrade c7d9e1f3a5b8 -> e2a4c6d8f0b1, outbox claim and lease columns ...   exit=0
$ alembic current               -> e2a4c6d8f0b1
$ alembic upgrade head          -> Running upgrade e2a4c6d8f0b1 -> c7d9e1f3a5b8 ...      exit=0
$ alembic current               -> c7d9e1f3a5b8 (head)
$ alembic heads                 -> c7d9e1f3a5b8 (head)                                   (đúng 1 dòng)
```
(Chạy bằng `DATABASE_URL=postgresql://...:55800/p1_alembic_qa1`; upgrade bắt đầu từ DB trống nên đi cả chuỗi từ `initial control plane schema`, xác nhận lệnh không trỏ vào `auto_at`.)
Test M04 và M05 bổ sung: dữ liệu legacy (80 dòng) còn nguyên qua up/down/up; model và schema đã migrate khớp nhau (`compare_metadata`), có đối chứng âm.

## 4. Đánh giá theo tiêu chí xong của phase
- [x] Migration up/down/up trên DB tạm, `alembic heads` = 1 (mục 3).
- [x] `tests/test_outbox_claim.py` pass, `skipped = 0`; test hiện có chạm `repositories.py`/`ports.py` pass (mục 2).
- [x] AC 9: hai vòng claim đồng thời trên Postgres thật, đã thêm các tình huống chưa có (tranh lease hết hạn × 40, xả hàng đợi 6 thread × 40 event, complete vs claim đồng thời).
- [x] Lane khác: `list_unpublished` không trả requested, vẫn trả đủ 7 loại khác kể cả dòng mang cột claim; `LIMIT` không bị requested ăn; `mark_published`, `get_by_idempotency_key` không đổi.
- [x] `fail_dispatch`: `errored` + activity event với `reason_code`, `result` NULL, từ chối run đã kết thúc, idempotent, version lệch, race với `cancel` cả hai chiều, nguyên tử với rollback.
- [x] `ruff check` sạch trên file mới và trên `apps migrations tests/test_outbox_claim.py tests/test_qa_p01_outbox_claim.py`.
- Stress test: đã làm ở mức tương xứng (xả 40 event bằng 6 thread, 40 + 60 + 25 vòng tranh chấp, EXPLAIN 12 000 dòng). Không cần tải lớn hơn: người tiêu thụ chỉ có 1 process với trần đồng thời 2 và hàng đợi nhỏ.
- Test "tái hiện bug cũ": không áp dụng (phase là tính năng, không phải fix).

## 5. Cổng graph (`hgraph check --changed`), output thật
```
hgraph check — 11 graph, 776 file source
File vừa đổi: 7
✖ [uncovered-changed] file vừa đổi/mới nhưng chưa thuộc graph nào
  auto-at-ui/apps/control-plane/domain/ports.py
  auto-at-ui/apps/control-plane/domain/runs.py
  auto-at-ui/apps/control-plane/infrastructure/persistence/models.py
  auto-at-ui/apps/control-plane/infrastructure/persistence/repositories.py
  tests/test_qa_p01_outbox_claim.py
exit=1
$ hgraph check     -> ✔ Không có vấn đề.   exit=0
```
- 4 file `apps/...` (ports/runs/models/repositories): `ports.py`, `models.py`, `repositories.py` đã thuộc graph `vision-exploration` (`hgraph check` không `--changed` sạch); đây là false positive đã biết khi cây chưa commit (tiền tố `auto-at-ui/`). `domain/runs.py` thật sự chưa thuộc graph nào (developer đã ghi nhận, phase 2 thêm vào graph `run-dispatch`).
- `tests/test_qa_p01_outbox_claim.py` là file QA mới, chưa vào graph. Tôi không được thêm file nào ngoài file test, nên để phiên chính chạy: `hgraph add vision-exploration tests/test_qa_p01_outbox_claim.py` (trong `auto-at-ui/`), rồi `hgraph check` (không `--changed`) exit 0.

## 6. Ghi chú / rủi ro cho các phase sau (không chặn)
1. `renew_lease`/`complete`/`release_for_retry` coi chủ là `claimed_by == worker AND published_at IS NULL`, không kiểm hạn lease. Phase file viết "claimed_by khác hoặc hết hạn". Developer đã ghi rõ chọn khác và có test. Kết quả đã kiểm: an toàn, vì worker mới claim thì đổi `claimed_by` nguyên tử (QA D05, R02). Hệ quả cho phase 2: worker mất lease do treo lâu vẫn hoàn tất được nếu chưa ai nhận lại; muốn nghiêm hơn thì thêm `lease_expires_at > now` vào `_update_owned`.
2. `fail_dispatch` idempotent chỉ nhìn `run.status` trong bộ nhớ: nếu phase 2 đưa vào đối tượng run đọc từ trước, mà trong DB run đã `errored` cùng lý do, kết quả là `ConcurrentRunUpdateError` chứ không phải no-op. Phase 2 phải đọc lại run ngay trước khi gọi (đúng như developer ghi ở điểm 7 của mục "Quyết định thiết kế").
3. `lease_seconds` âm hoặc 0 không bị chặn (0 hợp lệ và có test C10). Chỉ phase 2 gọi, cấu hình mặc định 60, không có đường nhập từ ngoài.
4. `_update_owned` không lọc theo `event_type`; vô hại vì `claimed_by` chỉ được ghi bởi `claim_next_run_event` (chỉ requested).
5. Triển khai: từ phase 1, mọi dòng `test.run.requested.v1` chưa published bị `PublishOutbox` bỏ qua (đúng ý) nên image build giữa phase 1 và 3 không gửi run mới. Bước đặt lại `published_at` cho run `queued` của phase 4 có cơ sở: M04 chứng minh dòng legacy chưa published được claim sau migrate.
6. `uv run ruff format --check tests/test_outbox_claim.py` báo file chưa format theo ruff format (file của developer, không phải lỗi `ruff check`). Tôi đã format file QA. Mức nhẹ, tuỳ phiên chính.

## 7. Chưa test được
- Chạy toàn bộ 128 file baseline: không đủ trần thời gian và baseline cần 8-39 phút mỗi nhóm; đã chạy 31 file chạm `outbox_events`/`TestRun`/`repositories.py`. Chạy hết ở phase 7.
- Đường chính end-to-end (tạo run qua API, Playwright worker, activity event `dispatch`/`completed`): chưa nối process ở phase 1, thuộc AC 2-8, phase 3-4.
- Không chạy docker (QA không có), không rebuild stack; không đo `EXPLAIN` trên DB `auto_at` thật (chỉ trên DB fixture 12 000 dòng, theo yêu cầu không đụng DB thật).
- `hgraph check --changed` chưa sạch hoàn toàn (mục 5); cần phiên chính chạy một lệnh `hgraph add`.

## 8. Tài liệu và file
- `plan/20261219-1258-replace-temporal/qa/phase-01/test-cases.md`
- `plan/20261219-1258-replace-temporal/qa/phase-01/test-report.md` (file này)
- `tests/test_qa_p01_outbox_claim.py` (38 test, file mới duy nhất QA thêm; không sửa code sản phẩm)
