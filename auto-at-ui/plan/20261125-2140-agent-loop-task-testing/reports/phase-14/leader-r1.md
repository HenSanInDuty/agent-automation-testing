STATUS: PASS

# Leader review phase 14 (r1)

VERDICT: PASS
CONVENTION: AGENTS.md (docs/code-standards.md chi tro toi AGENTS.md; repo khong co docs/api-conventions.md) - khop: api/ chi HTTP (route chi parse body, goi use case, anh xa loi sang HTTP; logic o application/agent_task_draft.py), test route + don vi co. Bam pattern runs.py revised-draft / generation.py.
GRAPH: `hgraph check` -> "8 graph, 551 file source / Khong co van de." (exit 0). `hgraph check --changed` exit 1; danh sach uncovered khong chua file nao cua phase (grep agent_task_draft = 0), la false positive tien to `auto-at-ui/` da biet. File moi da vao graph agent-task-draft: co.

## Cac diem dev tu nhan
- (a) Idempotency-Key bat buoc nhung khong luu, khong 409 theo value: KHONG phai BLOCKING. Tieu chi 3 tu mau thuan nhau neu doc nghia den ("khong bam/so gia tri" vs "cung key khac body 409"): khong so gia tri thi khong the phat hien body khac. Cach lam (khoa = sha256(session_id, trace_hash); 409 `idempotency_key_conflict` khi hang request cung khoa nhung khac project/target/request_hash hoac mat draft, agent_task_draft.py `_replay`) giu duoc muc tieu quan trong hon (AC3 ADR-047: gia tri khong vao hash/DB ngoai source) va co test. Ghi nhan la lech chu cua tieu chi, nen phien chinh bao user biet.
- (b) `consistency` ghi thang vao dict JSONB: chap nhan. Contract nam ngoai pham vi, cot la JSONB tu do, co comment `ponytail:` giai thich. He qua (PlanningProvenance.model_validate se loi tren khoa thua) da duoc dev nhan; hien khong ai validate lai (DraftResponse.provenance: dict). Goi y: phase sau them `consistency: dict | None` vao PlanningProvenance.
- (c) Xac nhan: false positive (xem GRAPH).
- (d) Race 2 request dong thoi: unique (tenant_id, idempotency_key) -> request sau IntegrityError -> 500, rollback sach, goi lai nhan draft cu. Khong chan (tieu chi khong doi test; khong hong du lieu). OPTIONAL.

## Checklist
1. Tieu chi 1-8: dat. Dieu kien/ma loi: `_check_assessment`, `_origin_allowed`, flag `input_value_not_allowed`, missing/mismatch 422, `evidence_expired` (agent_task_draft.py), co test don vi (47) va HTTP (37). Q9 not_achieved/blocked/inconclusive -> assessment_not_achieved; thieu assessment -> assessment_unavailable.
2. Mot transaction: route mo `transactional_session`, use case khong commit; test loi sau khi ghi request+draft de lai 0 hang. Audit actor = actor.subject (khong `system`). Provenance co agent_trace_source, contains_test_values, owned_test_target, requested_by, consistency.
3. Tieu chi 4 (kiem ky): route parse body tay (`Annotated[Any, Body()]` + model_validate, `from None`, detail co dinh `request_invalid`) nen loi 422 mac dinh cua FastAPI (co `input`) khong ton tai; test `test_a_malformed_body_is_422_and_no_error_echoes_a_value` phu 6 dang body gom JSON cut. Response tao chi gom identity/state/hash (khong source). redacted_request = NEUTRAL_REQUEST co dinh. Key idempotency khong chua gia tri. Test quet moi cot moi bang qua Base.metadata (bang/cot moi tu bi bat), danh sach noi cho phep khai bao, co test dao nguoc (noi luu moi lam fail). Log: caplog DEBUG + capfd + 500 handler deu duoc kiem, caplog.records khac rong. Khong thay dau vet gia tri trong log/handler.
4. Tieu chi 5/6: test_cases/test_runs/outbox_events khong doi; khong migration/bang/cot; repositories.py chi them `list_same_task` (phase 09, khong phai phase 14); `dependencies/vision.py` khong sua.
5. Ranh gioi api/: dat; route khong goi runner/DB truc tiep ngoai viec dung repository + transactional_session theo pattern san co cua file.
6. Blast radius: chi them route/use case moi, khong doi chu ky ham cu. Cac nhom test hien co theo bao cao dev: 18 passed; blocks lien quan 564 passed.
7. Scope: chi file trong pham vi (3 file moi + vision.py + 2 graph). Khong sua generation.py, DecideGeneratedDraft, renderer, contract.
8. CONTEXT_CHECK / GRAPH_UPDATE: co du trong bao cao dev.

## Over-engineering (ponytail-review) tren diff phase
Khong co delete:/yagni:/stdlib:/native:, khong dependency moi.
- agent_task_draft.py:L(`_CONSISTENCY_KEYS`/helper private): shrink: nhieu phuong thuc nho (_check_assessment/_read_trace/_consistency/_origin_allowed/_replay) - chap nhan, moi cai dung 1 lan nhung giu `execute` doc duoc. Khong chan.
- routes/vision.py `del idempotency_key`: header bat buoc theo spec, khong phai yagni.

BLOCKING: khong co.

OPTIONAL:
- agent_task_draft.py (provenance consistency): them truong `consistency` vao PlanningProvenance o phase khac.
- tests/test_agent_task_draft_routes.py: them test race hai request dong thoi (IntegrityError -> 500 co the doi thanh tra draft cu).
- routes/vision.py: map IntegrityError cua unique idempotency thanh replay thay vi 500.

## EVIDENCE
- `uv run pytest tests/test_agent_task_draft.py -q` -> 47 passed in 1.16s
- `PYTHONPATH=<scratch> CODEX_BRIDGE_ENABLED=false uv run pytest -p p14l_port tests/test_agent_task_draft_routes.py -q --basetemp=.pytest-artifacts/tmp-p14-leader -p no:cacheprovider -rs` (postgres 17 o 127.0.0.1:57556, plugin doi cong ngoai repo) -> 37 passed, 4 warnings in 79.87s, khong skip
- `uv run ruff check .` -> All checks passed!
- `hgraph check` -> Khong co van de (exit 0); `hgraph check --changed` exit 1 chi false positive.
- Container p14-leader-pg da dung (docker ps khong con).
