STATUS: PASS

# Phase 1 (B3) - leader, vong 1

VERDICT: PASS
CONVENTION: AGENTS.md (nguon chinh; docs/code-standards.md chi la chi muc; docs/api-conventions.md khong co) - khop. "Code organization rules": main.py chi them truong vao middleware co san, khong bien moi truong moi, co test kem hanh vi. "Required checks" diem 6 (correlation_id): xem OPTIONAL 1.
GRAPH: `hgraph check` (khong --changed) exit=0, "10 graph, 745 file source / Khong co van de". `--changed` chi liet ke file chua commit (false positive da biet). Khong co file moi trong phase; CONTEXT_CHECK va GRAPH_UPDATE co trong bao cao dev.

## BLOCKING
Khong co.

## Checklist
1. Acceptance criteria: du. uvicorn.access khong handler + propagate False (logging.py:112-116); httpx/httpcore WARNING (logging.py:117-119); `api.request.completed` co method/route/path/duration_ms/status_code (main.py:86-96; correlation_id do formatter lay tu trace context); `/healthz` <400 khong ghi (main.py:85); error_type o moi dong ERROR; `artifact.retention.completed` moi vong (temporal_worker.py:152-159); bridge dung log_event, khong JSON trong message. QA live (docker) chua lam, thuoc phien chinh.
2. Blast radius: khong ham nao doi chu ky. `configure_logging`, `log_event`, `redact`, `JsonFormatter` giu nguyen (diff logging.py chi them than ham). Caller duy nhat bi anh huong ve dinh dang message la test_codex_bridge_process.py:98, da sua.
3. Public contract: them truong vao `api.request.completed/failed`; event bridge doi thanh message co dinh + `event` moi `codex.process.*`, `claude.process.*` - da neu trong bao cao dev. Khong doi env/API/DB.
4. DB: khong dung.
5. Convention: dat.
6. Test: co that va khang dinh hanh vi (route day du tien to, doan tien to trung gia tri tham so, 404 "unmatched", healthz 200 vs 405, exception khong lo message, vong retention 0/0 va 3/1, error_type tung dong, configure_logging qua stdout that). Hai test bridge posix-only bi skip tren Windows; dev da chay qua script gia `killpg` (6 passed) - can chay that trong container Linux (phien chinh).
7. Lint/type/build: xem EVIDENCE.
8. Scope: file sua dung danh sach phase. Cac hunk khong thuoc phase trong temporal_worker.py (`checklist_analysis_processor`, `build_worker`) va temporal.py (`SqlAlchemyCatalogRepository`) la thay doi san co cua cay lam viec, dev khong dung.
9. Graph: sach.

## Bon diem leader duoc yeu cau soi
1. `_route_template` (main.py:56-70): 404 -> `scope.get("route") is None` -> "unmatched" (test 404 pass). `/healthz` 405 (POST) van ghi, route `/healthz` (test pass). Streaming: log nam sau `call_next` nen duration la toi khi tra header, dung phase doc; chua co test SSE that (da neu cho QA). Thay gia tri tu phai sang trai la cai thien hop le so voi doc (co test). Grep `{x:path}` trong api/: khong route nao dung tham so `path`, khong co rui ro mau khong thay duoc.
2. `checklist.analysis.batch_crashed` (checklist_analysis_events.py:88-96): dung `logger.error(..., extra={"event","analysis_id","error_type"})`. Redact van giu: `JsonFormatter.format` chay `redact(value, key)` cho moi extra (logging.py:80-82), khong phu thuoc `log_event`. Mau `extra={"event":...}` co san o application/codex_candidates.py:245. Luu y: application da co import infrastructure that o nhieu file (agent_task_draft.py:35, authentication.py:13, checklist_agent_rows.py:30), nen ly do cua dev dung ve huong nhung khong phai rang buoc cung; chon `extra` van chap nhan duoc va tranh them mot canh phu thuoc. Chap nhan. Thieu `correlation_id`: xem OPTIONAL 1.
3. Sot dong ERROR khong co error_type: tu grep `logging.ERROR|CRITICAL|logger.(error|exception|critical)|.exception(|exc_info|.log(|.(error|critical|fatal)(` trong apps/control-plane -> cac diem phat ERROR: main.py:101, temporal.py:91, temporal_worker.py:136/164/196, spool.py:169 (da co error_type), checklist_analysis_events.py:88, logging.py:93 (ham chung), logging.py:86 (du phong, ngoai yeu cau). Con lai la `task.exception()` (asyncio, khong phai log) va `parser.error` o cli.py:24 (argparse). Khong sot.
4. Bridge: cac truong giu nguyen tap du lieu cu (job_id, stage, outcome, reason, candidates, schema_rejections, phase, code, error_type, output_bytes, json_error_*, fenced, validation_paths da whitelist, validation_types). Khong them prompt/cau tra loi. Message co dinh, test khang dinh `"{" not in message`. Khong con JSON long.

## Over-engineering (ponytail-review)
- apps/control-plane/main.py:L56: shrink: `_route_template` 15 dong voi vong lap phai sang trai; co the ngan hon neu bo bao ve doan tien to trung gia tri tham so. Giu nguyen: hanh vi dung, co test; chi ghi chu.
- tests/test_telemetry.py:L108: shrink: fixture `fresh_logging` luu/khoi phuc thu cong 6 logger + root (~25 dong). Bat buoc vi `configure_logging` chay mot lan moi tien trinh; ghi chu.
- Khong co delete:/yagni:/stdlib:/native:, khong them dependency ngoai plan, khong file moi.

## OPTIONAL (khong chan)
1. checklist_analysis_events.py:88 - `correlation_id` co san trong scope (`tenant_id, correlation_id = event.tenant_id, event.correlation_id`) nhung khong dua vao `extra`; worker khong dat trace context nen dong crash khong co correlation_id. Khong hoi quy (dong cu cung khong co), nhung them `"correlation_id": str(correlation_id)` la mot dong va day la dong can truy vet nhat.
2. Ba dong ERROR o temporal_worker.py (vong outbox/retention/debug-evidence) khong co correlation_id vi la job nen khong gan request: dung ban chat, khong can sua.
3. Hai test bridge posix-only: phien chinh chay trong container Linux khi rebuild de co bang chung that.

## EVIDENCE
- `CODEX_BRIDGE_ENABLED=false uv run pytest --basetemp=.pytest-artifacts/tmp-p1-leader -p no:cacheprovider tests/test_telemetry.py tests/test_health.py tests/test_codex_bridge_process.py -q` -> `29 passed, 16 skipped, 1 warning in 5.56s` (16 skipped = test bridge posix-only).
- `uv run ruff check apps/control-plane tests/test_telemetry.py tests/test_health.py tests/test_codex_bridge_process.py` -> `All checks passed!`
- `hgraph check` -> exit=0, "10 graph, 745 file source / Khong co van de."
- Khong chay ca bo pytest, khong docker (theo yeu cau). 3 test hong san o moc (`test_checklist_analysis_contract`, `test_checklist_phase10_qa`, `test_vision_benchmark`) khong nam trong pham vi file da chay.
