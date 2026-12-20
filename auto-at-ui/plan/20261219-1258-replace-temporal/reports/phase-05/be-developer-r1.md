STATUS: DONE

# Phase 5 - rename temporal-worker to job-worker (be-developer, round 1)

CONTEXT_CHECK
- conventions: docs/code-standards.md (chỉ mục trỏ tới AGENTS.md), AGENTS.md (hook nạp nguyên văn)
- graphs: run-dispatch, vision-exploration (hgraph brief); cả hai đã cập nhật
- blast radius: 1 file bị phụ thuộc (tests/test_artifact_retention.py) / 54 file phụ thuộc (hgraph brief)

## Impact inventory
- Database: không đụng.
- Contract công khai: tên service compose (`temporal-worker` -> `job-worker`), tên container `auto-at-ui-job-worker-1`, giá trị `service` trong log (`auto-at-job-worker`), module `infrastructure.workflows.job_worker`. Caller (grep thật): test_artifact_retention, test_outbox_publishing, test_telemetry, test_job_worker_concurrency, docker-compose.yml command. Không có caller nào khác trong apps/tests/scripts/compose/.env.example.

## Việc đã làm
1. `git mv` 3 file (đang staged dạng rename, trạng thái `RM`):
   - apps/control-plane/infrastructure/workflows/temporal_worker.py -> job_worker.py (`service="auto-at-job-worker"`; docstring đã trung tính, không nhắc Temporal nên giữ nguyên)
   - tests/test_temporal_cancellation.py -> tests/test_run_dispatch_cancel.py (không có tham chiếu tên cũ bên trong, không phải sửa)
   - tests/test_temporal_worker_concurrency.py -> tests/test_job_worker_concurrency.py (import + monkeypatch)
2. Sửa import/monkeypatch: tests/test_artifact_retention.py, tests/test_outbox_publishing.py, tests/test_telemetry.py (import xếp lại `job_worker, run_dispatch` cho isort), tests/test_clickhouse_log_reader.py (dữ liệu mẫu `auto-at-job-worker` và assert `second.service == "job-worker"`; dòng 169 phase file không nêu nhưng phải đổi theo).
3. Compose: docker-compose.yml (service + `command ... infrastructure.workflows.job_worker`), docker-compose.codex.yml, docker-compose.agent-loop.yml, docker-compose.spool-volume.yml (đổi khoá service).
4. apps/control-plane/config.py: comment `:63` đổi sang `job-worker`. Comment `:159` mà phase nêu không còn nhắc tên service (phase 4 đã viết lại), nên không có gì để đổi.
5. .env.example (`:62`, `:85`), scripts/run_agent_task_draft_e2e.py (`:55`).
6. tests/test_observability_compose.py: bỏ ngoại lệ `temporal-worker` trong `test_no_temporal_service_or_volume_is_left_in_compose` (comment ponytail ghi rõ phase 5 bỏ nó); thêm `test_the_worker_service_is_job_worker_in_every_compose_file` (mỗi trong 4 file compose có `job-worker`, không file nào có `temporal-worker`).
7. Graph: `hgraph rm/add` 3 cặp file; `hgraph sync run-dispatch --apply` và `hgraph sync vision-exploration --apply`.

## Việc ngoài danh sách phase (cần biết)
- benchmark/vision/codex/manifest.json: `docker-compose.codex.yml` là một source trong manifest, đổi file làm `test_offline_manifest_provenance_and_explicit_live_boundary` fail. Đã sửa đúng 1 hash (dòng 37: `b4577b3f...` -> `1f716012...`, tính bằng sha256 của đúng cách test tính). Phase 4 cũng đã sửa file này (đang `M`). Nếu phiên chính muốn restamp theo quy trình riêng thì làm lại, kết quả phải trùng.
- Còn tham chiếu tên cũ NGOÀI phạm vi phase (cấm sửa, không đụng): benchmark/vision/accuracy/round_v4.py:53, :109, :181 (`"temporal-worker"` làm khoá service và `auto-at-ui-temporal-worker-1`). Nó là script benchmark chạy `docker exec` vào container; sau rebuild thành `job-worker` nó sẽ hỏng. Đề xuất: thêm vào phase 6 hoặc một sửa nhỏ riêng. Còn lại là dữ liệu lịch sử (benchmark/.../runs/*/provenance.json, preflight/*.json, các .md) không nên sửa.
- Tài liệu còn nhắc tên cũ (phase 6): README.md (:68, :143, :304, :317, :324), docs/graphs/agent-task-draft.md:132, docs/graphs/checklist-upload.md:318, prose trong docs/graphs/vision-exploration.md (nhắc `temporal_worker.py:114-130`, `:80`, `:183-212`), docs/graphs/vision-agent-loop.md:127, các ADR.
- `hgraph sync --apply` tạo lại cả bảng "Quan hệ" của vision-exploration.md (diff lớn, ngày cập nhật 2026-12-19); danh sách `path:` chỉ đổi đúng các thay đổi dự kiến: -temporal_worker.py/-test_temporal_worker_concurrency.py, +job_worker.py/+test_job_worker_concurrency.py, và phần file phase 1-4 (migration c7d9e1f3a5b8, events.py, test_outbox_claim, test_qa_p01_outbox_claim).

## Soi tay compose (không có docker; phiên chính chạy `docker compose config` sau)
Nạp bằng PyYAML cả 4 file: mỗi file có đúng khoá `job-worker`, không có `temporal-worker`.
- docker-compose.yml: `job-worker` mang nguyên env/depends_on/volumes `execution-artifacts:/artifacts`/`entrypoint: []`/command `uv run --no-sync python -m infrastructure.workflows.job_worker`.
- codex overlay: environment `*codex-producer` (CODEX_BRIDGE_ENABLED, _ID, _ALLOWED_TENANT, spool, v4 flag) + bind `/codex-jobs`.
- agent-loop overlay: `VISION_AGENT_LOOP_ENABLED: "true"`.
- spool-volume overlay: depends_on `spool-init` + volume `codex-jobs:/codex-jobs`.
Lệnh phiên chính cần chạy: `docker compose -f docker-compose.yml -f docker-compose.codex.yml -f docker-compose.agent-loop.yml -f docker-compose.spool-volume.yml --profile claude config --services` (phải có `job-worker`, không `temporal-worker`; cần biến CODEX_BRIDGE_* đặt giá trị). Lệnh rebuild khi cần (chưa chạy): `docker compose <các -f> up -d --build --remove-orphans job-worker` (container `temporal-worker` cũ thành orphan).

## Kết quả kiểm
Test: `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/p05-r1 -p no:cacheprovider -rs tests/test_job_worker_concurrency.py tests/test_run_dispatch_cancel.py tests/test_artifact_retention.py tests/test_telemetry.py tests/test_outbox_publishing.py tests/test_clickhouse_log_reader.py tests/test_observability_compose.py tests/test_rustfs_operation_storage.py tests/test_codex_bridge_benchmark.py`

Lần 1: `1 failed, 135 passed, 5 skipped` (fail do hash manifest nêu trên). Sau khi sửa hash, chạy lại tests/test_codex_bridge_benchmark.py:
```
tests\test_codex_bridge_benchmark.py ..s.....ss
SKIPPED [1] tests\test_codex_bridge_benchmark.py:59: run in offline harness image
SKIPPED [2] tests\test_codex_bridge_benchmark.py:145: run in offline harness image
7 passed, 3 skipped in 0.36s
```
Tổng hợp nhóm: 136 passed, 5 skipped, 0 failed (các test khác ở lần 1 không đổi: job_worker_concurrency 7, run_dispatch_cancel 3, artifact_retention 10, telemetry 15, clickhouse_log_reader 73, observability_compose 12 gồm test mới, rustfs_operation_storage 2).

Skip, nên có Postgres ở cổng 55437 để chạy lại:
- tests/test_outbox_publishing.py:231 (isolated PostgreSQL fixture unavailable on 127.0.0.1:55437)
- tests/test_outbox_publishing.py:249 (cùng lý do)
  (hai test này chạy `job_worker.publish_forever` trên DB thật; phần monkeypatch đã đổi tên nhưng chưa chạy được ở host này)
- tests/test_codex_bridge_benchmark.py:59 và :145 x2: "run in offline harness image" (3 test đã biết, không phải do tôi)

Ruff `uv run ruff check .`: chỉ còn lỗi cũ
```
E501 Line too long (104 > 100)
   --> benchmark\vision\accuracy\run.py:292:101
Found 1 error.
```

hgraph: `hgraph check` (không --changed, không pipe) exit=0:
```
hgraph check — 12 graph, 775 file source
✔ Không có vấn đề.
```

grep `grep -rn "temporal_worker\|temporal-worker" apps tests scripts docker-compose*.yml .env.example` (bỏ qua `__pycache__` nhị phân): chỉ còn 2 dòng, đều là assert cố ý của test mới chặn đổi tên nửa vời:
```
tests/test_observability_compose.py:154:    """A half-done rename would leave an overlay creating a stray `temporal-worker` service."""
tests/test_observability_compose.py:157:        assert "temporal-worker" not in services, name
```
(Phase file nói "phải trống"; hai dòng này là chính assert yêu cầu ở mục "Unit test phải viết", không thể tránh nếu muốn chuỗi nằm trong test.)

`git diff -M --stat` (cây bẩn do phase 1-4 nên rename không hiện: 3 file đã `git mv` nằm trong index dạng `RM`, tương tự nhìn bằng `git status --short`):
```
 auto-at-ui/.env.example                            |  34 +-
 auto-at-ui/apps/control-plane/application/runs.py  |  25 +-
 auto-at-ui/apps/control-plane/config.py            |  37 +-
 auto-at-ui/apps/control-plane/domain/ports.py      |  22 +-
 auto-at-ui/apps/control-plane/domain/runs.py       |  32 ++
 .../infrastructure/persistence/models.py           |  24 +-
 .../infrastructure/persistence/repositories.py     | 204 ++++++++--
 .../infrastructure/workflows/definitions.py        |  50 ---
 .../infrastructure/workflows/job_worker.py         |  60 +--
 .../infrastructure/workflows/temporal.py           | 170 --------
 auto-at-ui/benchmark/vision/codex/manifest.json    |   4 +-
 auto-at-ui/docker-compose.agent-loop.yml           |   2 +-
 auto-at-ui/docker-compose.codex.yml                |   2 +-
 auto-at-ui/docker-compose.spool-volume.yml         |   2 +-
 auto-at-ui/docker-compose.yml                      |  66 +--
 auto-at-ui/docs/graphs/README.md                   |   5 +-
 auto-at-ui/docs/graphs/checklist-upload.md         | 419 ++++++++++---------
 auto-at-ui/docs/graphs/vision-exploration.md       | 452 +++++++++++----------
 auto-at-ui/pyproject.toml                          |   1 -
 auto-at-ui/scripts/run_agent_task_draft_e2e.py     |   2 +-
 auto-at-ui/tests/test_artifact_retention.py        |   2 +-
 auto-at-ui/tests/test_checklist_analyzer.py        |  20 +-
 auto-at-ui/tests/test_checklist_execution.py       |   5 +-
 auto-at-ui/tests/test_clickhouse_log_reader.py     |   4 +-
 auto-at-ui/tests/test_config.py                    |  24 ++
 auto-at-ui/tests/test_job_worker_concurrency.py    |  90 +++-
 auto-at-ui/tests/test_observability_compose.py     |  21 +-
 auto-at-ui/tests/test_outbox_publishing.py         | 188 ++++++---
 auto-at-ui/tests/test_run_dispatch_cancel.py       | 113 +++---
 auto-at-ui/tests/test_telemetry.py                 |  90 +++-
 auto-at-ui/tests/test_workflow_definitions.py      |  57 ---
 auto-at-ui/uv.lock                                 |  57 ---
 32 files changed, 1148 insertions(+), 1136 deletions(-)
```
Phần của phase 5 trong stat này (các số nhỏ): 3 compose (+1/-1 mỗi file), scripts (1 dòng), test_artifact_retention (1 dòng), test_clickhouse_log_reader (2 dòng), manifest.json (1 hash), .env.example/config.py/docker-compose.yml/test_* còn lại gộp với phần phase 1-4. Do cây bẩn, diff thuần của phase 5 trên docker-compose.yml chỉ là 2 dòng (tên service, module trong command).

## GRAPH_UPDATE
- graph đã cập nhật: run-dispatch, vision-exploration
- file mới đã đưa vào graph: apps/control-plane/infrastructure/workflows/job_worker.py, tests/test_job_worker_concurrency.py (cả hai graph), tests/test_run_dispatch_cancel.py (run-dispatch); đã bỏ temporal_worker.py, test_temporal_worker_concurrency.py (cả hai), test_temporal_cancellation.py (run-dispatch)
- hgraph check: exit 0, "✔ Không có vấn đề."

Không rebuild container, không commit, không chạy docker. Không có tiến trình nào còn mở. Log nhịp tim: be-developer-r1.md.log.
