---
title: "Thay Temporal bằng hàng đợi trong Postgres"
status: in_progress
created: 2026-12-19
slug: replace-temporal
auto_continue: false
progress_url: "https://claude.ai/artifact/PZUSx889GfzkuQYH3UoDt1"
---

# Thay Temporal bằng hàng đợi trong Postgres

Trang phạm vi và luồng đã duyệt: https://claude.ai/artifact/CbCVQtnfQg9ZPwtLPCxrYC (nguồn: `impact.html`).
Khảo sát: `reports/survey/be-developer.md` (mọi khẳng định có `file:line`; **đọc mục 0 và mục 2b/2d trước khi cook**).

## Quyết định đã duyệt (user, 2026-12-19)

1. **Hướng thay:** phương án A, hàng đợi trong Postgres có claim + lease. User đã hỏi về Celery; đã so sánh và chọn A (Celery cần thêm `celery` + `redis`, service mới, phục hồi chậm hơn do `visibility_timeout`, hủy yếu). Không làm lại câu hỏi này.
2. **K1:** run hết retry hoặc quá deadline được ghi `errored` kèm mã lý do an toàn (đường riêng `fail_dispatch`, không tạo `TestExecutionResult` giả).
3. **K2:** cắt hẳn, không chạy song song hai bên.
4. **K3:** retry tường minh: chỉ `RunnerUnavailableError`, `ConcurrentRunUpdateError`, lỗi DB/mạng. `ValueError`, `LookupError` cùng họ không retry. Runner trả `failed` không bao giờ retry.
5. **K4:** đổi tên service `temporal-worker` thành `job-worker` và module thành `job_worker.py` ở phase 5 riêng; khoá env mới là `RUN_DISPATCH_*` (thêm từ phase 2). Thư mục `workflows/` giữ tên.
6. **K5:** user duyệt sửa `AGENTS.md:76,82` và `docs/code-standards.md:15` (chỉ bỏ chữ Temporal ở 76; sửa 82 cho đúng hiện trạng). Làm ở phase 6.

Mặc định đã chọn (nói nếu muốn đổi): không thêm trạng thái `running`; lease 60 giây, gia hạn mỗi 20 giây; giữ `source="workflow"` ở activity event; không màn hình dashboard mới; không chặn `/execute` trùng ở Playwright worker (nợ có sẵn); không gỡ Redis; xoá volume `temporal-postgres-data` và image Temporal chỉ sau khi hỏi lại user ngay trước lệnh.

## Contract

**Outcome.**
1. Stack không còn Temporal server, UI, `temporal-postgres` và SDK `temporalio`.
2. Run test vẫn được gửi, retry, hủy, giới hạn đồng thời và phục hồi khi worker chết, với trạng thái nằm trong Postgres.
3. Run không bao giờ kẹt `queued` vô hạn.

**Constraints.**
- Giữ hành vi: retry chỉ cho lỗi hạ tầng; không retry kết quả chức năng do runner báo; chống gửi trùng theo `run_id`; trần đồng thời mặc định 2; deadline mặc định 1 200 giây. Postgres là nguồn sự thật.
- Theo `AGENTS.md`: layer một chiều `main / config / api / application / domain / infrastructure`; `config.py` là nơi duy nhất đọc env; đổi hành vi phải kèm test; không dependency Python mới (chỉ gỡ `temporalio`).
- Không production, không `localhost:1000` (makemoney là app thật).
- Agent nền **không** chạy docker, không migration lên DB thật, không rebuild/dừng container dùng chung. Phiên chính làm những việc đó (xem "Điểm dừng").

**Non-goals.**
- Không đổi contract `TestExecutionRequest/Result`, route HTTP, schema event `test.run.*.v1`.
- Không đổi logic vision, checklist, retention (chỉ chỗ chúng chung process).
- Không thêm trạng thái `running`. Không đổi Playwright worker. Không gỡ Redis. Không di trú lịch sử Temporal. Không đổi tên thư mục `workflows/`.
- Không sửa plan cũ, benchmark cũ, `docs/adr/002-generated-test-authority.md` (test `test_qa_p13_review_guards.py:422` bám từng chữ).

**Acceptance criteria.**
1. **Gỡ sạch.** `docker compose config -q` (đủ 4 file `-f` + `--profile claude`, đặt `CLAUDE_BRIDGE_TOKEN_DIR`) exit 0 và không còn service/volume tên `temporal*`; `temporalio` không còn trong `pyproject.toml` và `uv.lock`; `grep -rIl -i temporal --exclude=.env` (loại thư mục `.git node_modules .venv .next .pytest_cache .pytest-artifacts plan benchmark qa tmp`) chỉ trả các file thuộc **danh sách cố định** sau (không do developer tự sinh): ADR lịch sử `docs/adr/{002-local-temporal-workflow-backend,002-generated-test-authority,005,029,038,040,041,044,047,049,051,053}-*.md`; `docs/milestone/phase-03-durable-orchestration.md`; `docs/plans/**`; `docs/hoppscotch/*.json`; các test khẳng định *vắng mặt* Temporal (`tests/test_observability_compose.py`, `tests/test_run_dispatch.py` (user duyệt thêm 2026-12-19), test `Settings` ở phase 4) và `tests/test_qa_p13_review_guards.py`. File ngoài danh sách thì phải sửa, không được thêm vào danh sách.
2. **Đường chính.** Tạo run qua API trên stack local: về trạng thái cuối trong dưới 10 giây (runner nhanh), cùng verdict như baseline (`reports/phase-01/verdict-baseline.md`: hai run mẫu chạy trên stack Temporal hiện tại **trước khi cook**); có activity event `dispatch` và `completed`; dòng outbox có `attempts=1` và `published_at` khác null.
3. **Đồng thời.** 6 run cùng lúc, mỗi run kéo dài ít nhất 5 giây (target fixture chậm), trần 2: `max_overlap == 2` đúng (khoảng thời gian `dispatch` → `completed` của activity event chồng nhau nhiều nhất 2, và đã thấy 2, không phải 1), cả 6 về trạng thái cuối. Đối chứng: cùng kịch bản với trần 6 cho `max_overlap > 2`.
4. **Retry hạ tầng.** Dừng `playwright-worker`, tạo run: đúng 3 lần thử cách nhau theo backoff (1 s rồi 2 s, trần 30 s, dung sai poll 1 s), mỗi lần có một activity event `dispatch/running` mang `metadata.attempt` (commit riêng, **còn lại sau khi lần thử thất bại**) và `outbox_events.attempts = 3`, `last_error = 'RunnerUnavailableError'`; run kết thúc `errored` với lý do `runner_unavailable`. Runner trả `failed` thì `attempts=1`, không retry.
5. **Lỗi không retry.** Event có `request` không khớp run (gieo bằng `UPDATE outbox_events SET payload = jsonb_set(payload, …)` khi worker dừng) và `RunStateError` (mức test đơn vị): 0 lần retry, dòng outbox kết thúc (`published_at` đặt), không còn dòng "đang giữ"; run `errored` với lý do `dispatch_rejected`. Phân biệt bằng **trạng thái run đọc lại từ DB**, không bằng thông điệp lỗi: run đã kết thúc (`passed/failed/cancelled/errored`) → chỉ `complete`, không `fail_dispatch`.
6. **Deadline.** Run đã quá 1 200 giây kể từ `requested_at` khi được nhận (gieo bằng `jsonb_set(payload,'{requested_at}',…)` khi worker dừng; biên 1 199 s còn gửi, 1 201 s không): không gửi sang runner, ghi `errored` với `dispatch_deadline_exceeded`. Event **thiếu** `requested_at`: lấy `created_at` của dòng outbox làm mốc.
7. **Hủy.** Hủy run `queued` chưa được nhận: không bao giờ gửi, HTTP `/cancel` tới Playwright được gọi đúng `run_id`. Hủy khi đang chạy: run `cancelled`, kết quả muộn không ghi đè (như `runs.py:203`). Hủy hai lần không lỗi.
8. **Phục hồi.** (a) `docker kill` process worker giữa lúc một run chậm (≥ 20 s) đang gửi, bật lại: run về trạng thái cuối **đúng một lần** (một kết quả, một activity event `completed`), `attempts=2`, và `published_at − mốc kill ≤ 60 + 30 + thời lượng run` (mốc kill lấy từ `SELECT now()` của DB ngay trước lệnh, không dùng đồng hồ host). (b) Gieo dòng có `claimed_by='dead'` và `lease_expires_at` ngắn: được nhận lại sau khi lease hết hạn. (c) Gieo run đã `passed` nhưng outbox `published_at IS NULL` (chết giữa ghi kết quả và `complete`): lần nhận lại chỉ `complete`, không có `completed` event thứ hai.
9. **Không nhận trùng.** Hai vòng claim chạy đồng thời trên cùng Postgres thật: mỗi event được nhận đúng một lần (test với Postgres fixture, `skipped = 0`).
10. **Lane khác không đổi.** Test lane `skipped = 0` của triage, báo cáo, generation, vision, checklist analysis (các file test hiện có) pass; một run tạo ra event triage/report thật trên stack local được `PublishOutbox` xử lý; phiên vision v4 sống **chỉ khi** bridge/Kiri/target sẵn sàng (không sẵn sàng thì ghi "không chạy được" kèm lý do, không tính FAIL); log của process worker vào ClickHouse (`logs.app_logs`, service mới).
11. **Migration.** `alembic upgrade head`, rồi `downgrade e2a4c6d8f0b1`, rồi `upgrade head` trên DB tạm đều xong; `alembic heads` trả đúng 1 dòng.
12. **Chất lượng.** `uv run ruff check .` chỉ còn lỗi cũ `benchmark/vision/accuracy/run.py:292`; pytest các file mới/sửa của plan và các file trong `hgraph impact` của `config.py`, `application/runs.py`, `repositories.py` (danh sách chốt ở `reports/phase-01/test-baseline.md`) chạy được với `skipped = 0`, trừ các node id đã ghi tên ở baseline (danh sách thật ở `reports/phase-01/test-baseline.md` (41 test instance, 10 file, gồm cả 3 của `test_codex_bridge_benchmark.py`)); chạy với `-rs` để thấy lý do skip; `hgraph check` exit 0 (không `--changed`) và mọi file mới (`git status --short`, mục `??`) có trong graph.
13. **Tài liệu.** `docs/adr/053-postgres-run-dispatch.md` tồn tại (nghĩa mới của `published_at`, lease, phân loại lỗi); ADR-002-local-temporal đánh dấu Superseded; `README.md` không còn hướng dẫn dùng Temporal.

## Các phase

| # | Tên | Owner | Phụ thuộc | QA | Trạng thái |
|---|---|---|---|---|---|
| 1 | Schema và repository claim/lease | be-developer | không | bắt buộc | completed |
| 2 | Lõi dispatch (chưa nối vào process) | be-developer | 1 | bỏ | completed |
| 3 | Nối vào worker, cắt Temporal khỏi code Python | be-developer | 2 | bỏ | completed |
| 4 | Gỡ Temporal khỏi stack, thử sống | be-developer | 3 | bắt buộc | completed |
| 5 | Đổi tên service và module thành `job-worker` | be-developer | 4 | bỏ | completed |
| 6 | ADR-053, tài liệu, graph | be-developer | 5 | bỏ | completed |
| 7 | Hồi quy cuối | be-developer (sửa lỗi) + qa | 6 | bắt buộc (cuối) | completed |

Ngoại lệ có chủ ý cho quy tắc "mỗi file một phase" (các phase chạy tuần tự, sửa đoạn khác nhau):
- `config.py`: phase 2 thêm khoá `run_dispatch_*` và đổi `checklist_deadline_seconds`; phase 4 xoá khoá `temporal_*`; phase 5 sửa hai comment nhắc tên service (`:63`, `:159`).
- `domain/ports.py`: phase 1 thêm phương thức; phase 3 thu hẹp `WorkflowStarter` còn `cancel_run`.
- `docker-compose.yml`, `docker-compose.*.yml`: phase 4 bỏ Temporal (chỉ `docker-compose.yml`); phase 5 đổi tên service (cả bốn file).
- `.env.example`: phase 4 bỏ khối Temporal (`:121-138`); phase 5 đổi hai chỗ nhắc tên service (`:62`, `:85`).
- `infrastructure/workflows/temporal_worker.py`: phase 3 (bỏ Temporal, đổi khoá poll interval) rồi phase 5 (đổi tên file).
- `tests/test_temporal_cancellation.py`, `tests/test_temporal_worker_concurrency.py`, `tests/test_telemetry.py`, `tests/test_artifact_retention.py`, `tests/test_clickhouse_log_reader.py`: phase 3 viết lại/sửa; phase 5 đổi tên/import.
- `tests/test_observability_compose.py`: phase 4 và phase 5 (mỗi phase một assert).
- `docs/graphs/*` và `hgraph`: phase 2 tạo graph `run-dispatch`, phase 3 và 5 sync, phase 6 chốt.

Các phase chạy tuần tự. Phase 3 là lúc cắt (K2): nên cook phase 3 và 4 liền nhau, vì giữa hai phase đó stack còn container Temporal nhưng không ai dùng.

## Điểm dừng bắt buộc khi cook

- **Trước khi cook (điều kiện cứng):** cây làm việc phải sạch hoặc user xác nhận chạy trên cây bẩn. Hiện sạch (commit `fc11b15`, đã push). Phiên chính chạy baseline các test liên quan, lưu vào `reports/phase-01/test-baseline.md`: nhóm test của khảo sát mục 2f cộng `tests/test_checklist_execution.py`, `tests/test_vision_migration_compatibility.py`, `tests/test_rustfs_operation_storage.py`, `tests/test_codex_bridge_benchmark.py`. Không chạy cả bộ pytest (khoảng 48 phút).
- **Trước phase 1 (baseline hành vi):** trên stack Temporal **hiện tại**, phiên chính tạo hai run mẫu (một `passed`, một `failed`) và ghi verdict, thời lượng, activity events vào `reports/phase-01/verdict-baseline.md`. Chốt danh sách test của `hgraph impact` (`config.py`, `application/runs.py`, `repositories.py`) và node id các test hiện bị skip vào `reports/phase-01/test-baseline.md`.
- **Trước phase 1:** phiên chính đo số dòng `outbox_events` trên DB local (`SELECT count(*), count(*) FILTER (WHERE published_at IS NULL) FROM outbox_events`), ghi vào `reports/phase-01/outbox-size.md`, và dựng Postgres fixture (xem "Ghi chú môi trường": repo đã có fixture `disposable_database` cho test cần Postgres thật, cổng 55437; phase 1 **không** cần dựng fixture mới). Agent không có docker.
- **Giữa phase 1 và phase 3 không rebuild stack.** Từ phase 1, `list_unpublished` không còn trả `test.run.requested.v1`, nên image build từ code ở giữa hai phase sẽ không đẩy run sang Temporal mà cũng chưa có lane mới. Stack đang chạy (build cũ) không bị ảnh hưởng. Cook phase 1, 2, 3 liền nhau; chỉ rebuild ở phase 4.
- **Trong phase 1:** nếu ghi lý do `errored` của run cần thêm cột vào `test_runs` (khảo sát cho rằng không cần), dừng, ghi `NEEDS_USER_INPUT`.
- **Phase 4:** rebuild, dừng, `docker kill` thử là việc của phiên chính. **Một lần** trên DB local, trước khi bật lane mới: run đang `queued` mà event `test.run.requested.v1` đã có `published_at` (do code cũ giao cho Temporal) sẽ kẹt mãi sau khi cắt; phiên chính chạy `UPDATE outbox_events SET published_at = NULL WHERE event_type='test.run.requested.v1' AND published_at IS NOT NULL AND payload->>'run_id' IN (SELECT id::text FROM test_runs WHERE status='queued')`, ghi lệnh, số dòng trước/sau vào `reports/phase-04/ops.md`. (Môi trường khác muốn áp dụng làm tương tự; ghi vào ADR-053.) Xoá volume `auto-at-ui_temporal-postgres-data` và image `temporalio/*`: hỏi lại user ngay trước lệnh (không hoàn tác). Không động `auto-at-ui_clickhouse-data`, `auto-at-ui_fluent-bit-buffer`, `auto-at-ui_postgres-data`, `redis-data`.
- **Phase 6:** `AGENTS.md` và `docs/code-standards.md` chỉ sửa đúng hai chỗ đã duyệt ở K5.
- Cook ở **phiên mới** (Sonnet); phiên lập plan này không cook.

## Ghi chú môi trường (từ plan trước, đã kiểm)

- Docker là engine Kiri. Thiếu pipe `//./pipe/kiri` thì chạy `Start-Process "$env:LOCALAPPDATA\Kiri\kiri-win.exe" -ArgumentList '--background'`.
- Lệnh dựng (trong `auto-at-ui/`): `export CLAUDE_BRIDGE_TOKEN_DIR=C:/Users/hen/.auto-at/claude-bridge-secrets` rồi `docker compose -f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml -f docker-compose.spool-volume.yml --profile claude up -d --build <service>`.
- Cổng host: 3100 là lore-admin, 9000 RustFS, 7000 control-plane, 3000 dashboard. Máy dùng chung docker với `makemoney` (dữ liệu thật) và `lore-admin`: không `docker system prune`, không `volume prune`.
- pytest trên host: `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/<thư mục mới> -p no:cacheprovider`. Test cần DB dùng `docker run --rm -d --name agent-task-fixture-postgres -e POSTGRES_PASSWORD=vision-fixture-only -p 127.0.0.1:55437:5432 postgres:17-alpine` (phiên chính dựng và dừng sau khi dùng).
- hgraph chạy trong `auto-at-ui/`; dùng `hgraph check` và đọc exit code trực tiếp (không qua pipe); không dùng `--changed`.
- Đăng nhập dashboard khi QA: dùng mock `/auth/me` như `plan/20261213-1039-log-redesign/reports/phase-05/` (không có mật khẩu thật cho agent).
- Truy vấn log: `docker compose exec -T clickhouse clickhouse-client -q "…"`.

## Giữ nguyên như cũ ở những điểm dễ kỳ vọng sẽ đổi

- Run vẫn chỉ có `queued` rồi trạng thái cuối; **không có `running`** trong DB. Dashboard không có thông tin mới "đang chạy".
- Không có màn hình mới để xem hàng đợi. Muốn biết run đang ở đâu: `SELECT attempts, claimed_by, lease_expires_at, next_attempt_at, last_error FROM outbox_events WHERE event_type='test.run.requested.v1'` và activity event của run (mỗi lần thử một dòng, `source="workflow"`).
- Run đang `queued` mà event đã giao cho Temporal trước khi cắt: phase 4 đặt lại `published_at` một lần trên DB local (xem điểm dừng), không phải tự động.
- Chạy trùng trên Playwright worker sau khi worker chết vẫn có thể xảy ra (nợ có sẵn từ Temporal, ghi lại ở ADR-053, không sửa).
- Redis vẫn chạy mà không ai dùng.
- Tên thư mục `infrastructure/workflows/` giữ nguyên dù không còn workflow.
- Logic vision, checklist, retention, triage, báo cáo không đổi; chỉ process chứa chúng đổi tên.
- Khoá `TEMPORAL_*` trong `.env` thật của bạn sẽ bị bỏ qua lặng lẽ sau phase 2 (về mặc định, vì khoá mới là `RUN_DISPATCH_*`). Nếu bạn từng chỉnh `TEMPORAL_MAX_CONCURRENT_RUNS`, đặt lại bằng `RUN_DISPATCH_MAX_CONCURRENT_RUNS`.

## Đã chuẩn bị cho AFK (phase 7, 2026-12-20)

Phiên chính đã làm xong mọi việc cần docker; phiên AFK **không chạy docker, không rebuild, không dừng container, không chạy lại kịch bản live**.
- Stack đã rebuild bằng tên mới (`job-worker`, `control-plane`); `temporal-worker` cũ đã gỡ (xem `reports/phase-07/ops.md`). Image cũ `auto-at-ui-temporal-worker` còn trên máy: không xoá, ghi vào báo cáo cuối để user quyết.
- Kịch bản live AC 2–8, 10: đã chạy, bằng chứng ở `qa/phase-07/evidence/*.txt` (`all-run.log`; `ac4-first-run.txt` là lần chạy đầu có 2 CHECK FAIL do script đo T ở lần thử 3 = 10,01 s; `ac4.txt` + `ac4-rerun.log` là lần chạy lại 16 pass / 0 fail). `reports/phase-07/compose-ac1.txt` là phần docker của AC 1.
- Pytest AC 12: đã chạy, **không chạy lại** (agent QA trước bị kẹt vì trần 540 s). Kết quả ở `qa/phase-07/pytest/out-g00..g03.txt` và `out-sep-*.txt`, `out-rerun-vision.txt`, `out-control-baseline-page-batch.txt`; danh sách file ở `files-g0*` + `file-list-changes.txt` (đã thay `test_temporal_*` bằng `test_run_dispatch_cancel`/`test_job_worker_concurrency`, bỏ `test_workflow_definitions` vì xoá cùng `definitions.py` ở phase 3, thêm `test_outbox_claim`/`test_qa_p01_outbox_claim`/`test_run_dispatch`). Tóm tắt: g00 1116 passed/15 skipped/2 xfailed; g01 799/21/2 xfailed; g02 662 passed/5 skipped + 1 failed là flake đã biết `test_twenty_calls_of_ten_actions_run_inside_the_worker_budget_then_stop` (pass khi chạy riêng: `out-sep-agent-loop.txt`); g03 690 passed + 15 failed toàn bộ trong `test_vision_page_batch.py`/`test_vision_target_preflight.py`/`test_vision_viewport_scan.py` (`invalid_step_deadline`, test chạy browser thật). Chạy riêng từng file: preflight 4/4 pass, viewport_scan 7/7 pass, **page_batch 10 failed/72 passed**, tập test lỗi thay đổi theo lần chạy. **Đối chứng trên cây gốc `fc11b15` (còn Temporal) hôm nay: page_batch cũng 5 failed/77 passed** (`out-control-baseline-page-batch.txt`) → flake môi trường (worker Playwright host chậm, `workers/` không đổi), không do plan. QA ghi vào báo cáo như bất thường kèm số liệu đối chứng; không sửa test, không đổi expectation.
- Baseline skip hợp lệ: danh sách ở `reports/phase-01/test-baseline.md` (41 test instance, 10 file).
- AC 1 (grep), AC 11 (alembic up/down/up trên DB tạm), `ruff`, `hgraph check`, AC 9: QA lượt trước đã chạy và ghi vào `reports/phase-07/qa-r1.md.log` nhưng chết trước khi ghi báo cáo; chỉ còn `qa/phase-07/qa-r1-output/pytest-ac9-claim.txt`. **Chạy lại** các mục này (nhanh). AC 9/11 cần DB tạm: dùng Postgres fixture `agent-task-fixture-postgres` + proxy host `127.0.0.1:55800` (đang chạy, **không dừng**; phiên chính dọn sau) với `PYTHONPATH=C:/Users/hen/AppData/Local/Temp/claude/s/011962314484/scratchpad` và `-p pgredirect`; `DATABASE_URL=postgresql://postgres:vision-fixture-only@127.0.0.1:55800/<db tạm>`; chạy `tests/test_outbox_claim.py` từng file một, không chạy pytest dài nhiều file trong một lệnh (trần 540 s/lệnh).
- RAM máy hẹp (~3 GB trống): chỉ một pytest tại một thời điểm.
- Còn lại của phase 7: (1) `qa` viết `qa/phase-07/test-cases.md` + `test-report.md` ánh xạ 13 AC → bằng chứng, chạy lại mục nhanh ở trên, ra `QA VERDICT`; (2) B4 artifact `progress.html` (chỉ Edit; **không publish**, user publish sau); (3) báo cáo cuối theo `phase-07-final-regression.md` bước 5 (số liệu trước/sau, nợ còn lại, thay đổi đang trên máy, bước áp dụng). Nợ cần ghi: chạy trùng ở Playwright, Redis chưa dùng, khoá `TEMPORAL_*` trong `.env` thật, image `auto-at-ui-temporal-worker` cũ, flake vision, AC7b/AC8c bất thường nhỏ (xem `reports/phase-04/qa-r2.md`), fixture + proxy 55800 phiên chính còn phải dọn.
