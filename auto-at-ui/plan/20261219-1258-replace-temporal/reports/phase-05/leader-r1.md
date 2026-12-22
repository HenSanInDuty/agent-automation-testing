STATUS: PASS

# Leader review - phase 5 (r1) - rename temporal-worker -> job-worker

VERDICT: PASS
CONVENTION: AGENTS.md (docs/code-standards.md chi la muc luc tro toi AGENTS.md) - khop. Muc "doi ten khong doi hanh vi, chay lai test bi anh huong": da chay, xem EVIDENCE.
GRAPH: `hgraph check` (khong --changed, doc exit truc tiep) -> "12 graph, 775 file source / Khong co van de." exit=0. File moi da vao graph: co (job_worker.py, test_job_worker_concurrency.py, test_run_dispatch_cancel.py trong run-dispatch.md:38,48,52; job_worker + test concurrency trong vision-exploration). CONTEXT_CHECK va GRAPH_UPDATE co trong bao cao dev.

## Kiem theo 5 yeu cau
1. Thuan doi ten: PASS.
   - `git diff HEAD` docker-compose.yml: khoa service `temporal-worker`->`job-worker` (:136), `command ... temporal_worker`->`job_worker` (:165). Cac dong con lai trong block la bo env/depends_on `TEMPORAL_*`/`temporal` cua phase 4 (khong thuoc phase 5). env/volume (`execution-artifacts:/artifacts`)/`entrypoint: []`/depends_on con lai (artifact-init, postgres, playwright-worker, rustfs-init) giu nguyen.
   - 3 overlay (codex, agent-loop, spool-volume): moi file diff dung 1 dong doi khoa (`temporal-worker:`->`job-worker:`), `environment: *codex-producer`, bind `/codex-jobs`, `VISION_AGENT_LOOP_ENABLED`, spool-init/volume deu khong doi (diff chi co 2 dong +/-).
   - job_worker.py: `configure_logging(settings, service="auto-at-job-worker")`; phan con lai la thay doi phase 1-3 (DispatchLane) nam trong cay ban co chu y.
   - Ops: `docker compose config -q` 4 file + profile exit 0, co job-worker, khong co temporal-worker (reports/phase-05/ops.md).
2. Pham vi: PASS. File phase 5 sua: 3 rename, 4 compose, .env.example (2 comment), scripts/run_agent_task_draft_e2e.py:55, test_artifact_retention.py:10, test_clickhouse_log_reader.py:160,169 (du lieu mau + assert `job-worker`), test_telemetry/test_outbox_publishing (import/monkeypatch), test_observability_compose.py, graph. Khong thay file ngoai phap vi.
   - manifest.json: `git diff HEAD` co 2 hash doi. Hash `docker-compose.codex.yml` b4577b3f...->1f716012... la cua phase 5; toi tinh lai dung cach test doc (`sha256(read_text(utf-8).encode())`) ra `1f7160126ab98a5cb060c85e5f680463b11d398e7f1136a6503ec99b9186da17` = khop. Hash thu hai `domain/ports.py` ->2a55a1c0... la cua phase 4 (ports.py `M` tu truoc), cung khop khi tinh lai. (Luu y: tren file CRLF, `sha256sum` tho cho gia tri khac 19a8ffdc...; test dung read_text nen khop 1f716012. Khong phai loi.)
3. Assert moi + tham chieu con lai: PASS.
   - tests/test_observability_compose.py:151-158 `test_the_worker_service_is_job_worker_in_every_compose_file`: lap qua COMPOSE_FILES, khong `temporal-worker`, co `job-worker`. Chan doi ten nua voi (overlay quen doi se tao service mo coi -> assert thu hai fail; overlay thieu -> assert thu hai fail). Dung muc dich. Test cu "temporal" ngoai le da duoc thay bang `test_no_temporal_service_or_volume_is_left_in_compose` (phase 4/5).
   - grep `temporal_worker|temporal-worker|auto-at-temporal` tren apps tests scripts compose .env.example: chi con 2 dong assert cua test moi (test_observability_compose.py:154,157) va file .pyc. Dong y la chap nhan duoc (phase doc noi "phai trong" nhung chinh assert yeu cau xuat hien chuoi).
   - Con trong tai lieu/graph (phase 6): docs/graphs/run-dispatch.md:67,87 (graph MOI cua plan nay, nhac `temporal_worker.py`), checklist-upload.md:318, vision-exploration.md:233,242, vision-agent-loop.md:127, agent-task-draft.md:132, README, ADR. Nhac phase 6 gom ca run-dispatch.md:67,87 (khong chi nhung file da liet ke).
   - benchmark/vision/accuracy/round_v4.py:53 (khoa `SERVICES["temporal-worker"]`), :109 va :181 (`auto-at-ui-temporal-worker-1` trong `docker inspect`/`docker exec`): Y KIEN: NEN sua o phase 6 (hoac mot sua nho di kem), vi day la script van hanh, khong phai du lieu lich su; sau rebuild thanh job-worker thi `preflight`/`worker_flags` nem CalledProcessError, `check_images` khong tim thay service. Sua 3 chuoi, rui ro thap; round_v4.py khong nam trong manifest hash nao (grep: chi duoc tests/test_vision_accuracy_round_v4.py import, test do khong nhac ten service cu). Giu nguyen provenance.json/preflight/*.json/*.md cu (du lieu lich su). Doi lai: sua phai chay tests/test_vision_accuracy_round_v4.py.
4. Graph sach: PASS (xem tren).
5. Over-engineering tren diff: khong co dieu dang ke. Khong co delete/yagni/stdlib/native/shrink nao dang neu.
   - tests/test_observability_compose.py:L151-158: ok. Mot assert hai vong, khong abstraction them.

## BLOCKING
- (khong co)

## OPTIONAL
- tests/test_outbox_publishing.py:231,249: hai test DB-backed chay `job_worker.publish_forever` van skip o host nay (khong co Postgres 55437; ops: docker exec cua Kiri 503). Phan doi ten chi la import/monkeypatch nen rui ro thap, nhung tieu chi "skipped = 0 tru 3 test da biet" chua dat; bat buoc chay lai o phase 7 khi docker exec hoat dong (ops da ghi).
- `git diff -M --stat` khong the hien 3 rename sach vi cay ban (phase 1-4 chua commit); `git status` hien `RM` cho ca 3. Chap nhan.

## EVIDENCE
- `hgraph check`: "hgraph check - 12 graph, 775 file source / Khong co van de." exit=0.
- Test nhom (toi tu chay, `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/p05-l1 -p no:cacheprovider -q -rs` tren test_job_worker_concurrency, test_run_dispatch_cancel, test_artifact_retention, test_telemetry, test_outbox_publishing, test_clickhouse_log_reader, test_observability_compose, test_rustfs_operation_storage, test_codex_bridge_benchmark):
  `134 passed, 5 skipped, 2 errors in 71.62s`. 5 skip = 2 test_outbox_publishing (Postgres 55437) + 3 test_codex_bridge_benchmark (offline harness image, da biet). 2 errors = fixture rustfs trong test_rustfs_operation_storage: `docker run ... rustfs/rustfs ... timed out after 30 seconds` (`subprocess.TimeoutExpired`), moi truong Docker/Kiri khong phan hoi, khong lien quan doi ten (dev bao 2 passed khi docker con chay). Phase 7 chay lai.
- `uv run ruff check .`: 1 loi cu, `E501 benchmark\vision\accuracy\run.py:292:101` (khong do phase 5).
- Compose: soi `git diff HEAD` 4 file nhu o muc 1.
