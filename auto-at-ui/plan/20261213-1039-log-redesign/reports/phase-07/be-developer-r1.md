STATUS: DONE (buoc 1-3 cua phase 7, phan Backend; khong dung code san pham)

CONTEXT_CHECK
- conventions: AGENTS.md (qua hook), docs/code-standards.md (chi muc, tro ve AGENTS.md); docs/api-conventions.md khong ton tai. ADR-050 lam mau dinh dang. plan.md, phase-07-measure-adr.md, reports/survey/measurements.md, bao cao be/fe/leader/qa cac phase 1-6.
- graphs: playwright-vision-worker, vision-exploration, codex-bridge (da doc phan "Cham vao day"); vision-dashboard khong dung (fe-developer)
- blast radius: hgraph brief tren docs/adr, README.md, docs/graphs: 0 file phu thuoc / 0 phu thuoc (tai lieu, khong co import)

## Impact inventory
- Database: khong dung.
- File tao: `docs/adr/051-log-design.md`.
- File sua: `README.md` (muc chay local/logs, sua chong len thay doi chua commit cua phase 3), `docs/graphs/vision-exploration.md`, `docs/graphs/playwright-vision-worker.md`, `docs/graphs/codex-bridge.md` (moi file them mot gach dau dong o muc "Cham vao day", truoc khoi hgraph tu sinh), `benchmark/vision/codex/manifest.json` (dong dau lai 6 hash).
- Khong xoa file. Khong sua code san pham, khong sua `docs/graphs/vision-dashboard.md`.
- Contract cong khai: khong doi.

## 1. ADR-051
`docs/adr/051-log-design.md` (so ke tiep sau 050). Noi dung: boi canh bang so do nen cua `reports/survey/measurements.md`; bon lop log (stdout, activity_events, audit_events, artifact) voi viec / nguoi doc / gioi han; danh sach event stdout giu kem truong (control-plane, temporal-worker, bridge, playwright-worker) va event bo; danh sach stage activity con ghi + nam stage bo + `origin.observed` gom + `duration_ms`; SSE chi doc dong moi (`STREAM_CURSOR_LOOKBACK` 10 s); quyet dinh user 2026-12-13 (dong thao tac, audit doc frame, trace/video); `duration_ms` cua request streaming la den luc tra header; `route` la mau day du, `path` la duong dan that; doc frame thao tac khong audit con `vision.replay_frame_read` van audit kem ly do; ngoai le trace cua run kiem chung ban nhap (`generation.py`, cho user xac nhan, kem cach go); sua job don artifact (12 dong `file://`); nhung gi chu dong khong lam; he qua.

Kiem lai ten that (grep/doc code, khong lay tu bao cao):
- `api.request.completed/failed` va truong: `main.py:75-120` (method, route, path, status_code, duration_ms, error_type); `route="unmatched"`: `main.py:64`; bo `/healthz` < 400: `main.py:86`.
- `vision.session.started/finished` va truong: `vision_unit_of_work.py:142-249` (started: session_id, correlation_id, mode; finished: session_id, correlation_id, state, duration_ms, operation_count, reason_code).
- `artifact.retention.completed` (deleted_count, failed_count, failed_by), `artifact.retention.failed` (error_type), `workflow.outbox.published(_failed)`, `vision.debug_evidence.expiry_*`: `temporal_worker.py`.
- Danh sach event log_event/ logger toan `apps/control-plane`: grep, ra dung tap trong ADR (khong them event nao ngoai tap do).
- Stage con ghi: doc het `_VISION_PROGRESS` o `domain/activity.py:25-164`; 5 stage da bo khong con trong do.
- Worker: `logEvent` / `logVisionEvent` trong `workers/playwright/src` (runner.*, vision.*), `vision-http.ts:30-55` (request_completed/rejected, operation.failed, result_read), `server.ts:81` (`duration_ms`).
- `VisionResults.read_frame` (`vision_results.py:320`, comment "no snapshot load, and no audit row"), `SqlAlchemyVisualTraceRepository.frame` (`repositories.py:1286`), `vision_replay.py:39` (`vision.replay_frame_read`), `DecideGeneratedDraft` (`generation.py:240`).
- Phan khong tu kiem duoc trong luc doc code, ghi trung thuc trong ADR: ket qua do sau (cho phase 7 QA), max-size tren Kiri, mac dinh tren Docker that.

## 2. README va graph
- README: sau doan Loki them (a) truy van theo id phien o ca ba service; (b) doan "What the logs contain": mot dong `api.request.completed` moi request (truong, `/healthz` khong ghi), `duration_ms` cua streaming, `error_type`, khong con `uvicorn.access`/`httpx` info, ha tang yen; (c) run pass giu screenshot khong trace/video, run hong giu ca ba, doc frame khong audit. Sua cau o muc generation ("trace, screenshot, video...") them rang run pass khong giu video, run kiem chung ban nhap giu trace.
- Graph: ghi cac stage da bo, `origin.observed` gom, `duration_ms`, hai dong vong doi, SSE con tro, `read_frame` khong audit (vision-exploration); runner.* khong con tren stdout, `duration_ms`, `isExpectedStreamRefusal`, mac dinh khong trace/video khi pass va he qua cho test (playwright-vision-worker); event moi cua process bridge (codex-bridge).
- Khong sua khoi hgraph tu sinh.

## 3. hgraph va manifest
- `hgraph check` (khong --changed, doc exit code truc tiep, ghi ra `reports/phase-07/hgraph-check.txt`): exit=0, "hgraph check — 10 graph, 748 file source / Khong co van de."
- Manifest `benchmark/vision/codex/manifest.json`: 6 nguon lech hash (tests/test_codex_bridge_process.py, docker-compose.codex.yml, codex_bridge/process.py, application/vision_trace_events.py, workers/playwright/src/vision-http.ts, workers/playwright/src/vision-observability.spec.ts). Dong dau lai bang script python nho (sha256 cua noi dung doc UTF-8, dung cach test tinh); file giu LF, khong co CR. Luu y: manifest da co 2 dong sua chua commit tu truoc (`docker-compose.codex.yml`, `application/codex_bridge.py`); hash cua `docker-compose.codex.yml` nay la cua trang thai hien tai.
- `CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_codex_bridge_benchmark.py -q --basetemp=.pytest-artifacts/tmp-p7-be -p no:cacheprovider` -> `7 passed, 3 skipped in 0.45s` (truoc do `test_offline_manifest_provenance_and_explicit_live_boundary` that bai, ghi o phase 3). Neu nguon bi sua them (vd. QA sua test) thi dong dau lai.

## Con lai / luu y cho phien chinh
- ADR neu hai muc "cho user xac nhan": ngoai le trace cua run kiem chung ban nhap; ket qua do sau (`measurements-after.md`) chua co, ADR chi noi muc tieu va tro toi file do. Sau khi QA do xong, nen xem lai cau "He qua" ve muc dong/gio cho khop so that.
- Cau cuoi ve Kiri/`max-size` trong ADR de ngo: sua cho khop ket qua QA phase 7 (tieu chi 10).
- `main.py`, `telemetry.py`, `artifact_retention.py`, `runners.py`, observability/** va compose van chua thuoc graph nao (da ghi o cac phase truoc; plan noi khong lap graph moi). De xuat neu muon: graph `observability` va `artifact-retention`.
- Khong chay lai test/lint khac (phase nay khong dung code). Khong commit, khong dung stack, khong mo tien trinh nen.

GRAPH_UPDATE
- graph da cap nhat: vision-exploration, playwright-vision-worker, codex-bridge (chi phan mo ta tay, "Cham vao day"); khong them/xoa file nguon, khong doi quan he import
- file moi da dua vao graph: khong co (`docs/adr/051-log-design.md` la tai lieu, hgraph khong theo doi tai lieu)
- hgraph check: exit 0, "10 graph, 748 file source / Khong co van de." (chay sau khi sua graph; manifest sua sau do khong anh huong graph)
