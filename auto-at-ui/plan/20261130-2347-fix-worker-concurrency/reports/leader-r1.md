STATUS: FAIL

VERDICT: FAIL
CONVENTION: AGENTS.md, docs/code-standards.md - khop (khong them dependency; config.py la noi doc env phia Python; phia worker TS doc env tai run-gate.ts/execute.ts theo pattern san co).
GRAPH: `hgraph check --changed` exit 1, chi `uncovered-changed` (file checklist chua co graph + false positive tien to `auto-at-ui/`), khong drift/stale. File moi run-gate.ts, run-gate.spec.ts da vao playwright-vision-worker: co. Diem 4: KHONG co file nao bi go. Frontmatter + bang van giu vision_worker.py (2 file), tests/test_vision_worker_contracts.py, vision-tsx-runtime(.qa).spec.ts (docs/graphs/playwright-vision-worker.md:14-16,98-100,146-147,188); van xuoi van noi "Phia Python goi vao ... vision_worker.py". Graph van dung su that, khong BLOCKING o muc nay (bao cao dev noi sync da go 5 file la khong khop file hien tai).

BLOCKING
- workers/playwright/src/execute.ts:320 + server.ts:58-66 + application/generation.py:306-346: cong gate cho /preflight tra 503 khi worker ban; runners.py:79-81 doi HTTPError thanh RunnerUnavailableError (la RuntimeError); generation.py:306 `except RuntimeError` coi MOI loi preflight la "source hong": co values -> GenerationStateError("credentials_in_source"); vision handoff -> "Vision source failed pinned-worker preflight"; con lai -> xep mot SubmitGeneration repair (goi model). Kich ban: control-plane dang chay 2 run (moi run 8-65 s giu 2 slot), mot draft preflight, cho 4 s khong co slot -> 503 -> draft bi danh la source loi hoac sinh repair thua, dung kieu "do loi cho source" ma comment execute.ts:318-319 muon tranh. Truoc fix preflight khong bao gio ban nen day la hoi quy do fix gay ra, khong phai no goi 5. Preflight chi nap source ("without launching a browser"), khong ton Chromium nen gate no vua khong can vua gay loi. Cach sua nho nhat: bo gate khoi preflightPlaywrightTestSource (va nhanh 503 o server.ts, cac test preflight busy trong run-gate.spec.ts); neu giu thi control-plane phai phan biet 503 (khong coi la source hong). Neu bo gate, do lai pids co tinh preflight (nho).

Kiem dac biet
1. run-gate.ts dung: slot chuyen thang cho waiter dau hang (FIFO); timer + listener duoc don o grant/leave; abort/timeout go khoi hang; `once` chong nha doi; execute nha slot o finally va nhanh mkdtemp loi; tran 65 s bat dau sau acquire; 20 + 65 = 85 < 90 s (con ~5 s cho kill + rm, sat nhung du). Preflight 4 s + ~10 s < 15 s. Loi duy nhat: xem BLOCKING.
2. execute.ts: policy that van policyResult (policy_blocked true); timeout/spawn/worker_busy qua infraResult errored, policy_blocked:false. Contract khong doi: runner_metadata la dict[str, Any] (packages/contracts/.../execution.py:125) nhan khoa infra_error/infra_reason. Luu y: exit != 0 do launch loi van la `failed` (da ghi).
3. docker-compose.yml:99-100 (512 / 1536m): co bang so do 5 cau hinh (256/1g lam run treo 65 s, pids.events 432; 512/1536m 349 pids, 994 MB, 0 su kien) va N=4/8/12. Dat yeu cau decision.md. Chua do 2 phien vision dong thoi (da ghi no).
5. Goi 3: khoa :a{n} dung (attempt 1 giu khoa cu); _next_key di den attempt moi nhat, chi gui lai khi phien cuoi unavailable|cancelled; completed/dang chay dung lai (execute cung khoa -> replay idempotent); mot lan bam cung Idempotency-Key replay o POST /runs truoc submit; checklist running bi chan o start_runs nen khong co hai phien dong thoi; dong agent van khong thanh pass/fail. Chay day du cung gui lai phien unavailable: chap nhan duoc. Test q1 sua co chu dich, kem q1b giu ca 409: hop le. Optional: only_failed_batches voi o agent error `assessment_missing` (phien completed) -> 202 nhung khong gui gi.
6. Goi 2: temporal_worker.py:198-209 build_worker dat cung n cho ThreadPoolExecutor va max_concurrent_activities (tham so dung cua temporalio Worker, mac dinh cu 100); config.py:173 ge=1, le=10; .env.example co khoa. Test 4 case xanh.
7. workers/playwright/README.md: chi them 15 dong tai lieu env/hanh vi: chap nhan.
Ghi chu: diff execute.ts/config.py/temporal_worker.py con chua thay doi cua phase checklist-upload chua commit (parseJsonReport, checklist_*), khong thuoc fix nay.

OVER-ENGINEERING (ponytail-review)
- workers/playwright/src/execute.ts:320: yagni cong cho /preflight (khong mo Chromium) + nhanh 503 server.ts:58-66. Bo ca hai (xem BLOCKING).
- workers/playwright/src/run-gate.ts:22: shrink getter active/waiting chi phuc vu test. Giu, ghi chu.
Khong co delete/stdlib/native/dependency moi.

OPTIONAL
- docs/graphs/playwright-vision-worker.md: them mot dong van xuoi ve run-gate + env WORKER_MAX_CONCURRENT_RUNS / WORKER_QUEUE_WAIT_MS.

EVIDENCE
- npm --prefix workers/playwright run typecheck -> tsc --noEmit, exit 0.
- uv run ruff check <temporal_worker.py config.py checklist_agent_rows.py checklist_execution.py tests/test_temporal_worker_concurrency.py> -> All checks passed!
- CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_temporal_worker_concurrency.py -> 4 passed in 4.40s.
- hgraph check --changed -> exit 1, chi uncovered-changed.
- Khong chay lai test Playwright trong container (cam dung container); dua vao bao cao dev "43 passed".
